"""Staff sign-in and sessions.

Demo rule: the staff ID and role must match a real staff record, and any non-empty password is
accepted. Everything else is real: a signed, HttpOnly, expiring session cookie, server-side role
checks on every route, and an audit row for each sign-in. Real passwords (hashed, with lockout)
replace the demo rule before a real clinic uses this.
"""

import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
import time

from app import config

C = config.CLINIC_ID
COOKIE = "parchi_session"
TTL_SECONDS = 12 * 60 * 60
ROLES = ("compounder", "doctor", "pharmacist")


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


def staff_list(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, name, role, login FROM staff WHERE clinic_id = ? ORDER BY id", (C,)
    ).fetchall()
    return [dict(r) for r in rows]


def staff_by_id(conn: sqlite3.Connection, staff_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, name, role, login FROM staff WHERE id = ? AND clinic_id = ?", (staff_id, C)
    ).fetchone()
    return dict(row) if row else None


def login(conn: sqlite3.Connection, role: str, login_id: str, password: str) -> dict:
    if role not in ROLES:
        raise AuthError("Choose your role", 400)
    login_id = (login_id or "").strip().upper()
    if not login_id or not password:
        raise AuthError("Enter your staff ID and password", 400)
    row = conn.execute(
        "SELECT id, name, role, login FROM staff WHERE clinic_id = ? AND upper(login) = ?",
        (C, login_id),
    ).fetchone()
    if not row:
        raise AuthError("No staff member with that ID", 401)
    if row["role"] != role:
        raise AuthError(f"{login_id} is not a {role}. Pick the right role.", 403)
    staff = dict(row)
    conn.execute(
        "INSERT INTO audit (clinic_id, actor, action, entity) VALUES (?, ?, 'login', ?)",
        (C, staff["name"], f"staff:{staff['id']}"),
    )
    return staff
