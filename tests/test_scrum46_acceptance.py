"""Suite kiểm thử nghiệm thu SCRUM-46 (Nghiệm thu SCRUM-45 / TASK-1: Cải tiến Giao diện, Backlog & Xếp hạng TTR).
Người phụ trách: Team Test
"""
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import pytest
from streamlit.testing.v1 import AppTest

from dashboard.incident_form import CATEGORIES, FIELD_HELP, LABELS, INTEGER_FIELDS, DISTANCE
from dashboard.backlog import load_backlog, sort_backlog
from src.db_setup import init_db, seed_active_tickets
from src.db_manager import get_active_incidents
from src.prediction_service import get_ranked_backlog, rank_backlog

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "app.py"
REAL_MODE = "Mô hình thật · Lưu SQLite"
DEMO_MODE = "Demo · Chỉ lưu trong phiên"

def get_valid_features():
    return {
        "incident_type": "Mạng lõi",
        "priority": "P2",
        "region": "Bắc",
        "network_layer": "Lõi",
        "service_type": "Internet backbone",
        "incident_source": "Cảnh báo tự động",
        "impact_scope": "Liên khu vực",
        "affected_customers_est_at_open": 100,
        "complexity_est_at_open": 3,
        "team_backlog_at_open": 4,
        "weather_at_open": "Bình thường",
        "site_access_at_open": "Trung bình",
        "distance_to_site_km_est_at_open": 10.0,
        "vendor_support_expected_at_open": 0,
        "is_off_hours_at_open": 0,
    }

def fill_form(app, feature_dict):
    for key, val in feature_dict.items():
        widget_key = f"input_{key}"
        if key in CATEGORIES:
            app.selectbox(key=widget_key).select(val)
        elif key in ("vendor_support_expected_at_open", "is_off_hours_at_open"):
            app.checkbox(key=widget_key).set_value(bool(val))
        else:
            app.number_input(key=widget_key).set_value(val)


# ==============================================================================
# NHÓM 1: Kiểm thử Tự động dự báo TTR cho Backlog có sẵn
# ==============================================================================
def test_tc_auto_ttr_01_db_setup_and_sqlite_verification(tmp_path):
    """Mở SQLite: Kiểm tra cột predicted_ttr_hours của các ticket ban đầu được nạp > 0."""
    db_file = tmp_path / "test_init.db"
    init_db(db_file)
    seed_active_tickets(db_path=db_file)
    
    with sqlite3.connect(db_file) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT ticket_id, predicted_ttr_hours FROM incidents WHERE status IN ('Open', 'In Progress')")
        rows = cursor.fetchall()
        
    assert len(rows) == 30, f"Expected 30 active tickets, got {len(rows)}"
    # Sau khi app/backlog_prediction_service chạy, tất cả phải có TTR > 0
    with patch_env_db(db_file):
        app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
        app.radio(key="task4_mode").set_value(REAL_MODE).run()
        assert not app.exception
        
    with sqlite3.connect(db_file) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT ticket_id, predicted_ttr_hours FROM incidents WHERE status IN ('Open', 'In Progress')")
        rows = cursor.fetchall()
        
    for tid, ttr in rows:
        assert ttr is not None, f"Ticket {tid} has NULL predicted_ttr_hours"
        assert isinstance(ttr, (int, float)) and ttr > 0, f"Ticket {tid} has invalid TTR: {ttr}"


def test_tc_auto_ttr_02_ui_table_no_missing_or_dash(tmp_path):
    """Mở web kiểm tra Backlog Table: 100% ticket có số giờ TTR dự báo (không '--' hay trống)."""
    db_file = tmp_path / "test_ui_table.db"
    init_db(db_file)
    seed_active_tickets(db_path=db_file)
    
    with patch_env_db(db_file):
        app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
        app.radio(key="task4_mode").set_value(REAL_MODE).run()
        assert not app.exception
        
        backlog = load_backlog(db_file)
        assert len(backlog) == 30
        for item in backlog:
            ttr = item.get("predicted_ttr_hours")
            assert ttr is not None and ttr > 0, f"Ticket {item['ticket_id']} has empty TTR on UI backlog"


# ==============================================================================
# NHÓM 2: Kiểm thử Hướng dẫn nhập liệu & Bắt ca biên trên Form
# ==============================================================================
def test_tc_form_01_tooltips_and_help_text():
    """Rà soát từng ô nhập liệu: Có icon hướng dẫn/help text giải thích rõ giới hạn."""
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    
    # Kiểm tra FIELD_HELP định nghĩa đúng và gắn vào number_inputs
    assert "complexity_est_at_open" in FIELD_HELP
    assert "1–5" in FIELD_HELP["complexity_est_at_open"] or "1-5" in FIELD_HELP["complexity_est_at_open"]
    
    assert "affected_customers_est_at_open" in FIELD_HELP
    assert "0" in FIELD_HELP["affected_customers_est_at_open"]
    
    comp_input = app.number_input(key="input_complexity_est_at_open")
    assert comp_input.help is not None and "1–5" in comp_input.help
    
    cust_input = app.number_input(key="input_affected_customers_est_at_open")
    assert cust_input.help is not None and "khách hàng" in cust_input.help


