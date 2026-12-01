# Parchi Clinic

Voice-first app for small-town clinics where the doctor also runs the medicine shelf. The doctor talks with the patient in Telugu, Hindi or English. Parchi matches every medicine to what is actually on this clinic's shelf, flags anything unsure, and the doctor approves. The pharmacist packs it, stock is deducted, and the patient gets the parchi PDF and a voice note in their own language on WhatsApp, so a patient who cannot read can still listen.

Built for the Scaler x Wispr "India Runs on Voice" hackathon by Team Waveloom.

![Parchi Clinic high-level design](docs/hld.png)

- **Demo video (3 min):** https://www.youtube.com/watch?v=elc9_UMuScc
- **Pitch deck:** [docs/Parchi-Clinic-Pitch-Deck.pdf](docs/Parchi-Clinic-Pitch-Deck.pdf)

## What it hears, what it says back

### 1. The doctor says a medicine, Parchi finds it on this clinic's shelf

Every name is matched only against the medicines this clinic has in stock, by spelling and by sound. Anything unsure is flagged, never guessed.

| Doctor says | Parchi picks | Status | Why |
|---|---|---|---|
| *azee thral* | Azithral 500 | 🟢 green | Sounds like it: phonetic key `ajtrl` = `ajtrl`, score 95. Next best is ORS at 67 |
| *Crosin* | Crocin 500 | 🟢 green | Sounds like it, score 95 |
| *Paracetamol 500* | Crocin 500 | 🟢 green | Same salt and strength on the shelf |
| *Pan* | Pan 40 or Pan-D? | 🟡 yellow | Two medicines tie at 90. The doctor taps one |
| *zeefi* | Azithral 500 or Zifi 200? | 🟡 yellow | Both score 67, too close to choose |
| *Combiflam* | nothing | 🔴 red | Not on this clinic's shelf. Never added silently |

The server refuses to approve while any line is yellow or red (HTTP 409). Hiding a button is not the check; the route is.

### 2. The patient hears it in their own language, by colour

Many patients cannot read the medicine names, so the voice note says what each medicine looks like. It is a fixed template filled only with what the doctor approved; no AI-written text reaches the patient.

| Medicine | Telugu | Hindi | English |
|---|---|---|---|
| Azithral 500, morning, after food, 3 days | ఈ తెల్ల మాత్ర, Azithral 500, ఉదయం మాత్రమే, భోజనం తర్వాత, 3 రోజులు. | Ye safed goli, Azithral 500, sirf subah, khane ke baad, teen din. | This white tablet, Azithral 500, morning only, after food, for 3 days. |
| Montair LC, night, 5 days | ఈ గులాబీ మాత్ర, Montair LC, రాత్రి మాత్రమే, 5 రోజులు. | Ye gulabi goli, Montair LC, sirf raat, paanch din. | This pink tablet, Montair LC, night only, for 5 days. |
| ORS, when needed | ఈ నారింజ ప్యాకెట్, ORS, అవసరమైనప్పుడు మాత్రమే. | Ye narangi packet, ORS, zaroorat padne par. | This orange sachet, ORS, only when needed. |
| Alex Syrup 5 ml, three times, 5 days | ఈ ఎర్ర సిరప్, Alex Syrup, 5 ml, ఉదయం, మధ్యాహ్నం, రాత్రి, భోజనం తర్వాత, 5 రోజులు. | Ye laal syrup, Alex Syrup, 5 ml, subah, dopahar aur raat, khane ke baad, paanch din. | This red syrup, Alex Syrup, 5 ml, morning, afternoon and night, after food, for 5 days. |

On WhatsApp it arrives as two messages: the parchi PDF with "Hi <name>, thank you for visiting <clinic> on <date, time>", then this voice note as real audio in a free neural voice (Telugu, Hindi or English).

Every line above is real output from the matcher and the voice-note templates on the demo shelf.

## Run

```
docker compose up
```

Open http://localhost:8000. No API keys needed. Features without a key fall back to browser speech, a rule-based parser and the in-app patient phone, and the screen shows which keys are missing.

To use real providers, copy `.env.example` to `.env` and fill in the keys.

## WhatsApp (optional)

