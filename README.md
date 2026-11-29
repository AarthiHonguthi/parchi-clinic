# Parchi Clinic

Voice-first app for small-town clinics where the doctor also runs the medicine shelf. The doctor talks, Parchi drafts the prescription from the clinic's own shelf, the doctor approves, the pharmacist packs, and the patient gets a Hindi voice note with photos of each medicine.

Built for the Scaler x Wispr "India Runs on Voice" hackathon.

## Run

```
docker compose up
```

Open http://localhost:8000. No API keys needed. Features without a key fall back to browser speech, a rule-based parser and the in-app patient phone, and the screen shows which keys are missing.

To use real providers, copy `.env.example` to `.env` and fill in the keys.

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
  providers/         Groq (speech-to-text, extraction), Sarvam (voice), with fallbacks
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
