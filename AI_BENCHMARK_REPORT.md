# Mukujo AI Benchmark Report

**2026-08-11 · local models measured on the prototype GPU (RTX 4060 Laptop, 8 GB VRAM);**
**cloud candidates measured against the same clips, rubrics, and pipeline**

The kiosk's voice loop is three models — speech-to-text, a grounded LLM, text-to-speech —
and each was benchmarked with the kiosk's own pipeline and data, not synthetic tasks.
Because production hardware has no GPU, every component is scored twice: as it runs on
the prototype, and as it would run without a GPU (§4).
Full methodology: `BENCHMARK_PLAN.md`. Raw data: `outputs/`.

## 1. Speech-to-text (STT)

**Re-measured 2026-08-16 on a rebuilt clip set.** The previous numbers here came from five
recordings of *what the kiosk says back*, in one voice, in a quiet room. Production never
transcribes kiosk output — the microphone only ever hears the visitor's question — so that
table was a correct measurement of a distribution that does not exist. It also could not have
tested English language identification at all, because every clip was Thai. It reported 100%
language-ID for all three local models; on real visitor speech, two of them score 36%.

The set is now **120 recordings of visitors asking the kiosk**, 4 speakers, 40 distinct
questions drawn from the same intent mix as the LLM benchmark, plus noise at 15 dB and 5 dB
SNR — **365 clips**. Ten sentences are recorded by every speaker so voices can be compared on
identical text. Method: `benchmarks/stt/README.md`.

Reported as **CER for Thai, WER for English**. Thai is written without spaces, so WER is
computed over `newmm` segmentation and one wrong character re-segments the rest of the string:
`มีร้านขายยาไหมคะ` heard as `มีร้านขายาไหมคะ` is one missing character (CER 0.06) and scores
WER 0.75. Both are in `outputs/stt_benchmark_20260816_221033.md`.

| Model | Params | CER Thai | CER code-switch | CER fragment | CER noisy | Lang-ID (TH) | Lang-ID (EN) | Latency med | VRAM peak |
|---|---|---|---|---|---|---|---|---|---|
| **large-v3-turbo** | 809M | 0.147 | 0.374 | 0.619 | 0.342 | 43/44 | **27/28 (96%)** | 0.73s | 3,713 MiB |
| large-v3 | 1.55B | **0.091** | 0.345 | **0.507** | 0.430 | **44/44** | 19/28 (68%) | 0.99s | 4,298 MiB |
| medium | 769M | 0.141 | **0.336** | 0.523 | **0.369** | 43/44 | 17/28 (61%) | 0.67s | 3,252 MiB |
| small | 244M | 0.227 | 0.483 | 0.557 | 0.452 | 43/44 | 20/28 (71%) | 0.46s | 2,582 MiB |
| base | 74M | 0.494 | 0.632 | 0.861 | 0.587 | 40/44 | 22/28 (79%) | 0.33s | 2,434 MiB |
| tiny | 39M | 0.619 | 0.737 | 0.650 | 0.750 | 39/44 | 21/28 (75%) | **0.32s** | **2,316 MiB** |
| typhoon-whisper-large-v3 | 1.55B | **0.082** | 0.550 | 0.615 | 0.532 | — | — | 1.24s | 5,474 MiB |
| biodatlab-whisper-th | 1.55B | 0.281 | 0.722 | 0.775 | 0.944 | — | — | 1.15s | 5,472 MiB |

The six Whisper sizes are one run against one manifest (`outputs/stt_benchmark_20260819_114203.md`);
the two Thai-specialised models were measured separately against the same 365 clips.

A dash in the Lang-ID columns is not a zero score. Both Thai-specialised models run through the
`transformers` pipeline, which returns no language field at all — `detected_language` is `None` on
every one of the 365 clips. They do not fail the bilingual gate; they never enter it.

**`large-v3-turbo` stays, and the reason is language identification, not transcription.**
`large-v3` transcribes Thai better (CER 0.091 vs 0.147) and still loses, because it identifies
Thai-accented English as Thai, Malay, Indonesian or Korean on 9 of 28 clips — and then
*translates* rather than transcribes:

> "Are there any promotions today?" → **"Adakah ada promosi hari ini?"** (Malay)
> "I am looking for a pharmacy." → **"Saya sedang mencari Parmasi."** (Malay)
> "What time does the mall close today?" → **"วันเวลาที่มองเกิดขึ้นตอนนี้"** (Thai)

