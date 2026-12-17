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

- [x] 0001 Seed shelf (12 medicines, expired batch, two sound-alikes) and 3 patients.
- [x] 0002 Shelf matcher + dose parser with unit tests.
- [ ] 0003 Doctor visit flow: consent, record, live transcript, extract, review, voice
      corrections, approve.
- [ ] 0004 Pharmacist: packing list, "ready" commands, FIFO deduct, bill, low-stock warning.
- [ ] 0005 Patient phone: voice note from template, medicine photos, patient voice reply into
      doctor's Messages tab, "pichli baar kya diya tha".
- [ ] Offline banner and local action queue.
- [ ] Eval set: recordings + written cases, report drug-name error rate.
- [ ] Demo video (3 min max) and pitch deck PDF.

## 2026-11-29: P0 build landed

- [x] Role-wise clinic dashboard (`/clinic`): compounder, doctor, pharmacist. Patient phone demo at `/phone`.
- [x] Groq Whisper + Llama with browser speech and rule parser fallbacks; browser voice for the patient note.
- [x] Approve gate on the server, FIFO give that skips expired batches, idempotent bill, low-stock warning.
- [x] "Same as last time", spoken phone numbers, drug-name error rate on the doctor dashboard.
- [x] Voice corrections ("Dolo nahi, Crocin") as structured edits. (plan 0003 D7)
- [ ] Voice corrections: one correction per sentence for now; "Dolo nahi Crocin, aur Azithral
      teen din" needs two tries. The rule parser has no dose word for "ek roz" (once a day).
- [ ] Pending balance follow-up ("aapki baaki dawai aa gayi") when stock arrives; stock-in screen.
- [ ] Course-end check-in, referral summary, reminders (deck: next steps).
- [ ] Test Groq Whisper on real Hinglish recordings; tune the dose-word hint and the rule parser.
- [ ] Deploy a live link (Render/Railway) with DAILY_*_LIMIT caps; record the demo video; write the deck.

## 2026-11-29: Follow-up and referral (plans 0008, 0009)

- [x] Course-end check-in with Theek hoon / Abhi theek nahi; no_reply after 2 days, never resent.
- [x] Compounder Follow-ups page: book a free follow-up (date + subah/shaam, next token), once per
      parchi, within 7 days of the course end. Doctor's queue shows "Free follow-up".
- [x] Referral: doctor says or types it, compounder asks consent, patient gets a 7-day read-only
      link with a print-to-PDF one-pager. Approved records only.
- [x] In-process worker (`app/worker/outbox.py`) runs the check-in sweep every minute.
- [x] `GROQ_LLM_MODEL` default `llama-3.3-70b-versatile` no longer exists on Groq; switch the
      default (qwen/qwen3.8-27b tested well on Hinglish).
- [ ] Open questions: follow-up window (7 days assumed), are new medicines at a follow-up free
      (assumed billed), can antibiotics be given partially without the doctor.
- [ ] "aapki baaki dawai aa gayi" when stock-in covers a pending item.

## 2026-11-29: Hackathon key rule

- [x] `.env.example` lists every setting; keys carry `your-...-here` placeholders.
- [x] `config.env()` treats empty, quoted-empty and placeholder values as "key not set", so a
      copied `.env.example` never shows "Voice and AI live".
- [x] `docker-compose.yml` uses `environment:` with `${VAR:-}` defaults instead of
      `env_file: required: false` (that needs Compose v2.24+).
- [x] If `/api/health` fails while the browser is online, the page says the server is
      unreachable and retries; "Internet nahi hai" only when the browser is offline.
- [ ] Verify `docker compose up` from a fresh clone with no `.env` (Docker not available on the
      machine this was built on).

## 2026-11-29: WhatsApp replies (plan 0010)

- [x] Webhook `/api/whatsapp/webhook`: signed POSTs only, verify handshake, dedupe.
- [x] Text and voice-note replies reach the doctor; check-in buttons and typed answers count.
- [x] Delivery failures reported by Meta mark the outbox row failed.
- [ ] Meta side: app secret, webhook URL + verify token, subscribe `messages` (README).
- [ ] Public HTTPS URL for the demo (cloudflared tunnel or deploy).
- [ ] Optional check-in template with quick replies, approved in WhatsApp Manager.
- [ ] Test end to end with a real phone once the token and webhook are set.

