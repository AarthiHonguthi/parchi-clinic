# 0005: Patient gets a Hindi voice note with medicine photos, and can reply

> **STATUS: PLAN.** Depends on 0004. Covers voice flow steps 6 and 7.

## Goal

After Ready, the patient's phone (mock WhatsApp screen) gets a Hindi voice note built from a
fixed template plus a photo of each medicine. The patient can reply with a voice note that is
transcribed into the doctor's Messages tab next to their history.

**Out of scope:** real WhatsApp delivery (adapter stub only), automatic follow-ups, reminders.

**Done when:** (1) voice note text comes only from the template and approved fields,
(2) messages go through the outbox, (3) a patient reply shows in the doctor's Messages tab.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | Template: "Ye {colour} goli, {brand}, {timing}, {food}, {days} din." | No free LLM text to patients | LLM-written note |
| D2 | Sarvam Bulbul for audio, browser TTS when no key; text always shown under audio | Patient may not read; text helps family | Audio only |
| D3 | All sends via `outbox` with `dedupe_key` | Crash never double-sends | Inline send |
| D4 | Mock WhatsApp screen in-app is the no-key path | Demo works with no WA token | Require WA sandbox |
| D5 | Supersedes "no automatic follow-up messages": exactly one automatic message per parchi, the course-end check-in (plan 0008). Booking confirmations and referral links follow a staff action, never a timer | Round 2 prompt asks for the check-in | Daily reminders |

## Safety and fallbacks

- Non-negotiables touched: #9, #10, #11.
- WhatsApp: 5 tries with backoff, then marked failed and shown to staff.

## Steps

1. Template builder with tests (Hindi number words, timing words).
2. Outbox worker loop in app lifespan.
3. Patient phone screen: chat bubbles, audio, photos, record reply.
4. Reply: STT, store in `patient_message`, show in doctor Messages tab.

## Acceptance

- [ ] Example output: "Ye safed goli, Dolo 650, subah aur raat, khane ke baad, paanch din."
- [ ] No automatic follow-up messages except the one course-end check-in (D5, plan 0008).

## Outcome
