"""Result rendering accepts plain prediction dictionaries for later integration."""
import math
from collections.abc import Mapping
from html import escape
import streamlit as st
from dashboard.design import icon


def classify_ttr(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError("TTR phải là số hữu hạn, không âm.")
    if value < 12:
        return "Xử lý nhanh", "#126342", "#e6f5ed"
    if value <= 24:
        return "Trung bình", "#805500", "#fff3cd"
    return "Phức tạp", "#a42b38", "#fdebee"


def hours(value):
    return f"{value:,.2f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")


def validate_prediction(prediction):
    """Validate the integration contract without mutating the supplied result."""
    if not isinstance(prediction, Mapping) or "ttr_hours" not in prediction:
        raise ValueError("Kết quả thiếu thời gian xử lý dự báo.")
    classify_ttr(prediction["ttr_hours"])
    lower, upper = prediction.get("lower_hours"), prediction.get("upper_hours")
    if (lower is None) != (upper is None):
        raise ValueError("Khoảng dự báo cần có cả cận dưới và cận trên.")
    if lower is not None:
        classify_ttr(lower)
        classify_ttr(upper)
        if not lower <= prediction["ttr_hours"] <= upper:
            raise ValueError("Khoảng dự báo không hợp lệ.")
    coverage = prediction.get("coverage")
    if coverage is not None:
        if isinstance(coverage, bool) or not isinstance(coverage, (int, float)) or not math.isfinite(coverage) or not 0 < coverage <= 1:
            raise ValueError("Mức bao phủ phải là số lớn hơn 0 và không quá 1.")
        if lower is None:
            raise ValueError("Mức bao phủ cần đi kèm khoảng dự báo.")
    method = prediction.get("interval_method")
    if method is not None and (not isinstance(method, str) or not method.strip()):
        raise ValueError("Phương pháp dự báo phải là chuỗi có nội dung.")
    return prediction


def render_prediction(prediction, priority, *, demo=True):
    """Render safely; return whether a valid prediction was displayed."""
    if prediction is not None:
        try:
            validate_prediction(prediction)
        except ValueError as exc:
            st.error(f"Không thể hiển thị kết quả: {exc}")
            st.caption("Vui lòng thử dự báo lại hoặc kiểm tra dữ liệu từ dịch vụ dự báo.")
            return False
    if prediction is None:
        value, interval, label, color, background = "Chưa có dự báo", "Chờ kết quả", "Chờ dự báo", "#425c78", "#e8eff6"
    else:
        ttr = prediction["ttr_hours"]
        label, color, background = classify_ttr(ttr)
        value = f"{ttr:.2f} giờ".replace(".", ",")
        lower, upper = prediction.get("lower_hours"), prediction.get("upper_hours")
        interval = "Chưa khả dụng"
        if lower is not None and upper is not None:
            classify_ttr(lower); classify_ttr(upper)
            if not lower <= ttr <= upper:
                raise ValueError("Khoảng dự báo không hợp lệ")
            interval = f"{lower:.2f} – {upper:.2f} giờ".replace(".", ",")
    priority = escape(priority or "—")
    rule = "TTR < 12 giờ" if label == "Xử lý nhanh" else "12 ≤ TTR ≤ 24 giờ" if label == "Trung bình" else "TTR > 24 giờ" if label == "Phức tạp" else "Chưa có kết quả"
    method = escape(str(prediction.get("interval_method") or "Chưa cung cấp")) if prediction else "Chờ kết quả"
    if prediction and prediction.get("interval_method") == 'Empirical absolute residual quantile (Validation, nominal 90%)':
        method = 'Phân vị sai số tuyệt đối trên Validation · danh nghĩa 90%'
    empty_class = " is-empty" if prediction is None else ""
    coverage = prediction.get("coverage") if prediction else None
    coverage_text = f"<br>Mức bao phủ: {hours(coverage * 100)}%" if coverage is not None else ""
    source_label = "TTR · Minh họa DEMO" if demo else "TTR · Mô hình dự báo"
    cards = f'''<div class="summary-grid">
    <div class="summary-card primary{empty_class}"><div class="card-label">{icon('clock')}Khoảng thời gian xử lý dự báo</div><div class="value">{interval}</div><small>{source_label} · Đơn vị: giờ</small></div>
    <div class="summary-card interval"><div class="card-label">{icon('target')}Ước tính trung tâm</div><div class="value">{value}</div><small>Phương pháp: {method}{coverage_text}</small></div>
    <div class="summary-card priority"><div class="card-label">{icon('alert')}Mức độ ưu tiên</div><div class="value">{priority}</div><small>Ưu tiên theo đầu vào</small></div>
    <div class="summary-card group"><div class="card-label">{icon('layers')}Nhóm thời gian xử lý</div><span class="pill" style="background:{background};color:{color}">● {label}</span><small>{rule}</small></div></div>'''
    st.markdown(cards, unsafe_allow_html=True)
    return prediction is not None
