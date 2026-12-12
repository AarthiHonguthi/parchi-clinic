"""Reminder routes.

Staff (compounder, doctor): choose how a patient is reminded, "Send reminder now", the live
Reminders panel, a patient's medicine history.

Public on purpose, like the rest of the patient's phone demo (/api/messages, /api/checkins/{id}/
answer): the phone polls for a ringing call, picks up, answers, hangs up, fetches Saathi's audio,
and taps the WhatsApp reminder buttons. They only ever act on a call or reminder that is already
open, and every answer is checked against the patient it belongs to.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from app import config
from app.db import session
from app.modules.auth.interfaces import require
from app.modules.reminders import audio, service
from app.modules.reminders.service import ReminderError
from app.modules.visits import interfaces as visits
from app.providers import twilio

log = logging.getLogger("parchi.reminders")
router = APIRouter(prefix="/api", tags=["reminders"])
STAFF = Depends(require("compounder", "doctor"))
MAX_AUDIO = 2 * 1024 * 1024


def _run(fn, *args, **kwargs):
    with session() as conn:
        try:
            return fn(conn, *args, **kwargs)
        except ReminderError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
        except visits.VisitError as exc:
            raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


class Mode(BaseModel):
    mode: str
    times: dict[str, str] | None = None  # IST {"morning": "09:00", "afternoon": ..., "night": ...}


class Said(BaseModel):
    text: str = ""
    answer: str | None = None  # 'yes', 'no' or 'later' from a button


class DoseAnswer(BaseModel):
    patient_id: int
    text: str = ""
    answer: str | None = None


# ---------- staff ----------


@router.put("/patients/{patient_id}/reminders", dependencies=[STAFF])
def set_mode(patient_id: int, body: Mode):
    def run(conn, pid):
        p = visits.set_reminder_mode(conn, pid, body.mode, "staff", body.times)
        service.reschedule(conn, pid)  # reminders already scheduled follow the new times
        return p

    return _run(run, patient_id)


@router.get("/reminders/live", dependencies=[STAFF])
def live():
    with session() as conn:
        service.sweep(conn)  # catch up between worker runs, so the panel is never stale
    return _run(service.live)


@router.get("/reminders/patient/{patient_id}", dependencies=[STAFF])
def history(patient_id: int):
    def run(conn, pid):
        return service.history(conn, pid) | {"upcoming": service.upcoming(conn, pid)}

    return _run(run, patient_id)


@router.post("/reminders/patient/{patient_id}/send-now", dependencies=[STAFF])
def send_now(patient_id: int):
    return _run(service.send_now, patient_id)


# ---------- the patient's phone (public, see module docstring) ----------


@router.get("/calls/incoming/{patient_id}")
def incoming(patient_id: int):
    def run(conn, pid):
        service.sweep(conn)
        return {"call": service.incoming(conn, pid)}

    return _run(run, patient_id)


@router.post("/calls/{call_id}/pickup")
def pickup(call_id: int):
    return _run(service.pickup, call_id)


@router.post("/calls/{call_id}/reply")
def reply(call_id: int, body: Said):
    return _run(service.reply, call_id, body.text, body.answer)


@router.post("/calls/{call_id}/reply-audio")
async def reply_audio(call_id: int, file: Annotated[UploadFile, File()]):
    data = await file.read(MAX_AUDIO + 1)
    if len(data) > MAX_AUDIO:
        raise HTTPException(status_code=413, detail="audio too long")

    def run(conn, cid):
        text = service.hear(conn, cid, data, file.filename or "answer.webm")
        return service.reply(conn, cid, text, None)

    return _run(run, call_id)


@router.post("/calls/{call_id}/decline")
def decline(call_id: int):
    return _run(service.decline, call_id)


@router.post("/calls/{call_id}/hangup")
def hangup(call_id: int):
    return _run(service.hangup, call_id)


@router.get("/calls/audio/{name}")
def call_audio(name: str):
    data = audio.get(name.removesuffix(".mp3"))
    if not data:
        raise HTTPException(status_code=404, detail="no audio, use the browser voice")
    return Response(data, media_type="audio/mpeg", headers={"Cache-Control": "max-age=86400"})


@router.post("/doses/{reminder_id}/answer")
def dose_answer(reminder_id: int, body: DoseAnswer):
    return _run(
        service.answer_message,
        reminder_id,
        body.patient_id,
        body.text,
        body.answer,
        "whatsapp_button" if body.answer else "whatsapp_text",
    )


# ---------- real calls: Twilio webhooks (public, checked by Twilio's signature) ----------


def _xml(body: str) -> Response:
    return Response(body, media_type="application/xml")


def _absolute(lines: list[dict]) -> list[dict]:
    """Twilio fetches Saathi's audio itself, so it needs the full public address."""
    out = []
    for line in lines:
        url = config.public_url(line["audio"]) if line.get("audio") else None
        out.append(line | {"audio": url})
    return out


