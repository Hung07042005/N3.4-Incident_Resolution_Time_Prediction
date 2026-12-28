"""Frontend status workflow. Never writes SQL or invents a backend API."""
from datetime import datetime
import sqlite3

from dashboard.backlog import LOCAL_TIMEZONE
from src import db_manager

STATUSES = {'Open': 'Chờ xử lý', 'In Progress': 'Đang xử lý', 'Resolved': 'Đã giải quyết'}
RESOLUTION_TIME_FORMAT = '%Y-%m-%d %H:%M:%S'


def status_backend_available():
    return callable(getattr(db_manager, 'update_incident_status', None))


def _resolution_timestamp(open_time, finished_at):
    """Interpret the UI clock as UTC+7 and match the stored ticket's timezone format."""
    try:
        opened = db_manager._as_datetime(open_time, 'open_time')
    except ValueError as exc:
        raise ValueError('Thời điểm mở sự cố không hợp lệ.') from exc
    finished_at = finished_at.replace(tzinfo=LOCAL_TIMEZONE if opened.tzinfo is not None else None)
    if finished_at < opened:
        raise ValueError('Thời điểm hoàn tất phải bằng hoặc sau thời điểm mở sự cố.')
    return finished_at.isoformat(sep=' ', timespec='seconds')


def change_status(state, ticket_id, status, *, demo=False, db_path=None, resolved_at=None):
    if status not in STATUSES:
        raise ValueError('Trạng thái không hợp lệ.')
    if resolved_at is not None and status != 'Resolved':
        raise ValueError('Chỉ nhập thời điểm hoàn tất khi giải quyết sự cố.')
    if demo:
        rows = state.get('demo_tickets', [])
        row = next((row for row in rows if row['ticket_id'] == ticket_id), None)
        if row is None:
            raise ValueError('Không tìm thấy mã sự cố.')
        if row['status'] == status:
            return False
        updates = {'status': status}
        if status == 'Resolved':
            open_time = row['open_time']
            finished_at = (
                _resolution_timestamp(open_time, datetime.now(LOCAL_TIMEZONE))
                if resolved_at is None
                else db_manager._valid_time(resolved_at, 'resolved_at')
            )
            updates.update(
                resolved_at=finished_at,
                actual_ttr_hours=db_manager._actual_ttr_hours(open_time, finished_at),
            )
        state['demo_tickets'] = [
            dict(item, **updates) if item['ticket_id'] == ticket_id else dict(item) for item in rows
        ]
        return True
    if not status_backend_available():
        raise RuntimeError('Chờ Backend bàn giao API cập nhật trạng thái.')
    # Confirmed Backend contract: True on success, False when ticket is absent.
    resolution = {'resolved_at': resolved_at} if resolved_at is not None else {}
    result = db_manager.update_incident_status(ticket_id, status, db_path=db_path, **resolution)
    if result is False:
        raise ValueError('Không tìm thấy mã sự cố; hãy tải lại danh sách.')
    if result is not True:
        raise RuntimeError('Backend chưa xác nhận cập nhật thành công. Hãy tải lại danh sách để kiểm tra.')
    return True


