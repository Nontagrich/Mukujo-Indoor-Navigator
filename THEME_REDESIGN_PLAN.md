# Theme Redesign Plan — Neon Sci-Fi Color Tone

Date: 2026-07-08
Source: user-provided reference image — an anime character (Honkai-Impact/Star-Rail style)
erupting with electric-blue/cyan energy wings and violet-magenta glow against a dark night
city, with white-hot highlight cores and chromatic-aberration edges.
Goal: re-theme Mukujo's visual identity from the current light corporate-blue look to this
dark neon aesthetic. **Planning only — nothing implemented yet.**

## Extracted palette

| Role | Color | Hex | Where it comes from in the image |
| --- | --- | --- | --- |
| Void background | near-black navy | `#070a16` → `#0d1330` | night city / deep shadow |
| Primary energy (electric blue) | vivid cyan-blue | `#38bdf8` / `#5ee8ff` | the wing energy core |
| Secondary energy (violet) | electric purple | `#8b5cf6` / `#a78bfa` | outer wing glow |
| Accent (magenta edge) | hot pink-violet | `#f43f8e` | chromatic-aberration fringing — **accent only, sparing use** |
| Highlight core | near-white cyan | `#eaf6ff` | brightest burst point, energy trails |
| Steel/armor neutral | cool slate | `#64748b` / `#94a3b8` | character's tech armor, readable body text on dark |
| Success/confirm | keep existing teal | `#12b2a6` | already close to the palette's cyan family — reuse, don't replace |

## Proposed token mapping (`kiosk.css :root`)

| Token | Current | Proposed | Notes |
| --- | --- | --- | --- |
| `--bg` | `#eaf1fb` (light) | `#070a16` (near-black navy) | page background |
| `--card` | `#ffffff` | `#131a30` | panel/card surfaces — **not pure black**, keeps depth |
| `--ink` (primary text) | `#0c2a52` (dark navy) | `#eaf1fb` (near-white) | **inverts** — dark theme needs light text |
| `--muted` | `#5c728f` | `#94a3b8` | secondary text, still readable on dark |
| `--blue` | `#1b62d6` | `#38bdf8` (electric cyan-blue) | primary action color |
| `--blue-dark` | `#0f3f8f` | `#1e6fa8` | pressed/darker variant |
| `--teal` | `#12b2a6` | `#12b2a6` (kept) | already fits; used for "listening" glow |
| `--line` (borders) | `#d8e4f4` (light) | `#26305a` | subtle borders on dark panels |
| `--soft` (subtle bg) | `#f5f8fd` | `#1a2140` | secondary surface (slightly lighter than card) |
| `--shadow` | soft blue shadow | glow-style shadow, e.g. `0 0 32px rgba(56,189,248,0.25)` | shadows become **glows**, not drop-shadows — core visual signature |
| new: `--violet` | — | `#8b5cf6` | secondary accent (promotions, highlights) |
| new: `--magenta` | — | `#f43f8e` | sparing accent (alerts, active/selected state) |
| `color-scheme` | `light` | `dark` | lets native form controls (select, scrollbar) render dark automatically |

This is a **near-total inversion** (light→dark, dark-text→light-text), not a tint swap — every
one of the ~140 `var(--x)` usages in `kiosk.css` is affected by construction, since they all
resolve through these ~10 root tokens. That's the efficient part: change the tokens once,
most of the UI re-themes itself. The hardcoded colors (36+ `#ffffff` literals, mascot gradient,
3D map colors) are the part that needs manual, file-by-file attention — see Phase 2/3.

## The open decision: full dark UI, or dark chrome + light content?

Real UX tradeoff worth deciding before building, not after:

- **Full dark** (matches the reference most faithfully): every screen — home, directory,
  route page, unit detail cards — goes dark navy with neon accents. Risk: this kiosk lives in
  a **brightly lit mall**, and dark UIs suffer more glare/reflection and lower perceived
  contrast under bright ambient light than light UIs do. Text-heavy panels (unit descriptions,
  turn-by-turn steps) may be harder to scan at a glance for older or low-vision visitors.
