# Mukujo — Pluggable Architecture (DB / RAG / LLM / STT / Docker)

Date: 2026-08-11
Supersedes the storage and provider sections of [ARCHITECTURE.md](ARCHITECTURE.md) (2026-07-07);
the data-preparation and routing-graph halves of that document are unchanged.

The kiosk now runs the same code on a GPU workstation and on a GPU-less server. Every
piece that used to be hardwired to one machine is chosen by an environment variable.

---

## 1. What is switchable

| Layer | Options | Variable | Default |
|---|---|---|---|
| Content DB | PostgreSQL + pgvector / SQLite file | `MUKUJO_KIOSK_DATABASE_URL` | PostgreSQL |
| Vector index | `.npy` + numpy / pgvector | *(follows the DB)* | `.npy` |
| LLM | Ollama local / OpenRouter | `MUKUJO_KIOSK_LLM_PROVIDER` | `ollama` |
| STT | faster-whisper local / OpenRouter | `MUKUJO_KIOSK_STT_PROVIDER` | `local` |

Every default reproduces the pre-rebuild behaviour exactly, so an existing checkout keeps
working with no configuration. `/api/health` reports which of each is live:

```json
{"db_backend": "postgresql", "vector_index": "pgvector", "vector_count": 100,
 "llm_provider": "OpenRouterClient", "stt_provider": "OpenRouterSTT"}
```

---

The mall content itself (products, festivals, per-shop promotions, and the removal of
zones) is documented separately in [CONTENT_MODEL.md](CONTENT_MODEL.md).

---

## 2. Database: one set of queries, two dialects

`content_db.py` holds the business SQL **once**, in SQLite's `?` placeholder style.
`_PostgresBackend._translate()` rewrites `?` → `%s` on the way through. Only the schema DDL
is forked, because that is the part that genuinely differs (`AUTOINCREMENT` →
`GENERATED AS IDENTITY`, `datetime('now')` → `now()`, `REAL` → `DOUBLE PRECISION`,
`INTEGER`-as-boolean → `BOOLEAN`).

Backend selection is most-explicit-wins: `database_url=` → PostgreSQL, `db_path=` → that
SQLite file, neither → the environment. An explicit path must beat the env var, or a test
asking for an isolated file would silently read and write the shared server.

### Four portability bugs the port exposed

These are worth recording because each one passed on SQLite and only failed on PostgreSQL.

| Bug | Symptom | Fix |
|---|---|---|
| `GROUP BY t.unit_id` with ungrouped `p.text_th` | SQLite picks an arbitrary row; PostgreSQL rejects the query | `ROW_NUMBER() OVER (PARTITION BY ...)`, portable and deterministic |
| A failed query aborts the whole transaction | *Every later request* fails with `InFailedSqlTransaction` until restart | `rollback()` in `_PostgresBackend.execute`, then re-raise |
| `fetchone()[0]` on an aggregate | psycopg rows are dicts → `KeyError: 0` | every aggregate names its column (`COUNT(*) AS n`) |
| Sessions survive across runs | No turn is ever "context-free", so the answer cache never engages | `clear_operational()`; conftest calls it on the PostgreSQL path |

The second one was the most serious: on SQLite a bad query breaks one answer, on PostgreSQL
it bricks the kiosk until someone restarts it.

---

## 3. RAG: pgvector, with the numpy index as fallback

Tenant vectors (bge-m3, 1024-dim) move from `tenant_embeddings.npy` into a
`tenant_embeddings` table. `migrate_from_json.py` copies the existing index in — it never
recomputes, so migrating needs no Ollama and no GPU.

pgvector's `<=>` is cosine *distance*, so `search_similar_tenants()` returns `1 - distance`.
That puts it on the same scale the numpy dot product produced, which is what keeps
`MIN_ASK_SCORE = 3.0` and `SEMANTIC_MIN_COSINE = 0.40` calibrated across the switch.

Verified rather than assumed — 15 probes, each stored vector used as its own query:

| Check | Result |
|---|---|
| Self-retrieval (each vector returns itself first) | 15/15 |
| Top-5 ordering identical to numpy | 15/15 |
| Max cosine difference vs numpy | 0.000000 |

### The embedding model is still local, and cannot move

**OpenRouter serves no embedding models at all.** pgvector stores the tenant vectors, but
embedding the *visitor's query* at request time still needs bge-m3. So:

- cloud LLM + cloud STT + pgvector → works, semantic search off
- semantic search → needs Ollama somewhere (host, container, or another embedding API)

