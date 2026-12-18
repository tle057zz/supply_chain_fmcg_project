"""Recommendation routes. Reads stored rows and records decisions."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.app.db import WarehouseUnavailable
from backend.app.decisions import (
    DecisionConflict,
    DecisionInvalid,
    DecisionsNotPublished,
    RecommendationNotFound,
    fetch_recommendation_detail,
    record_decision,
    record_task,
)
from backend.app.orders import GoldNotPublished
from backend.app.recommendations import RecommendationsNotPublished, fetch_recommendations
from backend.app.schemas import (
    DecisionCreate,
    DecisionResponse,
    RecommendationDetail,
    RecommendationList,
    TaskCreate,
    TaskResponse,
)

router = APIRouter(tags=["recommendations"])


def _run(work):
    try:
        return work()
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
    except GoldNotPublished:
        raise HTTPException(status_code=404, detail="Gold snapshot is not published.") from None
    except RecommendationsNotPublished:
        raise HTTPException(
            status_code=404, detail="Recommendations are not published."
        ) from None
    except DecisionsNotPublished:
        raise HTTPException(
            status_code=404, detail="Decision history is not published."
        ) from None
    except RecommendationNotFound:
        raise HTTPException(status_code=404, detail="Recommendation not found.") from None
    except DecisionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except DecisionInvalid as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/recommendations", response_model=RecommendationList)
def recommendations() -> RecommendationList:
    payload = _run(fetch_recommendations)
    return RecommendationList.model_validate(payload)


@router.get("/recommendations/{recommendation_id}", response_model=RecommendationDetail)
def recommendation_detail(recommendation_id: int) -> RecommendationDetail:
    payload = _run(lambda: fetch_recommendation_detail(recommendation_id))
    return RecommendationDetail.model_validate(payload)


@router.post(
    "/recommendations/{recommendation_id}/decision",
    response_model=DecisionResponse,
)
def decide(recommendation_id: int, body: DecisionCreate) -> DecisionResponse:
    payload = _run(
        lambda: record_decision(
            recommendation_id,
            action=body.action,
            reviewer=body.reviewer,
            rationale=body.rationale,
        )
    )
    return DecisionResponse.model_validate(payload)


@router.post("/tasks", response_model=TaskResponse)
def tasks(body: TaskCreate) -> TaskResponse:
    payload = _run(
        lambda: record_task(
            recommendation_id=body.recommendation_id,
            owner=body.owner,
            due_date=body.due_date,
            reviewer=body.reviewer,
            rationale=body.rationale,
        )
    )
    return TaskResponse.model_validate(payload)
