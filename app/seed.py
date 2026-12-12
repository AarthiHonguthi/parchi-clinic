"""Demo clinic data, loaded once into an empty database. All names and numbers are fictional.

Seeding writes several modules' tables directly, so it lives outside app/modules on purpose.
"""

import json
import sqlite3
from datetime import timedelta
from pathlib import Path

from app import config
from app.db import transaction
from app.tenant import cid, use

SEED = Path(__file__).resolve().parent.parent / "seed"


def _load(name: str) -> dict:
    return json.loads((SEED / name).read_text(encoding="utf-8"))


def demo_script() -> list[list[str]]:
    return _load("patients.json")["demo_script"]


def _visit(conn, patient_id: int, ids: dict, v: dict, state: str, when: str | None) -> int:
    vid = conn.execute(
        """INSERT INTO visit (clinic_id, patient_id, state, complaints, findings, advice,
           approved_at, given_at, created_at)
           VALUES (?,?,?,?,?,?,?,?,COALESCE(?, datetime('now')))""",
        (
            cid(),
            patient_id,
            state,
            v.get("complaints"),
            v.get("findings"),
            v.get("advice"),
            when if state == "given" else None,
            when if state == "given" else None,
            when,
        ),
    ).lastrowid
    if state == "approved":
        conn.execute("UPDATE visit SET approved_at = datetime('now') WHERE id = ?", (vid,))
    for i, it in enumerate(v.get("items", []), start=1):
        per_day = 1 if it["dose"] == "SOS" else sum(int(x) for x in it["dose"].split("-"))
        conn.execute(
            """INSERT INTO rx_item (clinic_id, visit_id, position, heard, medicine_id, status,
               dose, timing, days, qty, packet_no) VALUES (?,?,?,?,?,'green',?,?,?,?,?)""",
            (
                cid(),
                vid,
                i,
                it["brand"],
                ids[it["brand"]],
                it["dose"],
                it["timing"],
                it["days"],
                per_day * it["days"],
                i,
            ),
        )
    return vid


def _phone(p: dict) -> str:
    """A demo patient's phone. "phone_env" names a setting (for example DEMO_PHONE_TRISHNA) that
    holds a real number for a live demo, so a personal number never sits in the repo."""
    real = config.env(p["phone_env"]) if p.get("phone_env") else ""
    digits = "".join(c for c in real if c.isdigit())
    return digits if len(digits) == 10 else p["phone"]


def _shelf(conn: sqlite3.Connection, shelf: dict) -> dict[str, int]:
    """The demo medicines, batches and opening stock for the current hospital."""
    ids: dict[str, int] = {}
    for m in shelf["medicines"]:
        mid = conn.execute(
            """INSERT INTO medicine (clinic_id, brand, salt, strength, form, colour, shape,
               hex, price_paise, reorder_level, aliases) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                cid(),
                m["brand"],
                m["salt"],
                m["strength"],
                m["form"],
                m["colour"],
                m["shape"],
                m["hex"],
                m["price_paise"],
                m["reorder_level"],
                json.dumps(m["aliases"]),
            ),
        ).lastrowid
        ids[m["brand"]] = mid
        for b in m["batches"]:
            bid = conn.execute(
                "INSERT INTO batch (clinic_id, medicine_id, batch_no, expiry) VALUES (?,?,?,?)",
                (cid(), mid, b["batch_no"], b["expiry"]),
            ).lastrowid
            conn.execute(
                "INSERT INTO stock_movement (clinic_id, batch_id, delta, reason)"
                " VALUES (?,?,?,'opening')",
                (cid(), bid, b["qty"]),
            )
    return ids


def copy_demo_shelf(conn: sqlite3.Connection, clinic_id: int) -> None:
    """A new hospital starts with the demo shelf, so prescribing works at once (plan 0013).
    Call inside the caller's transaction."""
    with use(clinic_id):
        _shelf(conn, _load("shelf.json"))


def seed_if_empty(conn: sqlite3.Connection) -> bool:
    if conn.execute("SELECT 1 FROM clinic LIMIT 1").fetchone():
        return False
    shelf, people = _load("shelf.json"), _load("patients.json")
    with transaction(conn):
        k = shelf["clinic"]
        conn.execute(
            "INSERT INTO clinic (id, name, doctor_name, address, code, join_code) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (cid(), k["name"], k["doctor_name"], k["address"], f"HSP-{1000 + cid()}", "246810"),
        )
        for s in shelf["staff"]:
            conn.execute(
                "INSERT INTO staff (clinic_id, name, role, login, specialization, fee_paise) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    cid(),
                    s["name"],
                    s["role"],
                    s.get("login"),
                    s.get("specialization"),
                    s.get("fee_paise"),
                ),
            )
        ids = _shelf(conn, shelf)
        by_phone: dict[str, int] = {}
        for p in people["patients"]:
            pid = conn.execute(
                """INSERT INTO patient (clinic_id, phone, name, age, sex, consent_at, created_at)
                   VALUES (?,?,?,?,?,datetime('now','-60 days'),datetime('now','-60 days'))""",
                (cid(), p["phone"], p["name"], p["age"], p["sex"]),
            ).lastrowid
            by_phone[p["phone"]] = pid
            v = p["past_visit"]
            when = (config.now() - timedelta(days=v["days_ago"])).strftime("%Y-%m-%d %H:%M:%S")
            _visit(conn, pid, ids, v, "given", when)
        for p in people.get("more_patients", []):
            by_phone[p["phone"]] = conn.execute(
                """INSERT INTO patient (clinic_id, phone, name, age, sex, language, consent_at,
                   created_at)
                   VALUES (?,?,?,?,?,?,datetime('now','-90 days'),datetime('now','-90 days'))""",
                (cid(), _phone(p), p["name"], p["age"], p["sex"], p.get("language", "hi")),
            ).lastrowid
        today = people.get("today", {})
        for phone in today.get("queued", []):
            _visit(conn, by_phone[phone], ids, {}, "queued", None)
        for v in today.get("approved", []):
            _visit(conn, by_phone[v["phone"]], ids, v, "approved", None)
        _bookings(conn, by_phone, ids)
    return True


