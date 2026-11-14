"""Nam's TASK-2: create the SQLite schema and seed explicitly active tickets.

Run ``python src/db_setup.py --init-only`` to create the database, or run
``python src/db_setup.py`` to seed data/N34_Test_Set.csv using its status column.
Use --as-of only for historical CSV files WITHOUT a status column.
Source CSV files are never modified.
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
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""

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


def init_db(db_path=None):
    """Create the parent directory and table; preserve any existing data.

    Return the database Path. Existing tables are not migrated or replaced.
    """
    path = _repo_path(db_path, DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as connection:
        with connection:
            connection.execute(CREATE_TABLE_SQL)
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


def seed_active_tickets(csv_path=None, db_path=None, *, as_of=None):
    """Seed explicit Open/In Progress rows without updating existing IDs.

    Return counters: read, inserted, skipped, inactive, invalid, duplicates,
    and invalid_reasons. Invalid rows are skipped; unexpected database errors
    roll back all inserts from this invocation. Missing/ambiguous headers fail
    before any inserts. With as_of, simulate Open from the historical interval
    open_time <= as_of < resolved_at (blank resolved_at means unresolved).
    Use a separate database for each snapshot; existing IDs are never updated.
    """
    source = _repo_path(csv_path, DEFAULT_CSV_PATH)
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        headers = reader.fieldnames or []
        rows = list(reader)

    snapshot = None
    required = set(REQUIRED_FIELDS)
    if as_of is not None:
        try:
            snapshot = datetime.strptime(as_of, "%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError) as exc:
            raise ValueError("as_of must use YYYY-MM-DD HH:MM:SS") from exc
        if "status" in headers:
            raise ValueError("as_of requires a historical CSV without status")
        required = (required - {"status"}) | {"resolved_at"}
    missing = sorted(required - set(headers))
    if missing or len(headers) != len(set(headers)):
        problem = "missing columns: " + ", ".join(missing) if missing else "duplicate headers"
        raise ValueError(
            f"CSV rejected ({problem}). Read={len(rows)}, inserted=0, "
            f"skipped={len(rows)}. Supply explicit status values or use "
            "--as-of for a simulated historical backlog."
        )

    stats = dict(read=len(rows), inserted=0, skipped=0, inactive=0, invalid=0, duplicates=0, future=0)
    reasons = Counter()
    path = init_db(db_path)
    with closing(sqlite3.connect(path, timeout=10)) as connection:
        with connection:
            connection.execute("CREATE TABLE IF NOT EXISTS seed_context (id INTEGER PRIMARY KEY CHECK(id=1), source TEXT NOT NULL, as_of TEXT NOT NULL)")
            context = connection.execute("SELECT source, as_of FROM seed_context WHERE id=1").fetchone()
            if snapshot is not None:
                expected = (str(source.resolve()), snapshot.isoformat(sep=" "))
                if context is not None and context != expected:
                    raise ValueError("Use a separate database for a different source or snapshot")
                if context is None:
                    if connection.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]:
                        raise ValueError("Snapshot requires an empty database or matching seed_context")
                    connection.execute("INSERT INTO seed_context VALUES (1, ?, ?)", expected)
            elif context is not None:
                raise ValueError("Historical snapshot database requires its original as_of")
            for row in rows:
                if None in row or any(value is None for value in row.values()):
                    stats["invalid"] += 1
                    reasons["malformed_row"] += 1
                    continue
                if snapshot is not None:
                    try:
                        opened = datetime.strptime(row["open_time"].strip(), "%Y-%m-%d %H:%M:%S")
                        raw_resolved = row["resolved_at"].strip()
                        resolved = datetime.strptime(raw_resolved, "%Y-%m-%d %H:%M:%S") if raw_resolved else None
                        if resolved is not None and resolved < opened:
                            raise ValueError("resolution precedes opening")
                    except ValueError:
                        stats["invalid"] += 1
                        reasons["invalid_history_time"] += 1
                        continue
                    if opened > snapshot:
                        stats["future"] += 1
                        continue
                    if resolved is not None and resolved <= snapshot:
                        stats["inactive"] += 1
                        continue
                    row = dict(row, status="Open")
                status = (row.get("status") or "").strip()
                if status in {"Resolved", "Closed"}:
                    stats["inactive"] += 1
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
        f"duplicates={stats['duplicates']}, future={stats['future']})."
    )
    if reasons:
        print(f"Invalid row reasons: {dict(reasons)}")
    if rows and stats["inactive"] == len(rows):
        print("No active tickets in the supplied data at this snapshot.")
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", help="SQLite path (relative paths use the repository root)")
    parser.add_argument("--csv", help="CSV path with an explicit status column")
    parser.add_argument("--as-of", help="Simulate backlog at YYYY-MM-DD HH:MM:SS from historical CSV")
    parser.add_argument("--init-only", action="store_true", help="Create the schema without seeding")
    args = parser.parse_args()
    try:
        path = init_db(args.db)
        print(f"Database ready: {path}")
        if not args.init_only:
            seed_active_tickets(args.csv, args.db, as_of=args.as_of)
    except (OSError, ValueError, csv.Error, sqlite3.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
