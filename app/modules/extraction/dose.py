"""Spoken dose, timing and days to a standard form. Missing stays None; we never fill a gap."""

import re
from dataclasses import dataclass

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


def _days(t: str) -> int | None:
    for m in re.finditer(r"([a-z]+|\d+)\s+(din|dino|days?|hafte|hafta|weeks?)\b", t):
        n = number(m.group(1))
        if n:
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
