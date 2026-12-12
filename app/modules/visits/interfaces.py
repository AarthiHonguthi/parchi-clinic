"""Public surface of the visits module. Other modules import only from here."""

import sqlite3
from typing import Annotated

from fastapi import Depends, HTTPException

from app.db import session
from app.modules.auth.interfaces import require
from app.modules.visits import service

__all__ = [
    "VisitError",
    "approved_waiting",
    "appointment",
    "audit",
    "clinic_of_patient",
    "clinic_of_visit",
    "find_by_phone_anywhere",
    "doctor_owns_visit",
    "enqueue",
    "find_by_phone",
    "history",
    "link_followup",
    "mark_given",
    "patient",
    "set_feeling",
    "set_reminder_mode",
    "use_final_transcript",
    "visit",
]

VisitError = service.VisitError


def appointment(conn: sqlite3.Connection, visit_id: int) -> dict:
    """The appointment slip's fields for a visit sent to a doctor."""
    return service.appointment(conn, visit_id)


def clinic_of_visit(conn: sqlite3.Connection, visit_id: int) -> int | None:
    """The hospital a visit belongs to, from any hospital. For public links and workers."""
    row = conn.execute("SELECT clinic_id FROM visit WHERE id = ?", (visit_id,)).fetchone()
    return row["clinic_id"] if row else None


def clinic_of_patient(conn: sqlite3.Connection, patient_id: int) -> int | None:
    row = conn.execute("SELECT clinic_id FROM patient WHERE id = ?", (patient_id,)).fetchone()
    return row["clinic_id"] if row else None


def find_by_phone_anywhere(conn: sqlite3.Connection, phone: str) -> dict | None:
    """The most recently seen patient with this phone in any hospital (WhatsApp replies)."""
    row = conn.execute(
        """SELECT p.* FROM patient p LEFT JOIN visit v ON v.patient_id = p.id
           WHERE p.phone = ? GROUP BY p.id
           ORDER BY MAX(COALESCE(v.created_at, p.created_at)) DESC LIMIT 1""",
        (phone,),
    ).fetchone()
    return dict(row) if row else None


def find_by_phone(conn: sqlite3.Connection, phone: str) -> dict | None:
    """The patient with this 10-digit phone number in this clinic, or None."""
    return service.find_by_phone(conn, phone)


def visit(conn: sqlite3.Connection, visit_id: int) -> dict:
    return service.visit(conn, visit_id)


def approved_waiting(conn: sqlite3.Connection) -> list[dict]:
    """Approved prescriptions the pharmacist has not given yet."""
    return service.approved_waiting(conn)


def mark_given(conn: sqlite3.Connection, visit_id: int, given: dict[int, int]) -> None:
    service.mark_given(conn, visit_id, given)


def audit(
    conn: sqlite3.Connection, actor: str, action: str, entity: str, before=None, after=None
) -> None:
    service.audit(conn, actor, action, entity, before, after)


def use_final_transcript(conn: sqlite3.Connection, visit_id: int, segments: list[dict]) -> int:
    """Swap the live clips for the whole-recording transcript. Returns sentences kept."""
    return service.use_final_transcript(conn, visit_id, segments)


def patient(conn: sqlite3.Connection, patient_id: int) -> dict:
    return service.patient(conn, patient_id)


def enqueue(conn: sqlite3.Connection, patient_id: int, doctor_id: int | None = None) -> dict:
    """Put a consented patient in the queue, for one doctor or for any (own transaction)."""
    return service.enqueue(conn, patient_id, doctor_id)


def doctor_owns_visit(visit_id: int, staff: Annotated[dict, Depends(require("doctor"))]) -> dict:
    """Route dependency: a signed-in doctor, and the visit is theirs or unassigned (else 403)."""
    with session() as conn:
        try:
            service.check_doctor(conn, visit_id, staff["id"])
        except service.VisitError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return staff


def history(conn: sqlite3.Connection, patient_id: int, limit: int | None = None) -> list[dict]:
    """The patient's approved or given visits, newest first. All of them unless a limit is given."""
    return service.history(conn, patient_id, limit)


def set_feeling(conn: sqlite3.Connection, visit_id: int, feeling: str) -> None:
    """Record the check-in answer: ok, not_ok or no_reply. Call inside a transaction."""
    service.set_feeling(conn, visit_id, feeling)


def link_followup(conn: sqlite3.Connection, visit_id: int, parent_visit_id: int) -> None:
    """Mark a visit as the free follow-up of an earlier parchi. Call inside a transaction."""
    service.link_followup(conn, visit_id, parent_visit_id)


def set_reminder_mode(
    conn: sqlite3.Connection, patient_id: int, mode: str, actor: str, times: dict | None = None
) -> dict:
    """none, call, whatsapp or both, plus optional IST times {"morning": "09:00", ...}. Saves the
    time of the choice (consent) and an audit row. Opens its own transaction. Raises VisitError
    on an unknown mode, a time outside its part of the day, or an unknown patient."""
    return service.set_reminder_mode(conn, patient_id, mode, actor, times)
