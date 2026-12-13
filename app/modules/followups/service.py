import sqlite3
from datetime import date, datetime, timedelta

from app import config
from app.db import transaction
from app.modules.documents import interfaces as documents
from app.modules.messaging import interfaces as messaging
from app.modules.reminders import interfaces as reminders
from app.modules.visits import interfaces as visits
from app.tenant import cid

# Free follow-up is valid for this many days after the course ends (open question, default 7).
WINDOW_DAYS = 7
# With no answer after this many days the check-in is closed as no_reply and never resent.
NO_REPLY_DAYS = 2
# 09:00 IST, stored in UTC.
CHECKIN_TIME_UTC = "03:30:00"

ASK = "Namaste {name}. Aapki dawai ka course poora ho gaya. Ab kaisa lag raha hai?"
OPTIONS = ["Theek hoon", "Abhi theek nahi"]
THANKS_OK = "Accha laga sunke. Apna dhyan rakhiye."
THANKS_NOT_OK = (
    "Dhyan dene ke liye shukriya. Isi parchi par aapka muft revisit hai, koi extra paisa nahi "
    "lagega. Clinic aapko jaldi time batayegi."
)
BOOKED = (
    "Aapka muft follow-up {day}, {session} ko hai. Token number {token}. "
    "Purani parchi saath laaiye."
)
SESSION_WORDS = {"subah": "subah", "shaam": "shaam"}


def summary_text(summary: dict) -> str:
    """The WhatsApp message: per medicine, doses taken and doses missed, then a total."""
    t = summary["total"]
    if not t["asked"]:
        return "Dose reminders ka koi jawab record nahi hua, isliye dawai ka hisaab nahi bana."
    lines = [
        f"- {m['medicine']}: {m['taken']} li, {m['not_taken'] + m['missed']} chhooti"
        for m in summary["medicines"]
        if m["asked"]
    ]
    head = "Aapki dawai ka hisaab:"
    tail = f"Kul {t['asked']} dose mein se {t['taken']} li, {t['not_taken'] + t['missed']} chhooti."
    return "\n".join([head, *lines, tail])


class FollowupError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _day(ts: str) -> date:
    return date.fromisoformat(ts[:10])


def _reminder(conn: sqlite3.Connection, reminder_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM reminder WHERE id = ? AND clinic_id = ? AND kind = 'checkin'",
        (reminder_id, cid()),
    ).fetchone()
    if not row:
        raise FollowupError("check-in not found", 404)
    return dict(row)


# ---------- check-in ----------


def schedule_checkin(conn: sqlite3.Connection, visit: dict) -> int | None:
    """One check-in the morning after the longest course ends. No days said, no check-in."""
    if visit["state"] not in ("approved", "given"):
        return None
    days = max((i["days"] or 0 for i in visit["items"]), default=0)
    if days <= 0:
        return None
    existing = conn.execute(
        "SELECT id FROM reminder WHERE visit_id = ? AND kind = 'checkin'", (visit["id"],)
    ).fetchone()
    if existing:
        return existing["id"]
    start = _day(visit["approved_at"]) if visit["approved_at"] else config.today()
    due = f"{(start + timedelta(days=days)).isoformat()} {CHECKIN_TIME_UTC}"
    with transaction(conn):
        rid = conn.execute(
            """INSERT INTO reminder (clinic_id, visit_id, due_at, slot, kind)
               VALUES (?, ?, ?, 'course_end', 'checkin')""",
            (cid(), visit["id"], due),
        ).lastrowid
    return rid


def _send(conn: sqlite3.Connection, r: dict) -> None:
    v = visits.visit(conn, r["visit_id"])
    name = v["patient"]["name"] or ""
    messaging.notify(
        conn,
        v["patient_id"],
        v["id"],
        "checkin",
        ASK.format(name=name).replace("  ", " "),
        {"reminder_id": r["id"], "options": OPTIONS, "name": name},
        f"checkin-{r['id']}",
    )
    conn.execute("UPDATE reminder SET status = 'sent' WHERE id = ?", (r["id"],))


def send_due(conn: sqlite3.Connection, now: datetime | None = None) -> int:
    """Send every check-in that is due. Safe to run often: each one goes out once."""
    now_ts = _ts(now or config.now())
    rows = conn.execute(
        """SELECT * FROM reminder WHERE clinic_id = ? AND kind = 'checkin'
           AND status = 'pending' AND due_at <= ? ORDER BY due_at""",
        (cid(), now_ts),
    ).fetchall()
    for r in rows:
        with transaction(conn):
            _send(conn, dict(r))
    return len(rows)


