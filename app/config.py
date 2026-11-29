import os
from datetime import UTC, date, datetime
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
CLINIC_ID = 1

# Every provider is optional. A missing key switches that feature to its no-key fallback.
PROVIDER_KEYS = {
    "speech_to_text": "GROQ_API_KEY",
    "extraction": "GROQ_API_KEY",
    "text_to_speech": "SARVAM_API_KEY",
    "whatsapp": "WA_TOKEN",
}

GROQ_STT_MODEL = os.getenv("GROQ_STT_MODEL", "whisper-large-v3-turbo")
GROQ_LLM_MODEL = os.getenv("GROQ_LLM_MODEL", "llama-3.3-70b-versatile")
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v2")
SARVAM_SPEAKER = os.getenv("SARVAM_SPEAKER", "anushka")


def env(name: str) -> str:
    return os.getenv(name, "").strip()


def key_status() -> dict[str, bool]:
    return {feature: bool(env(var)) for feature, var in PROVIDER_KEYS.items()}


def daily_limit(name: str) -> int | None:
    """Optional cap on paid provider calls per day, for a public demo link."""
    raw = env(name)
    return int(raw) if raw.isdigit() else None


def now() -> datetime:
    return datetime.now(UTC)


def today() -> date:
    return now().date()
