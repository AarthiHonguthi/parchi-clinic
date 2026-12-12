"""Sarvam speech-to-text (plan 0014): first choice, Groq second, the page's fallback last.

No network: the form is plain code, the cap and key checks run before any call, and the HTTP
answers are httpx.Response objects handed back in place of the vendor call.
"""

import json

import httpx
import pytest

from app import config
from app.providers import groq, sarvam, speech
from app.providers.base import ProviderUnavailable


@pytest.fixture(autouse=True)
def fresh_guards(monkeypatch):
    for g in (sarvam._stt, groq._stt):
        monkeypatch.setattr(g, "used", 0)
        monkeypatch.setattr(g, "day", None)
        monkeypatch.setattr(g, "failures", 0)
        monkeypatch.setattr(g, "open_until", 0.0)
    monkeypatch.delenv("DAILY_SARVAM_LIMIT", raising=False)


def test_hindi_is_codemix_with_shelf_names_as_key_terms():
    f = sarvam.form(
        "hi",
        ["Dolo 650", " Zifi 200 ", "", "X" * 80]
        + [f"Brand{chr(97 + i % 26)}{chr(97 + i // 26)} 5" for i in range(60)],
    )
    assert f["model"] == "saaras:v4"
    assert f["mode"] == "codemix"
    assert f["language_code"] == "hi-IN"
    terms = json.loads(f["keyterms"])
    assert terms[:2] == ["Dolo 650", "Zifi 200"]
    assert len(terms) == 50 and all(len(t) <= 64 for t in terms)


def test_look_alike_brands_are_not_key_terms():
    terms = sarvam.distinct_terms(["Pan 40", "Pan-D", "Dolo 650", "Montair LC", "PAN 20"])
    assert terms == ["Dolo 650", "Montair LC"]


def test_telugu_and_kannada_translate_english_transcribes():
    assert sarvam.form("te")["mode"] == "translate"
    assert sarvam.form("kn")["language_code"] == "kn-IN"
    en = sarvam.form("en")
    assert en["mode"] == "transcribe" and en["language_code"] == "en-IN"
    assert "keyterms" not in en


def test_no_keys_means_page_fallback(client):
    with pytest.raises(ProviderUnavailable):
        speech.transcribe(b"x" * 2000, "a.webm")
    r = client.get("/api/health").json()
    assert r["keys"]["speech_to_text"] is False
    assert r["speech_provider"] is None


