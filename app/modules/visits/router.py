from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app import config
from app.db import session, transaction
from app.modules.auth import interfaces as auth
from app.modules.auth.interfaces import require
from app.modules.documents import interfaces as documents
from app.modules.extraction import interfaces as extraction
from app.modules.followups import interfaces as followups
from app.modules.messaging import interfaces as messaging
from app.modules.referrals import interfaces as referrals
from app.modules.reminders import interfaces as reminders
from app.modules.visits import service
from app.modules.visits.interfaces import doctor_owns_visit as own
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


@router.post("/visits/{visit_id}/correct", dependencies=[Depends(own)])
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


class Enqueue(BaseModel):
    doctor_id: int | None = None
    reason: str | None = Field(default=None, max_length=500)


class Problem(BaseModel):
    problem: str = Field(max_length=500)


@router.get("/doctors", dependencies=[Depends(require())])
def doctors():
    with session() as conn:
        return auth.doctors(conn)


@router.post("/doctors/suggest", dependencies=[Depends(require("compounder"))])
def suggest_doctors(body: Problem):
    """The problem (AI, else keyword rules) to specializations, then this clinic's doctors who
    have one, best match first. The compounder picks; nothing is assigned here."""
    out = extraction.suggest_specialties(body.problem, list(auth.SPECIALIZATIONS))
    rank = {s: i for i, s in enumerate(out["specialties"])}
    with session() as conn:
        everyone = auth.doctors(conn)
    matched = sorted(
        (d for d in everyone if d["specialization"] in rank),
        key=lambda d: (rank[d["specialization"]], d["name"]),
    )
    ids = {d["id"] for d in matched}
    return out | {"doctors": matched, "others": [d for d in everyone if d["id"] not in ids]}


@router.post("/patients/{patient_id}/queue", dependencies=[Depends(require("compounder"))])
def enqueue(patient_id: int, body: Enqueue | None = None):
    body = body or Enqueue()

    # A patient with a booked free follow-up gets the new visit linked to the old parchi.
    def run(conn, pid):
        if body.doctor_id is not None and not auth.doctor(conn, body.doctor_id):
            raise VisitError("Pick a doctor from the list", 422)
        v = service.enqueue(conn, pid, body.doctor_id, body.reason)
        followups.on_enqueue(conn, v)
        if body.doctor_id is not None:
            if followups.tag(conn, v["id"]):
                service.waive_fee(conn, v["id"])
            _send_slip(conn, v["id"])
        return service.visit(conn, v["id"]) | {"slip": _slip_status(v["id"])}

    return _run(run, patient_id)


def _send_slip(conn, visit_id: int) -> None:
    """The appointment slip PDF to the patient's WhatsApp, through the outbox (rule 9)."""
    s = service.appointment(conn, visit_id)
    lines = [
        f"Hi {s['patient']}, your appointment at {s['hospital']} is confirmed.",
        f"Doctor: {s['doctor']}" + (f" ({s['specialization']})" if s["specialization"] else ""),
        f"Token: {s['token']} - expected around {s['expected_at']}",
    ]
    if s["fee"]:
        lines.append(f"Fee: {s['fee']}")
    link = documents.slip_pdf_link(visit_id)
    with transaction(conn):
        messaging.notify(
            conn,
            service.visit(conn, visit_id)["patient_id"],
            visit_id,
            "appointment",
            "\n".join(lines),
            {
                "url": link,
                "pdf_url": config.public_url(link),
                "name": f"Appointment-{s['token']}.pdf",
            },
            f"appt-{visit_id}",
        )


def _slip_status(visit_id: int) -> str:
    return "whatsapp" if config.key_status()["whatsapp"] else "in_app"


@router.get("/queue")
def queue(staff: Annotated[dict, Depends(require("compounder", "doctor"))]):
    def run(conn):
        rows = service.queue(conn, staff["id"] if staff["role"] == "doctor" else None)
        for r in rows:
            r["followup"] = followups.tag(conn, r["id"])
        return rows

    return _run(run)


