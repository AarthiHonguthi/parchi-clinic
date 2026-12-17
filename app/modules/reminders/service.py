"""Dose reminders, the way the patient chose: a call from Saathi, a WhatsApp message, both, or none.

One reminder per dose time (morning 08:00, afternoon 13:00, night 20:00 IST) covering every
medicine due then. The worker runs sweep() every few seconds:

  pending  --due-->  calling (call / both)  or  sent (whatsapp)  or  skipped (none)
  calling: call 1 rings RING_SECONDS. Answered -> Saathi asks, no second call.
           Not answered -> call 2 after RETRY_SECONDS. Not answered again ->
           'both': the WhatsApp message goes out; 'call': every medicine is not_answered.
  sent:    a button or a typed reply answers it; no reply in REPLY_MINUTES -> not_answered.

The history (dose_event) is add-only. Times are stored in UTC and shown in IST.
"""

import json
import logging
import sqlite3
from datetime import date, datetime, timedelta

from app import config
from app.db import transaction
from app.modules.extraction import interfaces as extraction
from app.modules.messaging import interfaces as messaging
from app.modules.reminders import agent, audio, intents, lines
from app.modules.visits import interfaces as visits
from app.providers import groq, twilio
from app.providers.base import ProviderUnavailable
from app.tenant import cid

log = logging.getLogger("parchi.reminders")
C = config.CLINIC_ID
IST = timedelta(hours=5, minutes=30)
FMT = "%Y-%m-%d %H:%M:%S"

SLOTS = ("morning", "afternoon", "night")
# Defaults; each patient has their own (patient.remind_morning / _afternoon / _night, IST).
SLOT_IST = {"morning": "09:00", "afternoon": "13:00", "night": "21:00"}
# A reminder the worker finds more than this late (laptop was off) is dropped, not rung.
LATE_MINUTES = 60
# An answered call where nobody says anything for this long is closed.
IDLE_SECONDS = 120
# A real call also needs time to connect and, on a Twilio trial, for Twilio's notice and the
# key press. Twilio's status callback normally ends a missed call first; this is the backstop.
REAL_CALL_GRACE_SECONDS = 60


class ReminderError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def ring_seconds() -> int:
    return int(config.env("REMINDER_RING_SECONDS") or 30)


def retry_seconds() -> int:
    return int(config.env("REMINDER_RETRY_SECONDS") or 300)


def reply_minutes() -> int:
    return int(config.env("REMINDER_REPLY_MINUTES") or 120)


def _ts(dt: datetime) -> str:
    return dt.strftime(FMT)


def _dt(ts: str) -> datetime:
    return datetime.strptime(ts, FMT).replace(tzinfo=config.now().tzinfo)


def ist_day(dt: datetime) -> date:
    return (dt + IST).date()


def times_of(patient: dict) -> dict[str, str]:
    """The patient's own reminder times (IST), falling back to the defaults."""
    return {s: patient.get(f"remind_{s}") or SLOT_IST[s] for s in SLOTS}


def due_utc(day: date, slot: str, times: dict[str, str] | None = None) -> str:
    """09:00 IST on that day -> '...03:30:00' UTC."""
    hh, mm = map(int, (times or SLOT_IST)[slot].split(":"))
    local = datetime(day.year, day.month, day.day, hh, mm)
    return (local - IST).strftime(FMT)


def slots_of(dose: str | None) -> list[str]:
    """'1-0-1' -> ['morning', 'night']. SOS, missing or odd codes -> no reminder."""
    parts = (dose or "").split("-")
    if len(parts) != 3:
        return []
    return [s for s, p in zip(SLOTS, parts, strict=True) if p.strip() not in ("", "0")]


def slot_now(now: datetime) -> str:
    h = (now + IST).hour
    return "morning" if h < 11 else "afternoon" if h < 17 else "night"


# ---------- scheduling ----------


