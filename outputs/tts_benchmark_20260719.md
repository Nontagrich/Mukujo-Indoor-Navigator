# Mukujo TTS Benchmark — local, 2026-07-19 17:12

Automated metrics per `BENCHMARK_PLAN.md` §3: latency, real-time factor, failure
rate, and **round-trip intelligibility** (synthesize → kiosk's own faster-whisper →
CER vs input; lower is better). Human MOS still requires raters — the saved wavs in
`outputs/tts_benchmark/` are the blind-rating material for that.

| Engine | Fail | Cold | Warm med | Warm p95 | RTF | CER med | CER worst | Terms kept |
|---|---|---|---|---|---|---|---|---|
| F5-TTS-THAI (th) | 1/10 | Nones | 2.02s | 2.56s | 0.42 | 0.179 | 0.281 | 50% |
| Kokoro-82M (en) | 0/10 | 2.79s | 0.97s | 1.3s | 0.27 | 0.0 | 0.031 | 92% |

Latency targets from the plan: Thai warm ≤ 2.0 s, English warm ≤ 1.5 s.

## Worst round-trip sentences (check these by ear first)

### F5-TTS-THAI (th)
- CER 0.281: `นี่คือเส้นทางไปยัง Waffle Station ครับ ใช้เวลาเดินประมาณ 1 นาที`
  - heard: `นี่คือเส้นทางประยังวาฟสเตชนครับ ใช้เวลาเดินประมาณ 1 นาที`
- CER 0.279: `แนะนำร้านอาหารไทยชื่อ Thai Pepper อยู่โซน B ครับ`
  - heard: `แนะนำร้านอาหารไทยชื่อ ไตแพ้ปว่าอยู่โซน อีครับ`
- CER 0.273: `วันนี้มีกิจกรรมเวิร์กช็อปเวลา 14:30 ที่ลานกิจกรรมชั้น G ครับ`
  - heard: `วันนี้มีกิจกรรมเวิร์กช้อปเวลา 14 นาฬิกา 30 นาที ที่ล้านกิจกรรมฉันครับ`

### Kokoro-82M (en)
- CER 0.031: `Sephora is in Zone A on the ground floor.`
  - heard: `Sephora is in zone on the ground floor.`
- CER 0.025: `Hi, I'm Mukujo, the assistant for Grand Quartier. Ask me about directi`
  - heard: `Hi, I'm Myuk Yujo, the assistant for Grand Quartier. Ask me about directions, shops, or to`
- CER 0.0: `Beauty Hall is open every day from 10 AM to 10 PM.`
  - heard: `Beauty Hall is open every day from 10 a.m. to 10 p.m.`
