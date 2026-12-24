import sqlite3

from dashboard.history_view import (
    calculate_history_metrics,
    load_resolved_history,
)

import pytest

from dashboard.history_view import calculate_history_metrics


def test_history_calculates_mae_correctly():
    """MAE phải bằng trung bình sai số tuyệt đối."""

    rows = [
        {
            "ticket_id": "INC-001",
            "priority": "P1",
            "status": "Resolved",
            "predicted_ttr_hours": 5.0,
            "actual_ttr_hours": 7.0,
        },
        {
            "ticket_id": "INC-002",
            "priority": "P2",
            "status": "Resolved",
            "predicted_ttr_hours": 10.0,
            "actual_ttr_hours": 8.0,
        },
    ]

    result = calculate_history_metrics(rows)

    assert result["closed_count"] == 2
    assert result["mae"] == 2.0
    assert result["mae_sample_count"] == 2


def test_history_calculates_sla_rate_correctly():
    """Một ticket đạt và một ticket trễ SLA."""

    rows = [
        {
            "ticket_id": "INC-003",
            "priority": "P1",
            "status": "Resolved",
            "predicted_ttr_hours": 5.0,
            "actual_ttr_hours": 10.0,
        },
        {
            "ticket_id": "INC-004",
            "priority": "P2",
            "status": "Resolved",
            "predicted_ttr_hours": 20.0,
            "actual_ttr_hours": 30.0,
        },
    ]

    result = calculate_history_metrics(rows)

    assert result["sla_rate"] == 50.0
    assert result["sla_sample_count"] == 2
    assert result["history"][0]["Đạt/Trễ SLA"] == "Đạt SLA"
    assert result["history"][1]["Đạt/Trễ SLA"] == "Trễ SLA"


def test_history_excludes_non_resolved_tickets():
    """Ticket chưa đóng không được tính vào lịch sử."""

    rows = [
        {
            "ticket_id": "INC-005",
            "priority": "P1",
            "status": "Resolved",
            "predicted_ttr_hours": 4.0,
            "actual_ttr_hours": 6.0,
        },
        {
            "ticket_id": "INC-006",
            "priority": "P1",
            "status": "Open",
            "predicted_ttr_hours": 4.0,
            "actual_ttr_hours": 6.0,
        },
    ]

    result = calculate_history_metrics(rows)

    assert result["closed_count"] == 1
    assert len(result["history"]) == 1
    assert result["history"][0]["Mã sự cố"] == "INC-005"


def test_history_handles_missing_prediction():
    """Thiếu TTR dự báo không được gây lỗi tính MAE."""

    rows = [
        {
            "ticket_id": "INC-007",
            "priority": "P1",
            "status": "Resolved",
            "predicted_ttr_hours": None,
            "actual_ttr_hours": 5.0,
        },
    ]

    result = calculate_history_metrics(rows)

    assert result["closed_count"] == 1
    assert result["mae"] is None
    assert result["mae_sample_count"] == 0
    assert result["sla_rate"] == 100.0
    assert result["history"][0]["Độ lệch (h)"] is None

def test_history_handles_empty_data():
    """Không có ticket phải trả về kết quả hợp lệ."""

    result = calculate_history_metrics([])

    assert result["closed_count"] == 0
    assert result["mae"] is None
    assert result["mae_sample_count"] == 0
    assert result["sla_rate"] is None
    assert result["sla_sample_count"] == 0
    assert result["history"] == []


def test_history_handles_missing_actual_ttr():
    """Thiếu TTR thực tế không được gây lỗi MAE và SLA."""

    rows = [{
        "ticket_id": "INC-008",
        "priority": "P1",
        "status": "Resolved",
        "predicted_ttr_hours": 5.0,
        "actual_ttr_hours": None,
    }]

    result = calculate_history_metrics(rows)

    assert result["closed_count"] == 1
    assert result["mae"] is None
    assert result["sla_rate"] is None
    assert result["history"][0]["Đạt/Trễ SLA"] == "Chưa đủ dữ liệu"


@pytest.mark.parametrize(
    "priority, threshold",
    [
        ("P1", 12),
        ("P2", 24),
        ("P3", 36),
        ("P4", 48),
    ],
)
def test_history_sla_accepts_exact_threshold(priority, threshold):
    """Ticket đúng ngưỡng SLA vẫn được tính là đạt."""

    rows = [{
        "ticket_id": "INC-009",
        "priority": priority,
        "status": "Resolved",
        "predicted_ttr_hours": 5.0,
        "actual_ttr_hours": float(threshold),
    }]

    result = calculate_history_metrics(rows)

    assert result["sla_rate"] == 100.0
    assert result["history"][0]["Đạt/Trễ SLA"] == "Đạt SLA"


def test_history_handles_invalid_numeric_values():
    """Giá trị âm hoặc NaN không được đưa vào MAE/SLA."""

    rows = [{
        "ticket_id": "INC-010",
        "priority": "P1",
        "status": "Resolved",
        "predicted_ttr_hours": float("nan"),
        "actual_ttr_hours": -1.0,
    }]

    result = calculate_history_metrics(rows)

    assert result["closed_count"] == 1
    assert result["mae"] is None
    assert result["sla_rate"] is None
    assert result["history"][0]["Độ lệch (h)"] is None

def create_history_test_db(db_path):
    """Tạo SQLite riêng để kiểm thử lịch sử."""

    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE incidents (
                ticket_id TEXT PRIMARY KEY,
                priority TEXT,
                status TEXT,
                predicted_ttr_hours REAL,
                resolved_at TEXT,
                actual_ttr_hours REAL
            )
        """)

        conn.executemany("""
            INSERT INTO incidents (
                ticket_id, priority, status,
                predicted_ttr_hours, resolved_at,
                actual_ttr_hours
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, [
            ("INC-101", "P1", "Resolved", 5, "2026-12-20 10:00:00", 6),
            ("INC-102", "P2", "Resolved", 8, "2026-12-22 10:00:00", 9),
            ("INC-103", "P3", "Open", 4, None, None),
            ("INC-104", "P1", "Resolved", 3, None, 4),
        ])

def test_sqlite_history_only_loads_resolved_tickets(tmp_path):
    db_path = tmp_path / "history_test.db"
    create_history_test_db(db_path)

    rows = load_resolved_history(db_path=db_path)

    assert len(rows) == 3

    assert {row["ticket_id"] for row in rows} == {
        "INC-101", "INC-102", "INC-104"
    }

    assert all(
        "status" not in row for row in rows
    )

def test_sqlite_history_sorts_latest_first_and_null_last(tmp_path):
    db_path = tmp_path / "history_sort.db"
    create_history_test_db(db_path)

    rows = load_resolved_history(db_path=db_path)

    ticket_ids = [row["ticket_id"] for row in rows]

    assert ticket_ids == ["INC-102", "INC-101", "INC-104"]


def test_sqlite_history_does_not_modify_database(tmp_path):
    db_path = tmp_path / "history_readonly.db"
    create_history_test_db(db_path)

    with sqlite3.connect(db_path) as conn:
        before = conn.execute(
            "SELECT COUNT(*) FROM incidents"
        ).fetchone()[0]

    load_resolved_history(db_path=db_path)

    with sqlite3.connect(db_path) as conn:
        after = conn.execute(
            "SELECT COUNT(*) FROM incidents"
        ).fetchone()[0]

    assert before == after == 4
