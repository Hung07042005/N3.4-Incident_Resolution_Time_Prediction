"""FastAPI route definitions for health, prediction, backlog, and status updates."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path as ApiPath, Query, Request, status
from fastapi.responses import JSONResponse

from src.api_core import service
from src.api_core.runtime import ApiRuntime
from src.api_core.schemas import (
    BacklogResponse,
    HealthResponse,
    IncidentCreateRequest,
    IncidentCreateResponse,
    IncidentFeaturesRequest,
    PredictResponse,
    SchemaResponse,
    StatusUpdateRequest,
    StatusUpdateResponse,
)

router = APIRouter()


def get_runtime(request: Request) -> ApiRuntime:
    """Retrieve the application-scoped runtime from FastAPI app state."""
    return request.app.state.runtime


RuntimeDep = Annotated[ApiRuntime, Depends(get_runtime)]


@router.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="Check API, model artifact, and SQLite database health",
)
def health_endpoint(runtime: RuntimeDep) -> JSONResponse:
    http_status, payload = service.get_health_status(runtime)
    return JSONResponse(status_code=http_status, content=payload.model_dump())


@router.get(
    "/api/v1/schema",
    response_model=SchemaResponse,
    tags=["Metadata"],
    summary="Inspect active model features and known categories",
)
def schema_endpoint(runtime: RuntimeDep) -> SchemaResponse:
    return service.get_schema_info(runtime)


@router.post(
    "/api/v1/predict",
    response_model=PredictResponse,
    tags=["Prediction"],
    summary="Predict TTR, interval, and TreeSHAP explanation from 15 features",
)
def predict_endpoint(
    payload: IncidentFeaturesRequest,
    runtime: RuntimeDep,
) -> PredictResponse:
    return service.predict_only(payload.model_dump(), runtime)


@router.post(
    "/api/v1/incidents",
    response_model=IncidentCreateResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Incidents"],
    summary="Predict TTR, save new ticket to SQLite, and return backlog rank",
)
def create_incident_endpoint(
    payload: IncidentCreateRequest,
    runtime: RuntimeDep,
) -> IncidentCreateResponse:
    return service.create_incident(payload.model_dump(), runtime)


@router.get(
    "/api/v1/backlog",
    response_model=BacklogResponse,
    tags=["Backlog"],
    summary="List active incidents sorted by predicted TTR descending",
)
def get_backlog_endpoint(
    runtime: RuntimeDep,
    priority: Annotated[Literal["P1", "P2", "P3", "P4"] | None, Query()] = None,
    region: Annotated[str | None, Query(min_length=1)] = None,
    status_filter: Annotated[
        Literal["Open", "In Progress"] | None,
        Query(alias="status"),
    ] = None,
) -> BacklogResponse:
    cleaned_region = region.strip() if region is not None else None
    if region is not None and not cleaned_region:
        raise service.DomainValidationError("region query parameter must not be blank")
    return service.get_backlog(
        runtime,
        priority=priority,
        region=cleaned_region,
        status=status_filter,
    )


@router.patch(
    "/api/v1/incidents/{ticket_id}/status",
    response_model=StatusUpdateResponse,
    tags=["Incidents"],
    summary="Update incident status (Open / In Progress / Resolved)",
)
def update_incident_status_endpoint(
    ticket_id: Annotated[str, ApiPath(min_length=1)],
    payload: StatusUpdateRequest,
    runtime: RuntimeDep,
) -> StatusUpdateResponse:
    return service.update_status(ticket_id, payload.status, runtime)
