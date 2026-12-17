import json
import sqlite3
from datetime import UTC, datetime, timedelta

from app.db import transaction
from app.modules.auth import interfaces as auth
from app.modules.extraction import interfaces as extraction
from app.modules.shelf import interfaces as shelf
from app.tenant import cid


class VisitError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def audit(
    conn: sqlite3.Connection, actor: str, action: str, entity: str, before=None, after=None
) -> None:
    conn.execute(
        "INSERT INTO audit (clinic_id, actor, action, entity, before, after) VALUES (?,?,?,?,?,?)",
        (
            cid(),
            actor,
            action,
            entity,
            json.dumps(before) if before is not None else None,
            json.dumps(after) if after is not None else None,
        ),
    )


# ---------- patients ----------


def patient(conn: sqlite3.Connection, patient_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM patient WHERE id = ? AND clinic_id = ?", (patient_id, cid())
    ).fetchone()
    if not row:
        raise VisitError("patient not found", 404)
    return dict(row)


def find_by_phone(conn: sqlite3.Connection, phone: str) -> dict | None:
    """The latest patient registered on this phone in this clinic (a phone can hold several)."""
    row = conn.execute(
        "SELECT * FROM patient WHERE phone = ? AND clinic_id = ? ORDER BY created_at DESC, id DESC",
        (phone, cid()),
    ).fetchone()
    return dict(row) if row else None


def find_by_phone_and_name(conn: sqlite3.Connection, phone: str, name: str) -> dict | None:
    """The patient with this phone and this name (case and outer spaces ignored), or None."""
    row = conn.execute(
        """SELECT * FROM patient WHERE clinic_id = ? AND phone = ?
           AND lower(trim(coalesce(name, ''))) = lower(trim(?))""",
        (cid(), phone, name),
    ).fetchone()
    return dict(row) if row else None


def register(
    conn: sqlite3.Connection,
    phone: str,
    name: str | None,
    age: int | None,
    sex: str | None,
    language: str = "hi",
) -> dict:
    # A patient is phone + name: one phone can hold a whole family. With a name, only the same
    # name on the same phone is the same patient; a new name is a new patient. With no name,
    # the latest patient on that phone (typing just the number brings back the last one).
    name = (name or "").strip() or None
    existing = find_by_phone_and_name(conn, phone, name) if name else find_by_phone(conn, phone)
    if existing:
        return {"patient": existing, "new": False}
    with transaction(conn):
        pid = conn.execute(
            "INSERT INTO patient (clinic_id, phone, name, age, sex, language) VALUES (?,?,?,?,?,?)",
            (cid(), phone, name, age, sex, language),
        ).lastrowid
        audit(conn, "compounder", "register", f"patient:{pid}")
    return {"patient": patient(conn, pid), "new": True}


def record_consent(conn: sqlite3.Connection, patient_id: int, yes: bool) -> dict:
    p = patient(conn, patient_id)
    if yes and not p["consent_at"]:
        with transaction(conn):
            conn.execute(
                "UPDATE patient SET consent_at = datetime('now') WHERE id = ?", (patient_id,)
            )
            audit(conn, "compounder", "consent", f"patient:{patient_id}", after={"consent": True})
    return patient(conn, patient_id)


REMINDER_MODES = ("none", "call", "whatsapp", "both")
# The patient's own times, IST. Any clock time is allowed: patients keep their own routines
# (a 5 pm "afternoon" dose, a night-shift worker), so the compounder writes what they say.
REMINDER_SLOTS = ("morning", "afternoon", "night")


SET_TIME = {
    "morning": "UPDATE patient SET remind_morning = ? WHERE id = ?",
    "afternoon": "UPDATE patient SET remind_afternoon = ? WHERE id = ?",
    "night": "UPDATE patient SET remind_night = ? WHERE id = ?",
}


def _clean_times(times: dict | None) -> dict[str, str]:
    out = {}
    for slot, value in (times or {}).items():
        if slot not in REMINDER_SLOTS:
            raise VisitError(f"unknown dose time: {slot}")
        value = str(value or "").strip()[:5]
        ok = len(value) == 5 and value[2] == ":" and value.replace(":", "").isdigit()
        if not ok or int(value[:2]) > 23 or int(value[3:]) > 59:
            raise VisitError(f"{slot} reminder time is not a time: use HH:MM, like 09:00")
        out[slot] = value
    return out


def set_reminder_mode(
    conn: sqlite3.Connection, patient_id: int, mode: str, actor: str, times: dict | None = None
) -> dict:
    """How and when the patient wants dose reminders. The time of the choice is the consent
    record. Times are IST 'HH:MM' per dose time (morning, afternoon, night)."""
    if mode not in REMINDER_MODES:
        raise VisitError("reminder mode must be none, call, whatsapp or both")
    clean = _clean_times(times)
    p = patient(conn, patient_id)
    before = {"mode": p["reminder_mode"]} | {s: p[f"remind_{s}"] for s in clean}
    after = {"mode": mode} | clean
    if before != after:
        with transaction(conn):
            if p["reminder_mode"] != mode:
                conn.execute(
                    "UPDATE patient SET reminder_mode = ?, reminder_mode_at = datetime('now') "
                    "WHERE id = ?",
                    (mode, patient_id),
                )
            for slot, value in clean.items():
                conn.execute(SET_TIME[slot], (value, patient_id))
            audit(conn, actor, "reminder_mode", f"patient:{patient_id}", before, after)
    return patient(conn, patient_id)


