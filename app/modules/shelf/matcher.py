"""Match a medicine name as heard against this clinic's shelf. Pure functions, no I/O.

Order: exact brand or alias, then salt, then sound-alike (phonetic key + edit distance).
A low score, or two medicines that both fit, gives "yellow": the doctor picks, we never guess.
"""

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from app.modules.shelf.translit import to_latin

GREEN_SCORE = 85
YELLOW_SCORE = 65
CLEAR_GAP = 8  # best must beat the next different medicine by this much to be green


@dataclass(frozen=True)
class Candidate:
    medicine_id: int
    brand: str
    names: tuple[str, ...]  # normalised brand, brand without strength, aliases
    salt: str


@dataclass(frozen=True)
class Match:
    medicine_id: int | None
    brand: str | None
    score: float
    status: str  # green | yellow | red
    method: str  # exact | salt | sounds-like | none
    options: list[dict] = field(default_factory=list)


def normalise(text: str) -> str:
    text = to_latin(text).lower().replace("-", " ")
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def strip_strength(name: str) -> str:
    return re.sub(r"\b\d+(\s?(mg|ml|g))?\b", "", name).strip()


_PAIRS = [
    ("ph", "f"),
    ("th", "t"),
    ("kh", "k"),
    ("gh", "g"),
    ("dh", "d"),
    ("bh", "b"),
    ("sh", "s"),
    ("ch", "C"),
    ("ck", "k"),
    ("c", "k"),
    ("q", "k"),
    ("z", "j"),
    ("w", "v"),
    ("x", "ks"),
    ("ee", "i"),
    ("oo", "u"),
    ("y", "i"),
]


def phonetic_key(text: str) -> str:
    """Hinglish sound key: alike-sounding spellings share a key ("azee thral" ~ "azithral")."""
    s = re.sub(r"[^a-z]", "", text.lower())
    if not s:
        return ""
    for a, b in _PAIRS:
        s = s.replace(a, b)
    s = s.lower()
    head, tail = s[0], re.sub(r"[aeiou]", "", s[1:])
    key = head + tail
    return re.sub(r"(.)\1+", r"\1", key)


def candidate(medicine_id: int, brand: str, salt: str, aliases: list[str]) -> Candidate:
    names = {normalise(brand), normalise(strip_strength(brand))}
    names.update(normalise(a) for a in aliases)
    return Candidate(medicine_id, brand, tuple(sorted(n for n in names if n)), normalise(salt))


def _score(heard: str, name: str) -> float:
    plain = fuzz.ratio(heard, name)
    hk, nk = phonetic_key(heard), phonetic_key(name)
    sound = fuzz.ratio(hk, nk) * 0.95 if len(hk) >= 3 and len(nk) >= 3 else 0.0
    return max(plain, sound)


def match(heard: str, shelf: list[Candidate]) -> Match:
    h = normalise(heard)
    if not h or not shelf:
        return Match(None, None, 0, "red", "none")

    exact = [c for c in shelf if h in c.names]
    prefix = [c for c in shelf if any(n.startswith(h + " ") or n == h for n in c.names)]
    salt = [c for c in shelf if h == c.salt or h == strip_strength(c.salt)]
    by_strength = _salt_and_strength(h, shelf) if not salt and not exact else None
    if by_strength:
        return by_strength

    if not exact and len(prefix) == 1:
        exact = prefix  # a whole-word start of exactly one name: "sets" -> "sets in"
    if len(exact) == 1 and len(prefix) <= 1:
        c = exact[0]
        return Match(c.medicine_id, c.brand, 100, "green", "exact", _opts([(c, 100)]))
    if exact or len(prefix) > 1:
        group = list({c.medicine_id: c for c in exact + prefix}.values())
        return Match(None, None, 90, "yellow", "exact", _opts([(c, 90) for c in group][:2]))
    if salt:
        if len(salt) == 1:
            c = salt[0]
            return Match(c.medicine_id, c.brand, 95, "green", "salt", _opts([(c, 95)]))
        return Match(None, None, 90, "yellow", "salt", _opts([(c, 90) for c in salt][:2]))

    scored = sorted(
        ((c, max(_score(h, n) for n in c.names)) for c in shelf), key=lambda x: x[1], reverse=True
    )
    best_c, best = scored[0]
    second = scored[1][1] if len(scored) > 1 else 0.0
    options = _opts(scored[:2])
    if best >= GREEN_SCORE and best - second >= CLEAR_GAP:
        return Match(
            best_c.medicine_id, best_c.brand, round(best, 1), "green", "sounds-like", options
        )
    if best >= YELLOW_SCORE:
        return Match(None, None, round(best, 1), "yellow", "sounds-like", options)
    return Match(None, None, round(best, 1), "red", "none", [])


def _salt_and_strength(h: str, shelf: list[Candidate]) -> Match | None:
    """A generic name with a strength ("paracetamol 500"): the one shelf brand with that salt and
    that strength is green. Same salt but another strength, or several brands: yellow, the
    doctor picks."""
    plain = strip_strength(h)
    if not plain or plain == h:
        return None
    same_salt = [c for c in shelf if c.salt == plain]
    if not same_salt:
        return None
    said = set(re.findall(r"\d+", h))
    fit = [c for c in same_salt if said & set(re.findall(r"\d+", " ".join(c.names)))]
    if len(fit) == 1:
        c = fit[0]
        return Match(c.medicine_id, c.brand, 95, "green", "salt", _opts([(c, 95)]))
    group = fit or same_salt
    return Match(None, None, 85, "yellow", "salt", _opts([(c, 85) for c in group][:2]))


def _opts(pairs) -> list[dict]:
    return [
        {"medicine_id": c.medicine_id, "brand": c.brand, "score": round(s, 1)} for c, s in pairs
    ]
