from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from app.db import session
from app.modules.auth.interfaces import require
from app.modules.documents import service
from app.modules.visits import interfaces as visits

router = APIRouter(tags=["documents"])


@router.get(
    "/api/visits/{visit_id}/parchi",
    response_class=HTMLResponse,
    dependencies=[Depends(require("doctor", "pharmacist"))],
)
def parchi_for_staff(visit_id: int):
    with session() as conn:
        try:
            v = visits.visit(conn, visit_id)
        except visits.VisitError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
        return service.render(conn, v)


@router.get("/p/{token}", response_class=HTMLResponse)
def parchi_for_patient(token: str):
    """The patient's private link. Signed and expiring; only approved prescriptions."""
    visit_id = service.check_token(token)
    if visit_id is None:
        raise HTTPException(status_code=404, detail="This link has expired or is not valid")
    with session() as conn:
        v = visits.visit(conn, visit_id)
        if v["state"] not in ("approved", "given"):
            raise HTTPException(status_code=404, detail="This link has expired or is not valid")
        return service.render(conn, v, for_patient=True)