def test_either_key_turns_speech_on(client, monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_test_sarvam_1234")
    r = client.get("/api/health").json()
    assert r["keys"]["speech_to_text"] is True
    assert r["speech_provider"] == "sarvam"
    monkeypatch.delenv("SARVAM_API_KEY")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_groq_1234")
    assert client.get("/api/health").json()["speech_provider"] == "groq"


def test_daily_cap_stops_sarvam_before_any_call(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_test_sarvam_1234")
    monkeypatch.setenv("DAILY_SARVAM_LIMIT", "0")
    with pytest.raises(ProviderUnavailable, match="daily limit"):
        sarvam.transcribe(b"x" * 2000, "a.webm")


def test_default_cap_applies_when_unset(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_test_sarvam_1234")
    monkeypatch.setattr(sarvam._stt, "day", config.today())
    monkeypatch.setattr(sarvam._stt, "used", sarvam.DEFAULT_DAILY_CAP)
    with pytest.raises(ProviderUnavailable, match="daily limit"):
        sarvam.transcribe(b"x" * 2000, "a.webm")


def _answer(status, body):
    def post(url, **kwargs):
        return httpx.Response(status, json=body, request=httpx.Request("POST", url))

    return post


def test_transcript_comes_back(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_test_sarvam_1234")
    monkeypatch.setattr(sarvam.httpx, "post", _answer(200, {"transcript": " Dolo 650 subah "}))
    t = speech.transcribe(b"x" * 2000, "a.webm", terms=["Dolo 650"])
    assert (t.text, t.unclear, t.provider) == ("Dolo 650 subah", False, "sarvam")


def test_over_30_seconds_goes_to_groq_without_pausing_sarvam(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_test_sarvam_1234")
    too_long = {"error": {"message": "Audio duration exceeds the maximum limit of 30 seconds"}}
    monkeypatch.setattr(sarvam.httpx, "post", _answer(400, too_long))
    with pytest.raises(sarvam.TooLong):
        sarvam.transcribe(b"x" * 2000, "a.webm")
    assert sarvam._stt.failures == 0
    # Through the chain: Sarvam refuses, Groq has no key, so the page falls back.
    with pytest.raises(ProviderUnavailable, match="key not set"):
        speech.transcribe(b"x" * 2000, "a.webm")


@pytest.mark.parametrize("status", [402, 403, 429, 503])
def test_sarvam_errors_count_and_fall_through(monkeypatch, status):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_test_sarvam_1234")
    monkeypatch.setattr(sarvam.httpx, "post", _answer(status, {"error": {}}))
    with pytest.raises(ProviderUnavailable):
        speech.transcribe(b"x" * 2000, "a.webm")
    assert sarvam._stt.failures == 1


def _wav(seconds_loud_quiet: list[tuple[float, bool]], rate: int = 16000) -> bytes:
    """A 16-bit mono WAV of loud (a tone) and quiet (silence) stretches."""
    import io
    import math
    import wave
    from array import array

    pcm = array("h")
    for seconds, loud in seconds_loud_quiet:
        n = int(seconds * rate)
        pcm.extend(int(8000 * math.sin(i / 5)) if loud else 0 for i in range(n))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def test_whole_visit_is_cut_under_30_seconds_at_a_pause():
    import io
    import wave

    audio = _wav([(21, True), (1, False), (30, True), (0.5, False), (18, True)])
    pieces, rate = sarvam._pieces(audio)
    lengths = []
    for _, wav in pieces:
        with wave.open(io.BytesIO(wav)) as w:
            lengths.append(w.getnframes() / rate)
    assert all(n <= sarvam.PIECE_SECONDS for n in lengths)
    assert abs(sum(lengths) - 70.5) < 0.01  # nothing lost or doubled
    first_cut = pieces[1][0]
    assert 21 <= first_cut <= 22  # inside the 1-second pause, not mid-tone


def test_uploaded_mp3_goes_to_groq(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_test_sarvam_1234")
    with pytest.raises(sarvam.NotWav):
        sarvam.transcribe_segments(b"ID3" + b"x" * 5000)
    with pytest.raises(ProviderUnavailable, match="key not set"):  # Groq has no key here
        speech.transcribe_segments(b"ID3" + b"x" * 5000, "visit.mp3")


def test_whole_visit_pieces_are_stitched_with_times(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_test_sarvam_1234")
    body = {"transcript": "x", "segments": [{"text": "Dolo 650 do din", "start": 1.0, "end": 3.0}]}
    monkeypatch.setattr(sarvam.httpx, "post", _answer(200, body))
    segs = speech.transcribe_segments(_wav([(40, True)]), "visit.wav")
    assert len(segs) == 2
    assert segs[0]["start"] == 1.0
    assert segs[1]["start"] > 20  # second piece shifted by where it starts


SHELF = ["Dolo 650", "Amoxyclav 625", "Amlokind 5", "Montair LC", "Cetzine 10", "Zifi 200"]


def test_a_comma_list_of_key_terms_is_not_speech():
    dump = "Amoxyclav 625, Amlokind 5, Montair LC 10, Cetzine 10, Dolo 650, Ors 10, Dymatize 50,"
    assert sarvam.is_term_list(dump, SHELF)
    said = "Dolo 650 subah shaam paanch din, Cetzine raat ko teen din, aur paani zyada peena"
    assert not sarvam.is_term_list(said, SHELF)
    assert not sarvam.is_term_list("Dolo 650, Cetzine 10", SHELF)


def test_term_list_answer_becomes_nothing_heard(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_test_sarvam_1234")
    dump = {"transcript": "Amoxyclav 625, Amlokind 5, Montair LC 10, Cetzine 10, Dolo 650"}
    monkeypatch.setattr(sarvam.httpx, "post", _answer(200, dump))
    t = speech.transcribe(b"x" * 2000, "a.webm", terms=SHELF)
    assert (t.text, t.unclear) == ("", True)


def test_silent_clip_is_not_sent(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sk_test_sarvam_1234")

    def no_call(*a, **k):
        raise AssertionError("silence must not be sent")

    monkeypatch.setattr(sarvam.httpx, "post", no_call)
    t = speech.transcribe(_wav([(4, False)]), "a.wav", terms=SHELF)
    assert (t.text, t.unclear) == ("", True)
    assert speech.transcribe_segments(_wav([(30, False)]), "visit.wav") == []


def test_a_block_is_split_into_sentences():
    seg = {"text": "Kya takleef hai?\nTeen din se bukhar hai. Dolo 650 lena।", "start": 0, "end": 9}
    parts = sarvam._sentences(seg)
    assert [p["text"] for p in parts] == [
        "Kya takleef hai?",
        "Teen din se bukhar hai.",
        "Dolo 650 lena।",
    ]
    assert parts[0]["start"] == 0 and abs(parts[-1]["end"] - 9) < 1e-9
