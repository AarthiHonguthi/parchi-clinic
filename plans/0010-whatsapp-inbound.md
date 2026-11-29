# 0010: Patients' WhatsApp replies reach the clinic

> **STATUS: DONE.** Depends on 0005 (WhatsApp sending), 0008 (check-in). Follows `CLAUDE.md`.

## Goal

What a patient sends on real WhatsApp (text, voice note, check-in button) lands in the app the
same way a `/phone` reply does: in the doctor's patient replies, in the referral summary, and as
the check-in answer that puts them on the compounder's follow-up list.

**Out of scope:** photos and documents from patients, two-way chat from the clinic screen.

**Done when:** (1) unsigned requests are refused, (2) a text, a voice note and a button each land
correctly, (3) a check-in can only be answered from its own patient's number, (4) duplicates
count once, (5) `ruff check .` and `pytest` green.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | New `inbox` module owns the webhook and `inbound_message`; it calls messaging, followups and visits through their interfaces | messaging and followups already import each other's direction one way; a webhook inside either would make an import cycle | Webhook inside messaging |
| D2 | Every POST needs a valid `X-Hub-Signature-256` from `WA_APP_SECRET`; without the secret the webhook answers 503 | A fake "abhi theek nahi" would book a follow-up; a fake reply would reach a referral | Trust any POST |
| D3 | Answer 200 at once, process in a background task | Voice download and Whisper take time; Meta retries on a slow reply | Process inline |
| D4 | Dedupe on Meta's message id; mark only after processing | Meta retries; a crash mid-way should be retried, not lost | Mark first |
| D5 | Voice notes: download, Whisper, keep only the text; audio never stored (CLAUDE.md #11) | Privacy | Keep the audio |
| D6 | Check-in: approved template with quick replies when `WA_CHECKIN_TEMPLATE` is set (works days later), else opening template plus reply buttons (work within 24 hours). A typed answer also counts while a check-in is open; "not better" words are checked before "better" | Meta allows only templates outside the 24-hour window | Plain text only |
| D7 | Button payload `checkin:<id>:ok|not_ok`; the sender's number must own that check-in | One number must not answer another patient's check-in | Trust the id |
| D8 | Worker keeps every id Meta returns in `payload.wamids`; a `failed` status marks that outbox row failed with Meta's reason | `sent` only meant "Meta accepted" before | Ignore statuses |

## Acceptance

- [x] Unsigned or wrongly signed POST: 401; no secret: 503; verify handshake: challenge back.
- [x] Text, voice note (no key: marked unheard), button and typed check-in answers.
- [x] Someone else's check-in cannot be answered. Duplicate counts once. Unknown number ignored.
- [x] Failed delivery status marks the outbox row failed.

## Outcome

2026-11-29: landed with `tests/test_whatsapp_inbound.py` (14 tests). Needs a public HTTPS URL
and the Meta-side webhook setup (README) before it receives anything for real.
