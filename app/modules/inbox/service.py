import logging
import re
import sqlite3

from app import tenant
from app.modules.followups import interfaces as followups
from app.modules.messaging import interfaces as messaging
from app.modules.reminders import interfaces as reminders
from app.modules.shelf import interfaces as shelf
from app.modules.visits import interfaces as visits
from app.providers import speech, whatsapp
from app.providers.base import ProviderUnavailable
from app.tenant import cid

log = logging.getLogger("parchi.inbox")

VOICE_UNHEARD = "(Voice note received, could not hear it clearly)"
# Read only while the patient has an open check-in. "Not better" is checked first, because
# "abhi theek nahi" also contains "theek".
NOT_OK = re.compile(
    r"\b(theek nahi|thik nahi|theek nahin|thik nahin|nahi theek|abhi bhi|abhi tak|ab bhi|"
    r"bukhar|dard|khansi|ulti|not ok|not well|not better|worse|nahi hua)\b"
)
OK = re.compile(
    r"\b(theek hoon|theek hu|thik hoon|thik hu|theek hai|thik hai|theek ho gaya|"
    r"thik ho gaya|accha|achha|acha|ok|okay|fine|better|haan)\b"
)
BUTTON = re.compile(r"^checkin:(\d+):(ok|not_ok)$")
DOSE_BUTTON = re.compile(r"^dose:(\d+):(yes|later|no)$")


def _dose(conn, rid: int, pid: int, text: str, answer: str | None, source: str) -> bool:
    """Answer a dose reminder (plan 0015). False if it is not this patient's, already answered,
    or the typed words were not clear enough (then it stays open)."""
    try:
        out = reminders.answer_message(conn, rid, pid, text, answer, source)
    except reminders.ReminderError:
        return False
    return out["heard"] is not None


def _feeling(text: str) -> bool | None:
    t = shelf.normalise(text)
    if NOT_OK.search(t):
        return False
    if OK.search(t):
        return True
    return None


def _seen(conn: sqlite3.Connection, wa_message_id: str) -> bool:
    return bool(
        conn.execute(
            "SELECT 1 FROM inbound_message WHERE wa_message_id = ?", (wa_message_id,)
        ).fetchone()
    )


def _mark(conn: sqlite3.Connection, m: whatsapp.Inbound, patient_id: int | None) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO inbound_message (wa_message_id, clinic_id, patient_id, kind)
           VALUES (?, ?, ?, ?)""",
        (m.wa_message_id, cid(), patient_id, m.kind),
    )


def _transcribe(media_id: str) -> str | None:
    """Voice note to text. The audio lives only in this function and is never stored."""
    try:
        audio, mime = whatsapp.download_media(media_id)
        ext = "ogg" if "ogg" in mime else "m4a" if "mp4" in mime or "m4a" in mime else "audio"
        heard = speech.transcribe(audio, f"voice.{ext}")
    except ProviderUnavailable as exc:
        log.warning("voice note not transcribed: %s", exc)
        return None
    if heard.unclear or not heard.text:
        return None
    return shelf.to_latin(heard.text)


def _answer(conn, rid: int, ok: bool, said: str, patient_id: int) -> bool:
    try:
        followups.answer(conn, rid, ok, said, patient_id)
    except followups.FollowupError:
        return False
    return True


def _one(conn: sqlite3.Connection, m: whatsapp.Inbound) -> str:
    if _seen(conn, m.wa_message_id):
        return "duplicate"
    p = visits.find_by_phone_anywhere(conn, whatsapp.local_number(m.from_number))
    if not p:
        _mark(conn, m, None)
        return "unknown"
    with tenant.use(p["clinic_id"]):
        return _for_patient(conn, m, p)


def _for_patient(conn: sqlite3.Connection, m: whatsapp.Inbound, p: dict) -> str:
    pid = p["id"]
    outcome = "reply"
    dose = DOSE_BUTTON.match(m.payload or "") if m.kind == "button" else None
    if dose:
        if _dose(conn, int(dose.group(1)), pid, m.text or "", dose.group(2), "whatsapp_button"):
            outcome = "dose"
        else:
            messaging.record_reply(conn, pid, m.text or dose.group(2), {"via": "whatsapp"})
    elif m.kind == "button":
        hit = BUTTON.match(m.payload)
        said = m.text or ("Theek hoon" if hit and hit.group(2) == "ok" else "Abhi theek nahi")
        if hit and _answer(conn, int(hit.group(1)), hit.group(2) == "ok", said, pid):
            outcome = "checkin"
        else:
            messaging.record_reply(conn, pid, said, {"via": "whatsapp"})
    elif m.kind in ("text", "audio"):
        voice = m.kind == "audio"
        text = _transcribe(m.media_id) if voice else m.text.strip()
        open_dose = reminders.open_reminder(conn, pid) if text else None
        if open_dose and _dose(conn, open_dose, pid, text, None, "whatsapp_text"):
            _mark(conn, m, pid)
            return "dose"
        rid = followups.open_checkin(conn, pid) if text else None
        feeling = _feeling(text) if rid else None
        if rid and feeling is not None and _answer(conn, rid, feeling, text, pid):
            outcome = "checkin"
        else:
            via = {"via": "whatsapp_voice" if voice else "whatsapp"}
            messaging.record_reply(conn, pid, text or VOICE_UNHEARD, via)
            outcome = "voice" if voice else "reply"
    else:
        outcome = "ignored"
    messaging.requeue_reengagement(conn, pid)
    _mark(conn, m, pid)
    return outcome


def handle(conn: sqlite3.Connection, data: dict) -> dict:
    inbound, statuses = whatsapp.parse_webhook(data)
    counts: dict[str, int] = {}
    for m in inbound:
        try:
            outcome = _one(conn, m)
        except Exception:
            # One bad message must not stop the rest; Meta still gets its 200.
            log.exception("inbound message failed")
            outcome = "error"
        counts[outcome] = counts.get(outcome, 0) + 1
    for s in statuses:
        if s.status == "failed" and messaging.delivery_failed(conn, s.wa_message_id, s.error):
            counts["delivery_failed"] = counts.get("delivery_failed", 0) + 1
    return counts
