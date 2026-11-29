# learnings.md (append-only)

Non-obvious decisions and lessons. **Append new entries; never edit past ones.**

```
## YYYY-MM-DD: short title
**Context:** what prompted this.
**Decision / Learning:** what we concluded.
**Why:** the reasoning.
**Do / Don't:** the concrete rule going forward.
```

---

## 2026-11-29: Modular monolith on SQLite, not services or BaaS
**Context:** Round 2 judges run `docker compose up` with no API keys. We have about 2.5 days.
**Decision / Learning:** one FastAPI process, one SQLite file in WAL mode, one container.
**Why:** real transactions for stock, zero setup for judges, one thing to debug. Firebase or
Supabase need cloud keys; microservices add failure points nothing in v1 needs.
**Do / Don't:** keep module seams clean so any module can split out later. Don't add Redis,
Postgres or a queue for v1.

## 2026-11-29: Wispr has no public API, so STT is Sarvam with a browser fallback
**Context:** hackathon is Wispr-sponsored; their developer API docs say partners only.
**Decision / Learning:** Sarvam Saarika for Hindi-English speech-to-text, browser speech
recognition when no key.
**Why:** Indian-language models handle code-switching and brand names better; the browser path
keeps the demo alive with no keys.
**Do / Don't:** don't translate transcripts. Keep the STT provider behind `transcribe()`.

## 2026-11-29: The matcher decides the medicine, not the LLM
**Context:** a wrong drug is the worst failure this product can have.
**Decision / Learning:** the LLM returns the name as heard. Plain code matches it against the
clinic's shelf: exact brand, salt, then phonetic key + edit distance. Low or close scores go
yellow.
**Why:** deterministic, unit-testable, explainable to a doctor, and it can never return a
medicine that isn't on the shelf.
**Do / Don't:** never let a model output a `medicine_id`.

## 2026-11-29: Line endings forced to LF
**Context:** another team's container broke on Windows because a shell script had CRLF.
**Decision / Learning:** `.gitattributes` sets `* text=auto eol=lf`.
**Do / Don't:** test `docker compose up` from a fresh clone on Windows before submitting.