With semantic search off, keyword + fuzzy search still answers every named-shop question.
Only free-form desire queries lose recall — measured on `"I want to eat some sea food"`:
13.61 (Pizza Tai, semantic on) vs 4.50 (Eram Shoes, semantic off).

---

## 4. Providers

Both switches are one factory function returning one of two classes with the same interface,
so nothing downstream knows which is live.

```python
self.llm = make_llm_client()   # OllamaClient | OpenRouterClient
self.stt = make_stt_client()   # WhisperSTT   | OpenRouterSTT
```

Why the cloud path exists, from the benchmarks in [AI_BENCHMARK_REPORT.md](AI_BENCHMARK_REPORT.md):

| Component | Local on CPU | Cloud | Verdict |
|---|---|---|---|
| STT | 10.76 s per 5.26 s clip (RTF 2.05) | `gpt-audio-mini`, WER 0.00 Thai | cloud wins outright |
| LLM | usable but slow | `gemini-2.5-flash-lite`, 1.34 s | cloud fine |
| Thai TTS | F5 at RTF 245.87 | audio LLMs answer instead of reading | **neither works — still needs a GPU** |

Thai TTS is the one component with no GPU-less answer, which is why the container ships
text-only.

---

## 5. Docker

```
docker compose up --build
```

| Service | Image | Notes |
|---|---|---|
| `postgres` | `pgvector/pgvector:pg16` | not stock postgres — the `vector` extension must exist |
| `api` | built here, 1.56 GB | cloud LLM + STT by default |
| `ollama` | `ollama/ollama` | profile `local` only |

The API image installs `requirements-docker.txt`, not `requirements.txt`: the full file pulls
faster-whisper (ctranslate2 + onnxruntime, ~300 MB) for a model this image is too slow to
run anyway.

First boot self-seeds — `seed_if_empty()` imports the 100 tenants and loads the 100 vectors
into pgvector with no manual step.

### Three ways to run

| Goal | Command |
|---|---|
| GPU-less, cloud models | `docker compose up` |
| Fully local, models in a container | `MUKUJO_KIOSK_LLM_PROVIDER=ollama MUKUJO_KIOSK_USE_EMBEDDINGS=1 docker compose --profile local up` |
| Local models already on the host | same, plus `MUKUJO_KIOSK_OLLAMA_URL=http://host.docker.internal:11434/api/chat` |

The third avoids a second multi-GB copy of the models and, on a workstation, uses the host's GPU.

### Two things the container cannot guess

- **QR hand-off** encodes a URL a *phone* must reach. Inside a container the auto-detected
  address is the docker bridge IP, which no phone can route to. Set
  `MUKUJO_KIOSK_PUBLIC_BASE_URL=http://<host LAN IP>:8765`.
- **The OpenRouter key** is read from the gitignored repo-root `.env.local`, mounted via
  `env_file`. Both `OPENROUTER_API_KEY` and the repo's `OpenrouterAPIKey` spelling work.

---

## 6. Verification performed

| Check | Result |
|---|---|
| Test suite, SQLite | 198 passed |
| Test suite, PostgreSQL (`MUKUJO_KIOSK_DATABASE_URL=... pytest tests/`) | 198 passed |
| PostgreSQL run repeated back-to-back | 198 passed (isolation is idempotent) |
| pgvector vs numpy ranking | 100/100 self-retrieval, 100/100 top-5 order, max Δ = 2.4e-7 |
| Migration re-run on a populated DB | idempotent, 100 tenants / 100 vectors |
| Container, cloud providers | TH + EN answers, routes drawn, `llm_used=true` |
| Container, local providers via host Ollama | semantic scores match the host run exactly |

The suite is the real portability test: its assertions are about kiosk behaviour, so any
result that differs between backends is a porting bug by definition.

---

## 7. Known open issues

- **The answer cache key has no model in it** (`grand_quartier_kiosk_api.py:1484` —
  `intent|entity|language|data_version`). Switching LLM provider or model serves the previous
  model's cached answers. Harmless in a single-model deployment; wrong the moment the provider
  switch is used in anger, and it silently corrupted an earlier benchmark sweep.
- **`detect_language()` returns only `th|en`.** The 40+ language kiosk requirement is pipeline
  work, not a model swap — the models already handle more languages than the pipeline exposes.
- **Selecting local STT in the default image** returns
  `{"status": "error", "message": "No module named 'faster_whisper'"}` rather than a clear
  configuration error. Build with `requirements.txt` if local STT is wanted in a container.