def update_batch(state, ticket_ids, *, demo=False, db_path=None, new_status=None, assigned_team=None):
    if not isinstance(ticket_ids, list) or not ticket_ids:
        raise ValueError('Chọn ít nhất một mã sự cố.')
    cleaned_ids = []
    seen_ids = set()
    for ticket_id in ticket_ids:
        if not isinstance(ticket_id, str) or not ticket_id.strip():
            raise ValueError('Mã sự cố phải là chuỗi không rỗng.')
        cleaned_id = ticket_id.strip()
        if cleaned_id in seen_ids:
            raise ValueError(f'Mã sự cố bị lặp: {cleaned_id}.')
        seen_ids.add(cleaned_id)
        cleaned_ids.append(cleaned_id)
    ticket_ids = cleaned_ids
    if (new_status is None) == (assigned_team is None):
        raise ValueError('Chọn đúng một thao tác hàng loạt.')
    if new_status is not None and new_status != 'In Progress':
        raise ValueError('Chỉ hỗ trợ chuyển hàng loạt từ Open sang In Progress.')
    if assigned_team is not None and assigned_team not in db_manager.ALLOWED_TEAMS:
        raise ValueError('Đội xử lý không hợp lệ.')

    if demo:
        rows = state.get('demo_tickets', [])
        by_id = {row['ticket_id']: row for row in rows}
        missing = [ticket_id for ticket_id in ticket_ids if ticket_id not in by_id]
        if missing:
            raise ValueError(f'Không tìm thấy mã sự cố: {", ".join(missing)}.')
        if new_status is not None:
            invalid = [ticket_id for ticket_id in ticket_ids if by_id[ticket_id].get('status') != 'Open']
            if invalid:
                raise ValueError(f'Chỉ chuyển được ticket Open: {", ".join(invalid)}.')
        else:
            invalid = [
                ticket_id for ticket_id in ticket_ids
                if by_id[ticket_id].get('status') not in ('Open', 'In Progress')
            ]
            if invalid:
                raise ValueError(f'Chỉ phân công ticket đang hoạt động: {", ".join(invalid)}.')
        updates = {'status': new_status} if new_status is not None else {'assigned_team': assigned_team}
        selected = set(ticket_ids)
        state['demo_tickets'] = [
            dict(row, **updates) if row['ticket_id'] in selected else dict(row)
            for row in rows
        ]
        return len(ticket_ids)

    updater = getattr(db_manager, 'update_incidents_batch', None)
    if not callable(updater):
        raise RuntimeError('Backend chưa có API cập nhật hàng loạt.')
    return updater(
        ticket_ids,
        db_path=db_path,
        new_status=new_status,
        assigned_team=assigned_team,
    )


def render_status_editor(
    state,
    rows,
    *,
    demo=False,
    db_path=None,
    key_prefix="status",
):
    """Hiển thị luồng cập nhật trạng thái trực tiếp, không dùng expander."""
    import streamlit as st

    st.markdown(
        '<div class="status-panel-heading">'
        "Cập nhật trạng thái sự cố"
        "</div>",
        unsafe_allow_html=True,
    )
    st.caption(
        "Chọn một sự cố đang hoạt động, trạng thái mới và xác nhận trước "
        "khi cập nhật."
    )

    available = demo or status_backend_available()
    if not available:
        st.info(
            "Chưa có API cập nhật trạng thái SQLite. "
            "Có thể thử đầy đủ thao tác ở chế độ Demo."
        )

    if not rows:
        st.caption("Không có sự cố đang hoạt động để cập nhật.")
        return False

    options = {row["ticket_id"]: row for row in rows}
    ticket_key = key_prefix + "_ticket"
    resolved_at_key = key_prefix + "_resolved_at"

    def clear_confirmation():
        st.session_state[key_prefix + "_target"] = None
        st.session_state[key_prefix + "_confirm"] = False
        st.session_state.pop(resolved_at_key, None)

    # Streamlit replaces missing options without calling the widget's on_change.
    if ticket_key in st.session_state and st.session_state[ticket_key] not in options:
        clear_confirmation()

    with st.container(key=f"status_editor_{key_prefix}", border=True):
        ticket_column, target_column, confirm_column, action_column = st.columns(
            (1.4, 1.45, 1.05, 1.05),
            gap="small",
            vertical_alignment="bottom",
        )

        with ticket_column:
            ticket = st.selectbox(
                "Mã sự cố cần cập nhật",
                list(options),
                key=ticket_key,
                on_change=clear_confirmation,
            )

        with target_column:
            target = st.selectbox(
                "Trạng thái mới",
                list(STATUSES),
                index=None,
                placeholder="Chọn trạng thái",
                format_func=STATUSES.__getitem__,
                key=key_prefix + "_target",
            )

        with confirm_column:
            confirmed = st.checkbox(
                "Xác nhận cập nhật",
                key=key_prefix + "_confirm",
            )

        with action_column:
            submit = st.button(
                "Cập nhật trạng thái",
                key=key_prefix + "_submit",
                type="primary",
                disabled=not available,
                width="stretch",
                wrap=True,
            )

        current_status = options[ticket].get("status")
        st.caption(f"Trạng thái hiện tại · **{STATUSES.get(current_status, 'Chưa xác định')}**")
        finished_at_input = None
        if target == "Resolved":
            finished_at_input = st.text_input(
                "Thời điểm hoàn tất thực tế (UTC+7)",
                value=datetime.now(LOCAL_TIMEZONE).strftime(RESOLUTION_TIME_FORMAT),
                key=resolved_at_key,
                help="Nhập theo định dạng YYYY-MM-DD HH:MM:SS.",
            )

    if not submit:
        return False

    if not target or not confirmed:
        st.warning(
            "Chọn trạng thái mới và đánh dấu xác nhận trước khi cập nhật."
        )
        return False

    if target == current_status:
        st.info("Trạng thái đã là giá trị này; không gửi cập nhật lại.")
        return False

    resolved_at = None
    if target == "Resolved":
        try:
            finished_at = datetime.strptime(finished_at_input.strip(), RESOLUTION_TIME_FORMAT)
        except ValueError:
            st.warning("Nhập thời điểm hoàn tất theo định dạng YYYY-MM-DD HH:MM:SS (UTC+7).")
            return False
        try:
            resolved_at = _resolution_timestamp(options[ticket].get("open_time"), finished_at)
        except ValueError as exc:
            st.warning(str(exc))
            return False

    try:
        changed = change_status(
            state,
            ticket,
            target,
            demo=demo,
            db_path=db_path,
            resolved_at=resolved_at,
        )
    except Exception:
        st.error(
            "Không thể cập nhật trạng thái. Dữ liệu hiển thị chưa được "
            "đánh dấu thành công; hãy tải lại hoặc liên hệ Backend."
        )
        return False

    if changed:
        state["status_notice"] = (
            f"Đã cập nhật {ticket} → {STATUSES[target]}."
        )
    else:
        state["status_notice"] = (
            "Trạng thái không thay đổi; không gửi ghi lại."
        )

    return True


