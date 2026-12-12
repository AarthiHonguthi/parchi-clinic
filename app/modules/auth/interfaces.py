"""Public surface of the auth module. Other modules import only from here.

Use `require("doctor")` (or several roles) as a route dependency. It is enforced on the server:
hiding a button in the UI is never the access check.
"""

from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request

from app import tenant
from app.db import session
from app.modules.auth import service

__all__ = [
    "ANY_STAFF",
    "SPECIALIZATIONS",
    "doctor",
    "doctors",
    "hospital",
    "hospital_by_code",
    "require",
    "set_demo_passwords",
    "sign",
    "signed_in",
    "verify",
]

ANY_STAFF = service.ROLES
SPECIALIZATIONS = service.SPECIALIZATIONS


def doctors(conn) -> list[dict]:
    """Every doctor in the clinic: id, name, login, specialization."""
    return service.doctors(conn)


def doctor(conn, staff_id: int) -> dict | None:
    s = service.staff_by_id(conn, staff_id)
    return s if s and s["role"] == "doctor" else None


def set_demo_passwords(conn) -> None:
    service.set_demo_passwords(conn)


def signed_in(request: Request) -> dict | None:
    """The signed-in staff member, or None. For pages that redirect to sign-in instead of a 401."""
    data = service.read_token(request.cookies.get(service.COOKIE))
    if not data:
        return None
    with session() as conn:
        staff = service.staff_by_id(conn, data["id"])
    return staff if staff and staff["role"] == data["role"] else None


def hospital(conn, clinic_id: int) -> dict | None:
    """{id, code, name, address, phone, join_code} of a hospital, or None."""
    return service.hospital(conn, clinic_id)


def hospital_by_code(conn, code: str) -> dict | None:
    """The hospital with this Hospital ID (HSP-1001, or just 1001), or None."""
    return service.hospital_by_code(conn, code)


def require(*roles: str) -> Callable[[Request], Awaitable[dict]]:
    allowed = roles or ANY_STAFF

    # async on purpose: it runs in the request's own task, so the hospital set here is the one
    # every later dependency and the (threadpool) route itself see.
    async def check(request: Request) -> dict:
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
        tenant.set_current(staff["clinic_id"])
        return staff

    return check


def sign(text: str) -> str:
    """Signature for a private link (same secret as staff sessions)."""
    return service._sign(text.encode())[:32]


def verify(text: str, signature: str) -> bool:
    import hmac

    return hmac.compare_digest(sign(text), signature)
