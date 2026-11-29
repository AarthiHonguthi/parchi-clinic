"""Transcript to a checked draft. AI understands, code decides, the doctor approves."""

import json
import re
import sqlite3
from dataclasses import asdict

from rapidfuzz import fuzz

from app.modules.extraction import dose as dose_parser
from app.modules.extraction import rules
from app.modules.extraction.rules import RawDraft, RawItem
from app.modules.shelf import interfaces as shelf
from app.providers import groq
from app.providers.base import ProviderUnavailable

TIMING_CODES = {"after food", "before food", "empty stomach", "at bedtime"}
DOSE_RE = re.compile(r"^([01]-[01]-[01]|SOS)$")

SYSTEM = """Turn a Hindi-English doctor-patient talk from a small Indian clinic into JSON.
Lines are numbered, in order. Each has a best guess of who said it ("likely Doctor" or
"likely Patient", from the voice and the words); a "voice N" tag means lines with the same number
came from the same voice. Keep the guess unless the content clearly shows the other person said
it (the doctor asks, examines and prescribes; the patient describes problems and past medicines).
Return exactly:
{"speakers": [{"i": 0, "speaker": "Doctor" or "Patient"}],
 "complaints": string or null, "findings": string or null,
 "diagnosis": string or null (ONLY if the doctor clearly named one),
 "items": [{"heard": the medicine name exactly as spoken, "line": line number,
            "dose": "1-0-1" style or "SOS" or null, "timing": "after food" | "before food" |
            "empty stomach" | "at bedtime" | null, "days": integer or null}],
 "patient_mentioned": [medicine names that only the patient said]}
Rules: list only medicines the DOCTOR prescribes. Never add a medicine that was not said.
Never guess a dose or days: use null when not said.
Do not translate or correct spellings in "heard".
"subah shaam" = 1-0-1, "teeno time" = 1-1-1, "raat ko ek" = 0-0-1, "paanch din" = 5."""


def _own_words(text: str, heard: str, match) -> tuple[str, bool]:
    """The words that belong to one medicine: from its name up to the next medicine's name.

    Returns (segment, shared) where shared is True when the line names more than one medicine.
    """
    toks = shelf.normalise(text).split()
    first = (shelf.normalise(heard).split() or [""])[0]
    if not toks or not first:
        return text, False
    pos = max(range(len(toks)), key=lambda i: fuzz.ratio(first, toks[i]))
    starts = sorted({s for s, _e, _h, _o in rules.mentions(text, match)} | {pos})
    others = [s for s in starts if s != pos]
    nxt = next((s for s in starts if s > pos), len(toks))
    return " ".join(toks[pos:nxt]), bool(others)


def _llm(lines: list[dict], hint: list[str], match) -> RawDraft:
    numbered = "\n".join(
        f"{i}. [likely {ln.get('speaker', 'Doctor')}"
        f"{', voice ' + str(ln['voice']) if ln.get('voice') else ''}] {ln.get('text', '')}"
        for i, ln in enumerate(lines)
        if not ln.get("unclear")
    )
    out = groq.chat_json(
        SYSTEM,
        f"Medicines on this clinic's shelf (for spelling only): {', '.join(hint)}\n\n{numbered}",
    )
    speakers = {
        s.get("i"): s.get("speaker") for s in out.get("speakers") or [] if isinstance(s, dict)
    }
    for i, ln in enumerate(lines):
        if speakers.get(i) in ("Doctor", "Patient"):
            ln["speaker"] = speakers[i]
    draft = RawDraft(
        complaints=out.get("complaints"),
        findings=out.get("findings"),
        diagnosis=out.get("diagnosis"),
        patient_mentioned=[str(p) for p in out.get("patient_mentioned") or []],
    )
    doctor_text = [
        shelf.normalise(ln["text"])
        for ln in lines
        if ln.get("speaker") != "Patient" and not ln.get("unclear")
    ]
    for it in out.get("items") or []:
        heard = str(it.get("heard") or "").strip()
        # Guard: the model may not add a medicine the doctor never said.
        if not heard or not any(
            fuzz.partial_ratio(shelf.normalise(heard), t) >= 80 for t in doctor_text
        ):
            continue
        line = (
            it.get("line")
            if isinstance(it.get("line"), int) and 0 <= it["line"] < len(lines)
            else None
        )
        if line is None:
            said, shared = "", False
        else:
            said, shared = _own_words(lines[line]["text"], heard, match)
        # Words actually spoken after this medicine's name win. When one sentence names several
        # medicines, never take the model's value: it can borrow the neighbour's dose (seen live).
        fixed, changed = dose_parser.repair(said)
        spoken = dose_parser.parse(fixed)
        llm_dose = (
            it.get("dose")
            if isinstance(it.get("dose"), str) and DOSE_RE.match(it["dose"])
            else None
        )
        llm_timing = it.get("timing") if it.get("timing") in TIMING_CODES else None
        llm_days = (
            it.get("days") if isinstance(it.get("days"), int) and 0 < it["days"] <= 365 else None
        )
        dose = spoken.dose or (None if shared else llm_dose)
        timing = spoken.timing or (None if shared else llm_timing)
        days = spoken.days or (None if shared else llm_days)
        # Misheard words can give a confident wrong dose ("subah shaam" heard as "subah jam"
        # reads as 1-0-0). If the two readings disagree, never show it as green.
        doubts = [
            name
            for name, a, b in (("dose", spoken.dose, llm_dose), ("days", spoken.days, llm_days))
            if a and b and a != b
        ]
        doubt = f"Check {' and '.join(doubts)}: heard two ways" if doubts else None
        doubt = doubt or rules.repair_note(changed, said, fixed)
        if not doubt and dose_parser.uncertain(fixed):
            doubt = "Check dose: a word after it was unclear"
        draft.items.append(
            RawItem(heard, line or 0, dose, timing, days, doubt=doubt, evidence=said or None)
        )
    return draft


