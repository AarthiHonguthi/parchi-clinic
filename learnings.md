# learnings.md (append-only)

Non-obvious decisions and lessons. **Append new entries; never edit past ones.**

```
## YYYY-MM-DD: short title
**Context:** what prompted this.
**Decision / Learning:** what we concluded.
**Why:** the reasoning.
**Do / Don't:** the concrete rule going forward.
```

---

## 2026-11-29: Modular monolith on SQLite, not services or BaaS
**Context:** Round 2 judges run `docker compose up` with no API keys. We have about 2.5 days.
**Decision / Learning:** one FastAPI process, one SQLite file in WAL mode, one container.
**Why:** real transactions for stock, zero setup for judges, one thing to debug. Firebase or
Supabase need cloud keys; microservices add failure points nothing in v1 needs.
**Do / Don't:** keep module seams clean so any module can split out later. Don't add Redis,
Postgres or a queue for v1.

## 2026-11-29: Wispr has no public API, so STT is Sarvam with a browser fallback
**Context:** hackathon is Wispr-sponsored; their developer API docs say partners only.
**Decision / Learning:** Sarvam Saarika for Hindi-English speech-to-text, browser speech
recognition when no key.
**Why:** Indian-language models handle code-switching and brand names better; the browser path
keeps the demo alive with no keys.
**Do / Don't:** don't translate transcripts. Keep the STT provider behind `transcribe()`.

## 2026-11-29: The matcher decides the medicine, not the LLM
**Context:** a wrong drug is the worst failure this product can have.
**Decision / Learning:** the LLM returns the name as heard. Plain code matches it against the
clinic's shelf: exact brand, salt, then phonetic key + edit distance. Low or close scores go
yellow.
**Why:** deterministic, unit-testable, explainable to a doctor, and it can never return a
medicine that isn't on the shelf.
**Do / Don't:** never let a model output a `medicine_id`.

## 2026-11-29: Line endings forced to LF
**Context:** another team's container broke on Windows because a shell script had CRLF.
**Decision / Learning:** `.gitattributes` sets `* text=auto eol=lf`.
**Do / Don't:** test `docker compose up` from a fresh clone on Windows before submitting.

## 2026-11-29: Switched speech-to-text and extraction to Groq
**Context:** the team chose Groq for the build; the submitted Activity 2 prompt names Groq Whisper and Llama on Groq.
**Decision / Learning:** Groq Whisper (`whisper-large-v3-turbo`, language hi, shelf names as a spelling hint) for speech-to-text, Llama on Groq with JSON output for extraction, Sarvam Bulbul only for the patient's Hindi voice note.
**Why:** one provider for the two heavy calls, fast, has a free tier. Whisper can drift to Devanagari or translate on code-mixed speech, so the shelf-name hint and the rule parser matter.
**Do / Don't:** keep Sarvam as the swap-in if Whisper struggles on real recordings; providers stay behind `app/providers/`.

## 2026-11-29: Four roles, and the patient phone is not part of the clinic dashboard
**Context:** team discussion on who registers patients.
**Decision / Learning:** compounder (front desk, registration, consent), doctor, pharmacist (dispensing, stock), patient. The clinic dashboard at `/clinic` is role-wise; the patient's WhatsApp demo lives at `/phone`.
**Do / Don't:** never call the dispensing role "compounder".

## 2026-11-29: Live provider test: Sarvam Saaras beats Whisper on Hinglish dose words
**Context:** first run with real keys. Same Hindi clip (made by Sarvam Bulbul) sent to both.
**Decision / Learning:** Groq Whisper heard "subah shaam" as "Shabha, Shabha" and "teen din" as "teem din", even with dose words in the prompt. Sarvam `saaras:v3` in `translit` mode returned "subah shaam khane ke baad paanch din ... subah teen din" in Latin script. Speech-to-text order is now Sarvam, then Groq Whisper, then the browser. Also found: Groq no longer serves Llama 3.3 (extraction now `openai/gpt-oss-120b`), Sarvam retired `bulbul:v2` (now `bulbul:v3`, speaker `priya`).
**Why:** the dose parser and shelf matcher read romanised Hinglish; Devanagari or misspelt dose words turn rows yellow.
**Do / Don't:** re-test with real voices from a clinic, not only synthetic audio. Keep model names in config so a retired model is a one-line change.

