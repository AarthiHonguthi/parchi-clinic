# 0004: Pharmacist packs an approved Rx and stock updates correctly

> **STATUS: PLAN.** Depends on 0003. Covers voice flow step 5.

## Goal

The pharmacist sees the packing list with photo and count per item, says "ready" or taps it,
stock is deducted oldest-expiry-first, a bill is shown, and a low-stock warning appears when an
item drops below its reorder level.

**Out of scope:** stock-in and photo upload screens (TODO), real payments.

**Done when:** (1) double tap on Ready deducts once, (2) expired batches are never picked,
(3) stock can never go negative.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | Give = one `BEGIN IMMEDIATE` transaction: re-read stock, check, write movements, write bill | Two devices can't oversell | Check in Python, then write |
| D2 | Client sends a `request_id`; unique index on `bill.request_id` | Idempotent Ready | Disable the button |
| D3 | Accepted phrases only: "ready", "ho gaya", "pack ho gaya". Anything else: "samjha nahi, dobara boliye" + buttons | Small command set is safe | LLM intent |

## Safety and fallbacks

- Non-negotiables touched: #4, #5, #9 (Ready enqueues the patient messages).
- No key: tap Ready; browser speech for the phrase.

## Steps

1. Stock interface: `available(medicine_id)`, `give(visit_id, request_id)`.
2. FIFO picker excluding expired in SQL.
3. Bill in paise.
4. Pharmacist screen and phrase matcher.
5. Tests: FIFO, expired excluded, idempotent give, negative stock refused, low-stock flag.

## Acceptance

- [ ] Same `request_id` twice gives one bill and one set of movements.
- [ ] "Stock updated" and low-stock warning shown.

## Outcome
