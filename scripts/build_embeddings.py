#!/usr/bin/env python3
"""Offline builder for the semantic tenant search index.

Per DATA_PLATFORM_PLAN.md Phase 1 / AI_CONCIERGE_UPGRADE_PLAN.md Phase 1: embeds each mock
tenant's "semantic card" (name + category + description, TH+EN) with bge-m3 via Ollama and
saves a unit-normalized embedding matrix + id index for cosine search at runtime.

Requires Ollama running locally with `bge-m3` pulled (`ollama pull bge-m3`).
Rerun whenever data_processed/mock_venue_directory.json changes:

    python scripts/build_embeddings.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import requests

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY_PATH = ROOT / "data_processed" / "mock_venue_directory.json"
OUTPUT_MATRIX = ROOT / "data_processed" / "tenant_embeddings.npy"
OUTPUT_IDS = ROOT / "data_processed" / "tenant_embeddings_ids.json"

OLLAMA_EMBED_URL = "http://127.0.0.1:11434/api/embeddings"
EMBED_MODEL = "bge-m3"


def semantic_card(tenant: dict) -> str:
    parts = [
        tenant.get("name_en"),
        tenant.get("name_th"),
        tenant.get("category"),
        tenant.get("subcategory_en"),
        tenant.get("subcategory_th"),
        tenant.get("description_en"),
        tenant.get("description_th"),
        " ".join(tenant.get("tags") or []),
        " ".join(tenant.get("search_keywords") or []),
    ]
    return " ".join(str(part) for part in parts if part)


def embed(text: str) -> list[float]:
    response = requests.post(
        OLLAMA_EMBED_URL, json={"model": EMBED_MODEL, "prompt": text}, timeout=30
    )
    response.raise_for_status()
    embedding = response.json().get("embedding")
    if not isinstance(embedding, list) or not embedding:
        raise RuntimeError(f"Ollama returned no embedding for model={EMBED_MODEL!r}")
    return embedding


def main() -> None:
    directory = json.loads(DIRECTORY_PATH.read_text(encoding="utf-8"))
    tenants = directory.get("tenants", [])
    if not tenants:
        print(f"No tenants found in {DIRECTORY_PATH}", file=sys.stderr)
        raise SystemExit(1)

    vectors: list[list[float]] = []
    ids: list[str] = []
    for index, tenant in enumerate(tenants):
        unit_id = tenant.get("unit_id")
        if not unit_id:
            continue
        card = semantic_card(tenant)
        vector = embed(card)
        vectors.append(vector)
        ids.append(unit_id)
        print(f"[{index + 1}/{len(tenants)}] {unit_id}: {tenant.get('name_en') or tenant.get('name_th')}")

    matrix = np.array(vectors, dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    matrix = matrix / norms  # unit-normalize so runtime cosine is a plain dot product

    OUTPUT_MATRIX.parent.mkdir(parents=True, exist_ok=True)
    np.save(OUTPUT_MATRIX, matrix)
    OUTPUT_IDS.write_text(json.dumps(ids, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {matrix.shape} embeddings for {len(ids)} tenants -> {OUTPUT_MATRIX}")


if __name__ == "__main__":
    main()
