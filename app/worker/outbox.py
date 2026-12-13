"""In-process worker: sends pending outbox rows over WhatsApp with retry, backoff and dedupe.

A row is claimed with a conditional UPDATE (pending -> sending), so it is never sent by two
loops at once. Each finished step (document, voice, ...) is written back into
the row's payload, so a retry resumes where it stopped instead of sending a message twice.
Runs only when WhatsApp is configured; otherwise rows stay 'in_app' and /phone shows them.
"""

import asyncio
import json
import logging
import sqlite3
from datetime import UTC, datetime, timedelta

from app import db
from app.providers import tts, whatsapp
from app.providers.base import ProviderUnavailable

log = logging.getLogger("parchi.outbox")

MAX_TRIES = 5
POLL_SECONDS = 5
# A prescription is two WhatsApp messages: the parchi PDF (caption: thank-you line, closing note)
# and the voice note. Without a public PDF link it falls back to text messages.
STEPS = ("document", "voice")
TEXT_STEPS = ("greeting", "voice", "medicines", "closing")
IST = timedelta(hours=5, minutes=30)
REENGAGEMENT_HINT = "WhatsApp needs the patient to message the clinic number first (24-hour window)"


def backoff_seconds(tries: int) -> int:
    """Wait before the next try, given how many tries have failed so far."""
    return min(30 * 2 ** (tries - 1), 1800)


def due(conn: sqlite3.Connection, limit: int = 10) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT * FROM outbox WHERE status = 'pending'
           AND next_try_at <= datetime('now') ORDER BY id LIMIT ?""",
        (limit,),
    ).fetchall()


def claim(conn: sqlite3.Connection, row_id: int) -> bool:
    cur = conn.execute(
        "UPDATE outbox SET status = 'sending' WHERE id = ? AND status = 'pending'", (row_id,)
    )
    return cur.rowcount == 1


def _save(conn: sqlite3.Connection, row_id: int, payload: dict) -> None:
    conn.execute(
        "UPDATE outbox SET payload = ? WHERE id = ?",
        (json.dumps(payload, ensure_ascii=False), row_id),
    )


def steps_for(row: sqlite3.Row) -> tuple[str, ...]:
    """What to send for this row, in order."""
    if row["kind"] == "rx_voice_note":
        payload = json.loads(row["payload"])
        if not payload.get("pdf_url"):
            return TEXT_STEPS
        # Then the link to the whole history, when there is a public address for it.
        return (*STEPS, "history") if payload.get("history_url") else STEPS
    if row["kind"] == "checkin":
        # A check-in comes days later, outside WhatsApp's 24-hour window, where only an approved
        # template may go. With WA_CHECKIN_TEMPLATE its quick-reply buttons carry the answer;
        # without it, the opening template then reply buttons (these work inside the window).
        return ("checkin_template",) if whatsapp.checkin_template() else ("template", "buttons")
    if row["kind"] == "appointment" and json.loads(row["payload"]).get("pdf_url"):
        return ("template", "slip")
    if row["kind"] == "dose_reminder":
        # Same as a check-in: the opening template (outside the 24-hour window), then the
        # Le li / Baad mein / Nahi li buttons.
        return ("template", "buttons")
    # Booking confirmation, referral link, dose thanks: one fixed-template text.
    return ("template", "text")


def sent_at_ist(now: datetime | None = None) -> str:
    """'30 Nov 2026, 9:05 am': when the message goes out, shown in IST (stored times are UTC)."""
    t = (now or datetime.now(UTC)) + IST
    return f"{t.day} {t:%b %Y}, {t.hour % 12 or 12}:{t:%M} {'am' if t.hour < 12 else 'pm'}"


def pdf_caption(payload: dict, now: datetime | None = None) -> str:
    """Thank-you line with the send time, the 'bring it next time' line, and the doctor's note."""
    head = (payload.get("thanks") or payload.get("greeting") or "").replace(
        "{when}", sent_at_ist(now)
    )
    parts = [head, payload.get("pdf_caption"), payload.get("closing")]
    return "\n\n".join(p for p in parts if p)


