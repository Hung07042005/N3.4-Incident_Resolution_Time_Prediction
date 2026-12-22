"""TASK-4 queue views and once-per-submission persistence.

No implicit database creation or seeding. Demo rows never touch SQLite.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import csv
from datetime import datetime, timedelta, timezone
from html import escape
from io import BytesIO, StringIO
import math
from pathlib import Path
import re
import sqlite3
from statistics import mean
from time import perf_counter

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
import streamlit as st

from dashboard.design import heading
from dashboard.results import hours, validate_prediction
from src import db_manager, prediction_service

PRIORITIES = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}
SLA_THRESHOLDS_HOURS = {"P1": 12, "P2": 24, "P3": 36, "P4": 48}
ACTIVE_STATUSES = ('Open', 'In Progress')
STATUS_BADGES = {
    'Open': ('Chờ xử lý', 'status-open'),
    'In Progress': ('Đang xử lý', 'status-in-progress'),
    'Resolved': ('Đã giải quyết', 'status-resolved'),
}
UNKNOWN_STATUS = ('Chưa xác định', 'status-unknown')
EXPORT_HEADERS = (
    'Vị trí', 'Mã sự cố', 'Ưu tiên', 'Khu vực', 'Trạng thái', 'TTR dự báo (giờ)',
    'Cận dưới (giờ)', 'Cận trên (giờ)', 'Thời điểm mở (UTC+7)', 'Đội xử lý',
)
DB_FEATURES = (
    "priority", "incident_type", "region", "network_layer",
    "affected_customers_est_at_open", "team_backlog_at_open",
)
LOCAL_TIMEZONE = timezone(timedelta(hours=7))
INVALID_XLSX_TEXT = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]')


def _opened(value):
    try:
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Thời điểm mở sự cố không hợp lệ.") from exc
    return parsed.replace(tzinfo=LOCAL_TIMEZONE) if parsed.tzinfo is None else parsed


def _valid_hours(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def sort_backlog(rows, mode="ttr_desc"):
    """Rank copied backlog rows using the selected backend ranking mode."""
    copies = [dict(row) for row in rows]

    if mode not in ("ttr_desc", "priority_first"):
        raise ValueError("Tiêu chí sắp xếp không hợp lệ.")

    ranker = getattr(prediction_service, "rank_backlog", None)

    if callable(ranker):
        ordered = ranker(copies, mode=mode)
    else:
        if mode != "ttr_desc":
            raise RuntimeError(
                "Backend chưa hỗ trợ sắp xếp theo mức độ ưu tiên."
            )

        # Legacy fallback is retained only for the default TTR mode.
        def key(row):
            ttr = row.get("predicted_ttr_hours")
            valid = _valid_hours(ttr)
            return (
                not valid,
                -ttr if valid else 0,
                PRIORITIES.get(row.get("priority"), 99),
                _opened(row.get("open_time")).astimezone(timezone.utc),
                str(row.get("ticket_id", "")),
            )

        ordered = sorted(copies, key=key)

    output = []

    for position, row in enumerate(ordered, 1):
        item = dict(row)
        item.update(
            rank=position,
            position=position,
            ranking_basis=mode,
        )
        output.append(item)

    return output


def load_backlog(db_path=None, mode="ttr_desc"):
    """Read active SQLite incidents using the selected ranking mode."""
    path = Path(db_path) if db_path is not None else db_manager.DEFAULT_DB_PATH

    if not path.is_file():
        raise FileNotFoundError(
            "Chưa có database. Hãy khởi tạo bằng python src/db_setup.py trước."
        )

    reader = getattr(prediction_service, "get_ranked_backlog", None)

    if callable(reader):
        ordered = (
    reader(db_path=path)
    if mode == "ttr_desc"
    else reader(db_path=path, mode=mode)
)

        return [
            dict(
                row,
                rank=i,
                position=i,
                ranking_basis=mode,
            )
            for i, row in enumerate(ordered, 1)
        ]

    return sort_backlog(
        db_manager.get_active_incidents(path),
        mode=mode,
    )

def position_of(rows, ticket_id):
    if ticket_id is None:
        return None
    items = list(rows)
    if not all('position' in row for row in items):
        items = sort_backlog(items)
    return next((row['position'] for row in items if row.get('ticket_id') == ticket_id), None)


def save_submission_once(state, submission, prediction, *, demo=False, db_path=None):
    """Persist one successful prediction at most once for a submission ID.

    The ledger keeps failed attempts too: reruns never retry a write silently.
    An explicit new submit gets a new ID. Duplicate database IDs are failures,
    not proof that this submission was saved. The caller owns real/demo mode.
    """
    if not isinstance(submission, dict):
        raise ValueError("Submission phải là dữ liệu sự cố hợp lệ.")
    sid = submission.get("submission_id")
    if not isinstance(sid, str) or not sid.strip():
        raise ValueError("Submission cần có mã duy nhất.")
    key = ("demo" if demo else "sqlite", sid)
    ledger = state.setdefault("submission_results", {})
    if key in ledger:
        record = ledger[key]
        if record["submission"] != submission:
            raise ValueError("Mã submission đã được dùng cho nội dung khác.")
        state["current"] = record
        return record

    record = {"submission": deepcopy(submission), "prediction": deepcopy(prediction),
              "saved": False, "save_error": None, "is_demo": bool(demo), "timings": {}}
    write_started = None
    try:
        validate_prediction(prediction)
        if not demo and (prediction.get("is_demo") or prediction.get("is_mock")
                         or "MOCK" in str(prediction.get("interval_method", "")).upper()):
            raise ValueError("Kết quả MOCK không được lưu vào database thật.")
        features = submission["features"]
        if not isinstance(features, dict):
            raise ValueError("Các đặc trưng sự cố không hợp lệ.")
        payload = {field: features.get(field) for field in DB_FEATURES}
        ticket_id = submission["ticket_id"]
        if not isinstance(ticket_id, str) or not ticket_id.strip():
            raise ValueError("Mã sự cố không được để trống.")
        if ticket_id != ticket_id.strip():
            raise ValueError("Mã sự cố không được có khoảng trắng ở hai đầu.")
        if payload["priority"] not in PRIORITIES:
            raise ValueError("Mức độ ưu tiên phải nằm trong P1–P4.")
        _opened(submission["open_time"])
        payload.update(ticket_id=ticket_id, open_time=submission["open_time"],
                       status="Open", predicted_ttr_hours=prediction["ttr_hours"])
        if demo:
            write_started = perf_counter()
            tickets = state.setdefault("demo_tickets", [])
            if any(row["ticket_id"] == ticket_id for row in tickets):
                raise sqlite3.IntegrityError("duplicate ticket_id")
            state["demo_tickets"] = tickets + [payload]
        else:
            path = Path(db_path) if db_path is not None else db_manager.DEFAULT_DB_PATH
            if not path.is_file():
                raise FileNotFoundError("Chưa có database; hãy khởi tạo bằng python src/db_setup.py.")
            write_started = perf_counter()
            db_manager.insert_new_incident(payload, path)
        record["saved"] = True
    except sqlite3.IntegrityError:
        record["save_error"] = "Không lưu được: mã sự cố đã tồn tại hoặc dữ liệu vi phạm ràng buộc SQLite."
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError) as exc:
        record["save_error"] = f"Không lưu được sự cố: {exc}"
    record["timings"]["db_write_ms"] = (perf_counter() - write_started) * 1000 if write_started is not None else 0.0
    ledger[key] = record
    state["current"] = record
    return record


def active_demo_rows(state, mode="ttr_desc"):
    """Return active Demo tickets ranked by the selected mode."""
    active = (
        row
        for row in state.get("demo_tickets", [])
        if row.get("status") in ACTIVE_STATUSES
    )
    return sort_backlog(active, mode=mode)

def enrich_intervals(rows, state):
    """Overlay confirmed session predictions; no invented intervals or DB writes."""
    predictions = {record['submission']['ticket_id']: record['prediction']
                   for record in state.get('submission_results', {}).values() if record.get('saved')}
    output = []
    for row in rows:
        item = dict(row)
        prediction = predictions.get(row['ticket_id'])
        if prediction and prediction.get('ttr_hours') == row.get('predicted_ttr_hours'):
            for key in ('lower_hours', 'upper_hours', 'interval_method'):
                item[key] = prediction.get(key)
        output.append(item)
    return output


def _interval_bounds(row):
    lower, upper = row.get('lower_hours'), row.get('upper_hours')
    if _valid_hours(lower) and _valid_hours(upper) and lower <= upper:
        return lower, upper
    return None, None


def interval_text(row):
    lower, upper = _interval_bounds(row)
    if lower is None:
        return 'Chưa có khoảng dự báo'
    return f'{hours(lower)} – {hours(upper)} giờ'


def _region(row):
    return str(row.get('region') or '').strip()


def search_backlog(rows, query, *, priorities=(), regions=(), statuses=(), assigned_teams=()):
    needle = query.strip().casefold() if isinstance(query, str) else ''
    # Filter the ranked queue so visible rows keep their global positions.
    items = list(rows)
    if not all('position' in row for row in items):
        items = sort_backlog(items)
    priorities, regions, statuses = set(priorities), set(regions), set(statuses)
    assigned_teams = set(assigned_teams)
    return [
        row for row in items
        if needle in str(row['ticket_id']).casefold()
        and (not priorities or row.get('priority') in priorities)
        and (not regions or _region(row) in regions)
        and (not statuses or row.get('status') in statuses)
        and (
            not assigned_teams
            or str(row.get('assigned_team') or '').strip() in assigned_teams
        )
    ]


def render_backlog_overview(rows):
    predictions = [row for row in rows if _valid_hours(row.get('predicted_ttr_hours'))]
    highest = max(predictions, key=lambda row: row['predicted_ttr_hours'], default=None)
    average = mean(row['predicted_ttr_hours'] for row in predictions) if predictions else None
    unavailable = 'Chưa có dự báo'
    cards = (
        ('Sự cố đang hoạt động', str(len(rows)), ''),
        ('Sự cố khẩn cấp P1', str(sum(row.get('priority') == 'P1' for row in rows)), ''),
        ('TTR dự kiến trung bình', f'{hours(average)} giờ' if average is not None else unavailable, ''),
        (
            'Sự cố có TTR dự báo cao nhất',
            str(highest['ticket_id']) if highest else unavailable,
            f"{hours(highest['predicted_ttr_hours'])} giờ" if highest else '',
        ),
    )
    markup = []
    for label, value, detail in cards:
        detail_html = f'<dd class="backlog-kpi-detail">{escape(detail)}</dd>' if detail else ''
        markup.append(f'<div class="backlog-kpi"><dt>{label}</dt><dd>{escape(value)}</dd>{detail_html}</div>')
    st.markdown(
        f'<dl class="backlog-kpis" aria-label="Tổng quan hàng đợi sự cố">{"".join(markup)}</dl>',
        unsafe_allow_html=True,
    )


def _export_rows(rows):
    yield EXPORT_HEADERS
    for row in rows:
        ttr = row.get('predicted_ttr_hours')
        lower, upper = _interval_bounds(row)
        yield (
            row['position'], str(row['ticket_id']), row.get('priority'), _region(row) or 'Chưa có',
            STATUS_BADGES.get(row.get('status'), UNKNOWN_STATUS)[0], ttr if _valid_hours(ttr) else None,
            lower, upper, _opened(row['open_time']).astimezone(LOCAL_TIMEZONE).strftime('%d/%m/%Y %H:%M:%S'),
            str(row.get('assigned_team') or '').strip() or 'Chưa phân công',
        )


def _csv_cell(value):
    if isinstance(value, str) and (
        value.startswith(('\t', '\r', '\n'))
        or value.lstrip().startswith(('=', '+', '-', '@', '＝', '＋', '－', '＠'))
    ):
        return "'" + value
    return value


def backlog_csv(rows):
    output = StringIO(newline='')
    csv.writer(output).writerows(tuple(_csv_cell(value) for value in row) for row in _export_rows(rows))
    return output.getvalue().encode('utf-8-sig')


def backlog_excel(rows):
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet('Hàng đợi sự cố')
    for row in _export_rows(rows):
        cells = []
        for value in row:
            if isinstance(value, str):
                cell = WriteOnlyCell(sheet, value=INVALID_XLSX_TEXT.sub('', value))
                # Ticket IDs and region names must remain literal spreadsheet text.
                cell.data_type = 's'
                cells.append(cell)
            else:
                cells.append(value)
        sheet.append(cells)
    with BytesIO() as output:
        workbook.save(output)
        return output.getvalue()


def _table_rows(rows, highlight_id, *, highlight_anchor=None):
    rendered = []
    for row in rows:
        is_new = row['ticket_id'] == highlight_id
        priority = str(row.get('priority') or 'Chưa có')
        status, badge = STATUS_BADGES.get(row.get('status'), UNKNOWN_STATUS)
        ttr = row.get('predicted_ttr_hours')
        sla_hours = SLA_THRESHOLDS_HOURS.get(priority)
        sla_badge = ''
        if sla_hours is not None and _valid_hours(ttr) and ttr > sla_hours:
            sla_badge = (
                f'<span class="pill sla-risk" title="Ngưỡng SLA tham chiếu {sla_hours} giờ">'
                'Nguy cơ trễ SLA</span>'
            )
        marker = '<span class="new-tag">Mới</span>' if is_new else ''
        anchor = f' id="{escape(highlight_anchor)}" tabindex="-1"' if is_new and highlight_anchor else ''
        opened = _opened(row['open_time']).astimezone(LOCAL_TIMEZONE).strftime('%d/%m/%Y %H:%M')
        rendered.append(
            f'<tr class="{"new" if is_new else ""}"{anchor}><td>{"★ " if is_new else ""}{row["position"]}</td>'
            f'<td class="ticket-cell">{escape(str(row["ticket_id"]))} {marker}</td>'
            f'<td>{escape(str(row.get("incident_type") or "").strip() or "Chưa có")}</td>'
            f'<td><span class="pill priority-{escape(priority)}">{escape(priority)}</span></td>'
            f'<td>{escape(_region(row) or "Chưa có")}</td>'
            f'<td>{escape(str(row.get("assigned_team") or "").strip() or "Chưa phân công")}</td>'
            f'<td><span class="pill {badge}">{status}</span>{sla_badge}</td>'
            f'<td><b>{interval_text(row)}</b></td><td>{opened}</td></tr>'
        )
    return rendered


def render_backlog(rows, highlight_id=None, *, demo=False):
    rows = list(rows)
    if not all('position' in row for row in rows):
        rows = sort_backlog(rows)
    counts = Counter(row.get('priority') for row in rows)
    chips = ''.join(f'<span>{p}: <b>{counts[p]}</b></span>' for p in PRIORITIES)
    title = 'Hàng đợi sự cố — Minh họa' if demo else 'Hàng đợi sự cố — SQLite'
    st.markdown(f'<div class="queue-top">{heading(title, "list")}<div class="priority-counts">{chips}</div></div>', unsafe_allow_html=True)
    mode = 'demo' if demo else 'live'

    controls = st.container(key='queue_controls')
    top_controls = controls.columns((1.2, 1), gap='small', vertical_alignment='bottom')
    # The selected value is read by src/app.py on the next rerun.
    top_controls[0].radio(
        "Tiêu chí sắp xếp",
        options=("ttr_desc", "priority_first"),
        format_func=lambda value: (
            "TTR dự báo dài nhất"
            if value == "ttr_desc"
            else "Ưu tiên khẩn cấp P1 → P4"
        ),
        horizontal=True,
        key=f"backlog_sort_{mode}",
        help="Thay đổi thứ tự hàng đợi mà không làm mất bộ lọc.",
    )
    with top_controls[1]:
        query = st.text_input(
            'Tìm theo mã sự cố', placeholder='Nhập toàn bộ hoặc một phần mã sự cố…',
            key=f'backlog_search_{mode}', disabled=not rows,
        )
    filters = controls.columns(4, gap='small')
    priorities = filters[0].multiselect(
        'Ưu tiên', list(PRIORITIES), placeholder='Tất cả', key=f'backlog_priority_{mode}', disabled=not rows,
    )
    region_key = f'backlog_region_{mode}'
    region_options = {_region(row) for row in rows}
    # Keep a selected region available when its last active ticket leaves the queue.
    region_options.update(st.session_state.get(region_key, []))
    regions = filters[1].multiselect(
        'Khu vực', sorted(region_options, key=lambda value: (value.casefold(), value)),
        format_func=lambda value: value or 'Chưa có', placeholder='Tất cả', key=region_key, disabled=not rows,
    )
    statuses = filters[2].multiselect(
        'Trạng thái', ACTIVE_STATUSES, format_func=lambda value: STATUS_BADGES[value][0],
        placeholder='Tất cả', key=f'backlog_status_{mode}', disabled=not rows,
    )
    team_key = f'backlog_team_{mode}'
    team_options = set(db_manager.ALLOWED_TEAMS)
    team_options.update(str(row.get('assigned_team') or '').strip() for row in rows)
    team_options.update(st.session_state.get(team_key, []))
    assigned_teams = filters[3].multiselect(
        'Đội xử lý',
        sorted(team_options, key=lambda value: (value.casefold(), value)),
        format_func=lambda value: value or 'Chưa phân công',
        placeholder='Tất cả',
        key=team_key,
        disabled=not rows,
    )
    if not rows:
        st.info('Chưa có sự cố đang hoạt động trong hàng đợi.')
        return
    visible = search_backlog(
        rows,
        query,
        priorities=priorities,
        regions=regions,
        statuses=statuses,
        assigned_teams=assigned_teams,
    )
    st.caption(f'{len(visible)} kết quả / {len(rows)} sự cố đang hoạt động · Vị trí giữ nguyên trong toàn hàng đợi.')
    highlight_visible = bool(highlight_id) and any(row['ticket_id'] == highlight_id for row in visible)
    if highlight_id and not highlight_visible and any(row['ticket_id'] == highlight_id for row in rows):
        st.info('Sự cố vừa tạo đang bị ẩn theo bộ lọc hiện tại. Hãy đổi bộ lọc để xem lại.')
    if not visible:
        st.info('Không tìm thấy sự cố phù hợp. Thử đổi từ khóa hoặc bỏ bớt bộ lọc.')
        return
    highlight_anchor = f'queue-{mode}-new-ticket' if highlight_visible else None
    if highlight_anchor:
        st.html(
            '<div class="queue-actions">'
            f'<a class="queue-jump" href="#{highlight_anchor}">Đến ticket mới</a>'
            '</div>'
        )
    table_rows = ''.join(_table_rows(visible, highlight_id, highlight_anchor=highlight_anchor))
    st.markdown(
        '<div class="queue-scroll" role="region" aria-label="Bảng hàng đợi sự cố" tabindex="0">'
        '<table class="queue-table"><thead><tr>'
        '<th>Vị trí</th><th>Mã sự cố</th><th>Loại sự cố</th><th>Ưu tiên</th><th>Khu vực</th>'
        '<th>Đội xử lý</th><th>Trạng thái</th><th>Khoảng dự báo TTR</th><th>Thời điểm mở</th>'
        f'</tr></thead><tbody>{table_rows}</tbody></table></div>',
        unsafe_allow_html=True,
    )
    download_columns = st.columns(2)
    download_columns[0].download_button(
        'Tải CSV', lambda: backlog_csv(visible), file_name=f'hang-doi-{mode}.csv',
        mime='text/csv', key=f'backlog_csv_{mode}', on_click='ignore', width='stretch',
    )
    download_columns[1].download_button(
        'Tải Excel', lambda: backlog_excel(visible), file_name=f'hang-doi-{mode}.xlsx',
        mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        key=f'backlog_excel_{mode}', on_click='ignore', width='stretch',
    )
    selected_sort = st.session_state.get(
        f"backlog_sort_{mode}", "ttr_desc"
    )

    if selected_sort == "priority_first":
        sort_description = (
            "Ưu tiên P1 → P4 → TTR giảm dần trong từng nhóm "
            "→ thời điểm mở → mã sự cố. "
            "Thiếu TTR đứng cuối nhóm ưu tiên tương ứng."
        )
    else:
        sort_description = (
            "TTR giảm dần → Priority → thời điểm mở → mã sự cố. "
            "Thiếu TTR đứng cuối toàn hàng đợi."
        )

    st.caption(
        sort_description
        + " Khoảng dự báo còn thiếu cần Backend cung cấp; "
        "không tự tạo từ một giá trị TTR."
    )
    if demo:
        st.caption('Dữ liệu minh họa chỉ lưu trong phiên; không ghi SQLite.')
