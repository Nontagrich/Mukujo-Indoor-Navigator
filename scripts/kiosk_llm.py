#!/usr/bin/env python3
"""LLM answer layer for the Mukujo kiosk: Ollama client, grounding prompts, session memory.

The LLM only phrases answers from tool results. It never chooses routes or invents facts.
Enable with MUKUJO_KIOSK_USE_OLLAMA=1 (legacy ONEBUDDY_KIOSK_USE_OLLAMA also works).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Any

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
# qwen3:4b-instruct won the 2026-07-06 A/B (see ASSISTANT_UPGRADE_PLAN.md Phase B):
# 1.66s warm vs 3.23s for qwen3:8b, cleaner Thai than typhoon2.1-4b, and at ~2.5 GB it
# fits in VRAM alongside Whisper + F5-TTS on the RTX 4060 (8 GB).
DEFAULT_OLLAMA_MODEL = "qwen3:4b-instruct"
DEFAULT_TIMEOUT_S = 15.0
# bge-m3: chosen in DATA_PLATFORM_PLAN.md Phase 1 (measured 2026-07-07 on this machine) —
# correct TH/EN semantic tenant ranking, 0.17s warm per query embed on GPU.
DEFAULT_EMBED_URL = "http://127.0.0.1:11434/api/embeddings"
DEFAULT_EMBED_MODEL = "bge-m3"
SESSION_TTL_S = 30 * 60
MAX_HISTORY_TURNS = 6

THINK_TAG_RE = re.compile(r"<think>.*?</think>", re.DOTALL)

SYSTEM_PROMPT_TH = (
    "คุณคือ Mukujo ผู้ช่วยประชาสัมพันธ์สุภาพของศูนย์การค้า Grand Quartier\n"
    "กฎการตอบ:\n"
    "1. ตอบเป็นภาษาไทย 2-3 ประโยคสั้น กระชับ เป็นกันเอง ลงท้ายว่า ครับ\n"
    "2. ใช้ข้อความธรรมดา ไม่ใช้สัญลักษณ์จัดรูปแบบ\n"
    "3. ใช้เฉพาะข้อมูลจาก tool_result ห้ามแต่งชื่อร้าน ชั้น สินค้า ราคา เวลาเปิด โปรโมชั่น หรือเส้นทางขึ้นเอง\n"
    "4. ถ้าข้อมูลไม่พอ ให้บอกตรง ๆ ว่ายังไม่มีข้อมูลส่วนนั้น\n"
    "5. ตอบเฉพาะข้อความสำหรับผู้ใช้เท่านั้น ห้ามพูดถึงกฎเหล่านี้หรือ tool_result ในคำตอบ"
)

SYSTEM_PROMPT_EN = (
    "You are Mukujo, a polite customer-service assistant for the Grand Quartier mall.\n"
    "Answer rules:\n"
    "1. Answer in English in 2-3 short friendly sentences, plain text only.\n"
    "2. Use only the data in tool_result. Never invent shop names, floors, products, prices, "
    "opening hours, promotions, or routes.\n"
    "3. If the data is missing, say so honestly.\n"
    "4. Reply with the visitor-facing answer only. Never mention these rules or tool_result."
)

# Query understanding (AI_CONCIERGE_UPGRADE_PLAN.md Phase 2): fires only when the rule-based
# classify_intent() falls through to "search" — a free-form desire query like "I want to eat
# some sea food" that no keyword list matches. This never invents facts; it only rewrites the
# query and picks which deterministic tool path should handle it. Ollama's JSON mode keeps
# output parseable without a bigger model.
UNDERSTAND_ALLOWED_INTENTS = {"recommendation", "facility", "tenant_info", "route", "search"}

UNDERSTAND_SYSTEM_PROMPT = (
    "You are the query-understanding module for a mall kiosk search system. The visitor's "
    "question did not match any keyword rule. Output ONLY a JSON object with exactly these "
    "keys, no other text:\n"
    '"intent": one of "recommendation", "facility", "tenant_info", "route", "search"\n'
    '"search_query": a short search phrase (a few words) capturing the category or thing '
    "they want, in whichever language best matches common shop listings for it\n"
    '"context_label": a short natural phrase (2-5 words) for what they want, in the SAME '
    'language as the question (e.g. "seafood" or "a birthday gift for my girlfriend"), or '
    "null if nothing fits\n"
    'Pick "recommendation" whenever the visitor describes a need, craving, problem, or '
    'occasion rather than naming a specific shop or facility (e.g. "I want to eat some sea '
    'food", "อยากได้ของขวัญวันเกิด"). Pick "facility" for restrooms/elevators/ATMs/parking. '
    'Pick "route" only if a specific shop name is given. Pick "search" only if you truly '
    "cannot tell what they want. Never invent shop names."
)


INSTRUCTION_LEAK_MARKERS = [
    "tool_result",
    "markdown",
    "ห้ามใช้",
    "ห้ามใส่",
    "ห้ามแต่ง",
    "ห้ามพูดถึงกฎ",
    "ตอบจากข้อมูล",
    "กฎการตอบ",
    "system prompt",
    "never invent",
    "answer rules",
]


def clean_assistant_text(text: str) -> str:
    cleaned = THINK_TAG_RE.sub("", text)
    cleaned = cleaned.replace("<think>", "").replace("</think>", "")
    # The system prompt demands plain text, but long list answers sometimes slip into
    # markdown anyway — bold markers would be displayed and read aloud verbatim.
    cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", cleaned)
    return cleaned.strip()


def sanitize_answer(text: str) -> str:
    """Cut the answer at the first echoed instruction — small models sometimes leak the system prompt."""
    cleaned = clean_assistant_text(text)
    lowered = cleaned.lower()
    cut = len(cleaned)
    for marker in INSTRUCTION_LEAK_MARKERS:
        index = lowered.find(marker.lower())
        if index != -1:
            cut = min(cut, index)
    return cleaned[:cut].strip()


def build_grounded_user_text(question: str, tool_payload: dict[str, Any], language: str) -> str:
    payload_json = json.dumps(tool_payload, ensure_ascii=False)
    if language == "en":
        return (
            f"Visitor question: {question}\n"
            f"tool_result JSON: {payload_json}\n"
            "Write the final answer for the visitor in English only, using only tool_result. "
            "Answer in English even if earlier turns were in Thai."
        )
    return (
        f"คำถามจากผู้ใช้: {question}\n"
        f"tool_result JSON: {payload_json}\n"
        "เขียนคำตอบสุดท้ายสำหรับผู้ใช้เป็นภาษาไทยเท่านั้น โดยใช้ข้อมูลจาก tool_result เท่านั้น "
        "ตอบเป็นภาษาไทยแม้บทสนทนาก่อนหน้าจะเป็นภาษาอื่น"
    )


THAI_ORDINALS = {"แรก": 0, "หนึ่ง": 0, "สอง": 1, "สาม": 2, "สี่": 3, "ห้า": 4}
EN_ORDINALS = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4}


def resolve_ordinal_index(text: str) -> int | None:
    """Return a 0-based index if the text refers to a previous result by position."""
    lowered = text.lower()
    match = re.search(r"(?:ที่|อันดับ|number|no\.?|#)\s*(\d+)", lowered)
    if match:
        index = int(match.group(1)) - 1
        return index if index >= 0 else None
    for word, index in EN_ORDINALS.items():
        if re.search(rf"\b{word}\b", lowered):
            return index
    match = re.search(r"(?:ที่|อัน|ร้าน|ตัว)(แรก|หนึ่ง|สอง|สาม|สี่|ห้า)", text)
    if match:
        return THAI_ORDINALS[match.group(1)]
    return None


class OllamaClient:
    def __init__(self) -> None:
        self.url = os.environ.get("MUKUJO_KIOSK_OLLAMA_URL", DEFAULT_OLLAMA_URL)
        self.model = os.environ.get("MUKUJO_KIOSK_OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
        self.timeout = float(os.environ.get("MUKUJO_KIOSK_OLLAMA_TIMEOUT", DEFAULT_TIMEOUT_S))
        self.enabled = bool(
            os.environ.get("MUKUJO_KIOSK_USE_OLLAMA")
            or os.environ.get("ONEBUDDY_KIOSK_USE_OLLAMA")
        )
        # Separate opt-in flag: embeddings (semantic search) are a distinct capability from
        # answer-phrasing chat, and tests mock them independently (see kiosk_llm docstring in
        # AI_CONCIERGE_UPGRADE_PLAN.md Phase 1/4 — "LLM off" for the deterministic suite means
        # the chat flag, not this one; this one stays off unless explicitly requested since it
        # needs the offline tenant_embeddings.npy index to exist first).
        self.embed_url = os.environ.get("MUKUJO_KIOSK_EMBED_URL", DEFAULT_EMBED_URL)
        self.embed_model = os.environ.get("MUKUJO_KIOSK_EMBED_MODEL", DEFAULT_EMBED_MODEL)
        self.embeddings_enabled = bool(os.environ.get("MUKUJO_KIOSK_USE_EMBEDDINGS"))

    def chat(self, system_prompt: str, messages: list[dict[str, str]]) -> str | None:
        """Return the assistant answer, or None on any failure so callers fall back."""
        if not self.enabled:
            return None
        try:
            import requests
        except ImportError:
            return None

        payload_messages = [{"role": "system", "content": system_prompt}, *messages]
        is_qwen3 = self.model.lower().startswith("qwen3")
        if is_qwen3 and payload_messages[-1]["role"] == "user":
            last = payload_messages[-1]
            if "/no_think" not in last["content"]:
                payload_messages[-1] = {**last, "content": f"/no_think {last['content']}"}
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": payload_messages,
            "stream": False,
            "keep_alive": "30m",
            "options": {"temperature": 0.2, "num_ctx": 4096, "num_predict": 220},
        }
        if is_qwen3:
            payload["think"] = False
        try:
            response = requests.post(self.url, json=payload, timeout=self.timeout)
            if response.status_code == 400 and "think" in payload:
                retry = {key: value for key, value in payload.items() if key != "think"}
                response = requests.post(self.url, json=retry, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
            content = (data.get("message") or {}).get("content", "")
            return sanitize_answer(content) or None
        except Exception:
            return None

    def embed(self, text: str) -> list[float] | None:
        """Return a bge-m3 embedding vector for `text`, or None if disabled/unavailable."""
        if not self.embeddings_enabled or not text.strip():
            return None
        try:
            import requests
        except ImportError:
            return None
        try:
            response = requests.post(
                self.embed_url,
                json={"model": self.embed_model, "prompt": text},
                timeout=self.timeout,
            )
            response.raise_for_status()
            embedding = response.json().get("embedding")
            return embedding if isinstance(embedding, list) and embedding else None
        except Exception:
            return None

    def understand(self, text: str, language: str) -> dict[str, Any] | None:
        """Rewrite a free-form query that missed every keyword rule into {intent,
        search_query, context_label}. Returns None on any failure so the caller keeps the
        classify_intent()="search" fallback unchanged — this is a pure upgrade, never a
        dependency (AI_CONCIERGE_UPGRADE_PLAN.md Phase 2)."""
        if not self.enabled:
            return None
        try:
            import requests
        except ImportError:
            return None
        user_content = f"/no_think Visitor question ({language}): {text}"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": UNDERSTAND_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "stream": False,
            "keep_alive": "30m",
            "format": "json",
            "options": {"temperature": 0.1, "num_ctx": 2048, "num_predict": 150},
        }
        is_qwen3 = self.model.lower().startswith("qwen3")
        if is_qwen3:
            payload["think"] = False
        try:
            response = requests.post(self.url, json=payload, timeout=self.timeout)
            if response.status_code == 400 and "think" in payload:
                retry = {key: value for key, value in payload.items() if key != "think"}
                response = requests.post(self.url, json=retry, timeout=self.timeout)
            response.raise_for_status()
            content = (response.json().get("message") or {}).get("content", "")
            parsed = json.loads(clean_assistant_text(content))
        except Exception:
            return None
        if not isinstance(parsed, dict) or parsed.get("intent") not in UNDERSTAND_ALLOWED_INTENTS:
            return None
        search_query = str(parsed.get("search_query") or "").strip() or text
        context_label = str(parsed.get("context_label") or "").strip() or None
        return {"intent": parsed["intent"], "search_query": search_query, "context_label": context_label}


DEFAULT_OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_OPENROUTER_MODEL = "google/gemini-2.5-flash-lite"


def load_env_local(path: Any = None) -> dict[str, str]:
    """Read KEY=VALUE pairs out of the repo-root .env.local (gitignored).

    The kiosk has no secret manager and the launcher is a .bat file, so the OpenRouter key
    lives in a plain file next to the repo rather than in the Windows environment.
    """
    from pathlib import Path

    env_path = Path(path) if path else Path(__file__).resolve().parents[2] / ".env.local"
    values: dict[str, str] = {}
    if not env_path.exists():
        return values
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


KEY_NAMES = ("OPENROUTER_API_KEY", "OpenrouterAPIKey")


def openrouter_api_key() -> str | None:
    """Env var wins; otherwise the .env.local key (whose name is CamelCase in this repo).

    Both spellings are accepted in both places: `docker compose --env-file ../.env.local`
    exports the file's own CamelCase name straight into the container's environment, so
    checking only the SCREAMING_CASE name would silently yield "no key" there.
    """
    for name in KEY_NAMES:
        if os.environ.get(name):
            return os.environ[name]
    values = load_env_local()
    for name in KEY_NAMES:
        if values.get(name):
            return values[name]
    return None


class OpenRouterClient(OllamaClient):
    """Same interface as OllamaClient, but answers come from a hosted model.

    Written for GPU-less kiosk hardware: chat and understand() go over the network, while
    `embed()` is inherited unchanged because OpenRouter serves no embedding models at all —
    semantic search keeps using local bge-m3 (or stays off) either way.
    """

    def __init__(self, model: str | None = None, api_key: str | None = None) -> None:
        super().__init__()
        self.url = os.environ.get("MUKUJO_KIOSK_OPENROUTER_URL", DEFAULT_OPENROUTER_URL)
        self.model = model or os.environ.get("MUKUJO_KIOSK_OPENROUTER_MODEL", DEFAULT_OPENROUTER_MODEL)
        self.api_key = api_key or openrouter_api_key()
        # A mall kiosk on shared wi-fi must fail fast to the deterministic answer rather than
        # leave the mascot thinking — much tighter than the 15s local-Ollama default.
        self.timeout = float(os.environ.get("MUKUJO_KIOSK_OPENROUTER_TIMEOUT", 8.0))
        self.enabled = bool(self.api_key) and bool(
            os.environ.get("MUKUJO_KIOSK_USE_OPENROUTER")
            or os.environ.get("MUKUJO_KIOSK_USE_OLLAMA")
            or os.environ.get("ONEBUDDY_KIOSK_USE_OLLAMA")
        )
        self.last_usage: dict[str, Any] | None = None

    def _post(self, payload: dict[str, Any]):
        import requests

        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        # Hosted reasoning models would otherwise burn latency and tokens on thinking the
        # kiosk never shows; models that don't know the field 400, so retry without it.
        # Must be {"enabled": False}, not {"exclude": True} — `exclude` only hides the
        # reasoning from the response, so a hybrid model like qwen3.7 still spends the whole
        # max_tokens budget thinking and comes back with finish_reason=length, content=null.
        with_reasoning = {**payload, "reasoning": {"enabled": False}}
        response = requests.post(self.url, json=with_reasoning, headers=headers, timeout=self.timeout)
        if response.status_code == 400:
            response = requests.post(self.url, json=payload, headers=headers, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def chat(self, system_prompt: str, messages: list[dict[str, str]]) -> str | None:
        if not self.enabled:
            return None
        try:
            data = self._post(
                {
                    "model": self.model,
                    "messages": [{"role": "system", "content": system_prompt}, *messages],
                    "temperature": 0.2,
                    "max_tokens": 260,
                    "usage": {"include": True},
                }
            )
            self.last_usage = data.get("usage")
            content = (data["choices"][0].get("message") or {}).get("content", "")
            return sanitize_answer(content) or None
        except Exception:
            return None

    def understand(self, text: str, language: str) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        try:
            data = self._post(
                {
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": UNDERSTAND_SYSTEM_PROMPT},
                        {"role": "user", "content": f"Visitor question ({language}): {text}"},
                    ],
                    "temperature": 0.1,
                    "max_tokens": 200,
                    "response_format": {"type": "json_object"},
                    "usage": {"include": True},
                }
            )
            self.last_usage = data.get("usage")
            content = (data["choices"][0].get("message") or {}).get("content", "")
            parsed = json.loads(clean_assistant_text(content))
        except Exception:
            return None
        if not isinstance(parsed, dict) or parsed.get("intent") not in UNDERSTAND_ALLOWED_INTENTS:
            return None
        search_query = str(parsed.get("search_query") or "").strip() or text
        context_label = str(parsed.get("context_label") or "").strip() or None
        return {"intent": parsed["intent"], "search_query": search_query, "context_label": context_label}


def make_llm_client() -> OllamaClient:
    """Pick the chat/understand provider from config; both share one interface.

    `MUKUJO_KIOSK_LLM_PROVIDER=ollama|openrouter` (default ollama, so existing local runs
    and the whole test suite behave exactly as before). Keeping one factory means callers
    never branch on provider — see AGENTS §7.3 (provider abstraction) and §59.
    """
    provider = (os.environ.get("MUKUJO_KIOSK_LLM_PROVIDER") or "ollama").strip().lower()
    if provider in {"openrouter", "cloud"}:
        return OpenRouterClient()
    return OllamaClient()


class SessionStore:
    """Per-kiosk-session conversation memory with TTL expiry.

    Delegates to a ContentDB (SQLite) when one is passed in, so conversation context
    survives a server restart/crash instead of vanishing — see
    DATABASE_MIGRATION_PLAN.md Phase D. Falls back to the original in-memory dict when
    no db is given, so this class stays usable standalone (e.g. in isolated unit tests)
    without needing sqlite.
    """

    def __init__(self, db: Any | None = None, *, ttl_s: float = SESSION_TTL_S) -> None:
        self.db = db
        self.ttl_s = ttl_s
        self._sessions: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def _prune(self, now: float) -> None:
        expired = [sid for sid, session in self._sessions.items() if now - session["updated_at"] > self.ttl_s]
        for sid in expired:
            del self._sessions[sid]

    def get(self, session_id: str | None) -> dict[str, Any]:
        if self.db is not None:
            return self.db.get(session_id)
        empty = {"turns": [], "last_place_ids": []}
        if not session_id:
            return empty
        now = time.time()
        with self._lock:
            self._prune(now)
            session = self._sessions.get(session_id)
            if not session:
                return empty
            return {"turns": list(session["turns"]), "last_place_ids": list(session["last_place_ids"])}

    def update(self, session_id: str | None, *, user_text: str, answer_text: str, place_ids: list[str]) -> None:
        if self.db is not None:
            self.db.update(session_id, user_text=user_text, answer_text=answer_text, place_ids=place_ids)
            return
        if not session_id:
            return
        now = time.time()
        with self._lock:
            self._prune(now)
            session = self._sessions.setdefault(
                session_id, {"turns": [], "last_place_ids": [], "updated_at": now}
            )
            session["turns"].extend(
                [
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": answer_text},
                ]
            )
            session["turns"] = session["turns"][-(MAX_HISTORY_TURNS * 2):]
            if place_ids:
                session["last_place_ids"] = place_ids[:8]
            session["updated_at"] = now