def schedule_for_visit(conn: sqlite3.Connection, visit: dict) -> int:
    """After approve: one reminder per dose time for the whole course. Created for every
    approved visit; whether it rings depends on the patient's choice at the time it is due, so
    choosing later still works. Idempotent. Returns how many were created."""
    if visit["state"] not in ("approved", "given"):
        return 0
    if conn.execute(
        "SELECT 1 FROM reminder WHERE visit_id = ? AND kind = 'dose' LIMIT 1", (visit["id"],)
    ).fetchone():
        return 0
    now = config.now()
    start = ist_day(_dt(visit["approved_at"])) if visit.get("approved_at") else ist_day(now)
    rows = []
    times = times_of(visit["patient"])
    longest = max((i["days"] or 0 for i in visit["items"]), default=0)
    for offset in range(longest):
        day = start + timedelta(days=offset)
        for slot in SLOTS:
            due = due_utc(day, slot, times)
            if due <= _ts(now):
                continue
            ids = [
                i["id"]
                for i in visit["items"]
                if i["medicine_id"] and slot in slots_of(i["dose"]) and (i["days"] or 0) > offset
            ]
            if ids:
                rows.append((C, visit["id"], visit["patient_id"], due, slot, json.dumps(ids)))
    with transaction(conn):
        conn.executemany(
            """INSERT INTO reminder (clinic_id, visit_id, patient_id, due_at, slot, kind, item_ids)
               VALUES (?, ?, ?, ?, ?, 'dose', ?)""",
            rows,
        )
    return len(rows)


def reschedule(conn: sqlite3.Connection, patient_id: int, now: datetime | None = None) -> int:
    """The patient changed their times: move every reminder not sent yet to the new time on
    the same day. One moved into the past is skipped, never rung late. Returns how many moved."""
    now = now or config.now()
    times = times_of(visits.patient(conn, patient_id))
    rows = conn.execute(
        """SELECT id, due_at, slot FROM reminder WHERE patient_id = ? AND kind = 'dose'
           AND status = 'pending'""",
        (patient_id,),
    ).fetchall()
    moved = 0
    with transaction(conn):
        for r in rows:
            due = due_utc(ist_day(_dt(r["due_at"])), r["slot"], times)
            if due == r["due_at"]:
                continue
            if due <= _ts(now):
                conn.execute("UPDATE reminder SET status = 'skipped' WHERE id = ?", (r["id"],))
            else:
                conn.execute("UPDATE reminder SET due_at = ? WHERE id = ?", (due, r["id"]))
            moved += 1
    return moved


def send_now(conn: sqlite3.Connection, patient_id: int, now: datetime | None = None) -> dict:
    """The demo button: remind this patient right now about their latest prescription, the way
    they chose. A second press while one is still going returns the same one."""
    now = now or config.now()
    p = visits.patient(conn, patient_id)
    if p["reminder_mode"] == "none":
        raise ReminderError("This patient has not chosen reminders yet.", 409)
    # A call ringing or live right now is never doubled. A WhatsApp reminder still waiting for
    # its reply (up to REPLY_MINUTES) is closed as not answered, so a new one can start.
    calling = conn.execute(
        """SELECT id FROM reminder WHERE patient_id = ? AND kind = 'dose'
           AND status = 'calling' ORDER BY id DESC LIMIT 1""",
        (patient_id,),
    ).fetchone()
    if calling:
        return reminder(conn, calling["id"])
    for row in conn.execute(
        "SELECT id FROM reminder WHERE patient_id = ? AND kind = 'dose' AND status = 'sent'",
        (patient_id,),
    ).fetchall():
        with transaction(conn):
            _close(conn, reminder(conn, row["id"]), "not_answered")
    past = visits.history(conn, patient_id, 1)
    if not past:
        raise ReminderError("No approved prescription for this patient yet.", 409)
    v = past[0]
    slot = slot_now(now)
    meds = [i for i in v["items"] if i["medicine_id"]]
    due = [i["id"] for i in meds if slot in slots_of(i["dose"])] or [i["id"] for i in meds]
    if not due:
        raise ReminderError("The prescription has no medicine from the shelf.", 409)
    with transaction(conn):
        rid = conn.execute(
            """INSERT INTO reminder (clinic_id, visit_id, patient_id, due_at, slot, kind, item_ids)
               VALUES (?, ?, ?, ?, ?, 'dose', ?)""",
            (C, v["id"], patient_id, _ts(now), slot, json.dumps(due)),
        ).lastrowid
        visits.audit(conn, "staff", "reminder_now", f"patient:{patient_id}", after={"id": rid})
    _start(conn, reminder(conn, rid), now)
    return reminder(conn, rid)


# ---------- reading ----------


def reminder(conn: sqlite3.Connection, reminder_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM reminder WHERE id = ? AND clinic_id = ? AND kind = 'dose'",
        (reminder_id, C),
    ).fetchone()
    if not row:
        raise ReminderError("reminder not found", 404)
    r = dict(row)
    r["item_ids"] = json.loads(r["item_ids"] or "[]")
    return r


