"""Authenticated session probe for the demo token."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.schemas import SessionStatus

router = APIRouter(tags=["auth"])


@router.get("/session", response_model=SessionStatus)
def session() -> SessionStatus:
    return SessionStatus(authenticated=True)
