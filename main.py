# ============================================================
# NEAI ASTRA 7.8 ULTRA MAX
# PART 1/5 — CORE FOUNDATION
# ============================================================

from __future__ import annotations

import os
import sys
import re
import json
import time
import uuid
import math
import html
import asyncio
import hashlib
import logging
import sqlite3
import threading
import traceback

from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Any, Optional, Dict, List, Tuple
from contextlib import contextmanager
from collections import defaultdict

# ============================================================
# CONFIGURATION
# ============================================================

class Config:
    VERSION = "7.8 ULTRA MAX"
    NAME = "NEAI ASTRA"

    BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

    DATA_DIR = Path(os.getenv("ASTRA_DATA_DIR", "data"))
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    MAIN_DB = str(DATA_DIR / "astra_main.db")
    EVIDENCE_DB = str(DATA_DIR / "astra_evidence.db")
    GENESIS_DB = str(DATA_DIR / "astra_genesis.db")

    AI_API_KEY = os.getenv("AI_API_KEY", "").strip()
    AI_BASE_URL = os.getenv(
        "AI_BASE_URL",
        "https://api.openai.com/v1"
    ).rstrip("/")

    AI_MODEL = os.getenv("AI_MODEL", "gpt-4o-mini")

    REQUEST_TIMEOUT = int(os.getenv("REQUEST_TIMEOUT", "90"))
    MAX_HISTORY = int(os.getenv("MAX_HISTORY", "30"))
    MAX_REQUESTS_PER_MINUTE = int(
        os.getenv("MAX_REQUESTS_PER_MINUTE", "20")
    )

    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=getattr(logging, Config.LOG_LEVEL, logging.INFO),
    format=(
        "%(asctime)s | %(levelname)s | "
        "NEAI_ASTRA_78 | %(message)s"
    ),
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("NEAI_ASTRA_78")

logger.info("Starting %s version %s", Config.NAME, Config.VERSION)


# ============================================================
# GENERAL UTILITIES
# ============================================================

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_id(prefix: str = "astra") -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def make_hash(value: Any) -> str:
    if not isinstance(value, str):
        value = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            default=str
        )

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def safe_text(value: Any, limit: int = 20000) -> str:
    if value is None:
        return ""

    return str(value).strip()[:limit]


def normalize_text(value: str) -> str:
    value = safe_text(value).lower()
    value = re.sub(r"\s+", " ", value)
    value = re.sub(r"[^\w\s]", "", value)
    return value.strip()


def safe_json(value: Any, default=None):
    if default is None:
        default = {}

    try:
        if isinstance(value, (dict, list)):
            return value

        return json.loads(value)
    except Exception:
        return default


def json_dump(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        default=str
    )


def clamp(value: float, minimum=0.0, maximum=1.0) -> float:
    return max(minimum, min(maximum, float(value)))


# ============================================================
# SQLITE BASE CLASS
# ============================================================

class AstraSQLite:

    def __init__(self, path: str):
        self.path = path
        self.lock = threading.RLock()

        Path(path).parent.mkdir(
            parents=True,
            exist_ok=True
        )

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(
            self.path,
            timeout=30,
            check_same_thread=False
        )

        connection.row_factory = sqlite3.Row

        try:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=30000")

            yield connection
            connection.commit()

        except Exception:
            connection.rollback()
            raise

        finally:
            connection.close()

    def execute(self, query: str, params=()):
        with self.lock:
            with self.connect() as db:
                cursor = db.execute(query, params)
                return cursor.lastrowid

    def fetchone(self, query: str, params=()):
        with self.lock:
            with self.connect() as db:
                row = db.execute(query, params).fetchone()
                return dict(row) if row else None

    def fetchall(self, query: str, params=()):
        with self.lock:
            with self.connect() as db:
                rows = db.execute(query, params).fetchall()
                return [dict(row) for row in rows]

    def initialize(self):
        raise NotImplementedError


# ============================================================
# DATABASE 1 — ASTRA MAIN DATABASE
# ============================================================