def close_unanswered(conn: sqlite3.Connection, now: datetime | None = None) -> int:
    """No answer after NO_REPLY_DAYS: mark no_reply and stop. Never resent."""
    cutoff = _ts((now or config.now()) - timedelta(days=NO_REPLY_DAYS))
    rows = conn.execute(
        """SELECT id, visit_id FROM reminder WHERE clinic_id = ? AND kind = 'checkin'
           AND status = 'sent' AND due_at <= ?""",
        (cid(), cutoff),
    ).fetchall()
    for r in rows:
        with transaction(conn):
            conn.execute("UPDATE reminder SET status = 'no_reply' WHERE id = ?", (r["id"],))
            visits.set_feeling(conn, r["visit_id"], "no_reply")
    return len(rows)


def sweep(conn: sqlite3.Connection, now: datetime | None = None) -> dict:
    return {"sent": send_due(conn, now), "closed": close_unanswered(conn, now)}


def send_now(conn: sqlite3.Connection, reminder_id: int) -> dict:
    """Demo shortcut: send this check-in now instead of waiting for the course to end."""
    r = _reminder(conn, reminder_id)
    if r["status"] != "pending":
        raise FollowupError("This check-in was already sent", 409)
    with transaction(conn):
        _send(conn, r)
        visits.audit(conn, "compounder", "checkin_send_now", f"reminder:{reminder_id}")
    return _reminder(conn, reminder_id)


def open_checkin(conn: sqlite3.Connection, patient_id: int) -> int | None:
    """The patient's latest check-in still waiting for an answer, if any."""
    for r in conn.execute(
        """SELECT id, visit_id FROM reminder WHERE clinic_id = ? AND kind = 'checkin'
           AND status = 'sent' ORDER BY due_at DESC, id DESC""",
        (cid(),),
    ).fetchall():
        if visits.visit(conn, r["visit_id"])["patient_id"] == patient_id:
            return r["id"]
    return None


def answer(
    conn: sqlite3.Connection,
    reminder_id: int,
    ok: bool,
    said: str | None = None,
    patient_id: int | None = None,
) -> dict:
    """Record the check-in answer. `said` keeps the patient's own words (a WhatsApp reply);
    `patient_id`, when given, must own the check-in, so one number can't answer another's."""
    r = _reminder(conn, reminder_id)
    v = visits.visit(conn, r["visit_id"])
    if patient_id is not None and v["patient_id"] != patient_id:
        raise FollowupError("check-in not found", 404)
    if r["status"] == "answered":
        return r
    if r["status"] != "sent":
        raise FollowupError("This check-in is not open", 409)
    feeling = "ok" if ok else "not_ok"
    with transaction(conn):
        conn.execute(
            """UPDATE reminder SET status = 'answered', answer = ?, answered_at = datetime('now')
               WHERE id = ?""",
            (feeling, reminder_id),
        )
        visits.set_feeling(conn, v["id"], feeling)
        messaging.record_reply(
            conn, v["patient_id"], said or OPTIONS[0 if ok else 1], {"checkin": reminder_id}
        )
        messaging.notify(
            conn,
            v["patient_id"],
            v["id"],
            "text",
            THANKS_OK if ok else THANKS_NOT_OK,
            {},
            f"checkin-thanks-{reminder_id}",
        )
        messaging.notify(
            conn,
            v["patient_id"],
            v["id"],
            "text",
            summary_text(reminders.visit_summary(conn, v["id"])),
            {},
            f"checkin-summary-{reminder_id}",
        )
    return _reminder(conn, reminder_id)


# ---------- free follow-up ----------


def _course_end(r: dict) -> date:
    return _day(r["due_at"])


