import json
import re
import secrets
import sqlite3
from datetime import datetime, timedelta

from app import config
from app.db import transaction
from app.modules.auth import interfaces as auth
from app.modules.messaging import interfaces as messaging
from app.modules.visits import interfaces as visits
from app.tenant import cid

LINK_DAYS = 7
ASK = "Kya ye record doosre doctor ke saath share karein?"
SHARED = (
    "Aapka referral record {place} ke doctor ke liye taiyaar hai. "
    "Ye link {days} din tak chalega: {url}"
)

# "isko district hospital refer kar do, sugar control nahi ho raha"
_HINGLISH = re.compile(
    r"^(?:(?:isko|inko|ise|inhe|unko|patient\s+ko)\s+)?(?P<place>.+?)\s+"
    r"(?:(?:mein|me|ko)\s+)?refer\s+(?:kar\s*(?:do|dijiye|dena|denge|diya)|karo|karna|kijiye)"
    r"\b[\s,.:;-]*(?P<reason>.*)$",
    re.IGNORECASE,
)
# "refer to district hospital, chest pain" or "refer to AIIMS for MRI"
_ENGLISH = re.compile(
    r"\brefer\s+(?:him\s+|her\s+|them\s+)?to\s+(?P<place>[^,.;]+?)"
    r"(?:\s*[,.;:-]\s*|\s+for\s+|\s+because\s+)(?P<reason>.+)$",
    re.IGNORECASE,
)
_LEAD = re.compile(r"^(?:kyunki|kyonki|because|for|reason)\b[\s:,-]*", re.IGNORECASE)


def public_link(token: str) -> str:
    """Full link for WhatsApp when PUBLIC_URL is a real address; otherwise the in-app path."""
    return config.public_url(f"/r/{token}") or f"/r/{token}"


class ReferralError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def parse(text: str) -> tuple[str, str] | None:
    """Plain rule, no model: where to and why, exactly as the doctor said them."""
    t = " ".join(text.split())
    m = _HINGLISH.search(t) or _ENGLISH.search(t)
    if not m:
        return None
    place = m["place"].strip(" ,.-")
    reason = _LEAD.sub("", m["reason"].strip(" ,.-")).strip()
    return (place, reason) if place else None


def _row(conn: sqlite3.Connection, referral_id: int) -> dict:
    row = conn.execute(
        "SELECT * FROM referral WHERE id = ? AND clinic_id = ?", (referral_id, cid())
    ).fetchone()
    if not row:
        raise ReferralError("referral not found", 404)
    return _out(dict(row))


def _out(r: dict) -> dict:
    r["summary"] = json.loads(r.pop("summary_json") or "null")
    r["url"] = f"/r/{r['token']}" if r["token"] else None
    return r


def build_summary(conn: sqlite3.Connection, patient_id: int, place: str, reason: str) -> dict:
    """Approved visits only. Patient-mentioned medicines stay in their own list, never as given."""
    p = visits.patient(conn, patient_id)
    clinic = conn.execute("SELECT name, doctor_name, address FROM clinic WHERE id = ?", (cid(),))
    clinic = dict(clinic.fetchone())
    history = visits.history(conn, patient_id, limit=5)
    mentioned: list[str] = []
    out_visits = []
    for v in history:
        for name in v["patient_mentioned"]:
            if name not in mentioned:
                mentioned.append(name)
        out_visits.append(
            {
                "date": (v["approved_at"] or v["created_at"])[:10],
                "complaints": v["complaints"],
                "findings": v["findings"],
                "diagnosis": v["diagnosis"],
                "medicines": [
                    {
                        "brand": i["brand"],
                        "dose": i["dose"],
                        "timing": i["timing"],
                        "days": i["days"],
                        "qty": i["qty"],
                        "qty_given": i["qty_given"],
                        "given_on": v["given_at"][:10] if v["given_at"] else None,
                    }
                    for i in v["items"]
                    if i["brand"]
                ],
            }
        )
    replies = [
        {"date": m["created_at"][:10], "text": m["text"]}
        for m in messaging.replies(conn, patient_id)[-10:]
    ]
    return {
        "clinic": clinic,
        "patient": {k: p[k] for k in ("name", "age", "sex", "phone")},
        "to_place": place,
        "reason": reason,
        "visits": out_visits,
        "patient_mentioned": mentioned,
        "replies": replies,
        "generated_at": config.now().strftime("%Y-%m-%d %H:%M"),
    }


