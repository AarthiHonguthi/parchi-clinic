from fastapi import APIRouter, Depends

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