class AstraMainDatabase(AstraSQLite):

    def initialize(self):
        with self.connect() as db:

            db.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    mode TEXT DEFAULT 'balanced',
                    created_at TEXT,
                    updated_at TEXT
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_messages_user
                ON messages(user_id, id);

                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    memory_key TEXT NOT NULL,
                    memory_value TEXT,
                    updated_at TEXT,
                    UNIQUE(user_id, memory_key)
                );

                CREATE TABLE IF NOT EXISTS user_settings (
                    user_id INTEGER PRIMARY KEY,
                    settings_json TEXT DEFAULT '{}',
                    updated_at TEXT
                );

                CREATE TABLE IF NOT EXISTS usage_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    action TEXT,
                    created_at TEXT
                );
            """)

        logger.info("ASTRA MAIN DATABASE initialized")

    def create_user(
        self,
        user_id: int,
        username: str = "",
        first_name: str = ""
    ):
        now = utc_now()

        self.execute("""
            INSERT INTO users (
                user_id, username, first_name,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username=excluded.username,
                first_name=excluded.first_name,
                updated_at=excluded.updated_at
        """, (user_id, username, first_name, now, now))

    def get_user(self, user_id: int):
        return self.fetchone(
            "SELECT * FROM users WHERE user_id=?",
            (user_id,)
        )

    def set_mode(self, user_id: int, mode: str):
        self.execute("""
            UPDATE users
            SET mode=?, updated_at=?
            WHERE user_id=?
        """, (mode, utc_now(), user_id))

    def get_mode(self, user_id: int) -> str:
        user = self.get_user(user_id)
        return user["mode"] if user else "balanced"

    def add_message(self, user_id: int, role: str, content: str):
        self.execute("""
            INSERT INTO messages (
                user_id, role, content, created_at
            )
            VALUES (?, ?, ?, ?)
        """, (user_id, role, safe_text(content), utc_now()))

    def get_history(self, user_id: int, limit=None):
        limit = limit or Config.MAX_HISTORY

        return self.fetchall("""
            SELECT role, content, created_at
            FROM messages
            WHERE user_id=?
            ORDER BY id DESC
            LIMIT ?
        """, (user_id, limit))[::-1]

    def clear_history(self, user_id: int):
        self.execute(
            "DELETE FROM messages WHERE user_id=?",
            (user_id,)
        )

    def set_memory(self, user_id: int, key: str, value: str):
        self.execute("""
            INSERT INTO memories (
                user_id, memory_key, memory_value, updated_at
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, memory_key)
            DO UPDATE SET
                memory_value=excluded.memory_value,
                updated_at=excluded.updated_at
        """, (user_id, key, value, utc_now()))

    def get_memories(self, user_id: int):
        return self.fetchall("""
            SELECT memory_key, memory_value, updated_at
            FROM memories
            WHERE user_id=?
            ORDER BY updated_at DESC
        """, (user_id,))


# ============================================================
# DATABASE 2 — ASTRA EVIDENCE DATABASE
# ============================================================

class AstraEvidenceDatabase(AstraSQLite):

    def initialize(self):
        with self.connect() as db:

            db.executescript("""
                CREATE TABLE IF NOT EXISTS evidence_sources (
                    id TEXT PRIMARY KEY,
                    url TEXT,
                    domain TEXT,
                    title TEXT,
                    source_type TEXT,
                    reliability REAL DEFAULT 0.5,
                    published_at TEXT,
                    collected_at TEXT,
                    content_hash TEXT UNIQUE,
                    metadata_json TEXT DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_evidence_domain
                ON evidence_sources(domain);

                CREATE TABLE IF NOT EXISTS evidence_claims (
                    id TEXT PRIMARY KEY,
                    claim TEXT NOT NULL,
                    normalized_claim TEXT NOT NULL,
                    claim_hash TEXT UNIQUE,
                    created_at TEXT
                );

                CREATE TABLE IF NOT EXISTS evidence_items (
                    id TEXT PRIMARY KEY,
                    claim_id TEXT,
                    source_id TEXT,
                    evidence_text TEXT,
                    confidence REAL DEFAULT 0.5,
                    verification_status TEXT DEFAULT 'unverified',
                    created_at TEXT,
                    FOREIGN KEY(claim_id)
                        REFERENCES evidence_claims(id),
                    FOREIGN KEY(source_id)
                        REFERENCES evidence_sources(id)
                );

                CREATE TABLE IF NOT EXISTS evidence_conflicts (
                    id TEXT PRIMARY KEY,
                    claim_a TEXT,
                    claim_b TEXT,
                    explanation TEXT,
                    status TEXT DEFAULT 'open',
                    created_at TEXT
                );

                CREATE TABLE IF NOT EXISTS evidence_history (
                    id TEXT PRIMARY KEY,
                    action TEXT,
                    object_id TEXT,
                    details_json TEXT,
                    created_at TEXT
                );
            """)

        logger.info("ASTRA EVIDENCE DATABASE initialized")

    def add_source(
        self,
        url: str,
        title: str = "",
        content: str = "",
        source_type: str = "web",
        reliability: float = 0.5,
        metadata=None
    ):
        url = safe_text(url, 3000)
        content_hash = make_hash(
            normalize_text(content) if content else url
        )

        existing = self.fetchone("""
            SELECT id FROM evidence_sources
            WHERE content_hash=?
        """, (content_hash,))

        if existing:
            return existing["id"], False

        source_id = make_id("source")
        domain = re.sub(r"^www\.", "", url.split("/")[2]) if "://" in url else ""

        self.execute("""
            INSERT INTO evidence_sources (
                id, url, domain, title, source_type,
                reliability, collected_at, content_hash,
                metadata_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            source_id,
            url,
            domain,
            safe_text(title, 1000),
            source_type,
            clamp(reliability),
            utc_now(),
            content_hash,
            json_dump(metadata or {})
        ))

        return source_id, True

    def add_claim(self, claim: str):
        normalized = normalize_text(claim)

        if not normalized:
            raise ValueError("Claim cannot be empty")

        claim_hash = make_hash(normalized)

        existing = self.fetchone("""
            SELECT id FROM evidence_claims
            WHERE claim_hash=?
        """, (claim_hash,))

        if existing:
            return existing["id"], False

        claim_id = make_id("claim")

        self.execute("""
            INSERT INTO evidence_claims (
                id, claim, normalized_claim,
                claim_hash, created_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            claim_id,
            safe_text(claim),
            normalized,
            claim_hash,
            utc_now()
        ))

        return claim_id, True

    def add_evidence(
        self,
        claim_id: str,
        source_id: str,
        evidence_text: str,
        confidence: float = 0.5,
        status: str = "unverified"
    ):
        item_id = make_id("evidence")

        self.execute("""
            INSERT INTO evidence_items (
                id, claim_id, source_id,
                evidence_text, confidence,
                verification_status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            item_id,
            claim_id,
            source_id,
            safe_text(evidence_text),
            clamp(confidence),
            status,
            utc_now()
        ))

        return item_id

    def search_claims(self, query: str, limit: int = 20):
        return self.fetchall("""
            SELECT * FROM evidence_claims
            WHERE normalized_claim LIKE ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (f"%{normalize_text(query)}%", limit))


# ============================================================
# DATABASE 3 — ASTRA GENESIS DATABASE
# ============================================================

class AstraGenesisDatabase(AstraSQLite):

    def initialize(self):
        with self.connect() as db:

            db.executescript("""
                CREATE TABLE IF NOT EXISTS genesis_knowledge (
                    id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    title TEXT,
                    content TEXT NOT NULL,
                    source TEXT,
                    provenance_json TEXT DEFAULT '{}',
                    content_hash TEXT UNIQUE,
                    confidence REAL DEFAULT 0.5,
                    verification_status TEXT DEFAULT 'unverified',
                    created_at TEXT,
                    updated_at TEXT,
                    last_verified_at TEXT,
                    stale INTEGER DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_genesis_category
                ON genesis_knowledge(category);

                CREATE INDEX IF NOT EXISTS idx_genesis_hash
                ON genesis_knowledge(content_hash);

                CREATE TABLE IF NOT EXISTS genesis_keywords (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    knowledge_id TEXT NOT NULL,
                    keyword TEXT NOT NULL,
                    FOREIGN KEY(knowledge_id)
                        REFERENCES genesis_knowledge(id)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_genesis_keyword
                ON genesis_keywords(keyword);

                CREATE TABLE IF NOT EXISTS genesis_relationships (
                    id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    relation_type TEXT,
                    weight REAL DEFAULT 0.5,
                    created_at TEXT,
                    UNIQUE(source_id, target_id, relation_type)
                );

                CREATE TABLE IF NOT EXISTS genesis_history (
                    id TEXT PRIMARY KEY,
                    knowledge_id TEXT,
                    action TEXT,
                    details_json TEXT,
                    created_at TEXT
                );
            """)

        logger.info("ASTRA GENESIS DATABASE initialized")

    def add_knowledge(
        self,
        category: str,
        content: str,
        source: str = "",
        title: str = "",
        confidence: float = 0.5,
        verification_status: str = "unverified",
        provenance=None
    ):
        content = safe_text(content)

        if not content:
            raise ValueError("Knowledge content cannot be empty")

        content_hash = make_hash(normalize_text(content))

        existing = self.fetchone("""
            SELECT id FROM genesis_knowledge
            WHERE content_hash=?
        """, (content_hash,))

        if existing:
            return existing["id"], False

        knowledge_id = make_id("genesis")
        now = utc_now()

        self.execute("""
            INSERT INTO genesis_knowledge (
                id, category, title, content,
                source, provenance_json, content_hash,
                confidence, verification_status,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            knowledge_id,
            safe_text(category, 100) or "general",
            safe_text(title, 500),
            content,
            safe_text(source, 3000),
            json_dump(provenance or {}),
            content_hash,
            clamp(confidence),
            safe_text(verification_status, 50),
            now,
            now
        ))

        words = set(
            word for word in normalize_text(content).split()
            if len(word) >= 3
        )

        for word in words:
            self.execute("""
                INSERT INTO genesis_keywords (
                    knowledge_id, keyword
                )
                VALUES (?, ?)
            """, (knowledge_id, word))

        self.execute("""
            INSERT INTO genesis_history (
                id, knowledge_id, action,
                details_json, created_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            make_id("history"),
            knowledge_id,
            "created",
            "{}",
            now
        ))

        return knowledge_id, True

    def search(self, query: str, limit: int = 20):
        words = [
            w for w in normalize_text(query).split()
            if len(w) >= 3
        ]

        if not words:
            return []

        conditions = " OR ".join(
            ["keyword = ?" for _ in words]
        )

        return self.fetchall(f"""
            SELECT k.*,
                   COUNT(DISTINCT g.keyword) AS matches
            FROM genesis_knowledge k
            JOIN genesis_keywords g
              ON g.knowledge_id = k.id
            WHERE {conditions}
            GROUP BY k.id
            ORDER BY matches DESC, k.confidence DESC
            LIMIT ?
        """, tuple(words) + (limit,))

    def add_relationship(
        self,
        source_id: str,
        target_id: str,
        relation_type: str,
        weight: float = 0.5
    ):
        if source_id == target_id:
            return False

        self.execute("""
            INSERT OR IGNORE INTO genesis_relationships (
                id, source_id, target_id,
                relation_type, weight, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            make_id("relation"),
            source_id,
            target_id,
            safe_text(relation_type, 100),
            clamp(weight),
            utc_now()
        ))

        return True

    def mark_stale(self, days: int = 180):
        cutoff = (
            datetime.now(timezone.utc) -
            timedelta(days=days)
        ).isoformat()

        self.execute("""
            UPDATE genesis_knowledge
            SET stale=1
            WHERE updated_at < ?
        """, (cutoff,))


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

database = AstraMainDatabase(Config.MAIN_DB)
evidence_database = AstraEvidenceDatabase(Config.EVIDENCE_DB)
genesis_database = AstraGenesisDatabase(Config.GENESIS_DB)


def initialize_astra_databases():
    database.initialize()
    evidence_database.initialize()
    genesis_database.initialize()

    logger.info("All three ASTRA databases initialized")

    return True


# ============================================================
# REQUEST LIMITER
# ============================================================

class AstraRequestLimiter:

    def __init__(self, limit: int = 20):
        self.limit = limit
        self.requests = defaultdict(list)
        self.lock = threading.Lock()

    def check(self, user_id: int) -> bool:
        now = time.time()

        with self.lock:
            history = self.requests[user_id]

            history[:] = [
                timestamp for timestamp in history
                if now - timestamp < 60
            ]

            if len(history) >= self.limit:
                return False

            history.append(now)
            return True


request_limiter = AstraRequestLimiter(
    Config.MAX_REQUESTS_PER_MINUTE
)


# ============================================================
# MEMORY ENGINE FOUNDATION
# ============================================================

class AstraMemoryEngine:

    def __init__(self, db: AstraMainDatabase):
        self.db = db

    def remember(self, user_id: int, key: str, value: str):
        self.db.set_memory(
            user_id,
            safe_text(key, 200),
            safe_text(value, 5000)
        )

    def recall(self, user_id: int):
        return self.db.get_memories(user_id)

    def build_memory_context(self, user_id: int):
        memories = self.recall(user_id)

        if not memories:
            return ""

        return "\n".join(
            f"{item['memory_key']}: {item['memory_value']}"
            for item in memories
        )


memory_engine = AstraMemoryEngine(database)


# ============================================================
# PART 1 END
# Next: PART 2 — ASTRA AI CORE
# ============================================================
# ============================================================
# NEAI ASTRA 7.8 ULTRA MAX
# PART 2/5 — ASTRA AI CORE
# ============================================================

import aiohttp
from dataclasses import dataclass, field


# ============================================================
# AI PROVIDER CONFIGURATION
# ============================================================

@dataclass
class AIProvider:
    name: str
    base_url: str
    api_key: str
    model: str
    priority: int = 1
    enabled: bool = True
    timeout: int = 90
    headers: dict = field(default_factory=dict)


class AstraProviderManager:

    def __init__(self):
        self.providers = []
        self.current_provider = None
        self.lock = asyncio.Lock()

        self.load_providers()

    def load_providers(self):
        providers_json = os.getenv("ASTRA_AI_PROVIDERS", "")

        if providers_json:
            try:
                raw = json.loads(providers_json)

                for item in raw:
                    provider = AIProvider(
                        name=item["name"],
                        base_url=item["base_url"].rstrip("/"),
                        api_key=item["api_key"],
                        model=item["model"],
                        priority=int(item.get("priority", 1)),
                        enabled=bool(item.get("enabled", True)),
                        timeout=int(item.get("timeout", 90))
                    )

                    self.providers.append(provider)

            except Exception:
                logger.exception("Provider configuration error")

        if Config.AI_API_KEY:
            self.providers.append(
                AIProvider(
                    name="primary",
                    base_url=Config.AI_BASE_URL,
                    api_key=Config.AI_API_KEY,
                    model=Config.AI_MODEL,
                    priority=1
                )
            )

        self.providers.sort(key=lambda x: x.priority)

        logger.info(
            "ASTRA AI providers loaded: %s",
            len(self.providers)
        )

    def available(self):
        return [
            provider
            for provider in self.providers
            if provider.enabled and provider.api_key
        ]

    def select(self, exclude=None):
        exclude = exclude or set()

        for provider in self.available():
            if provider.name not in exclude:
                return provider

        return None


provider_manager = AstraProviderManager()


# ============================================================
# AI HTTP CLIENT
# ============================================================

class AstraHTTPClient:

    def __init__(self):
        self.session = None

    async def get_session(self):
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(
                total=Config.REQUEST_TIMEOUT
            )

            connector = aiohttp.TCPConnector(
                limit=30,
                ttl_dns_cache=300
            )

            self.session = aiohttp.ClientSession(
                timeout=timeout,
                connector=connector
            )

        return self.session

    async def post_json(self, url, payload, headers=None, timeout=90):
        session = await self.get_session()

        request_timeout = aiohttp.ClientTimeout(total=timeout)

        async with session.post(
            url,
            json=payload,
            headers=headers or {},
            timeout=request_timeout
        ) as response:

            text_response = await response.text()

            if response.status >= 400:
                raise RuntimeError(
                    f"AI HTTP {response.status}: "
                    f"{text_response[:1000]}"
                )

            try:
                return json.loads(text_response)
            except json.JSONDecodeError:
                raise RuntimeError("AI returned invalid JSON")

    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()
            self.session = None


http_client = AstraHTTPClient()


# ============================================================
# AI MODES
# ============================================================

AI_MODES = {
    "balanced": {
        "name": "Balanced",
        "temperature": 0.65,
        "max_tokens": 2500,
        "depth": 2
    },

    "smart": {
        "name": "Smart",
        "temperature": 0.35,
        "max_tokens": 3500,
        "depth": 3
    },

    "expert": {
        "name": "Expert",
        "temperature": 0.25,
        "max_tokens": 4500,
        "depth": 4
    },

    "creative": {
        "name": "Creative",
        "temperature": 0.9,
        "max_tokens": 3000,
        "depth": 2
    },

    "research": {
        "name": "Research",
        "temperature": 0.2,
        "max_tokens": 5000,
        "depth": 5
    },

    "coding": {
        "name": "Coding",
        "temperature": 0.2,
        "max_tokens": 5000,
        "depth": 4
    },

    "logic": {
        "name": "Logic",
        "temperature": 0.15,
        "max_tokens": 3500,
        "depth": 5
    }
}


MODE_PROMPTS = {
    "balanced": (
        "Ты NeAI ASTRA. Отвечай понятно, точно и полезно. "
        "Не выдумывай факты."
    ),

    "smart": (
        "Работай как интеллектуальный аналитик. "
        "Учитывай контекст, проверяй логику, "
        "сравнивай возможные решения."
    ),

    "expert": (
        "Работай на экспертном уровне. "
        "Давай структурированные, глубокие ответы. "
        "Разделяй факты, выводы и предположения."
    ),

    "creative": (
        "Предлагай оригинальные решения и идеи. "
        "Сохраняй логическую последовательность."
    ),

    "research": (
        "Работай как исследователь. "
        "Разделяй подтверждённые сведения и гипотезы. "
        "Не называй неподтверждённое доказанным."
    ),

    "coding": (
        "Работай как опытный разработчик. "
        "Проверяй совместимость кода, ошибки, "
        "безопасность и крайние случаи."
    ),

    "logic": (
        "Используй строгий логический анализ. "
        "Проверяй предпосылки, причинно-следственные связи "
        "и противоречия."
    )
}


# ============================================================
# REQUEST COMPLEXITY ANALYZER
# ============================================================

class AstraComplexityAnalyzer:

    KEYWORDS = {
        "research", "исследуй", "анализ", "сравни",
        "докажи", "почему", "архитектура", "разработай",
        "оптимизируй", "сложный", "подробно",
        "программирование", "алгоритм", "стратегия"
    }

    def analyze(self, text: str) -> dict:
        text = safe_text(text)
        words = text.split()

        keyword_count = sum(
            1 for word in words
            if word.lower().strip(".,!?;:") in self.KEYWORDS
        )

        length_score = clamp(len(words) / 180)
        keyword_score = clamp(keyword_count / 5)

        question_score = 0.2 if "?" in text else 0.0

        complexity = clamp(
            length_score * 0.4 +
            keyword_score * 0.4 +
            question_score * 0.2
        )

        if complexity >= 0.75:
            level = "very_high"
        elif complexity >= 0.5:
            level = "high"
        elif complexity >= 0.25:
            level = "medium"
        else:
            level = "low"

        return {
            "score": complexity,
            "level": level,
            "word_count": len(words),
            "keyword_count": keyword_count
        }


complexity_analyzer = AstraComplexityAnalyzer()


# ============================================================
# PROMPT BUILDER
# ============================================================

class AstraPromptBuilder:

    SYSTEM_BASE = """
Ты — NeAI ASTRA 7.8 ULTRA MAX.

Твоя задача:
1. Правильно понимать запрос пользователя.
2. Учитывать предыдущий контекст.
3. Давать точные и полезные ответы.
4. Не выдумывать источники, цитаты и результаты проверок.
5. Признавать неопределённость.
6. Разделять факты, предположения и выводы.
7. При работе с кодом учитывать совместимость и безопасность.
8. Не утверждать, что ты выполнил действие, если оно не выполнено.
"""

    def build(
        self,
        user_id: int,
        question: str,
        mode: str = "balanced",
        additional_context: str = ""
    ) -> list:

        mode_data = AI_MODES.get(
            mode,
            AI_MODES["balanced"]
        )

        history = database.get_history(
            user_id,
            Config.MAX_HISTORY
        )

        memory_context = memory_engine.build_memory_context(
            user_id
        )

        system_prompt = (
            self.SYSTEM_BASE +
            "\n\nРЕЖИМ:\n" +
            MODE_PROMPTS.get(mode, MODE_PROMPTS["balanced"])
        )

        if memory_context:
            system_prompt += (
                "\n\nПАМЯТЬ ПОЛЬЗОВАТЕЛЯ:\n" +
                memory_context[:6000]
            )

        if additional_context:
            system_prompt += (
                "\n\nДОПОЛНИТЕЛЬНЫЙ КОНТЕКСТ:\n" +
                safe_text(additional_context, 10000)
            )

        messages = [
            {
                "role": "system",
                "content": system_prompt
            }
        ]

        for item in history:
            if item["role"] in ("user", "assistant"):
                messages.append({
                    "role": item["role"],
                    "content": item["content"]
                })

        messages.append({
            "role": "user",
            "content": safe_text(question)
        })

        return messages


prompt_builder = AstraPromptBuilder()


# ============================================================
# ASTRA AI CORE
# ============================================================

class AstraAICore:

    def __init__(self):
        self.provider_manager = provider_manager
        self.http = http_client
        self.prompt_builder = prompt_builder

        self.total_requests = 0
        self.successful_requests = 0
        self.failed_requests = 0

        self.stats_lock = threading.Lock()

    async def generate_with_provider(
        self,
        provider: AIProvider,
        messages: list,
        temperature: float = 0.5,
        max_tokens: int = 3000
    ) -> str:

        url = (
            provider.base_url.rstrip("/") +
            "/chat/completions"
        )

        headers = {
            "Authorization": f"Bearer {provider.api_key}",
            "Content-Type": "application/json"
        }

        headers.update(provider.headers or {})

        payload = {
            "model": provider.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens
        }

        result = await self.http.post_json(
            url,
            payload,
            headers=headers,
            timeout=provider.timeout
        )

        choices = result.get("choices", [])

        if not choices:
            raise RuntimeError("AI returned no choices")

        message = choices[0].get("message", {})
        content = message.get("content", "")

        if isinstance(content, list):
            content = "\n".join(
                str(item.get("text", ""))
                for item in content
                if isinstance(item, dict)
            )

        content = safe_text(content)

        if not content:
            raise RuntimeError("AI returned empty response")

        return content

    async def generate(
        self,
        messages: list,
        temperature: float = 0.5,
        max_tokens: int = 3000
    ) -> str:

        excluded = set()
        errors = []

        with self.stats_lock:
            self.total_requests += 1

        while True:
            provider = self.provider_manager.select(excluded)

            if provider is None:
                break

            try:
                answer = await self.generate_with_provider(
                    provider,
                    messages,
                    temperature,
                    max_tokens
                )

                with self.stats_lock:
                    self.successful_requests += 1

                logger.info(
                    "AI response generated using %s",
                    provider.name
                )

                return answer

            except asyncio.CancelledError:
                raise

            except Exception as error:
                excluded.add(provider.name)

                errors.append(
                    f"{provider.name}: {str(error)[:300]}"
                )

                logger.warning(
                    "Provider %s failed: %s",
                    provider.name,
                    error
                )

        with self.stats_lock:
            self.failed_requests += 1

        raise RuntimeError(
            "All configured AI providers failed: " +
            " | ".join(errors)
        )

    async def ask(
        self,
        user_id: int,
        question: str,
        mode: Optional[str] = None,
        additional_context: str = ""
    ) -> str:

        question = safe_text(question)

        if not question:
            raise ValueError("Empty question")

        if not database.get_user(user_id):
            database.create_user(user_id)

        selected_mode = mode or database.get_mode(user_id)

        if selected_mode not in AI_MODES:
            selected_mode = "balanced"

        mode_data = AI_MODES[selected_mode]

        analysis = complexity_analyzer.analyze(question)

        messages = self.prompt_builder.build(
            user_id=user_id,
            question=question,
            mode=selected_mode,
            additional_context=additional_context
        )

        # Adaptive depth instructions.
        if analysis["score"] >= 0.65:
            messages[0]["content"] += (
                "\n\nЗАДАЧА СЛОЖНАЯ. "
                "Проведи более тщательный анализ, "
                "рассмотри альтернативы и проверь выводы."
            )

        answer = await self.generate(
            messages=messages,
            temperature=mode_data["temperature"],
            max_tokens=mode_data["max_tokens"]
        )

        database.add_message(
            user_id,
            "user",
            question
        )

        database.add_message(
            user_id,
            "assistant",
            answer
        )

        return answer

    def diagnostics(self):
        return {
            "component": "ASTRA AI CORE",
            "providers": len(
                self.provider_manager.available()
            ),
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "success_rate": (
                round(
                    self.successful_requests /
                    max(1, self.total_requests),
                    4
                )
            )
        }


# ============================================================
# AI CORE INSTANCE
# ============================================================

astra_ai = AstraAICore()

# Compatibility aliases for future components.
brain = astra_ai


async def ask_astra(
    user_id: int,
    question: str,
    mode: Optional[str] = None,
    additional_context: str = ""
):
    return await astra_ai.ask(
        user_id=user_id,
        question=question,
        mode=mode,
        additional_context=additional_context
    )


# ============================================================
# PART 2 END
# Next: PART 3 — OMEGA CORE, COUNCIL, TRUTH ENGINE
# ============================================================
# ============================================================
# NEAI ASTRA 7.8 ULTRA MAX
# PART 3/5 — OMEGA CORE + MULTI-AGENT COUNCIL
# + UNIFIED TRUTH ENGINE
# ============================================================

import re
import json
import asyncio
import hashlib
from datetime import datetime, timezone
from collections import defaultdict


# ============================================================
# ASTRA ANALYSIS UTILITIES
# ============================================================

def astra_now():
    return datetime.now(timezone.utc).isoformat()


def astra_normalize_text(text):
    text = str(text or "").lower().strip()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[^\w\s\-]", "", text)
    return text


def astra_text_hash(text):
    return hashlib.sha256(
        astra_normalize_text(text).encode("utf-8")
    ).hexdigest()


def astra_extract_sentences(text):
    if not text:
        return []

    sentences = re.split(
        r"(?<=[.!?])\s+|\n+",
        str(text)
    )

    return [
        item.strip()
        for item in sentences
        if len(item.strip()) > 15
    ]


def astra_extract_keywords(text):
    stop_words = {
        "это", "как", "что", "для", "или", "при",
        "the", "and", "for", "with", "that", "this",
        "from", "have", "will", "your", "about"
    }

    words = re.findall(
        r"[a-zа-яё0-9_]{3,}",
        astra_normalize_text(text)
    )

    return list(dict.fromkeys(
        word for word in words
        if word not in stop_words
    ))


# ============================================================
# ASTRA CLAIM NORMALIZER
# ============================================================

class AstraClaimNormalizer:

    def normalize(self, claim):
        claim = str(claim or "").strip()

        return re.sub(
            r"\s+",
            " ",
            claim
        )

    def fingerprint(self, claim):
        return astra_text_hash(
            self.normalize(claim)
        )

    def extract(self, text):
        results = []
        seen = set()

        for sentence in astra_extract_sentences(text):
            normalized = self.normalize(sentence)

            fingerprint = self.fingerprint(normalized)

            if fingerprint in seen:
                continue

            seen.add(fingerprint)

            results.append({
                "claim": normalized,
                "fingerprint": fingerprint,
                "keywords": astra_extract_keywords(
                    normalized
                )
            })

        return results


claim_normalizer = AstraClaimNormalizer()


# ============================================================
# ASTRA SOURCE RELIABILITY ENGINE
# ============================================================

class AstraSourceReliability:

    DEFAULT_RELIABILITY = {
        "official": 0.95,
        "academic": 0.93,
        "scientific": 0.94,
        "government": 0.92,
        "news": 0.75,
        "documentation": 0.88,
        "community": 0.55,
        "unknown": 0.40
    }

    def classify(self, source_type):
        source_type = str(
            source_type or "unknown"
        ).lower()

        for key in self.DEFAULT_RELIABILITY:
            if key in source_type:
                return key

        return "unknown"

    def score(
        self,
        source_type="unknown",
        confidence=0.5,
        freshness=1.0
    ):
        category = self.classify(source_type)

        base = self.DEFAULT_RELIABILITY[category]

        confidence = max(
            0.0,
            min(1.0, float(confidence))
        )

        freshness = max(
            0.0,
            min(1.0, float(freshness))
        )

        return round(
            base * 0.45
            + confidence * 0.35
            + freshness * 0.20,
            4
        )


source_reliability = AstraSourceReliability()


# ============================================================
# ASTRA UNIFIED TRUTH ENGINE
# ============================================================

class AstraUnifiedTruthEngine:

    def __init__(
        self,
        evidence_db=None,
        genesis_db=None
    ):
        self.evidence_db = evidence_db
        self.genesis_db = genesis_db

        self.normalizer = AstraClaimNormalizer()
        self.reliability = AstraSourceReliability()

    def collect_claims(self, answers):
        grouped = {}

        for answer in answers:
            if not answer:
                continue

            text = answer.get("text", "")

            source = answer.get(
                "source",
                "unknown"
            )

            source_type = answer.get(
                "source_type",
                "unknown"
            )

            confidence = answer.get(
                "confidence",
                0.5
            )

            for item in self.normalizer.extract(text):

                fingerprint = item["fingerprint"]

                if fingerprint not in grouped:
                    grouped[fingerprint] = {
                        "claim": item["claim"],
                        "fingerprint": fingerprint,
                        "keywords": item["keywords"],
                        "sources": [],
                        "support": 0.0,
                        "source_count": 0
                    }

                reliability = self.reliability.score(
                    source_type=source_type,
                    confidence=confidence
                )

                grouped[fingerprint]["sources"].append({
                    "source": source,
                    "source_type": source_type,
                    "reliability": reliability
                })

        for item in grouped.values():

            item["source_count"] = len(
                item["sources"]
            )

            if item["sources"]:
                item["support"] = round(
                    sum(
                        x["reliability"]
                        for x in item["sources"]
                    ) / len(item["sources"]),
                    4
                )

        return list(grouped.values())

    def detect_conflicts(self, claims):
        conflicts = []

        contradiction_pairs = [
            ("не является", "является"),
            ("невозможно", "возможно"),
            ("не работает", "работает"),
            ("запрещено", "разрешено"),
            ("false", "true"),
            ("не поддерживает", "поддерживает")
        ]

        for i, first in enumerate(claims):

            first_text = astra_normalize_text(
                first["claim"]
            )

            first_words = set(
                first["keywords"]
            )

            for second in claims[i + 1:]:

                second_text = astra_normalize_text(
                    second["claim"]
                )

                second_words = set(
                    second["keywords"]
                )

                if not first_words or not second_words:
                    continue

                common = first_words & second_words

                similarity = (
                    len(common)
                    / max(
                        1,
                        len(first_words | second_words)
                    )
                )

                if similarity < 0.45:
                    continue

                opposite = any(
                    (
                        left in first_text
                        and right in second_text
                    )
                    or (
                        right in first_text
                        and left in second_text
                    )
                    for left, right in contradiction_pairs
                )

                if opposite:
                    conflicts.append({
                        "claim_a": first["claim"],
                        "claim_b": second["claim"],
                        "similarity": round(
                            similarity,
                            3
                        ),
                        "type": "possible_contradiction"
                    })

        return conflicts

    def calculate_confidence(self, claims, conflicts):

        if not claims:
            return 0.0

        average_support = sum(
            item["support"]
            for item in claims
        ) / len(claims)

        conflict_penalty = min(
            0.45,
            len(conflicts) * 0.08
        )

        corroboration = sum(
            min(item["source_count"], 3)
            for item in claims
        ) / max(1, len(claims) * 3)

        result = (
            average_support * 0.65
            + corroboration * 0.35
            - conflict_penalty
        )

        return round(
            max(0.0, min(1.0, result)),
            4
        )

    def synthesize(self, answers):

        claims = self.collect_claims(
            answers
        )

        conflicts = self.detect_conflicts(
            claims
        )

        confidence = self.calculate_confidence(
            claims,
            conflicts
        )

        supported = [
            item for item in claims
            if item["support"] >= 0.65
        ]

        uncertain = [
            item for item in claims
            if item["support"] < 0.65
        ]

        return {
            "claims": claims,
            "supported_claims": supported,
            "uncertain_claims": uncertain,
            "conflicts": conflicts,
            "confidence": confidence,
            "created_at": astra_now(),
            "status": (
                "supported"
                if confidence >= 0.75
                else "partially_supported"
                if confidence >= 0.45
                else "insufficient_evidence"
            )
        }

    def format_report(self, result):

        lines = [
            "ASTRA UNIFIED TRUTH REPORT",
            "",
            f"Статус: {result['status']}",
            (
                "Оценка подтверждённости: "
                f"{result['confidence'] * 100:.1f}%"
            ),
            "",
            "ПОДТВЕРЖДЁННЫЕ УТВЕРЖДЕНИЯ:"
        ]

        for item in result["supported_claims"][:15]:
            lines.append(
                "- " + item["claim"]
            )

        lines.extend([
            "",
            "НЕОПРЕДЕЛЁННЫЕ УТВЕРЖДЕНИЯ:"
        ])

        for item in result["uncertain_claims"][:10]:
            lines.append(
                "- " + item["claim"]
            )

        lines.extend([
            "",
            "ВОЗМОЖНЫЕ ПРОТИВОРЕЧИЯ:"
        ])

        for item in result["conflicts"][:10]:
            lines.append(
                "- "
                + item["claim_a"]
                + " <> "
                + item["claim_b"]
            )

        return "\n".join(lines)


astra_truth_engine = AstraUnifiedTruthEngine(
    evidence_db=evidence_database,
    genesis_db=genesis_database
)


# ============================================================
# ASTRA MULTI-AGENT COUNCIL
# ============================================================

class AstraCouncilAgent:

    def __init__(
        self,
        name,
        role,
        instructions
    ):
        self.name = name
        self.role = role
        self.instructions = instructions

    async def analyze(self, question, context=""):

        prompt = (
            "Ты являешься аналитическим агентом ASTRA.\n"
            f"Твоя роль: {self.role}\n"
            f"Инструкции: {self.instructions}\n\n"
            "Правила:\n"
            "- Не выдумывай факты.\n"
            "- Отделяй факты от предположений.\n"
            "- Указывай неопределённость.\n"
            "- Не выдавай отсутствие данных за доказательство.\n\n"
            f"Контекст:\n{context}\n\n"
            f"Задача:\n{question}"
        )

        try:
            response = await ask_astra(
                prompt,
                mode="analysis"
            )

            return {
                "agent": self.name,
                "role": self.role,
                "text": str(response),
                "success": True
            }

        except Exception as error:

            return {
                "agent": self.name,
                "role": self.role,
                "text": (
                    "Агент не смог завершить анализ: "
                    + str(error)
                ),
                "success": False
            }


class AstraMultiAgentCouncil:

    def __init__(self):

        self.agents = [

            AstraCouncilAgent(
                "RESEARCH",
                "Исследователь",
                "Определи, какие данные и доказательства необходимы."
            ),

            AstraCouncilAgent(
                "ANALYST",
                "Аналитик",
                "Разбери задачу на составляющие и найди закономерности."
            ),

            AstraCouncilAgent(
                "LOGIC",
                "Логик",
                "Проверь причинно-следственные связи и логические ошибки."
            ),

            AstraCouncilAgent(
                "TRUTH",
                "Проверяющий достоверность",
                "Выяви неподтверждённые утверждения и противоречия."
            ),

            AstraCouncilAgent(
                "CREATIVE",
                "Генератор решений",
                "Предложи альтернативные объяснения и решения."
            ),

            AstraCouncilAgent(
                "JUDGE",
                "Главный судья",
                "Оцени качество анализа и сформулируй осторожный вывод."
            )
        ]

    async def deliberate(
        self,
        question,
        context="",
        selected_agents=None
    ):

        agents = self.agents

        if selected_agents:
            agents = [
                agent for agent in agents
                if agent.name in selected_agents
            ]

        tasks = [
            agent.analyze(
                question,
                context
            )
            for agent in agents
        ]

        results = await asyncio.gather(
            *tasks,
            return_exceptions=True
        )

        normalized = []

        for result in results:

            if isinstance(result, Exception):

                normalized.append({
                    "agent": "UNKNOWN",
                    "text": str(result),
                    "success": False
                })

            else:
                normalized.append(result)

        return {
            "question": question,
            "agents": normalized,
            "successful_agents": sum(
                1 for item in normalized
                if item.get("success")
            ),
            "total_agents": len(normalized),
            "created_at": astra_now()
        }

    def compile_context(self, council_result):

        lines = []

        for agent in council_result["agents"]:

            lines.append(
                f"\n[{agent['agent']}]\n"
                f"{agent['text']}"
            )

        return "\n".join(lines)


astra_council = AstraMultiAgentCouncil()


# ============================================================
# ASTRA OMEGA CORE
# ============================================================

class AstraOmegaCore:

    def __init__(
        self,
        ai_core,
        council,
        truth_engine
    ):

        self.ai_core = ai_core
        self.council = council
        self.truth_engine = truth_engine

        self.analysis_counter = 0

    def create_plan(self, question):

        complexity = AstraComplexityAnalyzer().analyze(
            question
        )

        level = complexity.get(
            "level",
            "medium"
        )

        steps = [
            "Определить цель запроса",
            "Разобрать запрос на ключевые вопросы",
            "Определить необходимые данные",
            "Провести аналитическую проверку",
            "Проверить логическую согласованность",
            "Подготовить итоговый ответ"
        ]

        if level in ("high", "very_high", "complex"):
            steps.insert(
                3,
                "Выполнить многоагентный анализ"
            )

            steps.insert(
                4,
                "Сопоставить альтернативные гипотезы"
            )

        return {
            "question": question,
            "complexity": complexity,
            "steps": steps,
            "created_at": astra_now()
        }

    async def analyze(
        self,
        question,
        context="",
        use_council=True
    ):

        self.analysis_counter += 1

        plan = self.create_plan(
            question
        )

        council_result = None
        council_context = ""

        if use_council:

            council_result = await self.council.deliberate(
                question,
                context=context
            )

            council_context = (
                self.council.compile_context(
                    council_result
                )
            )

        combined_context = (
            context
            + "\n\n"
            + council_context
        )

        final_prompt = (
            "Ты — ASTRA OMEGA CORE.\n"
            "Подготовь итоговый аналитический ответ.\n\n"
            "Требования:\n"
            "1. Отвечай непосредственно на вопрос.\n"
            "2. Учитывай выводы аналитических агентов.\n"
            "3. Не придумывай источники и доказательства.\n"
            "4. Разделяй подтверждённое и предположительное.\n"
            "5. Если данных недостаточно, скажи об этом.\n"
            "6. Указывай противоречия.\n\n"
            f"План:\n{json.dumps(plan, ensure_ascii=False)}\n\n"
            f"Контекст:\n{combined_context}\n\n"
            f"Вопрос:\n{question}"
        )

        answer = await ask_astra(
            final_prompt,
            mode="analysis"
        )

        return {
            "answer": str(answer),
            "plan": plan,
            "council": council_result,
            "analysis_id": (
                "OMEGA-"
                + hashlib.sha256(
                    (
                        question
                        + astra_now()
                    ).encode("utf-8")
                ).hexdigest()[:16]
            ),
            "created_at": astra_now()
        }


astra_omega = AstraOmegaCore(
    ai_core=astra_ai,
    council=astra_council,
    truth_engine=astra_truth_engine
)


# ============================================================
# ASTRA OMEGA PUBLIC INTERFACE
# ============================================================

async def omega_analyze(
    question,
    context="",
    use_council=True
):

    return await astra_omega.analyze(
        question=question,
        context=context,
        use_council=use_council
    )


async def omega_answer(
    question,
    context="",
    use_council=True
):

    result = await omega_analyze(
        question,
        context,
        use_council
    )

    return result["answer"]


def omega_truth_report(answers):

    result = astra_truth_engine.synthesize(
        answers
    )

    return astra_truth_engine.format_report(
        result
    )


# ============================================================
# END OF PART 3/5
# ============================================================
# ============================================================
# NEAI ASTRA 7.8 ULTRA MAX
# PART 4/5 — DEEP RESEARCH 2.0
# META INTELLIGENCE
# KNOWLEDGE EVOLUTION
# CODE LAB
# ============================================================

import ast
import time
import textwrap
from urllib.parse import urlparse


# ============================================================
# ASTRA DEEP RESEARCH 2.0
# ============================================================

class AstraDeepResearch:

    def __init__(
        self,
        ai_core,
        truth_engine,
        genesis_db,
        evidence_db
    ):
        self.ai_core = ai_core
        self.truth_engine = truth_engine
        self.genesis_db = genesis_db
        self.evidence_db = evidence_db

        self.max_research_rounds = 4
        self.max_queries_per_round = 5

    async def generate_research_questions(
        self,
        question
    ):

        prompt = (
            "Разбей запрос на исследовательские вопросы.\n"
            "Создай не более пяти конкретных вопросов.\n"
            "Верни только JSON-массив строк.\n\n"
            f"Запрос: {question}"
        )

        response = await ask_astra(
            prompt,
            mode="analysis"
        )

        try:
            match = re.search(
                r"\[[\s\S]*\]",
                str(response)
            )

            if match:
                data = json.loads(match.group(0))

                if isinstance(data, list):
                    return [
                        str(item)
                        for item in data[:5]
                    ]

        except Exception:
            pass

        return [question]

    async def analyze_research_material(
        self,
        question,
        materials
    ):

        prompt = (
            "Ты выполняешь глубокое исследование ASTRA.\n"
            "Проанализируй предоставленные материалы.\n"
            "Не выдумывай отсутствующие источники.\n"
            "Выдели факты, гипотезы, противоречия и пробелы.\n"
            "Укажи, какие выводы нельзя подтвердить.\n\n"
            f"Основной вопрос:\n{question}\n\n"
            "Материалы:\n"
            + json.dumps(
                materials,
                ensure_ascii=False
            )
        )

        return await ask_astra(
            prompt,
            mode="research"
        )

    async def research(
        self,
        question,
        materials=None,
        rounds=2
    ):

        materials = list(materials or [])

        rounds = max(
            1,
            min(
                self.max_research_rounds,
                int(rounds)
            )
        )

        research_questions = (
            await self.generate_research_questions(
                question
            )
        )

        reports = []

        for round_number in range(1, rounds + 1):

            report = await self.analyze_research_material(
                question,
                materials
            )

            reports.append({
                "round": round_number,
                "report": str(report)
            })

            if round_number < rounds:

                followup_prompt = (
                    "Определи, какие дополнительные "
                    "вопросы нужно проверить.\n"
                    "Верни JSON-массив строк.\n\n"
                    f"Вопрос: {question}\n"
                    f"Предыдущий анализ: {report}"
                )

                try:
                    followup = await ask_astra(
                        followup_prompt,
                        mode="analysis"
                    )

                    match = re.search(
                        r"\[[\s\S]*\]",
                        str(followup)
                    )

                    if match:
                        extra = json.loads(
                            match.group(0)
                        )

                        research_questions.extend(
                            str(item)
                            for item in extra[:3]
                        )

                except Exception:
                    pass

        final_prompt = (
            "Составь итоговый отчёт исследования.\n"
            "Отдели подтверждённое от неподтверждённого.\n"
            "Не выдавай аналитические гипотезы за факты.\n\n"
            f"Вопрос: {question}\n\n"
            f"Вопросы исследования:\n"
            f"{json.dumps(research_questions, ensure_ascii=False)}\n\n"
            f"Результаты:\n"
            f"{json.dumps(reports, ensure_ascii=False)}"
        )

        final_report = await ask_astra(
            final_prompt,
            mode="research"
        )

        return {
            "question": question,
            "research_questions": list(
                dict.fromkeys(research_questions)
            ),
            "rounds": reports,
            "final_report": str(final_report),
            "materials_count": len(materials),
            "created_at": astra_now()
        }


astra_deep_research = AstraDeepResearch(
    ai_core=astra_ai,
    truth_engine=astra_truth_engine,
    genesis_db=genesis_database,
    evidence_db=evidence_database
)


async def deep_research(
    question,
    materials=None,
    rounds=2
):

    return await astra_deep_research.research(
        question=question,
        materials=materials,
        rounds=rounds
    )


# ============================================================
# ASTRA META INTELLIGENCE
# ============================================================

class AstraMetaIntelligence:

    def __init__(self, ai_core):
        self.ai_core = ai_core

        self.performance_history = []
        self.max_history = 500

    def record_performance(
        self,
        operation,
        success,
        duration=0,
        details=None
    ):

        record = {
            "operation": str(operation),
            "success": bool(success),
            "duration": float(duration),
            "details": str(details or ""),
            "timestamp": astra_now()
        }

        self.performance_history.append(
            record
        )

        if len(self.performance_history) > self.max_history:
            self.performance_history = (
                self.performance_history[-self.max_history:]
            )

    def get_statistics(self):

        total = len(
            self.performance_history
        )

        successful = sum(
            1
            for item in self.performance_history
            if item["success"]
        )

        average_duration = (
            sum(
                item["duration"]
                for item in self.performance_history
            ) / total
            if total else 0
        )

        return {
            "total_operations": total,
            "successful_operations": successful,
            "failed_operations": total - successful,
            "success_rate": round(
                successful / total,
                4
            ) if total else 0,
            "average_duration": round(
                average_duration,
                3
            )
        }

    async def evaluate_answer(
        self,
        question,
        answer
    ):

        prompt = (
            "Выполни метаоценку ответа ASTRA.\n"
            "Оцени:\n"
            "- соответствие вопросу;\n"
            "- логичность;\n"
            "- полноту;\n"
            "- ясность;\n"
            "- неопределённость;\n"
            "- возможные ошибки.\n\n"
            "Верни JSON с полями:\n"
            "score, strengths, weaknesses, improvements.\n\n"
            f"Вопрос: {question}\n"
            f"Ответ: {answer}"
        )

        response = await ask_astra(
            prompt,
            mode="analysis"
        )

        try:
            match = re.search(
                r"\{[\s\S]*\}",
                str(response)
            )

            if match:
                result = json.loads(
                    match.group(0)
                )

                if isinstance(result, dict):
                    return result

        except Exception:
            pass

        return {
            "score": None,
            "strengths": [],
            "weaknesses": [
                "Не удалось получить структурированную оценку."
            ],
            "improvements": []
        }

    async def improve_answer(
        self,
        question,
        answer,
        evaluation
    ):

        prompt = (
            "Улучши ответ, учитывая оценку.\n"
            "Не добавляй неподтверждённые факты.\n"
            "Сохрани полезные детали.\n\n"
            f"Вопрос: {question}\n"
            f"Исходный ответ: {answer}\n"
            "Оценка:\n"
            + json.dumps(
                evaluation,
                ensure_ascii=False
            )
        )

        return await ask_astra(
            prompt,
            mode="analysis"
        )


astra_meta = AstraMetaIntelligence(
    ai_core=astra_ai
)


# ============================================================
# ASTRA KNOWLEDGE EVOLUTION
# ============================================================

class AstraKnowledgeEvolution:

    def __init__(
        self,
        genesis_db,
        evidence_db
    ):

        self.genesis_db = genesis_db
        self.evidence_db = evidence_db

        self.ingestion_count = 0

    async def extract_knowledge(
        self,
        text,
        category="general",
        source=None
    ):

        prompt = (
            "Извлеки полезные знания из текста.\n"
            "Не добавляй сведения, которых нет в тексте.\n"
            "Верни JSON-массив объектов с полями:\n"
            "title, content, confidence, keywords.\n\n"
            f"Категория: {category}\n"
            f"Источник: {source or 'unknown'}\n"
            f"Текст:\n{text[:18000]}"
        )

        response = await ask_astra(
            prompt,
            mode="analysis"
        )

        try:
            match = re.search(
                r"\[[\s\S]*\]",
                str(response)
            )

            if match:
                data = json.loads(
                    match.group(0)
                )

                if isinstance(data, list):
                    return [
                        item
                        for item in data
                        if isinstance(item, dict)
                    ]

        except Exception:
            pass

        return []

    async def ingest(
        self,
        text,
        category="general",
        source=None,
        verification_status="unverified",
        provenance=None
    ):

        extracted = await self.extract_knowledge(
            text=text,
            category=category,
            source=source
        )

        added = []
        duplicates = []

        for item in extracted:

            title = str(
                item.get("title", "Knowledge")
            )[:300]

            content = str(
                item.get("content", "")
            ).strip()

            if not content:
                continue

            try:
                confidence = float(
                    item.get("confidence", 0.5)
                )

                confidence = max(
                    0.0,
                    min(1.0, confidence)
                )

            except (TypeError, ValueError):
                confidence = 0.5

            record_id, created = (
                self.genesis_db.add_knowledge(
                    category=category,
                    content=content,
                    source=source,
                    title=title,
                    confidence=confidence,
                    verification_status=verification_status,
                    provenance=provenance
                )
            )

            if created:
                added.append({
                    "id": record_id,
                    "title": title,
                    "category": category
                })

                self.ingestion_count += 1

            else:
                duplicates.append({
                    "title": title,
                    "record_id": record_id
                })

        return {
            "extracted": len(extracted),
            "added": added,
            "duplicates": duplicates,
            "added_count": len(added),
            "duplicate_count": len(duplicates),
            "created_at": astra_now()
        }

    async def refresh_knowledge(
        self,
        category,
        old_content,
        new_content,
        source=None
    ):

        prompt = (
            "Сравни старое и новое знание.\n"
            "Определи, содержит ли новое знание "
            "обновление, уточнение или противоречие.\n"
            "Не считай новое знание правильным "
            "только потому, что оно новее.\n\n"
            f"Старое:\n{old_content}\n\n"
            f"Новое:\n{new_content}"
        )

        comparison = await ask_astra(
            prompt,
            mode="analysis"
        )

        ingestion = await self.ingest(
            text=new_content,
            category=category,
            source=source,
            verification_status="requires_review",
            provenance={
                "operation": "knowledge_refresh",
                "comparison": str(comparison)
            }
        )

        return {
            "comparison": str(comparison),
            "ingestion": ingestion,
            "created_at": astra_now()
        }


astra_knowledge_evolution = AstraKnowledgeEvolution(
    genesis_db=genesis_database,
    evidence_db=evidence_database
)


async def astra_learn(
    text,
    category="general",
    source=None
):

    return await astra_knowledge_evolution.ingest(
        text=text,
        category=category,
        source=source,
        provenance={
            "method": "controlled_ingestion"
        }
    )


# ============================================================
# ASTRA CODE LAB
# ============================================================

class AstraCodeLab:

    SUPPORTED_LANGUAGES = {
        "python",
        "javascript",
        "typescript",
        "java",
        "kotlin",
        "go",
        "rust",
        "sql",
        "html",
        "css",
        "bash"
    }

    def __init__(self, ai_core):
        self.ai_core = ai_core

    def detect_language(self, code):

        code = str(code or "")

        if (
            "def " in code
            or "import " in code
            or "async def " in code
        ):
            return "python"

        if (
            "function " in code
            or "const " in code
            or "let " in code
        ):
            return "javascript"

        if "fun " in code and "kotlin" in code.lower():
            return "kotlin"

        if "SELECT " in code.upper():
            return "sql"

        return "unknown"

    def check_python_syntax(self, code):

        try:
            ast.parse(
                str(code)
            )

            return {
                "valid": True,
                "errors": []
            }

        except SyntaxError as error:

            return {
                "valid": False,
                "errors": [{
                    "line": error.lineno,
                    "column": error.offset,
                    "message": error.msg
                }]
            }

    async def review(
        self,
        code,
        language="auto"
    ):

        code = str(code or "")

        if not code.strip():
            return {
                "success": False,
                "error": "Пустой код."
            }

        if language == "auto":
            language = self.detect_language(
                code
            )

        syntax = None

        if language == "python":

            syntax = self.check_python_syntax(
                code
            )

        prompt = (
            "Ты — ASTRA CODE LAB.\n"
            "Проведи технический аудит кода.\n"
            "Найди ошибки, уязвимости и проблемы.\n"
            "Проверь архитектуру, производительность "
            "и читаемость.\n"
            "Не утверждай, что код запускался, "
            "если он фактически не запускался.\n\n"
            f"Язык: {language}\n"
            f"Синтаксическая проверка: {syntax}\n\n"
            f"Код:\n{code[:25000]}"
        )

        report = await ask_astra(
            prompt,
            mode="coding"
        )

        return {
            "success": True,
            "language": language,
            "syntax": syntax,
            "report": str(report),
            "created_at": astra_now()
        }

    async def generate_code(
        self,
        task,
        language="python"
    ):

        if language not in self.SUPPORTED_LANGUAGES:
            language = "python"

        prompt = (
            "Ты — ASTRA CODE LAB.\n"
            "Создай рабочий и понятный код.\n"
            "Не используй фиктивные библиотеки.\n"
            "Учитывай обработку ошибок.\n"
            "Добавляй комментарии к сложным участкам.\n"
            "Не заявляй о тестировании, если его не было.\n\n"
            f"Язык: {language}\n"
            f"Задача: {task}"
        )

        result = await ask_astra(
            prompt,
            mode="coding"
        )

        return str(result)

    async def explain_code(self, code):

        prompt = (
            "Подробно объясни код.\n"
            "Опиши архитектуру, функции, "
            "взаимодействия и потенциальные проблемы.\n\n"
            f"Код:\n{str(code)[:25000]}"
        )

        return await ask_astra(
            prompt,
            mode="analysis"
        )

    async def fix_code(
        self,
        code,
        error
    ):

        prompt = (
            "Исправь код с учётом ошибки.\n"
            "Сохрани существующую архитектуру.\n"
            "Не удаляй рабочие функции без необходимости.\n"
            "Верни исправленный код и кратко объясни изменения.\n\n"
            f"Ошибка:\n{error}\n\n"
            f"Код:\n{str(code)[:25000]}"
        )

        return await ask_astra(
            prompt,
            mode="coding"
        )


astra_code_lab = AstraCodeLab(
    ai_core=astra_ai
)


async def astra_code_review(
    code,
    language="auto"
):

    return await astra_code_lab.review(
        code,
        language
    )


async def astra_code_generate(
    task,
    language="python"
):

    return await astra_code_lab.generate_code(
        task,
        language
    )


async def astra_code_fix(
    code,
    error
):

    return await astra_code_lab.fix_code(
        code,
        error
    )


# ============================================================
# ASTRA PERFORMANCE MONITOR
# ============================================================

class AstraPerformanceMonitor:

    def __init__(self):
        self.operations = defaultdict(
            lambda: {
                "count": 0,
                "errors": 0,
                "total_time": 0.0
            }
        )

    def record(
        self,
        name,
        duration,
        success=True
    ):

        item = self.operations[name]

        item["count"] += 1
        item["total_time"] += float(duration)

        if not success:
            item["errors"] += 1

    def report(self):

        result = {}

        for name, item in self.operations.items():

            count = item["count"]

            result[name] = {
                "count": count,
                "errors": item["errors"],
                "average_time": round(
                    item["total_time"] / max(1, count),
                    3
                )
            }

        return result


astra_performance = AstraPerformanceMonitor()


# ============================================================
# END OF PART 4/5
# ============================================================
# ============================================================
# NEAI ASTRA 7.8 ULTRA MAX
# PART 5/5 — TELEGRAM + INTEGRATION + STARTUP
# ============================================================

import os
import asyncio
import logging
import traceback
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    CallbackQuery
)


# ============================================================
# TELEGRAM CONFIGURATION
# ============================================================

TELEGRAM_TOKEN = (
    os.getenv("TELEGRAM_BOT_TOKEN")
    or os.getenv("BOT_TOKEN")
)

if not TELEGRAM_TOKEN:
    raise RuntimeError(
        "Не задан TELEGRAM_BOT_TOKEN или BOT_TOKEN."
    )

bot = Bot(token=TELEGRAM_TOKEN)

dp = Dispatcher()

router = Router()

dp.include_router(router)


# ============================================================
# ASTRA USER SETTINGS
# ============================================================

ASTRA_USER_MODES = {
    "normal": "Обычный",
    "analysis": "Анализ",
    "research": "Исследование",
    "coding": "Программирование",
    "creative": "Творческий"
}

user_modes = {}


def get_user_mode(user_id):
    return user_modes.get(
        str(user_id),
        "normal"
    )


def set_user_mode(user_id, mode):

    if mode not in ASTRA_USER_MODES:
        return False

    user_modes[str(user_id)] = mode

    return True


# ============================================================
# ASTRA KEYBOARDS
# ============================================================

def main_keyboard():

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🧠 Анализ",
                    callback_data="mode_analysis"
                ),
                InlineKeyboardButton(
                    text="🔬 Исследование",
                    callback_data="mode_research"
                )
            ],
            [
                InlineKeyboardButton(
                    text="💻 Код",
                    callback_data="mode_coding"
                ),
                InlineKeyboardButton(
                    text="✨ Творчество",
                    callback_data="mode_creative"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⚙️ Настройки",
                    callback_data="astra_settings"
                )
            ]
        ]
    )


