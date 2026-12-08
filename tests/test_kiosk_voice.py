"""Tests for the Phase 4 voice layer (STT/TTS). Models are mocked; no GPU or f5_backend needed."""

import io
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from fastapi.testclient import TestClient

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api
from Routing_Map_Prototype.scripts.kiosk_voice import (
    F5TTSClient,
    KokoroTTS,
    WhisperSTT,
    apply_spoken_replacements,
    expand_month_abbreviations,
    prepare_for_speech,
)

client = TestClient(api.app)


def make_silence_wav_bytes(seconds: float = 0.2, sample_rate: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(b"\x00\x00" * int(seconds * sample_rate))
    return buffer.getvalue()


def test_health_reports_voice_state():
    response = client.get("/api/health").json()
    assert isinstance(response["stt_enabled"], bool)
    assert isinstance(response["tts_enabled"], bool)


def test_stt_disabled_by_default_returns_disabled_status():
    assert api.tools.stt.enabled is False
    files = {"audio": ("utterance.wav", make_silence_wav_bytes(), "audio/wav")}
    response = client.post("/api/stt", files=files).json()
    assert response["status"] == "disabled"
    assert response["text"] == ""


def test_tts_disabled_by_default_returns_503():
    assert api.tools.tts.enabled is False
    response = client.post("/api/tts", json={"text": "สวัสดีครับ", "language": "th"})
    assert response.status_code == 503


def test_stt_enabled_plumbs_audio_and_language_through(monkeypatch):
    monkeypatch.setattr(api.tools.stt, "enabled", True)
    captured = {}

    def fake_transcribe(audio_bytes, *, language=None):
        captured["audio_bytes"] = audio_bytes
        captured["language"] = language
        return {"status": "ok", "text": "พาไป Sephora", "language": "th", "language_probability": 0.9, "duration": 1.2}

    monkeypatch.setattr(api.tools.stt, "transcribe", fake_transcribe)
    wav_bytes = make_silence_wav_bytes()
    files = {"audio": ("utterance.wav", wav_bytes, "audio/wav")}
    response = client.post("/api/stt", files=files, params={"language": "th"}).json()
    assert response["status"] == "ok"
    assert response["text"] == "พาไป Sephora"
    assert captured["language"] == "th"
    assert captured["audio_bytes"] == wav_bytes


def test_tts_enabled_returns_audio_bytes(monkeypatch):
    monkeypatch.setattr(api.tools.tts, "enabled", True)
    fake_audio = b"RIFF....WAVEfake-audio-bytes"

    def fake_synthesize(text, *, speed=0.9):
        assert text == "สวัสดีครับ"
        return {"status": "ok", "audio": fake_audio, "sample_rate": 24000}

    monkeypatch.setattr(api.tools.tts, "synthesize", fake_synthesize)
    response = client.post("/api/tts", json={"text": "สวัสดีครับ", "language": "th"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.content == fake_audio


def test_tts_enabled_synth_failure_returns_502(monkeypatch):
    monkeypatch.setattr(api.tools.tts, "enabled", True)
    monkeypatch.setattr(api.tools.tts, "synthesize", lambda text, **kwargs: {"status": "error", "message": "boom"})
    response = client.post("/api/tts", json={"text": "hello", "language": "en"})
    assert response.status_code == 502


def test_whisper_stt_disabled_short_circuits_without_loading_model():
    stt = WhisperSTT()
    stt.enabled = False
    result = stt.transcribe(b"anything")
    assert result == {"status": "disabled", "text": ""}


def test_whisper_stt_empty_audio_short_circuits():
    stt = WhisperSTT()
    stt.enabled = True
    result = stt.transcribe(b"")
    assert result == {"status": "empty", "text": ""}


def test_f5_tts_client_disabled_short_circuits():
    tts = F5TTSClient()
    tts.enabled = False
    assert tts.synthesize("hello") == {"status": "disabled"}


def test_f5_tts_client_empty_text_short_circuits():
    tts = F5TTSClient()
    tts.enabled = True
    assert tts.synthesize("   ") == {"status": "empty"}


def test_f5_tts_client_missing_reference_audio_errors_gracefully():
    tts = F5TTSClient()
    tts.enabled = True
    tts.ref_audio = Path("does_not_exist_anywhere.wav")
    result = tts.synthesize("hello")
    assert result["status"] == "error"


# --- TTS disk cache (ASSISTANT_UPGRADE_PLAN.md Phase C) ---


def make_cached_client(tmp_path) -> F5TTSClient:
    tts = F5TTSClient()
    tts.enabled = True
    tts.cache_enabled = True
    tts.cache_dir = tmp_path / "tts_cache"
    return tts


def test_tts_cache_hit_skips_backend_entirely(tmp_path):
    tts = make_cached_client(tmp_path)
    fake_audio = b"RIFFfake-cached-wav"
    cache_path = tts._cache_path("สวัสดีครับ", 0.9)
    cache_path.parent.mkdir(parents=True)
    cache_path.write_bytes(fake_audio)

    # No mocked HTTP: a backend call would raise, so success proves the cache answered.
    result = tts.synthesize("สวัสดีครับ", speed=0.9)
    assert result["status"] == "ok"
    assert result["audio"] == fake_audio
    assert result["cached"] is True


def test_tts_cache_key_varies_by_text_and_speed(tmp_path):
    tts = make_cached_client(tmp_path)
    assert tts._cache_path("a", 0.9) != tts._cache_path("b", 0.9)
    assert tts._cache_path("a", 0.9) != tts._cache_path("a", 1.0)
    assert tts._cache_path("a", 0.9) == tts._cache_path("a", 0.9)


def test_tts_cache_stores_after_successful_synthesis(tmp_path, monkeypatch):
    tts = make_cached_client(tmp_path)
    tts._voice_id = "test-voice"
    fake_audio = b"RIFFfresh-synth-wav"

    class FakeResponse:
        content = fake_audio

        @staticmethod
        def raise_for_status():
            return None

        @staticmethod
        def json():
            return {"audio_url": "/outputs/x.wav", "sample_rate": 24000}

    import Routing_Map_Prototype.scripts.kiosk_voice  # noqa: F401
    import requests

    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: FakeResponse())
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: FakeResponse())

    result = tts.synthesize("ยินดีต้อนรับ", speed=0.9)
    assert result["status"] == "ok"
    assert "cached" not in result
    assert tts._cache_path("ยินดีต้อนรับ", 0.9).read_bytes() == fake_audio

    # Second call must come from disk even with HTTP broken again.
    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("no http")))
    second = tts.synthesize("ยินดีต้อนรับ", speed=0.9)
    assert second["status"] == "ok"
    assert second["cached"] is True
    assert second["audio"] == fake_audio