def _context(conn: sqlite3.Connection, r: dict) -> dict:
    """Everything Saathi needs to speak: patient, language, clinic, the due medicines."""
    v = visits.visit(conn, r["visit_id"])
    p = v["patient"]
    lang = lines.lang_of(p.get("language"))
    by_id = {i["id"]: i for i in v["items"]}
    items = [by_id[i] for i in r["item_ids"] if i in by_id]
    clinic = conn.execute("SELECT name FROM clinic WHERE id = ?", (C,)).fetchone()
    return {
        "visit": v,
        "patient": p,
        "lang": lang,
        "clinic": clinic["name"] if clinic else "",
        "items": items,
        "meds": [med_line(i, lang) for i in items],
        "names": [i.get("brand") or i.get("heard") or "" for i in items],
    }


def med_line(item: dict, lang: str) -> str:
    """'Ye safed goli, Azithral 500, khane ke baad.' from the approved fields only."""
    return extraction.voice_note_line(
        item.get("colour"),
        item.get("form") or "tablet",
        item.get("brand") or "",
        None,
        item.get("timing"),
        None,
        lang=lang,
    )


def _answered_items(conn: sqlite3.Connection, reminder_id: int) -> set[int]:
    rows = conn.execute(
        "SELECT rx_item_id FROM dose_event WHERE reminder_id = ?", (reminder_id,)
    ).fetchall()
    return {r["rx_item_id"] for r in rows}


def _record(
    conn: sqlite3.Connection,
    r: dict,
    item_id: int,
    outcome: str,
    source: str,
    said: str | None = None,
) -> None:
    """One history row. INSERT OR IGNORE: the first answer for a medicine at a dose time wins."""
    conn.execute(
        """INSERT OR IGNORE INTO dose_event
           (clinic_id, patient_id, visit_id, rx_item_id, reminder_id, outcome, said_text, source)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (C, r["patient_id"], r["visit_id"], item_id, r["id"], outcome, said, source),
    )


def _close(conn: sqlite3.Connection, r: dict, outcome: str, source: str = "system") -> None:
    """Every medicine still without an answer gets this outcome; the reminder is done."""
    done = _answered_items(conn, r["id"])
    for item_id in r["item_ids"]:
        if item_id not in done:
            _record(conn, r, item_id, outcome, source)
    conn.execute(
        "UPDATE reminder SET status = 'done', answered_at = datetime('now') WHERE id = ?",
        (r["id"],),
    )


# ---------- starting a reminder ----------


def _start(conn: sqlite3.Connection, r: dict, now: datetime) -> None:
    p = visits.patient(conn, r["patient_id"])
    mode = p["reminder_mode"]
    with transaction(conn):
        if mode == "none" or not r["item_ids"]:
            conn.execute("UPDATE reminder SET status = 'skipped' WHERE id = ?", (r["id"],))
            return
        if mode in ("call", "both"):
            _ring(conn, r, 1, now)
            conn.execute("UPDATE reminder SET status = 'calling' WHERE id = ?", (r["id"],))
        else:
            _whatsapp(conn, r)
    if mode in ("call", "both"):
        audio.prepare(call_script(conn, r))
        _dial_pending(conn)


def _ring(conn: sqlite3.Connection, r: dict, attempt: int, now: datetime) -> None:
    # The UNIQUE (reminder_id, attempt) key makes this safe to repeat: never a third call.
    # With Twilio ready it is a real call, dialled after the transaction (see _dial_pending).
    conn.execute(
        """INSERT OR IGNORE INTO call_attempt
           (clinic_id, reminder_id, patient_id, attempt, started_at, transport)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (C, r["id"], r["patient_id"], attempt, _ts(now), "twilio" if twilio.ready() else "web"),
    )