With `WA_TOKEN` and `WA_PHONE_NUMBER_ID` set, pressing Ready on the pharmacist screen also sends the patient two messages on their real WhatsApp: the parchi PDF with a thank-you caption (needs `PUBLIC_URL` so Meta can fetch it), and the voice note as an audio message in a free neural voice in the patient's language. If the audio cannot be made, the same words go as text; without `PUBLIC_URL` it falls back to text messages. Without these keys nothing changes and `/phone` stays the channel.

Setup with Meta's free test number:

1. Create an app at developers.facebook.com, add the WhatsApp product.
2. In WhatsApp > API Setup copy the temporary access token (`WA_TOKEN`, lasts 24 hours; use a System User token for longer) and the Phone number ID (`WA_PHONE_NUMBER_ID`).
3. Add the patient's number as a test recipient ("To" list) and confirm the code Meta sends.
4. From that phone, send any message to the test business number once. Free-form messages (greeting, audio, list) are only allowed within 24 hours of the patient's last message; the template alone is allowed outside it.
5. Put both values in `.env` and restart. `/api/health` shows `whatsapp: true`.

Messages go through the outbox: the worker retries with backoff up to 5 times and never sends a step twice. `GET /api/messages/outbox/{visit_id}` shows `in_app`, `pending`, `sent` or `failed` with the reason. `sent` means Meta accepted the message; with the webhook on, a later delivery failure (for example the 24-hour window) turns the row `failed` with Meta's reason.

### Receiving replies (webhook)

With the webhook on, what a patient sends on WhatsApp reaches the clinic:

- Text ("abhi bhi bukhar hai") shows in the doctor's patient replies and in the referral summary.
- A voice note is downloaded, turned into text by Groq Whisper and stored as text. The audio is never saved. Without a Groq key it shows as "(Voice note aaya, saaf nahi suna)".
- The check-in goes with **Theek hoon / Abhi theek nahi** buttons; a tap answers it. A typed answer ("theek hoon", "abhi bhi bukhar hai") also answers an open check-in, and the patient's own words are kept.
- Unknown numbers are ignored. A message Meta sends twice is stored once.

Setup, after the steps above:

1. Put a long random string in `WA_VERIFY_TOKEN`, and the app secret (Meta app > App settings > Basic) in `WA_APP_SECRET`. Restart.
2. Give the app a public HTTPS address. For a demo: `cloudflared tunnel --url http://localhost:8000` (or deploy).
3. Meta app > WhatsApp > Configuration > Webhook: callback URL `https://<that address>/api/whatsapp/webhook`, verify token = `WA_VERIFY_TOKEN`. Save, then subscribe to the `messages` field.
4. Optional: in WhatsApp Manager create a check-in template with one body variable (the patient's name) and two quick-reply buttons, "Theek hoon" then "Abhi theek nahi". Put its name in `WA_CHECKIN_TEMPLATE`. Without it, the check-in's buttons only reach a patient who messaged the clinic in the last 24 hours.

Every POST must carry Meta's `X-Hub-Signature-256`; without `WA_APP_SECRET` the webhook answers 503 and reads nothing.

## Local dev

```
python -m venv .venv
.venv/Scripts/activate        # Windows; on Mac/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
pytest
```

## Layout

```
app/
  main.py            FastAPI app, routes, static files
  config.py          env and provider key status
  db.py              SQLite (WAL) connection and migrations
  modules/           one folder per domain
    auth/            staff PIN login, roles
    visits/          consent, transcript, draft, approve
    extraction/      transcript to structured draft, dose parsing
    shelf/           medicines and name matching
    stock/           append-only ledger, FIFO by expiry, bills
    documents/       prescription PDF
    messaging/       patient voice note, photos, replies
    reminders/       dose reminders
  providers/         Groq (speech-to-text, extraction) and WhatsApp, with fallbacks
  worker/            outbox sender
  web/               HTML, CSS, JS for the three screens
migrations/          SQL schema
seed/                demo shelf and patients
tests/
```

## Safety rules

- Nothing reaches the pharmacist or patient before the doctor approves.
- The matcher, not the AI, picks the medicine, and only from this clinic's shelf.
- Stock is a ledger of movements. Expired batches are never picked.
- Audio is deleted after transcription.

## License

MIT. See [LICENSE](LICENSE).
