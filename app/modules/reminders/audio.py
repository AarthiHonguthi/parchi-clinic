"""Saathi's voice, made before the phone is picked up.

When a call starts ringing, every sentence the call could say is turned into MP3 in a background
thread (free edge-tts voice, app/providers/tts.py) and kept on disk under DATA_DIR/call_audio.
By the time the patient answers, the audio is ready, so there is no pause mid-call.

If the voice service is off or fails, url_for returns None or the file is missing, and the phone
speaks the same words with the browser's own voice. The words never change, only the voice.
"""

import hashlib
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app import config
from app.providers import tts
from app.providers.base import ProviderUnavailable

log = logging.getLogger("parchi.reminders.audio")
_known: dict[str, tuple[str, str]] = {}
_lock = threading.Lock()


# Bump when the way a sentence is voiced changes, so old MP3s on disk are not reused
# (v2: Hindi read from Devanagari, app/providers/hindi_voice.py).
VOICE_VERSION = "v3"  # v3: Sarvam Bulbul voice first


def _key(text: str, lang: str) -> str:
    return hashlib.sha256(f"{VOICE_VERSION}|{lang}|{text}".encode()).hexdigest()[:20]


def _path(key: str) -> Path:
    return config.DATA_DIR / "call_audio" / f"{key}.mp3"


def url_for(text: str, lang: str) -> str | None:
    """Where the phone can fetch this sentence, or None to use the browser voice."""
    if not tts.enabled():
        return None
    key = _key(text, lang)
    with _lock:
        _known[key] = (text, lang)
    return f"/api/calls/audio/{key}.mp3"


def _make(key: str) -> bytes | None:
    path = _path(key)
    if path.exists():
        return path.read_bytes()
    with _lock:
        known = _known.get(key)
    if not known:
        return None
    try:
        data = tts.speak(*known)
    except ProviderUnavailable as exc:
        log.info("call audio not made: %s", exc)
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def get(key: str) -> bytes | None:
    """MP3 bytes for a sentence, made now if needed. None when it cannot be made."""
    if not key.isalnum():
        return None
    return _make(key)


def prepare(script: list[tuple[str, str]]) -> None:
    """Make every sentence of a call in the background. Never blocks the request."""
    if not tts.enabled():
        return
    keys = []
    for text, lang in script:
        url_for(text, lang)
        keys.append(_key(text, lang))

    def run() -> None:
        # Three at a time, in speaking order: the greeting and first question are ready in ~2 s.
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(_make, keys))

    threading.Thread(target=run, name="call-audio", daemon=True).start()