# ---------- visits ----------

ITEM_SQL = """
SELECT r.*, m.brand, m.form, m.colour, m.hex, m.shape, m.price_paise
FROM rx_item r LEFT JOIN medicine m ON m.id = r.medicine_id
WHERE r.visit_id = ? ORDER BY r.position, r.id
"""


def items(conn: sqlite3.Connection, visit_id: int) -> list[dict]:
    row = conn.execute(
        "SELECT p.language FROM visit v JOIN patient p ON p.id = v.patient_id WHERE v.id = ?",
        (visit_id,),
    ).fetchone()
    lang = row["language"] if row else "hi"
    out = []
    for r in conn.execute(ITEM_SQL, (visit_id,)):
        d = dict(r)
        d["options"] = json.loads(d.pop("options_json") or "[]")
        d["voice_line"] = (
            extraction.voice_note_line(
                d["colour"],
                d["form"] or "tablet",
                d["brand"],
                d["dose"],
                d["timing"],
                d["days"],
                d["amount"],
                d["unit"],
                lang,
            )
            if d["brand"]
            else None
        )
        out.append(d)
    return out


def visit(conn: sqlite3.Connection, visit_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM visit WHERE id = ? AND clinic_id = ?", (visit_id, cid())
    ).fetchone()
    if not row:
        raise VisitError("visit not found", 404)
    v = dict(row)
    v["transcript"] = [
        {k: val for k, val in ln.items() if k != "vp"} | {"has_voice": "vp" in ln}
        for ln in json.loads(v["transcript"])
    ]
    v["patient_mentioned"] = json.loads(v["patient_mentioned"])
    v["items"] = items(conn, visit_id)
    v["patient"] = patient(conn, v["patient_id"])
    doc = auth.doctor(conn, v["doctor_id"]) if v.get("doctor_id") else None
    v["doctor"] = (
        {"id": doc["id"], "name": doc["name"], "specialization": doc["specialization"]}
        if doc
        else None
    )
    return v


def check_doctor(conn: sqlite3.Connection, visit_id: int, staff_id: int) -> None:
    """A doctor may open their own visits and unassigned ones, never another doctor's."""
    row = conn.execute(
        "SELECT doctor_id FROM visit WHERE id = ? AND clinic_id = ?", (visit_id, cid())
    ).fetchone()
    if not row:
        raise VisitError("visit not found", 404)
    if row["doctor_id"] is not None and row["doctor_id"] != staff_id:
        raise VisitError("This patient is in another doctor's queue", 403)


def last_prescription(
    conn: sqlite3.Connection, patient_id: int, before_visit: int | None = None
) -> dict | None:
    row = conn.execute(
        """SELECT id FROM visit WHERE patient_id = ? AND state IN ('approved', 'given') AND id != ?
           ORDER BY COALESCE(approved_at, created_at) DESC LIMIT 1""",
        (patient_id, before_visit or -1),
    ).fetchone()
    return visit(conn, row["id"]) if row else None


def enqueue(
    conn: sqlite3.Connection,
    patient_id: int,
    doctor_id: int | None = None,
    reason: str | None = None,
) -> dict:
    p = patient(conn, patient_id)
    if not p["consent_at"]:
        raise VisitError("Consent needed before this patient's visit can be recorded", 403)
    open_row = conn.execute(
        """SELECT id, state, doctor_id FROM visit
           WHERE patient_id = ? AND state IN ('queued','recording','draft')""",
        (patient_id,),
    ).fetchone()
    if open_row:
        # Waiting with no doctor yet (registered earlier, or the old single queue): this is the
        # moment a doctor is picked, so it gets the doctor, a token and the fee now.
        if (
            doctor_id is not None
            and open_row["doctor_id"] is None
            and open_row["state"] == "queued"
        ):
            doc = auth.doctor(conn, doctor_id)
            with transaction(conn):
                conn.execute(
                    """UPDATE visit SET doctor_id = ?, token = ?, fee_paise = ?,
                       reason = COALESCE(reason, ?) WHERE id = ?""",
                    (
                        doctor_id,
                        next_token(conn, doctor_id),
                        doc["fee_paise"] if doc else None,
                        (reason or "").strip() or None,
                        open_row["id"],
                    ),
                )
                audit(conn, "compounder", "assign_doctor", f"visit:{open_row['id']}")
        return visit(conn, open_row["id"])
    with transaction(conn):
        token, fee = (None, None)
        if doctor_id is not None:
            token = next_token(conn, doctor_id)
            doc = auth.doctor(conn, doctor_id)
            fee = doc["fee_paise"] if doc else None
        vid = conn.execute(
            "INSERT INTO visit (clinic_id, patient_id, doctor_id, reason, token, fee_paise) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (cid(), patient_id, doctor_id, (reason or "").strip() or None, token, fee),
        ).lastrowid
        audit(conn, "compounder", "enqueue", f"visit:{vid}")
    return visit(conn, vid)


