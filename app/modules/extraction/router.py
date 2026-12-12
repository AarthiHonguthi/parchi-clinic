import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import config
from app.db import session
from app.modules.auth.interfaces import require
from app.modules.extraction import words
from app.modules.shelf import interfaces as shelf
from app.modules.visits import interfaces as visits
from app.providers import speech, voice
from app.providers.base import ProviderUnavailable

router = APIRouter(prefix="/api/speech", tags=["speech"])

# Whisper spells Hinglish dose words better when it has seen them in the prompt.
DOSE_HINT = (
    "Doctor-patient baat, Hindi-English. subah shaam, raat ko ek, dopahar, teeno time, "
    "khane ke baad, khane se pehle, khali pet, ek din, do din, teen din, paanch din, saat din."
)
# For English and for Telugu or Kannada translated to English, the hint is in English.
DOSE_HINT_EN = (
    "Doctor-patient conversation. Morning and night, three times a day, after food, after meals, "
    "before food, at bedtime, for three days, for five days."
)


def _hint(lang: str, extra: str, names: str) -> str:
    base = DOSE_HINT if lang == "hi" else DOSE_HINT_EN
    return f"{base} {extra} {'Dawai' if lang == 'hi' else 'Medicines'}: {names}".strip()


@router.post("/transcribe", dependencies=[Depends(require("doctor", "pharmacist"))])
async def transcribe(
    audio: Annotated[UploadFile, File()],
    hint: Annotated[str, Form()] = "",
    lang: Annotated[str, Form()] = "hi",
):
    """Audio is held in memory only and dropped after this call. Nothing is written to disk."""
    lang = config.speech_lang(lang)
    data = await audio.read()
    if len(data) < 1200:
        return {"text": "", "unclear": True, "provider": "none"}
    with session() as conn:
        brands = shelf.names_for_hint(conn)
    names = ", ".join(brands)
    name = audio.filename or "chunk.webm"
    whisper_hint = _hint(lang, hint, names)
    # Voiceprint and transcript run side by side.
    print_task = (
        asyncio.create_task(asyncio.to_thread(voice.voiceprint, data))
        if name.endswith(".wav") and voice.ready()
        else None
    )
    try:
        t = await asyncio.to_thread(speech.transcribe, data, name, whisper_hint, lang, brands)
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


@router.post("/phone", dependencies=[Depends(require("compounder"))])
def phone(body: PhoneText):
    return {"phone": words.spoken_phone(body.text)}


MAX_UPLOAD = 24 * 1024 * 1024  # Groq's limit is 25 MB on the free tier


async def _segments(audio: UploadFile, hint: str, lang: str) -> list[dict] | JSONResponse:
    data = await audio.read()
    if len(data) > MAX_UPLOAD:
        return JSONResponse(status_code=413, content={"error": "Recording is over 24 MB"})
    with session() as conn:
        brands = shelf.names_for_hint(conn)
    try:
        return await asyncio.to_thread(
            speech.transcribe_segments,
            data,
            audio.filename or "visit.wav",
            _hint(lang, hint, ", ".join(brands)),
            lang,
            brands,
        )
    except ProviderUnavailable as exc:
        return JSONResponse(status_code=503, content={"error": str(exc)})


@router.post("/whole", dependencies=[Depends(require("doctor"))])
async def whole(
    audio: Annotated[UploadFile, File()],
    hint: Annotated[str, Form()] = "",
    lang: Annotated[str, Form()] = "hi",
):
    """An uploaded recording (mp3, m4a, wav...) as sentences. Audio is never stored."""
    out = await _segments(audio, hint, config.speech_lang(lang))
    return out if isinstance(out, JSONResponse) else {"segments": out}


@router.post("/final/{visit_id}", dependencies=[Depends(visits.doctor_owns_visit)])
async def final(
    visit_id: int, audio: Annotated[UploadFile, File()], lang: Annotated[str, Form()] = "hi"
):
    """At Done conversation: the full recording again, on the accurate model, replaces the clips."""
    out = await _segments(audio, "", config.speech_lang(lang))
    if isinstance(out, JSONResponse):
        return out
    with session() as conn:
        try:
            kept = visits.use_final_transcript(conn, visit_id, out)
        except visits.VisitError as exc:
            return JSONResponse(status_code=exc.status, content={"error": str(exc)})
    return {"sentences": kept}
