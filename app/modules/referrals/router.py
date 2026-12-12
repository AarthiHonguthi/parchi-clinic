from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app import tenant
from app.db import session
from app.modules.auth.interfaces import require
from app.modules.referrals import page, service
from app.modules.referrals.service import ReferralError

router = APIRouter(tags=["referrals"])


def _run(fn, *args):
    with session() as conn:
        try:
            return fn(conn, *args)
        except ReferralError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


class NewReferral(BaseModel):
    visit_id: int
    text: str | None = Field(default=None, max_length=500)
    to_place: str | None = Field(default=None, max_length=120)
    reason: str | None = Field(default=None, max_length=300)
    to_hospital: str | None = Field(default=None, max_length=20, description="e.g. HSP-1002")


class Consent(BaseModel):
    yes: bool


@router.post("/api/referrals", dependencies=[Depends(require("doctor"))])
def create(body: NewReferral):
    return _run(
        service.create, body.visit_id, body.text, body.to_place, body.reason, body.to_hospital
    )


@router.get("/api/referrals", dependencies=[Depends(require("compounder", "doctor"))])
def all_referrals():
    return _run(service.all_referrals)


@router.get("/api/referrals/incoming", dependencies=[Depends(require("compounder", "doctor"))])
def incoming():
    """Patients other hospitals referred here (with the patient's consent)."""
    return _run(service.incoming)


@router.get("/api/referrals/{referral_id}", dependencies=[Depends(require("compounder", "doctor"))])
def preview(referral_id: int):
    return _run(service.preview, referral_id)


@router.post("/api/referrals/{referral_id}/consent", dependencies=[Depends(require("compounder"))])
def consent(referral_id: int, body: Consent):
    return _run(service.consent, referral_id, body.yes)


@router.get("/r/{token}", response_class=HTMLResponse)
def public_page(token: str):
    with session() as conn:
        row = conn.execute("SELECT clinic_id FROM referral WHERE token = ?", (token,)).fetchone()
        try:
            with tenant.use(row["clinic_id"] if row else 0):
                r = service.public(conn, token)
        except ReferralError as exc:
            return HTMLResponse(page.gone(str(exc)), status_code=exc.status)
    return HTMLResponse(page.render(r), headers={"Cache-Control": "no-store"})
