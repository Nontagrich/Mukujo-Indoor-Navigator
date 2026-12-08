#!/usr/bin/env python3
"""Voice layer for the Mukujo kiosk: faster-whisper STT (in-process) and F5-TTS-THAI (proxied HTTP).

STT runs in-process because faster-whisper has no heavy conflicting deps with the kiosk's
own environment. TTS does NOT run in-process: F5-TTS-THAI needs its own venv (torch + f5_tts_th,
see TEST TTS/f5_tts_thai/README.md), so this talks to the existing f5_backend.py microservice
(experiments/web-speech-api/f5_backend.py) over HTTP, exactly like the older voice prototype did.

Enable with MUKUJO_KIOSK_USE_STT=1 and MUKUJO_KIOSK_USE_TTS=1.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import threading
from pathlib import Path
from typing import Any

DEFAULT_STT_MODEL = "large-v3-turbo"
DEFAULT_STT_DEVICE = "cuda"
DEFAULT_STT_COMPUTE_TYPE = "int8_float16"

DEFAULT_F5_URL = "http://127.0.0.1:8000"
DEFAULT_REF_TEXT = "สวัสดีครับ ยินดีต้อนรับสู่ Grand Quartier วันนี้ให้ผมช่วยอะไรดีครับ"

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TTS_CACHE_DIR = REPO_ROOT / "tmp" / "kiosk_tts_cache"
TTS_CACHE_MAX_FILES = 500

DEFAULT_KOKORO_DIR = Path(__file__).resolve().parents[1] / "models" / "kokoro"
DEFAULT_KOKORO_VOICE = "am_michael"


def default_reference_audio() -> Path | None:
    ref_dir = REPO_ROOT / "experiments" / "web-speech-api" / "my voice reference audio test"
    if not ref_dir.exists():
        return None
    audio_files = sorted(
        [p for p in ref_dir.iterdir() if p.suffix.lower() in {".wav", ".mp3", ".m4a", ".flac"}],
        key=lambda p: p.name,
    )
    for path in audio_files:
        if "ทักทาย" in path.name:
            return path
    return audio_files[0] if audio_files else None


# F5-TTS-THAI's text normalizer strips the separator and reads "10:00"/"10.00" as the
# number 1000 ("หนึ่งพัน"), so clock times are rewritten to spoken form before synthesis.
# This runs ONLY on the text sent to a TTS engine — the displayed answer keeps "10:00".
_TIME_PART = r"([01]?\d|2[0-3])([:.])([0-5]\d)"
# The trailing "น." is part of the range: once both ends are spoken as "…นาฬิกา" it is both
# redundant and read aloud as a bare letter, so it is consumed here rather than left behind.
_TIME_RANGE_RE = re.compile(rf"(?<![\d.]){_TIME_PART}\s*[-–—]\s*{_TIME_PART}(?!\.?\d)(\s*น\.)?")
_TIME_SINGLE_TH_RE = re.compile(rf"(?<![\d.]){_TIME_PART}(?!\.?\d)(\s*น\.)?")
_TIME_SINGLE_EN_RE = re.compile(rf"(?<![\d.]){_TIME_PART}(?!\.?\d)(\s*(?:AM|PM|a\.m\.|p\.m\.))?", re.IGNORECASE)


def _dot_time_is_ambiguous(separator: str, minute: str) -> bool:
    """'10.00' is a Thai-style clock time, but '3.50' is more likely a decimal — only
    dot-separated values ending in 00 (or explicitly marked with น.) are treated as times."""
    return separator == "." and minute != "00"


def _speak_time_th(hour: str, minute: str) -> str:
    if minute == "00":
        return f"{int(hour)} นาฬิกา"
    return f"{int(hour)} นาฬิกา {int(minute)} นาที"


def _speak_time_en(hour: str, minute: str, suffix: str = "") -> str:
    suffix = f" {suffix.strip().upper().replace('.', '')}" if suffix else ""
    if minute == "00":
        return f"{int(hour)}{suffix}" if suffix else f"{int(hour)} o'clock"
    return f"{int(hour)} {minute}{suffix}"


# Dates reach a TTS engine as the abbreviations a screen wants ("1 ต.ค.-9 ต.ค."), and no
# engine reads those aloud correctly: F5-TTS-THAI spells the letters out. Expanded here for
# the same reason clock times are — the visitor hears it, and the screen keeps the short form.
THAI_MONTH_NAMES = {
    "ม.ค.": "มกราคม",
    "ก.พ.": "กุมภาพันธ์",
    "มี.ค.": "มีนาคม",
    "เม.ย.": "เมษายน",
    "พ.ค.": "พฤษภาคม",
    "มิ.ย.": "มิถุนายน",
    "ก.ค.": "กรกฎาคม",
    "ส.ค.": "สิงหาคม",
    "ก.ย.": "กันยายน",
    "ต.ค.": "ตุลาคม",
    "พ.ย.": "พฤศจิกายน",
    "ธ.ค.": "ธันวาคม",
}
ENGLISH_MONTH_NAMES = {
    "Jan": "January", "Feb": "February", "Mar": "March", "Apr": "April",
    "Jun": "June", "Jul": "July", "Aug": "August", "Sep": "September",
    "Oct": "October", "Nov": "November", "Dec": "December",
}


def _thai_month_pattern() -> re.Pattern[str]:
    """Internal dots required, trailing dot optional — "ต.ค." and "ต.ค" both appear in the
    wild, while requiring the first dot keeps "มค" inside an ordinary word from matching."""
    parts = [re.escape(abbr.rstrip(".")) + r"\.?" for abbr in sorted(THAI_MONTH_NAMES, key=len, reverse=True)]
    return re.compile("|".join(parts))


_THAI_MONTH_RE = _thai_month_pattern()
_THAI_MONTH_LOOKUP = {abbr.rstrip("."): name for abbr, name in THAI_MONTH_NAMES.items()}
_ENGLISH_MONTH_RE = re.compile(
    r"(?<![A-Za-z])(" + "|".join(ENGLISH_MONTH_NAMES) + r")\.?(?![A-Za-z])"
)
# "1 ตุลาคม-9 ตุลาคม" is a range; a bare hyphen between a month and a day is read as
# punctuation or skipped, which loses the fact that it spans days at all.
_THAI_DATE_RANGE_RE = re.compile(r"(" + "|".join(THAI_MONTH_NAMES.values()) + r")\s*[-–—]\s*(?=\d)")


def expand_month_abbreviations(text: str, language: str = "th") -> str:
    """Spell out month names, and say a date range instead of showing a dash."""
    if language == "en":
        return _ENGLISH_MONTH_RE.sub(lambda m: ENGLISH_MONTH_NAMES[m.group(1)], text)
    text = _THAI_MONTH_RE.sub(lambda m: _THAI_MONTH_LOOKUP[m.group(0).rstrip(".")], text)
    return _THAI_DATE_RANGE_RE.sub(r"\1 ถึง ", text)


def _load_spoken_replacements() -> dict[str, list[tuple[re.Pattern[str], str]]]:
    """Compile config/kiosk_language.json -> {language: [(pattern, replacement), ...]}.

    Longest key first, so "QR code" is consumed before the bare "QR" inside it can fire and
    leave a stray "code" behind. Keys that are pure ASCII match case-insensitively and on
    word boundaries -- "QR" must not rewrite the middle of a shop name.
    """
    path = Path(__file__).resolve().parents[1] / "config" / "kiosk_language.json"
    try:
        config = json.loads(path.read_text(encoding="utf-8")).get("spoken_replacements", {})
    except (OSError, ValueError):
        return {}
    compiled: dict[str, list[tuple[re.Pattern[str], str]]] = {}
    for language, mapping in config.items():
        if not isinstance(mapping, dict):
            continue  # the "comment" key
        rules = []
        for source in sorted(mapping, key=len, reverse=True):
            if source.isascii():
                pattern = re.compile(rf"(?<![0-9A-Za-z]){re.escape(source)}(?![0-9A-Za-z])", re.IGNORECASE)
            else:
                pattern = re.compile(re.escape(source))
            rules.append((pattern, mapping[source]))
        compiled[language] = rules
    return compiled


SPOKEN_REPLACEMENTS = _load_spoken_replacements()


def apply_spoken_replacements(text: str, language: str = "th") -> str:
    """Say-it-like-this rewrites, applied to TTS input only.

    The displayed answer keeps "QR code" -- that is what the visitor reads on screen and what
    the word looks like everywhere else. Only the copy handed to a voice engine changes, for
    the same reason clock times do: the engine's own text handling gets it wrong, and the fix
    belongs at the boundary rather than in the answer text every caller shares.
    """
    for pattern, replacement in SPOKEN_REPLACEMENTS.get(language, []):
        text = pattern.sub(replacement, text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def normalize_spoken_times(text: str, language: str = "th") -> str:
    speak = _speak_time_th if language != "en" else _speak_time_en

    def range_repl(match: re.Match[str]) -> str:
        h1, s1, m1, h2, s2, m2, _trailing_marker = match.groups()
        if _dot_time_is_ambiguous(s1, m1) or _dot_time_is_ambiguous(s2, m2):
            return match.group(0)
        joiner = " ถึง " if language != "en" else " to "
        return f"{speak(h1, m1)}{joiner}{speak(h2, m2)}"

    def single_repl(match: re.Match[str]) -> str:
        hour, separator, minute, tail = match.groups()
        marked_as_time = bool(tail)  # "น." / AM / PM after the value
        if _dot_time_is_ambiguous(separator, minute) and not marked_as_time:
            return match.group(0)
        if language == "en":
            return _speak_time_en(hour, minute, tail or "")
        return _speak_time_th(hour, minute)

    text = _TIME_RANGE_RE.sub(range_repl, text)
    single_re = _TIME_SINGLE_EN_RE if language == "en" else _TIME_SINGLE_TH_RE
    return single_re.sub(single_repl, text)


def prepare_for_speech(text: str, language: str = "th") -> str:
    """Everything a TTS engine needs done to the text before it reads it aloud.

    One entry point rather than three chained calls, so a new engine cannot be wired up with
    two of the three passes applied. Order matters: months expand before the range dash is
    turned into "ถึง", and clock times expand before the config replacements run so a rule
    can target the spoken form if it ever needs to.
    """
    text = expand_month_abbreviations(text.strip(), language)
    text = normalize_spoken_times(text, language)
    return apply_spoken_replacements(text, language)


class WhisperSTT:
    """Lazily loads faster-whisper on first use so the kiosk API stays fast to start."""

    def __init__(self) -> None:
        self.enabled = bool(os.environ.get("MUKUJO_KIOSK_USE_STT"))
        self.model_name = os.environ.get("MUKUJO_KIOSK_STT_MODEL", DEFAULT_STT_MODEL)
        self.device = os.environ.get("MUKUJO_KIOSK_STT_DEVICE", DEFAULT_STT_DEVICE)
        self.compute_type = os.environ.get("MUKUJO_KIOSK_STT_COMPUTE_TYPE", DEFAULT_STT_COMPUTE_TYPE)
        self._model = None
        self._lock = threading.Lock()

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from faster_whisper import WhisperModel

                    self._model = WhisperModel(self.model_name, device=self.device, compute_type=self.compute_type)
        return self._model

    def transcribe(self, audio_bytes: bytes, *, language: str | None = None) -> dict[str, Any]:
        """Transcribe raw audio bytes (any container faster-whisper/PyAV can decode: wav, webm, m4a...)."""
        if not self.enabled:
            return {"status": "disabled", "text": ""}
        if not audio_bytes:
            return {"status": "empty", "text": ""}
        try:
            model = self._get_model()
            lang = None if not language or language == "auto" else language
            segments_iter, info = model.transcribe(
                io.BytesIO(audio_bytes),
                language=lang,
                beam_size=5,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 500},
            )
            text = " ".join(segment.text.strip() for segment in segments_iter).strip()
            return {
                "status": "ok",
                "text": text,
                "language": info.language,
                "language_probability": info.language_probability,
                "duration": info.duration,
            }
        except Exception as error:
            return {"status": "error", "text": "", "message": str(error)}


class OpenRouterSTT:
    """Cloud speech-to-text with the same interface as WhisperSTT.

    Exists because faster-whisper needs a GPU to hit kiosk latency (measured: 10.8 s on 4 CPU
    threads vs 0.58 s on the RTX 4060), so a GPU-less server has no local option. The model
    returns the spoken language alongside the transcript because the kiosk needs it to pick
    both the answer language and the TTS voice.
    """

    SYSTEM = (
        "You are a speech transcription engine. Transcribe the audio verbatim in its original "
        "language and script. Never translate, never transliterate, never summarise, never add "
        "commentary. Keep English brand names in Latin script exactly as spoken. Respond with "
        'only a JSON object: {"language": "<ISO 639-1 code>", "text": "<verbatim transcript>"}'
    )

    def __init__(self) -> None:
        try:
            from .kiosk_llm import DEFAULT_OPENROUTER_URL, openrouter_api_key
        except ImportError:
            from kiosk_llm import DEFAULT_OPENROUTER_URL, openrouter_api_key

        self.model = os.environ.get("MUKUJO_KIOSK_STT_CLOUD_MODEL", "openai/gpt-audio-mini")
        self.url = os.environ.get("MUKUJO_KIOSK_OPENROUTER_URL", DEFAULT_OPENROUTER_URL)
        self.api_key = openrouter_api_key()
        self.timeout = float(os.environ.get("MUKUJO_KIOSK_STT_TIMEOUT", 20.0))
        self.model_name = self.model  # /api/health reports this field for either provider
        self.enabled = bool(os.environ.get("MUKUJO_KIOSK_USE_STT")) and bool(self.api_key)

    @staticmethod
    def _to_wav_base64(audio_bytes: bytes) -> str:
        """Browsers post webm/ogg; the API accepts wav. Decoded with PyAV directly rather than
        faster_whisper.audio.decode_audio: this is the cloud path, and depending on it would
        drag ctranslate2 + onnxruntime (~300 MB) into a GPU-less image that never runs a local
        model. PyAV also needs no ffmpeg on PATH, which the Docker image would otherwise want.
        """
        import base64
        import wave

        import av

        container = av.open(io.BytesIO(audio_bytes))
        resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
        chunks: list[bytes] = []
        for frame in container.decode(audio=0):
            resampled = resampler.resample(frame)
            # PyAV >= 10 returns a list of frames; older releases return one frame or None.
            for out in resampled if isinstance(resampled, list) else [resampled]:
                if out is not None:
                    chunks.append(out.to_ndarray().tobytes())
        container.close()

        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(16000)
            handle.writeframes(b"".join(chunks))
        return base64.b64encode(buffer.getvalue()).decode()

    def transcribe(self, audio_bytes: bytes, *, language: str | None = None) -> dict[str, Any]:
        if not self.enabled:
            return {"status": "disabled", "text": ""}
        if not audio_bytes:
            return {"status": "empty", "text": ""}
        try:
            import json as _json

            import requests

            payload = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": self.SYSTEM},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Transcribe this audio."},
                            {
                                "type": "input_audio",
                                "input_audio": {"data": self._to_wav_base64(audio_bytes), "format": "wav"},
                            },
                        ],
                    },
                ],
                "max_tokens": 400,
                "reasoning": {"enabled": False},
            }
            headers = {"Authorization": f"Bearer {self.api_key}"}
            response = requests.post(self.url, json=payload, headers=headers, timeout=self.timeout)
            # Providers disagree on optional fields (Mistral 400s on temperature=0, others on
            # `reasoning`), so drop them one at a time instead of failing the transcription.
            for optional in ("reasoning", "temperature"):
                if response.status_code != 400:
                    break
                if payload.pop(optional, None) is not None:
                    response = requests.post(self.url, json=payload, headers=headers, timeout=self.timeout)
            response.raise_for_status()
            content = ((response.json().get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            content = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.MULTILINE).strip()
            try:
                parsed = _json.loads(content)
                text, detected = str(parsed.get("text") or "").strip(), parsed.get("language")
            except _json.JSONDecodeError:
                text, detected = content.strip(), None
            return {"status": "ok", "text": text, "language": detected, "language_probability": None}
        except Exception as error:
            return {"status": "error", "text": "", "message": str(error)}


def make_stt_client() -> Any:
    """`MUKUJO_KIOSK_STT_PROVIDER=local|openrouter` (default local, so existing GPU runs and
    the test suite are unchanged)."""
    provider = (os.environ.get("MUKUJO_KIOSK_STT_PROVIDER") or "local").strip().lower()
    if provider in {"openrouter", "cloud"}:
        return OpenRouterSTT()
    return WhisperSTT()


class F5TTSClient:
    """HTTP client for the standalone f5_backend.py microservice (separate venv, own process)."""

    def __init__(self) -> None:
        self.enabled = bool(os.environ.get("MUKUJO_KIOSK_USE_TTS"))
        self.base_url = os.environ.get("MUKUJO_KIOSK_F5_URL", DEFAULT_F5_URL).rstrip("/")
        ref_audio_env = os.environ.get("MUKUJO_KIOSK_TTS_REF_AUDIO")
        self.ref_audio = Path(ref_audio_env) if ref_audio_env else default_reference_audio()
        self.ref_text = os.environ.get("MUKUJO_KIOSK_TTS_REF_TEXT", DEFAULT_REF_TEXT)
        cache_dir_env = os.environ.get("MUKUJO_KIOSK_TTS_CACHE_DIR")
        self.cache_dir = Path(cache_dir_env) if cache_dir_env else DEFAULT_TTS_CACHE_DIR
        self.cache_enabled = os.environ.get("MUKUJO_KIOSK_TTS_CACHE", "1") != "0"
        self._voice_id: str | None = None
        self._lock = threading.Lock()

    def _cache_path(self, text: str, speed: float) -> Path:
        """Same text + same voice + same speed always produces the same file name."""
        ref_name = self.ref_audio.name if self.ref_audio else "none"
        key = hashlib.sha1(f"{ref_name}|{self.ref_text}|{speed}|{text}".encode("utf-8")).hexdigest()
        return self.cache_dir / f"{key}.wav"

    def _store_cache(self, path: Path, audio: bytes) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            path.write_bytes(audio)
            cached = sorted(self.cache_dir.glob("*.wav"), key=lambda p: p.stat().st_mtime)
            for stale in cached[: max(0, len(cached) - TTS_CACHE_MAX_FILES)]:
                stale.unlink(missing_ok=True)
        except OSError:
            pass  # caching is best-effort; synthesis already succeeded

    def _ensure_voice(self, requests_module) -> str | None:
        if self._voice_id:
            return self._voice_id
        with self._lock:
            if self._voice_id:
                return self._voice_id
            if not self.ref_audio or not self.ref_audio.exists():
                return None
            content_type = "audio/wav" if self.ref_audio.suffix.lower() == ".wav" else "audio/mp4"
            with self.ref_audio.open("rb") as handle:
                response = requests_module.post(
                    f"{self.base_url}/api/v1/voices",
                    files={"sample": (self.ref_audio.name, handle, content_type)},
                    data={"name": "mukujo-kiosk", "language": "th", "gender": "auto", "ref_text": self.ref_text},
                    timeout=30,
                )
            response.raise_for_status()
            self._voice_id = response.json()["voice_id"]
            return self._voice_id

    def _generate(self, requests_module, text: str, speed: float) -> tuple[bytes, int]:
        """One synthesis round-trip. Raises on any failure so the caller can decide to retry."""
        voice_id = self._ensure_voice(requests_module)
        if not voice_id:
            raise RuntimeError("no reference audio configured for TTS voice")
        response = requests_module.post(
            f"{self.base_url}/api/v1/generate",
            json={"voice_id": voice_id, "text": text, "speed": speed},
            timeout=60,
        )
        response.raise_for_status()
        data = response.json()
        audio_response = requests_module.get(f"{self.base_url}{data['audio_url']}", timeout=30)
        audio_response.raise_for_status()
        return audio_response.content, data.get("sample_rate", 24000)

    def synthesize(self, text: str, *, speed: float = 0.9) -> dict[str, Any]:
        """Return {"status": "ok", "audio": bytes, "sample_rate": int} or {"status": "error"/"disabled"}."""
        if not self.enabled:
            return {"status": "disabled"}
        text = prepare_for_speech(text, "th")
        if not text:
            return {"status": "empty"}
        cache_path = self._cache_path(text, speed) if self.cache_enabled else None
        if cache_path is not None and cache_path.exists():
            try:
                audio = cache_path.read_bytes()
                os.utime(cache_path)  # refresh mtime so hot entries survive pruning
                return {"status": "ok", "audio": audio, "sample_rate": 24000, "cached": True}
            except OSError:
                pass
        try:
            import requests

            try:
                audio, sample_rate = self._generate(requests, text, speed)
            except requests.HTTPError as error:
                # Voices exist only in the F5 backend's memory. Restart that process — it has
                # no watchdog, and it is the one component that can be restarted alone — and
                # the id cached here refers to a voice that no longer exists, so every
                # request 404s from then on. Nothing recovers that except restarting the
                # kiosk API too, which is a silent, permanent loss of speech for a fault the
                # kiosk can fix itself. Drop the id, re-register, and try once more.
                #
                # Only on 404, which is the one status that means the voice is gone. Retrying
                # this way on any failure uploads a fresh reference clip for every synthesis
                # error the backend has, so a backend fault that repeats also fills it with
                # duplicate voices — three of them appeared in one two-request test.
                if getattr(error.response, "status_code", None) != 404:
                    raise
                with self._lock:
                    self._voice_id = None
                audio, sample_rate = self._generate(requests, text, speed)
            if cache_path is not None:
                self._store_cache(cache_path, audio)
            return {"status": "ok", "audio": audio, "sample_rate": sample_rate}
        except Exception as error:
            return {"status": "error", "message": str(error)}


class KokoroTTS:
    """English TTS via kokoro-onnx on CPU (F5-TTS-THAI sounds unstable on full English
    sentences). Zero VRAM cost; lazy-loads on first use like WhisperSTT."""

    def __init__(self) -> None:
        model_dir_env = os.environ.get("MUKUJO_KIOSK_KOKORO_DIR")
        self.model_dir = Path(model_dir_env) if model_dir_env else DEFAULT_KOKORO_DIR
        self.voice = os.environ.get("MUKUJO_KIOSK_KOKORO_VOICE", DEFAULT_KOKORO_VOICE)
        self.enabled = bool(os.environ.get("MUKUJO_KIOSK_USE_TTS"))
        cache_dir_env = os.environ.get("MUKUJO_KIOSK_TTS_CACHE_DIR")
        self.cache_dir = Path(cache_dir_env) if cache_dir_env else DEFAULT_TTS_CACHE_DIR
        self.cache_enabled = os.environ.get("MUKUJO_KIOSK_TTS_CACHE", "1") != "0"
        self._model = None
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return (
            self.enabled
            and (self.model_dir / "kokoro-v1.0.onnx").exists()
            and (self.model_dir / "voices-v1.0.bin").exists()
        )

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from kokoro_onnx import Kokoro

                    self._model = Kokoro(
                        str(self.model_dir / "kokoro-v1.0.onnx"),
                        str(self.model_dir / "voices-v1.0.bin"),
                    )
        return self._model

    def _cache_path(self, text: str, speed: float) -> Path:
        key = hashlib.sha1(f"kokoro|{self.voice}|{speed}|{text}".encode("utf-8")).hexdigest()
        return self.cache_dir / f"{key}.wav"

    def synthesize(self, text: str, *, speed: float = 1.0) -> dict[str, Any]:
        if not self.enabled:
            return {"status": "disabled"}
        text = prepare_for_speech(text, "en")
        if not text:
            return {"status": "empty"}
        if not self.available:
            return {"status": "error", "message": "kokoro model files missing"}
        cache_path = self._cache_path(text, speed) if self.cache_enabled else None
        if cache_path is not None and cache_path.exists():
            try:
                audio = cache_path.read_bytes()
                os.utime(cache_path)
                return {"status": "ok", "audio": audio, "sample_rate": 24000, "cached": True}
            except OSError:
                pass
        try:
            import soundfile as sf

            samples, sample_rate = self._get_model().create(text, voice=self.voice, speed=speed, lang="en-us")
            buffer = io.BytesIO()
            sf.write(buffer, samples, sample_rate, format="WAV")
            audio = buffer.getvalue()
            if cache_path is not None:
                try:
                    self.cache_dir.mkdir(parents=True, exist_ok=True)
                    cache_path.write_bytes(audio)
                except OSError:
                    pass
            return {"status": "ok", "audio": audio, "sample_rate": sample_rate}
        except Exception as error:
            return {"status": "error", "message": str(error)}
