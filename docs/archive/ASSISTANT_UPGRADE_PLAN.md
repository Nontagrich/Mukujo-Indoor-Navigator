# Assistant Upgrade Plan — bilingual (TH/EN), local, low latency

Date: 2026-07-06
Goal: Mukujo answers in the customer's language (ask Thai → answer Thai, ask English → answer
English), fully local, with voice-to-voice latency low enough for a kiosk conversation.

## Where latency actually goes today (measured)

| Stage | Current | Note |
| --- | --- | --- |
| STT (faster-whisper large-v3-turbo, beam 5) | ~0.6–1.9 s | fine, tunable |
| Deterministic answer (canned/locked) | 13–23 ms | already instant |
| LLM phrasing (qwen3:8b warm) | 3.2–3.6 s | the big cost |
| TTS (F5-TTS-THAI, short sentence) | ~1.9 s | per sentence, every time |
| **Root constraint** | **RTX 4060 Laptop, 8 GB VRAM — measured 7.5/8 GB used** | qwen3:8b (~5.2 GB) + whisper turbo (~1.5 GB) + F5-TTS (~2 GB) overflow into shared memory → everything slows down |

The single biggest latency problem is not any one model — it's that the three models together
don't fit in 8 GB, so the GPU thrashes. Fixing the VRAM budget fixes most of the latency.

## Recommended stack

### LLM — swap qwen3:8b → a 4B model (~2.5 GB VRAM)

The LLM only *phrases* deterministic tool results (it never invents facts or routes), so a 4B
model is sufficient — this is exactly the architecture that makes small models safe here.

| Option | Why | How |
| --- | --- | --- |
| **qwen3:4b-instruct-2507 (primary)** | Same family as today (drop-in: same /no_think handling), strong Thai + English, ~2.5 GB, roughly halves generation time | `ollama pull qwen3:4b-instruct-2507` |
| **Typhoon2.1-Gemma3-4B (A/B candidate)** | SCB10X, Thai-specialized — likely more natural Thai phrasing; we already trust Typhoon from the STT experiments | GGUF from HuggingFace + Ollama Modelfile |
| qwen3:8b (fallback) | Keep behind the existing `MUKUJO_KIOSK_LLM_MODEL` env var for quality comparison | already installed |

Decision method: rerun the 31-scenario matrix with Ollama ON for both 4B models, compare
phrasing quality by eye (Thai and English), keep the better one. Deterministic tests are
unaffected (LLM is mocked there).

### STT — keep faster-whisper large-v3-turbo, tune it

Already the right choice: one model does both languages **and tells us which language was
spoken** (`info.language`) — that drives the bilingual answer for free.

- `beam_size 5 → 1`: ~2× faster on short kiosk utterances, negligible accuracy loss. Measure.
- Keep VAD filter as-is.
- Stop forcing `language="th"` from the kiosk UI toggle: pass `auto`, use the detected language.
- Optional later: typhoon-whisper-large-v3 (already experimented with, logs in
  `typhoon_mic_transcripts.jsonl`) converted to CTranslate2 — slightly better Thai, but only
  worth it if we see real Thai transcription misses in demos.

### TTS — dual engine, routed by answer language

| Language | Engine | Why |
| --- | --- | --- |
| Thai | **F5-TTS-THAI (keep)** + caching | Won the bake-off in `TEST TTS/` on quality; latency fixed by caching below, not by swapping |
| English | **Kokoro-82M** (new) | Full English sentences through F5-Thai sound unstable/Thai-accented. Kokoro: 82M params, top-tier English, <0.3 s, runs on **CPU** → zero VRAM cost |

F5 latency fixes (bigger win than replacing it):
1. **Pre-synthesized cache for canned/locked answers.** Greeting, thanks, capabilities,
   venue info, no-match, ask-destination, report-issue, recommendation templates are fixed
   strings — synthesize once at startup (or lazily on first use), store wav on disk keyed by
   `sha1(text)`, serve instantly forever after. Most kiosk interactions hit this path → ~0 ms TTS.
2. **Runtime LRU cache** for repeated dynamic answers (same shop asked twice).
3. Try `step 32 → 16` (~2× faster synthesis); keep if quality holds by ear.

Fallback if Thai synth is still too slow live: KhanomTan (already tested, in `TEST TTS/`) as an
instant-but-lower-quality option. Expected unnecessary once caching + the VRAM fix land.

### Resulting VRAM budget (everything resident, no thrash)

| Model | VRAM |
| --- | --- |
| qwen3:4b (Q4) | ~2.5 GB |
| faster-whisper large-v3-turbo (int8_float16) | ~1.5 GB |
| F5-TTS-THAI + vocoder | ~2 GB |
| Kokoro (CPU) | 0 |
| **Total** | **~6 GB of 8 GB** ✅ |

## Bilingual answer routing (ask Thai → Thai, ask English → English)

1. **Voice input**: faster-whisper auto-detects → `answer_language = info.language` (th/en).
2. **Typed input**: script detection — any Thai codepoint (U+0E00–U+0E7F) → `th`, else `en`.
   The UI language toggle becomes the *default/fallback*, not a hard override.
3. Everything downstream already supports both languages: canned answers have th+en variants,
   `SYSTEM_PROMPT_TH`/`SYSTEM_PROMPT_EN` exist, route steps are bilingual.
4. TTS routes on `answer_language`: th → F5, en → Kokoro.

