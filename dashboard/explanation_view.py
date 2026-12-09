"""Ticket-local TreeSHAP views and separately labelled global feature importance.

This module only validates/presents adapter output. It never predicts, saves data,
or invents an explanation when the supplied explanation is unavailable.
"""
from collections.abc import Mapping
from html import escape
import json
import math
from numbers import Real
from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard.design import heading
from dashboard.incident_form import LABELS
from dashboard.xai_summary import build_xai_summary
from dashboard.xai_uncertainty import HIGH_UNCERTAINTY_WIDTH_HOURS, high_uncertainty_width
from src.prediction_service import FEATURE_COLUMNS

METHOD = 'XGBoost TreeSHAP (grouped by original feature)'
ADDITIVITY_TOLERANCE = 0.001
DATA_DIR = Path(__file__).resolve().parents[1] / 'data'


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
        raise ValueError(f'{name}: phải là số hữu hạn.')
    return float(value)


def _same_value(actual, expected):
    if isinstance(actual, Real) and isinstance(expected, Real):
        return math.isfinite(actual) and math.isfinite(expected) and math.isclose(actual, expected, abs_tol=1e-9, rel_tol=1e-9)
    return type(actual) is type(expected) and actual == expected


def prepare_explanation(prediction, submission=None, top_n=5):
    """Validate Long's full 15-feature contract and prepare a truthful top-N view."""
    if not isinstance(prediction, Mapping):
        raise ValueError('Chưa có kết quả dự báo.')
    ttr = _number(prediction.get('ttr_hours'), 'TTR')
    if ttr < 0:
        raise ValueError('TTR không được âm.')
    exp = prediction.get('explanation')
    if not isinstance(exp, Mapping):
        raise ValueError('Giải thích chưa khả dụng.')
    if exp.get('method') != METHOD:
        raise ValueError('Phương pháp giải thích chưa được hỗ trợ.')
    # The handed-over *_hours contract is already in hours; never reinterpret
    # probabilities, log outputs or global importance as hour contributions.
    for field in ('unit', 'output_unit', 'scale'):
        if field in exp and exp[field] not in ('hours', 'hour', 'giờ'):
            raise ValueError('Thang đo giải thích chưa phải số giờ.')
    if exp.get('is_mock') or exp.get('is_demo'):
        raise ValueError('Không dùng giải thích MOCK cho dự báo thật.')
    if isinstance(top_n, bool) or not isinstance(top_n, int) or not 1 <= top_n <= len(FEATURE_COLUMNS):
        raise ValueError('Số yếu tố hiển thị không hợp lệ.')
    base = _number(exp.get('base_value_hours'), 'Giá trị cơ sở')
    reconstructed = _number(exp.get('reconstructed_ttr_hours'), 'Tổng tái dựng')
    reported_error = _number(exp.get('additivity_error_hours'), 'Sai số cộng')
    if not 0 <= reported_error <= ADDITIVITY_TOLERANCE:
        raise ValueError('Sai số cộng vượt ngưỡng.')
    contributions = exp.get('contributions')
    if not isinstance(contributions, list) or len(contributions) != len(FEATURE_COLUMNS):
        raise ValueError('Giải thích cần đủ 15 yếu tố và giá trị đầu vào.')
    expected = None
    ticket_id = None
    if submission is not None:
        if not isinstance(submission, Mapping) or not isinstance(submission.get('features'), Mapping):
            raise ValueError('Không xác định được sự cố gắn với giải thích.')
        expected = submission['features']
        if set(expected) != set(FEATURE_COLUMNS):
            raise ValueError('Đặc trưng sự cố không khớp hợp đồng giải thích.')
        ticket_id = submission.get('ticket_id')
        if not isinstance(ticket_id, str) or not ticket_id.strip():
            raise ValueError('Mã sự cố giải thích không hợp lệ.')
        if 'ticket_id' in exp and exp['ticket_id'] != ticket_id:
            raise ValueError('Giải thích thuộc sự cố khác.')
    rows = []
    seen = set()
    for row in contributions:
        if not isinstance(row, Mapping):
            raise ValueError('Đóng góp giải thích không hợp lệ.')
        feature = row.get('feature')
        if not isinstance(feature, str) or feature not in FEATURE_COLUMNS or feature in seen or 'value' not in row:
            raise ValueError('Tên yếu tố bị thiếu, trùng hoặc không hợp lệ.')
        seen.add(feature)
        value = row['value']
        if not isinstance(value, (str, Real)) or (isinstance(value, Real) and not math.isfinite(value)):
            raise ValueError('Giá trị đầu vào của giải thích không hợp lệ.')
        if expected is not None and not _same_value(value, expected[feature]):
            raise ValueError('Giải thích không khớp dữ liệu của sự cố đang chọn.')
        contribution = _number(row.get('contribution_hours'), 'Đóng góp')
        rows.append({'feature': feature, 'label': LABELS[feature], 'value': value,
                     'contribution_hours': contribution})
    total = base + math.fsum(row['contribution_hours'] for row in rows)
    if not math.isclose(total, reconstructed, abs_tol=ADDITIVITY_TOLERANCE, rel_tol=0) or not math.isclose(total, ttr, abs_tol=ADDITIVITY_TOLERANCE, rel_tol=0) or not math.isclose(reconstructed, ttr, abs_tol=ADDITIVITY_TOLERANCE, rel_tol=0):
        raise ValueError('Giá trị cơ sở cộng đóng góp không khớp dự báo của sự cố.')
    rows.sort(key=lambda row: (-abs(row['contribution_hours']), row['feature']))
    shown = rows[:top_n]
    rest = rows[top_n:]
    return {'ticket_id': ticket_id, 'base_hours': base, 'ttr_hours': ttr,
            'reconstructed_hours': total, 'rows': rows, 'shown': shown,
            'shown_sum_hours': math.fsum(row['contribution_hours'] for row in shown),
            'remainder_hours': math.fsum(row['contribution_hours'] for row in rest),
            'remaining_count': len(rest), 'method': METHOD}


