"""Staff sign-in and sessions.

Anyone can sign up for a role in the clinic (plan 0012). Passwords are hashed with scrypt and a
per-user salt; five wrong tries lock the account for 15 minutes. Sign in with the staff ID or the
phone number. Sessions are a signed, HttpOnly, expiring cookie, roles are checked on the server on
every route, and each sign-up and sign-in writes an audit row.

The demo accounts (DR-001, CMP-001, PH-001) get DEMO_PASSWORD (default demo1234) at startup, only
while they have no password yet.
"""

import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from datetime import UTC, datetime, timedelta

from app import config
from app.tenant import cid

COOKIE = "parchi_session"
TTL_SECONDS = 12 * 60 * 60
ROLES = ("compounder", "doctor", "pharmacist")
ID_PREFIX = {"doctor": "DR", "compounder": "CMP", "pharmacist": "PH"}
SPECIALIZATIONS = (
    "General Physician",
    "Pediatrician",
    "Gynecologist",
    "Dermatologist",
    "ENT Specialist",
    "Orthopedic",
    "Cardiologist",
    "Pulmonologist",
    "Gastroenterologist",
    "Neurologist",
    "Psychiatrist",
    "Ophthalmologist",
    "Dentist",
    "Diabetologist",
)
COLUMNS = ("id", "clinic_id", "name", "role", "login", "phone", "specialization", "fee_paise")
DEMO_LOGINS = ("DR-001", "CMP-001", "PH-001")
MIN_PASSWORD = 6
MAX_TRIES = 5
LOCK_MINUTES = 15


class AuthError(Exception):
    def __init__(self, message: str, status: int = 401):
        super().__init__(message)
        self.status = status


def _secret() -> bytes:
    """SESSION_SECRET if set; else a random key kept in the data folder (survives restarts)."""
    env = config.env("SESSION_SECRET")
    if env:
        return env.encode()
    path = config.DATA_DIR / "session.key"
    if not path.exists():
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip().encode()


def _sign(payload: bytes) -> str:
    return hmac.new(_secret(), payload, hashlib.sha256).hexdigest()


def make_token(staff: dict) -> str:
    body = json.dumps(
        {"id": staff["id"], "role": staff["role"], "exp": int(time.time()) + TTL_SECONDS},
        separators=(",", ":"),
    ).encode()
    return base64.urlsafe_b64encode(body).decode() + "." + _sign(body)


def read_token(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    raw, sig = token.rsplit(".", 1)
    try:
        body = base64.urlsafe_b64decode(raw.encode())
    except ValueError:
        return None
    if not hmac.compare_digest(_sign(body), sig):
        return None
    data = json.loads(body)
    return data if data.get("exp", 0) > time.time() else None


def demo_password() -> str:
    return config.env("DEMO_PASSWORD") or "demo1234"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str | None) -> bool:
    if not stored or stored.count("$") != 2:
        return False
    _, salt, digest = stored.split("$")
    got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(got.hex(), digest)


def set_demo_passwords(conn: sqlite3.Connection) -> None:
    """Give the seeded demo accounts the demo password, once (never overwrites a real one)."""
    rows = conn.execute(
        "SELECT id FROM staff WHERE password_hash IS NULL AND upper(login) IN (?, ?, ?)",
        DEMO_LOGINS,
    ).fetchall()
    for r in rows:
        conn.execute(
            "UPDATE staff SET password_hash = ? WHERE id = ?",
            (hash_password(demo_password()), r["id"]),
        )


def staff_list(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, clinic_id, name, role, login, phone, specialization, fee_paise FROM staff "
        "WHERE clinic_id = ? ORDER BY id",
        (cid(),),
    ).fetchall()
    return [dict(r) for r in rows]


def staff_by_id(conn: sqlite3.Connection, staff_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, clinic_id, name, role, login, phone, specialization, fee_paise FROM staff "
        "WHERE id = ?",
        (staff_id,),
    ).fetchone()
    return dict(row) if row else None


def doctors(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, name, login, specialization, fee_paise FROM staff "
        "WHERE clinic_id = ? AND role = 'doctor' ORDER BY name",
        (cid(),),
    ).fetchall()
    return [dict(r) for r in rows]


