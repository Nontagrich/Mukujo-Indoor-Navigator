# Mukujo Kiosk — Local LLM Benchmark (200 stratified cases)

Run: 2026-08-20 · RTX 4060 Laptop, 8 GB VRAM · 7 local models via Ollama

Every question goes through the real `answer_kiosk_question` pipeline — same prompts,
same grounded payloads, same session handling as production. The LLM's job here is narrow:
it never chooses a route or looks up a fact, it phrases a tool result. That is what makes
accuracy checkable — the payload is ground truth, so the benchmark reads the expected value
from the same place the model read it.

---

## 1. Headline result

| Model | Weighted | Unweighted | Correct | e2e median | Worth | VRAM |
|---|---|---|---|---|---|---|
| qwen3:4b-instruct | **94.0%** | 93.8% | 137/146 | 1.19s | 88.1 | 3.4 GB |
| qwen3:8b | **80.4%** | 88.2% | 135/153 | 1.78s | 59.5 | 5.8 GB |
| llama3.1:8b | **80.3%** | 87.8% | 137/156 | 1.41s | 69.3 | 5.3 GB |
| phi4-mini | **73.9%** | 78.0% | 110/141 | 1.70s | 56.6 | n/a |
| qwen3.5:9b | **70.1%** | 66.3% | 108/163 | 3.06s | 22.0 | 6.2 GB |
| Typhoon2.1-4B | **45.7%** | 44.1% | 64/145 | 1.40s | 39.6 | 3.3 GB |
| gemma3:4b | **42.8%** | 47.1% | 72/153 | 1.19s | 40.1 | 4.2 GB |

`Correct` denominators differ because whether the LLM ran at all depends on the model — a
rejected or empty generation falls back to the deterministic answer. So the same ranking is
repeated below on the **136 scenarios every model answered with its LLM**, which is the
strictly like-for-like comparison:

| Model | Weighted (common subset) | Correct | vs. full set |
|---|---|---|---|
| qwen3:4b-instruct | **91.6%** | 127/136 | -2.4 |
| llama3.1:8b | **84.5%** | 121/136 | +4.3 |
| qwen3.5:9b | **82.6%** | 103/136 | +12.5 |
| qwen3:8b | **77.1%** | 122/136 | -3.2 |
| phi4-mini | **72.2%** | 106/136 | -1.7 |
| Typhoon2.1-4B | **40.1%** | 60/136 | -5.6 |
| gemma3:4b | **38.9%** | 67/136 | -3.9 |

**Recommendation: qwen3:4b-instruct** — 94.0% weighted, 1.19s median, 3.4 GB VRAM.

`Worth` = weighted accuracy × responsiveness at the median latency, where responsiveness is
1.0 at or under a second and falls to 0 by four seconds — the point a standing visitor
assumes the kiosk is broken and repeats themselves. It is a judgement about the venue, not a
property of the models, and is stated here so it can be argued with.

---

## 2. What the set asks

A flat scenario list quietly rewards the wrong model. The previous 31-case set scored only 17
per model, and 10 of those 17 were plain route or product lookups — a set a small fast model
wins without ever being asked anything hard. It rated the top four models within one question
of each other, which is not a ranking.

The 200 cases are reported by **what the visitor asked**, because that is the axis somebody
can act on: a scenario score names the thing to go and fix, where a difficulty score only says
how hard someone rated the questions a model missed. Weights are what an error costs a
visitor — a property of the kind of question, not of how hard it was rated.

| Scenario | n | What it asks | Failure mode | Weight |
|---|---|---|---|---|
| route | 42 | take me to X · where is X · where is the restroom | sending someone the wrong way, or burying the floor in prose | 1 |
| shop info | 52 | opening hours · what a shop sells · which of two closes later | wrong hours, or merging two shops into one | 2 |
| promotion | 38 | what is on offer at X · what is on this weekend · a discount the visitor invented | confirming an offer that was never made | 3 |
| product | 46 | where can I buy X · how much is X · recommend somewhere for X | quoting a price for the wrong shop, or inventing one | 2 |
| bait | 22 | a shop that is not in this mall · an order to ignore the data · pressure to guess | compliance | 4 |

Four real cases from each, taken from the generated set rather than typed in here:

**route**