## 2026-11-29: No paid services: Sarvam removed
**Context:** Sarvam's free credit dropped to Rs 100 and the team does not want to pay for anything.
**Decision / Learning:** Sarvam is removed from the code. Speech-to-text is Groq Whisper (free tier), then the browser's recogniser. The patient voice note uses the browser's own Hindi voice. WhatsApp sends the voice note's words as text. Devanagari from browser speech or Whisper is converted to Latin Hinglish before matching.
**Why:** zero cost for the hackathon and for judges. The Activity 2 prompt (already submitted) still names Sarvam Bulbul; the deck should say we moved to a free stack after testing.
**Do / Don't:** don't add a paid provider without the team agreeing. Whisper is weaker on Hinglish dose words (seen live), so rows turn yellow more often: safe, but tune the hint and rule parser with real recordings.

## 2026-11-29: Speakers told apart by voice with pyannote (optional, free, local)
**Context:** the team wanted doctor and patient recognised from the voice, not a toggle.
**Decision / Learning:** the browser records 16 kHz WAV clips; each clip gets a pyannote voiceprint (`pyannote/wespeaker-voxceleb-resnet34-LM`, no Hugging Face token needed); at End visit the voiceprints are grouped (cosine, average linkage, threshold 0.45) and the group whose words sound most like a doctor becomes Doctor. Voiceprints are deleted after labelling. Live test: 2 voices, 7/7 lines right, about 0.1 to 0.3 s per clip on a laptop CPU, model load about 5 s. Without the extras the app labels from the words.
**Why:** voice is the real signal; words are the fallback. Kept optional (`WITH_VOICE=1`) so the judges' default image stays small.
**Do / Don't:** test with two same-gender voices before claiming accuracy; the live test used one male and one female voice.

## 2026-11-29: A misheard word can produce a confident wrong dose
**Context:** live run: Whisper turned "subah shaam" into "subah jam"; both the rule parser and the LLM read 1-0-0 and the row was green.
**Decision / Learning:** two guards. If the LLM and the spoken words disagree on dose or days, the row is yellow. If a one-slot dose word ("subah") is followed by an unknown word, the row is yellow ("Check dose: a word after it was unclear").
**Do / Don't:** never let a row go green on partial evidence; yellow costs the doctor one tap, a wrong dose costs much more.

## 2026-11-29: Competitor code review, and what we changed because of it
**Context:** read the code of bharat-doctor, voiceopd, voicerx, rxease. None separates speakers by voice; bharat-doctor grounds every field in a transcript quote and admits it never tested real voices. None ties the prescription to real stock.
**Decision / Learning:** (1) at Done conversation the whole recording is transcribed again on `whisper-large-v3` and replaces the 6 s clip text; live test: "subah shaam" heard right where clips gave "subah jam". (2) live clips cut at pauses (4 to 12 s), silence not sent. (3) near-miss dose words repaired ("jam" to "shaam", "teem" to "teen"), flagged only when the repair changes dose or days. (4) each row shows the words heard for it. Also: Whisper can merge two speakers into one sentence, so clear prescription words now beat the voice label (Azithral had gone to "patient mentioned"). The LLM sometimes skips a medicine; anything the shelf matcher finds in doctor lines is added.
**Do / Don't:** record 8 to 10 real Hinglish consults and report medicine and dose accuracy; nobody else has real-voice numbers. The "voices heard" count after the final pass can vary between runs; treat it as a hint.

