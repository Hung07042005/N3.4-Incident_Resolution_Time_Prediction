"""Frontend status workflow. Never writes SQL or invents a backend API."""
from src import db_manager
from dashboard.incident_form import inject_form_styles

STATUSES = {'Open': 'Chờ xử lý', 'In Progress': 'Đang xử lý', 'Resolved': 'Đã giải quyết'}


def status_backend_available():
    return callable(getattr(db_manager, 'update_incident_status', None))


def change_status(state, ticket_id, status, *, demo=False, db_path=None):
    if status not in STATUSES:
        raise ValueError('Trạng thái không hợp lệ.')
    if demo:
        rows = state.get('demo_tickets', [])
        row = next((row for row in rows if row['ticket_id'] == ticket_id), None)
        if row is None:
            raise ValueError('Không tìm thấy mã sự cố.')
        if row['status'] == status:
            return False
        state['demo_tickets'] = [dict(item, status=status) if item['ticket_id'] == ticket_id else dict(item) for item in rows]
        return True
    if not status_backend_available():
        raise RuntimeError('Chờ Backend bàn giao API cập nhật trạng thái.')
    # Confirmed Backend contract: True on success, False when ticket is absent.
    result = db_manager.update_incident_status(ticket_id, status, db_path=db_path)
    if result is False:
        raise ValueError('Không tìm thấy mã sự cố; hãy tải lại danh sách.')
    if result is not True:
        raise RuntimeError('Backend chưa xác nhận cập nhật thành công. Hãy tải lại danh sách để kiểm tra.')
    return True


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

    inject_form_styles()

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

    def clear_confirmation():
        st.session_state[key_prefix + "_target"] = None
        st.session_state[key_prefix + "_confirm"] = False

    with st.container(border=True):
        ticket_column, current_column = st.columns(
            (2, 1),
            gap="medium",
        )

        with ticket_column:
            ticket = st.selectbox(
                "Mã sự cố cần cập nhật",
                list(options),
                key=key_prefix + "_ticket",
                on_change=clear_confirmation,
            )

        row = options[ticket]

        with current_column:
            st.markdown("**Trạng thái hiện tại**")
            st.caption(
                STATUSES.get(
                    row.get("status"),
                    "Chưa xác định",
                )
            )

        with st.form(key_prefix + "_form"):
            target_column, confirm_column, action_column = st.columns(
                (2, 2, 1.25),
                gap="medium",
                vertical_alignment="bottom",
            )

            with target_column:
                target = st.selectbox(
                    "Trạng thái mới",
                    list(STATUSES),
                    index=None,
                    placeholder="Chọn trạng thái",
                    format_func=lambda value: (
                        value + " — " + STATUSES[value]
                    ),
                    key=key_prefix + "_target",
                )

            with confirm_column:
                confirmed = st.checkbox(
                    "Xác nhận thay đổi trạng thái",
                    key=key_prefix + "_confirm",
                )

            with action_column:
                submit = st.form_submit_button(
                    "Cập nhật trạng thái",
                    type="primary",
                    use_container_width=True,
                    disabled=not available,
                )

    if not submit:
        return False

    if not target or not confirmed:
        st.warning(
            "Chọn trạng thái mới và đánh dấu xác nhận trước khi cập nhật."
        )
        return False

    if target == row.get("status"):
        st.info("Trạng thái đã là giá trị này; không gửi cập nhật lại.")
        return False

    try:
        changed = change_status(
            state,
            ticket,
            target,
            demo=demo,
            db_path=db_path,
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