def create(
    conn: sqlite3.Connection,
    visit_id: int,
    text: str | None,
    to_place: str | None,
    reason: str | None,
    to_hospital: str | None = None,
) -> dict:
    """A referral. With to_hospital (a Hospital ID on Parchi) the place is that hospital's own
    name, and once the patient agrees the referral shows in that hospital's incoming list."""
    to_clinic = None
    if to_hospital and to_hospital.strip():
        h = auth.hospital_by_code(conn, to_hospital)
        if not h:
            raise ReferralError("No hospital with that Hospital ID", 404)
        if h["id"] == cid():
            raise ReferralError("That is your own hospital", 422)
        to_clinic, to_place = h["id"], f"{h['name']} ({h['code']})"
    if text and not (to_place and reason):
        heard = parse(text)
        if not heard:
            raise ReferralError(
                'Not understood. Try: "isko district hospital refer kar do, <reason>"',
                422,
            )
        to_place = to_place or heard[0]
        reason = reason or heard[1]
    to_place, reason = (to_place or "").strip(), (reason or "").strip()
    if not to_place:
        raise ReferralError("Where to refer? Say the hospital name.", 422)
    if not reason:
        raise ReferralError("Say the reason for the referral.", 422)
    v = visits.visit(conn, visit_id)
    open_row = conn.execute(
        "SELECT id FROM referral WHERE visit_id = ? AND status = 'needs_consent'", (visit_id,)
    ).fetchone()
    with transaction(conn):
        if open_row:
            rid = open_row["id"]
            conn.execute(
                "UPDATE referral SET to_place = ?, reason = ?, to_clinic_id = ? WHERE id = ?",
                (to_place, reason, to_clinic, rid),
            )
        else:
            rid = conn.execute(
                """INSERT INTO referral (clinic_id, patient_id, visit_id, to_place, reason,
                   to_clinic_id) VALUES (?, ?, ?, ?, ?, ?)""",
                (cid(), v["patient_id"], visit_id, to_place, reason, to_clinic),
            ).lastrowid
        visits.audit(
            conn, "doctor", "refer", f"referral:{rid}", after={"to": to_place, "reason": reason}
        )
    return _row(conn, rid)


def consent(conn: sqlite3.Connection, referral_id: int, yes: bool) -> dict:
    r = _row(conn, referral_id)
    if r["status"] != "needs_consent":
        return r
    with transaction(conn):
        if not yes:
            conn.execute("UPDATE referral SET status = 'declined' WHERE id = ?", (referral_id,))
            visits.audit(conn, "compounder", "referral_declined", f"referral:{referral_id}")
        else:
            summary = build_summary(conn, r["patient_id"], r["to_place"], r["reason"])
            token = secrets.token_urlsafe(16)
            now = config.now()
            expires = (now + timedelta(days=LINK_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute(
                """UPDATE referral SET status = 'shared', token = ?, summary_json = ?,
                   consent_at = datetime('now'), shared_at = datetime('now'), expires_at = ?
                   WHERE id = ?""",
                (token, json.dumps(summary, ensure_ascii=False), expires, referral_id),
            )
            visits.audit(conn, "compounder", "referral_shared", f"referral:{referral_id}")
            messaging.notify(
                conn,
                r["patient_id"],
                r["visit_id"],
                "referral",
                SHARED.format(place=r["to_place"], days=LINK_DAYS, url=public_link(token)),
                {"url": f"/r/{token}", "place": r["to_place"], "expires_at": expires},
                f"referral-{referral_id}",
            )
    return _row(conn, referral_id)


def preview(conn: sqlite3.Connection, referral_id: int) -> dict:
    r = _row(conn, referral_id)
    if r["summary"] is None:
        r["summary"] = build_summary(conn, r["patient_id"], r["to_place"], r["reason"])
    return r


def all_referrals(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """SELECT r.*, p.name, p.phone FROM referral r JOIN patient p ON p.id = r.patient_id
           WHERE r.clinic_id = ? ORDER BY r.status != 'needs_consent', r.id DESC""",
        (cid(),),
    ).fetchall()
    return [_out(dict(r)) for r in rows]


def for_visit(conn: sqlite3.Connection, visit_id: int) -> list[dict]:
    rows = conn.execute("SELECT * FROM referral WHERE visit_id = ? ORDER BY id", (visit_id,))
    return [_out(dict(r)) for r in rows.fetchall()]


def public(conn: sqlite3.Connection, token: str, now: datetime | None = None) -> dict:
    """The read-only link. Unknown token: 404. Past its expiry: 410."""
    row = conn.execute(
        "SELECT * FROM referral WHERE token = ? AND status = 'shared'", (token,)
    ).fetchone()
    if not row:
        raise ReferralError("Link not found", 404)
    r = _out(dict(row))
    if r["expires_at"] <= (now or config.now()).strftime("%Y-%m-%d %H:%M:%S"):
        raise ReferralError("This link has expired", 410)
    return r


def incoming(conn: sqlite3.Connection) -> list[dict]:
    """Referrals other hospitals sent here, once the patient agreed to share (status shared)."""
    rows = conn.execute(
        """SELECT r.id, r.reason, r.token, r.shared_at, r.expires_at, r.summary_json,
                  p.name, p.phone, p.age, p.sex, c.name AS from_name, c.code AS from_code
           FROM referral r JOIN patient p ON p.id = r.patient_id JOIN clinic c ON c.id = r.clinic_id
           WHERE r.to_clinic_id = ? AND r.status = 'shared' ORDER BY r.shared_at DESC""",
        (cid(),),
    ).fetchall()
    return [_out(dict(r)) for r in rows]
