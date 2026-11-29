from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from app.db import session
from app.modules.messaging import service
from app.providers import sarvam
from app.providers.base import ProviderUnavailable

router = APIRouter(prefix="/api/messages", tags=["messaging"])


class Reply(BaseModel):
    text: str


@router.get("")
def patients():
    with session() as conn:
        return service.patients(conn)


@router.get("/tts")
def tts(text: str = Query(..., max_length=1500)):
    """Sarvam voice. 503 tells the page to use the browser's own voice instead."""
    try:
        audio = sarvam.speak(text)
    except ProviderUnavailable as exc:
        return JSONResponse(status_code=503, content={"error": str(exc)})
    return Response(
        content=audio, media_type="audio/wav", headers={"Cache-Control": "max-age=86400"}
    )


@router.get("/outbox/{visit_id}")
def outbox_status(visit_id: int):
    """WhatsApp delivery for a visit: in_app (no keys), pending, sent or failed with a reason."""
    with session() as conn:
        return service.outbox_status(conn, visit_id)


@router.get("/{patient_id}")
def thread(patient_id: int):
    with session() as conn:
        return service.thread(conn, patient_id)


@router.post("/{patient_id}/reply")
def reply(patient_id: int, body: Reply):
    with session() as conn:
        return service.reply(conn, patient_id, body.text)