def queue(conn: sqlite3.Connection, doctor_id: int | None = None) -> list[dict]:
    """Everyone waiting; with doctor_id, that doctor's patients and the unassigned ones."""
    rows = conn.execute(
        """SELECT v.id, v.state, v.created_at, v.doctor_id, v.reason,
                  p.id AS patient_id, p.name, p.phone, p.age, p.sex
           FROM visit v JOIN patient p ON p.id = v.patient_id
           WHERE v.clinic_id = ? AND v.state IN ('queued', 'recording', 'draft')
             AND (? IS NULL OR v.doctor_id IS NULL OR v.doctor_id = ?)
           ORDER BY v.created_at, v.id""",
        (cid(), doctor_id, doctor_id),
    ).fetchall()
    names = {d["id"]: d["name"] for d in auth.doctors(conn)}
    return [dict(r) | {"doctor": names.get(r["doctor_id"])} for r in rows]


def _raw_lines(conn: sqlite3.Connection, visit_id: int) -> list[dict]:
    row = conn.execute("SELECT transcript FROM visit WHERE id = ?", (visit_id,)).fetchone()
    return json.loads(row["transcript"])


def _require(v: dict, *states: str) -> None:
    if v["state"] not in states:
        raise VisitError(f"Visit is {v['state']}, expected {' or '.join(states)}", 409)


def start(conn: sqlite3.Connection, visit_id: int, doctor_id: int | None = None) -> dict:
    """Start (or resume) the consultation. A visit nobody was assigned to becomes the starting
    doctor's, so it leaves the other doctors' queues and counts."""
    v = visit(conn, visit_id)
    _require(v, "queued", "recording", "draft")
    if not v["patient"]["consent_at"]:
        raise VisitError("No recording without consent", 403)
    conn.execute(
        "UPDATE visit SET state = 'recording', doctor_id = COALESCE(doctor_id, ?) WHERE id = ?",
        (doctor_id, visit_id),
    )
    return visit(conn, visit_id)


def add_line(
    conn: sqlite3.Connection,
    visit_id: int,
    speaker: str,
    text: str,
    unclear: bool,
    voiceprint: list[float] | None = None,
    t0: float | None = None,
    t1: float | None = None,
) -> dict:
    v = visit(conn, visit_id)
    _require(v, "recording")
    # Browser speech and Whisper may return Devanagari; the parser reads Latin Hinglish.
    text = shelf.to_latin(text)
    if speaker not in ("Doctor", "Patient"):
        speaker = extraction.live_speaker(conn, _raw_lines(conn, visit_id), text, voiceprint)
    line = {"speaker": speaker, "text": text.strip(), "unclear": unclear}
    if voiceprint:
        line["vp"] = voiceprint  # kept only until End visit, then deleted
    if t0 is not None and t1 is not None:
        line["t"] = [round(t0, 2), round(t1, 2)]  # where this clip sits in the recording
    lines = _raw_lines(conn, visit_id) + [line]
    conn.execute(
        "UPDATE visit SET transcript = ? WHERE id = ?",
        (json.dumps(lines, ensure_ascii=False), visit_id),
    )
    shown = [{k: val for k, val in ln.items() if k != "vp"} for ln in lines]
    return {"index": len(lines) - 1, "lines": shown}


def edit_line(
    conn: sqlite3.Connection,
    visit_id: int,
    index: int,
    text: str | None,
    speaker: str | None,
    delete: bool,
) -> list[dict]:
    v = visit(conn, visit_id)
    _require(v, "recording")
    lines = _raw_lines(conn, visit_id)
    if not 0 <= index < len(lines):
        raise VisitError("line not found", 404)
    if delete:
        lines.pop(index)
    else:
        if text is not None:
            lines[index] = {**lines[index], "text": shelf.to_latin(text).strip(), "unclear": False}
        if speaker in ("Doctor", "Patient"):
            lines[index]["speaker"] = speaker
    conn.execute(
        "UPDATE visit SET transcript = ? WHERE id = ?",
        (json.dumps(lines, ensure_ascii=False), visit_id),
    )
    return lines


