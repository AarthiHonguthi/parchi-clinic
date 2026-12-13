"""Patient messages. Built only from approved fields with a fixed template, never free LLM text.

Every outgoing message also gets an outbox row (deduped by key). With WA_TOKEN and
WA_PHONE_NUMBER_ID set, the worker sends it over WhatsApp; without them the in-app Patient
Phone screen is the delivery channel.
"""

import json
import sqlite3

from app import config
from app.modules.documents import interfaces as documents
from app.modules.extraction import interfaces as extraction
from app.tenant import cid


def _clinic(conn: sqlite3.Connection) -> sqlite3.Row:
    return conn.execute("SELECT * FROM clinic WHERE id = ?", (cid(),)).fetchone()


def _add(conn, patient_id: int, visit_id: int | None, kind: str, text: str, payload: dict) -> None:
    conn.execute(
        """INSERT INTO patient_message
           (clinic_id, patient_id, visit_id, direction, kind, text, payload)
           VALUES (?,?,?,'out',?,?,?)""",
        (cid(), patient_id, visit_id, kind, text, json.dumps(payload, ensure_ascii=False)),
    )


def prescription_given(conn: sqlite3.Connection, visit: dict) -> None:
    """Runs when the doctor approves (12 Dec: the doctor, not the pharmacist, is the trigger).
    Sends nothing when the doctor chose not to message the patient."""
    if not visit.get("send_patient", 1):
        return
    p = visit["patient"]
    clinic = _clinic(conn)
    items = [i for i in visit["items"] if i["brand"]]
    texts = extraction.patient_texts(p.get("language"))
    greeting = " ".join(
        texts["greeting"].format(name=p["name"] or "", clinic=clinic["name"]).split()
    )
    voice_text = " ".join(i["voice_line"] for i in items)
    if any(i.get("qty_given") is not None and i["qty_given"] < (i["qty"] or 0) for i in items):
        voice_text += " " + texts["later"]
    photos = [
        {
            "packet_no": i["packet_no"],
            "brand": i["brand"],
            "colour": i["colour"],
            "hex": i["hex"],
            "shape": i["shape"],
            "form": i["form"],
            "qty": i.get("qty_given"),
            "line": i["voice_line"],
        }
        for i in items
    ]
    _add(conn, p["id"], visit["id"], "text", greeting, {})
    _add(
        conn,
        p["id"],
        visit["id"],
        "pdf",
        texts["pdf_text"],
        {"url": documents.prescription_link(visit["id"]), "name": f"Parchi-{visit['id']}.pdf"},
    )
    _add(conn, p["id"], visit["id"], "voice", voice_text, {"language": texts["voice_lang"]})
    history = documents.history_link(p["id"])
    _add(
        conn,
        p["id"],
        visit["id"],
        "history",
        texts["history_text"],
        {"url": history, "name": "Medical history"},
    )
    _add(
        conn,
        p["id"],
        visit["id"],
        "photos",
        texts["packets"],
        {"items": photos},
    )
    closing = visit.get("closing_note")
    if closing:
        _add(conn, p["id"], visit["id"], "text", closing, {})
    payload = outbox_payload(visit["id"], greeting, voice_text, items, texts)
    payload["pdf_url"] = config.public_url(documents.prescription_pdf_link(visit["id"]))
    payload["pdf_name"] = f"Parchi-{visit['id']}.pdf"
    payload["closing"] = closing
    # The always-current history page, after the parchi and voice note (needs a public link).
    history_url = config.public_url(history)
    if history_url:
        payload["history_url"] = history_url
        payload["history_text"] = f"{texts['history_text']}\n{history_url}"
    # The worker fills {when} with the moment the PDF goes out (IST).
    payload["thanks"] = (
        f"Hi {p['name'] or 'there'}, thank you for visiting {clinic['name']} on {{when}}."
    )
    conn.execute(
        """INSERT OR IGNORE INTO outbox (clinic_id, kind, to_phone, payload, status, dedupe_key)
           VALUES (?, 'rx_voice_note', ?, ?, ?, ?)""",
        (
            cid(),
            p["phone"],
            json.dumps(payload, ensure_ascii=False),
            # The worker sends 'pending' rows over WhatsApp. Without keys the /phone demo shows it.
            "pending" if config.key_status()["whatsapp"] else "in_app",
            f"rx-{visit['id']}",
        ),
    )


def medicine_line(item: dict, days_word: str = "din") -> str:
    """One line of the WhatsApp medicine list: packet number, brand, dose."""
    dose = ", ".join(
        str(x)
        for x in (
            item.get("amount") and item.get("unit") == "ml" and f"{item['amount']:g} ml",
            item.get("dose"),
            item.get("timing"),
            item.get("days") and f"{item['days']} {days_word}",
        )
        if x
    )
    line = f"Packet {item.get('packet_no') or '-'}: {item['brand']}"
    return f"{line} ({dose})" if dose else line


def outbox_payload(
    visit_id: int, greeting: str, voice_text: str, items: list[dict], texts: dict | None = None
) -> dict:
    """Everything the worker needs, so it never reads other modules' tables."""
    texts = texts or extraction.patient_texts("hi")
    lines = [medicine_line(i, texts["days_word"]) for i in items]
    return {
        "visit_id": visit_id,
        "greeting": greeting,
        "voice_text": voice_text,
        "language": texts["voice_lang"],
        "medicines": lines,
        "medicines_text": "\n".join([texts["packets"] + ":", *lines]),
        "pdf_caption": texts["pdf_caption"],
    }


