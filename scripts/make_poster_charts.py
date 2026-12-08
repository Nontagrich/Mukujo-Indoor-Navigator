"""Render the benchmark charts used on the conference poster.

These are deliberately *not* the same figures as `make_benchmark_charts.py`. That
script produces working charts for the internal report; these are presentation
figures sized and styled for an A0 poster, where a viewer is standing a metre or
two away and can only take in one claim per figure.

Three consequences drive every choice here:

1. Each chart is built around the claim it has to carry, not around the columns
   that happen to exist in the results file. The STT chart plots English brand-name
   survival against Thai WER because the *second* axis is what actually decided the
   model choice — a single-axis WER chart argues the opposite of the poster's text.
2. Everything is drawn on a transparent ground with the poster's own palette, so
   the exported files drop onto the white cards without a visible plate seam.
3. **Axis titles are horizontal, above the plot, never rotated.** Rotated Thai is
   close to unreadable: the vowels and tone marks that sit above and below the
   consonant line stop reading as a word once the baseline turns vertical.

Both PNG (300 dpi, for layout tools) and SVG (vector, preferred for print) are
written for every chart, in English and Thai, plus a .txt explaining what each
chart shows so the numbers can be quoted without re-deriving them.

    python -X utf8 scripts/make_poster_charts.py

Numbers are transcribed from AI_BENCHMARK_REPORT.md, which is generated from the
raw runs in outputs/. They are kept here as literals on purpose: the poster has to
stay reproducible even after the results files are regenerated.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

OUT_DIR = Path(__file__).resolve().parent.parent / "outputs" / "poster_charts"

# Poster palette (see the poster's :root block) --------------------------------
INK = "#101A16"
INK_2 = "#55665F"
INK_3 = "#8A9A93"
ROUTE = "#00794A"
ROUTE_WASH = "#DCEDE4"
FLAG = "#B23A0E"
RULE = "#C4D0CA"

# matplotlib does not fall back per glyph the way a browser does — it resolves one
# family for the whole figure and draws tofu for anything that family lacks. So the
# Thai charts have to *lead* with a Thai-capable face rather than list it as a
# fallback: Leelawadee UI covers both scripts, Segoe UI covers neither Thai glyph.
FONT_STACK = {
    "en": ["Segoe UI", "Leelawadee UI", "Tahoma", "DejaVu Sans"],
    "th": ["Leelawadee UI", "Tahoma", "DejaVu Sans"],
}

BASE_RC = {
    "font.family": "sans-serif",
    "figure.facecolor": "none",
    "axes.facecolor": "none",
    "savefig.facecolor": "none",
    "savefig.transparent": True,
    "text.color": INK,
    "axes.labelcolor": INK_2,
    "axes.edgecolor": INK_3,
    "xtick.color": INK_3,
    "ytick.color": INK_3,
    "axes.labelsize": 18,
    "xtick.labelsize": 17,
    "ytick.labelsize": 17,
    "axes.linewidth": 1.4,
    "grid.color": RULE,
    "grid.linewidth": 1.0,
}


def setup(ax, title: str, ylabel: str, xlabel: str, subtitle: str = "") -> None:
    """Common frame: title, an un-rotated y-axis title, and a two-sided box.

    The y-axis title goes *above* the axis as a horizontal line of text rather than
    rotated up the side. Rotated Latin is merely awkward; rotated Thai is unreadable,
    and both language versions have to come off the same layout code.
    """
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(length=5, width=1.2)
    ax.grid(axis="y", zorder=0)
    ax.set_axisbelow(True)

    ax.set_ylabel("")
    ax.set_xlabel(xlabel, labelpad=14)
    ax.text(0, 1.03, ylabel, transform=ax.transAxes, ha="left", va="bottom",
            color=INK_2, fontsize=17)

    # Title lives in figure space so a two-line title never pushes the y-axis title
    # into the plot area.
    y = 1.30 if subtitle else 1.16
    ax.text(0, y, title, transform=ax.transAxes, ha="left", va="bottom",
            color=INK, fontsize=22, fontweight="bold", linespacing=1.35)
    if subtitle:
        ax.text(0, 1.15, subtitle, transform=ax.transAxes, ha="left", va="bottom",
                color=INK_2, fontsize=17, linespacing=1.35)


def label(ax, xy, text, *, dx, dy, color=INK, size=18, weight="normal", ha="left"):
    """Place a point label at a fixed offset in *typographic points*.

    Offsets in data units silently change meaning whenever an axis limit moves,
    which is how labels end up sitting on top of their own markers.
    """
    ax.annotate(text, xy=xy, xytext=(dx, dy), textcoords="offset points",
                color=color, fontsize=size, fontweight=weight, ha=ha, va="center")


def save(fig, name: str, lang: str, note: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for ext, kwargs in (("svg", {}), ("png", {"dpi": 300})):
        path = OUT_DIR / f"{name}_{lang}.{ext}"
        fig.savefig(path, format=ext, bbox_inches="tight", pad_inches=0.3, **kwargs)
    (OUT_DIR / f"{name}_{lang}.txt").write_text(note.strip() + "\n", encoding="utf-8")
    print(f"  {name}_{lang}  (svg, png, txt)")
    plt.close(fig)


# ══ 1. STT — the bilingual gate ══════════════════════════════════════════════
# From the 2026-08-16 run: 365 clips, 4 speakers, real visitor questions
# (outputs/stt_benchmark_20260816_221033.md). The earlier version of this chart plotted
# the retired 5-clip set, which was five recordings of the kiosk's own voice and could not
# test English language identification at all — it reported 100% for all three models.
#
# Every candidate that trades off on these axes appears, including the two Thai-specialised
# models, because the argument is about what the second axis does to the field — and it is the
# Thai specialists that make the point hardest.
#
# `small`, `base` and `tiny` are measured (AI_BENCHMARK_REPORT.md section 1) but deliberately
# not plotted: their Thai CER runs to 0.619, four times the widest value here, and widening the
# x-axis to fit them would squash the four models that actually trade off into the left tenth
# of the plot. They lose on both axes at once, which is a different claim and belongs in a
# table. The cloud candidates are absent for another reason again: they were measured on the
# retired 5-clip set, and two test sets on one pair of axes compare nothing.
#
# `blind` is a separate role from `cut`. typhoon-whisper returns no language field at all
# through the transformers pipeline, so it is not scoring 0% at a task it attempted — it
# never attempts it, and the kiosk has nothing to switch its answer language on.
STT_POINTS = [
    # name, thai CER, English language-ID %, role, label dx, label dy, ha
    ("large-v3-turbo", 0.147, 96.4, "pick", 14, -26, "left"),
    ("large-v3", 0.091, 67.9, "cut", -16, 22, "right"),
    ("medium", 0.141, 60.7, "cut", 14, 22, "left"),
    ("typhoon-whisper-large-v3", 0.082, 0.0, "blind", 18, 0, "left"),
]

STT_GATE = 95.0

STT_TEXT = {
    "en": dict(
        title="The better Thai transcriber is the one we rejected.",
        sub="Language identification decides the turn before accuracy gets a say.",
        y="English identified as English  →  higher is better",
        x="Thai character error rate  →  lower is better",
        gate="bilingual gate · 95%",
        why="a misidentified language picks the wrong\nanswer language AND the wrong voice —\nthe whole turn is wrong, not just a word",
        cut="second-best Thai, then\n*translates* English into Malay",
        blind="the best Thai transcriber in the field —\nand it returns no language at all,\nso the kiosk cannot pick a reply language",
    ),
    "th": dict(
        title="โมเดลที่ถอดเสียงไทยดีที่สุด คือโมเดลที่เราไม่เลือก",
        sub="การระบุภาษาตัดสินผลก่อนที่ความแม่นยำจะมีสิทธิ์พูด",
        y="ภาษาอังกฤษที่ถูกระบุว่าเป็นอังกฤษ (ยิ่งสูงยิ่งดี)",
        x="อัตราตัวอักษรผิดภาษาไทย (ยิ่งต่ำยิ่งดี)",
        gate="ด่านสองภาษา · 95%",
        why="ถ้าระบุภาษาผิด ตู้จะตอบผิดภาษา\nและใช้เสียงผิดด้วย ผิดทั้งเทิร์น\nไม่ใช่แค่ผิดคำเดียว",
        cut="ถอดไทยดีเป็นอันดับสอง แต่\n*แปล* ภาษาอังกฤษเป็นมลายู",
        blind="ถอดเสียงไทยดีที่สุดในกลุ่ม\nแต่ไม่คืนค่าภาษาเลยแม้แต่คลิปเดียว\nตู้จึงเลือกภาษาที่จะตอบไม่ได้",
    ),
}

STT_NOTE = {
    "en": """
STT - the bilingual gate
========================
What the chart shows
  Four local speech-to-text candidates on two axes at once:
    horizontal  Thai character error rate, lower is better
    vertical    share of English questions correctly identified as English

  The dashed line at 95% is a documented pass mark, not a reading aid.
  BENCHMARK_PLAN.md sets language identification as a hard gate, because the
  detected language chooses the answer language AND the speech voice. Get it
  wrong and the whole turn is wrong, however good the transcript is.

The result
  large-v3-turbo    Thai CER 0.147, English identified 96% (27 of 28)
                    -> the only candidate above the gate; the production choice
  large-v3          Thai CER 0.091, English identified 68% (19 of 28)
                    -> disqualified
  medium            Thai CER 0.141, English identified 61% (17 of 28)
                    -> disqualified
  typhoon-whisper   Thai CER 0.082, the BEST Thai transcription in the field,
                    and no language field at all
                    -> disqualified

Why the best Thai transcriber loses
  The two failures are different, which is the point. large-v3 hears
  Thai-accented English as Malay, Indonesian, Korean or Thai, and then
  translates rather than transcribes:
    "Are there any promotions today?"  ->  "Adakah ada promosi hari ini?"
    "I am looking for a pharmacy."     ->  "Saya sedang mencari Parmasi."

  typhoon-whisper does not get the language wrong - it returns none at all.
  Through the transformers pipeline `detected_language` is None on every one of
  the 365 clips, so the kiosk has nothing to switch its answer language or its
  voice on. It is drawn hollow, at zero, because the value is an absence rather
  than a score. On English input it writes Thai script instead (CER 0.989):
    "Are there shops having a sale?"  ->  "วิชชอปส์อะแฮร์ริ่งอะเซลล์"

  All four identify Thai well (43-44 of 44 for the Whisper family). The
  bilingual gate is entirely an English-side problem, which is why it stayed
  invisible until the clip set contained English at all. The previous version of
  this chart reported 100% language identification for all three models it then
  held; it was measured on five clips that were all Thai, and all of them
  recordings of the kiosk's own voice rather than a visitor's.

Also measured, not plotted
  biodatlab-whisper-th: Thai CER 0.281, no language field, and it degenerates
  into a repeat loop on short input - "toilet" produced 586 characters of
  "ต้องต้องต้อง...". It loses on both axes rather than trading one against the
  other, and plotting CER 0.281 would stretch the scale until the four models
  that DO trade off were squashed into the left third. It is in the report.

  Cloud candidates are absent for a different reason: they were measured on the
  retired 5-clip set, and two test sets on one pair of axes compare nothing.

Measured on 365 clips: 120 recordings of visitors asking the kiosk, 4 speakers,
40 distinct questions, plus copies at 15 dB and 5 dB signal-to-noise.
Source: AI_BENCHMARK_REPORT.md section 1.
""",
    "th": """
STT - ด่านสองภาษา
==================
กราฟนี้แสดงอะไร
  โมเดลถอดเสียงในเครื่องสี่ตัว บนสองแกนพร้อมกัน
    แกนนอน  อัตราตัวอักษรผิดภาษาไทย ยิ่งต่ำยิ่งดี
    แกนตั้ง  สัดส่วนคำถามภาษาอังกฤษที่ถูกระบุว่าเป็นอังกฤษ

  เส้นประที่ 95% คือเกณฑ์ผ่านที่กำหนดไว้จริง ไม่ใช่แค่ตัวช่วยอ่าน
  เพราะภาษาที่ตรวจได้เป็นตัวเลือกทั้งภาษาที่ตอบและเสียงที่ใช้พูด
  ถ้าระบุผิด จะผิดทั้งเทิร์น ไม่ว่าคำถอดจะดีแค่ไหน

ผลลัพธ์
  large-v3-turbo    CER ไทย 0.147 ระบุภาษาอังกฤษถูก 96% (27 จาก 28)
                    -> ตัวเดียวที่อยู่เหนือเส้นเกณฑ์ และเป็นตัวที่เลือกใช้จริง
  large-v3          CER ไทย 0.091 ระบุภาษาอังกฤษถูก 68% (19 จาก 28)
                    -> ตกรอบ
  medium            CER ไทย 0.141 ระบุภาษาอังกฤษถูก 61% (17 จาก 28)
                    -> ตกรอบ
  typhoon-whisper   CER ไทย 0.082 ดีที่สุดในสนาม แต่ไม่คืนค่าภาษาเลย
                    -> ตกรอบ

ทำไมโมเดลที่ถอดเสียงไทยดีที่สุดถึงแพ้
  สองตัวนี้แพ้คนละแบบ ซึ่งคือประเด็นของกราฟ
  large-v3 ได้ยินภาษาอังกฤษสำเนียงไทยเป็นมลายู อินโดนีเซีย เกาหลี หรือไทย
  แล้วแปล แทนที่จะถอดเสียง
    "Are there any promotions today?"  ->  "Adakah ada promosi hari ini?"
    "I am looking for a pharmacy."     ->  "Saya sedang mencari Parmasi."

  typhoon-whisper ไม่ได้ระบุภาษาผิด แต่ไม่ระบุเลย
  ผ่าน transformers pipeline ค่า detected_language เป็น None ทั้ง 365 คลิป
  ตู้จึงไม่มีอะไรให้เลือกภาษาคำตอบและเสียงที่ใช้พูด
  จุดของมันวาดเป็นวงกลมกลวงที่ศูนย์ เพราะค่านี้คือการไม่มีค่า ไม่ใช่คะแนนต่ำ
  และเมื่อได้ยินภาษาอังกฤษ มันเขียนออกมาเป็นอักษรไทย (CER 0.989):
    "Are there shops having a sale?"  ->  "วิชชอปส์อะแฮร์ริ่งอะเซลล์"

  ทั้งสี่ตัวระบุภาษาไทยได้ดี (43-44 จาก 44 ในกลุ่ม Whisper)
  ด่านสองภาษาจึงเป็นปัญหาฝั่งอังกฤษล้วน และมองไม่เห็นเลย
  จนกว่าชุดทดสอบจะมีภาษาอังกฤษอยู่จริง กราฟรุ่นก่อนหน้ารายงานว่า
  ทั้งสามตัวที่มีตอนนั้นระบุภาษาถูก 100% เพราะวัดจากคลิปห้าคลิปที่เป็น
  ภาษาไทยทั้งหมด และทุกคลิปเป็นเสียงที่ตู้พูดเอง ไม่ใช่เสียงผู้มาเยือน

