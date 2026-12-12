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


def _take(conn: sqlite3.Connection, medicine_id: int | None, want: int, visit_id: int):
    """Take up to `want` units from the batches, oldest expiry first. Expired batches are
    skipped, never handed over. Returns (units taken, the batches they came from)."""
    got = 0
    picks = []
    for b in shelf.batches(conn, medicine_id):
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
    return got, picks


def extras(conn: sqlite3.Connection, visit_id: int) -> list[dict]:
    """What the pharmacist added on top of the prescription, with price and stock."""
    rows = conn.execute(
        "SELECT id, medicine_id, qty FROM pack_extra WHERE clinic_id = ? AND visit_id = ?"
        " ORDER BY id",
        (cid(), visit_id),
    ).fetchall()
    out = []
    for r in rows:
        m = shelf.medicine(conn, r["medicine_id"])
        usable = [
            b for b in shelf.batches(conn, r["medicine_id"]) if not b["expired"] and b["qty"] > 0
        ]
        out.append(
            {
                "id": r["id"],
                "medicine_id": r["medicine_id"],
                "brand": m["brand"],
                "form": m["form"],
                "qty": r["qty"],
                "price_paise": m["price_paise"],
                "in_stock": sum(b["qty"] for b in usable),
                "from_batch": usable[0]["batch_no"] if usable else None,
            }
        )
    return out


def add_extra(conn: sqlite3.Connection, visit_id: int, medicine_id: int, qty: int) -> list[dict]:
    """Add a medicine to an approved order, or set its quantity if it is already there."""
    if not 1 <= qty <= 999:
        raise StockError("Quantity must be between 1 and 999")
    with transaction(conn):
        v = visits.visit(conn, visit_id)
        if v["state"] != "approved":
            raise StockError(
                "Extras can only be added while the order is waiting to be packed", 409
            )
        m = shelf.medicine(conn, medicine_id)
        if not m:
            raise StockError("That medicine is not on this shelf", 404)
        conn.execute(
            """INSERT INTO pack_extra (clinic_id, visit_id, medicine_id, qty) VALUES (?,?,?,?)
               ON CONFLICT (visit_id, medicine_id) DO UPDATE SET qty = excluded.qty""",
            (cid(), visit_id, medicine_id, qty),
        )
        visits.audit(
            conn,
            "pharmacist",
            "add_extra",
            f"visit:{visit_id}",
            after={"medicine": m["brand"], "qty": qty},
        )
    return extras(conn, visit_id)


def remove_extra(conn: sqlite3.Connection, extra_id: int) -> None:
    row = conn.execute(
        "SELECT visit_id, medicine_id FROM pack_extra WHERE id = ? AND clinic_id = ?",
        (extra_id, cid()),
    ).fetchone()
    if not row:
        raise StockError("No such extra", 404)
    with transaction(conn):
        v = visits.visit(conn, row["visit_id"])
        if v["state"] != "approved":
            raise StockError("This order is already packed", 409)
        conn.execute("DELETE FROM pack_extra WHERE id = ?", (extra_id,))
        visits.audit(conn, "pharmacist", "remove_extra", f"visit:{row['visit_id']}")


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
            got, picks = _take(conn, it["medicine_id"], want, visit_id)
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
        for ex in extras(conn, visit_id):
            got, picks = _take(conn, ex["medicine_id"], ex["qty"], visit_id)
            amount = got * ex["price_paise"]
            total += amount
            lines.append(
                {
                    "packet_no": None,
                    "brand": ex["brand"],
                    "qty": got,
                    "pending": ex["qty"] - got,
                    "price_paise": ex["price_paise"],
                    "amount_paise": amount,
                    "batches": picks,
                    "extra": True,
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
        v["extras"] = extras(conn, v["id"])
        out.append(v)
    return out
