"""TASK-4: form, prediction and isolated demo/SQLite backlog integration."""
import os
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from time import perf_counter

import streamlit as st
from dashboard.backlog import (
    active_demo_rows, enrich_intervals, load_backlog, position_of,
    render_backlog, render_backlog_overview, save_submission_once,
)
from dashboard.demo import SCENARIOS, initial_queue, mock_predict
from dashboard.design import header, load_custom_css, heading
from dashboard.incident_form import render_incident_form
from dashboard.prediction_adapter import prepare_prediction, predict_incident_with_explanation
from dashboard.results import render_prediction, validate_prediction
from dashboard.explanation_view import render_explanation, render_global_importance
from src.db_manager import DEFAULT_DB_PATH
from dashboard.status_view import render_status_editor, render_batch_editor
from dashboard.history_view import render_history_view
from dashboard.backend_contract import prepare_missing, attach_intervals, pending_apis
from dashboard.what_if_view import render_what_if

logger = logging.getLogger(__name__)

st.set_page_config(page_title="VNPT NET | Dự báo TTR", page_icon="📡", layout="wide")
load_custom_css()
mode = st.radio("Chế độ làm việc", ["Demo · Chỉ lưu trong phiên", "Mô hình thật · Lưu SQLite"], horizontal=True, key="task4_mode")
is_demo = mode.startswith("Demo")
st.markdown(header(demo=is_demo), unsafe_allow_html=True)
# Optional isolated DB for acceptance testing; never accepted from a user form.
db_path = Path(os.environ.get("N34_DB_PATH", str(DEFAULT_DB_PATH))).resolve()
state_key = "task4_demo" if is_demo else "task4_live"
if state_key not in st.session_state:
    st.session_state[state_key] = {"current": None, "submission_results": {}, "error": None}
    if is_demo:
        now = datetime.now(ZoneInfo("Asia/Bangkok")).replace(tzinfo=None, microsecond=0)
        st.session_state[state_key]["demo_tickets"] = initial_queue(now)
state = st.session_state[state_key]

# SCRUM-72: Keep the selected ranking mode across Streamlit reruns.
# The selector itself will be rendered above the backlog table.
sort_key = "backlog_sort_demo" if is_demo else "backlog_sort_live"
ranking_mode = st.session_state.get(sort_key, "ttr_desc")

if ranking_mode not in ("ttr_desc", "priority_first"):
    ranking_mode = "ttr_desc"
event_started = None
ready = True
if not is_demo:
    st.caption("Dự báo bằng mô hình thật. Khi gửi form hợp lệ, sự cố được lưu vào SQLite.")
    try:
        with st.spinner("Đang chuẩn bị mô hình…"):
            prepare_prediction()
            pending = pending_apis()
            if pending:
                st.info('Backend đang bàn giao API: ' + ', '.join(pending) + ('. Xếp hạng hiện dùng stub UI theo TTR giảm dần.' if 'rank_backlog' in pending else '. Xếp hạng dùng API Backend.'))
            try:
                summary = prepare_missing(state, db_path)
            except Exception:
                logger.exception('Backlog preparation failed')
                summary = None
                st.warning('Chưa chuẩn bị được TTR cho backlog. Có thể dự báo sự cố mới; các ticket thiếu TTR vẫn đứng cuối.')
            if summary:
                st.caption(f"Khởi tạo backlog: {summary['total_active']} ticket; đã có TTR: {summary['already_predicted']}; dự báo mới: {summary['predicted_count']}; lỗi: {summary['failed_count']}.")
            if summary and summary.get('failed_count'):
                st.warning(f"Có {summary['failed_count']} ticket chưa dự báo được. Những ticket này đứng cuối hàng đợi.")
    except Exception:
        logger.exception("Model preparation failed")
        ready = False
        st.error("Chưa thể chuẩn bị mô hình. Kiểm tra môi trường Python 3.10, phiên bản thư viện và các file model/Validation theo README.")
else:
    st.caption("DEMO · TTR minh họa, hàng đợi chỉ nằm trong phiên; không ghi SQLite.")

overview = st.empty()
left, right = st.columns([1, 2], gap="medium")
with left, st.container(key="input_panel"):
    if is_demo:
        scenario = st.selectbox("Tình huống TTR minh họa", list(SCENARIOS), key="task4_scenario")
    submission = render_incident_form()
    if submission is not None:
        if not ready:
            st.error("Chưa thể dự báo. Hãy kiểm tra mô hình trước khi gửi lại.")
        else:
            sid = submission["submission_id"]
            previous = state["submission_results"].get(("demo" if is_demo else "sqlite", sid))
            if previous is not None:
                try:
                    save_submission_once(state, submission, previous["prediction"], demo=is_demo, db_path=db_path)
                except ValueError:
                    state["error"] = "Mã gửi dữ liệu đã được dùng cho nội dung khác. Hãy gửi lại form."
            else:
                try:
                    event_started = perf_counter()
                    with st.spinner("Đang dự báo và cập nhật hàng đợi…"):
                        prediction_started = perf_counter()
                        prediction = mock_predict(scenario) if is_demo else predict_incident_with_explanation(submission["features"])
                        validate_prediction(prediction)
                        elapsed_ms = (perf_counter() - prediction_started) * 1000
                        record = save_submission_once(state, submission, prediction, demo=is_demo, db_path=db_path)
                        record["timings"].update(prediction.get("timings", {"prediction_ms": elapsed_ms, "xai_ms": 0.0}))
                except Exception:
                    event_started = None
                    logger.exception("Prediction failed before persistence")
                    state["error"] = "Dự báo thất bại. Kiểm tra dữ liệu và mô hình rồi thử lại; chưa tạo ticket mới."
                else:
                    state["error"] = None
    if state.get("error"):
        st.error(state["error"])
        if state.get("current"):
            st.caption("Đang giữ kết quả thành công gần nhất.")

