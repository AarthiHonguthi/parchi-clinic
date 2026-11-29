import json
import sqlite3

from app import config
from app.db import transaction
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


class ShelfError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


FORMS = ("tablet", "capsule", "syrup", "sachet", "injection", "drops", "cream")
NEW_REORDER_LEVEL = 5  # below this it shows on the pharmacist's low-stock list: "to order"


def add_medicine(conn: sqlite3.Connection, brand: str, form: str, actor: str) -> dict:
    """A medicine the doctor prescribed that the clinic does not stock yet. It starts with no
    stock, so it shows as "to order"; the pharmacist adds a batch when it arrives."""
    brand = " ".join(brand.split())
    if not 2 <= len(brand) <= 60:
        raise ShelfError("Write the medicine name (2 to 60 letters)", 422)
    if form not in FORMS:
        raise ShelfError(f"Form must be one of: {', '.join(FORMS)}", 422)
    same = conn.execute(
        "SELECT id FROM medicine WHERE clinic_id = ? AND lower(brand) = lower(?)",
        (config.CLINIC_ID, brand),
    ).fetchone()
    if same:
        raise ShelfError(f"{brand} is already on the shelf", 409)
    with transaction(conn):
        mid = conn.execute(
            """INSERT INTO medicine (clinic_id, brand, salt, form, reorder_level, aliases)
               VALUES (?, ?, '', ?, ?, '[]')""",
            (config.CLINIC_ID, brand, form, NEW_REORDER_LEVEL),
        ).lastrowid
        conn.execute(
            """INSERT INTO audit (clinic_id, actor, action, entity, after)
               VALUES (?, ?, 'add_medicine', ?, ?)""",
            (
                config.CLINIC_ID,
                actor,
                f"medicine:{mid}",
                json.dumps({"brand": brand, "form": form}),
            ),
        )
    return next(m for m in medicines(conn) if m["id"] == mid)
