from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.db import session
from app.modules.extraction import words
from app.modules.shelf import interfaces as shelf
from app.providers import groq
from app.providers.base import ProviderUnavailable

router = APIRouter(prefix="/api/speech", tags=["speech"])


@router.post("/transcribe")
async def transcribe(audio: Annotated[UploadFile, File()], hint: Annotated[str, Form()] = ""):
    """Audio is held in memory only and dropped after this call. Nothing is written to disk."""
    data = await audio.read()
    if len(data) < 1200:
        return {"text": "", "unclear": True, "provider": "none"}
    with session() as conn:
        names = ", ".join(shelf.names_for_hint(conn))
    try:
        t = groq.transcribe(data, audio.filename or "chunk.webm", f"{hint} {names}".strip())
    except ProviderUnavailable as exc:
        return JSONResponse(status_code=503, content={"error": str(exc)})
    finally:
        del data
    return {"text": t.text, "unclear": t.unclear or not t.text, "provider": "groq"}


class PhoneText(BaseModel):
    text: str


@router.post("/phone")
def phone(body: PhoneText):
    return {"phone": words.spoken_phone(body.text)}
