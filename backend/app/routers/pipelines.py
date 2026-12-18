"""Pipeline routes. Runs and replay read local files. Batch counts read the warehouse."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.app.batches import LedgerNotPublished, fetch_batches
from backend.app.db import WarehouseUnavailable
from backend.app.replay import ReplayInvalid, fetch_replay
from backend.app.runs import HistoryInvalid, HistoryUnreadable, fetch_runs
from backend.app.schemas import PipelineRunList, PublishBatchList, ReplayStatus

router = APIRouter(tags=["pipelines"])


@router.get("/pipelines/runs", response_model=PipelineRunList)
def pipeline_runs(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PipelineRunList:
    try:
        payload = fetch_runs(limit=limit, offset=offset)
    except HistoryUnreadable:
        raise HTTPException(status_code=500, detail="Run history could not be read.") from None
    except HistoryInvalid as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from None
    return PipelineRunList.model_validate(payload)


@router.get("/pipelines/batches", response_model=PublishBatchList)
def pipeline_batches(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PublishBatchList:
    try:
        payload = fetch_batches(limit=limit, offset=offset)
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
    except LedgerNotPublished:
        raise HTTPException(
            status_code=404, detail="The batch ledger is not published."
        ) from None
    return PublishBatchList.model_validate(payload)


@router.get("/pipelines/replay", response_model=ReplayStatus)
def pipeline_replay() -> ReplayStatus:
    try:
        payload = fetch_replay()
    except ReplayInvalid as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from None
    return ReplayStatus.model_validate(payload)