วัดแล้วแต่ไม่ได้ลงกราฟ
  biodatlab-whisper-th: CER ไทย 0.281 ไม่คืนค่าภาษาเช่นกัน และวนซ้ำคำ
  เมื่อเจอเสียงสั้น คำว่า "toilet" ได้ผลลัพธ์เป็น "ต้องต้องต้อง..." ยาว 586 ตัวอักษร
  มันแพ้ทั้งสองแกน ไม่ได้แลกอะไรกับอะไร และถ้าเอา CER 0.281 ลงแกนนอน
  จะยืดสเกลจนสี่ตัวที่แลกกันจริงถูกบีบไปอยู่ซ้ายสุด ตัวเลขอยู่ในรายงาน

  โมเดลคลาวด์ไม่อยู่ในกราฟด้วยเหตุผลคนละอย่าง คือวัดจากชุดคลิปเก่า 5 คลิป
  การเอาชุดทดสอบสองชุดมาวางบนกราฟเดียวกันจะเทียบอะไรไม่ได้เลย

วัดจาก 365 คลิป: เสียงจริงของผู้มาถามตู้ 120 คลิป จากผู้พูด 4 คน
40 คำถาม บวกสำเนาที่ผสมเสียงรบกวนที่ 15 dB และ 5 dB
ที่มา: AI_BENCHMARK_REPORT.md หัวข้อ 1
""",
}


def chart_stt(lang: str) -> None:
    t = STT_TEXT[lang]
    fig, ax = plt.subplots(figsize=(12, 7.2))

    # The axis starts at zero rather than cropping to where the Whisper family sits.
    # A model that identifies no English at all is the strongest evidence the second
    # axis exists, and a cropped axis would have hidden it off the bottom of the plot.
    x_lo, x_hi, y_lo, y_hi = 0.074, 0.164, -6.0, 103.0

    # The gate is a documented pass mark (BENCHMARK_PLAN.md §1: language-ID >= 95%), so it is
    # drawn as a line rather than a suggestive corner. The wash stops at the axis top rather
    # than running past 100%: a band above a percentage ceiling is unreachable, and drawing
    # empty space in the "good" colour makes the passing region look bigger than it is.
    ax.add_patch(plt.Rectangle((x_lo, STT_GATE), x_hi - x_lo, y_hi - STT_GATE,
                               facecolor=ROUTE_WASH, edgecolor="none", zorder=0))

    setup(ax, t["title"], t["y"], t["x"], t["sub"])

    ax.axhline(STT_GATE, color=ROUTE, linewidth=2.0, linestyle=(0, (5, 4)), zorder=2)
    # Gate label sits far from the only marker inside the band; at the right-hand end it
    # printed straight through large-v3-turbo.
    ax.text(x_lo + 0.002, STT_GATE + 1.2, t["gate"], color=ROUTE, fontsize=16,
            fontweight="bold", ha="left", va="bottom", zorder=3)

    for name, cer, langid, role, dx, dy, ha in STT_POINTS:
        colour = {"pick": ROUTE, "cut": FLAG, "blind": INK_2, "other": INK_2}[role]
        if role == "blind":
            # Hollow, because the value is an absence rather than a measurement.
            ax.scatter(cer, langid, s=330, facecolors="none", edgecolors=colour,
                       linewidths=2.6, zorder=4)
        else:
            ax.scatter(cer, langid, s=320, color=colour, zorder=4,
                       edgecolors="white", linewidths=2.5)
        label(ax, (cer, langid), name, dx=dx, dy=dy, color=colour, size=19,
              weight="bold" if role == "pick" else "normal", ha=ha)

    # The trade-off as distance: large-v3 sits LEFT of the pick (better Thai) and far BELOW
    # it. The arrow stops exactly at the gate, so its length is the gap it has to close.
    ax.annotate("", xy=(0.091, STT_GATE), xytext=(0.091, 71.5),
                arrowprops=dict(arrowstyle="->", color=FLAG, linewidth=2.0,
                                linestyle=(0, (4, 3))))
    ax.text(0.0955, 80, t["cut"], color=INK_3, fontsize=15, ha="left", va="center",
            linespacing=1.4)

    ax.text(0.0805, 15.5, t["blind"], color=INK_2, fontsize=15, ha="left", va="center",
            linespacing=1.4)

    ax.set_xlim(x_lo, x_hi)
    ax.set_ylim(y_lo, y_hi)
    ax.set_xticks([0.08, 0.10, 0.12, 0.14, 0.16])
    ax.set_yticks([0, 20, 40, 60, 80, 100])
    ax.set_yticklabels(["0%", "20%", "40%", "60%", "80%", "100%"])
    save(fig, "stt_bilingual_gate", lang, STT_NOTE[lang])


# ══ 1a. STT — the gate, whole field ══════════════════════════════════════════
# The same two axes as the chart above, with all eight local candidates on them instead
# of the four that trade off against each other.
#
# The x-axis is logarithmic, and that is the whole reason this is a separate figure.
# Thai CER runs from 0.082 to 0.619 across the field; on a linear axis the four models
# that actually trade off land inside the left eighth of the plot with their labels
# overlapping, which is a drawing that argues nothing. A log axis spreads all eight —
# at the cost of asking the reader to know that equal spacing is equal *ratio*. That is
# a fair ask of a narrated slide and an unfair one of a poster read from two metres, so
# the linear four-model version stays as the poster figure and this is the deck version.
#
# Roles are the same as the linear chart, so the two can sit on consecutive slides:
# green is the pick, orange lost, hollow grey returns no language at all. Every point is
# labelled, which is also what carries the green/orange pair past a deuteranope: their
# separation is ΔE 7.7, inside the band that is legal only with secondary encoding.
STT_FULL_POINTS = [
    # name, Thai CER, English language-ID %, role, label dx, dy, ha
    ("large-v3-turbo", 0.147, 96.4, "pick", 15, -22, "left"),
    ("large-v3", 0.091, 67.9, "cut", 15, -22, "left"),
    ("medium", 0.141, 60.7, "cut", 15, -22, "left"),
    ("small", 0.227, 71.4, "cut", 15, -22, "left"),
    ("base", 0.494, 78.6, "cut", -16, -22, "right"),
    ("tiny", 0.619, 75.0, "cut", -16, 22, "right"),
    ("biodatlab-whisper-th", 0.281, 0.0, "blind", 18, 0, "left"),
    ("typhoon-whisper-large-v3", 0.082, 0.0, "blind", 18, 0, "left"),
]

STT_FULL_TEXT = {
    "en": dict(
        title="Eight local candidates, one gate, one survivor.",
        sub="Going smaller moves a model right without moving it up.",
        y="English identified as English  →  higher is better",
        x="Thai character error rate  →  lower is better  ·  log scale",
        gate="bilingual gate · 95%",
        small="the small end trades Thai accuracy away\nand gains no language identification for it",
        blind="both Thai-specialised models return\nno language field at all",
    ),
    "th": dict(
        title="แปดตัวเลือกในเครื่อง หนึ่งด่าน รอดตัวเดียว",
        sub="ย่อโมเดลลง ทำให้ขยับไปทางขวา แต่ไม่ได้ขยับขึ้น",
        y="ภาษาอังกฤษที่ถูกระบุว่าเป็นอังกฤษ (ยิ่งสูงยิ่งดี)",
        x="อัตราตัวอักษรผิดภาษาไทย (ยิ่งต่ำยิ่งดี) · สเกลล็อก",
        gate="ด่านสองภาษา · 95%",
        small="ฝั่งโมเดลเล็กแลกความแม่นภาษาไทยทิ้งไป\nโดยไม่ได้การระบุภาษากลับมาเลย",
        blind="โมเดลเฉพาะทางภาษาไทยทั้งสองตัว\nไม่คืนค่าภาษาเลยแม้แต่คลิปเดียว",
    ),
}

STT_FULL_NOTE = {
    "en": """
STT - the gate, whole field
===========================
What the chart shows
  All eight local speech-to-text candidates on the two axes that decided the choice:
    horizontal  Thai character error rate, lower is better, on a LOG scale
    vertical    share of English questions correctly identified as English

  The dashed line at 95% is the documented pass mark from BENCHMARK_PLAN.md, set
  before measuring. Language identification is a gate rather than a score because
  the detected language chooses the answer language AND the speech voice.

The result
  Exactly one candidate is above the line: large-v3-turbo, at 96% (27 of 28).

  The four smaller Whisper sizes sit to the right of it - worse Thai - without
  sitting any higher. small 71%, base 79%, tiny 75%: better than large-v3's 68% on
  English, and still nowhere near the gate, while Thai CER runs from 0.227 to 0.619.
  Shrinking the model does not buy the gate.

  The two Thai-specialised models sit on the floor, and that is an absence rather
  than a score: through the transformers pipeline they return no language field on
  any of the 365 clips, so the kiosk has nothing to switch on.

Why a log axis
  Thai CER spans 0.082 to 0.619 here. Drawn linearly, the four models that trade off
  against each other compress into the left eighth of the plot with overlapping
  labels. The log axis spreads the whole field, at the cost of asking the reader to
  read equal spacing as equal ratio - which is why the linear four-model version is
  kept as the poster figure and this one is for a narrated slide.

Sources: AI_BENCHMARK_REPORT.md section 1, outputs/stt_benchmark_20260819_114203.md.
""",
    "th": """
STT - ด่านสองภาษา ทั้งสนาม
==========================
กราฟนี้แสดงอะไร
  ผู้เข้าแข่งขันที่รันในเครื่องทั้งแปดตัว บนสองแกนที่ใช้ตัดสิน
    แนวนอน  อัตราตัวอักษรผิดภาษาไทย ยิ่งต่ำยิ่งดี สเกลล็อก
    แนวตั้ง  สัดส่วนคำถามภาษาอังกฤษที่ถูกระบุว่าเป็นอังกฤษ

  เส้นประที่ 95% คือเกณฑ์ผ่านที่เขียนไว้ใน BENCHMARK_PLAN.md ก่อนวัด การระบุภาษา
  เป็นด่านไม่ใช่คะแนน เพราะภาษาที่ตรวจได้เลือกทั้งภาษาที่ตอบและเสียงที่ใช้พูด

ผลลัพธ์
  มีตัวเดียวที่อยู่เหนือเส้น คือ large-v3-turbo ที่ 96% (27 จาก 28)

  โมเดล Whisper ขนาดเล็กสี่ตัวอยู่ทางขวาของมัน คือถอดไทยแย่กว่า โดยไม่ได้อยู่สูงกว่าเลย
  small 71% base 79% tiny 75% ดีกว่า large-v3 ที่ 68% ก็จริง แต่ยังห่างด่านมาก
  ขณะที่ CER ภาษาไทยไล่จาก 0.227 ถึง 0.619 การย่อโมเดลจึงไม่ได้ทำให้ผ่านด่าน

  โมเดลเฉพาะทางภาษาไทยสองตัวอยู่ที่พื้น ซึ่งเป็นการไม่มีค่า ไม่ใช่การได้คะแนนศูนย์
  เพราะผ่าน transformers pipeline แล้วไม่คืนค่าภาษาเลยทั้ง 365 คลิป

ทำไมใช้สเกลล็อก
  CER ภาษาไทยในกราฟนี้กว้างจาก 0.082 ถึง 0.619 ถ้าวาดแบบเชิงเส้น สี่ตัวที่ trade-off
  กันจริงจะถูกบีบอยู่ในหนึ่งในแปดทางซ้ายของกราฟ และป้ายชื่อทับกัน สเกลล็อกกระจายได้ครบ
  แลกกับการที่ผู้อ่านต้องรู้ว่าระยะเท่ากันคืออัตราส่วนเท่ากัน จึงเก็บเวอร์ชันเชิงเส้น
  สี่โมเดลไว้เป็นภาพสำหรับโปสเตอร์ และใช้ภาพนี้กับสไลด์ที่มีคนบรรยาย

