"""Groq: Whisper for speech-to-text, a chat model (Qwen by default) for extraction.
Fallbacks live in the callers."""

import json
from dataclasses import dataclass

import httpx

from app import config
from app.providers.base import Guard, ProviderUnavailable

BASE = "https://api.groq.com/openai/v1"
_stt = Guard("groq-stt", "GROQ_API_KEY", "DAILY_STT_LIMIT")
_llm = Guard("groq-llm", "GROQ_API_KEY", "DAILY_LLM_LIMIT")

# Whisper confidence thresholds for "saaf nahi suna".
LOW_LOGPROB = -1.0
HIGH_NO_SPEECH = 0.6


@dataclass(frozen=True)
class Transcript:
    text: str
    unclear: bool


def transcribe(audio: bytes, filename: str, hint: str = "") -> Transcript:
    key = _stt.key()
    try:
        resp = httpx.post(
            f"{BASE}/audio/transcriptions",
            headers={"Authorization": f"Bearer {key}"},
            files={"file": (filename, audio)},
            data={
                "model": config.GROQ_STT_MODEL,
                "language": "hi",
                "response_format": "verbose_json",
                "temperature": "0",
                "prompt": hint[:800],
            },
            timeout=10,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        _stt.failed()
        raise ProviderUnavailable(f"speech-to-text failed: {exc}") from exc
    _stt.ok()
    body = resp.json()
    segments = body.get("segments") or []
    unclear = bool(segments) and all(
        s.get("avg_logprob", 0) < LOW_LOGPROB or s.get("no_speech_prob", 0) > HIGH_NO_SPEECH
        for s in segments
    )
    return Transcript(text=(body.get("text") or "").strip(), unclear=unclear)


def chat_json(system: str, user: str) -> dict:
    key = _llm.key()
    try:
        resp = httpx.post(
            f"{BASE}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": config.GROQ_LLM_MODEL,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
            timeout=15,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        result = json.loads(content)
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        _llm.failed()
        raise ProviderUnavailable(f"extraction failed: {exc}") from exc
    _llm.ok()
    if not isinstance(result, dict):
        raise ProviderUnavailable("extraction returned non-object JSON")
    return result
