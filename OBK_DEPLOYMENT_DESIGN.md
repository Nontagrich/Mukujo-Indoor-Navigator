# Mukujo — OBK Production Deployment Design (no GPU)

Date: 2026-08-11 · Status: **design for review, nothing built yet**

## 0. The problem in one paragraph

Today's architecture is organised around a single RTX 4060: the LLM, speech-to-text, and
Thai speech synthesis all live in one 8 GB VRAM budget, on the same box as the API, and
`ARCHITECTURE.md` §5 states the rule outright — *"fit the VRAM budget."* OBK is 16 VMs,
~100 vCPU, ~380 GB RAM, and **zero GPU**. Three of the five AI components cannot be moved,
only replaced. The routing, search, intent, and session layers — the actual product — move
across unchanged.

---

## 1. What breaks, measured rather than assumed

| Component | Today | Needs GPU | On an OBK CPU box | Verdict |
|---|---|---|---|---|
| LLM `qwen3:4b-instruct` | Ollama, ~2.5 GB VRAM | yes | — | **Solved** → OpenRouter, already benchmarked |
| STT `faster-whisper large-v3-turbo` | CUDA, ~1.5 GB VRAM | yes | **RTF 2.05** — 10.8 s for a 5.3 s clip | **Must go cloud** |
| TTS Thai `F5-TTS-THAI` | GPU, ~2 GB VRAM | yes | **RTF 245.9** — 973 s for a 3.96 s sentence | **Must go cloud or GPU edge** |
| TTS English `Kokoro-82M` | ONNX on CPU | no | unchanged | **Keep as-is** |
| Embeddings `bge-m3` | Ollama | partly | ~0.3–1 s per query embed | **Keep on CPU** |

The STT row is measured, not estimated: `faster-whisper` on 4 CPU threads (matching one
OBK Web/App server) took **10.76 s** on a 5.26 s Thai clip with `large-v3-turbo`, and 3.27 s
with `small` — against **0.58 s** on the RTX 4060. Dropping to `small` to buy speed also
costs Thai accuracy, and the July benchmark already showed `medium` at WER 0.27 on hard
Thai versus 0.13 for turbo. **There is no CPU configuration that meets a kiosk latency
budget at acceptable Thai accuracy.**

Two facts make Thai TTS the hardest item, not the LLM:

- `Kokoro-82M` runs happily on CPU but **has no Thai voice** — its voice pack covers
  en/ja/zh/es/fr/hi/it/pt. Thai is the primary language of this kiosk.
- `F5-TTS-THAI` is the only Thai voice in the stack, and it is GPU-bound by a factor that
  leaves no room to negotiate.

### Why F5-TTS-THAI cannot run on CPU (measured, not assumed)

F5-TTS is a **flow-matching** model, not a single-pass synthesizer. Generating one sentence
solves an ODE by running a ~330M-parameter Diffusion Transformer `nfe_step` times — 32 by
default — then a Vocos vocoder pass. That is roughly two orders of magnitude more arithmetic
per second of audio than `Kokoro-82M`, which is 82M parameters in a single ONNX forward pass,
and is exactly why Kokoro is comfortable on CPU while F5 is not.

Measured on 4 CPU threads (one OBK Web/App server), 3.96 s of Thai audio:

| `nfe_step` | Synthesis time | RTF | Note |
|---|---|---|---|
| 32 (default) | **973.0 s** | **245.9** | 16 minutes for a 4-second sentence |
| 16 | 465.8 s | 117.7 | audible quality loss |
| 8 | 231.7 s | 58.6 | badly degraded |
| — | — | **0.42** | same model on the RTX 4060 |

**CPU is ~585× slower than GPU here**, and the sampling-step knob scales almost perfectly
linearly (245.9 → 117.7 → 58.6), so it cannot close the gap: extrapolating to `nfe_step=1` —
which produces noise rather than speech — still lands near RTF 7.3. Even at settings well past
unusable, F5 on CPU never reaches real time. A faster server CPU does not change this
conclusion; a 10× faster machine would still sit at RTF ~25.

So the "just run it on CPU" path does not exist for the product's main language. Thai voice
needs either a purpose-built cloud TTS or a GPU — there is no third option.

Two environment traps if anyone re-runs this: `torch.cuda.is_available()` returns `True` even
with `CUDA_VISIBLE_DEVICES` cleared, and `f5_tts_th` binds `device` into *default arguments* at
import time, so it must read `False` **before** the import. And pydub needs ffmpeg on `PATH`
to decode the `.m4a` reference (`f5_backend.py` wires this via `imageio_ffmpeg`).

---

## 2. First decision: where the kiosk ends and OBK begins

