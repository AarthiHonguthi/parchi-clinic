# 0012: Staff sign up with real passwords, and the right specialist for each patient

> **STATUS: DONE.** Real sign-up and sign-in, doctor specializations, AI-suggested specialist
> at the front desk, one queue per doctor. Follows `CLAUDE.md`.

## Goal

Anyone joining the clinic creates an account (name, role, phone, password; a doctor also picks a
specialization) and signs in with a real password. At registration the compounder writes the
patient's problem; Parchi suggests the matching specialization and shows only the doctors who
have it. The patient goes into that doctor's own queue.

**Out of scope:** more than one clinic, password reset by SMS, admin approval of new accounts.

**Done when:** (1) any-password sign-in is gone, (2) a new doctor can sign up and sees only their
own patients, (3) the compounder sees only matching doctors for a problem, with or without a
Groq key, (4) `ruff check .` and `pytest` green.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | Anyone can sign up for any role; everyone joins the one clinic. | Demo clinic, single tenant (`CLINIC_ID`). | Admin-created accounts; signup that creates a clinic (multi-tenant). |
| D2 | Passwords hashed with stdlib `hashlib.scrypt`, per-user salt. 5 wrong tries lock the account for 15 minutes. | No new dependency; the auth docstring always promised hashed passwords with lockout. | bcrypt/argon2 packages. |
| D3 | Demo accounts DR-001, CMP-001, PH-001 keep working with password `demo1234` (`DEMO_PASSWORD` overrides), set at startup only when they have no password yet. | Judges and the demo need a known login. | Removing demo accounts. |
| D4 | Sign in with staff ID **or** phone. Sign-up gives the next staff ID (DR-002, CMP-002...). | The staff ID is short to type at the desk; phone is easy to remember. | Email login. |
| D5 | Specializations are a fixed list in `auth`. | The AI may only pick from it; nothing free-form reaches a filter. | Free-text specialization. |
| D6 | The AI (Groq chat, JSON) maps the problem to specializations from the list, in `extraction`. No key, timeout or error: a keyword rule table (Hindi/Telugu words included). General Physician is always a candidate. | "AI understands, code decides"; works with no keys (#6). | Letting the AI pick a doctor by name. |
| D7 | `visit.doctor_id` is set at enqueue. A doctor's queue shows their own visits plus unassigned ones (schedule arrivals, old visits). Every `/api/visits/{id}` doctor route refuses another doctor's visit (403). | Separate queues, enforced on the server (#14). | Label only. |
| D8 | If no doctor has a suggested specialization, the compounder sees the General Physicians and can open "all doctors". | Never block a patient; the compounder decides. | Refusing to queue. |

## Where each concern lives

| Concern | Home |
|---|---|
| Sign up, passwords, lockout, specialization list, doctor list | `app/modules/auth` |
| Problem → specialization (AI + rules) | `app/modules/extraction/triage.py` |
| Doctor suggestion route, per-doctor queue, ownership check | `app/modules/visits` |
| Data | `migrations/009_signup_specialists.sql` |

## Safety and fallbacks

- Non-negotiables touched: #6 (no-key fallback for triage), #7 (Groq only via `providers/groq`), #14 (ownership checked on the server), #15 (`clinic_id` on staff rows), audit rows for signup and login.
- No-key / timeout / error path: keyword rules; the response says `source: "rules"`.

## Acceptance

- [x] Wrong password refused; 5 wrong tries lock the account.
- [x] Sign-up creates a doctor with a specialization; duplicate phone refused.
- [x] "skin rash" suggests Dermatologist doctors only (rules path tested).
- [x] Doctor B cannot open doctor A's visit; doctor A's queue has no visits of doctor B.

## Outcome

2026-12-12: landed as planned. Follow-ups in TODO.md.
