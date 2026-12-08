"""Merge several STT benchmark result files into one report.

    python -X utf8 scripts/merge_stt_reports.py outputs/stt_benchmark_A.json outputs/stt_benchmark_B.json
    python -X utf8 scripts/merge_stt_reports.py A.json B.json --order large-v3-turbo,large-v3,medium

Why this exists: `stt_benchmark.py` renders its tables from the models of a single run, so a
model added later — or one that has to be re-run after a fix — would otherwise be stuck in a
report of its own, and two tables on two pages compare nothing. Merging is only honest when
every input ran against the same manifest, so that is checked rather than assumed.

The merged file is written with a fresh timestamp next to the inputs, through the same
`write_report` the benchmark itself uses, so the merged report and a native one cannot drift
apart in layout or in what they explain.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from stt_benchmark import write_report  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="+", type=Path, help="stt_benchmark_*.json files to merge")
    parser.add_argument("--order", help="comma-separated model names, in the order to table them")
    args = parser.parse_args()

    manifests: set[str] = set()
    merged: dict[str, dict] = {}
    for path in args.results:
        if not path.exists():
            print(f"missing {path}", file=sys.stderr)
            return 1
        payload = json.loads(path.read_text(encoding="utf-8"))
        manifests.add(payload["manifest"])
        for result in payload["results"]:
            name = result["model"]
            # Later files win, so re-running one model after a fix is the documented way to
            # replace its row rather than a special case.
            if name in merged:
                print(f"  {name}: replaced by the row from {path.name}")
            merged[name] = result

    if len(manifests) > 1:
        print("refusing to merge runs from different manifests:", file=sys.stderr)
        for manifest in sorted(manifests):
            print(f"  {manifest}", file=sys.stderr)
        return 1

    order = args.order.split(",") if args.order else list(merged)
    unknown = [name for name in order if name not in merged]
    if unknown:
        print(f"--order names not present in the inputs: {', '.join(unknown)}", file=sys.stderr)
        return 1
    results = [merged[name] for name in order] + [r for n, r in merged.items() if n not in order]

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    write_report(results, Path(manifests.pop()), stamp)
    print(f"merged {len(results)} models: {', '.join(r['model'] for r in results)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
