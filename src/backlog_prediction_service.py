
"""TASK-1: Automatically predict missing TTR for active backlog tickets."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from src import db_manager, prediction_service
from dashboard.incident_form import validate_features


DEFAULT_CSV_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "N34_Test_Set.csv"
)

SHARED_FEATURES = (
    "incident_type",
    "priority",
    "region",
    "network_layer",
    "affected_customers_est_at_open",
    "team_backlog_at_open",
)

LOCAL_TIMEZONE = timezone(timedelta(hours=7))


def _valid_prediction(value) -> bool:
    """Check whether a stored prediction is valid."""
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
        and value >= 0
    )


def _normalize_time(value):
    """Normalize timestamps for SQLite/CSV consistency checks."""
    parsed = datetime.fromisoformat(
        str(value).strip().replace("Z", "+00:00")
    )

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=LOCAL_TIMEZONE)

    return parsed.astimezone(timezone.utc)


def _load_source(csv_path=None) -> pd.DataFrame:
    """Load only ticket identifiers, timestamps and model features."""
    path = (
        Path(csv_path)
        if csv_path is not None
        else DEFAULT_CSV_PATH
    )

    if not path.is_file():
        raise FileNotFoundError(
            f"Backlog source CSV not found: {path}"
        )

    required_columns = [
        "ticket_id",
        "open_time",
        *prediction_service.FEATURE_COLUMNS,
    ]

    source = pd.read_csv(
        path,
        usecols=required_columns,
        dtype={"ticket_id": str},
        encoding="utf-8-sig",
    )

    source["ticket_id"] = source["ticket_id"].str.strip()

    return source.set_index("ticket_id", drop=False)


def _recover_features(
    incident: dict,
    source: pd.DataFrame,
) -> dict:
    """Recover and validate model features from the original source."""
    ticket_id = str(incident["ticket_id"]).strip()

    if ticket_id not in source.index:
        raise ValueError(
            f"Ticket {ticket_id} was not found in the source CSV"
        )

    matched = source.loc[[ticket_id]]

    if len(matched) != 1:
        raise ValueError(
            f"Ticket {ticket_id} has duplicate source records"
        )

    row = matched.iloc[0]

    features = {
        field: row[field]
        for field in prediction_service.FEATURE_COLUMNS
    }

    missing = [
        field
        for field, value in features.items()
        if pd.isna(value)
    ]

    if missing:
        raise ValueError(
            f"Missing feature values: {missing}"
        )

    clean = validate_features(features)

    # Verify that the CSV record belongs to the SQLite incident.
    for field in SHARED_FEATURES:
        if incident.get(field) != clean[field]:
            raise ValueError(
                f"SQLite/CSV mismatch for feature: {field}"
            )

    if _normalize_time(incident["open_time"]) != _normalize_time(
        row["open_time"]
    ):
        raise ValueError("SQLite/CSV mismatch for open_time")

    return clean


def predict_missing_backlog(
    db_path=None,
    csv_path=None,
) -> dict:
    """Predict missing TTR values for active SQLite incidents.

    Existing predictions are preserved.
    Resolved incidents are excluded.
    Source target values are never used.
    Individual failures are reported without stopping other tickets.
    """
    path = (
        Path(db_path)
        if db_path is not None
        else db_manager.DEFAULT_DB_PATH
    )

    if not path.is_file():
        raise FileNotFoundError(
            f"Database not found: {path}"
        )

    incidents = db_manager.get_active_incidents(path)

    summary = {
        "total_active": len(incidents),
        "already_predicted": 0,
        "predicted_count": 0,
        "failed_count": 0,
        "errors": [],
    }

    def record_error(ticket_id, message):
        summary["failed_count"] += 1
        summary["errors"].append({
            "ticket_id": ticket_id,
            "error": str(message),
        })

    pending = []

    for incident in incidents:
        value = incident.get("predicted_ttr_hours")

        if value is None:
            pending.append(incident)

        elif _valid_prediction(value):
            summary["already_predicted"] += 1

        else:
            record_error(
                incident["ticket_id"],
                "Existing TTR prediction is invalid",
            )

    # No pending tickets: do not load CSV or call the model.
    if not pending:
        return summary

    try:
        source = _load_source(csv_path)

    except (OSError, ValueError) as exc:
        for incident in pending:
            record_error(incident["ticket_id"], exc)

        return summary

    for incident in pending:
        ticket_id = incident["ticket_id"]

        try:
            features = _recover_features(incident, source)

            prediction = prediction_service.predict_incident_ttr(
                features
            )

            if not _valid_prediction(prediction):
                raise ValueError("Model returned an invalid TTR")

            updated = db_manager.update_incident_prediction(
                ticket_id,
                prediction,
                path,
            )

            if updated:
                summary["predicted_count"] += 1

            else:
                # Another operation may have updated the ticket
                # or changed its status after the initial query.
                record_error(
                    ticket_id,
                    "Ticket changed before prediction could be saved",
                )

        except Exception as exc:
            record_error(ticket_id, exc)

    return summary
