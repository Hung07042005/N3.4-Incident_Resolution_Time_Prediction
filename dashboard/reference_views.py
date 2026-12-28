"""Read-only HTML views. All ticket values are escaped before rendering."""
from collections import Counter
from datetime import datetime
from html import escape
import streamlit as st
from dashboard.design import heading
from dashboard.results import hours


def render_queue(queue, highlight):
    counts = Counter(r['priority'] for r in queue)
    chips = ''.join(f'<span>{p}: <b>{counts[p]}</b></span>' for p in ('P1','P2','P3','P4'))
    st.markdown(f'<div class="queue-top">{heading("Hàng đợi sự cố đang hoạt động", "list")}<div class="priority-counts">{chips}</div></div>', unsafe_allow_html=True)
    rows = []
    for i, r in enumerate(queue, 1):
        new = r['ticket_id'] == highlight
        p = r['priority']
        color, bg = {'P1':('#a84454','#fbe8eb'),'P2':('#926927','#fff1d3'),'P3':('#075caf','#deefff'),'P4':('#15714d','#dff4e8')}.get(p,('#334','#eee'))
        status = 'Đang xử lý' if r['status']=='In Progress' else 'Chờ xử lý'
        status_bg = '#e6f4ec' if r['status']=='In Progress' else '#fff2d9'
        rows.append(f'''<tr class="{'new' if new else ''}"><td>{'★ ' if new else ''}{i}</td><td>{escape(r['ticket_id'])} {'<span class="new-tag">Mới</span>' if new else ''}</td><td><span class="pill" style="background:{bg};color:{color}">{escape(p)}</span></td><td>Miền {escape(r['region'])}</td><td><span class="pill" style="background:{status_bg}">{status}</span></td><td><b>{hours(r['predicted_ttr_hours'])} giờ</b></td><td>{datetime.fromisoformat(r['open_time']).strftime('%d/%m/%Y %H:%M')}</td></tr>''')
    # A bounded view keeps the latest ticket visible without DOM scrolling scripts.
    selected = next((i for i, row in enumerate(queue) if row['ticket_id'] == highlight), 0)
    start = max(0, min(selected - 2, len(rows) - 6))
    table_head = '<table class="queue-table"><thead><tr><th>#</th><th>Mã sự cố</th><th>Ưu tiên</th><th>Khu vực</th><th>Trạng thái</th><th>TTR dự báo</th><th>Thời điểm mở</th></tr></thead><tbody>'
    def table_html(items, css_class):
        return f'<div class="{css_class}">' + table_head + ''.join(items) + '</tbody></table></div>'
    if not rows:
        st.info("Chưa có sự cố trong hàng đợi.")
        return
    st.markdown(table_html(rows[start:start + 6], "queue-window"), unsafe_allow_html=True)
    st.caption(f"Hiển thị vị trí {start + 1}–{min(start + 6, len(rows))}/{len(rows)} · Ưu tiên → Thời điểm mở → Mã sự cố.")
    if len(rows) > 6:
        with st.expander(f"Xem toàn bộ {len(rows)} sự cố"):
            st.markdown(table_html(rows, "queue-scroll"), unsafe_allow_html=True)
