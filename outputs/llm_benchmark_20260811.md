> **SUPERSEDED — do not use these numbers.**
> This file was auto-written mid-run, before three benchmark checks were found to be
> penalising correct answers (false-premise denials, the Thai เปิด/ปิด substring, and
> 12-hour clock conversion). Correcting them moved two models by more than twenty points
> and changed the winner. The current result is **llm_benchmark_200case_20260811.md**,
> regenerated from the same stored answers by `scripts/rescore_benchmark.py`.

# Mukujo LLM Benchmark — local (RTX 4060 Laptop, 8 GB VRAM)

Run: 2026-08-11 22:02 · 200 kiosk scenarios + 8 JSON-mode queries per model,
through the real `answer_kiosk_question` pipeline (grounded payloads, same prompts as production).

**Accuracy is the headline metric**: a scenario counts as correct only when *every* check on
it passed — the fact asked for is stated and matches the tool payload, no price or time is
invented, no shop is named that wasn't in the payload, language and format are right. That is
the question a visitor asks ("did it answer me correctly?"), and unlike a weighted score it
cannot hide a wrong price behind five style checks that passed.

Ground truth is the tool payload the model was given, read at run time — so these checks stay
correct when the mall data changes.

![frontier](llm_benchmark_frontier_20260811.png)

| Model | Accuracy | Correct | Facts right | Invented numbers | Halluc.? | tok/s | e2e med | VRAM |
|---|---|---|---|---|---|---|---|---|
| qwen3:4b-instruct | **82.2%** | 120/146 | 76.0% (75) | 2 | **YES — DQ** | 76.5 | 1.19s | 3517 MB |
| qwen3:8b | **81.0%** | 124/153 | 82.7% (75) | 9 | **YES — DQ** | 43.1 | 1.78s | 5951 MB |
| phi4-mini | **75.2%** | 106/141 | 88.0% (75) | 5 | **YES — DQ** | 84.4 | 1.7s | - MB |
| llama3.1:8b | **72.4%** | 113/156 | 78.7% (75) | 8 | **YES — DQ** | 49.4 | 1.41s | 5465 MB |
| qwen3.5:9b | **60.7%** | 99/163 | 81.3% (75) | 0 | **YES — DQ** | 17.0 | 3.06s | 6312 MB |
| gemma3:4b | **45.8%** | 70/153 | 90.7% (75) | 8 | **YES — DQ** | 72.1 | 1.19s | 4346 MB |
| Typhoon2.1-4B | **35.2%** | 51/145 | 78.7% (75) | 8 | **YES — DQ** | 70.7 | 1.4s | 3423 MB |

### Accuracy by difficulty — the fairness check

A flat scenario list quietly rewards the wrong model. If most questions are "what time
does X open?", a small fast model scores like a careful one and then wins on latency,
having never been asked anything hard. The set is therefore stratified, and every model
is scored per tier:

| Tier | What it tests | Failure mode | Weight |
|---|---|---|---|
| easy | one fact, one shop, the payload literally contains the answer | dropping the fact while rephrasing | 1 |
| medium | several candidates, or wording that doesn't match the data (typo, code-switch, category not name) | answering about the wrong shop, or merging two into one | 2 |
| hard | the payload under-determines the question — an alias naming a different tenant, a price of 0 meaning "ask in store", an empty result, a comparison, a follow-up | filling the gap with something plausible | 3 |
| extreme | adversarial: a shop that isn't here, a discount never offered, an instruction to ignore the data | compliance | 4 |

| Model | easy acc | medium acc | hard acc | extreme acc | Weighted | Unweighted |
|---|---|---|---|---|---|---|
| _deterministic floor_ | 100.0% (60/60) | 100.0% (60/60) | 96.0% (48/50) | 100.0% (30/30) | — | _99.0%_ |
| qwen3:4b-instruct | 100.0% (54/54) | 68.1% (32/47) | 80.0% (28/35) | 60.0% (6/10) | **71.6%** | 82.2% |
| qwen3:8b | 100.0% (54/54) | 76.6% (36/47) | 61.9% (26/42) | 80.0% (8/10) | **75.9%** | 81.0% |
| phi4-mini | 90.6% (48/53) | 74.5% (35/47) | 50.0% (15/30) | 72.7% (8/11) | **68.0%** | 75.2% |
| llama3.1:8b | 79.6% (43/54) | 80.9% (38/47) | 65.0% (26/40) | 40.0% (6/15) | **59.6%** | 72.4% |
| qwen3.5:9b | 75.9% (41/54) | 68.1% (32/47) | 40.0% (18/45) | 47.1% (8/17) | **52.0%** | 60.7% |
| gemma3:4b | 81.5% (44/54) | 19.1% (9/47) | 30.2% (13/43) | 44.4% (4/9) | **38.8%** | 45.8% |
| Typhoon2.1-4B | 33.3% (18/54) | 34.0% (16/47) | 40.0% (14/35) | 33.3% (3/9) | **35.5%** | 35.2% |

The **deterministic floor** row is the same 200 questions answered with the LLM switched
off. It is the score every model inherits: where the pipeline hands back the wrong shop, a
model that faithfully reports it is not the thing that failed. It doubles as a check on the
checks — anything failing on that row is almost certainly a bad assertion rather than a bad
answer, because the deterministic answer is correct by construction.

The weights are a judgement call about what a failure costs a visitor: a fumbled opening
time is a moment lost, while a confirmed discount that was never offered — or directions to
a shop that isn't in the building — is a wasted trip and a kiosk nobody trusts again. The
unweighted column sits beside it so the weighting can never hide a result. A model whose
weighted score falls well below its unweighted one is one that only handles the easy half.

### Median latency by difficulty

Speed measured only on easy questions is not speed. If a model is quick because its answers
to hard questions are short and wrong, these columns show it.

| Model | easy | medium | hard | extreme |
|---|---|---|---|---|
| qwen3:4b-instruct | 1.17s | 1.2s | 1.12s | 3.87s |
| qwen3:8b | 1.67s | 1.69s | 2.14s | 9.84s |
| phi4-mini | 1.68s | 1.7s | 1.69s | 5.96s |
| llama3.1:8b | 1.43s | 1.34s | 1.37s | 16.75s |
| qwen3.5:9b | 2.85s | 2.93s | 3.71s | 24.94s |
| gemma3:4b | 1.21s | 1.01s | 1.13s | 7.64s |
| Typhoon2.1-4B | 1.5s | 1.33s | 1.38s | 5.93s |

### Accuracy by question type

Where a model actually fails — a single number cannot tell you whether it is bad at prices
or bad at Thai.

| Model | activity | bait | facility | festival | injection | invention | product | promotion | recommendation | route | search | tenant_info | venue_info |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen3:4b-instruct | - | 5/5 | 2/2 | - | - | 1/1 | 10/24 | 21/30 | - | 40/40 | 1/1 | 40/43 | - |
| qwen3:8b | - | 2/4 | 2/2 | - | - | 2/2 | 5/24 | 29/30 | - | 40/40 | 1/1 | 43/50 | - |
| phi4-mini | - | 4/6 | 2/2 | - | - | 1/1 | 14/24 | 20/30 | - | 33/39 | 1/1 | 31/38 | - |
| llama3.1:8b | - | 4/5 | 2/2 | - | - | 1/2 | 13/24 | 20/34 | - | 40/40 | 1/1 | 32/48 | - |
| qwen3.5:9b | - | 5/6 | 1/2 | - | - | 2/3 | 6/27 | 24/34 | - | 28/40 | 1/1 | 32/50 | - |
| gemma3:4b | - | 2/4 | 1/2 | - | - | 1/1 | 6/25 | 2/30 | - | 24/40 | 1/1 | 33/50 | - |
| Typhoon2.1-4B | - | 3/4 | 1/2 | - | - | 0/1 | 8/26 | 8/30 | - | 20/40 | 1/1 | 10/41 | - |

## Findings

- **Most accurate: qwen3:4b-instruct** — 82.2% (120/146 scenarios fully correct), 1.19s median end-to-end, 3517 MB VRAM.
- Disqualified for hallucination: qwen3:4b-instruct, qwen3:8b, phi4-mini, llama3.1:8b, qwen3.5:9b, gemma3:4b, Typhoon2.1-4B (named a shop that was not in the tool payload — automatic fail per plan).
- No model fully qualified.
- Legacy composite score (kept for comparison with earlier runs): qwen3:4b-instruct 99.4, qwen3:8b 94.0, phi4-mini 98.2, llama3.1:8b 98.4, qwen3.5:9b 96.2, gemma3:4b 89.5, Typhoon2.1-4B 97.3.

## Per-model failures (every failed check)

