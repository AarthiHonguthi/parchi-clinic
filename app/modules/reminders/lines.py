"""Everything Saathi says, as fixed sentences in Telugu, Hindi and English (rule 10).

The only things filled in are the patient's name, the clinic's name, the dose time and the
medicine line, which comes from the approved prescription (extraction.voice_note_line). No LLM
text ever reaches the patient. Two or three wordings per line keep the call from sounding like a
tape; the wording is picked from a seed (the reminder id), so the same call always says the same
thing and tests are stable.
"""

LINES: dict[str, dict[str, list[str]]] = {
    "hi": {
        "greet": [
            "Namaste {name} ji, main {clinic} se Saathi bol rahi hoon. "
            "{slot} ki dawai ka samay hai."
        ],
        "ask": ["{drug} le li?"],
        "ask_all": ["{drugs}. Ye dawaiyan le li?"],
        "ask_some": ["Aur {drugs}?"],
        "yes": ["Bahut achha.", "Bahut badhiya.", "Shabaash."],
        "said_taken": ["{drug} le li, achha."],
        "no": ["Koi baat nahi, abhi le lijiye. {med}"],
        "later": ["Theek hai, lena mat bhooliyega. {med}"],
        "again": ["Maaf kijiye, phir se boliye.", "Ek baar phir bataiye."],
        "explain": ["Main phir se batati hoon."],
        "skip": ["Koi baat nahi, dawai samay par lijiyega."],
        "bye": ["Dhanyavaad, apna khayal rakhiye.", "Shukriya, apna dhyan rakhiye."],
        "wa": [
            "Namaste {name} ji. {clinic} se yaad dila rahe hain. {slot} ki dawai: {meds} Le li?"
        ],
        "took": ["Le li ✓"],
        "not_yet": ["Baad mein"],
        "not_taken": ["Nahi li"],
        "thanks": ["Dhanyavaad, likh liya."],
        "keys": ["Ya sab le li to 1, baad mein to 2, nahi li to 3 dabaiye."],
    },
    "te": {
        "greet": ["నమస్తే {name} గారు, {clinic} నుండి సాథీ. {slot} మందుల సమయం అయ్యింది."],
        "ask": ["{drug} వేసుకున్నారా?"],
        "ask_all": ["{drugs}. ఈ మందులు వేసుకున్నారా?"],
        "ask_some": ["మరి {drugs}?"],
        "yes": ["చాలా మంచిది.", "చాలా బాగుంది."],
        "said_taken": ["{drug} వేసుకున్నారు, మంచిది."],
        "no": ["పర్వాలేదు, ఇప్పుడే వేసుకోండి. {med}"],
        "later": ["సరే, మర్చిపోకుండా వేసుకోండి. {med}"],
        "again": ["క్షమించండి, ఇంకోసారి చెప్పండి."],
        "explain": ["మళ్ళీ చెబుతాను."],
        "skip": ["పర్వాలేదు, మందులు సమయానికి వేసుకోండి."],
        "bye": ["ధన్యవాదాలు, ఆరోగ్యం జాగ్రత్త.", "ధన్యవాదాలు, జాగ్రత్తగా ఉండండి."],
        "wa": ["నమస్తే {name} గారు. {clinic} నుండి గుర్తు చేస్తున్నాం. {slot} మందులు: {meds} వేసుకున్నారా?"],
        "took": ["వేసుకున్నాను ✓"],
        "not_yet": ["తర్వాత"],
        "not_taken": ["వేసుకోలేదు"],
        "thanks": ["ధన్యవాదాలు, నమోదు చేశాం."],
        "keys": ["లేదా, అన్నీ వేసుకుంటే 1, తర్వాత అయితే 2, వేసుకోలేదంటే 3 నొక్కండి."],
    },
    "en": {
        "greet": ["Hello {name}, this is Saathi from {clinic}. Time for your {slot} medicine."],
        "ask": ["Did you take {drug}?"],
        "ask_all": ["{drugs}. Have you taken these?"],
        "ask_some": ["And {drugs}?"],
        "yes": ["Very good.", "Well done."],
        "said_taken": ["{drug} taken, good."],
        "no": ["That's okay, please take it now. {med}"],
        "later": ["Okay, please don't forget. {med}"],
        "again": ["Sorry, could you say that again?"],
        "explain": ["Let me say that again."],
        "skip": ["That's okay, please take your medicines on time."],
        "bye": ["Thank you, take care."],
        "wa": ["Hello {name}. A reminder from {clinic}. {slot} medicine: {meds} Taken it?"],
        "took": ["Taken ✓"],
        "not_yet": ["Later"],
        "not_taken": ["No"],
        "thanks": ["Thank you, noted."],
        "keys": ["Or press 1 if you took them all, 2 for later, 3 if not taken."],
    },
}

SLOTS = {
    "hi": {"morning": "Subah", "afternoon": "Dopahar", "night": "Raat"},
    "te": {"morning": "ఉదయం", "afternoon": "మధ్యాహ్నం", "night": "రాత్రి"},
    "en": {"morning": "morning", "afternoon": "afternoon", "night": "night"},
}

# The browser / edge-tts voice for Saathi in each language (all female, Indian).
VOICES = {"te": "te-IN-ShrutiNeural", "hi": "hi-IN-SwaraNeural", "en": "en-IN-NeerjaNeural"}


def lang_of(lang: str | None) -> str:
    """Only te, hi and en have a call script. Anything else is spoken in Hindi, the clinic's
    default, except English-leaning codes."""
    if lang in LINES:
        return lang
    return "en" if lang and lang != "hi" else "hi"


AND = {"hi": "aur", "te": "మరియు", "en": "and"}


def join(names: list[str], lang: str | None) -> str:
    """'Crocin, Dolo aur Aspirin'."""
    names = [n for n in names if n]
    if len(names) < 2:
        return "".join(names)
    return ", ".join(names[:-1]) + f" {AND[lang_of(lang)]} " + names[-1]


def say(key: str, lang: str | None, seed: int = 0, **fields: str) -> str:
    options = LINES[lang_of(lang)][key]
    text = options[seed % len(options)]
    return " ".join(text.format(**fields).split())


def slot_name(slot: str, lang: str | None) -> str:
    return SLOTS[lang_of(lang)].get(slot, slot)