def _hours(value, signed=False):
    prefix = '+' if signed and value > 0 else '−' if value < 0 else ''
    return prefix + f'{abs(value):.2f}'.replace('.', ',')


def _factor_html(label, value, contribution, scale):
    width = abs(contribution) / scale * 48
    left = 50 if contribution >= 0 else 50 - width
    direction = 'increase' if contribution > 0 else 'decrease' if contribution < 0 else 'neutral'
    bar = 'negative' if contribution < 0 else ''
    return (f'<div class="factor"><span class="factor-name">{escape(label)}'
            f'<small class="factor-input">Đầu vào: {escape(str(value))}</small></span>'
            f'<b class="factor-value {direction}">{_hours(contribution, signed=True)} giờ</b>'
            f'<div class="track" aria-hidden="true"><span class="bar {bar}" '
            f'style="left:{left:.6f}%;width:{width:.6f}%"></span></div></div>')


def render_explanation(prediction=None, *, demo=False, submission=None, top_n=5):
    """Return True only when a validated local explanation has been rendered."""
    st.markdown(heading('Vì sao có dự báo này?', 'brain'), unsafe_allow_html=True)
    if demo:
        st.info('Giải thích chưa khả dụng trong chế độ DEMO. TTR là dữ liệu MOCK; không có đóng góp SHAP thật cho sự cố này.')
        return False
    if prediction is None:
        st.info('Chưa có dự báo để giải thích.')
        return False

    width = high_uncertainty_width(prediction)
    if width is not None:
        st.markdown(
            '<div class="xai-callout xai-uncertainty" role="status">'
            '<strong>Độ bất định dự báo cao</strong>'
            f'<p>Khoảng dự báo rộng {_hours(width)} giờ. Mốc cảnh báo là '
            f'{_hours(HIGH_UNCERTAINTY_WIDTH_HOURS)} giờ, theo phân vị 75 trên tập Validation. '
            'Khi lập kế hoạch xử lý, hãy kết hợp kinh nghiệm vận hành và nguồn lực hiện trường.</p></div>',
            unsafe_allow_html=True,
        )

    try:
        view = prepare_explanation(prediction, submission, top_n)
    except (ValueError, TypeError, KeyError, OverflowError):
        st.info('Giải thích chưa khả dụng. Kết quả TTR và khoảng dự báo vẫn được giữ nguyên.')
        return False
    ticket_label = f" · Sự cố {view['ticket_id']}" if view['ticket_id'] else ''
    st.caption('TreeSHAP theo sự cố' + ticket_label + ' · Đơn vị: giờ · Đóng góp so với mức nền, không phải quan hệ nhân quả.')
    st.markdown(
        '<div class="xai-callout xai-summary"><strong>Tóm tắt TreeSHAP</strong>'
        f'<p>{escape(build_xai_summary(view))}</p></div>',
        unsafe_allow_html=True,
    )
    components = list(view['shown'])
    if view['remaining_count']:
        components.append({'label': f"{view['remaining_count']} yếu tố còn lại", 'value': 'Tổng đóng góp các yếu tố không hiển thị riêng', 'contribution_hours': view['remainder_hours']})
    scale = max((abs(row['contribution_hours']) for row in components), default=0) or 1
    bars = ''.join(_factor_html(row['label'], row['value'], row['contribution_hours'], scale) for row in components)
    st.markdown(
        '<div class="xai-layout xai-real"><div class="xai-chart"><div class="xai-chart-title">Đóng góp vào dự báo của sự cố</div>'
        + '<div class="xai-factors">' + bars + '</div>'
        + '<div class="xai-legend"><span><i class="increase"></i>Tăng thời gian</span><span><i class="decrease"></i>Giảm thời gian</span></div></div>'
        + '<aside class="xai-note"><div class="baseline-title">GIÁ TRỊ CƠ SỞ CỦA MÔ HÌNH</div>'
        + f'<div class="baseline-value">{_hours(view["base_hours"])} <span>giờ</span></div>'
        + f'<p class="baseline-description">{len(view["shown"])} yếu tố nổi bật: <b>{_hours(view["shown_sum_hours"], True)} giờ</b><br>'
        + f'Phần còn lại ({view["remaining_count"]} yếu tố): <b>{_hours(view["remainder_hours"], True)} giờ</b></p>'
        + f'<div class="baseline-total"><span>TTR dự báo</span><strong>{_hours(view["ttr_hours"])} giờ</strong></div>'
        + f'<p class="baseline-formula">{_hours(view["base_hours"])} + ({_hours(view["shown_sum_hours"], True)}) + ({_hours(view["remainder_hours"], True)}) ≈ {_hours(view["ttr_hours"])} giờ</p>'
        + '<small>Cơ sở + toàn bộ 15 đóng góp khớp dự báo trong sai số 0,001 giờ. Số hiển thị đã làm tròn.</small></aside></div>',
        unsafe_allow_html=True,
    )
    with st.expander('Xem đầy đủ đầu vào và đóng góp của 15 yếu tố'):
        st.dataframe([{'Yếu tố': row['label'], 'Giá trị đầu vào': str(row['value']),
                       'Đóng góp (giờ)': row['contribution_hours'],
                       'Chiều tác động': 'Tăng TTR' if row['contribution_hours'] > 0 else 'Giảm TTR' if row['contribution_hours'] < 0 else 'Không đổi'} for row in view['rows']], hide_index=True)
    return True