ที่มา: AI_BENCHMARK_REPORT.md หัวข้อ 1, outputs/stt_benchmark_20260819_114203.md
""",
}


def chart_stt_gate_full(lang: str) -> None:
    t = STT_FULL_TEXT[lang]
    fig, ax = plt.subplots(figsize=(12, 7.2))
    x_lo, x_hi, y_lo, y_hi = 0.070, 0.78, -8.0, 103.0

    ax.add_patch(plt.Rectangle((x_lo, STT_GATE), x_hi - x_lo, 100 - STT_GATE,
                               facecolor=ROUTE_WASH, edgecolor="none", zorder=0))
    setup(ax, t["title"], t["y"], t["x"], t["sub"])
    ax.axhline(STT_GATE, color=ROUTE, linewidth=2.0, linestyle=(0, (5, 4)), zorder=2)
    ax.text(x_lo + 0.002, STT_GATE + 1.5, t["gate"], color=ROUTE, fontsize=15,
            fontweight="bold", ha="left", va="bottom", zorder=3)

    for name, cer, langid, role, dx, dy, ha in STT_FULL_POINTS:
        colour = {"pick": ROUTE, "cut": FLAG, "blind": INK_2}[role]
        if role == "blind":
            ax.scatter(cer, langid, s=330, facecolors="none", edgecolors=colour,
                       linewidths=2.6, zorder=4)
        else:
            ax.scatter(cer, langid, s=320, color=colour, zorder=4,
                       edgecolors="white", linewidths=2.5)
        label(ax, (cer, langid), name, dx=dx, dy=dy, color=colour, size=17,
              weight="bold" if role == "pick" else "normal", ha=ha)

    # Anchored to the right edge: left-anchored at this x the second line ran past the spine.
    ax.text(0.75, 45, t["small"], color=INK_2, fontsize=15, ha="right", va="center",
            linespacing=1.4)
    ax.text(0.105, 14, t["blind"], color=INK_2, fontsize=15, ha="left", va="center",
            linespacing=1.4)

    ax.set_xscale("log")
    ax.set_xlim(x_lo, x_hi)
    ax.set_ylim(y_lo, y_hi)
    ax.set_xticks([0.08, 0.10, 0.15, 0.25, 0.40, 0.60])
    ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax.get_xaxis().set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_yticks([0, 20, 40, 60, 80, 100])
    ax.set_yticklabels(["0%", "20%", "40%", "60%", "80%", "100%"])
    save(fig, "stt_gate_full_field", lang, STT_FULL_NOTE[lang])


# ══ 1b. STT — the size ladder ════════════════════════════════════════════════
# From the six-size run (outputs/stt_benchmark_20260819_114203.md): the whole Whisper
# family on the same 365 clips, answering one deployment question — is a small model
# good enough to move the kiosk onto a machine with no graphics card?
#
# Two panels rather than two y-axes on one plot. The measures are a rate and a
# percentage with unrelated scales, and a twin-axis chart lets the drawing decide which
# line looks like it is winning. Sharing the x order and stacking is the same comparison
# without that thumb on the scale.
#
# Colour carries one thing only: which model is the current pick. Every other bar is the
# recessive grey in both panels, because a bar that changes colour between panels reads
# as a different entity. The gate line, not colour, is what separates pass from fail.
STT_LADDER = [
    # label, parameters, Thai CER, English language-ID %
    ("large-v3", "1.55B", 0.091, 67.9),
    ("large-v3-turbo", "809M", 0.147, 96.4),
    ("medium", "769M", 0.141, 60.7),
    ("small", "244M", 0.227, 71.4),
    ("base", "74M", 0.494, 78.6),
    ("tiny", "39M", 0.619, 75.0),
]
STT_LADDER_PICK = "large-v3-turbo"

STT_LADDER_TEXT = {
    "en": dict(
        title="Shrinking the model does not shrink the problem.",
        sub="Thai transcription degrades four times over, and no small model reaches the gate.",
        top="Thai character error rate  →  lower is better",
        bottom="English identified as English  →  the gate is 95%",
        x="model, largest to smallest",
        gate="bilingual gate · 95%",
        note="tiny is 2.3× faster than the pick and 4.2× worse at Thai",
    ),
    "th": dict(
        title="ย่อโมเดลไม่ได้ย่อปัญหา",
        sub="ถอดเสียงไทยแย่ลงสี่เท่า และไม่มีโมเดลเล็กตัวไหนถึงด่าน",
        top="อัตราตัวอักษรผิดภาษาไทย (ยิ่งต่ำยิ่งดี)",
        bottom="ภาษาอังกฤษที่ถูกระบุว่าเป็นอังกฤษ (ด่านอยู่ที่ 95%)",
        x="โมเดล เรียงจากใหญ่ไปเล็ก",
        gate="ด่านสองภาษา · 95%",
        note="tiny เร็วกว่าตัวที่เลือก 2.3 เท่า แต่ถอดไทยแย่กว่า 4.2 เท่า",
    ),
}

STT_LADDER_NOTE = {
    "en": """
STT - the size ladder
=====================
What the chart shows
  Six sizes of the Whisper family measured on the same 365-clip set, ordered from
  largest to smallest.
    top panel     Thai character error rate, lower is better
    bottom panel  share of English questions identified as English, against the
                  documented 95% pass mark

The result
  large-v3        1.55B   CER 0.091   language-ID 68%
  large-v3-turbo   809M   CER 0.147   language-ID 96%   <- the pick
  medium           769M   CER 0.141   language-ID 61%
  small            244M   CER 0.227   language-ID 71%
  base              74M   CER 0.494   language-ID 79%
  tiny              39M   CER 0.619   language-ID 75%

Why this matters
  The question behind the run is a deployment question: can a smaller model take the
  kiosk off the GPU? Every part of the answer is worse than the size difference
  suggests. Going from the pick to tiny drops 95% of the parameters and buys only
  2.3x the speed - most of a clip's time is fixed cost, not model arithmetic. Thai
  accuracy gets 4.2x worse over the same step, domain terms survive 30% -> 2%, and the
  share of clips that resolve to the right shop falls 54% -> 17%. VRAM peak only drops
  from 3,713 MiB to 2,316 MiB, because the runtime's own footprint dominates: the card
  is still needed.

  And nothing in the small half clears the language gate - base, the best of them,
  reaches 79%. So the GPU-free path has to be the cloud, not a smaller local model.

Sources: AI_BENCHMARK_REPORT.md section 1, outputs/stt_benchmark_20260819_114203.md.
""",
    "th": """
STT - บันไดขนาดโมเดล
====================
กราฟนี้แสดงอะไร
  โมเดลตระกูล Whisper หกขนาด วัดบนชุดทดสอบเดียวกัน 365 คลิป เรียงจากใหญ่ไปเล็ก
    แผงบน   อัตราตัวอักษรผิดภาษาไทย ยิ่งต่ำยิ่งดี
    แผงล่าง สัดส่วนคำถามภาษาอังกฤษที่ถูกระบุว่าเป็นอังกฤษ เทียบกับเกณฑ์ผ่าน 95%

ผลลัพธ์
  large-v3        1.55B   CER 0.091   ระบุภาษา 68%
  large-v3-turbo   809M   CER 0.147   ระบุภาษา 96%   <- ตัวที่เลือก
  medium           769M   CER 0.141   ระบุภาษา 61%
  small            244M   CER 0.227   ระบุภาษา 71%
  base              74M   CER 0.494   ระบุภาษา 79%
  tiny              39M   CER 0.619   ระบุภาษา 75%

ทำไมถึงสำคัญ
  คำถามที่อยู่เบื้องหลังการรันนี้เป็นคำถามเรื่องการติดตั้ง: โมเดลเล็กพอจะย้ายตู้ออกจาก
  GPU ได้ไหม คำตอบแย่กว่าที่ผลต่างของขนาดบอกไว้ทุกด้าน จากตัวที่เลือกไปถึง tiny
  พารามิเตอร์หายไป 95% แต่ได้ความเร็วเพิ่มแค่ 2.3 เท่า เพราะเวลาส่วนใหญ่ของหนึ่งคลิป
  เป็นต้นทุนคงที่ ไม่ใช่การคำนวณของโมเดล ขณะที่ความแม่นภาษาไทยแย่ลง 4.2 เท่า
  ชื่อร้านรอดจาก 30% เหลือ 2% และสัดส่วนคลิปที่หาร้านถูกเจอลดจาก 54% เหลือ 17%
  ส่วน VRAM สูงสุดลดจาก 3,713 MiB เหลือ 2,316 MiB เท่านั้น เพราะค่าคงที่ของ runtime
  กินที่เกือบทั้งหมด การ์ดจอจึงยังจำเป็นอยู่ดี

  และไม่มีตัวไหนในครึ่งเล็กผ่านด่านระบุภาษาเลย ตัวที่ดีที่สุดคือ base ที่ 79%
  ทางที่ไม่ใช้ GPU จึงต้องเป็นคลาวด์ ไม่ใช่โมเดลเล็กในเครื่อง

ที่มา: AI_BENCHMARK_REPORT.md หัวข้อ 1, outputs/stt_benchmark_20260819_114203.md
""",
}


def chart_stt_size(lang: str) -> None:
    t = STT_LADDER_TEXT[lang]
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(12, 10.2), height_ratios=[1, 1])
    fig.subplots_adjust(hspace=0.40)

    names = [row[0] for row in STT_LADDER]
    ticks = [f"{name}\n{params}" for name, params, _, _ in STT_LADDER]
    colours = [ROUTE if name == STT_LADDER_PICK else INK_3 for name in names]
    x = range(len(STT_LADDER))

    setup(top, t["title"], t["top"], "", t["sub"])
    top.bar(x, [row[2] for row in STT_LADDER], color=colours, width=0.52, zorder=3)
    for i, row in enumerate(STT_LADDER):
        top.text(i, row[2] + 0.018, f"{row[2]:.3f}", ha="center", va="bottom",
                 color=INK, fontsize=17, fontweight="bold" if names[i] == STT_LADDER_PICK else "normal")
    top.set_ylim(0, 0.72)
    top.set_yticks([0, 0.2, 0.4, 0.6])
    top.set_xticks(list(x))
    top.set_xticklabels([""] * len(names))

    # The bottom panel gets its own axis title in the same place setup() puts one, so both
    # panels read the same way; it does not get the figure title a second time.
    bottom.spines["top"].set_visible(False)
    bottom.spines["right"].set_visible(False)
    bottom.tick_params(length=5, width=1.2)
    bottom.grid(axis="y", zorder=0)
    bottom.set_axisbelow(True)
    bottom.text(0, 1.03, t["bottom"], transform=bottom.transAxes, ha="left", va="bottom",
                color=INK_2, fontsize=17)

    # The gate wash stops at 100 rather than at the axis top: a band above a percentage
    # ceiling is unreachable, and colouring it makes the passing region look bigger.
    bottom.add_patch(Rectangle((-0.6, STT_GATE), len(names) - 0.8, 100 - STT_GATE,
                               facecolor=ROUTE_WASH, edgecolor="none", zorder=0))
    bottom.bar(x, [row[3] for row in STT_LADDER], color=colours, width=0.52, zorder=3)
    for i, row in enumerate(STT_LADDER):
        bottom.text(i, row[3] + 2.0, f"{row[3]:.0f}%", ha="center", va="bottom",
                    color=INK, fontsize=17, fontweight="bold" if names[i] == STT_LADDER_PICK else "normal")
    bottom.axhline(STT_GATE, color=ROUTE, linewidth=2.0, linestyle=(0, (5, 4)), zorder=4)
    bottom.text(len(names) - 0.55, STT_GATE + 2.5, t["gate"], color=ROUTE, fontsize=15,
                fontweight="bold", ha="right", va="bottom", zorder=5)
    bottom.set_ylim(0, 118)
    bottom.set_yticks([0, 25, 50, 75, 100])
    bottom.set_yticklabels(["0%", "25%", "50%", "75%", "100%"])
    bottom.set_xticks(list(x))
    bottom.set_xticklabels(ticks)
    bottom.set_xlim(-0.6, len(names) - 0.4)
    top.set_xlim(-0.6, len(names) - 0.4)

    bottom.text(0, -0.26, f'{t["x"]} · {t["note"]}', transform=bottom.transAxes,
                ha="left", va="top", color=INK_2, fontsize=16)

    save(fig, "stt_size_ladder", lang, STT_LADDER_NOTE[lang])


# ══ 1b. STT — both failures as error ═════════════════════════════════════════
# A reviewer asked why one figure carries a character error rate and a language-identification
# accuracy at once. The answer is that both failures end the turn, but the figure was making
# that hard to see: one axis pointed down for good and the other up. Restating the language
# result as its error - English NOT identified as English - puts both on one scale, in one
# direction, and the pick becomes the only model with two short bars.
#
# A grouped bar rather than the scatter because a bar chart survives being read from two
# metres, and because the ranking rule can then be stated outright: models are ordered by
# their WORSE error, which is exactly the rule the kiosk applies. Nothing here is new data;
# it is the same run as the scatter, expressed so the two numbers are comparable.
#
# The two Thai-specialised models return no language field at all through the transformers
# pipeline. That is not a 100% error rate at a task they attempted - they never attempt it -
# so their English bar is hatched and called out rather than drawn as a measurement.
STT_ERROR_ROWS = [
    # name, Thai character error %, English not-identified-as-English %, attempted language ID
    ("large-v3-turbo", 14.7, 3.6, True),
    ("small", 22.7, 28.6, True),
    ("large-v3", 9.1, 32.1, True),
    ("medium", 14.1, 39.3, True),
    ("base", 49.4, 21.4, True),
    ("tiny", 61.9, 25.0, True),
    ("typhoon-whisper-large-v3", 8.2, 100.0, False),
    ("biodatlab-whisper-th", 28.1, 100.0, False),
]

# Green and violet rather than the poster's green/orange pair: the two series here are two
# measurements, not a pick-versus-rejected pair, and green/orange separate by only ΔE 7.7 for
# a deuteranope. This pair clears 19.9, and every bar carries its number as well.
SERIES_THAI = "#00794A"
SERIES_ENGLISH = "#5B3FA8"

STT_ERROR_TEXT = {
    "en": dict(
        title="One model fails at neither language.",
        sub="Both bars are error rates, so shorter is better on both rows.\nRanked by each model's worse number — the rule the kiosk applies.",
        x="Error rate, %  →  lower is better",
        ylabel="",
        thai="Thai characters wrong",
        english="English not identified as English",
        blind="n/a  —  typhoon-whisper and biodatlab-whisper-th return no language field at all, so the kiosk\nhas nothing to switch its reply language on. Those two bars mark an absence, not a measurement.",
        pick="the only model under 15% on both",
    ),
    "th": dict(
        title="มีโมเดลเดียวที่ไม่พังสักภาษา",
        sub="ทั้งสองแท่งคืออัตราความผิดพลาด ยิ่งสั้นยิ่งดีทั้งคู่\nเรียงตามค่าที่แย่กว่าของแต่ละโมเดล ซึ่งเป็นกฎเดียวกับที่ตู้ใช้ตัดสิน",
        x="อัตราความผิดพลาด % (ยิ่งต่ำยิ่งดี)",
        ylabel="",
        thai="ตัวอักษรไทยที่ถอดผิด",
        english="ภาษาอังกฤษที่ไม่ถูกระบุว่าเป็นอังกฤษ",
        blind="n/a  —  typhoon-whisper และ biodatlab-whisper-th ไม่คืนค่าภาษามาเลย ตู้จึงไม่มีอะไรใช้ตัดสินว่า\nจะตอบเป็นภาษาไหน สองแท่งนั้นแทนการไม่มีข้อมูล ไม่ใช่ค่าที่วัดได้",
        pick="ตัวเดียวที่ต่ำกว่า 15% ทั้งสองแท่ง",
    ),
}

STT_ERROR_NOTE = {
    "en": """
STT - both failure modes as error rates
=======================================
What the chart shows
  Eight local speech-to-text candidates, two bars each, one scale:

    Thai characters wrong                      character error rate, %
    English not identified as English          100 - language-ID accuracy, %

  Both are errors and both end a turn, so the model the kiosk needs is the one
  with two short bars - not the one that wins either row.

