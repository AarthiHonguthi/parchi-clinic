# 0001: Demo clinic seeded with a realistic shelf and three patients

> **STATUS: PLAN.** Depends on 0000. Everything in 0002 to 0005 tests against this data.

## Goal

A fresh database has one clinic, its staff, a 12-item shelf built to exercise every matcher and
stock edge case, and three patients with one past visit each.

**Out of scope:** stock-in UI, photo upload UI.

**Done when:** (1) seed runs at startup only when the clinic table is empty, (2) shelf contains
every case listed below, (3) `pytest` green.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | Seed from `seed/shelf.json` and `seed/patients.json`, idempotent on empty DB | Readable, editable by non-coders | Hard-coded Python |
| D2 | Opening stock written as `stock_movement` rows with reason `opening` | Ledger stays the only source of quantity | A quantity column on batch |

## Shelf must include

- Dolo 650, Azithral 500, Pan 40, Cetzine, Amoxyclav 625, ORS.
- One expired batch (never picked).
- Two sound-alike names (for example Azithral / Azithromycin generic, or Pan 40 / Pan D).
- One item already near its reorder level.
- Each item: brand, salt, strength, form, colour, photo, batch, expiry, quantity, reorder level,
  price in paise, aliases.

## Steps

1. Write the two JSON files and medicine photos in `app/web/static/img/medicines/`.
2. `app/modules/shelf/seed.py` loads them in one transaction.
3. Call it from app startup after migrations.
4. Tests: counts, expired batch present, opening stock sums correctly.

## Acceptance

- [ ] Fresh DB has 12 medicines, 3 patients, 3 past visits.
- [ ] Restart does not duplicate seed data.

## Outcome
