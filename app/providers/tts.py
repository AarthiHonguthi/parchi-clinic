"""The WhatsApp voice note and Saathi's call, as real audio, in a natural Indian voice.

First choice: Sarvam Bulbul (app/providers/sarvam.py), when SARVAM_API_KEY is set and
SAATHI_VOICE is not "edge". Fallback: the free neural read-aloud voices behind Microsoft Edge
(the edge-tts package), no key, no cost. The words are always the fixed template filled with
approved fields (rule 10); this only turns them into sound. Any failure raises
ProviderUnavailable and the worker sends the same words as a text message instead.
VOICE_NOTE_AUDIO=off turns it off.
"""

import asyncio
import time

from app import config
from app.providers import hindi_voice, sarvam
from app.providers.base import ProviderUnavailable

VOICES = {"te": "te-IN-ShrutiNeural", "hi": "hi-IN-SwaraNeural", "en": "en-IN-NeerjaNeural"}
TIMEOUT_SECONDS = 20
TRIES = 2

_paused_until = 0.0


def enabled() -> bool:
    return (config.env("VOICE_NOTE_AUDIO") or "on").lower() != "off"


def voice_for(lang: str | None) -> str:
    """'te-IN' or 'te' -> the Telugu voice. Unknown languages get the Indian English voice."""
    return VOICES.get((lang or "en")[:2].lower(), VOICES["en"])


async def _synth(text: str, voice: str) -> bytes:
    import edge_tts  # optional at import time so a missing package only disables the audio

    chunks = []
    # A little slower than default: easier for an older patient to follow.
    async for part in edge_tts.Communicate(text, voice, rate="-8%").stream():
        if part["type"] == "audio":
            chunks.append(part["data"])
    return b"".join(chunks)


def speak(text: str, lang: str | None) -> bytes:
    """MP3 bytes of the text read aloud. Raises ProviderUnavailable on any failure."""
    global _paused_until
    if not enabled():
        raise ProviderUnavailable("voice note audio is off")
    if not text.strip():
        raise ProviderUnavailable("nothing to say")
    if time.monotonic() < _paused_until:
        raise ProviderUnavailable("voice audio paused after repeated failures")
    if (lang or "")[:2].lower() == "hi":
        text = hindi_voice.spoken(text)  # Roman Hindi read with English sounds otherwise
    if (config.env("SAATHI_VOICE") or "sarvam").lower() == "sarvam":
        try:
            return sarvam.speak(text, lang)  # natural Indian voice when the key is set
        except ProviderUnavailable:
            pass  # no key, cap reached or an error: the free voice below
    error = "voice audio failed"
    for _ in range(TRIES):
        try:
            audio = asyncio.run(asyncio.wait_for(_synth(text, voice_for(lang)), TIMEOUT_SECONDS))
        except Exception as exc:  # noqa: BLE001 - any failure falls back to a text message
            error = f"voice audio failed: {type(exc).__name__}"
            continue
        if audio:
            return audio
    _paused_until = time.monotonic() + 60
    raise ProviderUnavailable(error)
