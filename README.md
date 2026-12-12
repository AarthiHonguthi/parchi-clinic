# పర్చీ · पर्ची · Parchi Clinic

**The doctor talks. The patient just listens.**

In a small-town clinic the doctor also runs the medicine shelf. The parchi is handwritten, the medicine names are in English, and many older patients cannot read either. They go home with a strip of tablets and a memory of "white one in the morning, I think".

Parchi listens to the consultation in Telugu, Hindi or English, finds each medicine on **this clinic's own shelf**, and flags anything it is unsure of. The doctor approves, the pharmacist packs, stock is deducted, and the patient gets the parchi PDF and a **voice note in their own language** on WhatsApp: *"ఈ తెల్ల మాత్ర, Azithral 500, ఉదయం మాత్రమే, భోజనం తర్వాత, 3 రోజులు."*

> Built for the Scaler × Wispr Flow hackathon *India Runs on Voice*, Healthcare track, by **Team Waveloom**.

**▶ Demo video:** https://www.youtube.com/watch?v=elc9_UMuScc · **Pitch deck:** [docs/Parchi-Clinic-Pitch-Deck.pdf](docs/Parchi-Clinic-Pitch-Deck.pdf)

| | |
|---|---|
| **Who** | Dispensing doctors in small towns: one doctor, one compounder at the front desk, one shelf, a queue of patients who speak Telugu or Hindi. |
| **Problem** | Handwritten parchis, English medicine names, shelf stock kept in the head. Patients who cannot read forget the dose by evening. |
| **Why voice** | The consultation is already spoken. Parchi turns that talk into the prescription, and turns the prescription back into speech for the patient. |

### What the patient gets on WhatsApp

<img src="docs/whatsapp.png" alt="Real WhatsApp delivery: parchi PDF with a thank-you caption in English and Telugu, then a 27-second Telugu voice note" width="620">

Two messages, sent from a real run: the parchi PDF with a thank-you line and the time of the visit, then the voice note as real audio in a free neural Telugu voice.

---

## Run it (no keys needed)

```bash
docker compose up --build
```

Open **http://localhost:8000** and sign in with a demo account (DR-001, CMP-001, PH-001, password `demo1234`), or **Create an account** for any role: register a new hospital (you get a Hospital ID and join code) or join one with both. Each hospital's staff, patients and stock are separate. Doctors pick a specialization and fee; at registration the compounder writes the problem, Parchi shows only the doctors who fit it, and the patient gets an appointment slip PDF (token, expected time, fee) on WhatsApp. Doctors refer patients to other hospitals by Hospital ID.

* No `.env` and no API keys needed. The screen says which keys are missing, and every feature falls back: browser speech for speech-to-text, a rule parser for extraction, the in-app patient phone at **/phone** for WhatsApp.
* To use real providers, copy `.env.example` to `.env` and fill in the keys you have. All are free tier.
* Port 8000 taken? Set `PORT=8080` in `.env`.

---

## One visit, end to end

| # | Who | Says or does | Parchi does |
|---|---|---|---|
| 1 | Compounder | Registers the patient, language **తెలుగు** | Asks for consent in Telugu: *మీ పర్చీ కోసం రికార్డ్ చేయవచ్చా?* Stores it with a timestamp before any recording |
| 2 | Patient | *Doctor garu, rendu rojula nundi jwaram, gonthu noppi* | Labels the line **Patient**. Notes the complaint: fever and sore throat for 2 days |
| 3 | Doctor | *azee thral 500 roju okati, tinna tarvata, moodu rojulu* | 🟢 **Azithral 500**, once a day, after food, 3 days, 3 tablets |
| 4 | Doctor | *pan ek subah khali pet paanch din* | 🟡 **Pan 40 or Pan-D?** Two medicines are too close. The doctor taps one |
| 5 | Patient | *maa intlo combiflam undi, adi vesukovacha?* | Goes under **patient mentioned**, never into the prescription |
| 6 | Doctor | Presses **Approve** | Refused (HTTP 409) while any line is yellow or red. Every edit is logged |
| 7 | Pharmacist | Packs and presses **Ready** (or says *"ho gaya"*) | One transaction: oldest expiry first, expired batches skipped, stock ledger rows and the WhatsApp outbox row written together |
| 8 | Patient's phone | | Parchi PDF + Telugu voice note on WhatsApp (screenshot above) |

