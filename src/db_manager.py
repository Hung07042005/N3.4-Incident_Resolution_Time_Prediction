"""TASK-2: incident insertion and active-backlog queries.

Designed to integrate with Nam's src/db_setup.py. No database is created on import.
Run `python src/db_manager.py` after db_setup.py is available for integrated init/seed.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / 'data' / 'itsm_backlog.db'
ALLOWED_STATUS = {'Open', 'In Progress', 'Resolved'}
ALLOWED_PRIORITY = {'P1', 'P2', 'P3', 'P4'}
ALLOWED_TEAMS = (
    'Đội Mạng lõi',
    'Đội Truyền dẫn',
    'Đội Truy nhập',
    'Đội Phần mềm',
    'Đội Hiện trường',
)
TEAM_DESCRIPTIONS = {
    'Đội Mạng lõi': 'Core network, routing và sự cố ảnh hưởng diện rộng.',
    'Đội Truyền dẫn': 'Cáp quang, DWDM/MW và thiết bị truyền dẫn giữa các nút.',
    'Đội Truy nhập': 'FTTH, OLT/ONT, BRAS và tuyến thuê bao.',
    'Đội Phần mềm': 'Ứng dụng, OSS/BSS, API và cấu hình dịch vụ.',
    'Đội Hiện trường': 'Điều phối kỹ thuật viên xử lý trực tiếp tại trạm/tuyến.',
}
INSERT_COLUMNS = (
    'ticket_id', 'open_time', 'priority', 'incident_type', 'region',
    'network_layer', 'affected_customers_est_at_open', 'team_backlog_at_open',
    'status', 'predicted_ttr_hours',
)
REQUIRED = ('ticket_id', 'open_time')


def _db_path(db_path=None) -> Path:
    return Path(db_path) if db_path is not None else DEFAULT_DB_PATH


def _valid_time(value: Any, field: str = 'open_time') -> str:
    if isinstance(value, datetime):
        return value.isoformat(sep=' ', timespec='seconds')
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field} must be a non-empty ISO timestamp')
    try:
        datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError(f'{field} must be an ISO timestamp') from exc
    return value.strip()


def _as_datetime(value: str, field: str) -> datetime:
    try:
        return datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    except (AttributeError, ValueError) as exc:
        raise ValueError(f'{field} must be an ISO timestamp') from exc


def _actual_ttr_hours(open_time: str, resolved_at: str) -> float:
    opened = _as_datetime(open_time, 'open_time')
    resolved = _as_datetime(resolved_at, 'resolved_at')
    if (opened.tzinfo is None) != (resolved.tzinfo is None):
        raise ValueError('resolved_at timezone must match open_time')
    if resolved < opened:
        raise ValueError('resolved_at must be greater than or equal to open_time')
    return round((resolved - opened).total_seconds() / 3600, 4)


def _current_time_for_open_time(open_time: str) -> str:
    opened = _as_datetime(open_time, 'open_time')
    return datetime.now(tz=opened.tzinfo).isoformat(sep=' ', timespec='seconds')


def _migrate_if_present(path: Path) -> None:
    """Upgrade an existing database before reading or writing resolution fields."""
    if not path.is_file():
        return
    if __package__:
        from .db_setup import apply_migrations
    else:
        from db_setup import apply_migrations
    with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=10)) as connection:
        apply_migrations(connection)


def insert_new_incident(incident: dict, db_path=None) -> None:
    """Insert one incident; duplicate ticket_id raises sqlite3.IntegrityError.

    Required: ticket_id, open_time. Defaults: status='Open', prediction=None.
    Optional fields are NULL when absent. No actual TTR is used.
    Database/schema must already exist (created by db_setup.init_db()).
    """
    if not isinstance(incident, dict):
        raise TypeError('incident must be a dict')
    for name in REQUIRED:
        if name not in incident or incident[name] is None or not str(incident[name]).strip():
            raise ValueError(f'{name} is required')
    payload = {col: incident.get(col) for col in INSERT_COLUMNS}
    payload['ticket_id'] = str(payload['ticket_id']).strip()
    payload['open_time'] = _valid_time(payload['open_time'])
    payload['status'] = incident.get('status', 'Open')
    if payload['status'] not in ALLOWED_STATUS:
        raise ValueError('status must be Open, In Progress, or Resolved')
    if payload['priority'] is not None and payload['priority'] not in ALLOWED_PRIORITY:
        raise ValueError('priority must be P1, P2, P3, or P4')
    for field in ('affected_customers_est_at_open', 'team_backlog_at_open'):
        value = payload[field]
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
            raise ValueError(f'{field} must be a non-negative integer')
    prediction = payload['predicted_ttr_hours']
    if prediction is not None:
        if isinstance(prediction, bool) or not isinstance(prediction, (int, float)) or not (0 <= prediction < float('inf')):
            raise ValueError('predicted_ttr_hours must be a finite non-negative number or None')
    columns = ', '.join(INSERT_COLUMNS)
    placeholders = ', '.join('?' for _ in INSERT_COLUMNS)
    with closing(sqlite3.connect(_db_path(db_path))) as connection, connection:
        connection.execute(
            f'INSERT INTO incidents ({columns}) VALUES ({placeholders})',
            tuple(payload[col] for col in INSERT_COLUMNS),
        )


def get_active_incidents(db_path=None) -> list[dict]:
    """Return Open/In Progress tickets ordered by open_time then ticket_id."""
    with closing(sqlite3.connect(_db_path(db_path))) as connection, connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT * FROM incidents WHERE status IN ('Open', 'In Progress') "
            'ORDER BY open_time ASC, ticket_id ASC'
        ).fetchall()
        return [dict(row) for row in rows]


def get_resolved_incidents(db_path=None) -> list[dict]:
    """Return Resolved tickets, latest resolution time first.

    Tickets without resolved_at sort after those with a timestamp.
    Equal resolution times break by open_time, then ticket_id.
    """
    path = _db_path(db_path)
    _migrate_if_present(path)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT * FROM incidents
            WHERE status = 'Resolved'
            ORDER BY resolved_at IS NULL, resolved_at DESC, open_time ASC, ticket_id ASC
            """
        ).fetchall()
        return [dict(row) for row in rows]


