"""Hindi-English number and dose words. This is the Hindi-English language pack.

Another language (Telugu, Kannada) is a new pack with the same shape: NUMBERS, SLOTS, TIMINGS.
"""

import re

NUMBERS = {
    "zero": 0,
    "shunya": 0,
    "ek": 1,
    "one": 1,
    "do": 2,
    "two": 2,
    "teen": 3,
    "three": 3,
    "char": 4,
    "chaar": 4,
    "four": 4,
    "paanch": 5,
    "panch": 5,
    "five": 5,
    "chhe": 6,
    "che": 6,
    "chhah": 6,
    "six": 6,
    "saat": 7,
    "seven": 7,
    "aath": 8,
    "eight": 8,
    "nau": 9,
    "nine": 9,
    "das": 10,
    "dus": 10,
    "ten": 10,
    "gyarah": 11,
    "barah": 12,
    "pandrah": 15,
    "bees": 20,
    "tees": 30,
    "thirty": 30,
    "fifteen": 15,
    "twenty": 20,
}

# Days written as words. "hafta" is a week.
PERIODS = {"din": 1, "day": 1, "days": 1, "dino": 1, "hafta": 7, "hafte": 7, "week": 7, "weeks": 7}

TIMINGS = [
    (
        "after food",
        r"khane ke baad|khaane ke baad|khana khane ke baad|after food|after meals?"
        r"|after (?:lunch|dinner|breakfast)",
    ),
    ("before food", r"khane se pehle|khaane se pehle|before food|before meals?"),
    ("empty stomach", r"khali pet|khaali pet|empty stomach"),
    ("at bedtime", r"sone se pehle|bedtime|before sleep"),
]

# Order matters: the longest, most specific phrase wins.
DOSE_PHRASES = [
    ("1-1-1", r"teeno time|teeno baar|teen baar|din mein teen|three times|thrice|tds|1-1-1"),
    (
        "1-0-1",
        r"subah sham|subah shaam|subah aur raat|subah raat|morning (and )?night"
        r"|day and night|morning and evening"
        r"|do baar|twice|bd|1-0-1",
    ),
    ("1-1-0", r"subah dopahar|1-1-0"),
    ("0-1-1", r"dopahar (aur )?raat|0-1-1"),
    ("SOS", r"sos|zarurat|zaroorat|jarurat|if needed"),
    ("0-0-1", r"raat ko|raat mein|sirf raat|night only|at night|hs|0-0-1"),
    ("1-0-0", r"subah|morning|od|once a day|din mein ek|1-0-0"),
    ("0-1-0", r"dopahar|afternoon|0-1-0"),
]

SLOTS_RO = {
    "1-0-1": "subah aur raat",
    "1-0-0": "sirf subah",
    "0-0-1": "sirf raat",
    "1-1-1": "subah, dopahar aur raat",
    "0-1-0": "dopahar",
    "1-1-0": "subah aur dopahar",
    "0-1-1": "dopahar aur raat",
    "SOS": "zaroorat padne par",
}
TIMING_RO = {
    "after food": "khane ke baad",
    "before food": "khane se pehle",
    "empty stomach": "khali pet",
    "at bedtime": "sone se pehle",
}
FORM_RO = {"tablet": "goli", "capsule": "capsule", "sachet": "packet", "syrup": "syrup"}
NUMBER_RO = {
    1: "ek",
    2: "do",
    3: "teen",
    4: "chaar",
    5: "paanch",
    6: "chhe",
    7: "saat",
    8: "aath",
    9: "nau",
    10: "das",
    14: "chaudah",
    15: "pandrah",
    30: "tees",
}


def number(token: str) -> int | None:
    if token.isdigit():
        return int(token)
    return NUMBERS.get(token)


def spoken_phone(text: str) -> str | None:
    """'nau aath saat 6 5 ...' or '98765 00002' to a 10-digit number, else None."""
    digits = ""
    for tok in re.findall(r"[a-z]+|\d+", text.lower()):
        if tok.isdigit():
            digits += tok
        elif tok in NUMBERS and NUMBERS[tok] < 10:
            digits += str(NUMBERS[tok])
        elif tok in ("double", "dabal"):
            digits += "D"
    while "D" in digits:
        i = digits.index("D")
        nxt = digits[i + 1 : i + 2]
        digits = digits[:i] + (nxt * 2 if nxt else "") + digits[i + 2 :]
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:  # trunk prefix: 0 98765 00002
        digits = digits[1:]
    return digits if len(digits) == 10 and digits[0] in "6789" else None