# --- English TTS routing (ASSISTANT_UPGRADE_PLAN.md Phase D) ---


def test_english_tts_routes_to_kokoro_when_available(monkeypatch):
    monkeypatch.setattr(api.tools.tts, "enabled", True)
    monkeypatch.setattr(type(api.tools.tts_en), "available", property(lambda self: True))
    monkeypatch.setattr(api.tools.tts_en, "synthesize", lambda text, **kwargs: {"status": "ok", "audio": b"KOKORO", "sample_rate": 24000})
    monkeypatch.setattr(api.tools.tts, "synthesize", lambda text, **kwargs: {"status": "ok", "audio": b"F5THAI", "sample_rate": 24000})

    en = client.post("/api/tts", json={"text": "hello there", "language": "en"})
    th = client.post("/api/tts", json={"text": "สวัสดีครับ", "language": "th"})
    assert en.content == b"KOKORO"
    assert th.content == b"F5THAI"


def test_english_tts_falls_back_to_f5_when_kokoro_missing(monkeypatch):
    monkeypatch.setattr(api.tools.tts, "enabled", True)
    monkeypatch.setattr(type(api.tools.tts_en), "available", property(lambda self: False))
    monkeypatch.setattr(api.tools.tts, "synthesize", lambda text, **kwargs: {"status": "ok", "audio": b"F5THAI", "sample_rate": 24000})
    response = client.post("/api/tts", json={"text": "hello there", "language": "en"})
    assert response.content == b"F5THAI"


def test_kokoro_disabled_short_circuits():
    tts = KokoroTTS()
    tts.enabled = False
    assert tts.synthesize("hello") == {"status": "disabled"}


def test_kokoro_missing_model_files_errors_gracefully(tmp_path):
    tts = KokoroTTS()
    tts.enabled = True
    tts.model_dir = tmp_path / "nope"
    result = tts.synthesize("hello")
    assert result["status"] == "error"