For a bilingual kiosk that is a total turn failure, not a transcription error: the detected
language chooses the answer language *and* the TTS voice, so the visitor is answered in the
wrong language by the wrong voice. `medium` fails the same way (17/28). All three identify Thai
near-perfectly (43–44/44) — **the bilingual gate is entirely an English-side problem**, which
the old Thai-only clip set was structurally incapable of detecting.

**The Thai-specialised model makes the same point harder.** `typhoon-whisper-large-v3` posts the
best Thai transcription in the entire field — **CER 0.082**, ahead of `large-v3`'s 0.091 — and is
still unusable, for a reason that has nothing to do with Thai. Through the `transformers` pipeline
it **returns no language field at all**: `detected_language` is `None` on all 365 clips, so there is
nothing for the kiosk to switch its answer language and TTS voice on. It is not scoring 0% at a task
it attempted; it never attempts it. On English input it writes Thai script instead (**CER 0.989**):

> "Are there shops having a sale?" → **"วิชชอปส์อะแฮร์ริ่งอะเซลล์"**
> "Where is the nearest restroom?" → **"แบ็กส์แอนด์มอร์มีเรเธอร์วอยซ์ขัดไหมครับ"**

Domain-term survival collapses to **2%** (against 21–30% for the Whisper family), because it
transliterates every Latin shop name. Yet **66% of its clips still resolve to the right shop** —
*higher* than any Whisper model here — because its Thai is accurate enough that `search_poi`'s fuzzy
layer recovers the name from the transliteration. That is worth stating plainly: on the metric a
Thai ASR paper would report, it wins; on the two that decide this product, it is out.

**`biodatlab-whisper-th` loses without the trade-off.** The second Thai-specialised candidate is
worse at Thai than every Whisper here (CER 0.281), returns no language field either, and collapses
under noise (CER 0.944 at 5–15 dB). It also degenerates into a repeat loop on short and English
input — the failure mode Whisper's decoder is known for, reproduced here at full scale:

> `toilet` → **`ต้องต้องต้องต้อง…`** — 586 characters from a one-word clip (WER 147.0)

It is reported because it was tried, not because it is a contender. It does not appear on the poster
figure: that chart plots a *trade-off* between two axes, and this model has none — it simply loses on
both, and putting it on the x-axis would stretch the scale until the four models that do trade off
were squashed into the left third of the plot.

Three Thai-specialised or Thai-strong models have now failed this gate in three different ways —
Typhoon and biodatlab by reporting no language at all, `large-v3` by reporting the wrong one — which
is what makes the gate a property of the bilingual task rather than of any one model.

**Going smaller does not buy the GPU back.** The whole Whisper size ladder was run on the same
clip set to answer one deployment question: is a small model good enough to move the kiosk onto a
machine with no graphics card? It is not, and every part of the answer is worse than the size
difference suggests:

| From `large-v3-turbo` to `tiny` | Change |
|---|---|
| Parameters | 809M → 39M (**5%**) |
| Latency, median | 0.73s → 0.32s (**2.3× faster**) |
| CER Thai | 0.147 → 0.619 (**4.2× worse**) |
| Domain terms kept | 30% → 2% |
| Clips that resolve to the right shop | 54% → **17%** |
| VRAM peak | 3,713 MiB → 2,316 MiB (**62%**) |

Three things fall out of that table. Latency barely moves because most of a clip's time is fixed
cost, not model arithmetic — the same reason RTF was rejected as a deciding metric. VRAM barely
moves because the runtime's own footprint dominates, so a 20× smaller model still needs the card.
And the downstream number collapses far faster than CER: one wrong character inside a shop name is
a search that returns nothing, so `tiny` fails to find the right shop on **83% of clips** while its
CER looks merely bad. `small`, the middle of the ladder, is already worse at Thai (0.227) than
`medium` (0.141) while identifying English no better.

None of the small end clears the 95% language-ID gate either — `base` is the best of them at 79%.
**So the GPU-free path has to be the cloud, not a smaller local model**, which is what section 4
goes on to price.


Turbo is also the steadiest. One speaker read the ten shared-core sentences three times, so the
set contains the same voice saying the same words repeatedly — the only place run-to-run
consistency is measurable:

| Model | Mean WER spread across takes | Worst | Identical every take |
|---|---|---|---|
| **large-v3-turbo** | **0.19** | **0.38** | 30% |
| large-v3 | 0.34 | 1.00 | 20% |
| medium | 0.42 | 1.38 | 30% |

**Two weaknesses that are real, not artefacts.**

