#!/usr/bin/env python3
"""Render the STT recording sheet as a PDF a person can actually read while speaking.

The Markdown sheet is fine on screen for a developer and useless in a recording session: the
lines are set in a table at body size, the filename competes with the sentence, and there is
nowhere to tick off what you have already said. This lays the same manifest out for the eye
that is about to read it aloud — one sentence per row at reading size, the filename demoted to
the margin, a checkbox per line, and a page break between speakers so each person gets their
own pages to hold.

Chromium renders it (Playwright is already a dev dependency) rather than a PDF library,
because Thai needs a shaping engine and a browser has one. Any font substitution is therefore
the same substitution the kiosk itself would make.

Usage:
    python -X utf8 scripts/build_recording_pdf.py
    python -X utf8 scripts/build_recording_pdf.py --out somewhere/else.pdf --keep-html
"""

from __future__ import annotations

import argparse
import html
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "benchmarks" / "stt" / "manifest.jsonl"
DEFAULT_OUT = ROOT / "benchmarks" / "stt" / "recording_sheet.pdf"

# Roughly how long one line takes including the pause before and after, and the occasional
# retake. Used only to tell a speaker what they are signing up for.
SECONDS_PER_LINE = 25

BUCKET_LABEL = {
    "thai": "Thai",
    "english": "English",
    "code_switch": "Thai + English name",
    "fragment": "Fragment",
}

BUCKET_HINT = {
    "thai": "A normal question, at normal pace.",
    "english": "Your natural English. A Thai accent is wanted, not a problem.",
    "code_switch": "Say the shop name the way you would in a Thai sentence — do not spell it out.",
    "fragment": "Just the words. No sentence around them, no trailing ครับ or คะ.",
}

CSS = """
@page { size: A4; margin: 16mm 15mm 14mm; }

:root {
  --ink: #14181b;
  --ink-2: #4a545b;
  --ink-3: #8a959c;
  --rule: #d5dbdf;
  --accent: #0d6e62;
  --core: #8a4b00;
}

* { box-sizing: border-box; }

body {
  margin: 0;
  color: var(--ink);
  background: #fff;
  font-family: "Segoe UI", "Leelawadee UI", Tahoma, sans-serif;
  font-size: 10.5pt;
  line-height: 1.5;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}

h1 {
  font-size: 26pt;
  line-height: 1.1;
  letter-spacing: -0.02em;
  margin: 0 0 6pt;
}

h2 {
  font-size: 17pt;
  letter-spacing: -0.01em;
  margin: 0;
}

p { margin: 0; }

.label {
  font-size: 7.5pt;
  font-weight: 600;
  letter-spacing: 0.11em;
  text-transform: uppercase;
  color: var(--ink-3);
}

/* ---- cover ---- */

.cover { page-break-after: always; }

.cover .lede {
  font-size: 12pt;
  color: var(--ink-2);
  max-width: 150mm;
  margin-bottom: 14pt;
}

.rules {
  border-top: 2pt solid var(--ink);
  padding-top: 10pt;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12pt 18pt;
}

.rule-item { break-inside: avoid; }
.rule-item h3 { font-size: 11pt; margin: 0 0 2pt; }
.rule-item p { font-size: 9.5pt; color: var(--ink-2); }

.warn {
  margin-top: 14pt;
  border-left: 3pt solid var(--core);
  padding: 8pt 0 8pt 10pt;
  font-size: 10pt;
  color: var(--ink-2);
}

.warn b { color: var(--ink); }

/* ---- speaker section ---- */

.speaker { page-break-before: always; }

.speaker-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10pt;
  border-bottom: 2pt solid var(--ink);
  padding-bottom: 6pt;
  margin-bottom: 4pt;
}

.speaker-meta { font-size: 9.5pt; color: var(--ink-2); }

.group { margin-top: 12pt; }

/* Groups run 5-8 lines, so keeping one whole was leaving a third of a page blank and pushing
   every speaker onto a second sheet. Individual lines stay unbreakable, and a heading is
   never left stranded at the foot of a page. */
.group-head {
  display: flex;
  align-items: baseline;
  gap: 8pt;
  border-bottom: 0.75pt solid var(--rule);
  padding-bottom: 3pt;
  margin-bottom: 2pt;
  break-after: avoid-page;
  break-inside: avoid;
}

.group-head .label { color: var(--accent); }
.group-hint { font-size: 9pt; color: var(--ink-3); }

.line {
  display: grid;
  grid-template-columns: 7mm 9mm 1fr 34mm;
  align-items: start;
  gap: 0 4pt;
  padding: 7pt 0;
  border-bottom: 0.5pt solid var(--rule);
  break-inside: avoid;
}

.tick {
  width: 4.5mm;
  height: 4.5mm;
  margin-top: 3.5pt;
  border: 1pt solid var(--ink-3);
  border-radius: 1pt;
}

.num {
  font-size: 11pt;
  font-weight: 600;
  color: var(--ink-3);
  font-variant-numeric: tabular-nums;
  padding-top: 2pt;
}

.say {
  font-size: 16pt;
  line-height: 1.45;
  font-weight: 500;
}

.say.core { color: var(--core); }

.core-tag {
  display: inline-block;
  font-size: 7.5pt;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--core);
  border: 0.75pt solid var(--core);
  border-radius: 2pt;
  padding: 0 3pt;
  vertical-align: 0.28em;
  margin-left: 5pt;
}

.file {
  font-family: Consolas, "Cascadia Mono", monospace;
  font-size: 8pt;
  color: var(--ink-3);
  text-align: right;
  padding-top: 5pt;
  word-break: break-all;
}

.foot {
  margin-top: 16pt;
  padding-top: 8pt;
  border-top: 0.75pt solid var(--rule);
  font-size: 9pt;
  color: var(--ink-3);
}
"""


