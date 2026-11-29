"""Sarvam Bulbul text-to-speech for the patient voice note. Fallback: the browser's own voice."""

import base64

import httpx

from app import config
from app.providers.base import Guard, ProviderUnavailable

_tts = Guard("sarvam-tts", "SARVAM_API_KEY", "DAILY_TTS_LIMIT")


def speak(text: str, language: str = "hi-IN") -> bytes:
    """Returns WAV bytes."""
    key = _tts.key()
    try:
        resp = httpx.post(
            "https://api.sarvam.ai/text-to-speech",
            headers={"api-subscription-key": key},
            json={
                "text": text[:1500],
                "target_language_code": language,
                "speaker": config.SARVAM_SPEAKER,
                "model": config.SARVAM_TTS_MODEL,
                "pace": 0.9,
            },
            timeout=10,
        )
        resp.raise_for_status()
        audio = base64.b64decode(resp.json()["audios"][0])
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        _tts.failed()
        raise ProviderUnavailable(f"text-to-speech failed: {exc}") from exc
    _tts.ok()
    return audio
