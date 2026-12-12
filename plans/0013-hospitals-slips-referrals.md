# 0013: Hospitals as the top entity, appointment slip on WhatsApp, referrals by Hospital ID

> **STATUS: DONE.** Follows `CLAUDE.md`. Builds on plan 0012 (sign up, specialist doctors).

## Goal

Each hospital is its own space: its doctors, compounders, pharmacists, patients, shelf, stock and
messages. Staff create a hospital at sign-up (it gets a Hospital ID and a join code) or join one
with both. When the front desk sends a patient to a doctor, the patient gets an appointment slip
PDF on WhatsApp. A doctor can refer a patient to another hospital on Parchi by its Hospital ID.

**Out of scope:** hospital admin screens (rename, rotate join code, remove staff), paid plans.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | The `clinic` table is the hospital; every row already carries `clinic_id`. The current hospital is a context variable (`app/tenant.py`) set by auth `require()` from the signed-in staff member. | CLAUDE.md rule 15 made this a data change; no query rewrite per route. | Passing clinic_id through every function. |
| D2 | `require()` is async, so the hospital it sets is seen by later dependencies and the threadpool route. | A sync dependency runs in a copied context and its set would be lost. | Middleware that reads the cookie twice. |
| D3 | Public links (`/p`, `/a`, `/r`, check-in answers, `/phone`), the webhook and the workers look up the row's hospital and run inside `tenant.use()`. | Nobody is signed in there. | |
| D4 | Join needs Hospital ID **and** a 6-digit join code. Demo hospital: HSP-1001 / 246810. | Stops strangers joining by guessing an ID. | ID only. |
| D5 | New hospital copies the demo shelf. | Prescribing works at once in a demo. | Empty shelf. |
| D6 | Staff IDs and phones are unique across hospitals, so sign-in has no hospital field. | Simple sign-in. | Hospital ID on the login form. |
| D7 | Doctor's fee at sign-up; token per doctor per day (IST); expected time = 10 min per patient ahead; free follow-up shows Rs 0. | Only server-worked or front-desk fields reach the patient (rule 10 spirit). | |
| D8 | Slip goes through the outbox as kind `appointment` (template, then the PDF with the summary as caption; text when there is no PUBLIC_URL). Signed `/a/{token}/slip.pdf`, its own link kind. | Rule 9; a slip link must never open a parchi. | |
| D9 | Referral to a Hospital ID sets `to_clinic_id` and the place to that hospital's name; it shows in the target's "Referred to us" only after the patient agrees. | Consent before sharing. | |

## Outcome

2026-12-12: landed. 229 tests. Follow-ups in TODO.md.
