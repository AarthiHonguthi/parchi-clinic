"""Public surface of the followups module. Other modules import only from here."""

import sqlite3
from datetime import datetime

from app.modules.followups import service

__all__ = ["on_enqueue", "schedule_checkin", "sweep", "tag"]


def schedule_checkin(conn: sqlite3.Connection, visit: dict) -> int | None:
    """Call after approve. Creates the one course-end check-in, if the course has days."""
    return service.schedule_checkin(conn, visit)


def on_enqueue(conn: sqlite3.Connection, visit: dict) -> None:
    """Call after a patient joins the queue. Links a booked free follow-up to its parchi."""
    service.on_enqueue(conn, visit)


def tag(conn: sqlite3.Connection, visit_id: int) -> dict | None:
    """Free follow-up details for the doctor, or None for an ordinary visit."""
    return service.tag(conn, visit_id)


def sweep(conn: sqlite3.Connection, now: datetime | None = None) -> dict:
    """Send due check-ins and close unanswered ones. The worker runs this every minute."""
    return service.sweep(conn, now)