def outbox_status(conn: sqlite3.Connection, visit_id: int) -> dict:
    """How the patient's messages for this visit are going: in_app, pending, sent or failed."""
    row = conn.execute(
        "SELECT status, tries, payload FROM outbox WHERE clinic_id = ? AND dedupe_key = ?",
        (cid(), f"rx-{visit_id}"),
    ).fetchone()
    if not row:
        return {"visit_id": visit_id, "status": None}
    payload = json.loads(row["payload"])
    return {
        "visit_id": visit_id,
        "status": row["status"],
        "channel": "in_app" if row["status"] == "in_app" else "whatsapp",
        "tries": row["tries"],
        "voice_sent_as": payload.get("voice_sent_as"),
        "error": payload.get("error"),
    }


def patients(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """SELECT p.id, p.name, p.phone, COUNT(m.id) AS messages, MAX(m.created_at) AS last_at
           FROM patient p LEFT JOIN patient_message m ON m.patient_id = p.id
           GROUP BY p.id ORDER BY last_at IS NULL, last_at DESC, p.name""",
        (),
    ).fetchall()
    return [dict(r) for r in rows]


def thread(conn: sqlite3.Connection, patient_id: int) -> dict:
    p = conn.execute("SELECT id, name, phone FROM patient WHERE id = ?", (patient_id,)).fetchone()
    msgs = [
        dict(r) | {"payload": json.loads(r["payload"])}
        for r in conn.execute(
            "SELECT * FROM patient_message WHERE patient_id = ? ORDER BY id", (patient_id,)
        )
    ]
    return {"patient": dict(p) if p else None, "clinic": _clinic(conn)["name"], "messages": msgs}


def reply(
    conn: sqlite3.Connection, patient_id: int, text: str, payload: dict | None = None
) -> dict:
    conn.execute(
        """INSERT INTO patient_message (clinic_id, patient_id, direction, kind, text, payload)
           VALUES (?, ?, 'in', 'text', ?, ?)""",
        (cid(), patient_id, text.strip()[:500], json.dumps(payload or {}, ensure_ascii=False)),
    )
    return thread(conn, patient_id)


def notify(
    conn: sqlite3.Connection,
    patient_id: int,
    visit_id: int | None,
    kind: str,
    text: str,
    payload: dict,
    dedupe_key: str,
) -> bool:
    """One fixed-template message to the patient, plus its outbox row. Same key twice sends once."""
    phone = conn.execute("SELECT phone FROM patient WHERE id = ?", (patient_id,)).fetchone()
    cur = conn.execute(
        """INSERT OR IGNORE INTO outbox (clinic_id, kind, to_phone, payload, status, dedupe_key)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            cid(),
            kind,
            phone["phone"],
            # "text" is what the WhatsApp worker sends; without WhatsApp, /phone shows it.
            json.dumps({"visit_id": visit_id, "text": text, **payload}, ensure_ascii=False),
            "pending" if config.key_status()["whatsapp"] else "in_app",
            dedupe_key,
        ),
    )
    if cur.rowcount == 0:
        return False
    _add(conn, patient_id, visit_id, kind, text, payload)
    return True


def replies(conn: sqlite3.Connection, patient_id: int) -> list[dict]:
    rows = conn.execute(
        """SELECT text, created_at FROM patient_message
           WHERE patient_id = ? AND direction = 'in' ORDER BY id""",
        (patient_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def delivery_failed(conn: sqlite3.Connection, wa_message_id: str, error: str) -> bool:
    """The worker keeps every id Meta returned in payload["wamids"]. Find that row, mark it."""
    row = conn.execute(
        "SELECT id, payload FROM outbox WHERE payload LIKE ?",
        (f'%"{wa_message_id}"%',),
    ).fetchone()
    if not row:
        return False
    payload = json.loads(row["payload"])
    if wa_message_id not in payload.get("wamids", []):
        return False
    payload["error"] = error or "WhatsApp reported the message as failed"
    conn.execute(
        "UPDATE outbox SET status = 'failed', payload = ? WHERE id = ?",
        (json.dumps(payload, ensure_ascii=False), row["id"]),
    )
    return True


REENGAGEMENT_MARKS = ("131047", "24-hour window")


def requeue_reengagement(conn: sqlite3.Connection, patient_id: int) -> int:
    """The patient just wrote to the clinic number, so WhatsApp's 24-hour window is open.
    Failed messages that were refused only because it was closed go back to the queue.
    Steps already sent are recorded in the payload, so they are not sent twice."""
    phone = conn.execute("SELECT phone FROM patient WHERE id = ?", (patient_id,)).fetchone()
    if not phone:
        return 0
    rows = conn.execute(
        "SELECT id, payload FROM outbox WHERE clinic_id = ? AND to_phone = ? AND status = 'failed'",
        (cid(), phone["phone"]),
    ).fetchall()
    n = 0
    for row in rows:
        payload = json.loads(row["payload"])
        error = str(payload.get("error") or "")
        if not any(mark in error for mark in REENGAGEMENT_MARKS):
            continue
        payload.pop("error", None)
        conn.execute(
            """UPDATE outbox SET status = 'pending', tries = 0, next_try_at = datetime('now'),
               payload = ? WHERE id = ?""",
            (json.dumps(payload, ensure_ascii=False), row["id"]),
        )
        n += 1
    return n
