"""Pydantic DTOs and dynamic dataset-aware feature schema builder."""
from __future__ import annotations

import math
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    create_model,
)

from src import prediction_service
from src.api_core.runtime import ModelSchemaSpec, extract_schema_spec

MAX_INT_BOUND = 2**53 - 1

DEFAULT_EXAMPLES: dict[str, Any] = {
    "incident_type": "Mạng lõi",
    "priority": "P2",
    "region": "Bắc",
    "network_layer": "Lõi",
    "service_type": "MPLS/VPN",
    "incident_source": "Giám sát NMS",
    "impact_scope": "Cục bộ",
    "affected_customers_est_at_open": 120,
    "complexity_est_at_open": 3,
    "weather_at_open": "Bình thường",
    "site_access_at_open": "Dễ",
    "distance_to_site_km_est_at_open": 12.5,
    "team_backlog_at_open": 4,
    "vendor_support_expected_at_open": 0,
    "is_off_hours_at_open": 0,
}


def _parse_strict_int(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("Boolean is not allowed for integer fields")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value) or value != int(value):
            raise ValueError("Value must be an integer")
        return int(value)
    raise ValueError("Value must be an integer")


def _parse_binary_flag(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("Binary flag must be 0 or 1, not boolean")
    parsed = _parse_strict_int(value)
    if parsed not in (0, 1):
        raise ValueError("Binary flag must be 0 or 1")
    return parsed


def _parse_finite_float(value: Any) -> float:
    if isinstance(value, bool) or isinstance(value, str):
        raise ValueError("Value must be a finite non-negative number")
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Value must be a finite non-negative number") from exc
    if not math.isfinite(numeric):
        raise ValueError("Value must be finite")
    return numeric


def _parse_non_empty_str(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Value must be a string")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be empty")
    return cleaned


def _validate_iso_timestamp(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError("open_time must be a non-empty ISO timestamp")
    cleaned = value.strip()
    try:
        datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("open_time must be a valid ISO-8601 timestamp") from exc
    return cleaned


StrictNonNegInt = Annotated[
    int,
    BeforeValidator(_parse_strict_int),
    Field(ge=0, le=MAX_INT_BOUND),
]
ComplexityScore = Annotated[
    int,
    BeforeValidator(_parse_strict_int),
    Field(ge=1, le=5),
]
BinaryFlag = Annotated[
    int,
    BeforeValidator(_parse_binary_flag),
    Field(ge=0, le=1),
]
NonNegFloat = Annotated[
    float,
    BeforeValidator(_parse_finite_float),
    Field(ge=0.0),
]
NonEmptyStr = Annotated[str, BeforeValidator(_parse_non_empty_str)]


KNOWN_NUMERIC_TYPES: dict[str, Any] = {
    "affected_customers_est_at_open": StrictNonNegInt,
    "complexity_est_at_open": ComplexityScore,
    "team_backlog_at_open": StrictNonNegInt,
    "vendor_support_expected_at_open": BinaryFlag,
    "is_off_hours_at_open": BinaryFlag,
    "distance_to_site_km_est_at_open": NonNegFloat,
}


def build_feature_model(
    schema_spec: ModelSchemaSpec | None = None,
    *,
    model_name: str = "IncidentFeaturesRequest",
) -> type[BaseModel]:
    """Build a strict Pydantic model dynamically from the loaded artifact schema."""
    if schema_spec is None:
        try:
            artifact = prediction_service._load_model_artifact()
            schema_spec = extract_schema_spec(artifact)
        except Exception:
            schema_spec = ModelSchemaSpec(
                model_name="Fallback",
                features=prediction_service.FEATURE_COLUMNS,
                numeric_features=tuple(KNOWN_NUMERIC_TYPES.keys()),
                categorical_features=tuple(
                    f for f in prediction_service.FEATURE_COLUMNS if f not in KNOWN_NUMERIC_TYPES
                ),
                categories={},
                target_transform=None,
            )

    fields: dict[str, tuple[Any, Any]] = {}
    numeric_set = set(schema_spec.numeric_features)
    for feature in schema_spec.features:
        if feature in KNOWN_NUMERIC_TYPES:
            annotation = KNOWN_NUMERIC_TYPES[feature]
        elif feature in numeric_set:
            annotation = NonNegFloat
        else:
            annotation = NonEmptyStr

        allowed = schema_spec.categories.get(feature)
        description = (
            f"Allowed values: {', '.join(allowed)}"
            if allowed
            else f"Feature '{feature}'"
        )
        example = (
            DEFAULT_EXAMPLES[feature]
            if feature in DEFAULT_EXAMPLES
            else (allowed[0] if allowed else 0)
        )
        fields[feature] = (
            annotation,
            Field(..., description=description, examples=[example]),
        )

    return create_model(
        model_name,
        __config__=ConfigDict(extra="forbid"),
        **fields,
    )


IncidentFeaturesRequest = build_feature_model()


class IncidentCreateRequest(IncidentFeaturesRequest):
    """Incident creation payload: all model features plus optional ticket metadata."""

    model_config = ConfigDict(extra="forbid")

    ticket_id: Annotated[str | None, AfterValidator(lambda v: v.strip() if v else None)] = Field(
        default=None,
        min_length=1,
        description="Optional unique ticket ID; auto-generated if omitted.",
        examples=["INC-API-001"],
    )
    open_time: Annotated[str | None, BeforeValidator(_validate_iso_timestamp)] = Field(
        default=None,
        description="Optional ISO-8601 open timestamp; defaults to current UTC+7 time.",
        examples=["2026-12-01 18:30:00"],
    )
    status: Literal["Open", "In Progress"] = Field(
        default="Open",
        description="Initial status for an active backlog incident.",
    )


class FeatureContributionItem(BaseModel):
    feature: str
    value: str | int | float
    contribution_hours: float


class ExplanationPayload(BaseModel):
    method: str
    base_value_hours: float
    contributions: list[FeatureContributionItem]
    reconstructed_ttr_hours: float
    additivity_error_hours: float


class PredictResponse(BaseModel):
    ttr_hours: float
    category: str
    lower_hours: float
    upper_hours: float
    interval_method: str
    coverage: float | None = None
    explanation: ExplanationPayload | None = None
    explanation_error: str | None = None


class IncidentCreateResponse(BaseModel):
    ticket_id: str
    open_time: str
    status: str
    priority: str
    ttr_hours: float
    category: str
    lower_hours: float
    upper_hours: float
    interval_method: str
    coverage: float | None = None
    rank: int
    total_active_incidents: int
    position_label: str
    ranking_basis: str


class BacklogItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    ticket_id: str
    open_time: str
    priority: str
    incident_type: str | None = None
    region: str | None = None
    network_layer: str | None = None
    affected_customers_est_at_open: int | None = None
    team_backlog_at_open: int | None = None
    status: str
    predicted_ttr_hours: float | None = None
    lower_hours: float | None = None
    upper_hours: float | None = None
    interval_method: str | None = None
    rank: int
    position: int
    ranking_basis: str


class BacklogResponse(BaseModel):
    total_active: int
    filtered_count: int
    ranking_basis: str
    items: list[BacklogItem]


class StatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["Open", "In Progress", "Resolved"]


class StatusUpdateResponse(BaseModel):
    ticket_id: str
    status: str
    updated: bool


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    model_loaded: bool
    model_name: str | None = None
    database_connected: bool
    active_incidents_count: int | None = None
    feature_count: int | None = None
    detail: str | None = None


class SchemaResponse(BaseModel):
    model_name: str
    features: list[str]
    numeric_features: list[str]
    categorical_features: list[str]
    categories: dict[str, list[str]]
    strict_categories: bool
    target_transform: str | None = None
