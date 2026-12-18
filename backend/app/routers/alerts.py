"""Business-alert routes. Reads alerts stored for the current Gold snapshot."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.app.alerts import AlertsNotPublished, fetch_alerts
from backend.app.db import WarehouseUnavailable
from backend.app.incidents import AlertNotFound, fetch_incident
from backend.app.orders import GoldNotPublished
from backend.app.schemas import BusinessAlertList, IncidentReport

router = APIRouter(tags=["alerts"])


@router.get("/alerts", response_model=BusinessAlertList)
def alerts() -> BusinessAlertList:
    try:
        payload = fetch_alerts()
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
    except GoldNotPublished:
        raise HTTPException(status_code=404, detail="Gold snapshot is not published.") from None
    except AlertsNotPublished:
        raise HTTPException(
            status_code=404, detail="Business alerts are not published."
        ) from None
    return BusinessAlertList.model_validate(payload)


@router.get("/alerts/{alert_id}", response_model=IncidentReport)
def incident(alert_id: int) -> IncidentReport:
    try:
        payload = fetch_incident(alert_id)
    except WarehouseUnavailable:
        raise HTTPException(status_code=503, detail="Warehouse is unavailable.") from None
    except GoldNotPublished:
        raise HTTPException(status_code=404, detail="Gold snapshot is not published.") from None
    except AlertsNotPublished:
        raise HTTPException(
            status_code=404, detail="Business alerts are not published."
        ) from None
    except AlertNotFound:
        raise HTTPException(status_code=404, detail="Alert not found.") from None
    return IncidentReport.model_validate(payload)
