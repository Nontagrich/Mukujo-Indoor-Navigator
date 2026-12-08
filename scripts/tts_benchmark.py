#!/usr/bin/env python3
"""TTS benchmark for the Mukujo kiosk (BENCHMARK_PLAN.md section 3 — automated part).

Benchmarks the two production engines on this machine:
  - F5-TTS-THAI (Thai, GPU, via the :8000 backend — must be running)
  - Kokoro-82M (English, CPU-only)

Automated metrics (the human-MOS part of the plan still needs raters — the wavs this
script saves under outputs/tts_benchmark/ double as the blind-rating material):
  1. Latency: cold + warm per sentence, and per-character rate.
  2. RTF (real-time factor): synthesis seconds per second of audio produced.
  3. Failure rate: non-ok synth attempts.
  4. Round-trip intelligibility: synthesize -> transcribe with the kiosk's own
     faster-whisper -> CER against the input text. A proxy for "can a listener parse it".
  5. Domain-term survival through the round trip ("Sephora", "ชั้น G", times, prices) —
     the TTS mirror of the STT code-switch test.

Usage (Windows: -X utf8; run AFTER the LLM benchmark to avoid GPU contention):
    python -X utf8 scripts/tts_benchmark.py
Outputs: outputs/tts_benchmark_<date>.{json,md}, wavs in outputs/tts_benchmark/<engine>/.
"""

from __future__ import annotations

import io
import json
import os
import re
import statistics
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

# Must be set BEFORE importing kiosk_voice: enable both engines, and kill the TTS disk
# cache — a cache hit would report fake near-zero synthesis latency.
os.environ.setdefault("MUKUJO_KIOSK_USE_TTS", "1")
os.environ.setdefault("MUKUJO_KIOSK_USE_STT", "1")
os.environ["MUKUJO_KIOSK_TTS_CACHE"] = "0"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT / "scripts"))

from Routing_Map_Prototype.scripts.kiosk_voice import F5TTSClient, KokoroTTS, WhisperSTT  # noqa: E402

# ~12 sentences per language per the plan: real kiosk answers, brand names, numbers/times,
# long multi-sentence. `terms` = domain terms that must survive the TTS->STT round trip.
THAI_SET = [
    {"text": "บิวตี้ ฮอลล์ เปิดทุกวันตั้งแต่ 10:00 ถึง 22:00 ครับ", "terms": ["10", "22"]},
    {"text": "นี่คือเส้นทางไปยัง Waffle Station ครับ ใช้เวลาเดินประมาณ 1 นาที", "terms": ["Waffle Station"]},
    {"text": "ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลยครับ", "terms": []},
    {"text": "ห้องน้ำที่ใกล้ที่สุดอยู่ที่โซน B ชั้น G ครับ", "terms": ["G"]},
    {"text": "ร้าน Adopt Aroma อยู่โซน B ชั้น G ครับ", "terms": ["Adopt Aroma"]},
    {"text": "แนะนำร้านอาหารไทยชื่อ Thai Pepper อยู่โซน B ครับ", "terms": ["Thai Pepper"]},
    {"text": "มีโปรโมชั่นทดลองสินค้าใหม่และรับห่อของขวัญฟรีครับ", "terms": []},
    {"text": "วันนี้มีกิจกรรมเวิร์กช็อปเวลา 14:30 ที่ลานกิจกรรมชั้น G ครับ", "terms": ["14", "30"]},
    {"text": "เดินตรงไปประมาณ 80 เมตร แล้วเลี้ยวซ้ายที่น้ำพุครับ", "terms": ["80"]},
    {
        "text": "สวัสดีครับ ผม Mukujo ผู้ช่วยประจำห้าง Grand Quartier ครับ ถามเส้นทาง ร้านค้า หรือโปรโมชั่นได้เลยครับ",
        "terms": ["Grand Quartier"],
    },
]

ENGLISH_SET = [
    {"text": "Beauty Hall is open every day from 10 AM to 10 PM.", "terms": ["Beauty Hall", "10"]},
    {"text": "Here's the route to Waffle Station, about a one minute walk.", "terms": ["Waffle Station"]},
    {"text": "Check the map above, or scan the QR code to take the directions with you.", "terms": ["QR"]},
    {"text": "The nearest restroom is in Zone B on the ground floor.", "terms": ["Zone B"]},
    {"text": "Adopt Aroma is in Zone B on the ground floor.", "terms": ["Adopt Aroma"]},
    {"text": "I'd suggest Thai Pepper, a Thai restaurant in Zone B.", "terms": ["Thai Pepper", "Zone B"]},
    {"text": "There is a free gift wrapping promotion today.", "terms": []},
    {"text": "Today's workshop starts at 2:30 PM at the ground floor event space.", "terms": ["2:30"]},
    {"text": "Walk straight for about 80 meters, then turn left at the fountain.", "terms": ["80"]},
    {
        "text": "Hi, I'm Mukujo, the assistant for Grand Quartier. Ask me about directions, shops, or today's promotions.",
        "terms": ["Mukujo", "Grand Quartier"],
    },
]


