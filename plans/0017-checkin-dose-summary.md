# 0017: Course-end check-in sends what the patient took and missed

> **STATUS: DONE.** When the patient answers the course-end check-in, WhatsApp also gets a per-medicine summary of doses taken and missed; the doctor's Patients tab links to the same summary. Builds on plans 0008 and 0015. Follows `CLAUDE.md`.

## Goal

On the last day the patient is asked how they feel. Either answer is followed by a short WhatsApp text of what they took and missed. "Abhi theek nahi" also says the revisit is free, on the same parchi. The doctor opens the same summary from Patients.

**Out of scope:** a PDF summary, a new migration, changing the check-in time or the booking flow.

**Done when:** (1) both answers send the summary once, (2) not-ok text says free revisit on the same parchi, (3) doctor Patients tab has an Open link, (4) `ruff check .` and `pytest` green.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | Summary is WhatsApp text, no link or PDF | Asked for WhatsApp message only; works without PUBLIC_URL | PDF attachment |
| D2 | Counts come from `dose_event` per visit; missed = not answered, unclear, later | Add-only history already exists | New table |
| D3 | Link is `/s/{token}`, own signed kind, 7 days; Patients tab asks for fresh links on each load | Same pattern as parchi and slip links | Unsigned id URL |
| D4 | Doctor only sees the link column | Doctor dashboard request | All staff |

## Where each concern lives

| Concern | Home |
|---|---|
| Counts per medicine | `reminders.service.visit_summary` (via `interfaces`) |
| Message text, send on answer, link map | `followups.service` |
| Signed link and page | `documents` |

## Safety and fallbacks

- Rule 2 and dose_event stay add-only. Nothing is written except outbox rows.
- No reminders answered: the message says no record, never a made-up count.
- No WhatsApp key: the text shows on /phone like every other message.

## Outcome

Tests in `tests/test_dose_summary.py`.