- [ ] WhatsApp: send the opening template only when no template went to that number in 24 h (now it precedes every batch).
- [x] Daily dose reminders by voice for patients who opt in (plan 0015: call, WhatsApp, both or none).
- [ ] WhatsApp: switch to a system-user token (expiry Never) before the live demo.
- [ ] The default English closing note repeats "Thank you for visiting" now that the PDF caption says it; reword the closing presets.
- [ ] The in-app /phone demo still speaks with the browser voice; it could play the same neural MP3 as WhatsApp.

- [ ] Reminder calls: an Indian number without the trial notice (Twilio upgrade, Exotel or Plivo India number) after the demo.
- [ ] Reminder calls: try Telugu speech on Twilio (`TWILIO_SPEECH_LANGS=hi,en,te`) with a real call; keypad works meanwhile.
- [ ] Reminder calls: Kannada sentences and word lists.
- [ ] Reminder calls: Web Push so the in-app call can ring a locked phone.
- [ ] Reminder calls: the doctor sees "not taken twice in a row" as a flag (no alerting yet, by decision).

## 2026-12-12: Sign up, real passwords, specialist doctors (plan 0012)

- [x] Sign up for any role; doctors pick a specialization. Staff ID or phone + hashed password; lockout after 5 tries.
- [x] Demo accounts DR-001 / CMP-001 / PH-001 keep working with `demo1234` (`DEMO_PASSWORD` overrides).
- [x] Compounder writes the problem; AI (keyword fallback) suggests specializations; only matching doctors shown.
- [x] One queue per doctor, enforced on every doctor visit route.
- [x] Accept phone numbers typed with a leading 0 at patient registration.
- [ ] Test the AI specialist suggestion on Render with the real Groq key (local runs used the keyword rules).
- [ ] Schedule "Arrived" and the sample visit still go to the shared (unassigned) queue; let the booking pick a doctor.
- [ ] Password reset (today: none). Set `SESSION_SECRET` on Render so sessions survive redeploys.

## 2026-12-12: Hospitals, appointment slip, referrals by Hospital ID (plan 0013)

- [x] Hospital is the top entity; create (Hospital ID + join code) or join at sign-up.
- [x] Appointment slip PDF (hospital, doctor, token, times, problem, fee) to the patient's WhatsApp.
- [x] Refer to another hospital by Hospital ID; "Referred to us" list in the target hospital.
- [ ] Render did not auto-deploy the 2026-12-12 push (still old code after 15 min); check Render's repo/branch and auto-deploy setting, or deploy manually.
- [ ] Hospital admin: rotate the join code, remove staff, edit hospital name/address.
- [ ] The /phone demo lists patients of every hospital; scope it or keep it demo-only.
- [ ] "Referred to us": one-click register of the referred patient into this hospital.
- [ ] Doctor can change their fee after sign-up.

## 2026-12-12: Sarvam speech-to-text (plan 0014)

- [x] Sarvam saaras:v4 first for clips and whole visits, Groq second, page fallback last.
- [x] Silence and key-term-list replies never reach a draft.
- [ ] Test with real doctor recordings (only generated voices so far); watch "Cetzine" -> "set sign".
- [ ] Sarvam credits: Rs 100 free; top up or remove SARVAM_API_KEY after the demo.
- [ ] Uploaded mp3/m4a whole recordings still use Groq; convert to WAV server-side to use Sarvam.
- [x] Pharmacist can add extra medicines while packing, with prices and a total; Ready bills them and updates stock (plan 0016).
- [ ] Clinic to verify the prices in `seed/shelf.json` (approximate MRP per tablet / bottle / tube).
- [x] Check-in answer sends a taken/missed medicine summary on WhatsApp; doctor Patients tab links to it (plan 0017).
- [ ] If the frontend runs on Vercel, add a `/s/:path*` rewrite to Render in its vercel.json.
- [ ] History link across hospitals: one patient record over ABHA, so a doctor at another hospital sees every visit (plan 0018 is per hospital).
- [x] Audit fixes: counts match lists, IST "today", approval gate back, doctor owns started visits, receive stock, sidebar badges on every page, HLD redrawn (docs/hld.html → docs/hld.png).
- [ ] Follow-ups "Booked" still lists past bookings where the patient never came; mark them no-show automatically.
- [ ] The pitch deck PDF still has the old HLD image; replace it with docs/hld.png.