# ---------- what the patient reads and hears, per language (fixed templates, rule 10) ----------
# Hindi stays in Roman script (as before). Telugu is in Telugu script so the phone's Telugu voice
# reads it naturally. Kannada has no pack yet and falls back to English.
PATIENT_PACKS = {
    "hi": {
        "voice_lang": "hi-IN",
        "line": "Ye {colour} {form}",
        "forms": FORM_RO,
        "colours": {},
        "slots": SLOTS_RO,
        "timings": TIMING_RO,
        "days": lambda n: f"{NUMBER_RO.get(n, str(n))} din",
        "ml": "{n} ml",
        "tabs": "{n} goli",
        "greeting": "Namaste {name}. {clinic} se aapki dawai ki jaankari.",
        "pdf_text": "Aapki parchi (PDF). Ye link 7 din tak chalega.",
        "pdf_caption": "Aapki parchi. Agli baar saath laayein.",
        "history_text": (
            "Aapki poori medical history, har nayi parchi ke saath update hoti hai. "
            "Kisi bhi doctor ko dikhayein:"
        ),
        "packets": "Aapki dawai, packet number ke saath",
        "later": "Kuch dawai baad mein milegi, clinic aapko batayega.",
        "days_word": "din",
    },
    "te": {
        "voice_lang": "te-IN",
        "line": "ఈ {colour} {form}",
        "forms": {"tablet": "మాత్ర", "capsule": "క్యాప్సూల్", "sachet": "ప్యాకెట్", "syrup": "సిరప్"},
        "colours": {
            "safed": "తెల్ల",
            "laal": "ఎర్ర",
            "peeli": "పసుపు",
            "gulabi": "గులాబీ",
            "narangi": "నారింజ",
        },
        "slots": {
            "1-0-1": "ఉదయం, రాత్రి",
            "1-0-0": "ఉదయం మాత్రమే",
            "0-0-1": "రాత్రి మాత్రమే",
            "1-1-1": "ఉదయం, మధ్యాహ్నం, రాత్రి",
            "0-1-0": "మధ్యాహ్నం",
            "1-1-0": "ఉదయం, మధ్యాహ్నం",
            "0-1-1": "మధ్యాహ్నం, రాత్రి",
            "SOS": "అవసరమైనప్పుడు మాత్రమే",
        },
        "timings": {
            "after food": "భోజనం తర్వాత",
            "before food": "భోజనానికి ముందు",
            "empty stomach": "ఖాళీ కడుపుతో",
            "at bedtime": "పడుకునే ముందు",
        },
        "days": lambda n: f"{n} రోజులు",
        "ml": "{n} ml",
        "tabs": "{n} మాత్రలు",
        "greeting": "నమస్తే {name}. {clinic} నుండి మీ మందుల వివరాలు.",
        "pdf_text": "మీ పర్చీ (PDF). ఈ లింక్ 7 రోజులు పనిచేస్తుంది.",
        "pdf_caption": "మీ పర్చీ. తదుపరి సారి తీసుకురండి.",
        "history_text": "మీ పూర్తి వైద్య చరిత్ర, ప్రతి కొత్త పర్చీతో అప్‌డేట్ అవుతుంది. ఏ డాక్టర్‌కైనా చూపించండి:",
        "packets": "మీ మందులు, ప్యాకెట్ నంబర్‌తో",
        "later": "కొన్ని మందులు తర్వాత అందుతాయి, క్లినిక్ మీకు తెలియజేస్తుంది.",
        "days_word": "రోజులు",
    },
    "en": {
        "voice_lang": "en-IN",
        "line": "This {colour} {form}",
        "forms": {"tablet": "tablet", "capsule": "capsule", "sachet": "sachet", "syrup": "syrup"},
        "colours": {
            "safed": "white",
            "laal": "red",
            "peeli": "yellow",
            "gulabi": "pink",
            "narangi": "orange",
        },
        "slots": {
            "1-0-1": "morning and night",
            "1-0-0": "morning only",
            "0-0-1": "night only",
            "1-1-1": "morning, afternoon and night",
            "0-1-0": "afternoon",
            "1-1-0": "morning and afternoon",
            "0-1-1": "afternoon and night",
            "SOS": "only when needed",
        },
        "timings": {
            "after food": "after food",
            "before food": "before food",
            "empty stomach": "on an empty stomach",
            "at bedtime": "at bedtime",
        },
        "days": lambda n: f"for {n} day{'s' if n != 1 else ''}",
        "ml": "{n} ml",
        "tabs": "{n} tablets",
        "greeting": "Hello {name}. Your medicines from {clinic}.",
        "pdf_text": "Your parchi (PDF). This link works for 7 days.",
        "pdf_caption": "Your parchi. Please bring it on your next visit.",
        "history_text": (
            "Your full medical history. It updates with every new parchi. " "Show it to any doctor:"
        ),
        "packets": "Your medicines, with packet numbers",
        "later": "Some medicines will come later; the clinic will tell you.",
        "days_word": "days",
    },
}


def patient_pack(lang: str | None) -> dict:
    """The patient's language pack. Kannada and anything unknown fall back to English, except
    no language at all, which stays Hindi (the default for this clinic)."""
    if not lang or lang == "hi":
        return PATIENT_PACKS["hi"]
    return PATIENT_PACKS.get(lang, PATIENT_PACKS["en"])
