import json

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from app.db import session
from app.modules.inbox import service
from app.providers import whatsapp

router = APIRouter(prefix="/api/whatsapp", tags=["whatsapp"])


@router.get("/webhook")
def verify(
    mode: str = Query("", alias="hub.mode"),
    token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge"),
):
    """Meta calls this once when the webhook is saved, and expects the challenge back."""
    if mode == "subscribe" and whatsapp.verify_token_ok(token):
        return PlainTextResponse(challenge)
    raise HTTPException(status_code=403, detail="verify token does not match")


def _process(data: dict) -> None:
    with session() as conn:
        service.handle(conn, data)


@router.post("/webhook")
async def receive(request: Request, background: BackgroundTasks):
    """Only signed requests from Meta are read. The reply is sent at once; the work (voice
    download, speech-to-text) runs after, so Meta never times out and retries."""
    if not whatsapp.webhook_ready():
        return JSONResponse(status_code=503, content={"error": "webhook not configured"})
    body = await request.body()
    if not whatsapp.signature_ok(body, request.headers.get("x-hub-signature-256", "")):
        raise HTTPException(status_code=401, detail="bad signature")
    try:
        data = json.loads(body)
    except ValueError:
        return {"ok": True}  # signed but not JSON: nothing to do, and no retries
    background.add_task(_process, data)
    return {"ok": True}
