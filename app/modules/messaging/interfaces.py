"""Public surface of the messaging module. Other modules import only from here."""

import sqlite3

from app.modules.messaging import service

__all__ = ["prescription_given"]


def prescription_given(conn: sqlite3.Connection, visit: dict) -> None:
    """Queue the patient's voice note and medicine photos. Call inside the give transaction."""
    service.prescription_given(conn, visit)