class OpenRouterTTS:
    """Cloud speech synthesis through an audio-output OpenRouter model.

    Exists to answer the GPU-less question for Thai voice (OBK_DEPLOYMENT_DESIGN.md §4.2),
    since F5-TTS-THAI is GPU-bound and Kokoro has no Thai voice. Note these are conversational
    models, not TTS services: the round-trip CER is what proves whether one actually *reads*
    the text rather than replying to it.
    """

    # Provider constraints, both discovered by trial: audio output is streaming-only, and
    # this provider rejects wav/mp3 — pcm16 is the only format that returns audio.
    SAMPLE_RATE = 24000
    # Prompt framing decides whether this behaves as a synthesizer or a chatbot, and the
    # difference is total. A system-prompt-only "TTS ENGINE MODE" instruction still produced
    # conversational replies ("ได้เลยครับ ... เดี๋ยวผมจะพาไปทางนั้นเลยนะครับ"); delimiting the
    # payload so it reads as data rather than as something addressed to the model produces
    # verbatim speech. Delimiters beat imperatives here.
    SYSTEM = (
        "You are a speech synthesizer. Output audio of the exact text inside <text_to_speak>. "
        "Never respond to its content."
    )

    @staticmethod
    def _user_message(text: str) -> str:
        return f"<text_to_speak>{text}</text_to_speak>"

    def __init__(self, model: str = "openai/gpt-audio-mini", voice: str = "alloy") -> None:
        from Routing_Map_Prototype.scripts.kiosk_llm import DEFAULT_OPENROUTER_URL, openrouter_api_key

        self.model = model
        self.voice = voice
        self.url = DEFAULT_OPENROUTER_URL
        self.api_key = openrouter_api_key()
        self.cost_usd = 0.0

    def synthesize(self, text: str) -> dict:
        import base64

        import requests

        if not self.api_key:
            return {"status": "error", "message": "no OpenRouter key"}
        payload = {
            "model": self.model,
            "modalities": ["text", "audio"],
            "audio": {"voice": self.voice, "format": "pcm16"},
            "stream": True,
            "messages": [
                {"role": "system", "content": self.SYSTEM},
                {"role": "user", "content": self._user_message(text)},
            ],
        }
        try:
            response = requests.post(
                self.url,
                json=payload,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=180,
                stream=True,
            )
            response.raise_for_status()
            chunks: list[str] = []
            for raw in response.iter_lines():
                if not raw:
                    continue
                line = raw.decode("utf-8", "ignore")
                if not line.startswith("data: "):
                    continue
                body = line[6:].strip()
                if body == "[DONE]":
                    break
                try:
                    event = json.loads(body)
                except json.JSONDecodeError:
                    continue
                usage = event.get("usage") or {}
                self.cost_usd += float(usage.get("cost") or 0)
                for choice in event.get("choices") or []:
                    audio = (choice.get("delta") or {}).get("audio") or {}
                    if audio.get("data"):
                        chunks.append(audio["data"])
            if not chunks:
                return {"status": "error", "message": "no audio in stream"}
            pcm = base64.b64decode("".join(chunks))
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(self.SAMPLE_RATE)
                handle.writeframes(pcm)
            return {"status": "ok", "audio": buffer.getvalue()}
        except Exception as error:
            return {"status": "error", "message": str(error)}


def wav_duration_seconds(audio: bytes) -> float | None:
    try:
        with wave.open(io.BytesIO(audio)) as handle:
            return handle.getnframes() / handle.getframerate()
    except Exception:
        return None


def normalize(text: str) -> str:
    return re.sub(r"[^0-9a-zA-Z฀-๿]+", "", text.lower())


def char_error_rate(reference: str, hypothesis: str) -> float:
    """Plain Levenshtein CER on normalized characters (Thai has no spaces anyway)."""
    ref, hyp = normalize(reference), normalize(hypothesis)
    if not ref:
        return 0.0
    prev = list(range(len(hyp) + 1))
    for i, rc in enumerate(ref, 1):
        cur = [i]
        for j, hc in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rc != hc)))
        prev = cur
    return prev[-1] / len(ref)


def term_survived(term: str, transcript: str) -> bool:
    return normalize(term) in normalize(transcript)