- **Dark chrome, light content** (a common "cyberpunk kiosk" compromise): the *shell* — topbar,
  side-nav, mascot stage, backgrounds, buttons — goes dark neon; but dense reading surfaces
  (unit detail card body, step-by-step route list, search results) keep light/white
  backgrounds with dark text for legibility, styled with the new accent colors for borders/
  buttons/highlights only. This is closer to what many real neon-themed kiosks (esports
  venues, tech expos) actually do.

**My recommendation: dark chrome + light content**, for the accessibility reason above — but
this is a call worth confirming, since it changes how "immersive" the final result feels.

## Scope and phases

### Phase 1 — Core token swap + chrome (low risk, high visual impact)
- `:root` tokens per the table above.
- Topbar, side-nav, home page background, ask-pill button, topic chips, language toggle,
  screen backgrounds.
- Convert `--shadow` and button shadows to glow-style (`0 0 Npx rgba(accent, 0.25-0.4)`)
  instead of the current soft drop-shadow — this is the single highest-impact change for
  "reading as neon sci-fi" rather than just "dark mode."

### Phase 2 — Mascot re-theme
- Body gradient: `linear-gradient(155deg, #2a74e6, #1657c6, #12b2a6)` (current blue→teal) →
  `linear-gradient(155deg, #38bdf8, #8b5cf6, #1e1b4b)` (cyan→violet→deep indigo), echoing the
  wing gradient in the reference.
- Antenna tip / eyes: keep cyan (`#7ef0e4`-family already close to the palette) but boost glow
  radius/intensity to match the reference's energy-trail look.
- Mood states (happy/thinking/confused, shipped 2026-07-07) get re-colored to fit the new
  palette instead of the current gold/amber (which would clash): happy → bright cyan-white
  glow, confused → magenta accent (fits "alert" role already assigned to magenta above),
  thinking → violet pulse.
- `.assistant-aura` radial glow: shift from teal/blue soft glow to a stronger cyan/violet
  bloom, larger radius, to mimic the reference's energy-burst backdrop.

### Phase 3 — 3D map re-theme (`map-renderer.js`) — separate concern, WebGL not CSS
- Current map is deliberately light/pastel (walkways `0xb4dff0`, corridors `0xefe4c3`) for
  daylight-mall legibility. Two options, **pick one before building**:
  1. Leave the map light (supports "dark chrome + light content" from the decision above —
     the map is a dense information surface, same legibility argument applies).
  2. Re-theme it dark: scene background/fog → deep navy, walkway/corridor colors → cooler
     desaturated slate-blues, unit highlight → electric cyan, selected-destination pink →
     shift to the new magenta token, route line → cyan-to-violet gradient tube instead of
     solid red. This is a bigger, riskier change (route-line visibility against a dark floor
     needs real contrast testing, not just aesthetic judgment).
- Recommendation: **Phase 3 is optional and separable** — ship Phases 1+2 first, evaluate
  live on the actual kiosk display, decide on the map afterward.

### Phase 4 — Verify
- Playwright screenshots of every screen (home, units, wayfind, routing page 2, mood states)
  in the new theme.
- Contrast-check body text against new dark backgrounds (WCAG AA minimum, 4.5:1 for body text)
  — dark themes are easy to get wrong here (light-gray-on-navy often fails silently).
- Full pytest suite (unaffected — this is CSS/JS-only).
- Update README + memory with before/after screenshots reference.

## Explicitly out of scope for this pass

- The unit photo placeholder generator (`makeUnitImage()` category colors) — separate,
  lower-priority cosmetic system; can be re-themed later without blocking this pass.
- Any change to backend, intents, routing logic, or TTS — this is a pure visual reskin.

## Decisions needed before building

1. **Full dark vs. dark-chrome-with-light-content** (see tradeoff above) — my recommendation
   is dark chrome + light content, but confirm.
