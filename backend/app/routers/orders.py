"""Order routes. Reads published Gold facts."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from backend.app.db import WarehouseUnavailable
from backend.app.orders import GoldNotPublished, OrderNotFound, fetch_order, fetch_orders
from backend.app.schemas import OrderDetailResponse, OrderListResponse

router = APIRouter(tags=["orders"])


def _blank(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail="Warehouse is unavailable.")


def _unpublished() -> HTTPException:
    return HTTPException(status_code=404, detail="Gold snapshot is not published.")


@router.get("/orders", response_model=OrderListResponse)
def orders(
    market: str | None = Query(default=None),
    shipping_mode: str | None = Query(default=None),
    order_status: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    order_region: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> OrderListResponse:
    try:
        payload = fetch_orders(
            market=_blank(market),
            shipping_mode=_blank(shipping_mode),
            order_status=_blank(order_status),
            date_from=date_from,
            date_to=date_to,
            order_region=_blank(order_region),
            limit=limit,
            offset=offset,
        )
    except WarehouseUnavailable:
        raise _unavailable() from None
    except GoldNotPublished:
        raise _unpublished() from None
    return OrderListResponse.model_validate(payload)


@router.get("/orders/{order_id}", response_model=OrderDetailResponse)
def order_detail(order_id: int) -> OrderDetailResponse:
    try:
        payload = fetch_order(order_id)
    except WarehouseUnavailable:
        raise _unavailable() from None
    except GoldNotPublished:
        raise _unpublished() from None
    except OrderNotFound:
        raise HTTPException(status_code=404, detail="Order not found.") from None
    return OrderDetailResponse.model_validate(payload)
