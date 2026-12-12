"""Static checks on the vanilla JS that a browser test would otherwise be needed for."""

import re
from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "app" / "web" / "static" / "js"
KEY_HANDLER = re.compile(
    r"\.on(keydown|keypress|keyup|beforeinput|input)\s*=\s*\(?\w*\)?\s*=>\s*(?![\s{])"
)


def test_key_handlers_never_return_a_value():
    """`el.onkeydown = (e) => e.key === "Enter" && go()` returns false for every other key, and
    a false return from an on* handler cancels the key press: the compounder could not type a
    phone number at all. Key handlers must use a block body."""
    bad = [
        f"{f.name}:{n}"
        for f in JS.glob("*.js")
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
        if KEY_HANDLER.search(line)
    ]
    assert not bad, f"key handler with an expression body: {bad}"
