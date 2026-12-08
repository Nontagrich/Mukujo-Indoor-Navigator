# Architecture — slide versions

Three drawings of the same architecture at three levels of detail, for putting on one slide.
Pick whichever fits the space and the audience; they do not disagree with each other, they
just stop at different depths.

[SOFTWARE_ARCHITECTURE.md](SOFTWARE_ARCHITECTURE.md) is the full set for reading, not for
projecting — nine diagrams, too dense for a room. This file exists because a slide has one
job and about eight seconds to do it.

Export at presentation resolution:

```bash
python -X utf8 scripts/export_diagram_images.py --doc slide --scale 3
```

Images land in `outputs/slide_architecture/` as PNG and SVG. **Use the SVG in the deck** —
it stays sharp on a projector and when someone zooms in on the PDF.

The three share one palette, so two of them on consecutive slides still read as one system:
dark red for where a visitor enters and leaves, red diamonds for decisions, blue for the
kinds of question, white for processing steps, and an orange outline for the refusal path.

---

## A · Simple — seven boxes

The one-line argument: **deterministic code decides, the model only speaks.** Everything else
is detail. Widest and shortest of the three, so it sits as a band across a slide with room
for a title above and a caption below.

```mermaid
flowchart LR
    IN(["Visitor asks<br/>voice or touch"]):::entry
    UND["Understand<br/><i>speech to text · language · intent</i>"]:::step
    DEC["Decide — deterministic code<br/><i>routing · search · database</i><br/><b>produces the facts</b>"]:::step
    GATE{"confident<br/>enough?"}:::decide
    REF["Polite refusal"]:::refuse
    LLM["Phrase — LLM<br/><i>rewords the facts<br/>cannot change them</i>"]:::step
    OUT(["Answer<br/>speech · 3D route<br/>shop card · phone QR"]):::entry

    IN --> UND --> DEC --> GATE
    GATE -->|"No"| REF --> OUT
    GATE -->|"Yes"| LLM --> OUT

    classDef entry fill:#5C0A14,stroke:#3A0009,color:#FFFFFF,font-weight:bold
    classDef step fill:#FFFFFF,stroke:#101A16,stroke-width:2px,color:#101A16
    classDef decide fill:#A81C22,stroke:#5C0A14,color:#FFFFFF,font-weight:bold
    classDef refuse fill:#FFFFFF,stroke:#B23A0E,stroke-width:2px,color:#B23A0E
```

---

## B · Balanced — adds what the kiosk can be asked

Same spine, plus the five kinds of question the router separates and the named components
inside the evidence layer. Roughly square, so it wants a slide of its own with a short title.

```mermaid
flowchart TB
    subgraph INTAKE[" "]
        direction LR
        IN(["Visitor asks<br/>voice or touch"]):::entry
        STT["Speech to Text<br/><i>faster-whisper turbo · GPU</i>"]:::step
        UND["Language + Intent<br/><i>Thai / English · 12 intents</i>"]:::step
        ROUTER{"Intent<br/>Router"}:::decide
        IN --> STT --> UND --> ROUTER
    end

    R1["Wayfinding"]:::branch
    R2["Shop search"]:::branch
    R3["Promotions<br/>Events"]:::branch
    R4["Products<br/>Prices"]:::branch
    R5["Mall info"]:::branch
    ROUTER --> R1 & R2 & R3 & R4 & R5

    GATE{"confident<br/>enough?"}:::decide
    R1 & R2 & R3 & R4 & R5 --> GATE

    subgraph DELIVER[" "]
        direction LR
        EVID["Evidence Layer<br/>Dijkstra · hybrid search · database<br/><b>produces the facts</b>"]:::step
        LLM["LLM Phrasing<br/><i>rewords facts, cannot change them</i>"]:::step
        OUT(["Answer<br/>speech · 3D route · card · QR"]):::entry
        REFUSE["Polite refusal<br/><i>never guesses a shop</i>"]:::refuse
        EVID --> LLM --> OUT
        REFUSE --> OUT
    end

    GATE -->|"Yes"| EVID
    GATE -->|"No"| REFUSE
    EVID -.->|"locked answers skip the model · 13–23 ms"| OUT

    classDef entry fill:#5C0A14,stroke:#3A0009,color:#FFFFFF,font-weight:bold
    classDef step fill:#FFFFFF,stroke:#101A16,stroke-width:2px,color:#101A16
    classDef decide fill:#A81C22,stroke:#5C0A14,color:#FFFFFF,font-weight:bold
    classDef branch fill:#BBDDF5,stroke:#1F5C8B,stroke-width:2px,color:#0C3552
    classDef refuse fill:#FFFFFF,stroke:#B23A0E,stroke-width:2px,color:#B23A0E
    style INTAKE fill:none,stroke:none
    style DELIVER fill:none,stroke:none
```

---

## C · Detailed — the version to talk over

Every stage named, including the model actually used at each one. Wide and short like A but
with far more to read, so it suits a slide you narrate rather than one the audience scans.

```mermaid
flowchart LR
    IN(["Visitor<br/>voice or touch"]):::entry
    STT["Speech to Text<br/><i>faster-whisper<br/>large-v3-turbo</i>"]:::step
    UND["Language + Intent<br/><i>Thai / English<br/>12 intents</i>"]:::step
    ROUTER{"Intent<br/>Router"}:::decide

    R1["Wayfinding"]:::branch
    R2["Shop search"]:::branch
    R3["Promotions<br/>Events"]:::branch
    R4["Products<br/>Prices"]:::branch
    R5["Mall info"]:::branch

    GATE{"confident<br/>enough?"}:::decide
    REFUSE["Polite refusal<br/><i>never guesses</i>"]:::refuse
    EVID["Evidence Layer<br/>Dijkstra · hybrid search<br/>content database<br/><b>produces the facts</b>"]:::step
    LLM["LLM Phrasing<br/><i>qwen3:4b-instruct</i>"]:::step
    OUT(["Answer<br/>speech · 3D route<br/>card · QR"]):::entry

    IN --> STT --> UND --> ROUTER
    ROUTER --> R1 & R2 & R3 & R4 & R5 --> GATE
    GATE -->|"No"| REFUSE --> OUT
    GATE -->|"Yes"| EVID --> LLM --> OUT
    EVID -.->|"locked answers skip the model · 13–23 ms"| OUT

    classDef entry fill:#5C0A14,stroke:#3A0009,color:#FFFFFF,font-weight:bold
    classDef step fill:#FFFFFF,stroke:#101A16,stroke-width:2px,color:#101A16
    classDef decide fill:#A81C22,stroke:#5C0A14,color:#FFFFFF,font-weight:bold
    classDef branch fill:#BBDDF5,stroke:#1F5C8B,stroke-width:2px,color:#0C3552
    classDef refuse fill:#FFFFFF,stroke:#B23A0E,stroke-width:2px,color:#B23A0E
```

---

## What every version is claiming

Worth being able to say out loud, because it is the point of the whole design and the reason
the accuracy numbers mean anything:

**The layer that decides is ordinary code, and the model only rewords what that code already
decided.** So every claim the kiosk makes can be asserted in a test with the model switched
off — which is exactly how the benchmark establishes a 99% deterministic floor before any
model is scored. A drawing that put the LLM in the middle would be describing a different,
weaker product.

The confidence gate is the second claim: below its threshold the kiosk refuses instead of
offering its best guess. That is a deliberate trade of coverage for trust, and it is the
behaviour visitors notice first when a wayfinding kiosk is wrong.
