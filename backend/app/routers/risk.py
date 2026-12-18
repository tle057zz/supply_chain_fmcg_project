"""Delivery-risk routes. Reads the published baseline scores."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from backend.app.db import WarehouseUnavailable
from backend.app.orders import GoldNotPublished
from backend.app.risk import ScoresNotPublished, fetch_delivery_risk
from backend.app.schemas import DeliveryRiskResponse

router = APIRouter(tags=["predictions"])


def _blank(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


@router.get("/predictions/delivery-risk", response_model=DeliveryRiskResponse)
def delivery_risk(
    market: str | None = Query(default=None),
    shipping_mode: str | None = Query(default=None),
    order_status: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    above_threshold: bool | None = Query(default=None),
    order_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> DeliveryRiskResponse:
    try:
        payload = fetch_delivery_risk(
            market=_blank(market),
            shipping_mode=_blank(shipping_mode),
            order_status=_blank(order_status),
            date_from=date_from,
            date_to=date_to,
            above_threshold=above_threshold,
            order_id=order_id,
            limit=limit,
            offset=offset,
        )
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
    except GoldNotPublished:
        raise HTTPException(status_code=404, detail="Gold snapshot is not published.") from None
    except ScoresNotPublished:
        raise HTTPException(
            status_code=404, detail="Delivery risk scores are not published."
        ) from None
    return DeliveryRiskResponse.model_validate(payload)