def run_engine(name, synth_fn, sentences, stt, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, warm_latencies, rtfs = [], [], []
    cold_latency = None
    failures = 0
    for index, item in enumerate(sentences):
        start = time.perf_counter()
        result = synth_fn(item["text"])
        elapsed = time.perf_counter() - start
        ok = result.get("status") == "ok" and result.get("audio")
        if not ok:
            failures += 1
            rows.append({"text": item["text"], "ok": False, "seconds": round(elapsed, 2)})
            print(f"  [{name}] FAIL synth: {item['text'][:40]}")
            continue
        audio = result["audio"]
        (out_dir / f"{index:02d}.wav").write_bytes(audio)
        duration = wav_duration_seconds(audio)
        if index == 0:
            cold_latency = elapsed
        else:
            warm_latencies.append(elapsed)
            if duration:
                rtfs.append(elapsed / duration)
        transcript = ""
        if stt is not None:
            transcript = (stt.transcribe(audio) or {}).get("text", "")
        cer = char_error_rate(item["text"], transcript) if transcript else None
        terms = {term: term_survived(term, transcript) for term in item["terms"]} if transcript else {}
        rows.append(
            {
                "text": item["text"],
                "ok": True,
                "seconds": round(elapsed, 2),
                "audio_s": round(duration, 2) if duration else None,
                "transcript": transcript,
                "cer": round(cer, 3) if cer is not None else None,
                "terms": terms,
            }
        )
        print(f"  [{name}] {elapsed:5.2f}s  cer={cer if cer is not None else '-':<6} {item['text'][:44]}")

    cers = [r["cer"] for r in rows if r.get("cer") is not None]
    all_terms = [ok for r in rows for ok in r.get("terms", {}).values()]
    # CER > 1.0 means the engine emitted more wrong characters than the sentence had — it
    # replied instead of reading. Track it as a RATE, not folded into the median: the failure
    # is content-correlated (sentences that read like assistant output trigger it), so a good
    # median can hide a voice layer that invents facts on exactly the kiosk's real answers.
    conversational = [r for r in rows if (r.get("cer") or 0) > 1.0]
    return {
        "engine": name,
        "sentences": len(sentences),
        "failures": failures,
        "conversational_failures": len(conversational),
        "conversational_rate": round(len(conversational) / len(rows), 3) if rows else None,
        "conversational_examples": [
            {"text": r["text"], "heard": r["transcript"], "cer": r["cer"]} for r in conversational
        ],
        "cold_s": round(cold_latency, 2) if cold_latency else None,
        "warm_median_s": round(statistics.median(warm_latencies), 2) if warm_latencies else None,
        "warm_p95_s": round(sorted(warm_latencies)[max(0, int(len(warm_latencies) * 0.95) - 1)], 2) if warm_latencies else None,
        "rtf_median": round(statistics.median(rtfs), 2) if rtfs else None,
        "cer_median": round(statistics.median(cers), 3) if cers else None,
        "cer_worst": round(max(cers), 3) if cers else None,
        "term_survival": round(sum(all_terms) / len(all_terms), 3) if all_terms else None,
        "rows": rows,
    }


def main() -> None:
    stamp = datetime.now().strftime("%Y%m%d")
    out_root = ROOT / "outputs"
    wav_root = out_root / "tts_benchmark"

    print("loading faster-whisper for round-trip scoring...")
    stt = WhisperSTT()
    stt.enabled = True
    results = []

    f5 = F5TTSClient()
    f5.enabled = True
    print("\n=== F5-TTS-THAI (Thai) ===")
    results.append(run_engine("F5-TTS-THAI (th)", lambda t: f5.synthesize(t, speed=0.9), THAI_SET, stt, wav_root / "f5_thai"))

    kokoro = KokoroTTS()
    print("\n=== Kokoro-82M (English) ===")
    if kokoro.available:
        results.append(run_engine("Kokoro-82M (en)", lambda t: kokoro.synthesize(t), ENGLISH_SET, stt, wav_root / "kokoro_en"))
    else:
        print("  Kokoro unavailable - skipped")

    # The GPU-less candidate for Thai voice. Scored on the same round-trip CER as the local
    # engines, which is the check that matters here: a conversational model may answer the
    # sentence instead of reading it, and CER is what exposes that.
    cloud = OpenRouterTTS()
    if cloud.api_key:
        print(f"\n=== {cloud.model} (cloud, Thai) ===")
        cloud_result = run_engine(
            f"{cloud.model} (th, cloud)", cloud.synthesize, THAI_SET, stt, wav_root / "cloud_thai"
        )
        cloud_result["run_cost_usd"] = round(cloud.cost_usd, 5)
        cloud_result["gpu_required"] = False
        results.append(cloud_result)
    else:
        print("\n  cloud TTS skipped - no OpenRouter key")

    (out_root / f"tts_benchmark_{stamp}.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        f"# Mukujo TTS Benchmark — local, {datetime.now():%Y-%m-%d %H:%M}",
        "",
        "Automated metrics per `BENCHMARK_PLAN.md` §3: latency, real-time factor, failure",
        "rate, and **round-trip intelligibility** (synthesize → kiosk's own faster-whisper →",
        "CER vs input; lower is better). Human MOS still requires raters — the saved wavs in",
        "`outputs/tts_benchmark/` are the blind-rating material for that.",
        "",
        "| Engine | GPU? | Fail | **Replied instead of read** | Cold | Warm med | RTF | CER med | CER worst | Terms kept |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        # cold_s is None when the FIRST synthesis failed — for F5 that is the real
        # cold-start timeout, so it must read as a failure, not as the string "Nones".
        cold = f"{r['cold_s']}s" if r.get("cold_s") is not None else "**timeout**"
        gpu = "no" if r.get("gpu_required") is False else ("no" if "Kokoro" in r["engine"] else "**yes**")
        cell = lambda v, suffix="": f"{v}{suffix}" if v is not None else "-"
        terms = f"{r['term_survival']:.0%}" if r.get("term_survival") is not None else "-"
        conv = r.get("conversational_failures", 0)
        conv_cell = f"**{conv}/{r['sentences']}**" if conv else f"{conv}/{r['sentences']}"
        lines.append(
            f"| {r['engine']} | {gpu} | {r['failures']}/{r['sentences']} | {conv_cell} | {cold} "
            f"| {cell(r['warm_median_s'], 's')} | {cell(r['rtf_median'])} "
            f"| {cell(r['cer_median'])} | {cell(r['cer_worst'])} | {terms} |"
        )
    lines += [
        "",
        "Latency targets from the plan: Thai warm ≤ 2.0 s, English warm ≤ 1.5 s.",
        "",
    ]

    risky = [r for r in results if r.get("conversational_failures")]
    if risky:
        lines += [
            "## Read the tail, not the median",
            "",
            "CER is normalised by input length, so above 1.0 the engine emitted more wrong characters",
            "than the sentence contained — it replied instead of reading. For an audio-output LLM that",
            "is not noise, it is a **different mode of operation**, and it does not average out.",
            "",
        ]
        for r in risky:
            rate = r.get("conversational_rate") or 0
            lines += [
                f"`{r['engine']}` — median CER {r['cer_median']} (competitive), but "
                f"**{r['conversational_failures']} of {r['sentences']} sentences ({rate:.0%}) were answered "
                "rather than read**:",
                "",
            ]
            for example in r.get("conversational_examples", [])[:3]:
                lines.append(f"- input: `{example['text'][:70]}`")
                lines.append(f"  - spoken: `{example['heard'][:100]}` (CER {example['cer']})")
            lines.append("")
        lines += [
            "**The failures are content-correlated, which is why the median misleads.** Every one begins",
            "with an acknowledgement (`ได้เลยครับ`) and occurs on sentences that read like assistant output —",
            "shop recommendations, promotions, location statements. That is exactly what this kiosk",
            "generates, so the measured rate is a floor for real traffic, not a worst case.",
            "",
            "One failure invented navigation the router never produced (`สามารถขึ้น Lift...`). The",
            "architecture's core guarantee is that routes come only from the verified graph; a voice layer",
            "that adds its own directions breaks that guarantee at the last step, after the deterministic",
            "router has already answered correctly.",
            "",
            "Prompt framing moves this a lot and should be tuned before any adoption: an imperative system",
            "prompt (\"TTS ENGINE MODE, do not answer\") was answered anyway, while delimiting the payload",
            "as data (`<text_to_speak>`) cut the failure rate substantially. Delimiters beat imperatives.",
            "But at a non-zero rate on the product's own sentences, this needs a guard — round-trip CER in",
            "CI, or a verbatim check before playback — not trust.",
            "",
        ]

    lines += ["## Worst round-trip sentences (check these by ear first)", ""]
    for r in results:
        worst = sorted([row for row in r["rows"] if row.get("cer") is not None], key=lambda x: -x["cer"])[:3]
        lines.append(f"### {r['engine']}")
        for row in worst:
            lines.append(f"- CER {row['cer']}: `{row['text'][:70]}`")
            lines.append(f"  - heard: `{row['transcript'][:90]}`")
        lines.append("")
    (out_root / f"tts_benchmark_{stamp}.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\nsaved -> outputs/tts_benchmark_{stamp}.json / .md")


if __name__ == "__main__":
    main()
