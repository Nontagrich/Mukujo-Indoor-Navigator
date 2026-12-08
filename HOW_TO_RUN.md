# How to Run the Mukujo Kiosk Prototype

## The short way (one command)

Double-click **`start_kiosk.bat`** — or from a terminal:

```powershell
powershell -ExecutionPolicy Bypass -File start_kiosk.ps1          # start everything + open browser
powershell -ExecutionPolicy Bypass -File start_kiosk.ps1 -Kiosk   # Edge fullscreen kiosk mode
powershell -ExecutionPolicy Bypass -File start_kiosk.ps1 -NoBrowser
```

It checks/starts Ollama and the F5-TTS backend (each optional — missing ones degrade
gracefully and are reported), replaces any orphaned server on :8765, runs the kiosk API
under a **crash watchdog** (auto-restarts if it dies), waits for the health check, and
prints the kiosk + analytics + phone URLs. To stop everything, close the minimized
"Mukujo kiosk API (watchdog)" window.

The frontend is **fully offline-capable**: Vue, Three.js, and all fonts are vendored in
`webapp/vendor/` — no internet needed at runtime.

## The other short way (Docker, no GPU needed)

```bash
docker compose up --build          # PostgreSQL + pgvector + the API, cloud LLM/STT
```

Then open <http://127.0.0.1:8765/webapp/kiosk.html>. First boot seeds the database and the
vector index on its own. Needs an OpenRouter key in the repo-root `.env.local`.

No Thai voice in this mode — F5-TTS-THAI needs a GPU (RTF 245 on CPU). Everything else works.
Full details, including how to run the models locally instead, are in
[docs/PLUGGABLE_ARCHITECTURE.md](docs/PLUGGABLE_ARCHITECTURE.md).

## The long way (manual, for debugging)

Everything runs locally on this machine (RTX 4060 laptop). Three processes are involved:

| # | Process | Port | What it does | Required? |
| --- | --- | --- | --- | --- |
| 1 | Ollama | 11434 | LLM that phrases answers (`qwen3:4b-instruct`) | For natural-language answers (kiosk still works without it — deterministic answers only) |
| 2 | F5-TTS-THAI backend | 8000 | Thai voice synthesis (separate venv, own process) | For Thai voice output |
| 3 | Kiosk API + webapp | 8765 | Everything else: search, routing, intents, STT, English TTS (Kokoro), QR, the web UI | Always |

Start them in this order. All commands below are for **Git Bash**; PowerShell variants are at the end.

## 1. Ollama (LLM)

Usually already running as a Windows service. Verify:

```bash
curl -s http://127.0.0.1:11434/api/tags | grep -o "qwen3:4b-instruct"
```

If nothing responds, run `ollama list` once — that starts the service. The kiosk uses
`qwen3:4b-instruct` by default (override with `MUKUJO_KIOSK_OLLAMA_MODEL`).

## 2. F5-TTS-THAI backend (Thai voice)

```bash
cd "d:/OneBuddy/OneBuddy/experiments/web-speech-api"
PYTHONIOENCODING=utf-8 ./.venv-f5/Scripts/python.exe -X utf8 -m uvicorn f5_backend:app --host 127.0.0.1 --port 8000
```

- `-X utf8` is **required** — Thai text on a Windows console crashes with `UnicodeEncodeError` without it.
- Health check: `curl -s http://127.0.0.1:8000/api/v1/health` → `model_loaded` is `false` until the
  first real TTS request; that first request takes ~10-15 s to load the model, then every
  request after (including repeated sentences, served from the disk cache) is fast.

## 3. Kiosk server

```bash
cd "d:/OneBuddy/OneBuddy/Routing_Map_Prototype"
MUKUJO_KIOSK_USE_OLLAMA=1 MUKUJO_KIOSK_USE_STT=1 MUKUJO_KIOSK_USE_TTS=1 MUKUJO_KIOSK_USE_EMBEDDINGS=1 \
python -X utf8 -m uvicorn scripts.grand_quartier_kiosk_api:app --host 0.0.0.0 --port 8765
```

