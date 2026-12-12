# 0015: Medicine reminders by call or WhatsApp, the way the patient wants

> **STATUS: PLAN.** At each dose time the patient gets a reminder: a short voice call that asks
> "did you take it?", a WhatsApp message with two buttons, or both. The patient chooses. The answer
> is saved so the doctor can see it. Follows `CLAUDE.md`.

## In one paragraph

After the doctor approves the parchi, Parchi reminds the patient at every dose time until the
course ends. The patient picks how: a **call**, a **WhatsApp message**, **both**, or **no
reminders**. The call is from "Saathi", the clinic's automatic voice helper. It asks one simple
question per medicine, in the patient's own language, and understands **yes** or **no**. If the
patient does not pick up, it calls once more after 5 minutes. Every answer goes into the patient's
medicine history, which the doctor and compounder can see.

## What is NOT in this plan

- No emergency detection or alerts. Saathi only asks yes or no.
- No real phone-network calls. For now the call rings inside the patient's phone page (`/phone`),
  opened on a real phone. Real calls cost money per minute; that comes later.
- No Kannada yet (Telugu, Hindi, English only).
- No medical advice. Saathi never answers health questions.
- A locked phone cannot ring (a web page can't do that). Keep the page open during the demo.

## The patient chooses

The compounder asks at registration, in the patient's language, and it can be changed later on
the patient's page.

| Choice | What happens at dose time |
|---|---|
| **Call** | Saathi calls. No answer: one more call after 5 minutes. Still no answer: marked "missed" |
| **WhatsApp** | One WhatsApp message with two buttons, "Took it" and "Not yet" |
| **Both** | Saathi calls first. If both calls are missed, the WhatsApp message goes instead |
| **No reminders** | Nothing is sent |

Choosing anything other than "No reminders" counts as agreeing to reminders, and the time of that
choice is saved (privacy law needs this).

## When reminders come

- From the dose on the parchi: morning **8:00 am**, afternoon **1:00 pm**, night **8:00 pm**.
  "1-0-1" means 8:00 am and 8:00 pm.
- Every day, for as many days as the doctor said.
- One reminder per dose time, covering all medicines due then.
- No reminders between 10 pm and 7 am.
- For the demo, a **"Send reminder now"** button sends one immediately.

## Who Saathi is and how it sounds

- **Name:** Saathi ("companion"). It always says it is the clinic's automatic helper. It never
  pretends to be a person or the doctor.
- **Voice:** the same free, natural Indian voices as the parchi voice note: Telugu **Shruti**,
  Hindi **Swara**, English **Neerja** (all female).
- **Language:** the patient's own language, the one chosen at registration.
- **Sounding human:**
  - Calm and a little slow.
  - Uses the patient's name with *garu* or *ji*.
  - Short sentences, one question at a time.
  - Each sentence has 2 or 3 wordings, picked at random, so calls don't sound recorded. All of
    them are written by us in advance, so no AI-written words ever reach the patient.
  - All of the call's audio is made **before** the phone rings, so there is no delay.

## What a call sounds like

**Telugu**

> **Saathi:** నమస్తే లక్ష్మి గారు. నేను అశోక్ క్లినిక్ నుండి సాథి. ఉదయం తెల్ల మాత్ర Azithral వేసుకున్నారా?
> *(Namaste Lakshmi garu, this is Saathi from Ashok Clinic. Did you take the white Azithral tablet this morning?)*
> **Patient:** అవును *(yes)*
> **Saathi:** చాలా మంచిది. *(Very good.)* → next medicine, or goodbye.

**Hindi**

> **Saathi:** Namaste Lakshmi ji. Main Ashok Clinic se Saathi. Subah ki safed goli Azithral le li?
> **Patient:** Nahi, abhi nahi
> **Saathi:** Koi baat nahi. Khane ke baad abhi le lijiye. → next medicine, or goodbye.

**If Saathi didn't understand:** it asks once more. Still not clear: it saves "not clear" and
moves on.

**Always on screen:** two big buttons, **Yes ✓** and **No ✗**, in the patient's language. Tapping
works even if speaking doesn't.

### How Saathi understands yes and no

It looks for simple words, checking **"no" words first** (so "vesukoledu", "didn't take", is not
mistaken for "vesukunna", "took"):

| | Telugu | Hindi | English |
|---|---|---|---|
| **No** | ledu, vesukoledu, marchipoyanu, inka ledu | nahi, nahin, abhi nahi, bhool gaya | no, not yet, forgot |
| **Yes** | avunu, vesukunnanu, vesukunna, ayyindi | haan, le li, kha li, ho gaya | yes, took it, done |

- It checks all three languages, because older patients often mix them.
- Only if no word matches, the free AI (Groq) is asked one thing: "yes, no, or not clear?". It can
  only answer with one of those three. Without an AI key it just counts as "not clear".

## What the WhatsApp message says

> Namaste Lakshmi ji. Subah ki dawai ka samay: safed goli Azithral 500, khane ke baad. Le li?
> **[ Le li ✓ ]  [ Abhi nahi ]**

The same message goes out in Telugu or English for those patients. A tap saves the answer. A typed
reply like "le li" or "avunu" also works. No answer in 2 hours: saved as "no reply".

Without WhatsApp keys, the message shows on the demo phone page instead, with the same buttons.

## The call and retry rules

1. **Dose time:** call 1 rings for up to 30 seconds.
2. **Answered:** Saathi asks, saves the answers, says goodbye. **No second call.**
3. **Not answered or declined:** call 2 rings **5 minutes later** (20 seconds in demo mode).
4. **Call 2 answered:** same as step 2.
5. **Call 2 not answered:**
   - Choice "Call": saved as **missed**.
   - Choice "Both": the WhatsApp message is sent.
6. **Never more than 2 calls** for one dose time. If the server restarts, nobody gets called twice.

## What is saved (the medicine history)

- For every medicine at every dose time, one of: **taken, not taken, not clear, missed, no reply**.
- Also how it came in (call, WhatsApp button, WhatsApp text) and the patient's short answer as text.
- The history can only be added to, never changed or deleted, the same as the stock ledger.
- The patient's voice recording is deleted right after it is turned into text. Nothing goes into
  the server logs.
- It is labelled **"patient-reported"**, because people sometimes say yes without taking it.

## Where you see it

| Screen | What you see |
|---|---|
| Patient's phone page (`/phone`) | Rings like a call, Answer / Decline, Saathi speaks, Yes / No buttons. WhatsApp reminders appear in the chat |
| Doctor and compounder | A **Reminders** panel: live calls (ringing, answered, missed) and today's answers |
| Patient page | Reminder choice (change it here), **Send reminder now** button, and a simple history grid: ✓ taken, ✗ not taken, ? not clear, – missed |

## For a smooth demo

- Open `/phone` on the phone through the **https tunnel link** (the microphone only works on https).
- Tap **"Allow ringing"** once (phones block sound until you tap). The screen then stays awake.
- Use the laptop and phones on your **own mobile hotspot**, not venue Wi-Fi.
- Demo mode: the retry gap is 20 seconds instead of 5 minutes.
- If speech fails for any reason, the Yes / No buttons always work.

## How we check it works (tests)

- Yes and no words in all three languages, including "no" before "yes" and mixed languages.
- Every sentence exists in every language.
- Reminders are created only for patients who chose them, at the right times, for the right days,
  never at night.
- Call 2 happens only when call 1 was not answered, and never a call 3.
- "Both" sends WhatsApp only after two missed calls; "WhatsApp" sends only the message.
- WhatsApp button tap and typed reply both save the answer, once.
- The history cannot be edited or deleted.
- One full run: approve → send reminder now → phone rings → answer "avunu" → history shows taken.
- `ruff` and all tests green in the container before anything is called done.

## Effort

About **12 hours**: data and choices (2), yes/no understanding and sentences (2), call and retry
logic (3), WhatsApp reminder (1.5), phone ringing screen (2), clinic screens (1), full test and
docs (0.5).

## Decisions

| # | Decision | Why |
|---|---|---|
| D1 | Patient chooses Call, WhatsApp, Both or None; default None | Their phone, their choice; privacy law |
| D2 | Call rings in the browser for now, free | Our rule: no paid services; unlimited testing |
| D3 | Only yes / no / not clear, no emergency handling | Keep it simple and reliable for now |
| D4 | One reminder per dose time, call asks each medicine (max 3) | Per-medicine history without many calls |
| D5 | Max 2 calls per dose time, 5 minutes apart, second only if the first was missed | The agreed rule |
| D6 | Fixed sentences, 2-3 wordings each | Sounds natural, no AI words to patients |
| D7 | History is add-only, labelled patient-reported | Trustworthy; honest about self-reports |
| D8 | WhatsApp reminder goes through the existing outbox (retries, no duplicates) | Same safe sending path as everything else |
| D9 | Four answers, not three: taken, not taken, **not yet** ("I'll take it later"), not answered; plus "not clear" after two tries | The user asked for "not yet"; "not clear" stays because we never guess |
| D10 | Real calls through a Twilio free trial, browser call as fallback (12 Dec) | The user wanted a real call on their SIM; Twilio was the only free option ready the same night. Sarvam (paid, its own AI talks) and Exotel/Plivo (KYC, unclear trials) were compared and dropped |

## Technical notes (for the build)

- New database file `migrations/011_reminders.sql`: the patient's reminder choice and the time
  chosen; `call_attempt` (call 1 or 2, unique per dose time); `dose_event` (add-only history).
  Reuses the existing `reminder` table with `kind = 'dose'`.
- Code in the existing `app/modules/reminders` module: `intents.py` (yes/no words), `lines.py`
  (sentences), `agent.py` (the call steps), `service.py` (scheduling and retries), `router.py`.
- A small worker checks every 5 seconds for due reminders and missed calls.
- Uses the existing voice (`app/providers/tts.py`), speech-to-text and AI (`app/providers/groq.py`)
  and WhatsApp buttons (`app/providers/whatsapp.py`), all with fallbacks.
- The phone page's call and answer endpoints are public like the existing patient demo
  (`/api/messages`, `/api/checkins/{id}/answer`); everything on the clinic side is staff-only.

## Outcome

Built 12 Dec 2026. 247 tests green, ruff clean.

- **Choice:** `patient.reminder_mode` (none / call / whatsapp / both) with `reminder_mode_at` as
  the consent time. Set at registration, on the Reminders page, or on the doctor's patient page.
- **Scheduling:** approve creates one `reminder` (kind `dose`) per dose time for the whole course
  with the due medicine ids. They are made for every approved visit; whether one rings depends on
  the choice when it is due. A reminder found more than an hour late is dropped, not rung.
- **Worker:** `app/worker/reminders.py`, every 5 s: start due ones, 30 s ring timeout, second call
  after `REMINDER_RETRY_SECONDS`, then not answered (call) or the WhatsApp message (both).
  `UNIQUE (reminder_id, attempt)` + `CHECK attempt IN (1, 2)` make a third call impossible.
- **Call:** `agent.py` is a pure state machine; `lines.py` holds every sentence; `intents.py`
  checks later, then no, then yes, Groq only as a fallback limited to yes/no/later/unclear.
  Audio is made with edge-tts while the phone rings, in speaking order, three at a time.
- **Transports:** `web` rings on `/phone` (ringtone, wake lock, browser speech recognition,
  Yes / Later / No buttons). `twilio` dials the patient; `/api/voice/*` webhooks are checked with
  Twilio's signature and answer with TwiML (Play our MP3, Gather speech + keypad 1/2/3). A refused
  Twilio call falls back to `web` for the same attempt.
- **WhatsApp:** `dose_reminder` through the outbox with buttons `dose:{id}:yes|later|no`; the
  inbox answers it from a button or a typed reply; `/phone` shows the same buttons without keys.
- **Not done / follow-ups:** in TODO.md (Twilio upgrade or Indian number, Telugu speech on
  Twilio, Kannada pack, Web Push for a locked phone).
