# Poster charts

Presentation figures for the conference poster. Regenerate with:

```powershell
python -X utf8 scripts/make_poster_charts.py
```

Each chart is written six ways: `_en` / `_th` × `.svg` / `.png` / `.txt`.

**Use the SVG on the poster.** It is vector, so it stays sharp at A0 no matter how
far you scale it. The PNGs are 300 dpi and exist only for layout tools that will
not place SVG.

**The `.txt` beside each chart explains its result** — what the axes are, what the
numbers were, and what conclusion the chart supports. Written to be read aloud when
someone stops at the poster and asks, and to be quoted without re-deriving anything.
It is generated from the same script, so it cannot drift out of sync with the figure.

All image files have a **transparent background**, so they sit directly on a white
card without a visible plate edge.

| File | Claim it carries | Suggested width on an A0 sheet |
| --- | --- | --- |
| `stt_bilingual_gate` | The model that transcribes Thai best is the one we rejected — it identifies Thai-accented English as Malay and translates it | 300–360 mm |
| `llm_difficulty_tiers` | On easy questions the top three models score identically; a flat test set would have picked whichever was fastest | 300–360 mm |
| `llm_quality_vs_speed` | The smallest model is also the most accurate — and gemma3:4b answers just as fast with half the accuracy | 300–360 mm |
| `tts_replied_vs_read` | The cloud Thai engine fails on the tail: 3 of 10 sentences answered instead of read | 240–300 mm |
| `gpu_free_cost` | The understanding layer runs GPU-free for $5.87 a kiosk-month; Thai speech is the empty slot | 240–300 mm |

If the poster has room for only three, use **`stt_bilingual_gate`**,
**`llm_difficulty_tiers`** and **`tts_replied_vs_read`**. Each carries a finding that
argues against the obvious choice, which is what a judge stops walking for. The other two
support numbers already stated in the text.

## Two figures were rebuilt on 2026-08-16, and the old ones were wrong

Both had been drawn from measurements that turned out to be answering the wrong question.
Worth knowing, because the superseded versions may still be pasted into a draft.

- **`stt_bilingual_gate`** previously plotted the retired 5-clip test set: five recordings
  of *the kiosk's own voice*, all in Thai. Production never transcribes kiosk output, and a
  Thai-only set cannot test English language identification at all — so the old chart
  reported 100% for all three models. On 365 clips of real visitor speech across 4 speakers,
  the same three score 96%, 68% and 61%.
- **`llm_quality_vs_speed`** previously plotted a flat 28-scenario rubric on which every
  model scored 96–99. That is not seven good models, it is a test set too easy to separate
  them. Rebuilt as 200 cases across four difficulty tiers, the same field spreads over 48
  points — and `llm_difficulty_tiers` exists to show exactly that.

## Where the numbers come from

Transcribed from `AI_BENCHMARK_REPORT.md`, which is generated from the raw runs in
`outputs/`. They are literals in `make_poster_charts.py` on purpose, so the poster
stays reproducible after the results files are regenerated. **If a benchmark is
re-run and the report changes, update the literals in that script.**

## Four things to know before editing the script

- **Thai needs its own font stack.** matplotlib resolves one font family for the
  whole figure and draws tofu for anything that family lacks — it does not fall
  back per glyph the way a browser does. The Thai charts therefore lead with
  `Leelawadee UI`, which covers both scripts; `Segoe UI` covers no Thai glyph at all.
- **`Leelawadee UI` has no arrow glyph.** `→` renders as an empty box, so the Thai
  axis titles say `(ยิ่งสูงยิ่งดี)` where the English ones use `→ higher is better`.
  Check any new symbol against the Thai face before using it.
- **Axis titles are horizontal, above the plot, never rotated.** Rotated Latin is
  awkward; rotated Thai is unreadable, because the vowels and tone marks that sit
  above and below the consonant line stop reading as a word once the baseline turns
  vertical. `setup()` handles this for every chart — don't call `set_ylabel()`.
- **Point labels are placed by hand, in typographic points.** Several models sit
  close together, so `label()` takes a `dx`/`dy` offset in points rather than data
  units — an offset in data units silently changes meaning whenever an axis limit
  moves, which is how labels end up sitting on their own markers.

## Not included, deliberately

The three figures in `outputs/report_*.png` are the *internal* report charts and
should not go on the poster:

- `report_stt_wer.png` plots 8 models × 3 buckets — unreadable at column width, and
  it charts WER alone, which is the metric the poster argues is **not** the decider.
- `report_llm_frontier.png` carries the same claim as `llm_quality_vs_speed` but in
  default matplotlib styling, and without marking the disqualified models.
- `report_tts_panel.png` leads with median CER, where the finding is about the tail.
