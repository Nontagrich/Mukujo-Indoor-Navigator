#!/usr/bin/env python3
"""Derive noisy copies of the STT clips at controlled SNR (BENCHMARK_PLAN.md §1).

A mall is not a quiet room. A WER measured only on clean recordings answers "can this model
transcribe Thai?" when the question is "can this model transcribe Thai *at a kiosk in a
shopping mall*". Mixing at a stated SNR turns that into a number instead of an opinion, and
because the mix is computed rather than eyeballed, the same 15 dB means the same thing for
every clip and every model.

SNR is measured against *active speech*, not the whole file. Half of a short question is
silence; including it inflates the measured signal power and quietly makes every clip
noisier than the label claims.

Usage:
    python -X utf8 scripts/augment_stt_noise.py --noise path/to/mall_ambience.wav
    python -X utf8 scripts/augment_stt_noise.py --noise synthetic --snr 15,5

Reads and rewrites benchmarks/stt/manifest.jsonl: existing noisy lines for the same clip and
SNR are replaced, everything else is left alone.
"""

from __future__ import annotations

import argparse
import json
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent

MANIFEST = ROOT / "benchmarks" / "stt" / "manifest.jsonl"
NOISY_DIRNAME = "clips/noisy"
SAMPLE_RATE = 16000

# 15 dB is a normal mall concourse; 5 dB is a busy weekend near a food court, where a human
# still understands the question but has to attend to it. Below that the reference transcript
# stops being a fair target — the words are no longer reliably there to hear.
DEFAULT_SNR_DB = (15.0, 5.0)


def read_audio(path: Path) -> np.ndarray:
    """Mono float32 at 16 kHz, from any container the kiosk might see. PyAV ships with
    faster-whisper, which the benchmark already depends on, so no ffmpeg binary is needed."""
    from faster_whisper.audio import decode_audio

    return decode_audio(str(path), sampling_rate=SAMPLE_RATE).astype(np.float32)


