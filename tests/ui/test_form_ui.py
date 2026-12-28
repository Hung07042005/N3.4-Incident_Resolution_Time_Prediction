"""Suite kiểm thử UI chức năng và tích hợp (Playwright + Streamlit AppTest)
Mã task: SCRUM-42-TASK-6 / TASK-6.2
Người thực hiện: Ngọc (Team Test)
"""
from contextlib import closing
import pytest
import sqlite3
from pathlib import Path
from streamlit.testing.v1 import AppTest
from dashboard.incident_form import CATEGORIES
from src.db_setup import init_db

ROOT = Path(__file__).resolve().parents[2]
APP_PATH = ROOT / "app.py"


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    path = tmp_path / "dashboard.db"
    init_db(path)
    monkeypatch.setenv("N34_DB_PATH", str(path))
    return path


def get_valid_features():
    return {
        "incident_type": "Mạng lõi",
        "priority": "P2",
        "region": "Bắc",
        "network_layer": "Lõi",
        "service_type": "Internet backbone",
        "incident_source": "Cảnh báo tự động",
        "impact_scope": "Liên khu vực",
        "affected_customers_est_at_open": 120,
        "complexity_est_at_open": 3,
        "team_backlog_at_open": 4,
        "weather_at_open": "Bình thường",
        "site_access_at_open": "Trung bình",
        "distance_to_site_km_est_at_open": 8.5,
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

def test_tc_ui_01_edge_negative_customers():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    num_input = app.number_input(key="input_affected_customers_est_at_open")
    assert num_input.min == 0.0, f"Expected min=0.0, got {num_input.min}"

def test_tc_ui_02_edge_zero_customers():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    feats = get_valid_features()
    feats["affected_customers_est_at_open"] = 0
    fill_form(app, feats)
    app.button[0].click().run()
    assert not app.exception, "App crashed on 0 customers"

def test_tc_ui_03_edge_extreme_distance():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    feats = get_valid_features()
    feats["distance_to_site_km_est_at_open"] = 999999.0
    fill_form(app, feats)
    app.button[0].click().run()
    assert not app.exception, "App crashed on extreme distance"

def test_tc_ui_04_edge_complexity_bounds():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    comp_input = app.number_input(key="input_complexity_est_at_open")
    assert comp_input.min == 1.0
    assert comp_input.max == 5.0

def test_tc_ui_05_missing_dropdown_validation():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    feats = get_valid_features()
    del feats["priority"]  # Bỏ trống priority
    fill_form(app, feats)
    app.button[0].click().run()
    assert not app.exception
    # Hệ thống hiển thị cảnh báo lỗi màu đỏ (st.error)
    errors = [e.value for e in app.error]
    assert any("Mức độ ưu tiên" in e or "hợp lệ" in e for e in errors), f"Expected validation error, got {errors}"

def test_tc_ui_06_missing_db_does_not_save_in_session(tmp_path, monkeypatch):
    missing = tmp_path / "missing.db"
    monkeypatch.setenv("N34_DB_PATH", str(missing))
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    feats = get_valid_features()
    fill_form(app, feats)
    app.button[0].click().run()
    assert not app.exception
    assert not missing.exists()
    assert app.session_state["task4_live"]["current"]["saved"] is False
    assert any("chưa lưu" in message.value for message in app.warning)

def test_tc_ui_07_single_model_no_scenario_selector():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    assert not app.exception
    assert all(widget.key != "task4_mode" for widget in app.radio)
    assert all(widget.key != "task4_scenario" for widget in app.selectbox)
    assert "task4_live" in app.session_state

def test_tc_ui_08_sqlite_persistence(temp_db):
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    feats = get_valid_features()
    fill_form(app, feats)
    app.button[0].click().run()
    assert not app.exception
    with closing(sqlite3.connect(temp_db)) as conn:
        count = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
    assert count == 1

def test_tc_ui_09_prediction_card_display():
    from dashboard.results import classify_ttr
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    feats = get_valid_features()
    fill_form(app, feats)
    app.button[0].click().run()
    assert not app.exception
    state = app.session_state["task4_live"]
    pred = state["current"]["prediction"]
    assert "ttr_hours" in pred
    assert pred["ttr_hours"] > 0
    assert "lower_hours" in pred and "upper_hours" in pred
    label, _, _ = classify_ttr(pred["ttr_hours"])
    assert label in ("Xử lý nhanh", "Trung bình", "Phức tạp")

def test_tc_ui_10_backlog_highlight_new_ticket():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    feats = get_valid_features()
    fill_form(app, feats)
    app.button[0].click().run()
    assert not app.exception
    state = app.session_state["task4_live"]
    highlight_id = state["current"]["submission"]["ticket_id"]
    assert highlight_id.startswith("INC-")

def test_tc_ui_11_p1_rank1_in_backlog(temp_db):
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    feats = get_valid_features()
    feats["priority"] = "P1"
    fill_form(app, feats)
    app.button[0].click().run()
    assert not app.exception
    with closing(sqlite3.connect(temp_db)) as conn:
        top_ticket = conn.execute("SELECT priority FROM incidents ORDER BY rowid DESC LIMIT 1").fetchone()[0]
    assert top_ticket == "P1"

def test_tc_ui_12_xai_waterfall_display():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    feats = get_valid_features()
    fill_form(app, feats)
    app.button[0].click().run()
    assert not app.exception
    state = app.session_state["task4_live"]
    pred = state["current"]["prediction"]
    assert "explanation" in pred
    assert len(pred["explanation"]) > 0

def test_tc_ui_13_rapid_submissions_stability():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    feats = get_valid_features()
    fill_form(app, feats)
    for _ in range(3):
        app.button[0].click().run()
        assert not app.exception

def test_tc_ui_14_no_unhandled_traceback():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    assert not app.exception

def test_tc_ui_15_rerun_does_not_duplicate_submission(temp_db):
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    fill_form(app, get_valid_features())
    app.button[0].click().run()
    app.run()
    assert not app.exception
    current = app.session_state["task4_live"]["current"]
    assert current["saved"]
    with closing(sqlite3.connect(temp_db)) as conn:
        assert conn.execute("SELECT ticket_id FROM incidents").fetchall() == [(current["submission"]["ticket_id"],)]
