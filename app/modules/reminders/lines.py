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
            "Namaste {name} ji. Main Saathi hoon, {clinic} ki automatic sahayak. "
            "{slot} ki dawai ka samay ho gaya hai.",
            "Namaste {name} ji, main {clinic} se Saathi bol rahi hoon. Ye automatic call hai. "
            "{slot} ki dawai ka samay hai.",
        ],
        "ask": ["{med} Kya aapne ye dawai le li?", "{med} Ye dawai le li aapne?"],
        "yes": ["Bahut achha.", "Bahut badhiya.", "Shabaash."],
        "no": ["Koi baat nahi. Abhi le lijiye. {med}", "Theek hai. Yaad se abhi le lijiye. {med}"],
        "later": ["Theek hai. Yaad se zaroor le lijiye. {med}", "Achha. Bhooliyega nahi. {med}"],
        "ask_all": [
            "{meds} Kya aapne ye dawaiyan le li? Apne shabdon mein bataiye, jaise sab le li, "
            "ya kaunsi baad mein lenge."
        ],
        "ask_some": ["Aur {drugs}? Le li, baad mein lenge, ya nahi li?"],
        "said_taken": ["{drug} le li."],
        "said_later": ["{drug} baad mein."],
        "said_no": ["{drug} nahi li."],
        "right": ["Kya ye sahi hai?", "Sahi hai na?"],
        "right_again": ["Sahi hai to haan boliye, nahi to bataiye kya badalna hai."],
        "redo": ["Theek hai, phir se bataiye. Kaunsi dawai le li?"],
        "again": ["Maaf kijiye, samajh nahi aaya.", "Ek baar phir boliye."],
        "skip": ["Koi baat nahi, aage badhte hain."],
        "bye": ["Dhanyavaad. Apna khayal rakhiye. Namaste.", "Shukriya. Khayal rakhiye. Namaste."],
        "wa": [
            "Namaste {name} ji. {clinic} se yaad dila rahe hain. {slot} ki dawai: {meds} Le li?"
        ],
        "took": ["Le li ✓"],
        "not_yet": ["Baad mein"],
        "not_taken": ["Nahi li"],
        "thanks": ["Dhanyavaad, likh liya."],
        "keys": ["Ya sab le li to 1, baad mein to 2, nahi li to 3 dabaiye."],
        "keys_confirm": ["Sahi hai to 1, galat hai to 3 dabaiye."],
    },
    "te": {
        "greet": [
            "నమస్తే {name} గారు. నేను సాథీ, {clinic} నుండి ఆటోమేటిక్ సహాయకురాలిని. {slot} మందుల సమయం అయ్యింది.",
            "నమస్తే {name} గారు, {clinic} నుండి సాథీ మాట్లాడుతున్నాను. ఇది ఆటోమేటిక్ కాల్. {slot} మందుల సమయం.",
        ],
        "ask": ["{med} ఈ మందు వేసుకున్నారా?", "{med} ఇది వేసుకున్నారా?"],
        "yes": ["చాలా మంచిది.", "బాగుంది.", "చాలా బాగుంది."],
        "no": ["పర్వాలేదు. ఇప్పుడే వేసుకోండి. {med}", "సరే. ఇప్పుడే గుర్తుగా వేసుకోండి. {med}"],
        "later": ["సరే. గుర్తుగా తప్పకుండా వేసుకోండి. {med}", "సరే. మర్చిపోకండి. {med}"],
        "ask_all": ["{meds} ఈ మందులు వేసుకున్నారా? అన్నీ వేసుకున్నాను, లేదా ఏది తర్వాత అని మీ మాటల్లో చెప్పండి."],
        "ask_some": ["మరి {drugs}? వేసుకున్నారా, తర్వాత వేసుకుంటారా, లేదా వేసుకోలేదా?"],
        "said_taken": ["{drug} వేసుకున్నారు."],
        "said_later": ["{drug} తర్వాత."],
        "said_no": ["{drug} వేసుకోలేదు."],
        "right": ["ఇది సరైనదేనా?", "సరేనా?"],
        "right_again": ["సరైనది అయితే అవును అనండి, లేదా ఏమి మార్చాలో చెప్పండి."],
        "redo": ["సరే, మళ్ళీ చెప్పండి. ఏ మందులు వేసుకున్నారు?"],
        "again": ["క్షమించండి, అర్థం కాలేదు.", "ఇంకోసారి చెప్పండి."],
        "skip": ["పర్వాలేదు, తర్వాతి మందుకి వెళ్దాం."],
        "bye": ["ధన్యవాదాలు. జాగ్రత్తగా ఉండండి. నమస్తే.", "ధన్యవాదాలు. ఆరోగ్యం జాగ్రత్త. నమస్తే."],
        "wa": ["నమస్తే {name} గారు. {clinic} నుండి గుర్తు చేస్తున్నాం. {slot} మందులు: {meds} వేసుకున్నారా?"],
        "took": ["వేసుకున్నాను ✓"],
        "not_yet": ["తర్వాత"],
        "not_taken": ["వేసుకోలేదు"],
        "thanks": ["ధన్యవాదాలు, నమోదు చేశాం."],
        "keys": ["లేదా, అన్నీ వేసుకుంటే 1, తర్వాత అయితే 2, వేసుకోలేదంటే 3 నొక్కండి."],
        "keys_confirm": ["సరైనది అయితే 1, తప్పు అయితే 3 నొక్కండి."],
    },
    "en": {
        "greet": [
            "Hello {name}. I am Saathi, the automatic helper from {clinic}. "
            "It is time for your {slot} medicine.",
            "Hello {name}, this is Saathi from {clinic}. This is an automatic call. "
            "It is time for your {slot} medicine.",
        ],
        "ask": ["{med} Have you taken this medicine?", "{med} Did you take this one?"],
        "yes": ["Very good.", "Well done.", "Great."],
        "no": ["No problem. Please take it now. {med}", "That's okay. Please take it now. {med}"],
        "later": ["Okay. Please do take it soon. {med}", "Alright. Please don't forget. {med}"],
        "ask_all": [
            "{meds} Have you taken these? Just tell me in your own words, like all taken, "
            "or which one is for later."
        ],
        "ask_some": ["And {drugs}? Taken, later, or not taken?"],
        "said_taken": ["{drug} taken."],
        "said_later": ["{drug} later."],
        "said_no": ["{drug} not taken."],
        "right": ["Is that right?"],
        "right_again": ["Say yes if that is right, or tell me what to change."],
        "redo": ["Okay, please tell me again. Which ones have you taken?"],
        "again": ["Sorry, I did not catch that.", "Could you say that again?"],
        "skip": ["No problem, let us move on."],
        "bye": ["Thank you. Take care.", "Thank you. Take care of yourself."],
        "wa": ["Hello {name}. A reminder from {clinic}. {slot} medicine: {meds} Taken it?"],
        "took": ["Taken ✓"],
        "not_yet": ["Later"],
        "not_taken": ["No"],
        "thanks": ["Thank you, noted."],
        "keys": ["Or press 1 if you took them all, 2 for later, 3 if not taken."],
        "keys_confirm": ["Press 1 if this is right, 3 if not."],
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
