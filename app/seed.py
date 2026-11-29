"""Demo clinic data, loaded once into an empty database. All names and numbers are fictional.

Seeding writes several modules' tables directly, so it lives outside app/modules on purpose.
"""

import json
import sqlite3
from datetime import timedelta
from pathlib import Path

from app import config
from app.db import transaction

SEED = Path(__file__).resolve().parent.parent / "seed"
C = config.CLINIC_ID


def _load(name: str) -> dict:
    return json.loads((SEED / name).read_text(encoding="utf-8"))


def demo_script() -> list[list[str]]:
    return _load("patients.json")["demo_script"]


def _visit(conn, patient_id: int, ids: dict, v: dict, state: str, when: str | None) -> None:
    vid = conn.execute(
        """INSERT INTO visit (clinic_id, patient_id, state, complaints, findings, advice,
           approved_at, given_at, created_at)
           VALUES (?,?,?,?,?,?,?,?,COALESCE(?, datetime('now')))""",
        (
            C,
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
                C,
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


def seed_if_empty(conn: sqlite3.Connection) -> bool:
    if conn.execute("SELECT 1 FROM clinic LIMIT 1").fetchone():
        return False
    shelf, people = _load("shelf.json"), _load("patients.json")
    with transaction(conn):
        k = shelf["clinic"]
        conn.execute(
            "INSERT INTO clinic (id, name, doctor_name, address) VALUES (?, ?, ?, ?)",
            (C, k["name"], k["doctor_name"], k["address"]),
        )
        for s in shelf["staff"]:
            conn.execute(
                "INSERT INTO staff (clinic_id, name, role, login) VALUES (?, ?, ?, ?)",
                (C, s["name"], s["role"], s.get("login")),
            )
        ids: dict[str, int] = {}
        for m in shelf["medicines"]:
            mid = conn.execute(
                """INSERT INTO medicine (clinic_id, brand, salt, strength, form, colour, shape,
                   hex, price_paise, reorder_level, aliases) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    C,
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
                    (C, mid, b["batch_no"], b["expiry"]),
                ).lastrowid
                conn.execute(
                    "INSERT INTO stock_movement (clinic_id, batch_id, delta, reason)"
                    " VALUES (?,?,?,'opening')",
                    (C, bid, b["qty"]),
                )
        by_phone: dict[str, int] = {}
        for p in people["patients"]:
            pid = conn.execute(
                """INSERT INTO patient (clinic_id, phone, name, age, sex, consent_at, created_at)
                   VALUES (?,?,?,?,?,datetime('now','-60 days'),datetime('now','-60 days'))""",
                (C, p["phone"], p["name"], p["age"], p["sex"]),
            ).lastrowid
            by_phone[p["phone"]] = pid
            v = p["past_visit"]
            when = (config.now() - timedelta(days=v["days_ago"])).strftime("%Y-%m-%d %H:%M:%S")
            _visit(conn, pid, ids, v, "given", when)
        today = people.get("today", {})
        for phone in today.get("queued", []):
            _visit(conn, by_phone[phone], ids, {}, "queued", None)
        for v in today.get("approved", []):
            _visit(conn, by_phone[v["phone"]], ids, v, "approved", None)
    return True
