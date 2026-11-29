"""The clinic calendar: hourly appointments. Arrived sends the patient to the doctor's queue."""

import sqlite3
from datetime import UTC, datetime

from app import config
from app.db import transaction
from app.modules.visits import interfaces as visits

C = config.CLINIC_ID
KINDS = ("new", "follow_up", "review")
STATUSES = ("booked", "arrived", "done", "no_show", "cancelled")


class ScheduleError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _utc(ts: str) -> str:
    """ISO time from the browser (any offset) to stored UTC text."""
    # A "+05:30" offset in an unencoded URL arrives as " 05:30"; put the plus back.
    ts = ts.strip().replace(" ", "+") if "T" in ts else ts.strip()
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ScheduleError("Invalid date or time") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    # A booking whose visit was approved or given counts as done on the calendar.
    if d["status"] == "arrived" and d.get("visit_state") in ("approved", "given"):
        d["status"] = "done"
    return d


def between(conn: sqlite3.Connection, start: str, end: str) -> list[dict]:
    rows = conn.execute(
        """SELECT b.*, p.name, p.phone, p.age, p.sex, v.state AS visit_state
           FROM booking b JOIN patient p ON p.id = b.patient_id
           LEFT JOIN visit v ON v.id = b.visit_id
           WHERE b.clinic_id = ? AND b.starts_at >= ? AND b.starts_at < ?
           ORDER BY b.starts_at""",
        (C, _utc(start), _utc(end)),
    ).fetchall()
    return [_row(r) for r in rows]


def one(conn: sqlite3.Connection, booking_id: int) -> dict:
    row = conn.execute(
        """SELECT b.*, p.name, p.phone, p.age, p.sex, v.state AS visit_state
           FROM booking b JOIN patient p ON p.id = b.patient_id
           LEFT JOIN visit v ON v.id = b.visit_id WHERE b.id = ? AND b.clinic_id = ?""",
        (booking_id, C),
    ).fetchone()
    if not row:
        raise ScheduleError("Appointment not found", 404)
    return _row(row)


def create(
    conn: sqlite3.Connection,
    patient_id: int,
    starts_at: str,
    minutes: int,
    reason: str | None,
    kind: str,
    by: str,
) -> dict:
    if kind not in KINDS:
        raise ScheduleError("Unknown appointment type")
    visits.patient(conn, patient_id)  # 404 if the patient does not exist
    start = _utc(starts_at)
    clash = conn.execute(
        """SELECT 1 FROM booking WHERE clinic_id = ? AND status IN ('booked', 'arrived')
           AND starts_at = ?""",
        (C, start),
    ).fetchone()
    if clash:
        raise ScheduleError("That time is already booked. Pick another slot.", 409)
    with transaction(conn):
        bid = conn.execute(
            """INSERT INTO booking (clinic_id, patient_id, starts_at, minutes, reason, kind,
               created_by) VALUES (?,?,?,?,?,?,?)""",
            (C, patient_id, start, minutes, (reason or "").strip()[:200] or None, kind, by),
        ).lastrowid
        visits.audit(conn, by, "book", f"booking:{bid}")
    return one(conn, bid)


def set_status(conn: sqlite3.Connection, booking_id: int, status: str, by: str) -> dict:
    if status not in STATUSES:
        raise ScheduleError("Unknown status")
    b = one(conn, booking_id)
    visit_id = b["visit_id"]
    if status == "arrived" and not visit_id:
        try:
            visit_id = visits.enqueue(conn, b["patient_id"])["id"]
        except visits.VisitError as exc:
            raise ScheduleError(str(exc), exc.status) from exc
    with transaction(conn):
        conn.execute(
            "UPDATE booking SET status = ?, visit_id = ? WHERE id = ?",
            (status, visit_id, booking_id),
        )
        visits.audit(conn, by, f"booking_{status}", f"booking:{booking_id}")
    return one(conn, booking_id)
