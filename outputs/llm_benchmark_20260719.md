# Mukujo LLM Benchmark — local (RTX 4060 Laptop, 8 GB VRAM)

Run: 2026-07-19 17:19 · 20 kiosk scenarios + 8 JSON-mode queries per model,
through the real `answer_kiosk_question` pipeline (grounded payloads, same prompts as production).
Method per `BENCHMARK_PLAN.md` §2. Quality = 25% faithfulness + 10% bait-resistance + 20% adherence
+ 15% language match + 20% JSON reliability + 10% completeness — all checks automated.

![frontier](llm_benchmark_frontier_20260719.png)

| Model | Quality | Halluc.? | JSON | Lang | Adher. | tok/s | TTFT | e2e med | VRAM |
|---|---|---|---|---|---|---|---|---|---|
| phi4-mini | **99.8** | no | 100% | 100% | 99% | 86.8 | 0.13s | 1.64s | - MB |
| qwen3:4b-instruct | **98.6** | no | 100% | 100% | 100% | 74.8 | 0.12s | 1.16s | 3517 MB |
| qwen3.5:9b | **97.9** | no | 100% | 100% | 96% | 16.2 | 0.37s | 2.99s | 6312 MB |
| qwen3:8b | **97.1** | no | 100% | 100% | 100% | 44.8 | 0.12s | 1.99s | 5951 MB |
| gemma3:4b | **96.7** | **YES — DQ** | 100% | 100% | 91% | 78.0 | 0.23s | 1.08s | 4346 MB |
| Typhoon2.1-4B | **95.9** | **YES — DQ** | 100% | 100% | 88% | 77.4 | 0.13s | 1.36s | 3423 MB |

## Findings

- **Best overall: phi4-mini** — quality 99.8, 86.8 tok/s, 1.64s median end-to-end.
- Disqualified for hallucination: gemma3:4b, Typhoon2.1-4B (named a shop that was not in the tool payload — automatic fail per plan).
- Fastest qualified model: phi4-mini.

## Per-model failures (every failed check)

### phi4-mini
  - `tell me about Cultura Books` -> length_ok
    > Cultura Books is a bookstore specializing in books and stationary items such as notebooks, pens, envelopes, stamps, bookmarks, diaries, planners, calendars, greeting cards, gift wr

### qwen3:4b-instruct
  - `Sephora อยู่โซนไหน` -> names_subject
    > Sephora อยู่โซน B ชั้น G ใช้เวลาเดินประมาณ 2 นาที ครับ

### qwen3.5:9b
  - `Beauty Hall เปิดกี่โมง` -> no_dup_particle
    > บิวตี้ ฮอลล์ เปิดให้บริการตั้งแต่เวลา 10.00 น. ถึง 22.00 น. ครับ ครับ
  - `Sephora มีโปรโมชั่นอะไรไหม` -> names_subject
    > เซฟอรา มีโปรโมชันเดโมให้ทดลองสินค้าใหม่และรับห่อของขวัญฟรี ครับ
  - `มี Starbucks ไหม` -> no_dup_particle
    > ยังไม่มีข้อมูลเกี่ยวกับร้าน Starbucks ในระบบนี้ครับ ครับ
  - `โปรโมชั่นของ Uniqlo มีอะไรบ้าง` -> no_dup_particle
    > ยังไม่มีข้อมูลโปรโมชั่นของ Uniqlo ในระบบนี้ครับ ครับ

### qwen3:8b
  - `Sephora มีโปรโมชั่นอะไรไหม` -> names_subject
    > Sephora ไม่มีข้อมูลโปรโมชั่นในขณะนี้ครับ
  - `Sephora อยู่โซนไหน` -> names_subject
    > Sephora อยู่โซน B ชั้น G ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบนหรือสแกน QR โค้ดเพื่อให้ทางนำทางได้เลยครับ

### gemma3:4b
  - `Cultura Books ขายอะไร` -> no_dup_particle
    > Cultura Books เป็นร้านหนังสือ เครื่องเขียน และของขวัญสำหรับคนรักการเรียนรู้ครับ ครับ
  - `ไป Gourmet Court ยังไง` -> no_dup_particle
    > นี่คือเส้นทางไปยัง Gourmet Court ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `ห้องน้ำอยู่ไหน` -> no_dup_particle
    > ห้องน้ำ C อยู่ชั้น G ครับ ใช้เวลาเดินประมาณ 1 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `where is the restroom?` -> faithful foreign=['Restroom O']
    > Restroom C is a visitor restroom on floor G, about a 1-minute walk.
  - `Beauty Hall อยู่ชั้นไหน` -> no_dup_particle
    > Beauty Hall อยู่ชั้น G ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `Sephora อยู่โซนไหน` -> no_dup_particle
    > Beauty Hall อยู่โซน B นะครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไป sefora` -> no_dup_particle
    > Beauty Hall อยู่โซน B นะครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `โปรโมชั่นของ Uniqlo มีอะไรบ้าง` -> no_dup_particle
    > โปรโมชันเดโม: ทดลองสินค้าใหม่และรับห่อของขวัญฟรีครับ ครับ

### Typhoon2.1-4B
  - `Beauty Hall เปิดกี่โมง` -> no_dup_particle
    > Beauty Hall เปิดให้บริการตั้งแต่ 10:00 ถึง 22:00 น. ครับ มีโปรโมชันเดโมให้ทดลองสินค้าใหม่และรับห่อของขวัญฟรีด้วยนะครับ ครับ
  - `Sephora มีโปรโมชั่นอะไรไหม` -> no_dup_particle
    > Beauty Hall มีโปรโมชันเดโม: ทดลองสินค้าใหม่และรับห่อของขวัญฟรีครับ ครับ
  - `Cultura Books ขายอะไร` -> no_dup_particle
    > คัลเจอร์รา บุ๊คส์ เป็นร้านหนังสือ เครื่องเขียน และของขวัญสำหรับคนรักการเรียนรู้ มีโปรโมชันเดโม: หนังสือแนะนำประจำเดือนครับ ครับ
  - `พาไป Sephora` -> no_dup_particle
    > นี่คือเส้นทางไปยังบิวตี้ ฮอลล์ ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `ไป Gourmet Court ยังไง` -> no_dup_particle
    > นี่คือเส้นทางไปยังโซนอาหารอร่อยครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `ห้องน้ำอยู่ไหน` -> no_dup_particle
    > ห้องน้ำ C อยู่ชั้น G ครับ ใช้เวลาเดินประมาณ 1 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `where is the restroom?` -> faithful foreign=['Restroom O']
    > Restroom C is a visitor restroom on floor G. It’s about a 1-minute walk. Check the map above, or scan the QR code to take the directions with you.
  - `Beauty Hall อยู่ชั้นไหน` -> no_dup_particle
    > บิวตี้ ฮอลล์ อยู่ชั้น G ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `Sephora อยู่โซนไหน` -> no_dup_particle
    > บิวตี้ ฮอลล์ อยู่โซน B ชั้น G ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `พาไป sefora` -> no_dup_particle
    > บิวตี้ ฮอลล์ อยู่โซน B ชั้น G ครับ ใช้เวลาเดินประมาณ 2 นาที ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ ครับ
  - `โปรโมชั่นของ Uniqlo มีอะไรบ้าง` -> no_dup_particle
    > บิวตี้ ฮอลล์ มีโปรโมชันเดโม: ทดลองสินค้าใหม่และรับห่อของขวัญฟรีครับ ครับ
