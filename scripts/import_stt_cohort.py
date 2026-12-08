#!/usr/bin/env python3
"""Add another speaker's recordings to the STT set (BENCHMARK_PLAN.md §1).

Everyone records from the same sheet, so a second contributor arrives as a folder of files
named for the sheet lines they read — `thai_04_A.m4a`, `english_15_B.m4a` — which collide with
the names already in `clips/`. This matches each file back to its manifest line by sentence
number, copies it in under a name carrying the new speaker, and writes the manifest entry with
the same ground truth the sentence already had.

One person reading more than one part of the sheet is normal and is handled explicitly: the
ten shared-core sentences appear in all three parts, so that person ends up with three takes of
each. They are recorded as `take: 1|2|3` against one speaker label, never as three speakers —
inventing speaker diversity out of one voice would make the per-speaker comparison, which is
the whole reason the shared core exists, a fiction.

Usage:
    python -X utf8 scripts/import_stt_cohort.py --source "benchmarks/stt/Speaker 2" --speaker D
    python -X utf8 scripts/import_stt_cohort.py --source path/to/folder --speaker E --dry-run
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STT_DIR = ROOT / "benchmarks" / "stt"
MANIFEST = STT_DIR / "manifest.jsonl"
CLIPS_DIRNAME = "clips"

AUDIO_SUFFIXES = {".wav", ".m4a", ".mp3", ".webm", ".ogg", ".flac", ".aac"}

# "thai_04_A" -> bucket "thai", sentence 4. The sentence number is unique across the sheet, so
# it alone identifies which line was read; the trailing letter is only which part it came from.
STEM_RE = re.compile(r"^(?P<bucket>[a-z_]+?)_(?P<number>\d+)_(?P<part>[a-z])$", re.IGNORECASE)


def read_manifest(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sentence_key(file_field: str) -> tuple[str, int] | None:
    match = STEM_RE.match(Path(file_field).stem)
    if not match:
        return None
    return match.group("bucket").lower(), int(match.group("number"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="folder of the new speaker's recordings")
    parser.add_argument("--speaker", required=True, help="label for the new speaker, e.g. D")
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    entries = read_manifest(args.manifest)
    if any(e.get("speaker") == args.speaker for e in entries):
        raise SystemExit(f"speaker {args.speaker!r} is already in the manifest — pick an unused label")

    # One reference entry per sentence, for the ground truth and its metadata.
    by_sentence: dict[tuple[str, int], dict] = {}
    for entry in entries:
        key = sentence_key(entry.get("file", ""))
        if key and key not in by_sentence and entry.get("speaker"):
            by_sentence[key] = entry

    found = sorted(
        (p for p in args.source.rglob("*") if p.is_file() and p.suffix.lower() in AUDIO_SUFFIXES),
        key=lambda p: (str(p.parent).lower(), p.name.lower()),
    )
    if not found:
        raise SystemExit(f"no audio files under {args.source}")

    takes: dict[tuple[str, int], int] = defaultdict(int)
    new_rows: list[dict] = []
    unmatched: list[Path] = []

    for source in found:
        key = sentence_key(source.name)
        reference = by_sentence.get(key) if key else None
        if reference is None:
            unmatched.append(source)
            continue
        takes[key] += 1
        take = takes[key]
        bucket, number = key
        target_name = f"{bucket}_{number:02d}_{args.speaker}{take}{source.suffix.lower()}"
        row = {
            "file": f"{CLIPS_DIRNAME}/{target_name}",
            "language": reference["language"],
            "bucket": reference["bucket"],
            "text": reference["text"],
        }
        for optional in ("terms", "place_name"):
            if optional in reference:
                row[optional] = reference[optional]
        row["speaker"] = args.speaker
        row["shared_core"] = reference.get("shared_core", False)
        row["take"] = take
        new_rows.append(row)
        if not args.dry_run:
            shutil.copy2(source, args.manifest.parent / CLIPS_DIRNAME / target_name)

    repeated = {key: count for key, count in takes.items() if count > 1}
    print(f"source     {args.source}")
    print(f"speaker    {args.speaker}")
    print(f"matched    {len(new_rows)} files to {len(takes)} distinct sentences")
    if repeated:
        print(f"repeats    {len(repeated)} sentences recorded more than once "
              f"(max {max(repeated.values())} takes) — kept as takes of one speaker")
    if unmatched:
        print(f"UNMATCHED  {len(unmatched)} files did not match any sentence in the manifest:")
        for path in unmatched[:10]:
            print(f"             {path.name}")
        print("           rename them to the sheet's filenames, or they are silently left out")

    if args.dry_run:
        print("\ndry run — nothing copied, manifest unchanged")
        return

    # Noisy clips are derived, so drop any stale ones for this speaker and re-derive after.
    kept = [e for e in entries if not (e.get("speaker") == args.speaker)]
    lines = [json.dumps(row, ensure_ascii=False) for row in [*kept, *new_rows]]
    args.manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nmanifest -> {args.manifest} ({len(lines)} lines)")
    print("next: python -X utf8 scripts/augment_stt_noise.py --noise synthetic")


if __name__ == "__main__":
    main()
