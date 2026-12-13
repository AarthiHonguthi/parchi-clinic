"""Public surface of the reminders module. Other modules import only from here."""

import sqlite3
from datetime import datetime

from app.modules.reminders import service

__all__ = [
    "ReminderError",
    "answer_message",
    "open_reminder",
    "schedule_for_visit",
    "sweep",
    "visit_summary",
]

ReminderError = service.ReminderError


def schedule_for_visit(conn: sqlite3.Connection, visit: dict) -> int:
    """Call after approve. One dose reminder per dose time for the course. Idempotent. Whether
    each one rings or messages depends on the patient's choice when it is due."""
    return service.schedule_for_visit(conn, visit)


def sweep(conn: sqlite3.Connection, now: datetime | None = None) -> dict:
    """Start due reminders, ring / retry / give up calls, close unanswered messages."""
    return service.sweep(conn, now)


def open_reminder(conn: sqlite3.Connection, patient_id: int) -> int | None:
    """The patient's latest WhatsApp dose reminder still waiting for an answer, or None."""
    return service.open_reminder(conn, patient_id)


def answer_message(
    conn: sqlite3.Connection,
    reminder_id: int,
    patient_id: int,
    text: str = "",
    answer: str | None = None,
    source: str = "whatsapp_button",
) -> dict:
    """A WhatsApp button ('yes' / 'later' / 'no') or typed reply. Raises ReminderError if the
    reminder is not this patient's (404) or already answered (409). An unreadable typed reply
    returns heard=None and leaves it open."""
    return service.answer_message(conn, reminder_id, patient_id, text, answer, source)


def visit_summary(conn: sqlite3.Connection, visit_id: int) -> dict:
    """Per medicine on one parchi: doses taken, said no, and missed or not answered."""
    return service.visit_summary(conn, visit_id)
