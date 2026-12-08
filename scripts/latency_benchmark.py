#!/usr/bin/env python3
"""End-to-end latency benchmark for the Mukujo kiosk (ASSISTANT_UPGRADE_PLAN.md Phase F).

Measures the real HTTP paths a visitor hits: canned answers, LLM-grounded answers (th/en),
TTS cold vs cached (F5 Thai + Kokoro English), and STT — then prints a summary table.
Run with the kiosk server (and F5 backend) up:
    python -X utf8 scripts/latency_benchmark.py
"""

from __future__ import annotations

import statistics
import time

import requests

BASE = "http://127.0.0.1:8765"


def timed(fn, repeat: int = 3) -> list[float]:
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        fn()
        times.append(time.perf_counter() - start)
    return times


def ask(text: str, language: str = "th") -> dict:
    response = requests.post(f"{BASE}/api/ask", json={"text": text, "language": language}, timeout=120)
    response.raise_for_status()
    return response.json()


def tts(text: str, language: str = "th") -> bytes:
    response = requests.post(f"{BASE}/api/tts", json={"text": text, "language": language}, timeout=120)
    response.raise_for_status()
    return response.content


def main() -> None:
    health = requests.get(f"{BASE}/api/health", timeout=10).json()
    print(f"model={health['llm_model']} stt={health['stt_enabled']} "
          f"tts={health['tts_enabled']} tts_en={health.get('tts_english_enabled')}\n")

    rows: list[tuple[str, float]] = []

    # Warm up the LLM so measurements below reflect steady-state kiosk use.
    ask("Beauty Hall เปิดกี่โมง")

    rows.append(("ask canned th (สวัสดีครับ)", statistics.median(timed(lambda: ask("สวัสดีครับ")))))
    rows.append(("ask canned en (hello)", statistics.median(timed(lambda: ask("hello", "en")))))
    rows.append(("ask venue info th (ห้างเปิดกี่โมง)", statistics.median(timed(lambda: ask("ห้างเปิดกี่โมง")))))
    rows.append(("ask LLM th (Beauty Hall เปิดกี่โมง)", statistics.median(timed(lambda: ask("Beauty Hall เปิดกี่โมง")))))
    rows.append(("ask LLM en (what time...Beauty Hall)", statistics.median(timed(lambda: ask("what time does Beauty Hall open?", "en")))))
    rows.append(("ask LLM route th (พาไป Sephora)", statistics.median(timed(lambda: ask("พาไป Sephora")))))

    stamp = str(time.time_ns())  # unique text defeats the cache -> true cold synth
    cold_th = timed(lambda: tts(f"ทดสอบเสียงครั้งที่ {stamp}"), repeat=1)[0]
    rows.append(("tts th cold (F5, new text)", cold_th))
    rows.append(("tts th cached (same text)", statistics.median(timed(lambda: tts(f"ทดสอบเสียงครั้งที่ {stamp}")))))
    cold_en = timed(lambda: tts(f"english voice test number {stamp}", "en"), repeat=1)[0]
    rows.append(("tts en cold (Kokoro, new text)", cold_en))
    rows.append(("tts en cached (same text)", statistics.median(timed(lambda: tts(f"english voice test number {stamp}", "en")))))

    # STT: feed a freshly synthesized Thai wav back in (no microphone needed).
    wav = tts("สวัสดีครับ ยินดีต้อนรับครับ")
    start = time.perf_counter()
    stt = requests.post(f"{BASE}/api/stt", params={"language": "auto"},
                        files={"audio": ("clip.wav", wav, "audio/wav")}, timeout=120).json()
    stt_s = time.perf_counter() - start
    rows.append((f"stt (auto-detect, heard: {stt.get('text', '')[:24]!r})", stt_s))

    print(f"{'path':<48} median")
    print("-" * 60)
    for label, seconds in rows:
        print(f"{label:<48} {seconds:6.2f}s")

    canned = rows[0][1] + rows[7][1]
    grounded = rows[3][1] + rows[6][1]
    print("-" * 60)
    print(f"voice-to-voice estimate, canned path:   stt {stt_s:.2f} + ask {rows[0][1]:.2f} + tts {rows[7][1]:.2f} = {stt_s + canned:.2f}s")
    print(f"voice-to-voice estimate, grounded path: stt {stt_s:.2f} + ask {rows[3][1]:.2f} + tts(first) ~{cold_th:.2f} = {stt_s + rows[3][1] + cold_th:.2f}s")


if __name__ == "__main__":
    main()