def update_incident_prediction(
    ticket_id: str,
    predicted_ttr_hours: float,
    db_path=None,
) -> bool:
    """Update a missing TTR prediction for an active incident.

    Existing predictions and resolved incidents are never overwritten.
    Return True if one incident was updated, otherwise False.
    """
    if not isinstance(ticket_id, str) or not ticket_id.strip():
        raise ValueError('ticket_id must be a non-empty string')

    if (
        isinstance(predicted_ttr_hours, bool)
        or not isinstance(predicted_ttr_hours, (int, float))
        or not (0 <= predicted_ttr_hours < float('inf'))
    ):
        raise ValueError(
            'predicted_ttr_hours must be a finite non-negative number'
        )

    path = _db_path(db_path).resolve()

    if not path.is_file():
        raise FileNotFoundError(f'Database not found: {path}')

    with closing(
        sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)
    ) as connection, connection:
        cursor = connection.execute(
            """
            UPDATE incidents
            SET predicted_ttr_hours = ?
            WHERE ticket_id = ?
              AND status IN ('Open', 'In Progress')
              AND predicted_ttr_hours IS NULL
            """,
            (float(predicted_ttr_hours), ticket_id.strip()),
        )

        return cursor.rowcount == 1


def update_incident_status(
    ticket_id: str,
    new_status: str,
    db_path=None,
    *,
    resolved_at: str | None = None,
    assigned_team: str | None = None,
) -> bool:
    """Update the status of an existing incident.

    Allowed statuses: Open, In Progress, Resolved.

    ``resolved_at`` may provide the source event time when closing to Resolved.
    If omitted on a transition from an active status, the current time is used.
    The value must be at or after open_time; actual_ttr_hours is calculated from
    the elapsed time and rounded to 4 decimal places. Repeated updates to an
    already resolved ticket do not change its stored resolution fields.

    Historical tickets already marked Resolved are not backfilled with a
    fabricated resolution time.

    ``assigned_team`` is an optional non-empty team label. Omitting it leaves
    the stored team unchanged.

    Return True if the ticket exists and the update succeeds,
    including when the requested status is already assigned.

    Return False if the ticket does not exist.

    Raise ValueError for invalid ticket IDs, statuses, or resolution times.
    Raise FileNotFoundError if the database does not exist.

    Predictions, incident features, and open_time are preserved. Reopening a
    ticket updates status only, so a previous resolution timestamp stays on the row.
    """
    if not isinstance(ticket_id, str) or not ticket_id.strip():
        raise ValueError(
            'ticket_id must be a non-empty string'
        )

    if (
        not isinstance(new_status, str)
        or new_status not in ALLOWED_STATUS
    ):
        raise ValueError(
            'new_status must be Open, In Progress, or Resolved'
        )

    resolved_value = None
    if resolved_at is not None:
        if new_status != 'Resolved':
            raise ValueError('resolved_at is only valid when new_status is Resolved')
        resolved_value = _valid_time(resolved_at, 'resolved_at')

    team_value = None
    if assigned_team is not None:
        if not isinstance(assigned_team, str) or not assigned_team.strip():
            raise ValueError('assigned_team must be a non-empty string')
        team_value = assigned_team.strip()

    path = _db_path(db_path).resolve()

    if not path.is_file():
        raise FileNotFoundError(
            f'Database not found: {path}'
        )

    _migrate_if_present(path)

    with closing(
        sqlite3.connect(
            path.as_uri() + '?mode=rw',
            uri=True,
        )
    ) as connection, connection:
        connection.execute('BEGIN IMMEDIATE')
        row = connection.execute(
            'SELECT open_time, status FROM incidents WHERE ticket_id = ?',
            (ticket_id.strip(),),
        ).fetchone()
        if row is None:
            return False

        assignments = ['status = ?']
        params: list[Any] = [new_status]
        transitioning_to_resolved = (
            new_status == 'Resolved' and row[1] != 'Resolved'
        )
        if transitioning_to_resolved:
            if resolved_value is None:
                resolved_value = _current_time_for_open_time(row[0])
            hours = _actual_ttr_hours(row[0], resolved_value)
            assignments.extend(['resolved_at = ?', 'actual_ttr_hours = ?'])
            params.extend([resolved_value, hours])
        elif resolved_value is not None:
            _actual_ttr_hours(row[0], resolved_value)
        if team_value is not None:
            assignments.append('assigned_team = ?')
            params.append(team_value)
        params.append(ticket_id.strip())
        cursor = connection.execute(
            f"UPDATE incidents SET {', '.join(assignments)} WHERE ticket_id = ?",
            tuple(params),
        )

        return cursor.rowcount == 1