def test_tts_cache_disabled_bypasses_cache(tmp_path):
    tts = make_cached_client(tmp_path)
    tts.cache_enabled = False
    cache_path = tts._cache_path("hello", 0.9)
    cache_path.parent.mkdir(parents=True)
    cache_path.write_bytes(b"RIFFshould-not-be-used")
    tts.ref_audio = Path("does_not_exist_anywhere.wav")
    result = tts.synthesize("hello")
    assert result["status"] == "error"  # went to the backend path, not the cache


def test_qr_is_spoken_as_thai_letters_not_a_thai_syllable():
    """F5-TTS-THAI reads the Latin "QR" inside a Thai sentence as one syllable ("คุโค้ด").

    Every spelling the answer text actually uses has to be covered, because the visitor hears
    the mistake and the screen gives no hint that anything was rewritten.
    """
    spoken = apply_spoken_replacements("ดูแผนที่ด้านบน หรือสแกน QR โค้ดเพื่อนำทางบนมือถือได้เลย", "th")
    assert "QR" not in spoken
    assert "คิว" in spoken

    for text in ("สแกน QR code ได้เลยครับ", "สแกน qr ที่หน้าจอ", "สแกน QR-code", "สแกน QRcode"):
        assert "QR" not in apply_spoken_replacements(text, "th").upper()

    # "QR code" must be consumed whole -- the bare "QR" rule firing first would leave "code".
    assert "code" not in apply_spoken_replacements("สแกน QR code ได้เลยครับ", "th").lower()


def test_spoken_replacements_leave_english_and_shop_names_alone():
    """English answers go to Kokoro, which reads "QR code" correctly, and a rule that matched
    inside words would rewrite the middle of a shop name."""
    english = "Check the map above, or scan the QR code to take the directions with you."
    assert apply_spoken_replacements(english, "en") == english
    assert apply_spoken_replacements("ร้าน Squares อยู่ชั้น G", "th") == "ร้าน Squares อยู่ชั้น G"


def test_thai_month_abbreviations_are_spoken_in_full():
    """"ต.ค." is read letter by letter by F5-TTS-THAI. Event answers are full of these."""
    assert expand_month_abbreviations("1 ต.ค.-9 ต.ค.", "th") == "1 ตุลาคม ถึง 9 ตุลาคม"
    # Written without the closing dot, which is common.
    assert "มีนาคม" in expand_month_abbreviations("งานวันที่ 3 มี.ค นี้", "th")
    # Every month, including the pair that differ by one character.
    assert expand_month_abbreviations("ม.ค. มี.ค. พ.ค. พ.ย.", "th") == "มกราคม มีนาคม พฤษภาคม พฤศจิกายน"


def test_the_whole_event_sentence_is_speakable():
    """The festival answer combines every case at once: month range, clock range, and the
    trailing น. that becomes a stray letter once the times are spoken."""
    spoken = prepare_for_speech(
        "เทศกาลกินเจ จัดที่โซนร้านอาหาร ชั้น G 1 ต.ค.-9 ต.ค. 10:00-22:00 น. ครับ", "th"
    )
    assert "ต.ค." not in spoken
    assert "1 ตุลาคม ถึง 9 ตุลาคม" in spoken
    assert "10 นาฬิกา ถึง 22 นาฬิกา" in spoken
    assert "น." not in spoken, "the hour marker is redundant once the time is spoken in full"


def test_hour_marker_is_kept_out_of_speech_but_times_still_expand():
    assert prepare_for_speech("เปิด 10:00-22:00 น. ทุกวันครับ", "th") == (
        "เปิด 10 นาฬิกา ถึง 22 นาฬิกา ทุกวันครับ"
    )


def test_english_months_expand_and_thai_rules_do_not_leak_into_english():
    assert "October" in expand_month_abbreviations("01 Oct 10:00", "en")
    assert "ถึง" not in prepare_for_speech("01 Oct 10:00 - 09 Oct 22:00", "en")
    # A word that merely starts with a month abbreviation must survive.
    assert expand_month_abbreviations("Marble Store", "en") == "Marble Store"
    assert expand_month_abbreviations("Augustine Cafe", "en") == "Augustine Cafe"
