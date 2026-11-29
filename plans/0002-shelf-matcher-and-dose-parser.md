# 0002: Spoken medicine names and doses resolve to shelf items, or get flagged

> **STATUS: PLAN.** Depends on 0001. The safety-critical code. Pure functions, heavy tests.

## Goal

Given a name as heard ("Azee thral") and a dose phrase ("subah shaam paanch din"), return a
shelf match with a colour (green / yellow / red) and a normalised dose, or leave the field
empty and flag it.

**Out of scope:** LLM extraction (0003 calls this).

**Done when:** (1) every case in the table below has a test, (2) no code path returns a
`medicine_id` that is not on the shelf, (3) `pytest` green.

## Decisions

| # | Decision | Why | Rejected |
|---|---|---|---|
| D1 | Match order: exact brand, alias, salt, then phonetic key + rapidfuzz ratio | Cheapest and most certain first | Embedding search (hard to explain, overkill) |
| D2 | Yellow if best score below threshold or top two within a margin; show top 2 | Flag, never guess (CLAUDE.md #3) | Pick the top hit |
| D3 | Red if not on shelf, out of stock, or only expired batches | Doctor must see it before approve | Silent skip |
| D4 | Dose parser is rule-based, Hindi and English number words | Works with no key; testable | LLM-only doses |

## Cases to test

| Input | Expected |
|---|---|
| "Dolo" | Dolo 650, green |
| "Azee thral" | Azithral 500, green or yellow, never another drug |
| "Combiflam" (not on shelf) | red, "stock mein nahi hai" |
| sound-alike pair | yellow, both options shown |
| "subah shaam" | 1-0-1 |
| "teeno time" | 1-1-1 |
| "raat ko ek" | 0-0-1 |
| "paanch din" / "five days" | 5 |
| no days said | days empty, highlighted |

## Steps

1. `app/modules/shelf/matcher.py`: normalise, phonetic key for Hinglish spellings, score.
2. `app/modules/extraction/dose.py`: dose, timing, days, unit.
3. Expose both through each module's `interfaces.py`.
4. Tests for every row above.

## Acceptance

- [ ] All table cases pass.
- [ ] Thresholds live in one place and are recorded in `learnings.md` with how we chose them.

## Outcome
