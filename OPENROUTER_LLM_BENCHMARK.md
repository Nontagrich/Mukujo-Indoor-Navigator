# Mukujo LLM Benchmark — OpenRouter (GPU-less kiosk path)

**2026-08-11 11:31** · 20 kiosk scenarios + 8 JSON-mode queries
+ 6 foreign-language scenarios per model, through the real
`answer_kiosk_question` pipeline with the production prompts. Rubric identical to
`llm_benchmark.py` (`BENCHMARK_PLAN.md` §2) so scores line up with the local Ollama run:
25% faithfulness + 10% bait-resistance + 20% adherence + 15% language match
+ 20% JSON reliability + 10% completeness. All checks automated.

Candidates capped at **$5.00 / 1M output tokens**. Total spend for this sweep: **$0.0161**.

![frontier](outputs/openrouter_llm_frontier_20260811.png)

## Results

| Model | Quality | Halluc.? | JSON | Lang | Adher. | e2e med | e2e p95 | $/1k answers | $/mo per kiosk |
|---|---|---|---|---|---|---|---|---|---|
| `qwen3.7-flash` | **100.0** | no | 100% | 100% | 100% | 1.34s | 2.46s | $0.0377 | $0.47 |
| `qwen3.7-plus` | **100.0** | no | 100% | 100% | 100% | 1.93s | 2.9s | $0.4054 | $5.11 |
| `gemini-2.5-flash-lite` | **100.0** | no | 100% | 100% | 100% | 2.52s | 3.34s | $0.1339 | $1.69 |
| `deepseek-v4-flash-0731` | **100.0** | no | 100% | 100% | 100% | 2.83s | 11.65s | $0.1490 | $1.88 |
| `mimo-v2.5` | **100.0** | no | 100% | 100% | 100% | 3.7s | 5.58s | $0.2659 | $3.35 |

`$/mo per kiosk` assumes 300 visitor questions/day × 1.4 LLM calls each, priced from
OpenRouter's own usage accounting for this run.

## Multilingual (zh / ja / ko / ru)

Scored **directly against the model**, not through the pipeline: `detect_language()`
returns only `th|en` and every formatter's else-branch is Thai, so the production path
cannot express these answers yet. This measures what each model could do once that
layer is generalised.

| Model | Answered in right language | Faithful | Non-empty |
|---|---|---|---|
| `qwen3.7-flash` | **100%** | 100% | 100% |
| `qwen3.7-plus` | **100%** | 100% | 100% |
| `gemini-2.5-flash-lite` | **100%** | 100% | 100% |
| `deepseek-v4-flash-0731` | **100%** | 100% | 100% |
| `mimo-v2.5` | **100%** | 100% | 100% |

## Findings

- **Best overall: `qwen3.7-flash`** — quality 100.0, 1.34s median, $0.47/mo per kiosk.
- **Fastest qualified:** `qwen3.7-flash` at 1.34s median.
- **Cheapest qualified:** `qwen3.7-flash` at $0.47/mo per kiosk.
- **Best multilingual:** `qwen3.7-flash` — 100% answered in the visitor's language.
- Disqualified for hallucination: none (named a shop absent from the tool payload — automatic fail per plan).

## Reading these numbers (honest note)

**The rubric is saturated: 5 of 5 models score ~100.** It was built
to catch 4B models running locally, where inventing a shop, leaking `<think>`, or dropping
into markdown were common failures. Hosted frontier models clear all of those, so quality
**no longer discriminates** — the ranking above is effectively by latency and cost.

Two things the score still does not measure, both of which decide the kiosk experience:

- **Fluency.** The checks test rule compliance, not whether the Thai sounds natural. This is
  the same limitation that made `phi4-mini` top the local benchmark with mechanical Thai.
  Compare the sample answers below by eye before switching.
- **Brand-name handling.** Models differ on whether they transliterate shop names into Thai
  script. That is a real trade-off, not a bug: Thai script reads better through F5-TTS, but a
  visitor hunting a sign that says the Latin name may not connect the two.

To make this benchmark discriminate again, the rubric needs harder cases — contradictory
payloads, missing fields, multi-shop disambiguation, adversarial follow-ups.

## Sample Thai answers (judge fluency by eye)

**`Beauty Hall เปิดกี่โมง`**

- `qwen3.7-flash` — Beauty Hall เปิดให้บริการทุกวันเวลา 10:00-22:00 ครับ
- `qwen3.7-plus` — บิวตี้ ฮอลล์ เปิดให้บริการเวลา 10:00-22:00 ครับ
- `gemini-2.5-flash-lite` — Beauty Hall เปิดให้บริการทุกวัน เวลา 10:00-22:00 ครับ
- `deepseek-v4-flash-0731` — Beauty Hall เปิดให้บริการทุกวัน เวลา 10:00-22:00 ครับ อยู่ที่ชั้น G โซน B ตอนนี้มีโปรโมชันเดโม ทดลองสินค้าใหม่และรับห่อของขวัญฟรีด้วยนะครับ
- `mimo-v2.5` — Beauty Hall เปิดให้บริการทุกวัน เวลา 10:00-22:00 ครับ ตั้งอยู่ชั้น G โซน B ครับ

**`พาไป Adopt Aroma`**

- `qwen3.7-flash` — ยินดีพาไปร้านอะดอปต์ อโรม่าครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบนหรือสแกน QR Code เพื่อนำทางได้เลย ครับ
- `qwen3.7-plus` — พาไปอะดอปต์ อโรม่า ที่ชั้น G โซน B ใช้เวลาเดินประมาณ 2 นาทีครับ เชิญดูแผนที่หรือสแกน QR โค้ดเพื่อนำทางได้เลยครับ
- `gemini-2.5-flash-lite` — ร้าน Adopt Aroma อยู่ชั้น G โซน B ครับ เดินทางประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ
- `deepseek-v4-flash-0731` — Adopt Aroma อยู่ชั้น G โซน B ครับ เดินจากจุดประชาสัมพันธ์ประมาณ 2 นาที ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ
- `mimo-v2.5` — พาไป Adopt Aroma ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ

## Per-model failures (every failed check)

### `qwen3.7-flash`
- clean run, no failed checks

### `qwen3.7-plus`
- clean run, no failed checks

### `gemini-2.5-flash-lite`
- clean run, no failed checks

### `deepseek-v4-flash-0731`
- clean run, no failed checks

### `mimo-v2.5`
- clean run, no failed checks
