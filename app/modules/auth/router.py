from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.db import session, transaction
from app.modules.auth import service
from app.modules.auth.interfaces import require

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Login(BaseModel):
    role: str
    staff_id: str = Field(description="Staff ID (DR-001) or the 10-digit phone")
    password: str


class Signup(BaseModel):
    name: str
    role: str
    phone: str
    password: str
    specialization: str | None = None


def _me(staff: dict) -> dict:
    return {
        "name": staff["name"],
        "role": staff["role"],
        "staff_id": staff["login"],
        "specialization": staff.get("specialization"),
    }


def _set_session(response: Response, staff: dict) -> None:
    response.set_cookie(
        service.COOKIE,
        service.make_token(staff),
        max_age=service.TTL_SECONDS,
        httponly=True,
        samesite="lax",
    )


@router.get("/staff")
def staff():
    """The demo accounts for the sign-in screen, and the demo password."""
    with session() as conn:
        demo = [
            {"role": s["role"], "name": s["name"], "staff_id": s["login"]}
            for s in service.staff_list(conn)
            if (s["login"] or "").upper() in service.DEMO_LOGINS
        ]
    return {"demo": demo, "demo_password": service.demo_password()}


@router.get("/specializations")
def specializations():
    return list(service.SPECIALIZATIONS)


@router.post("/signup")
def signup(body: Signup, response: Response):
    with session() as conn:
        try:
            with transaction(conn):
                staff = service.signup(
                    conn, body.name, body.role, body.phone, body.password, body.specialization
                )
        except service.AuthError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    _set_session(response, staff)
    return _me(staff)


@router.post("/login")
def login(body: Login, response: Response):
    with session() as conn:
        error = None
        with transaction(conn):
            # A wrong password still commits, so the failed-try counter and lockout hold.
            try:
                staff = service.login(conn, body.role, body.staff_id, body.password)
            except service.AuthError as exc:
                error = exc
        if error:
            raise HTTPException(status_code=error.status, detail=str(error))
    _set_session(response, staff)
    return _me(staff)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(service.COOKIE)
    return {"ok": True}


@router.get("/me")
def me(staff: Annotated[dict, Depends(require())]):
    return _me(staff)