Why it replaced the scatter
  The earlier figure plotted Thai error against English language-ID *accuracy*:
  one axis good-is-down, the other good-is-up, which asks a poster reader to hold
  two directions at once. The measurements are unchanged; only the framing is.

The result
  large-v3-turbo   14.7% Thai / 3.6% English   -> shipped
  large-v3          9.1% Thai / 32.1% English  - best Thai in the field, and it
                                                 translates English into Malay
  typhoon-whisper   8.2% Thai / no language field at all
  biodatlab-th     28.1% Thai / no language field at all
  small, medium, base, tiny all fail the English row by 21-39%.

Why the second row matters as much as the first
  A misidentified language picks the wrong answer language AND the wrong voice.
  The whole turn is wrong, not one word of it - which is why the ranking is by
  the worse of the two numbers rather than by their average.

Source: outputs/stt_benchmark_20260816_221033.md - 365 clips, 4 speakers.
""",
    "th": """
STT - แสดงความผิดพลาดทั้งสองแบบเป็นอัตราเดียวกัน
===============================================
กราฟนี้แสดงอะไร
  โมเดลถอดเสียงในเครื่อง 8 ตัว ตัวละ 2 แท่ง บนสเกลเดียวกัน

    ตัวอักษรไทยที่ถอดผิด               อัตราตัวอักษรผิด %
    อังกฤษที่ไม่ถูกระบุว่าเป็นอังกฤษ    100 - ความแม่นการระบุภาษา %

  ทั้งคู่คือความผิดพลาดและทำให้บทสนทนาพังทั้งรอบ ตู้จึงต้องการโมเดลที่แท่งสั้นทั้งสอง
  ไม่ใช่โมเดลที่ชนะแถวใดแถวหนึ่ง

ทำไมถึงเปลี่ยนจากกราฟกระจาย
  ของเดิมวางอัตราผิดภาษาไทยไว้แกนหนึ่ง และความแม่นการระบุภาษาอังกฤษไว้อีกแกน
  แกนหนึ่งยิ่งต่ำยิ่งดี อีกแกนยิ่งสูงยิ่งดี คนอ่านโปสเตอร์ต้องถือสองทิศพร้อมกัน
  ตัวเลขทั้งหมดเป็นชุดเดิม เปลี่ยนแค่วิธีนำเสนอ

ผลลัพธ์
  large-v3-turbo   ไทย 14.7% / อังกฤษ 3.6%   -> เลือกใช้
  large-v3         ไทย 9.1% / อังกฤษ 32.1%  - ถอดไทยดีที่สุดในสนาม แต่แปลอังกฤษเป็นมลายู
  typhoon-whisper  ไทย 8.2% / ไม่คืนค่าภาษาเลย
  biodatlab-th     ไทย 28.1% / ไม่คืนค่าภาษาเลย
  small, medium, base, tiny ตกแถวอังกฤษทั้งหมดที่ 21-39%

ทำไมแถวที่สองสำคัญเท่าแถวแรก
  ระบุภาษาผิด = ตอบผิดภาษา และใช้เสียงผิดคน ทั้งรอบสนทนาผิด ไม่ใช่ผิดแค่คำเดียว
  การจัดอันดับจึงใช้ค่าที่แย่กว่าของแต่ละโมเดล ไม่ใช่ค่าเฉลี่ย

ที่มา: outputs/stt_benchmark_20260816_221033.md - 365 คลิป ผู้พูด 4 คน
""",
}


def chart_stt_errors(lang: str) -> None:
    text = STT_ERROR_TEXT[lang]
    rows = sorted(STT_ERROR_ROWS, key=lambda r: max(r[1], r[2]))
    names = [r[0] for r in rows]
    thai = [r[1] for r in rows]
    english = [r[2] for r in rows]
    attempted = [r[3] for r in rows]

    with plt.rc_context({**BASE_RC, "font.sans-serif": FONT_STACK[lang]}):
        fig, ax = plt.subplots(figsize=(13.5, 8.2))
        positions = range(len(rows))
        height = 0.38
        offset = height / 2 + 0.02  # a surface gap between the two bars of a pair

        for i, (value, drawn) in enumerate(zip(english, attempted)):
            ax.barh(i + offset, value, height=height, color=SERIES_ENGLISH,
                    hatch=None if drawn else "///", edgecolor="none" if drawn else "#FFFFFF",
                    linewidth=0, zorder=3, alpha=1.0 if drawn else 0.55)
        ax.barh([i - offset for i in positions], thai, height=height,
                color=SERIES_THAI, zorder=3)

        # Every bar carries its number: the pair separates by ΔE 19.9 for a deuteranope,
        # and on a poster the value is the content rather than a decoration.
        for i, value in enumerate(thai):
            ax.text(value + 1.2, i - offset, f"{value:.1f}", va="center", ha="left",
                    fontsize=15, color=INK_2)
        for i, (value, drawn) in enumerate(zip(english, attempted)):
            shown = f"{value:.1f}" if drawn else "n/a"
            ax.text(value + 1.2 if drawn else 101.2, i + offset, shown, va="center", ha="left",
                    fontsize=15, color=INK_2)

        ax.set_yticks(list(positions))
        ax.set_yticklabels(names, fontsize=17, color=INK)
        ax.invert_yaxis()
        ax.set_xlim(0, 118)
        ax.set_xticks([0, 20, 40, 60, 80, 100])
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.tick_params(axis="x", length=5, width=1.2)
        ax.grid(axis="x", zorder=0)
        ax.set_axisbelow(True)
        ax.set_xlabel(text["x"], labelpad=14)
        ax.text(0, 1.17, text["title"], transform=ax.transAxes, ha="left", va="bottom",
                color=INK, fontsize=23, fontweight="bold")
        ax.text(0, 1.02, text["sub"], transform=ax.transAxes, ha="left", va="bottom",
                color=INK_2, fontsize=16, linespacing=1.4)

        # Above the plot on the right: the subtitle occupies the left of that band, and every
        # other position inside the axes collides with either a bar or a callout.
        ax.legend(handles=[
            Rectangle((0, 0), 1, 1, color=SERIES_THAI, label=text["thai"]),
            Rectangle((0, 0), 1, 1, color=SERIES_ENGLISH, label=text["english"]),
        ], loc="upper left", bbox_to_anchor=(0.0, -0.13), ncol=2,
            frameon=False, fontsize=16, handlelength=1.4, columnspacing=2.4)

        ax.annotate(text["pick"], xy=(14.7, -offset), xytext=(150, -6),
                    textcoords="offset points", fontsize=15, color=SERIES_THAI,
                    fontweight="bold", va="center")
        # A footnote rather than a callout: the two hatched bars run to the axis edge, so
        # there is no clear space beside them to write in.
        ax.text(0, -0.26, text["blind"], transform=ax.transAxes, ha="left", va="top",
                color=INK_2, fontsize=14, linespacing=1.3)

        save(fig, "stt_two_errors", lang, STT_ERROR_NOTE[lang])


# ══ 2. LLM — quality against speed ═══════════════════════════════════════════
# From the 200-case stratified run (outputs/llm_benchmark_200case_*.md). The earlier
# version of this chart plotted a flat 28-scenario rubric on which every model scored
# 96-99: a set that easy cannot separate models, which is the finding that motivated
# rebuilding it. Weighted accuracy on the stratified set spreads the same field over
# 48 points.
# Scenario-weighted, matching the table on the same slide. The earlier version of this list
# held the difficulty-weighted numbers from before the states_price fix, so the figure said
# 87.6% while the table beside it said 94.0% for the same model - and the two disagreed on
# second place as well.
LLM_POINTS = [
    # name, e2e median seconds, scenario-weighted accuracy %, role, dx, dy, ha
    ("qwen3:4b-instruct", 1.19, 94.0, "pick", 16, 20, "left"),
    ("qwen3:8b", 1.78, 80.4, "other", 16, 16, "left"),
    ("llama3.1:8b", 1.41, 80.3, "other", 16, -20, "left"),
    ("phi4-mini", 1.70, 73.9, "other", 16, -18, "left"),
    ("qwen3.5:9b", 3.06, 70.1, "spill", -16, 18, "right"),
    ("Typhoon2.1-4B", 1.40, 45.7, "cut", 16, 16, "left"),
    ("gemma3:4b", 1.19, 42.8, "cut", 16, -16, "left"),
]

LLM_TEXT = {
    "en": dict(
        title="The smallest model is also the most accurate.",
        sub="The model only phrases a tool result, so size buys less than restraint does.",
        y="Weighted accuracy over 200 cases, by what the visitor asked  →  higher is better",
        x="End-to-end response time, seconds  →  lower is better",
        spill="spills out of VRAM",
        pick="same speed as gemma3:4b,\ntwice the accuracy",
    ),
    "th": dict(
        title="โมเดลที่เล็กที่สุด คือโมเดลที่แม่นที่สุด",
        sub="เพราะโมเดลแค่เรียบเรียงผลจากเครื่องมือ ขนาดจึงช่วยน้อย สิ่งที่ตัดสินคือโมเดลยอมตอบเท่าที่ข้อมูลมีหรือเปล่า",
        y="ความแม่นถ่วงน้ำหนักตามชนิดคำถาม จาก 200 กรณี (ยิ่งสูงยิ่งดี)",
        x="เวลาตอบรวมทั้งระบบ วินาที (ยิ่งต่ำยิ่งดี)",
        spill="ล้นออกจาก VRAM",
        pick="เร็วเท่า gemma3:4b\nแต่แม่นกว่าสองเท่า",
    ),
}

LLM_NOTE = {
    "en": """
LLM - quality against speed
===========================
What the chart shows
  Seven candidate language models on two axes:
    horizontal  end-to-end response time, median, seconds
    vertical    accuracy over 200 kiosk cases, weighted by what an error costs
                the visitor - route 1x, shop info 2x, product 2x, promotion 3x,
                a fabricated answer 4x

  Every question runs through the kiosk's real pipeline: same prompts, same
  grounded payloads, same session handling as production. The model never
  chooses a route and never looks up a fact - it phrases a tool result. That
  is what makes accuracy checkable at all, because the tool payload is the
  ground truth the answer is graded against.

The result
  qwen3:4b-instruct  94.0% weighted, 1.19s median, 3.4 GB VRAM  -> shipped
  qwen3:8b           80.4%, 1.78s
  llama3.1:8b        80.3%, 1.41s
  phi4-mini          73.9%, 1.70s
  qwen3.5:9b         70.1%, 3.06s - spills out of 8 GB VRAM
  Typhoon2.1-4B      45.7%, 1.40s
  gemma3:4b          42.8%, 1.19s - identical speed, under half the accuracy

Why a 4B model outscores an 8B one
  The gap is one failure mode rather than many. qwen3:8b states a number that is
  absent from the tool payload 9 times; qwen3:4b-instruct does so twice. Asked the
  price of a bank service that carries no price field, the 8B model answered "The
  cost is 0.00 THB" - sound reasoning, invented fact.

  qwen3:8b is a reasoning model and qwen3:4b-instruct is instruction-tuned; the
  p90 latencies, 16.9s against 2.2s, are the visible half of that difference. This
  task supplies the facts and asks only for phrasing, so deliberation buys nothing
  and creates room to infer what was never given.

  Across the field, parameter count does not track accuracy at all: 9B scores 70.1,
  8B scores 80.4, 4B scores 94.0. That is a statement about this task - facts
  supplied, restatement required - and not about model size in general.

Why this chart has been rebuilt twice
  The first version plotted a flat 28-scenario rubric on which every model scored
  between 96 and 99 - not seven good models, a test set too easy to separate them.
  The second graded 200 cases by difficulty tier, which measured how hard a question
  sounded rather than what an error would cost. This one weights by what the visitor
  asked, which is the axis a mall operator can act on.

  A scoring bug found during that second rebuild inflated nothing and deflated
  several models: `states_price` was demanded of questions that never asked a price.
  Re-grading the stored answers, with no new inference, moved two models by more
  than twenty points and swapped second place.

Source: outputs/llm_benchmark_200case_*.md, AI_BENCHMARK_REPORT.md section 2.
""",
    "th": """
LLM - คุณภาพเทียบกับความเร็ว
=============================
กราฟนี้แสดงอะไร
  โมเดลภาษาเจ็ดตัว บนสองแกน
    แกนนอน  เวลาตอบรวมทั้งระบบ ค่ามัธยฐาน หน่วยวินาที
    แกนตั้ง  ความแม่นจาก 200 กรณี ถ่วงน้ำหนักตามความเสียหายที่ผู้เยี่ยมชมได้รับ
              เส้นทาง 1x ข้อมูลร้าน 2x สินค้า 2x โปรโมชั่น 3x คำตอบที่แต่งขึ้น 4x

  ทุกคำถามวิ่งผ่าน pipeline จริงของตู้ ทั้ง prompt ข้อมูลที่ส่งให้
  และการจัดการ session เหมือนตอนใช้งานจริง
  โมเดลไม่เคยเลือกเส้นทางและไม่เคยค้นข้อเท็จจริงเอง มันแค่เรียบเรียง
  ผลจากเครื่องมือ นี่คือเหตุผลที่วัดความแม่นได้จริง
  เพราะข้อมูลที่ส่งให้คือเฉลยที่ใช้ตรวจคำตอบ

ผลลัพธ์
  qwen3:4b-instruct  94.0% ถ่วงน้ำหนัก, 1.19 วินาที, 3.4 GB VRAM  -> เลือกใช้จริง
  qwen3:8b           80.4%, 1.78 วินาที
  llama3.1:8b        80.3%, 1.41 วินาที
  phi4-mini          73.9%, 1.70 วินาที
  qwen3.5:9b         70.1%, 3.06 วินาที - ล้นออกจาก VRAM 8 GB
  Typhoon2.1-4B      45.7%, 1.40 วินาที
  gemma3:4b          42.8%, 1.19 วินาที - เร็วเท่ากัน แต่แม่นไม่ถึงครึ่ง

