"""Real phone calls for dose reminders, through Twilio (plan 0015).

Agreed exception to "no paid services" (CLAUDE.md rule 7): Twilio's free trial credit, no card,
calling only numbers verified in the Twilio console. A trial call starts with Twilio's own
English notice and "press any key"; after that our TwiML plays Saathi's fixed sentences.

Keys: TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM (the Twilio number), plus PUBLIC_URL
(the tunnel), because Twilio fetches the call steps from us. Missing anything -> not ready, and
the call rings on the in-app phone page instead. Every failure raises ProviderUnavailable.
"""

import base64
import hashlib
import hmac
import time
from xml.sax.saxutils import escape

import httpx

from app import config
from app.providers.base import ProviderUnavailable

BASE = "https://api.twilio.com/2010-04-01"
TIMEOUT_SECONDS = 10
TRIES = 2
_paused_until = 0.0


def ready() -> bool:
    return bool(config.key_status().get("reminder_calls") and config.public_url("/") is not None)


def e164(phone: str) -> str:
    """'9876500011' -> '+919876500011'. Patients are stored as 10-digit Indian numbers."""
    digits = "".join(c for c in phone if c.isdigit())
    return f"+91{digits[-10:]}" if len(digits) >= 10 else f"+{digits}"


def _auth() -> tuple[str, str]:
    return config.env("TWILIO_ACCOUNT_SID"), config.env("TWILIO_AUTH_TOKEN")


def _call_params(to_phone: str, answer_url: str, status_url: str, ring_seconds: int) -> list:
    """What to send, most complete first. A trial account accepts only To, the call-steps URL
    and StatusCallback ("trial accounts have limited parameter access"), so when Twilio says
    so we drop down to that set. Twilio's defaults then apply: POST, 60 s ring, trial number."""
    full = {
        "To": e164(to_phone),
        "From": config.env("TWILIO_FROM"),
        "Url": answer_url,
        "Method": "POST",
        "StatusCallback": status_url,
        "StatusCallbackMethod": "POST",
        "Timeout": str(ring_seconds),
    }
    with_from = {k: full[k] for k in ("To", "From", "Url", "StatusCallback")}
    trial = {k: full[k] for k in ("To", "Url", "StatusCallback")}
    return [full, with_from, trial]


def place_call(to_phone: str, answer_url: str, status_url: str, ring_seconds: int) -> str:
    """Dial the patient. Returns Twilio's call id. Raises ProviderUnavailable."""
    global _paused_until
    if not ready():
        raise ProviderUnavailable("Twilio keys or PUBLIC_URL not set")
    if time.monotonic() < _paused_until:
        raise ProviderUnavailable("Twilio paused after repeated failures")
    sid, _ = _auth()
    error = "Twilio call failed"
    options = _call_params(to_phone, answer_url, status_url, ring_seconds)
    tries = 0
    while options and tries < TRIES + len(options):
        tries += 1
        try:
            resp = httpx.post(
                f"{BASE}/Accounts/{sid}/Calls.json",
                data=options[0],
                auth=_auth(),
                timeout=TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as exc:
            error = f"Twilio call failed: {type(exc).__name__}"
            continue
        if resp.status_code in (200, 201):
            return resp.json().get("sid", "")
        try:
            message = resp.json().get("message", "")
        except ValueError:
            message = resp.text[:200]
        error = f"Twilio refused the call ({resp.status_code}): {message}"
        if resp.status_code < 500 and "trial" in message.lower() and len(options) > 1:
            options = options[1:]  # same call with fewer settings
            continue
        if resp.status_code < 500:
            break  # unverified number, India not enabled, bad number: retrying will not help
    _paused_until = time.monotonic() + 30
    raise ProviderUnavailable(error)


def end_call(call_sid: str) -> None:
    """Hang up a call that is still ringing or live. Best effort."""
    if not call_sid or not ready():
        return
    sid, _ = _auth()
    try:
        httpx.post(
            f"{BASE}/Accounts/{sid}/Calls/{call_sid}.json",
            data={"Status": "completed"},
            auth=_auth(),
            timeout=TIMEOUT_SECONDS,
        )
    except httpx.HTTPError:
        pass


def signature_ok(url: str, params: dict[str, str], header: str) -> bool:
    """Twilio signs each webhook: base64(HMAC-SHA1(auth token, url + sorted key+value pairs)).
    SHA-1 is Twilio's scheme, not our choice."""
    token = config.env("TWILIO_AUTH_TOKEN")
    if not token or not header:
        return False
    payload = url + "".join(k + params[k] for k in sorted(params))
    digest = hmac.new(token.encode(), payload.encode(), hashlib.sha1).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), header)


def same_call(form: dict[str, str], call_sid: str) -> bool:
    """The webhook names the exact call we placed (Twilio's id) and our account."""
    account = config.env("TWILIO_ACCOUNT_SID")
    return bool(
        account
        and call_sid
        and hmac.compare_digest(form.get("CallSid", ""), call_sid)
        and hmac.compare_digest(form.get("AccountSid", ""), account)
    )


# ---------- TwiML (the call steps Twilio follows) ----------

SPEECH_LANG = {"te": "te-IN", "hi": "hi-IN", "en": "en-IN"}


def speech_langs() -> set[str]:
    """Languages where we let Twilio listen for speech; others use the keypad only. Hindi and
    English are known to work; add te with TWILIO_SPEECH_LANGS=hi,en,te after a test call."""
    raw = config.env("TWILIO_SPEECH_LANGS") or "hi,en"
    return {x.strip() for x in raw.split(",") if x.strip()}


def _speak(line: dict, lang: str) -> str:
    if line.get("audio"):
        return f"<Play>{escape(line['audio'])}</Play>"
    return f'<Say language="{SPEECH_LANG[lang]}">{escape(line["text"])}</Say>'


def twiml(
    lines: list[dict],
    lang: str,
    listen_url: str | None,
    keys_line: dict | None,
    hints: list[str] | None = None,
) -> str:
    """Say the lines; then, unless the call is done, listen for an answer (speech or 1/2/3).

    The last line (Saathi's question) plays inside <Gather>, so the patient can start talking
    over it, like on a real call. Medicine names go to Twilio as speech hints."""
    if not listen_url:
        body = "".join(_speak(x, lang) for x in lines) + "<Hangup/>"
        return f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'
    before, question = lines[:-1], lines[-1:]
    body = "".join(_speak(x, lang) for x in before)
    inputs = "dtmf speech" if lang in speech_langs() else "dtmf"
    speech = ""
    if "speech" in inputs:
        # 1 s of silence ends the turn. "auto" waited several seconds after a short "haan",
        # and the patient thought the call had hung (12 Dec test call).
        speech = f' language="{SPEECH_LANG[lang]}" speechTimeout="1"'
        words = ", ".join(h for h in (hints or []) if h)
        if words:
            speech += f' hints="{escape(words, {chr(34): "&quot;"})}"'
    inside = "".join(_speak(x, lang) for x in question)
    inside += _speak(keys_line, lang) if keys_line else ""
    body += (
        f'<Gather input="{inputs}" numDigits="1" timeout="6"{speech} '
        f'action="{escape(listen_url)}" method="POST">{inside}</Gather>'
        # Nothing heard: go to the same place with no answer, so Saathi asks once more.
        f'<Redirect method="POST">{escape(listen_url)}</Redirect>'
    )
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'
