"""Group transcript lines by voice, then name each voice Doctor or Patient from what it said.

Pure Python, no I/O. Voiceprints come from app/providers/voice.py (pyannote). Lines without a
voiceprint (typed lines, unclear audio) keep their word-based label.
"""

import math
from collections.abc import Callable

from app.modules.extraction import rules
from app.modules.shelf.interfaces import Match

SAME_VOICE = 0.45  # cosine similarity above which two clips are treated as the same person


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def cluster(prints: list[list[float]], threshold: float = SAME_VOICE) -> list[int]:
    """Average-linkage grouping. Returns a group number per voiceprint; groups = people heard."""
    groups: list[list[int]] = [[i] for i in range(len(prints))]

    def link(g1: list[int], g2: list[int]) -> float:
        return sum(cosine(prints[a], prints[b]) for a in g1 for b in g2) / (len(g1) * len(g2))

    while len(groups) > 1:
        best, pair = -1.0, (0, 0)
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                s = link(groups[i], groups[j])
                if s > best:
                    best, pair = s, (i, j)
        if best < threshold:
            break
        i, j = pair
        groups[i] += groups.pop(j)
    label = [0] * len(prints)
    for g, members in enumerate(groups):
        for m in members:
            label[m] = g
    return label


def live_label(earlier: list[dict], vp: list[float], word_guess: str) -> str:
    """Label a new line from its voice while recording.

    Same voice as an earlier line: same label. A voice not heard before: the role nobody has
    yet, so a second person never gets the first person's label. First voice: the word guess.
    """
    heard = [ln for ln in earlier if ln.get("vp") and not ln.get("unclear")]
    if not heard:
        return word_guess
    best = max(heard, key=lambda ln: cosine(ln["vp"], vp))
    if cosine(best["vp"], vp) >= SAME_VOICE:
        return best["speaker"]
    used = {ln["speaker"] for ln in heard}
    if len(used) == 1:
        return "Patient" if "Doctor" in used else "Doctor"
    return word_guess


def assign(lines: list[dict], match: Callable[[str], Match]) -> int:
    """Relabel lines that carry a voiceprint ("vp"). Returns how many voices were heard.

    The voice whose lines sound most like a doctor (questions, medicines, doses) is the Doctor;
    every other voice is on the patient's side. Voiceprints are removed from the lines afterwards.
    """
    idx = [i for i, ln in enumerate(lines) if ln.get("vp") and not ln.get("unclear")]
    if len(idx) < 2:
        for ln in lines:
            ln.pop("vp", None)
        return len(idx)
    groups = cluster([lines[i]["vp"] for i in idx])
    score: dict[int, int] = {}
    for g, i in zip(groups, idx, strict=True):
        score[g] = score.get(g, 0) + rules.doctor_score(lines[i]["text"], match)
    doctor = max(score, key=lambda g: score[g])
    for g, i in zip(groups, idx, strict=True):
        lines[i]["speaker"] = "Doctor" if g == doctor else "Patient"
        lines[i]["voice"] = g + 1  # a hint for the AI, which reads the whole conversation
    for ln in lines:
        ln.pop("vp", None)  # voiceprints are biometric data: dropped once the visit is labelled
    return len(set(groups))