# Demo calendar: (days from today, IST hour, minute, phone, minutes, reason, kind)
DEMO_BOOKINGS = [
    (0, 9, 30, "9876500002", 15, "BP review", "review"),
    (0, 10, 0, "9876500003", 15, "Fever follow-up", "follow_up"),
    (0, 11, 0, "9876500004", 30, "Sugar check", "review"),
    (0, 17, 30, "9876500002", 15, "Acidity", "new"),
    (1, 9, 0, "9876500003", 15, "Body pain", "new"),
    (1, 10, 30, "9876500004", 20, "Sugar follow-up", "follow_up"),
    (1, 18, 0, "9876500002", 15, "BP review", "review"),
    (2, 11, 30, "9876500003", 15, "Cough", "new"),
    (3, 9, 30, "9876500004", 30, "Diet advice", "review"),
    (-1, 10, 0, "9876500002", 15, "BP check", "review"),
]


REASONS = [
    ("Fever", "new"),
    ("Cough and cold", "new"),
    ("BP review", "review"),
    ("Sugar check", "review"),
    ("Acidity", "new"),
    ("Body pain", "new"),
    ("Fever follow-up", "follow_up"),
    ("Skin rash", "new"),
    ("Diet advice", "review"),
    ("Back pain", "new"),
    ("Sugar follow-up", "follow_up"),
    ("Headache", "new"),
    ("Dressing change", "follow_up"),
]
SLOTS = [(h, m) for h in range(9, 13) for m in (0, 15, 30, 45)] + [
    (h, m) for h in range(17, 21) for m in (0, 15, 30, 45)
]


