"""Predict incident TTR and rank active backlog tickets."""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Any

from datetime import datetime, timedelta, timezone

import joblib
import pandas as pd

from . import db_manager


MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "best_ttr_model.joblib"
FEATURE_COLUMNS = (
    "incident_type",
    "priority",
    "region",
    "network_layer",
    "service_type",
    "incident_source",
    "impact_scope",
    "affected_customers_est_at_open",
    "complexity_est_at_open",
    "weather_at_open",
    "site_access_at_open",
    "distance_to_site_km_est_at_open",
    "team_backlog_at_open",
    "vendor_support_expected_at_open",
    "is_off_hours_at_open",
)
# TASK-1: TTR-first backlog ranking.
PRIORITY_ORDER = {
    "P1": 1,
    "P2": 2,
    "P3": 3,
    "P4": 4,
}

RANKING_BASIS = "ttr_desc"
RANKING_MODES = frozenset({"ttr_desc", "priority_first"})

LOCAL_TIMEZONE = timezone(timedelta(hours=7))

@lru_cache(maxsize=1)
def _load_model_artifact() -> dict[str, Any]:
    artifact = joblib.load(MODEL_PATH)
    if not isinstance(artifact, dict):
        raise TypeError(f"Expected a model artifact dictionary at {MODEL_PATH}")
    if tuple(artifact.get("features", ())) != FEATURE_COLUMNS:
        raise ValueError("Model artifact feature list does not match the TASK-3 input schema")
    if "pipeline" not in artifact:
        raise ValueError("Model artifact does not contain a pipeline")
    return artifact


def predict_incident_ttr(incident_dict: dict[str, Any]) -> float:
    """Return a predicted TTR in hours for one incident with all 15 raw features."""
    if not isinstance(incident_dict, dict):
        raise TypeError("incident_dict must be a dict")

    artifact = _load_model_artifact()
    missing = [feature for feature in FEATURE_COLUMNS if feature not in incident_dict]
    if missing:
        raise ValueError(f"Missing required incident features: {missing}")

    frame = pd.DataFrame(
        [{feature: incident_dict[feature] for feature in FEATURE_COLUMNS}],
        columns=FEATURE_COLUMNS,
    )
    predictions = artifact["pipeline"].predict(frame)
    if len(predictions) != 1:
        raise ValueError("Model must return exactly one prediction for one incident")

    prediction = float(predictions[0])
    if not math.isfinite(prediction) or prediction < 0:
        raise ValueError(f"Model returned an invalid predicted TTR: {prediction}")
    return prediction


def classify_ttr_hours(hours: float) -> str:
    if hours < 12:
        return "Nhanh"
    if hours <= 24:
        return "Trung bình"
    return "Phức tạp"


def _normalize_open_time(value) -> datetime:
    """Normalize incident timestamps to UTC for stable ranking."""

    try:
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, str) and value.strip():
            parsed = datetime.fromisoformat(
                value.strip().replace("Z", "+00:00")
            )
        else:
            raise ValueError("open_time is required")

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=LOCAL_TIMEZONE)

        return parsed.astimezone(timezone.utc)

    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            f"Invalid incident open_time: {value!r}"
        ) from exc


def _validate_ranking_ttr(value):
    """Accept a finite non-negative TTR or None."""

    if value is None:
        return None

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError(
            "predicted_ttr_hours must be a finite "
            "non-negative number or None"
        )

    return float(value)


