"""Give an approved prescription: oldest expiry first, append-only ledger, idempotent."""

import json
import re
import sqlite3

from app.db import transaction
from app.modules.messaging import interfaces as messaging
from app.modules.shelf import interfaces as shelf
from app.modules.visits import interfaces as visits
from app.tenant import cid

# The only phrases the pharmacist screen accepts. Anything else: "samjha nahi, dobara boliye".
READY_PHRASES = re.compile(
    r"^\s*(ready|ready hai|ho gaya|ho gya|pack ho gaya|pack ho gya|de diya|done|ok ready)"
    r"\s*[.!]?\s*$",
    re.I,
)


class StockError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def command(text: str) -> dict:
    if READY_PHRASES.match(text or ""):
        return {"action": "ready"}
    return {"action": None, "message": "Didn't catch that. Say it again."}


def _existing_bill(conn: sqlite3.Connection, request_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM bill WHERE request_id = ?", (request_id,)).fetchone()
    return _bill(row) if row else None


def _bill(row: sqlite3.Row) -> dict:
    return dict(row) | {"lines": json.loads(row["lines_json"])}


def give(conn: sqlite3.Connection, visit_id: int, request_id: str) -> dict:
    if not request_id or len(request_id) > 80:
        raise StockError("request_id required")
    with transaction(conn):
        repeat = _existing_bill(conn, request_id)
        if repeat:
            return {"bill": repeat, "repeat": True, "low_stock": _low(conn)}
        v = visits.visit(conn, visit_id)
        if v["state"] == "given":
            row = conn.execute(
                "SELECT * FROM bill WHERE visit_id = ? ORDER BY id LIMIT 1", (visit_id,)
            ).fetchone()
            return {"bill": _bill(row) if row else None, "repeat": True, "low_stock": _low(conn)}
        if v["state"] != "approved":
            raise StockError("Only an approved prescription can be given", 409)

        lines, given, total = [], {}, 0
        for it in v["items"]:
            want = it["qty"] or 0
            got = 0
            picks = []
            # Batches come oldest expiry first; expired ones are skipped, never handed over.
            for b in shelf.batches(conn, it["medicine_id"]):
                if got >= want:
                    break
                if b["expired"] or b["qty"] <= 0:
                    continue
                take = min(b["qty"], want - got)
                conn.execute(
                    """INSERT INTO stock_movement (clinic_id, batch_id, delta, reason, visit_id)
                       VALUES (?, ?, ?, 'given', ?)""",
                    (cid(), b["id"], -take, visit_id),
                )
                picks.append({"batch_no": b["batch_no"], "expiry": b["expiry"], "qty": take})
                got += take
            price = it["price_paise"] or 0  # a row with no shelf match has no price
            amount = got * price
            total += amount
            given[it["id"]] = got
            lines.append(
                {
                    "packet_no": it["packet_no"],
                    "brand": it["brand"],
                    "qty": got,
                    "pending": want - got,
                    "price_paise": price,
                    "amount_paise": amount,
                    "batches": picks,
                }
            )
        bill_id = conn.execute(
            "INSERT INTO bill (clinic_id, visit_id, total_paise, lines_json, request_id)"
            " VALUES (?,?,?,?,?)",
            (cid(), visit_id, total, json.dumps(lines), request_id),
        ).lastrowid
        visits.mark_given(conn, visit_id, given)
        messaging.prescription_given(conn, visits.visit(conn, visit_id))
        bill = _bill(conn.execute("SELECT * FROM bill WHERE id = ?", (bill_id,)).fetchone())
    return {"bill": bill, "repeat": False, "low_stock": _low(conn)}


def _low(conn: sqlite3.Connection) -> list[dict]:
    return [
        {"brand": m["brand"], "stock": m["stock"], "reorder_level": m["reorder_level"]}
        for m in shelf.medicines(conn)
        if m["low"]
    ]


def summary(conn: sqlite3.Connection) -> dict:
    meds = shelf.medicines(conn)
    rows = conn.execute(
        "SELECT * FROM bill WHERE clinic_id = ? AND date(created_at) = date('now')"
        " ORDER BY id DESC",
        (cid(),),
    ).fetchall()
    packed = []
    for r in rows:
        v = visits.visit(conn, r["visit_id"])
        b = _bill(r)
        packed.append(
            {
                "visit_id": r["visit_id"],
                "patient": v["patient"]["name"] or v["patient"]["phone"],
                "total_paise": r["total_paise"],
                "items": len(b["lines"]),
                "pending": sum(ln["pending"] for ln in b["lines"]),
                "at": r["created_at"],
            }
        )
    return {
        "to_pack": len(visits.approved_waiting(conn)),
        "packed_today": packed,
        "revenue_today_paise": sum(p["total_paise"] for p in packed),
        "low_stock": [m for m in meds if m["low"]],
        "expired_units": sum(m["expired_stock"] for m in meds),
    }


def packing_list(conn: sqlite3.Connection) -> list[dict]:
    out = []
    for v in visits.approved_waiting(conn):
        for it in v["items"]:
            usable = [
                b
                for b in shelf.batches(conn, it["medicine_id"])
                if not b["expired"] and b["qty"] > 0
            ]
            it["from_batch"] = usable[0]["batch_no"] if usable else None
            it["in_stock"] = sum(b["qty"] for b in usable)
        out.append(v)
    return out