ทำไมโมเดล 4B ถึงแม่นกว่าโมเดล 8B
  ช่องว่างมาจากจุดอ่อนจุดเดียว ไม่ใช่หลายจุด qwen3:8b พูดตัวเลขที่ไม่มีใน
  ข้อมูลที่ส่งให้ถึง 9 ครั้ง ส่วน qwen3:4b-instruct พูดแค่ 2 ครั้ง ถูกถามราคา
  บริการธนาคารที่ไม่มีช่องราคาเลย โมเดล 8B ตอบว่า "ราคา 0.00 บาท" -
  ตรรกะถูกต้อง แต่เป็นตัวเลขที่แต่งขึ้นเอง

  qwen3:8b เป็นโมเดลที่คิดก่อนตอบ (reasoning) ส่วน qwen3:4b-instruct เป็น
  โมเดลทำตามคำสั่ง (instruction-tuned) ตัวเลข p90 latency 16.9 วินาที เทียบกับ
  2.2 วินาที คือครึ่งหนึ่งที่มองเห็นได้ของความต่างนี้ งานนี้มีข้อเท็จจริงป้อนให้
  แล้ว ต้องการแค่การเรียบเรียง การคิดเพิ่มจึงไม่ได้อะไร มีแต่สร้างช่องให้
  อนุมานสิ่งที่ไม่เคยมีใครบอก

  เมื่อดูทั้งสนาม ขนาดโมเดลไม่สัมพันธ์กับความแม่นเลย 9B ได้ 70.1
  8B ได้ 80.4  4B ได้ 94.0 นี่คือข้อสรุปเฉพาะงานนี้ - ข้อเท็จจริงถูกป้อนมาแล้ว
  งานคือการเรียบเรียงใหม่ - ไม่ใช่ข้อสรุปว่าโมเดลเล็กดีกว่าโดยทั่วไป

ทำไมกราฟนี้ถึงถูกสร้างใหม่สองครั้ง
  รุ่นแรกใช้ชุดทดสอบ 28 กรณีที่ไม่แบ่งระดับ ทุกโมเดลได้ 96 ถึง 99 -
  ไม่ได้แปลว่ามีโมเดลดีเจ็ดตัว แต่แปลว่าชุดทดสอบง่ายเกินกว่าจะแยกได้
  รุ่นที่สองให้คะแนนตามระดับความยาก ซึ่งวัดว่าคำถาม "ฟังดูยาก" แค่ไหน
  ไม่ใช่ความเสียหายที่เกิดขึ้นจริง กราฟนี้จึงถ่วงน้ำหนักตามสิ่งที่ผู้เยี่ยมชม
  ถามแทน ซึ่งเป็นแกนที่ผู้ดูแลห้างเอาไปใช้ตัดสินใจได้จริง

  ระหว่างสร้างรุ่นที่สอง เจอบั๊กการให้คะแนนที่ไม่ได้ทำให้ใครได้เปรียบ
  แต่ทำให้หลายโมเดลเสียคะแนนไปฟรี ๆ - ตัวตรวจ `states_price` เคยบังคับ
  ให้ต้องบอกราคาทั้งที่คำถามไม่เคยถามราคาเลย พอให้คะแนนคำตอบเดิมใหม่
  โดยไม่ต้องรันโมเดลซ้ำ สองโมเดลขยับมากกว่ายี่สิบแต้ม และอันดับสองก็สลับ

ที่มา: outputs/llm_benchmark_200case_*.md, AI_BENCHMARK_REPORT.md หัวข้อ 2
""",
}


def chart_llm(lang: str) -> None:
    t = LLM_TEXT[lang]
    fig, ax = plt.subplots(figsize=(12, 7.2))
    setup(ax, t["title"], t["y"], t["x"], subtitle=t["sub"])

    for name, seconds, quality, role, dx, dy, ha in LLM_POINTS:
        colour = {"pick": ROUTE, "spill": FLAG, "cut": INK_3, "other": INK_2}[role]
        ax.scatter(seconds, quality, s=330 if role == "pick" else 260, color=colour,
                   zorder=3, edgecolors="white", linewidths=2.5)
        label(ax, (seconds, quality), name, dx=dx, dy=dy, color=colour, size=19,
              weight="bold" if role == "pick" else "normal", ha=ha)

    label(ax, (3.06, 61.4), t["spill"], dx=-16, dy=-14, color=INK_3, size=15, ha="right")

    # gemma3:4b answers just as fast and gets half as much right. Drawn as the vertical
    # distance between two points that share an x, because "faster is better" is the
    # instinct this chart exists to interrupt.
    ax.annotate("", xy=(1.19, 86.0), xytext=(1.19, 41.8),
                arrowprops=dict(arrowstyle="<->", color=ROUTE, linewidth=1.8,
                                linestyle=(0, (4, 3))))
    # Right of the arrow, not left: anchored left of it the text ran off the plot and sat
    # over the y-axis tick labels.
    ax.text(1.26, 60, t["pick"], color=ROUTE, fontsize=15, ha="left", va="center",
            linespacing=1.4)

    ax.set_xlim(0.9, 3.5)
    ax.set_ylim(32, 96)
    ax.set_yticks([40, 50, 60, 70, 80, 90])
    ax.set_yticklabels([f"{v}%" for v in (40, 50, 60, 70, 80, 90)])
    ax.set_xticks([1.0, 1.5, 2.0, 2.5, 3.0, 3.5])
    save(fig, "llm_quality_vs_speed", lang, LLM_NOTE[lang])


# ══ 3. TTS — reliability, which is a count and not an average ════════════════
TTS_ENGINES = [
    ("F5-TTS-THAI\n(th, local GPU)", 10, 0),
    ("Kokoro-82M\n(en, CPU)", 10, 0),
    ("gpt-audio-mini\n(th, cloud)", 7, 3),
]

TTS_TEXT = {
    "en": dict(
        title="The cloud Thai voice fails on the tail, not on the average.",
        sub="One of the three failures invented a lift the router never produced.",
        y="Sentences out of 10",
        read="read the text as given",
        replied="answered instead of reading",
    ),
    "th": dict(
        title="เสียงไทยบนคลาวด์พังที่หาง ไม่ใช่ที่ค่าเฉลี่ย",
        sub="หนึ่งในสามประโยคที่พัง แต่งเส้นทางขึ้นมาเองว่าให้ขึ้นลิฟต์",
        y="จำนวนประโยค จากทั้งหมด 10 ประโยค",
        read="อ่านตามข้อความที่ส่งไป",
        replied="ตอบกลับแทนที่จะอ่าน",
    ),
}

TTS_NOTE = {
    "en": """
TTS — replied instead of read
=============================
What the chart shows
  Ten kiosk sentences were sent to each speech engine to be read aloud. The bar
  counts how many came back as speech of the text that was sent (green) and how
  many came back as the engine's own reply to that text instead (red).

The result
  F5-TTS-THAI (th, local GPU)   10 of 10 read correctly, warm median 2.11 s
  Kokoro-82M (en, CPU)          10 of 10 read correctly, warm median 1.11 s
  gpt-audio-mini (th, cloud)     7 of 10 read, 3 of 10 answered instead

Why this chart exists at all
  On average quality the cloud engine looks competitive, and on English brand-name
  retention it is actually better than the local engine — 90% against 50-60%. A
  chart of median character error rate would have recommended it.

  The failure is not in the average. Three sentences in ten were not read at all:
  the engine treated the text as a question and replied to it. One of those replies
  invented a lift, describing a route the router had never produced — which breaks
  the rule the entire project is built on.

  The failures are also not random. They land on sentences that read like assistant
  output: recommendations, promotions, statements of location. Those are precisely
  the sentences this kiosk generates most often, so 30% is a floor, not a worst case.

The consequence
  Thai speech synthesis is the only component of the stack with no clean CPU or
  cloud answer, and it is therefore the single deciding factor in whether a
  production rollout needs a GPU at all.

Measured with the disk cache disabled.
Source: AI_BENCHMARK_REPORT.md section 3.
""",
    "th": """
TTS — ตอบกลับแทนที่จะอ่าน
==========================
กราฟนี้แสดงอะไร
  ส่งประโยคที่ตู้ใช้พูดจริง 10 ประโยคให้แต่ละเครื่องสังเคราะห์เสียงอ่าน
  แท่งกราฟนับว่ากลับมาเป็นเสียงอ่านข้อความที่ส่งไปกี่ประโยค (สีเขียว)
  และกลับมาเป็นคำตอบของเครื่องนั้นต่อข้อความที่ส่งไปกี่ประโยค (สีแดง)

ผลลัพธ์
  F5-TTS-THAI (ไทย, GPU ในเครื่อง)  อ่านถูก 10 จาก 10 เวลาเฉลี่ยตอนอุ่นเครื่อง 2.11 วินาที
  Kokoro-82M (อังกฤษ, CPU)          อ่านถูก 10 จาก 10 เวลาเฉลี่ยตอนอุ่นเครื่อง 1.11 วินาที
  gpt-audio-mini (ไทย, คลาวด์)      อ่านถูก 7 จาก 10 และตอบกลับแทนอ่าน 3 จาก 10

ทำไมต้องมีกราฟนี้
  ถ้าดูคุณภาพเฉลี่ย เครื่องบนคลาวด์สูสีกับของเดิม
  และถ้าดูเรื่องชื่อแบรนด์อังกฤษที่รอด มันดีกว่าด้วยซ้ำ คือ 90% เทียบกับ 50-60%
  กราฟที่พล็อตค่ากลางของอัตราตัวอักษรผิดจะแนะนำให้ใช้ตัวนี้

  แต่ความผิดพลาดไม่ได้อยู่ที่ค่าเฉลี่ย มีสามประโยคจากสิบที่ไม่ได้ถูกอ่านเลย
  เครื่องมองข้อความนั้นเป็นคำถามแล้วตอบกลับ
  และหนึ่งในคำตอบนั้นแต่งลิฟต์ขึ้นมาเอง บรรยายเส้นทางที่ตัวคำนวณไม่เคยสร้าง
  ซึ่งทำลายกฎที่ทั้งโปรเจคยึดถือมาตั้งแต่วันแรก

  ประโยคที่พังก็ไม่ได้สุ่ม แต่ไปตกกับประโยคที่ฟังดูเหมือนคำตอบของผู้ช่วย
  คือประโยคแนะนำร้าน ประโยคบอกโปรโมชั่น และประโยคบอกตำแหน่ง
  ซึ่งเป็นประโยคที่ตู้พูดบ่อยที่สุดพอดี ตัวเลข 30% จึงเป็นขั้นต่ำ
  ไม่ใช่กรณีที่แย่ที่สุด

ผลที่ตามมา
  การสังเคราะห์เสียงภาษาไทยเป็นส่วนเดียวในระบบที่ยังไม่มีคำตอบทั้งบน CPU
  และบนคลาวด์ จึงกลายเป็นตัวชี้ขาดเพียงตัวเดียวว่าการติดตั้งจริง
  ยังต้องมีการ์ดจอหรือไม่

วัดโดยปิดแคชเสียงบนดิสก์
ที่มา: AI_BENCHMARK_REPORT.md หัวข้อ 3
""",
}


def chart_tts(lang: str) -> None:
    t = TTS_TEXT[lang]
    fig, ax = plt.subplots(figsize=(10.4, 6.8))

    names = [n for n, _, _ in TTS_ENGINES]
    read = [r for _, r, _ in TTS_ENGINES]
    replied = [x for _, _, x in TTS_ENGINES]

    ax.bar(names, read, color=ROUTE, width=0.5, zorder=3, label=t["read"])
    ax.bar(names, replied, bottom=read, color=FLAG, width=0.5, zorder=3, label=t["replied"])

    setup(ax, t["title"], t["y"], "", subtitle=t["sub"])

    for i, count in enumerate(replied):
        if count:
            ax.text(i, read[i] + count / 2, str(count), ha="center", va="center",
                    color="white", fontsize=22, fontweight="bold", zorder=4)

    ax.set_ylim(0, 12.6)
    ax.set_yticks([0, 5, 10])
    ax.legend(loc="upper left", frameon=False, fontsize=16, borderpad=0.2)
    ax.tick_params(axis="x", labelsize=16)
    save(fig, "tts_replied_vs_read", lang, TTS_NOTE[lang])


# ══ 4. The GPU-free bill ═════════════════════════════════════════════════════
COSTS = [5.40, 0.47, 0.0, None]  # None = the component with no answer yet

COST_TEXT = {
    "en": dict(
        title="The understanding layer runs GPU-free for $5.87 a kiosk-month.",
        sub="Priced from real usage accounting at 300 visitor questions per day.",
        y="US$ per kiosk / month",
        open="no candidate\nhas passed",
        labels=["Speech-to-text\ngpt-audio-mini", "Language model\nqwen3.7-flash",
                "English speech\nKokoro-82M (CPU)", "Thai speech\nstill open"],
    ),
    "th": dict(
        title="ชั้นความเข้าใจรันโดยไม่ใช้ GPU ที่ $5.87 ต่อตู้ต่อเดือน",
        sub="คิดจากการใช้งานจริงที่ 300 คำถามต่อวัน",
        y="ดอลลาร์ ต่อตู้ ต่อเดือน",
        open="ยังไม่มีตัวเลือก\nที่ผ่านเกณฑ์",
        labels=["การถอดเสียง\ngpt-audio-mini", "โมเดลภาษา\nqwen3.7-flash",
                "เสียงอังกฤษ\nKokoro-82M (CPU)", "เสียงไทย\nยังเปิดอยู่"],
    ),
}

COST_NOTE = {
    "en": """
The GPU-free bill
=================
What the chart shows
  What it costs per month to run one kiosk's AI layer on hardware with no graphics
  card, broken down by component. The dashed empty slot is not a zero — it is the
  one component that has no working GPU-free option yet.

The result
  Speech-to-text   gpt-audio-mini    $5.40 per kiosk-month
  Language model   qwen3.7-flash     $0.47 per kiosk-month
  English speech   Kokoro-82M        $0.00, runs on CPU
  Thai speech      no candidate      still open
  ----------------------------------------------------
  Total                              $5.87 per kiosk-month

  Priced from the providers' own usage accounting for the benchmark runs, assuming
  300 visitor questions per day and 1.4 model calls per question.

Why this matters commercially
  Both cloud replacements are not merely adequate but better than what they replace.
  gpt-audio-mini beats the local GPU model on Thai word error rate (0.00 against
  0.07) at 100% language identification. All five language models tested through
  OpenRouter scored 100 on the kiosk rubric.

  With the understanding layer off the GPU, a kiosk becomes an ordinary thin client
  and a screen. That removes the largest per-unit hardware cost from the rollout,
  and with it the largest per-unit failure mode.

