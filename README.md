# Parchi Clinic

Voice-first app for small-town clinics where the doctor also runs the medicine shelf. The doctor talks with the patient in Telugu, Hindi or English. Parchi matches every medicine to what is actually on this clinic's shelf, flags anything unsure, and the doctor approves. The pharmacist packs it, stock is deducted, and the patient gets the parchi PDF and a voice note in their own language on WhatsApp, so a patient who cannot read can still listen.

Built for the Scaler x Wispr "India Runs on Voice" hackathon by Team Waveloom.

[![Parchi Clinic demo video](https://img.youtube.com/vi/elc9_UMuScc/maxresdefault.jpg)](https://www.youtube.com/watch?v=elc9_UMuScc)

- **Demo video (3 min):** https://www.youtube.com/watch?v=elc9_UMuScc
- **Pitch deck:** [docs/Parchi-Clinic-Pitch-Deck.pdf](docs/Parchi-Clinic-Pitch-Deck.pdf)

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
