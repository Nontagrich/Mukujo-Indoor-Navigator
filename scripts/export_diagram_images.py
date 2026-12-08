"""Render every Mermaid block in the project's diagram documents to PNG and SVG.

    python -X utf8 scripts/export_diagram_images.py
    python -X utf8 scripts/export_diagram_images.py --doc architecture
    python -X utf8 scripts/export_diagram_images.py --doc process --only 7 11 --scale 3

A slide cannot embed a fenced code block, so the diagrams have to become image files
before they are any use in a deck. This drives the real Mermaid library in a headless
Chromium rather than shelling out to `mmdc`: the same browser Playwright already installs
for scripts/capture_prototype_shots.py, so there is nothing extra to set up beyond the
one npm package, and a diagram that fails here fails for the same reason it would fail
in a reader's Markdown viewer.

Doubles as a syntax gate. `mermaid.parse()` accepts things that render wrong — markup that
leaks through as literal text is the common one — so each diagram is rendered and its
output inspected, not merely parsed. Run it after editing either document; a broken diagram
in a committed .md is only ever discovered by the person reading it.

Needs Node (for the mermaid package, installed on first run into outputs/.mermaid/) and
Playwright's Chromium (`python -m playwright install chromium`).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "outputs" / ".mermaid"

MERMAID_VERSION = "11"
# Markup that must not survive into the rendered text. Mermaid honours <br/> and <b> inside
# quoted labels but not everywhere, and a label that shows "<b>" to the reader is a bug.
LEAKED_MARKUP = ("<br/>", "<br>", "&nbsp;", "<b>", "</b>", "<i>", "</i>")


def npm() -> str | None:
    return shutil.which("npm") or shutil.which("npm.cmd")


def ensure_mermaid() -> Path:
    """Return the path to mermaid's UMD bundle, installing it on first run."""
    bundle = CACHE / "node_modules" / "mermaid" / "dist" / "mermaid.min.js"
    if bundle.exists():
        return bundle
    tool = npm()
    if tool is None:
        sys.exit("npm not found — install Node, or paste the blocks into https://mermaid.live")
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / "package.json").write_text(json.dumps({"private": True}), encoding="utf-8")
    print(f"installing mermaid@{MERMAID_VERSION} into {CACHE.relative_to(ROOT)} (first run only)")
    subprocess.run(
        [tool, "install", f"mermaid@{MERMAID_VERSION}", "--no-audit", "--no-fund", "--silent"],
        cwd=CACHE,
        check=True,
    )
    if not bundle.exists():
        sys.exit(f"npm finished but {bundle} is missing")
    return bundle


