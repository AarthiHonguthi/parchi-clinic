# 0014: Sarvam speech-to-text first, Groq Whisper second

> **STATUS: DONE.** Follows `CLAUDE.md` (rule 7 updated for Sarvam's free credits).

## Goal

Better Hindi, Hinglish and Telugu transcription for the demo, on Sarvam's free credits
(Rs 100, about 200 minutes), with Groq Whisper taking over whenever Sarvam cannot answer.

## Decisions

| # | Decision | Why |
|---|---|---|
| D1 | `saaras:v4`; Hindi in `codemix` mode, Telugu/Kannada `translate`, English `transcribe`. | codemix keeps medicine names and numbers in English ("Dolo 650", "Pan 40") and Hindi in Devanagari, the shape Whisper gave, so `to_latin` and the matcher are unchanged. |
| D2 | Shelf brands as `keyterms`, except look-alikes sharing a first word (Pan 40 / Pan-D). | With both as terms a clear "Pan 40" came back "Pan-D 40" three times out of three; with neither, both were heard right. Other terms fixed "Azithral 500 teen din" (was "503 din") and "Montair" (was "Monterey"). |
| D3 | Silent WAV is never sent; a reply that is a comma list of key terms is dropped as "nothing heard". | Sarvam answers 4 s of silence with the key-term list itself, inventing medicines (rule 2). |
| D4 | Whole visit (Done conversation): the page's 16 kHz WAV is cut into <=25 s pieces at the quietest 100 ms, sent 4 at a time, split into sentences with times. Uploaded mp3/m4a go to Groq. | Sarvam REST refuses audio over 30 s (400, not truncated). |
| D5 | Daily cap 600 clips (`DAILY_SARVAM_LIMIT`), then Groq. Errors 402/403/429/5xx count toward the 3-failure pause; over-30 s does not. | Free credits must last the demo; a broken key must not slow every clip. |
| D6 | `/api/health` gains `speech_provider` ("sarvam", "groq" or null). | So the live site shows which one is in use. |

## Outcome

2026-12-12: landed. Real checks on generated Hindi/Telugu speech: a 68 s visit came back in
1.4 s as 8 correct sentences. One known miss: "Cetzine" in one male voice heard as "set sign"
(matcher leaves it unmatched; the doctor sees it). 249 tests.
