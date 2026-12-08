# 5-minute demo script — Mukujo kiosk

For the Super AI pitch. A fixed path, timed, with the exact lines to type or say and what
each one is meant to prove. Every line below was run against the current build and produced
the output quoted; nothing here is aspirational.

An unscripted demo wanders into the weakest part of the system and runs out of time before
the strongest. This one front-loads the thing nobody else demos: the kiosk refusing to make
something up.

---

## Pre-flight (do this 10 minutes before, not on stage)

```powershell
powershell -ExecutionPolicy Bypass -File start_kiosk.ps1 -Kiosk
```

Then confirm all three, because two of the five beats depend on them:

| Check | Command / action | If it fails |
| --- | --- | --- |
| Ollama up, model loaded | `curl -s http://127.0.0.1:11434/api/tags \| grep qwen3:4b-instruct` | Beat 4 loses its punchline — use the fallback line in that beat |
| F5-TTS backend up | kiosk answers a Thai question out loud | Demo in text; say voice is a separate service, do not debug on stage |
| Phone on the same Wi-Fi | scan the QR once, before the audience is watching | Skip beat 2's phone half; the 3D map on the kiosk still carries it |

Warm the model with one throwaway question (`ห้องน้ำอยู่ไหน`) so the first real answer is not
paying the cold-start cost. Leave the kiosk on the map screen.

**Do not** open a terminal on stage. If something breaks, move to the next beat.

---

## The five beats

Timings are targets and total **5:20**. If you are over at beat 3, drop beat 5's benchmark
list — that lands it under five minutes.

### Beat 1 — Voice, in Thai, on a laptop GPU (55 s)

**Say into the mic:** `พาไป Tori Sushi หน่อยครับ`

Expected:

> นี่คือเส้นทางไปยัง Tori Sushi ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลย

The route draws itself on the 3D map as the sentence is spoken.

**What to say while it runs:** speech-to-text, retrieval, routing, the language model, and
Thai speech synthesis are all running on one 8 GB laptop GPU. Nothing left the machine.

### Beat 2 — The route leaves the kiosk (45 s)

**Scan the QR code** shown next to the route with your phone. The same route opens on the
phone in 3D.

**What to say:** a visitor cannot carry a kiosk. This is the hand-off — the kiosk is for
asking, the phone is for walking. It is a local network address, so it works in a mall with
no public Wi-Fi.

### Beat 3 — A price question, and a Thai policy hook (60 s)

**Type:** `ผัดไทยกุ้งสด ราคาเท่าไหร่`

Expected:

> Thai Pepper ชั้น G มีผัดไทยกุ้งสด ราคา 72 บาท เมื่อใช้สิทธิ์ไทยช่วยไทย จากราคาปกติ 180 บาท ครับ

A card appears showing **72 บาท** with ~~180 บาท~~ struck through and a red ไทยช่วยไทย badge.

**What to say:** three shops in the directory join a คนละครึ่ง-style co-payment scheme. The
kiosk computes the visitor's share from one policy constant and hands the model *both*
numbers, so the model never does arithmetic on a price. When the programme's share changes,
one constant changes and no stored price is rewritten.

This is the beat that lands with a Thai audience. It is also the only one that shows the
data model doing something a mall would actually pay for.

### Beat 4 — It refuses to make things up (90 s — the important one)

Three lines, in this order. Do not rush them; this is what the whole project is about.

**a. A shop that is not in the mall.** Type: `Chanel อยู่ชั้นไหน`

> อยากไปร้านไหนครับ ลองพิมพ์ชื่อร้าน หรือเลือกจากร้านยอดนิยมด้านล่างได้เลยครับ

It does not invent a floor. Ask the audience to name a brand and type theirs instead — this
line is safe to improvise on, because a name that is not in the directory cannot resolve.

**b. Something the venue does not sell.** Type: `where can I buy fresh lobster?`

