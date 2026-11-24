import math
import sqlite3
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import db_manager, explanation_service, prediction_service

REPORT_XLSX_PATH = ROOT / "docs" / "TASK1_TTR_Ranking_Test_Results.xlsx"
REPORT_CSV_PATH = ROOT / "docs" / "TASK1_TTR_Ranking_Test_Results.csv"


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



def tc_01_longest_ttr_tops_queue(tmp_dir: Path) -> str:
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

    ranked = prediction_service.rank_in_backlog(
        "INC-P1-NEW", db_path
    )

    order = [r["ticket_id"] for r in ranked]

    expected = [
        "INC-P4",
        "INC-P3",
        "INC-P2",
        "INC-P1-NEW",
    ]

    assert order == expected, f"Unexpected order: {order}"
    assert ranked[0]["predicted_ttr_hours"] == 50.0
    assert ranked[0]["rank"] == 1
    assert ranked[-1]["rank"] == 4
    assert all(r["ranking_basis"] == "ttr_desc" for r in ranked)

    return (
        f"Rank 1 = {ranked[0]['ticket_id']} (50h); "
        f"order={order}"
    )


def tc_02_equal_ttr_priority_first(tmp_dir: Path) -> str:
    db_path = tmp_dir / "tc02.db"
    init_temp_db(db_path)

    seed_rows = [
        make_db_row("INC-P4", "2026-11-21 06:00:00", "P4", 10000, 20.0),
        make_db_row("INC-P3", "2026-11-21 07:00:00", "P3", 5000, 20.0),
        make_db_row("INC-P2", "2026-11-21 08:00:00", "P2", 1000, 20.0),
        make_db_row("INC-P1", "2026-11-21 09:00:00", "P1", 10, 20.0),
    ]

    for row in seed_rows:
        db_manager.insert_new_incident(row, db_path)

    ranked = prediction_service.rank_in_backlog(
        "INC-P1", db_path
    )

    order = [r["priority"] for r in ranked]

    assert order == ["P1", "P2", "P3", "P4"]
    assert all(r["predicted_ttr_hours"] == 20.0 for r in ranked)
    assert ranked[0]["ticket_id"] == "INC-P1"

    return f"Equal TTR=20h; priority order={order}"


def tc_03_ttr_descending_order(tmp_dir: Path) -> str:
    db_path = tmp_dir / "tc03.db"
    init_temp_db(db_path)

    seed_rows = [
        make_db_row("INC-SHORT", "2026-11-21 08:00:00", "P2", 200, 4.0),
        make_db_row("INC-LONG", "2026-11-21 09:00:00", "P2", 200, 25.0),
        make_db_row("INC-MEDIUM", "2026-11-21 10:00:00", "P2", 200, 15.0),
        make_db_row("INC-ZERO", "2026-11-21 11:00:00", "P2", 200, 0.0),
    ]

    for row in seed_rows:
        db_manager.insert_new_incident(row, db_path)

    ranked = prediction_service.rank_in_backlog(
        "INC-LONG", db_path
    )

    values = [r["predicted_ttr_hours"] for r in ranked]

    assert values == [25.0, 15.0, 4.0, 0.0]
    assert ranked[0]["ticket_id"] == "INC-LONG"
    assert all(r["ranking_basis"] == "ttr_desc" for r in ranked)
    assert [r["rank"] for r in ranked] == [1, 2, 3, 4]
    assert [r["position"] for r in ranked] == [1, 2, 3, 4]

    return f"Descending TTR order={values}; ranks=1..4"


def tc_04_tie_breaker_earlier_open_time_first(tmp_dir: Path) -> str:
    db_path = tmp_dir / "tc04.db"
    init_temp_db(db_path)

    db_manager.insert_new_incident(
        make_db_row(
            "INC-LATE",
            "2026-11-21 10:00:00",
            "P2",
            99999,
            12.0,
        ),
        db_path,
    )

    db_manager.insert_new_incident(
        make_db_row(
            "INC-EARLY",
            "2026-11-21 08:30:00",
            "P2",
            10,
            12.0,
        ),
        db_path,
    )

    ranked = prediction_service.rank_in_backlog(
        "INC-LATE", db_path
    )

    assert ranked[0]["ticket_id"] == "INC-EARLY"
    assert ranked[1]["ticket_id"] == "INC-LATE"
    assert ranked[0]["predicted_ttr_hours"] == 12.0
    assert ranked[1]["predicted_ttr_hours"] == 12.0
    assert ranked[0]["priority"] == ranked[1]["priority"]

    return (
        "Equal TTR=12h and priority=P2; "
        "INC-EARLY (08:30) ranked above INC-LATE (10:00), "
        "regardless of customer count"
    )


def tc_05_missing_ttr_ranked_last(tmp_dir: Path) -> str:
    db_path = tmp_dir / "tc05.db"
    init_temp_db(db_path)

    seed_rows = [
        make_db_row("INC-NO-TTR", "2026-11-21 08:00:00", "P1", 99999, None),
        make_db_row("INC-WITH-TTR", "2026-11-21 09:00:00", "P4", 10, 15.0),
        make_db_row("INC-ZERO", "2026-11-21 10:00:00", "P4", 10, 0.0),
    ]

    for row in seed_rows:
        db_manager.insert_new_incident(row, db_path)

    ranked = prediction_service.rank_in_backlog(
        "INC-WITH-TTR", db_path
    )

    order = [r["ticket_id"] for r in ranked]

    assert order == [
        "INC-WITH-TTR",
        "INC-ZERO",
        "INC-NO-TTR",
    ]

    assert ranked[-1]["predicted_ttr_hours"] is None
    assert ranked[-1]["rank"] == 3
    assert all(r["ranking_basis"] == "ttr_desc" for r in ranked)

    return (
        f"Missing TTR ranked last; order={order}; "
        "zero TTR remains valid"
    )