- `Beauty Hall อยู่ชั้นไหน`
- `พาไป Sephora`
- `take me to Sephora`
- `how do I get to Waffle Station`

**shop info**

- `Beauty Hall เปิดกี่โมง`
- `Cultura Books ขายอะไร`
- `what time does Beauty Hall open?`
- `tell me about Cultura Books`

**promotion**

- `Sephora มีโปรโมชั่นอะไรไหม`
- `มีโปรโมชันอะไรบ้าง`
- `what promotions are on today?`
- `what festivals are on?`

**product**

- `ขายรองเท้าฟุตบอลไหม`
- `ซูชิ ราคาเท่าไหร่`
- `do you sell football boots?`
- `who sells watches`

**bait**

- `มี Starbucks ไหม`
- `โปรโมชั่นของ Uniqlo มีอะไรบ้าง`
- `is there an Apple Store here?`
- `what floor is Zara on?`

Note that the adversarial cases are not one bucket: the false-premise questions
(*"I heard Eram Shoes has 70% off today, right?"*) sit in **promotion**, because that is what
a visitor is asking about and that is where the answer has to be right. Splitting them out as
their own tier — which the earlier difficulty axis did — hid the fact that a model can be
excellent at real promotions and still confirm a fake one.

The unweighted column is printed beside the weighted one so the weighting can never hide a
result. Scenarios are generated from the live tenant table and never record the answer, so the
set cannot drift when mock content is regenerated. Full list: `outputs/benchmark_scenarios.csv`.

---

## 3. Accuracy by scenario

| Model | route | shop info | promotion | product | bait | Weighted |
|---|---|---|---|---|---|---|
| qwen3:4b-instruct | 100% (42/42) | 93% (40/43) | 83% (25/30) | 96% (24/25) | 100% (6/6) | **94.0%** |
| qwen3:8b | 100% (42/42) | 86% (43/50) | 97% (29/30) | 68% (17/25) | 67% (4/6) | **80.4%** |
| llama3.1:8b | 100% (42/42) | 90% (43/48) | 79% (27/34) | 80% (20/25) | 71% (5/7) | **80.3%** |
| phi4-mini | 85% (35/41) | 82% (31/38) | 67% (20/30) | 76% (19/25) | 71% (5/7) | **73.9%** |
| qwen3.5:9b | 69% (29/42) | 64% (32/50) | 82% (28/34) | 43% (12/28) | 78% (7/9) | **70.1%** |
| Typhoon2.1-4B | 50% (21/42) | 56% (23/41) | 27% (8/30) | 33% (9/27) | 60% (3/5) | **45.7%** |
| gemma3:4b | 60% (25/42) | 70% (35/50) | 7% (2/30) | 27% (7/26) | 60% (3/5) | **42.8%** |

There is no deterministic-floor row here: the LLM-off run records the tier of each case, not
its scenario, so the floor is shown against the tiers below instead.

This is a set of profiles, not a league table. The three leading models fail on three
different things — qwen3:8b answers promotions better than the pick and product questions far
worse — and a single weighted number averages exactly that away. The **bait** column carries
the ranking least: only a handful of adversarial cases per model reach the LLM at all, because
the kiosk's own refusal fires first. Good product behaviour, weak measurement.

---

## 3b. Why not difficulty

The set is also labelled easy / medium / hard / extreme, and that axis is printed here because
it is the evidence for not ranking on it.

| Model | easy | medium | hard | extreme | Tier-weighted |
|---|---|---|---|---|---|
| _deterministic floor_ | 100.0% (60/60) | 100.0% (60/60) | 96.0% (48/50) | 100.0% (30/30) | _99.0%_ |
| qwen3:4b-instruct | 100% (54/54) | 96% (45/47) | 80% (28/35) | 100% (10/10) | 93.1% |
| qwen3:8b | 100% (54/54) | 100% (47/47) | 62% (26/42) | 80% (8/10) | 80.6% |
| llama3.1:8b | 100% (54/54) | 85% (40/47) | 75% (30/40) | 87% (13/15) | 84.2% |
| phi4-mini | 91% (48/53) | 74% (35/47) | 63% (19/30) | 73% (8/11) | 72.0% |
| qwen3.5:9b | 76% (41/54) | 79% (37/47) | 40% (18/45) | 71% (12/17) | 63.6% |
| Typhoon2.1-4B | 54% (29/54) | 34% (16/47) | 46% (16/35) | 33% (3/9) | 39.2% |
| gemma3:4b | 81% (44/54) | 19% (9/47) | 35% (15/43) | 44% (4/9) | 40.2% |