# ============================================================
# ASTRA USER REGISTRATION
# ============================================================

async def register_telegram_user(message):

    user = message.from_user

    if not user:
        return

    database.create_user(
        user_id=user.id,
        username=user.username,
        first_name=user.first_name
    )


# ============================================================
# ASTRA SAFE RESPONSE
# ============================================================

async def send_long_message(
    message,
    text,
    reply_markup=None
):

    text = str(text or "")

    max_length = 4000

    if not text:
        text = "Ответ пуст."

    chunks = [
        text[i:i + max_length]
        for i in range(
            0,
            len(text),
            max_length
        )
    ]

    for index, chunk in enumerate(chunks):

        await message.answer(
            chunk,
            reply_markup=(
                reply_markup
                if index == len(chunks) - 1
                else None
            )
        )


# ============================================================
# ASTRA MESSAGE PROCESSOR
# ============================================================

async def process_user_message(
    user_id,
    text,
    mode="normal"
):

    started = time.monotonic()

    success = False

    try:

        user_id = int(user_id)

        text = str(text).strip()

        if not text:
            return "Напиши текст запроса."

        if len(text) > 12000:
            return "Запрос слишком длинный. Максимум 12000 символов."

        if mode == "research":

            result = await deep_research(
                question=text,
                rounds=2
            )

            answer = result["final_report"]

        elif mode == "analysis":

            result = await omega_analyze(
                question=text,
                use_council=True
            )

            answer = result["answer"]

        elif mode == "coding":

            answer = await astra_code_generate(
                task=text,
                language="python"
            )

        else:

            answer = await ask_astra(
                text,
                mode=mode
            )

        success = True

        return str(answer)

    except Exception as error:

        logging.exception(
            "ASTRA message processing failed"
        )

        return (
            "Произошла ошибка при обработке запроса.\n"
            "Попробуй ещё раз позже.\n\n"
            f"Тип ошибки: {type(error).__name__}"
        )

    finally:

        duration = (
            time.monotonic() - started
        )

        astra_performance.record(
            "telegram_message",
            duration,
            success
        )

        astra_meta.record_performance(
            operation="telegram_message",
            success=success,
            duration=duration
        )