async def _twilio_form(request: Request, call_id: int) -> dict[str, str]:
    """Only Twilio may drive a call. First check: Twilio's signature. On a trial account
    Twilio sends the call steps through its own filter and that signature does not match our
    address (seen on the 12 Dec test: status callbacks passed, the answer request failed), so
    the agreed fallback is the call's own Twilio id (34 characters, returned to us when we
    placed the call, known only to Twilio and us) together with our account id."""
    form = {k: str(v) for k, v in (await request.form()).items()}
    # Twilio signs the full address it called, query string included.
    query = f"?{request.url.query}" if request.url.query else ""
    url = (config.public_url(request.url.path) or "") + query
    header = request.headers.get("x-twilio-signature", "")
    if twilio.signature_ok(url, form, header):
        return form
    with session() as conn:
        try:
            ext = service.call_ext_id(conn, call_id)
        except ReminderError:
            ext = None
    if ext and ext != "dialing" and twilio.same_call(form, ext):
        return form
    # No secrets logged: the address we checked, whether a signature came, the field names.
    log.warning(
        "Twilio webhook refused: url=%s signed=%s fields=%s", url, bool(header), sorted(form)
    )
    raise HTTPException(status_code=401, detail="bad signature")


def _say_and_listen(conn, call_id: int, turn: dict) -> Response:
    """Speech first. The keypad hint is only offered after Saathi did not understand once."""
    lang = service.call_lang(conn, call_id)
    listen = None if turn["done"] else config.public_url(f"/api/voice/{call_id}/listen")
    keys = None
    if listen and turn.get("retry"):
        keys = _absolute([service.keys_line(conn, call_id)])[0]
    names = [m["brand"] for m in turn.get("medicines", [])]
    return _xml(twilio.twiml(_absolute(turn["lines"]), lang, listen, keys, names))


@router.post("/voice/{call_id}/answer")
async def voice_answer(call_id: int, request: Request):
    await _twilio_form(request, call_id)
    with session() as conn:
        try:
            turn = service.pickup(conn, call_id)
        except ReminderError:
            return _xml(twilio.twiml([], "en", None, None))  # call already over: hang up
        return _say_and_listen(conn, call_id, turn)


@router.post("/voice/{call_id}/listen")
async def voice_listen(call_id: int, request: Request):
    form = await _twilio_form(request, call_id)
    answer = service.DIGITS.get(form.get("Digits", ""))
    with session() as conn:
        try:
            turn = service.reply(conn, call_id, form.get("SpeechResult", ""), answer)
        except ReminderError:
            return _xml(twilio.twiml([], "en", None, None))
        return _say_and_listen(conn, call_id, turn)


@router.post("/voice/{call_id}/status")
async def voice_status(call_id: int, request: Request):
    form = await _twilio_form(request, call_id)
    _run(service.call_status, call_id, form.get("CallStatus", ""))
    return Response(status_code=204)
