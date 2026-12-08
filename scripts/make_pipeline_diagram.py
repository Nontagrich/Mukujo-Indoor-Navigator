"""Render the compressed 8-node system-flow diagram for the poster.

This replaces the 13-shape flowchart (separate STT/Language boxes, a 5-way intent
fan-out, then a re-convergence) with the same information in 8 shapes:

  Voice Input -> Understand -> Intent Router (one box listing all 5 branches)
  -> Confident Enough? -> [No: Polite refusal | Yes: Evidence Layer -> LLM Phrasing]
  -> Answer

Nothing is dropped — the five intent names and the confidence gate are both still
on the diagram — they are grouped by function instead of drawn as separate shapes.
The Evidence Layer -> LLM Phrasing boundary is deliberately NOT compressed: it is
the one place the poster's whole argument hinges on (facts locked before the model
ever sees them), so it stays as two distinct, clearly bordered boxes.

    python -X utf8 scripts/make_pipeline_diagram.py
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon
from matplotlib.path import Path as MplPath

OUT_DIR = Path(__file__).resolve().parent.parent / "outputs" / "poster_charts"

INK = "#101A16"
INK_2 = "#55665F"
ROUTE = "#00794A"
ROUTE_WASH = "#DCEDE4"
FLAG = "#B23A0E"
FLAG_WASH = "#F6E2D8"
PAPER = "#EDF1EF"

FONT_STACK = {
    "en": ["Segoe UI", "Leelawadee UI", "Tahoma", "DejaVu Sans"],
    "th": ["Leelawadee UI", "Tahoma", "DejaVu Sans"],
}

TEXT = {
    "en": dict(
        voice="Voice Input",
        understand_t="Understand",
        understand_s="faster-whisper large-v3-turbo  ·  detect TH / EN",
        router_t="Intent Router",
        router_s="Wayfinding · Shop Search · Promotion, Events · Products, Prices · Mall Info",
        confident="Confident\nEnough?",
        no="No",
        yes="Yes",
        refusal="Polite refusal\nnever guesses",
        evidence_t="Evidence Layer",
        evidence_s="Dijkstra · Hybrid Search · database  →  facts",
        llm_t="LLM Phrasing",
        llm_s="qwen3:4b-instruct — rephrase only, no new facts",
        answer_t="Answer",
        answer_s="speech · 3D route card · QR",
        caption="Same pipeline as the reference flowchart, 8 shapes instead of 13: the five\n"
                "intent branches are grouped into one box (they all reach the same gate),\n"
                "and STT + language detection are one “Understand” step. The Evidence Layer →\n"
                "LLM Phrasing boundary is kept untouched — that is the one place this diagram\n"
                "has to prove something.",
    ),
    "th": dict(
        voice="รับเสียง",
        understand_t="เข้าใจ",
        understand_s="faster-whisper large-v3-turbo  ·  ตรวจ TH / EN",
        router_t="แยกเจตนา",
        router_s="นำทาง · ค้นหาร้าน · โปรโมชั่น กิจกรรม · สินค้า ราคา · ข้อมูลห้าง",
        confident="มั่นใจ\nพอไหม?",
        no="ไม่",
        yes="ใช่",
        refusal="ปฏิเสธอย่างสุภาพ\nไม่เดามั่วๆ",
        evidence_t="Evidence Layer",
        evidence_s="Dijkstra · Hybrid Search · ฐานข้อมูล -> ข้อเท็จจริง",
        llm_t="LLM เรียบเรียง",
        llm_s="qwen3:4b-instruct — เรียบเรียงอย่างเดียว ห้ามเพิ่มข้อมูล",
        answer_t="คำตอบ",
        answer_s="เสียงพูด · การ์ดเส้นทาง 3D · QR",
        caption="Pipeline เดียวกับต้นฉบับ เหลือ 8 รูปทรงแทน 13: ห้าเจตนารวมเป็นกล่องเดียว\n"
                "(ทุกอันไปด่านเดียวกันหมด) และ STT กับตรวจภาษารวมเป็นขั้น “เข้าใจ” ขั้นเดียว\n"
                "จุดต่อ Evidence Layer ตามด้วย LLM เรียบเรียง ไม่แตะเลย เพราะเป็นจุดที่ไดอะแกรมนี้\n"
                "ต้องพิสูจน์อะไรบางอย่างจริงๆ",
    ),
}


def rbox(ax, cx, cy, w, h, text, sub=None, *, fc="none", ec=INK, lw=1.8,
         tcolor=INK, tsize=13, ssize=10.5, tweight="bold"):
    box = FancyBboxPatch((cx - w / 2, cy - h / 2), w, h,
                          boxstyle=f"round,pad=0,rounding_size={min(w, h) * 0.16}",
                          facecolor=fc, edgecolor=ec, linewidth=lw, zorder=3)
    ax.add_patch(box)
    if sub:
        ax.text(cx, cy + h * 0.16, text, ha="center", va="center", color=tcolor,
                 fontsize=tsize, fontweight=tweight, zorder=4)
        ax.text(cx, cy - h * 0.28, sub, ha="center", va="center", color=tcolor,
                 fontsize=ssize, zorder=4, linespacing=1.4, wrap=True)
    else:
        ax.text(cx, cy, text, ha="center", va="center", color=tcolor,
                 fontsize=tsize, fontweight=tweight, zorder=4, linespacing=1.3)
    return box


def diamond(ax, cx, cy, w, h, text, *, ec=INK, tcolor=INK, tsize=12.5):
    pts = [(cx, cy + h / 2), (cx + w / 2, cy), (cx, cy - h / 2), (cx - w / 2, cy)]
    ax.add_patch(Polygon(pts, closed=True, facecolor="none", edgecolor=ec,
                          linewidth=1.8, zorder=3))
    ax.text(cx, cy, text, ha="center", va="center", color=tcolor, fontsize=tsize,
            fontweight="bold", zorder=4, linespacing=1.15)


def arrow(ax, p0, p1, *, color=INK_2, lw=1.8, connectionstyle="arc3,rad=0",
          label=None, label_pos=0.5, label_color=None):
    a = FancyArrowPatch(p0, p1, arrowstyle="-|>", mutation_scale=13,
                         color=color, linewidth=lw, connectionstyle=connectionstyle,
                         shrinkA=0, shrinkB=0, zorder=2)
    ax.add_patch(a)
    if label:
        mid = (p0[0] + (p1[0] - p0[0]) * label_pos, p0[1] + (p1[1] - p0[1]) * label_pos)
        ax.text(mid[0], mid[1], label, ha="center", va="center",
                color=label_color or color, fontsize=11, fontweight="bold", zorder=5,
                bbox=dict(boxstyle="round,pad=0.15", facecolor=PAPER, edgecolor="none"))


def build(lang: str) -> None:
    t = TEXT[lang]
    fig, ax = plt.subplots(figsize=(7.6, 10.4))
    ax.set_xlim(-6, 101)
    ax.set_ylim(0, 148)
    ax.axis("off")
    fig.patch.set_alpha(0)
    ax.set_facecolor("none")

    cx = 57  # main spine
    refusal_x = 8
    evidence_x = cx

    y_voice, y_understand, y_router, y_gate = 140, 122, 102, 80
    y_branch = 58
    y_answer = 12

    # 1. Voice Input
    rbox(ax, cx, y_voice, 34, 10, t["voice"], fc="white", ec=INK, tsize=13)

    # 2. Understand
    rbox(ax, cx, y_understand, 70, 14, t["understand_t"], t["understand_s"],
         fc="white", ec=INK, tsize=14, ssize=10)

    # 3. Intent Router (the 5-way fan-out collapsed into one box)
    rbox(ax, cx, y_router, 84, 14, t["router_t"], t["router_s"],
         fc="white", ec=INK, tsize=14, ssize=9.6)

    # 4. Confident Enough? (diamond decision, kept — it's a real branch point)
    diamond(ax, cx, y_gate, 34, 18, t["confident"])

    # 5a. No -> Polite refusal
    rbox(ax, refusal_x, y_branch, 24, 13, t["refusal"], fc=FLAG_WASH, ec=FLAG,
         tcolor=FLAG, tsize=10.5, tweight="bold")

    # 5b. Yes -> Evidence Layer (the green gate — kept distinct on purpose)
    rbox(ax, evidence_x, y_branch, 64, 16, t["evidence_t"], t["evidence_s"],
         fc=ROUTE_WASH, ec=ROUTE, tcolor=ROUTE, tsize=14, ssize=9.8)

    # 6. LLM Phrasing
    rbox(ax, evidence_x, y_branch - 24, 64, 15, t["llm_t"], t["llm_s"],
         fc="white", ec=INK, tsize=14, ssize=9.8)

    # 7. Answer (terminal node, filled dark to bookend the diagram)
    rbox(ax, cx, y_answer, 46, 15, t["answer_t"], t["answer_s"],
         fc=INK, ec=INK, tcolor="white", tsize=14, ssize=10)

    # Arrows down the spine
    arrow(ax, (cx, y_voice - 5), (cx, y_understand + 7))
    arrow(ax, (cx, y_understand - 7), (cx, y_router + 7))
    arrow(ax, (cx, y_router - 7), (cx, y_gate + 9))

    # Decision branches
    arrow(ax, (cx - 17, y_gate), (refusal_x, y_branch + 6.5),
          connectionstyle="arc3,rad=-0.15", color=FLAG,
          label=t["no"], label_pos=0.35, label_color=FLAG)
    arrow(ax, (cx, y_gate - 9), (evidence_x, y_branch + 8),
          color=ROUTE, label=t["yes"], label_pos=0.4, label_color=ROUTE)

    # Evidence -> LLM (the boundary the whole poster argues for)
    arrow(ax, (evidence_x, y_branch - 8), (evidence_x, y_branch - 24 + 7.5),
          color=ROUTE, lw=2.4)

    # Converge to Answer
    arrow(ax, (refusal_x, y_branch - 6.5), (cx - 16, y_answer + 6),
          connectionstyle="arc3,rad=0.15", color=FLAG)
    arrow(ax, (evidence_x, y_branch - 24 - 7.5), (cx, y_answer + 7.5), color=INK)

    fig.text(0.03, 0.015, t["caption"], ha="left", va="bottom", color=INK_2,
             fontsize=9.4, linespacing=1.5)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for ext, kw in (("svg", {}), ("png", {"dpi": 300})):
        fig.savefig(OUT_DIR / f"pipeline_compressed_{lang}.{ext}", format=ext,
                    bbox_inches="tight", pad_inches=0.25, transparent=True, **kw)
    plt.close(fig)
    print(f"  pipeline_compressed_{lang}  (svg, png)")


def main() -> None:
    for lang in ("en", "th"):
        with plt.rc_context({"font.family": "sans-serif",
                              "font.sans-serif": FONT_STACK[lang]}):
            build(lang)
    print(f"\nWritten to {OUT_DIR}")


if __name__ == "__main__":
    main()
