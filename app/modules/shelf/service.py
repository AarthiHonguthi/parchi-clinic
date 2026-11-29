import json
import sqlite3

from app import config
from app.modules.shelf.matcher import Candidate, candidate


def _today() -> str:
    return config.today().isoformat()


def stock_by_medicine(conn: sqlite3.Connection) -> dict[int, dict]:
    """Usable stock excludes expired batches in the query itself."""
    rows = conn.execute(
        """
        SELECT b.medicine_id,
               COALESCE(SUM(CASE WHEN b.expiry >= :t THEN m.delta END), 0) AS usable,
               COALESCE(SUM(CASE WHEN b.expiry <  :t THEN m.delta END), 0) AS expired
        FROM batch b LEFT JOIN stock_movement m ON m.batch_id = b.id
        WHERE b.clinic_id = :c
        GROUP BY b.medicine_id
        """,
        {"t": _today(), "c": config.CLINIC_ID},
    ).fetchall()
    return {r["medicine_id"]: {"usable": r["usable"], "expired": r["expired"]} for r in rows}


def medicines(conn: sqlite3.Connection) -> list[dict]:
    stock = stock_by_medicine(conn)
    out = []
    for r in conn.execute(
        "SELECT * FROM medicine WHERE clinic_id = ? ORDER BY brand", (config.CLINIC_ID,)
    ):
        s = stock.get(r["id"], {"usable": 0, "expired": 0})
        out.append(
            {
                "id": r["id"],
                "brand": r["brand"],
                "salt": r["salt"],
                "strength": r["strength"],
                "form": r["form"],
                "colour": r["colour"],
                "shape": r["shape"],
                "hex": r["hex"],
                "price_paise": r["price_paise"],
                "reorder_level": r["reorder_level"],
                "aliases": json.loads(r["aliases"]),
                "stock": s["usable"],
                "expired_stock": s["expired"],
                "low": s["usable"] < r["reorder_level"],
            }
        )
    return out


def batches(conn: sqlite3.Connection, medicine_id: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT b.id, b.batch_no, b.expiry, COALESCE(SUM(m.delta), 0) AS qty
        FROM batch b LEFT JOIN stock_movement m ON m.batch_id = b.id
        WHERE b.medicine_id = ? GROUP BY b.id ORDER BY b.expiry
        """,
        (medicine_id,),
    ).fetchall()
    t = _today()
    return [dict(r) | {"expired": r["expiry"] < t} for r in rows]


def ledger(conn: sqlite3.Connection, limit: int = 30) -> list[dict]:
    rows = conn.execute(
        """SELECT s.id, s.delta, s.reason, s.visit_id, s.created_at, b.batch_no, b.expiry, m.brand
           FROM stock_movement s JOIN batch b ON b.id = s.batch_id
           JOIN medicine m ON m.id = b.medicine_id
           WHERE s.clinic_id = ? ORDER BY s.id DESC LIMIT ?""",
        (config.CLINIC_ID, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def candidates(conn: sqlite3.Connection) -> list[Candidate]:
    return [
        candidate(r["id"], r["brand"], r["salt"], json.loads(r["aliases"]))
        for r in conn.execute("SELECT * FROM medicine WHERE clinic_id = ?", (config.CLINIC_ID,))
    ]
