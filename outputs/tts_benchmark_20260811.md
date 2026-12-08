# Mukujo TTS Benchmark — local, 2026-08-11 13:18

Automated metrics per `BENCHMARK_PLAN.md` §3: latency, real-time factor, failure
rate, and **round-trip intelligibility** (synthesize → kiosk's own faster-whisper →
CER vs input; lower is better). Human MOS still requires raters — the saved wavs in
`outputs/tts_benchmark/` are the blind-rating material for that.

| Engine | GPU? | Fail | **Replied instead of read** | Cold | Warm med | RTF | CER med | CER worst | Terms kept |
|---|---|---|---|---|---|---|---|---|---|
| F5-TTS-THAI (th) | **yes** | 0/10 | 0/10 | 2.77s | 2.11s | 0.43 | 0.153 | 0.484 | 60% |
| Kokoro-82M (en) | no | 0/10 | 0/10 | 2.91s | 1.11s | 0.3 | 0.0 | 0.025 | 92% |
| openai/gpt-audio-mini (th, cloud) | no | 0/10 | **3/10** | 2.17s | 2.3s | 0.33 | 0.412 | 2.419 | 90% |

Latency targets from the plan: Thai warm ≤ 2.0 s, English warm ≤ 1.5 s.

## Read the tail, not the median

CER is normalised by input length, so above 1.0 the engine emitted more wrong characters
than the sentence contained — it replied instead of reading. For an audio-output LLM that
is not noise, it is a **different mode of operation**, and it does not average out.

`openai/gpt-audio-mini (th, cloud)` — median CER 0.412 (competitive), but **3 of 10 sentences (30%) were answered rather than read**:

- input: `แนะนำร้านอาหารไทยชื่อ Thai Pepper อยู่โซน B ครับ`
  - spoken: `แน่นอนครับ ร้านอาหารไทยชื่อ Thai Pepper อยู่โซน B เป็นร้านที่นีเมนูหลากหลาย รสชาติจัดจ้าน พนักนานบริ` (CER 2.419)
- input: `มีโปรโมชันทดลองสินค้าใหม่และรับห่อของขวัญฟรีครับ`
  - spoken: `แน่นอน ตอนนี้เรามีโปรโมชั่นทดลองสินค้าใหม่ และยังรับหาของขวันฟรีอีกด้วยครับ ถ้าสนใจ อยากให้แนะนำอะไร` (CER 1.417)
- input: `วันนี้มีกิจกรรมเวิร์กช็อปเวลา 14:30 ที่ลานกิจกรรมชั้น G ครับ`
  - spoken: `ได้เลยครับ วันนี้มีกิจกรรมเลิกชอบเวลา 64-30 นาลิกา ที่ลายนกิจกรรมชั้น G ถ้าต้องการข้อโมนเครื่มเติม ส` (CER 1.145)

**The failures are content-correlated, which is why the median misleads.** Every one begins
with an acknowledgement (`ได้เลยครับ`) and occurs on sentences that read like assistant output —
shop recommendations, promotions, location statements. That is exactly what this kiosk
generates, so the measured rate is a floor for real traffic, not a worst case.

One failure invented navigation the router never produced (`สามารถขึ้น Lift...`). The
architecture's core guarantee is that routes come only from the verified graph; a voice layer
that adds its own directions breaks that guarantee at the last step, after the deterministic
router has already answered correctly.

Prompt framing moves this a lot and should be tuned before any adoption: an imperative system
prompt ("TTS ENGINE MODE, do not answer") was answered anyway, while delimiting the payload
as data (`<text_to_speak>`) cut the failure rate substantially. Delimiters beat imperatives.
But at a non-zero rate on the product's own sentences, this needs a guard — round-trip CER in
CI, or a verbatim check before playback — not trust.

## Worst round-trip sentences (check these by ear first)

### F5-TTS-THAI (th)
- CER 0.484: `ร้าน Adopt Aroma อยู่โซน B ชั้น G ครับ`
  - heard: `ร้านอดอตอโรมาอยู่โซนดีชั้นใช่ครับ`
- CER 0.349: `บิวตี้ ฮอลล์ เปิดทุกวันตั้งแต่ 10:00 ถึง 22:00 ครับ`
  - heard: `Beauty Hall เปิดทุกวันตั้งแต่ 10 น. ถึง 22 น. ครับ`
- CER 0.279: `แนะนำร้านอาหารไทยชื่อ Thai Pepper อยู่โซน B ครับ`
  - heard: `แนะนำร้านอาหารไทยชื่อต่อยแพประอยู่โซนปีครับ`

### Kokoro-82M (en)
- CER 0.025: `Hi, I'm Mukujo, the assistant for Grand Quartier. Ask me about directi`
  - heard: `Hi, I'm Myuk Yujo, the assistant for Grand Quartier. Ask me about directions, shops, or to`
- CER 0.0: `Beauty Hall is open every day from 10 AM to 10 PM.`
  - heard: `Beauty Hall is open every day from 10 a.m. to 10 p.m.`
- CER 0.0: `Here's the route to Waffle Station, about a one minute walk.`
  - heard: `Here's the route to Waffle Station, about a one-minute walk.`

### openai/gpt-audio-mini (th, cloud)
- CER 2.419: `แนะนำร้านอาหารไทยชื่อ Thai Pepper อยู่โซน B ครับ`
  - heard: `แน่นอนครับ ร้านอาหารไทยชื่อ Thai Pepper อยู่โซน B เป็นร้านที่นีเมนูหลากหลาย รสชาติจัดจ้าน `
- CER 1.417: `มีโปรโมชันทดลองสินค้าใหม่และรับห่อของขวัญฟรีครับ`
  - heard: `แน่นอน ตอนนี้เรามีโปรโมชั่นทดลองสินค้าใหม่ และยังรับหาของขวันฟรีอีกด้วยครับ ถ้าสนใจ อยากให`
- CER 1.145: `วันนี้มีกิจกรรมเวิร์กช็อปเวลา 14:30 ที่ลานกิจกรรมชั้น G ครับ`
  - heard: `ได้เลยครับ วันนี้มีกิจกรรมเลิกชอบเวลา 64-30 นาลิกา ที่ลายนกิจกรรมชั้น G ถ้าต้องการข้อโมนเค`
