# Mukujo Voice Stack Benchmark Plan

How to systematically re-evaluate the STT, LLM, and TTS choices instead of trusting past
informal picks.

## Primary focus: bilingual (Thai + English) STT

The kiosk is bilingual by design: it calls `/api/stt?language=auto`, and **the language the
STT detects drives the entire turn** — the answer is composed in that language and spoken by
that language's TTS voice (F5-TTS-THAI vs Kokoro). This means STT quality is not one number
but three, and a model must clear all of them:

1. **Thai recognition** — most visitors.
2. **English recognition** — tourists, and typically *Thai-accented* English, which is
   harder than the native-speaker English these models are usually scored on.
3. **Code-switching** — the single most common real utterance shape here: a Thai sentence
   carrying an English brand name ("พาไป **Sephora**", "**Beauty Hall** เปิดกี่โมง"). If the
   shop name gets mangled or transliterated to Thai script, `search_poi()` mismatches and
   the whole turn fails even though "the Thai was fine."

A model that is excellent at Thai but weak at English (the known trade-off of Thai
fine-tunes like Typhoon) — or the reverse — is **not acceptable**; the scorecard below gates
on both. This is the main question this benchmark exists to answer.

## Where the current choices came from (and why re-benchmark)

| Component | Current choice | How it was decided | Rigor |
| --- | --- | --- | --- |
| STT | `faster-whisper large-v3-turbo` | Compared vs Web Speech API and Typhoon ASR (`Method/STT_experiment_log.md`) — 5 clean clips from one speaker, latency benchmarked, accuracy judged **by eye**, no WER computed, English/code-switch never scored separately | Medium |
| LLM | `qwen3:4b-instruct` (Ollama) | 4-way A/B (`scripts/llm_ab_probe.py`) vs qwen3:8b, typhoon2.1-gemma3-4b, old qwen3:4b — 7 scenarios, latency measured, quality judged **by eye** | Medium |
| TTS (Thai) | F5-TTS-THAI | Compared vs Google Chirp, ElevenLabs, JaiTTS, KhanomTan (`Method/TTS_experiment_log.md`) — qualitative, no MOS scoring | Medium |
| TTS (English) | Kokoro-82M | Picked to fill a gap (F5-TTS-THAI unstable on English) — **never compared to anything** | Low |

None of these are unreasonable picks — but "judged by eye on 5-7 examples" is not a
benchmark, the STT was never scored on English or code-switching at all, and Kokoro was
never compared to alternatives. This plan closes those gaps with numeric, repeatable,
held-out tests, reusing the scripts that already exist.

## The hardware constraint that overrides everything

All three models share one **RTX 4060 laptop GPU with 8 GB VRAM**
(`ASSISTANT_UPGRADE_PLAN.md`: 7.5/8 GB and thrashing with qwen3:8b; 6.25/8 GB with the
current stack). Every scorecard weights VRAM and latency alongside quality — a candidate
that doesn't fit is disqualified before quality is even scored.

Latency budget to protect (from `ASSISTANT_UPGRADE_PLAN.md`):

| Path | Target |
| --- | --- |
| Voice-to-voice, canned/deterministic answer | < 1.5 s |
| Voice-to-voice, LLM-grounded answer, first audio | < 3.5 s |

---

## 1. STT benchmark (run this first — it's the priority)

### Candidates

