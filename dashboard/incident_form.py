"""Form nhập sự cố TASK-4; không gọi model hoặc ghi SQLite."""
from datetime import datetime, timezone, timedelta
from math import isfinite
from numbers import Real
from uuid import uuid4

from src.prediction_service import FEATURE_COLUMNS

# Các lựa chọn được đối chiếu với tập Train của TASK-3.
CATEGORIES = {
    'incident_type': ('Mạng lõi', 'Phần mềm', 'Thiết bị đầu cuối', 'Đường truyền'),
    'priority': ('P1', 'P2', 'P3', 'P4'),
    'region': ('Bắc', 'Trung', 'Nam'),
    'network_layer': ('Lõi', 'Truy nhập', 'Truyền dẫn', 'Ứng dụng'),
    'service_type': ('Cloud', 'FTTH', 'IPTV', 'Internet backbone', 'MPLS/VPN', 'Metro Ethernet', 'OSS/BSS', 'Truy nhập doanh nghiệp', 'Ứng dụng nội bộ'),
    'incident_source': ('Cảnh báo tự động', 'Giám sát NMS', 'Nhân viên kỹ thuật', 'Phản ánh khách hàng'),
    'impact_scope': ('Cục bộ', 'Cụm thuê bao', 'Liên khu vực'),
    'weather_at_open': ('Bình thường', 'Mưa', 'Mưa lớn'),
    'site_access_at_open': ('Dễ', 'Trung bình', 'Khó'),
}
LABELS = dict(zip(FEATURE_COLUMNS, (
    'Loại sự cố', 'Mức độ ưu tiên', 'Khu vực', 'Lớp mạng', 'Loại dịch vụ',
    'Nguồn phát hiện', 'Phạm vi ảnh hưởng', 'Số khách hàng ảnh hưởng',
    'Độ phức tạp', 'Thời tiết', 'Tiếp cận hiện trường', 'Khoảng cách đến trạm (km)',
    'Số sự cố tồn đọng của đội', 'Cần hỗ trợ nhà cung cấp', 'Ngoài giờ làm việc',
)))
INTEGER_FIELDS = ('affected_customers_est_at_open', 'complexity_est_at_open', 'team_backlog_at_open')
BINARY_FIELDS = ('vendor_support_expected_at_open', 'is_off_hours_at_open')
DISTANCE = 'distance_to_site_km_est_at_open'
MAX_UI_INTEGER = 2**53 - 1  # JavaScript/Streamlit exact integer limit, not a business cap.
FIELD_HELP = {
    'affected_customers_est_at_open': 'Đơn vị: khách hàng. Số nguyên từ 0; 0 nghĩa là chưa ghi nhận khách hàng bị ảnh hưởng. Giới hạn nhập kỹ thuật: 9.007.199.254.740.991.',
    'complexity_est_at_open': 'Thang điểm nguyên 1–5: 1 thấp nhất, 5 cao nhất. Nhập ước tính tại thời điểm mở sự cố.',
    'team_backlog_at_open': 'Đơn vị: sự cố. Số nguyên từ 0, là số sự cố tồn đọng của đội tại lúc mở. Giới hạn nhập kỹ thuật: 9.007.199.254.740.991.',
    DISTANCE: 'Đơn vị: km. Nhập khoảng cách ước tính không âm, ví dụ 12,5 km (có thể nhập 12.5). Không dùng khoảng cách sau khi xử lý.',
    'vendor_support_expected_at_open': 'Đánh dấu nếu dự kiến cần nhà cung cấp hỗ trợ tại lúc mở. Có = 1, không = 0.',
    'is_off_hours_at_open': 'Đánh dấu nếu sự cố mở ngoài giờ làm việc theo lịch vận hành của đơn vị. Có = 1, không = 0.',
}