- **`--host 0.0.0.0` matters**: with `127.0.0.1` the QR mobile hand-off silently fails because phones can't reach a loopback-only server.
- **`MUKUJO_KIOSK_USE_EMBEDDINGS=1`** turns on semantic shop search (docs/archive/AI_CONCIERGE_UPGRADE_PLAN.md) —
  free-form desire queries like "I want to eat some sea food" get matched by meaning, not
  just keywords. Requires `ollama pull bge-m3` and the offline index built once:
  `python scripts/build_embeddings.py` (rerun whenever `mock_venue_directory.json` changes).
  Kiosk still works without it — just falls back to keyword/fuzzy search only.
- Verify everything came up:

```bash
curl -s http://127.0.0.1:8765/api/health
```

Expected: `llm_enabled: true`, `stt_enabled: true`, `tts_enabled: true`, `tts_english_enabled: true`, and a `public_base_url` with your LAN IP.

## 4. Open the kiosk and demo it

**http://127.0.0.1:8765/webapp/kiosk.html**

Maximize the browser window (the layout is a portrait 1000×1780 kiosk that scales to fit).

**The first question of the session is the slowest** — Ollama and F5-TTS both warm up their
models on the first real call, which can take 10-20+ seconds combined before the mascot's
answer bubble finishes typing and voice starts. Every question after that is ~1-2 s. Don't
mistake this warm-up pause for a hang; the "..." typing dots under the mascot keep animating
while it thinks.

### Home screen walkthrough

- The mascot sits at the center of the page. When idle, four "think-box" speech bubbles orbit
  it — tap one to fire that quick action directly (no need to type/speak):
  **Store directions** (top-left) · **Promotions** (top-right) · **Activities** (bottom-left,
  jumps straight to the 3D map) · **Report an issue** (bottom-right).
- Tap the big **"ถามคำถามได้เลย" / "Ask anything"** pill to ask anything else. If STT is on,
  this starts/stops a mic recording; if STT is off, a text prompt appears instead.
