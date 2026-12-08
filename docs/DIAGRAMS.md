# Mukujo — แผนภาพกระบวนการทั้งหมด (Mermaid)

เอกสารนี้เก็บแผนภาพของทุกกระบวนการในระบบไว้ที่เดียว ตั้งแต่การเตรียมข้อมูลออฟไลน์
จนถึงเสียงที่ตู้พูดออกมา ทุกแผนภาพเขียนด้วย Mermaid ในบล็อกโค้ดที่ระบุภาษาเป็น `mermaid` จึงเรนเดอร์ได้เอง
บน GitHub, VS Code (ส่วนขยาย Markdown Preview Mermaid Support), Obsidian, Notion และ
[mermaid.live](https://mermaid.live) สำหรับ export เป็น PNG/SVG ไปใส่สไลด์

ตัวเลขและชื่อไฟล์ในแผนภาพอ้างจากโค้ดจริง ไม่ใช่แผนที่ตั้งใจไว้ ถ้าแก้โค้ดแล้วแผนภาพเพี้ยน
ให้ถือว่าแผนภาพผิด — แหล่งความจริงคือไฟล์ที่อ้างถึงในแต่ละหัวข้อ

เอกสารนี้วาด **กระบวนการ** ว่าอะไรเกิดขึ้นตามลำดับ ถ้าอยากดู **โครงสร้างของโค้ด** — โมดูลไหน
import อะไร ชั้นไหนตัดสินใจอะไร ต่อปลั๊กตรงไหนได้ — อยู่ที่
[SOFTWARE_ARCHITECTURE.md](SOFTWARE_ARCHITECTURE.md) (9 แผนภาพ)

**เอกสารที่เกี่ยวข้อง:** [ARCHITECTURE.md](ARCHITECTURE.md) (คำอธิบายละเอียด) ·
[PLUGGABLE_ARCHITECTURE.md](PLUGGABLE_ARCHITECTURE.md) (ชั้นที่สลับได้) ·
[BENCHMARK_PLAN.md](BENCHMARK_PLAN.md) (วิธีวัดผล) · [DEMO_SCRIPT.md](DEMO_SCRIPT.md) (สคริปต์เดโม)

---

## สารบัญ

| # | แผนภาพ | ตอบคำถามว่า |
| --- | --- | --- |
| [1](#1-ภาพรวมระบบ) | ภาพรวมระบบ | ทั้งระบบมีกี่ส่วน ต่อกันยังไง |
| [2](#2-ไปป์ไลน์ข้อมูลออฟไลน์) | ไปป์ไลน์ข้อมูลออฟไลน์ | ข้อมูลแผนที่มาจากไหน |
| [3](#3-การสร้างกราฟเส้นทาง) | การสร้างกราฟเส้นทาง | เส้นที่วาดมือกลายเป็นกราฟได้ยังไง |
| [4](#4-หนึ่งคำถามของลูกค้า-ตั้งแต่ต้นจนจบ) | หนึ่งคำถาม ต้นจนจบ | กดถาม แล้วเกิดอะไรขึ้นบ้าง |
| [5](#5-ลำดับเวลาของการถามด้วยเสียง) | ลำดับเวลาของการถามด้วยเสียง | ใครคุยกับใคร เรียงตามเวลา |
| [6](#6-การจำแนกเจตนา-intent) | การจำแนกเจตนา | ตู้รู้ได้ยังไงว่าลูกค้าถามเรื่องอะไร |
| [7](#7-rag--การค้นหาแบบผสม) | RAG และการค้นหาแบบผสม | คะแนนค้นหาคิดจากอะไร |
| [8](#8-การสร้างดัชนี-embedding-ออฟไลน์) | การสร้างดัชนี embedding | เวกเตอร์มาจากไหน |
| [9](#9-ชั้น-llm-และแคชคำตอบ) | ชั้น LLM และแคชคำตอบ | LLM ทำอะไร ไม่ทำอะไร |
| [10](#10-การหาเส้นทางและคำบอกทางทีละก้าว) | การหาเส้นทาง | Dijkstra ทำงานตรงไหน |
| [11](#11-โครงสร้างฐานข้อมูล-er-diagram) | โครงสร้างฐานข้อมูล | มีตารางอะไร เชื่อมกันยังไง |
| [12](#12-ฐานข้อมูลสองแบ็กเอนด์) | ฐานข้อมูลสองแบ็กเอนด์ | SQLite กับ PostgreSQL สลับกันยังไง |
| [13](#13-ชั้นที่สลับได้-pluggable-providers) | ชั้นที่สลับได้ | เปลี่ยนโมเดลโดยไม่แก้โค้ดยังไง |
| [14](#14-เสียงพูดออก-tts-และการกำหนดเส้นทางเสียง) | เสียงพูดออก | ไทยกับอังกฤษใช้เสียงคนละตัวยังไง |
| [15](#15-การส่งต่อไปมือถือด้วย-qr) | การส่งต่อไปมือถือด้วย QR | สแกนแล้วเกิดอะไรขึ้น |
| [16](#16-สถานะของบทสนทนา-session) | สถานะของบทสนทนา | "ร้านที่สอง" ทำงานได้ยังไง |
| [17](#17-วิธีวัดผล-benchmark-methodology) | วิธีวัดผล | เชื่อตัวเลขได้เพราะอะไร |
| [18](#18-การทดสอบและด่านคุณภาพ) | การทดสอบและด่านคุณภาพ | อะไรกันไม่ให้ของพัง |
| [19](#19-การติดตั้งใช้งาน-docker) | การติดตั้งใช้งาน | รันจริงต้องมีอะไรบ้าง |
| [20](#20-สิ่งที่ยังไม่เสร็จ) | สิ่งที่ยังไม่เสร็จ | เหลืออะไร |

---

## 1. ภาพรวมระบบ

ทั้งระบบแยกเป็นสองโลกที่ไม่ปนกัน: **ออฟไลน์** เตรียมข้อมูลและตรวจสอบจนแน่ใจ
**รันไทม์** หยิบเฉพาะข้อมูลที่ผ่านการตรวจแล้วมาใช้ กฎเดียวที่ยึดคือ
รันไทม์ห้ามสร้างข้อมูลขึ้นเอง

```mermaid
flowchart TB
    subgraph OFF["OFFLINE — เตรียมข้อมูล (รันใหม่เมื่อข้อมูลห้างเปลี่ยน)"]
        direction LR
        OSM["OpenStreetMap<br/>Grand Quartier (ODbL)"]
        QGIS["QGIS<br/>ดิจิไทซ์ผัง + วาดทางเดินด้วยมือ"]
        SHP["manual_routes/walkways3.shp"]
        GEOJ["data_processed/*.geojson<br/>units · corridors · pois · levels"]
        RGRAPH["data_routing/<br/>routing_nodes.geojson · 832 node<br/>routing_edges.geojson · 867 edge"]
        DIRJ["mock_venue_directory.json<br/>100 ร้าน TH/EN"]
        EMBI["tenant_embeddings.npy<br/>bge-m3 · 1024 มิติ"]
    end

    subgraph RUN["RUNTIME — สามโพรเซสบนเครื่องเดียว"]
        direction LR
        API["Kiosk API :8765<br/>FastAPI<br/>ค้นหา · เจตนา · Dijkstra · session<br/>STT ในโพรเซส · พร็อกซี TTS · QR"]
        OLL["Ollama :11434<br/>qwen3:4b-instruct — เรียบเรียงคำตอบ<br/>bge-m3 — embedding"]
        F5["F5-TTS-THAI :8000<br/>เสียงไทย · venv แยก"]
        DB[("ContentDB<br/>SQLite หรือ PostgreSQL+pgvector")]
    end

    subgraph UI["หน้าจอ"]
        direction LR
        KIOSK["ตู้ — Vue 3 + Three.js<br/>ไม่มีขั้นตอน build"]
        PHONE["มือถือลูกค้า<br/>mobile-route.html ผ่าน QR"]
    end

    OSM --> QGIS
    QGIS --> SHP
    QGIS --> GEOJ
    SHP --> RGRAPH
    GEOJ --> RGRAPH
    GEOJ --> DIRJ
    DIRJ --> EMBI

    RGRAPH --> API
    GEOJ --> API
    DIRJ --> DB
    EMBI --> API
    EMBI --> DB

    API <--> OLL
    API <--> F5
    API <--> DB
    API --> KIOSK
    KIOSK -->|"QR บน LAN เท่านั้น"| PHONE
    API --> PHONE
```

> **ทำไมวาดกราฟเองแทนที่จะให้เครื่องสร้าง navmesh อัตโนมัติ** — กราฟเส้นทางคือจุดที่ลูกค้าต้องเชื่อถือ
> โครงข่ายที่คนวาดและตรวจเองมีขนาดเล็ก (หลักร้อยเส้น) ตรวจย้อนได้ทีละเส้น และไม่มีทางลากทะลุกำแพง

---

## 2. ไปป์ไลน์ข้อมูลออฟไลน์

หลักการ: **ทุกอย่างที่ตู้พูดหรือนำทางได้ ถูกเตรียมและตรวจสอบไว้ล่วงหน้า**

```mermaid
flowchart LR
    A["1 · ดิจิไทซ์ผังห้าง<br/><i>QGIS ทำมือ</i>"] --> B["units · corridors · pois<br/>levels · vertical_connectors<br/><i>*.geojson</i>"]
    C["2 · วาดเส้นกลางทางเดิน<br/><i>QGIS line layer</i>"] --> D["walkways3.shp"]
    B --> E["3 · สร้างกราฟเส้นทาง<br/><i>build_routes_from_manual_walkways.py</i><br/>shapely + geopandas"]
    D --> E
    E --> F["routing_nodes.geojson<br/>routing_edges.geojson"]
    B --> G["4 · สร้างไดเรกทอรีร้าน<br/><i>generate_mock_directory.py</i>"]
    G --> H["mock_venue_directory.json<br/>100 ร้าน · ชื่อ TH/EN · เวลาเปิด<br/>โปรโมชั่น · คำค้น"]
    H --> I["5 · สร้าง embedding<br/><i>build_embeddings.py</i> · bge-m3"]
    I --> J["tenant_embeddings.npy<br/>+ ids.json"]
    F --> K{"6 · ตรวจสอบ<br/><i>validate_mock_directory.py</i><br/>+ pytest"}
    H --> K
    K -->|"ผ่าน"| L["พร้อมใช้ในรันไทม์"]
    K -->|"ไม่ผ่าน"| M["หยุดทันที<br/>unit_id ไม่ตรง · ร้านที่นำทางไม่ได้<br/>ฟิลด์ขาด"]
```

**ค่าคงที่ที่เป็นข้อมูล ไม่ใช่โค้ด** — `config/kiosk_language.json` เก็บทุกอย่างที่ผูกกับภาษา
หรือผูกกับห้างนี้: คำบอกเจตนา, stopword ไทย/อังกฤษ, คำพ้อง (หิว→อาหาร, แซลมอน→ซูชิ),
ชื่อเรียกอื่นของร้าน, ข้อมูลห้าง (เวลาเปิด/ที่จอดรถ/ไวไฟ), คำตอบสำเร็จรูป TH+EN,
ป้ายหมวดหมู่ และคำใบ้ภาษาอังกฤษสำหรับตรวจภาษา
**การย้ายไปห้างใหม่ส่วนใหญ่คือแก้ไฟล์นี้ ไม่ใช่แก้โค้ด**

---

## 3. การสร้างกราฟเส้นทาง

`scripts/build_routes_from_manual_walkways.py` แปลงเส้นที่วาดมือให้เป็นกราฟที่คำนวณได้

```mermaid
flowchart TB
    S["walkways3.shp<br/>เส้นทางเดินที่วาดมือใน QGIS"] --> T1["แตกเป็น LineString ย่อย<br/>MultiLineString · GeometryCollection"]
    T1 --> T2["เชื่อมปลายที่เกือบชนกัน<br/><i>stitch_tolerance_m = 0.75</i>"]
    T2 --> T3["ยุบพิกัดซ้ำเป็น node เดียว<br/><i>coord_key()</i> ปัดพิกัด"]
    T3 --> N["routing_nodes<br/>832 จุด"]
    T3 --> T4["คิดความยาวจริงของแต่ละช่วง<br/><i>haversine_m()</i> หน่วยเมตร"]
    T4 --> E["routing_edges<br/>867 เส้น · cost = distance_m"]

    U["units.geojson<br/>รูปหลายเหลี่ยมของร้าน"] --> V["หาจุดหน้าร้าน<br/>กึ่งกลางด้านที่ติดทางเดิน"]
    N --> V
    V --> W{"สแนปเข้ากราฟได้ไหม"}
    W -->|"ได้"| X["inside_node_id<br/>ร้านนำทางได้"]
    W -->|"ไม่ได้ / ผิดตำแหน่ง"| Y["แก้มือใน manual_route_fixes<br/>บันทึกไว้ใน route_qa_log.md"]
    Y --> V
    X --> Z["ตรวจ: 100 ร้านที่ตู้เก็บไว้<br/>อยู่บน component หลักครบทุกร้าน"]
```

**ตัวเลขที่ตรวจแล้ว** — กราฟมี 52 component แต่ 51 อันเป็น node เดี่ยวที่ไม่มีเส้นต่อ
component หลักถือ 781 node (94%) และร้านทั้ง 100 ร้านที่ตู้เปิดให้ค้นหาอยู่บน component หลักครบ
node เดี่ยวที่เหลือไม่มีร้านผูกอยู่

---

## 4. หนึ่งคำถามของลูกค้า ตั้งแต่ต้นจนจบ

จุดสำคัญของสถาปัตยกรรมนี้: **ชั้นที่ตัดสินใจเป็นโค้ดที่คาดเดาได้ ไม่ใช่ LLM**
LLM เข้ามาทีหลังและทำหน้าที่เดียวคือเรียบเรียงข้อเท็จจริงที่ได้มาแล้วให้เป็นประโยค

```mermaid
flowchart TB
    subgraph IN["① รับเข้า"]
        MIC["ไมโครโฟน · webm"]
        TXT["พิมพ์"]
    end
    MIC --> STT["faster-whisper large-v3-turbo<br/>CUDA int8_float16 · ในโพรเซส<br/><i>POST /api/stt</i>"]
    STT --> LANG
    TXT --> LANG

    subgraph UND["② ทำความเข้าใจ"]
        LANG["<i>detect_language()</i><br/>อักษรไทยชนะ · คำใบ้อังกฤษ<br/>ชื่อร้านเปล่าใช้ภาษาของหน้าจอ"]
        SEG["pythainlp newmm ตัดคำไทย<br/><b>ก่อน</b> normalize<br/>(normalize ตัดสระ จะพังพจนานุกรม)"]
        LANG --> SEG
    end

    SEG --> INTENT["<i>classify_intent()</i><br/>เทียบรายการคำจาก config"]

    subgraph DEC["③ ตัดสินใจ — ชั้นที่คาดเดาได้ 100%"]
        INTENT --> R1["route / tenant_info<br/>→ Dijkstra"]
        INTENT --> R2["search / recommendation<br/>→ ค้นแบบผสม"]
        INTENT --> R3["promotion / festival / activity<br/>venue_info → ดึงจาก DB"]
        INTENT --> R4["greeting / thanks / capabilities<br/>→ คำตอบสำเร็จรูป"]
        GATE{"คะแนนสูงสุด<br/>≥ MIN_ASK_SCORE 3.0 ?"}
        R2 --> GATE
        GATE -->|"ไม่"| NO["ปฏิเสธอย่างสุภาพ<br/>ไม่เดา"]
        SESS[("SessionStore<br/>ถามต่อเนื่อง · ลำดับที่ · TTL 30 นาที")]
        SESS -.-> INTENT
    end

    R1 --> PAY["tool_payload<br/>ข้อเท็จจริงที่เป็น JSON"]
    GATE -->|"ใช่"| PAY
    R3 --> PAY
    R4 --> LOCK["คำตอบล็อก — ข้าม LLM<br/>13–23 ms"]

    subgraph PHR["④ เรียบเรียง"]
        CACHE{"แคชคำตอบ<br/>intent+entity+lang+model+data_version"}
        PAY --> CACHE
        CACHE -->|"เจอ"| OUTT
        CACHE -->|"ไม่เจอ"| LLM["Ollama qwen3:4b-instruct<br/>ได้ JSON แล้วเรียบเรียงเท่านั้น<br/><i>/no_think</i> + <i>sanitize_answer()</i>"]
        LLM --> OUTT["answer_text"]
    end
    LOCK --> OUTT
    NO --> OUTT

    subgraph OUT["⑤ พูดและแสดง"]
        OUTT --> TTS["เลือกเสียงตามภาษาที่ตรวจได้<br/>th → F5-TTS-THAI · en → Kokoro<br/>+ แคชบนดิสก์ + คิวรายประโยค"]
        OUTT --> ACT["ฟิลด์ <b>action</b><br/>show_route · show_units<br/>show_detail · null"]
        ACT --> SCREEN["เปลี่ยนหน้าจอตู้"]
    end

    LLMDOWN["Ollama ล่ม"] -.->|"ยังตอบได้ด้วยชั้นที่คาดเดาได้"| OUTT
```

**งบเวลาที่วัดจริง (อุ่นเครื่องแล้ว)**

| เส้นทาง | เวลา |
| --- | --- |
| คำตอบสำเร็จรูป/ล็อก (พิมพ์) | 13–23 ms |
| คำตอบที่ LLM เรียบเรียง | 0.7–1.2 s |
| STT ประโยคสั้น | ~0.9 s |
| TTS โดนแคช | 0.01–0.03 s |
| เสียงเข้า-เสียงออก เส้นทางสำเร็จรูป | ~0.95 s |
| **หาเส้นทาง Dijkstra** | **0.22 ms** |

---

## 5. ลำดับเวลาของการถามด้วยเสียง

```mermaid
sequenceDiagram
    actor V as ลูกค้า
    participant UI as ตู้ Vue 3
    participant API as Kiosk API 8765
    participant W as faster-whisper
    participant DB as ContentDB
    participant O as Ollama 11434
    participant T as F5-TTS 8000

    V->>UI: กดปุ่มไมค์แล้วพูด
    UI->>API: POST /api/stt (webm)
    API->>W: transcribe(language=auto)
    W-->>API: ข้อความ + ภาษาที่ตรวจได้
    API-->>UI: transcript

    UI->>API: POST /api/ask (text, session_id)
    API->>API: detect_language + ตัดคำไทย
    API->>API: classify_intent
    API->>DB: ดึงร้าน / โปรโมชั่น / สินค้า

    alt เป็นคำถามเชิงความหมาย
        API->>O: embed(query) ด้วย bge-m3
        O-->>API: เวกเตอร์ 1024 มิติ
        API->>API: cosine กับดัชนีร้าน
    end

    API->>API: ให้คะแนนผสม + ด่านความมั่นใจ
    API->>API: Dijkstra ถ้าต้องนำทาง

    alt แคชคำตอบเจอ
        API->>DB: cache_get
        DB-->>API: คำตอบเดิม
    else ต้องเรียบเรียงใหม่
        API->>O: chat(system, tool_payload JSON)
        O-->>API: ประโยคที่เรียบเรียงแล้ว
        API->>DB: cache_put
    end

    API-->>UI: answer_text + places + route + action
    UI->>UI: วาดเส้นทางบนแผนที่ 3 มิติ

    Note over UI: ตัดคำตอบตรง ครับ / ค่ะ / . ! ?
    loop ทีละประโยค
        UI->>API: POST /api/tts (ประโยค i)
        API->>T: synthesize (ถ้าไม่โดนแคช)
        T-->>API: wav
        API-->>UI: เสียง
        UI->>API: POST /api/tts (ประโยค i+1) — ยิงล่วงหน้า
        UI-->>V: เล่นประโยค i + เผยข้อความตามเสียง
    end
    Note over UI,T: ประโยคถัดไปถูกสังเคราะห์ระหว่างที่ประโยคปัจจุบันกำลังเล่น<br/>ผู้ฟังจึงรอแค่ประโยคแรก ไม่ใช่ทั้งคำตอบ

    API->>DB: log_ask_turn (analytics)
```

---

## 6. การจำแนกเจตนา (intent)

ลำดับสำคัญมาก และแต่ละลำดับมีเหตุผลของตัวเอง — ดูคอมเมนต์ใน
`scripts/grand_quartier_kiosk_api.py` ที่ `classify_intent()`

```mermaid
flowchart TB
    Q["ข้อความที่ normalize แล้ว"] --> V{"เป็นคำถามระดับห้าง?<br/>เวลาเปิด · ที่จอดรถ · ไวไฟ"}
    V -->|"ใช่"| VI["venue_info"]
    V -->|"ไม่"| F{"มีคำว่าเทศกาล?"}
    F -->|"ใช่"| FE["festival"]
    F -->|"ไม่"| P{"มีคำว่าโปรโมชั่น/ลดราคา?"}
    P -->|"ใช่"| PR["promotion"]
    P -->|"ไม่"| A{"มีคำว่ากิจกรรม/เวิร์กช็อป?"}
    A -->|"ใช่"| AC["activity"]
    A -->|"ไม่"| PD{"มีคำบอกสินค้า?"}
    PD -->|"ใช่"| PO["product"]
    PD -->|"ไม่"| G2{"route · tenant_info<br/>recommendation · facility"}
    G2 -->|"ตรงคำใดคำหนึ่ง"| G2R["เจตนานั้น"]
    G2 -->|"ไม่ตรง"| LP{"รูปประโยคเหมือนถามหาสินค้า?"}
    LP -->|"ใช่"| PO
    LP -->|"ไม่"| CV{"ทักทาย · ขอบคุณ<br/>ถามความสามารถ · แจ้งปัญหา"}
    CV -->|"ใช่"| CVR["เจตนาสนทนา"]
    CV -->|"ไม่"| SE["search — ค่าตั้งต้น"]

    SE --> UND{"LLM เปิดอยู่ไหม"}
    UND -->|"เปิด"| U2["<i>llm.understand()</i><br/>เขียนคำค้นใหม่ + แก้เจตนาได้<br/><b>ยิงเฉพาะตอนกฎคำทั้งหมดพลาด</b>"]
    UND -->|"ปิด"| SE2["ค้นด้วยคำเดิม"]
```

**เหตุผลของลำดับ**
- `venue_info` มาก่อนทุกอย่าง เพราะ "ห้างเปิดกี่โมง" มีคำระดับร้านอยู่ในประโยค แต่ถามถึงตัวห้าง
- `festival` ก่อน `promotion` เพราะ "เทศกาลลดราคากลางปี" มีคำว่าลดราคาแต่เป็นคำถามเรื่องเทศกาล
- `recommendation` ก่อน `product` เพราะ "ซื้อของขวัญให้ลูกสาวได้ที่ไหน" ถามหาร้าน ไม่ได้ถามหาสินค้าชื่อ "ของขวัญ"
- เจตนาสนทนามาท้ายสุด เพื่อให้ "สวัสดีครับ พาไป Sephora" ยังนำทางได้

---

## 7. RAG และการค้นหาแบบผสม

`search_poi()` ไม่ได้ใช้เวกเตอร์อย่างเดียว และไม่ได้ใช้คีย์เวิร์ดอย่างเดียว
คะแนนสุดท้ายมาจากหลายสัญญาณ โดยสัญญาณจากชื่อจริงมีน้ำหนักสูงกว่าความหมายใกล้เคียงเสมอ

```mermaid
flowchart TB
    Q["คำถามของลูกค้า"] --> EXP["<i>expand_query()</i><br/>เติมคำพ้องจาก config<br/>ตัดคำซ้ำ"]
    Q --> UT["<i>understood_tokens()</i><br/>คำที่ระบบเข้าใจอยู่แล้ว"]
    EXP --> TOK["tokenize + ตัดคำไทย"]

    Q --> EMB["<i>llm.embed()</i> bge-m3"]
    EMB --> VEC{"มีดัชนีเวกเตอร์ไหม"}
    VEC -->|"pgvector"| PGV["<i>search_similar_tenants()</i><br/>SQL ORDER BY เวกเตอร์"]
    VEC -->|"ไฟล์ .npy"| NPY["numpy matmul<br/>เวกเตอร์ normalize แล้ว = cosine"]
    VEC -->|"ไม่มี"| NONE["ไม่มีสัญญาณความหมาย<br/><b>ไม่ใช่ error</b>"]

    TOK --> LOOP["วนทุกสถานที่"]
    PGV --> LOOP
    NPY --> LOOP
    NONE --> LOOP

    subgraph SC["องค์ประกอบคะแนนของแต่ละสถานที่"]
        direction TB
        S1["ชื่อ/ชื่อเรียกอื่น ตรงเป๊ะ&nbsp;&nbsp;<b>+8.0</b>"]
        S2["ทั้งประโยคอยู่ในข้อความร้าน&nbsp;&nbsp;<b>+5.0</b>"]
        S3["คำตรงในชื่อร้าน +4.0 · ในข้อความอื่น +2.0<br/>คล้าย ≥0.86 → +3.4 · ≥0.76 → +1.8<br/><i>Levenshtein</i>"]
        S4["หมวดหมู่ตรง&nbsp;&nbsp;<b>+3.0</b>"]
        S5["cosine ≥ 0.40&nbsp;&nbsp;<b>× 6.0</b>"]
        S6["นำทางได้ +0.5 · ชื่อว่า Unnamed −1.0"]
    end
    LOOP --> SC

    S3 --> COV["<b>ปรับตามสัดส่วนที่ตอบได้จริง</b><br/>token_score × (0.25 + 0.75 × ครอบคลุม)<br/>ถ่วงด้วยความจำเพาะของคำ (IDF)"]
    COV --> SUM["รวมคะแนน"]
    S1 --> SUM
    S2 --> SUM
    S4 --> SUM
    S5 --> SUM
    S6 --> SUM
    SUM --> SORT["เรียงจากมากไปน้อย · ตัดที่ limit"]
    SORT --> GATE{"≥ MIN_ASK_SCORE 3.0 ?"}
    GATE -->|"ใช่"| ANS["ตอบ"]
    GATE -->|"ไม่"| REF["ปฏิเสธอย่างสุภาพ"]
```

**ทำไมต้องมีการปรับตามสัดส่วนที่ตอบได้** — ก่อนหน้านี้ การตรงหนึ่งคำจาก "fresh lobster"
ได้คะแนนเท่ากับการตรงทั้งวลี ร้านทำผมชื่อ **Fresh Cut Salon** จึงกลายเป็นคำตอบของคำถามเรื่องอาหารทะเล
ตอนนี้คะแนนคีย์เวิร์ดถูกคูณด้วยสัดส่วนของคำถามที่ร้านนั้นตอบได้จริง ถ่วงด้วยความจำเพาะของคำ
คำว่า "lobster" จึงมีน้ำหนักมากกว่า "fresh" มาก

**ค่าคงที่** — `MIN_ASK_SCORE = 3.0` · `COVERAGE_FLOOR = 0.25` · `SEMANTIC_MIN_COSINE = 0.40` ·
`SEMANTIC_WEIGHT = 6.0` · `SEMANTIC_TOP_K = 32` · `GENERIC_TOKEN_DF_RATIO = 0.25`

---

## 8. การสร้างดัชนี embedding ออฟไลน์

```mermaid
flowchart LR
    D["mock_venue_directory.json"] --> C["<i>semantic_card()</i><br/>ชื่อ EN + TH · หมวด · หมวดย่อย<br/>คำบรรยาย TH/EN · แท็ก · คำค้น"]
    C --> O["Ollama <i>bge-m3</i><br/>POST /api/embeddings"]
    O --> N["normalize ให้ยาว 1 หน่วย<br/>(cosine กลายเป็น dot product)"]
    N --> M["tenant_embeddings.npy<br/>เมทริกซ์ float32"]
    N --> I["tenant_embeddings_ids.json"]
    N --> PG[("tenant_embeddings<br/>คอลัมน์ vector ใน pgvector")]
    M -.->|"ทางสำรองเมื่อไม่มี Postgres"| RT["รันไทม์"]
    PG -.->|"ทางหลักเมื่อมี pgvector"| RT
```

**ข้อจำกัดที่ยังแก้ไม่ได้** — ตัวโมเดล embedding ยังต้องรันในเครื่อง เพราะดัชนีที่สร้างด้วย
bge-m3 จะเทียบกับเวกเตอร์จากโมเดลอื่นไม่ได้ ถ้าเปลี่ยนโมเดลต้องสร้างดัชนีใหม่ทั้งหมด
รายละเอียดใน [PLUGGABLE_ARCHITECTURE.md](PLUGGABLE_ARCHITECTURE.md) หัวข้อ 3

---

## 9. ชั้น LLM และแคชคำตอบ

LLM **ไม่ได้** ตัดสินใจว่าจะตอบอะไร มันได้รับข้อเท็จจริงมาแล้วในรูป JSON
และมีหน้าที่เดียวคือทำให้อ่านลื่น ความถูกต้องจึงตรวจได้ด้วยโปรแกรม

```mermaid
flowchart TB
    R["ผลลัพธ์จากชั้นที่คาดเดาได้<br/>tool_payload = ข้อเท็จจริง JSON"] --> L1{"answer ถูกล็อกไว้?<br/>หรือ LLM ปิดอยู่?<br/>หรือไม่มี payload?"}
    L1 -->|"ใช่ข้อใดข้อหนึ่ง"| SKIP["ส่งคำตอบจากชั้นที่คาดเดาได้ตรง ๆ<br/><b>llm_used = false</b>"]
    L1 -->|"ไม่"| L2{"บทสนทนานี้มีเทิร์นก่อนหน้าไหม"}
    L2 -->|"มี — เป็นคำถามต่อเนื่อง"| CALL
    L2 -->|"ไม่มี — คำถามเดี่ยว"| KEY["สร้าง cache_key<br/>intent | entity | language | <b>model</b> | data_version"]
    KEY --> HIT{"<i>cache_get()</i>"}
    HIT -->|"เจอ"| SERVE["ใช้คำตอบเดิม<br/><b>ข้าม Ollama ทั้งหมด</b>"]
    HIT -->|"ไม่เจอ"| CALL["<i>llm.chat()</i><br/>system prompt TH หรือ EN<br/>+ ประวัติบทสนทนา<br/>+ <i>build_grounded_user_text()</i>"]
    CALL --> OK{"ได้คำตอบไหม"}
    OK -->|"ไม่ได้ / timeout"| SKIP
    OK -->|"ได้"| SAN["<i>sanitize_answer()</i><br/>ตัด think tag · ตัดสิ่งที่ไม่ได้ขอ"]
    SAN --> PUT["<i>cache_put()</i> ถ้ามี cache_key"]
    PUT --> DONE["<b>llm_used = true</b>"]
    SERVE --> DONE
```

**สองกับดักที่ออกแบบเผื่อไว้**
- ชื่อโมเดลอยู่ในคีย์แคช ถ้าไม่ใส่ พอสลับโมเดลจะยังได้คำตอบของโมเดลเดิมจนกว่าข้อมูลจะเปลี่ยน
  ซึ่งทำให้การเทียบ A/B ระหว่างสองโมเดลไม่มีความหมายเลย และในการใช้งานจริงจะเหมือนสลับโมเดลแล้วไม่มีอะไรเกิดขึ้น
- แคชใช้เฉพาะคำถามที่ไม่มีบริบทก่อนหน้า คำถามต่อเนื่องจึงไม่มีทางได้คำตอบเก่าที่ไม่รู้บริบท
  ซึ่งบังเอิญเป็นเคสส่วนใหญ่ของตู้อยู่แล้ว — ลูกค้าคนใหม่เดินมาถามคำถามเดี่ยว ๆ

---

## 10. การหาเส้นทางและคำบอกทางทีละก้าว

```mermaid
flowchart TB
    A["ต้นทาง place_id"] --> B{"ทั้งสองฝั่งมี node_id<br/>และอยู่ในกราฟไหม"}
    A2["ปลายทาง place_id"] --> B
    B -->|"ไม่มี"| NR["status = not_routable<br/>ค้นเจอแต่ยังไม่ต่อเข้ากราฟ"]
    B -->|"มี"| D["<i>_shortest_path()</i><br/><b>Dijkstra</b> ด้วย heapq<br/>cost = ระยะเดินจริงเป็นเมตร"]
    D --> E{"ถึงปลายทางไหม"}
    E -->|"ไม่ถึง"| NP["status = no_path"]
    E -->|"ถึง"| F["ย้อนรอย previous<br/>ได้ลำดับ node + edge"]
    F --> G["ต่อ geometry ของแต่ละ edge<br/>กลับทิศถ้าเก็บสวนทาง"]
    G --> H["<i>flatten_route_points()</i><br/>ยุบจุดที่ห่างกันน้อยกว่า 2 เมตร"]
    H --> I["<i>detect_turns()</i><br/>มุมเบี่ยงเกิน 30 องศา = เลี้ยว"]
    I --> J["<i>merge_turns()</i><br/>รวมเลี้ยวติดกันเป็นก้าวเดียว"]
    J --> K["<i>nearest_landmark()</i><br/>หาร้านที่อยู่ใกล้จุดเลี้ยว ≤ 18 เมตร"]
    K --> L["<i>turn_by_turn_steps()</i><br/>ประโยคบอกทาง TH หรือ EN"]
    L --> M["route JSON<br/>nodes · edge_ids · distance_m<br/>duration · line_groups · steps"]
    M --> N["แผนที่ 3 มิติวาดเส้น"]
    M --> O["QR ส่งต่อไปมือถือ"]
```

**ทำไมเป็น Dijkstra ไม่ใช่ A\*** — วัดบนกราฟจริงแล้ว: A\* ที่ใช้ heuristic แบบพื้นราบ
เปิดดู node น้อยลง 60% และเร็วขึ้น 45% แต่แปลว่าประหยัดได้ **0.101 มิลลิวินาทีต่อครั้ง**
ซึ่งเทียบไม่ได้เลยกับ STT/LLM/TTS ที่กินเวลาเป็นวินาที

และมีเหตุผลทางสถาปัตยกรรมที่หนักกว่านั้น: A\* ถูกต้องก็ต่อเมื่อค่าประมาณไม่เกินต้นทุนจริงเสมอ
ตอนนี้ปลอดภัยเพราะทั้งสองฝั่งเป็นเมตร แต่ edge มีฟิลด์ `from_level`/`to_level` อยู่แล้ว
เมื่อเพิ่มการนำทางข้ามชั้นและใส่ต้นทุนที่ไม่ใช่เมตร (เวลารอลิฟต์ ค่าปรับการเปลี่ยนชั้น
น้ำหนักสำหรับผู้ใช้รถเข็น) เงื่อนไขนั้นพัง และ A\* จะคืนเส้นทางที่ไม่สั้นที่สุด **โดยไม่มี error**
Dijkstra ไม่สนว่าต้นทุนมีหน่วยอะไร

> เชิงอรรถ: ถ้าเขียน A\* แบบตรงไปตรงมาด้วย haversine จะ **ช้ากว่า** Dijkstra 69%
> เพราะการเรียกฟังก์ชันตรีโกณสี่ครั้งต่อการคลาย edge หนึ่งเส้น แพงกว่าที่ประหยัดได้

---

## 11. โครงสร้างฐานข้อมูล (ER diagram)

```mermaid
erDiagram
    TENANTS ||--o{ PROMOTIONS : "มีโปรโมชั่น"
    TENANTS ||--o{ PRODUCTS : "ขายสินค้า"
    TENANTS ||--o{ EVENTS : "จัดกิจกรรม (nullable)"
    TENANTS ||--o| TENANT_EMBEDDINGS : "มีเวกเตอร์"
    SESSIONS ||--o{ ANALYTICS_EVENTS : "บันทึกเทิร์น"

    TENANTS {
        TEXT unit_id PK
        TEXT display_name
        TEXT name_th
        TEXT name_en
        TEXT category
        TEXT floor
        TEXT opening_hours
        TEXT aliases_th_json
        TEXT search_keywords_json
        INTEGER route_enabled
        INTEGER thai_chuay_thai
        TEXT updated_at
    }
    PROMOTIONS {
        INTEGER id PK
        TEXT unit_id FK
        TEXT text_th
        TEXT text_en
        TEXT starts_at
        TEXT ends_at
    }
    EVENTS {
        INTEGER id PK
        TEXT unit_id FK
        TEXT event_type "activity หรือ festival"
        TEXT name_th
        TEXT name_en
        TEXT starts_at
        TEXT ends_at
        TEXT recurrence_rule
    }
    PRODUCTS {
        TEXT product_id PK
        TEXT unit_id FK
        TEXT name_th
        TEXT name_en
        REAL price_thb "0 = สอบถามราคา"
        TEXT search_terms_json
        INTEGER featured
    }
    VENUE_INFO {
        TEXT topic PK
        TEXT answer_th
        TEXT answer_en
    }
    ANSWER_CACHE {
        TEXT cache_key PK
        TEXT answer_text
        TEXT data_version
        TEXT created_at
    }
    SESSIONS {
        TEXT session_id PK
        TEXT turns_json
        TEXT last_place_ids_json
        REAL updated_at "epoch seconds"
    }
    ANALYTICS_EVENTS {
        INTEGER id PK
        TEXT ts
        TEXT session_id
        TEXT payload_json
    }
    TENANT_EMBEDDINGS {
        TEXT unit_id PK
        VECTOR embedding "1024 มิติ · pgvector เท่านั้น"
    }
```

**เหตุผลของการออกแบบบางจุด**
- `products` แยกเป็นตารางไม่ใช่คอลัมน์ JSON เพราะสินค้าคือสิ่งที่ลูกค้าใช้ **ค้นหา** ร้าน
  "ซื้อรองเท้าฟุตบอลที่ไหน" ต้องเดินทางจากสินค้าไปหาร้าน ซึ่งต้องเป็นแถวจริงเพื่อ query และเพื่อ embed ทีหลัง
- `event_type` แยก `activity` (เวิร์กช็อปสองชั่วโมง) จาก `festival` (สงกรานต์ ตลาดคริสต์มาสสิบวัน)
  เพราะ "มีเทศกาลอะไรบ้าง" กับ "วันนี้มีอะไร" เป็นคนละคำถาม ถ้าไม่มีคอลัมน์นี้ทั้งคู่ต้องคืนรายการเดียวกัน
- `sessions.updated_at` เป็น epoch seconds (REAL) ไม่ใช่สตริงเวลา เพื่อให้เลขคณิต TTL เดิมย้ายมาได้ทั้งดุ้น
- `thai_chuay_thai` อยู่ที่ร้านไม่ใช่ที่สินค้า เพราะร้านเป็นฝ่ายเข้าร่วมโครงการ ไม่ใช่เมนูรายจาน
- `answer_cache` ไม่ต้องมีกลไกล้างแคช เพราะ `data_version` อยู่ในคีย์อยู่แล้ว
  แถวเก่าจึงเข้าไม่ถึงโดยอัตโนมัติเมื่อข้อมูลเปลี่ยน

---

## 12. ฐานข้อมูลสองแบ็กเอนด์

ชุด SQL ชุดเดียว สองภาษาถิ่น เลือกด้วยตัวแปรสภาพแวดล้อมตัวเดียว

```mermaid
flowchart TB
    APP["โค้ดเรียก <i>ContentDB</i><br/>เมธอดเดียวกันทั้งหมด"] --> SW{"<i>MUKUJO_KIOSK_DATABASE_URL</i><br/>ตั้งค่าไว้ไหม"}
    SW -->|"ไม่"| SQ["<b>_SqliteBackend</b><br/>ไฟล์เดียว ไม่ต้องติดตั้งอะไร<br/><i>MUKUJO_KIOSK_DB_PATH</i>"]
    SW -->|"ใช่"| PG["<b>_PostgresBackend</b><br/>psycopg 3<br/><i>_translate()</i> แปลง ? เป็น %s"]
    SQ --> V1["ค้นความหมายจาก<br/>tenant_embeddings.npy"]
    PG --> V2{"pgvector พร้อมไหม"}
    V2 -->|"พร้อม"| V3["ค้นความหมายด้วย SQL<br/><i>search_similar_tenants()</i>"]
    V2 -->|"ไม่พร้อม"| V1
    V1 --> OUT["cosine สเกลเดียวกัน<br/>ค่าคงที่ไม่ต้องปรับ"]
    V3 --> OUT
```

**สี่ปัญหาการย้ายฐานข้อมูลที่เจอตอนพอร์ต** (บันทึกไว้ใน [PLUGGABLE_ARCHITECTURE.md](PLUGGABLE_ARCHITECTURE.md) หัวข้อ 2)
สรุปสั้น: placeholder คนละแบบ, `AUTOINCREMENT` ไม่มีใน Postgres, `datetime('now')` ไม่ใช่ฟังก์ชันมาตรฐาน,
และ `_add_missing_columns()` ต้องมีเพราะ `CREATE TABLE IF NOT EXISTS` ไม่เพิ่มคอลัมน์ให้ตารางที่มีอยู่แล้ว

---

## 13. ชั้นที่สลับได้ (pluggable providers)

ทุกชั้นที่พึ่งพาโมเดลถูกซ่อนหลังอินเทอร์เฟซเดียวกัน โค้ดที่เรียกใช้ **ไม่มีที่ไหนแตกกิ่งตามผู้ให้บริการ**

```mermaid
flowchart LR
    subgraph LLMP["LLM · <i>make_llm_client()</i>"]
        direction TB
        LP{"MUKUJO_KIOSK_LLM_PROVIDER"}
        LP -->|"ollama (ค่าตั้งต้น)"| LO["OllamaClient<br/>qwen3:4b-instruct<br/>ในเครื่อง ต้องมี GPU"]
        LP -->|"openrouter / cloud"| LR2["OpenRouterClient<br/>สืบทอดอินเทอร์เฟซเดียวกัน<br/>ไม่ต้องมี GPU"]
    end

    subgraph STTP["STT · <i>make_stt_client()</i>"]
        direction TB
        SP{"MUKUJO_KIOSK_STT_PROVIDER"}
        SP -->|"local (ค่าตั้งต้น)"| SL["WhisperSTT<br/>faster-whisper large-v3-turbo<br/>CUDA int8_float16"]
        SP -->|"cloud"| SC["OpenRouterSTT<br/>gpt-audio-mini"]
    end

    subgraph TTSP["TTS · เลือกตามภาษาของคำตอบ"]
        direction TB
        TP{"ภาษาที่ตรวจได้"}
        TP -->|"th"| TF["F5TTSClient<br/>พร็อกซีไป :8000"]
        TP -->|"en"| TK["KokoroTTS<br/>ONNX บน CPU · ไม่กิน VRAM"]
    end

    subgraph DBP["ฐานข้อมูล"]
        direction TB
        DP{"MUKUJO_KIOSK_DATABASE_URL"}
        DP -->|"ไม่ตั้ง"| DS["SQLite"]
        DP -->|"ตั้ง"| DPG["PostgreSQL + pgvector"]
    end
```

| ชั้น | สวิตช์ | ตัวเลือก |
| --- | --- | --- |
| LLM | `MUKUJO_KIOSK_LLM_PROVIDER` | `ollama` · `openrouter` |
| STT | `MUKUJO_KIOSK_STT_PROVIDER` | `local` · `cloud` |
| ฐานข้อมูล | `MUKUJO_KIOSK_DATABASE_URL` | SQLite (ไม่ตั้ง) · PostgreSQL |
| เปิด/ปิดรายชั้น | `MUKUJO_KIOSK_USE_STT` · `USE_TTS` · `USE_OLLAMA` · `USE_EMBEDDINGS` | `0` / `1` |
| URL มือถือ | `MUKUJO_KIOSK_PUBLIC_BASE_URL` | ที่อยู่บน LAN สำหรับ QR |

**ชั้นเดียวที่ยังย้ายขึ้นคลาวด์ไม่ได้คือเสียงพูดภาษาไทย** — วัดแล้วว่า audio LLM
ตอบคำถามแทนที่จะอ่านข้อความตามที่สั่ง ใน 30% ของประโยคที่ตู้ต้องพูด F5-TTS-THAI
จึงยังเป็นตัวเลือก และเป็นตัวเลือกที่ฟรีและรันในเครื่องได้ ซึ่งเหมาะกับ POC

---

## 14. เสียงพูดออก (TTS) และการกำหนดเส้นทางเสียง

```mermaid
flowchart TB
    A["answer_text"] --> B["ตัดเป็นประโยค<br/>ฝั่งหน้าเว็บ"]
    B --> C["คิวเสียงแบบดึงล่วงหน้า"]
    C --> D["POST /api/tts<br/>text + language"]
    D --> E["<i>normalize_spoken_times()</i><br/>10:00-22:00 → สิบโมงถึงสี่ทุ่ม<br/>กันไม่ให้อ่านตัวเลขทีละหลัก"]
    E --> F{"ภาษา"}
    F -->|"th"| G{"แคชบนดิสก์เจอไหม<br/>คีย์ = เสียง + ความเร็ว + ข้อความ"}
    F -->|"en"| H{"แคชบนดิสก์เจอไหม"}
    G -->|"เจอ"| OUT["wav กลับไปเล่น<br/>0.01–0.03 s"]
    H -->|"เจอ"| OUT
    G -->|"ไม่เจอ"| I["F5-TTS-THAI :8000<br/>ref audio + ref text<br/>speed 0.9"]
    H -->|"ไม่เจอ"| J["Kokoro-82M ONNX<br/>เสียง am_michael · CPU"]
    I --> K["เก็บลงแคช<br/>เก็บสูงสุด 500 ไฟล์"]
    J --> K
    K --> OUT
    I -.->|"บริการล่ม"| FAIL["ส่งข้อความอย่างเดียว<br/>หน้าจอยังใช้ได้"]
```

---

## 15. การส่งต่อไปมือถือด้วย QR

ทำงานเฉพาะเมื่อมือถืออยู่บนเครือข่ายเดียวกับตู้ — **ตั้งใจให้ไม่เปิดออกอินเทอร์เน็ต**

```mermaid
sequenceDiagram
    actor V as ลูกค้า
    participant K as ตู้
    participant API as Kiosk API
    participant P as มือถือลูกค้า

    K->>API: GET /api/qrcode?from=...&to=...&lang=th
    API->>API: detect_lan_ip()<br/>เปิด UDP socket ไปหา IP สาธารณะ<br/>โดยไม่ส่งแพ็กเก็ต เพื่อให้ OS เลือก interface
    Note over API: หรือใช้ MUKUJO_KIOSK_PUBLIC_BASE_URL ถ้าตั้งไว้
    API->>API: สร้าง URL mobile-route.html?from&to&lang
    API-->>K: รูป QR (PNG)
    K-->>V: แสดง QR ข้างการ์ดร้าน

    V->>P: สแกน
    P->>API: GET /webapp/mobile-route.html?from&to&lang
    API-->>P: หน้าเว็บ + map module ตัวเดียวกับตู้
    P->>API: POST /api/route
    API-->>P: เส้นทางเดิม + ขั้นตอนเดินทีละก้าว
    P-->>V: เดินตามได้จากในมือ ตู้ว่างให้คนถัดไป
```

**กับดักที่เคยเจอจริง** — ถ้ารันเซิร์ฟเวอร์ผูกกับ `127.0.0.1` มือถือจะเข้าไม่ถึงแม้อยู่ LAN เดียวกัน
ต้องผูกกับ `0.0.0.0` และพารามิเตอร์ต้องครบทั้ง `from` `to` `lang` ไม่งั้นหน้ามือถือขึ้น "ลิงก์ไม่สมบูรณ์"

---

## 16. สถานะของบทสนทนา (session)

```mermaid
stateDiagram-v2
    direction LR
    Idle: ว่าง
    Ctx: มีบริบท
    Ord: อ้างลำดับ

    [*] --> Idle
    Idle --> Ctx: คำถามแรก
    Ctx --> Ctx: ถามต่อ
    Ctx --> Ord: ระบุลำดับที่
    Ord --> Ctx: คืน place_id
    Ctx --> Idle: หมดเวลา 30 นาที
    Idle --> [*]
```

| สถานะ / การเปลี่ยน | เกิดอะไรขึ้นจริง |
| --- | --- |
| ว่าง | ไม่มี `session_id` หรือถูกล้างไปแล้ว |
| คำถามแรก | สร้างแถวใหม่ เก็บ `turns_json` + `last_place_ids_json` |
| ถามต่อ | ต่อท้ายประวัติ แล้วส่งประวัติทั้งก้อนเข้า LLM |
| ระบุลำดับที่ | "ร้านที่สอง" / "อันแรก" — `resolve_ordinal_index()` |
| คืน `place_id` | หยิบจาก `last_place_ids` ของเทิร์นก่อนหน้า |
| หมดเวลา | `SESSION_TTL_S = 30 * 60` · เก็บกวาดด้วย `_prune()` |

> **กฎที่ผูกกับสถานะนี้** — ตราบใดที่ยังอยู่ในสถานะ "มีบริบท" ห้ามใช้แคชคำตอบ
> คำถามต่อเนื่องต้องไปหา LLM จริงเสมอ เพราะคำตอบในแคชถูกสร้างตอนไม่มีบริบท

---

## 17. วิธีวัดผล (benchmark methodology)

จุดที่ทำให้ตัวเลขเชื่อได้: **รันทั้งชุดทดสอบโดยปิด LLM ก่อน** ถ้าข้อไหนไม่ผ่านตอนปิด
แปลว่าข้อสอบเสีย ไม่ใช่โมเดลเสีย ต้องแก้ข้อสอบก่อนถึงจะเริ่มให้คะแนนโมเดลได้

```mermaid
flowchart TB
    subgraph FLOOR["ขั้นที่ 0 — หาพื้นที่ต้องผ่านอยู่แล้ว"]
        F1["รันชุดทดสอบทั้งหมดโดย<b>ปิด LLM</b>"] --> F2{"ได้ 99%+ ไหม"}
        F2 -->|"ไม่"| F3["ข้อสอบเสีย — แก้ข้อสอบ<br/><b>ยังไม่ให้คะแนนโมเดลใด ๆ</b>"]
        F3 --> F1
        F2 -->|"ได้"| F4["พื้นยืนยันแล้ว"]
    end

    F4 --> LLMB
    F4 --> STTB
    F4 --> TTSB

    subgraph LLMB["LLM benchmark"]
        L1["200 สถานการณ์ แบ่ง 4 ระดับ<br/>ง่าย 60 ×1 · กลาง 60 ×2<br/>ยาก 50 ×3 · สุดโหด 30 ×4"]
        L2["ตรวจด้วยโปรแกรม<br/>เทียบกับ payload ที่เป็นข้อเท็จจริง"]
        L3["พิมพ์คะแนน<b>ทั้งแบบถ่วงและไม่ถ่วง</b><br/>เพื่อไม่ให้การถ่วงน้ำหนักบังผลลัพธ์"]
        L1 --> L2 --> L3
    end

    subgraph STTB["STT benchmark"]
        S1["365 คลิป · 4 ผู้พูด<br/>10 ประโยคแกนกลางที่ทุกคนอ่านเหมือนกัน"]
        S2["บักเก็ต: thai 44 · english 28<br/>code_switch 28 · fragment 20<br/>noisy 240 · legacy 5"]
        S3["<b>ไทยใช้ CER · อังกฤษใช้ WER</b><br/>ไทยไม่มีช่องว่าง ผิดตัวเดียวตัดคำใหม่ทั้งประโยค<br/>CER 0.06 กลายเป็น WER 0.75"]
        S4["ด่านสองภาษา: ภาษาที่ตรวจได้<br/>ต้องเลือกทั้งภาษาที่ตอบและเสียงที่ใช้<br/>เกณฑ์ผ่าน 95% เขียนไว้<b>ก่อน</b>วัด"]
        S1 --> S2 --> S3 --> S4
    end

    subgraph TTSB["TTS benchmark"]
        T1["สังเคราะห์ → ถอดกลับด้วย STT<br/>วัด CER รอบกลับ"]
        T2["หน่วงเวลาตอนอุ่นเครื่องแล้ว"]
        T3["คำเฉพาะของห้างรอดไหม"]
        T1 --> T2 --> T3
    end

    L3 --> REP["outputs/poster_charts/<br/>outputs/benchmark_images/<br/>AI_BENCHMARK_REPORT.md"]
    S4 --> REP
    T3 --> REP
```

**สิ่งที่ตั้งใจ *ไม่* ใช้ตัดสิน** — RTF (real-time factor) ของ STT ไม่ถูกใช้เลือกโมเดล
เพราะมันสลับผู้ชนะตามความยาวคลิป: large-v3-turbo ได้ 0.389 ที่คลิป 2 วินาที แต่ได้ 0.033 ที่ 30 วินาที
ค่า r² = 0.12 แปลว่าเวลาที่ใช้แทบไม่สัมพันธ์กับความยาวคลิปเลย ตัวเลขที่สลับผู้ชนะได้ตามอินพุต
ไม่ใช่เกณฑ์ตัดสิน

---

## 18. การทดสอบและด่านคุณภาพ

```mermaid
flowchart LR
    A["แก้โค้ด"] --> B["pytest<br/>tests/ · 178 ข้อ"]
    B --> C{"ผ่านทั้งหมด?"}
    C -->|"ไม่"| A
    C -->|"ผ่าน"| D["<i>validate_mock_directory.py</i><br/>unit_id ตรง · ร้านนำทางได้ · ฟิลด์ครบ"]
    D --> E["<i>benchmark_scenarios.py</i><br/>200 สถานการณ์"]
    E --> F["<i>make_poster_charts.py</i><br/>สร้างกราฟใหม่"]
    F --> G["<i>build_pitch_deck.py</i> · <i>build_process_deck.py</i><br/>สร้างสไลด์ใหม่"]

    subgraph T["ไฟล์ทดสอบ"]
        direction TB
        T1["test_kiosk_api.py"]
        T2["test_kiosk_agent_behavior.py"]
        T3["test_kiosk_concierge_upgrade.py"]
        T4["test_kiosk_database.py"]
        T5["test_kiosk_voice.py"]
        T6["test_kiosk_qr.py"]
        T7["test_kiosk_products_festivals.py"]
        T8["test_kiosk_followups.py"]
        T9["test_kiosk_analytics.py"]
    end
    B -.-> T
```

> **ช่องโหว่ที่รู้ตัวแล้ว** — เทสต์ทั้ง 178 ข้อยิงที่ `/api/ask` ทั้งหมด
> ช่องค้นหาบนหน้าแผนที่เรียก `/api/search` ตรง ซึ่ง**ไม่ผ่านด่านความมั่นใจ `MIN_ASK_SCORE`**
> ผลคือคำถาม `where can I buy fresh lobster?` ที่ `/api/ask` ปฏิเสธถูกต้อง
> แต่ที่ช่องค้นหายังคืน Fresh Cut Salon แก้ได้ด้วยการให้ `/api/search` ใช้ด่านเดียวกัน

---

## 19. การติดตั้งใช้งาน (Docker)

```mermaid
flowchart TB
    subgraph COMPOSE["docker-compose.yml"]
        direction TB
        PG["<b>postgres</b><br/>pgvector<br/>volume: pgdata"]
        API["<b>api</b><br/>FastAPI + webapp<br/>พอร์ต 8765"]
        OL["<b>ollama</b><br/>qwen3:4b-instruct + bge-m3<br/>volume: ollama"]
        API --> PG
        API --> OL
    end
    HOST["F5-TTS-THAI<br/>รันบนเครื่องโฮสต์ · venv แยก<br/><b>ไม่ได้อยู่ในคอนเทนเนอร์</b>"]
    API -.->|"พร็อกซี :8000"| HOST
    GPU["NVIDIA GPU<br/>whisper + qwen3 + F5-TTS<br/>รวมราว 6.25 GB VRAM"]
    OL -.-> GPU
    HOST -.-> GPU

    subgraph WAYS["สามวิธีรัน"]
        direction TB
        W1["1 · ทุกอย่างในเครื่อง ไม่มี Docker<br/>SQLite + Ollama + F5-TTS"]
        W2["2 · Docker compose<br/>Postgres + API + Ollama"]
        W3["3 · ไม่มี GPU<br/>ผู้ให้บริการคลาวด์สำหรับ LLM + STT<br/>เสียงไทยยังต้องมีเครื่อง"]
    end
```

**สองอย่างที่คอนเทนเนอร์เดาเองไม่ได้** — ที่อยู่ของ F5-TTS บนโฮสต์
และ IP บน LAN ที่จะฝังลงใน QR ทั้งสองต้องตั้งผ่านตัวแปรสภาพแวดล้อม

---

## 20. สิ่งที่ยังไม่เสร็จ

```mermaid
flowchart LR
    subgraph DONE["ทำเสร็จและวัดผลแล้ว"]
        direction TB
        D1["กราฟเส้นทาง + Dijkstra"]
        D2["ค้นหาแบบผสม + ด่านความมั่นใจ"]
        D3["สองภาษา TH/EN ครบสาย"]
        D4["STT 365 คลิป 4 ผู้พูด"]
        D5["LLM 200 สถานการณ์ 4 ระดับ"]
        D6["ฐานข้อมูล + RAG สลับแบ็กเอนด์ได้"]
        D7["ส่งต่อมือถือด้วย QR"]
    end
    subgraph OPEN["ยังเหลือ"]
        direction TB
        O1["<b>/api/search ไม่ผ่านด่านความมั่นใจ</b><br/>กระทบเดโมจังหวะ 4b"]
        O2["นำทางข้ามชั้น<br/>edge มีฟิลด์ level อยู่แล้ว ยังไม่ใช้"]
        O3["ชื่อเรียกไทยแบบทับศัพท์<br/>aliases_th"]
        O4["ตรวจภาษาจากคลิปสั้นด้วยชนิดอักษร"]
        O5["รัน cloud STT บนชุด 365 คลิป"]
        O6["ยังไม่เคยซ้อมเดโมสดจนจบสักครั้ง"]
    end
    DONE --> OPEN
```

---

## วิธีดูแลเอกสารนี้

| ถ้าแก้อะไร | ต้องอัปเดตแผนภาพไหน |
| --- | --- |
| `classify_intent()` หรือ `config/kiosk_language.json` | 6 |
| น้ำหนักคะแนนใน `search_poi()` | 7 |
| สคีมาใน `content_db.py` | 11, 12 |
| ตัวแปรสภาพแวดล้อมใหม่ | 13 |
| `_shortest_path()` หรือโครงสร้างกราฟ | 3, 10 |
| ชุดทดสอบหรือวิธีให้คะแนน | 17, 18 |
| `docker-compose.yml` | 19 |

## export เป็นรูปสำหรับสไลด์

```bash
python -X utf8 scripts/export_diagram_images.py                        # ทั้งสองเอกสาร 29 รูป
python -X utf8 scripts/export_diagram_images.py --doc process          # เฉพาะเอกสารนี้ 20 รูป
python -X utf8 scripts/export_diagram_images.py --doc process --only 7 11
python -X utf8 scripts/export_diagram_images.py --scale 3              # ละเอียดขึ้นสำหรับพิมพ์
```

ได้ทั้ง PNG (2 เท่า) และ SVG ตั้งชื่อตามหัวข้อ เช่น `07-rag-hybrid-search.png` ·
`11-database-er.svg` — SVG ขยายได้ไม่แตก เหมาะกับโปสเตอร์

| เอกสาร | `--doc` | โฟลเดอร์ปลายทาง |
| --- | --- | --- |
| DIAGRAMS.md (กระบวนการ) | `process` | `outputs/diagram_images/` |
| SOFTWARE_ARCHITECTURE.md (โครงสร้างโค้ด) | `architecture` | `outputs/architecture_images/` |

สคริปต์นี้ทำหน้าที่เป็นด่านตรวจไปในตัว: มันเรนเดอร์จริงแล้วอ่านข้อความในผลลัพธ์
ถ้าแท็กอย่าง `<br/>` หลุดออกมาเป็นตัวหนังสือ จะรายงานและคืนค่า exit code ไม่เป็นศูนย์
**รันหลังแก้เอกสารนี้ทุกครั้ง** เพราะแผนภาพที่พังในไฟล์ที่ commit ไปแล้ว
คนที่เจอเป็นคนแรกคือคนอ่าน

ครั้งแรกจะติดตั้ง `mermaid` ลง `outputs/.mermaid/` (ต้องมี Node) ครั้งต่อไปไม่ต้องโหลดใหม่
ถ้าไม่อยากติดตั้งอะไรเลย วางบล็อก Mermaid ลง [mermaid.live](https://mermaid.live)
แล้วกด Actions → PNG/SVG ก็ได้ผลเหมือนกัน
