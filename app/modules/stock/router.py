from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.db import session
from app.modules.auth.interfaces import require
from app.modules.stock import service
from app.modules.visits.interfaces import VisitError

router = APIRouter(prefix="/api/pharmacy", tags=["pharmacy"])


class Give(BaseModel):
    request_id: str


class Extra(BaseModel):
    medicine_id: int
    qty: int = 1


class Command(BaseModel):
    text: str


@router.get("/packing", dependencies=[Depends(require("pharmacist"))])
def packing():
    with session() as conn:
        return service.packing_list(conn)


@router.post("/{visit_id}/give", dependencies=[Depends(require("pharmacist"))])
def give(visit_id: int, body: Give):
    with session() as conn:
        try:
            return service.give(conn, visit_id, body.request_id)
        except (service.StockError, VisitError) as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.post("/{visit_id}/extras", dependencies=[Depends(require("pharmacist"))])
def add_extra(visit_id: int, body: Extra):
    with session() as conn:
        try:
            return service.add_extra(conn, visit_id, body.medicine_id, body.qty)
        except (service.StockError, VisitError) as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.delete("/extras/{extra_id}", dependencies=[Depends(require("pharmacist"))])
def remove_extra(extra_id: int):
    with session() as conn:
        try:
            service.remove_extra(conn, extra_id)
        except (service.StockError, VisitError) as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return {"ok": True}


@router.get("/summary", dependencies=[Depends(require("pharmacist"))])
def summary():
    with session() as conn:
        return service.summary(conn)


@router.post("/command", dependencies=[Depends(require("pharmacist"))])
def command(body: Command):
    return service.command(body.text)