2. **3D map**: leave light (Phase 3 skipped for now) or commit to re-theming it dark too?
3. **Magenta accent usage**: reserve strictly for alerts/confused-mood/selected-destination
   (sparing, matching the reference's use of it only at wing edges), or use more broadly?

## Decisions confirmed (2026-07-08)

1. **Dark chrome + light content** — confirmed (recommended option).
2. **3D map stays light** — confirmed, Phase 3 skipped for now.

## Results (measured 2026-07-08)

- [x] **Phase 1 — chrome**: new tokens (`--glow-blue #38bdf8`, `--glow-violet #8b5cf6`,
  `--glow-magenta #f43f8e`, `--chrome`/`--chrome-line` dark surfaces, `--on-dark`/
  `--on-dark-muted` text) added to `:root` *alongside* the original `--card`/`--ink`/`--line`/
  `--soft` tokens — deliberately not inverted, since every light content card already paints
  its own explicit white background, so leaving those tokens alone was sufficient to keep
  content legible. Restyled: page background, topbar (dark gradient + glow text-shadow on
  "Grand Quartier"), side-nav buttons (dark circles, cyan→violet glow when active), language
  toggle, ask-pill, topic chips, ghost-button ("Fit map"), home-langbar, units-back button,
  wayfind/units bare headings (previously `--ink`-on-now-dark-bg, which would have gone
  invisible — audited every `color: var(--ink)`/`var(--muted)` usage in the file to catch
  this class of bug before it shipped, not after).
- [x] **Phase 2 — mascot**: body gradient cyan→violet→indigo (was blue→teal), aura glow
  shifted to violet/cyan bloom, antenna stem/tip recolored, ear color deepened to indigo.
  Mood recoloring: thinking's antenna pulse violet (was teal), happy's eyes near-white/cyan
  glow (was gold — gold would have clashed with the new palette), confused's antenna magenta
  (was amber, now matches the reference image's chromatic-aberration accent color).
- [x] Phase 3: skipped per decision — map colors in `map-renderer.js` untouched.
- [x] **Phase 4 — verify**: Playwright screenshots of home, units directory, unit list,
  full-page routing (page 2), and the post-Start routing page with unit detail — all confirm
  the dark-chrome/light-content split reads correctly, light cards stay fully legible, no
  invisible-text regressions. Full pytest suite unaffected (**108 passing** — pure CSS change).

## v2 pivot (2026-07-09): back to light, new blue → violet → pink palette

User supplied a new reference: a swatch grid of ~30 colors running from cyan-blue through
indigo/navy to violet and pale pink/lavender, with the instruction to make the theme **light**
again but keep a custom, "beautiful" look built from this palette — not a revert to the old
plain corporate-blue theme.

### Token repoint

Reused the same additive-token strategy from v1 (`--glow-*`, `--chrome*`, `--on-dark*`) so no
CSS rule structure had to change — just the values:

| Token | v1 (dark neon) | v2 (light gradient) |
| --- | --- | --- |
| `color-scheme` | `dark` | `light` |
| `--bg` | `#070a16` | `#f2f1fa` (soft lavender wash) |
| `--ink` | `#0c2a52` (navy) | `#241f47` (dark indigo-violet) |
| `--muted` | `#5c728f` | `#6f6f95` |
| `--blue` | `#1b62d6` | `#2f7fd0` |
| `--line` / `--soft` | light-blue family | light-lavender family (`#e3ddf3` / `#f6f3fc`) |
| `--glow-blue` | `#38bdf8` | `#3a8fd8` |
| `--glow-violet` | `#8b5cf6` | `#8a6cd8` |
| `--glow-magenta` | `#f43f8e` | `#e878c0` |
| `--chrome` | `#131a30` (dark panel) | `#eef1fc` (light lavender panel) |
| `--on-dark` / `--on-dark-muted` | light text (for dark chrome) | dark ink (for light chrome) |

`--card`/`--shadow` stayed on the same light-card pattern used since before v1 (white cards,
soft shadow) — only the shadow tint moved from blue to violet
(`rgba(90, 70, 150, 0.12)`).

### What else changed

- Topbar/side-nav/language-toggle/ask-pill/topic-chip/units-back: same rules as v1, just
  repointed through the tokens above — dark chrome panels became light lavender panels with
  dark ink text automatically.
- Every hardcoded `rgba()` literal tied to the old hex values (glow blue/violet/magenta,
  old `--blue` `rgb(27,98,214)`, and flat black shadows `rgba(0,0,0,...)`) was hand-updated to
  the new palette or a soft violet-tinted shadow — tokens don't cover literals, so this needed
  a targeted grep-and-fix pass (`rgba(27, 98, 214`, `rgba(56, 189, 248`, `rgba(139, 92, 246`,
  `rgba(244, 63, 142`, `rgba(0, 0, 0`, plus the hardcoded mascot hexes) to avoid stray dark-theme
  shadows/glows surviving under the new light background.
- **"Grand Quartier" wordmark and the home hero "Mukujo" heading** now render as gradient text
  (`background: linear-gradient(...); background-clip: text; color: transparent;`) sweeping
  blue → violet → magenta, directly echoing the reference swatch's spectrum — replaces the v1
  approach of a flat glow-blue color with a text-shadow bloom (glow bloom reads as a dark-theme
  technique; gradient text is the equivalent "signature" move for a light theme).
  - Mascot body gradient: `#5ab0ea → #8a6cd8 → #4a3570` (was `#38bdf8 → #8b5cf6 → #1e1b4b`);
    ear color `#4a3570`; face bezel `#241f47` (now shares the `--ink` hue); eyes `#8de8f5`
    (lifted directly from the reference swatch's top-left square).

### Verify

- Playwright screenshots of home, units directory, and unit list, and the post-Start routing
  page (`theme_v2_home.png`, `theme_v2_units.png`, `theme_v2_unit_list.png`,
  `theme_v2_routing_page.png`) — confirmed: light lavender background throughout, gradient-text
  branding, mascot recolored, topbar/nav/pills all legible dark-on-light, 3D map (left
  untouched per the standing Phase-3-skip decision) still reads correctly against the new
  chrome. Zero page errors.
- Full pytest suite: **108 passing** (pure CSS/frontend change, backend untouched).

### Phase 3, revisited (2026-07-09): 3D map retheme, with two explicit exceptions

Originally skipped in v1 (see "Explicitly out of scope" above). User asked to re-theme the
map to match the new light palette, but explicitly keep the **selected-destination highlight
polygon** and the **routing path** exactly as they are — both are load-bearing wayfinding
signals and stay visually distinct from the recolored base map on purpose.

Changed in `map-renderer.js`:

| Element | Before | After |
| --- | --- | --- |
| `walkways` fill/edge | `#b4dff0` / `#6aaec8` (pale blue) | `#c7cef2` / `#8f96c8` (periwinkle) |
| `corridors` fill/edge | `#efe4c3` / `#bba56d` (tan/beige) | `#f1ddf0` / `#c99fc4` (pale lilac) |
| `units` fill/edge | `#2596be` / `#15566d` (teal-blue) | `#3a8fdc` / `#1c5aa0` (theme blue) |
| `unnamedUnits` fill/edge | `#354247` / `#202a2e` (neutral gray) | `#3a3560` / `#241f47` (indigo, matches `--ink`) |
| `verticals` fill/edge | `#26a37d` / `#0f5b4d` (green) | `#8a6cd8` / `#4a3570` (violet, matches mascot gradient) |
| scene background / fog | `#eef2ef` | `#f2f1fa` (matches `--bg`) |
| hemisphere ground bounce | `#b7c4c0` | `#c7c2e0` (violet-tinted ambient) |
| POI markers | `#dc2626` (red — coincidentally same as route) | `#8a6cd8` (violet) |
| focus-place marker (no route yet) | `#2563eb` | `#3a8fd8` (theme blue) |

Left untouched (the two exceptions, plus the shared `facilityUnits` teal which is also a
retained CSS token — see v1 "already fits" reasoning): `SELECTED_DESTINATION_COLOR` (`#e31262`)
and its edge/label-sprite colors; `setRoute`'s route-line glow/core colors (`#ff6b5f`/`#dc2626`)
and `addRouteArrows`'s pulsing arrow colors (`#ff6b5f`/`#ff2f2f`); `facilityUnits` (`#14b8a6`).

Verified via Playwright screenshot with an active route drawn: base map now reads in the new
blue/violet/lavender palette, while the pink destination highlight and red route line still
pop clearly against it — no readability regression. Full pytest suite: **108 passing**
(WebGL/JS-only change, backend untouched).
