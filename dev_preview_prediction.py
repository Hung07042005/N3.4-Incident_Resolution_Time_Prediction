"""Trang thử riêng, không lưu ticket vào SQLite."""
import time
import streamlit as st
from dashboard.incident_form import render_incident_form
from dashboard.prediction_adapter import prepare_prediction, predict_incident_with_explanation
from src.prediction_service import classify_ttr_hours

st.set_page_config(page_title='TASK-4 – Kiểm tra dự báo', layout='wide')
st.title('Kiểm tra dự báo TTR – TASK-4')
st.caption('Model thật • Trang kiểm thử riêng • Không ghi SQLite')
try:
    with st.spinner('Chuẩn bị model và khoảng dự báo...'):
        prepare_prediction()
except Exception as exc:
    st.error(f'Không thể chuẩn bị model: {exc}')
    st.stop()
left,right = st.columns(2)
with left:
    submission = render_incident_form()
if submission is not None:
    st.session_state.pop('dev_prediction',None)
    start = time.perf_counter()
    try:
        prediction = predict_incident_with_explanation(submission['features'])
        st.session_state['dev_prediction'] = (submission,prediction,time.perf_counter()-start)
    except Exception as exc:
        st.error(f'Dự báo thất bại: {exc}')
with right:
    st.subheader('Kết quả dự báo')
    if 'dev_prediction' not in st.session_state:
        st.info('Nhập thông tin và bấm Dự báo.')
    else:
        sub,p,elapsed = st.session_state['dev_prediction']
        ttr = p['ttr_hours']
        st.metric('TTR dự báo',f'{ttr:.2f} giờ')
        st.metric('Mức độ ưu tiên',sub['priority'])
        category = classify_ttr_hours(ttr)
        if ttr < 12: st.success(category)
        elif ttr <= 24: st.warning(category)
        else: st.error(category)
        st.write(f"Khoảng dự báo: {p['lower_hours']:.2f} – {p['upper_hours']:.2f} giờ")
        st.caption('Khoảng thực nghiệm danh nghĩa 90% từ sai số Validation; chưa bảo đảm độ bao phủ trên dữ liệu mới.')
        st.write(f'Thời gian dự báo và XAI sau khi làm nóng: {elapsed*1000:.2f} ms')
        st.caption('Chưa bao gồm render trình duyệt và lưu DB.')
        st.subheader('Giải thích dự báo – TreeSHAP')
        explanation = p.get('explanation')
        if explanation is None:
            st.warning('Chưa có giải thích: ' + str(p.get('explanation_error')))
        else:
            import pandas as pd
            st.write(f"Giá trị cơ sở: {explanation['base_value_hours']:.2f} giờ")
            chart = pd.DataFrame(explanation['contributions'])
            chart['direction'] = chart['contribution_hours'].map(lambda v: 'Tăng TTR' if v >= 0 else 'Giảm TTR')
            st.bar_chart(chart, x='feature', y='contribution_hours', color='direction', horizontal=True)
            st.dataframe(chart, hide_index=True)
            st.caption('Đóng góp dương/âm so với giá trị cơ sở; không phải quan hệ nhân quả.')
        with st.expander('Dữ liệu bàn giao'):
            st.json({'submission':sub,'prediction':p})