1. **Fragments defeat language ID in every model.** One-to-three-word utterances ("ห้องน้ำ",
   "food court") are the worst bucket for CER (0.51–0.62), and language identification collapses:
   turbo 3/20, `large-v3` 10/20, `medium` 11/20. Turbo is *worst* here despite winning on full
   sentences, so this is not a model choice — it is a property of short audio. The fix is not a
   different model: the kiosk already has script-based `detect_language()`, and for very short
   transcripts it should trust the script of the returned text over Whisper's language field.
2. **English shop names get transliterated into Thai script inside Thai sentences** — the
   failure the code-switch bucket exists to catch. `Terra Men` → `เธอร่าเมน` on every speaker;
   `Tori Sushi` → `โฮริซูชิ`; `Tran Thai-Viet` → `เชียนไทยเวียน`. `DXM Gadget` survives, being a
   Latin acronym. Only 21–30% of names survive as exact Latin text, yet **54–56% of clips still
   reach the right shop** end-to-end, because `search_poi`'s fuzzy layer recovers some. The
   transliterations are consistent across speakers, so adding them to each tenant's `aliases_th`
   would close most of the gap using machinery the kiosk already has.

**A benchmark that did not match production.** The first run of this set scored WER 23.0 on a
two-word clip: `stt_benchmark.py` called Whisper without the `vad_filter=True` that
`kiosk_voice.py` uses, so the model was handed stretches of pure noise and invented from its
training data (*"Hãy subscribe cho kênh La La School"*). Matching the production call took worst
WER to 4.0 and hallucination to 0%. `--no-vad` remains so the gap stays measurable.

### Cloud candidates — measured on the retired clip set, not comparable

These numbers come from the old 5-clip kiosk-voice set and are kept only so the GPU-less
decision trail stays readable. **They cannot be compared with the table above** and are due a
re-run on the new set.

| Model | GPU | WER Thai | WER code-switch | Lang-ID | Stable | Latency |
|---|---|---|---|---|---|---|
| cloud-gpt-audio-mini | no | 0.00 | 0.03 | 100% | 100% | 1.86s |
| cloud-gemini-2.5-flash-lite | no | 0.93 | 0.03 | 80% | 100% | 4.41s |
| cloud-voxtral-small-24b | no | 0.07 | 0.33 | 60% | 100% | 4.56s |
| cloud-mimo-v2.5 | no | 0.83 | 0.63 | 100% | 40% | 12.97s |
| Typhoon-whisper (local) | yes | 0.00 | 0.35 | - | - | 2.04s |

On that set the same bilingual gate decided the losers: `gemini-2.5-flash-lite` and `voxtral`
*translated* Thai speech into Japanese and Chinese instead of transcribing it, `mimo-v2.5`
changed output language between identical runs (40% stability), and Typhoon-whisper transcribed
Thai perfectly while transliterating 100% of English brand names. That translate-instead-of-
transcribe failure has now been reproduced in a **local** model, which makes it a property of
the task rather than of any one vendor.

## 2. Language model (LLM)

Scored through the real `answer_kiosk_question` pipeline: 20 kiosk scenarios + 8
JSON-mode queries per model. Quality = faithfulness (no shop not in the payload),
bait-resistance, format adherence, language match, JSON reliability, completeness —
all checks automated.

![llm](outputs/report_llm_frontier.png)

| Model | Quality | Hallucinated? | JSON ok | tok/s | e2e median | VRAM |
|---|---|---|---|---|---|---|
| phi4-mini | **99.8** | no | 100% | 86.8 | 1.64s | - MB |
| qwen3:4b-instruct | **98.6** | no | 100% | 74.8 | 1.16s | 3517 MB |
| qwen3.5:9b | **97.9** | no | 100% | 16.2 | 2.99s | 6312 MB |
| qwen3:8b | **97.1** | no | 100% | 44.8 | 1.99s | 5951 MB |
| gemma3:4b | **96.7** | YES — disqualified | 100% | 78.0 | 1.08s | 4346 MB |
| Typhoon2.1-4B | **95.9** | YES — disqualified | 100% | 77.4 | 1.36s | 3423 MB |

**Production choice: `qwen3:4b-instruct`** — top-tier automated score (98.6) at
74.8 tok/s with natural, polite Thai. Because the architecture locks facts to the
tool payload, bigger models buy little extra quality — the win goes to the best
instruction-follower per token of latency, and the 8-9B tier actually *loses* on
this GPU (VRAM spill collapses qwen3.5:9b to 16 tok/s).

