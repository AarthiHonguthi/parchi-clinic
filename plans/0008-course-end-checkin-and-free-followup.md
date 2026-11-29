# 0008: Patients who are not better get a free follow-up, booked by the compounder

> **STATUS: DONE.** Depends on 0003 (approve), 0005 (patient phone). Follows `CLAUDE.md`.

## Goal

After the last dose day the patient gets one message, "Ab kaisa lag raha hai?", with two
buttons. "Abhi theek nahi" puts them on the compounder's follow-up list. The compounder books
one free follow-up on the same parchi; the doctor's queue shows it as a free follow-up with the
old parchi and the patient's reply.

**Out of scope:** per-dose reminders, slot buttons for the patient, real WhatsApp delivery.

**Done when:** (1) approve creates one check-in, (2) "not ok" lists the patient for booking,
(3) one booking per parchi, inside the window, (4) the follow-up visit links to the old parchi,
(5) `ruff check .` and `pytest` green.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | One `reminder` row with `kind='checkin'`, due 09:00 IST the day after the longest course ends | One message, at a sane hour | One per medicine |
| D2 | No answer in 2 days: `visit.feeling='no_reply'`, never resent | Prompt: one message only | Nag again |
| D3 | Free follow-up valid 7 days after the course ends (`WINDOW_DAYS`) | Open question; 7 is a common clinic rule | No limit |
| D4 | Compounder picks a date and subah or shaam; token is the next number for that session | Matches how small clinics run | Fixed clock slots |
| D5 | Booking creates `appointment` (fee 0, unique per parchi); the next enqueue of that patient links `parent_visit_id` and marks it arrived | No new screen for the doctor | Separate follow-up queue |
| D6 | In-process worker every 60 s plus a sweep on `GET /api/followups`; "Send now (demo)" skips the wait | Works without cron; demo in seconds | External scheduler |
| D7 | Logic lives in a new `followups` module; it reaches visits and messaging only through their interfaces, and the visits router calls it after approve and enqueue | Keeps module seams; no import cycle | Put it inside `visits.service` |

## Where each concern lives

| Concern | Home |
|---|---|
| Check-in, answers, booking, queue tag | `app/modules/followups` |
| Feeling, follow-up link | `app/modules/visits` (interfaces) |
| Messages and outbox rows | `app/modules/messaging` (interfaces) |
| Timer | `app/worker/outbox.py` |
| Screens | compounder Follow-ups page, doctor consult card, patient phone buttons |

## Safety and fallbacks

- Non-negotiables touched: #9 (outbox, dedupe per check-in and booking), #10 (fixed templates),
  #13 (UTC storage), audit rows for every state change.
- No key needed. Without a WhatsApp token the patient phone screen is the channel.

## Acceptance

- [x] Approving twice still gives one check-in.
- [x] Check-in sends once; the worker closes unanswered ones as `no_reply`.
- [x] "Theek hoon" cannot be booked; "Abhi theek nahi" can, once, inside the window.
- [x] Follow-up visit gets `parent_visit_id` and shows "Free follow-up" in the queue.

## Outcome

2026-11-29: landed with `tests/test_followups.py`. Consultation is free; new medicines are
billed as usual (assumed, open question in the handoff).
