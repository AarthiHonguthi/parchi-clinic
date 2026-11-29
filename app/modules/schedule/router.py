from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.db import session
from app.modules.auth.interfaces import require
from app.modules.schedule import service

router = APIRouter(prefix="/api/schedule", tags=["schedule"])


class NewBooking(BaseModel):
    patient_id: int
    starts_at: str = Field(description="ISO time, with offset, e.g. 2026-11-30T10:30:00+05:30")
    minutes: int = Field(default=15, ge=5, le=240)
    reason: str | None = None
    kind: str = "new"


class Status(BaseModel):
    status: str


def _run(fn, *args):
    with session() as conn:
        try:
            return fn(conn, *args)
        except service.ScheduleError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("", dependencies=[Depends(require("doctor", "compounder"))])
def calendar(start: Annotated[str, Query()], end: Annotated[str, Query()]):
    return _run(service.between, start, end)


@router.post("")
def book(body: NewBooking, staff: Annotated[dict, Depends(require("compounder"))]):
    return _run(
        service.create,
        body.patient_id,
        body.starts_at,
        body.minutes,
        body.reason,
        body.kind,
        staff["name"],
    )


@router.post("/{booking_id}/status")
def status(booking_id: int, body: Status, staff: Annotated[dict, Depends(require("compounder"))]):
    return _run(service.set_status, booking_id, body.status, staff["name"])