## Streaming pipeline (perceived latency)

Today: STT → full LLM answer → full TTS → play (costs stack up serially).
Target: overlap them.

```
mic → STT (0.7s) → intent/tools (ms) ─┬─ canned/locked → cached wav → play (~0ms)
                                      └─ LLM (stream tokens)
                                           → split at first sentence boundary
                                           → TTS sentence 1 while LLM continues
                                           → play sentence 1 while TTS sentence 2 runs
```

- Ollama `stream: true`, cut at Thai/EN sentence boundaries (pythainlp `sent_tokenize` / period).
- Audio plays as a queue of sentence clips; kiosk UI text still updates progressively.
- Warmup at startup: keep_alive the LLM, load whisper, register F5 voice + one dummy synth
  (kills the current ~8 s first-call penalty).

### Latency targets (voice-to-voice, warm)

| Path | Today | Target |
| --- | --- | --- |
| Canned (greeting, venue info, no-match…) | ~3 s | **< 1.5 s** (STT + cached wav) |
| Deterministic locked (recommendation, promo) | ~4 s | **< 2 s** (STT + first cached/short synth) |
| LLM-grounded (tenant info, route phrasing) | ~7–9 s | **< 3.5 s to first audio** |

## Implementation phases (each independently shippable)

- [x] **A. Bilingual routing** — auto language detection (STT `info.language` + Thai-script
  check for typed input), answer + TTS follow it. Tests: Thai question → Thai answer,
  English question → English answer, mixed session alternates correctly.
- [x] **B. LLM swap** — pull qwen3:4b-instruct-2507, A/B against Typhoon2.1-4B on the scenario
  matrix, wire model name through env var, measure warm latency + VRAM. *Biggest single win.*
- [x] **C. TTS caching** — disk cache for canned/locked answers + LRU for dynamic; wire into
  `/api/tts`; measure cache-hit latency.
- [x] **D. English TTS** — Kokoro-82M on CPU behind the same `/api/tts` (route by language);
  keep F5 for Thai.
- [x] **E. Streaming** — sentence-split TTS + sequential audio queue with prefetch in the kiosk
  frontend (Ollama token-streaming skipped: at 0.7–1.2 s total generation with the 4B model,
  SSE complexity wasn't worth <1 s; sentence splitting captures the multi-sentence win).
- [x] **F. Verify + docs** — latency benchmark script (records p50/p95 per path), full pytest
  suite, README + memory update with measured numbers.

Suggested order: **B → A → C → D → E → F**. B alone (VRAM fits) should cut LLM latency roughly
in half before any other work.

## Out of scope (deliberately)

- Cloud APIs (ElevenLabs, Google Chirp) — project requirement is local.
- Voice activity / barge-in (interrupting Mukujo mid-answer) — worthwhile later, separate plan.
- Replacing F5-TTS-THAI — caching + budget fix addresses latency without giving up the
  bake-off-winning Thai voice quality.

## Results (measured 2026-07-06, `scripts/latency_benchmark.py`, warm steady-state)

- **LLM winner: qwen3:4b-instruct** (Ollama tag; the `-2507` tag does not exist on the
  registry). A/B via `scripts/llm_ab_probe.py`, results in `outputs/llm_ab_*.json`:
  - qwen3:8b baseline: 3.23 s warm mean, good quality.
  - qwen3:4b-instruct: **1.66 s warm mean** (probe) / 0.7–1.2 s in steady-state benchmark,
    clean concise Thai + English, correctly refuses to invent (e.g. "no promo data for Sephora").
  - typhoon2.1-gemma3-4b (Q4_K_M): 1.31 s but doubles "ครับ ครับ" on every Thai answer,
    injects unasked promotion info, and answered a Sephora promo question with Beauty Hall's
    promo — rejected on quality.
  - old qwen3:4b (non-instruct): unusable — leaks chain-of-thought as the answer.
- **VRAM: 6.25 GB / 8 GB** with qwen3:4b-instruct + Whisper turbo + F5-TTS all resident
  (was 7.5/8 GB and thrashing with qwen3:8b).
- **Latency (median over HTTP, warm)**: canned ask 0.02 s; LLM-grounded ask 0.69–1.23 s;
  TTS cache hit 0.01–0.03 s; TTS cold synth ~3.6 s (F5 Thai) / ~3.6 s (Kokoro EN first call).
  - Voice-to-voice, canned path: **0.95 s** (target <1.5 s ✓).
  - Voice-to-voice, grounded path: 5.5 s if the full answer is a brand-new synth; the
    frontend sentence-queue starts audio after the first sentence (~half that), and any
    previously-spoken answer replays from cache at ~0 ms.
- **Bilingual**: ask Thai → Thai, ask English → English (incl. after mixed-language history —
  regression-tested with a mocked LLM and live-verified against qwen3:8b/4b). STT auto-detects.
- **Test suite: 98 passed** (was 81; +9 bilingual, +4 cache, +4 English-TTS routing).
- Bonus fix: `f5_backend.py` now returns 422 with the offending text instead of crashing with
  `IndexError` when synthesis yields no audio.

### Debugging note (Windows)

Testing Thai HTTP payloads with `curl -d '{"text":"ไทย..."}'` from Git Bash **corrupts the Thai
to `??????` in argv** — it looks like a server bug but isn't. Browsers and Python `requests`
send clean UTF-8. Always verify Thai payloads with a Python script, never curl on the
command line.
