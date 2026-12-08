# Mukujo — Content Model (products, festivals, promotions)

Date: 2026-08-11

All of this is invented demo data. It is not real merchandise, pricing, or event
programming from any venue. The mall geometry and route graph are unchanged.

---

## 1. What changed

| | Before | Now |
|---|---|---|
| Zones (A/B/C/D) | on every tenant | **removed everywhere** |
| Products | none | 392 items, 83 shop types |
| Festivals | none | 8 seasonal, mall-wide |
| Promotions | 1 per *category*, identical text | 1 per *shop type*, about what it sells |

---

## 2. Zones are gone

They were generated as `["A","B","C","D"][index // 25]` — a quarter of the shop list each,
with no relationship to the actual floor plan. Nothing in the geometry ever backed them, so
an answer quoting "Zone C" was inventing a location.

Removed from the tenant data, both DB schemas, the API payloads, the route summary, the
frontend, and the route-intent keywords ("which zone" / "โซนไหน" no longer classify).
**Floor replaces it** as the location hint in recommendation answers, because floor is the
only locator the venue data genuinely has.

`โซน` stays in the Thai stopword list on purpose: a visitor may still say it out of habit,
and stripping it keeps the rest of their question searchable.

---

## 3. Products fit the shop that sells them

Keyed on `subcategory_en` first, `category` only as a fallback. This is the whole design:
a category-only catalogue would put running shoes in a jewelry shop the moment two shops
share the "fashion" category.

| Shop type | What it sells |
|---|---|
| Sports shoes | Football boots 2,590 · Running shoes 3,290 · Futsal shoes 1,890 |
| Watches | Automatic wristwatch 15,900 · Dive watch 12,900 · Spare strap 1,290 |
| Baby products | Nappies 690 · Anti-colic bottle 490 · Stroller 6,900 |
| Japanese restaurant | Sushi set 490 · Tonkotsu ramen 320 · Salmon sashimi 380 |

All 100 tenants matched a specific list — no fallbacks were used. Five shops correctly have
**no** products (concierge, customer care, meeting point, security, personal shopping):
inventing stock for a security desk would be exactly the kind of fake detail this demo avoids.

A price of `0` means **quoted on request** (an eye test, a gold valuation), never "free", and
renders as "price on request" / "สอบถามราคาที่ร้าน".

Catalogue lives in [scripts/mock_catalog.py](scripts/mock_catalog.py) — deliberately separate
from the generator, because it is content a person reviews rather than generation logic.

---

## 4. Festivals

Eight mall-wide seasonal events with real date windows: Chinese New Year, Valentine's,
Songkran, Mid-Year Sale, Mother's Day, Vegetarian Festival, Loy Krathong, Christmas market.

Stored as `(month, day)` pairs, not fixed years. The migration anchors each window to the
year it runs in, and rolls a finished one to next year — so the demo never shows a calendar
full of expired events. A window whose end month precedes its start month crosses New Year
(the Christmas market runs 1 Dec – 5 Jan) and gets the following year for its end date.

`events.event_type` separates `'festival'` from `'activity'`. "What festivals are on?" and
"What's on today?" are different questions; without the column both had to return one list.

---

## 5. Promotions are per shop type

Previously every shop in a category shared one sentence, so a jewelry shop and a sports shop
advertised the same thing. Each of the 83 shop types now has its own, about its own stock:

- Sports shoes → "Buy 2 pairs of sports shoes and get 20% off plus a free pair of socks."
- Gold and jewelry → "50% off gold crafting fees all month."
- Coffee and bakery → "50% off the second coffee before 11:00."

---

## 6. How a visitor reaches this data

Answers that carry facts a visitor must *read* return `action: "show_detail"` plus a
`detail_cards` array, and the kiosk pops a bottom sheet showing them. A card whose shop is
on the route graph carries a `place_id` and gets a "take me there" button; a festival never
does, because it is not a directory entry.

| Question | Intent | Popup shows |
|---|---|---|
| "ขายรองเท้าฟุตบอลไหม" | `product` | item, **price**, shop, floor, hours + route button |
| "มีโปรโมชันอะไรบ้าง" | `promotion` | shop, promo text, floor, hours + route button |
| "มีเทศกาลอะไรบ้าง" | `festival` | name, dates, place, description, "happening now" badge |
| "football boots" (plain search) | `search` | finds the sports shop — products are shop keywords |

A product question deliberately does **not** jump to the 3D map any more: the price is what
was asked for, and the map replaces it before it can be read. The route is still computed in
the same response, so the card's button draws it with no second request.

New endpoints: `GET /api/products?q=` or `?unit_id=`, and `GET /api/festivals`.

### Matching had to be smarter than a LIKE

Four fixes, each from a query that returned the wrong shop:

| Problem | Example | Fix |
|---|---|---|
| Thai has no spaces, so "ขาย…ไหม" is not a contiguous keyword | "ขายรองเท้าฟุตบอลไหม" fell through to plain search | regex patterns, each requiring an explicit sell/price word |
| Plural vs catalogue spelling | "watches" missed "Wristwatch" | light singularisation |
| Latin substrings match mid-word | "mat" matched "**Mat**cha Latte" | word-boundary match for Latin, substring for Thai |
| Common words outweighed rare ones | "ผ้าอ้อมเด็ก" returned a kids t-shirt, because "เด็ก" is on dozens of products | IDF weighting — rare token decides |

The product intent runs **after** `recommendation` on purpose. An earlier version had a bare
`มี…ไหม` pattern that matched essentially any Thai yes/no question, which turned
"มีร้านไหนแนะนำไหม" ("any shop you'd recommend?") into a product lookup.

---

## 7. Verification

| Check | Result |
|---|---|
| Full suite, SQLite | 163 passed |
| Full suite, PostgreSQL | 163 passed |
| Detail popup rendered in a browser (Playwright) | festival / promotion / product, TH + EN, no JS errors |
| Card route button | closes the sheet and opens the 3D map with the route |
| Tenants with a shop-type-specific catalogue | 100 / 100 |
| Regeneration diff vs previous data | only `zone`, `products`, `promotion_*`, `search_keywords` changed |

`test_every_product_belongs_to_its_shop_type` is the load-bearing one: it asserts a sports
shop's products contain football/running/basketball words and contain no perfume, sushi, or
necklace. Mock data is only worth anything if it is internally consistent.

---

## 8. Regenerating

```bash
python scripts/generate_mock_directory.py   # rewrites mock_venue_directory.json
python scripts/migrate_from_json.py         # loads it into the database
```

The second step needs a database whose schema already has `products` and
`events.event_type` — an older file has to be deleted first, since `CREATE TABLE IF NOT
EXISTS` will not add columns to a table that already exists.
