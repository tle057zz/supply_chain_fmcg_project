"""KPI routes. Reads published Gold only."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.app.db import WarehouseUnavailable
from backend.app.kpis import fetch_kpis
from backend.app.schemas import KpiResponse

router = APIRouter(tags=["kpis"])


def _blank(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


@router.get("/kpis", response_model=KpiResponse)
def kpis(
    market: str | None = Query(default=None),
    shipping_mode: str | None = Query(default=None),
) -> KpiResponse:
    market = _blank(market)
    shipping_mode = _blank(shipping_mode)
    try:
        payload = fetch_kpis(market, shipping_mode)
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
    if payload is None:
        raise HTTPException(status_code=404, detail="Gold snapshot is not published.")
    return KpiResponse.model_validate(payload)