@router.get("/visits/{visit_id}", dependencies=[Depends(own)])
def get_visit(visit_id: int):
    def run(conn, vid):
        v = service.visit(conn, vid)
        v["last"] = service.last_prescription(conn, v["patient_id"], vid)
        v["followup"] = followups.tag(conn, vid)
        v["referrals"] = referrals.for_visit(conn, vid)
        return v

    return _run(run, visit_id)


@router.post("/visits/{visit_id}/start")
def start(visit_id: int, staff: Annotated[dict, Depends(own)]):
    return _run(service.start, visit_id, staff["id"])


@router.post("/visits/{visit_id}/lines", dependencies=[Depends(own)])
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


@router.patch("/visits/{visit_id}/lines/{index}", dependencies=[Depends(own)])
def edit_line(visit_id: int, index: int, body: LineEdit):
    return _run(service.edit_line, visit_id, index, body.text, body.speaker, body.delete)


@router.post("/visits/{visit_id}/end", dependencies=[Depends(own)])
def end(visit_id: int):
    return _run(service.end, visit_id)


@router.post("/visits/{visit_id}/same-as-last", dependencies=[Depends(own)])
def same_as_last(visit_id: int):
    return _run(service.same_as_last, visit_id)


@router.patch("/visits/{visit_id}/items/{item_id}", dependencies=[Depends(own)])
def update_item(visit_id: int, item_id: int, body: ItemChange):
    return _run(service.update_item, visit_id, item_id, body.model_dump(exclude_unset=True))


@router.delete("/visits/{visit_id}/items/{item_id}", dependencies=[Depends(own)])
def remove_item(visit_id: int, item_id: int):
    return _run(service.remove_item, visit_id, item_id)


@router.post("/visits/{visit_id}/items", dependencies=[Depends(own)])
def add_item(visit_id: int, body: NewItem):
    return _run(service.add_item, visit_id, body.medicine_id, body.dose, body.timing, body.days)


class Approve(BaseModel):
    send_patient: bool = True  # WhatsApp the parchi PDF and voice note after packing
    checkin: bool = True  # one check-in after the course ends
    closing_note: str | None = Field(default=None, max_length=300)  # written by the doctor


@router.post("/visits/{visit_id}/approve", dependencies=[Depends(own)])
def approve(visit_id: int, body: Approve | None = None):
    # Approve, then send the parchi PDF and voice note to the patient (the doctor's approval is
    # the trigger, 12 Dec), schedule the course-end check-in if the doctor wants it, and the dose
    # reminders (they ring only if the patient chose reminders). All idempotent.
    choice = body or Approve()

    def run(conn, vid):
        first = service.visit(conn, vid)["state"] == "draft"
        v = service.approve(conn, vid, choice.send_patient, choice.checkin, choice.closing_note)
        if first:  # a double tap sends nothing twice
            with transaction(conn):
                messaging.prescription_given(conn, v)
        if v.get("checkin", 1):
            followups.schedule_checkin(conn, v)
        reminders.schedule_for_visit(conn, v)
        return v

    return _run(run, visit_id)


@router.get("/stats")
def stats(staff: Annotated[dict, Depends(require("compounder", "doctor"))]):
    return _run(service.stats, staff["id"] if staff["role"] == "doctor" else None)


@router.get("/patients", dependencies=[Depends(require())])
def patients():
    return _run(service.patients_list)


@router.get("/visit-log", dependencies=[Depends(require())])
def visit_log(
    start: Annotated[str, Query(description="ISO time with offset, e.g. the IST midnight")],
    end: Annotated[str, Query(description="ISO time with offset, exclusive")],
):
    """Done visits between two times, newest first: the Patients page's day-by-day log."""
    return _run(service.visits_between, start, end)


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
