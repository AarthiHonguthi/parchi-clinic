from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from app.db import session, transaction
from app.modules.auth import service
from app.modules.auth.interfaces import require

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Login(BaseModel):
    role: str
    staff_id: str
    password: str


@router.get("/staff")
def staff():
    """Roles and staff IDs for the sign-in screen (demo clinic)."""
    with session() as conn:
        return [
            {"role": s["role"], "name": s["name"], "staff_id": s["login"]}
            for s in service.staff_list(conn)
        ]


@router.post("/login")
def login(body: Login, response: Response):
    with session() as conn:
        try:
            with transaction(conn):
                staff = service.login(conn, body.role, body.staff_id, body.password)
        except service.AuthError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    response.set_cookie(
        service.COOKIE,
        service.make_token(staff),
        max_age=service.TTL_SECONDS,
        httponly=True,
        samesite="lax",
    )
    return {"name": staff["name"], "role": staff["role"], "staff_id": staff["login"]}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(service.COOKIE)
    return {"ok": True}


@router.get("/me")
def me(staff: Annotated[dict, Depends(require())]):
    return {"name": staff["name"], "role": staff["role"], "staff_id": staff["login"]}
