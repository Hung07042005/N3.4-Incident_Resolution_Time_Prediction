"""TASK-4 queue views and once-per-submission persistence.

No implicit database creation or seeding. Demo rows never touch SQLite.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from html import escape
import math
from pathlib import Path
import sqlite3
from time import perf_counter

import streamlit as st

from dashboard.design import heading
from dashboard.results import hours, validate_prediction
from src import db_manager, prediction_service

PRIORITIES = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}
DB_FEATURES = (
    "priority", "incident_type", "region", "network_layer",
    "affected_customers_est_at_open", "team_backlog_at_open",
)
LOCAL_TIMEZONE = timezone(timedelta(hours=7))


def _opened(value):
    try:
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Thời điểm mở sự cố không hợp lệ.") from exc
    return parsed.replace(tzinfo=LOCAL_TIMEZONE) if parsed.tzinfo is None else parsed


def sort_backlog(rows):
    """Backend ranker or explicitly temporary UI stub: TTR DESC, missing last."""
    copies = [dict(row) for row in rows]
    ranker = getattr(prediction_service, 'rank_backlog', None)
    if callable(ranker):
        ordered = ranker(copies)
    else:
        # Temporary read-only stub for parallel development; no Priority-first fallback.
        def key(row):
            ttr = row.get('predicted_ttr_hours')
            valid = not isinstance(ttr, bool) and isinstance(ttr, (int, float)) and math.isfinite(ttr) and ttr >= 0
            return (not valid, -ttr if valid else 0, PRIORITIES.get(row.get('priority'),99),
                    _opened(row.get('open_time')).astimezone(timezone.utc), str(row.get('ticket_id','')))
        ordered = sorted(copies, key=key)
    output = []
    for position, row in enumerate(ordered, 1):
        item = dict(row)
        item.update(rank=position, position=position)
        output.append(item)
    return output


def load_backlog(db_path=None):
    path = Path(db_path) if db_path is not None else db_manager.DEFAULT_DB_PATH
    if not path.is_file():
        raise FileNotFoundError('Chưa có database. Hãy khởi tạo bằng python src/db_setup.py trước.')
    reader = getattr(prediction_service, 'get_ranked_backlog', None)
    if callable(reader):
        # Preserve the authoritative backend order; do not apply the old UI sorter.
        return [dict(row, rank=i, position=i) for i,row in enumerate(reader(db_path=path),1)]
    return sort_backlog(db_manager.get_active_incidents(path))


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


def active_demo_rows(state):
    return sort_backlog(row for row in state.get('demo_tickets', []) if row.get('status') in ('Open', 'In Progress'))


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


def interval_text(row):
    lower, upper = row.get('lower_hours'), row.get('upper_hours')
    valid = lambda value: not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and value >= 0
    if not valid(lower) or not valid(upper) or lower > upper:
        return 'Chưa có khoảng dự báo'
    return f'{hours(lower)} – {hours(upper)} giờ'


def search_backlog(rows, query):
    needle = query.strip().casefold() if isinstance(query, str) else ''
    # Filter AFTER ranking: retain global positions, do not number matches again.
    items = list(rows)
    if not all('position' in row for row in items):
        items = sort_backlog(items)
    return [row for row in items if needle in str(row['ticket_id']).casefold()]


def _table_rows(rows, highlight_id):
    rendered = []
    for row in rows:
        is_new = row['ticket_id'] == highlight_id
        priority = str(row.get('priority') or 'Chưa có')
        status = 'Đang xử lý' if row.get('status') == 'In Progress' else 'Chờ xử lý'
        marker = '<span class="new-tag">Mới</span>' if is_new else ''
        opened = _opened(row['open_time']).astimezone(LOCAL_TIMEZONE).strftime('%d/%m/%Y %H:%M')
        rendered.append(
            f'<tr class="{"new" if is_new else ""}"><td>{"★ " if is_new else ""}{row["position"]}</td>'
            f'<td class="ticket-cell">{escape(str(row["ticket_id"]))} {marker}</td>'
            f'<td><span class="pill priority-{escape(priority)}">{escape(priority)}</span></td>'
            f'<td>{escape(str(row.get("region") or "Chưa có"))}</td>'
            f'<td><span class="pill">{status}</span></td>'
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
    query = st.text_input('Tìm theo mã sự cố', placeholder='Nhập toàn bộ hoặc một phần mã sự cố…', key='backlog_search_demo' if demo else 'backlog_search_live')
    visible = search_backlog(rows, query)
    st.caption(f'{len(visible)} kết quả / {len(rows)} sự cố đang hoạt động · Vị trí giữ nguyên trong toàn hàng đợi.')
    if not rows:
        st.info('Chưa có sự cố đang hoạt động trong hàng đợi.')
        return
    if not visible:
        st.info('Không tìm thấy mã sự cố phù hợp. Xóa nội dung tìm kiếm để xem toàn bộ.')
        return
    if highlight_id and any(row['ticket_id'] == highlight_id for row in rows) and not any(row['ticket_id'] == highlight_id for row in visible):
        st.caption('Ticket vừa tạo đang bị bộ lọc tìm kiếm ẩn; xóa từ khóa để xem highlight.')
    rendered = _table_rows(visible, highlight_id)
    index = next((i for i, row in enumerate(visible) if row['ticket_id'] == highlight_id), 0)
    start = max(0, min(index - 2, len(visible) - 6))
    def table(items, css_class):
        return (f'<div class="{css_class}"><table class="queue-table"><thead><tr>'
                '<th>Vị trí</th><th>Mã sự cố</th><th>Ưu tiên</th><th>Khu vực</th>'
                '<th>Trạng thái</th><th>Khoảng dự báo TTR</th><th>Thời điểm mở</th>'
                '</tr></thead><tbody>' + ''.join(items) + '</tbody></table></div>')
    st.markdown(table(rendered[start:start + 6], 'queue-window'), unsafe_allow_html=True)
    if len(visible) > 6:
        with st.expander(f'Xem toàn bộ {len(visible)} sự cố'):
            st.markdown(table(rendered, 'queue-scroll'), unsafe_allow_html=True)
    st.caption('TTR giảm dần → Priority → thời điểm mở → mã sự cố; thiếu TTR đứng cuối. Khoảng còn thiếu cần Backend cung cấp; không tự tạo từ một giá trị TTR.')
    if demo:
        st.caption('Dữ liệu minh họa chỉ lưu trong phiên; không ghi SQLite.')
