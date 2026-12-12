"""Public surface of the messaging module. Other modules import only from here."""

import sqlite3

from app.modules.messaging import service

__all__ = [
    "delivery_failed",
    "notify",
    "prescription_given",
    "record_reply",
    "replies",
    "requeue_reengagement",
]


def delivery_failed(conn: sqlite3.Connection, wa_message_id: str, error: str) -> bool:
    """Meta reported a sent message as failed: mark its outbox row failed with the reason.
    Returns False if no outbox row sent that message."""
    return service.delivery_failed(conn, wa_message_id, error)


def prescription_given(conn: sqlite3.Connection, visit: dict) -> None:
    """Queue the patient's parchi PDF, voice note and medicine photos. Called when the doctor
    approves, inside a transaction."""
    service.prescription_given(conn, visit)


def notify(
    conn: sqlite3.Connection,
    patient_id: int,
    visit_id: int | None,
    kind: str,
    text: str,
    payload: dict,
    dedupe_key: str,
) -> bool:
    """Send one fixed-template message. Returns False if this dedupe_key was already sent."""
    return service.notify(conn, patient_id, visit_id, kind, text, payload, dedupe_key)


def record_reply(conn: sqlite3.Connection, patient_id: int, text: str, payload: dict) -> None:
    """Store something the patient sent, for example a check-in button tap."""
    service.reply(conn, patient_id, text, payload)


def replies(conn: sqlite3.Connection, patient_id: int) -> list[dict]:
    """Everything the patient sent, oldest first: [{text, created_at}]."""
    return service.replies(conn, patient_id)


def requeue_reengagement(conn: sqlite3.Connection, patient_id: int) -> int:
    """The patient messaged the clinic number: retry their messages that failed only because the
    24-hour window was closed. Returns how many were queued again."""
    return service.requeue_reengagement(conn, patient_id)
