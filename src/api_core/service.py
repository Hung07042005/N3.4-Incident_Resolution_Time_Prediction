"""Application use-cases orchestrating prediction, XAI, intervals, and backlog."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from src.api_core.runtime import ApiRuntime, check_sqlite_health
from src.api_core.schemas import (
    BacklogItem,
    BacklogResponse,
    HealthResponse,
    IncidentCreateResponse,
    PredictResponse,
    SchemaResponse,
    StatusUpdateResponse,
)

LOCAL_TIMEZONE = timezone(timedelta(hours=7))


class DomainValidationError(ValueError):
    """Raised when feature payloads violate active model domain constraints (HTTP 422)."""


class ResourceNotFoundError(LookupError):
    """Raised when a requested ticket or required resource does not exist (HTTP 404)."""


def validate_features_for_runtime(
    payload: dict[str, Any],
    runtime: ApiRuntime,
) -> dict[str, Any]:
    """Validate incoming features dynamically against the active model artifact."""
    spec = runtime.get_schema_spec()
    missing = [f for f in spec.features if f not in payload]
    if missing:
        raise DomainValidationError(f"Missing required model features: {missing}")

    clean: dict[str, Any] = {}
    for feature in spec.features:
        value = payload[feature]
        if feature in spec.categorical_features:
            if not isinstance(value, str) or not value.strip():
                raise DomainValidationError(f"Feature '{feature}' must be a non-empty string")
            normalized = value.strip()
            allowed = spec.categories.get(feature)
            if runtime.settings.strict_categories and allowed and normalized not in allowed:
                raise DomainValidationError(
                    f"Invalid value {normalized!r} for '{feature}'. Expected one of: {list(allowed)}"
                )
            clean[feature] = normalized
        else:
            clean[feature] = value
    return clean


def get_health_status(runtime: ApiRuntime) -> tuple[int, HealthResponse]:
    """Inspect model loading and SQLite connectivity."""
    model_loaded = False
    model_name: str | None = None
    feature_count: int | None = None
    errors: list[str] = []

    try:
        runtime.load_artifact()
        spec = runtime.get_schema_spec()
        model_loaded = True
        model_name = spec.model_name
        feature_count = len(spec.features)
    except Exception as exc:
        errors.append(f"model: {exc}")

    db_ok, active_count, db_error = check_sqlite_health(runtime.db_path)
    if not db_ok and db_error:
        errors.append(f"database: {db_error}")

    is_healthy = model_loaded and db_ok
    response = HealthResponse(
        status="ok" if is_healthy else "degraded",
        model_loaded=model_loaded,
        model_name=model_name,
        database_connected=db_ok,
        active_incidents_count=active_count,
        feature_count=feature_count,
        detail="; ".join(errors) if errors else None,
    )
    return (200 if is_healthy else 503), response


def get_schema_info(runtime: ApiRuntime) -> SchemaResponse:
    """Expose active model schema and known categories for dataset-agnostic clients."""
    spec = runtime.get_schema_spec()
    return SchemaResponse(
        model_name=spec.model_name,
        features=list(spec.features),
        numeric_features=list(spec.numeric_features),
        categorical_features=list(spec.categorical_features),
        categories={k: list(v) for k, v in spec.categories.items()},
        strict_categories=runtime.settings.strict_categories,
        target_transform=spec.target_transform,
    )


def predict_only(features: dict[str, Any], runtime: ApiRuntime) -> PredictResponse:
    """Run TTR prediction, dynamic interval, and TreeSHAP without touching SQLite."""
    clean = validate_features_for_runtime(features, runtime)
    ttr_hours = runtime.predict_ttr(clean)
    category = runtime.classify_ttr(ttr_hours)
    interval = runtime.interval_from_ttr(
        ttr_hours,
        priority=clean.get("priority"),
        incident_type=clean.get("incident_type"),
    )

    explanation = None
    explanation_error = None
    try:
        explanation = runtime.explain_incident(clean, ttr_hours)
    except Exception as exc:
        explanation_error = str(exc)

    return PredictResponse(
        ttr_hours=ttr_hours,
        category=category,
        lower_hours=interval["lower_hours"],
        upper_hours=interval["upper_hours"],
        interval_method=interval["interval_method"],
        coverage=interval.get("coverage"),
        explanation=explanation,
        explanation_error=explanation_error,
    )


def create_incident(payload: dict[str, Any], runtime: ApiRuntime) -> IncidentCreateResponse:
    """Predict TTR, persist new active ticket in SQLite, and return global rank."""
    spec = runtime.get_schema_spec()
    feature_payload = {f: payload[f] for f in spec.features if f in payload}
    clean_features = validate_features_for_runtime(feature_payload, runtime)

    ticket_id = payload.get("ticket_id") or f"INC-{uuid4().hex.upper()}"
    open_time = payload.get("open_time") or datetime.now(LOCAL_TIMEZONE).strftime("%Y-%m-%d %H:%M:%S")
    status = payload.get("status") or "Open"

    incident_record = {
        **clean_features,
        "ticket_id": ticket_id,
        "open_time": open_time,
        "status": status,
    }
    created = runtime.create_incident_and_rank(incident_record)
    ttr_hours = created["predicted_ttr_hours"]
    interval = runtime.interval_from_ttr(
        ttr_hours,
        priority=clean_features.get("priority"),
        incident_type=clean_features.get("incident_type"),
    )

    return IncidentCreateResponse(
        ticket_id=ticket_id,
        open_time=open_time,
        status=status,
        priority=clean_features["priority"],
        ttr_hours=ttr_hours,
        category=created["ttr_category"],
        lower_hours=interval["lower_hours"],
        upper_hours=interval["upper_hours"],
        interval_method=interval["interval_method"],
        coverage=interval.get("coverage"),
        rank=created["rank"],
        total_active_incidents=created["total_active_incidents"],
        position_label=created["position_label"],
        ranking_basis=created["ranking_basis"],
    )


def get_backlog(
    runtime: ApiRuntime,
    *,
    priority: str | None = None,
    region: str | None = None,
    status: str | None = None,
) -> BacklogResponse:
    """Fetch active ranked backlog, attach prediction intervals, then filter preserving global rank."""
    ranked = runtime.get_ranked_backlog()
    enriched: list[BacklogItem] = []

    for row in ranked:
        item = dict(row)
        ttr = item.get("predicted_ttr_hours")
        if ttr is not None:
            interval = runtime.interval_from_ttr(
                ttr,
                priority=item.get("priority"),
                incident_type=item.get("incident_type"),
            )
            item["lower_hours"] = interval["lower_hours"]
            item["upper_hours"] = interval["upper_hours"]
            item["interval_method"] = interval["interval_method"]
        enriched.append(BacklogItem(**item))

    filtered = enriched
    if priority is not None:
        filtered = [item for item in filtered if item.priority == priority]
    if region is not None:
        filtered = [item for item in filtered if item.region == region]
    if status is not None:
        filtered = [item for item in filtered if item.status == status]

    ranking_basis = ranked[0]["ranking_basis"] if ranked else "ttr_desc"
    return BacklogResponse(
        total_active=len(enriched),
        filtered_count=len(filtered),
        ranking_basis=ranking_basis,
        items=filtered,
    )


def update_status(
    ticket_id: str,
    new_status: str,
    runtime: ApiRuntime,
) -> StatusUpdateResponse:
    """Update incident status in SQLite or raise ResourceNotFoundError."""
    cleaned_id = ticket_id.strip()
    if not cleaned_id:
        raise ValueError("ticket_id must be a non-empty string")
    updated = runtime.update_incident_status(cleaned_id, new_status)
    if not updated:
        raise ResourceNotFoundError(f"Incident '{cleaned_id}' was not found")
    return StatusUpdateResponse(
        ticket_id=cleaned_id,
        status=new_status,
        updated=True,
    )
