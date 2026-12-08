# Mukujo — Feature Roadmap

Ideas that would take the Grand Quartier AI kiosk from a strong prototype to a product.
Each feature lists **why it matters**, **how it fits our current stack** (FastAPI + Ollama
`qwen3:4b-instruct` + faster-whisper + F5-TTS/Kokoro + Three.js + Vue), a rough **effort**
estimate, and a **priority** driven by demo-wow vs. business value.

Legend: 🟢 = shipped · 🔥 = build next · ⭐ = high value · 💡 = nice to have

---

## Already shipped (baseline)

| Feature | Notes |
|---|---|
| 🟢 Bilingual TH/EN voice assistant | STT (faster-whisper) + TTS (F5-TTS-THAI, Kokoro EN), synced typewriter reveal |
| 🟢 Intent classification (13 intents) + LLM fallback | Deterministic first, `qwen3:4b-instruct` grounded answers behind it |
| 🟢 Semantic search | bge-m3 embeddings, offline index, blended scoring ("sea food" → restaurants) |
| 🟢 3D wayfinding + route preview | Three.js real route graph, top-down route view, ETA/distance card |
| 🟢 QR hand-off to mobile | Scannable route QR, LAN-served mobile map page |
| 🟢 Shop directory + suggestion tray | Category browse, AI-recommended shops as swipeable photo cards on home |
| 🟢 Conversational answers | No turn-by-turn narration; "check the map or scan the QR" phrasing |
| 🟢 Session context + 2-min auto reset | "Ask another question" state, fresh session for the next visitor |
| 🟢 Attract mode | Idle screensaver with rotating shop promos, touch-to-wake spoken greeting |

---

## Tier 1 — Build next (biggest return for the effort)

### 1. 🟢 Route walk-through animation — SHIPPED 2026-07-11
A glowing walker travels the route on the full-page 3D map when the visitor presses
**เริ่ม / Start**, chase camera following, then settles back to the routing page.

### 2. 🟢 Operator analytics dashboard — SHIPPED 2026-07-11
Every `/api/ask` turn logged to `analytics/ask_log.jsonl`; `/api/analytics/summary`
aggregates; `webapp/admin.html` shows stat tiles, day trend, busy hours, intents, top
shops, and unanswered queries. Demo seeder: `scripts/seed_analytics.py`.

### 3. ⭐ Multi-floor navigation
Routes that cross floors via escalator/elevator nodes, with a floor switcher on the map
and "take the escalator to Level 2" as a single conversational step.
- **Why:** every real mall RFP requires it; single-floor routing caps the product story.
- **How:** the graph already supports typed nodes — add `level` transitions
  (escalator/elevator/stairs edges) to the map data, teach the renderer to swap floor
  meshes, and let `describe_route()` mention the transition once (still no turn-by-turn).
- **Effort:** ~1 week (mostly map data + renderer). **Risk:** medium — needs mock Level 2
  geometry for Grand Quartier.

---

## Tier 2 — Strong differentiators

### 4. ⭐ "Where did I park?" helper
Visitor types a license plate or picks a parking zone at arrival (or scans their parking
ticket QR); any kiosk can route them back to their car later.
- **Why:** the #1 real-world mall pain point; instantly relatable in any demo.
- **How:** mock parking zones as map nodes + a tiny `parking_sessions` store keyed by
  plate/ticket. New intent `find_my_car` ("รถฉันจอดที่ไหน").
- **Effort:** ~3–4 days.

### 5. ⭐ Wake word — "สวัสดี Mukujo"
Hands-free activation instead of pressing the mic button.
- **Why:** kiosk realism + accessibility; pairs beautifully with attract mode (walk up,
  say hello, it wakes and answers).
- **How:** lightweight always-on loop with faster-whisper partials or a dedicated
  keyword-spotting model (openWakeWord) so the big model only runs after the trigger.
- **Effort:** ~1 week. **Risk:** high in noisy malls — ship demo-gated behind an env flag
  like the other voice features.

### 6. 💡 Coupon / promotion redemption
The suggestion tray and promo answers show a **"รับคูปอง"** button → kiosk renders a
one-time QR the visitor scans to claim the shop's promotion on their phone.
- **Why:** closes the loop from "AI recommended a shop" to "measurable foot traffic" —
  the metric tenants actually pay for. Feeds the analytics dashboard (recommendations →
  redemptions conversion).
- **How:** signed one-time token in the QR + a tiny redemption page; mock tenant promos
  already exist in the data.
- **Effort:** ~3 days.

