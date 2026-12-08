# Unit Directory Page + 6-Intent Classification

Date: 2026-07-06
Goal: (1) a browsable unit directory screen — pick a category (ร้านอาหาร, ร้าน Fashion, …),
pick a shop, land on the route page with the route drawn and TTS speaking the guidance;
(2) reshape intent handling around the 6 visitor intents the user defined.

## The 6 intents and how they map

| # | Visitor intent | Internal intent(s) | Behavior |
|---|---|---|---|
| 1 | Where is a store / store detail | `route`, `tenant_info` | Answer + **attach the route** → frontend jumps to route page, draws it, TTS speaks answer + guidance |
| 2 | Suggestion ("which food shop has salmon?") | `recommendation` | Answer + `action: "show_units"` → frontend opens the **unit page** with the matching shops for the visitor to choose |
| 3 | General question | `venue_info`, `greeting`, `thanks`, `capabilities`, fallback `search` | Canned/venue answer in chat (existing behavior) |
| 4 | Feedback | `report_issue` (extended with feedback words) | Canned acknowledgment + Customer Care Center card (existing, broadened) |
| 5 | Promotion | new `promotion` intent (split out of `tenant_info`) | Specific shop promo if a shop is in the text/session; otherwise the promotions overview |
| 6 | Activity | new `activity` intent | Lists mall events/activities from a new mock `activities` block in the config |

Every `/api/ask` response gains an `action` field: `"show_route"` (route attached),
`"show_units"` (suggestion list), or `null` (stay in chat).

## Backend changes

- **Config** (`config/kiosk_language.json`):
  - `category_labels`: th/en label + emoji icon per tenant category (18 categories exist in
    the mock data: fashion 32, service 7, sports 7, beauty 7, fast_food 6, restaurant 6, …).
  - `intent_words`: new `promotion` (โปรโมชั่น, ลดราคา, ส่วนลด, promotion, sale, discount, deal)
    and `activity` (กิจกรรม, อีเวนต์, เวิร์กช็อป, activity, activities, event, workshop) lists;
    `report_issue` extended with feedback words (ติชม, ข้อเสนอแนะ, feedback, complain, ...);
    `recommendation` extended with "ร้านไหนมี / ที่ไหนมี / which shop has / where can i find".
  - `activities`: 3 mock events (name, where, when, th+en) + `venue_info` "events" answer.
  - `query_synonyms`: แซลมอน/salmon → japanese sushi seafood restaurant (so the salmon example
    actually surfaces food shops).
- **`GET /api/directory?language=`**: tenant categories (key, label, icon, count) each with its
  routable units (id, name, level, zone) — one payload, built from the existing directory data.
- **`classify_intent`**: order becomes venue_info → activity → promotion → task intents
  (route/tenant_info/recommendation/facility) → conversational → search.
- **`_answer_by_intent`**:
  - `promotion`: shop in text/session → that shop's promo (route attached);
    no shop → existing promotions overview, `action: "show_units"`.
  - `activity`: deterministic answer listing the mock activities (locked from LLM rewrite).
  - `tenant_info` + `route`: attach `route` from `current_place_id` when a specific routable
    place resolved; set `action: "show_route"`.
  - `recommendation`: set `action: "show_units"` (places already returned).
- Response `action` field wired through `answer_kiosk_question`.

## Frontend changes

- **Side nav**: third button (grid icon) → `goUnits()`; new `units` screen.
- **Units screen** (`kiosk.html` + CSS): category grid (icon, label, count) → unit list for the
  chosen category (name, floor/zone chip) → tapping a unit calls the existing
  `chooseResult(place)` (goWayfind + selectDestination + runRoute) **plus TTS route guidance**.
- **TTS route guidance**: after a route draws from the unit page (and from ask-driven routes),
  speak `summary + steps` via the existing sentence-queue `speakAnswer`.
- **`askText`**: `action === "show_units"` → fill the units screen with `response.places`
  (as a "results" category view) and navigate there.
- Data loaded once from `/api/directory` on mount; re-fetched on language switch.

## Tests

- `classify_intent`: promotion / activity / feedback-word / salmon-suggestion cases.
- `tenant_info` and specific-shop promo answers attach `route` + `action: "show_route"`.
- `recommendation` answers carry `action: "show_units"`.
- Activity answer lists the mock events and is locked from LLM rewrite.
- `/api/directory` returns categories with labels and routable units.
- Full suite green; live Playwright screenshot of the units screen.

## Results (measured 2026-07-06)

- Tests: **108 passed** (was 99; +11 new — promotion/activity/feedback classification,
  show_route/show_units actions, route attach, `/api/directory` grouping; 2 old promo tests
  updated for the intent split out of `tenant_info`).
- Live verify (Playwright, 1000×1780): units screen renders 18 category cards → fashion list
  shows all 32 shops → tapping a unit lands on the route page with the 3D route drawn,
  fires exactly one `/api/route` call and one `/api/tts` call containing the full Thai
  walking guidance ("เส้นทางจาก Mukujo Concierge ไป BZB Street: ระยะประมาณ 180 เมตร … เริ่มจาก …").
  The "โปรโมชัน" quick chip opens the units screen in "ร้านที่แนะนำสำหรับคุณ" mode with the
  3 promo shops. No page errors.
- Fixes found while testing: promo filler words ("มี", "อะไร") had to join `info_query_strip`
  or "Sephora มีโปรโมชั่นไหม" scored 2.5 (< MIN_ASK_SCORE) and fell to the overview; the
  route-attach helper must not override an already-set `action` (it was clobbering
  `show_units` on the promotions overview).
