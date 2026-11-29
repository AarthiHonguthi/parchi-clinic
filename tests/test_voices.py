"""Voice grouping is pure Python, so it is tested with made-up voiceprints. No model needed."""

import json
from pathlib import Path

from app.modules.extraction import voices
from app.modules.shelf.matcher import candidate, match

SEED = json.loads((Path(__file__).parent.parent / "seed" / "shelf.json").read_text("utf-8"))
SHELF = [
    candidate(i, m["brand"], m["salt"], m["aliases"]) for i, m in enumerate(SEED["medicines"], 1)
]
DOC = [1.0, 0.1, 0.0, 0.2]
PAT = [0.0, 0.2, 1.0, 0.1]


def m(heard):
    return match(heard, SHELF)


def near(v, k):
    return [x + 0.05 * k for x in v]


def test_two_voices_are_two_groups():
    assert voices.cluster([near(DOC, 0), near(PAT, 0), near(DOC, 1), near(PAT, 1)]) == [0, 1, 0, 1]


def test_voice_decides_even_when_words_mislead():
    lines = [
        {"speaker": "Doctor", "text": "Haan bataiye kya hua", "vp": near(DOC, 0)},
        {"speaker": "Doctor", "text": "Achha", "vp": near(PAT, 0)},  # words say nothing
        {"speaker": "Patient", "text": "Dolo 650 subah shaam paanch din", "vp": near(DOC, 1)},
        {"speaker": "Patient", "text": "Mujhe bukhar hai", "vp": near(PAT, 1)},
    ]
    heard = voices.assign(lines, m)
    assert heard == 2
    assert [ln["speaker"] for ln in lines] == ["Doctor", "Patient", "Doctor", "Patient"]
    assert all("vp" not in ln for ln in lines)  # voiceprints are deleted after labelling


def test_third_voice_is_counted_and_on_patient_side():
    third = [0.0, 1.0, 0.0, 0.0]
    lines = [
        {"speaker": "Doctor", "text": "Dolo 650 do baar paanch din", "vp": DOC},
        {"speaker": "Patient", "text": "Mujhe dard hai", "vp": PAT},
        {"speaker": "Patient", "text": "Inko kal se bukhar hai", "vp": third},
    ]
    assert voices.assign(lines, m) == 3
    assert [ln["speaker"] for ln in lines] == ["Doctor", "Patient", "Patient"]


def test_without_voiceprints_labels_are_untouched():
    lines = [{"speaker": "Patient", "text": "Mujhe bukhar hai"}]
    assert voices.assign(lines, m) == 0
    assert lines[0]["speaker"] == "Patient"