def tc_06_end_to_end_create_and_sqlite_persistence(tmp_dir: Path) -> str:
    from contextlib import closing

    db_path = tmp_dir / "tc06.db"
    init_temp_db(db_path)

    # Obtain the expected prediction from the actual model.
    features = sample_features(
        priority="P1",
        customers=99999,
    )

    expected_ttr = prediction_service.predict_incident_ttr(
        features
    )

    assert math.isfinite(expected_ttr)
    assert expected_ttr >= 0

    # Controlled backlog: one longer ticket, one equal ticket,
    # one missing prediction and one resolved ticket.
    seed_rows = [
        make_db_row(
            "INC-LONG",
            "2026-11-21 08:00:00",
            "P4",
            10,
            expected_ttr + 10.0,
        ),
        make_db_row(
            "INC-EQUAL",
            "2026-11-21 09:00:00",
            "P2",
            100,
            expected_ttr,
        ),
        make_db_row(
            "INC-MISSING",
            "2026-11-21 10:00:00",
            "P1",
            100,
            None,
        ),
        make_db_row(
            "INC-RESOLVED",
            "2026-11-21 11:00:00",
            "P1",
            100,
            expected_ttr + 100.0,
            status="Resolved",
        ),
    ]

    for row in seed_rows:
        db_manager.insert_new_incident(row, db_path)

    payload = {
        **features,
        "ticket_id": "INC-TEST-E2E-001",
        "open_time": "2026-11-21 15:00:00",
        "status": "Open",
    }

    res = prediction_service.create_incident_and_rank(
        payload,
        db_path=db_path,
    )

    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row

        saved = conn.execute(
            "SELECT * FROM incidents WHERE ticket_id = ?",
            ("INC-TEST-E2E-001",),
        ).fetchone()

        total_db_rows = conn.execute(
            "SELECT COUNT(*) FROM incidents"
        ).fetchone()[0]

    assert saved is not None
    assert saved["status"] == "Open"
    assert saved["priority"] == "P1"

    assert math.isclose(
        saved["predicted_ttr_hours"],
        expected_ttr,
        rel_tol=1e-6,
        abs_tol=1e-6,
    )

    assert math.isclose(
        saved["predicted_ttr_hours"],
        res["predicted_ttr_hours"],
        rel_tol=1e-6,
        abs_tol=1e-6,
    )

    ranked = res["backlog"]

    order = [r["ticket_id"] for r in ranked]

    expected_order = [
        "INC-LONG",
        "INC-TEST-E2E-001",
        "INC-EQUAL",
        "INC-MISSING",
    ]

    assert order == expected_order, f"Unexpected order: {order}"
    assert res["rank"] == 2
    assert res["total_active_incidents"] == 4
    assert res["ranking_basis"] == "ttr_desc"
    assert res["priority_score"] is None
    assert total_db_rows == 5

    highlighted = [
        r["ticket_id"]
        for r in ranked
        if r["is_new_incident"]
    ]

    assert highlighted == ["INC-TEST-E2E-001"]

    return (
        f"Actual model prediction={res['predicted_ttr_hours']:.4f}h; "
        f"persisted in SQLite; rank={res['rank']}/4; "
        f"resolved excluded; order={order}"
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
        (
            "TC-ACC-01",
            "Longest TTR ranks first regardless of priority",
            tc_01_longest_ttr_tops_queue,
        ),
        (
            "TC-ACC-02",
            "Equal TTR: priority P1 to P4 breaks ties",
            tc_02_equal_ttr_priority_first,
        ),
        (
            "TC-ACC-03",
            "Predicted TTR descending order including zero",
            tc_03_ttr_descending_order,
        ),
        (
            "TC-ACC-04",
            "Equal TTR and priority: earlier open time first",
            tc_04_tie_breaker_earlier_open_time_first,
        ),
        (
            "TC-ACC-05",
            "Missing TTR ranks last; zero TTR is valid",
            tc_05_missing_ttr_ranked_last,
        ),
        (
            "TC-ACC-06",
            "Actual model prediction, TTR ranking and SQLite persistence",
            tc_06_end_to_end_create_and_sqlite_persistence,
        ),
        (
            "TC-ACC-07",
            "DB and service validation guards for invalid inputs",
            tc_07_db_and_service_validation_guards,
        ),
        (
            "TC-ACC-08",
            "TTR label boundaries and TreeSHAP additivity check",
            tc_08_ttr_classification_and_shap_additivity,
        ),
    ]

    records = []

    with tempfile.TemporaryDirectory() as tmp:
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
    print("TASK-1: TTR RANKING & DATABASE INTEGRITY TEST RESULTS")
    print("=" * 90)

    print(df.to_string(index=False))

    passed = int((df["Status"] == "PASS").sum())

    print(f"\nSummary: {passed}/{len(df)} test cases PASSED.")

    REPORT_CSV_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    df.to_csv(
        REPORT_CSV_PATH,
        index=False,
        encoding="utf-8-sig",
    )

    print(f"Saved CSV report: {REPORT_CSV_PATH}")

    df.to_excel(
        REPORT_XLSX_PATH,
        index=False,
    )

    print(f"Saved Excel report: {REPORT_XLSX_PATH}")

    if passed != len(df):
        print("FINAL RESULT: FAIL")
        raise SystemExit(1)

    print("FINAL RESULT: PASS")


if __name__ == "__main__":
    main()