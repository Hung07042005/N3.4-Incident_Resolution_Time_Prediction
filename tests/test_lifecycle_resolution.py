import pytest

from src.db_setup import init_db
from src.db_manager import (
    insert_new_incident,
    update_incident_status,
    get_resolved_incidents,
)
# Ngưỡng SLA theo Priority của dự án (đơn vị: giờ)
SLA_THRESHOLDS_HOURS = {
    "P1": 12,
    "P2": 24,
    "P3": 36,
    "P4": 48,
}


@pytest.fixture
def test_db(tmp_path):
    """Tạo database riêng để không ảnh hưởng dữ liệu thật."""
    db_path = tmp_path / "lifecycle_test.db"
    init_db(db_path)
    return db_path


def add_ticket(db_path, ticket_id, priority, prediction):
    insert_new_incident(
        {
            "ticket_id": ticket_id,
            "open_time": "2026-12-10 08:00:00",
            "priority": priority,
            "incident_type": "Network",
            "status": "In Progress",
            "predicted_ttr_hours": prediction,
        },
        db_path,
    )


def test_close_two_tickets_and_compare_prediction(test_db):
    """Đóng 2 ticket, kiểm tra actual TTR, sai số và SLA."""
    add_ticket(test_db, "INC-TEST-01", "P2", 8.0)
    add_ticket(test_db, "INC-TEST-02", "P1", 10.0)

    # Ticket 1: xử lý 6,5 giờ.
    assert update_incident_status(
        "INC-TEST-01",
        "Resolved",
        db_path=test_db,
        resolved_at="2026-12-10 14:30:00",
    )

    # Ticket 2: xử lý 16 giờ.
    assert update_incident_status(
        "INC-TEST-02",
        "Resolved",
        db_path=test_db,
        resolved_at="2026-12-11 00:00:00",
    )

    rows = get_resolved_incidents(test_db)
    by_id = {row["ticket_id"]: row for row in rows}

    ticket_1 = by_id["INC-TEST-01"]
    ticket_2 = by_id["INC-TEST-02"]

    assert ticket_1["status"] == "Resolved"
    assert ticket_1["actual_ttr_hours"] == 6.5
    assert ticket_1["predicted_ttr_hours"] == 8.0

    assert ticket_2["status"] == "Resolved"
    assert ticket_2["actual_ttr_hours"] == 16.0
    assert ticket_2["predicted_ttr_hours"] == 10.0

    # Đối chiếu sai số tuyệt đối giữa dự đoán và thực tế.
    error_1 = abs(ticket_1["predicted_ttr_hours"] - ticket_1["actual_ttr_hours"])
    error_2 = abs(ticket_2["predicted_ttr_hours"] - ticket_2["actual_ttr_hours"])

    assert error_1 == 1.5
    assert error_2 == 6.0

    # SLA: thời gian thực tế không vượt ngưỡng thì đạt SLA.
    assert ticket_1["actual_ttr_hours"] <= SLA_THRESHOLDS_HOURS["P2"]
    assert ticket_2["actual_ttr_hours"] > SLA_THRESHOLDS_HOURS["P1"]


def test_no_resolved_ticket_returns_empty_list(test_db):
    """Chưa có ticket Resolved thì trả về danh sách rỗng."""
    add_ticket(test_db, "INC-TEST-03", "P3", 12.0)

    rows = get_resolved_incidents(test_db)

    assert rows == []


def test_missing_prediction_does_not_prevent_resolution(test_db):
    """Ticket thiếu prediction vẫn được đóng và tính actual TTR."""
    add_ticket(test_db, "INC-TEST-04", "P3", None)

    assert update_incident_status(
        "INC-TEST-04",
        "Resolved",
        db_path=test_db,
        resolved_at="2026-12-10 09:00:00",
    )

    rows = get_resolved_incidents(test_db)
    ticket = next(row for row in rows if row["ticket_id"] == "INC-TEST-04")

    assert ticket["actual_ttr_hours"] == 1.0
    assert ticket["predicted_ttr_hours"] is None


def test_cannot_resolve_before_open_time(test_db):
    """Không cho phép thời điểm hoàn tất sớm hơn thời điểm mở ticket."""
    add_ticket(test_db, "INC-TEST-05", "P2", 5.0)

    with pytest.raises(ValueError):
        update_incident_status(
            "INC-TEST-05",
            "Resolved",
            db_path=test_db,
            resolved_at="2026-12-10 07:00:00",
        )

    assert get_resolved_incidents(test_db) == []