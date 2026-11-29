"""Public surface of the messaging module. Other modules import only from here."""

import sqlite3

from app.modules.messaging import service

__all__ = ["prescription_given", "replies"]


def prescription_given(conn: sqlite3.Connection, visit: dict) -> None:
    """Queue the patient's voice note and medicine photos. Call inside the give transaction."""
    service.prescription_given(conn, visit)


def replies(conn: sqlite3.Connection, patient_id: int) -> list[dict]:
    """What the patient sent back, oldest first."""
    rows = conn.execute(
        """SELECT text, created_at FROM patient_message
           WHERE patient_id = ? AND direction = 'in' ORDER BY id""",
        (patient_id,),
    ).fetchall()
    return [dict(r) for r in rows]
