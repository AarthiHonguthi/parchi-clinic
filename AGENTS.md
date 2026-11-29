# AGENTS.md

Thin pointer for all AI agents. **The canonical guide is [CLAUDE.md](CLAUDE.md). Read it first
and follow it exactly.**

Quick facts:
- Modular monolith: FastAPI + SQLite (WAL), one container. Source in `app/`.
- Modules talk only through each other's `interfaces.py` (checked by `tests/test_architecture.py`).
- Doctor approval gate is enforced on the server. AI extracts, the shelf matcher decides,
  the doctor approves.
- Stock is an append-only ledger. Integer paise. UTC.
- Every provider lives in `app/providers/` with a no-key fallback.
- Plans in `plans/`, lessons in `learnings.md`, one backlog in `TODO.md`.
- Before finishing: `ruff check .` and `pytest`.