Everything else follows from this. The kiosk is physical hardware in a mall; OBK is a
datacentre. They are separated by a WAN link that does not exist in today's single-box design.

**Option A — Thin kiosk (recommended).** The kiosk runs Chromium in kiosk mode and nothing
else. All API, routing, search, session, and AI traffic goes to OBK via the load balancer.

- One deployment to operate, patch, and monitor. Content updates are instant everywhere.
- Adding a kiosk is provisioning a browser, not a server.
- **Cost:** the kiosk is dead if the mall's uplink drops, and every mic recording crosses
  the WAN before transcription starts.

**Option B — Fat kiosk.** Each kiosk runs the FastAPI process locally (CPU-only: routing,
search, intents, Kokoro English TTS all work on CPU) and calls OBK/cloud only for STT,
Thai TTS, and the LLM.

- Survives a WAN outage in degraded form: deterministic answers and routing keep working,
  which is exactly the graceful-degradation path the code already implements.
- **Cost:** N deployments to keep in sync; venue data updates must be distributed.

**Recommendation: Option A, with a deliberate offline fallback.** The deterministic core is
already designed to answer without the LLM, so the kiosk should cache the route graph,
directory, and canned answers in the browser and keep serving map + directory + routing when
the backend is unreachable. That gets most of Option B's resilience without N servers. This
should be an explicit requirement, not an accident.

---

## 3. Placement map

| OBK VM | vCPU / RAM | Mukujo role |
|---|---|---|
| `LoadBalancer-PRD(01/02)` — **public 203.159.103.81** | 4 / 16 | TLS termination, kiosk + phone entry, rate limiting, health-check failover |
| `WebServer-PRD(01–04)` | 4 / 16 | Kiosk API (FastAPI/uvicorn), stateless × 4, serves the webapp static bundle |
| `AppServer-PRD(01–04)` | 4 / 16 | AI gateway: STT/TTS/LLM proxying + retries, TTS cache warming, `bge-m3` embeddings on CPU, nightly ETL and route-graph builds |
| `RedisServer-PRD(01/02)` | 4 / 8 | Sessions, answer cache, TTS audio cache index, query-embedding cache |
| `DBServer-PRD` | 16 / 96 / 5 TB | PostgreSQL — tenants, promotions, events, feedback, transcripts |
| `InfluxDBServer-PRD` | 8 / 32 | Per-stage latency, intent counts, cache hit rate, STT/TTS failures |
| `MongoDBServer-PRD` | 8 / 32 | Venue GeoJSON + route graph documents (optional — files in git also work) |
| `PDFServer-PRD` (Windows) | 4 / 16 | Out of scope; reporting exports only |

**Sizing note:** with the AI workloads external, the Web and App tiers are I/O-bound proxies,
not compute. A deterministic answer is 13–23 ms today; the 32 vCPU across those eight boxes
is far more than this workload needs. The real capacity question is concurrent voice
sessions, and that is answered by the cloud STT/TTS quota, not by OBK. **The infrastructure
is not the bottleneck — the external AI services are.**

---

## 4. Replacing the three GPU workloads

### 4.1 STT — validate, don't guess

You already have the harness: `scripts/stt_benchmark.py`, a 5-clip manifest with Thai,
hard-Thai, and code-switch buckets, and a WER/term-preservation rubric that produced the
July numbers. The clips are still on disk. **Extend `CANDIDATES` with cloud engines and run
the same rubric** — that gives a like-for-like comparison against the 0.07/0.13/0.13 WER
baseline instead of a vendor claim.

**Measured 2026-08-11** — four cloud candidates against the local GPU baseline, same manifest,
same rubric, 3 repeats per clip:

| Engine | Lang-ID | Lang stable | WER thai | WER code-switch | Worst WER | Latency med | $/mo per kiosk |
|---|---|---|---|---|---|---|---|
| `large-v3-turbo` (local, **GPU**) | 100% | 100% | 0.07 | 0.13 | 0.19 | 0.79s | local |
| **`openai/gpt-audio-mini` (cloud)** | **100%** | **100%** | **0.00** | **0.03** | **0.08** | 1.98s | **$5.40** |
| `google/gemini-2.5-flash-lite` | 80% | 100% | **0.93** | 0.03 | 0.93 | 4.41s | $2.80 |
| `mistralai/voxtral-small-24b` | 60% | 100% | 0.07 | 0.33 | 1.00 | 4.56s | $26.93 |
| `xiaomi/mimo-v2.5` | 100% | **40%** | 0.83 | 0.63 | 2.07 | 12.97s | $2.15 |

