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
from src import db_manager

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
    """Return sorted copies with one-based positions; never mutate DB rows."""
    ordered = sorted(
        (dict(row) for row in rows),
        key=lambda row: (PRIORITIES.get(row.get("priority"), 99),
                         _opened(row.get("open_time")).astimezone(timezone.utc),
                         str(row.get("ticket_id", ""))),
    )
    for position, row in enumerate(ordered, 1):
        row["position"] = position
    return ordered


def load_backlog(db_path=None):
    """Read active SQLite incidents, then apply the TASK-4 display order."""
    path = Path(db_path) if db_path is not None else db_manager.DEFAULT_DB_PATH
    if not path.is_file():
        raise FileNotFoundError("Chưa có database. Hãy khởi tạo bằng python src/db_setup.py trước.")
    return sort_backlog(db_manager.get_active_incidents(path))


def position_of(rows, ticket_id):
    if ticket_id is None:
        return None
    return next((i for i, row in enumerate(sort_backlog(rows), 1)
                 if row.get("ticket_id") == ticket_id), None)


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


def _table_rows(rows, highlight_id):
    rendered = []
    for row in rows:
        is_new = row["ticket_id"] == highlight_id
        priority = str(row.get("priority") or "Chưa có")
        color, background = {"P1": ("#a84454", "#fbe8eb"), "P2": ("#926927", "#fff1d3"),
                             "P3": ("#075caf", "#deefff"), "P4": ("#15714d", "#dff4e8")}.get(priority, ("#405975", "#eef3f8"))
        active = row.get("status") == "In Progress"
        status = "Đang xử lý" if active else "Chờ xử lý"
        ttr = row.get("predicted_ttr_hours")
        valid = not isinstance(ttr, bool) and isinstance(ttr, (int, float)) and math.isfinite(ttr) and ttr >= 0
        ttr_label = f"{hours(ttr)} giờ" if valid else "Chưa dự báo"
        opened = _opened(row["open_time"]).astimezone(LOCAL_TIMEZONE).strftime("%d/%m/%Y %H:%M")
        marker = '<span class="new-tag">Mới</span>' if is_new else ""
        rendered.append(
            f'<tr class="{"new" if is_new else ""}"><td>{"★ " if is_new else ""}{row["position"]}</td>'
            f'<td>{escape(str(row["ticket_id"]))} {marker}</td>'
            f'<td><span class="pill" style="background:{background};color:{color}">{escape(priority)}</span></td>'
            f'<td>{escape(str(row.get("region") or "Chưa có"))}</td>'
            f'<td><span class="pill" style="background:{"#e6f4ec" if active else "#fff2d9"}">{status}</span></td>'
            f'<td><b>{ttr_label}</b></td><td>{opened}</td></tr>'
        )
    return rendered


def render_backlog(rows, highlight_id=None, *, demo=False):
    """Render a compact window containing the new ticket, with global positions."""
    rows = sort_backlog(rows)
    counts = Counter(row.get("priority") for row in rows)
    chips = "".join(f'<span>{p}: <b>{counts[p]}</b></span>' for p in PRIORITIES)
    title = "Hàng đợi sự cố — Minh họa" if demo else "Hàng đợi sự cố — SQLite"
    st.markdown(f'<div class="queue-top">{heading(title, "list")}<div class="priority-counts">{chips}</div></div>', unsafe_allow_html=True)
    if not rows:
        st.info("Chưa có sự cố đang hoạt động trong hàng đợi.")
        return
    rendered = _table_rows(rows, highlight_id)
    index = next((i for i, row in enumerate(rows) if row["ticket_id"] == highlight_id), 0)
    start = max(0, min(index - 2, len(rows) - 6))
    def table(items, css_class):
        return (f'<div class="{css_class}"><table class="queue-table"><thead><tr>'
                '<th>Vị trí</th><th>Mã sự cố</th><th>Ưu tiên</th><th>Khu vực</th>'
                '<th>Trạng thái</th><th>TTR dự báo</th><th>Thời điểm mở</th>'
                '</tr></thead><tbody>' + "".join(items) + '</tbody></table></div>')
    st.markdown(table(rendered[start:start + 6], "queue-window"), unsafe_allow_html=True)
    st.caption(f"Hiển thị vị trí {start + 1}–{min(start + 6, len(rows))}/{len(rows)} · Ưu tiên → Thời điểm mở → Mã sự cố.")
    if len(rows) > 6:
        with st.expander(f"Xem toàn bộ {len(rows)} sự cố"):
            st.markdown(table(rendered, "queue-scroll"), unsafe_allow_html=True)
    if demo:
        st.caption("Dữ liệu minh họa chỉ lưu trong phiên; không ghi SQLite.")