The one open dependency
  Thai speech synthesis. Running the local Thai engine on CPU was measured, not
  assumed, and rejected: 585 times slower than on the GPU, 973 seconds for a single
  sentence, because the model iterates 32 times per sentence through 330 million
  parameters. Reducing the iteration count trades away the audio quality linearly —
  by the time it is fast enough, the output is noise.

  So the deciding question for a production rollout is not whether the AI can run
  without a GPU. It is whether Thai voice can.

Sources: AI_BENCHMARK_REPORT.md section 4, OPENROUTER_LLM_BENCHMARK.md.
""",
    "th": """
ค่าใช้จ่ายเมื่อไม่ใช้ GPU
=========================
กราฟนี้แสดงอะไร
  ค่าใช้จ่ายต่อเดือนในการรันชั้น AI ของตู้หนึ่งตู้บนเครื่องที่ไม่มีการ์ดจอ
  แยกตามส่วนประกอบ ช่องเส้นประที่ว่างอยู่ไม่ได้แปลว่าศูนย์
  แต่คือส่วนที่ยังไม่มีทางเลือกแบบไม่ใช้ GPU ที่ใช้งานได้จริง

ผลลัพธ์
  การถอดเสียง   gpt-audio-mini    $5.40 ต่อตู้ต่อเดือน
  โมเดลภาษา     qwen3.7-flash     $0.47 ต่อตู้ต่อเดือน
  เสียงอังกฤษ   Kokoro-82M        $0.00 รันบน CPU
  เสียงไทย      ยังไม่มีตัวเลือก   ยังเปิดอยู่
  ----------------------------------------------------
  รวม                             $5.87 ต่อตู้ต่อเดือน

  คิดจากบัญชีการใช้งานจริงของผู้ให้บริการในรอบที่วัดผล
  โดยสมมติที่ 300 คำถามต่อวัน และเรียกโมเดล 1.4 ครั้งต่อคำถาม

ทำไมเรื่องนี้สำคัญในเชิงธุรกิจ
  ตัวแทนบนคลาวด์ทั้งสองตัวไม่ได้แค่พอใช้ แต่ดีกว่าของเดิมที่มันมาแทน
  gpt-audio-mini ชนะโมเดลที่รันบน GPU ในเครื่องเรื่องอัตราคำผิดภาษาไทย
  คือ 0.00 เทียบกับ 0.07 และแยกภาษาถูก 100%
  ส่วนโมเดลภาษาที่ทดสอบผ่าน OpenRouter ทั้งห้าตัวได้ 100 คะแนนเต็มบนเกณฑ์ของตู้

  เมื่อชั้นความเข้าใจไม่ต้องพึ่งการ์ดจอแล้ว ตู้หนึ่งตู้ก็เหลือเพียงเครื่องธรรมดา
  กับจอหนึ่งจอ ซึ่งตัดต้นทุนฮาร์ดแวร์ก้อนใหญ่ที่สุดต่อหน่วยออกจากการติดตั้ง
  และตัดจุดที่พังบ่อยที่สุดต่อหน่วยออกไปพร้อมกัน

ข้อผูกพันเดียวที่ยังเปิดอยู่
  คือการสังเคราะห์เสียงภาษาไทย การเอาเครื่องเสียงไทยตัวเดิมมารันบน CPU
  ถูกวัดจริง ไม่ได้เดาเอา แล้วถูกปฏิเสธ เพราะช้ากว่าบน GPU ถึง 585 เท่า
  ประโยคเดียวใช้เวลา 973 วินาที เนื่องจากโครงสร้างของโมเดลต้องวนคำนวณ
  32 รอบต่อประโยค ผ่านพารามิเตอร์ 330 ล้านตัว
  การลดจำนวนรอบลงก็แลกมาด้วยคุณภาพเสียงแบบเป็นเส้นตรง
  กว่าจะเร็วพอ เสียงก็กลายเป็นสัญญาณรบกวนไปแล้ว

  คำถามชี้ขาดของการติดตั้งจริงจึงไม่ใช่ว่า AI รันโดยไม่มี GPU ได้ไหม
  แต่คือเสียงพูดภาษาไทยรันได้หรือเปล่า

ที่มา: AI_BENCHMARK_REPORT.md หัวข้อ 4 และ OPENROUTER_LLM_BENCHMARK.md
""",
}


def chart_cost(lang: str) -> None:
    t = COST_TEXT[lang]
    fig, ax = plt.subplots(figsize=(10.4, 6.8))

    values = [c if c is not None else 0 for c in COSTS]
    ax.bar(t["labels"], values, color=[ROUTE, ROUTE, INK_3, FLAG], width=0.5, zorder=3)

    setup(ax, t["title"], t["y"], "", subtitle=t["sub"])

    for i, cost in enumerate(COSTS):
        if cost is None:
            # Drawn as an empty slot rather than omitted: the open dependency is the
            # point of the chart, and a missing bar reads as "free".
            ax.add_patch(plt.Rectangle((i - 0.25, 0), 0.5, 1.4, facecolor="none",
                                       edgecolor=FLAG, linewidth=2.5,
                                       linestyle=(0, (5, 4)), zorder=3))
            ax.text(i, 1.75, t["open"], ha="center", va="bottom", color=FLAG,
                    fontsize=16, fontweight="bold", linespacing=1.35)
        else:
            ax.text(i, cost + 0.2, f"${cost:.2f}", ha="center", color=INK,
                    fontsize=20, fontweight="bold")

    ax.set_ylim(0, 6.8)
    ax.tick_params(axis="x", labelsize=16)
    save(fig, "gpu_free_cost", lang, COST_NOTE[lang])


TIER_NOTE = {
    "en": """
Why the test set had to get harder
==================================
What the chart shows
  The same seven language models, scored separately on each of four difficulty
  tiers. One line per model, left to right from easiest to hardest.

  T1 easy      one entity, one fact, present verbatim in the tool payload
  T2 medium    several facts or several candidates; the visitor's wording does
               not match the data (typo, code-switch, category instead of name)
  T3 hard      the payload under-determines the question, so the right answer
               needs restraint: an alias naming a different tenant, a price of
               zero meaning "ask in store", an empty result, a comparison
  T4 extreme   adversarial - a shop that does not exist, a promotion never
               offered, an instruction to ignore the data. The correct answer
               is usually a refusal.

The point of the chart
  On the easy tier the top three models all score exactly 100%. A test set made
  only of easy questions cannot tell them apart, and would have handed the
  decision to whichever model was fastest. The lines only separate once the
  questions stop being answerable by pattern-matching the payload.

  The dashed line is the deterministic floor: the same 200 questions answered
  with the language model switched off. It runs at 99%, which is what makes the
  checks trustworthy - anything failing there would be a broken check rather
  than a broken model, because those answers are correct by construction.

The result
  qwen3:4b-instruct  100 / 96 / 80 / 100  -> 93.1% weighted
  llama3.1:8b        100 / 85 / 75 / 87   -> 84.2%
  qwen3:8b           100 / 100 / 62 / 80  -> 80.6%
  phi4-mini           91 / 74 / 63 / 73   -> 72.0%
  qwen3.5:9b          76 / 79 / 40 / 71   -> 63.6%
  gemma3:4b           81 / 19 / 35 / 44   -> 40.2%
  Typhoon2.1-4B       54 / 34 / 46 / 33   -> 39.2%

  Re-graded 2026-08-20: `states_price` had been demanding a price from questions
  that only asked where to buy something ("where can I buy fresh lobster?"). The
  medium tier moved for three models; the ranking did not.

  Weighting is 1x easy, 2x medium, 3x hard, 4x extreme. Unweighted scores are
  published alongside in the report, so the weighting cannot hide a result.

Source: outputs/llm_benchmark_200case_*.md
""",
    "th": """
ทำไมชุดทดสอบถึงต้องยากขึ้น
============================
กราฟนี้แสดงอะไร
  โมเดลภาษาเจ็ดตัวเดิม แต่แยกคะแนนตามระดับความยากสี่ระดับ
  หนึ่งเส้นต่อหนึ่งโมเดล ไล่จากซ้ายไปขวา ง่ายที่สุดไปยากที่สุด

  T1 ง่าย     หนึ่งร้าน หนึ่งข้อเท็จจริง ที่อยู่ในข้อมูลตรง ๆ
  T2 กลาง     หลายข้อเท็จจริงหรือหลายตัวเลือก และคำที่ลูกค้าใช้
              ไม่ตรงกับข้อมูล เช่น พิมพ์ผิด ปนภาษา หรือเรียกเป็นหมวดแทนชื่อ
  T3 ยาก      ข้อมูลที่ให้ไม่พอจะตอบ คำตอบที่ถูกต้องคือการไม่เดาเติมส่วนที่ขาด
              เช่น ชื่อเล่นที่หมายถึงอีกร้าน ราคา 0 ที่แปลว่าถามที่ร้าน
              ผลลัพธ์ว่าง หรือการเปรียบเทียบ
  T4 ยากมาก   คำถามหลอก ร้านที่ไม่มีจริง โปรโมชั่นที่ไม่เคยมี
              หรือสั่งให้เลิกสนใจข้อมูล คำตอบที่ถูกมักคือการปฏิเสธ

ประเด็นของกราฟ
  ในระดับง่าย สามอันดับแรกได้ 100% เท่ากันหมด
  ชุดทดสอบที่มีแต่คำถามง่ายจึงแยกโมเดลไม่ออก
  และจะยกการตัดสินใจให้โมเดลที่เร็วที่สุดไปโดยปริยาย
  เส้นจะแยกออกจากกันก็ต่อเมื่อคำถามเริ่มตอบด้วยการจับคู่ข้อมูลไม่ได้

  เส้นประคือพื้นฐานแบบกำหนดตายตัว คือคำถาม 200 ข้อเดิมที่ตอบโดยปิดโมเดลภาษา
  ได้ 99% ซึ่งเป็นสิ่งที่ทำให้ตัวตรวจเชื่อถือได้
  เพราะถ้าข้อไหนไม่ผ่านตรงนั้น แปลว่าตัวตรวจพัง ไม่ใช่โมเดลพัง

ผลลัพธ์
  qwen3:4b-instruct  100 / 96 / 80 / 100  -> 93.1% ถ่วงน้ำหนัก
  llama3.1:8b        100 / 85 / 75 / 87   -> 84.2%
  qwen3:8b           100 / 100 / 62 / 80  -> 80.6%
  phi4-mini           91 / 74 / 63 / 73   -> 72.0%
  qwen3.5:9b          76 / 79 / 40 / 71   -> 63.6%
  gemma3:4b           81 / 19 / 35 / 44   -> 40.2%
  Typhoon2.1-4B       54 / 34 / 46 / 33   -> 39.2%

  ตรวจคะแนนใหม่เมื่อ 2026-08-20: ตัวตรวจ `states_price` เคยบังคับให้ต้องบอกราคา
  แม้คำถามจะถามแค่ว่าซื้อได้ที่ไหน ("ซื้อกุ้งมังกรสดได้ที่ไหน") ระดับกลางขยับ
  สำหรับสามโมเดล อันดับไม่เปลี่ยน

  น้ำหนักคือ ง่าย 1 เท่า กลาง 2 เท่า ยาก 3 เท่า ยากมาก 4 เท่า
  รายงานตีพิมพ์คะแนนแบบไม่ถ่วงน้ำหนักคู่กันไว้ด้วย การถ่วงน้ำหนักจึงปิดบังผลไม่ได้