**`openai/gpt-audio-mini` is the pick, and it is more accurate than the local GPU model** —
0.00 WER on four of five clips versus 0.07–0.13 for `large-v3-turbo`, at 100% language-ID and
100% stability. It costs 2.5× the GPU model's latency (1.98s vs 0.79s) and $5.40/kiosk/month.
That removes the last GPU dependency from the *understanding* half of the pipeline.

**The failure mode this benchmark exists to catch:** a general-purpose LLM doing ASR can decide
to **translate rather than transcribe**. Gemini rendered a Thai clip as Japanese
(`蘭カフェが一番近いのはG階です`) and MiMo produced a different language on 3 of 5 clips, run to
run. A dedicated ASR does not do this. Any cloud STT candidate must therefore be scored on
**language stability across repeats**, not a single-pass WER — a one-shot benchmark would have
scored Gemini as either flawless or unusable purely on luck.

The bilingual gate from the July report still applies. Note that **every** engine tested,
including the local one, renders "One Bangkok" as "วัน Bangkok" — transliterating "One" into
Thai. On the venue's own name, that is worth an explicit fix (alias or biasing), not a rubric
footnote.

### 4.2 Thai TTS — measured, and the one component still without a clean answer

**Measured 2026-08-11**, same round-trip CER rubric, 10 Thai / 10 English sentences:

| Engine | GPU | Replied instead of read | Warm med | CER med | CER worst | Terms kept |
|---|---|---|---|---|---|---|
| `F5-TTS-THAI` (local) | **yes** | 0/10 | 2.10s | 0.181 | 0.535 | 50% |
| `Kokoro-82M` (local, EN) | no | 0/10 | 1.23s | 0.000 | 0.025 | 92% |
| `openai/gpt-audio-mini` (cloud) | no | **3/10** | 1.97s | 0.144 | 3.907 | 90% |

On the median the cloud engine *beats* F5 — better CER, better latency, far better domain-term
survival, no GPU. **The tail disqualifies it anyway.** Three of ten sentences were answered
rather than read, each opening with `ได้เลยครับ`, and one invented navigation the router never
produced (`สามารถขึ้น Lift...`). The failures land on sentences that read like assistant
output — recommendations, promotions, location statements — which is exactly what this kiosk
generates, so 30% is a floor for real traffic rather than a worst case.

Prompt framing matters more than expected and was worth measuring: an imperative system prompt
("TTS ENGINE MODE, do not answer") was answered anyway, while delimiting the payload as data
(`<text_to_speak>`) produced verbatim speech far more often. Delimiters beat imperatives — the
same lesson as prompt injection. But a non-zero invention rate on the product's own sentences
cannot be prompted away; it needs a guard.

**Conclusion: OpenRouter is the wrong shape for TTS.** Its catalogue holds four audio-output
models — two are music generators, and `openai/gpt-audio` is $10/1M output, over the cap. The
two real options remain:

1. **A purpose-built cloud TTS** (Google Cloud TTS or Azure Speech, both with Thai neural
   voices that read text rather than reason about it). Needs its own API key; not yet tested.
2. **Keep `F5-TTS-THAI` on an on-prem GPU edge box.** With STT now solved cloud-side, Thai
   voice would be the *only* GPU workload left — a much smaller box than the original
   all-in-one design, and the one component with a product reason to stay in-house
   (voice identity, §14) and a compliance reason (audio never leaves OBK, §33).

Three properties of the existing design make either path cheaper and faster than it first looks:

- The **disk cache already exists** and is keyed by voice+speed+text. A kiosk repeats a small
  set of sentences — canned answers, venue info, route phrasings — so most synthesis is a
  cache hit at 0.01–0.03 s, not a cloud call.
- Move that cache to **Redis** so all four Web servers share one warm cache instead of four
  cold ones.
- **Pre-warm it.** Canned answers and the top-N shop phrasings can be synthesised at deploy
  time, making the common path never touch the network.

This also retires a known production bug: the July report flagged that F5's first synthesis
after boot exceeds the 30 s client timeout and the kiosk drops its first spoken answer.
A cloud engine plus a pre-warmed shared cache removes that failure mode entirely.

**Voice identity is a real loss to flag:** F5-TTS-THAI is a voice *clone* — Mukujo has a
specific voice today. A stock cloud Thai voice will sound different. If that voice is part of
the brand, it needs a decision, not a silent substitution.

### 4.3 Embeddings — stay local

**OpenRouter serves no embedding models at all** (verified against the live catalogue: every
model is `…→text`). `bge-m3` therefore stays on an AppServer CPU. This is tolerable because
the tenant index is precomputed offline and only the *query* embed is on the request path,
and it only fires for free-form queries that missed every keyword rule. Cache query
embeddings in Redis; if CPU latency proves too high, downsize to a smaller multilingual
embedder rather than adding a third AI vendor.

