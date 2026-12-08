# STT benchmark clip set

Test clips + ground truth for `scripts/stt_benchmark.py` (see `BENCHMARK_PLAN.md` §1).

## What this set measures, and what the old one did not

The original set was five recordings of **what the kiosk says back** — "ขออภัยครับ ตอนนี้ยังไม่มี
ข้อมูลนี้ในระบบ" — recorded by one speaker in a quiet room, naming a venue (One Bangkok) this
project no longer models. Nothing in production ever transcribes kiosk output; the microphone
only ever hears the visitor's question. Every WER that came out of that set was a correct
measurement of the wrong distribution.

The current set is **what a visitor says to the kiosk**, drawn from the same intent mix as
the 200-case LLM benchmark, across three speakers, with noise mixed in at a stated SNR. The
five original clips are kept in a separate `legacy` bucket so old numbers stay comparable —
they are the regression floor, not the test set, and their bucket keeps them out of the
headline averages.

## Files

| Path | Tracked | What it is |
| --- | --- | --- |
| `manifest.jsonl` | yes | one line per clip: filename, ground truth, bucket, expected language |
| `recording_sheet.md` | yes | what to say, who says it, what to save it as — generated |
| `recording_sheet.pdf` | yes | the same sheet laid out to be **read aloud from**: reading-size text, a checkbox per line, one speaker per set of pages |
| `clips/` | no (gitignored) | the audio: real people's voices, plus machine-derived noisy copies |

```bash
python -X utf8 scripts/build_stt_manifest.py     # manifest + markdown sheet
python -X utf8 scripts/build_recording_pdf.py    # the printable sheet, from the manifest
```

The manifest build is non-destructive: lines whose audio lives outside `clips/` (the legacy
recordings) are carried forward untouched. The PDF is rendered by Chromium rather than a PDF
library, because Thai needs a shaping engine and a browser has one — so any font substitution
is the same one the kiosk itself would make.

Hand each speaker their own pages: **1 (instructions) + 2–3 for A, 4–5 for B, 6–7 for C.**

## Manifest format (one JSON object per line)

| Field | Required | Meaning |
| --- | --- | --- |
| `file` | yes | audio path — relative to this directory, or to the repo root as a fallback. Any format PyAV decodes (.wav, .m4a, .mp3, .webm) |
| `language` | yes | `th` or `en` — the *expected* auto-detected language (code-switched clips: the dominant language, usually `th`) |
| `bucket` | yes | `thai` \| `english` \| `code_switch` \| `fragment` \| `noisy` \| `legacy` — WER is reported per bucket, never averaged across them |
| `text` | yes | hand-written ground truth of what was actually said. Keep English proper nouns in Latin script ("Sephora", "MRT") even when spoken with Thai pronunciation — that is the code-switch test |
| `terms` | no | English domain terms that must survive transcription in Latin script (scored exact-match) |
| `place_name` | no | a real Grand Quartier shop — the transcript is additionally run through the kiosk's real `search_poi()` and scored on whether the shop is still found in the top 3 ("resolvable", the product-level score) |
| `speaker` | no | speaker label, for per-speaker breakdowns |
| `shared_core` | no | `true` for the sentences every speaker records |
| `snr_db`, `noise_source`, `derived_from` | no | written by the augmentation script onto noisy clips |

## The buckets

| Bucket | Clips | Why it exists |
| --- | --- | --- |
| `thai` | 22 | the ordinary case: Thai questions across every kiosk intent |
| `english` | 14 | the venue has foreign visitors; English must not be an afterthought |
| `code_switch` | 14 | Thai sentence carrying an English shop name. The shop name has to survive in Latin script or `search_poi` cannot find it — this is the bucket the kiosk lives or dies on |
| `fragment` | 10 | one to three words, no sentence around them. A visitor who walks up and says "ห้องน้ำ" is not an edge case, and short utterances are where language auto-detect fails most |
| `noisy` | derived | the same questions at 15 dB and 5 dB SNR |
| `legacy` | 5 | the original kiosk-voice clips, kept only as a regression floor |

Ten sentences are recorded by **all three speakers** on purpose. Without overlapping text,
speaker and sentence are confounded and "speaker B is worse" cannot be told apart from
"speaker B drew the harder lines".

## Recording

Read `recording_sheet.md`. In short:

- Phone or the kiosk microphone, **not** a studio mic — the benchmark should hear what the
  kiosk hears.
- Mono, 16 kHz or better, one question per file, saved under `clips/` with the exact
  filename from the sheet.
- Leave the room noise as it is. Do not re-record for a cleaner take; clean audio is what
  the augmentation step is for.
- If a speaker misspeaks, either re-record or edit that line's `text` to match what was
  actually said. **The ground truth must describe the audio, not the plan.**

## Adding noise

```bash
python -X utf8 scripts/augment_stt_noise.py --noise path/to/mall_ambience.wav
python -X utf8 scripts/augment_stt_noise.py --noise synthetic          # shaped noise, no recording needed
```

SNR is computed against *active speech* rather than the whole file — half of a short question
is silence, and counting it would quietly make every clip noisier than its label claims. The
mix was verified at 15.02 dB and 5.01 dB against 15 dB and 5 dB targets.

`--noise synthetic` generates pink-ish babble with slow level drift. It is spectrally close to
a concourse but it **is not a mall recording**, and the manifest records which was used. A
number measured against synthetic noise must not be reported as if it were measured in situ.

## Scoring notes

- Thai WER uses `pythainlp` newmm tokenization; CER is reported alongside (Thai word
  boundaries are fuzzy, CER is the stabler number).
- Normalization before scoring: NFC, lowercase, punctuation stripped, standalone Arabic
  digits mapped to Thai number words, and Thai letter names mapped to Latin letters — "ชั้นจี"
  is a correct transcription of "ชั้น G", not an error.
- Run: `python -X utf8 scripts/stt_benchmark.py --models large-v3-turbo,large-v3` — results
  land in `outputs/stt_benchmark_<timestamp>.{json,md}`.
- **Stop the kiosk (and F5-TTS) first** for clean latency/VRAM numbers — the benchmark loads
  its own model copy and will fight the running stack for the 8 GB of VRAM.
