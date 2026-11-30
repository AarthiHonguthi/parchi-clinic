"""Meta WhatsApp Cloud API (graph.facebook.com). Sending is for the outbox worker; the webhook
helpers at the bottom (signature check, reading inbound payloads, media download) are for the
inbox module.

Needs WA_TOKEN and WA_PHONE_NUMBER_ID. Without them every call raises ProviderUnavailable and
the in-app /phone screen stays the delivery channel.
"""

import hashlib
import hmac
from dataclasses import dataclass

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


def document_message(to: str, link: str, filename: str, caption: str = "") -> dict:
    """A PDF Meta fetches from a public link and delivers as an attachment."""
    return {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "document",
        "document": {"link": link, "filename": filename, "caption": caption[:1024]},
    }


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


def buttons_message(to: str, body: str, buttons: list[tuple[str, str]]) -> dict:
    """Up to 3 reply buttons as (id, title). Only allowed inside the 24-hour window."""
    return {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body[:1024]},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": bid[:256], "title": title[:20]}}
                    for bid, title in buttons[:3]
                ]
            },
        },
    }


def checkin_template_message(to: str, name: str, patient: str, payloads: list[str]) -> dict:
    """An approved template with one body variable (patient name) and quick-reply buttons in the
    order Theek hoon, Abhi theek nahi. Allowed outside the 24-hour window."""
    language = config.env("WA_CHECKIN_TEMPLATE_LANG") or "hi"
    components = [{"type": "body", "parameters": [{"type": "text", "text": patient or "ji"}]}]
    components += [
        {
            "type": "button",
            "sub_type": "quick_reply",
            "index": str(i),
            "parameters": [{"type": "payload", "payload": p}],
        }
        for i, p in enumerate(payloads)
    ]
    return {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "template",
        "template": {"name": name, "language": {"code": language}, "components": components},
    }


def checkin_template() -> str | None:
    return config.env("WA_CHECKIN_TEMPLATE") or None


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


# ---------- inbound (webhook) ----------


@dataclass(frozen=True)
class Inbound:
    """One message a patient sent. kind: text | audio | button | other."""

    wa_message_id: str
    from_number: str
    kind: str
    text: str = ""
    media_id: str = ""
    payload: str = ""


@dataclass(frozen=True)
class Status:
    """Meta's delivery report for a message we sent."""

    wa_message_id: str
    status: str
    error: str = ""


def verify_token_ok(token: str) -> bool:
    expected = config.env("WA_VERIFY_TOKEN")
    return bool(expected) and hmac.compare_digest(token.encode(), expected.encode())


def signature_ok(body: bytes, header: str) -> bool:
    """Meta signs every webhook POST with the app secret (X-Hub-Signature-256: sha256=<hex>)."""
    secret = config.env("WA_APP_SECRET")
    if not secret or not header.startswith("sha256="):
        return False
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, header.removeprefix("sha256="))


def webhook_ready() -> bool:
    return bool(config.env("WA_APP_SECRET") and config.env("WA_VERIFY_TOKEN"))


def local_number(wa_id: str) -> str:
    """919876500011 -> 9876500011, the way patients are stored."""
    digits = "".join(c for c in wa_id if c.isdigit())
    return digits[-10:] if len(digits) >= 10 else digits


def parse_webhook(data: dict) -> tuple[list[Inbound], list[Status]]:
    """Pull messages and delivery statuses out of Meta's nested payload. Unknown shapes are
    skipped, never raised: Meta must always get a 200 or it retries."""
    inbound: list[Inbound] = []
    statuses: list[Status] = []
    for entry in data.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for m in value.get("messages") or []:
                kind, text, media, payload = m.get("type", "other"), "", "", ""
                if kind == "text":
                    text = (m.get("text") or {}).get("body", "")
                elif kind == "audio":
                    media = (m.get("audio") or {}).get("id", "")
                elif kind == "button":  # quick reply on a template
                    text = (m.get("button") or {}).get("text", "")
                    payload = (m.get("button") or {}).get("payload", "")
                elif kind == "interactive":
                    reply = (m.get("interactive") or {}).get("button_reply") or {}
                    kind, text, payload = "button", reply.get("title", ""), reply.get("id", "")
                else:
                    kind = "other"
                if m.get("id") and m.get("from"):
                    inbound.append(Inbound(m["id"], m["from"], kind, text, media, payload))
            for s in value.get("statuses") or []:
                errs = s.get("errors") or [{}]
                err = errs[0]
                detail = (err.get("error_data") or {}).get("details") or err.get("title") or ""
                code = err.get("code")
                error = f"code {code}: {detail}" if code else detail
                if s.get("id"):
                    statuses.append(Status(s["id"], s.get("status", ""), error))
    return inbound, statuses


def download_media(media_id: str) -> tuple[bytes, str]:
    """Two GETs: the media's URL, then the file. Raises ProviderUnavailable on any failure."""
    token = _wa.key()
    base = (config.env("WA_API_BASE") or "https://graph.facebook.com").rstrip("/")
    version = config.env("WA_API_VERSION") or "v23.0"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        meta = httpx.get(f"{base}/{version}/{media_id}", headers=headers, timeout=15)
        meta.raise_for_status()
        info = meta.json()
        file = httpx.get(info["url"], headers=headers, timeout=30)
        file.raise_for_status()
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        _wa.failed()
        raise ProviderUnavailable(f"whatsapp media download failed: {type(exc).__name__}") from exc
    _wa.ok()
    return file.content, info.get("mime_type", "audio/ogg")
