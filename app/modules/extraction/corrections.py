"""Doctor's spoken corrections to a draft, turned into structured edits. Rules only, no model.

One correction per sentence:
- replace: "Dolo nahi, Crocin" / "Dolo ki jagah Crocin" / "Dolo ko Crocin kar do"
- set:     "Azithral teen din" / "Pan subah khali pet"
- remove:  "Cetzine hata do" / "Cetzine nahi chahiye"
- add:     "ORS bhi do, teeno time teen din"
Anything else is "samjha nahi, dobara boliye". Nothing here writes to the database; the visits
module shows these edits to the doctor and applies them only when the doctor says so.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from app.modules.extraction import dose as dose_parser
from app.modules.extraction.rules import STOP, mentions
from app.modules.shelf.interfaces import Match, normalise

NOT_UNDERSTOOD = 'Didn\'t catch that. Try again, for example "Dolo nahi, Crocin".'

# Between two names: the first is wrong, the second is right.
_REPLACE = re.compile(r"\b(nahi|nahin|nai|mat|jagah|badle|bajaye|bajay|instead|hata ke|hatake)\b")
# "Dolo ko Crocin kar do": "ko" between the names, "kar do" after.
_KO_KAR = re.compile(r"\bko\b")
_KAR = re.compile(r"\b(kar do|kar dijiye|karo|kar dena)\b")
_REMOVE = re.compile(
    r"\b(hata do|hatao|hata dijiye|hata dena|nikal do|nikalo|nahi chahiye|nahin chahiye|"
    r"band karo|band kar do|mat do|mat dena|nahi dena|remove|cancel)\b"
)
_ADD = re.compile(
    r"\b(bhi do|bhi de do|bhi dena|bhi dijiye|bhi likho|bhi likh do|add karo|add kar do|add|"
    r"aur do|aur dena|bhi)\b"
)


@dataclass
class Plan:
    ops: list[dict] = field(default_factory=list)
    message: str | None = None


def _fields(text: str) -> dict:
    d = dose_parser.parse(text)
    return {k: v for k, v in (("dose", d.dose), ("timing", d.timing), ("days", d.days)) if v}


def _row_for(heard: str, rows: list[dict], match: Callable[[str], Match]) -> list[dict]:
    """Rows on the draft this name points at. More than one means the doctor must be clearer."""
    m = match(heard)
    ids = {m.medicine_id} if m.medicine_id else {o["medicine_id"] for o in m.options}
    by_id = [r for r in rows if r.get("medicine_id") and r["medicine_id"] in ids]
    if by_id:
        return by_id
    h = normalise(heard)
    return [
        r
        for r in rows
        if h and any(normalise(x or "").startswith(h) for x in (r.get("brand"), r.get("heard")))
    ]


def _name(row: dict) -> str:
    return row.get("brand") or row.get("heard") or "?"


def parse(text: str, rows: list[dict], match: Callable[[str], Match]) -> Plan:
    toks = normalise(text).split()
    spans = mentions(text, match)
    if not toks:
        return Plan(message=NOT_UNDERSTOOD)

    def words(a: int, b: int) -> str:
        return " ".join(toks[a:b])

    def one_row(heard: str) -> tuple[dict | None, str | None]:
        found = _row_for(heard, rows, match)
        if len(found) > 1:
            names = ", ".join(_name(r) for r in found)
            return None, f'"{heard}" matches two medicines ({names}). Say the full name.'
        return (found[0], None) if found else (None, None)

    # Replace with a second name: "Dolo nahi, Crocin teeno time"
    if len(spans) >= 2:
        (_, e1, h1, _), (s2, e2, h2, _) = spans[0], spans[1]
        between = words(e1, s2)
        if _REPLACE.search(between) or (_KO_KAR.search(between) and _KAR.search(words(e2, None))):
            row, err = one_row(h1)
            if err:
                return Plan(message=err)
            if not row:
                return Plan(message=f"{h1.title()} is not on this parchi.")
            op = {"op": "replace", "item_id": row["id"], "heard": h2.title()}
            return Plan([op | _fields(words(e2, None))])

    if not spans:
        return Plan(message=NOT_UNDERSTOOD)

    start, end, heard, _ = spans[0]
    rest = words(end, None)
    row, err = one_row(heard)
    if err:
        return Plan(message=err)

    # Remove: "Cetzine hata do", "Cetzine nahi chahiye"
    if _REMOVE.search(rest):
        if not row:
            return Plan(message=f"{heard.title()} is not on this parchi.")
        return Plan([{"op": "remove", "item_id": row["id"]}])

    # Replace with a name the shelf does not know: "Dolo nahi Augmentin"
    lead = re.match(r"(nahi|nahin|nai|ki jagah|ke badle)\s+(.+)", rest)
    if row and lead:
        tail = [t for t in lead.group(2).split() if t not in STOP]
        name = []
        for t in tail:
            if _fields(t) or t in ("subah", "shaam", "raat", "din", "dopahar"):
                break
            name.append(t)
        if name:
            op = {"op": "replace", "item_id": row["id"], "heard": " ".join(name).title()}
            return Plan([op | _fields(lead.group(2))])

    # Add: "ORS bhi do, teeno time teen din"
    if not row:
        if _ADD.search(rest):
            return Plan([{"op": "add", "heard": heard.title()} | _fields(rest)])
        name = heard.title()
        return Plan(message=f'{name} is not on this parchi. To add it, say "{name} bhi do".')

    # Set fields on an existing row: "Azithral teen din"
    changes = _fields(rest)
    if changes:
        return Plan([{"op": "set", "item_id": row["id"]} | changes])
    return Plan(message=NOT_UNDERSTOOD)