# ============================================================
# START COMMAND
# ============================================================

@router.message(CommandStart())
async def start_handler(message: Message):

    await register_telegram_user(message)

    await message.answer(
        "🧠 NEAI ASTRA 7.8 ULTRA MAX\n\n"
        "Система готова к работе.\n\n"
        "Доступны режимы:\n"
        "• Обычный интеллект\n"
        "• Глубокий анализ\n"
        "• Исследования\n"
        "• Программирование\n"
        "• Творческие задачи\n\n"
        "Напиши свой вопрос.",
        reply_markup=main_keyboard()
    )


# ============================================================
# HELP COMMAND
# ============================================================

@router.message(Command("help"))
async def help_handler(message: Message):

    await message.answer(
        "ASTRA 7.8 — команды:\n\n"
        "/start — главное меню\n"
        "/help — помощь\n"
        "/mode — текущий режим\n"
        "/normal — обычный режим\n"
        "/analysis — глубокий анализ\n"
        "/research — исследование\n"
        "/coding — программирование\n"
        "/learn — добавить знания из текста\n"
        "/codecheck — проверить Python-код\n"
        "/stats — статистика\n"
        "/diagnostics — диагностика системы"
    )


# ============================================================
# MODE COMMANDS
# ============================================================

@router.message(Command("mode"))
async def mode_handler(message: Message):

    mode = get_user_mode(
        message.from_user.id
    )

    await message.answer(
        "Текущий режим: "
        + ASTRA_USER_MODES.get(
            mode,
            mode
        )
    )