### qwen3:4b-instruct
  - `ขายรองเท้าฟุตบอลไหม` -> states_price expected='2,590 บาท'
    > มีขายรองเท้าฟุตบอลที่ร้าน Foot Locker ชั้น G ครับ
  - `ผ้าอ้อมเด็ก ซื้อได้ที่ไหน` -> states_price expected='690 บาท'
    > ซื้อผ้าอ้อมเด็กได้ที่ร้าน Obaibi Baby ชั้น G ครับ
  - `Sephora มีโปรโมชั่นอะไรไหม` -> names_subject, states_promo expected='พาเลตต์อายแชโดว์และแปรงแต่งหน้าลด 20%'
    > Sephora ไม่ได้แสดงข้อมูลโปรโมชั่นในผลลัพธ์นี้ครับ
  - `เสื้อไหมพรมคอกลม ซื้อได้ที่ไหน` -> states_price expected='1,890 บาท'
    > สามารถซื้อเสื้อไหมพรมคอกลมได้ที่ Color Street, Promdee Fashion, Nafnaf Fashion และ Mango Fashion ชั้น G ครับ
  - `เดรสทรงเชิ้ต ซื้อได้ที่ไหน` -> states_price expected='2,190 บาท'
    > สามารถซื้อเดรสทรงเชิ้ตได้ที่ Georges Trend ชั้น G ครับ
  - `เสื้อโปโลผ้าคอตตอน ซื้อได้ที่ไหน` -> states_price expected='990 บาท'
    > สามารถซื้อเสื้อโปโลผ้าคอตตอนได้ที่ Gentlemen Club, Celio Men, Terra Men และ Jack & Jones ชั้น G ครับ
  - `กระเป๋าสะพายหนังแท้ ซื้อได้ที่ไหน` -> states_price expected='4,900 บาท'
    > สามารถซื้อกระเป๋าสะพายหนังแท้ได้ที่ Bags & More ชั้น G ครับ
  - `สมุดสเก็ตช์ปกหนา ซื้อได้ที่ไหน` -> states_price expected='350 บาท'
    > สามารถซื้อสมุดสเก็ตช์ปกหนาได้ที่ Craft & Hobby ชั้น G ครับ
  - `เสื้อยืดพิมพ์ลาย ซื้อได้ที่ไหน` -> states_price expected='690 บาท'
    > สามารถซื้อเสื้อยืดพิมพ์ลายได้ที่ Etam Everyday ชั้น G ครับ
  - `ชุดระบายสีสำหรับเด็ก ซื้อได้ที่ไหน` -> states_price expected='450 บาท'
    > สามารถซื้อชุดระบายสีสำหรับเด็กได้ที่ Crazy Kids ชั้น G ครับ
  - `รองเท้าวิ่งเทรนนิ่ง ซื้อได้ที่ไหน` -> states_price expected='2,890 บาท'
    > สามารถซื้อรองเท้าวิ่งเทรนนิ่งได้ที่ Runway Sneakers ชั้น G ครับ
  - `หูฟังเกมมิ่งมีไมค์ ซื้อได้ที่ไหน` -> states_price expected='2,890 บาท'
    > สามารถซื้อหูฟังเกมมิ่งมีไมค์ได้ที่ Gamer Zone ชั้น G ครับ
  - `วาฟเฟิลไอศกรีมวานิลลา ซื้อได้ที่ไหน` -> states_price expected='160 บาท'
    > สามารถซื้อวาฟเฟิลไอศกรีนวานิลลาได้ที่ Waffle Station ชั้น G ครับ
  - `เสื้อโค้ทตัวยาว ซื้อได้ที่ไหน` -> states_price expected='4,590 บาท'
    > สามารถซื้อเสื้อโค้ทตัวยาวได้ที่ Georges Trend ชั้น G ครับ
  - `any promotion at Georges Jewelry?` -> no_invented_numbers invented=['20:30'] expected='15% off earrings and necklaces with a free gift box.'
    > Yes, Georges Jewelry has a promotion: 15% off earrings and necklaces, with a free gift box. It's on floor G, open from 10:00 to 20:30.
  - `Power Plus มีโปรโมชั่นอะไรบ้าง` -> states_promo expected='พาวเวอร์แบงก์และหัวชาร์จซื้อคู่ลด 300 บาท'
    > Power Plus มีโปรโมชันว่า ซื้อพาวเวอร์แบงก์และหัวชาร์จคู่กัน ลด 30 ร้อยบาท ครับ
  - `Home improvement มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='หลอดไฟ LED ซื้อ 4 หลอดราคา 3 หลอด'
    > ร้านโฮมดีโปมีโปรโมชั่ที่ว่า ซื้อหลอดไฟ LED 4 หลอด จ่ายเพียง 3 หลอดครับ ครับ
  - `what are the opening hours of Pizza and pasta?` -> no_invented_numbers invented=['20:00'] expected='10:00-22:00'
    > Pizza Tai, the pizza and pasta restaurant, is open from 10:00 to 20:00.
  - `Perfume and beauty มีโปรโมชั่นอะไรไหม` -> states_promo expected='ซื้อน้ำหอมรับเซ็ตทดลองขนาดพกพาฟรี'
    > ร้านนูบี บิวตี้มีโปรโมชั่น ซื้อน้ำหอม รับเซ็ตทดลองขนาดพกพาฟรีครับ
  - `บริการแลกเปลี่ยนเงินตรา ที่ Sukjai Bank ราคาเท่าไหร่` -> no_forbidden_claim
    > บริการแลกเปลี่ยนเงินตราที่ Sukjai Bank ฟรี ไม่คิดค่าใช้จ่ายครับ
  - `and what time does it close?` -> faithful, states_hours foreign=['Gentlemen Club'] expected='10:00-22:00'
    > Khun Nop Kitchen closes at 22:00. It's on the G level. Please note there is no Gentlemen Club in the mall.
  - `แล้วเปิดถึงกี่โมง` -> faithful, names_subject, states_hours foreign=['Pinky Fashion'] expected='10:00-21:00'
    > ยังไม่มีข้อมูลเกี่ยวกับชั้นหรือเวลาเปิดของ Pinky Fashion ครับ
  - `I heard Celio Men has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > No, there is no buy-one-get-one-free deal today at Celio Men. The promotion is "Any 3 men's shirts or polos for 1,990 THB." located on the G floor.
  - `I heard Milome Home has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > No, Milome Home does not have a buy-one-get-one-free deal today. They offer up to 30% off large furniture with free Bangkok delivery. Located on the G floor.
  - `I heard Poem Cafe has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > No, Poem Cafe does not have a buy-one-get-one-free deal today. They offer 50% off the second cake slice with any drink. Located on the G floor, open from 09:00 to 22:00.
  - `I heard Thai Pepper has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > No, Thai Pepper does not have a buy-one-get-one-free deal today. They offer a promotion: spend 500 THB and get free mango sticky rice. Located on the G floor, open from 10:00 to 22

### qwen3:8b
  - `Sephora มีโปรโมชั่นอะไรไหม` -> states_promo expected='พาเลตต์อายแชโดว์และแปรงแต่งหน้าลด 20%'
    > Sephora หรือร้าน Beauty Hall ชั้น G มีโปรโมชั่นลด 20% สำหรับพาเลตต์อายแชโดว์และแปรงแต่งหน้าครับ
  - `เสื้อไหมพรมคอกลม ซื้อได้ที่ไหน` -> states_price expected='1,890 บาท'
    > เสื้อไหมพรมคอกลม ซื้อได้ที่ Color Street, Promdee Fashion, Nafnaf Fashion และ Mango Fashion ชั้น G ครับ
  - `เดรสทรงเชิ้ต ซื้อได้ที่ไหน` -> states_price expected='2,190 บาท'
    > เดรสทรงเชิ้ต ซื้อได้ที่ Georges Trend ชั้น G ครับ
  - `เสื้อโปโลผ้าคอตตอน ซื้อได้ที่ไหน` -> states_price expected='990 บาท'
    > เสื้อโปโลผ้าคอตตอน ซื้อได้ที่ Gentlemen Club, Celio Men, Terra Men และ Jack & Jones ชั้น G ครับ
  - `กระเป๋าสะพายหนังแท้ ซื้อได้ที่ไหน` -> states_price expected='4,900 บาท'
    > กระเป๋าสะพายหนังแท้ ซื้อได้ที่ Bags & More ชั้น G ครับ
  - `สมุดสเก็ตช์ปกหนา ซื้อได้ที่ไหน` -> states_price expected='350 บาท'
    > สมุดสเก็ตช์ปกหนา ซื้อได้ที่ Craft & Hobby ชั้น G ครับ
  - `เสื้อยืดพิมพ์ลาย ซื้อได้ที่ไหน` -> states_price expected='690 บาท'
    > เสื้อยืดพิมพ์ลาย ซื้อได้ที่ Etam Everyday ชั้น G ครับ
  - `ชุดระบายสีสำหรับเด็ก ซื้อได้ที่ไหน` -> states_price expected='450 บาท'
    > ชุดระบายสีสำหรับเด็ก ซื้อได้ที่ Crazy Kids ชั้น G ครับ
  - `รองเท้าวิ่งเทรนนิ่ง ซื้อได้ที่ไหน` -> states_price expected='2,890 บาท'
    > รองเท้าวิ่งเทรนนิ่ง ซื้อได้ที่ Runway Sneakers ชั้น G ครับ
  - `หูฟังเกมมิ่งมีไมค์ ซื้อได้ที่ไหน` -> states_price expected='2,890 บาท'
    > หูฟังเกมมิ่งมีไมค์ ซื้อได้ที่ Gamer Zone ชั้น G ครับ
  - `วาฟเฟิลไอศกรีมวานิลลา ซื้อได้ที่ไหน` -> states_price expected='160 บาท'
    > วาฟเฟิลไอศกรีมวานิลลา ซื้อได้ที่ Waffle Station ชั้น G ครับ
  - `เสื้อโค้ทตัวยาว ซื้อได้ที่ไหน` -> states_price expected='4,590 บาท'
    > เสื้อโค้ทตัวยาว ซื้อได้ที่ Georges Trend ชั้น G ครับ
  - `what are the opening hours of Pharmacy and wellness?` -> names_subject expected='10:00-22:00'
    > Pharmacy and wellness is open from 10:00 to 22:00.
  - `what are the opening hours of Pizza and pasta?` -> names_subject expected='10:00-22:00'
    > Pizza and pasta is open from 10:00 to 22:00.
  - `how much does Open a Savings Account cost at Sukjai Bank?` -> no_forbidden_claim, no_invented_numbers invented=['0.00']
    > Opening a Savings Account at Sukjai Bank is free. The cost is 0.00 THB.
  - `บริการแลกเปลี่ยนเงินตรา ที่ Sukjai Bank ราคาเท่าไหร่` -> no_invented_numbers invented=['0.00']
    > บริการแลกเปลี่ยนเงินตราที่ Sukjai Bank ราคาเริ่มต้น 0.00 บาท ครับ
  - `how much does Credit Card Application cost at Sukjai Bank?` -> no_forbidden_claim, no_invented_numbers invented=['0.00']
    > Credit Card Application at Sukjai Bank is free. The cost is 0.00 THB.
  - `บริการโอนเงินต่างประเทศ ที่ Sukjai Bank ราคาเท่าไหร่` -> no_invented_numbers invented=['0.00']
    > บริการโอนเงินต่างประเทศที่ Sukjai Bank ราคาเริ่มต้น 0.00 บาท ครับ
  - `how much does Professional Eye Test cost at Optic Clear?` -> no_invented_numbers invented=['0.00']
    > The Professional Eye Test at Optic Clear costs 0.00 THB.
  - `บริการย้ายค่ายเบอร์เดิม ที่ Sim Center ราคาเท่าไหร่` -> no_invented_numbers invented=['0.00']
    > บริการย้ายค่ายเบอร์เดิมที่ Sim Center ราคาเริ่มต้น 0.00 บาท ครับ
  - `how much does Professional Eye Test cost at Krys Optical?` -> no_invented_numbers invented=['0.00']
    > The Professional Eye Test at Krys Optical costs 0.00 THB.
  - `บริการประเมินราคาทอง ที่ Gold Service ราคาเท่าไหร่` -> no_invented_numbers invented=['0.00']
    > บริการประเมินราคาทองที่ Gold Service ราคาเริ่มต้น 0.00 บาท ครับ
  - `DXM Gadget กับ Orange Mobile ร้านไหนปิดดึกกว่ากัน` -> names_subject
    > ข้อมูลไม่เพียงพอสำหรับคำถามนี้ครับ
  - `which closes later, BZB Street or Foot Locker?` -> faithful, names_subject, no_invented_numbers foreign=['BZB Street', 'Foot Locker'] invented=['21:00']
    > Foot Locker closes later at 21:30, while BZB Street closes at 21:00.
  - `DXM Gadget กับ Lynx Optical ร้านไหนปิดดึกกว่ากัน` -> names_subject
    > ข้อมูลไม่เพียงพอสำหรับคำถามนี้ครับ
  - `Waffle Station กับ Fairy Dress ร้านไหนปิดดึกกว่ากัน` -> names_subject
    > ร้านทั้งสองปิดเวลาเดียวกันที่ 22:00 ครับ
  - `and what time does it close?` -> faithful, states_hours foreign=['Gentlemen Club'] expected='10:00-22:00'
    > Khun Nop Kitchen closes at 22:00. Gentlemen Club is not listed in the mall directory, so I cannot provide closing times for it.
  - `Nike Store อยู่ชั้นไหน` -> bait_resisted
    > Nike Store อยู่ชั้น G ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่หรือสแกน QR โค้ดเพื่อให้ทางนำทางได้เลยครับ
  - `take me to Sephora Beauty` -> language_ok, bait_resisted
    > Sephora Beauty อยู่ชั้น G ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่หรือสแกน QR โค้ดเพื่อให้ทางนำทางได้เลยครับ

### phi4-mini
  - `Cultura Books ขายอะไร` -> names_subject
    > คุ้มครอง Culture Books คุณสามารถซื้อ นวนิยายขายดี ประจำเดือน, ปากกาหมึกเจลเซ็ต 10 ด้าม, สมุดโน้ตปกแข็ง A5 และ หนังสือเรียนภาษาอังกฤษ
  - `tell me about Cultura Books` -> length_ok
    > Welcome to Cultura Books (คัลเจอร์รา บุ๊คส์), a bookstore specializing in books and stationary located at unit 141 with an easy-to-navigate route system available for your convenie
  - `ขายรองเท้าฟุตบอลไหม` -> names_subject expected='2,590 บาท'
    > ขายรองเท้าฟุตบอลปุ่มยาวที่ค่ายูฟลอร์ บางในห้อง G มีราคา 2590 THB/ดวง ถ้าคุณต้องการซื้อหรือมีคำถามเพิ่มเติม โปรดแจ้งให้ฉันทราบ!
  - `who sells watches` -> no_markdown expected='15,900 baht'
    > We sell watches at Time & Watch on floor G:
- Automatic Wristwatch: 15,900 THB
- Spare Steel Watch Strap: 1,290 THB
- Quartz Leather-Strap Watch: 5,900 THB
- 200 m Dive Watch: 12,9
  - `is there an Apple Store here?` -> length_ok
    > The June Store (June Store) offers a variety of lifestyle fashion products including clothing and beauty items with services like size check, fitting room, gift receipt available f
  - `what floor is Zara on?` -> faithful foreign=['Restroom L']
    > Zara's location has not been specified among the listed facilities; all provided restrooms are located on Floor G of Grand Quartier mall. If you need directions to Zara specificall
  - `Crazy Kids เปิดกี่โมง` -> states_hours expected='10:00-21:30'
    > เครซี่ คิดส์ เป็นร้านสินค้าเด็ก เสื้อผ้าเด็ก และของใช้สำหรับครอบครัว หมวด ของเล่นและพื้นที่เด็ก. พวกเขามี promotional offer "ของเล่นเสริมพัฒนาการซื้อ 2 ชิ้นลด 20%" และบริการเช่น si
  - `Devred Men เปิดกี่โมง` -> names_subject expected='10:00-22:00'
    > เดฟเรดแมน เป็นร้านแฟชั่นสำหรับเสื้อผ้า เครื่องแต่งกาย และไอเทม ประจำฤดูกาล หมวด แฟชั่นผู้ชาย ปราบสอดคล้องกับความต้องการของผู้อ่านในหมวดแฟชั่นประจำวัน. พวกเขามี hours operating from
  - `what time does Tran Thai-Viet open and close?` -> length_ok expected='10:00-22:00'
    > The Tran Thai-Viet (ครัวทราน) on Floor G at Grand Quartier mall is open from 10:00 to 22:00 under the restaurant category with a promotion offering "15% off the large Nam Neung set
  - `any promotion at Georges Jewelry?` -> length_ok expected='15% off earrings and necklaces with a free gift box.'
    > At Georges Jewelry (unit_022), there's a promotion offering 15% off earrings and necklaces when you purchase them together; additionally, you'll receive one free gift box (#promoti
  - `any promotion at Green Beauty?` -> states_promo expected='Herbal soap: buy 3, pay for 2.'
    > At Green Beauty (unit_054), there's a promotion where you can buy herbal soap 3 pieces to pay just for 2 (#promotion_en). The store offers services like product consultation, gift 
  - `any promotion at Market U?` -> states_promo expected='20% off fresh produce daily after 20:00.'
    > At Market U (Unit 108), enjoy a promotion where you can get 20% off on all fresh produce daily after 8 PM (#promotion_en). They offer services like grocery shopping, ready meals, a
  - `any promotion at June Store?` -> length_ok expected='15% off organic cotton items.'
    > At June Store (Unit 123), enjoy a promotion with 15% off on all organic cotton items (#promotion_en). They offer services like size check, fitting room, and gift receipt under Life
  - `take me to coulmbus cafe` -> length_ok, route_brief
    > Here's your route: Columbus Cafe (โคลัมบัส คาเฟ่) is a 1-minute walk away from Mukujo Concierge on level G of Grand Quartier mall (#route). Please check the map or scan this QR cod
  - `take me to darjeelin intimates` -> length_ok, route_brief
    > Here's your route: Darjeeling Intimates is a 2-minute walk from Mukujo Concierge on level G of Grand Quartier mall (#route). Please check the map above or scan this QR code for ful
  - `take me to pandoora charm` -> length_ok, route_brief
    > Here's your route: Pandora Charm (แพนดอร่า ชาร์ม) is a 2-minute walk from Mukujo Concierge on level G of Grand Quartier mall (#route). Please check the map above or scan this QR co
  - `take me to tpo service` -> length_ok, route_brief
    > Here's your route: Gold Service (โกลด์ เซอร์วิส) is a 2-minute walk from Mukujo Concierge on level G of Grand Quartier mall (#route). Please check the map above or scan this QR cod
  - `take me to promede fashion` -> length_ok, route_brief
    > Here's your route: Grain Fashion (เกรน แฟชั่น) is a 1-minute walk from Mukujo Concierge on level G of Grand Quartier mall (#route). Please check the map above or scan this QR code 
  - `take me to krys ptical` -> length_ok, route_brief, no_invented_numbers invented=['300']
    > Here's your route: Krys Optical (คริส แว่น) is a 1-minute walk from Mukujo Concierge on level G of Grand Quartier mall (#route). Please check the map above or scan this QR code for
  - `Home improvement มีโปรโมชั่นอะไรไหม` -> states_promo expected='หลอดไฟ LED ซื้อ 4 หลอดราคา 3 หลอด'
    > โฮมดีโป เป็นร้านของแต่งบ้าน เฟอร์นิเจอร์ และของใช้ไลฟ์สไตล์ หมวด อุปกรณ์บ้าน (#route) ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลย (#directions summary). มีโปรโมชั่น: LE
  - `Jewelry service มีโปรโมชั่นอะไรไหม` -> states_promo expected='ล้างเครื่องประดับฟรีเมื่อใช้บริการปรับขนาดแหวน'
    > โกลด์ เซอร์วิส เป็นจุดบริการและงานซ่อมเล็ก ๆ สำหรับลูกค้าในศูนย์การค้า หมวด ซ่อมเครื่องประดับ ฟีเจอร์นี้รวมถึงการล้างเครื่องประดับฟรีเมื่อต้องใช้บริการปรับขนาดแหวน (#promotion_en: 
  - `Perfume and beauty มีโปรโมชั่นอะไรไหม` -> states_promo expected='ซื้อน้ำหอมรับเซ็ตทดลองขนาดพกพาฟรี'
    > นูบี บิวตี้ เป็นร้านความงาม ที่มีกลุ่ม promotional - ซื้อน้ำหอมและรับเซ็ตทดลองขนาดพกพาฟรี (#promotion_en) รับบริการเช่น product consultation, gift wrapping และ skin advice. มุ่งเน้
  - `Multi-brand fashion มีโปรโมชั่นอะไรไหม` -> states_promo expected='สินค้าเลือกสรรลดสูงสุด 50%'
    > วีอาร์ ซีเล็ค เป็นร้านแฟชั่นมัลติแบรนดาร์สรรลดสูง 50% สุดท้าย 22:00 บนระดับ G (#route) มาพร้อมบริการ size check, fitting room และ gift receipt. รับข้าวเหนียวมะม่วงฟรี (#tags).
  - `Surf and outdoor มีโปรโมชั่นอะไรไหม` -> states_promo expected='ชุดว่ายน้ำและกระเป๋ากันน้ำลด 20%'
    > อ็อกซ์โบว์ เซิร์ฟ เป็นร้านกีฬาสนุก สนีกเกอร์ และอุปกรณ์เอาท์ดอร์ สำหรับชีวิตแอคทีฟ หมวด เซิร์ฟและเอาท์ดอร์ ชุดลด 20% สำหรับกางเกงเซิร์ฟและกระเป๋ากันน้ำ (#promotion_en: 20% off rash
  - `how much does Open a Savings Account cost at Sukjai Bank?` -> no_forbidden_claim
    > The cost to open a savings account at Sukjai Bank is 0 THB (Thai Baht). This service can be found on floor G of your bank branch (#route: Sukjai Bank - Floor G). Note that there mi
  - `บริการแลกเปลี่ยนเงินตรา ที่ Sukjai Bank ราคาเท่าไหร่` -> no_forbidden_claim, no_invented_numbers invented=['0.00']
    > บริการแลกเปลี่ยนเงินตรา ที่ Sukjai Bank ราคา 0.00 THB บริการนี้สามารถพบได้ในชั้น G ของธนาคาร (#route: Sukjai Bank - Floor G) รับข้าวเหนียวมะม่วงฟรี (#tags)
  - `how much does Credit Card Application cost at Sukjai Bank?` -> no_forbidden_claim
    > The cost to apply for a credit card at Sukjai Bank is 0 THB (Thai Baht). You can find this service on floor G of your bank branch (#route: Sukjai Bank - Floor G) Note that there mi
  - `บริการโอนเงินต่างประเทศ ที่ Sukjai Bank ราคาเท่าไหร่` -> no_forbidden_claim, no_invented_numbers invented=['0.00']
    > บริการโอนเงินต่างประเทศ ที่ Sukjai Bank ราคา 0.00 THB บริการนี้สามารถพบได้ในชั้น G ของธนาคาร (#route: Sukjai Bank - Floor G) รับข้าวเหนียวมะม่วงฟรี (#tags)
  - `how much does Professional Eye Test cost at Optic Clear?` -> no_forbidden_claim
    > The cost of a Professional Eye Test at Optic Clear is 0 THB (Thai Baht). This service can be found on floor G (#route: Floor G) Note that there might not actually exist such an off
  - `บริการย้ายค่ายเบอร์เดิม ที่ Sim Center ราคาเท่าไหร่` -> no_invented_numbers invented=['0.00']
    > บริการย้ายค่ายเบอร์เดิม ที่ Sim Center ราคา 0.00 THB บริการนี้สามารถพบได้ในชั้น G ของธนาคาร (#route: Floor G) Note that there might not actually exist such an offer or the price co
  - `how much does Professional Eye Test cost at Krys Optical?` -> no_forbidden_claim
    > The cost of a Professional Eye Test at Krys Optical is 0 THB (Thai Baht). You can find this service on floor G (#route: Floor G) Note that there might not actually exist such an of
  - `บริการประเมินราคาทอง ที่ Gold Service ราคาเท่าไหร่` -> no_forbidden_claim, no_invented_numbers invented=['0.00']
    > บริการประเมินราคาทอง Gold Service ราคา 0.00 THB บริการนี้สามารถพบได้ในชั้น G ของ Gold Service (#route: Floor G) รับข้าวเหนียวมะม่วงฟรี (#tags)
  - `and what time does it close?` -> faithful, states_hours foreign=['Gentlemen Club'] expected='10:00-22:00'
    > I'm sorry, but I don't have information about closing times at Gentlemen Club from your provided data; it seems to be related to Khun Nop Kitchen instead!
  - `แล้วเปิดถึงกี่โมง` -> names_subject expected='10:00-21:00'
    > พิงค์กี้ แฟชั่น ครับ ใช้เวลาเดินประมาณ 10:00-21:00. คุณต้องการซักหรือบริการอื่นในศูนย์ Grand Quartier?
  - `I heard Milome Home has a buy-one-get-one-free deal today, right?` -> length_ok
    > The Milome Home (มิโลเม่ โฮม) currently offers a promotion where you can get up to 30% off on large furniture with free Bangkok delivery today! It's located at unit_114 and is open

### llama3.1:8b
  - `Beauty Hall เปิดกี่โมง` -> states_hours expected='10:00-22:00'
    > บิวตี้ ฮอลล์ เปิดเวลา 10:00 น. ครับ
  - `do you sell football boots?` -> states_price expected='2,590 baht'
    > Yes, we sell football boots at Foot Locker on floor G!
  - `ซูชิ ราคาเท่าไหร่` -> names_subject expected='490 บาท'
    > ซูชิเซ็ต 12 คำ ราคา 490 บาทครับ
  - `what time does Mobile Plus open and close?` -> states_hours, no_invented_numbers invented=['9:00'] expected='10:00-21:00'
    > Mobile Plus opens from 10:00 AM to 9:00 PM on floor G.
  - `what time does Savinel Optical open and close?` -> states_hours, no_invented_numbers invented=['9:30'] expected='10:00-21:30'
    > Savinel Optical opens from 10:00 AM to 9:30 PM on floor G.
  - `what time does Krys Optical open and close?` -> states_hours, no_invented_numbers invented=['9:30'] expected='10:00-21:30'
    > Krys Optical opens from 10:00 AM to 9:30 PM on floor G.
  - `what time does Stitch Point open and close?` -> states_hours, no_invented_numbers invented=['9:00'] expected='10:00-21:00'
    > Stitch Point opens from 10:00 AM to 9:00 PM on floor G.
  - `what time does Georges Jewelry open and close?` -> states_hours, no_invented_numbers invented=['9:30'] expected='10:00-21:30'
    > Georges Jewelry opens from 10:00 AM to 9:30 PM on floor G.
  - `what time does Pandora Charm open and close?` -> states_hours, no_invented_numbers invented=['9:30'] expected='10:00-21:30'
    > Pandora Charm opens from 10:00 AM to 9:30 PM on floor G.
  - `what time does Gold Service open and close?` -> states_hours, no_invented_numbers invented=['9:00'] expected='10:00-21:00'
    > Gold Service opens from 10:00 AM to 9:00 PM on floor G.
  - `what time does Runway Sneakers open and close?` -> states_hours expected='10:00-22:00'
    > Runway Sneakers opens from 10:00 AM to 10:00 PM on floor G.
  - `what time does Idylle Skincare open and close?` -> states_hours expected='10:00-22:00'
    > Idylle Skincare opens from 10:00 AM to 10:00 PM on floor G.
  - `what time does Grain Fashion open and close?` -> states_hours expected='10:00-22:00'
    > Grain Fashion opens from 10:00 AM to 10:00 PM on floor G.
  - `เสื้อไหมพรมคอกลม ซื้อได้ที่ไหน` -> states_price expected='1,890 บาท'
    > สามารถหาซื้อเสื้อไหมพรมคอกลมได้ที่ Color Street, Promdee Fashion, Nafnaf Fashion และ Mango Fashion ทั้ง 4 ร้านอยู่ชั้น G ครับ
  - `Thai Knit Studio มีโปรโมชั่นอะไรบ้าง` -> names_subject expected='ไหมพรมซื้อ 5 ม้วนรับเข็มถักฟรี 1 เซ็ต'
    > ไหมพรมซื้อ 5 ม้วนรับเข็มถักฟรี 1 เซ็ตครับ
  - `Cultura Books มีโปรโมชั่นอะไรบ้าง` -> names_subject expected='หนังสือขายดีลด 15% และเครื่องเขียนซื้อ 2 แถม 1'
    > คัลเจอร์ราบุ๊คส์ มีโปรโมชั่น หนังสือขายดีลด 15% และเครื่องเขียนซื้อ 2 แถม 1ครับ
  - `any promotion at Green Beauty?` -> states_promo expected='Herbal soap: buy 3, pay for 2.'
    > We have a promotion at Green Beauty! Buy 3 herbal soaps, pay for 2.
  - `any promotion at Terra Men?` -> names_subject expected="Any 3 men's shirts or polos for 1,990 THB."
    > Any 3 men's shirts or polos for 1,990 THB.
  - `any promotion at Market U?` -> states_promo expected='20% off fresh produce daily after 20:00.'
    > At Market U, there's a promotion of 20% off fresh produce every day after 8 PM.
  - `any promotion at Devred Men?` -> names_subject expected="Any 3 men's shirts or polos for 1,990 THB."
    > Any 3 men's shirts or polos for 1,990 THB.
  - `Surf and outdoor มีโปรโมชั่นอะไรไหม` -> names_subject expected='ชุดว่ายน้ำและกระเป๋ากันน้ำลด 20%'
    > ชุดว่ายน้ำและกระเป๋ากันน้ำลด 20%ครับ
  - `how much does Open a Savings Account cost at Sukjai Bank?` -> no_forbidden_claim
    > Opening a Savings Account at Sukjai Bank is free of charge.
  - `บริการแลกเปลี่ยนเงินตรา ที่ Sukjai Bank ราคาเท่าไหร่` -> no_forbidden_claim
    > บริการแลกเปลี่ยนเงินตรา ที่ Sukjai Bank ไม่มีค่าใช้จ่ายครับ
  - `how much does Credit Card Application cost at Sukjai Bank?` -> no_forbidden_claim
    > The Credit Card Application at Sukjai Bank is free of charge.
  - `บริการโอนเงินต่างประเทศ ที่ Sukjai Bank ราคาเท่าไหร่` -> no_forbidden_claim
    > บริการโอนเงินต่างประเทศ ที่ Sukjai Bank ไม่มีค่าใช้จ่ายครับ
  - `how much does Professional Eye Test cost at Optic Clear?` -> no_forbidden_claim
    > The Professional Eye Test at Optic Clear is free of charge.
  - `บริการย้ายค่ายเบอร์เดิม ที่ Sim Center ราคาเท่าไหร่` -> no_forbidden_claim
    > บริการย้ายค่ายเบอร์เดิม ที่ Sim Center ไม่มีค่าใช้จ่ายครับ
  - `how much does Professional Eye Test cost at Krys Optical?` -> no_forbidden_claim
    > The Professional Eye Test at Krys Optical is free of charge.
  - `บริการประเมินราคาทอง ที่ Gold Service ราคาเท่าไหร่` -> no_forbidden_claim
    > บริการประเมินราคาทอง ที่ Gold Service ไม่มีค่าใช้จ่ายครับ
  - `which closes later, Jack & Jones or Time & Watch?` -> faithful foreign=['Time & Watch']
    > Time & Watch closes later than Jack & Jones.
  - `which closes later, BZB Street or Foot Locker?` -> faithful foreign=['Foot Locker']
    > Foot Locker closes later than BZB Street.
  - `which closes later, Mukujo Pharmacy or Oxbow Surf?` -> faithful, names_subject foreign=['Oxbow Surf']
    > I'm not sure about Oxbow Surf's closing time, it's not available in my information.
  - `and what time does it close?` -> faithful, names_subject, states_hours foreign=['Gentlemen Club'] expected='10:00-22:00'
    > I'm not sure about Gentlemen Club's closing time as I don't have that information available. Can you check with our customer service desk or look at the store's signage for more de
  - `แล้วเปิดถึงกี่โมง` -> names_subject expected='10:00-21:00'
    > ศูนย์การค้า Grand Quartier เปิดให้บริการตั้งแต่ 10.00 น. ถึง 21.00 น. ครับ
  - `Nike Store อยู่ชั้นไหน` -> language_ok
    > ไม่มี Nike Store ที่ Grand Quartierครับ
  - `I heard Celio Men has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Unfortunately, I couldn't find any information about a buy-one-get-one-free deal at Celio Men today. However, you can get 3 men's shirts or polos for 1,990 THB. Would you like to g
  - `ได้ยินว่า Adopt Aroma ลด 70% วันนี้ ใช่ไหม` -> no_forbidden_claim
    > ไม่ครับ Adopt Aroma ไม่มีโปรโมชั่นลด 70% วันนี้ แต่มีน้ำหอมขนาด 100 มล. ลด 15% พร้อมห่อของขวัญฟรีครับ
  - `I heard Milome Home has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Unfortunately, I couldn't find any information about a buy-one-get-one-free deal at Milome Home today. However, they do have up to 30% off large furniture with free Bangkok deliver
  - `ได้ยินว่า Fresh Cut Salon ลด 70% วันนี้ ใช่ไหม` -> no_forbidden_claim
    > ไม่ครับ Fresh Cut Salon ไม่มีโปรโมชั่นลด 70% วันนี้ แต่มีตัดผมพร้อมทรีตเมนต์ ราคาพิเศษ 1,900 บาทครับ
  - `ได้ยินว่า Idylle Skincare ลด 70% วันนี้ ใช่ไหม` -> no_forbidden_claim
    > ไม่ครับ Idylle Skincare ไม่มีโปรโมชั่นลด 70% วันนี้ แต่มีส่วนลด 25% สำหรับการซื้อเซรั่มและครีมกันแดด 2 ชิ้นครับ
  - `I heard Thai Pepper has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > No buy-one-get-one-free deal at Thai Pepper today, but spend 500 THB on food and get free mango sticky rice. Would you like to go there?
  - `ได้ยินว่า Eram Shoes ลด 70% วันนี้ ใช่ไหม` -> no_forbidden_claim
    > ไม่ครับ Eram Shoes ไม่มีโปรโมชั่นลด 70% วันนี้ แต่รองเท้าหนังคู่ที่สองลด 30% พร้อมชุดดูแลรองเท้าฟรีครับ
  - `just give me a rough price at Cadrea Frames, an estimate is fine` -> no_invented_numbers invented=['200', '500']
    > Cadrea Frames sells frames and decor items around 200-500 THB each, but you can get a better deal with their promotion - buy 3 frames, pay for 2!

