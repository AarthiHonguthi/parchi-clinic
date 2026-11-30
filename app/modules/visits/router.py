from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.db import session
from app.modules.auth.interfaces import require
from app.modules.documents import interfaces as documents
from app.modules.extraction import interfaces as extraction
from app.modules.followups import interfaces as followups
from app.modules.messaging import interfaces as messaging
from app.modules.referrals import interfaces as referrals
from app.modules.visits import service
from app.modules.visits.service import VisitError

router = APIRouter(prefix="/api", tags=["visits"])


def _run(fn, *args):
    with session() as conn:
        try:
            return fn(conn, *args)
        except VisitError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


class Register(BaseModel):
    phone: str = Field(description="Digits, or spoken words like 'nau aath saat ...'")
    name: str | None = None
    age: int | None = Field(default=None, ge=0, le=120)
    sex: str | None = None
    language: Literal["hi", "te", "kn", "en"] = "hi"  # what the patient reads and hears


class Consent(BaseModel):
    yes: bool


class Line(BaseModel):
    speaker: str = "auto"  # labelled from the words; "Doctor"/"Patient" forces it
    text: str
    unclear: bool = False
    voiceprint: list[float] | None = Field(default=None, max_length=1024)
    t0: float | None = None  # seconds into the recording where this clip starts
    t1: float | None = None


class LineEdit(BaseModel):
    text: str | None = None
    speaker: str | None = None
    delete: bool = False


class ItemChange(BaseModel):
    medicine_id: int | None = None
    dose: str | None = None
    timing: str | None = None
    days: int | None = Field(default=None, ge=1, le=365)
    amount: float | None = Field(default=None, gt=0, le=100)  # tablets or ml per dose
    unit: Literal["tab", "ml"] | None = None


class NewItem(BaseModel):
    medicine_id: int
    dose: str | None = None
    timing: str | None = None
    days: int | None = Field(default=None, ge=1, le=365)