current = state.get("current")
queue_error = None
backlog_started = perf_counter()
try:
    queue = (
    active_demo_rows(state, mode=ranking_mode)
    if is_demo
    else load_backlog(db_path, mode=ranking_mode)
)
    queue = enrich_intervals(queue, state)
    queue = attach_intervals(queue, demo=is_demo)
except Exception:
    logger.exception("Backlog read failed")
    queue = []
    queue_error = "Không thể đọc hàng đợi SQLite. Kiểm tra đường dẫn, quyền truy cập và bảng incidents; khởi tạo DB theo README nếu chưa có."
backlog_ms = (perf_counter() - backlog_started) * 1000
highlight = current["submission"]["ticket_id"] if current and current["saved"] else None
position = position_of(queue, highlight) if not queue_error and highlight else None
render_started = perf_counter()
if not queue_error:
    with overview.container():
        render_backlog_overview(queue)
with right:
    with st.container(key="results_panel"):
        st.markdown(heading("Kết quả dự báo", "chart"), unsafe_allow_html=True)
        st.caption("Kết quả minh họa DEMO" if is_demo else "Kết quả từ mô hình TTR")
        render_prediction(current["prediction"] if current else None, current["submission"]["priority"] if current else None, demo=is_demo)
        if current:
            if not current["saved"]:
                st.warning("Dự báo thành công nhưng chưa lưu vào hàng đợi. " + str(current.get("save_error") or "Kiểm tra kết nối SQLite."))
            elif position is not None:
                st.markdown(f'<div class="position-strip"><strong>Vị trí trong hàng đợi: <span class="position-value">{position} / {len(queue)}</span></strong><span class="note">{"Đã thêm vào hàng đợi DEMO" if is_demo else "Đã lưu SQLite"}</span></div>', unsafe_allow_html=True)
            elif not queue_error:
                st.info("Ticket đã được lưu nhưng hiện không còn trong danh sách sự cố đang hoạt động.")
            if not is_demo:
                render_what_if(current["submission"], current["prediction"])
    with st.container(key="queue_panel"):
        if queue_error:
            st.error(queue_error)
        else:
            if state.get('status_notice'):
                st.success(state.pop('status_notice'))
            if st.button('Tải lại hàng đợi', key='refresh_'+state_key):
                state.pop('backlog_prepared_for', None)
                st.rerun()
            if render_status_editor(state, queue, demo=is_demo, db_path=db_path, key_prefix='edit_'+state_key):
                st.rerun()
            if render_batch_editor(state, queue, demo=is_demo, db_path=db_path, key_prefix='batch_'+state_key):
                st.rerun()
            render_backlog(queue, highlight, demo=is_demo)

    # SCRUM-75: Operational history and prediction accuracy.
    with st.container(key="history_panel"):
        render_history_view(
            demo=is_demo,
            state=state,
            db_path=db_path,
        )

    with st.container(key="xai_panel"):
        render_explanation(current["prediction"] if current else None, demo=is_demo,
                           submission=current["submission"] if current else None)
        render_global_importance()
st.markdown('<div class="footer">N3.4 · VNPT NET · ' + ("DEMO — Dữ liệu trong phiên" if is_demo else "Mô hình thật — Hàng đợi SQLite") + '</div>', unsafe_allow_html=True)
if current and event_started is not None:
    current["timings"].update(backlog_ms=backlog_ms, render_ms=(perf_counter() - render_started) * 1000,
                              server_total_ms=(perf_counter() - event_started) * 1000)
if current and current.get("timings"):
    with right, st.expander("Thời gian xử lý lần dự báo này"):
        labels = {"prediction_ms": "Dự báo TTR", "xai_ms": "Giải thích XAI",
                  "db_write_ms": "Lưu bộ nhớ phiên" if is_demo else "Ghi SQLite",
                  "backlog_ms": "Đọc và sắp xếp hàng đợi", "render_ms": "Dựng giao diện phía máy chủ",
                  "server_total_ms": "Tổng phía máy chủ"}
        st.dataframe([{"Công đoạn": label, "Thời gian (ms)": round(current["timings"][key], 2)}
                      for key, label in labels.items() if key in current["timings"]], hide_index=True)
        st.caption("Đo bằng đồng hồ Python; không bao gồm truyền dữ liệu và vẽ trang trên trình duyệt. Rerun giữ số đo của lần submit.")
