"""Did the patient say yes, no or later? Word lists first, the LLM only as a fallback.

Order matters. "Later" is checked first ("abhi nahi, baad mein" and "inka ledu" contain a no
word but mean not yet). Then "no" before "yes": "nahi liya" contains "liya" but means no, and
"vesukoledu" starts like "vesuko" but means no. When nothing matches we return None and the
call asks once more. We never guess (rule 3).
"""

import re
import unicodedata

from app.modules.shelf import interfaces as shelf
from app.providers import groq
from app.providers.base import ProviderUnavailable

# Telugu script words are listed as-is, because to_latin only transliterates Devanagari.
LATER_WORDS = [
    # English
    "later", "not yet", "not now", "after some time", "in a while", "will take", "soon",
    # Hindi
    "baad mein", "baad me", "abhi nahi", "thodi der", "le lunga", "le lungi", "lunga", "lungi",
    "kha lunga", "kha lungi", "बाद में", "अभी नहीं", "थोड़ी देर", "ले लूंगा", "ले लूंगी",
    # Telugu
    "tarvata", "taruvata", "tarwata", "inka ledu", "konchem sepu", "vesukunta", "vesukuntanu",
    "తర్వాత", "తరువాత", "ఇంకా లేదు", "కొంచెం సేపు", "వేసుకుంటాను", "వేసుకుంటా",
]  # fmt: skip

NO_WORDS = [
    # English
    "no", "nope", "not taken", "didnt", "did not", "forgot", "missed",
    # Hindi (Latin and Devanagari)
    "nahi", "nahin", "nai", "na", "bhool", "bhul", "nahi liya", "nahi li",
    "नहीं", "नही", "ना", "भूल",
    # Telugu (Latin and script)
    # Stems ("vesukoled", "వేసుకోలేద") catch the polite forms: vesukoledandi, వేసుకోలేదండి.
    "ledu", "ledhu", "ledandi", "vesukoled", "marchipoyanu", "marchipoya",
    "లేదు", "లేదండి", "వేసుకోలేద", "మర్చిపోయాను", "మర్చిపోయా", "కాదు",
]  # fmt: skip

YES_WORDS = [
    # English
    "yes", "yeah", "yep", "yup", "ok", "okay", "done", "took", "taken", "taking",
    # Hindi
    "haan", "han", "haa", "ha", "ji haan", "le li", "le liya", "li", "liya", "kha li",
    "kha liya", "ho gaya", "ho gayi", "हाँ", "हां", "हा", "ले ली", "ले लिया", "खा ली",
    "हो गया",
    # Telugu
    "avunu", "avnu", "aunu", "vesukunnanu", "vesukunna", "vesukunnam", "ayyindi", "ayindi",
    "tinnanu", "అవును", "వేసుకున్నాను", "వేసుకున్నా", "అయ్యింది", "అయింది",
    "తిన్నాను",
]  # fmt: skip


def _clean(text: str) -> str:
    text = shelf.to_latin(text or "").lower()
    # Drop punctuation and symbols but keep vowel signs (Telugu and Devanagari matras are marks,
    # and a plain \w regex would strip them).
    text = "".join(" " if unicodedata.category(c)[0] in "PS" else c for c in text)
    return " " + re.sub(r"\s+", " ", text).strip() + " "


def _has(text: str, words: list[str]) -> bool:
    for w in words:
        w = _clean(w).strip()
        if not w:
            continue
        # Whole word or phrase match, so "na" does not fire inside "namaste".
        if f" {w} " in text:
            return True
        # Telugu verbs carry suffixes ("vesukoledandi"); allow a prefix match for long words.
        if len(w) >= 6 and re.search(rf"(^|\s){re.escape(w)}", text):
            return True
    return False


def classify(text: str) -> str | None:
    """'later', 'no', 'yes' or None, checked in that order."""
    t = _clean(text)
    if t.strip() == "":
        return None
    if len(t.split()) > 1:
        t = re.sub(r" naa? $", " ", t)  # Hindi tag "na" at the end: "le li na", "sahi hai na"
    if _has(t, LATER_WORDS):
        return "later"
    if _has(t, NO_WORDS):
        return "no"
    if _has(t, YES_WORDS):
        return "yes"
    return None


SYSTEM = (
    "A patient was asked on a phone call whether they took their medicine. Their reply may be "
    "Telugu, Hindi or English, in any script. Answer only with JSON "
    '{"answer": "yes"} (took it), {"answer": "no"} (did not take it), {"answer": "later"} '
    '(will take it later) or {"answer": "unclear"}. If you are not sure, say "unclear".'
)


ALL_WORDS = [
    "all", "both", "everything", "all of them",
    "sab", "sabhi", "saari", "saare", "dono", "सब", "सभी", "सारी", "दोनों",
    "anni", "annee", "rendu", "rendoo", "అన్నీ", "అన్ని", "రెండూ", "రెండు",
]  # fmt: skip
SHORT_WORDS = 4  # an answer this short with no medicine named covers every medicine asked


