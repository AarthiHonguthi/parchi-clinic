"""Saathi's voice: Sarvam Bulbul first, the free edge-tts voice when Sarvam is not available.
No network here: tests run with no keys, so only the no-key path and the request are checked."""

import pytest

from app.providers import sarvam
from app.providers.base import ProviderUnavailable


def test_no_key_means_no_sarvam_voice():
    with pytest.raises(ProviderUnavailable):
        sarvam.speak("नमस्ते", "hi")


def test_voice_request_is_mp3_in_the_patients_language(monkeypatch):
    body = sarvam.tts_body("నమస్తే", "te")
    assert body["target_language_code"] == "te-IN"
    assert body["model"] == "bulbul:v3" and body["output_audio_codec"] == "mp3"
    assert body["speaker"] == sarvam.DEFAULT_SPEAKER
    monkeypatch.setenv("SARVAM_VOICE", "kavya")
    assert sarvam.tts_body("Hello", "en")["speaker"] == "kavya"
    assert sarvam.tts_body("x", None)["target_language_code"] == "hi-IN"


def test_too_long_goes_to_the_free_voice(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    with pytest.raises(ProviderUnavailable):
        sarvam.speak("a" * (sarvam.TTS_MAX_CHARS + 1), "hi")  # refused before any request
