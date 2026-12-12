"""Sarvam (saaras:v4): first choice for speech-to-text on short clips. Built for Indian
languages and Hinglish. Groq Whisper is the second choice (app/providers/speech.py).

One REST call takes at most 30 seconds of audio; longer audio is refused with a 400, not cut,
so a long recording goes to Groq. Audio stays in memory and is never stored.
"""

import base64
import io
import json
import re
import wave
from array import array
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import httpx

from app import config
from app.providers.base import Guard, ProviderUnavailable, Transcript

URL = "https://api.sarvam.ai/speech-to-text"
MODEL = "saaras:v4"
MAX_TERMS = 50  # Sarvam's limit on keyterms
# Sarvam is paid after its free credits (Rs 100 is about 200 minutes). 600 short clips a day is
# about an hour of talk; DAILY_SARVAM_LIMIT changes it. Over the cap, Groq takes over.
DEFAULT_DAILY_CAP = 600
_stt = Guard("sarvam-stt", "SARVAM_API_KEY", "DAILY_SARVAM_LIMIT", default_cap=DEFAULT_DAILY_CAP)

LANG_CODES = {"hi": "hi-IN", "te": "te-IN", "kn": "kn-IN", "en": "en-IN"}


class TooLong(ProviderUnavailable):
    """Over Sarvam's 30-second limit. Not a provider fault, so it does not pause Sarvam."""


def _head(term: str) -> str:
    """First word, letters only: "Pan 40" and "Pan-D" both give "pan"."""
    return re.split(r"[^a-z]+", term.lower().strip())[0]


def distinct_terms(terms: list[str] | tuple[str, ...]) -> list[str]:
    """Key terms without look-alikes. Brands sharing a first word are left out: with both
    "Pan 40" and "Pan-D" as terms, a clear "Pan 40" came back as "Pan-D 40" every time; with
    neither, Sarvam wrote "Pan 40" and "Pan D" as spoken. A wrong medicine is worse than a
    misspelt one, which the shelf matcher flags (rule 3)."""
    clean = [t.strip()[:64] for t in terms if t and t.strip()]
    heads = Counter(_head(t) for t in clean)
    return [t for t in clean if heads[_head(t)] == 1]


SILENT_PEAK = 200  # 16-bit samples; room noise is a few hundred, speech is thousands


def _silent_wav(audio: bytes) -> bool:
    """True for a WAV with nothing in it. Other formats are not judged (False)."""
    try:
        with wave.open(io.BytesIO(audio)) as w:
            if w.getsampwidth() != 2:
                return False
            pcm = array("h", w.readframes(w.getnframes()))
    except (wave.Error, EOFError):
        return False
    return not pcm or max(abs(min(pcm)), max(pcm)) < SILENT_PEAK


def is_term_list(text: str, terms: list[str] | tuple[str, ...]) -> bool:
    """Sarvam's answer to silence with key terms is the key terms themselves, as a comma list
    ("Amoxyclav 625, Amlokind 5, ..."). Such a line is not speech and must never reach a draft
    (rule 2: no medicine the doctor did not say)."""
    parts = [x.strip() for x in re.split(r"[,\n]", text) if x.strip()]
    if len(parts) < 3:
        return False
    heads = {_head(t) for t in terms if _head(t)}
    named = sum(1 for x in parts if _head(x) in heads or len(x.split()) <= 2)
    return named / len(parts) >= 0.8 and sum(1 for x in parts if _head(x) in heads) >= 3


def form(lang: str, terms: list[str] | tuple[str, ...] = ()) -> dict[str, str]:
    """Form fields for one language.

    Hindi uses "codemix": English words (medicine names, numbers) stay in English and Hindi is
    written in Devanagari, the same shape Whisper gives, so to_latin and the shelf matcher work
    unchanged. On a test clip it wrote "Dolo 650" and "Pan 40" exactly. Telugu and Kannada are
    translated to English, as with Whisper (see config.TRANSLATED_LANGS)."""
    mode = (
        "translate"
        if lang in config.TRANSLATED_LANGS
        else "codemix"
        if lang == "hi"
        else "transcribe"
    )
    fields = {"model": MODEL, "mode": mode, "language_code": LANG_CODES.get(lang, "hi-IN")}
    clean = distinct_terms(terms)[:MAX_TERMS]
    if clean:
        fields["keyterms"] = json.dumps(clean, ensure_ascii=False)
    return fields


