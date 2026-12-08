#!/usr/bin/env python3
"""Render the local-only benchmarks as JPG figures.

Local only, on purpose. The kiosk has to keep working when the venue's network does not, so
the deployable stack is the one that runs on the box: Ollama for the LLM, faster-whisper for
speech-to-text, F5-TTS-THAI and Kokoro for speech. Cloud rows are excluded here rather than
greyed out — a chart that shows a model the project cannot deploy invites a comparison that
does not mean anything.

    1. llm_accuracy_by_difficulty.jpg  grouped bars, 7 models x 4 difficulty tiers
    2. llm_frontier.jpg                scatter, accuracy vs latency, kiosk-usable band
    3. stt_wer_by_bucket.jpg           grouped bars, 8 models x 3 phrase types
    4. stt_worst_case.jpg              bars, worst clip in the set + terms preserved
    5. tts_local.jpg                   small multiples, two engines, three metrics

Colour follows the validated reference palette. Difficulty tiers take an **ordinal** blue ramp
because the tiers are ordered — easy through extreme is a magnitude, and four unrelated hues
would throw that ordering away. Phrase-type buckets take the first three categorical slots,
which are the ones that clear the all-pairs gates.

Usage:  python -X utf8 scripts/make_benchmark_charts.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

import Routing_Map_Prototype.scripts.llm_benchmark as B  # noqa: E402
from Routing_Map_Prototype.scripts.benchmark_scenarios import (  # noqa: E402
    SCENARIO_WEIGHTS,
    SCENARIOS,
    TIERS,
    scenario_of,
)
from Routing_Map_Prototype.scripts.rescore_benchmark import rescore_row  # noqa: E402

OUT = ROOT / "outputs" / "charts"

# Thai has to render. matplotlib's default DejaVu Sans has no Thai glyphs, so any Thai in a
# label or callout comes out as empty boxes — on a poster about a Thai-language kiosk that is
# not a cosmetic problem. Tahoma and Leelawadee UI both cover Thai and Latin in one family.
plt.rcParams["font.family"] = ["Tahoma", "Leelawadee UI", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

# --- design tokens (reference palette, light mode) -------------------------------------
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
INK_3 = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
# Ordinal ramp, one hue light->dark, validated with --ordinal: monotone lightness, visible
# step gaps, light end at 2.06:1 so the "easy" bar never dissolves into the page.
TIER_RAMP = ["#86b6ef", "#5598e7", "#2a78d6", "#184f95"]
# First three categorical slots — the set that clears the all-pairs CVD gates.
CAT = ["#2a78d6", "#eb6834", "#1baf7a", "#8a5cc9"]
GOOD = "#0ca30c"

TITLE_SIZE = 15
SUB_SIZE = 11
LABEL_SIZE = 11
TICK_SIZE = 11
VALUE_SIZE = 10.5

# Provenance footers. A performance claim with no sample size, hardware or date is not
# checkable, and a reader is right to discount it — so each figure carries its own.
METHOD_LLM = (
    "HOW MEASURED   200 kiosk scenarios × 7 models = 1,400 answers, each through the real "
    "answer_kiosk_question pipeline — same prompts and grounded payloads as production.\n"
    "A scenario counts correct only when EVERY check passes: the asked-for fact is stated and matches the "
    "tool payload, no price or time is invented, no shop named that wasn't in the payload.\n"
    "Ground truth is the payload the model was given, read at run time. Deterministic floor with the LLM "
    "switched off: 198/200 — the checks are validated before any model is scored.\n"
    "Ollama on RTX 4060 Laptop, 8 GB VRAM · 2026-08-11 · raw data outputs/llm_bench_parts/*.json · "
    "reproduce with scripts/llm_benchmark.py then scripts/rescore_benchmark.py"
)

METHOD_STT = (
    "HOW MEASURED   365 clips: 120 recordings of four people asking the kiosk, 40 distinct questions, "
    "plus copies mixed to 15 dB and 5 dB SNR.\n"
    "Ten sentences are read by every speaker, so a gap between voices is not a gap between the lines "
    "they happened to draw. Character error rate is the reported\n"
    "metric for Thai: it is written without spaces, so one wrong character re-segments the rest of the "
    "string and inflates word error rate.\n"
    "faster-whisper / transformers on RTX 4060 Laptop, 8 GB VRAM · six Whisper sizes 2026-08-19, "
    "the two Thai-specialised models 2026-08-17 · "
    "raw data outputs/stt_benchmark_*.json\n"
    "LIMITATION   The two Thai-specialised models return no language field at all, so they are absent "
    "from every language-identification number."
)

METHOD_TTS = (
    "HOW MEASURED   10 kiosk sentences per engine. Character error rate measured by transcribing the "
    "synthesised audio back with faster-whisper large-v3 and comparing to the input text.\n"
    "Term survival is the share of shop and place names still intact after that round trip. Warm time "
    "excludes model load. Both engines run on the local GPU, with no network involved.\n"
    "RTX 4060 Laptop, 8 GB VRAM · 2026-08-11 · raw data outputs/tts_benchmark_20260811.json · "
    "reproduce with scripts/tts_benchmark.py"
)


def style(ax, *, xlabel="", ylabel="", grid_axis="x"):
    ax.set_facecolor(SURFACE)
    ax.grid(True, axis=grid_axis, color=GRID, linewidth=0.9, zorder=0)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(AXIS)
    ax.tick_params(colors=INK_3, labelsize=TICK_SIZE, length=0, pad=6)
    if xlabel:
        ax.set_xlabel(xlabel, fontsize=LABEL_SIZE, color=INK_2, labelpad=10)
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=LABEL_SIZE, color=INK_2, labelpad=10)


def heading(fig, title, takeaway, method, *, top=0.80, bottom=0.10):
    """Title, the finding in one sentence, and the provenance footer.

    These figures are meant to be read on a poster with nobody standing next to them to
    explain, so each one carries its own conclusion and its own evidence. The footer is not
    decoration: a performance claim with no sample size, hardware, or date is not checkable,
    and a reader is right to discount it.
    """
    fig.tight_layout(rect=(0, bottom, 1, top))
    fig.text(0.006, 0.988, title, fontsize=TITLE_SIZE, color=INK, fontweight="bold",
             ha="left", va="top")
    fig.text(0.006, 0.905, takeaway, fontsize=13, color=INK, ha="left", va="top",
             linespacing=1.45)
    fig.text(0.006, 0.055, method, fontsize=9.5, color=INK_3, ha="left", va="top",
             linespacing=1.5)


def callout(ax, xy, text, *, at, ha="left", va="center", color=INK_2):
    """Point at the mark that carries the finding.

    `at` is in data coordinates, not an offset in points: the text has to be parked in a
    region of the plot that is actually empty, and only data coordinates can express that.
    An offset from the mark lands wherever the neighbouring bars happen to be.
    """
    ax.annotate(
        text, xy=xy, xytext=at, textcoords="data",
        fontsize=10.5, color=color, linespacing=1.4, ha=ha, va=va, zorder=6,
        arrowprops=dict(arrowstyle="-", color=AXIS, linewidth=1.2,
                        shrinkA=4, shrinkB=6, connectionstyle="arc3,rad=-0.18"),
    )


def bar(ax, y, width, height, color, radius=0.16):
    """Bar with a rounded value end, anchored square to the baseline."""
    if width <= 0:
        return
    pad = min(radius, height / 2)
    ax.add_patch(FancyBboxPatch(
        (0, y - height / 2), max(width - pad, 0.001), height,
        boxstyle=f"round,pad=0,rounding_size={pad}", linewidth=0, facecolor=color, zorder=3))
    ax.add_patch(plt.Rectangle((0, y - height / 2), min(pad, width), height,
                               linewidth=0, facecolor=color, zorder=3))


def legend(ax, colors, labels, **kw):
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=c, linewidth=0) for c in colors]
    ax.legend(handles, labels, frameon=False, fontsize=LABEL_SIZE, labelcolor=INK_2,
              handlelength=1.1, handleheight=1.1, **kw)


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    fig.savefig(path, facecolor=SURFACE, bbox_inches="tight", format="jpg",
                pil_kwargs={"quality": 94, "subsampling": 0})
    plt.close(fig)
    print(f"  {path}")
    return path


# --- data -------------------------------------------------------------------------------


def load_llm():
    B.DIRECTORY_NAMES = B.all_directory_names()
    scenarios = {(s.question, s.language): s for s in B.build_scenario_set()}
    out = []
    for path in sorted((ROOT / "outputs" / "llm_bench_parts").glob("*.json")):
        part = json.loads(path.read_text(encoding="utf-8"))
        rows = [r for r in part["rows"] if r["llm_used"]]
        tiers: dict[str, list] = {}
        groups: dict[str, list] = {}
        for row in rows:
            checks = rescore_row(row, scenarios)
            ok = 1 if all(v is not False for v in checks.values()) else 0
            for store, key in ((tiers, row["difficulty"]), (groups, scenario_of(row["group"]))):
                b = store.setdefault(key, [0, 0])
                b[1] += 1
                b[0] += ok
        acc = {t: tiers[t][0] / tiers[t][1] * 100 for t in tiers if tiers[t][1]}
        gacc = {g: groups[g][0] / groups[g][1] * 100 for g in groups if groups[g][1]}
        # Ranked by the scenario weighting, the same axis the report ranks on. The tier
        # accuracies are still carried because the difficulty chart is what shows why.
        num = sum(SCENARIO_WEIGHTS[g] * a for g, a in gacc.items() if g in SCENARIO_WEIGHTS)
        den = sum(SCENARIO_WEIGHTS[g] for g in gacc if g in SCENARIO_WEIGHTS)
        out.append({"model": B.short_name(part["model"]), "acc": acc, "group_acc": gacc,
                    "weighted": num / den if den else 0,
                    "e2e": part.get("e2e_median_s") or 9, "vram": part.get("vram_mb")})
    return sorted(out, key=lambda r: -r["weighted"])


def load_stt_local():
    """Every locally-runnable model on the rebuilt clip set, re-scored from stored text.

    All five models ran the *same 365 clips* — 120 recordings of four people asking the kiosk,
    plus copies at 15 dB and 5 dB SNR — so pooling across the runs that measured them is
    legitimate. The earlier version of this loader pointed at the July and August runs, which
    were five recordings of the kiosk's own voice; production never transcribes kiosk output,
    so those charts described a distribution that does not exist. They are left in outputs/
    as a record but are no longer plotted.

    Word error rate is recomputed here from the stored reference/hypothesis pairs rather than
    read from the file, because the tokenizer has since learned that "ชั้นจี" and "ชั้น G" are
    the same answer. Re-scoring stored text costs nothing and needs no GPU.

    language_id_accuracy is None for the two Thai-specialised models: the transformers
    pipeline returns no language field at all, which is a different thing from scoring zero
    and is carried through as None rather than flattened to 0.
    """
    import jiwer
    sys.path.insert(0, str(ROOT / "scripts"))
    import stt_benchmark as S

    def rescore(clips):
        buckets: dict[str, list[float]] = {}
        worst = 0.0
        for c in clips:
            ref, hyp = S.tokens(c["reference"]), S.tokens(c["hypothesis"])
            wer = jiwer.wer(ref, hyp) if ref else 0.0
            buckets.setdefault(c["bucket"], []).append(wer)
            worst = max(worst, wer)
        return {k: sum(v) / len(v) for k, v in buckets.items()}, worst

    # The six Whisper sizes come from one merged run so their rows are directly
    # comparable; the two Thai-specialised models were run separately against the same
    # 365-clip manifest. Named files rather than "the newest one": a chart that silently
    # re-points at a different run is a chart whose caption has quietly stopped being true.
    wanted = {
        "large-v3-turbo": "stt_benchmark_20260819_114203.json",
        "large-v3": "stt_benchmark_20260819_114203.json",
        "medium": "stt_benchmark_20260819_114203.json",
        "small": "stt_benchmark_20260819_114203.json",
        "base": "stt_benchmark_20260819_114203.json",
        "tiny": "stt_benchmark_20260819_114203.json",
        "typhoon-whisper-large-v3": "stt_benchmark_20260817_203902.json",
        "biodatlab-whisper-th": "stt_benchmark_20260817_205043.json",
    }
    rows = []
    for model, filename in wanted.items():
        data = json.loads((ROOT / "outputs" / filename).read_text(encoding="utf-8"))
        for r in data["results"]:
            if r["model"] != model:
                continue
            buckets, worst = rescore(r["clips"])
            cer: dict[str, list[float]] = {}
            for c in r["clips"]:
                cer.setdefault(c["bucket"], []).append(c["cer"])
            rows.append({
                "model": model,
                "buckets": buckets,
                "cer": {k: sum(v) / len(v) for k, v in cer.items()},
                "worst": worst,
                "was_worst": max(c["wer"] for c in r["clips"]),
                "term": r["term_preservation"],
                "langid": r["language_id_accuracy"],
                "vram": r["vram_peak_mib"],
            })
    return sorted(rows, key=lambda r: r["worst"])


def load_tts_local():
    data = json.loads((ROOT / "outputs" / "tts_benchmark_20260811.json").read_text(encoding="utf-8"))
    return [{
        "engine": r["engine"].split(" (")[0],
        "lang": "Thai" if "(th" in r["engine"] else "English",
        "cer": r["cer_median"] * 100,
        "term": r["term_survival"] * 100,
        "warm": r["warm_median_s"],
    } for r in data if not r.get("gpu_required") is False]


# --- figures ----------------------------------------------------------------------------


def fig_llm_difficulty(models):
    fig, ax = plt.subplots(figsize=(11.5, 9.0), dpi=180)
    fig.patch.set_facecolor(SURFACE)
    n, height = len(TIERS), 0.185
    for i, m in enumerate(reversed(models)):
        for j, tier in enumerate(TIERS):
            value = m["acc"].get(tier)
            if value is None:
                continue
            # y grows upward, so invert j: the bars read in legend order, not mirrored.
            y = i + ((n - 1) / 2 - j) * (height + 0.022)
            bar(ax, y, value, height, TIER_RAMP[j], radius=0.09)
            ax.text(value + 1.4, y, f"{value:.0f}", va="center", ha="left",
                    fontsize=9, color=INK_2)
    ax.set_yticks(range(len(models)))
    ax.set_yticklabels([m["model"] for m in reversed(models)], fontsize=TICK_SIZE, color=INK)
    ax.set_xlim(0, 114)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_ylim(-0.62, len(models) - 0.38)
    style(ax, xlabel="Scenario accuracy (%) — every check on the answer had to pass")
    legend(ax, TIER_RAMP, [t.capitalize() for t in TIERS], loc="upper right",
           ncol=4, columnspacing=1.4, bbox_to_anchor=(1.0, 1.075))
    callout(ax, (19, 1.31),
            "gemma3:4b gets the facts right but ends Thai sentences\n"
            "\"ครับ ครับ\" 63 times — one defect, counted against every\n"
            "question it appears in.",
            at=(60, 0.30))
    heading(fig,
            "Local LLM accuracy by question difficulty",
            "Every leading model scores 100% on easy questions, and after the states_price correction the medium\n"
            "tier saturated too — the hard column is the only one still separating the leading three.",
            METHOD_LLM, top=0.795, bottom=0.135)
    return save(fig, "llm_accuracy_by_difficulty.jpg")


def fig_llm_frontier(models):
    fig, ax = plt.subplots(figsize=(11, 8.6), dpi=180)
    fig.patch.set_facecolor(SURFACE)
    xlim = (0.25, 3.9)
    ax.axvspan(xlim[0], 2.0, color="#eef4fd", zorder=0)
    ax.text(1.95, 97.5, "kiosk-usable  (≤ 2s)", ha="right", va="top", fontsize=10.5, color=INK_3)
    for m in models:
        ax.scatter(m["e2e"], m["weighted"], s=190, color=CAT[0], zorder=4,
                   edgecolors=SURFACE, linewidths=2.4)
    for m in models:
        # Separate a crowded pair sideways: nudging a label up or down lands it on the
        # neighbouring marker, which is the thing it was trying to avoid.
        near = [o for o in models if o is not m
                and abs(o["e2e"] - m["e2e"]) < 0.45 and abs(o["weighted"] - m["weighted"]) < 9]
        left = any(o["e2e"] > m["e2e"] for o in near) or m["e2e"] > xlim[1] - 0.8
        dx, ha = (-15, "right") if left else (15, "left")
        ax.annotate(f"{m['model']}  {m['weighted']:.0f}%", (m["e2e"], m["weighted"]),
                    xytext=(dx, -3), textcoords="offset points",
                    fontsize=11, color=INK, ha=ha, va="center")
    ax.set_xlim(*xlim)
    ax.set_ylim(0, 100)
    style(ax, xlabel="Median end-to-end answer latency (seconds)",
          ylabel="Weighted accuracy (%)", grid_axis="both")
    heading(fig,
            "Local LLM frontier — accuracy against the wait a visitor feels",
            "qwen3:4b-instruct is the most accurate AND the fastest: 88% weighted accuracy, 1.19s, 3.4 GB VRAM.\n"
            "Size does not buy quality here — the 9B scores lowest of the mainstream candidates and is too slow to use.",
            METHOD_LLM, top=0.79, bottom=0.13)
    return save(fig, "llm_frontier.jpg")


def fig_stt_buckets(rows):
    """Per-bucket character error rate, every local model, on the rebuilt clip set.

    CER rather than WER, and that is the whole point of the figure. Thai is written
    without spaces, so WER is computed over `newmm` segmentation and one wrong character
    re-segments everything after it — the same clip can score CER 0.06 and WER 0.75. The
    report prints both; this chart plots the one that describes the model rather than the
    tokenizer.

    The `legacy` bucket is left out: it is the five retired clips of the kiosk's own voice,
    kept in the manifest for continuity but not part of what production hears.
    """
    buckets = [
        ("thai", "Thai", 44),
        ("code_switch", "Code-switch", 28),
        ("fragment", "Fragment", 20),
        ("noisy", "Noisy 15/5 dB", 240),
    ]
    fig, ax = plt.subplots(figsize=(12.4, 7.8), dpi=180)
    fig.patch.set_facecolor(SURFACE)

    order = sorted(rows, key=lambda r: r["cer"].get("thai", 9))
    n, height = len(buckets), 0.19
    for i, r in enumerate(reversed(order)):
        for j, (key, _, _) in enumerate(buckets):
            value = r["cer"].get(key, 0) * 100
            y = i + ((n - 1) / 2 - j) * (height + 0.02)
            bar(ax, y, value, height, CAT[j], radius=0.08)
            ax.text(value + 1.0, y, f"{value:.1f}", va="center", ha="left",
                    fontsize=9, color=INK_2)

    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([r["model"] for r in reversed(order)], fontsize=TICK_SIZE, color=INK)
    ax.set_xlim(0, 118)
    ax.set_ylim(-0.62, len(order) - 0.38)
    style(ax, xlabel="Character error rate (%) — lower is better")
    legend(ax, CAT[:n], [f"{label}  ({count})" for _, label, count in buckets],
           loc="upper right", ncol=4, columnspacing=1.2, bbox_to_anchor=(1.0, 1.10))

    heading(fig,
            "Local speech-to-text — character error rate by phrase type",
            "Every model is worst on fragments and on noise, and the ranking on plain Thai does not\n"
            "survive either. biodatlab degenerates into a repeat loop, which is what a CER above 90 means.",
            METHOD_STT, top=0.80, bottom=0.165)
    return save(fig, "stt_wer_by_bucket.jpg")


def fig_stt_worst(rows):
    """Two things a mean hides: the worst clip, and whether shop names survive.

    Both claims in the subtitle are computed from the data rather than written by hand,
    because this figure was previously captioned with numbers from a retired clip set and
    the caption outlived the data it described.
    """
    fig, axes = plt.subplots(1, 2, figsize=(13.4, 6.8), dpi=180)
    fig.patch.set_facecolor(SURFACE)

    order = sorted(rows, key=lambda r: r["cer"].get("thai", 9))
    panels = [
        (axes[0], "Worst clip in the set", [r["worst"] for r in order],
         "Worst-clip word error rate (1.0 = every word wrong)", "{:.1f}×", False),
        (axes[1], "Shop and place names kept", [r["term"] * 100 for r in order],
         "% of kiosk terms preserved — higher is better", "{:.0f}%", True),
    ]
    for ax, title, values, xlabel, fmt, higher in panels:
        target = max(values) if higher else min(values)
        # Only highlight a best that is actually unique. Painting three tied models green
        # says "these are the winners", which is not a distinction anyone can act on.
        unique_best = values.count(target) == 1
        for i, value in enumerate(reversed(values)):
            bar(ax, i, value, 0.42, GOOD if (unique_best and value == target) else CAT[0], radius=0.18)
            ax.text(value + max(values) * 0.035, i, fmt.format(value), va="center",
                    fontsize=VALUE_SIZE, color=INK_2, fontweight="bold")
        ax.set_yticks(range(len(order)))
        ax.set_yticklabels([r["model"] for r in reversed(order)], fontsize=10.5, color=INK)
        # A percentage of a bounded quantity must not draw an axis past 100.
        ax.set_xlim(0, 108 if higher else max(values) * 1.3)
        ax.set_ylim(-0.62, len(order) - 0.38)
        style(ax, xlabel=xlabel)
        ax.set_title(title, fontsize=12.5, color=INK, fontweight="bold", loc="left", pad=12)

    best_term = max(order, key=lambda r: r["term"])
    worst_term = min(order, key=lambda r: r["term"])
    best_worst = min(order, key=lambda r: r["worst"])
    heading(fig,
            "Local speech-to-text — worst case and domain terms",
            f"{best_worst['model']} has the best worst case ({best_worst['worst']:.1f}×). "
            f"{best_term['model']} keeps the most shop names ({best_term['term'] * 100:.0f}%),\n"
            f"{worst_term['model']} the fewest ({worst_term['term'] * 100:.0f}%) — it transcribes Thai, then "
            "loses the English proper nouns the wayfinder has to match.",
            METHOD_STT, top=0.775, bottom=0.20)
    return save(fig, "stt_worst_case.jpg")


def fig_tts(rows):
    """Two engines, two languages — panels, not a race.

    F5-TTS-THAI speaks Thai and Kokoro speaks English; they are not substitutes for one
    another, so nothing here is framed as one beating the other.
    """
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 6.0), dpi=180)
    fig.patch.set_facecolor(SURFACE)
    labels = [f"{r['engine']}\n{r['lang']}" for r in rows]
    panels = [
        ("Pronunciation error", [r["cer"] for r in rows], "CER (%) — lower is better", "{:.1f}%", False),
        ("Kiosk terms survived", [r["term"] for r in rows], "% of shop names intact — higher is better", "{:.0f}%", True),
        ("Warm synthesis time", [r["warm"] for r in rows], "seconds per sentence — lower is better", "{:.2f}s", False),
    ]
    for ax, (title, values, xlabel, fmt, higher) in zip(axes, panels):
        for i, value in enumerate(reversed(values)):
            bar(ax, i, value, 0.36, CAT[0], radius=0.16)
            ax.text(value + max(values) * 0.045, i, fmt.format(value), va="center",
                    fontsize=VALUE_SIZE, color=INK_2, fontweight="bold")
        ax.set_yticks(range(len(labels)))
        ax.set_yticklabels(list(reversed(labels)), fontsize=10, color=INK)
        ax.set_xlim(0, 108 if higher else max(values) * 1.5)
        ax.set_ylim(-0.6, len(labels) - 0.4)
        style(ax, xlabel=xlabel)
        ax.set_title(title, fontsize=12, color=INK, fontweight="bold", loc="left", pad=12)
    heading(fig,
            "Local text-to-speech — the two engines the kiosk ships with",
            "Both run faster than real time on the local GPU. Thai is the weaker half — 15.3% pronunciation\n"
            "error, 60% of shop names surviving — and it is the last part of the stack that still needs a GPU.",
            METHOD_TTS, top=0.755, bottom=0.20)
    return save(fig, "tts_local.jpg")


def main() -> None:
    print("charts (local only, jpg) ->")
    models = load_llm()
    fig_llm_difficulty(models)
    fig_llm_frontier(models)
    stt = load_stt_local()
    fig_stt_buckets(stt)
    fig_stt_worst(stt)
    fig_tts(load_tts_local())


if __name__ == "__main__":
    main()
