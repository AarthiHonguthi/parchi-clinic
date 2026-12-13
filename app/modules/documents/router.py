from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, Response

from app import tenant
from app.db import session
from app.modules.auth.interfaces import require
from app.modules.documents import pdf, service
from app.modules.reminders import interfaces as reminders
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
    with session() as conn, tenant.use(visits.clinic_of_visit(conn, visit_id) or 0):
        v = visits.visit(conn, visit_id)
        if v["state"] not in ("approved", "given"):
            raise HTTPException(status_code=404, detail="This link has expired or is not valid")
        return service.render(conn, v, for_patient=True)


@router.get("/p/{token}/parchi.pdf")
def parchi_pdf(token: str):
    """The patient's parchi as a PDF file. Same signed, expiring link rules as the page."""
    visit_id = service.check_token(token)
    if visit_id is None:
        raise HTTPException(status_code=404, detail="This link has expired or is not valid")
    with session() as conn, tenant.use(visits.clinic_of_visit(conn, visit_id) or 0):
        v = visits.visit(conn, visit_id)
        if v["state"] not in ("approved", "given"):
            raise HTTPException(status_code=404, detail="This link has expired or is not valid")
        body = pdf.build(service.clinic(conn), v)
    return Response(
        body,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="Parchi-{visit_id}.pdf"'},
    )


@router.get("/a/{token}/slip.pdf")
def slip_pdf(token: str):
    """The patient's appointment slip. Signed, expiring, its own link kind."""
    visit_id = service.check_token(token, "slip")
    if visit_id is None:
        raise HTTPException(status_code=404, detail="This link has expired or is not valid")
    with session() as conn, tenant.use(visits.clinic_of_visit(conn, visit_id) or 0):
        try:
            fields = visits.appointment(conn, visit_id)
        except visits.VisitError as exc:
            raise HTTPException(status_code=404, detail="This link is not valid") from exc
    return Response(
        pdf.slip(fields),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="Appointment-{fields["token"]}.pdf"'},
    )


@router.get("/s/{token}", response_class=HTMLResponse)
def summary_page(token: str):
    """The patient's medicine summary. Signed, expiring, its own link kind."""
    visit_id = service.check_token(token, "summary")
    if visit_id is None:
        raise HTTPException(status_code=404, detail="This link has expired or is not valid")
    with session() as conn, tenant.use(visits.clinic_of_visit(conn, visit_id) or 0):
        return service.render_summary(conn, reminders.visit_summary(conn, visit_id))
