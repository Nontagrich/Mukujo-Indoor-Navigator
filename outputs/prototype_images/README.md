# ภาพประกอบ — route graph และหน้าจอ prototype

สร้างด้วย `scripts/export_prototype_images.py` — คัดลอกอย่างเดียว ไม่ได้เรนเดอร์ใหม่

**ทุกภาพในโฟลเดอร์นี้สร้างขึ้นเอง** จากข้อมูล Grand Quartier (OpenStreetMap, ODbL)
ไม่มีภาพใดมาจากผังหรือข้อมูลของ One Bangkok หรือ Mappedin

`web/` คือสำเนาย่อ (WebP, กว้างไม่เกิน 900px) สำหรับฝังในสไลด์
ไฟล์ในโฟลเดอร์หลักคือต้นฉบับความละเอียดเต็ม

## กราฟเส้นทางที่วาดมือ

- `01_route_graph_full.png` — กราฟเส้นทางทั้งชั้น G — 832 node, 918 edge, 151 unit วางบนผังที่ดิจิไทซ์จาก OSM  
  ต้นฉบับ 704 KB · ย่อสำหรับฝังในเด็ค `web/01_route_graph_full.webp` 55 KB
- `02_route_graph_unit_fronts.png` — จุดหน้าร้าน วางที่กึ่งกลางด้านที่ติดทางเดิน — ตรวจว่าทุกร้านต่อเข้ากราฟได้จริง  
  ต้นฉบับ 471 KB · ย่อสำหรับฝังในเด็ค `web/02_route_graph_unit_fronts.webp` 35 KB
- `03_route_graph_corridors.png` — โครงข่ายทางเดินที่วาดมือใน QGIS ก่อนแปลงเป็นกราฟ  
  ต้นฉบับ 610 KB · ย่อสำหรับฝังในเด็ค `web/03_route_graph_corridors.webp` 36 KB
- `04_route_graph_long_units.png` — ตรวจร้านที่ยาวผิดปกติ ซึ่งจุดสแนปจุดเดียวจะวางผิดตำแหน่ง  
  ต้นฉบับ 446 KB · ย่อสำหรับฝังในเด็ค `web/04_route_graph_long_units.webp` 31 KB
- `05_route_graph_manual_fixes.png` — จุดที่ต้องแก้มือ หลังการสแนปอัตโนมัติวางผิด  
  ต้นฉบับ 545 KB · ย่อสำหรับฝังในเด็ค `web/05_route_graph_manual_fixes.webp` 51 KB

## หน้าจอ prototype ที่รันจริง

จับภาพจากเซิร์ฟเวอร์ตัวเดียวกับ production ด้วย `scripts/capture_prototype_shots.py`

- `10_kiosk_home.png` — หน้าแรกของตู้ · เลือกภาษาไทย/อังกฤษได้ทันที  
  ต้นฉบับ 626 KB · ย่อสำหรับฝังในเด็ค `web/10_kiosk_home.webp` 22 KB
- `11_kiosk_search_result.png` — ค้นเจอร้าน ไฮไลต์บนแผนที่ 3 มิติ พร้อมการ์ดรายละเอียดและ QR  
  ต้นฉบับ 966 KB · ย่อสำหรับฝังในเด็ค `web/11_kiosk_search_result.webp` 54 KB
- `12_kiosk_route_drawn.png` — เส้นทางที่คำนวณด้วย Dijkstra วาดบนแผนที่ — 2 นาที 124.9 เมตร  
  ต้นฉบับ 831 KB · ย่อสำหรับฝังในเด็ค `web/12_kiosk_route_drawn.webp` 54 KB
- `13_kiosk_search_weakness.png` — จุดอ่อนที่ยังเหลือ: ช่องค้นหาหน้าแผนที่เรียก /api/search ตรง จึงไม่ผ่านด่านความมั่นใจ — ถาม "where can I buy fresh lobster?" แล้วได้ร้านทำผม  
  ต้นฉบับ 1066 KB · ย่อสำหรับฝังในเด็ค `web/13_kiosk_search_weakness.webp` 66 KB
- `14_kiosk_refusal.png` — คำถามนอกขอบเขต ผ่าน /api/ask แล้วโดนด่านความมั่นใจปฏิเสธ พร้อมบอกว่าตอบเรื่องอะไรได้บ้าง — คำถามเดียวกับภาพบน คนละทางเข้า  
  ต้นฉบับ 641 KB · ย่อสำหรับฝังในเด็ค `web/14_kiosk_refusal.webp` 25 KB
- `15_kiosk_price.png` — คำถามราคา ตอบจากข้อมูลในฐานข้อมูล ไม่ได้ให้โมเดลคิดเลข — 72 บาทจากราคาปกติ 180 บาท ด้วยสิทธิ์ไทยช่วยไทย  
  ต้นฉบับ 801 KB · ย่อสำหรับฝังในเด็ค `web/15_kiosk_price.webp` 35 KB
- `16_kiosk_units.png` — คำขอคำแนะนำ เปิดถาดร้านที่แนะนำขึ้นมาให้เลือกเอง แทนการยัดร้านเดียวให้  
  ต้นฉบับ 1312 KB · ย่อสำหรับฝังในเด็ค `web/16_kiosk_units.webp` 49 KB
- `17_phone_handoff.png` — สแกน QR แล้วเส้นทางเดิมเปิดบนมือถือ พร้อมขั้นตอนเดินทีละก้าว  
  ต้นฉบับ 552 KB · ย่อสำหรับฝังในเด็ค `web/17_phone_handoff.webp` 83 KB
