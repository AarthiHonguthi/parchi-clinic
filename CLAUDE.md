# CLAUDE.md: Parchi Clinic engineering guide (for every AI agent and human)

Read this first. It overrides convenience. Parchi Clinic is a voice-first prescription,
shelf-stock and patient-messaging app for a single small-town clinic where the doctor also
dispenses. It is a **modular monolith**: one FastAPI process, one SQLite file, one container.
Every rule below is a hard requirement. Do not weaken, bypass or "temporarily" disable a rule
to make something pass. Fix the code instead, or raise the conflict explicitly.

[AGENTS.md](AGENTS.md) and [.instructions.md](.instructions.md) are thin pointers to this file.

## Non-negotiables

1. **Doctor approval gate.** Nothing reaches the pharmacist or the patient until the doctor
   approves. The server refuses approve while any item is yellow (unsure) or red (not on
   shelf, expired, missing dose/days). The UI hiding a button is not the gate; the route is.
2. **AI understands, code decides, doctor approves.** The LLM only labels speakers and
   extracts items as heard. The shelf matcher (`modules/shelf`) sets `medicine_id`, and only
   from this clinic's shelf. The AI never adds a medicine the doctor did not say. A medicine
   that appears only in a Patient line goes under "patient mentioned", never into the Rx.
3. **Flag, never guess.** Low match score, top two candidates too close, low STT confidence,
   missing dose or days: mark it and show it. Never fill a gap silently.
4. **Stock is a ledger.** `stock_movement` is append-only (no UPDATE, no DELETE). Quantity is
   `SUM(delta)`. "Given" runs in one `BEGIN IMMEDIATE` transaction, picks oldest expiry first,
   excludes expired batches in the query, and is idempotent via a unique `request_id`.
5. **Money is integer paise.** Never float.
6. **Works with no API keys.** `docker compose up` on a fresh clone with no `.env` must load
   the main screen. Every provider has a no-key fallback and `/api/health` reports which keys
   are missing so the UI can say "key not set".
7. **Vendor isolation.** Groq, Sarvam, WhatsApp and Twilio calls live only in `app/providers/`.
   No paid services: Groq free tier, and Sarvam (speech-to-text, and Saathi's Bulbul voice) only on
   its free credits under daily caps (`DAILY_SARVAM_LIMIT`, `DAILY_SARVAM_TTS_LIMIT`), with Groq
   and the free edge-tts voice taking over past them. One
   agreed exception (12 Dec 2026): Twilio's free trial credit (no card) for real reminder calls
   to verified numbers, with the in-browser call as fallback.
   Each provider has a timeout, a retry budget and a fallback. Modules never import an HTTP
   client or vendor SDK directly.
8. **Module seams.** A module may import another module only through its `interfaces.py`.
   Never reach into another module's `service`, `router` or tables. Enforced by
   `tests/test_architecture.py`.
9. **Outgoing messages go through the outbox.** No inline sends from a request handler.
   The worker sends, retries with backoff and dedupes by `dedupe_key`.
10. **Patient voice note is a fixed template** filled only with approved fields. No free LLM
    text reaches a patient.
11. **Privacy.** Consent is stored with a timestamp before any recording. Audio is deleted
    after transcription; only the transcript and the structured record are kept. No audio or
    full transcripts in logs.
12. **Every draft edit is logged** in `draft_edit` so we can measure drug-name error rate.
    Approved visits are never edited in place; a change is a new version linked to the old one.
13. **UTC everywhere** in storage. Convert to IST only for display.
14. **Every staff route is guarded on the server.** Use `Depends(require(...roles))` from
    `app.modules.auth.interfaces`. Public on purpose: `/api/health`, `/api/auth/*`, the patient's
    phone demo (`/api/messages`, `/api/checkins/{id}/answer`, `/api/calls/*`, `/api/doses/{id}/
    answer`), the WhatsApp webhook (checked by Meta's signature), the Twilio voice webhooks
    `/api/voice/*` (checked by Twilio's signature) and the signed, expiring links `/p/{token}`, `/r/{token}` and `/h/{token}` (the patient's history). Hiding a
    button is never the access check.
15. **Every table carries `clinic_id`.** Multi-clinic later is a data change, not a migration.

## Stack (do not substitute without a plan)

Python 3.12 + FastAPI · SQLite in WAL mode on a Docker volume · server-served HTML + vanilla JS
(no build step) · rapidfuzz + own phonetic key for matching · Sarvam saaras:v4 then Groq Whisper (STT) and a Groq chat model
(extraction, `GROQ_LLM_MODEL`) with browser speech and rule parser fallbacks · patient voice note spoken by the browser's own voice (free) · in-process
async worker for outbox and reminders · one Dockerfile, one compose service.

## Quality gates

- `ruff check .` and `ruff format --check .` clean.
- `pytest` green.
- `docker compose up` on a fresh clone with no `.env` shows the doctor screen.

Never add blanket suppressions (`# noqa` without a code and reason, `# type: ignore` without a
reason), never `|| true` a gate step in CI, never skip a failing test to get green.

**Tests use real objects.** SQLite is real and cheap, so tests run against a real temp
database. No mock libraries for our own code. Provider calls are tested through their no-key
fallback path, which is real code.

## Adding a feature (do it holistically)

A feature is not done when the happy path works. For every change:

1. **Plan.** For non-trivial work add `plans/NNNN-slug.md` from
   [plans/_template.md](plans/_template.md) (goal, decisions, steps, acceptance, outcome).
2. **Contract.** Define or extend the module's `interfaces.py` (Protocol + dataclasses).
3. **Data.** New table or column = new numbered file in `migrations/`. Never edit an
   applied migration.
4. **Safety.** Which non-negotiable does this touch? Add the server-side check and a test.
5. **Fallback.** If it calls a provider, what happens with no key, on timeout, on error?
6. **Audit.** State changes write an `audit` row.
7. **Offline.** Does the client need to queue this action when offline?
8. **Tests.** Unit tests for parsers, matcher, stock and gates. One end-to-end typed visit.
9. **Docs and memory.** Update the plan outcome. Append non-obvious lessons to
   [learnings.md](learnings.md). Record open follow-ups in [TODO.md](TODO.md) (append, check
   off `[x]`, never delete).

## Workflow

- Run locally: `uvicorn app.main:app --reload`. Run in Docker: `docker compose up`.
- Plans live in `plans/`. Lessons in `learnings.md` (append-only). Backlog in `TODO.md`.
- New module: copy an existing module folder (`__init__.py`, `interfaces.py`, `router.py`),
  register its router in `app/main.py`, add its plan.
- Keep line endings LF (`.gitattributes`). A CRLF shell script breaks the container on Linux.
