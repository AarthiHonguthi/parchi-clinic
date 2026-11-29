import os
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
DB_PATH = DATA_DIR / "parchi.db"

# Every provider is optional. Missing keys switch that feature to its no-key fallback.
PROVIDER_KEYS = {
    "speech_to_text": "SARVAM_API_KEY",
    "text_to_speech": "SARVAM_API_KEY",
    "extraction": "ANTHROPIC_API_KEY",
    "whatsapp": "WA_TOKEN",
}


def key_status() -> dict[str, bool]:
    return {feature: bool(os.getenv(env)) for feature, env in PROVIDER_KEYS.items()}