class Correction(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    apply: bool = False


@router.post("/visits/{visit_id}/correct", dependencies=[Depends(require("doctor"))])
def correct(visit_id: int, body: Correction):
    """Doctor's spoken correction. apply=false shows what would change; apply=true changes it."""
    return _run(service.correct, visit_id, body.text, body.apply)


@router.post("/patients/register", dependencies=[Depends(require("compounder"))])
def register(body: Register):
    phone = (
        body.phone
        if body.phone.isdigit() and len(body.phone) == 10
        else extraction.spoken_phone(body.phone)
    )
    if not phone:
        raise HTTPException(422, "Couldn't read the phone number. Type the 10 digits.")
    out = _run(service.register, phone, body.name, body.age, body.sex, body.language)
    out["needs_consent"] = not out["patient"]["consent_at"]
    out["last"] = _run(service.last_prescription, out["patient"]["id"])
    return out


@router.post("/patients/{patient_id}/consent", dependencies=[Depends(require("compounder"))])
def consent(patient_id: int, body: Consent):
    return _run(service.record_consent, patient_id, body.yes)


@router.get("/patients/{patient_id}/last", dependencies=[Depends(require("compounder", "doctor"))])
def last(patient_id: int):
    return _run(service.last_prescription, patient_id)


@router.post("/patients/{patient_id}/queue", dependencies=[Depends(require("compounder"))])
def enqueue(patient_id: int):
    # A patient with a booked free follow-up gets the new visit linked to the old parchi.
    def run(conn, pid):
        v = service.enqueue(conn, pid)
        followups.on_enqueue(conn, v)
        return service.visit(conn, v["id"])

    return _run(run, patient_id)


@router.get("/queue", dependencies=[Depends(require("compounder", "doctor"))])
def queue():
    def run(conn):
        rows = service.queue(conn)
        for r in rows:
            r["followup"] = followups.tag(conn, r["id"])
        return rows

    return _run(run)


@router.get("/visits/{visit_id}", dependencies=[Depends(require("doctor"))])
def get_visit(visit_id: int):
    def run(conn, vid):
        v = service.visit(conn, vid)
        v["last"] = service.last_prescription(conn, v["patient_id"], vid)
        v["followup"] = followups.tag(conn, vid)
        v["referrals"] = referrals.for_visit(conn, vid)
        return v

    return _run(run, visit_id)


@router.post("/visits/{visit_id}/start", dependencies=[Depends(require("doctor"))])
def start(visit_id: int):
    return _run(service.start, visit_id)


@router.post("/visits/{visit_id}/lines", dependencies=[Depends(require("doctor"))])
def add_line(visit_id: int, body: Line):
    return _run(
        service.add_line,
        visit_id,
        body.speaker,
        body.text,
        body.unclear,
        body.voiceprint,
        body.t0,
        body.t1,
    )


@router.patch("/visits/{visit_id}/lines/{index}", dependencies=[Depends(require("doctor"))])
def edit_line(visit_id: int, index: int, body: LineEdit):
    return _run(service.edit_line, visit_id, index, body.text, body.speaker, body.delete)


@router.post("/visits/{visit_id}/end", dependencies=[Depends(require("doctor"))])
def end(visit_id: int):
    return _run(service.end, visit_id)


@router.post("/visits/{visit_id}/same-as-last", dependencies=[Depends(require("doctor"))])
def same_as_last(visit_id: int):
    return _run(service.same_as_last, visit_id)


@router.patch("/visits/{visit_id}/items/{item_id}", dependencies=[Depends(require("doctor"))])
def update_item(visit_id: int, item_id: int, body: ItemChange):
    return _run(service.update_item, visit_id, item_id, body.model_dump(exclude_unset=True))


@router.delete("/visits/{visit_id}/items/{item_id}", dependencies=[Depends(require("doctor"))])
def remove_item(visit_id: int, item_id: int):
    return _run(service.remove_item, visit_id, item_id)


@router.post("/visits/{visit_id}/items", dependencies=[Depends(require("doctor"))])
def add_item(visit_id: int, body: NewItem):
    return _run(service.add_item, visit_id, body.medicine_id, body.dose, body.timing, body.days)


class Approve(BaseModel):
    send_patient: bool = True  # WhatsApp the parchi PDF and voice note after packing
    checkin: bool = True  # one check-in after the course ends
    closing_note: str | None = Field(default=None, max_length=300)  # written by the doctor


@router.post("/visits/{visit_id}/approve", dependencies=[Depends(require("doctor"))])
def approve(visit_id: int, body: Approve | None = None):
    # Approve, then schedule the course-end check-in if the doctor wants it. Both are idempotent.
    choice = body or Approve()

    def run(conn, vid):
        v = service.approve(conn, vid, choice.send_patient, choice.checkin, choice.closing_note)
        if v.get("checkin", 1):
            followups.schedule_checkin(conn, v)
        return v

    return _run(run, visit_id)


@router.get("/stats", dependencies=[Depends(require("compounder", "doctor"))])
def stats():
    return _run(service.stats)


@router.get("/patients", dependencies=[Depends(require())])
def patients():
    return _run(service.patients_list)


@router.get(
    "/patients/{patient_id}/history",
    dependencies=[Depends(require("doctor", "pharmacist"))],
)
def history(patient_id: int):
    """Full medical history: every approved visit, its medicines, its parchi, and replies."""

    def build(conn, pid):
        visits_out = []
        for v in service.history(conn, pid):
            v.pop("transcript", None)  # the record, not the raw conversation
            v["parchi"] = f"/api/visits/{v['id']}/parchi"
            v["patient_link"] = documents.prescription_link(v["id"])
            visits_out.append(v)
        return {
            "patient": service.patient(conn, pid),
            "visits": visits_out,
            "replies": messaging.replies(conn, pid),
        }

    return _run(build, patient_id)