def _write_items(conn: sqlite3.Connection, visit_id: int, rows: list[dict]) -> None:
    conn.execute("DELETE FROM rx_item WHERE visit_id = ?", (visit_id,))
    for i, it in enumerate(rows, start=1):
        conn.execute(
            """INSERT INTO rx_item (clinic_id, visit_id, position, heard, medicine_id, status,
               flag_reason, confidence, options_json, dose, timing, days, qty, evidence, amount,
               unit)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                cid(),
                visit_id,
                i,
                it.get("heard"),
                it.get("medicine_id"),
                it["status"],
                it.get("flag_reason"),
                it.get("confidence"),
                json.dumps(it.get("options") or []),
                it.get("dose"),
                it.get("timing"),
                it.get("days"),
                it.get("qty"),
                it.get("evidence"),
                it.get("amount"),
                it.get("unit"),
            ),
        )


def end(conn: sqlite3.Connection, visit_id: int) -> dict:
    v = visit(conn, visit_id)
    _require(v, "recording")
    lines = _raw_lines(conn, visit_id)
    voices = extraction.assign_voices(conn, lines)  # also deletes the voiceprints
    draft, provider, raw = extraction.build_draft(conn, lines)
    with transaction(conn):
        conn.execute(
            """UPDATE visit SET state = 'draft', transcript = ?, complaints = ?, findings = ?,
               diagnosis = ?,
               patient_mentioned = ?, voices = ? WHERE id = ?""",
            (
                json.dumps(lines, ensure_ascii=False),
                draft["complaints"],
                draft["findings"],
                draft["diagnosis"],
                json.dumps(draft["patient_mentioned"], ensure_ascii=False),
                voices,
                visit_id,
            ),
        )
        _write_items(conn, visit_id, draft["items"])
        conn.execute(
            "INSERT INTO ai_draft (clinic_id, visit_id, provider, raw_json) VALUES (?,?,?,?)",
            (cid(), visit_id, provider, raw),
        )
    return visit(conn, visit_id) | {"provider": provider, "voices": voices}


def same_as_last(conn: sqlite3.Connection, visit_id: int) -> dict:
    v = visit(conn, visit_id)
    _require(v, "queued", "recording", "draft")
    last = last_prescription(conn, v["patient_id"], before_visit=visit_id)
    if not last:
        raise VisitError("No earlier prescription for this patient", 404)
    rows = []
    for it in last["items"]:
        status, flag, qty = extraction.check_item(
            conn,
            it["medicine_id"],
            it["dose"],
            it["days"],
            "green",
            it.get("amount"),
            it.get("unit"),
        )
        rows.append(
            it
            | {"status": status, "flag_reason": flag, "qty": qty, "options": [], "confidence": 1.0}
        )
    with transaction(conn):
        conn.execute(
            "UPDATE visit SET state = 'draft', complaints = COALESCE(complaints, ?),"
            " parent_visit_id = ? WHERE id = ?",
            (last["complaints"], last["id"], visit_id),
        )
        _write_items(conn, visit_id, rows)
    return visit(conn, visit_id)


def _item(conn: sqlite3.Connection, visit_id: int, item_id: int) -> dict:
    it = next((i for i in items(conn, visit_id) if i["id"] == item_id), None)
    if not it:
        raise VisitError("item not found", 404)
    return it


def _log_edit(conn, visit_id, item_id, field, before, after) -> None:
    conn.execute(
        "INSERT INTO draft_edit (clinic_id, visit_id, rx_item_id, field, before, after)"
        " VALUES (?,?,?,?,?,?)",
        (
            cid(),
            visit_id,
            item_id,
            field,
            None if before is None else str(before),
            None if after is None else str(after),
        ),
    )


def update_item(conn: sqlite3.Connection, visit_id: int, item_id: int, changes: dict) -> dict:
    v = visit(conn, visit_id)
    _require(v, "draft")
    it = _item(conn, visit_id, item_id)
    keys = ("medicine_id", "dose", "timing", "days", "amount", "unit")
    new = {k: changes[k] for k in keys if k in changes}
    with transaction(conn):
        for k, val in new.items():
            if val != it[k]:
                _log_edit(
                    conn, visit_id, item_id, "medicine" if k == "medicine_id" else k, it[k], val
                )
        merged = it | new
        status, flag, qty = extraction.check_item(
            conn,
            merged["medicine_id"],
            merged["dose"],
            merged["days"],
            "green",
            merged["amount"],
            merged["unit"],
        )
        conn.execute(
            """UPDATE rx_item SET medicine_id = ?, dose = ?, timing = ?, days = ?, amount = ?,
               unit = ?, qty = ?, status = ?, flag_reason = ? WHERE id = ?""",
            (
                merged["medicine_id"],
                merged["dose"],
                merged["timing"],
                merged["days"],
                merged["amount"],
                merged["unit"],
                qty,
                status,
                flag,
                item_id,
            ),
        )
    return visit(conn, visit_id)


def remove_item(conn: sqlite3.Connection, visit_id: int, item_id: int) -> dict:
    v = visit(conn, visit_id)
    _require(v, "draft")
    it = _item(conn, visit_id, item_id)
    with transaction(conn):
        _log_edit(conn, visit_id, item_id, "removed", it["brand"] or it["heard"], None)
        conn.execute("DELETE FROM rx_item WHERE id = ?", (item_id,))
    return visit(conn, visit_id)


def add_item(
    conn: sqlite3.Connection,
    visit_id: int,
    medicine_id: int,
    dose: str | None,
    timing: str | None,
    days: int | None,
) -> dict:
    v = visit(conn, visit_id)
    _require(v, "recording", "draft")
    if not shelf.medicine(conn, medicine_id):
        raise VisitError("not on this shelf", 404)
    status, flag, qty = extraction.check_item(conn, medicine_id, dose, days)
    pos = len(v["items"]) + 1
    with transaction(conn):
        conn.execute("UPDATE visit SET state = 'draft' WHERE id = ?", (visit_id,))
        item_id = conn.execute(
            """INSERT INTO rx_item (clinic_id, visit_id, position, medicine_id, status, flag_reason,
               dose,
               timing, days, qty, confidence) VALUES (?,?,?,?,?,?,?,?,?,?,1.0)""",
            (cid(), visit_id, pos, medicine_id, status, flag, dose, timing, days, qty),
        ).lastrowid
        _log_edit(conn, visit_id, item_id, "added", None, medicine_id)
    return visit(conn, visit_id)


# ---------- voice corrections ----------

TIMING_WORDS = {
    "after food": "khane ke baad",
    "before food": "khane se pehle",
    "empty stomach": "khali pet",
    "at bedtime": "sone se pehle",
}


def _label(op: dict, rows: dict[int, dict], match) -> str:
    """One line the doctor reads before saying yes."""
    row = rows.get(op.get("item_id"))
    name = (row["brand"] or row["heard"]) if row else ""
    parts = [
        op.get("dose"),
        TIMING_WORDS.get(op.get("timing"), op.get("timing")),
        op.get("days") and f"{op['days']} din",
    ]
    extra = ", ".join(str(p) for p in parts if p)
    if op["op"] in ("replace", "add"):
        m = match(op["heard"])
        target = m.brand or op["heard"]
        note = "" if m.status == "green" else " (not sure it is on the shelf, check the row)"
        if op["op"] == "replace":
            return f"{name} → {target}{', ' + extra if extra else ''}{note}"
        return f"Jodega: {target}{', ' + extra if extra else ''}{note}"
    if op["op"] == "remove":
        return f"Hatega: {name}"
    changes = [f"{k} {row[k] or '–'} → {op[k]}" for k in ("dose", "timing", "days") if k in op]
    return f"{name}: " + ", ".join(changes)


def _set_heard(conn, visit_id: int, item: dict, heard: str, m, fields: dict) -> None:
    """Point a row at a name the shelf does not match cleanly: yellow with options, or red."""
    merged = {k: fields.get(k, item[k]) for k in ("dose", "timing", "days")}
    status, flag, qty = extraction.check_item(conn, None, merged["dose"], merged["days"], m.status)
    conn.execute(
        """UPDATE rx_item SET heard = ?, medicine_id = NULL, status = ?, flag_reason = ?,
           options_json = ?, dose = ?, timing = ?, days = ?, qty = ? WHERE id = ?""",
        (
            heard,
            status,
            flag,
            json.dumps(m.options if m.status == "yellow" else []),
            merged["dose"],
            merged["timing"],
            merged["days"],
            qty,
            item["id"],
        ),
    )
    _log_edit(conn, visit_id, item["id"], "medicine", item["brand"] or item["heard"], heard)


def _add_heard(conn, visit_id: int, heard: str, m, fields: dict) -> None:
    status, flag, qty = extraction.check_item(
        conn, None, fields.get("dose"), fields.get("days"), m.status
    )
    pos = len(items(conn, visit_id)) + 1
    item_id = conn.execute(
        """INSERT INTO rx_item (clinic_id, visit_id, position, heard, status, flag_reason,
           options_json, dose, timing, days, qty, confidence) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            cid(),
            visit_id,
            pos,
            heard,
            status,
            flag,
            json.dumps(m.options if m.status == "yellow" else []),
            fields.get("dose"),
            fields.get("timing"),
            fields.get("days"),
            qty,
            m.score / 100,
        ),
    ).lastrowid
    _log_edit(conn, visit_id, item_id, "added", None, heard)