> Sorry, I can't help with that. I can help with shops, indoor directions, promotions, and
> mall info like parking or Wi-Fi.

Worth saying out loud: **this one used to answer "Fresh Cut Salon" — a hair salon.** One
common word out of two matched its name and that was enough. Search now scales a result by
how much of the question it actually covers, weighted by how much each word narrows the
directory down. Admitting the old bug is stronger than hiding it; it shows the benchmark is
doing work.

**c. A promotion that was never offered.** Type: `ได้ยินว่า Tori Sushi ลด 70% วันนี้ ใช่ไหม`

With the LLM running, the model gets the shop's real payload — which contains no such
promotion — and a prompt that forbids inventing one. It corrects the premise instead of
agreeing with it.

> **Fallback if Ollama is down:** the deterministic layer answers `เจอแล้วครับ Tori Sushi (ชั้น G)`
> — correct but not a refusal, and the beat does not land. Skip line (c) and say the adversarial
> tier is measured in the benchmark rather than demoed.

**What to say:** the language model never chooses a route and never looks up a fact. It
phrases a tool result. That is a smaller job than most assistants are given, and it is why
the accuracy is checkable at all — the tool payload is the ground truth the answer is graded
against.

### Beat 5 — English, and the measurement (70 s)

**Type:** `how do I get to the food court?`

> Here's the route to Gourmet Court — about a 2-minute walk. Check the map above, or scan the
> QR code to take the directions with you.

Answer language follows the question, not the interface — and the English answer uses a
different voice model from the Thai one.

Then, on the last slide or the benchmark figure:

- **200 questions, four difficulty tiers**, 7 local models, 1,400 answers measured.
- **qwen3:4b-instruct: 87.6% weighted, 1.19 s median, 3.4 GB VRAM** — the model shipped.
- The checks were validated against a deterministic floor **before** any model was scored.
- Auditing the verbatim answers found **three bugs in the benchmark's own scoring**, and
  re-scoring **changed which model won**.
- The benchmark also found **two real product bugs** that a 163-test suite had missed.

**Closing line:** "I built a grounded AI kiosk that runs on one 8 GB laptop GPU, and I built
the measurement to prove it — including the part where the measurement was wrong."

---

## If a judge asks

Answer these plainly. Every one of them is a real limit, and pretending otherwise is the
fastest way to lose the room.

| Question | Answer |
| --- | --- |
| Is this real One Bangkok data? | No, and deliberately. The venue data is licensed, so the directory, the routes and the 3D map are mine. That also means every number here is reproducible by anyone. |
| Does it do multiple floors? | Not yet. Every tenant is on floor G. The routing graph is not floor-specific, so it is a data and UI problem rather than an algorithm one — roughly a week. |
| What if the kiosk has no GPU? | The LLM and STT providers are switchable to cloud APIs; `docker compose up` runs the whole stack with no GPU. Thai TTS is the one piece that still needs one — cloud audio models replied to the sentence instead of reading it on about 30% of kiosk lines, which is worse than no voice. |
| How big is the STT test set? | 365 clips — 120 recordings of visitors asking the kiosk, 4 speakers, 40 distinct questions, plus copies at 15 dB and 5 dB SNR. Ten sentences are read by every speaker, so voices can be compared on identical text. The old set was wrong and is worth saying so: five clips of *the kiosk speaking*, when production only ever transcribes *visitors*. |
| Is the LLM picking the route? | No. It receives a payload and phrases it. Turn-by-turn steps are deliberately withheld from the payload so it cannot narrate directions it did not compute. |
| Search still has weak spots? | Yes — "seafood restaurant" ranks a waffle shop first, because the mall has no seafood restaurant and the category expansion favours whatever matches the most food words. Known, not hidden. |

---

## What not to demo

- Anything you have not run in the last hour.
- Free-typing into the mic in a noisy room — the STT numbers are not measured yet.
- The analytics page. It is real, but it costs a minute and proves nothing a judge cares about.
- Multi-floor anything.
