"""Chart routes. Reads published Gold chart grains."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.app.charts import ChartsNotPublished, GoldNotPublished, fetch_charts
from backend.app.db import WarehouseUnavailable
from backend.app.schemas import ChartResponse

router = APIRouter(tags=["charts"])


def _blank(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


@router.get("/charts", response_model=ChartResponse)
def charts(
    market: str | None = Query(default=None),
    shipping_mode: str | None = Query(default=None),
) -> ChartResponse:
    try:
        payload = fetch_charts(_blank(market), _blank(shipping_mode))
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
    except GoldNotPublished:
        raise HTTPException(status_code=404, detail="Gold snapshot is not published.") from None
    except ChartsNotPublished:
        raise HTTPException(
            status_code=404, detail="Chart metrics are not published."
        ) from None
    return ChartResponse.model_validate(payload)