def transcribe(
    audio: bytes, filename: str, lang: str = "hi", terms: list[str] | tuple[str, ...] = ()
) -> Transcript:
    key = _stt.key()
    if _silent_wav(audio):
        return Transcript("", True, "sarvam")
    try:
        resp = httpx.post(
            URL,
            headers={"api-subscription-key": key},
            files={"file": (filename, audio)},
            data=form(lang, terms),
            timeout=15,
        )
    except httpx.HTTPError as exc:
        _stt.failed()
        raise ProviderUnavailable(f"speech-to-text failed: {exc}") from exc
    if resp.status_code == 400 and "duration" in resp.text.lower():
        raise TooLong("over 30 seconds")
    if resp.status_code != 200:
        _stt.failed()  # 402 no credits, 403 bad key, 429 busy, 5xx: Groq takes over
        raise ProviderUnavailable(f"speech-to-text failed: HTTP {resp.status_code}")
    _stt.ok()
    text = (resp.json().get("transcript") or "").strip()
    if is_term_list(text, terms):
        text = ""
    return Transcript(text, not text, "sarvam")


# ---------- Saathi's voice: Sarvam Bulbul text-to-speech ----------
# Natural Indian voices for the reminder call and the WhatsApp voice note. The words are still
# the fixed templates (rule 10); this only voices them. No key, over the daily cap or any error:
# app/providers/tts.py falls back to the free edge-tts voice.

TTS_URL = "https://api.sarvam.ai/text-to-speech"
TTS_MODEL = "bulbul:v3"  # bulbul:v2 was retired (400 "deprecated", 12 Dec 2026)
DEFAULT_SPEAKER = "priya"  # female; SARVAM_VOICE picks another v3 voice (kavya, ritu, ...)
TTS_MAX_CHARS = 1500
# One call is ~15 sentences. 400 sentences a day is plenty for a clinic demo.
DEFAULT_DAILY_TTS_CAP = 400
_tts = Guard(
    "sarvam-tts", "SARVAM_API_KEY", "DAILY_SARVAM_TTS_LIMIT", default_cap=DEFAULT_DAILY_TTS_CAP
)


def tts_body(text: str, lang: str | None) -> dict:
    """The request for one sentence, in the patient's language, as MP3 (Twilio and WhatsApp
    both play MP3; WhatsApp does not take WAV)."""
    return {
        "text": text,
        "target_language_code": LANG_CODES.get((lang or "hi")[:2].lower(), "hi-IN"),
        "speaker": config.env("SARVAM_VOICE") or DEFAULT_SPEAKER,
        "model": TTS_MODEL,
        "pace": 0.95,  # a touch slower for older patients
        "output_audio_codec": "mp3",
    }


def speak(text: str, lang: str | None) -> bytes:
    """MP3 bytes. Raises ProviderUnavailable (no key, cap reached, too long, any error)."""
    if len(text) > TTS_MAX_CHARS:
        raise ProviderUnavailable("too long for one Sarvam request")
    key = _tts.key()
    try:
        resp = httpx.post(
            TTS_URL,
            headers={"api-subscription-key": key},
            json=tts_body(text, lang),
            timeout=15,
        )
    except httpx.HTTPError as exc:
        _tts.failed()
        raise ProviderUnavailable(f"voice failed: {exc}") from exc
    if resp.status_code != 200:
        _tts.failed()  # 402 no credits, 403 bad key, 429 busy, 5xx: edge-tts takes over
        raise ProviderUnavailable(f"voice failed: HTTP {resp.status_code}")
    try:
        audio = base64.b64decode(resp.json()["audios"][0])
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        _tts.failed()
        raise ProviderUnavailable("voice failed: unexpected reply") from exc
    _tts.ok()
    return audio


# A whole visit (Done conversation) is cut into pieces under the 30-second limit. Each cut is at
# the quietest 100 ms in the last few seconds of the piece, so a word is not split in two.
PIECE_SECONDS = 25
SEARCH_SECONDS = 6
FRAME_SECONDS = 0.1