def write_wav(path: Path, audio: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(audio, -1.0, 1.0)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes((clipped * 32767).astype("<i2").tobytes())


def active_rms(audio: np.ndarray, frame_ms: int = 20, floor_db: float = 30.0) -> float:
    """RMS over frames within `floor_db` of the loudest frame — i.e. the speech, not the
    pauses around it."""
    frame = max(1, int(SAMPLE_RATE * frame_ms / 1000))
    usable = len(audio) - (len(audio) % frame)
    if usable < frame:
        return float(np.sqrt(np.mean(audio**2))) or 1e-9
    frames = audio[:usable].reshape(-1, frame)
    power = np.mean(frames**2, axis=1)
    peak = power.max()
    if peak <= 0:
        return 1e-9
    keep = power >= peak * (10 ** (-floor_db / 10))
    return float(np.sqrt(power[keep].mean())) or 1e-9


def synthetic_babble(length: int, rng: np.random.Generator) -> np.ndarray:
    """Stand-in ambience: pink-ish noise with slow level drift, which is what a concourse
    sounds like spectrally. It is NOT a mall recording, and the manifest says so — a number
    measured against synthetic noise must never be reported as if it were measured in situ.
    """
    white = rng.standard_normal(length).astype(np.float32)
    spectrum = np.fft.rfft(white)
    frequencies = np.fft.rfftfreq(length, 1 / SAMPLE_RATE)
    shaping = 1.0 / np.sqrt(np.maximum(frequencies, 20.0))
    pink = np.fft.irfft(spectrum * shaping, n=length).astype(np.float32)
    drift = 1.0 + 0.3 * np.sin(np.linspace(0, 6.0, length, dtype=np.float32))
    pink *= drift
    peak = np.max(np.abs(pink)) or 1.0
    return pink / peak


def noise_segment(noise: np.ndarray, length: int, rng: np.random.Generator) -> np.ndarray:
    """A random slice of the ambience, tiled if the source is shorter than the clip. Random
    offsets stop every clip from being mixed with the same two seconds of noise, which would
    make the whole noisy bucket one sample rather than N."""
    if len(noise) == 0:
        return np.zeros(length, dtype=np.float32)
    if len(noise) < length:
        noise = np.tile(noise, int(np.ceil(length / len(noise))))
    start = int(rng.integers(0, max(1, len(noise) - length + 1)))
    return noise[start : start + length]


def mix_at_snr(speech: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    speech_rms = active_rms(speech)
    noise_rms = float(np.sqrt(np.mean(noise**2))) or 1e-9
    target_noise_rms = speech_rms / (10 ** (snr_db / 20))
    mixed = speech + noise * (target_noise_rms / noise_rms)
    # Normalise only when the mix would clip: rescaling every file would change the level
    # the model sees for reasons unrelated to the SNR being tested.
    peak = float(np.max(np.abs(mixed)))
    return mixed / peak * 0.99 if peak > 0.99 else mixed


def resolve(file_field: str, manifest_path: Path) -> Path | None:
    """Same stem-matching rule as the benchmark's loader: the manifest names clips `.wav`,
    but a phone records `.m4a` and PyAV decodes either. Requiring the extension would mean
    converting sixty files by hand, or renaming them so the name lies about the contents."""
    clip = Path(file_field)
    bases = [Path(".")] if clip.is_absolute() else [manifest_path.parent, REPO_ROOT]
    for base in bases:
        candidate = base / clip
        if candidate.exists():
            return candidate
        matches = sorted(p for p in candidate.parent.glob(f"{candidate.stem}.*") if p.is_file())
        if matches:
            return matches[0]
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument(
        "--noise",
        default="synthetic",
        help="path to a mall-ambience recording, or 'synthetic' for shaped noise",
    )
    parser.add_argument("--snr", default=",".join(str(v) for v in DEFAULT_SNR_DB), help="comma list, dB")
    parser.add_argument("--buckets", default="thai,english,code_switch,fragment",
                        help="which clean buckets to derive noisy copies from")
    parser.add_argument("--seed", type=int, default=20260816)
    args = parser.parse_args()

    manifest_path = args.manifest
    if not manifest_path.exists():
        raise SystemExit(f"no manifest at {manifest_path} — run scripts/build_stt_manifest.py first")

    entries = [json.loads(line) for line in manifest_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    clean = [e for e in entries if e.get("bucket") in {b.strip() for b in args.buckets.split(",")}]
    snrs = [float(v) for v in args.snr.split(",") if v.strip()]
    rng = np.random.default_rng(args.seed)

    if args.noise == "synthetic":
        noise_label = "synthetic_pink_babble"
        noise = None
    else:
        noise_path = Path(args.noise)
        if not noise_path.exists():
            raise SystemExit(f"noise file not found: {noise_path}")
        noise_label = noise_path.name
        noise = read_audio(noise_path)

    produced: list[dict] = []
    missing = 0
    for entry in clean:
        source = resolve(entry["file"], manifest_path)
        if source is None:
            missing += 1
            continue
        speech = read_audio(source)
        for snr_db in snrs:
            ambience = synthetic_babble(len(speech), rng) if noise is None else noise_segment(noise, len(speech), rng)
            mixed = mix_at_snr(speech, ambience, snr_db)
            out_name = f"{Path(entry['file']).stem}_snr{int(snr_db)}.wav"
            out_path = manifest_path.parent / NOISY_DIRNAME / out_name
            write_wav(out_path, mixed)
            row = {key: value for key, value in entry.items() if key not in ("file", "bucket")}
            produced.append(
                {
                    "file": f"{NOISY_DIRNAME}/{out_name}",
                    "bucket": "noisy",
                    **row,
                    "snr_db": snr_db,
                    "noise_source": noise_label,
                    "derived_from": entry["file"],
                }
            )

    derived_files = {row["file"] for row in produced}
    kept = [e for e in entries if e.get("file") not in derived_files]
    lines = [json.dumps(row, ensure_ascii=False) for row in [*kept, *produced]]
    manifest_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"noise: {noise_label}")
    print(f"clean clips found: {len(clean) - missing} of {len(clean)} (missing recordings: {missing})")
    print(f"noisy clips written: {len(produced)} at SNR {snrs}")
    print(f"manifest -> {manifest_path} ({len(lines)} lines)")
    if missing:
        print("record the remaining clips (benchmarks/stt/recording_sheet.md), then re-run this")


if __name__ == "__main__":
    main()
