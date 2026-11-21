"""Original inline SVG artwork and scoped presentation styles; no remote assets."""
from html import escape

PATHS = {
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="3" cy="6" r="1"/><circle cx="3" cy="12" r="1"/><circle cx="3" cy="18" r="1"/>',
    "chart": '<path d="M4 20V12h3v8M11 20V7h3v13M18 20V3h3v17"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    "alert": '<path d="M12 3 2 21h20L12 3Z M12 9v5 M12 17v1"/>',
    "layers": '<path d="m2 8 10-5 10 5-10 5L2 8Zm0 5 10 5 10-5M2 18l10 5 10-5"/>',
    "clipboard": '<path d="M8 5H4v17h16V5h-4M8 2h8v6H8zM8 12h8M8 17h6"/>',
    "brain": '<path d="M12 5C8 0 3 4 5 8c-5 1-4 8 0 8-1 5 5 7 7 3 2 4 8 2 7-3 4 0 5-7 0-8 2-4-3-8-7-3Zm0 0v14M7 8l2 3-2 3M17 8l-2 3 2 3"/>',
    "signal": '<path d="m8 20 4-13 4 13M9 16h6M10 12h4M5 11a9 9 0 0 1 0-8M19 3a9 9 0 0 1 0 8M8 9a5 5 0 0 1 0-5M16 4a5 5 0 0 1 0 5"/><circle cx="12" cy="5" r="1"/>',
}


def icon(name):
    return f'<svg class="line-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{PATHS[name]}</svg>'


def heading(title, name, subtitle=""):
    return f'<div class="panel-heading">{icon(name)}<div><h3>{escape(title)}</h3>{"<p>"+escape(subtitle)+"</p>" if subtitle else ""}</div></div>'


def header(demo=True):
    # Original geometric telecom skyline drawn from primitives.
    buildings = ''.join(f'<rect x="{x}" y="{100-h}" width="{w}" height="{h}" rx="1"/>'
                        for x,w,h in [(4,22,25),(30,18,45),(53,28,35),(86,20,63),(112,26,40),(180,20,49),(205,28,30),(238,18,57),(261,30,24)])
    art = f'<svg class="skyline" viewBox="0 0 300 110" aria-hidden="true"><g fill="#3acaff" opacity=".25">{buildings}</g><g stroke="#69e8ff" fill="none" stroke-width="1.4"><path d="M138 104 157 20l20 84M144 80h27M149 58h17M153 38h9M144 80l22-22M149 58l22 22M138 104l33-24M177 104l-33-24"/><circle cx="157" cy="17" r="3"/><path d="M146 9q-9 9 0 18M168 9q9 9 0 18M139 4q-15 14 0 28M175 4q15 14 0 28M0 105Q110 55 300 105"/></g></svg>'
    label = 'Phiên bản DEMO' if demo else 'Mô hình thật · SQLite'
    return f'<div class="top-banner"><div class="brand">{icon("signal")}<div><strong>VNPT NET</strong><small>Quản lý & điều phối mạng</small></div></div><div class="banner-title"><h1>Hỗ trợ dự báo xử lý sự cố</h1><p>Trung tâm điều hành mạng · Dự báo thời gian xử lý TTR</p></div><span class="demo-tag">{label}</span>{art}</div>'


def load_custom_css():
    """Load the single stylesheet; scoped selectors avoid altering unrelated widgets."""
    from pathlib import Path
    import streamlit as st
    css = Path(__file__).with_name("styles.css").read_text(encoding="utf-8")
    st.markdown("<style>" + css + "</style>", unsafe_allow_html=True)
