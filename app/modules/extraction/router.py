import asyncio
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.db import session
from app.modules.extraction import words
from app.modules.shelf import interfaces as shelf
from app.providers import groq, voice
from app.providers.base import ProviderUnavailable

router = APIRouter(prefix="/api/speech", tags=["speech"])

# Whisper spells Hinglish dose words better when it has seen them in the prompt.
DOSE_HINT = (
    "Doctor-patient baat, Hindi-English. subah shaam, raat ko ek, dopahar, teeno time, "
    "khane ke baad, khane se pehle, khali pet, ek din, do din, teen din, paanch din, saat din."
)


@router.post("/transcribe")
async def transcribe(audio: Annotated[UploadFile, File()], hint: Annotated[str, Form()] = ""):
    """Audio is held in memory only and dropped after this call. Nothing is written to disk."""
    data = await audio.read()
    if len(data) < 1200:
        return {"text": "", "unclear": True, "provider": "none"}
    with session() as conn:
        names = ", ".join(shelf.names_for_hint(conn))
    name = audio.filename or "chunk.webm"
    whisper_hint = f"{DOSE_HINT} {hint} Dawai: {names}".strip()
    # Voiceprint and transcript run side by side.
    print_task = (
        asyncio.create_task(asyncio.to_thread(voice.voiceprint, data))
        if name.endswith(".wav") and voice.ready()
        else None
    )
    try:
        t = await asyncio.to_thread(groq.transcribe, data, name, whisper_hint)
    except ProviderUnavailable as exc:
        # The page falls back to the browser's own speech recognition.
        return JSONResponse(status_code=503, content={"error": str(exc)})
    vp = None
    if print_task is not None:
        try:
            vp = await print_task
        except ProviderUnavailable:
            vp = None  # no voiceprint: this line keeps its word-based label
    return {
        "text": t.text,
        "unclear": t.unclear or not t.text,
        "provider": t.provider,
        "voiceprint": vp,
    }


class PhoneText(BaseModel):
    text: str


@router.post("/phone")
def phone(body: PhoneText):
    return {"phone": words.spoken_phone(body.text)}
