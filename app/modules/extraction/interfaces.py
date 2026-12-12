"""Public surface of the extraction module. Other modules import only from here."""

import sqlite3

from app.modules.extraction import corrections, dose, rules, service, triage, voices, words
from app.modules.shelf import interfaces as shelf

__all__ = [
    "suggest_specialties",
    "assign_voices",
    "live_speaker",
    "parse_correction",
    "guess_speaker",
    "build_draft",
    "check_item",
    "quantity",
    "patient_texts",
    "spoken_phone",
    "voice_note_line",
]


def build_draft(conn: sqlite3.Connection, lines: list[dict]) -> tuple[dict, str, str]:
    """(draft, provider, raw_json). Groq first, rule parser when there is no key or it fails."""
    return service.build(conn, lines)


def check_item(
    conn: sqlite3.Connection,
    medicine_id: int | None,
    dose_code: str | None,
    days: int | None,
    match_status: str = "green",
    amount: float | None = None,
    unit: str | None = None,
) -> tuple[str, str | None, int | None]:
    """(status, flag_reason, qty) for one row after the doctor edits it. With no medicine_id,
    match_status "yellow" means two close shelf options, anything else means not on shelf."""
    return service.check(conn, medicine_id, dose_code, days, match_status, amount, unit)


def parse_correction(conn: sqlite3.Connection, text: str, rows: list[dict]) -> dict:
    """{"ops": [...], "message": str | None} for a spoken correction. Changes nothing."""
    plan = corrections.parse(text, rows, shelf.name_matcher(conn))
    return {"ops": plan.ops, "message": plan.message}


def quantity(dose_code: str | None, days: int | None) -> int | None:
    return dose.quantity(dose_code, days)


def suggest_specialties(problem: str, options: list[str]) -> dict:
    """The patient's problem to specializations from `options`, best first (AI, else keyword
    rules). General Physician is always included. {"specialties": [...], "source": ...}."""
    return triage.suggest(problem, list(options))


def spoken_phone(text: str) -> str | None:
    return words.spoken_phone(text)


def voice_note_line(
    colour: str | None,
    form: str,
    brand: str,
    dose_code: str | None,
    timing: str | None,
    days: int | None,
    amount: float | None = None,
    unit: str | None = None,
    lang: str | None = "hi",
) -> str:
    """Fixed template in the patient's language, filled only with approved fields. Never free
    LLM text."""
    pack = words.patient_pack(lang)
    head = pack["line"].format(
        colour=pack["colours"].get(colour or "", colour or ""),
        form=pack["forms"].get(form, pack["forms"].get("tablet", "")),
    )
    parts = [" ".join(head.split()), brand]
    if amount and unit == "ml":
        parts.append(pack["ml"].format(n=f"{amount:g}"))
    elif amount and amount != 1:
        parts.append(pack["tabs"].format(n=f"{amount:g}"))
    if dose_code:
        parts.append(pack["slots"].get(dose_code, dose_code))
    if timing:
        parts.append(pack["timings"].get(timing, timing))
    if days:
        parts.append(pack["days"](days))
    return ", ".join(parts) + "."


def patient_texts(lang: str | None) -> dict:
    """The fixed patient-facing sentences (greeting, PDF caption, ...) in the patient's language."""
    pack = words.patient_pack(lang)
    return {k: v for k, v in pack.items() if isinstance(v, str)}


def guess_speaker(conn: sqlite3.Connection, text: str, previous: str | None) -> str:
    """'Doctor' or 'Patient' from the words. Live label only; the LLM re-labels at End visit."""
    return rules.guess_speaker(text, previous, shelf.name_matcher(conn))


def assign_voices(conn: sqlite3.Connection, lines: list[dict]) -> int:
    """Group lines by voiceprint, name the voices, drop the voiceprints. Returns voices heard."""
    return voices.assign(lines, shelf.name_matcher(conn))


def live_speaker(
    conn: sqlite3.Connection, earlier: list[dict], text: str, voiceprint: list[float] | None
) -> str:
    """Label while recording: by voice when we have a voiceprint, else from the words."""
    previous = earlier[-1]["speaker"] if earlier else None
    match = shelf.name_matcher(conn)
    guess = rules.guess_speaker(text, previous, match)
    if not voiceprint or abs(rules.doctor_score(text, match)) >= 2:
        # Clear words ("Azithral 500 ek subah teen din") win over the voice: seen live, Whisper
        # merged a patient line and a doctor line into one sentence with the patient's voice.
        return guess
    return voices.live_label(earlier, voiceprint, guess)
