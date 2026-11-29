"""Devanagari to simple Latin Hinglish, so "डोलो सुबह शाम" reads as "dolo subah shaam".

Browser speech recognition and Whisper often return Hindi in Devanagari. The shelf matcher and
dose parser read Latin script, so we convert first. Rough on purpose: it only needs to be close
enough for the phonetic matcher and the dose-word patterns.
"""

import re

_CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh",
    "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d",
    "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r",
    "ल": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h", "ड़": "d", "ढ़": "dh", "फ़": "f",
    "ज़": "z", "क़": "k", "ख़": "kh", "ग़": "g", "ऱ": "r", "ळ": "l",
}  # fmt: skip
_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ए": "e", "ऐ": "ai", "ओ": "o",
    "औ": "au", "ऋ": "ri", "ऑ": "o",
}  # fmt: skip
_MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    "ृ": "ri", "ॉ": "o",
}  # fmt: skip
_NASAL = {"ं": "n", "ँ": "n", "ः": "h"}
_VIRAMA, _NUKTA = "्", "़"
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def has_devanagari(text: str) -> bool:
    return bool(_DEVANAGARI.search(text))


def _word(word: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(word):
        ch = word[i]
        if i + 1 < len(word) and word[i + 1] == _NUKTA and ch + _NUKTA in _CONS:
            ch, i = ch + _NUKTA, i + 1
        if ch in _CONS:
            out.append(_CONS[ch])
            nxt = word[i + 1] if i + 1 < len(word) else ""
            if nxt in _MATRAS:
                out.append(_MATRAS[nxt])
                i += 1
            elif nxt == _VIRAMA:
                i += 1
            elif nxt and nxt not in _NASAL:
                out.append("a")  # inherent vowel inside the word
            elif nxt in _NASAL:
                out.append("a")
        elif ch in _VOWELS:
            out.append(_VOWELS[ch])
        elif ch in _MATRAS:
            out.append(_MATRAS[ch])
        elif ch in _NASAL:
            out.append(_NASAL[ch])
        elif ch != _NUKTA:
            out.append(ch)
        i += 1
    return "".join(out)


def to_latin(text: str) -> str:
    if not has_devanagari(text):
        return text
    text = text.translate(_DIGITS)
    return re.sub(r"[ऀ-ॿ]+", lambda m: _word(m.group(0)), text)
