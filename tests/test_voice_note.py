"""The WhatsApp prescription: two messages, a thank-you caption with the send time, and the voice
note's audio fallback. Real worker code; the internet is never reached."""

import json
from datetime import UTC, datetime

from app.providers import tts
from app.providers.base import ProviderUnavailable
from app.worker import outbox


def test_send_time_is_shown_in_ist():
    assert outbox.sent_at_ist(datetime(2026, 11, 30, 3, 37, tzinfo=UTC)) == "30 Nov 2026, 9:07 am"
    assert outbox.sent_at_ist(datetime(2026, 11, 30, 18, 30, tzinfo=UTC)) == "1 Dec 2026, 12:00 am"
    assert outbox.sent_at_ist(datetime(2026, 11, 30, 7, 0, tzinfo=UTC)) == "30 Nov 2026, 12:30 pm"


def test_caption_thanks_the_patient_with_the_time():
    payload = {
        "thanks": "Hi Trishna, thank you for visiting Parchi Clinic on {when}.",
        "pdf_caption": "Please bring it on your next visit.",
        "closing": "Take care, we are here for you.",
    }
    caption = outbox.pdf_caption(payload, datetime(2026, 11, 30, 3, 37, tzinfo=UTC))
    assert caption == (
        "Hi Trishna, thank you for visiting Parchi Clinic on 30 Nov 2026, 9:07 am."
        "\n\nPlease bring it on your next visit.\n\nTake care, we are here for you."
    )


def test_two_messages_when_the_pdf_has_a_public_link():
    with_pdf = {"kind": "rx_voice_note", "payload": json.dumps({"pdf_url": "https://x/p.pdf"})}
    without = {"kind": "rx_voice_note", "payload": json.dumps({"pdf_url": None})}
    assert outbox.steps_for(with_pdf) == ("document", "voice")
    assert outbox.steps_for(without) == ("greeting", "voice", "medicines", "closing")


def test_voice_follows_the_patient_language():
    assert tts.voice_for("te-IN") == "te-IN-ShrutiNeural"
    assert tts.voice_for("hi-IN") == "hi-IN-SwaraNeural"
    assert tts.voice_for("kn") == "en-IN-NeerjaNeural"
    assert tts.voice_for(None) == "en-IN-NeerjaNeural"


def test_audio_off_falls_back(monkeypatch):
    monkeypatch.setenv("VOICE_NOTE_AUDIO", "off")
    try:
        tts.speak("Dolo 650", "en-IN")
    except ProviderUnavailable as exc:
        assert "off" in str(exc)
    else:
        raise AssertionError("expected the text fallback")


def test_prescription_payload_carries_the_thank_you(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://clinic.example.org")
    pid = client.post(
        "/api/patients/register", json={"phone": "9812300201", "name": "Meena"}
    ).json()["patient"]["id"]
    client.post(f"/api/patients/{pid}/consent", json={"yes": True})
    vid = client.post(f"/api/patients/{pid}/queue").json()["id"]
    client.post(f"/api/visits/{vid}/start")
    client.post(
        f"/api/visits/{vid}/lines", json={"speaker": "Doctor", "text": "Dolo 650 subah paanch din"}
    )
    client.post(f"/api/visits/{vid}/end")
    client.post(f"/api/visits/{vid}/approve")
    client.post(f"/api/pharmacy/{vid}/give", json={"request_id": f"vn-{vid}"})
    from app.db import session

    with session() as conn:
        payload = json.loads(
            conn.execute(
                "SELECT payload FROM outbox WHERE dedupe_key = ?", (f"rx-{vid}",)
            ).fetchone()[0]
        )
    assert payload["thanks"].startswith("Hi Meena, thank you for visiting ")
    assert payload["thanks"].endswith(" on {when}.")