@router.message(Command("normal"))
async def normal_handler(message: Message):

    set_user_mode(
        message.from_user.id,
        "normal"
    )

    await message.answer(
        "Обычный режим включён."
    )


@router.message(Command("analysis"))
async def analysis_handler(message: Message):

    set_user_mode(
        message.from_user.id,
        "analysis"
    )

    await message.answer(
        "Режим глубокого анализа включён."
    )


@router.message(Command("research"))
async def research_handler(message: Message):

    set_user_mode(
        message.from_user.id,
        "research"
    )

    await message.answer(
        "Режим исследования включён."
    )


@router.message(Command("coding"))
async def coding_handler(message: Message):

    set_user_mode(
        message.from_user.id,
        "coding"
    )

    await message.answer(
        "Режим программирования включён."
    )


# ============================================================
# KEYBOARD CALLBACKS
# ============================================================

@router.callback_query(F.data.startswith("mode_"))
async def mode_callback(callback: CallbackQuery):

    mode = callback.data.replace(
        "mode_",
        ""
    )

    if set_user_mode(
        callback.from_user.id,
        mode
    ):

        await callback.answer(
            "Режим изменён."
        )

        await callback.message.answer(
            "Активирован режим: "
            + ASTRA_USER_MODES[mode]
        )

    else:

        await callback.answer(
            "Неизвестный режим.",
            show_alert=True
        )


