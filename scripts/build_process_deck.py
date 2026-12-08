"""Build the process deck — the whole experimental record, not the pitch — in Thai and English.

    python -X utf8 scripts/build_process_deck.py            # both languages
    python -X utf8 scripts/build_process_deck.py --lang en  # one of them

Different audience from `build_pitch_deck.py`. The pitch has ten minutes and argues
one thing; this deck is read rather than performed, and covers where the map data
came from, how the route graph was built, how each test set was designed, what the
results mean, what broke, and what it all concludes.

It reuses `scripts/pitch_deck_shell.html` so every deck shares one stylesheet and one
set of keyboard controls, and it follows the same three-file split as the pitch deck —
one language-neutral shell plus one slide file per language — so a layout fix lands in
one place. Every slide carries `data-budget="0"`, which the shell reads as "not a timed
pitch" and renders a slide counter instead of a clock.

Charts are inlined as data URIs for the same reason as the pitch deck: a single file
that opens anywhere, with the Thai rasterised so it survives on a machine that has no
`Leelawadee UI`. The screenshots are language-neutral and shared by both builds.

Regenerate the charts first if a benchmark has been re-run:

    python -X utf8 scripts/make_poster_charts.py
"""

from __future__ import annotations

import argparse
import base64
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
CHARTS = ROOT / "outputs" / "poster_charts"

SHELL = SCRIPTS / "pitch_deck_shell.html"
OUT_DIR = ROOT / "outputs"

# Chart stems; the language suffix is appended per build.
CHART_SLOTS = {
    "__CHART_STT__": "stt_bilingual_gate",
    "__CHART_TIERS__": "llm_difficulty_tiers", "__CHART_SCENARIO__": "llm_by_scenario",
    "__CHART_TTS__": "tts_replied_vs_read",
}

# The downscaled WebP copies, not the full-size PNGs: the originals are captured at
# device scale 2 and total ~6 MB, which base64 would push past the artifact size cap.
# scripts/export_prototype_images.py writes both. Screenshots carry no prose, so both
# language builds embed the same files.
IMAGES = ROOT / "outputs" / "prototype_images" / "web"
IMAGE_SLOTS = {
    "__IMG_GRAPH_FULL__": "01_route_graph_full.webp",
    "__IMG_GRAPH_FRONTS__": "02_route_graph_unit_fronts.webp",
    "__IMG_KIOSK_HOME__": "10_kiosk_home.webp",
    "__IMG_KIOSK_SEARCH__": "11_kiosk_search_result.webp",
    "__IMG_KIOSK_ROUTE__": "12_kiosk_route_drawn.webp",
    "__IMG_WEAKNESS__": "13_kiosk_search_weakness.webp",
    "__IMG_PHONE__": "17_phone_handoff.webp",
}

LANGS = {
    "th": {
        "title": "Mukujo Process Record",
        # Leelawadee UI leads because it is the face the Thai charts are rendered in,
        # and it covers both scripts — a stack that falls back per glyph would set the
        # slide text in a different face from the figure sitting beside it.
        "font": '"Leelawadee UI", "Sukhumvit Set", "Thonburi", "Noto Sans Thai", '
                '"Segoe UI", system-ui, -apple-system, sans-serif',
        "help": "← → เลื่อน · Home / End ต้น-ท้าย · คลิกจุดบนแถบเพื่อกระโดด",
        "slide_word": "สไลด์",
        "out": "process_deck_th.html",
    },
    "en": {
        # The English slides still quote Thai test utterances verbatim, so this stack
        # keeps a Thai face in it rather than falling back to whatever the OS picks.
        "title": "Mukujo Process Record (EN)",
        "font": '"Segoe UI", system-ui, -apple-system, "Leelawadee UI", '
                '"Noto Sans Thai", "Helvetica Neue", Arial, sans-serif',
        # Kept short on purpose: the help chip is fixed to the bottom-right corner, so a
        # long string here starts colliding with the longer slide footnotes.
        "help": "← → move · Home / End · click the rail to jump",
        "slide_word": "slide",
        "out": "process_deck_en.html",
    },
}


def build(lang: str) -> int:
    spec = LANGS[lang]
    slides_path = SCRIPTS / f"process_deck_slides_{lang}.html"

    for path in (SHELL, slides_path):
        if not path.exists():
            print(f"missing source: {path}", file=sys.stderr)
            return 1

    html = SHELL.read_text(encoding="utf-8")
    html = html.replace("__TITLE__", spec["title"])
    html = html.replace("__FONT_STACK__", spec["font"])
    html = html.replace("__HELP__", spec["help"])
    html = html.replace("__SLIDE_WORD__", spec["slide_word"])
    html = html.replace("__SLIDES__", slides_path.read_text(encoding="utf-8").rstrip())

    print(f"[{lang}]")
    sources = [
        ({token: f"{stem}_{lang}.png" for token, stem in CHART_SLOTS.items()},
         CHARTS, "image/png", "scripts/make_poster_charts.py"),
        (IMAGE_SLOTS, IMAGES, "image/webp", "scripts/export_prototype_images.py"),
    ]
    embedded = 0
    for slots, folder, mime, how in sources:
        for token, filename in slots.items():
            asset = folder / filename
            if not asset.exists():
                print(f"  missing {asset} — run {how}", file=sys.stderr)
                return 1
            if token not in html:
                print(f"  slot {token} is not in the slides", file=sys.stderr)
                return 1
            raw = asset.read_bytes()
            html = html.replace(token, f"data:{mime};base64," + base64.b64encode(raw).decode("ascii"))
            embedded += len(raw)
            print(f"  {token:22} {filename:34} {len(raw) / 1024:7.1f} KB")
    print(f"  {'':22} {'embedded total':34} {embedded / 1024 / 1024:7.2f} MB")

    left = [t for t in ("__TITLE__", "__FONT_STACK__", "__SLIDES__", "__HELP__", "__SLIDE_WORD__")
            if t in html]
    if left:
        print(f"  unfilled slots: {', '.join(left)}", file=sys.stderr)
        return 1

    out = OUT_DIR / spec["out"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"  wrote {out.relative_to(ROOT)}  ({out.stat().st_size / 1024 / 1024:.2f} MB)\n")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lang", choices=[*LANGS, "both"], default="both")
    args = parser.parse_args()

    langs = list(LANGS) if args.lang == "both" else [args.lang]
    return max(build(lang) for lang in langs)


if __name__ == "__main__":
    raise SystemExit(main())
