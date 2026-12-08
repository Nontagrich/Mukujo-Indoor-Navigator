#!/usr/bin/env python3
"""Build the STT test set: what a *visitor* says to the kiosk (BENCHMARK_PLAN.md §1).

Why this replaces the old set
-----------------------------
The seed clip set was five recordings of what the *kiosk says back* — "ขออภัยครับ ตอนนี้ยัง
ไม่มีข้อมูลนี้ในระบบ". Nothing in production ever transcribes that: the microphone only ever
hears the visitor's question. Measuring on kiosk output tests the wrong distribution, and it
tested it on one speaker in a quiet room, in a venue ("One Bangkok") this project no longer
models. Every number that came out of it was answering a question nobody asked.

This generator writes the questions instead, drawn from the same intent mix as the 200-case
LLM benchmark, so the two halves of the pipeline are measured on the same visitor.

Grounded, not hardcoded
-----------------------
Shop names, product names and floors come from the live directory at build time, so
`terms` and `place_name` cannot drift out of date when the mock content is regenerated —
the same property that makes the LLM benchmark's ground truth trustworthy. The sentence
frames are hand-written because they have to be natural to say out loud.

Outputs
-------
    benchmarks/stt/manifest.jsonl      one line per clip, with the filename to record it as
    benchmarks/stt/recording_sheet.md  what to say, who says it, what to save it as

Recording the audio is the human part. Everything downstream of it is automated:
`scripts/augment_stt_noise.py` derives the noisy variants, `scripts/stt_benchmark.py`
scores them.

Usage:
    python -X utf8 scripts/build_stt_manifest.py
    python -X utf8 scripts/build_stt_manifest.py --speakers A,B,C --seed 7
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent
sys.path.insert(0, str(REPO_ROOT))

import Routing_Map_Prototype.scripts.grand_quartier_kiosk_api as api  # noqa: E402

OUT_DIR = ROOT / "benchmarks" / "stt"
CLIPS_DIRNAME = "clips"

# Sentences every speaker records, so per-speaker WER can be compared on identical text.
# Without an overlapping core, speaker and sentence are confounded and "speaker B is worse"
# is indistinguishable from "speaker B drew the harder lines".
SHARED_CORE = 10


def tenants_with_products() -> list[dict]:
    return [
        tenant
        for tenant in api.tools.mock_directory["tenants"]
        if tenant.get("products") and tenant.get("unit_id") in api.tools.places_by_id
    ]


def pick(items: list, count: int, rng: random.Random) -> list:
    """Sample without replacement, and without failing when the directory is smaller than
    the ask — a shrunken mock directory should produce a shorter sheet, not a crash."""
    if count >= len(items):
        return list(items)
    return rng.sample(items, count)


def display(tenant: dict) -> str:
    return tenant.get("display_name") or tenant.get("name_en") or tenant.get("name_th") or ""


def product_name(tenant: dict, rng: random.Random, *, thai: bool) -> str:
    product = rng.choice(tenant["products"])
    if thai:
        return product.get("name_th") or product.get("name_en") or ""
    return product.get("name_en") or product.get("name_th") or ""


def build_entries(rng: random.Random) -> list[dict]:
    """One entry per sentence. `file` is filled in later, once speakers are assigned."""
    shops = tenants_with_products()
    entries: list[dict] = []

    def add(bucket: str, language: str, text: str, *, terms: list[str] | None = None, place: str | None = None) -> None:
        entry: dict = {"bucket": bucket, "language": language, "text": text}
        if terms:
            entry["terms"] = terms
        if place:
            entry["place_name"] = place
        entries.append(entry)

    # --- thai: full questions, no English in them at all -------------------------------
    for text in [
        "ห้องน้ำอยู่ตรงไหนครับ",
        "ที่จอดรถคิดเงินยังไงคะ",
        "ห้างเปิดถึงกี่โมง",
        "มีร้านอาหารไทยแนะนำไหมครับ",
        "อยากได้ร้านกาแฟใกล้ ๆ ตรงนี้",
        "ตอนนี้มีโปรโมชั่นอะไรบ้างคะ",
        "ขอทางไปลิฟต์หน่อยครับ",
        "มีร้านขายยาไหมคะ",
        "วันนี้มีกิจกรรมอะไรในห้างบ้างครับ",
        "ทำกระเป๋าหายต้องไปแจ้งที่ไหนคะ",
    ]:
        add("thai", "th", text)

    # Thai price questions, with a real product so the answer is checkable end to end.
    for tenant in pick([shop for shop in shops if shop.get("name_th")], 2, rng):
        add("thai", "th", f"{product_name(tenant, rng, thai=True)}ราคาเท่าไหร่คะ")

    # --- english: same intents, spoken by Thai speakers ---------------------------------
    for text in [
        "Where is the nearest restroom?",
        "What time does the mall close today?",
        "Can you show me the way to the food court?",
        "Are there any promotions today?",
        "I am looking for a pharmacy.",
        "How much is parking here?",
        "Is there a coffee shop on this floor?",
        "I lost my wallet, where do I report it?",
        "Which shops are having a sale?",
        "Do you have free Wi-Fi in the mall?",
    ]:
        add("english", "en", text)

    # --- code_switch: Thai sentence carrying an English shop name -----------------------
    # This is the bucket the kiosk actually lives or dies on: the shop name has to survive
    # transcription in Latin script or search_poi cannot find it. place_name activates the
    # product-level "resolvable" score.
    frames_th = [
        "พาไป {shop} หน่อยครับ",
        "{shop} อยู่ชั้นไหนคะ",
        "{shop} เปิดกี่โมงครับ",
        "{shop} มีโปรโมชั่นอะไรบ้างคะ",
        "ขอเส้นทางไป {shop} ครับ",
        "{shop} ขายอะไรบ้างคะ",
    ]
    for frame, tenant in zip(frames_th, pick(shops, len(frames_th), rng)):
        name = display(tenant)
        add("code_switch", "th", frame.format(shop=name), terms=[name], place=name)

    # An English product name inside a Thai question — the other half of code-switching.
    for tenant in pick(shops, 2, rng):
        name = display(tenant)
        item = product_name(tenant, rng, thai=False)
        add("code_switch", "th", f"{name} มี {item} ขายไหมคะ", terms=[name, item], place=name)

    # --- fragment: one to three words, no sentence around them --------------------------
    # Short utterances are where language auto-detect fails most, and a kiosk visitor who
    # walks up and says one word is not an edge case.
    for text, language in [
        ("ห้องน้ำ", "th"),
        ("ที่จอดรถ", "th"),
        ("โปรโมชั่น", "th"),
        ("ร้านกาแฟ", "th"),
        ("toilet", "en"),
        ("food court", "en"),
        ("parking", "en"),
    ]:
        add("fragment", language, text)

    for tenant in pick(shops, 3, rng):
        name = display(tenant)
        add("fragment", "th", name, terms=[name], place=name)

    return entries


def assign_files(entries: list[dict], speakers: list[str], rng: random.Random) -> list[dict]:
    """Round-robin the sentences across speakers, then have every speaker also record the
    shared core. Returns one row per clip to record."""
    rows: list[dict] = []
    core_indices = set(rng.sample(range(len(entries)), min(SHARED_CORE, len(entries))))
    for index, entry in enumerate(entries):
        assigned = speakers if index in core_indices else [speakers[index % len(speakers)]]
        for speaker in assigned:
            row = dict(entry)
            row["speaker"] = speaker
            row["shared_core"] = index in core_indices
            row["file"] = f"{CLIPS_DIRNAME}/{entry['bucket']}_{index + 1:02d}_{speaker}.wav"
            rows.append(row)
    return rows


def carry_forward(path: Path) -> list[dict]:
    """Manifest lines this generator did not produce — the five legacy clips, and any noisy
    variants already derived from real recordings. Regenerating the sheet must not delete
    audio somebody recorded, so anything outside the generated clips/ tree is kept as-is.
    """
    if not path.exists():
        return []
    kept = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        entry = json.loads(line)
        if str(entry.get("file", "")).startswith(f"{CLIPS_DIRNAME}/"):
            continue
        # The legacy clips are kiosk output, not visitor speech. Left in their original
        # thai/code_switch buckets they would be averaged into the new numbers, and a WER
        # reported for "what visitors say" would partly be measuring what the kiosk says.
        if entry.get("bucket") != "noisy" and "speaker" not in entry:
            entry["bucket"] = "legacy"
        kept.append(entry)
    return kept


def write_manifest(rows: list[dict], path: Path) -> None:
    field_order = ["file", "language", "bucket", "text", "terms", "place_name", "speaker", "shared_core"]
    lines = []
    for row in [*rows, *carry_forward(path)]:
        ordered = {key: row[key] for key in field_order if key in row}
        ordered.update({key: value for key, value in row.items() if key not in field_order})
        lines.append(json.dumps(ordered, ensure_ascii=False))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_sheet(rows: list[dict], speakers: list[str], path: Path) -> None:
    by_speaker: dict[str, list[dict]] = {speaker: [] for speaker in speakers}
    for row in rows:
        by_speaker[row["speaker"]].append(row)

    lines = [
        "# STT recording sheet",
        "",
        "Generated by `scripts/build_stt_manifest.py` — regenerate it rather than editing by hand.",
        "",
        f"{len(rows)} clips, {len(speakers)} speakers. Read each line **as a visitor asking the kiosk**,",
        "at normal speaking pace. Do not read the row number or the filename aloud.",
        "",
        "## How to record",
        "",
        "- Phone or the kiosk microphone, not a studio mic — the benchmark should hear what the kiosk hears.",
        "- Mono WAV, 16 kHz or better. Any format PyAV decodes also works (.m4a, .mp3, .webm).",
        f"- Save into `benchmarks/stt/{CLIPS_DIRNAME}/` using exactly the filename in the table.",
        "- One question per file. Leave the room noise as it is; do not re-record to get a cleaner take.",
        "- If you misspeak, either re-record that line or fix the `text` field in `manifest.jsonl`",
        "  to match what you actually said. The ground truth must describe the audio, not the plan.",
        "",
        "Lines marked **core** are recorded by every speaker on purpose: they are the only way to",
        "compare speakers on identical text instead of on whatever lines they happened to draw.",
        "",
    ]
    for speaker in speakers:
        speaker_rows = by_speaker[speaker]
        lines += [
            f"## Speaker {speaker} — {len(speaker_rows)} clips",
            "",
            "| # | Bucket | Say this | Save as |",
            "| --- | --- | --- | --- |",
        ]
        for index, row in enumerate(speaker_rows, 1):
            bucket = f"{row['bucket']} **core**" if row.get("shared_core") else row["bucket"]
            lines.append(f"| {index} | {bucket} | {row['text']} | `{Path(row['file']).name}` |")
        lines.append("")

    lines += [
        "## After recording",
        "",
        "```bash",
        "python -X utf8 scripts/augment_stt_noise.py          # adds 15 dB and 5 dB SNR copies",
        "python -X utf8 scripts/stt_benchmark.py --models large-v3-turbo,large-v3,medium",
        "```",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--speakers", default="A,B,C", help="speaker labels, comma separated")
    parser.add_argument("--seed", type=int, default=20260816)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args()

    speakers = [s.strip() for s in args.speakers.split(",") if s.strip()]
    if len(speakers) < 3:
        print("!! fewer than 3 speakers: per-speaker variance will not be measurable")

    rng = random.Random(args.seed)
    entries = build_entries(rng)
    rows = assign_files(entries, speakers, rng)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / CLIPS_DIRNAME).mkdir(exist_ok=True)
    manifest_path = args.out / "manifest.jsonl"
    sheet_path = args.out / "recording_sheet.md"
    write_manifest(rows, manifest_path)
    write_sheet(rows, speakers, sheet_path)

    buckets: dict[str, int] = {}
    for row in rows:
        buckets[row["bucket"]] = buckets.get(row["bucket"], 0) + 1
    print(f"{len(entries)} sentences -> {len(rows)} clips to record")
    for bucket, count in sorted(buckets.items()):
        print(f"  {bucket:12s} {count}")
    print(f"saved -> {manifest_path}")
    print(f"saved -> {sheet_path}")


if __name__ == "__main__":
    main()