def update_incidents_batch(
    ticket_ids: list[str],
    db_path=None,
    *,
    new_status: str | None = None,
    assigned_team: str | None = None,
) -> int:
    """Atomically assign one team or move Open incidents to In Progress.

    Every requested ticket must exist and be active. A status batch accepts only
    Open incidents; a team assignment accepts Open and In Progress incidents.
    Exactly one of ``new_status`` or ``assigned_team`` must be provided.

    Return the number of updated tickets. Invalid input, missing tickets, or
    ineligible statuses raise ValueError without changing any ticket.
    """
    if not isinstance(ticket_ids, list) or not ticket_ids:
        raise ValueError('ticket_ids must be a non-empty list')

    cleaned_ids = []
    seen_ids = set()
    for ticket_id in ticket_ids:
        if not isinstance(ticket_id, str) or not ticket_id.strip():
            raise ValueError('ticket_ids must contain non-empty strings')
        cleaned_id = ticket_id.strip()
        if cleaned_id in seen_ids:
            raise ValueError(f'duplicate ticket_id: {cleaned_id}')
        seen_ids.add(cleaned_id)
        cleaned_ids.append(cleaned_id)

    if (new_status is None) == (assigned_team is None):
        raise ValueError('provide exactly one of new_status or assigned_team')

    if new_status is not None and new_status != 'In Progress':
        raise ValueError('batch status update only supports Open to In Progress')

    team_value = None
    if assigned_team is not None:
        if not isinstance(assigned_team, str):
            raise ValueError('assigned_team must be a valid team')
        team_value = assigned_team.strip()
        if team_value not in ALLOWED_TEAMS:
            raise ValueError('assigned_team must be one of the allowed teams')

    path = _db_path(db_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f'Database not found: {path}')

    _migrate_if_present(path)
    placeholders = ', '.join('?' for _ in cleaned_ids)

    with closing(
        sqlite3.connect(
            path.as_uri() + '?mode=rw',
            uri=True,
            timeout=10,
        )
    ) as connection, connection:
        connection.execute('BEGIN IMMEDIATE')
        rows = connection.execute(
            f'SELECT ticket_id, status FROM incidents WHERE ticket_id IN ({placeholders})',
            tuple(cleaned_ids),
        ).fetchall()
        statuses = {row[0]: row[1] for row in rows}

        missing_ids = [ticket_id for ticket_id in cleaned_ids if ticket_id not in statuses]
        if missing_ids:
            raise ValueError(f'ticket_ids not found: {", ".join(missing_ids)}')

        if new_status is not None:
            ineligible_ids = [
                ticket_id
                for ticket_id in cleaned_ids
                if statuses[ticket_id] != 'Open'
            ]
        else:
            ineligible_ids = [
                ticket_id
                for ticket_id in cleaned_ids
                if statuses[ticket_id] not in ('Open', 'In Progress')
            ]
        if ineligible_ids:
            if new_status is not None:
                reason = 'only Open incidents can move to In Progress'
            else:
                reason = 'team assignment requires active incidents'
            raise ValueError(f'{reason}: {", ".join(ineligible_ids)}')

        if new_status is not None:
            cursor = connection.execute(
                f"UPDATE incidents SET status = ? WHERE ticket_id IN ({placeholders})",
                (new_status, *cleaned_ids),
            )
        else:
            cursor = connection.execute(
                f"UPDATE incidents SET assigned_team = ? WHERE ticket_id IN ({placeholders})",
                (team_value, *cleaned_ids),
            )

        if cursor.rowcount != len(cleaned_ids):
            raise RuntimeError('batch update did not update every requested incident')

        return cursor.rowcount


def main() -> None:
    try:
        from db_setup import init_db, seed_active_tickets
    except ImportError as exc:
        raise SystemExit(
            'Missing src/db_setup.py. Merge Nam\'s TASK-2 code before running '
            '`python src/db_manager.py`. Unit tests can run independently.'
        ) from exc
    init_db()
    seed_active_tickets()
    active = get_active_incidents()
    print(f'Database: {DEFAULT_DB_PATH}')
    print(f'Active incidents: {len(active)}')
    for row in active[:5]:
        print(f"  {row['ticket_id']}: {row['status']} ({row['open_time']})")


if __name__ == '__main__':
    main()