def _dial_pending(conn: sqlite3.Connection) -> None:
    """Dial every real call not dialled yet. The claim (ext_id NULL -> 'dialing') means two
    sweeps running at once can never dial the same call twice. If Twilio refuses, the same call
    rings on the in-app phone page instead, with a fresh ring timer."""
    rows = conn.execute(
        """SELECT * FROM call_attempt WHERE transport = 'twilio' AND ext_id IS NULL
           AND status = 'ringing' AND clinic_id = ?""",
        (C,),
    ).fetchall()
    for a in rows:
        claimed = conn.execute(
            "UPDATE call_attempt SET ext_id = 'dialing' WHERE id = ? AND ext_id IS NULL",
            (a["id"],),
        ).rowcount
        if not claimed:
            continue
        phone = visits.patient(conn, a["patient_id"])["phone"]
        base = f"/api/voice/{a['id']}"
        try:
            sid = twilio.place_call(
                phone,
                config.public_url(f"{base}/answer") or "",
                config.public_url(f"{base}/status") or "",
                ring_seconds(),
            )
        except ProviderUnavailable as exc:
            log.warning("real call not placed, ringing in the app instead: %s", exc)
            conn.execute(
                """UPDATE call_attempt SET transport = 'web', ext_id = NULL, started_at = ?
                   WHERE id = ?""",
                (_ts(config.now()), a["id"]),
            )
            continue
        conn.execute("UPDATE call_attempt SET ext_id = ? WHERE id = ?", (sid, a["id"]))


def _whatsapp(conn: sqlite3.Connection, r: dict) -> None:
    ctx = _context(conn, r)
    lang = ctx["lang"]
    name = ctx["patient"]["name"] or ""
    text = lines.say(
        "wa",
        lang,
        r["id"],
        name=name,
        clinic=ctx["clinic"],
        slot=lines.slot_name(r["slot"], lang),
        meds=" ".join(ctx["meds"]),
    )
    rid = r["id"]
    messaging.notify(
        conn,
        r["patient_id"],
        r["visit_id"],
        "dose_reminder",
        text,
        {
            "reminder_id": rid,
            "name": name,
            "options": [lines.say(k, lang) for k in ("took", "not_yet", "not_taken")],
            "answers": [f"dose:{rid}:yes", f"dose:{rid}:later", f"dose:{rid}:no"],
        },
        f"dose-{rid}",
    )
    conn.execute("UPDATE reminder SET status = 'sent' WHERE id = ?", (rid,))


# ---------- the worker ----------


def sweep(conn: sqlite3.Connection, now: datetime | None = None) -> dict:
    """Start due reminders, move calls along (timeout, retry, give up), close old WhatsApp ones.
    Safe to run as often as you like."""
    now = now or config.now()
    out = {"started": 0, "late": 0, "calls": 0, "closed": 0}
    for row in conn.execute(
        """SELECT id, due_at FROM reminder WHERE clinic_id = ? AND kind = 'dose'
           AND status = 'pending' AND due_at <= ? ORDER BY due_at""",
        (C, _ts(now)),
    ).fetchall():
        if _dt(row["due_at"]) < now - timedelta(minutes=LATE_MINUTES):
            conn.execute("UPDATE reminder SET status = 'late' WHERE id = ?", (row["id"],))
            out["late"] += 1
            continue
        _start(conn, reminder(conn, row["id"]), now)
        out["started"] += 1
    for row in conn.execute(
        "SELECT id FROM reminder WHERE clinic_id = ? AND kind = 'dose' AND status = 'calling'",
        (C,),
    ).fetchall():
        out["calls"] += _advance(conn, reminder(conn, row["id"]), now)
    _dial_pending(conn)
    cutoff = _ts(now - timedelta(minutes=reply_minutes()))
    for row in conn.execute(
        """SELECT id FROM reminder WHERE clinic_id = ? AND kind = 'dose' AND status = 'sent'
           AND due_at <= ?""",
        (C, cutoff),
    ).fetchall():
        with transaction(conn):
            _close(conn, reminder(conn, row["id"]), "not_answered")
        out["closed"] += 1
    return out


def _latest_attempt(conn: sqlite3.Connection, reminder_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM call_attempt WHERE reminder_id = ? ORDER BY attempt DESC LIMIT 1",
        (reminder_id,),
    ).fetchone()
    return dict(row) if row else None


