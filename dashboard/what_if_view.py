"""Compare a draft dispatch scenario with the ticket's original prediction."""

import logging

import streamlit as st

from dashboard.design import heading
from dashboard.incident_form import CATEGORIES, LABELS, MAX_UI_INTEGER
from dashboard.prediction_adapter import predict_incident
from dashboard.results import hours

logger = logging.getLogger(__name__)
RESULT_KEY = "task4_what_if_result"


def render_what_if(submission, prediction):
    """Present What-if for a successful real prediction."""
    features = submission["features"]
    submission_id = submission["submission_id"]
    prefix = f"what_if_{submission_id}"
    last_run = st.session_state.get(RESULT_KEY)
    if last_run and last_run["submission_id"] != submission_id:
        st.session_state.pop(RESULT_KEY)
        last_run = None
    defaults = last_run["inputs"] if last_run else features

    panel = st.container(key="what_if_panel")
    panel.markdown(
        heading("Thử nghiệm điều phối", "layers", "Điều chỉnh điều kiện xử lý để so sánh với dự báo gốc."),
        unsafe_allow_html=True,
    )
    with panel.form(key=prefix):
        left, right = st.columns(2, gap="small")
        team_backlog = left.number_input(
            LABELS["team_backlog_at_open"],
            min_value=0,
            max_value=MAX_UI_INTEGER,
            step=1,
            value=defaults["team_backlog_at_open"],
            key=f"{prefix}_team_backlog",
        )
        access_options = CATEGORIES["site_access_at_open"]
        site_access = right.selectbox(
            LABELS["site_access_at_open"],
            access_options,
            index=access_options.index(defaults["site_access_at_open"]),
            key=f"{prefix}_site_access",
        )
        vendor_column, off_hours_column = st.columns(2, gap="small")
        vendor_support = vendor_column.checkbox(
            LABELS["vendor_support_expected_at_open"],
            value=bool(defaults["vendor_support_expected_at_open"]),
            key=f"{prefix}_vendor_support",
        )
        off_hours = off_hours_column.checkbox(
            LABELS["is_off_hours_at_open"],
            value=bool(defaults["is_off_hours_at_open"]),
            key=f"{prefix}_off_hours",
        )
        submitted = st.form_submit_button("Chạy giả lập", type="primary")

    if submitted:
        inputs = {
            "vendor_support_expected_at_open": int(vendor_support),
            "team_backlog_at_open": team_backlog,
            "is_off_hours_at_open": int(off_hours),
            "site_access_at_open": site_access,
        }
        try:
            simulated_ttr = predict_incident({**features, **inputs})["ttr_hours"]
        except Exception:
            logger.exception("What-if prediction failed")
            st.session_state.pop(RESULT_KEY, None)
            panel.warning("Chưa thể chạy giả lập. Hãy thử lại.")
            return
        last_run = {"submission_id": submission_id, "inputs": inputs, "ttr_hours": simulated_ttr}
        st.session_state[RESULT_KEY] = last_run

    if last_run:
        original_ttr = prediction["ttr_hours"]
        simulated_ttr = last_run["ttr_hours"]
        delta = round(simulated_ttr - original_ttr, 2)
        signed_delta = f"{delta:+.2f}".replace(".", ",") if delta else "0"
        original, simulated, difference = panel.columns(3, gap="small")
        original.metric("TTR gốc", f"{hours(original_ttr)} giờ", border=True)
        simulated.metric("TTR giả lập", f"{hours(simulated_ttr)} giờ", border=True)
        delta_style = "faster" if delta < 0 else "slower" if delta > 0 else "equal"
        with difference, st.container(key=f"what_if_delta_{delta_style}"):
            st.metric("Chênh lệch", f"{signed_delta} giờ", border=True)
