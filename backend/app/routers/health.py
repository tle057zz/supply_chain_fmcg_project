"""Health routes. Mounted outside the /api/v1 auth dependency."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from backend.app.db import WarehouseUnavailable, fetch_snapshot_at
from backend.app.schemas import HealthStatus

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthStatus)
def health() -> JSONResponse:
    try:
        snapshot_at = fetch_snapshot_at()
    except WarehouseUnavailable:
        body = HealthStatus(status="unavailable", database="unavailable")
        return JSONResponse(status_code=503, content=body.model_dump(mode="json"))
    if snapshot_at is None:
        body = HealthStatus(status="not_published", database="ok")
        return JSONResponse(status_code=200, content=body.model_dump(mode="json"))
    body = HealthStatus(status="ok", database="ok", snapshot_at=snapshot_at)
    return JSONResponse(status_code=200, content=body.model_dump(mode="json"))