def deliver(conn: sqlite3.Connection, row: sqlite3.Row, payload: dict) -> None:
    """Send every step not yet done. Raises ProviderUnavailable (or WhatsAppRejected).
    Every id Meta returns is kept in payload["wamids"], so a later delivery failure reported
    through the webhook can be matched to this row."""
    to = whatsapp.wa_number(row["to_phone"])
    done = payload.setdefault("done", [])
    wamids = payload.setdefault("wamids", [])

    def send(message: dict) -> None:
        wamid = whatsapp.send(message)
        if wamid:
            wamids.append(wamid)

    rid = payload.get("reminder_id")
    # A dose reminder carries its own button ids (dose:{rid}:yes / later / no).
    answers = payload.get("answers") or [f"checkin:{rid}:ok", f"checkin:{rid}:not_ok"]
    for step in steps_for(row):
        if step in done:
            continue
        if step == "template":
            tpl = whatsapp.template()
            if tpl:
                send(whatsapp.template_message(to, *tpl))
        elif step == "greeting":
            send(whatsapp.text_message(to, payload["greeting"]))
        elif step == "document":
            # The parchi PDF as an attachment. Meta fetches it, so it needs PUBLIC_URL.
            if payload.get("pdf_url"):
                send(
                    whatsapp.document_message(
                        to,
                        payload["pdf_url"],
                        payload.get("pdf_name") or "Parchi.pdf",
                        pdf_caption(payload),
                    )
                )
        elif step == "closing":
            if payload.get("closing"):
                send(whatsapp.text_message(to, payload["closing"]))
        elif step == "voice":
            # Real audio in a free neural voice; the same words as text if that fails.
            if payload.get("voice_text"):
                try:
                    audio = tts.speak(payload["voice_text"], payload.get("language"))
                except ProviderUnavailable:
                    audio = b""
                if audio:
                    media = whatsapp.upload_audio(audio, "audio/mpeg", "voice-note.mp3")
                    send(whatsapp.audio_message(to, media))
                    payload["voice_sent_as"] = "audio"
                else:
                    send(whatsapp.text_message(to, payload["voice_text"]))
                    payload["voice_sent_as"] = "text"
        elif step == "history":
            if payload.get("history_text"):
                send(whatsapp.text_message(to, payload["history_text"]))
        elif step == "medicines":
            send(whatsapp.text_message(to, payload["medicines_text"]))
        elif step == "slip":
            # The appointment slip PDF; Meta fetches it from PUBLIC_URL.
            send(
                whatsapp.document_message(
                    to,
                    payload["pdf_url"],
                    payload.get("name") or "Appointment.pdf",
                    payload["text"],
                )
            )
        elif step == "text":
            send(whatsapp.text_message(to, payload["text"]))
        elif step == "buttons":
            titles = payload.get("options") or ["Theek hoon", "Abhi theek nahi"]
            send(
                whatsapp.buttons_message(
                    to, payload["text"], list(zip(answers, titles, strict=False))
                )
            )
        elif step == "checkin_template":
            name = whatsapp.checkin_template()
            send(whatsapp.checkin_template_message(to, name, payload.get("name", ""), answers))
        done.append(step)
        _save(conn, row["id"], payload)


def process(conn: sqlite3.Connection, row: sqlite3.Row) -> str:
    """Send one claimed row and settle its status. Returns the new status."""
    payload = json.loads(row["payload"])
    try:
        deliver(conn, row, payload)
    except whatsapp.WhatsAppRejected as exc:
        reason = str(exc)
        if exc.code == whatsapp.REENGAGEMENT:
            reason = f"{REENGAGEMENT_HINT}. {reason}"
        payload["error"] = reason
        conn.execute(
            "UPDATE outbox SET status = 'failed', tries = tries + 1, payload = ? WHERE id = ?",
            (json.dumps(payload, ensure_ascii=False), row["id"]),
        )
        return "failed"
    except ProviderUnavailable as exc:
        tries = row["tries"] + 1
        status = "failed" if tries >= MAX_TRIES else "pending"
        payload["error"] = str(exc)
        conn.execute(
            """UPDATE outbox SET status = ?, tries = ?, payload = ?,
               next_try_at = datetime('now', ?) WHERE id = ?""",
            (
                status,
                tries,
                json.dumps(payload, ensure_ascii=False),
                f"+{backoff_seconds(tries)} seconds",
                row["id"],
            ),
        )
        return status
    payload.pop("error", None)
    conn.execute(
        "UPDATE outbox SET status = 'sent', tries = tries + 1, payload = ? WHERE id = ?",
        (json.dumps(payload, ensure_ascii=False), row["id"]),
    )
    return "sent"


def run_once() -> dict[int, str]:
    """One pass over due rows. Does nothing when WhatsApp is not configured."""
    if not whatsapp.configured():
        return {}
    results = {}
    with db.session() as conn:
        for row in due(conn):
            if claim(conn, row["id"]):
                results[row["id"]] = process(conn, row)
    return results


def recover() -> None:
    """A crash mid-send leaves a row 'sending'. Finished steps are recorded, so resume it."""
    with db.session() as conn:
        conn.execute("UPDATE outbox SET status = 'pending' WHERE status = 'sending'")


async def loop() -> None:
    await asyncio.to_thread(recover)
    while True:
        try:
            await asyncio.to_thread(run_once)
        except Exception:
            log.exception("outbox pass failed")
        await asyncio.sleep(POLL_SECONDS)