def _advance(conn: sqlite3.Connection, r: dict, now: datetime) -> int:
    a = _latest_attempt(conn, r["id"])
    if a is None:
        return 0
    with transaction(conn):
        if a["status"] == "ringing":
            grace = REAL_CALL_GRACE_SECONDS if a["transport"] == "twilio" else 0
            if _dt(a["started_at"]) <= now - timedelta(seconds=ring_seconds() + grace):
                conn.execute(
                    """UPDATE call_attempt SET status = 'no_answer', ended_at = ?
                       WHERE id = ? AND status = 'ringing'""",
                    (_ts(now), a["id"]),
                )
                return 1
            return 0
        if a["status"] == "no_answer":
            if a["attempt"] == 1:
                if _dt(a["ended_at"]) <= now - timedelta(seconds=retry_seconds()):
                    _ring(conn, r, 2, now)
                    return 1
                return 0
            # Both calls missed.
            if visits.patient(conn, r["patient_id"])["reminder_mode"] == "both":
                _whatsapp(conn, r)
            else:
                _close(conn, r, "not_answered")
            return 1
        if a["status"] == "answered":
            last = json.loads(a["state"] or "{}").get("at") or a["answered_at"]
            if _dt(last) <= now - timedelta(seconds=IDLE_SECONDS):
                _end_call(conn, r, a, now, "not_answered")
                return 1
            return 0
        # ended
        conn.execute(
            "UPDATE reminder SET status = 'done' WHERE id = ? AND status = 'calling'", (r["id"],)
        )
    return 0


def _end_call(conn: sqlite3.Connection, r: dict, a: dict, now: datetime, rest: str) -> None:
    conn.execute(
        "UPDATE call_attempt SET status = 'ended', ended_at = ? WHERE id = ?", (_ts(now), a["id"])
    )
    _close(conn, r, rest, "call")


# ---------- the call (driven by the patient's phone) ----------


def call_script(conn: sqlite3.Connection, r: dict) -> list[tuple[str, str]]:
    """Every sentence this call is likely to say, in the order it is likely to be spoken, so the
    audio is ready before the patient picks up (no pause mid-call)."""
    ctx = _context(conn, r)
    n = len(ctx["items"])
    keys: agent.Turn = [("greet", None), ("ask_all", None)]
    keys += [("yes", None), ("bye", None), ("again", None)]
    keys += [("ask_some", [i]) for i in range(n)]
    keys += [(k, i) for i in range(n) for k in ("said_taken", "no", "later")]
    keys += [(k, None) for k in ("skip", "keys", "explain")]
    return [(_line(ctx, r, k, arg), ctx["lang"]) for k, arg in keys]


def _line(ctx: dict, r: dict, key: str, arg: int | list[int] | None) -> str:
    lang = ctx["lang"]
    if key == "ask_all" and len(ctx["items"]) == 1:
        key, arg = "ask", 0  # one medicine: "Did you take Dolo 650?"
    elif key == "ask_all":
        arg = list(range(len(ctx["items"])))  # names only: the question stays short
    one = arg if isinstance(arg, int) else None
    many = arg if isinstance(arg, list) else []
    seed = r["id"] + (one or 0)
    return lines.say(
        key,
        lang,
        seed,
        name=ctx["patient"]["name"] or "",
        clinic=ctx["clinic"],
        slot=lines.slot_name(r["slot"], lang),
        med=ctx["meds"][one] if one is not None else "",
        meds=" ".join(ctx["meds"]),
        drug=ctx["names"][one] if one is not None else "",
        drugs=lines.join([ctx["names"][i] for i in many], lang),
    )


def _turn(ctx: dict, r: dict, say: agent.Turn) -> list[dict]:
    out = []
    for key, arg in say:
        text = _line(ctx, r, key, arg)
        out.append({"text": text, "audio": audio.url_for(text, ctx["lang"])})
    return out


def _call(conn: sqlite3.Connection, call_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM call_attempt WHERE id = ? AND clinic_id = ?", (call_id, C)
    ).fetchone()
    if not row:
        raise ReminderError("call not found", 404)
    return dict(row)


def incoming(conn: sqlite3.Connection, patient_id: int) -> dict | None:
    """The call ringing on this patient's phone right now, or None."""
    row = conn.execute(
        """SELECT * FROM call_attempt WHERE patient_id = ? AND clinic_id = ?
           AND status = 'ringing' AND transport = 'web' ORDER BY id DESC LIMIT 1""",
        (patient_id, C),
    ).fetchone()
    if not row:
        return None
    r = reminder(conn, row["reminder_id"])
    ctx = _context(conn, r)
    return {
        "call_id": row["id"],
        "attempt": row["attempt"],
        "caller": f"Saathi · {ctx['clinic']}",
        "lang": ctx["lang"],
        "speech_lang": {"te": "te-IN", "hi": "hi-IN", "en": "en-IN"}[ctx["lang"]],
        "voice": lines.VOICES[ctx["lang"]],
        "ring_seconds": ring_seconds(),
    }


