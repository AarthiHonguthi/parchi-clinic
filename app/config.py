import os
import re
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

# An empty value (GROQ_LLM_MODEL= copied from .env.example) means "use the default".
GROQ_STT_MODEL = os.getenv("GROQ_STT_MODEL", "").strip() or "whisper-large-v3-turbo"
# Groq no longer serves llama-3.3-70b-versatile (404 model_not_found). Qwen got every Hinglish
# test line right: names as heard, patient-only mentions kept apart, dose, timing and days.
GROQ_LLM_MODEL = os.getenv("GROQ_LLM_MODEL", "").strip() or "qwen/qwen3.8-27b"
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "").strip() or "bulbul:v2"
SARVAM_SPEAKER = os.getenv("SARVAM_SPEAKER", "").strip() or "anushka"


# Filler copied from .env.example or typed by hand. Never a real key, so it counts as "not set".
_PLACEHOLDER = re.compile(
    r"^(your[-_].*|.*[-_]here|changeme|change[-_]me|placeholder|todo|none|null|x+|\.\.\.|<.*>)$",
    re.IGNORECASE,
)


def env(name: str) -> str:
    """The value, or "" when it is missing, blank, quoted-empty or a placeholder."""
    value = os.getenv(name, "").strip().strip("\"'")
    return "" if _PLACEHOLDER.match(value) else value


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
