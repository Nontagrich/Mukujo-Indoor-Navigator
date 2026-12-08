# Agent Optimization Plan — clear / fast / correct / every scenario

Date: 2026-07-05
Goal: make `/api/ask` answer clearly, fast, correctly, and degrade gracefully on every scenario a mall visitor can throw at it.

## Findings from a 31-scenario probe (deterministic layer, LLM off)

Ran a realistic Thai/English scenario matrix through `answer_kiosk_question`. What works:
route asks (`พาไป Sephora`), fuzzy misspellings, tenant hours, facility (`ไปห้องน้ำยังไง`),
nonexistent-place routes, dessert recommendation, gibberish rejection.

What fails:

| # | Scenario | Current behavior | Problem |
|---|---|---|---|
| F1 | สวัสดี / hello / ขอบคุณ / thank you | "thank you" → shop list (BZB Street!), others → curt not-found | No conversational handling |
| F2 | คุณทำอะไรได้บ้าง / what can you do | random shop list | No capabilities answer |
| F3 | ห้างเปิดกี่โมง / mall close? / ที่จอดรถ / wifi | answers about a random shop (Cocoa House!) | No venue-level info at all |
| F4 | ต้องการแจ้งปัญหา (a home-screen quick chip!) | junk shop list | No report-issue handling |
| F5 | มีโปรโมชันอะไรบ้าง (general) | "ไม่ทราบว่าร้านไหน" / random shop promo | No promotions overview |
| F6 | weather / police phone (off-topic) | confidently lists unrelated shops | No low-confidence rejection |
| F7 | แนะนำเส้นทางไปร้านต่าง ๆ (quick chip) | routes to arbitrary shop (Adopt Aroma) | Generic route ask needs a destination prompt |
| F8 | Beauty Hall อยู่ไหน / where is X | plain search list, doesn't answer "where" | อยู่ไหน/where-is not a route trigger |
| F9 | หิวข้าว / I'm hungry | perfume+salon recommended / not-found | Missing hunger/food synonyms |
| F10 | "" (empty input) | 6 junk places | No empty-input guard |

## Fix plan

- [x] **A. Config** (`config/kiosk_language.json`): new `venue_info` facts block (mall hours,
  parking, wifi, contact); `canned_answers` block (greeting/thanks/capabilities/report_issue/
  no_match/empty, th+en); new intent word lists (greeting, thanks, capabilities, venue_info,
  report_issue); synonyms: หิว/หิวข้าว/hungry → food, ของหวาน → dessert; อยู่ไหน/where is/
  อยู่ชั้นไหน/อยู่โซนไหน added to route words.
- [x] **B. Intent routing** (`classify_intent`): task intents (route/tenant_info/recommendation/
  facility) keep priority; conversational intents (greeting/thanks/capabilities/report_issue/
  venue_info) checked after them so "สวัสดีครับ พาไป Sephora" still routes; search stays the
  fallback.
- [x] **C. Answer handlers** (`grand_quartier_kiosk_api.py`):
  - venue_info → answer from config facts, sub-topic aware (hours/parking/wifi/contact).
  - report_issue → canned acknowledgment + point to Customer Care Center with its place card.
  - promotions overview → general promo question lists 3 shops that actually have promotions
    (deterministic, locked from LLM rewrite like recommendations).
  - greeting/thanks/capabilities/empty → instant canned answers, LLM skipped entirely (fast path).
  - low-confidence guard → in the ask flow only (not /api/search), a top score below threshold
    returns a polite "can't help with that, here's what I can do" instead of junk shops.
  - generic route ask (no findable destination) → asks which shop + popular suggestions.
- [x] **D. LLM path**: conversational/canned answers never call the LLM (latency win);
  grounded payloads unchanged; recommendation + promo overview stay locked (deterministic
  answers proven clearer than qwen3:8b paraphrase).
- [x] **E. Tests**: pytest regression for every failure class above (F1–F10). Full suite green.
- [x] **F. Live verify**: rerun scenario matrix deterministically + spot-check with Ollama on;
  confirm latency of canned paths is <50ms and LLM paths unchanged.
- [x] **G. Docs**: update README handoff + memory.

## Results (measured after execution)

- Scenario matrix (31 cases) rerun: all 10 failure classes fixed; all pre-existing good
  behaviors unchanged. One intended reclassification: "ห้องน้ำอยู่ไหน" is now `route`
  (routes to the NEAREST restroom, 70 m) instead of `facility` (flat list) — verified better.
- Test suite: **81 passed** (was 56; +24 new agent-behavior tests + 1 updated case).
- Live latency (Ollama qwen3:8b enabled): canned paths 13–23 ms, report-issue/off-topic
  paths 0.6–0.9 s (search cost only), LLM-grounded paths 3.2–3.6 s warm
  (first call ~8 s while the model loads into VRAM).
- Low-confidence threshold `MIN_ASK_SCORE = 3.0` (empirical: typical junk fuzzy matches
  score 2.5; the weakest genuine match — a misspelling like "sephra" — scores 7.5).
  Junk outliers above 3.0 were caused by missing English stopwords ("the" matching inside
  "fa**the**r") — fixed by adding an `english_stopwords` list to the config.