- While the assistant is answering: a waveform pulses below the mascot, your question appears
  as a small chip under the ask button, and the answer types itself out under the mascot —
  synced to the TTS audio when voice is on (each word appears roughly as it's spoken), or at a
  steady typing pace as a fallback when TTS is off.
- The bottom-center nav bar (home / directory / map icons) is present on every screen.

### Things to try

- **Ask anything**: tap the mic pill, ask in Thai or English — the answer comes back in the
  language you asked in (Thai question → Thai voice, English question → English voice via
  Kokoro).
- **Route to a shop**: "พาไปร้านกาแฟหน่อย" / "take me to a coffee shop" → jumps straight to the
  full-page 3D map with the route drawn, the destination's unit-detail card, and a QR code for
  mobile hand-off.
- **Unit directory**: tap the storefront icon in the bottom nav → pick a category → pick a shop
  → route + spoken walking guidance.
- **Suggestions**: "อยากกินแซลมอน ร้านไหนมี" → opens the unit page with matching food shops.
- **Free-form desire queries** (needs `MUKUJO_KIOSK_USE_EMBEDDINGS=1`): "I want to eat some
  sea food" or "somewhere romantic for dinner" or "my phone screen broke" — no keyword for
  any of these exists, but the AI understands the intent, names real shops in its answer, and
  pops the suggestion tray up on the home page itself. See docs/archive/AI_CONCIERGE_UPGRADE_PLAN.md.
- **Promotions / activities / festivals / feedback**: use the think-boxes around the mascot,
  or ask directly — "มีโปรโมชั่นอะไรบ้าง", "มีกิจกรรมอะไรบ้าง", "มีเทศกาลอะไรบ้าง",
  "ต้องการแจ้งปัญหา".
- **Product questions**: "ขายรองเท้าฟุตบอลไหม" / "who sells watches" / "ซูชิ ราคาเท่าไหร่" →
  names the shop, the item, and the price, and draws the route. See docs/CONTENT_MODEL.md.
- **In-place routing from a unit card**: open any shop's detail panel and tap "นำทาง" — the
  route draws right there without leaving the page.
- **QR hand-off**: on a routed destination, scan the QR code with a phone **on the same Wi-Fi**
  → 3D map + steps on the phone.

## Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| No sound on answers | F5 backend (port 8000) not running — start step 2. If you restarted the F5 backend, **restart the kiosk server too** (it caches a voice ID registered with the old process; a stale ID turns every TTS call into a 502). |
| First answer takes a long time / mascot looks stuck on "..." | Normal — first Ollama + F5-TTS call of the session is warming up the models (10-20+ s). Wait it out; every question after is fast. Check `tail` on the kiosk server log if it takes longer than ~60 s. |
| English answers spoken with Thai voice / numbers read in Thai | Old cached frontend JS — hard refresh (Ctrl+F5) once. The server sends `Cache-Control: no-cache`, so this shouldn't recur. |
| QR code won't open on the phone | Server bound to 127.0.0.1 (check with `netstat -ano \| grep :8765` — must show `0.0.0.0:8765`), or the phone is on a different network, or the laptop's LAN IP changed (re-open the destination to regenerate the QR). |
| Port already in use / changes not taking effect | Orphaned server from an earlier run: `netstat -ano \| grep ":8765" \| grep LISTENING` then `taskkill //PID <pid> //F`. Same for 8000. |
| Thai text crashes a script with `UnicodeEncodeError` | Always run Python with `-X utf8` (and `PYTHONIOENCODING=utf-8`) on Windows. |
| Testing Thai via curl from Git Bash returns garbage | Git Bash corrupts Thai in argv (`??????`) — it's client-side, not a server bug. Test Thai payloads with a Python `requests` script instead. |
| LLM answers slow or weird | Check `ollama ps` — if a bigger model (qwen3:8b) is loaded alongside, VRAM overflows. `ollama stop qwen3:8b`. |

## PowerShell variants

```powershell
# F5 backend
cd d:\OneBuddy\OneBuddy\experiments\web-speech-api
$env:PYTHONIOENCODING = "utf-8"
.\.venv-f5\Scripts\python.exe -X utf8 -m uvicorn f5_backend:app --host 127.0.0.1 --port 8000

# Kiosk server (new terminal)
cd d:\OneBuddy\OneBuddy\Routing_Map_Prototype
$env:MUKUJO_KIOSK_USE_OLLAMA = "1"; $env:MUKUJO_KIOSK_USE_STT = "1"; $env:MUKUJO_KIOSK_USE_TTS = "1"
python -X utf8 -m uvicorn scripts.grand_quartier_kiosk_api:app --host 0.0.0.0 --port 8765
```

## Optional environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `MUKUJO_KIOSK_OLLAMA_MODEL` | `qwen3:4b-instruct` | Swap the LLM (e.g. `qwen3:8b`) |
| `MUKUJO_KIOSK_STT_MODEL` | `large-v3-turbo` | faster-whisper model |
| `MUKUJO_KIOSK_STT_DEVICE` | `cuda` | Set `cpu` if GPU is unavailable |
| `MUKUJO_KIOSK_TTS_CACHE` | on | `0` disables the TTS disk cache |
| `MUKUJO_KIOSK_PUBLIC_BASE_URL` | auto LAN IP | Force the base URL baked into QR codes |
| `MUKUJO_KIOSK_KOKORO_DIR` | `models/kokoro/` | Location of the English voice model files |
| `MUKUJO_KIOSK_USE_EMBEDDINGS` | off | `1` turns on semantic shop search (needs `bge-m3` pulled + `scripts/build_embeddings.py` run once) |
| `MUKUJO_KIOSK_EMBED_MODEL` | `bge-m3` | Swap the embedding model |
| `MUKUJO_KIOSK_EMBED_URL` | `http://127.0.0.1:11434/api/embeddings` | Point at a different Ollama host |

## Run the tests

```bash
cd "d:/OneBuddy/OneBuddy/Routing_Map_Prototype"
PYTHONIOENCODING=utf-8 python -X utf8 -m pytest tests/ -q
```

All deterministic — no Ollama/F5 needed (the LLM, embeddings, and query-understanding calls
are all mocked). Currently **163 passing**.

The same suite runs against PostgreSQL, which is how the database port is verified — the
assertions are about kiosk behaviour, so anything that differs between backends is a bug:

```bash
MUKUJO_KIOSK_DATABASE_URL=postgresql://mukujo:mukujo@127.0.0.1:5432/mukujo \
  python -X utf8 -m pytest tests/ -q     # 163 passing
```

Use a throwaway database: unlike the SQLite path (a fresh temp file per run), this drops and
recreates the content tables in whatever database the URL points at.
