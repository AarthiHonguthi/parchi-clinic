# 0018: The patient gets one always-current link to their whole history

> **STATUS: DONE.** With every approved parchi, WhatsApp also carries a link to the patient's
> full history, which updates by itself after each new visit. Builds on 0011 (send on approval)
> and 0017 (dose summary). Follows `CLAUDE.md`.

## Goal

A patient with several conditions should never recite her medicines from memory. Each parchi
message ends with a link to her whole history: the medicines she is on now, then every
approved visit with complaints, medicines and the doses she took or missed. She can show it to
any doctor. The doctor opens the same page from the patient's record.

**Out of scope:** history across hospitals (each hospital's page shows its own visits; see
ABHA in TODO), a downloadable PDF file (the page has Print / Save as PDF), revoking a link.

**Done when:** (1) approval sends the link after the parchi and voice note, (2) the same link
shows a newly approved visit, (3) drafts never show, (4) the token is its own kind and expires,
(5) `ruff check .` and `pytest` green.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | Token keyed by patient, page built when opened | Always current without resending | Snapshot PDF per visit |
| D2 | Own token kind `history`, 90 days | Monthly chronic visits; each new parchi brings a fresh link | 7 days like the parchi; no expiry |
| D3 | "Medicines now" = course end (approval day + days - 1, IST) on or after today | The list a patient shows a new doctor | Only the latest visit |
| D4 | WhatsApp step `history` after `document` and `voice`, only with a public address | Meta must reach the page | Text fallback with a link that will not open |
| D5 | Doctor and pharmacist get a fresh link from `/api/patients/{id}/history-link` | See what the patient sees | Compounder (no access to records) |

## Where each concern lives

| Concern | Home |
|---|---|
| Token, page | `app/modules/documents` (`/h/{token}`) |
| Message text (hi, te, en) | `app/modules/extraction/words.py` |
| In-app message, outbox payload | `app/modules/messaging` |
| WhatsApp step | `app/worker/outbox.py` |

## Safety and fallbacks

- Rule 1: only approved or given visits are listed. Rule 10: the message is a fixed template.
- Rule 13: dates stored in UTC, shown in IST. Rule 14: `/h/{token}` added to the public list.
- No `PUBLIC_URL`: no WhatsApp history step; the in-app phone still shows the link.

## Outcome

Tests in `tests/test_history_link.py`. Hindi words added to `hindi_voice.py` (the template test
requires every Hindi word to have a Devanagari spelling).
