"""Hindi sentences rewritten in Devanagari just before the voice reads them.

The Hindi templates are written in Roman letters ("Ye safed goli") because that is how patients
read Hindi on WhatsApp. The Hindi neural voice reads Roman letters with English sounds, so
"safed" came out like "say-fed". Only the spoken copy changes: the words are the same fixed
template (rule 10), the text message stays in Roman letters.

Brand names, patient names and English words people use as-is (clinic, PDF, capsule) stay in
Roman letters, so the voice still says them the English way. tests/test_hindi_voice.py checks
that every Hindi word in the templates is either here or in KEEP_ENGLISH.
"""

import re

WORDS = {
    "aage": "आगे", "aapki": "आपकी", "aapko": "आपको", "aapne": "आपने", "aath": "आठ",
    "aaya": "आया", "abhi": "अभी", "achha": "अच्छा", "agli": "अगली", "apna": "अपना",
    "apne": "अपने", "aur": "और", "baad": "बाद", "baar": "बार", "baat": "बात",
    "badalna": "बदलना", "badhiya": "बढ़िया", "badhte": "बढ़ते", "bahut": "बहुत",
    "bataiye": "बताइए", "batati": "बताती", "batayega": "बताएगा", "bhooliyega": "भूलिएगा",
    "bol": "बोल",
    "boliye": "बोलिए", "chaar": "चार", "chalega": "चलेगा", "chaudah": "चौदह", "chhe": "छह",
    "dabaiye": "दबाइए", "das": "दस", "dawai": "दवाई", "dawaiyan": "दवाइयाँ",
    "dhanyavaad": "धन्यवाद", "dila": "दिला", "din": "दिन", "do": "दो", "dopahar": "दोपहर",
    "ek": "एक", "galat": "ग़लत", "gaya": "गया", "goli": "गोली", "haan": "हाँ", "hai": "है",
    "hain": "हैं", "ho": "हो", "hoon": "हूँ", "jaankari": "जानकारी", "jaise": "जैसे",
    "ji": "जी", "ka": "का", "kaunsi": "कौन सी", "ke": "के", "khali": "ख़ाली", "khane": "खाने",
    "khayal": "ख़याल", "ki": "की", "kijiye": "कीजिए", "koi": "कोई", "kuch": "कुछ",
    "kya": "क्या", "laayein": "लाएँ", "le": "ले", "lenge": "लेंगे", "li": "ली",
    "lijiye": "लीजिए", "likh": "लिख", "liya": "लिया", "maaf": "माफ़", "main": "मैं",
    "mein": "में", "milegi": "मिलेगी", "na": "ना", "nahi": "नहीं", "namaste": "नमस्ते",
    "nau": "नौ", "paanch": "पाँच", "padne": "पड़ने", "pandrah": "पंद्रह", "par": "पर",
    "parchi": "पर्ची", "pehle": "पहले", "pet": "पेट", "phir": "फिर", "raat": "रात",
    "rahe": "रहे", "rahi": "रही", "rakhiye": "रखिए", "saat": "सात", "saath": "साथ",
    "saathi": "साथी", "sab": "सब", "sahayak": "सहायक", "sahi": "सही", "samajh": "समझ",
    "samay": "समय", "se": "से", "shabaash": "शाबाश", "shabdon": "शब्दों",
    "shukriya": "शुक्रिया", "sirf": "सिर्फ़", "sone": "सोने", "subah": "सुबह", "tak": "तक",
    "teen": "तीन", "tees": "तीस", "theek": "ठीक", "to": "तो", "ya": "या", "yaad": "याद",
    "ye": "ये", "zaroor": "ज़रूर", "zaroorat": "ज़रूरत",
    # Call lines added 12 Dec
    "aa": "आ", "aaram": "आराम", "ab": "अब", "aisa": "ऐसा", "aise": "ऐसे", "apni": "अपनी",
    "baaki": "बाकी", "bas": "बस", "der": "देर", "dhyan": "ध्यान", "dilane": "दिलाने",
    "diya": "दिया", "hi": "ही", "jaata": "जाता", "kiya": "किया", "lena": "लेना", "leni": "लेनी",
    "lete": "लेते", "lijiyega": "लीजिएगा", "liye": "लिए", "mat": "मत", "rahiye": "रहिए",
    "sunai": "सुनाई", "taraf": "तरफ़", "thodi": "थोड़ी", "wo": "वो",
    # The history link message
    "bhi": "भी", "dikhayein": "दिखाएं", "har": "हर", "hoti": "होती", "kisi": "किसी",
    "ko": "को", "nayi": "नई", "poori": "पूरी",
    # Medicine colours (medicine.colour)
    "safed": "सफ़ेद", "laal": "लाल", "peeli": "पीली", "gulabi": "गुलाबी", "narangi": "नारंगी",
}  # fmt: skip

# Words Hindi speakers say in English; the voice reads them as English.
KEEP_ENGLISH = {"automatic", "call", "capsule", "clinic", "link", "number", "packet", "pdf",
                "phone", "syrup", "ml", "doctor", "history", "medical", "update"}  # fmt: skip


def spoken(text: str) -> str:
    """'Ye safed goli, Cetzine 10, khane ke baad.' -> 'ये सफ़ेद गोली, Cetzine 10, खाने के बाद.'"""
    return re.sub(r"[A-Za-z]+", lambda m: WORDS.get(m.group().lower(), m.group()), text)