def _name_key(name: str) -> str:
    """'Crocin 500' -> 'crocin', the word a patient would say."""
    words = [w for w in _clean(name).split() if len(w) >= 3 and not w.isdigit()]
    return words[0] if words else ""


def understand_rules(text: str, names: list[str], pending: list[int]) -> dict:
    """Word lists only. Medicines named in the sentence get the answer said next to them
    ("crocin li, aspirin baad mein"); a name with no answer of its own takes the next one
    ("crocin aur aspirin le li"). A short answer with no name covers every medicine still
    asked ("haan", "sab le li"). Anything else: nothing understood, never a guess."""
    t = _clean(text)
    hits = []
    for i, name in enumerate(names):
        key = _name_key(name)
        m = re.search(rf"\s{re.escape(key)}", t) if key else None
        if m:
            hits.append((m.start(), i))
    hits.sort()
    items: dict[int, str] = {}
    if hits:
        found: list[tuple[int, str | None]] = []
        for k, (pos, i) in enumerate(hits):
            end = hits[k + 1][0] if k + 1 < len(hits) else len(t)
            found.append((i, classify(t[pos:end])))
        carry = None
        for i, answer in reversed(found):
            carry = answer or carry
            if carry:
                items[i] = carry
        return {"items": items}
    answer = classify(t)
    if answer and (len(t.split()) <= SHORT_WORDS or len(names) == 1 or _has(t, ALL_WORDS)):
        items = {i: answer for i in pending}
    return {"items": items}


CALL_SYSTEM = (
    "You help an automatic clinic phone call understand a patient. The patient was asked about "
    "these medicines, numbered:\n{meds}\nThe helper asked whether they have taken them.\n"
    "The reply may be Telugu, Hindi or English in any script, and medicine names may be "
    "misheard or written in Telugu or Devanagari letters. Answer only with JSON: "
    '{{"medicines": {{"<number>": "taken" | "later" | "not_taken"}}, '
    '"question": true | false}}. '
    '"question" is true when the reply is a question or about something else (which medicine, '
    "when to take it, who is calling, a complaint): then leave medicines empty. "
    "A question is never an answer. "
    'Put a medicine in "medicines" only if the reply clearly says something about it. Words '
    'like all, both, sab, dono, anni, rendu cover every medicine; "all except X" covers the '
    'others. "later" means they will still take it today (baad mein lungi, abhi nahi, not '
    'yet, inka ledu, ఇంకా లేదు, tarvata). "not_taken" means they did not take it: missed, '
    "forgot, finished, ran out or stopped (nahi li, bhool gayi, khatam ho gayi, completed, "
    "aipoyindi, marchipoya, vesukoledu). Each medicine gets its own answer: "
    '"A, B, C le li, D nahi li" is three taken and one not_taken. '
    "Never guess: leave out anything unclear."
)
LLM_OUTCOME = {"taken": "yes", "later": "later", "not_taken": "no"}


def understand_llm(text: str, names: list[str]) -> dict:
    """Groq reads the sentence; code checks every field. Raises ProviderUnavailable."""
    meds = "\n".join(f"{i + 1}. {n}" for i, n in enumerate(names))
    out = groq.chat_json(CALL_SYSTEM.format(meds=meds), text[:300])
    items: dict[int, str] = {}
    raw = out.get("medicines")
    for k, v in raw.items() if isinstance(raw, dict) else []:
        if str(k).isdigit() and 1 <= int(k) <= len(names) and v in LLM_OUTCOME:
            items[int(k) - 1] = LLM_OUTCOME[v]
    if out.get("question") is True:
        return {"items": {}, "question": True}
    return {"items": items}


def understand(text: str, names: list[str], pending: list[int]) -> dict:
    """What the patient said on the call: {"items": {index: 'yes'|'no'|'later'}, "question":
    bool}. Short clear answers ("haan", "avunu") go by the word lists,
    instantly. Longer sentences go to Groq, which understands "all except Crocin". With no key
    or on error the word lists decide, and what they cannot read stays unread."""
    if not (text or "").strip():
        return {"items": {}}
    rules = understand_rules(text, names, pending)
    if rules["items"] and len(text.split()) <= SHORT_WORDS:
        return rules
    try:
        # Every longer sentence goes to the model, even with one medicine: a word list sees the
        # "no" in "subah ka hi hai na, raat ko remind karo" and stops there (12 Dec call).
        # What the model cannot place stays unread; the word lists do not get a second guess.
        return understand_llm(text, names)
    except ProviderUnavailable:
        return rules


def classify_with_fallback(text: str) -> str | None:
    """Word lists, then Groq. With no key or on error the answer stays None (unclear)."""
    found = classify(text)
    if found or not (text or "").strip():
        return found
    try:
        out = groq.chat_json(SYSTEM, text[:300])
    except ProviderUnavailable:
        return None
    answer = str(out.get("answer", "")).lower()
    return answer if answer in ("yes", "no", "later") else None