def _appointment(conn: sqlite3.Connection, visit_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM appointment WHERE visit_id = ?", (visit_id,)).fetchone()
    return dict(row) if row else None


def _card(conn: sqlite3.Connection, visit_id: int) -> dict:
    v = visits.visit(conn, visit_id)
    p = v["patient"]
    reply = conn.execute(
        """SELECT answered_at FROM reminder WHERE visit_id = ? AND kind = 'checkin'""",
        (visit_id,),
    ).fetchone()
    return {
        "visit_id": v["id"],
        "patient_id": p["id"],
        "name": p["name"],
        "phone": p["phone"],
        "age": p["age"],
        "sex": p["sex"],
        "parchi_date": v["approved_at"],
        "complaints": v["complaints"],
        "feeling": v["feeling"],
        "answered_at": reply["answered_at"] if reply else None,
        "items": [
            {"brand": i["brand"], "dose": i["dose"], "days": i["days"]}
            for i in v["items"]
            if i["brand"]
        ],
    }


def board(conn: sqlite3.Connection, today: date | None = None) -> dict:
    """What the compounder sees: who needs booking, who is booked, which check-ins are coming."""
    today = today or config.today()
    needs, booked, upcoming = [], [], []
    for r in conn.execute(
        "SELECT * FROM reminder WHERE clinic_id = ? AND kind = 'checkin' ORDER BY due_at",
        (cid(),),
    ).fetchall():
        r = dict(r)
        appt = _appointment(conn, r["visit_id"])
        valid_until = _course_end(r) + timedelta(days=WINDOW_DAYS)
        if r["status"] == "pending":
            upcoming.append(
                _card(conn, r["visit_id"]) | {"reminder_id": r["id"], "due_at": r["due_at"]}
            )
        elif r["answer"] == "not_ok" and not appt and today <= valid_until:
            needs.append(
                _card(conn, r["visit_id"])
                | {"reminder_id": r["id"], "valid_until": valid_until.isoformat()}
            )
        if appt and appt["status"] == "booked":
            booked.append(_card(conn, r["visit_id"]) | {"appointment": appt})
    return {"needs_booking": needs, "booked": booked, "upcoming_checkins": upcoming}


def book(conn: sqlite3.Connection, visit_id: int, slot_date: str, session: str) -> dict:
    if session not in SESSION_WORDS:
        raise FollowupError("Session must be subah or shaam", 422)
    try:
        day = date.fromisoformat(slot_date)
    except ValueError as exc:
        raise FollowupError("Date must look like 2026-12-01", 422) from exc
    r = conn.execute(
        "SELECT * FROM reminder WHERE visit_id = ? AND kind = 'checkin'", (visit_id,)
    ).fetchone()
    if not r or r["answer"] != "not_ok":
        raise FollowupError("Free follow-up is only for a patient who said abhi theek nahi", 409)
    if _appointment(conn, visit_id):
        raise FollowupError("This parchi already has its free follow-up", 409)
    valid_until = _course_end(dict(r)) + timedelta(days=WINDOW_DAYS)
    if day < config.today() or day > valid_until:
        raise FollowupError(
            f"Pick a date from today to {valid_until.isoformat()} (free follow-up window)", 422
        )
    v = visits.visit(conn, visit_id)
    with transaction(conn):
        token = conn.execute(
            """SELECT COALESCE(MAX(token_no), 0) + 1 FROM appointment
               WHERE clinic_id = ? AND slot_date = ? AND session = ?""",
            (cid(), day.isoformat(), session),
        ).fetchone()[0]
        aid = conn.execute(
            """INSERT INTO appointment (clinic_id, patient_id, visit_id, slot_date, session,
               token_no, fee_paise) VALUES (?, ?, ?, ?, ?, ?, 0)""",
            (cid(), v["patient_id"], visit_id, day.isoformat(), session, token),
        ).lastrowid
        visits.audit(conn, "compounder", "book_followup", f"appointment:{aid}")
        messaging.notify(
            conn,
            v["patient_id"],
            visit_id,
            "text",
            BOOKED.format(day=day.strftime("%d %b"), session=SESSION_WORDS[session], token=token),
            {"appointment_id": aid},
            f"booking-{aid}",
        )
    return _appointment(conn, visit_id)


def on_enqueue(conn: sqlite3.Connection, visit: dict) -> None:
    """A booked patient joins the queue: link the new visit to the old parchi, mark arrived."""
    if visit["state"] != "queued" or visit["parent_visit_id"]:
        return
    appt = conn.execute(
        """SELECT * FROM appointment WHERE patient_id = ? AND status = 'booked'
           ORDER BY slot_date, token_no LIMIT 1""",
        (visit["patient_id"],),
    ).fetchone()
    if not appt:
        return
    with transaction(conn):
        visits.link_followup(conn, visit["id"], appt["visit_id"])
        conn.execute(
            "UPDATE appointment SET status = 'arrived', followup_visit_id = ? WHERE id = ?",
            (visit["id"], appt["id"]),
        )


def tag(conn: sqlite3.Connection, visit_id: int) -> dict | None:
    """For the doctor: is this visit a free follow-up, and of which parchi?"""
    appt = conn.execute(
        "SELECT * FROM appointment WHERE followup_visit_id = ?", (visit_id,)
    ).fetchone()
    if not appt:
        return None
    card = _card(conn, appt["visit_id"])
    said = messaging.replies(conn, card["patient_id"])
    return card | {
        "free": True,
        "token_no": appt["token_no"],
        "replies": [m["text"] for m in said[-3:]],
    }


def summaries(conn: sqlite3.Connection) -> dict[int, str]:
    """For the Patients tab: patient id -> link to the medicine summary of their latest
    parchi that has a check-in."""
    rows = conn.execute(
        """SELECT v.patient_id, MAX(v.id) AS visit_id FROM reminder r
           JOIN visit v ON v.id = r.visit_id
           WHERE r.clinic_id = ? AND r.kind = 'checkin' GROUP BY v.patient_id""",
        (cid(),),
    ).fetchall()
    return {r["patient_id"]: documents.summary_link(r["visit_id"]) for r in rows}
