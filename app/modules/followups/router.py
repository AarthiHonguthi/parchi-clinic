from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app import tenant
from app.db import session
from app.modules.auth.interfaces import require
from app.modules.followups import service
from app.modules.followups.service import FollowupError

router = APIRouter(prefix="/api", tags=["followups"])


def _run(fn, *args):
    with session() as conn:
        try:
            return fn(conn, *args)
        except FollowupError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


class Answer(BaseModel):
    ok: bool


class Booking(BaseModel):
    slot_date: str
    session: str


@router.get("/followups", dependencies=[Depends(require("compounder", "doctor"))])
def board():
    # Catch up on due check-ins first, so the list is right even between worker runs.
    with session() as conn:
        service.sweep(conn)
    return _run(service.board)


@router.get("/patient-summaries", dependencies=[Depends(require("doctor"))])
def patient_summaries():
    return _run(service.summaries)


@router.post("/followups/{visit_id}/book", dependencies=[Depends(require("compounder"))])
def book(visit_id: int, body: Booking):
    return _run(service.book, visit_id, body.slot_date, body.session)


@router.post("/checkins/{reminder_id}/send-now", dependencies=[Depends(require("compounder"))])
def send_now(reminder_id: int):
    return _run(service.send_now, reminder_id)


@router.post("/checkins/{reminder_id}/answer")
def answer(reminder_id: int, body: Answer):
    with session() as conn:
        row = conn.execute("SELECT clinic_id FROM reminder WHERE id = ?", (reminder_id,))
        clinic = (row.fetchone() or {"clinic_id": 0})["clinic_id"]
    with tenant.use(clinic):
        return _run(service.answer, reminder_id, body.ok)
