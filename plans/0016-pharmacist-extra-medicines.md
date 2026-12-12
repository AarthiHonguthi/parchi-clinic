# 0016: Pharmacist adds extra medicines while packing

> **STATUS: DONE.** The pharmacist can add tablets or syrups a customer asks for at the counter, with prices, and Ready bills them and updates stock. Follows `CLAUDE.md`.

## Goal

While packing, customers often ask for something extra. The pharmacist taps "Add medicine", types a name, picks it from the shelf, sets a quantity and sees the price (unit x qty) and a running total to tell the customer. Ready then takes the stock and bills everything.

**Out of scope:** extras reaching the patient's parchi, voice note, check-in or reminders; adding medicines that are not on the shelf (use Shelf and stock first).

**Done when:** (1) extras show with price and total on the packing card, (2) Ready deducts stock oldest-expiry-first and the bill includes them, (3) `ruff check .` and `pytest` green.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | Extras live in a new table `pack_extra`, not in `rx_item` | An approved prescription is never edited in place (CLAUDE.md); the doctor's parchi, voice note and reminders stay exactly what the doctor approved | Adding rows to `rx_item` |
| D2 | `give()` takes extras through the same `_take` helper as prescribed items | One FIFO, expired-excluded path; short stock leaves the rest pending, same as today | A second deduction path |
| D3 | One row per (visit, medicine); adding again sets the quantity | Keeps the card simple and the bill one line per medicine | Duplicate rows |
| D4 | Pharmacist only, approved visits only, each change writes an `audit` row | Same rules as packing | Open to every role |
| D5 | Seed grows from 14 to 40 medicines with per-unit prices | Pharmacist search needs a real shelf; prices are approximate MRP and must be checked by the clinic | Free-text medicines |

## Where each concern lives

| Concern | Home |
|---|---|
| Table | `migrations/013_pack_extras.sql` |
| Add, remove, bill, stock | `app/modules/stock/service.py`, `router.py` |
| UI | `app/web/static/js/clinic.js` (`packCard`, `packingPage`) |
| Seed | `seed/shelf.json` |

## Safety and fallbacks

- Non-negotiables touched: stock ledger stays append-only and idempotent through `request_id`; money stays integer paise; staff routes use `require("pharmacist")`.
- No-key path: nothing here needs a key.

## Outcome

Tests in `tests/test_pack_extras.py`. Checked in the browser against a fresh local database: extra added from the dropdown, quantity changed, Ready billed it and the shelf dropped by the same amount.