class NotWav(ProviderUnavailable):
    """Only the page's own 16-bit WAV is cut here; an uploaded mp3 or m4a goes to Groq."""


def _pieces(audio: bytes) -> tuple[list[tuple[float, bytes]], int]:
    """(start second, WAV bytes) for each piece, and the sample rate."""
    try:
        with wave.open(io.BytesIO(audio)) as w:
            rate, width, channels = w.getframerate(), w.getsampwidth(), w.getnchannels()
            frames = w.readframes(w.getnframes())
    except (wave.Error, EOFError) as exc:
        raise NotWav("not a WAV recording") from exc
    if width != 2 or channels != 1:
        raise NotWav("WAV is not 16-bit mono")
    pcm = array("h", frames)
    step, limit, search = int(rate * FRAME_SECONDS), rate * PIECE_SECONDS, rate * SEARCH_SECONDS
    out, start = [], 0
    while start < len(pcm):
        end = min(start + limit, len(pcm))
        if end < len(pcm):  # cut at the quietest frame near the end
            lo = max(start + limit - search, start + step)
            end = min(
                range(lo, end - step, step),
                key=lambda i: sum(abs(x) for x in pcm[i : i + step : 4]),
                default=end,
            )
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm[start:end].tobytes())
        out.append((start / rate, buf.getvalue()))
        start = end
    return out, rate


def _sentences(seg: dict) -> list[dict]:
    """One Sarvam segment can hold several sentences (doctor and patient together). Split it at
    line breaks and sentence ends, sharing its time by length, so speakers are labelled per
    sentence as with Whisper."""
    text = (seg.get("text") or "").strip()
    parts = [x.strip() for x in re.split(r"(?<=[।?!.])\s+|\n+", text) if x.strip()]
    start, end = float(seg.get("start") or 0), float(seg.get("end") or 0)
    total = sum(len(x) for x in parts) or 1
    out, t = [], start
    for x in parts:
        span = (end - start) * len(x) / total
        out.append({"text": x, "start": t, "end": t + span})
        t += span
    return out


def _piece(
    item: tuple[float, bytes], key: str, fields: dict[str, str], terms: list[str] | tuple[str, ...]
) -> list[dict]:
    offset, wav = item
    if _silent_wav(wav):
        return []
    try:
        resp = httpx.post(
            URL,
            headers={"api-subscription-key": key},
            files={"file": ("piece.wav", wav)},
            data={**fields, "timestamp_granularity": "segment"},
            timeout=30,
        )
    except httpx.HTTPError as exc:
        raise ProviderUnavailable(f"speech-to-text failed: {exc}") from exc
    if resp.status_code != 200:
        raise ProviderUnavailable(f"speech-to-text failed: HTTP {resp.status_code}")
    body = resp.json()
    segs = [part for seg in body.get("segments") or [] for part in _sentences(seg)]
    if not segs and (body.get("transcript") or "").strip():
        segs = [{"text": body["transcript"], "start": 0, "end": len(wav) / 32000}]
    return [
        {
            "start": round(offset + float(s.get("start") or 0), 2),
            "end": round(offset + float(s.get("end") or 0), 2),
            "text": (s.get("text") or "").strip(),
            "unclear": False,
        }
        for s in segs
        if re.search(r"\w", (s.get("text") or "").replace("_", ""))
        and not is_term_list(s.get("text") or "", terms)
    ]


def transcribe_segments(
    audio: bytes, lang: str = "hi", terms: list[str] | tuple[str, ...] = ()
) -> list[dict]:
    """The whole visit as sentences with times, like groq.transcribe_segments."""
    if not config.env("SARVAM_API_KEY"):
        raise ProviderUnavailable("key not set")
    pieces, _ = _pieces(audio)
    key = _stt.key()
    fields = form(lang, terms)
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            parts = list(pool.map(lambda item: _piece(item, key, fields, terms), pieces))
    except ProviderUnavailable:
        _stt.failed()
        raise
    _stt.ok()
    return [seg for part in parts for seg in part]
