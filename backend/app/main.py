"""Day 6 — FastAPI shell.

``/api/v1`` routes require ``Authorization: Bearer`` matching
``SUPPLYCHAIN_API_TOKEN``. ``/`` and the health router stay open.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI

from backend.app.auth import require_demo_token
from backend.app.routers import (
    alerts,
    charts,
    copilot,
    health,
    kpis,
    orders,
    pipelines,
    quality,
    recommendations,
    risk,
    session,
)
from backend.app.schemas import ShellStatus

app = FastAPI(title="SupplyChainIQ", version="0.1.0")

api = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(require_demo_token)],
)
api.include_router(session.router)
api.include_router(kpis.router)
api.include_router(charts.router)
api.include_router(orders.router)
api.include_router(risk.router)
api.include_router(alerts.router)
api.include_router(recommendations.router)
api.include_router(copilot.router)
api.include_router(pipelines.router)
api.include_router(quality.router)

app.include_router(health.router)
app.include_router(api)


@app.get("/", response_model=ShellStatus)
def shell() -> ShellStatus:
    return ShellStatus(service="supplychainiq", status="shell")
