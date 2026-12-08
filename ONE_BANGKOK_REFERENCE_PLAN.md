# One Bangkok Reference — Gap Analysis & Adoption Plan

Date: 2026-07-07
Source: 9 photos in `Reference/` of the live One Bangkok AI Customer Service Kiosk (the
product Mukujo is explicitly modeled after per the README's original vision).
Goal: identify what that kiosk does that ours doesn't yet, decide what's worth adopting,
and sequence it. **This is a planning document only — nothing below is implemented yet.**

## What the reference photos show

| # | Screenshot | What it shows |
| --- | --- | --- |
| 1 | `Routing page main.jpg` | Home: full-bleed 3D map, "YOU ARE HERE" pin, vertical floor picker (2F/1F/GF/B1/B2), recenter button, facility quick-filter pills (Concierge/Restroom/ATM/Parking/Elevator/MRT), zone tabs (Parade / The Storeys / One Bangkok Boulevard / More), search bar, function row (Floor Plan/Directory/Dining/Promotions/Events/Services/Scan QR) |
| 2 | `directory show unit.jpg` | Directory: grid of shop cards (logo, name, category, zone+floor badge), category filter pills across the top |
| 3 | `dinning show food in each food unit.jpg` | Dining: same grid pattern but with real food photography per unit, cuisine filter pills (Thai/Korean/Italian/Chinese/Japanese…) |
| 4 | `promotion page.jpg` | Promotions: full campaign poster carousel, Current/Upcoming toggle |
| 5 | `service page.jpg` | Services: accordion list of amenities — Concierge, Lounge, Tourist Info, First Aid, Nursing Room, Family Room, Prayer Room, Currency Exchange (bilingual labels) |
| 6 | `when it routing.jpg` / `when it routing2.jpg` | Routing: tapping a pin shows a floating bottom card (ETA + distance + from/to badges + STEP + START buttons + inline QR) directly over the map — no screen change |
| 7 | `when it route it have button get direction and have detail and qrcode like this.jpg` | Unit detail: logo, description, photo gallery, Get Direction button, Location/Category/Hours, QR — all in one panel |
| 8 | `when scan qr code on phone.jpg` | Mobile hand-off: a *full* wayfinding mini-app — editable from/to fields (with clear ✕ and swap ⇅), an "avoid stairs" accessibility toggle, map + route, STEP/START |

## Gap analysis against Mukujo today (verified in code, not assumed)

| Reference feature | Mukujo today | Verdict |
| --- | --- | --- |
| Floating route-preview card (tap pin → inline ETA/STEP/START/QR, stay on map) | Tapping a result jumps straight to the full wayfind screen and computes the route immediately | **Adopt** — lower friction, matches reference exactly |
| Services/amenities screen (concierge, first aid, nursing room, prayer room, currency exchange, lounge, tourist info) | `facility_categories` config only has toilet/elevator/escalator (checked `config/kiosk_language.json`); no dedicated screen | **Adopt** — real gap, easy to reuse the units-screen pattern |
| Promotions as a visual carousel (Current/Upcoming) | Promotion intent answers in chat only (text + shop list), no dedicated visual screen | **Adopt** — we already have `promotion_th/en` fields per tenant; needs a poster-style screen |
| Dining screen with food photography + cuisine pills | `mock_venue_directory.json` tenants have no food photos, only generic category; our units screen is generic for all categories | **Adopt (scoped)** — reuse units screen filtered to food categories; photography needs placeholder art since this is mock data |
| Mobile hand-off is a full editable mini wayfinding app (swap/edit endpoints, avoid-stairs toggle) | Checked `webapp/mobile-route.html`: zero `<input>`/`<select>` elements — it's read-only, renders one precomputed route | **Adopt (partial)** — editable from/to is high value; "avoid stairs" needs an accessibility weight in the router (bigger backend change) |
| Vertical floor picker + recenter button | Checked `data_processed/levels.geojson`: **1 level** ("0") in the current mock data; `vertical_connectors.geojson` has 3 elevators, all on level 0 | **Defer** — building a floor switcher for data that has no second floor is premature; note as forward-compatible design, not urgent |
| Zone/building tabs (Parade / Storeys / Boulevard) | Grand Quartier is modeled as one building, one zone system (`zone` field: A/B/C/D) | **Out of scope** — this reflects One Bangkok's actual multi-building complex; Grand Quartier's fiction doesn't have that structure. Note only if the venue story ever grows multi-building |
| Category filter pills that stay in place vs. drill-down navigation | Our units screen (built 2026-07-06) drills down: categories → tap → shop list | **Keep as-is** — drill-down is fewer, larger touch targets, better for kiosk fat-finger use; the reference's flat-grid-with-pills is a valid *alternative*, not a fix for a broken pattern |

## Adoption plan (phased, each independently shippable)

### Phase 1 — Floating route-preview card
Biggest UX gap: today, any destination pick launches the visitor into the full route screen.
The reference stays on the map and shows a lightweight card first.

- New frontend component: `.route-preview-card` — ETA, distance, from/to chips, **Steps**
  (secondary button, expands turn-by-turn inline) and **Start** (primary, promotes to the
  full wayfind screen + speaks TTS guidance, i.e. today's existing flow) + the QR inline.
- Triggered by: selecting a unit from search, the new units screen, or an ask-driven
  `show_route` action — replaces the current "jump straight to wayfind" behavior for these
  entry points. Voice-driven answers can keep going straight to the full screen (hands-free
  flow doesn't benefit from an extra tap).
- No backend change — this is a frontend presentation layer over the existing `/api/route`
  response and existing QR endpoint.

### Phase 2 — Services / amenities screen
- **Config**: new `services` block in `kiosk_language.json` — concierge, lounge, tourist
  info, first aid, nursing room, family room, prayer room, currency exchange (TH/EN labels
  + icon + which existing POI category/facility they map to, since Grand Quartier's mock
  POIs already include some of these as `pois.geojson`/facility entries — verify overlap
  before inventing new ones).
- **Backend**: `GET /api/services` (same shape as `/api/directory`, sourced from the new
  config block joined against real POI ids where they exist).
- **Frontend**: new `services` screen, accordion rows (icon, TH/EN label, expand → mini
  route-preview card reusing Phase 1's component).
- **Intent wiring**: general questions like "มีห้องปฐมพยาบาลไหม" / "where's the prayer room"
  currently fall through to generic `facility` or `search` — extend `facility_categories`
  so these resolve here instead of a flat search list.

### Phase 3 — Promotions carousel screen
- **Frontend**: dedicated `promotions` screen — poster-style cards from tenant
  `promotion_th/en` text (mock: styled text cards, not photography, since no campaign
  images exist in the mock data), Current/Upcoming tabs. "Upcoming" needs a
  `promotion_starts_at` field added to the mock generator — **data model change**, flagged
  here rather than assumed.
- Wire the existing `promotion` intent's `show_units` action to open this screen instead of
  (or in addition to) the generic units screen when the query is promotion-flavored.

### Phase 4 — Dining visual screen (scoped)
- Reuses the units screen exactly, filtered to food-ish categories (`restaurant`,
  `fast_food`, `cafe`), with cuisine sub-filter pills computed from `subcategory_th/en`.
- Needs placeholder food imagery per tenant (mock data has none) — either generate simple
  branded placeholder cards (same technique as `makeUnitImage()` already in
  `kiosk-vue.js`, extended with a food-styled template) or accept logo-only cards for now.
  **Decision needed before building**: is placeholder art acceptable, or does this wait for
  real photography?

### Phase 5 — Editable mobile hand-off
- `mobile-route.html` gains an editable destination search (reuse `/api/search`) and a
  swap button — visitor can change destination from their phone instead of only viewing
  the kiosk-selected route.
- "Avoid stairs" toggle is a **larger, separate change**: the router (`get_route` /
  Dijkstra weights) has no accessibility-cost concept today; edges would need a
  `has_stairs` flag and a router mode that penalizes/excludes them. Scope as its own
  follow-up plan if wanted — not bundled into Phase 5's UI work.

### Phase 6 — Forward-compatible floor support (not built now)
- Document only: when the venue data grows beyond one level, the graph/edge schema
  already carries `level`/`floor_z` per node (verified in `vertical_connectors.geojson`),
  so a floor picker is additive to the map renderer, not a redesign. No action until
  multi-floor mock/real data exists.

## Mascot expression states (added 2026-07-07, outside the One Bangkok reference — user request)

The reference kiosk's design brief also specified the mascot centered with the ask button
below it (already shipped in the earlier design-refresh pass — verified still true: mascot
sits in `.home-hero`/`.stagearea`, `.ask-pill` directly below). New this pass: four distinct
animated expressions instead of one static idle look.

- **New computed `mascotState`** (`kiosk-vue.js`): `listening` (mic recording) →
  `thinking` (awaiting STT/LLM) → `mascotMood` (`happy`/`confused`, set explicitly after an
  answer resolves) → `idle` default. `setMascotMood(mood, duration=2600ms)` sets a mood and
  auto-clears it back to idle.
- **Triggers**: happy on any successful answer; confused on empty input, a zero-result
  search, a fetch error, or mic unavailable/no-speech. Thinking/listening are purely
  reactive (no explicit trigger needed).
- **CSS**: converted the base `float` animation from the `transform` shorthand to the
  independent `translate` property specifically so mood animations could layer a `rotate`
  or `scale` on top without one animation clobbering another (a real constraint — two
  animations both writing `transform` don't compose). Thinking = slow ponder tilt + faster
  antenna pulse + squinting eyes. Happy = bigger/faster bounce + warm gold squint-smile eyes
  + brighter blush. Confused = one-shot head-shake tilt + asymmetric eye sizes + amber
  antenna (vs. the default teal).
- Verified live via Playwright: since this Vue build's `__vue_app__`/`_instance` isn't
  reachable from `page.evaluate` (confirmed dead end, consistent with an earlier session),
  drove all four states through real UI interactions instead (topic chip for happy/thinking,
  a `route`-intercepted `stt_enabled:false` health response to unlock the `window.prompt()`
  text fallback for a controllable confused-triggering query). All four confirmed via both
  DOM class inspection and screenshots. Backend suite unaffected (**108 passing**).

## Voice + branding pass against the Amity Robotics reference kiosk (added 2026-07-08)

A different reference photo (Amity Robotics-powered kiosk, e.g. ONESIAM) prompted three
more changes:

- **Male English voice**: `DEFAULT_KOKORO_VOICE` switched from `af_heart` (American Female)
  to `am_michael`. Investigated first rather than assumed — measured the *actual synthesized*
  pitch of the Thai (F5) voice via autocorrelation (~122 Hz, solidly male-range) before
  concluding the real gap was the English side, which was explicitly female-labeled.
- **Floating suggestion bubbles**: two speech-bubble buttons now frame the mascot
  ("ถามฉันเรื่องรายชื่อร้านค้า" → opens the unit directory; "ถามฉันเรื่องสิ่งอำนวยความสะดวก" →
  asks a facilities question), matching the reference's "Ask me about directory" / "Ask me
  about facilities and services" bubbles. Hidden while `isTalking` so they don't collide with
  the conversation panel. **Gotcha**: the first version had a continuous floating bob
  animation — Playwright's click-stability check flagged it as never settling, which is the
  same problem a real touchscreen has with a moving tap target. Removed the position
  animation, kept a static bubble with a press-state shadow instead.
- **Branding simplified**: removed the gradient "M" logo tile and the "Mukujo" wordmark from
  the persistent top bar (`kiosk.html`) and the mobile hand-off page (`mobile-route.html`) —
  both now show only "Grand Quartier". Scoped deliberately to the top-left header only; left
  the character name "Mukujo" everywhere else (the home screen's welcome heading, the
  conversation panel's speaker tag, voice guidance) since the instruction was specifically
  about "top left" branding, not the character identity used throughout the product.
- Verified live: measured English TTS pitch confirms male voice, header text is exactly
  "Grand Quartier" with zero `.brand-logo` elements in the DOM, both bubbles render and the
  directory bubble correctly opens the units screen. Backend suite unaffected (**108 passing**
  — only the Kokoro voice constant changed there).

## Explicitly not adopting

- **Zone/building tabs** — doesn't fit Grand Quartier's single-building premise.
- **Flat filter-pill directory** as a replacement for the drill-down units screen — the
  drill-down was a deliberate, already-shipped kiosk-touch decision; the reference's
  pattern is noted as an alternative, not a defect fix.

## Decisions (2026-07-07)

1. **Priority order**: Phase 1 (route-preview card) first — confirmed highest-value, lowest-risk.
2. **Phase 4 imagery**: placeholder-generated food cards (reuse/extend `makeUnitImage()`),
   don't wait for real photography.
3. **Phase 5 "avoid stairs"**: **deferred, not abandoned.** User confirmed the venue floor
   plan will be updated later to add a second floor with real lift/stairs data. Building an
   accessibility-routing mode against today's single-floor, stairs-free graph would be
   speculative. Design note for that future update: keep vertical connectors
   (`vertical_connectors.geojson`, already has `category: elevator`/presumably `stairs`)
   tagged distinctly per type so a `has_stairs` router weight can be added later without a
   schema change — just don't build the routing logic until real multi-floor data exists.
   Phase 5 now ships **editable destination search only** (no stairs toggle).

## Results (measured 2026-07-07)

- [x] **Phase 1 (second revision, 2026-07-07): full routing-page rework to match the reference.**
  - **Routing page 2** (`preview-mode` on the wayfind screen, same canvas/renderer): selecting
    a shop from the directory opens the 3D map **full-page** with the route drawn and the
    bottom summary card (ETA, from/to chips, QR, ขั้นตอน/เริ่ม) — mirrors `when it routing.jpg`.
    เริ่ม returns to the routing page with the route shown + TTS guidance; ✕ clears the route
    and restores the default camera.
  - **Camera**: new `focusRouteTopDown()` in `map-renderer.js` — routing = bird's-eye view
    fitted to the route path (all route entry points call it); route cleared = `fitMap()`
    default perspective.
  - **Routing page cleanup**: deleted "ค้นหาร้านหรือสถานที่" tools, "สถานที่" results list, and
    "ขั้นตอนการเดิน" steps sections. New reference-style unit detail (`when it route it have
    button get direction...jpg`): logo/name/description/photo + black **Get Direction** button
    (reopens routing page 2) on the left; LOCATION / CATEGORY / OPERATION TIME facts + QR
    "SCAN HERE" column on the right. New search bar with the start point **locked to Mukujo
    Concierge** (lock icon, no from-select); search selects the top match's detail panel.
    Map unit clicks now show the detail panel (reference behavior) instead of instant routing.
  - Gotcha: the legacy `.unit-detail-panel` CSS (max-height 168px) silently clipped the new
    panel — renamed to `-legacy` rather than fighting specificity.
  - Verified via Playwright: full-page map 1000×1752 in preview mode, sections hidden/restored
    correctly, Start → routing page with detail + TTS (1 call), Get Direction → page 2 again,
    ✕ → default view, old sections absent from DOM, no page errors.

  - **Transition animations (same day)**: added smooth motion for every routing/unrouting
    moment instead of instant cuts:
    - **Camera tween** (`flyTo()` in `map-renderer.js`, ease-in-out cubic, driven from the
      render loop): `fitMap()`, `focusPlace()`, and `focusRouteTopDown()` all glide to their
      target instead of snapping (initial page load still snaps via an `instant` flag, so
      there's no needless fly-in on first paint).
    - **Route line fade-in**: the route tube materials animate opacity 0→target over 450ms
      when `setRoute()` is called, instead of popping in at full opacity.
    - **Page crossfade** (`setPreviewMode()`): switching between the routing page and the
      full-page routing page 2 now fades the whole `.wayfind-page` out (220ms), swaps the
      layout while invisible, resizes the canvas, then fades back in — no visible snap.
    - **"Unrouting" zoom-out**: closing routing page 2 (✕) or picking a different unit on
      the map first plays the camera zooming back out to the default view (visible, ~550ms)
      *before* crossfading the layout back — the zoom-out is the "unrouting" animation.
    - **Vue `<transition>`** wrappers on the unit detail panel (fade + rise, `panel-fade`)
      and the route summary card (slide up from the map's bottom edge, `card-slide`).
    - **Bug found and fixed during verification**: giving the route's core tube material
      `transparent: true` (required mid-fade) permanently changed Three.js's blending/fog
      behavior even after opacity reached 1 — the settled route rendered visibly pale/washed
      out compared to the pre-animation version (confirmed by reading back actual material
      state via Playwright: opacity was correctly 1.0, so the paleness was a rendering-mode
      side effect, not an animation bug). Fixed by reverting `transparent = false` on solid
      materials once their fade-in completes, restoring the original vivid rendering.
    - Verified live via Playwright + visual screenshots at each stage (entering page 2 mid-fade,
      settled, Start→page 1, map-click unrouting+detail reveal, close). Backend suite
      unaffected (**108 passing**, frontend-only change).
  - **Further refinement (same day)**: นำทาง now also hides the unit detail panel once the
    route is drawn (new `unitDetailVisible` flag, reset to `true` on every fresh selection,
    set `false` after `routeInPage`) — the routing page shows just the map+card cleanly
    instead of the route stacked above the same shop's detail. Verified: panel count is 0
    right after นำทาง, heading/ETA still reflect the destination, and a new map click brings
    the panel back for the newly tapped unit.
  - **Refinements (same day, user feedback)**: map unit clicks show ONLY the detail panel —
    any displayed route is cleared first (and preview mode exits if active); the detail
    panel gained a ✕ close button (top-right, clears selection + highlight, zooms to default
    when no route); **นำทาง (Get Direction) now routes in place on the routing page**
    (draw + top-down camera + TTS) instead of jumping to the full-page routing page 2 —
    page 2 remains the directory-selection flow only. Verified via Playwright: map click →
    detail with no route (ETA box "พร้อม"), นำทาง → route in-page (no preview-mode class,
    ETA "1 นาที", 1 TTS call), ✕ → panel closed. No page errors.

  Original Phase 1 notes below (first cut, superseded):
  - **Revision**: the first cut floated the card over the units list; the user expected the
    One Bangkok behavior where picking a destination lands ON THE MAP with the route drawn
    and the card over the map's lower edge. Rebuilt to match the reference exactly:
    map first, then a white card with big "3 นาที (180.5 เมตร)" line, "จาก ตำแหน่งของคุณ
    [from-chip] ไป [dest] [zone-chip]" row, QR + "สแกนที่นี่/นำทางบนมือถือ" on the right,
    centered [≡ ขั้นตอน] [▶ เริ่ม] buttons (START black, like the reference), floating ✕
    anchored above the card. All destination picks (units screen, search results, map
    clicks) now route through this preview; START dismisses the card and speaks the TTS
    guidance. Verified live via Playwright including QR image fully loaded.
  - New `.route-preview-card` floating overlay (bottom sheet, works over any screen —
    `units`, `home`, or `wayfind`) with ETA, distance, destination name, an expandable
    inline steps list, Steps/Start buttons, and an inline QR — matches the reference photos
    (`when it routing.jpg`/`when it routing2.jpg`) closely.
  - Wired to the units-screen entry point (`chooseUnit`): picking a shop now computes the
    route and shows the lightweight card **without leaving the units screen**; "Start"
    promotes to the existing full wayfind experience (3D route drawn, unit detail panel,
    turn-by-turn steps, TTS guidance) — today's previous behavior, now gated behind an
    explicit tap instead of automatic.
  - Scope decision made during implementation: search-result picks and map-click picks
    (`chooseResult`, `handleMapUnitClick`) were left unchanged — both already happen *inside*
    the wayfind screen, so there's no lighter screen to protect there, unlike the units
    screen which has no map at all. Ask-driven (`show_route`) and voice answers also
    unchanged, per the original plan's scoping.
  - No backend changes — pure frontend layer over the existing `/api/route` and QR endpoints.
  - Verified live via Playwright: preview card renders while still on the units screen
    (confirmed `.units-page` still visible), shows correct ETA "3 นาที"/distance "180.5 เมตร",
    only one `/api/route` call fires at preview time (no premature full-screen work), Steps
    expands 7 turn-by-turn lines inline, Start promotes to the full wayfind screen with the
    3D route drawn and one `/api/tts` call for the spoken guidance, and the close (✕) button
    dismisses the card cleanly.
  - Backend test suite unaffected (still **108 passing** — this was frontend-only).
- [ ] Phase 2: services/amenities screen — not started
- [ ] Phase 3: promotions carousel — not started
- [ ] Phase 4: dining visual screen — not started
- [ ] Phase 5: editable mobile hand-off (destination search only, no stairs toggle) — not started
