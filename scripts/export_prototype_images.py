"""Collect the prototype and route-graph images, and write deck-sized copies.

    python -X utf8 scripts/export_prototype_images.py

Two sources, both self-made — nothing here derives from One Bangkok or Mappedin data:

    prototype_images/          matplotlib renders of the route graph over the Grand
                               Quartier floor plan, from the QGIS walkway build
    outputs/prototype_shots/   Playwright captures of the running kiosk, produced by
                               scripts/capture_prototype_shots.py

Everything lands in `outputs/prototype_images/`, alongside a `web/` folder of
downscaled WebP copies. The full-size PNGs are captured at device scale 2 so they
stay crisp when zoomed; a deck inlines its images as base64, where six megabytes of
source would blow past the artifact size cap, so the `web/` copies are what get
embedded and the originals are what you hand someone who wants the real file.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GRAPH = ROOT / "prototype_images"
SHOTS = ROOT / "outputs" / "prototype_shots"
OUT = ROOT / "outputs" / "prototype_images"
WEB = OUT / "web"

# Widest edge for an embedded copy. The kiosk frames are portrait 1080×1560 logical,
# so 900 keeps them readable on a slide without carrying the 2× capture into base64.
MAX_WIDTH = 900
WEBP_QUALITY = 86

# source stem, exported name, what the image shows
ROUTE_GRAPH = [
    ("ground_floor_routing_nodes_prototype", "01_route_graph_full",
     "กราฟเส้นทางทั้งชั้น G — 832 node, 918 edge, 151 unit วางบนผังที่ดิจิไทซ์จาก OSM"),
    ("unit_front_nodes_check", "02_route_graph_unit_fronts",
     "จุดหน้าร้าน วางที่กึ่งกลางด้านที่ติดทางเดิน — ตรวจว่าทุกร้านต่อเข้ากราฟได้จริง"),
    ("corridor_nodes_check", "03_route_graph_corridors",
     "โครงข่ายทางเดินที่วาดมือใน QGIS ก่อนแปลงเป็นกราฟ"),
    ("long_unit_routes_check", "04_route_graph_long_units",
     "ตรวจร้านที่ยาวผิดปกติ ซึ่งจุดสแนปจุดเดียวจะวางผิดตำแหน่ง"),
    ("need_fix_overrides_check", "05_route_graph_manual_fixes",
     "จุดที่ต้องแก้มือ หลังการสแนปอัตโนมัติวางผิด"),
]

KIOSK_SHOTS = [
    ("01_home", "10_kiosk_home", "หน้าแรกของตู้ · เลือกภาษาไทย/อังกฤษได้ทันที"),
    ("02_search_result", "11_kiosk_search_result", "ค้นเจอร้าน ไฮไลต์บนแผนที่ 3 มิติ พร้อมการ์ดรายละเอียดและ QR"),
    ("03_route_drawn", "12_kiosk_route_drawn", "เส้นทางที่คำนวณด้วย Dijkstra วาดบนแผนที่ — 2 นาที 124.9 เมตร"),
    ("04_search_gate_bypass", "13_kiosk_search_weakness", "จุดอ่อนที่ยังเหลือ: ช่องค้นหาหน้าแผนที่เรียก /api/search ตรง จึงไม่ผ่านด่านความมั่นใจ — ถาม \"where can I buy fresh lobster?\" แล้วได้ร้านทำผม"),
    ("05_refusal_english", "14_kiosk_refusal", "คำถามนอกขอบเขต ผ่าน /api/ask แล้วโดนด่านความมั่นใจปฏิเสธ พร้อมบอกว่าตอบเรื่องอะไรได้บ้าง — คำถามเดียวกับภาพบน คนละทางเข้า"),
    ("06_price_card", "15_kiosk_price", "คำถามราคา ตอบจากข้อมูลในฐานข้อมูล ไม่ได้ให้โมเดลคิดเลข — 72 บาทจากราคาปกติ 180 บาท ด้วยสิทธิ์ไทยช่วยไทย"),
    ("07_units", "16_kiosk_units", "คำขอคำแนะนำ เปิดถาดร้านที่แนะนำขึ้นมาให้เลือกเอง แทนการยัดร้านเดียวให้"),
    ("08_phone_route", "17_phone_handoff", "สแกน QR แล้วเส้นทางเดิมเปิดบนมือถือ พร้อมขั้นตอนเดินทีละก้าว"),
]


def copy_and_shrink(src: Path, dst_stem: str, index: list[str], claim: str) -> tuple[int, int]:
    if not src.exists():
        index.append(f"- `{dst_stem}` — **ไม่มีไฟล์ต้นทาง** ({src.name})")
        return 0, 1

    full = OUT / f"{dst_stem}{src.suffix}"
    shutil.copy2(src, full)

    try:
        from PIL import Image
    except ImportError:
        print("Pillow not installed — full-size copies only", file=sys.stderr)
        index.append(f"- `{full.name}` — {claim} ({full.stat().st_size / 1024:.0f} KB)")
        return 1, 0

    im = Image.open(src)
    if im.width > MAX_WIDTH:
        im = im.resize((MAX_WIDTH, round(im.height * MAX_WIDTH / im.width)), Image.LANCZOS)
    small = WEB / f"{dst_stem}.webp"
    im.convert("RGB").save(small, "WEBP", quality=WEBP_QUALITY, method=6)

    index.append(
        f"- `{full.name}` — {claim}  \n"
        f"  ต้นฉบับ {full.stat().st_size / 1024:.0f} KB · ย่อสำหรับฝังในเด็ค "
        f"`web/{small.name}` {small.stat().st_size / 1024:.0f} KB"
    )
    return 1, 0


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    WEB.mkdir(parents=True, exist_ok=True)

    index = [
        "# ภาพประกอบ — route graph และหน้าจอ prototype",
        "",
        "สร้างด้วย `scripts/export_prototype_images.py` — คัดลอกอย่างเดียว ไม่ได้เรนเดอร์ใหม่",
        "",
        "**ทุกภาพในโฟลเดอร์นี้สร้างขึ้นเอง** จากข้อมูล Grand Quartier (OpenStreetMap, ODbL)",
        "ไม่มีภาพใดมาจากผังหรือข้อมูลของ One Bangkok หรือ Mappedin",
        "",
        "`web/` คือสำเนาย่อ (WebP, กว้างไม่เกิน 900px) สำหรับฝังในสไลด์",
        "ไฟล์ในโฟลเดอร์หลักคือต้นฉบับความละเอียดเต็ม",
        "",
        "## กราฟเส้นทางที่วาดมือ",
        "",
    ]
    copied = missing = 0

    for stem, name, claim in ROUTE_GRAPH:
        c, m = copy_and_shrink(GRAPH / f"{stem}.png", name, index, claim)
        copied += c
        missing += m

    index += ["", "## หน้าจอ prototype ที่รันจริง", "",
              "จับภาพจากเซิร์ฟเวอร์ตัวเดียวกับ production ด้วย `scripts/capture_prototype_shots.py`",
              ""]
    written: set[str] = set()
    for stem, name, claim in KIOSK_SHOTS:
        written.add(f"{name}.png")
        c, m = copy_and_shrink(SHOTS / f"{stem}.png", name, index, claim)
        copied += c
        missing += m

    (OUT / "README.md").write_text("\n".join(index) + "\n", encoding="utf-8")

    # Anything matching a kiosk frame's numbering that this run did not write is left over from
    # an earlier naming. The whole value of this folder is that its README describes what is in
    # it, so a stale frame beside a current one is worse than a missing frame.
    stale = sorted(
        f for f in list(OUT.glob("1*_kiosk_*.png")) + list(OUT.glob("1*_phone_*.png"))
        if f.name not in written
    )
    for path in stale:
        path.unlink()
        web_copy = WEB / f"{path.stem}.webp"
        if web_copy.exists():
            web_copy.unlink()
    if stale:
        print(f"removed {len(stale)} stale frame(s): {', '.join(f.name for f in stale)}")

    web_total = sum(p.stat().st_size for p in WEB.glob("*.webp"))
    print(f"copied {copied} images to {OUT.relative_to(ROOT)}")
    print(f"web copies total {web_total / 1024 / 1024:.2f} MB")
    if missing:
        print(f"{missing} source images were missing — see the README", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