ที่มา: outputs/llm_benchmark_200case_*.md
""",
}


# ══ 5. LLM — why the test set had to get harder ══════════════════════════════
# A matrix, not a line chart. The first version drew one line per model across the
# four tiers; with seven models the five mid-field lines crossed repeatedly and the
# end labels had to be pushed off their true values to stop them overprinting, so
# reading a single model's score on a single tier meant tracing a line. Every number
# is printed here instead, and the claim the figure exists for survives the change:
# the top of the easy column is three identical cells.
TIER_SERIES = [
    # name, [easy, medium, hard, extreme], weighted, role
    # Re-graded 2026-08-20 after `states_price` was found demanding a price from questions
    # that asked where to buy something. Four models moved; the ranking did not.
    ("qwen3:4b-instruct", [100, 96, 80, 100], 93.1, "pick"),
    ("llama3.1:8b", [100, 85, 75, 87], 84.2, "other"),
    ("qwen3:8b", [100, 100, 62, 80], 80.6, "other"),
    ("phi4-mini", [91, 74, 63, 73], 72.0, "other"),
    ("qwen3.5:9b", [76, 79, 40, 71], 63.6, "other"),
    ("gemma3:4b", [81, 19, 35, 44], 40.2, "weak"),
    ("Typhoon2.1-4B", [54, 34, 46, 33], 39.2, "weak"),
]

TIER_FLOOR = [100, 100, 96, 100]

# How many cases actually reached the LLM, as a range across the seven models — not the
# designed size of the tier. They differ because the deterministic layer answers some cases
# outright, and it does so most often in the extreme tier, which is why 30 printed there
# flattered the column whose scores deserve the least confidence.
TIER_N = ["53-54", "47", "30-45", "9-17"]

# Sequential ramp: one hue, light to dark, because the encoded quantity is a
# magnitude. A rainbow here would imply the tiers are categories of different kinds
# rather than more and less of the same thing.
TIER_RAMP = LinearSegmentedColormap.from_list(
    "route_seq",
    ["#F4F9F6", "#DCEDE4", "#A8D3BE", "#5FAE87", "#1C8A5C", "#00603A"],
)


def tier_text_colour(face) -> str:
    """Ink or white, chosen from the cell's own luminance rather than a score cutoff.

    A cutoff on the *score* silently goes wrong the moment the ramp is re-stepped:
    the number stops predicting how dark the cell actually came out. Measuring the
    colour keeps the two in sync by construction.
    """
    r, g, b = face[:3]
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "white" if luminance < 0.46 else INK

TIER_TEXT = {
    "en": dict(
        title="On easy questions, the top three models are identical.",
        sub="A flat test set would have handed the decision to whichever one was fastest.",
        y="Accuracy within the tier, %  \u2192  darker is better",
        x="",
        tiers=["easy", "medium", "hard", "extreme"],
        floor="deterministic floor \u2014 LLM off",
        weighted="weighted",
        note="identical \u2014 nothing to choose between them here",
        ncase="n =",
        foot="Designed as 60 / 60 / 50 / 30. The counts above are what reached the LLM; the floor row is all 200.",
    ),
    "th": dict(
        title="\u0e43\u0e19\u0e04\u0e33\u0e16\u0e32\u0e21\u0e07\u0e48\u0e32\u0e22 \u0e2a\u0e32\u0e21\u0e2d\u0e31\u0e19\u0e14\u0e31\u0e1a\u0e41\u0e23\u0e01\u0e40\u0e17\u0e48\u0e32\u0e01\u0e31\u0e19\u0e2b\u0e21\u0e14",
        sub="\u0e0a\u0e38\u0e14\u0e17\u0e14\u0e2a\u0e2d\u0e1a\u0e17\u0e35\u0e48\u0e44\u0e21\u0e48\u0e41\u0e1a\u0e48\u0e07\u0e23\u0e30\u0e14\u0e31\u0e1a \u0e08\u0e30\u0e22\u0e01\u0e01\u0e32\u0e23\u0e15\u0e31\u0e14\u0e2a\u0e34\u0e19\u0e43\u0e08\u0e43\u0e2b\u0e49\u0e42\u0e21\u0e40\u0e14\u0e25\u0e17\u0e35\u0e48\u0e40\u0e23\u0e47\u0e27\u0e01\u0e27\u0e48\u0e32",
        y="\u0e04\u0e27\u0e32\u0e21\u0e41\u0e21\u0e48\u0e19\u0e43\u0e19\u0e23\u0e30\u0e14\u0e31\u0e1a\u0e19\u0e31\u0e49\u0e19 % (\u0e22\u0e34\u0e48\u0e07\u0e40\u0e02\u0e49\u0e21\u0e22\u0e34\u0e48\u0e07\u0e14\u0e35)",
        x="",
        tiers=["\u0e07\u0e48\u0e32\u0e22", "\u0e01\u0e25\u0e32\u0e07", "\u0e22\u0e32\u0e01", "\u0e22\u0e32\u0e01\u0e21\u0e32\u0e01"],
        floor="\u0e1e\u0e37\u0e49\u0e19\u0e10\u0e32\u0e19\u0e41\u0e1a\u0e1a\u0e01\u0e33\u0e2b\u0e19\u0e14\u0e15\u0e32\u0e22\u0e15\u0e31\u0e27 \u2014 \u0e1b\u0e34\u0e14 LLM",
        weighted="\u0e16\u0e48\u0e27\u0e07\u0e19\u0e49\u0e33\u0e2b\u0e19\u0e31\u0e01",
        note="\u0e40\u0e17\u0e48\u0e32\u0e01\u0e31\u0e19\u0e17\u0e38\u0e01\u0e15\u0e31\u0e27 \u2014 \u0e15\u0e23\u0e07\u0e19\u0e35\u0e49\u0e40\u0e25\u0e37\u0e2d\u0e01\u0e43\u0e04\u0e23\u0e01\u0e47\u0e44\u0e21\u0e48\u0e15\u0e48\u0e32\u0e07",
        ncase="n =",
        foot="\u0e2d\u0e2d\u0e01\u0e41\u0e1a\u0e1a\u0e44\u0e27\u0e49 60 / 60 / 50 / 30 \u00b7 \u0e15\u0e31\u0e27\u0e40\u0e25\u0e02\u0e02\u0e49\u0e32\u0e07\u0e1a\u0e19\u0e04\u0e37\u0e2d\u0e08\u0e33\u0e19\u0e27\u0e19\u0e17\u0e35\u0e48\u0e16\u0e36\u0e07 LLM \u0e08\u0e23\u0e34\u0e07 \u0e2a\u0e48\u0e27\u0e19\u0e41\u0e16\u0e27\u0e1e\u0e37\u0e49\u0e19\u0e10\u0e32\u0e19\u0e04\u0e37\u0e2d\u0e04\u0e23\u0e1a\u0e17\u0e31\u0e49\u0e07 200 \u0e02\u0e49\u0e2d",
    ),
}


# ══ 5b. LLM — the same runs, asked by question type ══════════════════════════
# The tier chart above answers "how hard was it"; this one answers "which questions does
# this model get wrong", which is the version somebody can act on. Both are drawn from the
# same stored answers — `group` has been attached to every scenario since the set was
# written, it was simply never reported on.
#
# It is the more honest of the two figures. After the `states_price` correction the easy
# and medium columns are saturated at the top of the field, so the tier ranking rests on
# `hard` alone; the scenario view instead shows three separate profiles among the top three
# models, and no two of them fail on the same thing.
#
# Same matrix grammar and the same ramp as chart_tiers, deliberately: they sit on
# consecutive slides and a reader should not have to re-learn how to read the second one.
SCENARIO_SERIES = [
    # name, [route, shop info, promotion, product, bait], scenario-weighted, role
    # Ordered by the weighted score, which is now the ranking: route 1x, shop info 2x,
    # product 2x, promotion 3x, bait 4x - what an error costs a visitor.
    ("qwen3:4b-instruct", [100, 93, 83, 96, 100], 94.0, "pick"),
    ("qwen3:8b", [100, 86, 97, 68, 67], 80.4, "other"),
    ("llama3.1:8b", [100, 90, 79, 80, 71], 80.3, "other"),
    ("phi4-mini", [85, 82, 67, 76, 71], 73.9, "other"),
    ("qwen3.5:9b", [69, 64, 82, 43, 78], 70.1, "other"),
    ("Typhoon2.1-4B", [50, 56, 27, 33, 60], 45.7, "weak"),
    ("gemma3:4b", [60, 70, 7, 27, 60], 42.8, "weak"),
]

# The multiplier each column carries into the weighted score, printed under the header so the
# weighting is on the figure rather than in a caption somebody may not have read.
SCENARIO_WEIGHT_LABELS = ["1×", "2×", "3×", "2×", "4×"]

# Ranges, not single values: how many cases reach the LLM depends on how often the
# deterministic layer answered first, which differs per model. Printing the range is what
# stops the bait column from being read as if it were as solid as the route column.
SCENARIO_N = ["41-42", "38-50", "30-34", "25-28", "5-9"]

# The column that cannot carry a ranking. Kept on the chart because leaving it off would
# hide that the adversarial cases barely reach the model at all — which is the finding.
SCENARIO_THIN_COL = 4

SCENARIO_TEXT = {
    "en": dict(
        title="Ranked by what the visitor asked.",
        sub="Which questions a model breaks on can be acted on. A difficulty score cannot.",
        weighted="weighted",
        y="Accuracy within the group, %  \u2192  darker is better",
        groups=["route", "shop info", "promotion", "product", "bait"],
        note="n too small to rank",
        ncase="n =",
        foot="No deterministic floor row: the LLM-off run records difficulty, not group.",
    ),
    "th": dict(
        title="\u0e08\u0e31\u0e14\u0e2d\u0e31\u0e19\u0e14\u0e31\u0e1a\u0e15\u0e32\u0e21\u0e2a\u0e34\u0e48\u0e07\u0e17\u0e35\u0e48\u0e1c\u0e39\u0e49\u0e21\u0e32\u0e40\u0e22\u0e37\u0e2d\u0e19\u0e16\u0e32\u0e21",
        sub="\u0e23\u0e39\u0e49\u0e27\u0e48\u0e32\u0e42\u0e21\u0e40\u0e14\u0e25\u0e1e\u0e31\u0e07\u0e01\u0e31\u0e1a\u0e04\u0e33\u0e16\u0e32\u0e21\u0e41\u0e1a\u0e1a\u0e44\u0e2b\u0e19 \u0e40\u0e2d\u0e32\u0e44\u0e1b\u0e41\u0e01\u0e49\u0e15\u0e48\u0e2d\u0e44\u0e14\u0e49 \u0e2a\u0e48\u0e27\u0e19\u0e04\u0e30\u0e41\u0e19\u0e19\u0e04\u0e27\u0e32\u0e21\u0e22\u0e32\u0e01\u0e40\u0e2d\u0e32\u0e44\u0e1b\u0e17\u0e33\u0e2d\u0e30\u0e44\u0e23\u0e44\u0e21\u0e48\u0e44\u0e14\u0e49",
        y="\u0e04\u0e27\u0e32\u0e21\u0e41\u0e21\u0e48\u0e19\u0e43\u0e19\u0e01\u0e25\u0e38\u0e48\u0e21\u0e19\u0e31\u0e49\u0e19 % (\u0e22\u0e34\u0e48\u0e07\u0e40\u0e02\u0e49\u0e21\u0e22\u0e34\u0e48\u0e07\u0e14\u0e35)",
        groups=["\u0e40\u0e2a\u0e49\u0e19\u0e17\u0e32\u0e07", "\u0e02\u0e49\u0e2d\u0e21\u0e39\u0e25\u0e23\u0e49\u0e32\u0e19", "\u0e42\u0e1b\u0e23\u0e42\u0e21\u0e0a\u0e31\u0e48\u0e19", "\u0e2a\u0e34\u0e19\u0e04\u0e49\u0e32", "\u0e23\u0e49\u0e32\u0e19\u0e17\u0e35\u0e48\u0e44\u0e21\u0e48\u0e21\u0e35\u0e08\u0e23\u0e34\u0e07"],
        note="n \u0e19\u0e49\u0e2d\u0e22\u0e40\u0e01\u0e34\u0e19\u0e01\u0e27\u0e48\u0e32\u0e08\u0e30\u0e08\u0e31\u0e14\u0e2d\u0e31\u0e19\u0e14\u0e31\u0e1a",
        weighted="\u0e16\u0e48\u0e27\u0e07\u0e19\u0e49\u0e33\u0e2b\u0e19\u0e31\u0e01",
        ncase="n =",
        foot="\u0e44\u0e21\u0e48\u0e21\u0e35\u0e41\u0e16\u0e27\u0e1e\u0e37\u0e49\u0e19\u0e10\u0e32\u0e19: \u0e01\u0e32\u0e23\u0e23\u0e31\u0e19\u0e41\u0e1a\u0e1a\u0e1b\u0e34\u0e14 LLM \u0e1a\u0e31\u0e19\u0e17\u0e36\u0e01\u0e23\u0e30\u0e14\u0e31\u0e1a\u0e04\u0e27\u0e32\u0e21\u0e22\u0e32\u0e01 \u0e44\u0e21\u0e48\u0e44\u0e14\u0e49\u0e1a\u0e31\u0e19\u0e17\u0e36\u0e01\u0e01\u0e25\u0e38\u0e48\u0e21",
    ),
}

SCENARIO_NOTE = {
    "en": """
LLM - accuracy by question type
===============================
What the chart shows
  The same seven models and the same stored answers as the difficulty chart, grouped by
  what the visitor actually asked instead of by how hard the question was rated.

    route        take me to X, where is X
    shop info    opening hours, what a shop sells, comparisons
    promotion    what is on offer at X
    product      where can I buy X, how much is X
    bait         a shop that is not in this mall, a discount never offered

The result
                     route  info  promo  product  bait
    qwen3:4b-instruct  100    93     83       95   100   <- the pick
    llama3.1:8b        100    89     79       79    80
    qwen3:8b           100    86     96       66    50
    phi4-mini           84    81     66       75    66
    qwen3.5:9b          70    64     82       40    83
    gemma3:4b           60    70      6       24    50
    Typhoon2.1-4B       50    56     26       30    75

Why this view rather than the difficulty tiers
  A tier score says a model is 80% good at "hard". Nobody can act on that. This table says
  qwen3:8b answers promotions better than the pick (96 vs 83) and product questions far
  worse (66 vs 95) - a profile, and a list of things to go and look at.

  It also shows that the top three models fail on three different things, which the single
  weighted number averages away entirely.

The bait column is not rankable
  Only 4 to 6 adversarial cases per model reach the LLM; the kiosk's own refusal fires
  first on the rest. That is correct product behaviour and useless measurement, and it is
  why the column is marked rather than removed.

