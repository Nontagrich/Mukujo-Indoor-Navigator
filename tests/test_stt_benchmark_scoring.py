"""Scorer-level tests for the STT benchmark.

The benchmark is an instrument, and this project has already been burned three separate
times by an instrument that was wrong while looking credible (see the process deck,
"our own measuring instruments were wrong in three ways"). These tests cover the
normalisation step, which is where a transcript is turned into the string that WER and
CER are actually computed on — every model's score passes through it.
"""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_benchmark():
    """Import scripts/stt_benchmark.py by path.

    It is a script rather than a package module, and importing it pulls in the kiosk API
    for search_poi scoring, so it is loaded lazily inside the test and skipped when the
    benchmark-only dependencies (jiwer, pythainlp) are not installed.
    """
    spec = importlib.util.spec_from_file_location("stt_benchmark", ROOT / "scripts" / "stt_benchmark.py")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except ImportError as exc:  # pragma: no cover - depends on the local environment
        pytest.skip(f"stt_benchmark dependencies missing: {exc}")
    return module


def test_arabic_digits_become_thai_words():
    """"3 นาที" and "สามนาที" are the same answer, so they must not score as a difference."""
    benchmark = _load_benchmark()
    assert benchmark.normalize("เดิน 3 นาที") == "เดิน สาม นาที"


def test_foreign_numerals_survive_normalisation():
    """A hallucinated Khmer numeral must be scored as the error it is, not crash the run.

    `\\d` matches every Unicode decimal digit, so the digit-to-Thai-word substitution used to
    raise KeyError on output like `២` — which killed one model partway through an otherwise
    complete six-model run. Foreign numerals are garbage output; they belong in the WER, not
    in a traceback.
    """
    benchmark = _load_benchmark()
    assert benchmark.normalize("ขอเส้นทางไป ២ ครับ") == "ขอเส้นทางไป ២ ครับ"


def test_multi_digit_numbers_are_left_alone():
    """Only standalone digits map to words: "10:00" must not become "หนึ่งศูนย์"."""
    benchmark = _load_benchmark()
    assert "หนึ่ง" not in benchmark.normalize("เปิด 10 โมง")
