from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app import seed
from app.db import session, transaction
from app.modules.auth import service
from app.modules.auth.interfaces import require

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Login(BaseModel):
    role: str
    staff_id: str = Field(description="Staff ID (DR-001) or the 10-digit phone")
    password: str


class Hospital(BaseModel):
    mode: str = Field(description="new or join")
    name: str | None = None
    address: str | None = None
    code: str | None = Field(default=None, description="Hospital ID to join, e.g. HSP-1001")
    join_code: str | None = None


class Signup(BaseModel):
    name: str
    role: str
    phone: str
    password: str
    specialization: str | None = None
    fee_rupees: int | None = None
    hospital: Hospital


def _me(staff: dict, conn=None) -> dict:
    out = {
        "name": staff["name"],
        "role": staff["role"],
        "staff_id": staff["login"],
        "specialization": staff.get("specialization"),
        "fee_rupees": staff["fee_paise"] // 100 if staff.get("fee_paise") is not None else None,
    }
    if conn is not None:
        h = service.hospital(conn, staff["clinic_id"])
        out["hospital"] = {"id": h["code"], "name": h["name"]} if h else None
    return out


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
                staff, h = service.signup(
                    conn,
                    body.name,
                    body.role,
                    body.phone,
                    body.password,
                    body.specialization,
                    body.fee_rupees,
                    body.hospital.model_dump(),
                )
                if h.get("created"):
                    seed.copy_demo_shelf(conn, h["id"])
        except service.AuthError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
        me = _me(staff, conn)
    _set_session(response, staff)
    # The join code is shown once here to the person who created the hospital.
    me["hospital"] |= {"created": bool(h.get("created")), "join_code": h["join_code"]}
    return me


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
        me = _me(staff, conn)
    _set_session(response, staff)
    return me


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(service.COOKIE)
    return {"ok": True}


@router.get("/me")
def me(staff: Annotated[dict, Depends(require())]):
    with session() as conn:
        return _me(staff, conn)


@router.get("/hospital")
def my_hospital(staff: Annotated[dict, Depends(require())]):
    """The signed-in person's hospital, with the join code to give new staff."""
    with session() as conn:
        h = service.hospital(conn, staff["clinic_id"])
    return {
        "id": h["code"],
        "name": h["name"],
        "address": h["address"],
        "join_code": h["join_code"],
    }


@router.get("/hospitals/lookup")
def lookup_hospital(code: str, _: Annotated[dict, Depends(require())]):
    """Name of a hospital by its Hospital ID, for referrals. No join code."""
    with session() as conn:
        h = service.hospital_by_code(conn, code)
    if not h:
        raise HTTPException(404, "No hospital with that Hospital ID")
    return {"id": h["code"], "name": h["name"], "address": h["address"]}