def _bookings(conn, by_phone: dict, ids: dict) -> None:
    """Demo calendar: the fixed bookings above, plus the whole month so far and the next week.

    Deterministic (fixed random seed), so every fresh demo looks the same.
    """
    import random
    from datetime import UTC, datetime, timedelta, timezone

    ist = timezone(timedelta(hours=5, minutes=30))
    today = datetime.now(ist).date()
    rng = random.Random(42)  # noqa: S311 -- fixed demo data, not security
    used: set[tuple] = set()

    def add(day, hour, minute, pid, minutes, reason, kind, status):
        local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=ist)
        used.add((day, hour, minute))
        visit_id = None
        if status == "done":
            when = local.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")
            visit_id = _visit(conn, pid, ids, _past_rx(reason, rng), "given", when)
        conn.execute(
            """INSERT INTO booking (clinic_id, patient_id, starts_at, minutes, reason, kind,
               status, visit_id, created_by) VALUES (?,?,?,?,?,?,?,?, 'seed')""",
            (
                cid(),
                pid,
                local.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                minutes,
                reason,
                kind,
                status,
                visit_id,
            ),
        )

    for days, hour, minute, phone, minutes, reason, kind in DEMO_BOOKINGS:
        day = today + timedelta(days=days)
        add(
            day,
            hour,
            minute,
            by_phone[phone],
            minutes,
            reason,
            kind,
            "done" if days < 0 else "booked",
        )

    pids = list(by_phone.values())
    start = today.replace(day=1)
    day = start
    while day <= today + timedelta(days=7):
        if day != today:
            count = rng.randint(1, 3) if day.weekday() == 6 else rng.randint(3, 6)
            for hour, minute in rng.sample(SLOTS, count):
                if (day, hour, minute) in used:
                    continue
                reason, kind = rng.choice(REASONS)
                if day < today:
                    status = rng.choices(["done", "no_show", "cancelled"], [86, 8, 6])[0]
                else:
                    status = "booked"
                add(
                    day,
                    hour,
                    minute,
                    rng.choice(pids),
                    rng.choice([10, 15, 15, 15, 20, 30]),
                    reason,
                    kind,
                    status,
                )
        day += timedelta(days=1)


# What the doctor prescribed for each kind of demo visit: (findings options, items, advice).
PAST_RX = {
    "Fever": (
        ["Temp 100.8 F", "Temp 101.2 F"],
        [("Dolo 650", "1-0-1", "after food", 3)],
        "Paani zyada piyein, aaram karein.",
    ),
    "Cough and cold": (
        ["Throat red", "Chest clear"],
        [("Cetzine 10", "0-0-1", "after food", 5), ("Montair LC", "0-0-1", "after food", 5)],
        "Garam paani se garare karein.",
    ),
    "BP review": (
        ["BP 146/92", "BP 138/88"],
        [("Amlokind 5", "0-0-1", "after food", 30)],
        "Namak kam khayein.",
    ),
    "Sugar check": (
        ["Fasting sugar 152", "Fasting sugar 171"],
        [("Glycomet 500", "1-0-1", "after food", 30)],
        "Meetha band, roz 30 min chalein.",
    ),
    "Sugar follow-up": (
        ["Fasting sugar 138"],
        [("Glycomet 500", "1-0-1", "after food", 30)],
        "Roz 30 min chalein.",
    ),
    "Acidity": (
        ["Epigastric tenderness"],
        [("Pan 40", "1-0-0", "before food", 14)],
        "Teekha aur tala hua kam khayein.",
    ),
    "Body pain": (["No fever"], [("Dolo 650", "1-0-1", "after food", 3)], None),
    "Fever follow-up": (
        ["Temp 99.4 F", "Throat congested"],
        [("Azithral 500", "1-0-0", "before food", 3), ("Dolo 650", "SOS", "after food", 3)],
        "3 din mein theek na ho toh dobara aayein.",
    ),
    "Skin rash": (["Urticarial rash on arms"], [("Cetzine 10", "0-0-1", "after food", 7)], None),
    "Diet advice": (["Weight 82 kg"], [], "Chawal kam, sabzi aur dal zyada. Roz 30 min chalein."),
    "Back pain": (
        ["Lower back tenderness"],
        [("Dolo 650", "1-0-1", "after food", 5)],
        "Bhaari saaman na uthayein.",
    ),
    "Headache": (["BP 124/80"], [("Crocin 500", "SOS", "after food", 3)], "Neend poori lein."),
    "Dressing change": (
        ["Wound healing well"],
        [("Amoxyclav 625", "1-0-1", "after food", 5)],
        "Ghav sookha rakhein.",
    ),
    "BP check": (["BP 150/96"], [("Amlokind 5", "0-0-1", "after food", 30)], "Namak kam khayein."),
}


def _past_rx(reason: str, rng) -> dict:
    findings, items, advice = PAST_RX.get(reason, (["Examined"], [], None))
    return {
        "complaints": reason,
        "findings": rng.choice(findings),
        "advice": advice,
        "items": [{"brand": b, "dose": d, "timing": tm, "days": n} for b, d, tm, n in items],
    }