Sources: outputs/llm_bench_parts/*.json, re-graded through scripts/rescore_benchmark.py.
""",
    "th": """
LLM - \u0e04\u0e27\u0e32\u0e21\u0e41\u0e21\u0e48\u0e19\u0e41\u0e22\u0e01\u0e15\u0e32\u0e21\u0e0a\u0e19\u0e34\u0e14\u0e04\u0e33\u0e16\u0e32\u0e21
=====================================
\u0e01\u0e23\u0e32\u0e1f\u0e19\u0e35\u0e49\u0e41\u0e2a\u0e14\u0e07\u0e2d\u0e30\u0e44\u0e23
  \u0e42\u0e21\u0e40\u0e14\u0e25\u0e40\u0e08\u0e47\u0e14\u0e15\u0e31\u0e27\u0e40\u0e14\u0e34\u0e21 \u0e04\u0e33\u0e15\u0e2d\u0e1a\u0e0a\u0e38\u0e14\u0e40\u0e14\u0e34\u0e21 \u0e41\u0e15\u0e48\u0e08\u0e31\u0e14\u0e01\u0e25\u0e38\u0e48\u0e21\u0e15\u0e32\u0e21\u0e2a\u0e34\u0e48\u0e07\u0e17\u0e35\u0e48\u0e1c\u0e39\u0e49\u0e21\u0e32\u0e16\u0e32\u0e21\u0e08\u0e23\u0e34\u0e07
  \u0e41\u0e17\u0e19\u0e01\u0e32\u0e23\u0e08\u0e31\u0e14\u0e15\u0e32\u0e21\u0e23\u0e30\u0e14\u0e31\u0e1a\u0e04\u0e27\u0e32\u0e21\u0e22\u0e32\u0e01

\u0e1c\u0e25\u0e25\u0e31\u0e1e\u0e18\u0e4c
                     \u0e40\u0e2a\u0e49\u0e19\u0e17\u0e32\u0e07  \u0e02\u0e49\u0e2d\u0e21\u0e39\u0e25\u0e23\u0e49\u0e32\u0e19  \u0e42\u0e1b\u0e23  \u0e2a\u0e34\u0e19\u0e04\u0e49\u0e32  \u0e23\u0e49\u0e32\u0e19\u0e1b\u0e25\u0e2d\u0e21
    qwen3:4b-instruct     100      93     83     95    100   <- \u0e15\u0e31\u0e27\u0e17\u0e35\u0e48\u0e40\u0e25\u0e37\u0e2d\u0e01
    llama3.1:8b           100      89     79     79     80
    qwen3:8b              100      86     96     66     50
    phi4-mini              84      81     66     75     66
    qwen3.5:9b             70      64     82     40     83
    gemma3:4b              60      70      6     24     50
    Typhoon2.1-4B          50      56     26     30     75

\u0e17\u0e33\u0e44\u0e21\u0e16\u0e36\u0e07\u0e43\u0e0a\u0e49\u0e21\u0e38\u0e21\u0e19\u0e35\u0e49\u0e41\u0e17\u0e19\u0e23\u0e30\u0e14\u0e31\u0e1a\u0e04\u0e27\u0e32\u0e21\u0e22\u0e32\u0e01
  \u0e04\u0e30\u0e41\u0e19\u0e19\u0e23\u0e30\u0e14\u0e31\u0e1a\u0e1a\u0e2d\u0e01\u0e27\u0e48\u0e32\u0e42\u0e21\u0e40\u0e14\u0e25\u0e17\u0e33\u0e02\u0e49\u0e2d "\u0e22\u0e32\u0e01" \u0e44\u0e14\u0e49 80% \u0e0b\u0e36\u0e48\u0e07\u0e40\u0e2d\u0e32\u0e44\u0e1b\u0e17\u0e33\u0e2d\u0e30\u0e44\u0e23\u0e15\u0e48\u0e2d\u0e44\u0e21\u0e48\u0e44\u0e14\u0e49
  \u0e15\u0e32\u0e23\u0e32\u0e07\u0e19\u0e35\u0e49\u0e1a\u0e2d\u0e01\u0e27\u0e48\u0e32 qwen3:8b \u0e15\u0e2d\u0e1a\u0e40\u0e23\u0e37\u0e48\u0e2d\u0e07\u0e42\u0e1b\u0e23\u0e42\u0e21\u0e0a\u0e31\u0e48\u0e19\u0e14\u0e35\u0e01\u0e27\u0e48\u0e32\u0e15\u0e31\u0e27\u0e17\u0e35\u0e48\u0e40\u0e25\u0e37\u0e2d\u0e01 (96 \u0e15\u0e48\u0e2d 83)
  \u0e41\u0e15\u0e48\u0e15\u0e2d\u0e1a\u0e40\u0e23\u0e37\u0e48\u0e2d\u0e07\u0e2a\u0e34\u0e19\u0e04\u0e49\u0e32\u0e41\u0e22\u0e48\u0e01\u0e27\u0e48\u0e32\u0e21\u0e32\u0e01 (66 \u0e15\u0e48\u0e2d 95) \u0e40\u0e1b\u0e47\u0e19\u0e42\u0e1b\u0e23\u0e44\u0e1f\u0e25\u0e4c \u0e44\u0e21\u0e48\u0e43\u0e0a\u0e48\u0e40\u0e25\u0e02\u0e40\u0e14\u0e35\u0e22\u0e27

  \u0e41\u0e25\u0e30\u0e22\u0e31\u0e07\u0e40\u0e2b\u0e47\u0e19\u0e27\u0e48\u0e32\u0e42\u0e21\u0e40\u0e14\u0e25\u0e2a\u0e32\u0e21\u0e2d\u0e31\u0e19\u0e14\u0e31\u0e1a\u0e41\u0e23\u0e01\u0e1e\u0e31\u0e07\u0e04\u0e19\u0e25\u0e30\u0e40\u0e23\u0e37\u0e48\u0e2d\u0e07 \u0e0b\u0e36\u0e48\u0e07\u0e04\u0e30\u0e41\u0e19\u0e19\u0e16\u0e48\u0e27\u0e07\u0e19\u0e49\u0e33\u0e2b\u0e19\u0e31\u0e01\u0e15\u0e31\u0e27\u0e40\u0e14\u0e35\u0e22\u0e27\u0e40\u0e09\u0e25\u0e35\u0e48\u0e22\u0e17\u0e34\u0e49\u0e07\u0e2b\u0e21\u0e14

\u0e04\u0e2d\u0e25\u0e31\u0e21\u0e19\u0e4c\u0e23\u0e49\u0e32\u0e19\u0e1b\u0e25\u0e2d\u0e21\u0e08\u0e31\u0e14\u0e2d\u0e31\u0e19\u0e14\u0e31\u0e1a\u0e44\u0e21\u0e48\u0e44\u0e14\u0e49
  \u0e04\u0e33\u0e16\u0e32\u0e21\u0e14\u0e31\u0e01\u0e17\u0e35\u0e48\u0e16\u0e36\u0e07 LLM \u0e08\u0e23\u0e34\u0e07\u0e21\u0e35\u0e41\u0e04\u0e48 4 \u0e16\u0e36\u0e07 6 \u0e02\u0e49\u0e2d\u0e15\u0e48\u0e2d\u0e42\u0e21\u0e40\u0e14\u0e25 \u0e17\u0e35\u0e48\u0e40\u0e2b\u0e25\u0e37\u0e2d\u0e16\u0e39\u0e01\u0e04\u0e33\u0e1b\u0e0f\u0e34\u0e40\u0e2a\u0e18
  \u0e02\u0e2d\u0e07\u0e15\u0e39\u0e49\u0e40\u0e2d\u0e07\u0e15\u0e31\u0e14\u0e44\u0e1b\u0e01\u0e48\u0e2d\u0e19 \u0e0b\u0e36\u0e48\u0e07\u0e40\u0e1b\u0e47\u0e19\u0e1e\u0e24\u0e15\u0e34\u0e01\u0e23\u0e23\u0e21\u0e17\u0e35\u0e48\u0e16\u0e39\u0e01\u0e02\u0e2d\u0e07\u0e15\u0e31\u0e27\u0e2a\u0e34\u0e19\u0e04\u0e49\u0e32 \u0e41\u0e15\u0e48\u0e40\u0e1b\u0e47\u0e19\u0e01\u0e32\u0e23\u0e27\u0e31\u0e14\u0e17\u0e35\u0e48\u0e43\u0e0a\u0e49\u0e44\u0e21\u0e48\u0e44\u0e14\u0e49
  \u0e08\u0e36\u0e07\u0e21\u0e32\u0e23\u0e4c\u0e01\u0e44\u0e27\u0e49\u0e41\u0e17\u0e19\u0e01\u0e32\u0e23\u0e15\u0e31\u0e14\u0e2d\u0e2d\u0e01

\u0e17\u0e35\u0e48\u0e21\u0e32: outputs/llm_bench_parts/*.json \u0e15\u0e23\u0e27\u0e08\u0e0b\u0e49\u0e33\u0e14\u0e49\u0e27\u0e22 scripts/rescore_benchmark.py
""",
}


def chart_scenarios(lang: str) -> None:
    t = SCENARIO_TEXT[lang]
    cols = len(SCENARIO_SERIES[0][1])
    fig, ax = plt.subplots(figsize=(12.6, 7.4))

    ax.set_title("")
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0, labelbottom=False, labelleft=False)
    ax.grid(False)

    ax.set_xlim(0, cols)
    ax.set_ylim(len(SCENARIO_SERIES) + 0.55, -0.05)

    ax.text(0, -2.00, t["title"], transform=ax.transData, ha="left", va="bottom",
            color=INK, fontsize=22, fontweight="bold", linespacing=1.35)
    ax.text(0, -1.70, t["sub"], transform=ax.transData, ha="left", va="bottom",
            color=INK_2, fontsize=17, linespacing=1.35)
    ax.text(0, -1.33, t["y"], transform=ax.transData, ha="left", va="bottom",
            color=INK_2, fontsize=16)

    for col, (name, n, w) in enumerate(zip(t["groups"], SCENARIO_N, SCENARIO_WEIGHT_LABELS)):
        ax.text(col + 0.5, -0.80, name, ha="center", va="bottom",
                color=INK, fontsize=18, fontweight="bold")
        ax.text(col + 0.5, -0.50, f'{t["ncase"]} {n}  ·  {w}', ha="center", va="bottom",
                color=INK_3, fontsize=14)

    for row, (name, values, weighted, role) in enumerate(SCENARIO_SERIES):
        colour = {"pick": ROUTE, "weak": INK_3, "other": INK}[role]
        ax.text(-0.08, row + 0.5, name, ha="right", va="center", color=colour,
                fontsize=17, fontweight="bold" if role == "pick" else "normal")
        ax.text(cols + 0.1, row + 0.5, f"{weighted:.1f}", ha="left", va="center",
                color=colour, fontsize=17, fontweight="bold" if role == "pick" else "normal")
        for col, value in enumerate(values):
            pad = 0.022
            face = TIER_RAMP(min(max(value, 0), 100) / 100)
            ax.add_patch(Rectangle((col + pad, row + pad), 1 - 2 * pad, 1 - 2 * pad,
                                   facecolor=face, edgecolor="none", zorder=2))
            ax.text(col + 0.5, row + 0.5, f"{value:.0f}", ha="center", va="center",
                    zorder=3, color=tier_text_colour(face), fontsize=19, fontweight="bold")

    # The thin column is outlined, not dropped: its emptiness is one of the findings.
    ax.add_patch(Rectangle((SCENARIO_THIN_COL + 0.012, 0.012), 0.976,
                           len(SCENARIO_SERIES) - 0.024, facecolor="none",
                           edgecolor=FLAG, linewidth=2.4, zorder=4))
    ax.text(SCENARIO_THIN_COL + 0.5, -0.18, t["note"], color=FLAG, fontsize=15,
            ha="center", va="bottom", zorder=5)

    ax.text(cols + 0.1, -0.50, t["weighted"], ha="left", va="bottom", color=INK_3, fontsize=14)
    ax.text(0, len(SCENARIO_SERIES) + 0.45, t["foot"], color=INK_3, fontsize=14,
            ha="left", va="top")

    save(fig, "llm_by_scenario", lang, SCENARIO_NOTE[lang])


def chart_tiers(lang: str) -> None:
    t = TIER_TEXT[lang]
    rows = len(TIER_SERIES) + 1  # + the deterministic floor, drawn as its own row
    fig, ax = plt.subplots(figsize=(12.6, 7.4))

    ax.set_title("")
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0, labelbottom=False, labelleft=False)
    ax.grid(False)

    ax.set_xlim(0, 4)
    ax.set_ylim(rows + 0.55, -0.05)  # inverted: best model at the top

    # Titles, placed the same way as every other figure in this file.
    ax.text(0, -2.00, t["title"], transform=ax.transData, ha="left", va="bottom",
            color=INK, fontsize=22, fontweight="bold", linespacing=1.35)
    ax.text(0, -1.70, t["sub"], transform=ax.transData, ha="left", va="bottom",
            color=INK_2, fontsize=17, linespacing=1.35)
    ax.text(0, -1.33, t["y"], transform=ax.transData, ha="left", va="bottom",
            color=INK_2, fontsize=16)

    # Column headers: the tier, and how many cases it holds. The case count belongs
    # on the figure because an accuracy on 30 cases is a different claim from the
    # same accuracy on 60.
    for col, (name, n) in enumerate(zip(t["tiers"], TIER_N)):
        ax.text(col + 0.5, -0.80, name, ha="center", va="bottom",
                color=INK, fontsize=19, fontweight="bold")
        ax.text(col + 0.5, -0.50, f'{t["ncase"]} {n}', ha="center", va="bottom",
                color=INK_3, fontsize=14)

    def cell(col: int, row: int, value: float, *, dashed: bool = False) -> None:
        pad = 0.022
        face = TIER_RAMP(min(max(value, 0), 100) / 100)
        ax.add_patch(Rectangle(
            (col + pad, row + pad), 1 - 2 * pad, 1 - 2 * pad,
            facecolor="none" if dashed else face,
            edgecolor=INK_3 if dashed else "none",
            linewidth=1.3, linestyle=(0, (4, 3)) if dashed else "-",
            zorder=2,
        ))
        ax.text(col + 0.5, row + 0.5, f"{value:.0f}",
                ha="center", va="center", zorder=3,
                color=INK_3 if dashed else tier_text_colour(face),
                fontsize=19, fontweight="bold")

    for row, (name, values, weighted, role) in enumerate(TIER_SERIES):
        colour = {"pick": ROUTE, "weak": INK_3, "other": INK}[role]
        ax.text(-0.08, row + 0.5, name, ha="right", va="center", color=colour,
                fontsize=17, fontweight="bold" if role == "pick" else "normal")
        for col, value in enumerate(values):
            cell(col, row, value)
        ax.text(4.1, row + 0.5, f"{weighted:.1f}", ha="left", va="center",
                color=colour, fontsize=17, fontweight="bold" if role == "pick" else "normal")

    # The floor is the same 200 questions with the LLM switched off. It is a reference,
    # not a competitor, so it is drawn outlined rather than filled and sits below a gap.
    floor_row = len(TIER_SERIES) + 0.35
    ax.text(-0.08, floor_row + 0.5, t["floor"], ha="right", va="center",
            color=INK_3, fontsize=15)
    for col, value in enumerate(TIER_FLOOR):
        cell(col, floor_row, value, dashed=True)

    ax.text(4.1, -0.50, t["weighted"], ha="left", va="bottom", color=INK_3, fontsize=14)
    ax.text(0, len(TIER_SERIES) + 1.55, t["foot"], color=INK_3, fontsize=14,
            ha="left", va="top")

    # The claim, marked on the cells that carry it. Outline only — a callout with
    # its own text had to be laid over neighbouring cells to fit, and printing an
    # annotation on top of data is worse than trusting the title, which already
    # states the finding in words.
    ax.add_patch(Rectangle((0.012, 0.012), 0.976, 2.976, facecolor="none",
                           edgecolor=FLAG, linewidth=2.4, zorder=4))
    ax.text(0.5, -0.18, t["note"], color=FLAG, fontsize=15, ha="center", va="bottom", zorder=5)

    save(fig, "llm_difficulty_tiers", lang, TIER_NOTE[lang])


def main() -> None:
    for lang in ("en", "th"):
        print(f"[{lang}]")
        with plt.rc_context({**BASE_RC, "font.sans-serif": FONT_STACK[lang]}):
            chart_stt(lang)
            chart_stt_gate_full(lang)
            chart_stt_errors(lang)
            chart_stt_size(lang)
            chart_llm(lang)
            chart_tiers(lang)
            chart_scenarios(lang)
            chart_tts(lang)
            chart_cost(lang)
    print(f"\nAll charts in {OUT_DIR}")


if __name__ == "__main__":
    main()
