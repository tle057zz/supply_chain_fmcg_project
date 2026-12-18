"""Data-quality routes. Reads silver.quarantine."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.app.db import WarehouseUnavailable
from backend.app.quality import fetch_violations
from backend.app.schemas import QualityViolationList

router = APIRouter(tags=["quality"])


def _blank(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


@router.get("/data-quality/violations", response_model=QualityViolationList)
def violations(
    batch_id: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    reason_code: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> QualityViolationList:
    try:
        payload = fetch_violations(
            batch_id=_blank(batch_id),
            event_type=_blank(event_type),
            reason_code=_blank(reason_code),
            limit=limit,
            offset=offset,
        )
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
    return QualityViolationList.model_validate(payload)
