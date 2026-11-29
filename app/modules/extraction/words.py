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
    return digits if len(digits) == 10 and digits[0] in "6789" else None
