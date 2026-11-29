# 0000: Foundation scaffold that boots with no keys

> **STATUS: DONE.** Repo skeleton every later plan hangs off. No domain logic.

## Goal

A fresh clone runs `docker compose up`, the app boots, migrates SQLite, serves the three-screen
shell and reports which provider keys are missing.

**Out of scope:** any visit, stock or messaging logic.

**Done when:** (1) `/api/health` returns db ok and key status, (2) `/` serves the shell,
(3) `pytest` green.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | Modular monolith: FastAPI + SQLite WAL, one container | Real transactions, zero setup for judges | BaaS (needs keys), microservices (too many parts) |
| D2 | One folder per domain under `app/modules/`, public surface in `interfaces.py` | Modules can split later without a rewrite | Flat `routes.py` |
| D3 | Plain numbered SQL migrations, applied at startup | No ORM or Alembic to learn in 2 days | SQLAlchemy + Alembic |
| D4 | Server-served HTML + vanilla JS | No build step to break at judging time | React |
| D5 | Providers behind `app/providers/` with fallbacks | Rule: runs with no keys | Calling SDKs from modules |

## Where each concern lives

| Concern | Home |
|---|---|
| App, routes, static | `app/main.py` |
| Env and key status | `app/config.py` |
| DB connection, migrations | `app/db.py`, `migrations/` |
| Domains | `app/modules/{auth,visits,extraction,shelf,stock,documents,messaging,reminders}` |
| Vendors | `app/providers/{stt,tts,llm,whatsapp}.py` |
| Outbox sender | `app/worker/outbox.py` |
| Screens | `app/web/` |

## Steps

1. Module folders with `__init__.py`, `interfaces.py`, `router.py`.
2. `config.py`, `db.py` (WAL, foreign keys, migration runner), `main.py` with `/api/health`.
3. `migrations/001_init.sql` from the HLD data model plus `draft_edit` and `patient_message`.
4. Web shell with Doctor / Compounder / Patient tabs and the "key not set" bar.
5. Dockerfile, compose with a named volume, `.env.example`.
6. Tests: health with no keys, index loads, module seam rule.
7. Governance: `CLAUDE.md`, `AGENTS.md`, `learnings.md`, `TODO.md`, plan template.

## Acceptance

- [x] App boots and migrates a fresh database.
- [x] `/api/health` lists missing keys.
- [x] Architecture test fails if a module imports another module's internals.

## Outcome

2026-11-29: done. Next: plan 0001 (seed data) and 0002 (matcher and dose parser).
