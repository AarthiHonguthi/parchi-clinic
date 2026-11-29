# 0009: A referral summary the next doctor can read, shared only with the patient's yes

> **STATUS: DONE.** Depends on 0003, 0004, 0005. Follows `CLAUDE.md`.

## Goal

The doctor says "isko district hospital refer kar do, <reason>" or fills two fields. The
compounder asks "Kya ye record doosre doctor ke saath share karein?". On yes the patient's
phone gets a read-only link to a one-page English summary that expires in 7 days.

**Out of scope:** sending a PDF file over real WhatsApp, a login for the receiving doctor.

**Done when:** (1) nothing is shared without a yes, (2) the summary uses approved records
only, (3) patient-mentioned medicines never appear as given, (4) the link expires,
(5) `ruff check .` and `pytest` green.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | A plain regex reads place and reason from the doctor's line; no model | "The LLM writes nothing new into the summary" | LLM summary |
| D2 | Summary is built at consent time from `visits.history()` (approved and given only): complaints, findings, diagnosis if said, every medicine with dose, days, qty given and date, patient replies, reason | Approved records only | Include drafts |
| D3 | Patient-mentioned medicines in their own section | Wrong-speaker rule (CLAUDE.md #2) | Mix into the table |
| D4 | Random 128-bit token, `/r/<token>`, no login, `expires_at` +7 days; 404 unknown, 410 expired | Read-only and short-lived | Permanent link |
| D5 | "Download PDF" is the browser's print-to-PDF of a one-page print layout | Hindi text prints correctly with no font files or PDF library | Server-side PDF |
| D6 | Text kept as spoken; labels in English | Never translate (CLAUDE.md) | Translate complaints |

## Safety and fallbacks

- Non-negotiables touched: #2, #9, #10, #11 (consent before sharing), audit rows on refer,
  share and decline.
- Every value on the page is HTML-escaped. The page sends `noindex` and `no-store`.

## Acceptance

- [x] Declined referral: no token, no message.
- [x] Shared referral: link on the patient phone, page shows Dolo but not Combiflam in the table.
- [x] Expired link returns 410; unknown token 404.

## Outcome

2026-11-29: landed with `tests/test_referrals.py`.