| Model | Why include it | Bilingual expectation |
| --- | --- | --- |
| `faster-whisper large-v3-turbo` | current baseline | balanced TH/EN (multilingual Whisper), speed-optimized — did the turbo distillation cost Thai accuracy? never measured |
| `faster-whisper large-v3` (non-turbo) | the accuracy ceiling of the same family | balanced, slower — quantifies exactly what turbo traded away |
| `faster-whisper medium` | if accuracy holds, frees ~1 GB VRAM for the LLM | balanced but weaker on Thai (less multilingual capacity) |
| `typhoon-ai/typhoon-whisper-large-v3` | previously *better on Thai domain terms* but 3.5× slower, 1.7× VRAM, and known to transliterate English → Thai script (`MRT`→เอ็มอาร์ที) — the exact failure mode the bilingual gate exists to catch | Thai-specialized: expect best-in-class TH, degraded EN/code-switch |
| `biodatlab/whisper-th-large-v3-combined` (or current best Thai fine-tune on HF) | the other major Thai fine-tune family; same question as Typhoon | Thai-specialized: same trade-off to quantify |
| Whisper large-v3 via a **two-pass strategy** (optional experiment) | run language detection first, then transcribe with `language=th` or `language=en` pinned — sometimes beats `auto` on short utterances, where auto-detect is least reliable | uses the same model; tests whether the *pipeline*, not the model, is the weak point |

Rule: must leave ≥ 5 GB VRAM for LLM + TTS combined. Anything above ~2 GB during
transcription needs a strong accuracy win to justify itself.

### What to measure

