from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.db import session
from app.modules.auth.interfaces import require
from app.modules.shelf import service

router = APIRouter(prefix="/api/shelf", tags=["shelf"])


@router.get("", dependencies=[Depends(require())])
def list_shelf():
    with session() as conn:
        meds = service.medicines(conn)
        for m in meds:
            m["batches"] = service.batches(conn, m["id"])
        return meds


@router.get("/ledger", dependencies=[Depends(require("pharmacist"))])
def ledger():
    with session() as conn:
        return service.ledger(conn)


class NewMedicine(BaseModel):
    brand: str
    form: str = "tablet"


@router.post("/medicines")
def add_medicine(
    body: NewMedicine, staff: Annotated[dict, Depends(require("doctor", "pharmacist"))]
):
    """Add a medicine the clinic does not stock yet. It starts at zero stock: "to order"."""
    with session() as conn:
        try:
            return service.add_medicine(conn, body.brand, body.form, staff["role"])
        except service.ShelfError as exc:
            raise HTTPException(exc.status, str(exc)) from exc


class Receive(BaseModel):
    batch_no: str
    expiry: str  # YYYY-MM-DD, from the box
    qty: int


@router.post("/medicines/{medicine_id}/batches")
def receive_batch(
    medicine_id: int, body: Receive, staff: Annotated[dict, Depends(require("pharmacist"))]
):
    """A delivery arrived: add the batch and one +qty row to the stock ledger."""
    with session() as conn:
        try:
            return service.receive_batch(
                conn, medicine_id, body.batch_no, body.expiry, body.qty, staff["role"]
            )
        except service.ShelfError as exc:
            raise HTTPException(exc.status, str(exc)) from exc