**Rubric limitation (honest note):** `phi4-mini` posts the highest automated score
(99.8), but the rubric measures *rule compliance*, not fluency — its Thai reads
mechanically: it parrots questions back ("เปิดกี่โมง? 10:00-22:00"), garbles words
("เครื่องมือเขียน เครื่อง"), and drops politeness particles. A blind human rating
pass (the plan's manual step) is required before any production switch; until then
the recommendation stays with qwen3:4b-instruct.

## 3. Text-to-speech (TTS)

Both production engines, disk cache disabled. **Round-trip CER**: each synthesized
sentence is transcribed back by the kiosk's own STT and compared to the input — an
automated stand-in for intelligibility (human MOS listening still recommended;
the wavs in `outputs/tts_benchmark/` are the blind-rating material).

![tts](outputs/report_tts_panel.png)

| Engine | GPU | Failures | Replied instead of read | Cold | Warm median | RTF | CER median | Domain terms kept |
|---|---|---|---|---|---|---|---|---|
| F5-TTS-THAI (th) | **yes** | 0/10 | 0/10 | 2.77s | 2.11s | 0.43 | 0.153 | 60% |
| Kokoro-82M (en) | no | 0/10 | 0/10 | 2.91s | 1.11s | 0.3 | 0.0 | 92% |
| openai/gpt-audio-mini (th, cloud) | no | 0/10 | **3/10** | 2.17s | 2.3s | 0.33 | 0.412 | 90% |

Thai round-trip CER absorbs the STT's own Thai errors — compare against Kokoro's
clean-English 0.0 rather than reading it as absolute.

**The cloud Thai engine fails on the tail, not the average.** `openai/gpt-audio-mini (th, cloud)` posts a competitive median CER but *answered* rather than read 3 of 10 sentences, and one invented navigation the router never produced. The
failures land on sentences that read like assistant output — recommendations,
promotions, locations — which is exactly what this kiosk generates. Full analysis
in the standalone TTS report.

## 4. The GPU question (production deployment)

The benchmarks above were measured on the RTX 4060 development machine. The target
production servers have **no GPU**, so each component was re-benchmarked against that
constraint — see `OBK_DEPLOYMENT_DESIGN.md` and `OPENROUTER_LLM_BENCHMARK.md`.

| Component | GPU-free option | Result |
|---|---|---|
| LLM | OpenRouter (5 models) | **Solved.** All scored 100 on the kiosk rubric; `qwen3.7-flash` at 1.34s / $0.47 per kiosk-month |
| STT | `openai/gpt-audio-mini` | **Solved, and better than local GPU** — WER 0.00 Thai vs 0.07 for `large-v3-turbo`, 100% language-ID, $5.40/kiosk-month |
| English TTS | `Kokoro-82M` | **Already CPU-only.** CER 0.0, no change needed |
| Thai TTS | none yet | **Open.** Cloud audio LLMs replied instead of reading on 3/10 sentences, inventing navigation. Needs a purpose-built cloud TTS or an on-prem GPU edge box |
| Embeddings | `bge-m3` on CPU | Stays local — OpenRouter serves no embedding models |

Running local speech on CPU was measured and rejected, not assumed: `large-v3-turbo`
took **10.76 s** on a 5.26 s Thai clip at 4 CPU threads (RTF 2.05) versus **0.58 s** on
the GPU.

## Conclusions

1. **The prototype stack survived its own benchmark**: every local choice
   (large-v3-turbo, qwen3:4b-instruct, F5-TTS-THAI + Kokoro) is the measured winner in
   its category on this hardware, or within noise of it.
2. **Bilingualism is the deciding constraint**, not raw accuracy — the strongest
   Thai-specialized models (Typhoon-whisper, Typhoon 2.1 LLM) fail on the English/
   code-switch side that a Bangkok mall cannot give up.
3. **8 GB VRAM was the frontier for the prototype**: models above ~5 GB spill to CPU and
   collapse in speed. The right local model is the best small one, not the biggest that boots.
4. **For production, the GPU is no longer the frontier — Thai voice is.** Understanding
   (LLM + STT) now runs GPU-free at equal or better quality than local. Thai speech
   synthesis is the single remaining component with no clean CPU or cloud answer, which
   makes it the deciding factor for whether OBK needs any GPU at all.
5. **Measure the tail, not the median.** Two findings only appeared under repetition:
   cloud STT can *translate* instead of transcribe (Thai clip returned as Japanese), and
   cloud TTS can *reply* instead of read. Both look fine on a single pass and on a median.
