"""Nam's TASK-2: create the SQLite schema and seed explicitly active tickets.

Run ``python src/db_setup.py --init-only`` to create the database, or run
``python src/db_setup.py`` to seed data/N34_Test_Set.csv using its status column.
The source status column is authoritative; timestamps do not override it.
Source CSV files are never modified.

``init_db`` applies pending schema migrations and preserves existing rows.
"""

import argparse
import csv
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = REPO_ROOT / "data" / "itsm_backlog.db"
DEFAULT_CSV_PATH = REPO_ROOT / "data" / "N34_Test_Set.csv"
ACTIVE_STATUSES = {"Open", "In Progress"}
PRIORITIES = {"P1", "P2", "P3", "P4"}
REQUIRED_FIELDS = ("ticket_id", "open_time", "priority", "status")
TEXT_FIELDS = ("incident_type", "region", "network_layer")
INTEGER_FIELDS = ("affected_customers_est_at_open", "team_backlog_at_open")

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS incidents (
    ticket_id TEXT PRIMARY KEY NOT NULL CHECK (length(trim(ticket_id)) > 0),
    open_time TIMESTAMP NOT NULL CHECK (length(trim(open_time)) > 0),
    priority TEXT NOT NULL CHECK (priority IN ('P1', 'P2', 'P3', 'P4')),
    incident_type TEXT,
    region TEXT,
    network_layer TEXT,
    affected_customers_est_at_open INTEGER CHECK (
        affected_customers_est_at_open IS NULL OR
        (typeof(affected_customers_est_at_open) = 'integer'
         AND affected_customers_est_at_open >= 0)
    ),
    team_backlog_at_open INTEGER CHECK (
        team_backlog_at_open IS NULL OR
        (typeof(team_backlog_at_open) = 'integer' AND team_backlog_at_open >= 0)
    ),
    status TEXT NOT NULL CHECK (status IN ('Open', 'In Progress', 'Resolved')),
    predicted_ttr_hours REAL CHECK (
        predicted_ttr_hours IS NULL OR
        (typeof(predicted_ttr_hours) IN ('integer', 'real')
         AND predicted_ttr_hours >= 0)
    ),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TEXT,
    actual_ttr_hours REAL,
    assigned_team TEXT
)
"""

CREATE_MIGRATIONS_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""

_RESOLUTION_COLUMNS = (
    ("resolved_at", "TEXT"),
    ("actual_ttr_hours", "REAL"),
    ("assigned_team", "TEXT"),
)

# A duplicate ID is the only conflict ignored. Other SQL errors roll back the seed.
INSERT_SQL = """
INSERT INTO incidents (
    ticket_id, open_time, priority, incident_type, region, network_layer,
    affected_customers_est_at_open, team_backlog_at_open, status,
    predicted_ttr_hours
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(ticket_id) DO NOTHING
"""


def _repo_path(value, default: Path) -> Path:
    """Resolve default and relative paths against the repository, not the cwd."""
    if value is None:
        return default
    path = Path(value).expanduser()
    return path if path.is_absolute() else REPO_ROOT / path


def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    return {row[1] for row in rows}


def _apply_baseline(connection: sqlite3.Connection) -> None:
    connection.execute(CREATE_TABLE_SQL)


def _apply_resolution_fields(connection: sqlite3.Connection) -> None:
    existing = _table_columns(connection, "incidents")
    for name, column_type in _RESOLUTION_COLUMNS:
        if name not in existing:
            connection.execute(f"ALTER TABLE incidents ADD COLUMN {name} {column_type}")


MIGRATIONS = (
    (1, "baseline_incidents", _apply_baseline),
    (2, "resolution_fields", _apply_resolution_fields),
)
SCHEMA_VERSION = MIGRATIONS[-1][0]


def migrate_schema(connection: sqlite3.Connection) -> None:
    """Apply missing schema versions. The caller owns the transaction."""
    connection.execute(CREATE_MIGRATIONS_SQL)
    applied = {row[0] for row in connection.execute("SELECT version FROM schema_migrations")}
    for version, name, upgrade in MIGRATIONS:
        if version in applied:
            continue
        upgrade(connection)
        connection.execute(
            "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
            (version, name),
        )


def apply_migrations(connection: sqlite3.Connection) -> None:
    """Run pending migrations in one immediate transaction.

    The connection must not already be inside a transaction. Existing incident
    rows are kept. Each step is skipped when its version is already recorded,
    and new columns are added only when ``PRAGMA table_info`` shows they are absent.
    """
    connection.isolation_level = None
    connection.execute("BEGIN IMMEDIATE")
    try:
        migrate_schema(connection)
    except Exception:
        connection.execute("ROLLBACK")
        raise
    else:
        connection.execute("COMMIT")


def init_db(db_path=None):
    """Create the parent directory, ensure the schema, and preserve existing rows.

    Return the database Path. Pending migrations add nullable columns in place.
    """
    path = _repo_path(db_path, DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as connection:
        apply_migrations(connection)
    return path


def _validated_values(row: dict) -> tuple:
    """Validate one active row and map only the agreed source columns."""
    if any(not (row.get(field) or "").strip() for field in REQUIRED_FIELDS):
        raise ValueError("missing_required_value")
    if row["priority"].strip() not in PRIORITIES:
        raise ValueError("invalid_priority")
    if row["status"].strip() not in ACTIVE_STATUSES:
        raise ValueError("invalid_status")

    # CSV has no timezone metadata. Preserve its wall-clock time without conversion.
    try:
        open_time = datetime.strptime(row["open_time"].strip(), "%Y-%m-%d %H:%M:%S")
    except ValueError as exc:
        raise ValueError("invalid_open_time") from exc

    numbers = []
    for field in INTEGER_FIELDS:
        raw = (row.get(field) or "").strip()
        if not raw:
            numbers.append(None)
            continue
        try:
            value = int(raw)
        except ValueError as exc:
            raise ValueError("invalid_" + field) from exc
        if not 0 <= value <= 2**63 - 1:
            raise ValueError("invalid_" + field)
        numbers.append(value)

    return (
        row["ticket_id"].strip(),
        open_time.isoformat(sep=" "),
        row["priority"].strip(),
        *((row.get(field) or "").strip() or None for field in TEXT_FIELDS),
        *numbers,
        row["status"].strip(),
        None,  # No model is called here; never copy target_ttr_hours or a CSV forecast.
    )


def seed_active_tickets(csv_path=None, db_path=None):
    """Read the source without inventing statuses or modifying existing IDs.

    The CSV status column is authoritative. Only Open/In Progress are seeded.
    Blank statuses are counted separately and never inferred from timestamps.
    Unexpected SQL errors roll back the invocation.
    """
    source = _repo_path(csv_path, DEFAULT_CSV_PATH)
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        headers = reader.fieldnames or []
        rows = list(reader)

    required = set(REQUIRED_FIELDS)
    missing = sorted(required - set(headers))
    if missing or len(headers) != len(set(headers)):
        problem = "missing columns: " + ", ".join(missing) if missing else "duplicate headers"
        raise ValueError(
            f"CSV rejected ({problem}). Read={len(rows)}, inserted=0, "
            f"skipped={len(rows)}. Supply an explicit status column."
        )

    stats = dict(read=len(rows), inserted=0, skipped=0, inactive=0, invalid=0, duplicates=0, unknown_status=0)
    reasons = Counter()
    path = init_db(db_path)
    with closing(sqlite3.connect(path, timeout=10)) as connection:
        with connection:
            for row in rows:
                if None in row or any(value is None for value in row.values()):
                    stats["invalid"] += 1
                    reasons["malformed_row"] += 1
                    continue
                status = (row.get("status") or "").strip()
                if status in {"Resolved", "Closed"}:
                    stats["inactive"] += 1
                    continue
                if not status:
                    stats["unknown_status"] += 1
                    continue
                try:
                    values = _validated_values(row)
                except ValueError as exc:
                    stats["invalid"] += 1
                    reasons[str(exc)] += 1
                    continue
                cursor = connection.execute(INSERT_SQL, values)
                if cursor.rowcount == 1:
                    stats["inserted"] += 1
                else:
                    stats["duplicates"] += 1

    stats["skipped"] = stats["read"] - stats["inserted"]
    stats["invalid_reasons"] = dict(reasons)
    print(
        f"Read={stats['read']}, inserted={stats['inserted']}, skipped={stats['skipped']} "
        f"(inactive={stats['inactive']}, invalid={stats['invalid']}, "
        f"duplicates={stats['duplicates']}, unknown_status={stats['unknown_status']})."
    )
    if reasons:
        print(f"Invalid row reasons: {dict(reasons)}")
    if rows and stats["inactive"] == len(rows):
        print("No active tickets: all input statuses are Resolved/Closed.")
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", help="SQLite path (relative paths use the repository root)")
    parser.add_argument("--csv", help="CSV path with an explicit status column")
    parser.add_argument("--init-only", action="store_true", help="Create the schema without seeding")
    args = parser.parse_args()
    try:
        path = init_db(args.db)
        print(f"Database ready: {path}")
        if not args.init_only:
            seed_active_tickets(args.csv, args.db)
    except (OSError, ValueError, csv.Error, sqlite3.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