def pickup(conn: sqlite3.Connection, call_id: int, now: datetime | None = None) -> dict:
    now = now or config.now()
    a = _call(conn, call_id)
    r = reminder(conn, a["reminder_id"])
    ctx = _context(conn, r)
    state, say = agent.opening(len(ctx["items"]))
    state["at"] = _ts(now)
    with transaction(conn):
        cur = conn.execute(
            """UPDATE call_attempt SET status = 'answered', answered_at = ?, state = ?
               WHERE id = ? AND status = 'ringing'""",
            (_ts(now), json.dumps(state), call_id),
        )
        if cur.rowcount == 0:
            raise ReminderError("This call has already ended.", 409)
    # Make sure the rest of the call's audio is being made in this process (a call started from
    # another process prepared it there). Files already on disk are skipped.
    audio.prepare(call_script(conn, r))
    return {"call_id": call_id, "lines": _turn(ctx, r, say), "done": False, **_progress(ctx, state)}


def _progress(ctx: dict, state: dict) -> dict:
    """What the phone shows: each medicine and what Saathi has understood so far."""
    answers = state.get("answers") or {}
    return {
        "medicines": [
            {"brand": name, "hex": item.get("hex"), "outcome": answers.get(str(i))}
            for i, (name, item) in enumerate(zip(ctx["names"], ctx["items"], strict=True))
        ],
    }


def reply(
    conn: sqlite3.Connection,
    call_id: int,
    text: str = "",
    answer: str | None = None,
    now: datetime | None = None,
) -> dict:
    """The patient said something (text from speech) or pressed a key or button (answer).
    A key or button covers every medicine still asked about."""
    now = now or config.now()
    a = _call(conn, call_id)
    if a["status"] != "answered":
        raise ReminderError("This call is not active.", 409)
    r = reminder(conn, a["reminder_id"])
    ctx = _context(conn, r)
    n = len(ctx["items"])
    said = (text or "").strip()[:200]
    state = json.loads(a["state"] or "{}")
    answers = state.get("answers") or {}
    pending = [i for i in range(n) if str(i) not in answers]
    if answer in agent.OUTCOME:
        heard = {"items": dict.fromkeys(pending, answer)}
    else:
        heard = intents.understand(said, ctx["names"], pending)
    out = agent.step(state, n, heard)
    # The words behind each answer go into the history row with it.
    words = dict(state.get("words") or {})
    for i in heard["items"]:
        words[str(i)] = said or answer
    new_state = out["state"] | {"words": words, "at": _ts(now)}
    if not heard["items"]:
        # What Saathi could not place, kept with this call (not in logs) to see why she asked
        # again: silence, a question, or speech-to-text that heard something else.
        new_state["unheard"] = [*(state.get("unheard") or [])[-4:], said or "(silence)"]
    with transaction(conn):
        for i, outcome in (out["record"] or {}).items():
            item_id = ctx["items"][i]["id"]
            _record(conn, r, item_id, outcome, "call", words.get(str(i)) or None)
        conn.execute(
            "UPDATE call_attempt SET state = ? WHERE id = ?", (json.dumps(new_state), call_id)
        )
        if out["done"]:
            _end_call(conn, r, a, now, "unclear")
    return {
        "call_id": call_id,
        "heard": heard,
        "lines": _turn(ctx, r, out["say"]),
        "done": out["done"],
        "retry": bool(out["say"]) and out["say"][0][0] == "again",
        **_progress(ctx, new_state),
    }


def decline(conn: sqlite3.Connection, call_id: int, now: datetime | None = None) -> dict:
    """Patient pressed the red button while it rang: counts as not answered (retry follows)."""
    now = now or config.now()
    with transaction(conn):
        conn.execute(
            """UPDATE call_attempt SET status = 'no_answer', ended_at = ?
               WHERE id = ? AND status = 'ringing'""",
            (_ts(now), call_id),
        )
    return _call(conn, call_id)


def hangup(conn: sqlite3.Connection, call_id: int, now: datetime | None = None) -> dict:
    """Patient hung up mid-call. Medicines not answered yet are not_answered (we do not guess)."""
    now = now or config.now()
    a = _call(conn, call_id)
    if a["status"] == "answered":
        with transaction(conn):
            _end_call(conn, reminder(conn, a["reminder_id"]), a, now, "not_answered")
    return _call(conn, call_id)


# ---------- WhatsApp answers ----------


