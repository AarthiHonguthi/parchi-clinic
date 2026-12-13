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


TOP_LEVEL = re.compile(r"^(?:const|let|class|(?:async\s+)?function\*?)\s+([A-Za-z_$][\w$]*)", re.M)
PAGE = re.compile(r'<script src="/static/js/([\w.-]+\.js)"></script>')


def test_no_top_level_name_is_declared_twice_on_a_page():
    """Scripts on one page share one global scope. A second `const ymd` anywhere in them is a
    SyntaxError that stops the whole script: the clinic app loaded as a blank page (13 Dec)."""
    bad = []
    for page in (JS.parent.parent).glob("*.html"):
        files = PAGE.findall(page.read_text(encoding="utf-8"))
        seen: dict[str, str] = {}
        for name in files:
            for m in TOP_LEVEL.finditer((JS / name).read_text(encoding="utf-8")):
                if m.group(1) in seen:
                    bad.append(f"{page.name}: {m.group(1)} in {seen[m.group(1)]} and {name}")
                seen.setdefault(m.group(1), name)
    assert not bad, f"declared twice: {bad}"
