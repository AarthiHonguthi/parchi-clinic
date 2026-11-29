"""No-key extraction: find shelf medicines in each line, then read the dose from the same words.

Works without any AI. It only knows the shelf plus a short list of common outside brands,
so an unknown brand the doctor says is missed here (the LLM path catches it).
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from app.modules.extraction import dose as dose_parser
from app.modules.shelf.interfaces import Match, normalise

# Common brands a patient may mention that a small shelf often won't have.
OUTSIDE_BRANDS = {
    "combiflam",
    "saridon",
    "disprin",
    "meftal",
    "digene",
    "benadryl",
    "allegra",
    "augmentin",
    "calpol",
    "vicks",
    "zincovit",
    "becosules",
    "sinarest",
    "okacet",
    "brufen",
}

STOP = {
    "ek",
    "do",
    "teen",
    "char",
    "chaar",
    "paanch",
    "din",
    "days",
    "day",
    "subah",
    "shaam",
    "sham",
    "raat",
    "dopahar",
    "ko",
    "ke",
    "ki",
    "ka",
    "se",
    "aur",
    "bhi",
    "le",
    "lena",
    "lo",
    "lijiye",
    "hai",
    "hain",
    "tha",
    "thi",
    "baad",
    "pehle",
    "khane",
    "khana",
    "khali",
    "pet",
    "mein",
    "main",
    "ye",
    "yeh",
    "wo",
    "woh",
    "aap",
    "aapko",
    "and",
    "the",
    "for",
    "after",
    "before",
    "food",
    "tablet",
    "goli",
    "time",
    "baar",
    "nahi",
    "haan",
    "ji",
    "sahab",
    "doctor",
    "dawai",
    "medicine",
}


@dataclass
class RawItem:
    heard: str
    line: int
    dose: str | None
    timing: str | None
    days: int | None
    outside: bool = False  # a known brand that is not on this shelf
    doubt: str | None = None  # two readings disagree: the doctor must look
    evidence: str | None = None  # the words actually heard for this medicine


@dataclass
class RawDraft:
    items: list[RawItem] = field(default_factory=list)
    patient_mentioned: list[str] = field(default_factory=list)
    complaints: str | None = None
    findings: str | None = None
    diagnosis: str | None = None


def mentions(text: str, match: Callable[[str], Match]) -> list[tuple[int, int, str, bool]]:
    """Spans (start, end, heard, outside) of medicine names in a line, left to right."""
    toks = normalise(text).split()
    found: list[tuple[int, int, float, str, bool]] = []
    for i in range(len(toks)):
        if toks[i] in OUTSIDE_BRANDS:
            found.append((i, i + 1, 200.0, toks[i], True))
            continue
        for n in (3, 2, 1):
            span = toks[i : i + n]
            if len(span) < n or span[0] in STOP or span[0].isdigit() or span[-1] in STOP:
                continue
            if any(t in STOP for t in span) and n > 1:
                continue
            heard = " ".join(span)
            m = match(heard)
            accept = m.status == "green" or (m.status == "yellow" and m.method in ("exact", "salt"))
            if accept:
                found.append((i, i + n, m.score + 6 * n, heard, False))
    chosen: list[tuple[int, int, str, bool]] = []
    taken: set[int] = set()
    for start, end, _score, heard, outside in sorted(found, key=lambda f: (-f[2], f[0])):
        if taken.isdisjoint(range(start, end)):
            chosen.append((start, end, heard, outside))
            taken.update(range(start, end))
    return sorted(chosen)


DOSE_CRITICAL = {
    "subah",
    "shaam",
    "raat",
    "dopahar",
    "teeno",
    "din",
    "hafte",
    "hafta",
    "teen",
    "chaar",
    "paanch",
    "chhe",
    "saat",
    "aath",
    "das",
}


def repair_note(changed: list[tuple[str, str]], said: str = "", fixed: str = "") -> str | None:
    """Flag a repair only when it changed the dose or the days that were read."""
    changed = [(a, b) for a, b in changed if b in DOSE_CRITICAL]
    if not changed:
        return None
    before, after = dose_parser.parse(said), dose_parser.parse(fixed)
    if said and (before.dose, before.days) == (after.dose, after.days):
        return None
    pairs = ", ".join(f'"{a}" as "{b}"' for a, b in changed[:2])
    return f"Check dose: read {pairs}"


def extract(lines: list[dict], match: Callable[[str], Match]) -> RawDraft:
    draft = RawDraft()
    complaints: list[str] = []
    findings: list[str] = []
    for idx, line in enumerate(lines):
        if line.get("unclear"):
            continue
        text = line.get("text", "")
        toks = normalise(text).split()
        spans = mentions(text, match)
        if line.get("speaker") == "Patient":
            draft.patient_mentioned += [h.title() for _, _, h, _ in spans]
            complaints.append(text.strip())
            continue
        findings += re.findall(
            r"(?:temperature|temp|bp|sugar|pulse)\s*(?:hai\s*)?[\d/.]+", text.lower()
        )
        for k, (start, _end, heard, outside) in enumerate(spans):
            stop = spans[k + 1][0] if k + 1 < len(spans) else len(toks)
            said = " ".join(toks[start:stop])
            fixed, changed = dose_parser.repair(said)
            d = dose_parser.parse(fixed)
            doubt = repair_note(changed, said, fixed) or (
                "Check dose: a word after it was unclear" if dose_parser.uncertain(fixed) else None
            )
            draft.items.append(
                RawItem(
                    heard.title(),
                    idx,
                    d.dose,
                    d.timing,
                    d.days,
                    outside,
                    doubt=doubt,
                    evidence=said,
                )
            )
    draft.complaints = "; ".join(complaints[:2])[:200] or None
    draft.findings = ", ".join(findings) or None
    return draft


# Who said a line, from the words alone (Whisper gives no speaker separation).
# The LLM re-labels the whole conversation at "End visit"; the doctor can tap a line to flip it.
DOCTOR_CUES = re.compile(
    r"\b(bataiye|batao|kya hua|kab se|kitne din se|dikhaiye|muh kholiye|saans lijiye|"
    r"temperature|temp|bp|pulse|sugar|le lena|le lijiye|lijiye|lena|khaiye|"
    r"tablet|goli|syrup|test|report|dobara aana|aaram karna|paani piyo|garare)\b"
)
PATIENT_CUES = re.compile(
    r"\b(mujhe|mera|meri|mere|main|hum|doctor sahab|doctor saab|daaktar|dard|bukhar hai|"
    r"khansi|ulti|chakkar|raha tha|rahi thi|raha hoon|rahi hoon|ho raha|ho rahi|nahi mila|"
    r"kal se|subah se|raat se|thak)\b"
)


def doctor_score(text: str, match: Callable[[str], Match]) -> int:
    """Positive: sounds like the doctor. Negative: sounds like the patient."""
    t = " " + normalise(text) + " "
    doctor = len(DOCTOR_CUES.findall(t))
    patient = len(PATIENT_CUES.findall(t))
    d = dose_parser.parse(text)
    if d.dose or d.days or d.timing:
        doctor += 2
    if patient == 0 and any(not outside for _s, _e, _h, outside in mentions(text, match)):
        doctor += 1
    return doctor - patient


def guess_speaker(text: str, previous: str | None, match: Callable[[str], Match]) -> str:
    score = doctor_score(text, match)
    if score > 0:
        return "Doctor"
    if score < 0:
        return "Patient"
    # No clear cue: assume the same person is still talking. Guessing a switch split a single
    # speaker into Doctor/Patient/Doctor (seen live).
    return previous or "Doctor"