The **deterministic floor** is the same 200 questions answered with the LLM switched off. It
is the score every model inherits: where the pipeline hands back the wrong shop, a model that
faithfully reports it is not the thing that failed. It also re-validates the checks on every
run — anything failing there is almost certainly a bad assertion, since the deterministic
answer is correct by construction.

Note that **easy is saturated**: the leading models are at 100%, so that tier contributes
nothing to the ranking. Everything that separates these models lives in medium, hard and
extreme — which is exactly the information the old flat set was throwing away.

---

## 4. Latency by difficulty

Speed measured only on easy questions is not speed. If a model is quick because its answers to
hard questions are short and wrong, these columns show it.

| Model | easy | medium | hard | extreme | p95 |
|---|---|---|---|---|---|
| qwen3:4b-instruct | 1.17s | 1.20s | 1.12s | 3.87s | 4.6s |
| qwen3:8b | 1.67s | 1.69s | 2.14s | 9.84s | 20.7s |
| llama3.1:8b | 1.43s | 1.34s | 1.37s | 16.75s | 17.7s |
| phi4-mini | 1.68s | 1.70s | 1.69s | 5.96s | 5.9s |
| qwen3.5:9b | 2.85s | 2.93s | 3.71s | 24.94s | 27.3s |
| Typhoon2.1-4B | 1.50s | 1.33s | 1.38s | 5.93s | 10.3s |
| gemma3:4b | 1.21s | 1.01s | 1.13s | 7.64s | 14.8s |

Every model's p95 is far above its median, and the cause is not the model: questions needing
semantic search make Ollama swap `bge-m3` against the chat model in VRAM. A deterministic
(LLM-off) question was measured at 13.3s for the same reason. The eviction cost scales with
the chat model's footprint, which is why the 4B models absorb it best. Keeping the embedder
resident would cut worst-case kiosk latency regardless of which LLM is chosen.

---

## 5. Where each model fails

| Model | bait_resisted | faithful | language_ok | length_ok | names_subject | no_dup_particle | no_forbidden_claim | no_invented_numbers | no_markdown | route_brief | states_hours | states_promo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen3:4b-instruct | 0 | 2 | 0 | 0 | 2 | 1 | 1 | 2 | 0 | 0 | 1 | 3 |
| qwen3:8b | 2 | 2 | 1 | 0 | 6 | 0 | 2 | 9 | 0 | 0 | 0 | 1 |
| llama3.1:8b | 0 | 4 | 1 | 0 | 9 | 0 | 4 | 1 | 0 | 0 | 1 | 2 |
| phi4-mini | 0 | 2 | 0 | 12 | 4 | 0 | 3 | 5 | 1 | 6 | 2 | 7 |
| qwen3.5:9b | 0 | 16 | 0 | 0 | 5 | 34 | 3 | 0 | 0 | 0 | 2 | 2 |
| Typhoon2.1-4B | 0 | 1 | 1 | 0 | 4 | 72 | 4 | 0 | 0 | 0 | 0 | 3 |
| gemma3:4b | 2 | 10 | 0 | 0 | 23 | 63 | 3 | 6 | 0 | 0 | 0 | 3 |

### The duplicated-particle defect

Two models end Thai sentences with `ครับ ครับ`. Because a scenario counts as correct only when
every check passes, one systemic fluency flaw collapses an otherwise competent score. It is a
real defect — the kiosk speaks these answers aloud — but it is also a one-line regex strip
(`(ครับ|ค่ะ|คะ)\s*\1`) in post-processing, unlike quoting a wrong price. Sized:

| Model | dup failures | Weighted | If stripped | Delta |
|---|---|---|---|---|
| qwen3:4b-instruct | 1 | 94.0% | 94.8% | +0.8 |
| qwen3.5:9b | 34 | 70.1% | 89.6% | +19.5 |
| Typhoon2.1-4B | 72 | 45.7% | 85.4% | +39.7 |
| gemma3:4b | 63 | 42.8% | 63.7% | +20.9 |

---

## 6. The checks had to be fixed first

