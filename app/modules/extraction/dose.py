"""Spoken dose, timing and days to a standard form. Missing stays None; we never fill a gap."""

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from app.modules.extraction.words import DOSE_PHRASES, PERIODS, TIMINGS, number


@dataclass(frozen=True)
class Dose:
    dose: str | None
    timing: str | None
    days: int | None


def parse(text: str) -> Dose:
    t = " " + text.lower().replace(",", " ") + " "
    return Dose(dose=_dose(t), timing=_timing(t), days=_days(t))


def _dose(t: str) -> str | None:
    for code, pattern in DOSE_PHRASES:
        if re.search(rf"(?<![a-z0-9-])(?:{pattern})(?![a-z0-9-])", t):
            return code
    return None


def _timing(t: str) -> str | None:
    for code, pattern in TIMINGS:
        if re.search(pattern, t):
            return code
    return None


# A course longer than this is a strength ("paracetamol 500 day and night"), not days.
MAX_DAYS = 90


def _days(t: str) -> int | None:
    for m in re.finditer(r"([a-z]+|\d+)\s+(din|dino|days?|hafte|hafta|weeks?)\b", t):
        if m.group(2) == "day" and re.match(r"\s+(and |aur )?(night|raat)", t[m.end() :]):
            continue  # "day and night" is when to take it, not how long
        n = number(m.group(1))
        if n and n * PERIODS[m.group(2)] <= MAX_DAYS:
            return n * PERIODS[m.group(2)]
    if re.search(r"\b(ek )?hafta\b|\bone week\b", t):
        return 7
    return None


def slots_per_day(dose: str | None) -> int | None:
    if not dose:
        return None
    if dose == "SOS":
        return 1  # at most once a day, so the packet has enough for the course
    return sum(int(x) for x in dose.split("-"))


def quantity(dose: str | None, days: int | None) -> int | None:
    per_day = slots_per_day(dose)
    return per_day * days if per_day and days else None


SLOT_WORDS = {"subah", "shaam", "sham", "raat", "dopahar", "morning", "night", "afternoon"}
KNOWN_AFTER_SLOT = {
    "shaam",
    "sham",
    "raat",
    "dopahar",
    "aur",
    "ko",
    "mein",
    "me",
    "ek",
    "do",
    "teen",
    "char",
    "chaar",
    "paanch",
    "panch",
    "khane",
    "khaane",
    "khana",
    "khali",
    "khaali",
    "sone",
    "ke",
    "se",
    "pehle",
    "baad",
    "din",
    "days",
    "day",
    "lena",
    "lijiye",
    "le",
    "bhi",
    "tak",
    "and",
    "after",
    "before",
    "food",
    "night",
    "evening",
    "one",
    "two",
    "three",
    "five",
    "tablet",
    "goli",
}


def uncertain(text: str) -> bool:
    """A one-slot dose next to an unknown word was probably misheard.

    "subah jam" (Whisper's take on "subah shaam") reads as 1-0-0 with full confidence; this
    catches it so the row is never shown green.
    """
    d = parse(text)
    if d.dose not in ("1-0-0", "0-1-0", "0-0-1"):
        return False
    toks = re.findall(r"[a-z0-9]+", text.lower())
    for i, tok in enumerate(toks[:-1]):
        nxt = toks[i + 1]
        if tok in SLOT_WORDS and not nxt.isdigit() and nxt not in KNOWN_AFTER_SLOT:
            return True
    return False


# Dose words Whisper often gets slightly wrong ("subha", "khanne", "teem din"). Only used on the
# words right after a medicine name, and every repair is shown to the doctor.
DOSE_VOCAB = [
    "subah",
    "shaam",
    "raat",
    "dopahar",
    "teeno",
    "time",
    "baar",
    "khane",
    "baad",
    "pehle",
    "khali",
    "pet",
    "sone",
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
    "sirf",
    "zaroorat",
]
_KEEP = set(DOSE_VOCAB) | {
    "ek",
    "do",
    "ko",
    "ke",
    "ki",
    "se",
    "aur",
    "mein",
    "me",
    "bhi",
    "le",
    "lena",
    "lijiye",
    "dena",
    "dijiye",
    "hai",
    "hain",
    "tha",
    "nahi",
    "haan",
    "khaane",
    "khana",
    "sham",
    "char",
    "panch",
    "dino",
    "days",
    "day",
    "and",
    "after",
    "before",
    "food",
    "night",
    "morning",
}


def repair(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Fix near-miss dose words. Returns the fixed text and what was changed."""
    toks = re.findall(r"[a-z0-9]+|[^a-z0-9]+", text.lower())
    changes: list[tuple[str, str]] = []
    out = []
    prev = ""
    for tok in toks:
        if not re.fullmatch(r"[a-z]+", tok) or tok in _KEEP or len(tok) < 3:
            out.append(tok)
            if tok.strip():
                prev = tok
            continue
        new = None
        if prev == "subah" and re.fullmatch(r"[a-z]{1,3}a+m", tok):
            new = "shaam"  # "subah jam", "subah sam": the evening dose
        else:
            best = max(DOSE_VOCAB, key=lambda v: fuzz.ratio(tok, v))
            if fuzz.ratio(tok, best) >= 75:
                new = best
        if new and new != tok:
            changes.append((tok, new))
            out.append(new)
            prev = new
        else:
            out.append(tok)
            prev = tok
    return "".join(out), changes


_ML = re.compile(r"(\d+(?:\.\d+)?)\s*(?:ml|m\.l\.?|mili|milli|ml\.)(?![a-z])")
_ML_WORDS = re.compile(r"\b([a-z]+)\s+(?:ml|mili|milli)\b")


def amount_ml(text: str) -> float | None:
    """Spoken amount per dose of a liquid: "10 ml", "paanch ml", "2.5 ml". None if not said."""
    t = text.lower()
    m = _ML.search(t)
    if m:
        return float(m.group(1))
    w = _ML_WORDS.search(t)
    if w and number(w.group(1)):
        return float(number(w.group(1)))
    return None
