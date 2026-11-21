"""Predict incident TTR and rank active backlog tickets."""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Any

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
PRIORITY_WEIGHTS = {"P1": 4.0, "P2": 3.0, "P3": 2.0, "P4": 1.0}
IMPACT_WEIGHT = 0.1
TTR_WEIGHT = 0.1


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


def _validated_backlog_values(incidents: list[dict[str, Any]]) -> tuple[list[float], list[float]]:
    priorities = []
    customers = []
    for incident in incidents:
        priority = incident.get("priority")
        if priority not in PRIORITY_WEIGHTS:
            raise ValueError(f"Ticket {incident.get('ticket_id')} has an invalid priority: {priority!r}")

        affected = incident.get("affected_customers_est_at_open")
        if isinstance(affected, bool) or not isinstance(affected, (int, float)):
            raise ValueError(
                f"Ticket {incident.get('ticket_id')} is missing a numeric "
                "affected_customers_est_at_open value"
            )
        if not math.isfinite(affected) or affected < 0:
            raise ValueError(
                f"Ticket {incident.get('ticket_id')} has an invalid "
                "affected_customers_est_at_open value"
            )

        priorities.append(PRIORITY_WEIGHTS[priority])
        customers.append(float(affected))
    return priorities, customers


def rank_in_backlog(new_incident_id: str, db_path=None) -> list[dict[str, Any]]:
    """Rank active incidents; omit the TTR component while any prediction is missing.

    Priority bases are P1=4, P2=3, P3=2, P4=1. Customer impact and, when
    available for every active ticket, predicted TTR add up to 0.1 points each.
    Higher predicted TTR is treated as longer-duration operational risk.
    """
    incidents = db_manager.get_active_incidents(db_path)
    if not incidents:
        raise ValueError("The active backlog is empty")
    if not any(row["ticket_id"] == new_incident_id for row in incidents):
        raise ValueError(f"Incident {new_incident_id!r} is not in the active backlog")

    priority_values, customer_values = _validated_backlog_values(incidents)
    impact_max = max(customer_values)
    impact_denominator = math.log1p(impact_max)
    ttr_values = []
    for row in incidents:
        value = row.get("predicted_ttr_hours")
        if value is None:
            ttr_values.append(None)
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Ticket {row['ticket_id']} has a non-numeric TTR prediction")
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"Ticket {row['ticket_id']} has an invalid TTR prediction")
        ttr_values.append(float(value))
    has_all_predictions = all(value is not None for value in ttr_values)

    available_ttr_values = [value for value in ttr_values if value is not None]
    ttr_max = max(available_ttr_values, default=0.0)
    ttr_denominator = math.log1p(ttr_max)
    ranking_basis = "priority_impact_ttr" if has_all_predictions else "priority_impact"
    ranked = []

    for index, incident in enumerate(incidents):
        impact_component = (
            math.log1p(customer_values[index]) / impact_denominator
            if impact_denominator
            else 0.0
        )
        ttr_component = (
            math.log1p(ttr_values[index]) / ttr_denominator
            if has_all_predictions and ttr_denominator and ttr_values[index] is not None
            else 0.0
        )
        score = priority_values[index] + IMPACT_WEIGHT * impact_component
        if has_all_predictions:
            score += TTR_WEIGHT * ttr_component

        result = dict(incident)
        result["priority_score"] = score
        result["ranking_basis"] = ranking_basis
        result["is_new_incident"] = incident["ticket_id"] == new_incident_id
        ranked.append(result)

    ranked.sort(
        key=lambda row: (
            -row["priority_score"],
            -PRIORITY_WEIGHTS[row["priority"]],
            -row["affected_customers_est_at_open"],
            -(row["predicted_ttr_hours"] or 0) if has_all_predictions else 0,
            str(row["open_time"]),
            str(row["ticket_id"]),
        )
    )
    for position, row in enumerate(ranked, start=1):
        row["priority_score"] = round(row["priority_score"], 6)
        row["rank"] = position
        row["position_label"] = (
            f"Vị trí {position} / {len(ranked)} sự cố tồn đọng"
            if row["is_new_incident"]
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
    if incident_dict["priority"] not in PRIORITY_WEIGHTS:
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
        "priority_score": new_incident["priority_score"],
        "rank": new_incident["rank"],
        "total_active_incidents": len(ranked),
        "position_label": new_incident["position_label"],
        "ranking_basis": new_incident["ranking_basis"],
        "backlog": ranked,
    }
