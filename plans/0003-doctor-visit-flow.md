# 0003: Doctor runs a visit by voice and approves a checked draft

> **STATUS: PLAN.** Depends on 0001, 0002. Covers voice flow steps 1 to 4 and 8.

## Goal

The doctor starts a visit with a phone number, records consent for new patients, talks
normally, ends the visit, reviews a colour-coded draft, corrects it by voice and approves.
At a later visit "isko pichli baar kya diya tha?" shows and reads the last prescription.

**Out of scope:** PDF (later), reminders (later).

**Done when:** (1) a typed visit goes draft to approved with no keys, (2) approve is refused by
the server while any item is yellow or red, (3) every draft edit lands in `draft_edit`.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | Browser records in chunks, server sends each to `stt.transcribe()` | Live transcript, Groq Whisper primary, browser fallback | One upload at the end |
| D2 | Low STT confidence or quiet chunk: grey line "saaf nahi suna", tap to repeat | Noise handling from the prompt | Drop the line |
| D3 | `llm.extract()` returns strict JSON; rule parser when no key | Schema output, no free text | Free-text parse |
| D4 | Patient-only medicine mentions go to "patient mentioned" | Wrong-speaker rule | Include and flag |
| D5 | Voice corrections ("Dolo nahi, Crocin", "Azithral teen din") become structured edits shown before approve | Doctor sees every change | Apply silently |
| D6 | Audio file deleted right after transcription | Privacy (CLAUDE.md #11) | Keep for replay |
| D7 | D5 as built: a rule parser (`extraction/corrections.py`, no model) reads one correction per sentence: replace, set dose/timing/days, remove, add. `POST /api/visits/{id}/correct` previews; `apply: true` re-reads the sentence against the current draft and applies it through the same edit functions as a tap, so every change lands in `draft_edit`. A new name the shelf can't match cleanly becomes a yellow (with options) or red row; approve stays blocked | Doctor sees every change before it happens; same safety checks as typing | LLM-parsed corrections |

## Where each concern lives

| Concern | Home |
|---|---|
| Visit state, consent, approve gate | `app/modules/visits` |
| Speaker labels, extraction, corrections | `app/modules/extraction` + `app/providers/llm.py` |
| Name matching | `app/modules/shelf` (via interfaces) |
| STT | `app/providers/groq.py`, browser speech fallback |

## Safety and fallbacks

- Non-negotiables touched: #1, #2, #3, #11, #12.
- No key: browser speech recognition, rule parser, browser TTS.
- Timeout: STT 10 s per chunk with 1 retry, LLM 15 s then rules.

## Steps

1. Visit routes: start, consent, append transcript line, end, get draft, edit item, approve.
2. Extraction pipeline: label, extract, match, check, store `ai_draft`.
3. Doctor screen: start, live transcript, draft card with green / yellow / red rows.
4. Voice correction path.
5. Last-prescription lookup and read-back.
6. Tests: approve gate, wrong-speaker case, edit logging, typed end-to-end visit.

## Acceptance

- [ ] No recording before consent for a new patient.
- [ ] Approve returns an error while any row is yellow or red.
- [ ] Combiflam said only by the patient never appears in the Rx.

## Outcome
