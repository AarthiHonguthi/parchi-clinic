# 0011: Approve and send, with the parchi PDF on WhatsApp

> **STATUS: DONE.** Follows `CLAUDE.md`. Depends on 0003 (approve), 0005 (patient phone), 0008 (check-in).

## Goal

"Approve and send" shows the doctor what happens next and lets them choose: the pharmacist
always gets the packing list; the patient's WhatsApp (parchi PDF, Hindi voice note, closing note)
and the course-end check-in can be switched off. The parchi goes as a real PDF attachment.

## Decisions

| # | Decision | Why |
|---|---|---|
| D1 | Choices are stored on `visit` (migration 008) and read when the pharmacist gives | Messages still go after packing, so the patient never gets a parchi for medicines not handed over |
| D2 | Closing note: three ready notes or the doctor's own text, max 300 characters | Rule 10: no AI text reaches a patient; this one is written by a person |
| D3 | PDF built on the server with fpdf2 (free, pure Python), Latin-1 text | WhatsApp needs a file; the HTML page cannot be attached |
| D4 | PDF link is the same signed, 7-day token, at `/p/{token}/parchi.pdf` | One link rule for the page and the file |
| D5 | The WhatsApp document needs `PUBLIC_URL`; without it the PDF step is skipped | Meta fetches the file from a public address |
| D6 | Daily dose reminders shown as "Coming next", disabled | Not built; never show a working switch for a feature that does nothing |

## Acceptance

Approve without a body behaves as before; `send_patient=false` sends nothing; the closing note
is the last message; the PDF link returns `%PDF` and a tampered token returns 404. `ruff`, `pytest` green.

## Outcome

Done in `tests/test_send.py`. Open: the repeated "Hello World" template before each batch (TODO).
