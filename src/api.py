"""FastAPI application entrypoint for N3.4 Incident Resolution Time Prediction."""
from __future__ import annotations

import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.api_core.config import ApiSettings
from src.api_core.routers import router
from src.api_core.runtime import ApiRuntime
from src.api_core.service import DomainValidationError, ResourceNotFoundError


def create_app(
    settings: ApiSettings | None = None,
    *,
    warm_up: bool = True,
) -> FastAPI:
    """Create and configure the FastAPI application with lifespan-managed runtime."""
    resolved_settings = settings or ApiSettings.from_env()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.runtime = ApiRuntime(resolved_settings, warm_up=warm_up)
        yield

    application = FastAPI(
        title="N3.4 ITSM Incident Resolution Time Prediction API",
        description=(
            "REST API chuẩn hóa dự báo thời gian xử lý sự cố (TTR), khoảng dự báo 90%, "
            "giải thích TreeSHAP và quản lý hàng đợi SQLite cho VNPT NET."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    @application.exception_handler(DomainValidationError)
    async def handle_domain_validation(_request: Request, exc: DomainValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @application.exception_handler(ResourceNotFoundError)
    async def handle_not_found(_request: Request, exc: ResourceNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @application.exception_handler(sqlite3.IntegrityError)
    async def handle_integrity_error(_request: Request, exc: sqlite3.IntegrityError) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={"detail": f"Conflict with existing incident record: {exc}"},
        )

    @application.exception_handler(ValueError)
    async def handle_value_error(_request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @application.exception_handler(FileNotFoundError)
    async def handle_missing_file(_request: Request, exc: FileNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    application.include_router(router)
    return application


app = create_app()