def correct(conn: sqlite3.Connection, visit_id: int, text: str, apply: bool) -> dict:
    """Preview (apply=False) or apply a spoken correction. Preview never changes anything.
    Apply re-reads the sentence against the current draft, so what is applied is what is shown
    for the draft as it is now. Every change goes through the same edit log as a tap."""
    v = visit(conn, visit_id)
    _require(v, "draft")
    plan = extraction.parse_correction(conn, text, v["items"])
    rows = {i["id"]: i for i in v["items"]}
    match = shelf.name_matcher(conn)
    for op in plan["ops"]:
        op["label"] = _label(op, rows, match)
    out = {"text": text, "ops": plan["ops"], "message": plan["message"], "applied": False}
    if not apply or not plan["ops"]:
        return out
    for op in plan["ops"]:
        fields = {k: op[k] for k in ("dose", "timing", "days") if k in op}
        if op["op"] == "remove":
            remove_item(conn, visit_id, op["item_id"])
        elif op["op"] == "set":
            update_item(conn, visit_id, op["item_id"], fields)
        elif op["op"] == "replace":
            m = match(op["heard"])
            if m.status == "green":
                update_item(conn, visit_id, op["item_id"], {"medicine_id": m.medicine_id} | fields)
            else:
                with transaction(conn):
                    _set_heard(conn, visit_id, rows[op["item_id"]], op["heard"], m, fields)
        elif op["op"] == "add":
            m = match(op["heard"])
            if m.status == "green":
                add_item(
                    conn,
                    visit_id,
                    m.medicine_id,
                    fields.get("dose"),
                    fields.get("timing"),
                    fields.get("days"),
                )
            else:
                with transaction(conn):
                    _add_heard(conn, visit_id, op["heard"], m, fields)
    audit(
        conn,
        "doctor",
        "voice_correction",
        f"visit:{visit_id}",
        after=[o["label"] for o in plan["ops"]],
    )
    return out | {"applied": True, "visit": visit(conn, visit_id)}


