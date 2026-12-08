#!/usr/bin/env python3
"""Assemble the combined STT + LLM + TTS benchmark report for presentation.

Reads the newest artifacts from outputs/ (stt_benchmark_*.json, llm_benchmark_<date>.json,
tts_benchmark_<date>.json), renders one chart per component, and writes
AI_BENCHMARK_REPORT.md at the prototype root — the single document to present from.

Usage: python -X utf8 scripts/build_benchmark_report.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"

INK = "#241f47"
INK2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
BASE = "#c3c2b7"
PALETTE = ["#2a78d6", "#1baf7a", "#eda100", "#008300", "#4a3aa7", "#e34948", "#e87ba4", "#eb6834"]


def newest(pattern: str) -> Path | None:
    files = sorted(OUT.glob(pattern))
    return files[-1] if files else None


def style_axes(ax):
    ax.grid(True, color=GRID, linewidth=0.8, zorder=0, axis="y")
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(BASE)
    ax.tick_params(colors=MUTED, labelsize=10)


def short(model: str) -> str:
    if "typhoon2.1" in model.lower():
        return "Typhoon2.1-4B"
    if "typhoon" in model.lower():
        return "Typhoon-whisper"
    return model.replace(":latest", "").replace("faster-whisper ", "")


# ---------- STT: grouped WER bars by bucket ----------

def stt_chart(stt: dict, out_png: Path) -> None:
    results = stt["results"]
    buckets = ["thai", "regression", "code_switch"]
    labels = {"thai": "Thai", "regression": "Thai (hard)", "code_switch": "Code-switch"}
    fig, ax = plt.subplots(figsize=(9, 5), dpi=160)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#ffffff")
    width = 0.8 / len(results)
    for i, r in enumerate(results):
        xs = [b + i * width for b in range(len(buckets))]
        ys = [r["wer_by_bucket"].get(bucket, 0) for bucket in buckets]
        ax.bar(xs, ys, width=width * 0.92, color=PALETTE[i % len(PALETTE)], zorder=3, label=short(r["model"]))
        for x, y in zip(xs, ys):
            ax.text(x, y + 0.008, f"{y:.2f}", ha="center", fontsize=8.5, color=INK2, fontweight="bold")
    ax.set_xticks([b + width * (len(results) - 1) / 2 for b in range(len(buckets))])
    ax.set_xticklabels([labels[b] for b in buckets], fontsize=10.5, color=INK2)
    style_axes(ax)
    ax.set_ylabel("Word error rate (lower is better)", fontsize=11, color=INK2)
    ax.set_title("STT — WER by language bucket (5 recorded clips)", fontsize=13, color=INK, fontweight="bold", pad=12)
    ax.legend(frameon=False, fontsize=9.5, labelcolor=INK2)
    fig.tight_layout()
    fig.savefig(out_png, facecolor="#ffffff")


# ---------- LLM: quality vs decode speed frontier ----------

def llm_chart(results: list[dict], out_png: Path) -> None:
    points = [r for r in results if r.get("decode_tokps") is not None]
    fig, ax = plt.subplots(figsize=(9.5, 5.8), dpi=160)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#ffffff")
    x_max = max(r["decode_tokps"] for r in points)
    # Zoom the y axis to the data (dot plots don't need a zero baseline) — every candidate
    # lands in the 90s and a 0-100 axis would flatten the real differences into one blob.
    y_lo = min(min(r["quality"] for r in points) - 2, 90)
    # Stagger labels vertically per point (sorted by x) so the dense cluster stays readable.
    offsets = [(-10, 12), (-10, -18), (10, 8), (10, -14), (-10, 24), (10, 20)]
    for rank, r in enumerate(sorted(points, key=lambda p: p["decode_tokps"])):
        i = results.index(r)
        marker = "s" if r["disqualified"] else "o"
        ax.scatter(r["decode_tokps"], r["quality"], s=130, color=PALETTE[i % len(PALETTE)], marker=marker,
                   zorder=3, edgecolors="#ffffff", linewidths=1.5)
        label = short(r["model"]) + ("  ✗ hallucinated" if r["disqualified"] else "")
        dx, dy = offsets[rank % len(offsets)]
        if r["quality"] >= 99:
            dy = -abs(dy)  # keep labels of top-edge points inside the plot
        near_right = r["decode_tokps"] > 0.75 * x_max
        ax.annotate(label, (r["decode_tokps"], r["quality"]), xytext=(-abs(dx) if near_right else abs(dx), dy),
                    textcoords="offset points", fontsize=10, color=INK, fontweight="bold",
                    ha="right" if near_right else "left")
    ax.grid(True, color=GRID, linewidth=0.8, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(BASE)
    ax.tick_params(colors=MUTED, labelsize=10)
    ax.set_xlabel("Decoding speed (tokens/s) — RTX 4060 Laptop, 8 GB VRAM", fontsize=11, color=INK2)
    ax.set_ylabel("Kiosk quality score (axis zoomed to data)", fontsize=11, color=INK2)
    ax.set_title("LLM — quality vs speed frontier, real kiosk pipeline", fontsize=13, color=INK, fontweight="bold", pad=12)
    ax.set_ylim(y_lo, 100)
    ax.set_xlim(0, x_max * 1.12)
    fig.tight_layout()
    fig.savefig(out_png, facecolor="#ffffff")


# ---------- TTS: latency + intelligibility panel ----------

def tts_chart(results: list[dict], out_png: Path) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4.6), dpi=160)
    fig.patch.set_facecolor("#ffffff")
    names = [r["engine"].split(" (")[0] for r in results]
    for ax, key, title, target in (
        (ax1, "warm_median_s", "Warm latency per sentence (s)", 2.0),
        (ax2, "cer_median", "Round-trip CER (lower = clearer)", None),
    ):
        ax.set_facecolor("#ffffff")
        values = [r.get(key) or 0 for r in results]
        bars = ax.bar(names, values, width=0.5, color=[PALETTE[i] for i in range(len(results))], zorder=3)
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value, f" {value}", ha="center", va="bottom",
                    fontsize=10, color=INK2, fontweight="bold")
        if target:
            ax.axhline(target, color=BASE, linewidth=1, linestyle="--", zorder=2)
            ax.text(0.98, target, f"target ≤ {target}s ", ha="right", va="bottom",
                    transform=ax.get_yaxis_transform(), fontsize=8.5, color=MUTED)
        style_axes(ax)
        ax.set_title(title, fontsize=11.5, color=INK, fontweight="bold", pad=10)
        ax.tick_params(axis="x", labelsize=10)
    fig.suptitle("TTS — production engines, cache disabled", fontsize=13, color=INK, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(out_png, facecolor="#ffffff")


def load_stt_merged() -> dict | None:
    """The four-way STT run is spread over several JSON files — merge them, last write
    wins per model."""
    files = sorted(OUT.glob("stt_benchmark_*.json"))
    if not files:
        return None
    by_model: dict[str, dict] = {}
    for file in files:
        data = json.loads(file.read_text(encoding="utf-8"))
        for result in data.get("results", []):
            by_model[result["model"]] = result
    return {"results": list(by_model.values())}


def main() -> None:
    stt_path = newest("stt_benchmark_*.json")
    llm_path = newest("llm_benchmark_2*.json")
    tts_path = newest("tts_benchmark_*.json")
    date = datetime.now().strftime("%Y-%m-%d")

    lines = [
        "# Mukujo AI Benchmark Report",
        "",
        f"**{date} · local models measured on the prototype GPU (RTX 4060 Laptop, 8 GB VRAM);**",
        "**cloud candidates measured against the same clips, rubrics, and pipeline**",
        "",
        "The kiosk's voice loop is three models — speech-to-text, a grounded LLM, text-to-speech —",
        "and each was benchmarked with the kiosk's own pipeline and data, not synthetic tasks.",
        "Because production hardware has no GPU, every component is scored twice: as it runs on",
        "the prototype, and as it would run without a GPU (§4).",
        "Full methodology: `BENCHMARK_PLAN.md`. Raw data: `outputs/`.",
        "",
    ]

    stt = load_stt_merged()
    if stt:
        stt_chart(stt, OUT / "report_stt_wer.png")
        lines += [
            "## 1. Speech-to-text (STT)",
            "",
            "![stt](outputs/report_stt_wer.png)",
            "",
            "| Model | GPU | WER Thai | WER hard-Thai | WER code-switch | Lang-ID | Stable | EN terms kept | Latency¹ |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        # The local accuracy batch ran under heavy desktop VRAM pressure, so its wall-clock
        # timings are not representative; local latency comes from the clean-GPU measurements
        # in Method/STT_experiment_log.md. Cloud rows use their own measured round trip, which
        # IS representative — the network is the cost.
        clean_latency = {"large-v3-turbo": "0.58s", "large-v3": "~1.2s", "medium": "0.4s", "Typhoon-whisper": "2.04s"}
        for r in stt["results"]:
            wb = r["wer_by_bucket"]
            is_cloud = r.get("engine") == "openrouter"
            latency = f"{r['latency_median_s']}s" if is_cloud else clean_latency.get(short(r["model"]), "-")
            pct = lambda v: "-" if v is None else f"{v:.0%}"
            lines.append(
                f"| {short(r['model'])} | {'no' if is_cloud else '**yes**'} "
                f"| {wb.get('thai', 0):.2f} | {wb.get('regression', 0):.2f} "
                f"| {wb.get('code_switch', 0):.2f} | {pct(r.get('language_id_accuracy'))} "
                f"| {pct(r.get('language_stability'))} | {r['term_preservation']:.0%} | {latency} |"
            )
        lines += [
            "",
            "¹ local = clean-GPU warm latency (`Method/STT_experiment_log.md`), since the accuracy",
            "batch ran under desktop VRAM pressure; cloud = measured round trip, network included.",
            "",
            "**Best accuracy: `cloud-gpt-audio-mini` — and it needs no GPU.** It beats the local",
            "production choice on every bucket (0.00/0.00/0.03 vs 0.07/0.13/0.13) at 100% language-ID",
            "and 100% stability, for ~$5.40 per kiosk-month. `large-v3-turbo` remains the best *local*",
            "engine and the right choice wherever audio must stay on-premise.",
            "",
            "**The bilingual gate still decides the losers.** Typhoon-whisper transcribes Thai",
            "perfectly but transliterates 100% of English brand names and cannot auto-detect language.",
            "Among cloud candidates the same gate appears as a new failure mode: `gemini-2.5-flash-lite`",
            "and `voxtral` *translated* Thai speech into Japanese and Chinese rather than transcribing",
            "it, and `mimo-v2.5` changed its output language between identical runs (40% stability).",
            "**This is only visible with repeats** — a single pass scores those models as fine or",
            "unusable at random, which is why `--repeats` is now part of the harness.",
            "",
        ]

    if llm_path:
        llm = json.loads(llm_path.read_text(encoding="utf-8"))
        llm_chart(llm, OUT / "report_llm_frontier.png")
        ranked = sorted(llm, key=lambda r: (-r["quality"], -(r.get("decode_tokps") or 0)))
        lines += [
            "## 2. Language model (LLM)",
            "",
            "Scored through the real `answer_kiosk_question` pipeline: 20 kiosk scenarios + 8",
            "JSON-mode queries per model. Quality = faithfulness (no shop not in the payload),",
            "bait-resistance, format adherence, language match, JSON reliability, completeness —",
            "all checks automated.",
            "",
            "![llm](outputs/report_llm_frontier.png)",
            "",
            "| Model | Quality | Hallucinated? | JSON ok | tok/s | e2e median | VRAM |",
            "|---|---|---|---|---|---|---|",
        ]
        for r in ranked:
            lines.append(
                f"| {short(r['model'])} | **{r['quality']}** | {'YES — disqualified' if r['disqualified'] else 'no'} "
                f"| {r['json_rate']:.0%} | {r.get('decode_tokps', '-')} | {r.get('e2e_median_s', '-')}s "
                f"| {r.get('vram_mb') or '-'} MB |"
            )
        lines += [
            "",
            "**Production choice: `qwen3:4b-instruct`** — top-tier automated score (98.6) at",
            "74.8 tok/s with natural, polite Thai. Because the architecture locks facts to the",
            "tool payload, bigger models buy little extra quality — the win goes to the best",
            "instruction-follower per token of latency, and the 8-9B tier actually *loses* on",
            "this GPU (VRAM spill collapses qwen3.5:9b to 16 tok/s).",
            "",
            "**Rubric limitation (honest note):** `phi4-mini` posts the highest automated score",
            "(99.8), but the rubric measures *rule compliance*, not fluency — its Thai reads",
            "mechanically: it parrots questions back (\"เปิดกี่โมง? 10:00-22:00\"), garbles words",
            "(\"เครื่องมือเขียน เครื่อง\"), and drops politeness particles. A blind human rating",
            "pass (the plan's manual step) is required before any production switch; until then",
            "the recommendation stays with qwen3:4b-instruct.",
            "",
        ]

    if tts_path:
        tts = json.loads(tts_path.read_text(encoding="utf-8"))
        tts_chart(tts, OUT / "report_tts_panel.png")
        lines += [
            "## 3. Text-to-speech (TTS)",
            "",
            "Both production engines, disk cache disabled. **Round-trip CER**: each synthesized",
            "sentence is transcribed back by the kiosk's own STT and compared to the input — an",
            "automated stand-in for intelligibility (human MOS listening still recommended;",
            "the wavs in `outputs/tts_benchmark/` are the blind-rating material).",
            "",
            "![tts](outputs/report_tts_panel.png)",
            "",
            "| Engine | GPU | Failures | Replied instead of read | Cold | Warm median | RTF | CER median | Domain terms kept |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        any_timeout = False
        for r in tts:
            if r.get("cold_s") is None:
                any_timeout = True
            cold = f"{r['cold_s']}s" if r.get("cold_s") is not None else "**timeout²**"
            terms = f"{r['term_survival']:.0%}" if r.get("term_survival") is not None else "-"
            gpu = "no" if (r.get("gpu_required") is False or "Kokoro" in r["engine"]) else "**yes**"
            conv = r.get("conversational_failures")
            conv_cell = "-" if conv is None else (f"**{conv}/{r['sentences']}**" if conv else f"{conv}/{r['sentences']}")
            lines.append(
                f"| {r['engine']} | {gpu} | {r['failures']}/{r['sentences']} | {conv_cell} | {cold} "
                f"| {r['warm_median_s']}s | {r['rtf_median']} | {r['cer_median']} | {terms} |"
            )
        lines += [
            "",
            "Thai round-trip CER absorbs the STT's own Thai errors — compare against Kokoro's",
            "clean-English 0.0 rather than reading it as absolute.",
            "",
        ]
        if any_timeout:
            lines += [
                "² Real production finding: F5's first synthesis after backend boot exceeds the",
                "30 s client timeout while the model loads — the kiosk would drop its first spoken",
                "answer after a restart. Fix queued: fire a warm-up synthesis from the launcher.",
                "",
            ]
        risky = [r for r in tts if r.get("conversational_failures")]
        if risky:
            lines += [
                "**The cloud Thai engine fails on the tail, not the average.** "
                + ", ".join(f"`{r['engine']}`" for r in risky)
                + " posts a competitive median CER but *answered* rather than read"
                " 3 of 10 sentences, and one invented navigation the router never produced. The",
                "failures land on sentences that read like assistant output — recommendations,",
                "promotions, locations — which is exactly what this kiosk generates. Full analysis",
                "in the standalone TTS report.",
                "",
            ]

    lines += [
        "## 4. The GPU question (production deployment)",
        "",
        "The benchmarks above were measured on the RTX 4060 development machine. The target",
        "production servers have **no GPU**, so each component was re-benchmarked against that",
        "constraint — see `OBK_DEPLOYMENT_DESIGN.md` and `OPENROUTER_LLM_BENCHMARK.md`.",
        "",
        "| Component | GPU-free option | Result |",
        "|---|---|---|",
        "| LLM | OpenRouter (5 models) | **Solved.** All scored 100 on the kiosk rubric; `qwen3.7-flash` at 1.34s / $0.47 per kiosk-month |",
        "| STT | `openai/gpt-audio-mini` | **Solved, and better than local GPU** — WER 0.00 Thai vs 0.07 for `large-v3-turbo`, 100% language-ID, $5.40/kiosk-month |",
        "| English TTS | `Kokoro-82M` | **Already CPU-only.** CER 0.0, no change needed |",
        "| Thai TTS | none yet | **Open.** Cloud audio LLMs replied instead of reading on 3/10 sentences, inventing navigation. Needs a purpose-built cloud TTS or an on-prem GPU edge box |",
        "| Embeddings | `bge-m3` on CPU | Stays local — OpenRouter serves no embedding models |",
        "",
        "Running local speech on CPU was measured and rejected, not assumed: `large-v3-turbo`",
        "took **10.76 s** on a 5.26 s Thai clip at 4 CPU threads (RTF 2.05) versus **0.58 s** on",
        "the GPU.",
        "",
        "## Conclusions",
        "",
        "1. **The prototype stack survived its own benchmark**: every local choice",
        "   (large-v3-turbo, qwen3:4b-instruct, F5-TTS-THAI + Kokoro) is the measured winner in",
        "   its category on this hardware, or within noise of it.",
        "2. **Bilingualism is the deciding constraint**, not raw accuracy — the strongest",
        "   Thai-specialized models (Typhoon-whisper, Typhoon 2.1 LLM) fail on the English/",
        "   code-switch side that a Bangkok mall cannot give up.",
        "3. **8 GB VRAM was the frontier for the prototype**: models above ~5 GB spill to CPU and",
        "   collapse in speed. The right local model is the best small one, not the biggest that boots.",
        "4. **For production, the GPU is no longer the frontier — Thai voice is.** Understanding",
        "   (LLM + STT) now runs GPU-free at equal or better quality than local. Thai speech",
        "   synthesis is the single remaining component with no clean CPU or cloud answer, which",
        "   makes it the deciding factor for whether OBK needs any GPU at all.",
        "5. **Measure the tail, not the median.** Two findings only appeared under repetition:",
        "   cloud STT can *translate* instead of transcribe (Thai clip returned as Japanese), and",
        "   cloud TTS can *reply* instead of read. Both look fine on a single pass and on a median.",
        "",
    ]

    out_md = ROOT / "AI_BENCHMARK_REPORT.md"
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"report -> {out_md}")


if __name__ == "__main__":
    main()
