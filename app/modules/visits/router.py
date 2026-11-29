from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import session
from app.modules.extraction import interfaces as extraction
from app.modules.followups import interfaces as followups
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


class Consent(BaseModel):
    yes: bool


class Line(BaseModel):
    speaker: str = "auto"  # labelled from the words; "Doctor"/"Patient" forces it
    text: str
    unclear: bool = False
    voiceprint: list[float] | None = Field(default=None, max_length=1024)


class LineEdit(BaseModel):
    text: str | None = None
    speaker: str | None = None
    delete: bool = False


class ItemChange(BaseModel):
    medicine_id: int | None = None
    dose: str | None = None
    timing: str | None = None
    days: int | None = Field(default=None, ge=1, le=365)


class NewItem(BaseModel):
    medicine_id: int
    dose: str | None = None
    timing: str | None = None
    days: int | None = Field(default=None, ge=1, le=365)


class Correction(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    apply: bool = False


@router.post("/visits/{visit_id}/correct")
def correct(visit_id: int, body: Correction):
    """Doctor's spoken correction. apply=false shows what would change; apply=true changes it."""
    return _run(service.correct, visit_id, body.text, body.apply)


@router.post("/patients/register")
def register(body: Register):
    phone = (
        body.phone
        if body.phone.isdigit() and len(body.phone) == 10
        else extraction.spoken_phone(body.phone)
    )
    if not phone:
        raise HTTPException(422, "Phone number samajh nahi aaya. 10 digits boliye ya likhiye.")
    out = _run(service.register, phone, body.name, body.age, body.sex)
    out["needs_consent"] = not out["patient"]["consent_at"]
    out["last"] = _run(service.last_prescription, out["patient"]["id"])
    return out


@router.post("/patients/{patient_id}/consent")
def consent(patient_id: int, body: Consent):
    return _run(service.record_consent, patient_id, body.yes)


@router.get("/patients/{patient_id}/last")
def last(patient_id: int):
    return _run(service.last_prescription, patient_id)


@router.post("/patients/{patient_id}/queue")
def enqueue(patient_id: int):
    # A patient with a booked free follow-up gets the new visit linked to the old parchi.
    def run(conn, pid):
        v = service.enqueue(conn, pid)
        followups.on_enqueue(conn, v)
        return service.visit(conn, v["id"])

    return _run(run, patient_id)


@router.get("/queue")
def queue():
    def run(conn):
        rows = service.queue(conn)
        for r in rows:
            r["followup"] = followups.tag(conn, r["id"])
        return rows

    return _run(run)


@router.get("/visits/{visit_id}")
def get_visit(visit_id: int):
    def run(conn, vid):
        v = service.visit(conn, vid)
        v["last"] = service.last_prescription(conn, v["patient_id"], vid)
        v["followup"] = followups.tag(conn, vid)
        v["referrals"] = referrals.for_visit(conn, vid)
        return v

    return _run(run, visit_id)


@router.post("/visits/{visit_id}/start")
def start(visit_id: int):
    return _run(service.start, visit_id)


@router.post("/visits/{visit_id}/lines")
def add_line(visit_id: int, body: Line):
    return _run(service.add_line, visit_id, body.speaker, body.text, body.unclear, body.voiceprint)


@router.patch("/visits/{visit_id}/lines/{index}")
def edit_line(visit_id: int, index: int, body: LineEdit):
    return _run(service.edit_line, visit_id, index, body.text, body.speaker, body.delete)


@router.post("/visits/{visit_id}/end")
def end(visit_id: int):
    return _run(service.end, visit_id)


@router.post("/visits/{visit_id}/same-as-last")
def same_as_last(visit_id: int):
    return _run(service.same_as_last, visit_id)


@router.patch("/visits/{visit_id}/items/{item_id}")
def update_item(visit_id: int, item_id: int, body: ItemChange):
    return _run(service.update_item, visit_id, item_id, body.model_dump(exclude_unset=True))


@router.delete("/visits/{visit_id}/items/{item_id}")
def remove_item(visit_id: int, item_id: int):
    return _run(service.remove_item, visit_id, item_id)


@router.post("/visits/{visit_id}/items")
def add_item(visit_id: int, body: NewItem):
    return _run(service.add_item, visit_id, body.medicine_id, body.dose, body.timing, body.days)


@router.post("/visits/{visit_id}/approve")
def approve(visit_id: int):
    # Approve, then schedule the one course-end check-in. Both are idempotent.
    def run(conn, vid):
        v = service.approve(conn, vid)
        followups.schedule_checkin(conn, v)
        return v

    return _run(run, visit_id)


@router.get("/stats")
def stats():
    return _run(service.stats)


@router.get("/patients")
def patients():
    return _run(service.patients_list)