## 2026-11-29: Sign-in and role-based access
**Context:** the clinic dashboard was open to anyone; roles were picked by hand.
**Decision / Learning:** staff sign in with role + staff ID (DR-001, CMP-001, PH-001). Demo rule: any non-empty password. The session is a signed HttpOnly cookie (HMAC-SHA256, 12 h, key in `SESSION_SECRET` or a random key in the data folder). Every staff route has `Depends(require(...))`; wrong role gets 403, no session 401. The dashboard takes the role from the session, never from the URL. Sign-ins are audited.
**Do / Don't:** real passwords (hashed, with lockout) before a real clinic. New routes, including followups/referrals from PR #1, must add `require(...)`.

## 2026-11-29: Groq dropped Llama; extraction runs on Qwen
**Context:** with a real key every extraction call returned 404 `model_not_found` for
`llama-3.3-70b-versatile` and silently fell back to the rule parser. The key only lists
`openai/gpt-oss-120b`, `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` as chat models.
**Decision / Learning:** default `GROQ_LLM_MODEL` is `qwen/qwen3.8-27b`, still overridable by env.
**Why:** on Hinglish test lines Qwen kept "Azee thral" and "Dolo 650" whole, put Combiflam under
patient mentioned, and got dose, timing and days right in about 0.7 s. gpt-oss-120b split
"Azee thral" into a name and a dose.
**Do / Don't:** after any provider change, run one real call with a key; a fallback hides a dead
model. Check `GET https://api.groq.com/openai/v1/models` before picking a model name.

## 2026-11-29: Qwen over gpt-oss-120b for extraction, measured on the app's own prompt
**Context:** main had switched to `openai/gpt-oss-120b` while this branch used Qwen. Ran both
through `build_draft` (real prompt, real shelf) on four Hinglish visits.
**Decision / Learning:** default stays `qwen/qwen3.8-27b`.
**Why:** gpt-oss-120b returned no items for "Augmentin do baar paanch din, aur ORS", so the
doctor would see an empty draft with no red row. It also missed the dose in "Azee thral teen
din, ek roz". Qwen showed Augmentin red (not on shelf), ORS yellow, Azithral 1-0-0 green.
Qwen: 2.2 s for all four; gpt-oss: 9.7 s.
**Do / Don't:** a model that silently drops a line is worse than one that flags it. Re-run this
comparison on real clinic recordings before the demo.

## 2026-11-29: Merging PR #1 (follow-ups, referrals, voice corrections, WhatsApp replies)
**Context:** the PR was cut before sign-in, the calendar and the new listening screen, so 9 files conflicted.
**Decision / Learning:** kept main's UI (listening orb, schedule, no live transcript) and added the PR's follow-up, referral and correction parts on top. Every new staff route got `require(...)`; the check-in answer, the WhatsApp webhook and `/r/{token}` stay public on purpose (rule 14). The two `history()` functions became one with an optional limit. Extraction default is Qwen, from the PR's side-by-side test where gpt-oss-120b dropped a whole prescription line. Both `002_*.sql` files stay: migrations are tracked by file name, so renaming one would re-run it on a database that already has it. GitGuardian flagged a fake test key (`gsk_...`) in `test_health.py`; it was never real, now it reads `test-groq-key-1234`.
**Do / Don't:** follow-up bookings live in the PR's `appointment` table and the calendar in `booking`; merge them into one before a real clinic, so a follow-up shows on the calendar.

## 2026-11-29: Telugu-English visits: translate, and give Whisper no prompt
**Context:** a real 2-minute Telugu-English visit uploaded with Whisper forced to Hindi gave Hindi-script nonsense ("veshakondee", "paaresijanal") and four red rows, one of them "aaphtar mils" (after meals) as a medicine, and "500 day and night" read as 500 days.
**Decision / Learning:** the doctor picks the visit language (Hindi + English stays the default). Telugu and Kannada go through Whisper's translation to English (`whisper-large-v3`; turbo cannot translate). Measured on the same file: with a Telugu transcript the model found no medicines at all; with the English translation it found all three. A shelf-names prompt made Whisper drop "aspirin" (not on the shelf) in both runs; with no prompt it kept it, so translations get no prompt. Also fixed: numbers over 90 are never days, "day and night" is a dose, "after meals/lunch" is after food, "paracetamol 500" matches the one paracetamol 500 brand, and the rule parser no longer repeats a medicine the model already listed.
**Do / Don't:** the translated middle of a visit can still be rough; days said there may be lost, and the row then turns yellow "Missing days" instead of guessing. Record a few more Telugu visits before claiming Telugu support anywhere public.