The audio is deleted after transcription. Only the transcript and the structured record are kept.

### The doctor says a medicine, Parchi finds it on the shelf

Every name is matched only against the medicines this clinic has, by spelling and by sound. Anything unsure is flagged, never guessed.

| Doctor says | Parchi picks | | Why |
|---|---|---|---|
| *azee thral* | Azithral 500 | 🟢 | Sounds the same: phonetic key `ajtrl` = `ajtrl`, score 95. Next best, ORS, is far behind |
| *Crosin* | Crocin 500 | 🟢 | Sounds the same, score 95 |
| *Paracetamol 500* | Crocin 500 | 🟢 | Same salt and strength on this shelf |
| *Pan* | Pan 40 or Pan-D? | 🟡 | Two medicines tie at 90. The doctor taps one |
| *zeefi* | Azithral 500 or Zifi 200? | 🟡 | Both score 67, too close to choose |
| *Combiflam* | nothing | 🔴 | Not on this shelf. Never added silently |

### The patient hears it in their own language, by colour

The voice note says what each medicine looks like, because the patient may not be able to read the name. It is a fixed template filled only with what the doctor approved. No AI-written text reaches a patient.

| Medicine | తెలుగు | हिंदी | English |
|---|---|---|---|
| Azithral 500, morning, after food, 3 days | ఈ తెల్ల మాత్ర, Azithral 500, ఉదయం మాత్రమే, భోజనం తర్వాత, 3 రోజులు. | Ye safed goli, Azithral 500, sirf subah, khane ke baad, teen din. | This white tablet, Azithral 500, morning only, after food, for 3 days. |
| Montair LC, night, 5 days | ఈ గులాబీ మాత్ర, Montair LC, రాత్రి మాత్రమే, 5 రోజులు. | Ye gulabi goli, Montair LC, sirf raat, paanch din. | This pink tablet, Montair LC, night only, for 5 days. |
| ORS, when needed | ఈ నారింజ ప్యాకెట్, ORS, అవసరమైనప్పుడు మాత్రమే. | Ye narangi packet, ORS, zaroorat padne par. | This orange sachet, ORS, only when needed. |
| Alex Syrup 5 ml, three times, 5 days | ఈ ఎర్ర సిరప్, Alex Syrup, 5 ml, ఉదయం, మధ్యాహ్నం, రాత్రి, భోజనం తర్వాత, 5 రోజులు. | Ye laal syrup, Alex Syrup, 5 ml, subah, dopahar aur raat, khane ke baad, paanch din. | This red syrup, Alex Syrup, 5 ml, morning, afternoon and night, after food, for 5 days. |

Every line in these tables is real output from the app on the demo shelf.

---

## When things go wrong

| Situation | What Parchi does |
|---|---|
| Medicine name heard badly | Matched by sound against this shelf. Below 85, or the top two within 8 points: 🟡, the doctor picks |
| Medicine not on the shelf | 🔴 *not on shelf*. Approve stays blocked until the doctor replaces or removes it |
| Dose or days missing | 🟡 *Missing dose and days*. Never filled in by a guess |
| Patient names a medicine | Listed under *patient mentioned*, never added to the prescription |
| Doctor presses Approve with a yellow line | Server refuses with 409. Hiding the button is not the check; the route is |
| Batch expired | Excluded in the query. Stock is taken from the oldest batch that is still good |
| Pharmacist taps Ready twice | Same `request_id`, so stock is deducted once |
| No Groq key, or Groq down | Browser speech recognition, then the rule parser |
| Neural voice fails | The same words go as a text message |
| WhatsApp down, or no key | Outbox retries with backoff, 5 tries, never sends a step twice. The in-app phone always works |
| Patient replies on WhatsApp | Text or voice note reaches the doctor (voice is transcribed, audio not kept). Check-in buttons *Theek hoon / Abhi theek nahi* |

