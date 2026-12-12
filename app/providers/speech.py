"""Speech-to-text in order of preference: Sarvam, then Groq Whisper, then the page's own
fallback (browser speech recognition or typing) when both raise ProviderUnavailable."""

import logging

from app import config
from app.providers import groq, sarvam
from app.providers.base import ProviderUnavailable, Transcript

log = logging.getLogger(__name__)


def transcribe(
    audio: bytes,
    filename: str,
    hint: str = "",
    lang: str = "hi",
    terms: list[str] | tuple[str, ...] = (),
) -> Transcript:
    """A short clip or voice note. `hint` is Whisper's prompt; `terms` are Sarvam's key terms
    (shelf brand names)."""
    try:
        return sarvam.transcribe(audio, filename, lang, terms)
    except ProviderUnavailable as exc:
        if config.env("SARVAM_API_KEY"):
            log.warning("Sarvam not used, trying Groq: %s", exc)
    return groq.transcribe(audio, filename, hint, lang)


def transcribe_segments(
    audio: bytes,
    filename: str,
    hint: str = "",
    lang: str = "hi",
    terms: list[str] | tuple[str, ...] = (),
) -> list[dict]:
    """A whole visit as sentences: Sarvam on the page's WAV (cut into pieces), else Groq."""
    try:
        return sarvam.transcribe_segments(audio, lang, terms)
    except ProviderUnavailable as exc:
        if config.env("SARVAM_API_KEY"):
            log.warning("Sarvam not used for the whole visit, trying Groq: %s", exc)
    return groq.transcribe_segments(audio, filename, hint, lang)


def first_choice() -> str | None:
    """The provider tried first, for the health check."""
    if config.env("SARVAM_API_KEY"):
        return "sarvam"
    return "groq" if config.env("GROQ_API_KEY") else None
