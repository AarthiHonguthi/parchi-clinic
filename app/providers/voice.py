"""Local speaker voiceprints with pyannote (open source, runs on this machine, free).

Optional: only active when the voice extras are installed (requirements-voice.txt). Without them
the app labels speakers from the words instead. Each 6-second clip becomes a voiceprint (a list
of numbers that describes the voice); the audio itself is never stored.
"""

import io
import threading

from app import config
from app.providers.base import ProviderUnavailable

MODEL_ID = "pyannote/wespeaker-voxceleb-resnet34-LM"
SAMPLE_RATE = 16000
_lock = threading.Lock()  # ha-ok: one process per clinic; the model is loaded once and reused
_state: dict = {}  # ha-ok: cached model handle, same reason


def installed() -> bool:
    try:
        import pyannote.audio  # noqa: F401
        import soundfile  # noqa: F401
        import torch  # noqa: F401
    except ImportError:
        return False
    return config.env("VOICE_SPEAKERS").lower() not in ("0", "off", "false")


def _inference():
    with _lock:
        if "inference" in _state:
            return _state["inference"]
        if "error" in _state:
            raise ProviderUnavailable(_state["error"])
        try:
            from pyannote.audio import Inference, Model

            token = config.env("HF_TOKEN") or None
            try:
                model = Model.from_pretrained(MODEL_ID, token=token)
            except TypeError:  # pyannote 3.x names it use_auth_token
                model = Model.from_pretrained(MODEL_ID, use_auth_token=token)
            if model is None:
                raise RuntimeError("model download refused (check HF_TOKEN / model terms)")
            _state["inference"] = Inference(model, window="whole")
        except Exception as exc:  # any load failure means: fall back to word-based labels
            _state["error"] = f"voice model unavailable: {exc}"
            raise ProviderUnavailable(_state["error"]) from exc
        return _state["inference"]


def warm_up() -> None:
    """Load the model in the background at startup so the first visit is not slow."""
    if installed():
        threading.Thread(target=lambda: _safe(_inference), daemon=True).start()


def _safe(fn) -> None:
    try:
        fn()
    except ProviderUnavailable:
        pass


def ready() -> bool:
    return installed() and "inference" in _state


def voiceprint(wav: bytes) -> list[float]:
    """WAV bytes (16 kHz mono from the browser) to a voiceprint. Raises ProviderUnavailable."""
    if not installed():
        raise ProviderUnavailable("voice extras not installed")
    import soundfile as sf
    import torch

    try:
        audio, rate = sf.read(io.BytesIO(wav), dtype="float32", always_2d=True)
    except Exception as exc:
        raise ProviderUnavailable(f"not a WAV clip: {exc}") from exc
    mono = audio.mean(axis=1)
    if rate != SAMPLE_RATE or len(mono) < SAMPLE_RATE // 2:
        raise ProviderUnavailable("clip too short or wrong sample rate")
    waveform = torch.from_numpy(mono).unsqueeze(0)
    emb = _inference()({"waveform": waveform, "sample_rate": rate})
    return [round(float(x), 5) for x in emb.reshape(-1)]
