"""CLAUDE.md rules 7 and 8, checked on every test run.

- A module may import another module only through its `interfaces` file.
- Vendor HTTP clients are imported only inside app/providers.
"""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
MODULES = APP / "modules"
VENDOR_LIBS = {"httpx", "requests", "anthropic", "openai"}


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            # "from app.modules.shelf import interfaces" counts as app.modules.shelf.interfaces
            names.extend(f"{node.module}.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            names.extend(a.name for a in node.names)
    return names


def test_modules_only_import_other_modules_through_interfaces():
    bad = []
    for py in MODULES.rglob("*.py"):
        own = py.relative_to(MODULES).parts[0]
        for name in _imports(py):
            parts = name.split(".")
            if parts[:2] != ["app", "modules"] or len(parts) < 3:
                continue
            other = parts[2]
            if other != own and parts[3:4] != ["interfaces"]:
                bad.append(f"{py.relative_to(APP)} imports {name}")
    assert not bad, "Cross-module import outside interfaces:\n" + "\n".join(bad)


def test_vendor_clients_only_in_providers():
    bad = []
    for py in APP.rglob("*.py"):
        if "providers" in py.relative_to(APP).parts:
            continue
        for name in _imports(py):
            if name.split(".")[0] in VENDOR_LIBS:
                bad.append(f"{py.relative_to(APP)} imports {name}")
    assert not bad, "Vendor client outside app/providers:\n" + "\n".join(bad)
