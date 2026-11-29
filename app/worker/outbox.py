"""In-process worker: sends pending outbox rows over WhatsApp with retry, backoff and dedupe.

A row is claimed with a conditional UPDATE (pending -> sending), so it is never sent by two
loops at once. Each finished step (template, greeting, voice, medicines) is written back into
the row's payload, so a retry resumes where it stopped instead of sending a message twice.
Runs only when WhatsApp is configured; otherwise rows stay 'in_app' and /phone shows them.
"""

import asyncio
import json
import logging
import sqlite3

from app import config, db
from app.providers import whatsapp
from app.providers.base import ProviderUnavailable

log = logging.getLogger("parchi.outbox")

MAX_TRIES = 5
POLL_SECONDS = 5
STEPS = ("template", "greeting", "voice", "medicines")
REENGAGEMENT_HINT = "WhatsApp needs the patient to message the clinic number first (24-hour window)"


def backoff_seconds(tries: int) -> int:
    """Wait before the next try, given how many tries have failed so far."""
    return min(30 * 2 ** (tries - 1), 1800)


def due(conn: sqlite3.Connection, limit: int = 10) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT * FROM outbox WHERE clinic_id = ? AND status = 'pending'
           AND next_try_at <= datetime('now') ORDER BY id LIMIT ?""",
        (config.CLINIC_ID, limit),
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
        return STEPS
    if row["kind"] == "checkin":
        # A check-in comes days later, outside WhatsApp's 24-hour window, where only an approved
        # template may go. With WA_CHECKIN_TEMPLATE its quick-reply buttons carry the answer;
        # without it, the opening template then reply buttons (these work inside the window).
        return ("checkin_template",) if whatsapp.checkin_template() else ("template", "buttons")
    # Booking confirmation and referral link: one fixed-template text.
    return ("template", "text")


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
    answers = [f"checkin:{rid}:ok", f"checkin:{rid}:not_ok"]
    for step in steps_for(row):
        if step in done:
            continue
        if step == "template":
            tpl = whatsapp.template()
            if tpl:
                send(whatsapp.template_message(to, *tpl))
        elif step == "greeting":
            send(whatsapp.text_message(to, payload["greeting"]))
        elif step == "voice":
            # The voice note's words as text. No paid voice service is used (team decision).
            if payload.get("voice_text"):
                send(whatsapp.text_message(to, payload["voice_text"]))
                payload["voice_sent_as"] = "text"
        elif step == "medicines":
            send(whatsapp.text_message(to, payload["medicines_text"]))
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