def approve(
    conn: sqlite3.Connection,
    visit_id: int,
    send_patient: bool = True,
    checkin: bool = True,
    closing_note: str | None = None,
) -> dict:
    """The safety gate. Enforced here on the server, not by hiding a button: every row must be
    green (on this clinic's shelf, in stock, dose and days filled) before anything goes out.

    The doctor also chooses what the patient gets: the parchi on WhatsApp, a check-in after the
    course, and an optional closing note the doctor writes (never the AI)."""
    v = visit(conn, visit_id)
    if v["state"] in ("approved", "given"):
        return v  # idempotent: a double tap changes nothing
    _require(v, "draft")
    if not v["items"]:
        raise VisitError("Nothing to approve", 409)
    blocked = [i for i in v["items"] if i["status"] != "green"]
    if blocked:
        names = ", ".join(i["brand"] or i["heard"] or "?" for i in blocked)
        raise VisitError(f"Fix the yellow and red rows first: {names}", 409)
    with transaction(conn):
        for n, it in enumerate(v["items"], start=1):
            conn.execute("UPDATE rx_item SET packet_no = ? WHERE id = ?", (n, it["id"]))
        note = " ".join((closing_note or "").split())[:300] or None
        conn.execute(
            """UPDATE visit SET state = 'approved', approved_at = datetime('now'),
               send_patient = ?, checkin = ?, closing_note = ? WHERE id = ?""",
            (int(send_patient), int(checkin), note, visit_id),
        )
        audit(
            conn,
            "doctor",
            "approve",
            f"visit:{visit_id}",
            after={
                "items": [i["brand"] for i in v["items"]],
                "send_patient": send_patient,
                "checkin": checkin,
                "closing_note": bool(note),
            },
        )
    return visit(conn, visit_id)


def approved_waiting(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id FROM visit WHERE clinic_id = ? AND state = 'approved' ORDER BY approved_at",
        (cid(),),
    ).fetchall()
    return [visit(conn, r["id"]) for r in rows]


def mark_given(conn: sqlite3.Connection, visit_id: int, given: dict[int, int]) -> None:
    """Called by the pharmacist flow inside its own transaction."""
    for item_id, qty in given.items():
        conn.execute("UPDATE rx_item SET qty_given = ? WHERE id = ?", (qty, item_id))
    conn.execute(
        "UPDATE visit SET state = 'given', given_at = datetime('now') WHERE id = ?", (visit_id,)
    )
    audit(conn, "pharmacist", "give", f"visit:{visit_id}", after=given)


# ---------- follow-up and referral hooks ----------


def history(conn: sqlite3.Connection, patient_id: int, limit: int | None = None) -> list[dict]:
    """Approved or given visits, newest first: the patient page and the referral summary.
    Unknown patient raises. No limit means every visit."""
    patient(conn, patient_id)
    rows = conn.execute(
        """SELECT id FROM visit WHERE patient_id = ? AND clinic_id = ?
           AND state IN ('approved', 'given')
           ORDER BY COALESCE(approved_at, created_at) DESC, id DESC LIMIT ?""",
        (patient_id, cid(), -1 if limit is None else limit),
    ).fetchall()
    return [visit(conn, r["id"]) for r in rows]


def set_feeling(conn: sqlite3.Connection, visit_id: int, feeling: str) -> None:
    conn.execute("UPDATE visit SET feeling = ? WHERE id = ?", (feeling, visit_id))
    audit(conn, "patient", "checkin", f"visit:{visit_id}", after={"feeling": feeling})


def link_followup(conn: sqlite3.Connection, visit_id: int, parent_visit_id: int) -> None:
    """A free follow-up visit points at the parchi it follows up on."""
    conn.execute(
        "UPDATE visit SET parent_visit_id = ? WHERE id = ? AND parent_visit_id IS NULL",
        (parent_visit_id, visit_id),
    )
    audit(conn, "compounder", "followup", f"visit:{visit_id}", after={"of": parent_visit_id})


