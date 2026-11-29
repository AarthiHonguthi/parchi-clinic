from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import session
from app.modules.stock import service
from app.modules.visits.interfaces import VisitError

router = APIRouter(prefix="/api/pharmacy", tags=["pharmacy"])


class Give(BaseModel):
    request_id: str


class Command(BaseModel):
    text: str


@router.get("/packing")
def packing():
    with session() as conn:
        return service.packing_list(conn)


@router.post("/{visit_id}/give")
def give(visit_id: int, body: Give):
    with session() as conn:
        try:
            return service.give(conn, visit_id, body.request_id)
        except (service.StockError, VisitError) as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("/summary")
def summary():
    with session() as conn:
        return service.summary(conn)


@router.post("/command")
def command(body: Command):
    return service.command(body.text)