def validate_features(features: dict) -> dict:
    """Trả về đúng 15 trường đã chuẩn hóa hoặc raise ValueError."""
    if not isinstance(features, dict) or set(features) != set(FEATURE_COLUMNS):
        raise ValueError('Đầu vào phải có đúng 15 đặc trưng của model.')
    result = {}
    for key in FEATURE_COLUMNS:
        value = features[key]
        label = LABELS[key]
        if key in CATEGORIES:
            if value is None or value == '':
                raise ValueError(f'{label}: vui lòng chọn một giá trị.')
            if not isinstance(value, str) or value.strip() not in CATEGORIES[key]:
                raise ValueError(f'{label}: lựa chọn không hợp lệ.')
            result[key] = value.strip()
        elif key in BINARY_FIELDS:
            if not isinstance(value, Real) or value not in (0, 1):
                raise ValueError(f'{label}: chỉ nhận 0 hoặc 1.')
            result[key] = int(value)
        else:
            if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value) or value < 0:
                raise ValueError(f'{label}: phải là số hữu hạn không âm.')
            if key in INTEGER_FIELDS:
                if value > MAX_UI_INTEGER:
                    raise ValueError(f'{label}: vượt giới hạn nhập số nguyên của giao diện.')
                if value != int(value):
                    raise ValueError(f'{label}: phải là số nguyên.')
                if key == 'complexity_est_at_open' and not 1 <= value <= 5:
                    raise ValueError(f'{label}: phải nằm trong khoảng 1–5.')
                result[key] = int(value)
            elif key == DISTANCE:
                result[key] = float(value)
            else:
                raise ValueError(f'Đặc trưng chưa được hỗ trợ: {key}')
    return result


def build_submission(features: dict) -> dict:
    clean = validate_features(features)
    uid = uuid4().hex
    return {'submission_id': uid, 'ticket_id': f'INC-{uid.upper()}',
            'open_time': datetime.now(timezone(timedelta(hours=7))).strftime('%Y-%m-%d %H:%M:%S'),
            'priority': clean['priority'], 'features': clean}


def render_incident_form() -> dict | None:
    """Chỉ trả submission mới khi người dùng bấm Dự báo và dữ liệu hợp lệ."""
    import streamlit as st
    values = {}
    with st.form('incident_input_form'):
        st.subheader('Thông tin sự cố mới')
        st.caption('Mã sự cố và thời gian mở được tạo tự động khi gửi form (UTC+7).')
        st.info('Điền đủ các trường trước khi dự báo. Chỉ nhập thông tin đã biết tại lúc mở sự cố.')
        st.markdown('**Phân loại sự cố**')
        for key in list(CATEGORIES)[:7]:
            values[key] = st.selectbox(LABELS[key], CATEGORIES[key], index=None, placeholder='Chọn giá trị', key=f'input_{key}')
        st.markdown('**Điều kiện xử lý và ảnh hưởng**')
        for key in INTEGER_FIELDS:
            complexity = key == 'complexity_est_at_open'
            values[key] = st.number_input(LABELS[key], min_value=1 if complexity else 0,
                max_value=5 if complexity else MAX_UI_INTEGER, value=None, step=1, help=FIELD_HELP[key], key=f'input_{key}')
        for key in ('weather_at_open', 'site_access_at_open'):
            values[key] = st.selectbox(LABELS[key], CATEGORIES[key], index=None, placeholder='Chọn giá trị', key=f'input_{key}')
        values[DISTANCE] = st.number_input(LABELS[DISTANCE], min_value=0.0, value=None, step=0.1, help=FIELD_HELP[DISTANCE], key=f'input_{DISTANCE}')
        for key in BINARY_FIELDS:
            values[key] = int(st.checkbox(LABELS[key], help=FIELD_HELP[key], key=f'input_{key}'))
        submitted = st.form_submit_button('Dự báo', type='primary', use_container_width=True)
    if not submitted:
        return None
    try:
        return build_submission(values)
    except ValueError as exc:
        st.error(str(exc))
        return None