def render_global_importance():
    """Show existing global provenance separately; never infer ticket-local hours."""
    with st.expander('Mức quan trọng đặc trưng toàn cục — tham khảo riêng'):
        st.caption('Phần toàn cục này không giải thích sự cố đang chọn và không được cộng vào TTR.')
        try:
            metadata = json.loads((DATA_DIR / 'N34_feature_importance_metadata.json').read_text(encoding='utf-8-sig'))
            frame = pd.read_csv(DATA_DIR / 'N34_feature_importance.csv')
            if not isinstance(metadata, dict) or not {'feature', 'importance_mean', 'importance_std'} <= set(frame.columns) or frame.empty:
                raise ValueError('Invalid global importance data')
            values = frame[['importance_mean', 'importance_std']].apply(pd.to_numeric, errors='raise')
            if not all(math.isfinite(value) for value in values.to_numpy().flat):
                raise ValueError('Invalid global importance values')
            frame = frame.assign(importance_mean=values['importance_mean'], importance_std=values['importance_std']).sort_values('importance_mean', ascending=False)
            frame['Yếu tố'] = frame['feature'].map(LABELS).fillna(frame['feature'])
        except (OSError, ValueError, TypeError, KeyError):
            st.info('Dữ liệu mức quan trọng toàn cục chưa khả dụng.')
            return False
        st.write('Nguồn: ' + str(metadata.get('model', 'Chưa xác định mô hình'))
                 + ' · Tập dữ liệu: ' + str(metadata.get('input_file', 'Chưa xác định')))
        st.info('Đây là báo cáo toàn cục riêng của pipeline dữ liệu, không phải TreeSHAP của model XGBoost đang dự báo ticket.')
        st.caption('Điểm quan trọng và độ lệch chuẩn được đọc nguyên từ báo cáo permutation importance; không quy đổi thành số giờ của sự cố. Chỉ số đánh giá nguồn: ' + str(metadata.get('scoring', 'Chưa cung cấp')))
        st.dataframe(frame[['Yếu tố', 'importance_mean', 'importance_std']].rename(columns={'importance_mean': 'Điểm quan trọng trung bình', 'importance_std': 'Độ lệch chuẩn'}), hide_index=True)
        return True
