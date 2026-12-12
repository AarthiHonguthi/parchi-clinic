"""The Hindi voice reads Devanagari, so 'safed' is said as सफ़ेद, not 'say-fed'."""

import re

from app.modules.extraction import words
from app.modules.reminders import lines
from app.providers import hindi_voice


def _texts(x, out):
    if isinstance(x, str):
        out.append(x)
    elif isinstance(x, dict):
        for v in x.values():
            _texts(v, out)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _texts(v, out)
    return out


def test_every_hindi_template_word_has_a_devanagari_spelling():
    texts: list[str] = []
    for table in (words.SLOTS_RO, words.TIMING_RO, words.FORM_RO, words.NUMBER_RO):
        _texts(table, texts)
    pack = words.PATIENT_PACKS["hi"]
    _texts({k: v for k, v in pack.items() if isinstance(v, str) and k != "voice_lang"}, texts)
    _texts([lines.LINES["hi"], lines.SLOTS["hi"]], texts)
    found = {
        t.lower() for s in texts for t in re.findall(r"[A-Za-z]+", re.sub(r"\{[^}]*\}", " ", s))
    }
    missing = sorted(found - set(hindi_voice.WORDS) - hindi_voice.KEEP_ENGLISH)
    assert not missing, f"add these to app/providers/hindi_voice.py: {missing}"


def test_brand_names_stay_english_and_hindi_words_turn_devanagari():
    said = hindi_voice.spoken("Ye safed goli, Cetzine 10, khane ke baad. Shalini ji, clinic.")
    assert said == "ये सफ़ेद गोली, Cetzine 10, खाने के बाद. Shalini जी, clinic."
