"""Public surface of the visits module. Other modules import only from here."""

import sqlite3

from app.modules.visits import service

__all__ = [
    "enqueue",
    "history",
    "patient",
    "use_final_transcript",
    "VisitError",
    "approved_waiting",
    "audit",
    "mark_given",
    "visit",
]

VisitError = service.VisitError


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


def history(conn: sqlite3.Connection, patient_id: int) -> list[dict]:
    """Every approved or given visit for a patient, newest first."""
    return service.history(conn, patient_id)


def patient(conn: sqlite3.Connection, patient_id: int) -> dict:
    return service.patient(conn, patient_id)


def enqueue(conn: sqlite3.Connection, patient_id: int) -> dict:
    """Put a consented patient in the doctor's queue (opens its own transaction)."""
    return service.enqueue(conn, patient_id)
