import os
from datetime import UTC, date, datetime
from pathlib import Path


def _load_dotenv(path: Path = Path(".env")) -> None:
    """Read KEY=value lines from .env when running without Docker. Real env vars win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
CLINIC_ID = 1

# Every provider is optional. A missing key switches that feature to its no-key fallback.
PROVIDER_KEYS = {
    "speech_to_text": "SARVAM_API_KEY|GROQ_API_KEY",
    "extraction": "GROQ_API_KEY",
    "text_to_speech": "SARVAM_API_KEY",
    "whatsapp": "WA_TOKEN+WA_PHONE_NUMBER_ID",  # "+" means all of, "|" means any of
}

GROQ_STT_MODEL = os.getenv("GROQ_STT_MODEL", "whisper-large-v3-turbo")
GROQ_LLM_MODEL = os.getenv("GROQ_LLM_MODEL", "openai/gpt-oss-120b")
SARVAM_STT_MODEL = os.getenv("SARVAM_STT_MODEL", "saaras:v3")
SARVAM_TTS_MODEL = os.getenv("SARVAM_TTS_MODEL", "bulbul:v3")
SARVAM_SPEAKER = os.getenv("SARVAM_SPEAKER", "priya")


def env(name: str) -> str:
    return os.getenv(name, "").strip()


def key_status() -> dict[str, bool]:
    return {
        f: any(all(env(k) for k in alt.split("+")) for alt in var.split("|"))
        for f, var in PROVIDER_KEYS.items()
    }


def daily_limit(name: str) -> int | None:
    """Optional cap on paid provider calls per day, for a public demo link."""
    raw = env(name)
    return int(raw) if raw.isdigit() else None


def now() -> datetime:
    return datetime.now(UTC)


def today() -> date:
    return now().date()
