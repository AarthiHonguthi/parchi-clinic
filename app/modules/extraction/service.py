"""Transcript to a checked draft. AI understands, code decides, the doctor approves."""

import json
import math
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

SYSTEM = """Turn a doctor-patient talk from a small Indian clinic into JSON. It is Hindi-English,
or English (sometimes translated by a speech model from Telugu or Kannada, so wording can be rough).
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
"subah shaam" = 1-0-1, "teeno time" = 1-1-1, "raat ko ek" = 0-0-1, "paanch din" = 5.
"day and night" = 1-0-1, "three times" = 1-1-1, "after meals" or "after lunch" = after food,
"use for three days" = 3. "Come back after 3 days" is a follow-up, not days."""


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
    amount: float | None = None,
    unit: str | None = None,
) -> tuple[str, str | None, int | None]:
    """Status, flag and quantity for one row. Safety rules live here, not in a model.

    Quantity is what leaves the shelf: tablets (doses x days x tablets per dose), or one bottle
    for a syrup. A syrup with no ml per dose is flagged, never guessed."""
    qty = dose_parser.quantity(dose, days)
    if qty and unit == "tab" and amount:
        qty = math.ceil(qty * amount)
    if medicine_id is None:
        if match_status == "yellow":
            return "yellow", "Confirm medicine", qty
        return "red", "Not on shelf", qty
    med = shelf.medicine(conn, medicine_id)
    liquid = bool(med and med.get("form") == "syrup")
    if liquid:
        qty = 1 if qty else None  # one bottle covers a course; doses are spoonfuls, not bottles
    stock = shelf.stock_by_medicine(conn).get(medicine_id, {"usable": 0, "expired": 0})
    if stock["usable"] <= 0 and stock["expired"] > 0:
        return "red", "Expired, do not give", qty
    missing = [name for name, val in (("dose", dose), ("days", days)) if not val]
    if liquid and not amount:
        missing.append("ml per dose")
    if missing:
        return "yellow", f"Missing {' and '.join(missing)}", qty
    if stock["usable"] <= 0:
        # On the shelf list but none left (or newly added): the same as "rest pending", all of it.
        return "green", "None in stock, to be ordered", qty
    if qty and qty > stock["usable"]:
        return "green", f"Only {stock['usable']} in stock, rest pending", qty
    return "green", None, qty


def _plain_name(heard: str) -> str:
    return re.sub(r"\b\d+\s?(mg|ml|g)?\b", "", shelf.normalise(heard)).strip()


def missed_items(model: list[RawItem], by_rules: list[RawItem], match) -> list[RawItem]:
    """Rule-parser rows the model did not already list. "Paracetamol" is the same row as the
    model's "paracetamol 500": same shelf medicine, same name without the strength, or a shared
    shelf option all count as already listed."""
    ids: set[int] = set()
    names: set[str] = set()
    for i in model:
        m = match(i.heard)
        ids.update(o["medicine_id"] for o in m.options)
        if m.medicine_id:
            ids.add(m.medicine_id)
        names.add(_plain_name(i.heard))
    out = []
    for i in by_rules:
        m = match(i.heard)
        mine = {m.medicine_id} if m.medicine_id else {o["medicine_id"] for o in m.options}
        if mine & ids or _plain_name(i.heard) in names:
            continue
        out.append(i)
    return out


def build(conn: sqlite3.Connection, lines: list[dict]) -> tuple[dict, str, str]:
    """Returns (draft, provider, raw_json). Lines are updated in place with corrected speakers."""
    by_rules = rules.extract([dict(ln) for ln in lines], shelf.name_matcher(conn))
    try:
        raw = _llm(lines, shelf.names_for_hint(conn), shelf.name_matcher(conn))
        provider = "groq"
        # The model sometimes skips a medicine the doctor clearly said (seen live: "sets in",
        # "Azee thral"). Anything the shelf matcher finds in the doctor's lines that the model
        # missed is added; the doctor still verifies every row before approving.
        missed = missed_items(raw.items, by_rules.items, shelf.name_matcher(conn))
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
        ml = dose_parser.amount_ml(it.evidence or it.heard or "")
        status, flag, qty = check(
            conn,
            medicine_id,
            it.dose,
            it.days,
            "red" if it.outside else m.status,
            ml,
            "ml" if ml else None,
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
                "amount": ml,
                "unit": "ml" if ml else None,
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