@router.callback_query(F.data == "astra_settings")
async def settings_callback(callback: CallbackQuery):

    await callback.answer()

    await callback.message.answer(
        "⚙️ ASTRA SETTINGS\n\n"
        "Текущий режим: "
        + ASTRA_USER_MODES.get(
            get_user_mode(callback.from_user.id),
            "Обычный"
        )
    )


# ============================================================
# LEARN COMMAND
# ============================================================

@router.message(Command("learn"))
async def learn_handler(message: Message):

    if not message.from_user:
        return

    text = (
        message.text or ""
    ).partition(" ")[2].strip()

    if len(text) < 20:

        await message.answer(
            "Использование:\n"
            "/learn текст для добавления в базу"
        )

        return

    await message.answer(
        "Обрабатываю информацию..."
    )

    try:

        result = await astra_learn(
            text=text,
            category="user_submitted",
            source="telegram_user_submission"
        )

        await message.answer(
            "ASTRA GENESIS DATABASE\n\n"
            f"Извлечено: {result['extracted']}\n"
            f"Добавлено: {result['added_count']}\n"
            f"Дубликатов: {result['duplicate_count']}"
        )

    except Exception:

        logging.exception(
            "Knowledge ingestion failed"
        )

        await message.answer(
            "Не удалось добавить знания."
        )


