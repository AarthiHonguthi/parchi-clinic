"""Groq: Whisper (second choice for speech-to-text) and an open LLM for extraction."""

import json

import httpx

from app import config
from app.providers.base import Guard, ProviderUnavailable, Transcript

BASE = "https://api.groq.com/openai/v1"
_stt = Guard("groq-stt", "GROQ_API_KEY", "DAILY_STT_LIMIT")
_llm = Guard("groq-llm", "GROQ_API_KEY", "DAILY_LLM_LIMIT")

# Whisper confidence thresholds for "saaf nahi suna".
LOW_LOGPROB = -1.0
HIGH_NO_SPEECH = 0.6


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
            timeout=10 if len(audio) < 1_000_000 else 90,  # a whole uploaded visit takes longer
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
    return Transcript((body.get("text") or "").strip(), unclear, "groq")


def transcribe_segments(audio: bytes, filename: str, hint: str = "") -> list[dict]:
    """The whole recording at once on the more accurate model, split into sentences with times.

    Whisper hears full sentences here instead of short clips, which helps Hinglish dose words.
    """
    key = _stt.key()
    try:
        resp = httpx.post(
            f"{BASE}/audio/transcriptions",
            headers={"Authorization": f"Bearer {key}"},
            files={"file": (filename, audio)},
            data={
                "model": config.GROQ_FINAL_STT_MODEL,
                "language": "hi",
                "response_format": "verbose_json",
                "temperature": "0",
                "prompt": hint[:800],
            },
            timeout=120,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        _stt.failed()
        raise ProviderUnavailable(f"speech-to-text failed: {exc}") from exc
    _stt.ok()
    body = resp.json()
    out = []
    for s in body.get("segments") or []:
        text = (s.get("text") or "").strip()
        if not text:
            continue
        out.append({
            "start": float(s.get("start") or 0),
            "end": float(s.get("end") or 0),
            "text": text,
            "unclear": s.get("avg_logprob", 0) < LOW_LOGPROB
            or s.get("no_speech_prob", 0) > HIGH_NO_SPEECH,
        })  # fmt: skip
    if not out and (body.get("text") or "").strip():
        out.append({"start": 0.0, "end": 0.0, "text": body["text"].strip(), "unclear": False})
    return out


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