### 7. 💡 Accessibility mode
A wheelchair toggle that (a) routes avoiding stairs/escalators, (b) enlarges text and
lowers the UI's interactive band, (c) slows TTS slightly.
- **Why:** legally and ethically expected of public kiosks; cheap to demo once
  multi-floor edges are typed (elevator-only routing falls out of #3 for free).
- **Effort:** ~2–3 days after #3.

---

## Tier 3 — Platform maturity

### 8. 💡 More languages (中文 / 日本語)
Bangkok malls serve huge Chinese and Japanese tourist traffic. faster-whisper already
detects both; needs answer templates + TTS voices (Kokoro has ja/zh voices) + a language
auto-switch when STT detects a non-TH/EN utterance.
- **Effort:** ~1 week per language done properly (copy, templates, TTS QA).

### 9. 💡 Live occupancy / queue hints
"Gourmet Court is busy right now — Tori Sushi in Zone A has no wait." Mock a
busyness feed per unit (time-of-day curve + noise) and blend it into recommendations.
- **Why:** makes the AI feel *live* rather than a static directory; trivially mockable
  for demos, later replaceable with real people-counter data.
- **Effort:** ~2 days for the mock version.

### 10. 💡 Kiosk fleet management
Multiple kiosks, each with its own `current_place_id` (already supported by the API),
plus a heartbeat endpoint and a fleet page showing each kiosk's status/version. The
"you are here" dot and routes automatically differ per kiosk.
- **Why:** the deployment story a real buyer asks about on day one.
- **Effort:** ~3–4 days.

### 11. 💡 Feedback loop on answers
👍/👎 on each answer bubble; thumbs-down asks "what were you looking for?" (voice or
keyboard). Feeds directly into the analytics dashboard's unanswered-questions view and
gives a labeled dataset for tuning intents/synonyms.
- **Effort:** ~1–2 days.

### 12. 💡 Attract mode "director"
Schedule what attract mode shows: time-of-day slots (breakfast promos in the morning,
dinner in the evening), pinned tenant campaigns, event countdowns. Managed from the
admin page (#2).
- **Effort:** ~2 days once #2 exists.

---

## New ideas (added 2026-07-11, after Tier 1 shipped)

### 13. 🔥 Smart follow-up chips
After every answer, show 2–3 contextual next-question chips under the answer bubble:
answered a recommendation → "นำทางไปร้านแรก" / "มีโปรโมชันไหม"; answered a route →
"ร้านนี้เปิดกี่โมง". One tap continues the conversation using the session context that
already exists.
- **Why:** visitors often don't know what they *can* ask; this teaches them mid-flow and
  doubles conversation depth (which also enriches the analytics). Cheapest UX win left.
- **How:** rule-based chip sets per intent on the backend (no LLM needed), rendered like
  the existing quick-action chips. **Effort:** ~1 day.

### 14. ⭐ Events & "what's on today" module
A real events dataset (mock) with dates/times/venues, a home-screen "Today at Grand
Quartier" strip, and time-aware answers: at 13:00, "มีกิจกรรมอะไรบ้าง" answers with
what's *left* today, not a generic list.
- **Why:** activities intent currently has the thinnest data; events are why malls buy
  digital signage. **Effort:** ~2–3 days.

### 15. ⭐ Session hand-off to phone
The QR currently carries one route. Extend it to carry the whole conversation: scan →
the phone page shows your suggestion list / promo details and can keep asking Mukujo.
- **Why:** the kiosk has a 1-visitor bottleneck; hand-off frees it while keeping the
  visitor engaged. Backend sessions already exist — the QR just needs the session_id.
- **Effort:** ~3–4 days (mobile ask UI).

### 16. 💡 Answer cards with images
When the answer names shops, show their storefront photos inline in the answer bubble
(the suggestion tray already proves the pattern below the fold).
- **Effort:** ~1 day.

### 17. 💡 Lost & found / service-desk tickets
Extend `report_issue` into a real flow: category → description (voice) → printed/QR
reference number, listed on the admin dashboard for staff.
- **Why:** turns a canned answer into a workflow a mall operations team would pay for.
- **Effort:** ~2–3 days.

### 18. 💡 Emergency mode
A staff-triggered state (or API call) that switches every kiosk to evacuation routing —
nearest exit from this kiosk's location, calm TTS loop, multilingual.
- **Why:** the safety story wins RFP points nobody else's demo has; routing to exits is
  the same A* we already run. **Effort:** ~2 days.

### 19. 💡 Mascot lip-sync & richer moods
Drive the mascot's mouth from TTS audio amplitude (already have the audio element) and
add a "walking" mood during the route walk-through.
- **Effort:** ~1–2 days, pure frontend polish.

## Suggested build order

```
1. Route walk-through animation      (demo wow, 1–2 days, zero risk)
2. Analytics dashboard               (business pitch, 2 days)
3. Multi-floor navigation            (product depth, 1 week)
4. Parking helper                    (relatable killer feature)
5. Coupon redemption                 (monetization story, feeds #2)
6. Wake word                         (wow, but gate behind env flag)
... then Tier 3 by customer demand.
```

Rationale: 1+2 together take under a week and give the two things a pitch needs most —
a jaw-drop moment on screen and a business-value slide with real numbers behind it.
3–5 turn the prototype into something a mall could actually scope a pilot around.