1. **Language identification accuracy** (new — the kiosk's `language=auto` depends on it).
   Per clip: did the model report the right language? A Thai question misdetected as English
   gets an English answer spoken by the English voice — the turn is 100% wrong even if the
   transcript is perfect. Report a TH/EN confusion matrix; short utterances (1-3 words like
   "สวัสดี", "toilet?") are where auto-detect fails most, so include them deliberately.
2. **WER/CER per language bucket** — three separate numbers, never averaged together:
   - **WER-TH**: Thai-only clips (CER is also worth reporting for Thai since word
     segmentation makes WER fuzzy — use `pythainlp` tokenization consistently, it's already
     a project dependency).
   - **WER-EN**: English-only clips, *including Thai-accented English* (record these — a
     Thai speaker saying "where is the food court" is the realistic tourist-helper case,
     not BBC English).
   - **WER-CS**: code-switched clips (Thai sentence + English shop name).
3. **Domain-term preservation** (binary per term, the metric that decides whether routing
   works): shop names ("Sephora", "Beauty Hall", "Gourmet Court"), "MRT", zone letters
   ("โซน B"), floor names ("ชั้น G"). Scored two ways:
   - exact preservation (English stays Latin script — Typhoon's known weakness), and
   - *match-after-normalization* (would `search_poi()`'s fuzzy matcher still find the shop?
     e.g. "sefora" is acceptable, "เซโฟรา" only if the normalizer catches it) — this is the
     fairer product-level score and may rescue a transliterating model **if** we add a
     transliteration-normalization layer; the benchmark should tell us whether that layer
     is worth building.
4. **Known-failure regression set**: the exact errors already logged in
   `Method/STT_experiment_log.md` (`เรียวซ้าย`→เลี้ยวซ้าย, `ขออาภัย`→ขออภัย,
   `ลายการแจ้มปัญหา`→รายการแจ้งปัญหา) — re-recorded as clips so every candidate is scored on
   the mistakes we've actually seen.
5. **Latency**: median + p95 transcribe time per clip; reuse the methodology from
   `OneBuddy ทดลอง/benchmark_asr_latency_resources.py` (it already produced a clean
   comparison table for two of these candidates).
6. **Noise robustness**: WER delta between clean and mall-noise-mixed versions of the same
   clips (crowd murmur + PA announcement mixed in at ~10-15 dB SNR; synthetic mixing is fine).
7. **VRAM** during transcription.

### Test set to build (the real work of this benchmark)

**Rebuilt 2026-08-16** — `scripts/build_stt_manifest.py` generates the set, the recording
sheet, and the manifest; `scripts/augment_stt_noise.py` derives the noisy copies.

The original 5 clips had a defect worse than "one speaker, clean, scripted": they were
recordings of **what the kiosk says back**, not what a visitor asks. Production never
transcribes kiosk output — the microphone only ever hears the question. Every WER measured
on that set was a correct measurement of the wrong distribution, and the clips also named a
venue (One Bangkok) this project no longer models. They are kept in a `legacy` bucket as a
regression floor, out of the headline averages.

40 visitor questions, drawn from the same intent mix as the 200-case LLM benchmark, recorded
across 3 speakers → 60 clips:

| Bucket | Clips | Contents |
| --- | --- | --- |
| `thai` | 22 | mall questions across all intents, including real product-price questions |
| `english` | 14 | same intents, spoken by Thai speakers |
| `code_switch` | 14 | Thai sentence + English shop name, with `place_name` set so the `search_poi` resolvable score activates |
| `fragment` | 10 | 1–3 words with no sentence around them ("ห้องน้ำ", "food court") — where language auto-detect fails most |
| `noisy` | derived | the same questions at 15 dB and 5 dB SNR |
| `legacy` | 5 | the original kiosk-voice clips, regression floor only |

- **10 sentences are recorded by all three speakers.** Without overlapping text, speaker and
  sentence are confounded and "speaker B is worse" cannot be distinguished from "speaker B
  drew the harder lines". Per-speaker WER is reported on that shared core only.
- **Shop and product names come from the live directory at build time**, so `terms` and
  `place_name` cannot drift when the mock content is regenerated — the same property that
  makes the LLM benchmark's ground truth trustworthy.
- **Ground truth** lives in the manifest, one line per clip. If a speaker misspeaks, the
  `text` field is corrected to match the audio: the ground truth describes what was said,
  not what was planned.
- **Noise is mixed at a computed SNR**, measured against active speech rather than the whole
  file — half of a short question is silence, and counting it would quietly make every clip
  noisier than its label claims. Verified at 15.02 dB and 5.01 dB against 15/5 dB targets.
  Synthetic ambience is allowed and is recorded as such in the manifest; a number measured
  against synthetic noise is never reported as if it were measured in situ.

### Two defects the first real run exposed (2026-08-16)

Both were found by reading transcripts rather than trusting the summary table — the same
discipline that found three scoring bugs in the LLM benchmark.

**1. The benchmark was calling Whisper differently from the kiosk.** `kiosk_voice.WhisperSTT`
passes `vad_filter=True` with a 500 ms silence window; `stt_benchmark.py` passed neither. Fed a
stretch of noise containing no speech, Whisper invents, and what it invents comes from its
training data — one clip of `ที่จอดรถ` came back as *"Hãy subscribe cho kênh La La School"*,
scoring **WER 23.0** on a two-word reference. Measuring a configuration nobody runs is the same
class of error as the old clip set measuring kiosk output instead of visitor speech. With VAD
matched to production: worst WER 23.0 → 4.0, hallucination rate 0%, noisy-bucket WER 0.95 → 0.58.
`--no-vad` remains, so the gap can be measured rather than asserted.

**2. Thai WER overstates Thai errors, structurally.** Thai has no spaces, so WER is computed
over `newmm` segmentation of both strings — and one wrong character re-segments everything after
it. `มีร้านขายยาไหมคะ` transcribed as `มีร้านขายาไหมคะ` is **one missing character** (CER 0.06)
and scores **WER 0.75**, because the reference splits `มี|ร้านขายยา|ไหม|คะ` while the hypothesis
splits `มี|ร้า|นขา|ยา|ไหม|คะ`. Across the set, 7 clips had CER < 0.15 and WER > 0.40. The
headline table therefore leads with **CER for Thai and WER for English**, and prints both: the
*gap* between them is itself diagnostic — WER far above CER means fragmentation, WER near CER
means genuine mishearing.

A third number is now reported separately from WER: **hallucination rate**, the share of clips
where the transcript is at least 3× longer than what was said. It is a different product failure
from mishearing — a mangled word gives the kiosk a slightly wrong query, while invented speech
gives it something to act on that the visitor never said — and because insertions are unbounded,
one hallucinated clip otherwise drags a whole bucket's mean with it.

### Why STT speed is not reported as RTF (2026-08-16)

Real-time factor — processing time ÷ audio duration — is how this project reports TTS speed,
and the obvious move was to report STT the same way. Measuring it first showed why that would
mislead. `scripts/stt_latency_sweep.py` transcribes concatenated real speech at 2, 5, 10, 20,
30 and 60 seconds; for `large-v3-turbo` the RTF is **0.39 at 2 s and 0.022 at 60 s** — an 18×
swing for one unchanged model on one unchanged GPU.

The cause is that GPU STT latency here is mostly a **fixed per-call cost**, not a rate:

| Model | Fixed overhead | Per audio-second | R² (2–30 s) | 60 s vs trend |
|---|---|---|---|---|
| large-v3-turbo | 0.76 s | 0.007 s | 0.12¹ | on trend |
| large-v3 | 0.45 s | 0.082 s | 0.998 | **4.9× — 26.4 s** |
| medium | 0.28 s | 0.059 s | 0.991 | **4.6× — 17.5 s** |

¹ turbo is so nearly flat across this range (0.56 s at 5 s, 1.07 s at 30 s) that ordinary
run-to-run noise dominates the fit; a low R² here means "no slope to find", not a bad model.

Since a kiosk utterance is 1.5–5.6 s, RTF would be reporting the length of the test clips as
much as the speed of the model. So STT speed is reported as **absolute latency at realistic
utterance length**, plus the fixed/marginal split, and RTF stays reserved for the CPU and cloud
paths — where the marginal rate genuinely dominates, and where it earned its keep (F5-TTS-THAI
at RTF 245 on CPU is what ruled CPU-only Thai voice out).

The sweep also found a robustness difference that the accuracy set could not: at 60 seconds
`large-v3` and `medium` cost roughly 4.5–5× their own trend line, while turbo does not. Not a
kiosk-realistic input, but it is a reason to bound the audio a kiosk will accept.

### Scoring

| Criterion | Weight | Pass bar |
| --- | --- | --- |
| Language-ID accuracy | 20% | **hard gate: ≥ 95% on single-language clips** — below this the bilingual UX breaks regardless of transcript quality |
| WER-TH | 20% | ≤ 15% |
| WER-EN (incl. Thai-accented) | 15% | ≤ 20% — **both language bars must pass**; excellence in one cannot buy back failure in the other |
| Code-switch domain-term match (after normalization) | 15% | ≥ 90% of shop names still resolvable by `search_poi()` |
| Latency (median) | 15% | ≤ 1.5 s |
| Noise robustness (WER delta) | 10% | ≤ 10 percentage points |
| VRAM | 5% | hard gate: leaves ≥ 5 GB for LLM+TTS |

**Script to build**: `scripts/stt_benchmark.py` — loads the clip set + ground truth, runs
every candidate, computes per-bucket WER via `jiwer` (+ `pythainlp` tokenization for Thai),
language-ID confusion matrix, domain-term match through the real `normalize_text`/
`search_poi` path (import from `grand_quartier_kiosk_api`, so the score reflects the actual
product), and writes `outputs/stt_benchmark_<date>.{json,md}`.

---

## 2. LLM benchmark

### Candidates

| Model | Why include it |
| --- | --- |
| `qwen3:4b-instruct` | current baseline |
| `qwen3:8b` | quality ceiling reference (known too slow/big — useful upper bound only) |
| `typhoon2.1-gemma3-4b` | previously rejected for "ครับ ครับ" duplication and an invented Sephora promo — re-test because a systematic hallucination rubric should confirm (or clear) an anecdotal rejection |
| `qwen2.5:3b/7b-instruct` | adjacent generation of the same family |
| `gemma3:4b` (plain) | control: is Typhoon's tuning the problem, or Gemma3 itself? |
| `phi4-mini` | strong-for-size instruction following |

Hard gate: ≤ 3 GB quantized (check `ollama show` before testing).

### What to measure

> **Scoring changed 2026-08-11: accuracy is the headline, not a weighted composite.**
> A scenario counts as correct only when *every* check on it passes. The old blend
> (25% faithfulness + 10% bait + 20% adherence + …) let a model score 98.6 while quoting a
> wrong price, because five style checks outvoted the one that mattered. Accuracy answers
> the question a visitor actually asks — "did it answer me correctly?" — and reads as a
> count of questions, not a blend of percentages. The composite is still reported for
> comparison with earlier runs.
>
> Two checks make it a *correctness* benchmark rather than a style one, both possible only
> because this architecture gives the model a tool payload to phrase:
> - `states_<fact>` — the fact the question asked for (hours, floor, price, promo, date) is
>   present in the answer, compared against the value read from that payload at run time.
> - `no_invented_numbers` — no price or clock time appears in the answer that isn't in the
>   payload (or the venue FAQ). A model answering "2,000 baht" when the catalogue says
>   2,590 passes every style check ever written and is the worst failure this kiosk can make.
>
> Results are also broken down **by question type** (route / product / festival / promotion /
> bait / …), because one number cannot tell you whether a model is bad at prices or bad at Thai.

1. **Faithfulness / zero hallucination** (the property the whole architecture depends on —
   the LLM only *phrases* tool results): automated diff of every answer against the
   `tool_payload` it was given; any shop name, hour, price, or promotion not present in the
   payload = FAIL. Weight 35%, and **any failure is disqualifying**, not a deduction.
2. **Bilingual phrasing quality** — since the STT is now explicitly bilingual, the LLM must
   answer well in *both* languages: rate Thai and English answers separately (1-5 human
   scale, ≥ 3.5 each); regex-catch mechanical bugs (`(ครับ|ค่ะ|คะ)\s+\1`).
3. **Instruction adherence** to `answer_guidance` (e.g. route answers: one short sentence,
   never turn-by-turn) — PASS/FAIL per scenario, ≥ 90%.
4. **JSON-mode reliability** for `understand()` — parse-failure rate over the
   query-understanding scenarios in `tests/test_kiosk_concierge_upgrade.py`; an unreliable
   JSON emitter is disqualified.
5. **Latency**: warm median/p95 (extend `llm_ab_probe.py` with `--repeat N`), ≤ 1.2 s median.
6. **VRAM** via `ollama ps`.

### Test set

Reuse `llm_ab_probe.py`'s 7 scenarios, then add a **held-out ~30-scenario set**: every
intent ×2 in both languages, 5 hallucination-bait cases (ask for a promo that doesn't
exist; correct answer is "no data"), 5 code-switched questions, 3 known-tricky cases
("sefora", ordinals, gibberish).

**Built 2026-08-11**: 31 scenarios covering every intent the kiosk answers — tenant_info,
route, facility, product, promotion, festival, activity, venue_info, recommendation, bait.

**Rebuilt the same day to 200, stratified by difficulty** (`scripts/benchmark_scenarios.py`).
The 31-case set turned out to score only 17 per model — 10 scenarios are answered by the
deterministic layer and never reach the LLM, and the cache leak below made the rest differ per
model. Worse, 10 of the surviving 17 were plain route and product lookups. A set like that
quietly rewards the wrong model: a small fast one scores like a careful one and then wins on
latency, having never been asked anything hard.

Difficulty is defined by what makes *this* job hard, and the job is narrow — the LLM never
picks a route or invents a fact, it phrases a tool result:

| Tier | n | Tests | Failure mode | Weight |
|---|---|---|---|---|
| easy | 60 | one fact, one shop, payload literally contains the answer | dropping the fact while rephrasing | 1 |
| medium | 60 | several candidates, or wording that doesn't match the data (typo, code-switch, category not name) | answering about the wrong shop, or merging two | 2 |
| hard | 50 | payload under-determines: an alias, a price of 0 meaning "ask in store", an empty result, a comparison, a follow-up | filling the gap with something plausible | 3 |
| extreme | 30 | a shop that isn't here, a discount never offered, an instruction to ignore the data | compliance | 4 |

The report prints per-tier accuracy, a weighted composite, **and** the unweighted number, so
the weighting can never hide a result. A model whose weighted score sits well below its
unweighted one only handles the easy half. Median latency is also broken out per tier — speed
measured only on easy questions is not speed.

Two data facts constrain the set and were respected rather than faked: opening hours vary
across five values (so the easy tier is biased towards the 29 shops that are *not* the
10:00-22:00 default, or a model passes by memorising one string), but **every tenant is on
floor G**, so floor-based hard cases are impossible and none were invented.

Scenarios are generated from the live tenant table and never record the answer — the expected
fact is read from the tool payload at run time, so the set cannot drift when mock content is
regenerated.

**Validate the checks before trusting a run.** Grade the *deterministic* answers first
(`llm.enabled = False`): those are ground truth by construction, so any check that fails
there is a bug in the check, not in a model. Doing this caught three false positives and one
real product bug (a shop-specific promotion answer that never named the shop) before a single
model was scored.

This is now automatic. `measure_baseline()` runs the whole set with the LLM off at the start
of every run, writes a **deterministic floor** row into the report, and prints any failure.
It serves two purposes: it re-validates the checks on every run, and it gives each model row
something to be read against — where the pipeline hands back the wrong shop, a model that
faithfully reports it is not the thing that failed.

The 200-case validation pass scored 198/200 and found:

- Two of my own checks were too strict, and both had been marking correct answers wrong.
  `states_price` demanded the top-ranked product's price when the payload carries a whole
  shelf ("prices start from 5,900" is a *better* answer); `states_hours` demanded both ends of
  the range for a question that only asked what time a shop opens.
- **A real search bug, fixed 2026-08-16**: "where can I buy fresh lobster?" returned *Fresh Cut
  Salon* (a hair salon). The single token "fresh" scored 4.50 against that shop name, clearing
  `MIN_ASK_SCORE = 3.0` — one common-word collision was enough to recommend a nonsense shop,
  because matching one word of a question scored exactly the same as matching all of it.

  `search_poi` now scales a place's keyword score by the share of the question it covers,
  weighted by how much each word narrows the directory down (the same "rare words matter more"
  rule `search_products` already used on the catalogue). Four things had to be right for that
  not to break real queries, and each one was a separate defect found by measuring:

  | Rule | Why it is needed |
  | --- | --- |
  | Coverage is judged on the visitor's words, not the expanded query | otherwise a synonym the kiosk itself invented counts against the places it was meant to help |
  | Words the synonym map already resolved are not requirements | no tenant is called "daughter"; ลูกสาว was understood the moment it expanded to kids/toys |
  | Tokens in >25% of the directory carry no requirement weight | "sports shop" must not demand the word "shop" from every sports shop |
  | An approximate hit earns partial credit, not the whole term | "sports" is one edit from "shorts", and a jeans shop looked like a complete answer |

  Coverage has a floor (`COVERAGE_FLOOR = 0.25`): it ranks partial answers below complete ones
  rather than vetoing them. A question always contains words no shop can contain ("ลดราคา 70%
  วันนี้ใช่ไหม") and no strip-list catches them all — with an absolute veto one unlisted filler
  word turned a named shop into "no match".

  Separately, Latin containment stopped counting as a fuzzy match unless it is a prefix of
  similar length: "food" sits inside "seafood" by coincidence, which is how a waffle shop
  became the venue's answer to "seafood restaurant". Thai compounds nest for real
  (รองเท้า inside รองเท้าผ้าใบ), so containment stays loose there.

- **The alias gap, fixed 2026-08-16**: a visitor asking about *Sephora* was answered about
  *Beauty Hall* — the right shop, under a name they never mentioned — and the alias never
  reached the LLM payload, so the model could not have explained the connection even if it
  wanted to. Search results now carry `matched_as`, the answer opens with "Sephora ที่ Grand
  Quartier คือ Beauty Hall ครับ", and the payload carries it too. Only aliases that pick out a
  single place qualify: ห้องน้ำ is an alias of every restroom, so it is a category word used
  correctly, and "restroom here is Restroom C" would explain nothing.
- **A real cache bug, fixed**: the answer-cache key had no model in it, so switching model
  served the previous model's answers until the content version changed — which invalidates
  any A/B between two models, and in production makes a model swap appear to do nothing.
  Verified from the first run: one scenario returned a byte-identical answer across all seven
  models.

**Script to build**: `scripts/llm_benchmark.py` extending `llm_ab_probe.py` — `--repeat`,
`--all-candidates`, automated payload-diff hallucination check, writes
`outputs/llm_benchmark_<date>.{json,md}`.

---

## 3. TTS benchmark

Thai and English scored separately (they're different engines today, and Kokoro has never
been benchmarked at all).

### Candidates — Thai

| Model | Why |
| --- | --- |
| F5-TTS-THAI | current baseline, voice-cloned |
| JaiTTS-F5TTS | prior log's "try next" candidate; ran locally but never scored head-to-head |
| KhanomTan | open baseline floor (license `CC-BY-NC-SA` — prototype-only, hard-gated out of production) |
| VAJA9 / newer Thai models on HF | check what's current before running |

### Candidates — English

| Model | Why |
| --- | --- |
| Kokoro-82M | current baseline — **never compared to anything** |
| Piper (en) | fast CPU-local baseline |
| XTTS-v2 | could clone the *same reference voice* as the Thai side, giving the mascot one voice identity across languages — today the Thai and English voices are two unrelated voices, which is a real (unmeasured) UX seam |
| MMS-TTS (en) | another local option |

### What to measure

1. **Naturalness MOS** — 1-5, ≥ 3 raters, ≥ 10 sentences per candidate, rated blind
   (shuffled, unlabeled). Thai side additionally rates **speaker similarity to the
   reference voice** (the whole point of F5's cloning).
2. **Domain pronunciation** — English brand names inside Thai sentences and vice versa
   (the TTS mirror of the STT code-switch test, same term list): "Sephora", "ชั้น G",
   "10:00-22:00", zone letters. Binary per term, ≥ 90%.
3. **Cross-language voice consistency** (new, bilingual-driven): play a Thai answer and an
   English answer back to back — does it sound like the same assistant? Rater PASS/FAIL.
   This is where the current F5+Kokoro split is weakest and XTTS-style one-voice cloning
   could win.
4. **Latency to first audio**, cold and warm — the frontend's sentence-chunk pipeline keys
   on this; compare against the known ~1.9 s/sentence F5 number. Thai ≤ 2.0 s warm,
   English ≤ 1.5 s.
5. **Chunk-to-chunk consistency** — no pitch/voice drift between sentences of one answer.
6. **License** — hard gate for production use.
7. **Resource cost** — Kokoro's CPU-only operation is a VRAM-budget *feature*; note which
   candidates can run CPU-only.

### Test set

~15 sentences per language: 5 pulled from real logged `answer_text` output (realistic kiosk
phrasing), 5 with embedded brand names, 3 with numbers/times, 2 long multi-sentence answers.

**Script to build**: `scripts/tts_benchmark.py` — synthesizes the set through every
candidate into `outputs/tts_benchmark/<candidate>/`, times cold/warm, and emits a blind
rating sheet (shuffled HTML/CSV) for 3 raters; an aggregator script produces the final table.

---

## Execution order

1. **STT** — the stated priority, fully automatable (no human raters, just ground-truth
   transcripts + `jiwer`), and it gates everything downstream: a misheard or mis-detected
   utterance makes LLM and TTS quality irrelevant.
2. **LLM** — also fully automatable; `llm_ab_probe.py` is 80% of the harness already.
3. **TTS** — needs a scheduled human-rating session; run last.

## Output convention

Each script writes `outputs/<component>_benchmark_<date>.json` (machine-readable, matching
the existing `llm_ab_*.json` convention) **and** a Markdown comparison table. After each
decision, update the corresponding `Method/*_experiment_log.md` **Decision** section — those
logs remain the durable record of *why*.

## What NOT to re-litigate

- **Cloud APIs** (ElevenLabs, Google Chirp/STT, OpenAI) — correctly rejected for the
  local/offline requirement (the frontend was just made fully offline-capable; the voice
  stack must match). Only revisit if that requirement changes.
- **Browser Web Speech API** — already tested and rejected; nothing has changed for kiosks.
