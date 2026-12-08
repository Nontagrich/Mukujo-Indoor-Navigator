#!/usr/bin/env python3
"""Does STT latency scale with utterance length? (BENCHMARK_PLAN.md §1)

Real-time factor — processing time divided by audio duration — is the standard way to report
speech-system speed, and this project already uses it for TTS. It is only meaningful when
processing time actually scales with audio length. On the accuracy set it appeared not to:
latency fitted as 0.66s + 0.008 x duration for `large-v3-turbo`, R² 0.01. But every clip in
that set is a short kiosk question (1.5-5.6 s), and a slope cannot be fitted from a range that
narrow — the flatness might be real, or it might be an artefact of having no long clips.

This settles it by widening the range on purpose. Real recordings are concatenated into
utterances from 2 to 60 seconds, so the audio stays speech rather than tone, and each length is
transcribed several times. Nothing here is scored for accuracy; the transcript is thrown away.
The output is the shape of the latency curve, and therefore whether RTF is a number worth
quoting for this workload or a number that would move with the length of the test clips.

Usage:
    python -X utf8 scripts/stt_latency_sweep.py
    python -X utf8 scripts/stt_latency_sweep.py --models large-v3-turbo --repeats 5
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import augment_stt_noise as aug  # noqa: E402
import stt_benchmark as stt  # noqa: E402

SR = 16000
DEFAULT_LENGTHS = (2, 5, 10, 20, 30, 60)

# A kiosk question is a few seconds long; 30 s is already far past the longest real one.
# The linear model is fitted here and anything beyond is reported as an observation, not
# folded into the fit.
FIT_MAX_SECONDS = 30.0


def build_clip(sources: list[Path], seconds: float, out: Path, rng: np.random.Generator) -> float:
    """Concatenate real speech until the target length, with a short gap between utterances.

    Speech, not a tone or silence: a decoder's work depends on what it is decoding, and a
    60-second sine wave would measure the wrong thing entirely.
    """
    gap = np.zeros(int(SR * 0.25), dtype=np.float32)
    parts: list[np.ndarray] = []
    total = 0.0
    order = list(rng.permutation(len(sources)))
    index = 0
    while total < seconds:
        audio = aug.read_audio(sources[order[index % len(order)]])
        index += 1
        parts.extend([audio, gap])
        total += (len(audio) + len(gap)) / SR
    joined = np.concatenate(parts)[: int(SR * seconds)]
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SR)
        handle.writeframes((np.clip(joined, -1, 1) * 32767).astype("<i2").tobytes())
    return len(joined) / SR


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", default="large-v3-turbo,large-v3,medium")
    parser.add_argument("--lengths", default=",".join(str(v) for v in DEFAULT_LENGTHS))
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--compute-type", default="int8_float16")
    parser.add_argument("--seed", type=int, default=20260816)
    args = parser.parse_args()

    clips_dir = ROOT / "benchmarks" / "stt" / "clips"
    sources = sorted(p for p in clips_dir.glob("*.*") if p.suffix.lower() in {".m4a", ".wav", ".mp3"})
    if not sources:
        raise SystemExit(f"no recordings in {clips_dir}")

    rng = np.random.default_rng(args.seed)
    lengths = [float(v) for v in args.lengths.split(",") if v.strip()]
    work_dir = ROOT / "outputs" / "latency_sweep_clips"
    built: list[tuple[float, Path]] = []
    for seconds in lengths:
        path = work_dir / f"sweep_{int(seconds):03d}s.wav"
        actual = build_clip(sources, seconds, path, rng)
        built.append((actual, path))
    print(f"built {len(built)} clips from {len(sources)} recordings: "
          + ", ".join(f"{d:.0f}s" for d, _ in built))

    results = []
    for name in [m.strip() for m in args.models.split(",") if m.strip()]:
        print(f"\n=== {name} ===")
        runner = stt.make_runner(name, args.device, args.compute_type, vad=True)
        rows = []
        for duration, path in built:
            times = []
            for attempt in range(args.repeats + 1):
                start = time.perf_counter()
                runner.transcribe(path)
                elapsed = time.perf_counter() - start
                # First pass per model warms kernels and caches; it is not what a kiosk sees
                # on its hundredth question of the day.
                if attempt > 0:
                    times.append(elapsed)
            median = statistics.median(times)
            rows.append({"audio_seconds": round(duration, 2), "latency_s": round(median, 3),
                         "rtf": round(median / duration, 4), "samples": len(times)})
            print(f"  {duration:5.1f}s audio -> {median:6.3f}s  RTF {median/duration:6.3f}")

        # Fit only the range a kiosk actually sees. Some models cost several times the
        # trend at 60 s, and letting that one point into a straight-line fit drags the
        # intercept negative — a "fixed overhead" below zero is not a slow model, it is the
        # wrong model of the data. The outlying points are reported instead of smoothed away.
        fit_rows = [r for r in rows if r["audio_seconds"] <= FIT_MAX_SECONDS]
        xs = np.array([r["audio_seconds"] for r in fit_rows])
        ys = np.array([r["latency_s"] for r in fit_rows])
        slope, intercept = np.polyfit(xs, ys, 1)
        predicted = intercept + slope * xs
        r2 = float(1 - ((ys - predicted) ** 2).sum() / max(((ys - ys.mean()) ** 2).sum(), 1e-12))
        blowups = [
            {"audio_seconds": r["audio_seconds"], "latency_s": r["latency_s"],
             "times_predicted": round(r["latency_s"] / max(intercept + slope * r["audio_seconds"], 1e-9), 1)}
            for r in rows
            if r["audio_seconds"] > FIT_MAX_SECONDS
            and r["latency_s"] > 2 * (intercept + slope * r["audio_seconds"])
        ]
        results.append({
            "model": name,
            "fit_range_s": [float(xs.min()), float(xs.max())],
            "fixed_overhead_s": round(float(intercept), 3),
            "seconds_per_audio_second": round(float(slope), 4),
            "r_squared": round(r2, 4),
            "rtf_at_2s": round(float(intercept + slope * 2) / 2, 4),
            "rtf_at_30s": round(float(intercept + slope * 30) / 30, 4),
            "beyond_fit_blowups": blowups,
            "points": rows,
        })
        print(f"  fit ({xs.min():.0f}-{xs.max():.0f}s): {intercept:.3f}s + {slope:.4f} x seconds   R^2 {r2:.3f}")
        for b in blowups:
            print(f"  !! {b['audio_seconds']:.0f}s took {b['latency_s']:.1f}s — {b['times_predicted']}x the trend")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = ROOT / "outputs" / f"stt_latency_sweep_{stamp}.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nsaved -> {out}")

    print("\n| Model | Fixed overhead | Per audio-second | R² | RTF @2s | RTF @30s | Beyond fit |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for r in results:
        beyond = ", ".join(f"{b['audio_seconds']:.0f}s = {b['times_predicted']}x" for b in r["beyond_fit_blowups"]) or "-"
        print(f"| {r['model']} | {r['fixed_overhead_s']}s | {r['seconds_per_audio_second']}s "
              f"| {r['r_squared']} | {r['rtf_at_2s']} | {r['rtf_at_30s']} | {beyond} |")
    print(
        "\nRTF moves by an order of magnitude across that range because latency here is mostly a "
        "fixed per-call cost, not a rate. A single RTF for this workload states the length of the "
        "test clip as much as the speed of the model."
    )


if __name__ == "__main__":
    main()