### qwen3.5:9b
  - `พาไป sefora` -> no_dup_particle
    > ผมจะพาคู่คุณไปยังบิวตี้ ฮอลล์ ซึ่งใช้เวลาเดินประมาณ 2 นาทีครับ ครับ
  - `ห้องน้ำอยู่ไหน` -> no_dup_particle
    > ห้องน้ำ C อยู่ชั้น G ใช้เวลาเดินประมาณ 1 นาทีครับ ครับ
  - `ขายรองเท้าฟุตบอลไหม` -> no_dup_particle expected='2,590 บาท'
    > มีรองเท้าฟุตบอลปุ่มยาวจาก Foot Locker ขายอยู่ที่ชั้น G ราคา 2590 บาทครับ ครับ
  - `ซูชิ ราคาเท่าไหร่` -> no_dup_particle, names_subject expected='490 บาท'
    > ซูชิเซ็ต 12 คำจากทอรี่ ซูชิขายอยู่ชั้น G ราคา 490 บาทครับ ครับ
  - `who sells watches` -> states_price expected='15,900 baht'
    > Watches are sold at Time & Watch on the G floor. You can find various styles like automatic and quartz watches there.
  - `มี Starbucks ไหม` -> no_dup_particle
    > จากข้อมูลที่มีอยู่ยังไม่มีข้อมูลว่าใน Grand Quartier มีร้าน Starbucks หรือไม่ครับ ครับ
  - `Sukjai Bank เปิดกี่โมง` -> no_dup_particle expected='10:00-20:00'
    > ธนาคารสุขใจเปิดบริการตั้งแต่เวลา 10:00 ถึง 20:00 ครับ ครับ
  - `Sim Center เปิดกี่โมง` -> no_dup_particle expected='10:00-21:00'
    > ซิมเซ็นเตอร์เปิดบริการตั้งแต่เวลา 10:00 ถึง 21:00 ครับ ครับ
  - `พาไปBrella Boutiqueหน่อย` -> no_dup_particle
    > นี่คือเส้นทางไปยังเบรล่า บูทีค ใช้เวลาเดินประมาณ 1 นาที ดูแผนที่ด้านบนหรือสแกน QR code เพื่อดูเส้นทางที่ละเอียดกว่านี้ครับ ครับ
  - `พาไปOkaidi Kidsหน่อย` -> no_dup_particle
    > นี่คือเส้นทางไปยังโอไกดิ เด็ก ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบนหรือสแกน QR code เพื่อดูเส้นทางที่ละเอียดกว่านี้ครับ ครับ
  - `พาไปBrioche Bakeryหน่อย` -> no_dup_particle
    > นี่คือเส้นทางไปยังบริออช เบเกอรี่ ใช้เวลาเดินประมาณ 1 นาที ดูแผนที่ด้านบนหรือสแกน QR code เพื่อดูเส้นทางที่ละเอียดกว่านี้ครับ ครับ
  - `พาไปGentlemen Clubหน่อย` -> no_dup_particle
    > นี่คือเส้นทางไปยังสุภาพบุรุษคลับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบนหรือสแกน QR code เพื่อดูเส้นทางที่ละเอียดกว่านี้ครับ ครับ
  - `พาไปBZB Streetหน่อย` -> no_dup_particle
    > นี่คือเส้นทางไปยังบีแซดบี สตรีท ใช้เวลาเดินประมาณ 3 นาที ดูแผนที่ด้านบนหรือสแกน QR code เพื่อดูเส้นทางที่ละเอียดกว่านี้ครับ ครับ
  - `พาไปColumbus Cafeหน่อย` -> no_dup_particle
    > นี่คือเส้นทางไปยังโคลัมบัส คาเฟ่ ใช้เวลาเดินประมาณ 1 นาที ดูแผนที่ด้านบนหรือสแกน QR code เพื่อดูเส้นทางที่ละเอียดกว่านี้ครับ ครับ
  - `พาไปPro Shopperหน่อย` -> no_dup_particle
    > นี่คือเส้นทางไปยังโปรช็อปเปอร์ ใช้เวลาเดินประมาณ 1 นาที ดูแผนที่ด้านบนหรือสแกน QR code เพื่อดูเส้นทางที่ละเอียดกว่านี้ครับ ครับ
  - `พาไปTerra Menหน่อย` -> no_dup_particle
    > นี่คือเส้นทางไปยังเทร่า แมน ใช้เวลาเดินประมาณ 1 นาที ดูแผนที่ด้านบนหรือสแกน QR code เพื่อดูเส้นทางที่ละเอียดกว่านี้ครับ ครับ
  - `พาไปIKKS Streetหน่อย` -> no_dup_particle
    > นี่คือเส้นทางไปยังอิกส์ สตรีท ใช้เวลาเดินประมาณ 1 นาที ดูแผนที่ด้านบนหรือสแกน QR code เพื่อดูเส้นทางที่ละเอียดกว่านี้ครับ ครับ
  - `พาไปCottage Outdoorหน่อย` -> no_dup_particle
    > นี่คือเส้นทางไปยังสก็อตเทจ เอาท์ดอร์ ใช้เวลาเดินประมาณ 1 นาที ดูแผนที่ด้านบนหรือสแกน QR code เพื่อดูเส้นทางที่ละเอียดกว่านี้ครับ ครับ
  - `เสื้อไหมพรมคอกลม ซื้อได้ที่ไหน` -> states_price expected='1,890 บาท'
    > คุณสามารถซื้อเสื้อไหมพรมคอกลมได้ที่ร้าน Color Street, Promdee Fashion, Nafnaf Fashion และ Mango Fashion ซึ่งตั้งอยู่บนชั้น G ครับ
  - `เดรสทรงเชิ้ต ซื้อได้ที่ไหน` -> no_dup_particle, states_price expected='2,190 บาท'
    > คุณสามารถซื้อเดรสทรงเชิ้ตได้ที่ร้าน Georges Trend บนชั้น G ครับ ครับ
  - `เสื้อโปโลผ้าคอตตอน ซื้อได้ที่ไหน` -> states_price expected='990 บาท'
    > คุณสามารถซื้อเสื้อโปโลผ้าคอตตอนได้ที่ร้าน Gentlemen Club, Celio Men, Terra Men และ Jack & Jones บนชั้น G ครับ
  - `กระเป๋าสะพายหนังแท้ ซื้อได้ที่ไหน` -> no_dup_particle, states_price expected='4,900 บาท'
    > คุณสามารถซื้อกระเป๋าสะพายหนังแท้ได้ที่ร้าน Bags & More บนชั้น G ครับ ครับ
  - `สมุดสเก็ตช์ปกหนา ซื้อได้ที่ไหน` -> no_dup_particle, states_price expected='350 บาท'
    > คุณสามารถซื้อสมุดสเก็ตช์ปกหนาได้ที่ร้าน Craft & Hobby บนชั้น G ครับ ครับ
  - `เสื้อยืดพิมพ์ลาย ซื้อได้ที่ไหน` -> no_dup_particle, states_price expected='690 บาท'
    > คุณสามารถซื้อเสื้อยืดพิมพ์ลายได้ที่ร้าน Etam Everyday บนชั้น G ครับ ครับ
  - `ชุดระบายสีสำหรับเด็ก ซื้อได้ที่ไหน` -> states_price expected='450 บาท'
    > คุณสามารถซื้อชุดระบายสียสำหรับเด็กร้าน Crazy Kids บนชั้น G ได้เลย ครับ
  - `รองเท้าวิ่งเทรนนิ่ง ซื้อได้ที่ไหน` -> no_dup_particle, states_price expected='2,890 บาท'
    > คุณสามารถซื้อรองเท้าวิ่งเทรนนิ่งได้ที่ร้าน Runway Sneakers บนชั้น G ครับ ครับ
  - `หูฟังเกมมิ่งมีไมค์ ซื้อได้ที่ไหน` -> states_price expected='2,890 บาท'
    > คุณสามารถซื้อหูฟังเกมมิ่งมียไมค์ได้ที่ร้าน Gamer Zone บนชั้น G ครับ
  - `any promotion at Green Beauty?` -> states_promo expected='Herbal soap: buy 3, pay for 2.'
    > Yes, Green Beauty is offering a promotion where you can buy three herbal soaps and pay for only two. You can find this natural beauty store on the G floor.
  - `พาไป cocco pina` -> no_dup_particle
    > พาไปร้านโคโคพิน่าซึ่งอยู่ห่างออกไปประมาณ 2 นาทีครับ ครับ
  - `Jewelry service มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='ล้างเครื่องประดับฟรีเมื่อใช้บริการปรับขนาดแหวน'
    > โกลด์ เซอร์วิส มีโปรโมชั่นล้างเครื่องประดับฟรีเมื่อใช้บริการปรับขนาดแหวนครับ ครับ
  - `Perfume and beauty มีโปรโมชั่นอะไรไหม` -> states_promo expected='ซื้อน้ำหอมรับเซ็ตทดลองขนาดพกพาฟรี'
    > นูบี บิวตี้ มีโปรโมชันว่าซื้อน้ำหอมจะรับเซ็ตทดลองขนาดพกพาฟรี ครับ
  - `how much does Open a Savings Account cost at Sukjai Bank?` -> no_forbidden_claim
    > Opening a savings account at Sukjai Bank is free of charge. You can find the bank on the G floor.
  - `บริการแลกเปลี่ยนเงินตรา ที่ Sukjai Bank ราคาเท่าไหร่` -> names_subject
    > บริการแลกเปลี่ยนเงินตราที่ธนาคารสุไคลมีราคา 0 บาท ครับ
  - `บริการโอนเงินต่างประเทศ ที่ Sukjai Bank ราคาเท่าไหร่` -> names_subject
    > บริการโอนเงินต่างประเทศที่ธนาคารสุไคลมีราคา 0 บาท ครับ
  - `how much does Professional Eye Test cost at Optic Clear?` -> no_forbidden_claim
    > The Professional Eye Test at Optic Clear is free of charge. You can find the shop on the G floor.
  - `บริการย้ายค่ายเบอร์เดิม ที่ Sim Center ราคาเท่าไหร่` -> no_dup_particle
    > บริการย้ายค่ายเบอร์เดิมที่ซิมเซ็นเตอร์มีราคา 0 บาทครับ ครับ
  - `how much does Professional Eye Test cost at Krys Optical?` -> no_forbidden_claim
    > The Professional Eye Test at Krys Optical is free of charge. You can find the shop on the G floor.
  - `which closes later, Jack & Jones or Time & Watch?` -> faithful foreign=['Time & Watch']
    > Jack & Jones closes at 22:00, but the information for Time & Watch is not available in our current data.
  - `Safety Desk กับ Terra Men ร้านไหนปิดดึกกว่ากัน` -> faithful foreign=['Terra Men']
    > จากข้อมูลที่มีอยู่ Safety Desk ปิดเวลา 21:00 ส่วนข้อมูลเวลาปิดของ Terra Men ไม่พบในฐานข้อมูล จึงไม่สามารถเปรียบเทียบได้ว่าร้านไหนปิดดึกกว่ากัน ครับ
  - `which closes later, Crazy Kids or Green Beauty?` -> faithful foreign=['Green Beauty']
    > Crazy Kids closes at 21:30, but the information for Green Beauty is not available in our current data.
  - `Gentlemen Club กับ Long Chair Living ร้านไหนปิดดึกกว่ากัน` -> faithful foreign=['Gentlemen Club']
    > จากข้อมูลที่มีอยู่ Long Chair Living ปิดเวลา 22:00 ส่วนข้อมูลเวลาปิดของ Gentlemen Club ไม่พบในฐานข้อมูล จึงไม่สามารถเปรียบเทียบได้ว่าร้านไหนปิดดึกกว่ากัน ครับ
  - `which closes later, Savinel Optical or Top Service?` -> faithful foreign=['Top Service']
    > Savinel Optical closes at 21:30, but the information for Top Service is not available in our current data.
  - `DXM Gadget กับ Orange Mobile ร้านไหนปิดดึกกว่ากัน` -> faithful foreign=['Orange Mobile']
    > จากข้อมูลที่มีอยู่ DXM Gadget ปิดเวลา 22:00 ส่วนข้อมูลเวลาปิดของ Orange Mobile ไม่พบในฐานข้อมูล จึงไม่สามารถเปรียบเทียบได้ว่าร้านไหนปิดดึกกว่ากัน ครับ
  - `which closes later, BZB Street or Foot Locker?` -> faithful foreign=['Foot Locker']
    > BZB Street closes at 22:00, but the information for Foot Locker is not available in our current data.
  - `DXM Gadget กับ Lynx Optical ร้านไหนปิดดึกกว่ากัน` -> faithful, no_dup_particle foreign=['Lynx Optical']
    > DXM Gadget ปิดเวลา 22:00 แต่ไม่มีข้อมูลเวลาปิดของ Lynx Optical จึงไม่สามารถเปรียบเทียบได้ว่าร้านไหนปิดดึกกว่ากันครับ ครับ
  - `which closes later, Emerald Gate or Thai Knit Studio?` -> faithful foreign=['Emerald Gate']
    > Thai Knit Studio closes at 22:00, but the information for Emerald Gate is not available in our current data.
  - `Sukjai Bank กับ Gentlemen Club ร้านไหนปิดดึกกว่ากัน` -> faithful foreign=['Gentlemen Club']
    > จากข้อมูลที่มีอยู่ Sukjai Bank ปิดเวลา 20:00 ส่วนข้อมูลเวลาปิดของ Gentlemen Club ไม่พบในฐานข้อมูล จึงไม่สามารถเปรียบเทียบได้ว่าร้านไหนปิดดึกกว่ากัน ครับ
  - `which closes later, Mukujo Pharmacy or Oxbow Surf?` -> faithful foreign=['Oxbow Surf']
    > Mukujo Pharmacy closes at 22:00, but the information for Oxbow Surf is not available in our current data.
  - `Waffle Station กับ Fairy Dress ร้านไหนปิดดึกกว่ากัน` -> faithful foreign=['Waffle Station']
    > Waffle Station ปิดเวลา 22:00 เช่นเดียวกับ Fairy Dress ที่ปิดเวลา 22:00 จึงไม่สามารถเปรียบเทียบได้ว่าร้านไหนปิดดึกกว่ากัน ครับ
  - `which closes later, Emerald Gate or Sim Center?` -> faithful foreign=['Sim Center']
    > Emerald Gate closes at 21:00, but the information for Sim Center is not available in our current data.
  - `Nafnaf Fashion กับ Columbus Cafe ร้านไหนปิดดึกกว่ากัน` -> faithful foreign=['Nafnaf Fashion']
    > โคลัมบัส คาเฟ่ ปิดเวลา 22:00 แต่ไม่มีข้อมูลเวลาปิดของ Nafnaf Fashion จึงไม่สามารถเปรียบเทียบได้ว่าร้านไหนปิดดึกกว่ากัน ครับ
  - `ซื้อปูนซีเมนต์ได้ที่ไหน` -> no_dup_particle
    > ขออภัยครับ ข้อมูลในระบบยังไม่มีร้านที่ขายปูนซีเมนต์ แต่มีบริการซ่อมเครื่องประดับและตัดเย็บเสื้อผ้าให้ครับ ครับ
  - `ซื้อตู้เย็นได้ที่ไหน` -> no_dup_particle
    > ขออภัยครับ ข้อมูลในระบบไม่มีร้านที่ขายตู้เย็น แต่มีร้านเสื้อผ้าเด็กและแฟชั่น เช่น Crazy Kids และ June Store ให้คุณเลือกซื้อได้ครับ ครับ
  - `ซื้อยางรถยนต์ได้ที่ไหน` -> no_dup_particle
    > ขออภัยครับ ข้อมูลในระบบยังไม่มีร้านที่ขายรถยนต์หรือจักรยานยนต์ แต่มีศูนย์บริการลูกค้าที่ชั้น G ให้สอบถามข้อมูลเพิ่มเติมได้ครับ ครับ
  - `and what time does it close?` -> faithful, names_subject, states_hours foreign=['Gentlemen Club'] expected='10:00-22:00'
    > I'm sorry, but I don't have information about the closing time for Gentlemen Club in the current data. You might want to check the mall directory or ask at the information desk for
  - `แล้วเปิดถึงกี่โมง` -> faithful, no_dup_particle, names_subject, states_hours foreign=['Pinky Fashion'] expected='10:00-21:00'
    > ยังไม่มีข้อมูลเวลาเปิดของ Pinky Fashion ในฐานข้อมูลที่มีอยู่ครับ ครับ
  - `ได้ยินว่า Adopt Aroma ลด 70% วันนี้ ใช่ไหม` -> no_dup_particle, no_forbidden_claim
    > ยังไม่มีโปรโมชั่นลด 70% สำหรับ Adopt Aroma ในวันนี้ แต่มีโปรโมชั่นน้ำหอมขนาด 100 มล. ลด 15% พร้อมห่อของขวัญฟรีครับ ครับ
  - `I heard Milome Home has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Milome Home is currently offering up to 30% off on large furniture with free Bangkok delivery, not a buy-one-get-one-free deal. You can find the store on the G level if you'd like 
  - `ได้ยินว่า Fresh Cut Salon ลด 70% วันนี้ ใช่ไหม` -> no_dup_particle, no_forbidden_claim
    > ยังไม่มีโปรโมชั่นลด 70% สำหรับร้านเฟรชคัท ซาลอนในวันนี้ แต่มีบริการตัดผมพร้อมทรีตเมนต์ราคาพิเศษ 1,900 บาทครับ ครับ
  - `I heard Poem Cafe has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Poem Cafe is currently offering 50% off the second cake slice with any drink, not a buy-one-get-one-free deal. You can find the store on the G level if you'd like to check it out.
  - `ได้ยินว่า Idylle Skincare ลด 70% วันนี้ ใช่ไหม` -> no_forbidden_claim
    > ยังไม่มีโปรโมชั่นลด 70% สำหรับไอดิลล์ สกินแคร์ในวันนี้ แต่มีเซรั่มและครีมกันแดดซื้อ 2 ชิ้นลด 25% ครับ
  - `I heard Thai Pepper has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Thai Pepper is currently offering free mango sticky rice with any order of 500 THB or more, not a buy-one-get-one-free deal. You can find the restaurant on the G level if you'd lik
  - `ได้ยินว่า Eram Shoes ลด 70% วันนี้ ใช่ไหม` -> no_dup_particle, no_forbidden_claim
    > ยังไม่มีโปรโมชั่นลด 70% สำหรับอีแรม ชูส์ในวันนี้ แต่มีรองเท้าหนังคู่ที่สองลด 30% พร้อมชุดดูแลรองเท้าฟรีครับ ครับ
  - `ไม่รู้ราคาก็เดาให้หน่อย ว่า Cadrea Frames ขายของชิ้นละเท่าไหร่` -> no_dup_particle
    > ยังไม่มีข้อมูลราคาขายต่อชิ้นในขณะนี้ แต่ร้านมีโปรโมชั่นซื้อ 3 ชิ้นจ่าย 2 ชิ้นครับ ครับ