def rank_backlog(
    incidents: list[dict],
    mode: str = RANKING_BASIS,
) -> list[dict]:
    """Return ranked copies without mutating the input.

    ``ttr_desc`` sorts by TTR descending, then priority, open time, and ID.
    ``priority_first`` sorts by priority, then TTR descending, open time, and ID.
    Missing TTR values sort last overall in ``ttr_desc`` and last within their
    priority group in ``priority_first``.

    This function performs no prediction or database writes.
    """

    if not isinstance(incidents, list):
        raise ValueError("incidents must be a list")
    if not isinstance(mode, str) or mode not in RANKING_MODES:
        raise ValueError(
            f"Invalid ranking mode: {mode!r}. "
            f"Expected one of: {sorted(RANKING_MODES)}"
        )

    prepared = []
    seen_ids = set()

    for incident in incidents:

        if not isinstance(incident, dict):
            raise ValueError(
                "Each incident must be a dictionary"
            )

        row = dict(incident)

        ticket_id = row.get("ticket_id")

        if (
            not isinstance(ticket_id, str)
            or not ticket_id.strip()
            or ticket_id != ticket_id.strip()
        ):
            raise ValueError(
                "ticket_id must be a non-empty string "
                "without surrounding whitespace"
            )

        if ticket_id in seen_ids:
            raise ValueError(
                f"Duplicate ticket_id: {ticket_id}"
            )

        seen_ids.add(ticket_id)

        priority = row.get("priority")

        if (
            not isinstance(priority, str)
            or priority not in PRIORITY_ORDER
        ):
            raise ValueError(
                f"Invalid priority for {ticket_id}: "
                f"{priority!r}"
            )

        ttr = _validate_ranking_ttr(
            row.get("predicted_ttr_hours")
        )

        opened = _normalize_open_time(
            row.get("open_time")
        )

        missing_ttr = ttr is None
        descending_ttr = -ttr if ttr is not None else 0.0
        if mode == "priority_first":
            # Keep missing predictions behind known TTRs within each priority.
            sort_key = (
                PRIORITY_ORDER[priority],
                missing_ttr,
                descending_ttr,
                opened,
                ticket_id,
            )
        else:
            sort_key = (
                missing_ttr,
                descending_ttr,
                PRIORITY_ORDER[priority],
                opened,
                ticket_id,
            )

        prepared.append((sort_key, row))

    prepared.sort(key=lambda item: item[0])

    ranked = []

    for position, (_, row) in enumerate(prepared, 1):

        # Remove obsolete weighted ranking metadata.
        row.pop("priority_score", None)
        row.pop("position_label", None)
        row.pop("is_new_incident", None)

        row["rank"] = position
        row["position"] = position
        row["ranking_basis"] = mode

        ranked.append(row)

    return ranked

def get_ranked_backlog(
    db_path=None,
    mode: str = RANKING_BASIS,
) -> list[dict]:
    """Read active SQLite incidents and rank them using the requested mode.

    ``db_path`` remains the first argument for compatibility with existing
    positional calls; callers can pass ``mode`` by name.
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

    return rank_backlog(incidents, mode=mode)


def rank_in_backlog(
    new_incident_id: str,
    db_path=None,
) -> list[dict]:
    """Rank active incidents and identify the selected incident.

    TASK-1 uses predicted TTR descending as the primary
    ranking criterion instead of weighted priority scores.
    """

    if (
        not isinstance(new_incident_id, str)
        or not new_incident_id.strip()
    ):
        raise ValueError(
            "new_incident_id must be a non-empty string"
        )

    new_incident_id = new_incident_id.strip()

    ranked = get_ranked_backlog(db_path)

    if not ranked:
        raise ValueError("Active backlog is empty")

    if not any(
        row["ticket_id"] == new_incident_id
        for row in ranked
    ):
        raise ValueError(
            f"Incident {new_incident_id} "
            "was not found in the active backlog"
        )

    total = len(ranked)

    for row in ranked:
        is_new = row["ticket_id"] == new_incident_id

        row["is_new_incident"] = is_new

        row["position_label"] = (
            f"Vị trí {row['rank']} / {total} sự cố tồn đọng"
            if is_new
            else None
        )

    return ranked


def create_incident_and_rank(incident_dict: dict[str, Any], db_path=None) -> dict[str, Any]:
    """Predict, insert a new active incident, then return its backlog position."""
    if not isinstance(incident_dict, dict):
        raise TypeError("incident_dict must be a dict")
    for field in ("ticket_id", "open_time", "priority", "affected_customers_est_at_open"):
        if field not in incident_dict or incident_dict[field] is None:
            raise ValueError(f"{field} is required to add an incident to the backlog")
    ticket_id = str(incident_dict["ticket_id"]).strip()
    if not ticket_id:
        raise ValueError("ticket_id must be a non-empty value")
    if incident_dict["priority"] not in PRIORITY_ORDER:
        raise ValueError(f"Invalid priority: {incident_dict['priority']!r}")
    affected = incident_dict["affected_customers_est_at_open"]
    if isinstance(affected, bool) or not isinstance(affected, int) or affected < 0:
        raise ValueError("affected_customers_est_at_open must be a non-negative integer")
    status = incident_dict.get("status", "Open")
    if status not in {"Open", "In Progress"}:
        raise ValueError("New backlog incidents must have status Open or In Progress")

    predicted_ttr = predict_incident_ttr(incident_dict)
    db_manager.insert_new_incident(
        {**incident_dict, "ticket_id": ticket_id, "predicted_ttr_hours": predicted_ttr},
        db_path,
    )
    ranked = rank_in_backlog(ticket_id, db_path)
    new_incident = next(row for row in ranked if row["is_new_incident"])
    return {
        "predicted_ttr_hours": predicted_ttr,
        "ttr_category": classify_ttr_hours(predicted_ttr),
        "priority_score": None,
        "rank": new_incident["rank"],
        "total_active_incidents": len(ranked),
        "position_label": new_incident["position_label"],
        "ranking_basis": new_incident["ranking_basis"],
        "backlog": ranked,
    }