def check(
    conn: sqlite3.Connection,
    medicine_id: int | None,
    dose: str | None,
    days: int | None,
    match_status: str = "green",
) -> tuple[str, str | None, int | None]:
    """Status, flag and quantity for one row. Safety rules live here, not in a model."""
    qty = dose_parser.quantity(dose, days)
    if medicine_id is None:
        if match_status == "yellow":
            return "yellow", "Confirm medicine", qty
        return "red", "Stock mein nahi hai (not on shelf)", qty
    stock = shelf.stock_by_medicine(conn).get(medicine_id, {"usable": 0, "expired": 0})
    if stock["usable"] <= 0:
        reason = "Expired, do not give" if stock["expired"] > 0 else "Stock khatam (out of stock)"
        return "red", reason, qty
    missing = [name for name, val in (("dose", dose), ("days", days)) if not val]
    if missing:
        return "yellow", f"Missing {' and '.join(missing)}", qty
    if qty and qty > stock["usable"]:
        return "green", f"Only {stock['usable']} in stock, rest pending", qty
    return "green", None, qty


def build(conn: sqlite3.Connection, lines: list[dict]) -> tuple[dict, str, str]:
    """Returns (draft, provider, raw_json). Lines are updated in place with corrected speakers."""
    by_rules = rules.extract([dict(ln) for ln in lines], shelf.name_matcher(conn))
    try:
        raw = _llm(lines, shelf.names_for_hint(conn), shelf.name_matcher(conn))
        provider = "groq"
        # The model sometimes skips a medicine the doctor clearly said (seen live: "sets in",
        # "Azee thral"). Anything the shelf matcher finds in the doctor's lines that the model
        # missed is added; the doctor still verifies every row before approving.
        match = shelf.name_matcher(conn)
        have = {match(i.heard).medicine_id or shelf.normalise(i.heard) for i in raw.items}
        missed = [
            i
            for i in by_rules.items
            if (match(i.heard).medicine_id or shelf.normalise(i.heard)) not in have
        ]
        if missed:
            raw.items += missed
            added = {shelf.normalise(i.heard) for i in missed}
            raw.patient_mentioned = [
                p for p in raw.patient_mentioned if shelf.normalise(p) not in added
            ]
            provider = "groq+rules"
        for name in by_rules.patient_mentioned:
            if name not in raw.patient_mentioned:
                raw.patient_mentioned.append(name)
    except ProviderUnavailable:
        raw = by_rules
        provider = "rules"
    match = shelf.name_matcher(conn)
    items = []
    for it in raw.items:
        m = match(it.heard)
        medicine_id = None if it.outside else m.medicine_id
        status, flag, qty = check(
            conn, medicine_id, it.dose, it.days, "red" if it.outside else m.status
        )
        if it.doubt and status == "green":
            status, flag = "yellow", it.doubt
        items.append(
            {
                "heard": it.heard,
                "evidence": it.evidence,
                "medicine_id": medicine_id,
                "status": status,
                "flag_reason": flag,
                "confidence": m.score / 100,
                "options": [] if it.outside else m.options,
                "dose": it.dose,
                "timing": it.timing,
                "days": it.days,
                "qty": qty,
            }
        )
    draft = {
        "complaints": raw.complaints,
        "findings": raw.findings,
        "diagnosis": raw.diagnosis,
        "patient_mentioned": sorted(set(raw.patient_mentioned)),
        "items": items,
    }
    return draft, provider, json.dumps(asdict(raw), ensure_ascii=False)
