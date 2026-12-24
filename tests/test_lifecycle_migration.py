import sqlite3
import pytest

from src.db_setup import apply_migrations, init_db
from src.db_manager import get_resolved_incidents


OLD_SCHEMA_SQL = """
CREATE TABLE incidents (
    ticket_id TEXT PRIMARY KEY NOT NULL,
    open_time TIMESTAMP NOT NULL,
    priority TEXT NOT NULL,
    incident_type TEXT,
    region TEXT,
    network_layer TEXT,
    affected_customers_est_at_open INTEGER,
    team_backlog_at_open INTEGER,
    status TEXT NOT NULL,
    predicted_ttr_hours REAL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


@pytest.fixture
def old_database(tmp_path):
    """Tạo database schema cũ chứa 30 ticket."""
    db_path = tmp_path / "legacy_incidents.db"

    with sqlite3.connect(db_path) as connection:
        connection.execute(OLD_SCHEMA_SQL)

        rows = []

        for number in range(1, 31):
            rows.append((
                f"INC-{number:03d}",
                f"2026-12-{(number % 28) + 1:02d} 08:00:00",
                f"P{((number - 1) % 4) + 1}",
                "Network",
                "Khanh Hoa",
                "Core",
                number * 10,
                number,
                "Open" if number % 2 else "In Progress",
                round(number * 1.25, 2),
            ))

        connection.executemany(
            """INSERT INTO incidents (
                ticket_id, open_time, priority, incident_type,
                region, network_layer,
                affected_customers_est_at_open,
                team_backlog_at_open, status,
                predicted_ttr_hours
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            rows,
        )

    return db_path


def _snapshot_incidents(db_path):
    with sqlite3.connect(db_path) as connection:
        return connection.execute(
            """SELECT ticket_id, status, predicted_ttr_hours
               FROM incidents ORDER BY ticket_id"""
        ).fetchall()


def test_mig_01_old_schema_has_30_active_tickets(old_database):
    with sqlite3.connect(old_database) as connection:
        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(incidents)"
            )
        }

        count = connection.execute(
            "SELECT COUNT(*) FROM incidents"
        ).fetchone()[0]

        active_count = connection.execute(
            """SELECT COUNT(*) FROM incidents
               WHERE status IN ('Open', 'In Progress')"""
        ).fetchone()[0]

    assert count == 30
    assert active_count == 30

    assert not (
        {"resolved_at", "actual_ttr_hours", "assigned_team"}
        & columns
    )


def test_mig_02_adds_three_columns_and_records_migration(old_database):
    init_db(old_database)

    with sqlite3.connect(old_database) as connection:
        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(incidents)"
            )
        }

        migrations = connection.execute(
            """SELECT version, name FROM schema_migrations
               ORDER BY version"""
        ).fetchall()

    assert {
        "resolved_at",
        "actual_ttr_hours",
        "assigned_team"
    } <= columns

    assert (2, "resolution_fields") in migrations


def test_mig_03_repeated_migration_is_idempotent(old_database):
    init_db(old_database)

    with sqlite3.connect(old_database) as connection:
        apply_migrations(connection)

    init_db(old_database)

    with sqlite3.connect(old_database) as connection:
        apply_migrations(connection)

        columns = [
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(incidents)"
            )
        ]

        versions = connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        ).fetchall()

    assert columns.count("resolved_at") == 1
    assert columns.count("actual_ttr_hours") == 1
    assert columns.count("assigned_team") == 1

    assert versions == [(1,), (2,)]


def test_mig_04_preserves_all_30_tickets_and_predictions(old_database):
    before = _snapshot_incidents(old_database)

    init_db(old_database)

    with sqlite3.connect(old_database) as connection:
        apply_migrations(connection)

    init_db(old_database)

    after = _snapshot_incidents(old_database)

    assert len(after) == 30
    assert after == before


def test_mig_05_resolved_incidents_sort_latest_first_and_null_last(
    old_database
):
    init_db(old_database)

    with sqlite3.connect(old_database) as connection:
        connection.executemany(
            """UPDATE incidents
               SET status = 'Resolved',
                   resolved_at = ?,
                   actual_ttr_hours = ?
               WHERE ticket_id = ?""",
            [
                ("2026-12-20 10:00:00", 2.0, "INC-001"),
                ("2026-12-22 10:00:00", 3.0, "INC-002"),
                (None, 4.0, "INC-003"),
            ],
        )

    resolved = get_resolved_incidents(old_database)

    ids = [row["ticket_id"] for row in resolved]

    assert ids[:3] == [
        "INC-002",
        "INC-001",
        "INC-003"
    ]


def test_mig_06_empty_or_non_resolved_tickets_are_not_returned(
    old_database
):
    init_db(old_database)

    resolved = get_resolved_incidents(old_database)

    assert resolved == []