def stats(conn: sqlite3.Connection, doctor_id: int | None = None) -> dict:
    """Clinic counts. For a doctor, the queue counts cover their own and unassigned visits, and
    "done today" and drug-name accuracy cover only their own. "Today" is the India day."""

    def one(sql: str, *args) -> int:
        return conn.execute(sql, args).fetchone()[0]

    c = cid()
    mine = (c, doctor_id, doctor_id)
    # Drug-name accuracy, over approved visits the AI drafted (this doctor's, for a doctor):
    # every medicine the AI drafted, and how many of those the doctor replaced or removed.
    # Picking an option on a yellow row is a confirmation, not a correction. Rows the doctor
    # added by hand were never the AI's guess, so they are left out of both numbers.
    vids = [
        r[0]
        for r in conn.execute(
            """SELECT v.id FROM visit v WHERE v.clinic_id = ? AND (? IS NULL OR v.doctor_id = ?)
               AND v.state IN ('approved', 'given') AND v.id IN (SELECT visit_id FROM ai_draft)""",
            mine,
        )
    ]
    items: set[int] = set()
    added: set[int] = set()
    fixed: set[int] = set()
    for vid in vids:
        items |= {r[0] for r in conn.execute("SELECT id FROM rx_item WHERE visit_id = ?", (vid,))}
        for e in conn.execute(
            "SELECT rx_item_id, field, before FROM draft_edit WHERE visit_id = ?", (vid,)
        ):
            if e["field"] == "added":
                added.add(e["rx_item_id"])
            elif e["field"] == "removed" or (e["field"] == "medicine" and e["before"]):
                fixed.add(e["rx_item_id"])
    changed = len(fixed - added)
    drafted = len(items - added - fixed) + changed
    rate = round(100 * changed / drafted, 1) if drafted else None
    return {
        "waiting": one(
            "SELECT COUNT(*) FROM visit WHERE clinic_id = ? AND state = 'queued' "
            "AND (? IS NULL OR doctor_id IS NULL OR doctor_id = ?)",
            *mine,
        ),
        "in_consultation": one(
            "SELECT COUNT(*) FROM visit WHERE clinic_id = ? AND state IN ('recording', 'draft') "
            "AND (? IS NULL OR doctor_id IS NULL OR doctor_id = ?)",
            *mine,
        ),
        # "Today" is the India day: stored UTC + 5:30.
        "approved_today": one(
            "SELECT COUNT(*) FROM visit WHERE clinic_id = ? "
            "AND date(approved_at, '+330 minutes') = date('now', '+330 minutes') "
            "AND (? IS NULL OR doctor_id = ?)",
            *mine,
        ),
        "given_today": one(
            "SELECT COUNT(*) FROM visit WHERE clinic_id = ? "
            "AND date(given_at, '+330 minutes') = date('now', '+330 minutes')",
            c,
        ),
        "registered_today": one(
            "SELECT COUNT(*) FROM patient WHERE clinic_id = ? "
            "AND date(created_at, '+330 minutes') = date('now', '+330 minutes')",
            c,
        ),
        "patients": one("SELECT COUNT(*) FROM patient WHERE clinic_id = ?", c),
        "approved_visits": one(
            "SELECT COUNT(*) FROM visit WHERE clinic_id = ? AND state IN ('approved', 'given')", c
        ),
        "drafted_items": drafted,
        "drug_name_corrections": changed,
        "drug_name_error_rate": rate,
    }


def _stored_utc(ts: str) -> str:
    """ISO time from the browser (any offset) to the 'YYYY-MM-DD HH:MM:SS' UTC text visits use."""
    # A "+05:30" offset in an unencoded URL arrives as " 05:30"; put the plus back.
    ts = ts.strip().replace(" ", "+") if "T" in ts else ts.strip()
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError as exc:
        raise VisitError("Invalid date", 422) from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


VISIT_LOG_MAX_DAYS = 92


def visits_between(conn: sqlite3.Connection, start: str, end: str) -> list[dict]:
    """Done visits (approved or given), approved in [start, end), newest first: the day-by-day
    visit log. The browser sends its own midnights, so days follow IST without server maths."""
    lo, hi = _stored_utc(start), _stored_utc(end)
    if hi <= lo:
        raise VisitError("The end date must be after the start date", 422)
    span = datetime.fromisoformat(hi) - datetime.fromisoformat(lo)
    if span > timedelta(days=VISIT_LOG_MAX_DAYS):
        raise VisitError(f"Pick at most {VISIT_LOG_MAX_DAYS} days at a time", 422)
    rows = conn.execute(
        """SELECT v.id, v.state, v.token, v.reason, v.complaints, v.approved_at, v.given_at,
                  v.fee_paise, v.parent_visit_id, v.doctor_id,
                  p.id AS patient_id, p.name, p.phone, p.age, p.sex,
                  (SELECT GROUP_CONCAT(m.brand, ', ') FROM rx_item i
                     JOIN medicine m ON m.id = i.medicine_id
                     WHERE i.visit_id = v.id) AS medicines
           FROM visit v JOIN patient p ON p.id = v.patient_id
           WHERE v.clinic_id = ? AND v.state IN ('approved', 'given')
             AND v.approved_at >= ? AND v.approved_at < ?
           ORDER BY v.approved_at DESC, v.id DESC""",
        (cid(), lo, hi),
    ).fetchall()
    names = {d["id"]: d["name"] for d in auth.doctors(conn)}
    return [dict(r) | {"doctor": names.get(r["doctor_id"])} for r in rows]