---

## 5. Data layer

`DATABASE_MIGRATION_PLAN.md` is already moving off JSON into SQLite. OBK changes the target:
SQLite is single-node and four Web servers cannot share it. Retarget the same migration at
**PostgreSQL on `DBServer-PRD`**, and split by access pattern:

| Data | Home | Why |
|---|---|---|
| Tenants, promotions, events, feedback | PostgreSQL | Relational, date-windowed queries already written |
| Sessions (30-min TTL) | Redis | TTL-native; must be shared across Web servers |
| Answer cache | Redis | Must include the **model name** in the key — see below |
| TTS audio cache | Redis + shared volume | Shared warm cache across all Web servers |
| Analytics / latencies | InfluxDB | Time-series, already structured for it |

**Carry this bug forward:** the answer cache currently keys on
`intent|entity|language|data_version` with **no model identifier**. That is already wrong in
a single-model deployment when the model changes, and it will silently serve stale answers
across a model switch. Add the model to the key during the migration.

---

## 6. What OBK unlocks

The QR mobile hand-off is **LAN-only by design** today — a documented limitation, since phones
cannot reach a loopback or private-LAN server. `LoadBalancer-PRD(01)` has a public IP.
Pointing the QR at a public HTTPS URL makes the phone hand-off work over cellular, not just
mall Wi-Fi. This is a genuine feature unlock, and it is nearly free — but it also means the
mobile route view becomes internet-facing and needs rate limiting and a signed/expiring URL
rather than a guessable `from_id`/`to_id` pair.

---

## 7. Risks and open questions

1. **How many kiosks?** Nothing here can be sized properly without it. It drives cloud STT/TTS
   quota, LB capacity, and cost per month.
2. **WAN dependency is new.** Today a kiosk is self-contained. On OBK it depends on the mall
   uplink, OBK, and 1–2 cloud vendors. Every added hop is a new way for the mascot to go
   silent. The offline fallback in §2 is the mitigation and should be scoped as real work.
3. **PDPA / voice data residency.** Visitor audio would leave Thailand for a cloud STT vendor.
   This is a legal question, not a technical one, and it may constrain vendor choice to
   in-region endpoints. It should be settled before the STT benchmark picks a winner.
4. **Latency budget must be re-measured end to end.** Today's 0.95 s canned voice-to-voice
   assumes everything is local. The new path is kiosk → WAN → OBK → cloud → back. The 1.34 s
   LLM median measured from this laptop is not the number a kiosk in a mall will see.
5. **Multilingual is still blocked in the pipeline, not the models.** All five benchmarked
   models handled zh/ja/ko/ru perfectly, but `detect_language()` returns only `th|en`, every
   formatter's else-branch is Thai, and TTS routes non-English to the Thai voice. Foreign
   language support is pipeline work, and it should be scoped alongside this move rather than
   after, because it changes the TTS vendor requirements.

---

## 8. Phased plan

| Phase | Work | Exit criteria |
|---|---|---|
| **1. Decide** | Kiosk count; thin vs fat kiosk; PDPA position on cloud audio; voice-identity call | Written answers to §7.1–7.3 |
| **2. Benchmark the replacements** | Extend `stt_benchmark.py` with cloud engines; benchmark cloud Thai TTS with the existing round-trip CER rubric | WER/CER tables comparable to the July baseline |
| **3. Cut over the AI layer** | `OpenRouterClient` to production; STT + Thai TTS behind the existing `/api/stt` and `/api/tts` interfaces | Kiosk runs GPU-free on one box; 135 tests still pass |
| **4. Data layer** | Retarget migration to PostgreSQL; sessions + caches to Redis; add model to cache key | Two API instances share state correctly |
| **5. Deploy to OBK** | LB + 4 Web + 4 App; health checks; InfluxDB metrics | `/api/health` green behind the LB; failover verified |
| **6. Harden** | Offline fallback; TTS cache pre-warm; public QR with signed URLs; rate limiting | Kiosk survives a simulated WAN cut in degraded mode |

Phases 2 and 3 are the risky ones and are worth doing on the current GPU laptop before any
OBK provisioning — they need no infrastructure and they are where the unknowns are.

---

## 9. What I need from you

1. **Kiosk count and locations** — blocks all sizing.
2. **Thin or fat kiosk** — §2. My recommendation is thin + offline fallback.
3. **Is visitor audio allowed to leave Thailand / leave OBK?** — may veto cloud STT entirely,
   in which case the honest answer is that this deployment needs at least one GPU box.
4. **Does Mukujo's cloned voice need to be preserved?** — if yes, cloud Thai TTS is not a
   drop-in and we need a different plan for the voice.