def open_reminder(conn: sqlite3.Connection, patient_id: int) -> int | None:
    """The patient's latest WhatsApp reminder still waiting for an answer."""
    row = conn.execute(
        """SELECT id FROM reminder WHERE patient_id = ? AND kind = 'dose' AND status = 'sent'
           ORDER BY id DESC LIMIT 1""",
        (patient_id,),
    ).fetchone()
    return row["id"] if row else None


def answer_message(
    conn: sqlite3.Connection,
    reminder_id: int,
    patient_id: int,
    text: str = "",
    answer: str | None = None,
    source: str = "whatsapp_button",
) -> dict:
    """A WhatsApp reply (button or typed) answers every medicine in the message. A typed reply
    nobody can read stays open; we never guess."""
    r = reminder(conn, reminder_id)
    if r["patient_id"] != patient_id:
        raise ReminderError("reminder not found", 404)
    if r["status"] != "sent":
        raise ReminderError("This reminder is already answered.", 409)
    said = (text or "").strip()[:200]
    if answer not in agent.OUTCOME:
        answer = intents.classify_with_fallback(said)
    if answer is None:
        return {"reminder_id": reminder_id, "heard": None, "status": r["status"]}
    lang = lines.lang_of(visits.patient(conn, patient_id).get("language"))
    with transaction(conn):
        messaging.record_reply(conn, patient_id, said or answer, {"reminder_id": reminder_id})
        for item_id in r["item_ids"]:
            _record(conn, r, item_id, agent.OUTCOME[answer], source, said or None)
        _close(conn, r, "unclear", source)
        messaging.notify(
            conn,
            patient_id,
            r["visit_id"],
            "dose_thanks",
            lines.say("thanks", lang),
            {"reminder_id": reminder_id},
            f"dose-thanks-{reminder_id}",
        )
    return {"reminder_id": reminder_id, "heard": answer, "status": "done"}


# ---------- what staff see ----------


def history(conn: sqlite3.Connection, patient_id: int) -> dict:
    """The patient's medicine history: one row per dose time, one cell per medicine."""
    p = visits.patient(conn, patient_id)
    rows = conn.execute(
        """SELECT e.reminder_id, e.rx_item_id, e.outcome, e.source, e.said_text, e.created_at,
                  r.slot, r.due_at
           FROM dose_event e JOIN reminder r ON r.id = e.reminder_id
           WHERE e.patient_id = ? AND e.clinic_id = ? ORDER BY r.due_at DESC, e.id""",
        (patient_id, C),
    ).fetchall()
    names: dict[int, str] = {}
    for v in visits.history(conn, patient_id):
        for i in v["items"]:
            names[i["id"]] = i["brand"] or i["heard"] or ""
    events = [dict(r) | {"medicine": names.get(r["rx_item_id"], "")} for r in rows]
    counts: dict[str, int] = {}
    for e in events:
        counts[e["outcome"]] = counts.get(e["outcome"], 0) + 1
    return {
        "patient_id": patient_id,
        "mode": p["reminder_mode"],
        "mode_at": p["reminder_mode_at"],
        "times": times_of(p),
        "events": events,
        "counts": counts,
    }


def visit_summary(conn: sqlite3.Connection, visit_id: int) -> dict:
    """What the patient took and missed on one parchi, medicine by medicine, from dose_event."""
    v = visits.visit(conn, visit_id)
    rows = conn.execute(
        """SELECT rx_item_id, outcome, COUNT(*) AS n FROM dose_event
           WHERE visit_id = ? AND clinic_id = ? GROUP BY rx_item_id, outcome""",
        (visit_id, cid()),
    ).fetchall()
    by_item: dict[int, dict[str, int]] = {}
    for r in rows:
        by_item.setdefault(r["rx_item_id"], {})[r["outcome"]] = r["n"]
    meds = []
    for i in v["items"]:
        if not i.get("brand"):
            continue
        c = by_item.get(i["id"], {})
        taken = c.get("taken", 0)
        said_no = c.get("not_taken", 0)
        missed = c.get("not_answered", 0) + c.get("unclear", 0) + c.get("not_yet", 0)
        meds.append(
            {
                "medicine": i["brand"],
                "dose": i.get("dose") or "",
                "taken": taken,
                "not_taken": said_no,
                "missed": missed,
                "asked": taken + said_no + missed,
            }
        )
    total = {k: sum(m[k] for m in meds) for k in ("taken", "not_taken", "missed", "asked")}
    return {
        "visit_id": visit_id,
        "patient_id": v["patient_id"],
        "name": v["patient"]["name"] or "",
        "phone": v["patient"]["phone"],
        "feeling": v.get("feeling"),
        "medicines": meds,
        "total": total,
    }