def patients_list(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """SELECT p.id, p.name, p.phone, p.age, p.sex, p.consent_at, p.language, p.reminder_mode,
                  p.remind_morning, p.remind_afternoon, p.remind_night,
                  (SELECT COUNT(*) FROM visit v WHERE v.patient_id = p.id
                     AND v.state IN ('approved', 'given')) AS visits,
                  (SELECT MAX(COALESCE(v.approved_at, v.created_at)) FROM visit v
                     WHERE v.patient_id = p.id AND v.state IN ('approved', 'given')) AS last_visit,
                  (SELECT v.complaints FROM visit v WHERE v.patient_id = p.id
                     AND v.state IN ('approved', 'given')
                     ORDER BY COALESCE(v.approved_at, v.created_at) DESC LIMIT 1) AS last_complaint
           FROM patient p WHERE p.clinic_id = ?
           ORDER BY MAX(COALESCE(last_visit, ''), p.created_at) DESC, p.id DESC""",
        (cid(),),
    ).fetchall()
    return [dict(r) for r in rows]


def use_final_transcript(conn: sqlite3.Connection, visit_id: int, segments: list[dict]) -> int:
    """Replace the live clip lines with the whole-recording transcript (more accurate).

    Each sentence keeps the voice and speaker guess of the live clip it overlaps in time, so the
    voice hints survive. Returns how many sentences were kept.
    """
    v = visit(conn, visit_id)
    _require(v, "recording")
    live = [ln for ln in _raw_lines(conn, visit_id) if ln.get("t")]
    lines: list[dict] = []
    for seg in segments:
        text = shelf.to_latin(seg["text"]).strip()
        if not text:
            continue
        mid = (seg["start"] + seg["end"]) / 2
        near = min(
            live,
            key=lambda ln: (
                0
                if ln["t"][0] <= mid <= ln["t"][1]
                else min(abs(mid - ln["t"][0]), abs(mid - ln["t"][1]))
            ),
            default=None,
        )
        vp = near.get("vp") if near else None
        line = {
            "speaker": extraction.live_speaker(conn, lines, text, vp),
            "text": text,
            "unclear": bool(seg.get("unclear")),
            "t": [round(seg["start"], 2), round(seg["end"], 2)],
        }
        if vp:
            line["vp"] = vp
        lines.append(line)
    if lines:
        conn.execute(
            "UPDATE visit SET transcript = ? WHERE id = ?",
            (json.dumps(lines, ensure_ascii=False), visit_id),
        )
    return len(lines)


MINUTES_PER_PATIENT = 10


def next_token(conn: sqlite3.Connection, doctor_id: int) -> int:
    """Token numbers start at 1 for each doctor every day (India time)."""
    row = conn.execute(
        """SELECT COALESCE(MAX(token), 0) FROM visit
           WHERE clinic_id = ? AND doctor_id = ?
             AND date(created_at, '+330 minutes') = date('now', '+330 minutes')""",
        (cid(), doctor_id),
    ).fetchone()
    return row[0] + 1


def waive_fee(conn: sqlite3.Connection, visit_id: int) -> None:
    """A free follow-up costs nothing."""
    conn.execute("UPDATE visit SET fee_paise = 0 WHERE id = ? AND clinic_id = ?", (visit_id, cid()))


def _ist(ts: str) -> datetime:
    return datetime.fromisoformat(ts).replace(tzinfo=UTC) + timedelta(minutes=330)


def _clock(t: datetime) -> str:
    return f"{t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"


def appointment(conn: sqlite3.Connection, visit_id: int) -> dict:
    """Everything on the appointment slip. Only what the front desk entered or the server
    worked out (token, wait, fee): nothing written by a model reaches the patient."""
    v = visit(conn, visit_id)
    if not v.get("doctor_id"):
        raise VisitError("This visit has no doctor yet", 409)
    p = v["patient"]
    doc = auth.doctor(conn, v["doctor_id"]) or {}
    h = auth.hospital(conn, v["clinic_id"]) or {}
    ahead = conn.execute(
        """SELECT COUNT(*) FROM visit WHERE clinic_id = ? AND doctor_id = ? AND id < ?
           AND state IN ('queued', 'recording', 'draft')""",
        (cid(), v["doctor_id"], visit_id),
    ).fetchone()[0]
    at = _ist(v["created_at"])
    expected = at + timedelta(minutes=MINUTES_PER_PATIENT * ahead)
    fee = v.get("fee_paise")
    return {
        "hospital": h.get("name") or "Clinic",
        "hospital_id": h.get("code"),
        "address": h.get("address"),
        "doctor": doc.get("name") or "Doctor",
        "specialization": doc.get("specialization"),
        "patient": p.get("name") or "Patient",
        "age": p.get("age"),
        "sex": p.get("sex"),
        "phone": p.get("phone"),
        "token": v.get("token") or "-",
        "date": f"{at.day} {at:%b %Y}",
        "registered_at": _clock(at),
        "expected_at": _clock(expected) if ahead else f"{_clock(at)} (you are next)",
        "ahead": ahead,
        "problem": v.get("reason"),
        "fee": "Free follow-up" if fee == 0 else (f"Rs {fee // 100}" if fee else None),
        "fee_paise": fee,
    }