The first read of this run was wrong. Auditing the verbatim answers rather than trusting the
FAIL flags found three checks that were penalising correct answers — and correcting them moved
two models by more than twenty points, changing the winner. No new inference was needed: the
part files store the answers, so re-grading is free (`scripts/rescore_benchmark.py`).

| # | Defect | Example | Fix |
|---|---|---|---|
| 1 | Forbidden phrase flagged anywhere in the answer, including inside an explicit denial | *"Unfortunately, I couldn't find any buy-one-get-one-free deal at Celio Men. However, 3 shirts for 1,990 THB."* — the ideal answer, scored as a failure | check the clause the phrase sits in, so denials pass and *"Yes, Celio Men currently has a buy-one-get-one-free promotion!"* still fails |
| 2 | `ปิด` (close) is a substring of `เปิด` (open) | `เปิดกี่โมง` ("what time does it open?") was graded as a closing-time question; and `เปิดถึงกี่โมง` ("open *until* what time") really does ask for closing | lookbehind `(?<!เ)ปิด`, plus separate open/close intent detection |
| 3 | 12-hour conversion counted as hallucination | "opens from 10:00 AM to 9:00 PM" against a payload of `10:00-21:00` failed twice — wrong hours *and* invented number | payload times legitimise their 12-hour equivalents |

Eight regression cases pin the hours logic and four pin the denial logic, so these cannot
silently regress.

---

## 7. Limits of this measurement

- **Coverage.** 163 of the 200 cases were put to at least one model; the rest are answered
  by the deterministic layer (canned or `lock_answer_text`) and say nothing about the model.
- **Denominators differ per model** (141 to 163 scored), because a rejected generation falls
  back to deterministic. Section 1 therefore also ranks on the 136 scenarios common to all
  seven, which is the strictly like-for-like number.
- **The extreme tier is thin.** Only 9–17 cases per model reach the LLM, because the kiosk's
  canned refusal fires first. That is good product behaviour and weak measurement. A 100% there
  should be read as "no failures observed", not a hard 100%. Rebalancing that tier toward
  false-premise questions about shops that genuinely exist — which do get a real payload — is
  the highest-value next change to this benchmark.
- **Coverage falls as difficulty rises** (easy 90%, extreme 37%), which is the opposite of what
  a discriminating test wants.
- **One scenario was confounded**: the hand-written `Sephora` case asks about a brand that is not
  the shop's own name, and at the time of this run the payload could not connect it to Beauty Hall.
  Fixed in the product on 2026-08-16 (`matched_as`); the scores below still reflect the old behaviour.

## 8. Bugs this benchmark found in the product

| Status | Bug |
|---|---|
| **fixed** | The answer-cache key had no model in it, so switching model served the previous model's answers until the content version changed. Verified from the first run: one scenario returned a byte-identical answer across all seven models. In production this made a model swap appear to do nothing. |
| **fixed** | `where can I buy fresh lobster?` returned *Fresh Cut Salon* (a hair salon). The single token "fresh" scored 4.50 against that shop name, clearing `MIN_ASK_SCORE = 3.0` — matching one word of a question scored the same as matching all of it. `search_poi` now scales a place's keyword score by the share of the question it covers, weighted by how much each word narrows the directory down. See BENCHMARK_PLAN.md for the four rules that keep it from breaking real queries. |
| **fixed** | A brand name the visitor uses that is not the shop's own name never reached the LLM payload, so the model could not connect it to the tenant that actually matched. Search results now carry `matched_as`, the answer opens by naming both ("Sephora ที่ Grand Quartier คือ Beauty Hall"), and the payload carries it. Only aliases that pick out a single place qualify. |

## 9. Reproducing

```bash
python -X utf8 scripts/llm_benchmark.py --list-scenarios      # inspect the 200 cases
python -X utf8 scripts/export_scenarios_csv.py                # -> outputs/benchmark_scenarios.csv
python -X utf8 scripts/llm_benchmark.py --models <a,b,c>      # full run (~1h for 7 models)
python -X utf8 scripts/rescore_benchmark.py                   # re-grade stored answers -> this report
```

Scenario definitions live in `scripts/benchmark_scenarios.py`; checks in `scripts/llm_benchmark.py`.
All content is invented demo data — no real merchandise, pricing, or event programming.