def load_rows(manifest: Path) -> list[dict]:
    rows = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        entry = json.loads(line)
        # Legacy clips are already recorded and are kiosk output, not visitor speech.
        if entry.get("speaker"):
            rows.append(entry)
    return rows


def cover_html(rows: list[dict], speakers: list[str]) -> str:
    per_speaker = len(rows) // max(1, len(speakers))
    minutes = round(per_speaker * SECONDS_PER_LINE / 60)
    rules = [
        ("Use a phone", "Not a studio microphone. The benchmark should hear what the kiosk hears."),
        ("One question per file", "Save each take under the filename printed on its line."),
        ("Speak as a visitor", "You are asking the kiosk, not reading a script to it."),
        ("Keep the room as it is", "Do not chase silence. Noise is added later, on purpose."),
        ("Do not read the extras", "The number, the filename and the tag are for you, not the microphone."),
        ("Pause around each take", "Half a second of silence before you start and after you stop."),
    ]
    items = "".join(
        f'<div class="rule-item"><h3>{html.escape(title)}</h3><p>{html.escape(body)}</p></div>'
        for title, body in rules
    )
    return f"""
<section class="cover">
  <span class="label">Mukujo kiosk &middot; speech-to-text benchmark</span>
  <h1>Recording sheet</h1>
  <p class="lede">
    {len(rows)} clips across {len(speakers)} speakers &mdash; about {per_speaker} lines
    and {minutes} minutes each. These are the questions real visitors ask a mall kiosk. How
    they are said is the measurement, so say them the way you would actually say them.
  </p>
  <div class="rules">{items}</div>
  <div class="warn">
    <p><b>If you misspeak, it is not a problem &mdash; but tell us.</b> Either record that line
    again, or say what you actually said and we will correct the written text to match. The
    written text has to describe the audio, not the plan. A clip scored against a sentence
    nobody said makes every number on this benchmark wrong.</p>
  </div>
  <div class="warn">
    <p><b>Lines marked <span class="core-tag">core</span> are said by all three speakers.</b>
    That is deliberate: identical sentences are the only way to compare voices instead of
    comparing whichever lines each person happened to get.</p>
  </div>
</section>
"""


def speaker_html(speaker: str, rows: list[dict]) -> str:
    minutes = round(len(rows) * SECONDS_PER_LINE / 60)
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[row["bucket"]].append(row)

    blocks = []
    number = 0
    for bucket in ("thai", "english", "code_switch", "fragment"):
        if bucket not in groups:
            continue
        lines = []
        for row in groups[bucket]:
            number += 1
            core = ' <span class="core-tag">core</span>' if row.get("shared_core") else ""
            say_class = "say core" if row.get("shared_core") else "say"
            lines.append(
                f'<div class="line">'
                f'<div class="tick"></div>'
                f'<div class="num">{number}</div>'
                f'<div class="{say_class}">{html.escape(row["text"])}{core}</div>'
                f'<div class="file">{html.escape(Path(row["file"]).name)}</div>'
                f"</div>"
            )
        blocks.append(
            f'<div class="group">'
            f'<div class="group-head">'
            f'<span class="label">{html.escape(BUCKET_LABEL.get(bucket, bucket))}</span>'
            f'<span class="group-hint">{html.escape(BUCKET_HINT.get(bucket, ""))}</span>'
            f"</div>" + "".join(lines) + "</div>"
        )

    return f"""
<section class="speaker">
  <div class="speaker-head">
    <h2>Speaker {html.escape(speaker)}</h2>
    <span class="speaker-meta">{len(rows)} clips &middot; about {minutes} minutes</span>
  </div>
  {''.join(blocks)}
  <p class="foot">
    Save every file into <code>benchmarks/stt/clips/</code>. When all three speakers are done,
    one command turns these into the benchmark &mdash; nothing else is needed from you.
  </p>
</section>
"""


def build_html(rows: list[dict]) -> str:
    speakers = sorted({row["speaker"] for row in rows})
    by_speaker: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_speaker[row["speaker"]].append(row)
    sections = [cover_html(rows, speakers)]
    sections += [speaker_html(speaker, by_speaker[speaker]) for speaker in speakers]
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<title>STT recording sheet</title>"
        f"<style>{CSS}</style></head><body>{''.join(sections)}</body></html>"
    )


def render_pdf(html_path: Path, pdf_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(html_path.as_uri(), wait_until="load")
        page.pdf(path=str(pdf_path), format="A4", print_background=True)
        browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--keep-html", action="store_true", help="leave the intermediate HTML next to the PDF")
    args = parser.parse_args()

    rows = load_rows(args.manifest)
    if not rows:
        raise SystemExit(f"no speaker rows in {args.manifest} — run scripts/build_stt_manifest.py first")

    html_path = args.out.with_suffix(".html")
    html_path.write_text(build_html(rows), encoding="utf-8")
    render_pdf(html_path, args.out)
    if not args.keep_html:
        html_path.unlink()

    speakers = sorted({row["speaker"] for row in rows})
    print(f"{len(rows)} clips, {len(speakers)} speakers ({', '.join(speakers)})")
    print(f"saved -> {args.out}")


if __name__ == "__main__":
    main()