def _clean_phone(phone: str | None) -> str:
    digits = "".join(c for c in (phone or "") if c.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits


def _next_login(conn: sqlite3.Connection, role: str) -> str:
    prefix = ID_PREFIX[role]
    rows = conn.execute(
        "SELECT login FROM staff WHERE upper(login) LIKE ?",
        (prefix + "-%",),
    ).fetchall()
    nums = [int(r["login"].split("-")[1]) for r in rows if r["login"].split("-")[1].isdigit()]
    return f"{prefix}-{max(nums, default=0) + 1:03d}"


def signup(
    conn: sqlite3.Connection,
    name: str,
    role: str,
    phone: str,
    password: str,
    specialization: str | None = None,
    fee_rupees: int | None = None,
    hospital: dict | None = None,
) -> tuple[dict, dict]:
    """(staff, hospital). hospital = {"mode": "new", "name", "address"} creates one and makes
    this person its first member; {"mode": "join", "code", "join_code"} joins one."""
    name = (name or "").strip()
    if role not in ROLES:
        raise AuthError("Choose your role", 400)
    if len(name) < 2:
        raise AuthError("Enter your full name", 400)
    phone = _clean_phone(phone)
    if len(phone) != 10 or phone[0] not in "6789":
        raise AuthError("Enter a 10-digit mobile number", 400)
    if len(password or "") < MIN_PASSWORD:
        raise AuthError(f"Password needs at least {MIN_PASSWORD} characters", 400)
    if role == "doctor":
        if specialization not in SPECIALIZATIONS:
            raise AuthError("Choose your specialization", 400)
        if fee_rupees is None or not 0 <= fee_rupees <= 100000:
            raise AuthError("Enter your consultation fee in rupees", 400)
    else:
        specialization, fee_rupees = None, None
    if conn.execute("SELECT 1 FROM staff WHERE phone = ?", (phone,)).fetchone():
        raise AuthError("An account with this phone number already exists. Sign in.", 409)
    h = _hospital_for_signup(conn, hospital or {}, name, phone)
    login_id = _next_login(conn, role)
    sid = conn.execute(
        "INSERT INTO staff (clinic_id, name, role, login, phone, specialization, fee_paise, "
        "password_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            h["id"],
            name,
            role,
            login_id,
            phone,
            specialization,
            None if fee_rupees is None else fee_rupees * 100,
            hash_password(password),
        ),
    ).lastrowid
    conn.execute(
        "INSERT INTO audit (clinic_id, actor, action, entity) VALUES (?, ?, 'signup', ?)",
        (h["id"], name, f"staff:{sid}"),
    )
    return staff_by_id(conn, sid), h


def _hospital_for_signup(conn: sqlite3.Connection, h: dict, name: str, phone: str) -> dict:
    if h.get("mode") == "new":
        hname = (h.get("name") or "").strip()
        if len(hname) < 3:
            raise AuthError("Enter the hospital name", 400)
        hid = conn.execute(
            "INSERT INTO clinic (name, doctor_name, address, phone, join_code, created_at) "
            "VALUES (?, ?, ?, ?, ?, datetime('now'))",
            (
                hname,
                name,
                (h.get("address") or "").strip(),
                phone,
                f"{secrets.randbelow(10**6):06d}",
            ),
        ).lastrowid
        conn.execute("UPDATE clinic SET code = ? WHERE id = ?", (f"HSP-{1000 + hid}", hid))
        out = hospital(conn, hid)
        out["created"] = True
        return out
    if h.get("mode") == "join":
        row = hospital_by_code(conn, h.get("code") or "")
        if not row:
            raise AuthError("No hospital with that Hospital ID", 404)
        if not hmac.compare_digest(str(row["join_code"] or ""), (h.get("join_code") or "").strip()):
            raise AuthError("Wrong join code. Ask your hospital for it.", 403)
        return row
    raise AuthError("Create a new hospital or join one with its Hospital ID", 400)


def hospital(conn: sqlite3.Connection, clinic_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, code, name, address, phone, join_code FROM clinic WHERE id = ?", (clinic_id,)
    ).fetchone()
    return dict(row) if row else None


def hospital_by_code(conn: sqlite3.Connection, code: str) -> dict | None:
    code = code.strip().upper()
    if code.isdigit():
        code = f"HSP-{code}"
    row = conn.execute("SELECT id FROM clinic WHERE upper(code) = ?", (code,)).fetchone()
    return hospital(conn, row["id"]) if row else None


def _now() -> datetime:
    return datetime.now(UTC)


def login(conn: sqlite3.Connection, role: str, login_id: str, password: str) -> dict:
    """Check the password. The caller commits even when this raises, so failed tries count."""
    if role not in ROLES:
        raise AuthError("Choose your role", 400)
    login_id = (login_id or "").strip().upper()
    if not login_id or not password:
        raise AuthError("Enter your staff ID and password", 400)
    phone = _clean_phone(login_id)
    row = conn.execute(
        "SELECT id, clinic_id, name, role, login, phone, specialization, fee_paise, "
        "password_hash, failed_logins, locked_until FROM staff "
        "WHERE upper(login) = ? OR (phone IS NOT NULL AND phone = ?)",
        (login_id, phone if len(phone) == 10 else None),
    ).fetchone()
    if not row:
        raise AuthError("No staff member with that ID or phone", 401)
    if row["role"] != role:
        raise AuthError(f"{row['login']} is not a {role}. Pick the right role.", 403)
    if row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > _now():
        raise AuthError(f"Too many wrong passwords. Try again in {LOCK_MINUTES} minutes.", 429)
    if not check_password(password, row["password_hash"]):
        tries = row["failed_logins"] + 1
        locked = (
            (_now() + timedelta(minutes=LOCK_MINUTES)).isoformat() if tries >= MAX_TRIES else None
        )
        conn.execute(
            "UPDATE staff SET failed_logins = ?, locked_until = ? WHERE id = ?",
            (0 if locked else tries, locked, row["id"]),
        )
        if locked:
            raise AuthError(f"Too many wrong passwords. Try again in {LOCK_MINUTES} minutes.", 429)
        raise AuthError("Wrong password", 401)
    conn.execute(
        "UPDATE staff SET failed_logins = 0, locked_until = NULL WHERE id = ?", (row["id"],)
    )
    staff = {k: row[k] for k in COLUMNS}
    conn.execute(
        "INSERT INTO audit (clinic_id, actor, action, entity) VALUES (?, ?, 'login', ?)",
        (staff["clinic_id"], staff["name"], f"staff:{staff['id']}"),
    )
    return staff
