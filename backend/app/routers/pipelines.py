"""Pipeline routes. Replay, runs, and inject/reset read the warehouse catalog."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.app.batches import LedgerNotPublished, fetch_batches
from backend.app.db import WarehouseUnavailable
from backend.app.replay import ReplayInvalid, fetch_replay
from backend.app.replay_control import (
    ReplayBusy,
    ReplayControlError,
    ReplayControlInvalid,
    fetch_progress,
    inject_next,
    inject_until,
    reset_demo,
)
from backend.app.runs import HistoryInvalid, HistoryUnreadable, fetch_runs
from backend.app.schemas import (
    PipelineRunList,
    PublishBatchList,
    ReplayControlResult,
    ReplayProgress,
    ReplayStatus,
    ReplayUntilRequest,
)

router = APIRouter(tags=["pipelines"])


@router.get("/pipelines/runs", response_model=PipelineRunList)
def pipeline_runs(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PipelineRunList:
    try:
        payload = fetch_runs(limit=limit, offset=offset)
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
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
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
    except ReplayInvalid as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from None
    return ReplayStatus.model_validate(payload)


@router.get("/pipelines/replay/progress", response_model=ReplayProgress)
def pipeline_replay_progress() -> ReplayProgress:
    try:
        payload = fetch_progress()
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
    return ReplayProgress.model_validate(payload)


def _control_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ReplayBusy):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, WarehouseUnavailable):
        return HTTPException(status_code=503, detail="Warehouse is unavailable.")
    if isinstance(exc, ReplayControlInvalid):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, (ReplayControlError, ReplayInvalid)):
        return HTTPException(status_code=500, detail=str(exc))
    return HTTPException(status_code=500, detail="Replay control failed.")


@router.post("/pipelines/replay/reset", response_model=ReplayControlResult)
def pipeline_replay_reset() -> ReplayControlResult:
    try:
        payload = reset_demo()
    except (
        ReplayBusy,
        WarehouseUnavailable,
        ReplayControlError,
        ReplayControlInvalid,
        ReplayInvalid,
    ) as exc:
        raise _control_error(exc) from None
    return ReplayControlResult.model_validate(payload)


@router.post("/pipelines/replay/next", response_model=ReplayControlResult)
def pipeline_replay_next() -> ReplayControlResult:
    try:
        payload = inject_next()
    except (
        ReplayBusy,
        WarehouseUnavailable,
        ReplayControlError,
        ReplayControlInvalid,
        ReplayInvalid,
    ) as exc:
        raise _control_error(exc) from None
    return ReplayControlResult.model_validate(payload)


@router.post("/pipelines/replay/until", response_model=ReplayControlResult)
def pipeline_replay_until(body: ReplayUntilRequest) -> ReplayControlResult:
    try:
        payload = inject_until(body.batch_number)
    except (
        ReplayBusy,
        WarehouseUnavailable,
        ReplayControlError,
        ReplayControlInvalid,
        ReplayInvalid,
    ) as exc:
        raise _control_error(exc) from None
    return ReplayControlResult.model_validate(payload)
