import math
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import db_manager, explanation_service, prediction_service

REAL_DB_PATH = ROOT / "data" / "itsm_backlog.db"
REPORT_XLSX_PATH = ROOT / "docs" / "Priority_Accuracy_Test_Results.xlsx"
REPORT_CSV_PATH = ROOT / "docs" / "Priority_Accuracy_Test_Results.csv"


def init_temp_db(db_path: Path) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS incidents (
                ticket_id TEXT PRIMARY KEY,
                open_time TEXT NOT NULL,
                priority TEXT,
                incident_type TEXT,
                region TEXT,
                network_layer TEXT,
                affected_customers_est_at_open INTEGER,
                team_backlog_at_open INTEGER,
                status TEXT,
                predicted_ttr_hours REAL
            )
            """
        )


def sample_features(priority: str = "P1", customers: int = 500) -> dict:
    return {
        "incident_type": "Mạng lõi",
        "priority": priority,
        "region": "Nam",
        "network_layer": "Lõi",
        "service_type": "Internet backbone",
        "incident_source": "Cảnh báo tự động",
        "impact_scope": "Liên khu vực",
        "affected_customers_est_at_open": customers,
        "complexity_est_at_open": 4,
        "weather_at_open": "Bình thường",
        "site_access_at_open": "Trung bình",
        "distance_to_site_km_est_at_open": 12.5,
        "team_backlog_at_open": 5,
        "vendor_support_expected_at_open": 1,
        "is_off_hours_at_open": 0,
    }


def make_db_row(
    ticket_id: str,
    open_time: str,
    priority: str,
    customers: int,
    predicted_ttr: float | None,
    status: str = "Open",
) -> dict:
    return {
        "ticket_id": ticket_id,
        "open_time": open_time,
        "priority": priority,
        "incident_type": "Mạng lõi",
        "region": "Nam",
        "network_layer": "Lõi",
        "affected_customers_est_at_open": customers,
        "team_backlog_at_open": 3,
        "status": status,
        "predicted_ttr_hours": predicted_ttr,
    }


def tc_01_p1_always_tops_queue(tmp_dir: Path) -> str:
    db_path = tmp_dir / "tc01.db"
    init_temp_db(db_path)
    seed_rows = [
        make_db_row("INC-P2", "2026-11-20 08:00:00", "P2", 5000, 30.0),
        make_db_row("INC-P3", "2026-11-20 07:00:00", "P3", 8000, 40.0),
        make_db_row("INC-P4", "2026-11-20 06:00:00", "P4", 10000, 50.0),
        make_db_row("INC-P1-NEW", "2026-11-21 10:00:00", "P1", 10, 5.0),
    ]
    for row in seed_rows:
        db_manager.insert_new_incident(row, db_path)

    ranked = prediction_service.rank_in_backlog("INC-P1-NEW", db_path)
    top = ranked[0]
    assert top["ticket_id"] == "INC-P1-NEW", f"Expected INC-P1-NEW at rank 1, got {top['ticket_id']}"
    assert top["rank"] == 1
    assert 4.0 <= top["priority_score"] <= 4.2
    order = [r["priority"] for r in ranked]
    assert order == ["P1", "P2", "P3", "P4"], f"Unexpected priority order: {order}"
    return f"Rank 1 = {top['ticket_id']} (score={top['priority_score']}), order={order}"


def tc_02_same_priority_higher_customers_first(tmp_dir: Path) -> str:
    db_path = tmp_dir / "tc02.db"
    init_temp_db(db_path)
    db_manager.insert_new_incident(make_db_row("INC-A", "2026-11-21 09:00:00", "P1", 1000, 10.0), db_path)
    db_manager.insert_new_incident(make_db_row("INC-B", "2026-11-21 08:00:00", "P1", 50, 10.0), db_path)

    ranked = prediction_service.rank_in_backlog("INC-A", db_path)
    assert ranked[0]["ticket_id"] == "INC-A"
    assert ranked[0]["priority_score"] > ranked[1]["priority_score"]
    return f"INC-A (1000 cust, score={ranked[0]['priority_score']}) > INC-B (50 cust, score={ranked[1]['priority_score']})"


def tc_03_same_priority_and_customers_higher_ttr_first(tmp_dir: Path) -> str:
    db_path = tmp_dir / "tc03.db"
    init_temp_db(db_path)
    db_manager.insert_new_incident(make_db_row("INC-SHORT", "2026-11-21 08:00:00", "P2", 200, 4.0), db_path)
    db_manager.insert_new_incident(make_db_row("INC-LONG", "2026-11-21 09:00:00", "P2", 200, 25.0), db_path)

    ranked = prediction_service.rank_in_backlog("INC-LONG", db_path)
    assert ranked[0]["ticket_id"] == "INC-LONG"
    assert ranked[0]["ranking_basis"] == "priority_impact_ttr"
    assert ranked[0]["priority_score"] > ranked[1]["priority_score"]
    return f"INC-LONG (TTR=25h, score={ranked[0]['priority_score']}) > INC-SHORT (TTR=4h, score={ranked[1]['priority_score']})"


def tc_04_tie_breaker_earlier_open_time_first(tmp_dir: Path) -> str:
    db_path = tmp_dir / "tc04.db"
    init_temp_db(db_path)
    db_manager.insert_new_incident(make_db_row("INC-LATE", "2026-11-21 10:00:00", "P2", 300, 12.0), db_path)
    db_manager.insert_new_incident(make_db_row("INC-EARLY", "2026-11-21 08:30:00", "P2", 300, 12.0), db_path)

    ranked = prediction_service.rank_in_backlog("INC-LATE", db_path)
    assert ranked[0]["ticket_id"] == "INC-EARLY"
    assert ranked[1]["ticket_id"] == "INC-LATE"
    assert ranked[0]["priority_score"] == ranked[1]["priority_score"]
    return f"Equal score ({ranked[0]['priority_score']}); INC-EARLY (08:30) ranked above INC-LATE (10:00)"


def tc_05_missing_ttr_fallback_basis(tmp_dir: Path) -> str:
    db_path = tmp_dir / "tc05.db"
    init_temp_db(db_path)
    db_manager.insert_new_incident(make_db_row("INC-NO-TTR", "2026-11-21 08:00:00", "P2", 100, None), db_path)
    db_manager.insert_new_incident(make_db_row("INC-WITH-TTR", "2026-11-21 09:00:00", "P2", 500, 15.0), db_path)

    ranked = prediction_service.rank_in_backlog("INC-WITH-TTR", db_path)
    assert all(r["ranking_basis"] == "priority_impact" for r in ranked)
    assert ranked[0]["ticket_id"] == "INC-WITH-TTR"
    return f"Fallback active: ranking_basis={ranked[0]['ranking_basis']}, top={ranked[0]['ticket_id']}"


def tc_06_end_to_end_create_and_sqlite_persistence(tmp_dir: Path) -> str:
    db_path = tmp_dir / "tc06_copy.db"
    used_real_copy = False
    if REAL_DB_PATH.exists():
        shutil.copy2(REAL_DB_PATH, db_path)
        used_real_copy = True
    else:
        init_temp_db(db_path)

    payload = {
        **sample_features(priority="P1", customers=99999),
        "ticket_id": "INC-TEST-E2E-001",
        "open_time": "2026-11-21 15:00:00",
        "status": "Open",
    }
    res = prediction_service.create_incident_and_rank(payload, db_path=db_path)

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        saved = conn.execute(
            "SELECT * FROM incidents WHERE ticket_id = ?",
            ("INC-TEST-E2E-001",),
        ).fetchone()

    assert saved is not None, "New incident was not persisted in SQLite"
    assert saved["status"] == "Open"
    assert saved["priority"] == "P1"
    assert math.isclose(saved["predicted_ttr_hours"], res["predicted_ttr_hours"], rel_tol=1e-6)
    assert res["rank"] == 1, f"Expected P1 with 99999 customers to be rank 1, got rank {res['rank']}"
    source_note = "copy of real itsm_backlog.db" if used_real_copy else "fresh temp db"
    return (
        f"Persisted in {source_note}; predicted_ttr={res['predicted_ttr_hours']:.2f}h, "
        f"rank={res['rank']}/{res['total_active_incidents']}"
    )


def tc_07_db_and_service_validation_guards(tmp_dir: Path) -> str:
    db_path = tmp_dir / "tc07.db"
    init_temp_db(db_path)
    base_row = make_db_row("INC-DUP", "2026-11-21 08:00:00", "P2", 100, 10.0)
    db_manager.insert_new_incident(base_row, db_path)

    # 1. Duplicate ticket_id -> sqlite3.IntegrityError
    try:
        db_manager.insert_new_incident(base_row, db_path)
        raise AssertionError("Duplicate ticket_id did not raise IntegrityError")
    except sqlite3.IntegrityError:
        pass

    # 2. Negative affected customers -> ValueError
    try:
        bad_neg = {**sample_features(customers=-5), "ticket_id": "INC-NEG", "open_time": "2026-11-21 09:00:00"}
        prediction_service.create_incident_and_rank(bad_neg, db_path=db_path)
        raise AssertionError("Negative customers did not raise ValueError")
    except ValueError:
        pass

    # 3. Invalid priority -> ValueError
    try:
        bad_pri = {**sample_features(priority="P5"), "ticket_id": "INC-P5", "open_time": "2026-11-21 09:00:00"}
        prediction_service.create_incident_and_rank(bad_pri, db_path=db_path)
        raise AssertionError("Invalid priority P5 did not raise ValueError")
    except ValueError:
        pass

    # 4. Resolved status on new backlog creation -> ValueError
    try:
        bad_status = {
            **sample_features(),
            "ticket_id": "INC-RES",
            "open_time": "2026-11-21 09:00:00",
            "status": "Resolved",
        }
        prediction_service.create_incident_and_rank(bad_status, db_path=db_path)
        raise AssertionError("Resolved status did not raise ValueError")
    except ValueError:
        pass

    return "All 4 invalid cases rejected (Duplicate ID, Negative Customers, Invalid Priority, Resolved Status)"


def tc_08_ttr_classification_and_shap_additivity(_tmp_dir: Path) -> str:
    assert prediction_service.classify_ttr_hours(11.99) == "Nhanh"
    assert prediction_service.classify_ttr_hours(12.0) == "Trung bình"
    assert prediction_service.classify_ttr_hours(24.0) == "Trung bình"
    assert prediction_service.classify_ttr_hours(24.01) == "Phức tạp"

    feats = sample_features(priority="P1", customers=1200)
    pred_ttr = prediction_service.predict_incident_ttr(feats)
    exp = explanation_service.explain_incident(feats, pred_ttr)
    assert exp["additivity_error_hours"] <= 0.001
    assert len(exp["contributions"]) == len(prediction_service.FEATURE_COLUMNS)
    return (
        f"Boundaries OK; SHAP additivity_error={exp['additivity_error_hours']:.6f}h "
        f"(pred={pred_ttr:.2f}h, base={exp['base_value_hours']:.2f}h)"
    )


def main() -> None:
    tests = [
        ("TC-ACC-01", "P1 always ranks above P2/P3/P4", tc_01_p1_always_tops_queue),
        ("TC-ACC-02", "Same priority: higher affected customers ranks higher", tc_02_same_priority_higher_customers_first),
        ("TC-ACC-03", "Same priority & customers: higher predicted TTR ranks higher", tc_03_same_priority_and_customers_higher_ttr_first),
        ("TC-ACC-04", "Tie-breaker: earlier open_time ranks higher", tc_04_tie_breaker_earlier_open_time_first),
        ("TC-ACC-05", "Edge case: missing TTR falls back to priority_impact", tc_05_missing_ttr_fallback_basis),
        ("TC-ACC-06", "End-to-end prediction, ranking, and SQLite persistence", tc_06_end_to_end_create_and_sqlite_persistence),
        ("TC-ACC-07", "DB & service validation guards for invalid inputs", tc_07_db_and_service_validation_guards),
        ("TC-ACC-08", "TTR label boundaries and TreeSHAP additivity check", tc_08_ttr_classification_and_shap_additivity),
    ]

    records = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_dir = Path(tmp)
        for tc_id, desc, fn in tests:
            try:
                actual = fn(tmp_dir)
                status = "PASS"
            except Exception as exc:
                actual = f"{type(exc).__name__}: {exc}"
                status = "FAIL"
            records.append(
                {
                    "Test Case ID": tc_id,
                    "Test Scenario": desc,
                    "Status": status,
                    "Actual Result / Evidence": actual,
                }
            )

    df = pd.DataFrame(records)
    print("\n" + "=" * 90)
    print("TASK-6: PRIORITY ACCURACY & DATABASE INTEGRITY TEST RESULTS")
    print("=" * 90)
    print(df.to_string(index=False))

    passed = int((df["Status"] == "PASS").sum())
    print(f"\nSummary: {passed}/{len(df)} test cases PASSED.")

    REPORT_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(REPORT_CSV_PATH, index=False, encoding="utf-8-sig")
    print(f"Saved CSV report: {REPORT_CSV_PATH}")

    try:
        df.to_excel(REPORT_XLSX_PATH, index=False)
        print(f"Saved Excel report: {REPORT_XLSX_PATH}")
    except ImportError:
        print("Note: openpyxl not installed; Excel export skipped (CSV report is ready).")


if __name__ == "__main__":
    main()