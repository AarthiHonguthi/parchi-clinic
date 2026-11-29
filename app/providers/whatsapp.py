"""Meta WhatsApp Cloud API (graph.facebook.com). Only the outbox worker calls this.

Needs WA_TOKEN and WA_PHONE_NUMBER_ID. Without them every call raises ProviderUnavailable and
the in-app /phone screen stays the delivery channel.
"""

import httpx

from app import config
from app.providers.base import Guard, ProviderUnavailable

_wa = Guard("whatsapp", "WA_TOKEN", "DAILY_WA_LIMIT")

# Meta error codes that retrying will not fix.
REENGAGEMENT = 131047  # more than 24 hours since the patient last messaged the clinic number
NOT_ALLOWED = 131030  # recipient not in the test number's allowed list
RATE_LIMITS = {4, 80007, 130429, 131048, 131056}


class WhatsAppRejected(ProviderUnavailable):
    """Meta refused the message for a reason a retry will not fix."""

    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code


def configured() -> bool:
    return config.key_status()["whatsapp"]


def wa_number(phone: str) -> str:
    """Indian numbers are stored as 10 digits; WhatsApp wants the country code, no plus."""
    digits = "".join(c for c in phone if c.isdigit())
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return "91" + digits if len(digits) == 10 else digits


def text_message(to: str, body: str) -> dict:
    return {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": body[:4096], "preview_url": False},
    }


def template_message(to: str, name: str, language: str) -> dict:
    return {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {"name": name, "language": {"code": language}},
    }


def audio_message(to: str, media_id: str) -> dict:
    return {"messaging_product": "whatsapp", "to": to, "type": "audio", "audio": {"id": media_id}}


def template() -> tuple[str, str] | None:
    """The approved template that opens the chat. WA_TEMPLATE=none skips it."""
    name = config.env("WA_TEMPLATE") or "hello_world"
    if name.lower() == "none":
        return None
    return name, config.env("WA_TEMPLATE_LANG") or "en_US"


def _url(path: str) -> str:
    base = (config.env("WA_API_BASE") or "https://graph.facebook.com").rstrip("/")
    version = config.env("WA_API_VERSION") or "v23.0"
    return f"{base}/{version}/{config.env('WA_PHONE_NUMBER_ID')}/{path}"


def _call(path: str, **kwargs) -> dict:
    token = _wa.key()
    if not config.env("WA_PHONE_NUMBER_ID"):
        raise ProviderUnavailable("WA_PHONE_NUMBER_ID not set")
    try:
        resp = httpx.post(
            _url(path), headers={"Authorization": f"Bearer {token}"}, timeout=15, **kwargs
        )
    except httpx.HTTPError as exc:
        _wa.failed()
        raise ProviderUnavailable(f"whatsapp unreachable: {type(exc).__name__}") from exc
    try:
        data = resp.json()
    except ValueError:
        data = {}
    if resp.is_success:
        _wa.ok()
        return data
    err = data.get("error") or {}
    code = err.get("code")
    detail = (err.get("error_data") or {}).get("details") or err.get("message") or resp.text[:200]
    msg = f"whatsapp {resp.status_code} code {code}: {detail}"
    if resp.status_code >= 500 or resp.status_code == 429 or code in RATE_LIMITS:
        _wa.failed()
        raise ProviderUnavailable(msg)
    raise WhatsAppRejected(msg, code)


def send(message: dict) -> str:
    """POST /PHONE_NUMBER_ID/messages. Returns Meta's message id."""
    data = _call("messages", json=message)
    return ((data.get("messages") or [{}])[0]).get("id", "")


def upload_audio(audio: bytes, mime: str = "audio/mpeg", filename: str = "dawai.mp3") -> str:
    """POST /PHONE_NUMBER_ID/media. Returns the media id to send as an audio message."""
    data = _call(
        "media",
        data={"messaging_product": "whatsapp", "type": mime},
        files={"file": (filename, audio, mime)},
    )
    media_id = data.get("id")
    if not media_id:
        raise ProviderUnavailable("whatsapp media upload returned no id")
    return media_id