def live(conn: sqlite3.Connection) -> list[dict]:
    """Reminders going on now and the last few finished, for the Reminders panel. Newest dose
    time first: row ids follow insert order, and reminders for a whole course are inserted at
    approve (or by the demo seed), so ordering by id would bury today's real calls."""
    rows = conn.execute(
        """SELECT * FROM reminder WHERE clinic_id = ? AND kind = 'dose'
           AND status NOT IN ('pending', 'skipped', 'late')
           ORDER BY due_at DESC, id DESC LIMIT 20""",
        (C,),
    ).fetchall()
    out = []
    for row in rows:
        r = reminder(conn, row["id"])
        p = visits.patient(conn, r["patient_id"])
        calls = [
            dict(c)
            for c in conn.execute(
                "SELECT attempt, status, started_at, answered_at, ended_at FROM call_attempt "
                "WHERE reminder_id = ? ORDER BY attempt",
                (r["id"],),
            ).fetchall()
        ]
        answers = [
            dict(e)
            for e in conn.execute(
                "SELECT rx_item_id, outcome, source FROM dose_event WHERE reminder_id = ?",
                (r["id"],),
            ).fetchall()
        ]
        out.append(
            {
                "reminder_id": r["id"],
                "patient_id": r["patient_id"],
                "name": p["name"],
                "phone": p["phone"],
                # How this reminder went: a call if one was placed, else the WhatsApp message.
                "mode": ("both" if p["reminder_mode"] == "both" else "call")
                if calls
                else "whatsapp",
                "slot": r["slot"],
                "due_at": r["due_at"],
                "status": r["status"],
                "calls": calls,
                "answers": answers,
                "medicines": len(r["item_ids"]),
            }
        )
    return out


def upcoming(conn: sqlite3.Connection, patient_id: int, limit: int = 3) -> list[dict]:
    rows = conn.execute(
        """SELECT id, slot, due_at FROM reminder WHERE patient_id = ? AND kind = 'dose'
           AND status = 'pending' ORDER BY due_at LIMIT ?""",
        (patient_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def hear(conn: sqlite3.Connection, call_id: int, data: bytes, filename: str) -> str:
    """The patient's spoken answer as text (Groq Whisper). The audio is never stored or logged;
    it lives only in this function. No key or an error -> "" and the call asks again."""
    a = _call(conn, call_id)
    ctx = _context(conn, reminder(conn, a["reminder_id"]))
    hint = " ".join(["haan nahi baad mein avunu ledu tarvata yes no later", *ctx["names"]])
    try:
        heard = groq.transcribe(data, filename, hint, ctx["lang"])
    except ProviderUnavailable:
        return ""
    return "" if heard.unclear else (heard.text or "")


# ---------- real calls (Twilio webhooks) ----------


def call_lang(conn: sqlite3.Connection, call_id: int) -> str:
    a = _call(conn, call_id)
    return _context(conn, reminder(conn, a["reminder_id"]))["lang"]


def keys_line(conn: sqlite3.Connection, call_id: int) -> dict:
    """The keypad hint: 'press 1 if you took them all, 2 for later, 3 if not'."""
    lang = call_lang(conn, call_id)
    text = lines.say("keys", lang)
    return {"text": text, "audio": audio.url_for(text, lang)}


DIGITS = {"1": "yes", "2": "later", "3": "no"}


def call_status(conn: sqlite3.Connection, call_id: int, status: str) -> dict:
    """Twilio says how the call went. Not picked up (or Twilio's trial key never pressed) ->
    no_answer, and the retry rule takes over. Hung up mid-call -> hangup()."""
    a = _call(conn, call_id)
    if status in ("no-answer", "busy", "failed", "canceled") or (
        status == "completed" and a["status"] == "ringing"
    ):
        return decline(conn, call_id)
    if status == "completed" and a["status"] == "answered":
        return hangup(conn, call_id)
    return a


def call_ext_id(conn: sqlite3.Connection, call_id: int) -> str | None:
    """Twilio's id for a real call we placed, or None."""
    return _call(conn, call_id)["ext_id"]