def test_tc_form_02_edge_negative_number():
    """Ca biên: Nhập số âm (-1) vào ô số khách hàng -> Tự động chặn hoặc min=0, không crash."""
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    cust_input = app.number_input(key="input_affected_customers_est_at_open")
    assert cust_input.min == 0.0, "Input should enforce min=0.0"


def test_tc_form_03_edge_complexity_out_of_bounds():
    """Ca biên: Nhập số vượt ngưỡng (6) vào ô độ phức tạp -> Bị giới hạn max=5."""
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    comp_input = app.number_input(key="input_complexity_est_at_open")
    assert comp_input.min == 1.0
    assert comp_input.max == 5.0


def test_tc_form_04_missing_dropdown_warning():
    """Ca biên: Để trống các trường dropdown -> Form cảnh báo rõ ràng, không văng lỗi đỏ Streamlit."""
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    feats = get_valid_features()
    feats["priority"] = None
    del feats["priority"]
    fill_form(app, feats)
    app.button[0].click().run()
    
    assert not app.exception
    errors = [e.value for e in app.error]
    assert any("Mức độ ưu tiên" in e or "giá trị" in e for e in errors)


# ==============================================================================
# NHÓM 3: Kiểm thử Thuật toán Xếp hạng Ưu tiên theo TTR
# ==============================================================================
def test_tc_rank_01_ttr_descending_priority():
    """So sánh cột Rank và TTR: Các ticket có TTR lớn nhất được đẩy lên vị trí trên cùng."""
    rows = [
        {"ticket_id": "T-SHORT", "priority": "P1", "predicted_ttr_hours": 5.0, "open_time": "2026-11-20 08:00:00"},
        {"ticket_id": "T-LONG", "priority": "P4", "predicted_ttr_hours": 50.0, "open_time": "2026-11-20 09:00:00"},
        {"ticket_id": "T-MED", "priority": "P2", "predicted_ttr_hours": 20.0, "open_time": "2026-11-20 10:00:00"},
    ]
    ranked = rank_backlog(rows)
    # Kỳ vọng: TTR lớn nhất (50.0) lên Rank 1, sau đó 20.0 (Rank 2), 5.0 (Rank 3)
    assert ranked[0]["ticket_id"] == "T-LONG"
    assert ranked[1]["ticket_id"] == "T-MED"
    assert ranked[2]["ticket_id"] == "T-SHORT"
    assert [r["rank"] for r in ranked] == [1, 2, 3]


def test_tc_rank_02_heavy_incident_tops_backlog(tmp_path):
    """Tạo ticket mới cố tình chọn thông số rất nặng (mạng lõi, phức tạp 5, khoảng cách xa)
    -> Kiểm tra ticket mới có TTR cao và nhảy lên vị trí đầu bảng (Rank 1)."""
    db_file = tmp_path / "test_heavy.db"
    init_db(db_file)
    seed_active_tickets(db_path=db_file)
    
    heavy_features = {
        "incident_type": "Mạng lõi",
        "priority": "P1",
        "region": "Nam",
        "network_layer": "Lõi",
        "service_type": "Internet backbone",
        "incident_source": "Cảnh báo tự động",
        "impact_scope": "Liên khu vực",
        "affected_customers_est_at_open": 100000,
        "complexity_est_at_open": 5,
        "team_backlog_at_open": 15,
        "weather_at_open": "Mưa lớn",
        "site_access_at_open": "Khó",
        "distance_to_site_km_est_at_open": 120.0,
        "vendor_support_expected_at_open": 1,
        "is_off_hours_at_open": 1,
    }
    
    with patch_env_db(db_file):
        app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
        app.radio(key="task4_mode").set_value(REAL_MODE).run()
        fill_form(app, heavy_features)
        app.button[0].click().run()
        assert not app.exception
        
        current = app.session_state["task4_live"]["current"]
        new_ticket_id = current["submission"]["ticket_id"]
        pred_ttr = current["prediction"]["ttr_hours"]
        
        # Load backlog đã được sắp xếp từ DB
        backlog = load_backlog(db_file)
        top_ticket = backlog[0]
        
        # Xác nhận sự cố mới TTR cao đứng đầu bảng (Rank 1) hoặc trong top đầu
        assert top_ticket["ticket_id"] == new_ticket_id, f"Expected {new_ticket_id} at Rank 1, got {top_ticket['ticket_id']}"
        assert top_ticket["rank"] == 1
        assert top_ticket["predicted_ttr_hours"] >= pred_ttr - 0.01


# ==============================================================================
# Helper
# ==============================================================================
from unittest.mock import patch
def patch_env_db(path):
    return patch.dict("os.environ", {"N34_DB_PATH": str(path)})