---

## Guardrails

**Safe**
- **AI understands, code decides, doctor approves.** The LLM only labels speakers and writes down medicine names as heard. The shelf matcher picks the medicine, and only from this clinic's shelf.
- **The doctor approval gate is on the server.** Nothing reaches the pharmacist or the patient before it.
- **Fixed voice-note templates.** The patient only ever hears approved fields.
- **Reminders only if the patient chooses.** Call, WhatsApp, both or none (the default). Saathi only asks; the answers are patient-reported and never change the prescription.

**Trustworthy**
- **Stock is a ledger.** `stock_movement` is append-only. Quantity is `SUM(delta)`. No UPDATE, no DELETE.
- **Every draft edit is logged**, so the drug-name error rate can be measured. An approved visit is never edited in place.
- **Consent before recording**, stored with a timestamp. Audio deleted after transcription. No audio or transcripts in logs.
- **Money in integer paise.** Never float.

**Scalable**
- **Modular monolith.** One FastAPI process, one SQLite file, one container. Modules talk only through `interfaces.py`, enforced by a test.
- **Every table has `clinic_id`.** A second clinic is a data change, not a migration.
- **Vendors at the edge.** Groq, WhatsApp, Twilio and the voice live only in `app/providers/`, each with a timeout, retry budget and fallback. Free tiers only (Twilio's free trial credit for real reminder calls).

---

## Architecture

![Parchi Clinic high-level design](docs/hld.png)

| Path | What it is |
|---|---|
| [`app/modules/visits`](app/modules/visits) | Consent, transcript, draft, the approve gate |
| [`app/modules/extraction`](app/modules/extraction) | Transcript to draft: speakers, items, dose parser, rule fallback, voice-note templates |
| [`app/modules/shelf`](app/modules/shelf) | Medicines and the fuzzy + phonetic matcher |
| [`app/modules/stock`](app/modules/stock) | Append-only ledger, oldest expiry first, bills |
| [`app/modules/messaging`](app/modules/messaging) | Patient messages, outbox rows |
| [`app/modules/documents`](app/modules/documents) | Parchi PDF and signed links |
| [`app/modules/followups`](app/modules/followups), [`reminders`](app/modules/reminders) | Check-ins and dose reminders |
| [`app/modules/inbox`](app/modules/inbox) | WhatsApp webhook, signature checked |
| [`app/modules/auth`](app/modules/auth) | Staff login, `require(role)` on every staff route |
| [`app/providers`](app/providers) | Groq (speech-to-text, extraction), WhatsApp, neural voice |
| [`app/worker`](app/worker) | Outbox sender and check-in scheduler |
| [`migrations`](migrations) | Numbered SQL migrations |
| [`tests`](tests) | 247 tests on a real SQLite database, no mocks of our own code |

---

## Medicine reminders: Saathi calls

The patient chooses at the front desk: **a call**, **a WhatsApp message**, **both** (call first, WhatsApp if missed) or **none**. At each dose time (8 am, 1 pm, 8 pm) Saathi, the clinic's automatic helper, asks about every medicine due then, in the patient's language.

| Saathi says (Hindi) | Patient | Saved as |
|---|---|---|
| *Ye safed goli, Dolo 650, khane ke baad. Kya aapne ye dawai le li?* | "haan, le li" | Taken |
| | "baad mein le lungi" | Not yet, and Saathi repeats how to take it |
| | "nahi" | Not taken, and Saathi repeats how to take it |
| | (nothing clear, twice) | Not clear. Never guessed. |
| (phone not picked up, twice, 5 min apart) | | Not answered |

| Telugu | Hindi | English |
|---|---|---|
| అవును / వేసుకున్నాను | haan / le li | yes / took it |
| తర్వాత / ఇంకా లేదు | baad mein / abhi nahi | later / not yet |
| లేదు / వేసుకోలేదు | nahi / bhool gaya | no / forgot |

- **The call** rings for real through a Twilio trial when `TWILIO_*` and `PUBLIC_URL` are set (answer by voice or keypad: 1 yes, 2 later, 3 no). Without them it rings on `/phone`: open it on a phone, tap **Enable reminder calls**, keep the screen on.
- **Every sentence is fixed text** filled with approved fields, spoken in a free neural voice made before the phone is picked up. The browser voice is the fallback.
- **The history is add-only.** At most two calls per dose time, guaranteed by the database. The doctor sees it on the patient page; the front desk sees live calls on **Reminders**.
- Demo tip: `REMINDER_RETRY_SECONDS=20` so the second call comes after 20 seconds, not 5 minutes. **Send reminder now** starts one immediately.

---

## WhatsApp setup (optional)

<details>
<summary>Send the real PDF and voice note to a phone</summary>

With `WA_TOKEN`, `WA_PHONE_NUMBER_ID` and `PUBLIC_URL` set, pressing **Ready** on the pharmacist screen sends the patient two messages: the parchi PDF with a thank-you caption (Meta fetches it from `PUBLIC_URL`), then the voice note as audio. If the audio cannot be made, the same words go as text. Without `PUBLIC_URL` it falls back to text messages. Without the keys, `/phone` stays the channel.

1. Create an app at developers.facebook.com and add the WhatsApp product.
2. In WhatsApp > API Setup copy the access token (`WA_TOKEN`; the temporary one lasts 24 hours, a System User token can be set to never expire) and the Phone number ID (`WA_PHONE_NUMBER_ID`).
3. Add the patient's number as a test recipient and confirm the code Meta sends.
4. From that phone, message the test business number once. Free-form messages are only allowed within 24 hours of the patient's last message.
5. Give the app a public HTTPS address, for example `cloudflared tunnel --url http://localhost:8000`, and put it in `PUBLIC_URL`.
6. Restart. `/api/health` shows `whatsapp: true`.

`GET /api/messages/outbox/{visit_id}` shows `in_app`, `pending`, `sent` or `failed` with the reason.
</details>

<details>
<summary>Receive replies (webhook)</summary>

1. Put a long random string in `WA_VERIFY_TOKEN` and the app secret (Meta app > App settings > Basic) in `WA_APP_SECRET`. Restart.
2. Meta app > WhatsApp > Configuration > Webhook: callback `https://<public address>/api/whatsapp/webhook`, verify token = `WA_VERIFY_TOKEN`. Subscribe to `messages`.
3. Optional: a check-in template with one variable (the name) and two quick-reply buttons, "Theek hoon" and "Abhi theek nahi". Put its name in `WA_CHECKIN_TEMPLATE`.

Every POST must carry Meta's `X-Hub-Signature-256`. Without `WA_APP_SECRET` the webhook answers 503 and reads nothing. Unknown numbers are ignored, and a message Meta sends twice is stored once.
</details>

---

## Local dev

```bash
python -m venv .venv
.venv/Scripts/activate        # Mac/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
pytest
ruff check . && ruff format --check .
```

## License

MIT. See [LICENSE](LICENSE).


### Speech-to-text: Sarvam first, Groq second

Set `SARVAM_API_KEY` (free Rs 100 credits at dashboard.sarvam.ai) for better Hindi, Hinglish and Telugu. Without it, or when Sarvam fails or reaches its daily cap (`DAILY_SARVAM_LIMIT`, default 600 clips), Groq Whisper is used. `/api/health` shows `speech_provider`. See plan 0014.
