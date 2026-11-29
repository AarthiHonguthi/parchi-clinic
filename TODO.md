# TODO.md (running backlog)

The one running backlog. Append open items, check them off `[x]` when done, **never delete**.
Group items under a dated `## YYYY-MM-DD: title` heading. `learnings.md` records why;
this records what is left.

---

## 2026-11-29: Foundation (plan 0000)

- [x] Repo layout, module folders, FastAPI app, `/api/health` with key status.
- [x] SQLite schema (`migrations/001_init.sql`) with `clinic_id` on every table.
- [x] Dockerfile + compose, `.env.example`, health and architecture tests.
- [ ] Verify `docker compose up` from a fresh clone on Windows.

## 2026-11-29: v1 build (plans 0001 to 0005)

- [ ] 0001 Seed shelf (12 medicines, expired batch, two sound-alikes) and 3 patients.
- [ ] 0002 Shelf matcher + dose parser with unit tests.
- [ ] 0003 Doctor visit flow: consent, record, live transcript, extract, review, voice
      corrections, approve.
- [ ] 0004 Pharmacist: packing list, "ready" commands, FIFO deduct, bill, low-stock warning.
- [ ] 0005 Patient phone: voice note from template, medicine photos, patient voice reply into
      doctor's Messages tab, "pichli baar kya diya tha".
- [ ] Offline banner and local action queue.
- [ ] Eval set: recordings + written cases, report drug-name error rate.
- [ ] Demo video (3 min max) and pitch deck PDF.
