# STT four-way benchmark — 2026-07-11

5 legacy clips (`benchmarks/stt/manifest.jsonl`): buckets thai×1, code_switch×3,
regression×1 — **small buckets, treat per-bucket WER as indicative, not final.**
Latency column uses the June clean-GPU numbers (`Method/STT_experiment_log.md`); today's
GPU timings were distorted by ~5 GB of desktop VRAM pressure and are not comparable.
Typhoon ran on CPU (accuracy is device-independent; its GPU latency is the June figure).

| Model | Lang-ID (auto) | WER thai | WER regression | WER code-switch | EN terms kept | Latency (June, GPU) | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **large-v3-turbo** (current) | 100% | 0.07 | 0.13 | 0.13 | 75% | **0.58 s avg** | keeps its seat — best latency, passes bilingual gate |
| large-v3 | 100% | **0.00** | 0.13 | 0.12 | 75% | ~2× turbo | accuracy upgrade candidate if the latency budget allows |
| medium | 100% | 0.00¹ | 0.27 | 0.17 | 75% | fastest | **eliminated** — worst regressions ("บังคอค", "กัลุณา", "ลายการแจ้ม") |
| typhoon-whisper-large-v3 | **✗ cannot auto-detect²** | **0.00** | **0.00** | 0.35 | **0%** | 2.04 s avg | **fails the bilingual gate** as a solo engine |

¹ medium's thai bucket is a single easy clip; its regression/code-switch rows show its real level.
² Typhoon's generation config forces Thai (`forced_decoder_ids`) — it never reports a detected
language, so it cannot drive the kiosk's `language=auto` flow (answer language + TTS voice
selection) without an external language detector in front of it.

## Per-model highlights (full transcripts in the two JSON files)

- **large-v3-turbo**: still makes every known Thai slip (เรียวซ้าย, แจ้มปัญหา, การุณา) but
  handles English terms and language detection well. The safe default.
- **large-v3**: fixed กรุณา and got 2/5 clips perfect; still เหลียวซ้าย and แจ้ม. Butchered
  "One Bangkok" → "วันแบงคก" (worse than turbo on that clip).
- **medium**: everything turbo gets wrong plus more, and mangles brand names ("บังคอค").
  The ~1 GB VRAM saving is not worth it.
- **typhoon**: **perfect Thai** — the only model to transcribe every known-failure sentence
  correctly (เลี้ยวซ้าย ✓, รายการแจ้งปัญหา ✓, กรุณา ✓, ชั้น G ✓, สามนาที ✓). But it
  transliterated **100% of English terms** to Thai script (Information Counter →
  อินฟอร์เมชั่นเคาน์เตอร์, MRT → เอ็มอาร์ที, One Bangkok → วัน แบงค็อก), and it can't
  detect language. Its code-switch WER (0.35) *is* the transliteration penalty.

## What this means

1. **Keep `faster-whisper large-v3-turbo` for now** — it's the only candidate that passes
   the bilingual gate at kiosk latency.
2. **The interesting architecture question this data raises**: Typhoon's Thai is flawless.
   A two-stage design (turbo detects language → route Thai audio to Typhoon, English to
   turbo) or a transliteration-normalizer (เอ็มอาร์ที → MRT before `search_poi`) could
   capture Typhoon's Thai accuracy without losing bilingualism — but it costs 2 s of
   latency and 5.3 GB VRAM, which the 8 GB budget cannot fit alongside the LLM. Park it
   unless Thai WER becomes a real complaint.
3. **These numbers are provisional** — 5 Thai-dominant clips, one speaker, no English-only
   audio, no noise. The English and code-switch buckets in `benchmarks/stt/README.md` must
   be recorded before any final decision; that's where turbo's advantage should widen
   (Typhoon has no English mode at all) or crack (turbo's Thai-accented-English is untested).