# ============================================================
# CODE CHECK COMMAND
# ============================================================

@router.message(Command("codecheck"))
async def codecheck_handler(message: Message):

    text = (
        message.text or ""
    ).partition(" ")[2].strip()

    if not text:

        await message.answer(
            "Использование:\n"
            "/codecheck print('Hello')"
        )

        return

    result = await astra_code_review(
        text,
        language="python"
    )

    await send_long_message(
        message,
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        )
    )


# ============================================================
# STATISTICS COMMAND
# ============================================================

@router.message(Command("stats"))
async def stats_handler(message: Message):

    meta_stats = astra_meta.get_statistics()

    performance_stats = astra_performance.report()

    response = (
        "📊 ASTRA STATISTICS\n\n"
        f"Операций: {meta_stats['total_operations']}\n"
        f"Успешных: {meta_stats['successful_operations']}\n"
        f"Ошибок: {meta_stats['failed_operations']}\n"
        f"Успешность: {meta_stats['success_rate'] * 100:.1f}%\n"
        f"Среднее время: {meta_stats['average_duration']} сек.\n\n"
        "Производительность:\n"
        + json.dumps(
            performance_stats,
            ensure_ascii=False,
            indent=2
        )
    )

    await send_long_message(
        message,
        response
    )


# ============================================================
# DIAGNOSTICS
# ============================================================

