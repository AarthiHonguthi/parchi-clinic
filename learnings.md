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

## 2026-11-29: Switched speech-to-text and extraction to Groq
**Context:** the team chose Groq for the build; the submitted Activity 2 prompt names Groq Whisper and Llama on Groq.
**Decision / Learning:** Groq Whisper (`whisper-large-v3-turbo`, language hi, shelf names as a spelling hint) for speech-to-text, Llama on Groq with JSON output for extraction, Sarvam Bulbul only for the patient's Hindi voice note.
**Why:** one provider for the two heavy calls, fast, has a free tier. Whisper can drift to Devanagari or translate on code-mixed speech, so the shelf-name hint and the rule parser matter.
**Do / Don't:** keep Sarvam as the swap-in if Whisper struggles on real recordings; providers stay behind `app/providers/`.

## 2026-11-29: Four roles, and the patient phone is not part of the clinic dashboard
**Context:** team discussion on who registers patients.
**Decision / Learning:** compounder (front desk, registration, consent), doctor, pharmacist (dispensing, stock), patient. The clinic dashboard at `/clinic` is role-wise; the patient's WhatsApp demo lives at `/phone`.
**Do / Don't:** never call the dispensing role "compounder".

## 2026-11-29: Groq dropped Llama; extraction runs on Qwen
**Context:** with a real key every extraction call returned 404 `model_not_found` for
`llama-3.3-70b-versatile` and silently fell back to the rule parser. The key only lists
`openai/gpt-oss-120b`, `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` as chat models.
**Decision / Learning:** default `GROQ_LLM_MODEL` is `qwen/qwen3.8-27b`, still overridable by env.
**Why:** on Hinglish test lines Qwen kept "Azee thral" and "Dolo 650" whole, put Combiflam under
patient mentioned, and got dose, timing and days right in about 0.7 s. gpt-oss-120b split
"Azee thral" into a name and a dose.
**Do / Don't:** after any provider change, run one real call with a key; a fallback hides a dead
model. Check `GET https://api.groq.com/openai/v1/models` before picking a model name.
