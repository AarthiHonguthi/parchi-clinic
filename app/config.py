import os
import re
from datetime import UTC, date, datetime, timedelta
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
    "speech_to_text": "SARVAM_API_KEY|GROQ_API_KEY",  # Sarvam first, Groq second
    "extraction": "GROQ_API_KEY",
    "whatsapp": "WA_TOKEN+WA_PHONE_NUMBER_ID",  # "+" means all of, "|" means any of
    "reminder_calls": "TWILIO_ACCOUNT_SID+TWILIO_AUTH_TOKEN+TWILIO_FROM",
}

# An empty value (GROQ_LLM_MODEL= copied from .env.example) means "use the default".
GROQ_STT_MODEL = os.getenv("GROQ_STT_MODEL", "").strip() or "whisper-large-v3-turbo"
# The whole recording is transcribed again at "Done conversation" on the larger model.
GROQ_FINAL_STT_MODEL = os.getenv("GROQ_FINAL_STT_MODEL", "").strip() or "whisper-large-v3"
# Groq no longer serves llama-3.3-70b-versatile (404 model_not_found). On the same four Hinglish
# visits Qwen got every row right in 2.2 s; gpt-oss-120b took 9.7 s and dropped a whole
# prescription line (Augmentin, ORS) without any row. See learnings.md.
GROQ_LLM_MODEL = os.getenv("GROQ_LLM_MODEL", "").strip() or "qwen/qwen3.8-27b"

# Languages the doctor can pick for a visit. Hindi and English are transcribed as spoken. Telugu
# and Kannada are translated to English by Whisper: on a real Telugu-English visit the Telugu
# transcript lost the prescription, the English translation kept every medicine and dose.
SPEECH_LANGS = {
    "hi": "Hindi + English",
    "te": "Telugu + English",
    "kn": "Kannada + English",
    "en": "English",
}
TRANSLATED_LANGS = {"te", "kn"}


def speech_lang(value: str | None) -> str:
    """A known language code, else Hindi (the default pack)."""
    return value if value in SPEECH_LANGS else "hi"


# Filler copied from .env.example or typed by hand. Never a real key, so it counts as "not set".
# "none" is not filler: WA_TEMPLATE=none means "skip the template".
_PLACEHOLDER = re.compile(
    r"^(your[-_].*|.*[-_]here|changeme|change[-_]me|placeholder|todo|x+|\.\.\.|<.*>)$",
    re.IGNORECASE,
)


def env(name: str) -> str:
    """The value, or "" when it is missing, blank, quoted-empty or a placeholder."""
    value = os.getenv(name, "").strip().strip("\"'")
    return "" if _PLACEHOLDER.match(value) else value


def key_status() -> dict[str, bool]:
    return {
        f: any(all(env(k) for k in alt.split("+")) for alt in var.split("|"))
        for f, var in PROVIDER_KEYS.items()
    }


def public_url(path: str) -> str | None:
    """Full address for a path when PUBLIC_URL is a real web address (deploy or tunnel), else
    None. A pasted command such as "cloudflared tunnel --url ..." is ignored, not sent."""
    base = env("PUBLIC_URL").rstrip("/")
    if not re.match(r"^https?://[^\s/]+\.[^\s/]+", base) or " " in base:
        return None
    return f"{base}{path}"


def daily_limit(name: str) -> int | None:
    """Optional cap on paid provider calls per day, for a public demo link."""
    raw = env(name)
    return int(raw) if raw.isdigit() else None


def now() -> datetime:
    return datetime.now(UTC)


def today() -> date:
    return now().date()


IST = timedelta(hours=5, minutes=30)


def today_ist() -> date:
    """The clinic's calendar day (India). Storage stays UTC; days people see are India days."""
    return (now() + IST).date()


def ist_date(ts: str | None) -> date | None:
    """Stored UTC 'YYYY-MM-DD HH:MM:SS' to the IST calendar day (rule 13: convert for display)."""
    if not ts:
        return None
    return (datetime.fromisoformat(ts.replace(" ", "T")) + IST).date()
