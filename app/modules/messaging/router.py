from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app import tenant
from app.db import session
from app.modules.auth.interfaces import require
from app.modules.messaging import service
from app.modules.visits import interfaces as visits

router = APIRouter(prefix="/api/messages", tags=["messaging"])


class Reply(BaseModel):
    text: str


@router.get("")
def patients():
    with session() as conn:
        return service.patients(conn)


@router.get("/outbox/{visit_id}", dependencies=[Depends(require("doctor", "pharmacist"))])
def outbox_status(visit_id: int):
    """WhatsApp delivery for a visit: in_app (no keys), pending, sent or failed with a reason."""
    with session() as conn:
        return service.outbox_status(conn, visit_id)


@router.get("/{patient_id}")
def thread(patient_id: int):
    with session() as conn, tenant.use(visits.clinic_of_patient(conn, patient_id) or 0):
        return service.thread(conn, patient_id)


@router.post("/{patient_id}/reply")
def reply(patient_id: int, body: Reply):
    with session() as conn, tenant.use(visits.clinic_of_patient(conn, patient_id) or 0):
        return service.reply(conn, patient_id, body.text)