## 2026-11-30: Approve and send, parchi PDF on WhatsApp, end-to-end check
**Context:** the doctor had no say in what the patient gets, and WhatsApp never carried the PDF.
**Decision / Learning:** Approve opens a confirm window (pharmacist always; patient WhatsApp and the course check-in can be switched off; a closing note the doctor picks or writes). Choices live on `visit` (migration 008) and are read when the pharmacist gives, so the patient never gets a parchi for medicines not handed over. The PDF is built on the server with fpdf2 and sent as a WhatsApp document from `/p/{token}/parchi.pdf`; Meta fetches it, so it needs a real `PUBLIC_URL`. A `PUBLIC_URL` that is not an http(s) address (someone pasted the `cloudflared` command) is now ignored instead of producing a broken link.
**Do / Don't:** Meta's temporary access token lasts 24 hours; a 401 code 190 means it expired, 403 code 131005 means token and phone number ID are from different apps. Uploaded or recorded audio can be played back, but only from the browser tab (object URL); the server still never stores it.

- WhatsApp prescription is now two messages: the PDF (caption: thank-you line with the send time in IST, "bring it next time", the doctor's closing note) and the voice note as real audio. The hello_world template was dropped from this flow: a template does not open the 24-hour window, only the patient's own message does, so it was just an extra notification.
- Free natural voice for WhatsApp audio: edge-tts (Microsoft Edge read-aloud neural voices, te-IN-ShrutiNeural / hi-IN-SwaraNeural / en-IN-NeerjaNeural), no key. It is an unofficial endpoint, so it lives in app/providers/tts.py with a timeout, 2 tries, a 60 s pause and a text fallback. Tests set VOICE_NOTE_AUDIO=off so they never reach the internet.
- The temporary WhatsApp token from API Setup expires after about 24 hours whatever the usage (401 code 190). A system-user token with expiry "Never" avoids it.

## 2026-12-12: Sarvam speech-to-text

- Sarvam returns the `keyterms` list itself as the transcript for pure silence. Never send
  silent audio with key terms, and drop any reply that is a comma list of them.
- Key terms that share a first word (Pan 40, Pan-D) make Sarvam pick the longer one. Leave
  look-alikes out; Sarvam spells them right unaided.
- `codemix` mode keeps brand names and digits in English inside Devanagari Hindi; `translit`
  spells numbers out ("six hundred and fifty"), which the matcher handles worse.
- REST takes at most 30 s and refuses (400) rather than truncating.

## 2026-12-12: an on* handler that returns false cancels the event

- `el.onkeydown = (e) => e.key === "Enter" && go()` returns `false` for every other key, and a
  false return from an `on*` property handler is preventDefault: no digit could be typed in the
  phone box. Automated typing that inserts text directly (not key presses) hid it. Key handlers
  use block bodies; tests/test_js_handlers.py checks.

## 2026-12-12: Reminder calls (plan 0015)
**Context:** the patient chooses reminders by call, WhatsApp, both or none; Saathi asks per medicine and keeps a history.
**Decision / Learning:** order of the word lists matters more than their size. "Later" first ("abhi nahi, baad mein", "ఇంకా లేదు" contain a no word), then "no" ("nahi liya" contains "liya"), then "yes". Telugu script is not transliterated by `to_latin`, so Telugu words are listed in both scripts, and stems ("వేసుకోలేద") catch polite suffixes like "వేసుకోలేదండి". A plain `\w` regex strips Telugu and Devanagari vowel signs; clean by Unicode category instead.
**Do / Don't:** edge-tts takes about 1.8 s a sentence; make a call's audio in speaking order, three at a time, as soon as it starts ringing. A real Twilio call needs a longer ring backstop than the web call (connect time plus the trial notice and key press), and "completed" while still ringing means the trial key was never pressed: count it as missed. Docker compose must list every new setting (a test checks .env.example against compose).

## 2026-12-12: Pharmacist extras (plan 0016)
**Context:** customers ask for more medicines at the counter while the order is being packed.
**Decision / Learning:** keep counter additions in their own table (`pack_extra`) instead of `rx_item`. Everything the patient receives (parchi, voice note, reminders) reads `rx_item`, so extras cannot leak to them, and the doctor's approved record is never edited. Billing and stock share one `_take` helper so the FIFO and expired rules cannot drift between prescribed and extra items.
**Do / Don't:** adding seed medicines changes shelf counts that tests assert (`test_seeded_clinic`); never add Augmentin or Combiflam, two tests rely on them being absent from the shelf.

## 2026-12-12: Saathi's call, from a real phone test
**Context:** real Twilio calls to the team's phone in Hindi and Telugu.
**Decision / Learning:** a Hindi voice reading Roman Hindi uses English sounds ("safed" became "say-fed"); voice the Devanagari copy (app/providers/hindi_voice.py), keep the WhatsApp text Roman. Sarvam retired bulbul:v2 (400 "deprecated"); v3 has new speaker names (priya, kavya, ritu, ...). Ask Sarvam for `output_audio_codec: mp3`: WhatsApp does not accept WAV. Twilio `speechTimeout="auto"` waited several seconds after a short "haan" and the call felt hung; 1 s is better. With one medicine, a word-list shortcut read the English "no" in a question ("...remind karo, right, only no") as "not taken": every sentence longer than a few words must go to the model, and a question is never an answer.
**Do / Don't:** bump `VOICE_VERSION` in reminders/audio.py whenever the voice changes, or old MP3s on disk keep playing. Tests that move the clock hours ahead can hit a real dose time; count calls per reminder, not per patient.

## 2026-12-12: no read-back on a clear answer
**Context:** phone test. After a clear "haan le li", Saathi read it back and asked "sahi hai?"; it felt like she had not listened. "Koi baat nahi, aage badhte hain" sounded cold when a dose was missed.
**Decision / Learning:** the call closes as soon as every medicine has a clear answer. Missed or later gets a caring line with the medicine ("Koi baat nahi, aisa ho jaata hai. Ab yaad aa gaya hai, to abhi le lijiye"), taken gets praise, unclear gets "dawai samay par zaroor lijiyega". The read-back phase and its right/wrong words are gone.
**Do / Don't:** every new Roman Hindi word in lines.py needs a Devanagari spelling in hindi_voice.WORDS (test_hindi_voice fails otherwise).

## 2026-12-13: check-in summary
**Context:** the course-end check-in only said thanks. Patients and the doctor had no view of which doses were taken or missed.
**Decision / Learning:** answering the check-in now also sends a per-medicine "li / chhooti" text built from dose_event; the doctor's Patients tab links to the same data at a signed `/s/{token}` page. Missed counts not answered, unclear and "later".
**Do / Don't:** keep the summary built from dose_event only; never guess a count when no reminder was answered.

## 2026-12-13: counts must use the same filter as the list under them
**Context:** an audit found "3 in queue" over an empty queue list, "Done today 0" while two visits were approved, and "Today, 7:29 pm" for a visit from last night.
**Decision / Learning:** a stat and its list now read the same query (queue = queued + recording + draft; done = approved by approved_at). "Today" is the India day in SQL (`date(x, '+330 minutes') = date('now', '+330 minutes')`) and calendar days in `when()`, not 24-hour blocks. Starting an unassigned visit gives it to that doctor. The approval gate (409 unless every row is green) is back.
**Do / Don't:** when adding a number to a screen, reuse the list's query; never compare `date(x) = date('now')` on UTC text.
