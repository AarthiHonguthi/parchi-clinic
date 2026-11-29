"""Sarvam: Saaras speech-to-text (romanised Hinglish) and Bulbul voice for the patient's note."""

import base64

import httpx

from app import config
from app.providers.base import Guard, ProviderUnavailable, Transcript

_tts = Guard("sarvam-tts", "SARVAM_API_KEY", "DAILY_TTS_LIMIT")
_stt = Guard("sarvam-stt", "SARVAM_API_KEY", "DAILY_STT_LIMIT")


def transcribe(audio: bytes, filename: str) -> Transcript:
    """Saaras v3 'translit' mode returns Hinglish in Latin script ("subah shaam khane ke baad"),
    which the dose parser and shelf matcher read. Beat Whisper on dose words in our test."""
    key = _stt.key()
    try:
        resp = httpx.post(
            "https://api.sarvam.ai/speech-to-text",
            headers={"api-subscription-key": key},
            files={"file": (filename, audio)},
            data={"model": config.SARVAM_STT_MODEL, "mode": "translit"},
            timeout=10,
        )
        resp.raise_for_status()
        text = (resp.json().get("transcript") or "").strip()
    except (httpx.HTTPError, ValueError) as exc:
        _stt.failed()
        raise ProviderUnavailable(f"speech-to-text failed: {exc}") from exc
    _stt.ok()
    return Transcript(text, not text, "sarvam")


def speak(text: str, language: str = "hi-IN", codec: str = "wav") -> bytes:
    """Returns audio bytes in `codec` (Bulbul's output_audio_codec: wav, mp3, aac...)."""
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
                "output_audio_codec": codec,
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
