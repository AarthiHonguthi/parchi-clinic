"""The patient's problem, as the compounder wrote it, to the kind of doctor who should see them.

AI understands, code decides: the model may only name specializations from the list it is given,
anything else is dropped. With no key, on timeout or on error, a keyword table decides (English,
Hinglish and Telugu words). General Physician is always offered last, so a patient is never stuck.
"""

import re

from app.providers import groq
from app.providers.base import ProviderUnavailable

GENERAL = "General Physician"

SYSTEM = """You help the front desk of a small Indian clinic send a patient to the right doctor.
You get the patient's problem in English, Hindi, Telugu or a mix, and a list of specializations.
Pick the specializations that should see this patient, best first, at most 3, only from the list.
Children (baccha, bacchi, child, baby, under 12) go to Pediatrician first.
Reply as JSON: {"specialties": ["...", "..."]}"""

# Keyword -> specialization. Words match at the start of a word, so "rash" hits "rashes"; words of
# four letters or fewer must match whole, so "ear" never hits "early".
RULES: dict[str, tuple[str, ...]] = {
    "Pediatrician": (
        "child",
        "baby",
        "infant",
        "kid",
        "kids",
        "baccha",
        "bacche",
        "bachcha",
        "bacchi",
        "pillalu",
        "papa",
        "babu",
        "toddler",
        "newborn",
    ),
    "Gynecologist": (
        "pregnan",
        "period",
        "menstru",
        "pcod",
        "pcos",
        "white discharge",
        "vaginal",
        "garbh",
        "maasik",
        "delivery",
        "miscarriage",
        "breast",
    ),
    "Dermatologist": (
        "skin",
        "rash",
        "itch",
        "acne",
        "pimple",
        "eczema",
        "fungal",
        "khujli",
        "kharish",
        "daad",
        "hair fall",
        "dandruff",
        "allergy on skin",
        "dhaddu",
        "psoriasis",
        "chamdi",
    ),
    "ENT Specialist": (
        "ear",
        "ears",
        "nose",
        "throat",
        "tonsil",
        "sinus",
        "kaan",
        "naak",
        "gala",
        "gonthu",
        "chevi",
        "hearing",
        "nosebleed",
        "voice",
    ),
    "Orthopedic": (
        "bone",
        "joint",
        "fracture",
        "knee",
        "back pain",
        "backache",
        "spine",
        "sprain",
        "shoulder",
        "ghutna",
        "kamar",
        "haddi",
        "mokalu",
        "naddumu",
        "neck pain",
        "arthritis",
    ),
    "Cardiologist": (
        "chest pain",
        "heart",
        "palpitation",
        "bp",
        "blood pressure",
        "hypertension",
        "dil",
        "seene",
        "gunde",
    ),
    "Pulmonologist": (
        "breath",
        "asthma",
        "wheez",
        "saans",
        "dama",
        "tb",
        "tuberculosis",
        "chronic cough",
        "lungs",
        "aayasam",
    ),
    "Gastroenterologist": (
        "stomach",
        "abdomen",
        "abdominal",
        "acidity",
        "gas",
        "vomit",
        "diarrh",
        "loose motion",
        "constipation",
        "pet",
        "ulti",
        "dast",
        "kadupu",
        "jaundice",
        "liver",
        "piles",
    ),
    "Neurologist": (
        "seizure",
        "fits",
        "paralysis",
        "numb",
        "migraine",
        "dizz",
        "chakkar",
        "stroke",
        "tremor",
        "mirgi",
    ),
    "Psychiatrist": (
        "anxiety",
        "depress",
        "stress",
        "sleep",
        "insomnia",
        "tension",
        "neend",
        "ghabrahat",
        "panic",
        "mental",
    ),
    "Ophthalmologist": (
        "eye",
        "eyes",
        "vision",
        "aankh",
        "kallu",
        "blurred",
        "cataract",
        "red eye",
    ),
    "Dentist": ("tooth", "teeth", "dental", "gum", "daant", "dant", "pallu", "cavity"),
    "Diabetologist": ("sugar", "diabet", "madhumeh", "insulin", "thyroid"),
    GENERAL: (
        "fever",
        "bukhar",
        "jwaram",
        "cold",
        "cough",
        "khansi",
        "body pain",
        "weakness",
        "headache",
        "sir dard",
        "tala noppi",
        "flu",
        "viral",
        "kamzori",
    ),
}


def _rules(problem: str, options: list[str]) -> list[str]:
    text = problem.lower()
    scored: list[tuple[int, int, str]] = []
    for order, (spec, words) in enumerate(RULES.items()):
        if spec not in options:
            continue
        hits = sum(
            1
            for w in words
            if re.search(rf"\b{re.escape(w)}" + (r"\b" if len(w) <= 4 else ""), text)
        )
        if hits:
            scored.append((-hits, order, spec))
    ranked = [s for _, _, s in sorted(scored)][:3]
    # A child goes to the Pediatrician first, whatever the complaint (same rule the AI gets).
    if "Pediatrician" in ranked:
        ranked.remove("Pediatrician")
        ranked.insert(0, "Pediatrician")
    return ranked


def _ai(problem: str, options: list[str]) -> list[str]:
    out = groq.chat_json(
        SYSTEM, f"Specializations: {', '.join(options)}\n\nPatient's problem: {problem}"
    )
    picked = out.get("specialties") or []
    # Code decides: only names from the list, in the model's order, no repeats.
    return list(dict.fromkeys(s for s in picked if isinstance(s, str) and s in options))[:3]


def suggest(problem: str, options: list[str]) -> dict:
    """{"specialties": best first, General Physician always included; "source": "ai" | "rules"}."""
    problem = (problem or "").strip()
    picked, source = [], "rules"
    if problem:
        try:
            picked, source = _ai(problem, options), "ai"
        except ProviderUnavailable:
            picked = []
        if not picked:
            picked, source = _rules(problem, options), "rules"
    if GENERAL in options and GENERAL not in picked:
        picked.append(GENERAL)
    return {"specialties": picked, "source": source}