# One entry per diagram document: where it lives, where its images go, and the ASCII file
# names in document order. The names live here because DIAGRAMS.md has Thai headings and
# transliterating them would be guesswork; SOFTWARE_ARCHITECTURE.md follows the same shape so
# there is one way to add a document rather than two. A count mismatch against the blocks
# actually found is what catches a list drifting out of sync with its file.
DOCUMENTS = {
    "process": {
        "source": ROOT / "DIAGRAMS.md",
        "out": ROOT / "outputs" / "diagram_images",
        "names": (
            "overview",
            "offline-data-pipeline",
            "route-graph-build",
            "runtime-question-flow",
            "voice-turn-sequence",
            "intent-classification",
            "rag-hybrid-search",
            "embedding-index-build",
            "llm-and-answer-cache",
            "routing-dijkstra",
            "database-er",
            "database-dual-backend",
            "pluggable-providers",
            "tts-voice-routing",
            "qr-phone-handoff",
            "session-state",
            "benchmark-methodology",
            "tests-and-gates",
            "deployment-docker",
            "done-and-open",
        ),
    },
    "slide": {
        "source": ROOT / "SLIDE_ARCHITECTURE.md",
        "out": ROOT / "outputs" / "slide_architecture",
        "names": ("simple", "balanced", "detailed"),
    },
    "architecture": {
        "source": ROOT / "SOFTWARE_ARCHITECTURE.md",
        "out": ROOT / "outputs" / "architecture_images",
        "names": (
            "container-view",
            "layered-architecture",
            "module-dependencies",
            "runtime-components",
            "request-through-layers",
            "extension-points",
            "data-stores",
            "frontend-structure",
            "deployment-topologies",
        ),
    },
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--doc",
        choices=(*DOCUMENTS, "all"),
        default="all",
        help="which diagram document to export (default: all of them)",
    )
    parser.add_argument("--only", nargs="*", type=int, help="1-based diagram numbers to export")
    parser.add_argument("--scale", type=float, default=2.0, help="PNG device scale (default 2)")
    parser.add_argument("--theme", default="neutral", help="mermaid theme (default neutral)")
    args = parser.parse_args()

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("playwright not installed — pip install playwright && python -m playwright install chromium")

    selected = list(DOCUMENTS) if args.doc == "all" else [args.doc]
    if args.only and len(selected) > 1:
        sys.exit("--only needs a single --doc: diagram numbers mean different things per document")

    plans = []
    for key in selected:
        spec = DOCUMENTS[key]
        source = spec["source"]
        if not source.exists():
            sys.exit(f"missing {source}")
        blocks = re.findall(r"```mermaid\n(.*?)```", source.read_text(encoding="utf-8"), re.S)
        if not blocks:
            sys.exit(f"no mermaid blocks found in {source.name}")
        if len(blocks) != len(spec["names"]):
            sys.exit(
                f"{source.name} has {len(blocks)} diagrams but DOCUMENTS['{key}'] lists "
                f"{len(spec['names'])} names — add or remove an entry so the exported files "
                "keep their meaning"
            )
        plans.append((key, spec, blocks))

    bundle = ensure_mermaid()
    written = failed = 0

    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page(
            viewport={"width": 1800, "height": 1200},
            device_scale_factor=args.scale,
        )
        page.set_content(
            "<!doctype html><html><body style='margin:0;padding:20px;background:#FFFFFF'>"
            "<div id='out'></div></body></html>"
        )
        page.add_script_tag(path=str(bundle))
        page.evaluate("theme => mermaid.initialize({startOnLoad: false, theme})", args.theme)

        for key, spec, blocks in plans:
            out = spec["out"]
            out.mkdir(parents=True, exist_ok=True)
            wanted = set(args.only) if args.only else set(range(1, len(blocks) + 1))
            print(f"\n{spec['source'].name} -> {out.relative_to(ROOT)}")

            for index, source_text in enumerate(blocks, start=1):
                if index not in wanted:
                    continue
                name = f"{index:02d}-{spec['names'][index - 1]}"
                # The render id must be unique across documents, or a second document reusing
                # 'd1' silently renders into the first one's leftover element.
                result = page.evaluate(
                    """async ([src, id]) => {
                        try {
                            const { svg } = await mermaid.render(id, src);
                            document.getElementById('out').innerHTML = svg;
                            const el = document.querySelector('#out svg');
                            return { svg, text: el.textContent, error: null };
                        } catch (e) {
                            return { svg: '', text: '', error: String(e && e.message ? e.message : e) };
                        }
                    }""",
                    [source_text, f"d-{key}-{index}"],
                )
                if result["error"]:
                    failed += 1
                    print(f"  [{index:2}] FAILED  {name}")
                    for line in result["error"].splitlines()[:4]:
                        print(f"         {line}")
                    continue

                leaked = [token for token in LEAKED_MARKUP if token in result["text"]]
                (out / f"{name}.svg").write_text(result["svg"], encoding="utf-8")
                page.locator("#out svg").screenshot(path=str(out / f"{name}.png"))
                size = (out / f"{name}.png").stat().st_size / 1024
                written += 1
                note = f"  ** literal markup in output: {', '.join(leaked)}" if leaked else ""
                if leaked:
                    failed += 1
                print(f"  [{index:2}] {name:42} {size:7.0f} KB{note}")

        browser.close()

    print(f"\nwrote {written} diagrams (PNG at {args.scale}x + SVG)")
    if failed:
        print(f"{failed} need attention — fix the source document and rerun", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