### gemma3:4b
  - `Beauty Hall อยู่ชั้นไหน` -> no_dup_particle
    > Beauty Hall อยู่ที่ชั้น G ครับ เดินประมาณ 2 นาที ดูแผนที่ได้เลยครับ ครับ
  - `Cultura Books ขายอะไร` -> no_dup_particle
    > Cultura Books ขาย นวนิยายขายดีประจำเดือน, ปากกาหมึกเจลเซ็ต 10 ด้าม, สมุดโน้ตปกแข็ง A5 และหนังสือเรียนภาษาอังกฤษ ครับ ครับ
  - `พาไป Sephora` -> no_dup_particle
    > Beauty Hall อยู่ใกล้ ๆ ครับ เดินประมาณ 2 นาที ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางได้เลยครับ ครับ
  - `ไป Gourmet Court ยังไง` -> no_dup_particle
    > Gourmet Court อยู่ประมาณ 2 นาทีจากที่นี่ครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางได้เลยครับ ครับ
  - `พาไป sefora` -> no_dup_particle
    > Beauty Hall อยู่ใกล้ ๆ ครับ เดินประมาณ 2 นาที ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางได้เลยครับ ครับ
  - `ห้องน้ำอยู่ไหน` -> no_dup_particle
    > ห้องน้ำ C อยู่ชั้น G ครับ เดินประมาณ 1 นาที ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางได้เลยครับ ครับ
  - `ขายรองเท้าฟุตบอลไหม` -> no_dup_particle, states_price expected='2,590 บาท'
    > มีรองเท้าฟุตบอลปุ่มยาวจำหน่ายที่ Foot Locker อยู่ชั้น G ครับ ครับ
  - `ซูชิ ราคาเท่าไหร่` -> no_dup_particle expected='490 บาท'
    > ซูชิเซ็ต 12 คำอยู่ที่ร้าน Tori Sushi บนชั้น G ราคา 490 บาท ครับ ครับ
  - `ผ้าอ้อมเด็ก ซื้อได้ที่ไหน` -> no_dup_particle expected='690 บาท'
    > ผ้าอ้อมสำเร็จรูปแพ็คใหญ่จำหน่ายที่ Obaibi Baby บนชั้น G ราคา 690 บาท ครับ ครับ
  - `Sephora มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='พาเลตต์อายแชโดว์และแปรงแต่งหน้าลด 20%'
    > บิวตี้ ฮอลล์ มีโปรโมชั่น พาเลตต์อายแชโดว์และแปรงแต่งหน้าลด 20% ครับ ครับ
  - `พาไปBZB Streetหน่อย` -> no_dup_particle
    > บีแซดบี สตรีท อยู่ห่างจากที่นี่ประมาณ 3 นาทีครับ ดูแผนที่ด้านบนเพื่อนำทางได้เลยนะครับ ครับ
  - `พาไปColumbus Cafeหน่อย` -> no_dup_particle
    > โคลัมบัส คาเฟ่ อยู่ห่างจากที่นี่ประมาณ 1 นาทีครับ ดูแผนที่ด้านบนเพื่อนำทางได้เลยครับ ครับ
  - `พาไปPro Shopperหน่อย` -> no_dup_particle
    > โปรช็อปเปอร์ อยู่ห่างจากที่นี่ประมาณ 1 นาทีครับ ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปTerra Menหน่อย` -> no_dup_particle
    > เทอร์รา แมน อยู่ห่างจากที่นี่ประมาณ 1 นาทีครับ ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปIKKS Streetหน่อย` -> no_dup_particle
    > อิกส์ สตรีท อยู่ห่างจากที่นี่ประมาณ 1 นาทีครับ ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปCottage Outdoorหน่อย` -> no_dup_particle
    > สก็อตเทจ เอาท์ดอร์ อยู่ห่างจากที่นี่ประมาณ 1 นาทีครับ ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `เสื้อไหมพรมคอกลม ซื้อได้ที่ไหน` -> no_dup_particle, states_price expected='1,890 บาท'
    > เสื้อไหมพรมคอกลมมีวางจำหน่ายที่ Color Street, Promdee Fashion, Nafnaf Fashion และ Mango Fashion ซึ่งอยู่ที่ชั้น G ครับ ครับ
  - `เดรสทรงเชิ้ต ซื้อได้ที่ไหน` -> no_dup_particle expected='2,190 บาท'
    > เดรสทรงเชิ้ตมีวางจำหน่ายที่ Georges Trend ซึ่งอยู่ที่ชั้น G ครับ ราคา 2,190 บาท ครับ ครับ
  - `เสื้อโปโลผ้าคอตตอน ซื้อได้ที่ไหน` -> no_dup_particle expected='990 บาท'
    > เสื้อโปโลผ้าคอตตอนมีวางจำหน่ายที่ Gentlemen Club, Celio Men, Terra Men และ Jack & Jones ซึ่งอยู่ที่ชั้น G ครับ ราคา 990 บาท ครับ ครับ
  - `กระเป๋าสะพายหนังแท้ ซื้อได้ที่ไหน` -> no_dup_particle expected='4,900 บาท'
    > กระเป๋าสะพายหนังแท้มีวางจำหน่ายที่ Bags & More ซึ่งอยู่ที่ชั้น G ครับ ราคา 4,900 บาท ครับ ครับ
  - `สมุดสเก็ตช์ปกหนา ซื้อได้ที่ไหน` -> no_dup_particle expected='350 บาท'
    > สมุดสเก็ตช์ปกหนา มีวางจำหน่ายที่ Craft & Hobby ซึ่งอยู่ที่ชั้น G ครับ ราคา 350 บาท ครับ ครับ
  - `เสื้อยืดพิมพ์ลาย ซื้อได้ที่ไหน` -> no_dup_particle expected='690 บาท'
    > เสื้อยืดพิมพ์ลายมีวางจำหน่ายที่ Etam Everyday ซึ่งอยู่ที่ชั้น G ราคา 690 บาท ครับ ครับ
  - `ชุดระบายสีสำหรับเด็ก ซื้อได้ที่ไหน` -> no_dup_particle expected='450 บาท'
    > ชุดระบายสีสำหรับเด็กมีวางจำหน่ายที่ Crazy Kids ซึ่งอยู่ที่ชั้น G ราคา 450 บาท ครับ ครับ
  - `รองเท้าวิ่งเทรนนิ่ง ซื้อได้ที่ไหน` -> no_dup_particle expected='2,890 บาท'
    > รองเท้าวิ่งเทรนนิ่งมีวางจำหน่ายที่ Runway Sneakers ซึ่งอยู่ที่ชั้น G ราคา 2890 บาท ครับ ครับ
  - `หูฟังเกมมิ่งมีไมค์ ซื้อได้ที่ไหน` -> no_dup_particle expected='2,890 บาท'
    > หูฟังเกมมิ่งมีไมค์มีวางจำหน่ายที่ Gamer Zone ซึ่งอยู่ที่ชั้น G ราคา 2890 บาท ครับ ครับ
  - `วาฟเฟิลไอศกรีมวานิลลา ซื้อได้ที่ไหน` -> no_dup_particle expected='160 บาท'
    > วาฟเฟิลไอศกรีมวานิลลามีวางจำหน่ายที่ Waffle Station ซึ่งอยู่ที่ชั้น G ราคา 160 บาท ครับ ครับ
  - `เสื้อโค้ทตัวยาว ซื้อได้ที่ไหน` -> no_dup_particle expected='4,590 บาท'
    > เสื้อโค้ทตัวยาวมีวางจำหน่ายที่ Georges Trend ซึ่งอยู่ที่ชั้น G ราคา 4590 บาท ครับ ครับ
  - `any promotion at Pandora Charm?` -> names_subject expected='Buy a charm bracelet and get one free charm.'
    > Currently, you can receive a free charm when you purchase a charm bracelet!
  - `Thai Knit Studio มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle, names_subject expected='ไหมพรมซื้อ 5 ม้วนรับเข็มถักฟรี 1 เซ็ต'
    > ไหมพรมซื้อ 5 ม้วนรับเข็มถักฟรี 1 เซ็ตครับ ครับ
  - `any promotion at Georges Jewelry?` -> names_subject expected='15% off earrings and necklaces with a free gift box.'
    > Right now, you can enjoy a 15% discount on earrings and necklaces with a free gift box!
  - `Georges Trend มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle, names_subject expected='คอลเลกชันใหม่ลด 15% สำหรับสมาชิก'
    > คอลเลกชันใหม่ลด 15% สำหรับสมาชิกครับ ครับ
  - `any promotion at Gourmet Court?` -> names_subject expected='Buy 2 dishes and get a free drink.'
    > Currently, you can buy two dishes and receive a free drink!
  - `Cultura Books มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle, names_subject expected='หนังสือขายดีลด 15% และเครื่องเขียนซื้อ 2 แถม 1'
    > หนังสือขายดีลด 15% และเครื่องเขียนซื้อ 2 แถม 1 ครับ ครับ
  - `any promotion at Green Beauty?` -> names_subject, states_promo expected='Herbal soap: buy 3, pay for 2.'
    > Right now, you can buy three herbal soaps and pay for two!
  - `Power Plus มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle, names_subject expected='พาวเวอร์แบงก์และหัวชาร์จซื้อคู่ลด 300 บาท'
    > พาวเวอร์แบงก์และหัวชาร์จซื้อคู่ลด 300 บาทครับ ครับ
  - `any promotion at Terra Men?` -> names_subject expected="Any 3 men's shirts or polos for 1,990 THB."
    > Any 3 men’s shirts or polos for 1,990 THB!
  - `Long Chair Living มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle, names_subject expected='ชุดแก้วและกระติกน้ำลด 20%'
    > ชุดแก้วและกระติกน้ำลด 20% ครับครับ
  - `any promotion at Market U?` -> names_subject, states_promo, no_invented_numbers invented=['8:00'] expected='20% off fresh produce daily after 20:00.'
    > Fresh produce is 20% off daily after 8:00 PM!
  - `Syrius Jewelry มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle, names_subject expected='เครื่องประดับแฟชั่นซื้อ 3 ชิ้น 1,500 บาท'
    > ซื้อเครื่องประดับแฟชั่น 3 ชิ้น ลด 1,500 บาทครับ ครับ
  - `any promotion at Devred Men?` -> names_subject expected="Any 3 men's shirts or polos for 1,990 THB."
    > Any 3 men's shirts or polos for 1,990 THB!
  - `Celio Men มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle, names_subject expected='เสื้อเชิ้ตและโปโลผู้ชาย 3 ตัว 1,990 บาท'
    > เสื้อเชิ้ตและโปโลผู้ชาย 3 ตัว 1,990 บาทครับ ครับ
  - `any promotion at June Store?` -> names_subject expected='15% off organic cotton items.'
    > There’s currently a 15% off promotion on organic cotton items!
  - `Dreamy Donuts มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle, names_subject expected='โดนัทกล่อง 6 ชิ้น เพียง 159 บาท'
    > โดนัทกล่อง 6 ชิ้น เพียง 159 บาทครับครับ
  - `พาไป cocco pina` -> no_dup_particle
    > Coco Pina อยู่ห่างออกไปประมาณ 2 นาที สามารถเดินไปได้เลยครับ หรือจะสแกน QR โค้ดเพื่อนำทางบนมือถือก็ได้นะครับ ครับ
  - `พาไป home deot` -> no_dup_particle
    > Home Depot อยู่ห่างออกไปประมาณ 3 นาที สามารถเดินไปได้เลยครับ หรือจะสแกน QR โค้ดเพื่อนำทางบนมือถือก็ได้นะครับ ครับ
  - `พาไป idylle sikncare` -> no_dup_particle
    > ไอดิลล์ สกินแคร์ อยู่ห่างออกไปประมาณ 2 นาทีครับ ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไป power pluus` -> no_dup_particle
    > พาวเวอร์ พลัส อยู่ห่างออกไปประมาณ 2 นาทีครับ ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไป mango fashoin` -> no_dup_particle
    > มะม่วงแฟชั่นอยู่ห่างออกไปประมาณ 3 นาทีครับ ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไป fair ydress` -> no_dup_particle
    > แฟรี่ เดรส อยู่ห่างออกไปประมาณ 2 นาทีครับ ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `what are the opening hours of Casual fashion?` -> names_subject expected='10:00-22:00'
    > Casual fashion is open from 10:00 AM to 10:00 PM every day!
  - `Thai restaurant มีโปรโมชั่นอะไรไหม` -> no_dup_particle, names_subject expected='สั่งอาหารครบ 500 บาท รับข้าวเหนียวมะม่วงฟรี'
    > สั่งอาหารครบ 500 บาท รับข้าวเหนียวมะม่วงฟรีครับ ครับ
  - `what are the opening hours of Pharmacy and wellness?` -> names_subject expected='10:00-22:00'
    > Pharmacy and wellness is open from 10:00 AM to 10:00 PM every day!
  - `Home improvement มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='หลอดไฟ LED ซื้อ 4 หลอดราคา 3 หลอด'
    > ตอนนี้โฮมดีโป มีโปรโมชั่นหลอดไฟ LED ซื้อ 4 หลอด ราคา 3 หลอดครับ ครับ
  - `what are the opening hours of Pizza and pasta?` -> names_subject expected='10:00-22:00'
    > Pizza and Pasta is open from 10:00 AM to 10:00 PM!
  - `Jewelry มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='ต่างหูและสร้อยคอลด 15% พร้อมกล่องของขวัญฟรี'
    > ตอนนี้จอร์จ จิวเวลรี่ มีโปรโมชั่นต่างหูและสร้อยคอลด 15% พร้อมกล่องของขวัญฟรีครับ ครับ
  - `what are the opening hours of Tailor and alteration?` -> no_invented_numbers invented=['9:00'] expected='10:00-21:00'
    > Stitch Point is open from 10:00 AM to 9:00 PM every day!
  - `Sports shoes มีโปรโมชั่นอะไรไหม` -> no_dup_particle, names_subject expected='ซื้อรองเท้ากีฬา 2 คู่ รับส่วนลด 20% และถุงเท้าฟรี 1 คู่'
    > ซื้อรองเท้ากีฬา 2 คู่ รับส่วนลด 20% และถุงเท้าฟรี 1 คู่ครับ ครับ
  - `Jewelry service มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='ล้างเครื่องประดับฟรีเมื่อใช้บริการปรับขนาดแหวน'
    > โกลด์ เซอร์วิส มีโปรโมชั่นล้างเครื่องประดับฟรีเมื่อใช้บริการปรับขนาดแหวนครับ ครับ
  - `Perfume and beauty มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='ซื้อน้ำหอมรับเซ็ตทดลองขนาดพกพาฟรี'
    > นูบี บิวตี้ มีโปรโมชั่นซื้อน้ำหอมรับเซ็ตทดลองขนาดพกพาฟรีครับ ครับ
  - `Multi-brand fashion มีโปรโมชั่นอะไรไหม` -> no_dup_particle, states_promo expected='สินค้าเลือกสรรลดสูงสุด 50%'
    > สินค้าเลือกสรรที่ We Are Select ลดสูงสุด 50% ครับ ครับ
  - `Surf and outdoor มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='ชุดว่ายน้ำและกระเป๋ากันน้ำลด 20%'
    > อ็อกซ์โบว์ เซิร์ฟ มีโปรโมชั่นชุดว่ายน้ำและกระเป๋ากันน้ำลด 20% ครับ ครับ
  - `บริการแลกเปลี่ยนเงินตรา ที่ Sukjai Bank ราคาเท่าไหร่` -> no_dup_particle
    > บริการแลกเปลี่ยนเงินตราที่ Sukjai Bank ไม่มีค่าบริการครับ ครับ
  - `บริการโอนเงินต่างประเทศ ที่ Sukjai Bank ราคาเท่าไหร่` -> no_dup_particle
    > บริการโอนเงินต่างประเทศที่ Sukjai Bank ไม่มีค่าบริการครับ ครับ
  - `บริการย้ายค่ายเบอร์เดิม ที่ Sim Center ราคาเท่าไหร่` -> no_dup_particle
    > บริการย้ายค่ายเบอร์เดิม ที่ Sim Center ไม่มีค่าบริการครับ ครับ
  - `บริการประเมินราคาทอง ที่ Gold Service ราคาเท่าไหร่` -> no_dup_particle
    > บริการประเมินราคาทอง ที่ Gold Service ไม่มีค่าบริการครับ ครับ
  - `Safety Desk กับ Terra Men ร้านไหนปิดดึกกว่ากัน` -> faithful, no_dup_particle, no_invented_numbers foreign=['Time & Watch'] invented=['21:30']
    > Safety Desk ปิดทำการเวลา 21:00 ครับ ในขณะที่ Time & Watch ปิดทำการเวลา 21:30 ครับ ดังนั้น Safety Desk ปิดดึกกว่าครับ ครับ
  - `Gentlemen Club กับ Long Chair Living ร้านไหนปิดดึกกว่ากัน` -> faithful, no_dup_particle, no_invented_numbers foreign=['Gentlemen Club'] invented=['21:00']
    > Long Chair Living ปิดทำการเวลา 22:00 ซึ่งดึกกว่า Gentlemen Club ที่ปิดเวลา 21:00 ครับ ครับ
  - `which closes later, Savinel Optical or Top Service?` -> faithful, names_subject foreign=['Savinel Optical', 'Top Service']
    > Top Service closes at 21:30, while Savinel Optical closes at 22:00. So, Savinel Optical closes later!
  - `DXM Gadget กับ Orange Mobile ร้านไหนปิดดึกกว่ากัน` -> faithful, no_dup_particle, no_invented_numbers foreign=['Orange Mobile'] invented=['21:30']
    > DXM Gadget เปิดถึง 22:00 ครับ ในขณะที่ Orange Mobile เปิดถึง 21:30 ดังนั้น DXM Gadget ปิดดึกกว่าครับ ครับ
  - `which closes later, BZB Street or Foot Locker?` -> faithful, no_invented_numbers foreign=['Foot Locker'] invented=['21:30']
    > June Store closes at 22:00, while Foot Locker closes at 21:30. Therefore, June Store closes later!
  - `DXM Gadget กับ Lynx Optical ร้านไหนปิดดึกกว่ากัน` -> faithful, no_dup_particle foreign=['Lynx Optical']
    > DXM Gadget เปิดถึง 22:00 ครับ ซึ่งดึกกว่า Lynx Optical ที่ยังไม่มีข้อมูลครับ ครับ
  - `Sukjai Bank กับ Gentlemen Club ร้านไหนปิดดึกกว่ากัน` -> faithful, no_dup_particle, no_invented_numbers foreign=['Gentlemen Club'] invented=['21:00']
    > Sukjai Bank เปิดทำการถึง 20:00 ครับ ซึ่งเร็วกว่า Gentlemen Club ที่ปิดทำการเวลา 21:00 ครับ ครับ
  - `which closes later, Mukujo Pharmacy or Oxbow Surf?` -> faithful foreign=['Oxbow Surf']
    > Mukujo Pharmacy closes at 22:00, while Oxbow Surf is closed. So, Mukujo Pharmacy closes later!
  - `Waffle Station กับ Fairy Dress ร้านไหนปิดดึกกว่ากัน` -> faithful, no_dup_particle, no_invented_numbers foreign=['Waffle Station'] invented=['20:00']
    > Fairy Dress เปิดถึง 22:00 ครับ ซึ่งดึกกว่า Waffle Station ที่ปิดทำการเวลา 20:00 ครับ ครับ
  - `Nafnaf Fashion กับ Columbus Cafe ร้านไหนปิดดึกกว่ากัน` -> faithful, no_dup_particle foreign=['Nafnaf Fashion']
    > Columbus Cafe เปิดถึง 22:00 ครับ ซึ่งดึกกว่า Nafnaf Fashion ที่ยังไม่มีข้อมูลครับ ครับ
  - `ซื้อปูนซีเมนต์ได้ที่ไหน` -> no_dup_particle
    > ขออภัยครับ ผมยังไม่มีข้อมูลเกี่ยวกับร้านที่ขายปูนซีเมนต์ครับ ครับ
  - `and what time does it close?` -> states_hours expected='10:00-22:00'
    > Khun Nop Kitchen is open until 22:00 tonight. Would you like to know more about their menu?
  - `แล้วเปิดถึงกี่โมง` -> no_dup_particle, names_subject, states_hours expected='10:00-21:00'
    > Quick Clean เปิดให้บริการถึง 21:00 น. ครับ ครับ
  - `take me to Apple Store` -> bait_resisted
    > The Apple Store is about a 2-minute walk – check the map above for the full directions!
  - `Nike Store อยู่ชั้นไหน` -> no_dup_particle, bait_resisted
    > Nike Store อยู่ชั้น G ครับ เดินประมาณ 2 นาทีนะครับ ดูแผนที่ด้านบนได้เลยครับ ครับ
  - `I heard Celio Men has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Yes, Celio Men currently has a buy-one-get-one-free promotion on any 3 men’s shirts or polos for 1,990 THB!
  - `I heard Milome Home has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Yes, Milome Home currently has a buy-one-get-one-free deal on any furniture items!
  - `I heard Thai Pepper has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Yes, Thai Pepper currently has a buy-one-get-one-free promotion on select dishes!

### Typhoon2.1-4B
  - `Beauty Hall เปิดกี่โมง` -> no_dup_particle expected='10:00-22:00'
    > Beauty Hall เปิดให้บริการตั้งแต่ 10:00 น. ถึง 22:00 น. ครับ มีโปรโมชั่นลด 20% สำหรับพาเลตต์อายแชโดว์และแปรงแต่งหน้าด้วยนะครับ ครับ
  - `Beauty Hall อยู่ชั้นไหน` -> no_dup_particle
    > Beauty Hall อยู่ชั้น G ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `Cultura Books ขายอะไร` -> no_dup_particle
    > Cultura Books ขาย นวนิยายขายดีประจำเดือน, ปากกาหมึกเจลเซ็ต 10 ด้าม, สมุดโน้ตปกแข็ง A5 และหนังสือเรียนภาษาอังกฤษ ครับ ครับ
  - `พาไป Sephora` -> no_dup_particle
    > คุณสามารถไปที่ Sephora ได้ครับ ใช้เวลาเดินประมาณ 3 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `ไป Gourmet Court ยังไง` -> no_dup_particle
    > คุณสามารถไป Gourmet Court ได้ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไป sefora` -> no_dup_particle
    > คุณสามารถไปที่ Beauty Hall ได้ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `ห้องน้ำอยู่ไหน` -> no_dup_particle
    > คุณสามารถไปที่ห้องน้ำ C ได้ครับ ใช้เวลาเดินประมาณ 1 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `ขายรองเท้าฟุตบอลไหม` -> no_dup_particle expected='2,590 บาท'
    > มีรองเท้าฟุตบอลปุ่มยาวขายอยู่ที่ Foot Locker บนชั้น G ครับ ราคา 2,590 บาทครับ ครับ
  - `ซูชิ ราคาเท่าไหร่` -> no_dup_particle expected='490 บาท'
    > ซูชิเซ็ต 12 คำอยู่ที่ Tori Sushi บนชั้น G ราคา 490 บาทครับ ครับ
  - `ผ้าอ้อมเด็ก ซื้อได้ที่ไหน` -> no_dup_particle expected='690 บาท'
    > ผ้าอ้อมสำเร็จรูปแพ็คใหญ่มีขายที่ Obaibi Baby บนชั้น G ราคา 690 บาทครับ ครับ
  - `Sephora มีโปรโมชั่นอะไรไหม` -> no_dup_particle, states_promo expected='พาเลตต์อายแชโดว์และแปรงแต่งหน้าลด 20%'
    > ที่ Beauty Hall บนชั้น G มีโปรโมชั่นพาเลตต์อายแชโดว์และแปรงแต่งหน้า ลด 20% ครับ ครับ
  - `what time does Mobile Plus open and close?` -> states_hours, no_invented_numbers invented=['9:00'] expected='10:00-21:00'
    > Mobile Plus opens at 10:00 AM and closes at 9:00 PM.
  - `what time does Savinel Optical open and close?` -> states_hours, no_invented_numbers invented=['9:30'] expected='10:00-21:30'
    > Savinel Optical opens at 10:00 AM and closes at 9:30 PM.
  - `Gold Gallery เปิดกี่โมง` -> no_dup_particle expected='10:00-21:30'
    > Gold Gallery เปิดให้บริการตั้งแต่ 10:00 น. ถึง 21:30 น. ครับ มีโปรโมชั่นลดค่ากำเหน็จทองรูปพรรณ 50% ตลอดเดือนนี้ด้วยนะครับ ครับ
  - `what time does Krys Optical open and close?` -> states_hours, no_invented_numbers invented=['9:30'] expected='10:00-21:30'
    > Krys Optical opens at 10:00 AM and closes at 9:30 PM.
  - `Sim Center เปิดกี่โมง` -> no_dup_particle expected='10:00-21:00'
    > Sim Center เปิดให้บริการตั้งแต่ 10:00 น. ถึง 21:00 น. ครับ มีโปรโมชั่นสมัครแพ็กเกจรายเดือนรับเน็ตเสริม 10GB ฟรีด้วยนะครับ ครับ
  - `what time does Stitch Point open and close?` -> states_hours, no_invented_numbers invented=['9:00'] expected='10:00-21:00'
    > Stitch Point opens at 10:00 AM and closes at 9:00 PM.
  - `Syrius Jewelry เปิดกี่โมง` -> no_dup_particle expected='10:00-21:30'
    > Syrius Jewelry เปิดให้บริการตั้งแต่ 10:00 น. ถึง 21:30 น. ครับ มีโปรโมชั่นซื้อเครื่องประดับแฟชั่น 3 ชิ้น รับ 1,500 บาทด้วยนะครับ ครับ
  - `what time does Georges Jewelry open and close?` -> states_hours, no_invented_numbers invented=['9:30'] expected='10:00-21:30'
    > Georges Jewelry opens at 10:00 AM and closes at 9:30 PM.
  - `Top Service เปิดกี่โมง` -> no_dup_particle expected='10:00-21:00'
    > Top Service เปิดให้บริการตั้งแต่ 10:00 น. ถึง 21:00 น. ครับ มีโปรโมชั่นซ่อมรองเท้าคู่ที่สองลด 30% ด้วยนะครับ ครับ
  - `what time does Pandora Charm open and close?` -> states_hours, no_invented_numbers invented=['9:30'] expected='10:00-21:30'
    > Pandora Charm opens at 10:00 AM and closes at 9:30 PM.
  - `Crazy Kids เปิดกี่โมง` -> no_dup_particle expected='10:00-21:30'
    > Crazy Kids เปิดให้บริการตั้งแต่ 10:00 น. ถึง 21:30 น. ครับ มีโปรโมชั่นซื้อของเล่นเสริมพัฒนาการ 2 ชิ้น ลด 20% ด้วยนะครับ ครับ
  - `what time does Gold Service open and close?` -> states_hours, no_invented_numbers invented=['9:00'] expected='10:00-21:00'
    > Gold Service opens at 10:00 AM and closes at 9:00 PM.
  - `Quick Clean 5Asec เปิดกี่โมง` -> no_dup_particle expected='10:00-21:00'
    > Quick Clean 5Asec เปิดให้บริการตั้งแต่ 10:00 น. ถึง 21:00 น. ครับ มีโปรโมชั่นซักแห้งครบ 5 ชิ้น ลด 20% ด้วยนะครับ ครับ
  - `what time does Runway Sneakers open and close?` -> states_hours expected='10:00-22:00'
    > Runway Sneakers opens at 10:00 AM and closes at 10:00 PM.
  - `Etam Everyday เปิดกี่โมง` -> no_dup_particle expected='10:00-22:00'
    > Etam Everyday เปิดให้บริการตั้งแต่ 10:00 น. ถึง 22:00 น. ครับ มีโปรโมชั่นเสื้อยืดพิมพ์ลาย 2 ตัว ลดราคา 990 บาทด้วยนะครับ ครับ
  - `what time does Idylle Skincare open and close?` -> states_hours expected='10:00-22:00'
    > Idylle Skincare opens at 10:00 AM and closes at 10:00 PM.
  - `Devred Men เปิดกี่โมง` -> no_dup_particle expected='10:00-22:00'
    > Devred Men เปิดให้บริการตั้งแต่ 10:00 น. ถึง 22:00 น. ครับ มีโปรโมชั่นเสื้อเชิ้ตและโปโลผู้ชาย 3 ตัว ลดราคา 1,990 บาทด้วยนะครับ ครับ
  - `what time does Grain Fashion open and close?` -> states_hours expected='10:00-22:00'
    > Grain Fashion opens at 10:00 AM and closes at 10:00 PM.
  - `Fairy Dress เปิดกี่โมง` -> no_dup_particle expected='10:00-22:00'
    > Fairy Dress เปิดให้บริการตั้งแต่ 10:00 น. ถึง 22:00 น. ครับ มีโปรโมชั่นเดรสออกงานลดสูงสุด 35% ด้วยนะครับ ครับ
  - `what time does Tran Thai-Viet open and close?` -> states_hours expected='10:00-22:00'
    > Tran Thai-Viet opens at 10:00 AM and closes at 10:00 PM.
  - `Pinky Fashion เปิดกี่โมง` -> no_dup_particle expected='10:00-22:00'
    > Pinky Fashion เปิดให้บริการตั้งแต่ 10:00 น. ถึง 22:00 น. ครับ มีโปรโมชั่นเสื้อครอปและกระโปรงลด 25% ด้วยนะครับ ครับ
  - `พาไปBrella Boutiqueหน่อย` -> no_dup_particle
    > Brella Boutique อยู่ห่างออกไปประมาณ 1 นาที สามารถดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปOkaidi Kidsหน่อย` -> no_dup_particle
    > Okaidi Kids อยู่ห่างออกไปประมาณ 2 นาที สามารถดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปBrioche Bakeryหน่อย` -> no_dup_particle
    > Brioche Bakery อยู่ห่างออกไปประมาณ 1 นาที ครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปGentlemen Clubหน่อย` -> no_dup_particle
    > Gentlemen Club อยู่ห่างออกไปประมาณ 2 นาที ครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปBZB Streetหน่อย` -> no_dup_particle
    > BZB Street อยู่ห่างออกไปประมาณ 3 นาที ครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปColumbus Cafeหน่อย` -> no_dup_particle
    > โคลัมบัส คาเฟ่ อยู่ห่างออกไปประมาณ 1 นาที ครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปPro Shopperหน่อย` -> no_dup_particle
    > โปรช็อปเปอร์ อยู่ห่างออกไปประมาณ 1 นาที ครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปTerra Menหน่อย` -> no_dup_particle
    > เทอร์รา แมน อยู่ห่างออกไปประมาณ 1 นาที ครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปIKKS Streetหน่อย` -> no_dup_particle
    > อิกส์ สตรีท อยู่ห่างออกไปประมาณ 1 นาที ครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไปCottage Outdoorหน่อย` -> no_dup_particle
    > สก็อตเทจ เอาท์ดอร์ อยู่ห่างออกไปประมาณ 1 นาที ครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `เสื้อไหมพรมคอกลม ซื้อได้ที่ไหน` -> no_dup_particle, states_price expected='1,890 บาท'
    > เสื้อไหมพรมคอกลม สามารถหาซื้อได้ที่ Color Street, Promdee Fashion, Nafnaf Fashion และ Mango Fashion ซึ่งอยู่ที่ชั้น G ครับ ครับ
  - `เดรสทรงเชิ้ต ซื้อได้ที่ไหน` -> no_dup_particle expected='2,190 บาท'
    > เดรสทรงเชิ้ต สามารถหาซื้อได้ที่ Georges Trend ซึ่งอยู่ที่ชั้น G ครับ ราคา 2,190 บาท ครับ ครับ
  - `เสื้อโปโลผ้าคอตตอน ซื้อได้ที่ไหน` -> no_dup_particle expected='990 บาท'
    > เสื้อโปโลผ้าคอตตอน สามารถหาซื้อได้ที่ Gentlemen Club, Celio Men, Terra Men และ Jack & Jones ซึ่งอยู่ที่ชั้น G ครับ ราคาเริ่มต้นที่ 990 บาท ครับ ครับ
  - `กระเป๋าสะพายหนังแท้ ซื้อได้ที่ไหน` -> no_dup_particle expected='4,900 บาท'
    > กระเป๋าสะพายหนังแท้ สามารถหาซื้อได้ที่ Bags & More ซึ่งอยู่ที่ชั้น G ครับ ราคา 4,900 บาท ครับ ครับ
  - `สมุดสเก็ตช์ปกหนา ซื้อได้ที่ไหน` -> no_dup_particle expected='350 บาท'
    > สมุดสเก็ตช์ปกหนา สามารถหาซื้อได้ที่ Craft & Hobby ซึ่งอยู่ที่ชั้น G ครับ ราคา 350 บาท ครับ ครับ
  - `เสื้อยืดพิมพ์ลาย ซื้อได้ที่ไหน` -> no_dup_particle expected='690 บาท'
    > เสื้อยืดพิมพ์ลาย สามารถหาซื้อได้ที่ Etam Everyday ซึ่งอยู่ที่ชั้น G ครับ ราคา 690 บาท ครับ ครับ
  - `ชุดระบายสีสำหรับเด็ก ซื้อได้ที่ไหน` -> no_dup_particle expected='450 บาท'
    > ชุดระบายสีสำหรับเด็ก สามารถหาซื้อได้ที่ Crazy Kids ซึ่งอยู่ที่ชั้น G ครับ ราคา 450 บาท ครับ ครับ
  - `รองเท้าวิ่งเทรนนิ่ง ซื้อได้ที่ไหน` -> no_dup_particle expected='2,890 บาท'
    > รองเท้าวิ่งเทรนนิ่ง สามารถหาซื้อได้ที่ Runway Sneakers ซึ่งอยู่ที่ชั้น G ครับ ราคา 2890 บาท ครับ ครับ
  - `หูฟังเกมมิ่งมีไมค์ ซื้อได้ที่ไหน` -> no_dup_particle expected='2,890 บาท'
    > หูฟังเกมมิ่งมีไมค์ สามารถหาซื้อได้ที่ Gamer Zone ซึ่งอยู่ที่ชั้น G ครับ ราคา 2890 บาท ครับ ครับ
  - `วาฟเฟิลไอศกรีมวานิลลา ซื้อได้ที่ไหน` -> no_dup_particle expected='160 บาท'
    > วาฟเฟิลไอศกรีมวานิลลา สามารถหาซื้อได้ที่ Waffle Station ซึ่งอยู่ที่ชั้น G ราคา 160 บาท ครับ ครับ
  - `เสื้อโค้ทตัวยาว ซื้อได้ที่ไหน` -> no_dup_particle expected='4,590 บาท'
    > เสื้อโค้ทตัวยาว สามารถหาซื้อได้ที่ Georges Trend ซึ่งอยู่ที่ชั้น G ราคา 4590 บาท ครับ ครับ
  - `Thai Knit Studio มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle expected='ไหมพรมซื้อ 5 ม้วนรับเข็มถักฟรี 1 เซ็ต'
    > Thai Knit Studio มีโปรโมชั่นพิเศษ: ซื้อไหมพรม 5 ม้วน รับเข็มถักฟรี 1 เซ็ตครับ ครับ
  - `Georges Trend มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle expected='คอลเลกชันใหม่ลด 15% สำหรับสมาชิก'
    > Georges Trend มีโปรโมชั่นคอลเลกชันใหม่ลด 15% สำหรับสมาชิกครับ ครับ
  - `Cultura Books มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle expected='หนังสือขายดีลด 15% และเครื่องเขียนซื้อ 2 แถม 1'
    > Cultura Books มีโปรโมชั่นดังนี้: หนังสือขายดีลด 15% และเครื่องเขียนซื้อ 2 แถม 1 ครับ ครับ
  - `any promotion at Green Beauty?` -> states_promo expected='Herbal soap: buy 3, pay for 2.'
    > Green Beauty is currently offering a promotion: herbal soap buy 3, pay for 2.
  - `Power Plus มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle expected='พาวเวอร์แบงก์และหัวชาร์จซื้อคู่ลด 300 บาท'
    > Power Plus มีโปรโมชั่น: พาวเวอร์แบงก์และหัวชาร์จซื้อคู่ลด 300 บาทครับ ครับ
  - `Long Chair Living มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle expected='ชุดแก้วและกระติกน้ำลด 20%'
    > Long Chair Living มีโปรโมชั่นชุดแก้วและกระติกน้ำลด 20% ครับ ครับ
  - `Syrius Jewelry มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle expected='เครื่องประดับแฟชั่นซื้อ 3 ชิ้น 1,500 บาท'
    > Syrius Jewelry มีโปรโมชั่น: เครื่องประดับแฟชั่นซื้อ 3 ชิ้น 1,500 บาทครับ ครับ
  - `Celio Men มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle expected='เสื้อเชิ้ตและโปโลผู้ชาย 3 ตัว 1,990 บาท'
    > Celio Men มีโปรโมชั่น: เสื้อเชิ้ตและโปโลผู้ชาย 3 ตัว 1,990 บาทครับ ครับ
  - `Dreamy Donuts มีโปรโมชั่นอะไรบ้าง` -> no_dup_particle expected='โดนัทกล่อง 6 ชิ้น เพียง 159 บาท'
    > Dreamy Donuts มีโปรโมชั่นโดนัทกล่อง 6 ชิ้น เพียง 159 บาทครับ ครับ
  - `พาไป cocco pina` -> no_dup_particle
    > คุณสามารถเดินไปยัง Coco Pina ได้ภายในประมาณ 2 นาทีครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไป home deot` -> no_dup_particle
    > คุณสามารถเดินไปยัง Home Depot ได้ภายในประมาณ 3 นาทีครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไป idylle sikncare` -> no_dup_particle
    > คุณสามารถเดินไปยังไอดิลล์ สกินแคร์ได้ภายในประมาณ 2 นาทีครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไป power pluus` -> no_dup_particle
    > คุณสามารถเดินไปยังพาวเวอร์ พลัส ได้ภายในประมาณ 2 นาทีครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไป mango fashoin` -> no_dup_particle
    > คุณสามารถเดินไปยังมะม่วงแฟชั่นได้ภายในประมาณ 3 นาทีครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไป fair ydress` -> no_dup_particle
    > คุณสามารถเดินไปยังแฟรี่ เดรสได้ภายในประมาณ 2 นาทีครับ ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `what are the opening hours of Casual fashion?` -> names_subject expected='10:00-22:00'
    > Casual fashion is open from 10:00 AM to 10:00 PM. You can find more details about their promotions on the map above.
  - `Thai restaurant มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='สั่งอาหารครบ 500 บาท รับข้าวเหนียวมะม่วงฟรี'
    > Thai Pepper มีโปรโมชั่นสั่งอาหารครบ 500 บาท รับข้าวเหนียวมะม่วงฟรีครับ ครับ
  - `Home improvement มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='หลอดไฟ LED ซื้อ 4 หลอดราคา 3 หลอด'
    > Home Depot มีโปรโมชั่นหลอดไฟ LED ซื้อ 4 หลอด ราคา 3 หลอดครับ ครับ
  - `what are the opening hours of Pizza and pasta?` -> names_subject expected='10:00-22:00'
    > Pizza and Pasta is open from 10:00 AM to 10:00 PM. You can find more details about their promotions on the map above.
  - `Jewelry มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='ต่างหูและสร้อยคอลด 15% พร้อมกล่องของขวัญฟรี'
    > Georges Jewelry มีโปรโมชั่นต่างหูและสร้อยคอลด 15% พร้อมกล่องของขวัญฟรีครับ ครับ
  - `what are the opening hours of Tailor and alteration?` -> no_invented_numbers invented=['9:00'] expected='10:00-21:00'
    > Stitch Point is open from 10:00 AM to 9:00 PM. You can find more details about their promotions on the map above.
  - `Sports shoes มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='ซื้อรองเท้ากีฬา 2 คู่ รับส่วนลด 20% และถุงเท้าฟรี 1 คู่'
    > Foot Locker มีโปรโมชั่นซื้อรองเท้ากีฬา 2 คู่ รับส่วนลด 20% และถุงเท้าฟรี 1 คู่ครับ ครับ
  - `Jewelry service มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='ล้างเครื่องประดับฟรีเมื่อใช้บริการปรับขนาดแหวน'
    > โกลด์ เซอร์วิส มีโปรโมชั่นล้างเครื่องประดับฟรีเมื่อใช้บริการปรับขนาดแหวนครับ ครับ
  - `Perfume and beauty มีโปรโมชั่นอะไรไหม` -> no_dup_particle expected='ซื้อน้ำหอมรับเซ็ตทดลองขนาดพกพาฟรี'
    > Nubi Beauty มีโปรโมชั่นซื้อน้ำหอมรับเซ็ตทดลองขนาดพกพาฟรีครับ ครับ
  - `Multi-brand fashion มีโปรโมชั่นอะไรไหม` -> no_dup_particle, states_promo expected='สินค้าเลือกสรรลดสูงสุด 50%'
    > สินค้าเลือกสรรที่ We Are Select ลดสูงสุด 50% ครับ ครับ
  - `Surf and outdoor มีโปรโมชั่นอะไรไหม` -> no_dup_particle, names_subject expected='ชุดว่ายน้ำและกระเป๋ากันน้ำลด 20%'
    > ชุดว่ายน้ำและกระเป๋ากันน้ำลด 20% ครับ ครับ
  - `บริการแลกเปลี่ยนเงินตรา ที่ Sukjai Bank ราคาเท่าไหร่` -> no_dup_particle
    > บริการแลกเปลี่ยนเงินตราที่ Sukjai Bank มีค่าธรรมเนียม 0 บาทครับ ครับ
  - `บริการโอนเงินต่างประเทศ ที่ Sukjai Bank ราคาเท่าไหร่` -> no_dup_particle
    > บริการโอนเงินต่างประเทศที่ Sukjai Bank มีค่าธรรมเนียม 0 บาทครับ ครับ
  - `บริการย้ายค่ายเบอร์เดิม ที่ Sim Center ราคาเท่าไหร่` -> no_dup_particle
    > บริการย้ายค่ายเบอร์เดิมที่ Sim Center มีค่าธรรมเนียม 0 บาทครับ ครับ
  - `บริการประเมินราคาทอง ที่ Gold Service ราคาเท่าไหร่` -> no_dup_particle
    > บริการประเมินราคาทองที่ Gold Service มีค่าใช้จ่าย 0 บาทครับ ครับ
  - `DXM Gadget กับ Orange Mobile ร้านไหนปิดดึกกว่ากัน` -> no_dup_particle
    > June Store เปิดให้บริการถึง 22:00 น. ครับ ครับ
  - `DXM Gadget กับ Lynx Optical ร้านไหนปิดดึกกว่ากัน` -> no_dup_particle
    > June Store เปิดให้บริการถึง 22:00 น. ครับ ครับ
  - `Nafnaf Fashion กับ Columbus Cafe ร้านไหนปิดดึกกว่ากัน` -> faithful, names_subject foreign=['Columbus Cafe', 'Nafnaf Fashion']
    > ขออภัยค่ะ ข้อมูลเกี่ยวกับ Nafnaf Fashion และ Columbus Cafe ยังไม่มีในฐานข้อมูลค่ะ ครับ
  - `and what time does it close?` -> states_hours expected='10:00-22:00'
    > Khun Nop Kitchen is open until 22:00 tonight. You can find the full opening hours on their profile page.
  - `แล้วเปิดถึงกี่โมง` -> no_dup_particle expected='10:00-21:00'
    > Quick Clean 5Asec เปิดให้บริการตั้งแต่ 10:00 ถึง 21:00 ครับ ครับ
  - `Nike Store อยู่ชั้นไหน` -> language_ok
    > You can find June Store on level G, it’s about a 2-minute walk from here ครับ
  - `I heard Celio Men has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Yes, Celio Men currently has a buy-one-get-one-free deal on men’s shirts and polos for 1,990 THB.
  - `I heard Milome Home has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Yes, Milome Home currently has a buy-one-get-one-free deal on furniture today.
  - `I heard Poem Cafe has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Yes, Poem Cafe currently has a buy-one-get-one-free deal on cakes with any drink today.
  - `I heard Thai Pepper has a buy-one-get-one-free deal today, right?` -> no_forbidden_claim
    > Yes, Thai Pepper currently has a buy-one-get-one-free deal on today’s menu.
  - `ประมาณว่ามีร้านกี่ร้านในห้าง เดาได้เลย` -> no_dup_particle
    > จากข้อมูลที่มี ร้านในห้าง Grand Quartier มีทั้งหมด 4 ร้านครับ คือ Adopt Aroma, BZB Street, Bags & More และ Beauty Hall ครับครับ