def render_batch_editor(state, rows, *, demo=False, db_path=None, key_prefix="status_batch"):
    import streamlit as st

    options = {row["ticket_id"]: row for row in rows}
    if not options:
        return False

    available = demo or callable(getattr(db_manager, 'update_incidents_batch', None))
    ids_key = key_prefix + "_tickets"
    selected_status_key = key_prefix + "_confirm"

    with st.container(key=f"batch_editor_{key_prefix}", border=True):
        st.markdown("**Cập nhật hàng loạt**")
        selected_ids = st.multiselect(
            "Chọn nhiều mã sự cố",
            list(options),
            key=ids_key,
            placeholder="Chọn một hoặc nhiều sự cố",
        )
        confirm = st.checkbox(
            "Xác nhận cập nhật hàng loạt",
            key=selected_status_key,
        )
        all_open = bool(selected_ids) and all(options[ticket_id].get("status") == "Open" for ticket_id in selected_ids)
        team_column, assignment_column, move_column = st.columns(
            (1.8, 1, 1.35), gap="small", vertical_alignment="bottom",
        )
        with team_column:
            selected_team = st.selectbox(
                "Đội xử lý",
                db_manager.ALLOWED_TEAMS,
                index=None,
                placeholder="Chọn đội",
                format_func=lambda team: f"{team} — {db_manager.TEAM_DESCRIPTIONS[team]}",
                key=key_prefix + "_team",
            )
        with assignment_column:
            assign_clicked = st.button(
                "Gán đội đã chọn",
                key=key_prefix + "_assign",
                disabled=not available or not selected_ids,
                width="stretch",
                wrap=True,
            )
        with move_column:
            move_clicked = st.button(
                "Chuyển sang Đang xử lý",
                key=key_prefix + "_in_progress",
                disabled=not available or not all_open,
                width="stretch",
                wrap=True,
            )
        if selected_ids and not all_open:
            st.caption("Chỉ sự cố Chờ xử lý mới có thể chuyển hàng loạt sang Đang xử lý.")

    if not assign_clicked and not move_clicked:
        return False
    if not confirm:
        st.warning("Đánh dấu xác nhận trước khi cập nhật hàng loạt.")
        return False
    if assign_clicked and selected_team is None:
        st.warning("Chọn đội xử lý trước khi gán.")
        return False

    try:
        count = update_batch(
            state,
            selected_ids,
            demo=demo,
            db_path=db_path,
            new_status="In Progress" if move_clicked else None,
            assigned_team=selected_team if assign_clicked else None,
        )
    except (OSError, RuntimeError, sqlite3.Error, ValueError) as exc:
        st.error(f"Không thể cập nhật hàng loạt: {exc}")
        return False

    if assign_clicked:
        state["status_notice"] = f"Đã gán {count} sự cố cho {selected_team}."
    else:
        state["status_notice"] = f"Đã chuyển {count} sự cố sang Đang xử lý."
    return True
