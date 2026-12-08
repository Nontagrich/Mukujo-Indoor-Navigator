#!/usr/bin/env python3
"""Bilingual STT benchmark (BENCHMARK_PLAN.md §1).

Scores candidate speech-to-text models on the things the kiosk actually depends on:
language auto-detection (drives answer language + TTS voice), per-language WER
(Thai AND English must both pass), code-switched domain-term survival (does search_poi
still find the shop?), latency, and VRAM.

Usage (run with -X utf8 on Windows; stop the kiosk + F5-TTS first for clean numbers):
    python -X utf8 scripts/stt_benchmark.py --models large-v3-turbo
    python -X utf8 scripts/stt_benchmark.py --models large-v3-turbo,large-v3,medium
    python -X utf8 scripts/stt_benchmark.py --models typhoon-whisper-large-v3   (needs torch+transformers)

Results -> outputs/stt_benchmark_<timestamp>.json + .md
Clip set + ground truth -> benchmarks/stt/manifest.jsonl (see benchmarks/stt/README.md)
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import jiwer
import requests
from pythainlp.tokenize import word_tokenize

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent
sys.path.insert(0, str(REPO_ROOT))

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api  # noqa: E402

DEFAULT_MANIFEST = ROOT / "benchmarks" / "stt" / "manifest.jsonl"

# Candidate registry. faster-whisper names are passed straight to WhisperModel;
# transformers entries need torch + transformers installed (skipped with a warning if not).
CANDIDATES: dict[str, dict[str, str]] = {
    "large-v3-turbo": {"engine": "faster-whisper", "model": "large-v3-turbo"},
    "large-v3": {"engine": "faster-whisper", "model": "large-v3"},
    "large-v2": {"engine": "faster-whisper", "model": "large-v2"},
    "medium": {"engine": "faster-whisper", "model": "medium"},
    # The small end of the family. A kiosk answers one visitor at a time, so if a 39M model
    # cleared the bilingual gate it would be the right pick and the GPU could go; measuring
    # them is how that stays a finding rather than an assumption.
    "small": {"engine": "faster-whisper", "model": "small"},
    "base": {"engine": "faster-whisper", "model": "base"},
    "tiny": {"engine": "faster-whisper", "model": "tiny"},
    # English-only by construction, so it cannot serve a bilingual kiosk. Registered because
    # "distil is faster" comes up every time, and the answer is a measurement, not an opinion.
    "distil-large-v3": {"engine": "faster-whisper", "model": "distil-large-v3"},
    "typhoon-whisper-large-v3": {"engine": "transformers", "model": "typhoon-ai/typhoon-whisper-large-v3"},
    "biodatlab-whisper-th": {"engine": "transformers", "model": "biodatlab/whisper-th-large-v3-combined"},
    # Cloud candidates — the GPU-less deployment path (OBK_DEPLOYMENT_DESIGN.md). Audio-capable
    # models only, capped at $5.00/1M output tokens like the LLM benchmark.
    "cloud-gemini-2.5-flash-lite": {"engine": "openrouter", "model": "google/gemini-2.5-flash-lite"},
    "cloud-voxtral-small-24b": {"engine": "openrouter", "model": "mistralai/voxtral-small-24b-2507"},
    "cloud-mimo-v2.5": {"engine": "openrouter", "model": "xiaomi/mimo-v2.5"},
    "cloud-gpt-audio-mini": {"engine": "openrouter", "model": "openai/gpt-audio-mini"},
}

# Standalone Arabic digits -> Thai number words, so "3 นาที" == "สามนาที" after
# normalization instead of counting as a model error either way.
THAI_DIGITS = {"0": "ศูนย์", "1": "หนึ่ง", "2": "สอง", "3": "สาม", "4": "สี่", "5": "ห้า", "6": "หก", "7": "เจ็ด", "8": "แปด", "9": "เก้า"}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "").lower()
    text = re.sub(r"[^\w\sก-๙]", " ", text)
    # `[0-9]`, not `\d`: Python's `\d` matches every Unicode decimal digit, so a model that
    # hallucinates a Khmer or Devanagari numeral used to crash the whole run on a KeyError
    # here — which is how `small` was lost from an otherwise finished six-model run. Foreign
    # numerals are garbage output and should be scored as such, not translated.
    text = re.sub(r"(?<![0-9])([0-9])(?![0-9])", lambda m: THAI_DIGITS[m.group(1)], text)
    return re.sub(r"\s+", " ", text).strip()


# Thai spellings of Latin letter names. The venue's floors and transit lines are written with
# Latin letters ("ชั้น G", "MRT"), and a model that hears them correctly may write either the
# letter or its Thai name — "ชั้นจี" is a correct transcription of "ชั้น G", not a mistake.
# Without this the scorer marks a right answer wrong, which is the same class of defect as
# grading an English 12-hour clock against a 24-hour payload.
THAI_LETTER_NAMES = {
    "เอ": "a", "บี": "b", "ซี": "c", "ดี": "d", "อี": "e", "เอฟ": "f", "จี": "g",
    "เอช": "h", "ไอ": "i", "เจ": "j", "เค": "k", "แอล": "l", "เอ็ม": "m", "เอ็น": "n",
    "โอ": "o", "พี": "p", "คิว": "q", "อาร์": "r", "เอส": "s", "ที": "t", "ยู": "u",
    "วี": "v", "ดับเบิลยู": "w", "เอ็กซ์": "x", "วาย": "y", "แซด": "z",
}


def tokens(text: str) -> str:
    """Space-joined tokens for jiwer. newmm handles Thai segmentation and passes Latin
    words through whole, so one tokenizer covers all three buckets consistently.

    Letter-name mapping is applied per token, after segmentation, on purpose: "ชั้นจี" splits
    to ["ชั้น", "จี"] and the "จี" maps to "g", while "จีน" (China) stays one token and is left
    alone. Doing the same substitution on the raw string would corrupt real Thai words.
    """
    out = []
    for token in word_tokenize(normalize(text), engine="newmm"):
        token = token.strip()
        if token:
            out.append(THAI_LETTER_NAMES.get(token, token))
    return " ".join(out)


def gpu_used_mib() -> int | None:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
        )
        return int(out.stdout.strip().splitlines()[0])
    except Exception:
        return None


def resolve_clip(file_field: str, manifest_dir: Path) -> Path | None:
    """Locate a clip, ignoring the container it was recorded in.

    The manifest names every clip `.wav` because that is what to aim for, but a phone records
    `.m4a` and a browser records `.webm`, and PyAV decodes all of them. Insisting on the
    extension would mean converting sixty files by hand for no measurement benefit, and the
    likely shortcut — renaming an .m4a to .wav — produces a file whose name lies about its
    contents. So match on the stem and take whatever container is actually there.
    """
    clip = Path(file_field)
    bases = [Path(".")] if clip.is_absolute() else [manifest_dir, REPO_ROOT]
    for base in bases:
        candidate = base / clip
        if candidate.exists():
            return candidate
        matches = sorted(p for p in candidate.parent.glob(f"{candidate.stem}.*") if p.is_file())
        if matches:
            return matches[0]
    return None


def load_manifest(path: Path) -> list[dict]:
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        entry = json.loads(line)
        clip = resolve_clip(entry["file"], path.parent)
        if clip is None:
            print(f"  !! missing clip, skipped: {entry['file']}")
            continue
        entry["path"] = clip
        entries.append(entry)
    return entries


class FasterWhisperRunner:
    """Must call transcribe() the way the kiosk does, or the number is about a configuration
    nobody runs.

    `kiosk_voice.WhisperSTT` passes `vad_filter=True` with a 500 ms silence window. Leaving it
    out of the benchmark was worth 23.0 WER on one two-word clip: fed a stretch of noise with
    no speech in it, Whisper invents, and what it invents comes from its training data — one
    clip of "ที่จอดรถ" came back as "Hãy subscribe cho kênh La La School". Voice-activity
    detection removes the non-speech region before the model can narrate it.

    `--no-vad` exists to measure that gap rather than assert it.
    """

    def __init__(self, model_name: str, device: str, compute_type: str, *, vad: bool = True):
        from faster_whisper import WhisperModel

        self.model = WhisperModel(model_name, device=device, compute_type=compute_type)
        self.vad = vad

    def transcribe(self, path: Path) -> tuple[str, str | None]:
        segments, info = self.model.transcribe(
            str(path),
            language=None,
            beam_size=5,
            vad_filter=self.vad,
            vad_parameters={"min_silence_duration_ms": 500} if self.vad else None,
        )
        text = " ".join(seg.text.strip() for seg in segments)
        return text.strip(), info.language


class TransformersWhisperRunner:
    """Manual generate() instead of transformers.pipeline — the pipeline drags in
    torchcodec (broken DLLs in this env), and our clips are all < 30 s anyway."""

    def __init__(self, model_name: str, device: str):
        import torch
        from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

        dtype = torch.float16 if device == "cuda" else torch.float32
        self.model = AutoModelForSpeechSeq2Seq.from_pretrained(model_name, torch_dtype=dtype).to(device)
        self.processor = AutoProcessor.from_pretrained(model_name)
        self.device = device

    def transcribe(self, path: Path) -> tuple[str, str | None]:
        # PyAV-based decode (bundled with faster-whisper) — librosa/soundfile can't open
        # .m4a without an ffmpeg backend, PyAV handles every container the kiosk sees.
        from faster_whisper.audio import decode_audio

        audio = decode_audio(str(path), sampling_rate=16000)
        features = self.processor(audio, sampling_rate=16000, return_tensors="pt").input_features
        features = features.to(self.device, dtype=self.model.dtype)
        # Language auto-detect + transcription in one pass; the <|xx|> language token is
        # the second special token of the generated sequence.
        ids = self.model.generate(features, task="transcribe", max_new_tokens=440)
        decoded = self.processor.tokenizer.decode(ids[0], skip_special_tokens=False)
        match = re.search(r"<\|([a-z]{2})\|>", decoded)
        language = match.group(1) if match else None
        text = self.processor.tokenizer.decode(ids[0], skip_special_tokens=True)
        return text.strip(), language


class OpenRouterSTTRunner:
    """Cloud speech-to-text through an audio-capable OpenRouter model.

    Returns the language alongside the transcript because the kiosk needs it for two real
    decisions — which language to answer in, and which TTS voice to use — so JSON output is
    the production-correct shape, not just a benchmark convenience. Nothing loads locally,
    which is the entire point: this is the path that works on a CPU-only OBK server.
    """

    SYSTEM = (
        "You are a speech transcription engine. Transcribe the audio verbatim in its original "
        "language and script. Never translate, never transliterate, never summarise, never add "
        "commentary. Keep English brand names in Latin script exactly as spoken. Respond with "
        'only a JSON object: {"language": "<ISO 639-1 code>", "text": "<verbatim transcript>"}'
    )

    def __init__(self, model: str):
        from Routing_Map_Prototype.scripts.kiosk_llm import (
            DEFAULT_OPENROUTER_URL,
            openrouter_api_key,
        )

        self.model = model
        self.url = DEFAULT_OPENROUTER_URL
        self.api_key = openrouter_api_key()
        if not self.api_key:
            raise SystemExit("No OpenRouter key — set OpenrouterAPIKey in .env.local")
        self.cost_usd = 0.0
        self.audio_tokens = 0

    @staticmethod
    def _wav_base64(path: Path) -> str:
        """Decode any container to 16 kHz mono WAV via PyAV, which the clips already rely on —
        the cloud APIs will not accept .m4a directly."""
        import base64
        import io
        import wave

        import numpy as np
        from faster_whisper.audio import decode_audio

        audio = decode_audio(str(path), sampling_rate=16000)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(16000)
            handle.writeframes((np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes())
        return base64.b64encode(buffer.getvalue()).decode()

    def transcribe(self, path: Path) -> tuple[str, str | None]:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self.SYSTEM},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Transcribe this audio."},
                        {"type": "input_audio", "input_audio": {"data": self._wav_base64(path), "format": "wav"}},
                    ],
                },
            ],
            "temperature": 0,
            "max_tokens": 400,
            "usage": {"include": True},
            "reasoning": {"enabled": False},
        }
        # Providers disagree about which optional fields they accept — Mistral 400s on
        # temperature=0, others on `reasoning`. Strip optional fields one at a time rather
        # than giving up, so a provider quirk never looks like a model failure.
        headers = {"Authorization": f"Bearer {self.api_key}"}
        response = requests.post(self.url, json=payload, headers=headers, timeout=180)
        for optional in ("reasoning", "temperature", "usage"):
            if response.status_code != 400:
                break
            if payload.pop(optional, None) is None:
                continue
            response = requests.post(self.url, json=payload, headers=headers, timeout=180)
        response.raise_for_status()
        data = response.json()
        usage = data.get("usage") or {}
        self.cost_usd += float(usage.get("cost") or 0)
        self.audio_tokens += (usage.get("prompt_tokens_details") or {}).get("audio_tokens") or 0
        content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        content = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.MULTILINE).strip()
        try:
            parsed = json.loads(content)
            return str(parsed.get("text") or "").strip(), (parsed.get("language") or None)
        except json.JSONDecodeError:
            # Model ignored the JSON contract — still score the raw text rather than zeroing it.
            return content.strip(), None


def make_runner(name: str, device: str, compute_type: str, *, vad: bool = True):
    spec = CANDIDATES[name]
    if spec["engine"] == "faster-whisper":
        return FasterWhisperRunner(spec["model"], device, compute_type, vad=vad)
    if spec["engine"] == "openrouter":
        return OpenRouterSTTRunner(spec["model"])
    try:
        return TransformersWhisperRunner(spec["model"], device)
    except ImportError as error:
        raise SystemExit(f"{name} needs torch+transformers installed: {error}")


def score_terms(hypothesis: str, entry: dict) -> tuple[int, int]:
    hits = sum(1 for term in entry.get("terms", []) if term.lower() in hypothesis.lower())
    return hits, len(entry.get("terms", []))


def is_hallucination(reference: str, hypothesis: str) -> bool:
    """Did the model return substantially more words than were spoken?

    Worth counting separately from WER because the two failures are not the same product
    problem. A model that mishears a word gives the kiosk a slightly wrong query; a model that
    answers a two-word question with a sentence of unrelated training data ("Hãy subscribe cho
    kênh La La School") gives it something to act on that the visitor never said. It also
    distorts the average: insertions are unbounded, so one hallucinated clip scored 23.0 and
    dragged a whole bucket's mean with it. Both numbers are reported, and the median alongside.
    """
    ref_len = len(tokens(reference).split())
    hyp_len = len(tokens(hypothesis).split())
    return ref_len > 0 and hyp_len >= 3 * ref_len + 2


def score_resolvable(hypothesis: str, entry: dict) -> bool | None:
    """Product-level check: run the transcript through the kiosk's real search and see
    whether the intended shop still comes back in the top 3."""
    place = entry.get("place_name")
    if not place:
        return None
    results = api.tools.search_poi(hypothesis, limit=3).get("results", [])
    return any(place.lower() in (r.get("name") or "").lower() for r in results)


def benchmark_model(name: str, entries: list[dict], device: str, compute_type: str, repeats: int = 1, *, vad: bool = True) -> dict:
    print(f"\n=== {name} ===")
    vram_before = gpu_used_mib()
    load_start = time.perf_counter()
    runner = make_runner(name, device, compute_type, vad=vad)
    load_seconds = time.perf_counter() - load_start
    vram_after_load = gpu_used_mib()

    rows = []
    for entry in entries:
        # Repeat each clip: a cloud model can transcribe the same audio correctly once and
        # into the wrong language the next time, even at temperature 0. A single pass would
        # score that as either a pass or a disaster depending on luck, so measure the spread.
        attempts = []
        for _ in range(max(1, repeats)):
            start = time.perf_counter()
            hypothesis, detected = runner.transcribe(entry["path"])
            elapsed = time.perf_counter() - start
            ref, hyp = tokens(entry["text"]), tokens(hypothesis)
            attempts.append({
                "hypothesis": hypothesis,
                "detected_language": detected,
                "wer": jiwer.wer(ref, hyp) if ref else None,
                "cer": jiwer.cer(normalize(entry["text"]), normalize(hypothesis)) if ref else None,
                "seconds": round(elapsed, 2),
            })

        wers = [a["wer"] for a in attempts if a["wer"] is not None]
        cers = [a["cer"] for a in attempts if a["cer"] is not None]
        first = attempts[0]
        languages = {a["detected_language"] for a in attempts}
        language_stable = len(languages) == 1
        language_always_correct = all(a["detected_language"] == entry["language"] for a in attempts)
        term_hits, term_total = score_terms(first["hypothesis"], entry)
        rows.append({
            "hallucinated": is_hallucination(entry["text"], first["hypothesis"]),
            "file": entry["path"].name,
            "bucket": entry["bucket"],
            "speaker": entry.get("speaker"),
            "shared_core": entry.get("shared_core", False),
            "take": entry.get("take"),
            "snr_db": entry.get("snr_db"),
            "expected_language": entry["language"],
            "detected_language": first["detected_language"],
            "language_correct": language_always_correct,
            "language_stable": language_stable,
            "wer": round(sum(wers) / len(wers), 4) if wers else None,
            "wer_worst": round(max(wers), 4) if wers else None,
            "cer": round(sum(cers) / len(cers), 4) if cers else None,
            "term_hits": term_hits,
            "term_total": term_total,
            "resolvable": score_resolvable(first["hypothesis"], entry),
            "seconds": round(statistics.median(a["seconds"] for a in attempts), 2),
            "repeats": len(attempts),
            "reference": entry["text"],
            "hypothesis": first["hypothesis"],
            "attempts": attempts if len(attempts) > 1 else None,
        })
        row = rows[-1]
        lang_mark = "ok" if language_always_correct else f"MISDETECT {languages - {entry['language']}}"
        spread = "" if len(attempts) == 1 else f" worst={row['wer_worst']:.2f}{'' if language_stable else ' UNSTABLE'}"
        print(f"  [{row['seconds']:5.2f}s] wer={row['wer']:.2f}{spread} lang={lang_mark:14s} {entry['path'].name}")
        print(f"      -> {first['hypothesis']}")

    vram_peak = gpu_used_mib()

    def bucket_stat(bucket: str, key: str) -> float | None:
        values = [r[key] for r in rows if r["bucket"] == bucket and r[key] is not None]
        return round(sum(values) / len(values), 4) if values else None

    def bucket_median(bucket: str, key: str) -> float | None:
        values = [r[key] for r in rows if r["bucket"] == bucket and r[key] is not None]
        return round(statistics.median(values), 4) if values else None

    def mean_wer(subset: list[dict]) -> float | None:
        values = [r["wer"] for r in subset if r["wer"] is not None]
        return round(sum(values) / len(values), 4) if values else None

    # Per-speaker WER is computed on the shared-core sentences only. Every speaker said those
    # exact lines, so a difference between speakers is a difference between voices — on the
    # rest of the set it would partly be a difference between the sentences they drew.
    core = [r for r in rows if r.get("shared_core")]
    wer_by_speaker = {
        speaker: mean_wer([r for r in core if r.get("speaker") == speaker])
        for speaker in sorted({r["speaker"] for r in core if r.get("speaker")})
    }
    # One speaker read the shared core more than once, which is the only place in the set where
    # the same voice says the same sentence twice. The spread across those takes is the model's
    # run-to-run consistency on identical input — a separate question from whether it is right,
    # and the one a kiosk operator notices as "it understood me last time".
    # Clean takes only. The noisy clips inherit their source's `take`, so grouping on it
    # blindly compares a clean recording against its own 5 dB copy and reports the noise
    # degradation as if it were run-to-run variation — 40 "repeated sentences" where the set
    # only has 10, and a 25.0 spread that was a hallucination under noise.
    repeat_groups: dict[tuple, list[float]] = {}
    for r in rows:
        if r.get("take") and r["wer"] is not None and r["bucket"] != "noisy":
            repeat_groups.setdefault((r.get("speaker"), r["reference"]), []).append(r["wer"])
    spreads = [max(v) - min(v) for v in repeat_groups.values() if len(v) > 1]
    repeat_consistency = {
        "sentences": len(spreads),
        "mean_wer_spread": round(sum(spreads) / len(spreads), 4) if spreads else None,
        "worst_wer_spread": round(max(spreads), 4) if spreads else None,
        "identical_share": round(sum(1 for s in spreads if s == 0) / len(spreads), 4) if spreads else None,
    }

    wer_by_snr = {
        str(snr): mean_wer([r for r in rows if r.get("snr_db") == snr])
        for snr in sorted({r["snr_db"] for r in rows if r.get("snr_db") is not None})
    }

    times = [r["seconds"] for r in rows]
    lang_rows = [r for r in rows if r["detected_language"] is not None]
    term_hits = sum(r["term_hits"] for r in rows)
    term_total = sum(r["term_total"] for r in rows)
    resolvable_rows = [r for r in rows if r["resolvable"] is not None]
    buckets = sorted({r["bucket"] for r in rows})
    summary = {
        "model": name,
        "engine": CANDIDATES[name]["engine"],
        "load_seconds": round(load_seconds, 2),
        "language_id_accuracy": round(sum(r["language_correct"] for r in lang_rows) / len(lang_rows), 4) if lang_rows else None,
        "language_stability": round(sum(r.get("language_stable", True) for r in rows) / len(rows), 4) if rows else None,
        "wer_worst_overall": round(max((r["wer_worst"] for r in rows if r.get("wer_worst") is not None), default=0), 4),
        "repeats": repeats,
        "wer_by_bucket": {b: bucket_stat(b, "wer") for b in buckets},
        "wer_median_by_bucket": {b: bucket_median(b, "wer") for b in buckets},
        "cer_by_bucket": {b: bucket_stat(b, "cer") for b in buckets},
        "hallucination_rate": round(sum(r["hallucinated"] for r in rows) / len(rows), 4) if rows else None,
        "hallucination_by_bucket": {
            b: round(
                sum(r["hallucinated"] for r in rows if r["bucket"] == b)
                / max(1, sum(1 for r in rows if r["bucket"] == b)),
                4,
            )
            for b in buckets
        },
        "wer_by_speaker_shared_core": wer_by_speaker,
        "repeat_consistency": repeat_consistency,
        "wer_by_snr_db": wer_by_snr,
        "term_preservation": round(term_hits / term_total, 4) if term_total else None,
        "search_resolvable": round(sum(r["resolvable"] for r in resolvable_rows) / len(resolvable_rows), 4) if resolvable_rows else None,
        "latency_median_s": round(statistics.median(times), 2),
        "latency_p95_s": round(sorted(times)[max(0, int(len(times) * 0.95) - 1)], 2),
        "vram_load_delta_mib": (vram_after_load - vram_before) if vram_before is not None and vram_after_load is not None else None,
        "vram_peak_mib": vram_peak,
        "clips": rows,
    }
    # Cloud runners bill per clip; project it to a kiosk-month so the accuracy table and the
    # running-cost question can be answered from one place (300 questions/day).
    if isinstance(runner, OpenRouterSTTRunner):
        # nvidia-smi reports whole-GPU usage, so a cloud runner sharing this process with a
        # previously loaded local model inherits its VRAM number. Reporting that would
        # contradict the one claim this row exists to make: no GPU is involved.
        summary["vram_load_delta_mib"] = None
        summary["vram_peak_mib"] = None
    if isinstance(runner, OpenRouterSTTRunner) and rows:
        per_clip = runner.cost_usd / len(rows)
        summary["run_cost_usd"] = round(runner.cost_usd, 6)
        summary["cost_per_clip_usd"] = round(per_clip, 6)
        summary["monthly_usd_per_kiosk"] = round(per_clip * 300 * 30, 2)
        summary["audio_tokens_total"] = runner.audio_tokens
    return summary


def write_report(results: list[dict], manifest_path: Path, stamp: str) -> None:
    out_dir = ROOT / "outputs"
    out_dir.mkdir(exist_ok=True)
    json_path = out_dir / f"stt_benchmark_{stamp}.json"
    json_path.write_text(
        json.dumps({"manifest": str(manifest_path), "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    buckets = sorted({b for r in results for b in r["wer_by_bucket"]})
    fmt = lambda v, pct=True: ("-" if v is None else (f"{v:.0%}" if pct else str(v)))
    lines = [
        f"# STT benchmark — {stamp}",
        "",
        f"Manifest: `{manifest_path}` ({len(results[0]['clips'])} clips). Lower is better; "
        "Lang-ID must be >= 0.95 to pass the bilingual gate.",
        "",
        "## Read CER for Thai, WER for English",
        "",
        "Thai is written without spaces, so word error rate is computed over `newmm` segmentation "
        "of both strings — and a single wrong character re-segments everything after it. "
        "`มีร้านขายยาไหมคะ` transcribed as `มีร้านขายาไหมคะ` is **one missing character**, CER 0.06, "
        "and scores **WER 0.75**: the reference splits as `มี|ร้านขายยา|ไหม|คะ` and the hypothesis "
        "as `มี|ร้า|นขา|ยา|ไหม|คะ`, so three of four tokens are counted wrong. That is the metric "
        "misreporting the model, not the model failing, and it is why Thai ASR is conventionally "
        "reported as CER. WER stays in the table because for English — where word boundaries are "
        "real — it is the meaningful number, and because the gap between the two columns is itself "
        "a signal: WER far above CER means fragmentation, WER near CER means genuine mishearing.",
        "",
        "## Accuracy",
        "",
        "| Model | Lang-ID | " + " | ".join(f"CER {b}" for b in buckets) + " | Hallucinated | Terms kept | search_poi ok | Latency med/p95 | Load | VRAM peak | $/mo per kiosk |",
        "| --- | --- | " + " | ".join("---" for _ in buckets) + " | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        cer_cells = " | ".join(
            f"{r['cer_by_bucket'][b]:.3f}" if r["cer_by_bucket"].get(b) is not None else "-" for b in buckets
        )
        cost = f"${r['monthly_usd_per_kiosk']:.2f}" if r.get("monthly_usd_per_kiosk") is not None else "local"
        lines.append(
            f"| {r['model']} | {fmt(r['language_id_accuracy'])} | {cer_cells} "
            f"| {fmt(r.get('hallucination_rate'))} "
            f"| {fmt(r['term_preservation'])} | {fmt(r['search_resolvable'])} "
            f"| {r['latency_median_s']}s / {r['latency_p95_s']}s | {r['load_seconds']}s "
            f"| {r['vram_peak_mib'] or '-'} MiB | {cost} |"
        )

    lines += [
        "",
        "### WER, for comparison",
        "",
        "Mean and median. A mean far above its median means a few clips dominate it.",
        "",
        "| Model | " + " | ".join(f"WER {b}" for b in buckets) + " | Worst |",
        "| --- | " + " | ".join("---" for _ in buckets) + " | --- |",
    ]
    for r in results:
        cells = []
        for b in buckets:
            mean = r["wer_by_bucket"].get(b)
            median = (r.get("wer_median_by_bucket") or {}).get(b)
            cells.append("-" if mean is None else f"{mean:.2f} / {median:.2f}" if median is not None else f"{mean:.2f}")
        lines.append(f"| {r['model']} | " + " | ".join(cells) + f" | {r.get('wer_worst_overall', '-')} |")
    speakers = sorted({s for r in results for s in (r.get("wer_by_speaker_shared_core") or {})})
    if speakers:
        lines += [
            "",
            "## WER by speaker (shared-core sentences only)",
            "",
            "Every speaker recorded these exact sentences, so a gap between columns is a gap "
            "between voices rather than between the lines they happened to draw.",
            "",
            "| Model | " + " | ".join(f"Speaker {s}" for s in speakers) + " |",
            "| --- | " + " | ".join("---" for _ in speakers) + " |",
        ]
        for r in results:
            per_speaker = r.get("wer_by_speaker_shared_core") or {}
            cells = " | ".join(
                f"{per_speaker[s]:.2f}" if per_speaker.get(s) is not None else "-" for s in speakers
            )
            lines.append(f"| {r['model']} | {cells} |")

    consistent = [r for r in results if (r.get("repeat_consistency") or {}).get("sentences")]
    if consistent:
        lines += [
            "",
            "## Same voice, same sentence, three takes",
            "",
            "One speaker read the shared core three times, so these ten sentences are the only "
            "place in the set where the same voice says the same words twice. The spread across "
            "takes is run-to-run consistency on identical input — a different question from "
            "accuracy, and the one an operator experiences as \"it understood me last time\".",
            "",
            "| Model | Sentences | Mean WER spread | Worst spread | Identical every take |",
            "| --- | --- | --- | --- | --- |",
        ]
        for r in consistent:
            rc = r["repeat_consistency"]
            lines.append(
                f"| {r['model']} | {rc['sentences']} | {rc['mean_wer_spread']:.2f} "
                f"| {rc['worst_wer_spread']:.2f} | {fmt(rc['identical_share'])} |"
            )

    snrs = sorted({s for r in results for s in (r.get("wer_by_snr_db") or {})}, key=float, reverse=True)
    if snrs:
        lines += [
            "",
            "## WER by signal-to-noise ratio",
            "",
            "| Model | " + " | ".join(f"{s} dB" for s in snrs) + " |",
            "| --- | " + " | ".join("---" for _ in snrs) + " |",
        ]
        for r in results:
            per_snr = r.get("wer_by_snr_db") or {}
            cells = " | ".join(f"{per_snr[s]:.2f}" if per_snr.get(s) is not None else "-" for s in snrs)
            lines.append(f"| {r['model']} | {cells} |")

    lines += ["", "Full per-clip transcripts in the JSON next to this file."]
    md_path = out_dir / f"stt_benchmark_{stamp}.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nsaved -> {json_path}\nsaved -> {md_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", default="large-v3-turbo", help=f"comma list from: {', '.join(CANDIDATES)}")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--compute-type", default="int8_float16", help="faster-whisper compute type")
    parser.add_argument("--no-vad", action="store_true",
                        help="disable voice-activity filtering — measures the gap against the kiosk's real config")
    parser.add_argument("--repeats", type=int, default=1,
                        help="transcribe each clip N times to expose non-deterministic cloud output")
    args = parser.parse_args()

    entries = load_manifest(args.manifest)
    if not entries:
        raise SystemExit("no clips found — see benchmarks/stt/README.md")
    print(f"{len(entries)} clips loaded from {args.manifest}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    results = []
    for name in [m.strip() for m in args.models.split(",") if m.strip()]:
        if name not in CANDIDATES:
            raise SystemExit(f"unknown model '{name}' — choose from: {', '.join(CANDIDATES)}")
        try:
            results.append(benchmark_model(name, entries, args.device, args.compute_type, args.repeats, vad=not args.no_vad))
        except Exception as error:
            # One provider rejecting a request must not discard the candidates already measured.
            print(f"  ERROR {name}: {type(error).__name__}: {str(error)[:160]}")
            continue
        # Rewrite after every model so a crash on a later candidate (e.g. the
        # ctranslate2-vs-torch cuDNN DLL clash on Windows) can't lose finished results.
        # For that same reason, run transformers-engine models in their own invocation.
        write_report(results, args.manifest, stamp)


if __name__ == "__main__":
    main()
