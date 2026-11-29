"""Public surface of the auth module. Other modules import only from here.

Use `require("doctor")` (or several roles) as a route dependency. It is enforced on the server:
hiding a button in the UI is never the access check.
"""

from collections.abc import Callable

from fastapi import HTTPException, Request

from app.db import session
from app.modules.auth import service

__all__ = ["ANY_STAFF", "require", "sign", "signed_in", "verify"]

ANY_STAFF = service.ROLES


def signed_in(request: Request) -> dict | None:
    """The signed-in staff member, or None. For pages that redirect to sign-in instead of a 401."""
    data = service.read_token(request.cookies.get(service.COOKIE))
    if not data:
        return None
    with session() as conn:
        staff = service.staff_by_id(conn, data["id"])
    return staff if staff and staff["role"] == data["role"] else None


def require(*roles: str) -> Callable[[Request], dict]:
    allowed = roles or ANY_STAFF

    def check(request: Request) -> dict:
        data = service.read_token(request.cookies.get(service.COOKIE))
        if not data:
            raise HTTPException(status_code=401, detail="Please sign in")
        with session() as conn:
            staff = service.staff_by_id(conn, data["id"])
        if not staff or staff["role"] != data["role"]:
            raise HTTPException(status_code=401, detail="Please sign in again")
        if staff["role"] not in allowed:
            raise HTTPException(status_code=403, detail=f"Not allowed for a {staff['role']}")
        request.state.staff = staff
        return staff

    return check


def sign(text: str) -> str:
    """Signature for a private link (same secret as staff sessions)."""
    return service._sign(text.encode())[:32]


def verify(text: str, signature: str) -> bool:
    import hmac

    return hmac.compare_digest(sign(text), signature)
