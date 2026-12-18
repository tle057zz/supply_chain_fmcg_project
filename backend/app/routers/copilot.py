"""Copilot route. Reads one published tool and does not change the warehouse."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.app.alerts import AlertsNotPublished
from backend.app.copilot import answer_question
from backend.app.db import WarehouseUnavailable
from backend.app.orders import GoldNotPublished
from backend.app.recommendations import RecommendationsNotPublished
from backend.app.risk import ScoresNotPublished
from backend.app.schemas import CopilotAnswer, CopilotQuery

router = APIRouter(tags=["copilot"])


def _run(work):
    try:
        return work()
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
    except GoldNotPublished:
        raise HTTPException(status_code=404, detail="Gold snapshot is not published.") from None
    except AlertsNotPublished:
        raise HTTPException(status_code=404, detail="Business alerts are not published.") from None
    except RecommendationsNotPublished:
        raise HTTPException(
            status_code=404, detail="Recommendations are not published."
        ) from None
    except ScoresNotPublished:
        raise HTTPException(status_code=404, detail="Delivery risk scores are not published.") from None


@router.post("/copilot/query", response_model=CopilotAnswer)
def copilot_query(body: CopilotQuery) -> CopilotAnswer:
    payload = _run(lambda: answer_question(body.question, body.tool))
    return CopilotAnswer.model_validate(payload)