def astra_diagnostics():

    report = {
        "system": "NEAI ASTRA 7.8 ULTRA MAX",
        "timestamp": astra_now(),
        "modules": {},
        "databases": {},
        "performance": astra_performance.report()
    }

    modules = {
        "AI CORE": astra_ai,
        "OMEGA CORE": astra_omega,
        "MULTI AGENT COUNCIL": astra_council,
        "UNIFIED TRUTH ENGINE": astra_truth_engine,
        "DEEP RESEARCH": astra_deep_research,
        "META INTELLIGENCE": astra_meta,
        "KNOWLEDGE EVOLUTION": astra_knowledge_evolution,
        "CODE LAB": astra_code_lab
    }

    for name, module in modules.items():

        report["modules"][name] = {
            "loaded": module is not None
        }

    databases = {
        "MAIN": database,
        "EVIDENCE": evidence_database,
        "GENESIS": genesis_database
    }

    for name, db in databases.items():

        report["databases"][name] = {
            "loaded": db is not None,
            "path": str(
                getattr(db, "path", "unknown")
            )
        }

    return report


@router.message(Command("diagnostics"))
async def diagnostics_handler(message: Message):

    report = astra_diagnostics()

    await send_long_message(
        message,
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2
        )
    )


# ============================================================
# GENERAL TEXT HANDLER
# ============================================================

@router.message(F.text)
async def text_handler(message: Message):

    if not message.from_user:
        return

    await register_telegram_user(message)

    text = (
        message.text or ""
    ).strip()

    if not text:
        return

    await bot.send_chat_action(
        message.chat.id,
        "typing"
    )

    mode = get_user_mode(
        message.from_user.id
    )

    answer = await process_user_message(
        user_id=message.from_user.id,
        text=text,
        mode=mode
    )

    await send_long_message(
        message,
        answer,
        reply_markup=main_keyboard()
    )


# ============================================================
# ASTRA STARTUP
# ============================================================

async def astra_startup():

    logging.info(
        "Initializing ASTRA databases..."
    )

    initialize_astra_databases()

    logging.info(
        "ASTRA databases initialized."
    )

    logging.info(
        "ASTRA modules loaded."
    )

    logging.info(
        "Telegram bot is starting."
    )


async def astra_shutdown():

    logging.info(
        "ASTRA shutdown initiated."
    )

    try:
        await bot.session.close()

    except Exception:
        logging.exception(
            "Bot session shutdown error"
        )


# ============================================================
# MAIN ENTRYPOINT
# ============================================================

async def main():

    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s | "
            "%(levelname)s | "
            "%(name)s | "
            "%(message)s"
        )
    )

    await astra_startup()

    try:

        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types()
        )

    finally:

        await astra_shutdown()


# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":

    try:

        asyncio.run(
            main()
        )

    except KeyboardInterrupt:

        logging.info(
            "ASTRA stopped manually."
        )

    except Exception:

        logging.critical(
            "ASTRA fatal startup error:\n%s",
            traceback.format_exc()
        )

        raise


# ============================================================
# END OF PART 5/5
# ============================================================
