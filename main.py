
import os
import re
import sys
import json
import uuid
import time
import math
import html
import hashlib
import logging
import asyncio
import sqlite3
import unicodedata
import traceback
import platform
import shutil
import csv
import io
import zipfile
import secrets
import threading
import inspect
import aiohttp
import xml.etree.ElementTree as ET

from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter, defaultdict
from contextlib import contextmanager
from typing import Any, Optional, Dict, List, Tuple
from urllib.parse import quote, urlparse


ASTRA_NAME = "NEAI ASTRA"
ASTRA_VERSION = "8.2 ULTRA MAX"
ASTRA_BUILD = "8201"
ASTRA_RELEASE = "2026-12-22"


class Config:
    BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
    ADMIN_IDS_RAW = os.getenv("ADMIN_IDS", "").strip()

    DATA_DIR = Path("./astra_data")
    BACKUP_DIR = DATA_DIR / "backups"
    LOG_DIR = DATA_DIR / "logs"
    EXPORT_DIR = DATA_DIR / "exports"
    CACHE_DIR = DATA_DIR / "cache"

    MAIN_DB = DATA_DIR / "astra_main.db"
    EVIDENCE_DB = DATA_DIR / "astra_evidence.db"
    GENESIS_DB = DATA_DIR / "astra_genesis.db"
    MEMORY_DB = DATA_DIR / "astra_memory.db"
    DATASET_DB = DATA_DIR / "astra_dataset.db"

    TARGET_SOURCES = 8000
    TARGET_KNOWLEDGE = 5000

    AGENT_COUNT = 12
    SEARCH_PROVIDER_TARGET = 12
    SEARCH_DIRECTIONS = 12

    MAX_QUERY_LENGTH = 5000
    MAX_TEXT_LENGTH = 50000
    MAX_RESULTS = 200
    MAX_CONCURRENCY = 20

    HTTP_TIMEOUT = 30
    PROVIDER_TIMEOUT = 25
    PROVIDER_RETRIES = 2
    CACHE_TTL = 300
    MAX_BACKUPS = 30

    EXTERNAL_AI_ENABLED = False

    PROVIDERS = {
        "openalex": True,
        "crossref": True,
        "europe_pmc": True,
        "arxiv": True,
        "datacite": True,
        "pubmed": True,
        "semantic_scholar": True,
        "openaire": True,
        "core": True,
        "open_library": True,
        "wikidata": True,
        "gdelt": True,
    }

    @classmethod
    def create_directories(cls):
        for path in (
            cls.DATA_DIR,
            cls.BACKUP_DIR,
            cls.LOG_DIR,
            cls.EXPORT_DIR,
            cls.CACHE_DIR,
        ):
            path.mkdir(parents=True, exist_ok=True)

    @classmethod
    def get_admin_ids(cls):
        result = set()
        for value in cls.ADMIN_IDS_RAW.split(","):
            value = value.strip()
            if value.isdigit():
                result.add(int(value))
        return result

    @classmethod
    def validate(cls):
        if not cls.BOT_TOKEN:
            raise RuntimeError(
                "Не задан BOT_TOKEN. Добавь токен Telegram-бота "
                "в переменные окружения."
            )


Config.create_directories()


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(
            Config.LOG_DIR / "astra.log",
            encoding="utf-8",
        ),
    ],
)

logger = logging.getLogger("NEAI_ASTRA")


def astra_now():
    return datetime.now(timezone.utc)


def astra_timestamp():
    return astra_now().isoformat()


def astra_parse_datetime(value):
    if not value:
        return None

    try:
        result = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )
        if result.tzinfo is None:
            result = result.replace(tzinfo=timezone.utc)
        return result
    except Exception:
        return None


def astra_normalize_text(value):
    value = unicodedata.normalize("NFKC", str(value or ""))
    value = value.lower()
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def astra_clean_text(value, limit=None):
    value = html.unescape(str(value or ""))
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value).strip()

    if limit:
        value = value[:limit]

    return value


def astra_extract_keywords(text, limit=30):
    words = re.findall(
        r"[a-zA-Zа-яА-ЯёЁ0-9]{3,}",
        astra_normalize_text(text),
    )

    stop_words = {
        "это", "как", "для", "или", "что", "при",
        "the", "and", "for", "with", "from", "that",
        "this", "are", "was", "were", "have", "has",
    }

    counts = Counter(
        word for word in words
        if word not in stop_words
    )

    return [word for word, _ in counts.most_common(limit)]


def astra_hash(value):
    return hashlib.sha256(
        astra_normalize_text(value).encode("utf-8")
    ).hexdigest()


def astra_generate_id(prefix="astra"):
    return f"{prefix}_{uuid.uuid4().hex}"


def astra_source_id(url, title, content):
    return astra_hash(
        url or f"{title or ''}|{content or ''}"
    )


def astra_knowledge_id(content):
    return astra_hash(content)


def astra_safe_json(value, default=None):
    try:
        return json.loads(value)
    except Exception:
        return default


def astra_json_dumps(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        default=str,
    )


def astra_escape_html(value):
    return html.escape(str(value or ""), quote=False)


def astra_clip(value, limit=500):
    value = str(value or "")
    if len(value) <= limit:
        return value
    return value[:limit - 3] + "..."


def astra_safe_filename(value):
    value = re.sub(
        r"[^a-zA-Zа-яА-ЯёЁ0-9._-]+",
        "_",
        str(value),
    )
    return value.strip("._")[:100] or "astra_file"


def astra_validate_query(query):
    query = astra_clean_text(query, Config.MAX_QUERY_LENGTH)
    if len(query) < 2:
        raise ValueError("Запрос слишком короткий.")
    return query


def astra_user_id(update):
    if not update or not update.effective_user:
        return None
    return update.effective_user.id


def astra_is_admin(user_id):
    return user_id in Config.get_admin_ids()


class AstraHealthMonitor:
    def __init__(self):
        self.started_at = time.time()
        self.modules = {}
        self.errors = Counter()
        self.last_errors = {}
        self.lock = threading.RLock()

    def register_module(self, name, status="ready"):
        with self.lock:
            self.modules[name] = {
                "status": status,
                "updated_at": astra_timestamp(),
            }

    def set_module_status(self, name, status):
        with self.lock:
            self.modules[name] = {
                "status": status,
                "updated_at": astra_timestamp(),
            }

    def error(self, module, message):
        with self.lock:
            self.errors[module] += 1
            self.last_errors[module] = {
                "message": astra_clip(message, 500),
                "time": astra_timestamp(),
            }

    def status(self):
        with self.lock:
            return {
                "uptime_seconds": int(time.time() - self.started_at),
                "modules": dict(self.modules),
                "errors": dict(self.errors),
                "last_errors": dict(self.last_errors),
            }


ASTRA_HEALTH = AstraHealthMonitor()


class AstraCore:
    def __init__(self):
        self.started_at = time.time()
        self.modules = {}
        self.initialized = False

    async def initialize(self):
        Config.create_directories()
        self.initialized = True
        ASTRA_HEALTH.register_module("core", "ready")
        logger.info(
            "%s %s initialized",
            ASTRA_NAME,
            ASTRA_VERSION,
        )

    def register_module(self, name, module):
        self.modules[name] = module
        ASTRA_HEALTH.register_module(name, "ready")

    def set_module_status(self, name, status):
        ASTRA_HEALTH.set_module_status(name, status)

    def module_status(self):
        return {
            name: "ready"
            for name in self.modules
        }

    def status(self):
        return {
            "name": ASTRA_NAME,
            "version": ASTRA_VERSION,
            "build": ASTRA_BUILD,
            "release": ASTRA_RELEASE,
            "initialized": self.initialized,
            "uptime_seconds": int(time.time() - self.started_at),
            "modules": self.module_status(),
            "health": ASTRA_HEALTH.status(),
        }


ASTRA_CORE = AstraCore()


def astra_core_self_test():
    checks = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "data_directory": Config.DATA_DIR.exists(),
        "token_configured": bool(Config.BOT_TOKEN),
        "external_ai_disabled": not Config.EXTERNAL_AI_ENABLED,
        "provider_target": Config.SEARCH_PROVIDER_TARGET,
        "agent_target": Config.AGENT_COUNT,
        "http_timeout": Config.HTTP_TIMEOUT,
        "provider_timeout": Config.PROVIDER_TIMEOUT,
        "provider_retries": Config.PROVIDER_RETRIES,
    }

    checks["passed"] = all([
        checks["data_directory"],
        checks["external_ai_disabled"],
    ])

    return checks


def astra_runtime_mode():
    return {
        "mode": "telegram",
        "external_ai": False,
        "internet_required": True,
        "storage": "local_sqlite",
        "persistent_disk": False,
    }


# END OF PART 1/10

class AstraDatabaseEngine:
    DATABASES = {
        "main": Config.MAIN_DB,
        "evidence": Config.EVIDENCE_DB,
        "genesis": Config.GENESIS_DB,
        "memory": Config.MEMORY_DB,
        "dataset": Config.DATASET_DB,
    }

    def __init__(self):
        self.initialized = False
        self.lock = threading.RLock()

    @contextmanager
    def connect(self, database="main"):
        if database not in self.DATABASES:
            raise ValueError(f"Unknown database: {database}")

        path = self.DATABASES[database]
        path.parent.mkdir(parents=True, exist_ok=True)

        connection = sqlite3.connect(
            str(path),
            timeout=30,
            check_same_thread=False,
        )
        connection.row_factory = sqlite3.Row

        try:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=NORMAL")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=30000")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self):
        Config.create_directories()

        schemas = {
            "main": [
                """CREATE TABLE IF NOT EXISTS sources (
                    id TEXT PRIMARY KEY,
                    url TEXT,
                    title TEXT,
                    content TEXT,
                    provider TEXT,
                    category TEXT,
                    content_hash TEXT UNIQUE,
                    published_at TEXT,
                    collected_at TEXT,
                    metadata TEXT
                )""",
                """CREATE TABLE IF NOT EXISTS knowledge (
                    id TEXT PRIMARY KEY,
                    title TEXT,
                    content TEXT,
                    category TEXT,
                    source_ids TEXT,
                    confidence REAL DEFAULT 0,
                    verified INTEGER DEFAULT 0,
                    created_at TEXT,
                    updated_at TEXT,
                    content_hash TEXT UNIQUE
                )""",
                """CREATE TABLE IF NOT EXISTS search_history (
                    id TEXT PRIMARY KEY,
                    user_id TEXT,
                    query TEXT,
                    mode TEXT,
                    results_count INTEGER DEFAULT 0,
                    created_at TEXT
                )""",
                """CREATE TABLE IF NOT EXISTS favorites (
                    id TEXT PRIMARY KEY,
                    user_id TEXT,
                    item_type TEXT,
                    item_id TEXT,
                    created_at TEXT,
                    UNIQUE(user_id, item_type, item_id)
                )""",
                """CREATE TABLE IF NOT EXISTS research_jobs (
                    id TEXT PRIMARY KEY,
                    user_id TEXT,
                    query TEXT,
                    mode TEXT,
                    status TEXT,
                    total_found INTEGER DEFAULT 0,
                    processed INTEGER DEFAULT 0,
                    errors INTEGER DEFAULT 0,
                    created_at TEXT,
                    updated_at TEXT
                )""",
            ],
            "evidence": [
                """CREATE TABLE IF NOT EXISTS evidence (
                    id TEXT PRIMARY KEY,
                    source_id TEXT,
                    claim TEXT,
                    evidence_text TEXT,
                    relevance REAL DEFAULT 0,
                    reliability REAL DEFAULT 0,
                    created_at TEXT
                )""",
                """CREATE TABLE IF NOT EXISTS claim_checks (
                    id TEXT PRIMARY KEY,
                    claim TEXT,
                    verdict TEXT,
                    confidence REAL DEFAULT 0,
                    evidence_ids TEXT,
                    conflicts TEXT,
                    checked_at TEXT
                )""",
                """CREATE TABLE IF NOT EXISTS source_relations (
                    id TEXT PRIMARY KEY,
                    source_a TEXT,
                    source_b TEXT,
                    relation TEXT,
                    confidence REAL DEFAULT 0,
                    created_at TEXT
                )""",
            ],
            "genesis": [
                """CREATE TABLE IF NOT EXISTS genesis_knowledge (
                    id TEXT PRIMARY KEY,
                    title TEXT,
                    content TEXT,
                    category TEXT,
                    source_ids TEXT,
                    confidence REAL DEFAULT 0,
                    verified INTEGER DEFAULT 0,
                    promoted INTEGER DEFAULT 0,
                    content_hash TEXT UNIQUE,
                    created_at TEXT,
                    updated_at TEXT
                )""",
                """CREATE TABLE IF NOT EXISTS evolution_log (
                    id TEXT PRIMARY KEY,
                    source_id TEXT,
                    knowledge_id TEXT,
                    action TEXT,
                    details TEXT,
                    created_at TEXT
                )""",
            ],
            "memory": [
                """CREATE TABLE IF NOT EXISTS user_memory (
                    id TEXT PRIMARY KEY,
                    user_id TEXT,
                    memory_key TEXT,
                    memory_value TEXT,
                    updated_at TEXT,
                    UNIQUE(user_id, memory_key)
                )""",
                """CREATE TABLE IF NOT EXISTS system_memory (
                    id TEXT PRIMARY KEY,
                    memory_key TEXT UNIQUE,
                    memory_value TEXT,
                    updated_at TEXT
                )""",
                """CREATE TABLE IF NOT EXISTS processed_sources (
                    source_id TEXT PRIMARY KEY,
                    job_id TEXT,
                    status TEXT,
                    error TEXT,
                    processed_at TEXT
                )""",
            ],
            "dataset": [
                """CREATE TABLE IF NOT EXISTS datasets (
                    id TEXT PRIMARY KEY,
                    name TEXT,
                    description TEXT,
                    category TEXT,
                    created_at TEXT
                )""",
                """CREATE TABLE IF NOT EXISTS dataset_records (
                    id TEXT PRIMARY KEY,
                    dataset_id TEXT,
                    record_type TEXT,
                    record_data TEXT,
                    content_hash TEXT,
                    created_at TEXT
                )""",
            ],
        }

        for database, statements in schemas.items():
            with self.connect(database) as connection:
                for statement in statements:
                    connection.execute(statement)

        self.initialized = True
        ASTRA_HEALTH.set_module_status("database", "ready")
        logger.info("All five ASTRA databases initialized.")

        return self.database_status()

    def count(self, database, table):
        allowed = {
            "main": {
                "sources", "knowledge", "search_history",
                "favorites", "research_jobs",
            },
            "evidence": {
                "evidence", "claim_checks", "source_relations",
            },
            "genesis": {
                "genesis_knowledge", "evolution_log",
            },
            "memory": {
                "user_memory", "system_memory", "processed_sources",
            },
            "dataset": {
                "datasets", "dataset_records",
            },
        }

        if database not in allowed or table not in allowed[database]:
            raise ValueError("Invalid database table.")

        with self.connect(database) as connection:
            result = connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()

            return int(result[0])

    def statistics(self):
        return {
            "sources": self.count("main", "sources"),
            "main_knowledge": self.count("main", "knowledge"),
            "genesis_knowledge": self.count(
                "genesis", "genesis_knowledge"
            ),
            "evidence": self.count("evidence", "evidence"),
            "processed_sources": self.count(
                "memory", "processed_sources"
            ),
            "datasets": self.count("dataset", "datasets"),
        }

    def database_status(self):
        result = {}

        for name, path in self.DATABASES.items():
            try:
                with self.connect(name) as connection:
                    connection.execute("SELECT 1")

                result[name] = {
                    "status": "online",
                    "file_exists": path.exists(),
                    "size_bytes": (
                        path.stat().st_size if path.exists() else 0
                    ),
                }

            except Exception as error:
                result[name] = {
                    "status": "error",
                    "error": str(error),
                }

        return result

    def save_source(self, source):
        title = astra_clean_text(source.get("title", ""), 1000)
        content = astra_clean_text(
            source.get("content", ""),
            Config.MAX_TEXT_LENGTH,
        )
        url = str(source.get("url", "")).strip()

        content_hash = astra_hash(
            url or f"{title}|{content}"
        )
        source_id = astra_source_id(url, title, content)

        try:
            with self.connect("main") as connection:
                existing = connection.execute(
                    """SELECT id FROM sources
                    WHERE content_hash = ?""",
                    (content_hash,),
                ).fetchone()

                if existing:
                    return {
                        "saved": False,
                        "duplicate": True,
                        "id": existing["id"],
                    }

                connection.execute(
                    """INSERT INTO sources (
                        id, url, title, content, provider,
                        category, content_hash, published_at,
                        collected_at, metadata
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        source_id,
                        url,
                        title,
                        content,
                        source.get("provider", ""),
                        source.get("category", "general"),
                        content_hash,
                        source.get("published_at"),
                        astra_timestamp(),
                        astra_json_dumps(
                            source.get("metadata", {})
                        ),
                    ),
                )

            return {
                "saved": True,
                "duplicate": False,
                "id": source_id,
            }

        except Exception as error:
            ASTRA_HEALTH.error("database", str(error))
            logger.exception("Source save failed")

            return {
                "saved": False,
                "duplicate": False,
                "error": str(error),
            }

    def get_sources(self, limit=100, offset=0):
        limit = max(1, min(int(limit), 1000))
        offset = max(0, int(offset))

        with self.connect("main") as connection:
            rows = connection.execute(
                """SELECT * FROM sources
                ORDER BY collected_at DESC
                LIMIT ? OFFSET ?""",
                (limit, offset),
            ).fetchall()

        return [dict(row) for row in rows]

    def save_genesis_knowledge(self, item):
        content = astra_clean_text(
            item.get("content", ""),
            Config.MAX_TEXT_LENGTH,
        )

        if len(content) < 30:
            return {
                "saved": False,
                "reason": "content_too_short",
            }

        content_hash = astra_hash(content)
        knowledge_id = astra_knowledge_id(content)

        with self.connect("genesis") as connection:
            existing = connection.execute(
                """SELECT id FROM genesis_knowledge
                WHERE content_hash = ?""",
                (content_hash,),
            ).fetchone()

            if existing:
                return {
                    "saved": False,
                    "duplicate": True,
                    "id": existing["id"],
                }

            connection.execute(
                """INSERT INTO genesis_knowledge (
                    id, title, content, category, source_ids,
                    confidence, verified, promoted, content_hash,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)""",
                (
                    knowledge_id,
                    astra_clean_text(item.get("title", ""), 1000),
                    content,
                    item.get("category", "general"),
                    astra_json_dumps(item.get("source_ids", [])),
                    float(item.get("confidence", 0)),
                    int(bool(item.get("verified", False))),
                    content_hash,
                    astra_timestamp(),
                    astra_timestamp(),
                ),
            )

        return {
            "saved": True,
            "duplicate": False,
            "id": knowledge_id,
        }

    def promote_genesis_knowledge(self, knowledge_id):
        with self.connect("genesis") as genesis:
            item = genesis.execute(
                """SELECT * FROM genesis_knowledge
                WHERE id = ?""",
                (knowledge_id,),
            ).fetchone()

            if not item:
                return False

            item = dict(item)

        if not item["verified"] or item["confidence"] < 0.8:
            return False

        with self.connect("main") as main:
            existing = main.execute(
                """SELECT id FROM knowledge
                WHERE content_hash = ?""",
                (item["content_hash"],),
            ).fetchone()

            if not existing:
                main.execute(
                    """INSERT INTO knowledge (
                        id, title, content, category, source_ids,
                        confidence, verified, created_at,
                        updated_at, content_hash
                    ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)""",
                    (
                        item["id"],
                        item["title"],
                        item["content"],
                        item["category"],
                        item["source_ids"],
                        item["confidence"],
                        astra_timestamp(),
                        astra_timestamp(),
                        item["content_hash"],
                    ),
                )

        with self.connect("genesis") as genesis:
            genesis.execute(
                """UPDATE genesis_knowledge
                SET promoted = 1, updated_at = ?
                WHERE id = ?""",
                (astra_timestamp(), knowledge_id),
            )

        return True

    def save_search_job(self, job):
        job_id = job.get("id") or astra_generate_id("job")

        with self.connect("main") as connection:
            connection.execute(
                """INSERT INTO research_jobs (
                    id, user_id, query, mode, status,
                    total_found, processed, errors,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    job_id,
                    str(job.get("user_id", "")),
                    job.get("query", ""),
                    job.get("mode", "normal"),
                    job.get("status", "running"),
                    int(job.get("total_found", 0)),
                    int(job.get("processed", 0)),
                    int(job.get("errors", 0)),
                    astra_timestamp(),
                    astra_timestamp(),
                ),
            )

        return job_id

    def update_search_job(self, job_id, **fields):
        allowed = {
            "status", "total_found", "processed", "errors",
        }

        updates = {
            key: value
            for key, value in fields.items()
            if key in allowed
        }

        if not updates:
            return False

        updates["updated_at"] = astra_timestamp()

        columns = ", ".join(
            f"{key} = ?" for key in updates
        )
        values = list(updates.values()) + [job_id]

        with self.connect("main") as connection:
            cursor = connection.execute(
                f"""UPDATE research_jobs
                SET {columns}
                WHERE id = ?""",
                values,
            )

            return cursor.rowcount > 0

    def mark_source_processed(
        self,
        source_id,
        job_id=None,
        status="processed",
        error=None,
    ):
        with self.connect("memory") as connection:
            connection.execute(
                """INSERT INTO processed_sources (
                    source_id, job_id, status, error, processed_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    job_id = excluded.job_id,
                    status = excluded.status,
                    error = excluded.error,
                    processed_at = excluded.processed_at""",
                (
                    source_id,
                    job_id,
                    status,
                    error,
                    astra_timestamp(),
                ),
            )

    def is_source_processed(self, source_id):
        with self.connect("memory") as connection:
            row = connection.execute(
                """SELECT status FROM processed_sources
                WHERE source_id = ?""",
                (source_id,),
            ).fetchone()

        return bool(
            row and row["status"] == "processed"
        )

    def save_search_history(
        self,
        user_id,
        query,
        mode,
        results_count,
    ):
        history_id = astra_generate_id("history")

        with self.connect("main") as connection:
            connection.execute(
                """INSERT INTO search_history (
                    id, user_id, query, mode,
                    results_count, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    history_id,
                    str(user_id),
                    query,
                    mode,
                    int(results_count),
                    astra_timestamp(),
                ),
            )

        return history_id


ASTRA_DB = AstraDatabaseEngine()

# END OF PART 2/10

class AstraSearchProvider:
    def __init__(self, name, search_function):
        self.name = name
        self.search_function = search_function
        self.stats = {
            "requests": 0,
            "success": 0,
            "errors": 0,
            "results": 0,
            "last_status": "not_started",
            "last_error": None,
        }

    async def search(self, session, query, limit=30):
        attempts = Config.PROVIDER_RETRIES + 1
        error = "Unknown error"

        for attempt in range(attempts):
            self.stats["requests"] += 1

            try:
                results = await asyncio.wait_for(
                    self.search_function(session, query, limit),
                    timeout=Config.PROVIDER_TIMEOUT,
                )

                results = results or []
                self.stats["success"] += 1
                self.stats["results"] += len(results)
                self.stats["last_status"] = "online"
                self.stats["last_error"] = None

                return results

            except asyncio.TimeoutError:
                error = "Provider timeout"

            except Exception as exc:
                error = str(exc)

            if attempt + 1 < attempts:
                await asyncio.sleep(0.5)

        self.stats["errors"] += 1
        self.stats["last_status"] = "error"
        self.stats["last_error"] = astra_clip(error, 300)

        logger.warning(
            "Provider %s failed: %s",
            self.name,
            error,
        )

        return []


class AstraSearchEngine:
    BASE_HEADERS = {
        "User-Agent": "NEAI-ASTRA/8.2 ResearchBot",
        "Accept": "application/json, application/xml, text/plain",
    }

    def __init__(self):
        self.providers = {}
        self.register_providers()

    def register(self, name, function):
        self.providers[name] = AstraSearchProvider(
            name,
            function,
        )

    def register_providers(self):
        self.register("OpenAlex", self.search_openalex)
        self.register("Crossref", self.search_crossref)
        self.register("Europe PMC", self.search_europe_pmc)
        self.register("arXiv", self.search_arxiv)
        self.register("DataCite", self.search_datacite)
        self.register("PubMed", self.search_pubmed)
        self.register("Semantic Scholar", self.search_semantic_scholar)
        self.register("OpenAIRE", self.search_openaire)
        self.register("CORE", self.search_core)
        self.register("Open Library", self.search_open_library)
        self.register("Wikidata", self.search_wikidata)
        self.register("GDELT", self.search_gdelt)

    async def get_json(
        self,
        session,
        url,
        params=None,
        headers=None,
    ):
        timeout = aiohttp.ClientTimeout(
            total=Config.HTTP_TIMEOUT,
            connect=10,
            sock_read=20,
        )

        async with session.get(
            url,
            params=params,
            headers=headers,
            timeout=timeout,
        ) as response:
            if response.status >= 400:
                raise RuntimeError(
                    f"HTTP {response.status}: "
                    f"{urlparse(str(response.url)).netloc}"
                )

            return await response.json(content_type=None)

    async def get_text(self, session, url, params=None):
        timeout = aiohttp.ClientTimeout(
            total=Config.HTTP_TIMEOUT,
            connect=10,
            sock_read=20,
        )

        async with session.get(
            url,
            params=params,
            timeout=timeout,
        ) as response:
            if response.status >= 400:
                raise RuntimeError(
                    f"HTTP {response.status}: "
                    f"{urlparse(str(response.url)).netloc}"
                )

            return await response.text()

    def normalize_result(
        self,
        title="",
        content="",
        url="",
        provider="",
        published_at=None,
        category="general",
        metadata=None,
    ):
        title = astra_clean_text(title, 1000)
        content = astra_clean_text(
            content,
            Config.MAX_TEXT_LENGTH,
        )
        url = str(url or "").strip()

        if not title and not content:
            return None

        return {
            "id": astra_source_id(url, title, content),
            "title": title or "Без названия",
            "content": content,
            "url": url,
            "provider": provider,
            "published_at": published_at,
            "category": category,
            "metadata": metadata or {},
        }

    async def search_openalex(self, session, query, limit):
        data = await self.get_json(
            session,
            "https://api.openalex.org/works",
            {
                "search": query,
                "per-page": min(limit, 100),
                "select": (
                    "id,doi,title,publication_date,"
                    "abstract_inverted_index,authorships"
                ),
            },
        )

        results = []

        for item in data.get("results", []):
            index = item.get("abstract_inverted_index") or {}
            positions = [
                position
                for values in index.values()
                for position in values
            ]

            words = [""] * (max(positions, default=-1) + 1)

            for word, word_positions in index.items():
                for position in word_positions:
                    words[position] = word

            abstract = " ".join(
                word for word in words if word
            )

            results.append(
                self.normalize_result(
                    title=item.get("title"),
                    content=abstract or (
                        "Аннотация отсутствует в метаданных OpenAlex."
                    ),
                    url=item.get("doi") or item.get("id"),
                    provider="OpenAlex",
                    published_at=item.get("publication_date"),
                    category="science",
                    metadata={
                        "authors": item.get("authorships", [])
                    },
                )
            )

        return [item for item in results if item]

    async def search_crossref(self, session, query, limit):
        data = await self.get_json(
            session,
            "https://api.crossref.org/works",
            {
                "query": query,
                "rows": min(limit, 100),
            },
        )

        results = []

        for item in data.get("message", {}).get("items", []):
            title = (item.get("title") or [""])[0]
            doi = item.get("DOI", "")

            results.append(
                self.normalize_result(
                    title=title,
                    content=item.get("abstract", "") or (
                        "Аннотация отсутствует в Crossref."
                    ),
                    url=(
                        f"https://doi.org/{doi}"
                        if doi else item.get("URL")
                    ),
                    provider="Crossref",
                    published_at=str(
                        item.get("published", {}).get(
                            "date-parts", [[""]]
                        )[0]
                    ),
                    category="science",
                    metadata={"type": item.get("type")},
                )
            )

        return [item for item in results if item]

    async def search_europe_pmc(self, session, query, limit):
        data = await self.get_json(
            session,
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
            {
                "query": query,
                "format": "json",
                "pageSize": min(limit, 100),
                "resultType": "core",
            },
        )

        results = []

        for item in data.get("resultList", {}).get("result", []):
            results.append(
                self.normalize_result(
                    title=item.get("title"),
                    content=item.get("abstractText", ""),
                    url=item.get("doi") or (
                        "https://europepmc.org/article/MED/"
                        + str(item.get("id", ""))
                    ),
                    provider="Europe PMC",
                    published_at=item.get("firstPublicationDate"),
                    category="medicine",
                    metadata={
                        "author": item.get("authorString")
                    },
                )
            )

        return [item for item in results if item]

    async def search_arxiv(self, session, query, limit):
        text = await self.get_text(
            session,
            "https://export.arxiv.org/api/query",
            {
                "search_query": f"all:{query}",
                "start": 0,
                "max_results": min(limit, 100),
            },
        )

        root = ET.fromstring(text)
        ns = {"a": "http://www.w3.org/2005/Atom"}

        results = []

        for entry in root.findall("a:entry", ns):
            title = entry.findtext(
                "a:title", default="", namespaces=ns
            )
            summary = entry.findtext(
                "a:summary", default="", namespaces=ns
            )
            link = entry.find("a:id", ns)

            results.append(
                self.normalize_result(
                    title=title,
                    content=summary,
                    url=link.text if link is not None else "",
                    provider="arXiv",
                    published_at=entry.findtext(
                        "a:published",
                        default="",
                        namespaces=ns,
                    ),
                    category="science",
                )
            )

        return [item for item in results if item]

    async def search_datacite(self, session, query, limit):
        data = await self.get_json(
            session,
            "https://api.datacite.org/dois",
            {
                "query": query,
                "page[size]": min(limit, 100),
            },
        )

        results = []

        for record in data.get("data", []):
            attributes = record.get("attributes", {})
            titles = attributes.get("titles", [])
            descriptions = attributes.get("descriptions", [])

            title = (
                titles[0].get("title", "")
                if titles else ""
            )
            description = (
                descriptions[0].get("description", "")
                if descriptions else ""
            )

            results.append(
                self.normalize_result(
                    title=title,
                    content=description,
                    url=attributes.get("url") or (
                        "https://doi.org/"
                        + str(attributes.get("doi", ""))
                    ),
                    provider="DataCite",
                    published_at=attributes.get("publicationYear"),
                    category="science",
                    metadata={
                        "types": attributes.get("types", {})
                    },
                )
            )

        return [item for item in results if item]

    async def search_pubmed(self, session, query, limit):
        search_data = await self.get_json(
            session,
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
            {
                "db": "pubmed",
                "term": query,
                "retmax": min(limit, 100),
                "retmode": "json",
            },
        )

        ids = search_data.get(
            "esearchresult", {}
        ).get("idlist", [])

        if not ids:
            return []

        details = await self.get_json(
            session,
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
            {
                "db": "pubmed",
                "id": ",".join(ids),
                "retmode": "json",
            },
        )

        results = []

        for identifier in ids:
            item = details.get(
                "result", {}
            ).get(identifier, {})

            results.append(
                self.normalize_result(
                    title=item.get("title"),
                    content="Метаданные публикации PubMed.",
                    url=(
                        f"https://pubmed.ncbi.nlm.nih.gov/"
                        f"{identifier}/"
                    ),
                    provider="PubMed",
                    published_at=item.get("pubdate"),
                    category="medicine",
                )
            )

        return [item for item in results if item]

    async def search_semantic_scholar(
        self, session, query, limit
    ):
        data = await self.get_json(
            session,
            "https://api.semanticscholar.org/graph/v1/paper/search",
            {
                "query": query,
                "limit": min(limit, 100),
                "fields": "title,abstract,url,year,authors",
            },
        )

        results = []

        for item in data.get("data", []):
            results.append(
                self.normalize_result(
                    title=item.get("title"),
                    content=item.get("abstract", ""),
                    url=item.get("url", ""),
                    provider="Semantic Scholar",
                    published_at=item.get("year"),
                    category="science",
                    metadata={
                        "authors": item.get("authors", [])
                    },
                )
            )

        return [item for item in results if item]

    async def search_openaire(self, session, query, limit):
        data = await self.get_json(
            session,
            "https://api.openaire.eu/search/publications",
            {
                "title": query,
                "format": "json",
                "size": min(limit, 100),
            },
        )

        results = []
        response = data.get("response", {})
        block = response.get("results", {})

        if isinstance(block, dict):
            records = block.get("result", [])
        else:
            records = block or []

        for record in records:
            metadata = record.get("metadata", {})

            if isinstance(metadata, list):
                metadata = metadata[0] if metadata else {}

            entity = metadata.get("oaf:entity", {})

            if isinstance(entity, list):
                entity = entity[0] if entity else {}

            publication = entity.get("oaf:result", {})

            if isinstance(publication, list):
                publication = publication[0] if publication else {}

            title = publication.get("title", "")

            if isinstance(title, list):
                title = title[0] if title else ""

            results.append(
                self.normalize_result(
                    title=title,
                    content="Метаданные публикации OpenAIRE.",
                    url=publication.get("pid", ""),
                    provider="OpenAIRE",
                    category="science",
                )
            )

        return [item for item in results if item]

    async def search_core(self, session, query, limit):
        api_key = os.getenv("CORE_API_KEY", "").strip()

        if not api_key:
            raise RuntimeError(
                "CORE_API_KEY не задан: требуется ключ CORE."
            )

        data = await self.get_json(
            session,
            "https://api.core.ac.uk/v3/search/works",
            {
                "q": query,
                "limit": min(limit, 100),
            },
            headers={
                "Authorization": f"Bearer {api_key}"
            },
        )

        results = []

        for item in data.get("results", []):
            results.append(
                self.normalize_result(
                    title=item.get("title"),
                    content=item.get("abstract", ""),
                    url=item.get("downloadUrl") or item.get("doi", ""),
                    provider="CORE",
                    published_at=item.get("yearPublished"),
                    category="science",
                )
            )

        return [item for item in results if item]

    async def search_open_library(self, session, query, limit):
        data = await self.get_json(
            session,
            "https://openlibrary.org/search.json",
            {
                "q": query,
                "limit": min(limit, 100),
            },
        )

        results = []

        for item in data.get("docs", []):
            key = item.get("key", "")

            results.append(
                self.normalize_result(
                    title=item.get("title"),
                    content="Библиографическая запись Open Library.",
                    url=(
                        f"https://openlibrary.org{key}"
                        if key else ""
                    ),
                    provider="Open Library",
                    published_at=item.get("first_publish_year"),
                    category="books",
                    metadata={
                        "authors": item.get("author_name", []),
                        "isbn": item.get("isbn", [])[:5],
                    },
                )
            )

        return [item for item in results if item]

    async def search_wikidata(self, session, query, limit):
        data = await self.get_json(
            session,
            "https://www.wikidata.org/w/api.php",
            {
                "action": "wbsearchentities",
                "search": query,
                "language": "en",
                "format": "json",
                "limit": min(limit, 50),
            },
        )

        results = []

        for item in data.get("search", []):
            identifier = item.get("id", "")

            results.append(
                self.normalize_result(
                    title=item.get("label"),
                    content=item.get("description", ""),
                    url=(
                        f"https://www.wikidata.org/wiki/{identifier}"
                    ),
                    provider="Wikidata",
                    category="general",
                    metadata={"entity_id": identifier},
                )
            )

        return [item for item in results if item]

    async def search_gdelt(self, session, query, limit):
        data = await self.get_json(
            session,
            "https://api.gdeltproject.org/api/v2/doc/doc",
            {
                "query": query,
                "mode": "ArtList",
                "format": "json",
                "maxrecords": min(limit, 100),
                "sort": "HybridRel",
            },
        )

        results = []

        for item in data.get("articles", []):
            results.append(
                self.normalize_result(
                    title=item.get("title"),
                    content=item.get("seendate", ""),
                    url=item.get("url", ""),
                    provider="GDELT",
                    published_at=item.get("seendate"),
                    category="news",
                    metadata={
                        "domain": item.get("domain"),
                        "language": item.get("language"),
                    },
                )
            )

        return [item for item in results if item]

    def select_providers(self, query):
        normalized = astra_normalize_text(query)

        medical_terms = {
            "medicine", "medical", "health", "disease",
            "медицина", "болезнь", "здоровье",
            "лечение", "врач", "клинический",
        }

        book_terms = {
            "book", "books", "книга", "книги",
            "автор", "литература",
        }

        news_terms = {
            "news", "новости", "события",
            "сегодня", "последние события",
        }

        is_medical = any(
            term in normalized for term in medical_terms
        )
        is_books = any(
            term in normalized for term in book_terms
        )
        is_news = any(
            term in normalized for term in news_terms
        )

        selected = []

        for name in self.providers:
            key = name.lower().replace(" ", "_")

            if not Config.PROVIDERS.get(key, True):
                continue

            if name in {"Europe PMC", "PubMed"} and not is_medical:
                continue

            if name == "Open Library" and not is_books:
                continue

            if name == "GDELT" and not is_news:
                continue

            selected.append(name)

        return selected

    def deduplicate(self, results):
        unique = {}
        duplicates = 0

        for item in results:
            if not item:
                continue

            url = astra_normalize_text(item.get("url", ""))
            title = astra_normalize_text(item.get("title", ""))
            content = astra_normalize_text(item.get("content", ""))

            key = url or astra_hash(
                f"{title}|{content}"
            )

            if key in unique:
                duplicates += 1
                continue

            unique[key] = item

        return list(unique.values()), duplicates

    async def search(
        self,
        query,
        limit=30,
        provider_names=None,
        progress_callback=None,
    ):
        query = astra_validate_query(query)
        limit = max(1, min(int(limit), 100))

        selected = (
            provider_names
            if provider_names is not None
            else self.select_providers(query)
        )

        selected = [
            name for name in selected
            if name in self.providers
        ]

        if not selected:
            return {
                "query": query,
                "results": [],
                "unique_results": [],
                "duplicates": 0,
                "providers": {},
            }

        connector = aiohttp.TCPConnector(
            limit=Config.MAX_CONCURRENCY,
            ssl=True,
        )

        async with aiohttp.ClientSession(
            connector=connector,
            headers=self.BASE_HEADERS,
        ) as session:

            tasks = [
                self.providers[name].search(
                    session,
                    query,
                    limit,
                )
                for name in selected
            ]

            provider_results = await asyncio.gather(
                *tasks,
                return_exceptions=True,
            )

        all_results = []
        provider_statuses = {}

        for name, result in zip(selected, provider_results):
            if isinstance(result, Exception):
                provider_statuses[name] = {
                    "status": "error",
                    "error": str(result),
                    "results": 0,
                }
                continue

            provider_statuses[name] = {
                "status": self.providers[name].stats["last_status"],
                "error": self.providers[name].stats["last_error"],
                "results": len(result),
            }

            all_results.extend(result)

            if progress_callback:
                try:
                    await progress_callback(name, len(result))
                except Exception:
                    logger.exception(
                        "Progress callback failed"
                    )

        unique_results, duplicates = self.deduplicate(
            all_results
        )

        saved = 0
        storage_duplicates = 0

        for item in unique_results:
            outcome = ASTRA_DB.save_source(item)

            if outcome.get("saved"):
                saved += 1
            elif outcome.get("duplicate"):
                storage_duplicates += 1

        return {
            "query": query,
            "results": all_results,
            "unique_results": unique_results,
            "duplicates": duplicates,
            "saved": saved,
            "storage_duplicates": storage_duplicates,
            "providers": provider_statuses,
            "provider_count": len(selected),
            "responded_count": sum(
                1 for value in provider_statuses.values()
                if value["status"] == "online"
            ),
            "failed_count": sum(
                1 for value in provider_statuses.values()
                if value["status"] != "online"
            ),
        }

    def provider_status(self):
        return {
            name: dict(provider.stats)
            for name, provider in self.providers.items()
        }


ASTRA_SEARCH = AstraSearchEngine()

# END OF PART 3/10

class AstraLiveSearch:
    STATUS_ICONS = {
        "waiting": "⏳",
        "running": "🔄",
        "online": "🟢",
        "error": "🔴",
        "skipped": "⚪",
    }

    def __init__(self):
        self.sessions = {}
        self.lock = asyncio.Lock()

    def create_session(
        self,
        query,
        providers,
        mode="normal",
        user_id=None,
    ):
        session_id = astra_generate_id("LIVE")

        provider_states = {}

        for name in providers:
            provider_states[name] = {
                "status": "waiting",
                "results": 0,
                "error": None,
            }

        self.sessions[session_id] = {
            "id": session_id,
            "query": query,
            "mode": mode,
            "user_id": user_id,
            "started": time.time(),
            "finished": None,
            "providers": provider_states,
            "total_results": 0,
            "unique_results": 0,
            "duplicates": 0,
            "saved": 0,
            "errors": 0,
            "completed": 0,
            "message_id": None,
            "chat_id": None,
            "last_render": 0,
        }

        return session_id

    async def update_provider(
        self,
        session_id,
        provider_name,
        status,
        result_count=0,
        error=None,
    ):
        async with self.lock:
            session = self.sessions.get(session_id)

            if not session:
                return

            if provider_name not in session["providers"]:
                return

            state = session["providers"][provider_name]

            previous_status = state["status"]

            state["status"] = status
            state["results"] = int(result_count or 0)
            state["error"] = (
                astra_clip(str(error), 250)
                if error else None
            )

            if status in {"online", "error", "skipped"}:
                if previous_status not in {
                    "online", "error", "skipped"
                }:
                    session["completed"] += 1

            session["errors"] = sum(
                1
                for item in session["providers"].values()
                if item["status"] == "error"
            )

    async def set_results(
        self,
        session_id,
        total_results=0,
        unique_results=0,
        duplicates=0,
        saved=0,
    ):
        async with self.lock:
            session = self.sessions.get(session_id)

            if not session:
                return

            session["total_results"] = int(total_results)
            session["unique_results"] = int(unique_results)
            session["duplicates"] = int(duplicates)
            session["saved"] = int(saved)

    def render(self, session_id):
        session = self.sessions.get(session_id)

        if not session:
            return "Поисковая сессия не найдена."

        providers = session["providers"]
        total = len(providers)
        completed = session["completed"]

        percentage = (
            int(completed / total * 100)
            if total else 100
        )

        progress_size = 20
        filled = int(progress_size * percentage / 100)

        progress_bar = (
            "█" * filled
            + "░" * (progress_size - filled)
        )

        mode_names = {
            "normal": "Обычный поиск",
            "deep": "Deep Search",
            "all": "Все источники",
            "fact": "Проверка фактов",
        }

        lines = [
            "🔭 <b>NEAI ASTRA 8.2</b>",
            "━━━━━━━━━━━━━━━━━━━━",
            f"🔎 <b>Запрос:</b> {astra_escape_html(session['query'])}",
            (
                "⚙️ <b>Режим:</b> "
                + mode_names.get(
                    session["mode"],
                    session["mode"],
                )
            ),
            "",
            f"<code>{progress_bar}</code> {percentage}%",
            f"📡 Провайдеры: {completed}/{total}",
            "",
            "<b>Состояние поисковых систем:</b>",
        ]

        for name, state in providers.items():
            icon = self.STATUS_ICONS.get(
                state["status"],
                "⚪",
            )

            line = (
                f"{icon} <b>{astra_escape_html(name)}</b>"
                f" — {state['results']} результатов"
            )

            if state["error"]:
                line += (
                    "\n   <i>"
                    + astra_escape_html(state["error"])
                    + "</i>"
                )

            lines.append(line)

        elapsed = max(
            0,
            int(time.time() - session["started"]),
        )

        lines.extend([
            "",
            "━━━━━━━━━━━━━━━━━━━━",
            f"📚 Найдено: {session['total_results']}",
            f"💎 Уникальных: {session['unique_results']}",
            f"♻️ Дубликатов: {session['duplicates']}",
            f"💾 Сохранено: {session['saved']}",
            f"⚠️ Ошибок: {session['errors']}",
            f"⏱ Время: {elapsed} сек.",
        ])

        return "\n".join(lines)

    async def attach_message(
        self,
        session_id,
        chat_id,
        message_id,
    ):
        session = self.sessions.get(session_id)

        if not session:
            return

        session["chat_id"] = chat_id
        session["message_id"] = message_id

    async def update_telegram_message(
        self,
        bot,
        session_id,
        force=False,
    ):
        session = self.sessions.get(session_id)

        if not session:
            return

        now = time.time()

        if (
            not force
            and now - session["last_render"] < 1.5
        ):
            return

        chat_id = session.get("chat_id")
        message_id = session.get("message_id")

        if not chat_id or not message_id:
            return

        text = self.render(session_id)

        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )

            session["last_render"] = now

        except Exception as exc:
            error_text = str(exc).lower()

            if "message is not modified" in error_text:
                session["last_render"] = now
                return

            if "too many requests" in error_text:
                return

            logger.warning(
                "Live visualization update failed: %s",
                exc,
            )

    async def finish(self, session_id):
        session = self.sessions.get(session_id)

        if not session:
            return

        session["finished"] = time.time()

        for state in session["providers"].values():
            if state["status"] in {"waiting", "running"}:
                state["status"] = "skipped"

        session["completed"] = len(
            session["providers"]
        )

    def get_statistics(self, session_id):
        session = self.sessions.get(session_id)

        if not session:
            return {}

        return {
            "providers": len(session["providers"]),
            "completed": session["completed"],
            "errors": session["errors"],
            "results": session["total_results"],
            "unique": session["unique_results"],
            "duplicates": session["duplicates"],
            "saved": session["saved"],
            "elapsed": int(
                time.time() - session["started"]
            ),
        }

    def cleanup(self, max_age=3600):
        now = time.time()

        expired = [
            session_id
            for session_id, session in self.sessions.items()
            if now - session["started"] > max_age
        ]

        for session_id in expired:
            self.sessions.pop(session_id, None)

        return len(expired)


ASTRA_LIVE = AstraLiveSearch()


async def astra_live_progress(
    session_id,
    bot=None,
    provider_name=None,
    status="online",
    result_count=0,
    error=None,
):
    await ASTRA_LIVE.update_provider(
        session_id=session_id,
        provider_name=provider_name,
        status=status,
        result_count=result_count,
        error=error,
    )

    if bot:
        await ASTRA_LIVE.update_telegram_message(
            bot,
            session_id,
        )


# END OF PART 4/10

class AstraIntelligenceAgent:
    def __init__(self, agent_id, name, role, description):
        self.agent_id = agent_id
        self.name = name
        self.role = role
        self.description = description
        self.executions = 0
        self.errors = 0
        self.last_execution = None
        self.status = "ready"

    async def execute(self, context):
        self.executions += 1
        self.last_execution = astra_timestamp()
        self.status = "working"

        try:
            result = await self.process(context)
            self.status = "ready"
            return {
                "agent": self.name,
                "role": self.role,
                "success": True,
                "result": result,
            }

        except Exception as exc:
            self.errors += 1
            self.status = "error"

            logger.exception(
                "Agent %s failed",
                self.name,
            )

            return {
                "agent": self.name,
                "role": self.role,
                "success": False,
                "error": str(exc),
                "result": {},
            }

    async def process(self, context):
        return {}


class AstraSourceDiscoveryAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])

        providers = Counter(
            item.get("provider", "unknown")
            for item in sources
        )

        return {
            "source_count": len(sources),
            "providers": dict(providers),
            "source_ids": [
                item.get("id")
                for item in sources
                if item.get("id")
            ],
        }


class AstraSourceQualityAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])
        evaluated = []

        for source in sources:
            score = 0.0

            if source.get("title"):
                score += 0.20

            if source.get("url"):
                score += 0.20

            if len(source.get("content", "")) > 200:
                score += 0.25

            if source.get("published_at"):
                score += 0.15

            if source.get("provider"):
                score += 0.20

            evaluated.append({
                "id": source.get("id"),
                "quality_score": round(score, 2),
                "has_url": bool(source.get("url")),
                "has_content": bool(source.get("content")),
            })

        average = (
            sum(item["quality_score"] for item in evaluated)
            / len(evaluated)
            if evaluated else 0
        )

        return {
            "evaluated": evaluated,
            "average_quality": round(average, 3),
        }


class AstraScientificAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])

        scientific = [
            item for item in sources
            if item.get("provider") in {
                "OpenAlex",
                "Crossref",
                "arXiv",
                "DataCite",
                "Semantic Scholar",
                "OpenAIRE",
                "CORE",
            }
        ]

        return {
            "scientific_sources": len(scientific),
            "publications": [
                item.get("title")
                for item in scientific
                if item.get("title")
            ],
        }


class AstraMedicalAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])

        medical = [
            item for item in sources
            if item.get("provider") in {
                "Europe PMC",
                "PubMed",
            }
        ]

        return {
            "medical_sources": len(medical),
            "medical_records": [
                item.get("title")
                for item in medical
            ],
            "warning": (
                "Научные публикации не заменяют "
                "медицинскую консультацию."
            ),
        }


class AstraTechnologyAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])

        terms = {
            "software", "technology", "computer",
            "artificial intelligence", "algorithm",
            "программирование", "технология",
            "компьютер", "искусственный интеллект",
            "алгоритм",
        }

        matches = []

        for source in sources:
            text = astra_normalize_text(
                source.get("title", "")
                + " "
                + source.get("content", "")
            )

            found = [
                term for term in terms
                if term in text
            ]

            if found:
                matches.append({
                    "id": source.get("id"),
                    "matched_terms": found,
                })

        return {
            "technology_matches": matches,
            "count": len(matches),
        }


class AstraHistoryAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])

        historical = []

        for source in sources:
            date = source.get("published_at")

            if date:
                historical.append({
                    "title": source.get("title"),
                    "date": date,
                    "source_id": source.get("id"),
                })

        return {
            "dated_records": historical,
            "count": len(historical),
        }


class AstraEconomicsAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])

        terms = {
            "economy", "economic", "finance",
            "market", "inflation", "trade",
            "экономика", "финансы", "рынок",
            "инфляция", "торговля",
        }

        matches = []

        for source in sources:
            text = astra_normalize_text(
                source.get("title", "")
                + " "
                + source.get("content", "")
            )

            found = [
                term for term in terms
                if term in text
            ]

            if found:
                matches.append({
                    "id": source.get("id"),
                    "terms": found,
                })

        return {
            "economic_matches": matches,
            "count": len(matches),
        }


class AstraFactAnalysisAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])
        query = context.get("query", "")

        query_words = set(
            astra_extract_keywords(query)
        )

        analyzed = []

        for source in sources:
            text = astra_normalize_text(
                source.get("title", "")
                + " "
                + source.get("content", "")
            )

            source_words = set(
                astra_extract_keywords(text)
            )

            overlap = (
                len(query_words & source_words)
                / len(query_words)
                if query_words else 0
            )

            analyzed.append({
                "id": source.get("id"),
                "relevance": round(overlap, 3),
            })

        analyzed.sort(
            key=lambda item: item["relevance"],
            reverse=True,
        )

        return {
            "query_relevance": analyzed,
            "top_matches": analyzed[:20],
        }


class AstraContradictionAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])

        groups = defaultdict(list)

        for source in sources:
            title = astra_normalize_text(
                source.get("title", "")
            )

            keywords = astra_extract_keywords(title)

            if keywords:
                key = " ".join(keywords[:5])
                groups[key].append({
                    "provider": source.get("provider"),
                    "title": source.get("title"),
                    "content": source.get("content", ""),
                    "id": source.get("id"),
                })

        candidates = []

        for key, items in groups.items():
            providers = {
                item["provider"]
                for item in items
                if item["provider"]
            }

            if len(providers) > 1:
                candidates.append({
                    "topic": key,
                    "source_count": len(items),
                    "independent_provider_count": len(providers),
                    "sources": items[:10],
                })

        return {
            "comparison_candidates": candidates,
            "count": len(candidates),
            "note": (
                "Совпадение тем не доказывает "
                "наличие или отсутствие противоречий."
            ),
        }


class AstraKnowledgeAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])
        records = []

        for source in sources:
            title = astra_clean_text(
                source.get("title", ""),
                500,
            )

            content = astra_clean_text(
                source.get("content", ""),
                10000,
            )

            if not title or not content:
                continue

            records.append({
                "id": astra_knowledge_id(
                    title + content
                ),
                "title": title,
                "content": content,
                "source_id": source.get("id"),
                "provider": source.get("provider"),
                "confidence": 0.0,
                "verification_status": "unverified",
            })

        return {
            "candidate_records": records,
            "count": len(records),
        }


class AstraSynthesisAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])
        query = context.get("query", "")

        if not sources:
            return {
                "summary": (
                    "Не удалось получить материалы "
                    "для формирования вывода."
                ),
                "source_count": 0,
            }

        summaries = []

        for source in sources[:30]:
            title = source.get("title", "")
            content = source.get("content", "")

            summaries.append({
                "title": title,
                "provider": source.get("provider"),
                "content": astra_clip(content, 1200),
                "url": source.get("url"),
            })

        return {
            "query": query,
            "summary": (
                "Сформирован набор материалов для "
                "последующего синтеза и проверки."
            ),
            "materials": summaries,
            "source_count": len(sources),
        }


class AstraDiagnosticsAgent(AstraIntelligenceAgent):
    async def process(self, context):
        sources = context.get("sources", [])

        missing_urls = sum(
            1 for item in sources
            if not item.get("url")
        )

        missing_content = sum(
            1 for item in sources
            if not item.get("content")
        )

        missing_titles = sum(
            1 for item in sources
            if not item.get("title")
        )

        return {
            "sources_checked": len(sources),
            "missing_urls": missing_urls,
            "missing_content": missing_content,
            "missing_titles": missing_titles,
            "data_quality": (
                "good"
                if sources and missing_titles == 0
                else "needs_review"
            ),
        }


class AstraAgentOrchestrator:
    def __init__(self):
        self.agents = {}

        self.register_agents()

    def register_agents(self):
        agent_classes = [
            (
                "discovery",
                AstraSourceDiscoveryAgent,
                "Source Discovery",
                "Поиск и классификация источников",
            ),
            (
                "quality",
                AstraSourceQualityAgent,
                "Source Quality",
                "Оценка полноты материалов",
            ),
            (
                "scientific",
                AstraScientificAgent,
                "Scientific Analysis",
                "Анализ научных публикаций",
            ),
            (
                "medical",
                AstraMedicalAgent,
                "Medical Research",
                "Обработка медицинских источников",
            ),
            (
                "technology",
                AstraTechnologyAgent,
                "Technology Analysis",
                "Анализ технологических материалов",
            ),
            (
                "history",
                AstraHistoryAgent,
                "Historical Analysis",
                "Анализ датированных материалов",
            ),
            (
                "economics",
                AstraEconomicsAgent,
                "Economic Analysis",
                "Анализ экономических материалов",
            ),
            (
                "facts",
                AstraFactAnalysisAgent,
                "Fact Analysis",
                "Оценка тематической релевантности",
            ),
            (
                "contradictions",
                AstraContradictionAgent,
                "Contradiction Analysis",
                "Поиск кандидатов на противоречия",
            ),
            (
                "knowledge",
                AstraKnowledgeAgent,
                "Knowledge Processing",
                "Подготовка новых записей знаний",
            ),
            (
                "synthesis",
                AstraSynthesisAgent,
                "Research Synthesis",
                "Подготовка материалов для синтеза",
            ),
            (
                "diagnostics",
                AstraDiagnosticsAgent,
                "System Diagnostics",
                "Проверка качества данных",
            ),
        ]

        for agent_id, cls, name, description in agent_classes:
            self.agents[agent_id] = cls(
                agent_id,
                name,
                agent_id,
                description,
            )

    async def run(
        self,
        context,
        selected_agents=None,
    ):
        if selected_agents is None:
            selected_agents = list(self.agents.keys())

        selected = [
            self.agents[name]
            for name in selected_agents
            if name in self.agents
        ]

        tasks = [
            agent.execute(context)
            for agent in selected
        ]

        results = await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )

        output = {}

        for agent, result in zip(selected, results):
            if isinstance(result, Exception):
                output[agent.agent_id] = {
                    "success": False,
                    "error": str(result),
                }
            else:
                output[agent.agent_id] = result

        return {
            "agent_count": len(selected),
            "successful": sum(
                1 for item in output.values()
                if item.get("success")
            ),
            "failed": sum(
                1 for item in output.values()
                if not item.get("success")
            ),
            "agents": output,
        }

    def statistics(self):
        return {
            agent_id: {
                "name": agent.name,
                "role": agent.role,
                "status": agent.status,
                "executions": agent.executions,
                "errors": agent.errors,
                "last_execution": agent.last_execution,
            }
            for agent_id, agent in self.agents.items()
        }


ASTRA_AGENTS = AstraAgentOrchestrator()

# END OF PART 5/10

class AstraTruthEngine:
    POSITIVE_MARKERS = {
        "confirmed",
        "verified",
        "подтверждено",
        "подтверждается",
        "доказано",
    }

    NEGATIVE_MARKERS = {
        "false",
        "incorrect",
        "опровергнуто",
        "неверно",
        "ложно",
    }

    def __init__(self):
        self.claims_checked = 0
        self.evidence_saved = 0
        self.conflicts_found = 0

    def extract_claims(self, sources):
        claims = []
        seen = set()

        for source in sources:
            content = astra_clean_text(
                source.get("content", ""),
                Config.MAX_TEXT_LENGTH,
            )

            sentences = re.split(
                r"(?<=[.!?])\s+",
                content,
            )

            for sentence in sentences:
                sentence = sentence.strip()

                if len(sentence) < 35:
                    continue

                if len(sentence) > 1500:
                    continue

                normalized = astra_normalize_text(sentence)

                key = astra_hash(normalized)

                if key in seen:
                    continue

                seen.add(key)

                claims.append({
                    "id": astra_generate_id("CLAIM"),
                    "text": sentence,
                    "source_id": source.get("id"),
                    "provider": source.get("provider"),
                    "url": source.get("url"),
                })

                if len(claims) >= 500:
                    return claims

        return claims

    def calculate_freshness(self, published_at):
        if not published_at:
            return 0.5

        try:
            date = astra_parse_datetime(published_at)

            if date is None:
                return 0.5

            now = datetime.now(timezone.utc)

            age_days = max(
                0,
                (now - date).total_seconds() / 86400,
            )

            return round(
                max(
                    0.1,
                    math.exp(-age_days / 1825),
                ),
                3,
            )

        except Exception:
            return 0.5

    def source_quality(self, source):
        score = 0.0

        if source.get("title"):
            score += 0.20

        if source.get("url"):
            score += 0.20

        if source.get("provider"):
            score += 0.20

        if len(source.get("content", "")) > 200:
            score += 0.25

        if source.get("published_at"):
            score += 0.15

        return round(score, 3)

    def compare_claims(self, claims):
        groups = defaultdict(list)

        for claim in claims:
            keywords = astra_extract_keywords(
                claim["text"]
            )

            if not keywords:
                continue

            key = " ".join(keywords[:6])
            groups[key].append(claim)

        conflicts = []

        for topic, items in groups.items():
            if len(items) < 2:
                continue

            positive = []
            negative = []

            for item in items:
                text = astra_normalize_text(
                    item["text"]
                )

                if any(
                    marker in text
                    for marker in self.POSITIVE_MARKERS
                ):
                    positive.append(item)

                if any(
                    marker in text
                    for marker in self.NEGATIVE_MARKERS
                ):
                    negative.append(item)

            if positive and negative:
                conflicts.append({
                    "topic": topic,
                    "positive_claims": positive,
                    "negative_claims": negative,
                    "status": "possible_conflict",
                })

        return conflicts

    def calculate_confidence(
        self,
        supporting_sources,
        total_sources,
        average_quality,
        freshness,
        conflicts,
    ):
        if total_sources <= 0:
            return 0.0

        support_ratio = min(
            1.0,
            supporting_sources / max(1, total_sources),
        )

        independence = min(
            1.0,
            supporting_sources / 3,
        )

        conflict_penalty = min(
            0.5,
            conflicts * 0.15,
        )

        score = (
            support_ratio * 0.30
            + independence * 0.25
            + average_quality * 0.25
            + freshness * 0.20
            - conflict_penalty
        )

        return round(
            max(0.0, min(1.0, score)),
            3,
        )

    def save_evidence(self, claim, source, confidence):
        try:
            with ASTRA_DB.connect("evidence") as connection:
                connection.execute(
                    """
                    INSERT INTO evidence (
                        id,
                        claim_id,
                        source_id,
                        provider,
                        claim_text,
                        source_url,
                        confidence,
                        created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        astra_generate_id("EVID"),
                        claim["id"],
                        source.get("id"),
                        source.get("provider"),
                        claim["text"],
                        source.get("url"),
                        confidence,
                        astra_timestamp(),
                    ),
                )

            self.evidence_saved += 1
            return True

        except sqlite3.IntegrityError:
            return False

        except Exception:
            logger.exception(
                "Evidence storage failed"
            )
            return False

    def save_claim_check(
        self,
        claim,
        confidence,
        status,
        supporting,
        conflicts,
    ):
        try:
            with ASTRA_DB.connect("evidence") as connection:
                connection.execute(
                    """
                    INSERT INTO claim_checks (
                        id,
                        claim_id,
                        claim_text,
                        confidence,
                        status,
                        supporting_count,
                        conflict_count,
                        checked_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        astra_generate_id("CHECK"),
                        claim["id"],
                        claim["text"],
                        confidence,
                        status,
                        supporting,
                        conflicts,
                        astra_timestamp(),
                    ),
                )

            return True

        except Exception:
            logger.exception(
                "Claim check storage failed"
            )
            return False

    async def verify(self, sources):
        self.claims_checked = 0
        self.evidence_saved = 0
        self.conflicts_found = 0

        claims = self.extract_claims(sources)
        conflicts = self.compare_claims(claims)

        conflict_topics = {
            item["topic"]
            for item in conflicts
        }

        source_map = {
            item.get("id"): item
            for item in sources
            if item.get("id")
        }

        checked_claims = []

        for claim in claims:
            source = source_map.get(
                claim.get("source_id"),
                {},
            )

            keywords = set(
                astra_extract_keywords(claim["text"])
            )

            supporting_sources = []

            for candidate in sources:
                candidate_keywords = set(
                    astra_extract_keywords(
                        candidate.get("content", "")
                    )
                )

                if not keywords:
                    continue

                overlap = (
                    len(keywords & candidate_keywords)
                    / len(keywords)
                )

                if overlap >= 0.65:
                    supporting_sources.append(candidate)

            independent_providers = {
                item.get("provider")
                for item in supporting_sources
                if item.get("provider")
            }

            quality_scores = [
                self.source_quality(item)
                for item in supporting_sources
            ]

            average_quality = (
                sum(quality_scores) / len(quality_scores)
                if quality_scores else 0
            )

            freshness_scores = [
                self.calculate_freshness(
                    item.get("published_at")
                )
                for item in supporting_sources
            ]

            freshness = (
                sum(freshness_scores) / len(freshness_scores)
                if freshness_scores else 0.5
            )

            topic = " ".join(
                astra_extract_keywords(
                    claim["text"]
                )[:6]
            )

            conflict_count = (
                1 if topic in conflict_topics else 0
            )

            confidence = self.calculate_confidence(
                supporting_sources=len(independent_providers),
                total_sources=max(1, len(sources)),
                average_quality=average_quality,
                freshness=freshness,
                conflicts=conflict_count,
            )

            if conflict_count:
                status = "conflicting"

            elif confidence >= 0.80 and len(
                independent_providers
            ) >= 2:
                status = "verified"

            elif confidence >= 0.50:
                status = "partially_supported"

            else:
                status = "unverified"

            for supporting_source in supporting_sources:
                self.save_evidence(
                    claim,
                    supporting_source,
                    confidence,
                )

            self.save_claim_check(
                claim,
                confidence,
                status,
                len(independent_providers),
                conflict_count,
            )

            checked_claims.append({
                "id": claim["id"],
                "text": claim["text"],
                "confidence": confidence,
                "status": status,
                "supporting_providers": sorted(
                    independent_providers
                ),
                "supporting_count": len(
                    independent_providers
                ),
                "source_id": claim.get("source_id"),
                "url": claim.get("url"),
            })

            self.claims_checked += 1

        self.conflicts_found = len(conflicts)

        return {
            "claims_checked": self.claims_checked,
            "evidence_saved": self.evidence_saved,
            "conflicts_found": self.conflicts_found,
            "verified": sum(
                1 for item in checked_claims
                if item["status"] == "verified"
            ),
            "partially_supported": sum(
                1 for item in checked_claims
                if item["status"] == "partially_supported"
            ),
            "unverified": sum(
                1 for item in checked_claims
                if item["status"] == "unverified"
            ),
            "conflicting": sum(
                1 for item in checked_claims
                if item["status"] == "conflicting"
            ),
            "claims": checked_claims,
            "conflicts": conflicts,
        }


ASTRA_TRUTH = AstraTruthEngine()


# END OF PART 6/10

class AstraKnowledgeEvolution:
    def __init__(self):
        self.batch_size = 100
        self.max_batches_per_cycle = 20

        self.stats = {
            "cycles": 0,
            "sources_scanned": 0,
            "sources_processed": 0,
            "sources_skipped": 0,
            "genesis_created": 0,
            "main_promoted": 0,
            "errors": 0,
        }

        self.running = False
        self.last_cycle = None

    def get_source_count(self):
        return ASTRA_DB.count(
            "main",
            "sources",
        )

    def get_batch(self, offset):
        return ASTRA_DB.get_sources(
            limit=self.batch_size,
            offset=offset,
        )

    def already_processed(self, source_id):
        return ASTRA_DB.is_source_processed(
            source_id
        )

    def mark_processed(
        self,
        source_id,
        job_id,
        status,
        error=None,
    ):
        return ASTRA_DB.mark_source_processed(
            source_id,
            job_id,
            status,
            error,
        )

    def prepare_knowledge(self, source, verification):
        title = astra_clean_text(
            source.get("title", ""),
            500,
        )

        content = astra_clean_text(
            source.get("content", ""),
            12000,
        )

        if len(content) < 80 or not title:
            return None

        verified_claims = [
            claim
            for claim in verification.get("claims", [])
            if claim.get("status") == "verified"
        ]

        related_claims = [
            claim
            for claim in verified_claims
            if claim.get("source_id") == source.get("id")
        ]

        confidence = (
            max(
                (
                    claim.get("confidence", 0)
                    for claim in related_claims
                ),
                default=0,
            )
        )

        verification_status = (
            "verified"
            if confidence >= 0.80
            else "unverified"
        )

        return {
            "id": astra_knowledge_id(
                title + content
            ),
            "title": title,
            "content": content,
            "source_id": source.get("id"),
            "source_url": source.get("url"),
            "provider": source.get("provider"),
            "category": source.get("category", "general"),
            "confidence": confidence,
            "verification_status": verification_status,
            "created_at": astra_timestamp(),
        }

    def save_genesis(self, item):
        return ASTRA_DB.save_genesis_knowledge(
            item
        )

    def promote_if_verified(self, item, save_result):
        if not save_result.get("saved"):
            return False

        if item.get("verification_status") != "verified":
            return False

        if item.get("confidence", 0) < 0.80:
            return False

        try:
            result = ASTRA_DB.promote_genesis_knowledge(
                item["id"]
            )

            return bool(
                result.get("promoted")
                or result.get("success")
            )

        except Exception:
            logger.exception(
                "Genesis knowledge promotion failed"
            )
            return False

    async def process_source(self, source, job_id):
        source_id = source.get("id")

        if not source_id:
            return {
                "status": "invalid",
                "error": "Source has no ID",
            }

        if self.already_processed(source_id):
            self.stats["sources_skipped"] += 1

            return {
                "status": "already_processed",
                "source_id": source_id,
            }

        try:
            self.stats["sources_scanned"] += 1

            verification = await ASTRA_TRUTH.verify(
                [source]
            )

            item = self.prepare_knowledge(
                source,
                verification,
            )

            if not item:
                self.mark_processed(
                    source_id,
                    job_id,
                    "insufficient_content",
                )

                self.stats["sources_processed"] += 1

                return {
                    "status": "insufficient_content",
                    "source_id": source_id,
                }

            save_result = self.save_genesis(item)

            promoted = self.promote_if_verified(
                item,
                save_result,
            )

            if save_result.get("saved"):
                self.stats["genesis_created"] += 1

            if promoted:
                self.stats["main_promoted"] += 1

            self.mark_processed(
                source_id,
                job_id,
                (
                    "promoted"
                    if promoted
                    else "saved"
                    if save_result.get("saved")
                    else "duplicate"
                    if save_result.get("duplicate")
                    else "processed"
                ),
            )

            self.stats["sources_processed"] += 1

            return {
                "status": "processed",
                "source_id": source_id,
                "genesis_saved": bool(
                    save_result.get("saved")
                ),
                "duplicate": bool(
                    save_result.get("duplicate")
                ),
                "promoted": promoted,
                "confidence": item["confidence"],
            }

        except Exception as exc:
            self.stats["errors"] += 1

            self.mark_processed(
                source_id,
                job_id,
                "error",
                str(exc),
            )

            logger.exception(
                "Knowledge evolution failed for %s",
                source_id,
            )

            return {
                "status": "error",
                "source_id": source_id,
                "error": str(exc),
            }

    async def run_cycle(
        self,
        max_batches=None,
        progress_callback=None,
    ):
        if self.running:
            return {
                "success": False,
                "error": "Evolution cycle is already running",
            }

        self.running = True
        self.stats["cycles"] += 1
        self.last_cycle = astra_timestamp()

        job_id = astra_generate_id("EVOLVE")

        max_batches = (
            max_batches
            if max_batches is not None
            else self.max_batches_per_cycle
        )

        max_batches = max(
            1,
            min(int(max_batches), 100),
        )

        cycle_stats = {
            "job_id": job_id,
            "sources_scanned": 0,
            "sources_processed": 0,
            "sources_skipped": 0,
            "genesis_created": 0,
            "main_promoted": 0,
            "errors": 0,
            "batches": 0,
        }

        try:
            total_sources = self.get_source_count()

            if total_sources <= 0:
                return {
                    "success": True,
                    "message": "В базе пока нет источников.",
                    "statistics": cycle_stats,
                }

            offset = 0

            while (
                offset < total_sources
                and cycle_stats["batches"] < max_batches
            ):
                batch = self.get_batch(offset)

                if not batch:
                    break

                cycle_stats["batches"] += 1

                for source in batch:
                    result = await self.process_source(
                        source,
                        job_id,
                    )

                    cycle_stats["sources_scanned"] += 1

                    if result["status"] == "already_processed":
                        cycle_stats["sources_skipped"] += 1

                    elif result["status"] == "error":
                        cycle_stats["errors"] += 1

                    elif result["status"] != "invalid":
                        cycle_stats["sources_processed"] += 1

                    if result.get("genesis_saved"):
                        cycle_stats["genesis_created"] += 1

                    if result.get("promoted"):
                        cycle_stats["main_promoted"] += 1

                    if progress_callback:
                        try:
                            await progress_callback(
                                cycle_stats.copy(),
                                result,
                            )
                        except Exception:
                            logger.exception(
                                "Evolution progress callback failed"
                            )

                offset += len(batch)

            self.stats["sources_scanned"] += (
                cycle_stats["sources_scanned"]
            )

            self.stats["sources_processed"] += (
                cycle_stats["sources_processed"]
            )

            self.stats["sources_skipped"] += (
                cycle_stats["sources_skipped"]
            )

            self.stats["genesis_created"] += (
                cycle_stats["genesis_created"]
            )

            self.stats["main_promoted"] += (
                cycle_stats["main_promoted"]
            )

            self.stats["errors"] += cycle_stats["errors"]

            return {
                "success": True,
                "job_id": job_id,
                "statistics": cycle_stats,
                "remaining_estimate": max(
                    0,
                    total_sources - offset,
                ),
            }

        finally:
            self.running = False

    def database_statistics(self):
        database_stats = ASTRA_DB.statistics()

        return {
            "databases": database_stats,
            "evolution": dict(self.stats),
            "last_cycle": self.last_cycle,
        }

    async def run_until_complete(
        self,
        progress_callback=None,
        max_cycles=100,
    ):
        results = []

        for _ in range(max_cycles):
            result = await self.run_cycle(
                progress_callback=progress_callback,
            )

            results.append(result)

            if not result.get("success"):
                break

            stats = result.get("statistics", {})

            if (
                stats.get("sources_scanned", 0) == 0
                or result.get("remaining_estimate", 0) == 0
            ):
                break

        return {
            "cycles_executed": len(results),
            "results": results,
            "statistics": self.database_statistics(),
        }


ASTRA_EVOLUTION = AstraKnowledgeEvolution()


# END OF PART 7/10

class AstraResearchEngine:
    DIRECTIONS = {
        "science": {
            "name": "Наука",
            "keywords": ["наука", "исследование", "научный"],
        },
        "medicine": {
            "name": "Медицина",
            "keywords": ["медицина", "здоровье", "болезнь"],
        },
        "technology": {
            "name": "IT и технологии",
            "keywords": ["технология", "it", "программирование"],
        },
        "history": {
            "name": "История",
            "keywords": ["история", "исторический", "прошлое"],
        },
        "economics": {
            "name": "Экономика",
            "keywords": ["экономика", "финансы", "рынок"],
        },
        "geography": {
            "name": "География",
            "keywords": ["география", "страна", "территория"],
        },
        "law": {
            "name": "Право",
            "keywords": ["право", "закон", "юридический"],
        },
        "education": {
            "name": "Образование",
            "keywords": ["образование", "обучение", "учеба"],
        },
        "physics_math": {
            "name": "Физика и математика",
            "keywords": ["физика", "математика", "формула"],
        },
        "ecology": {
            "name": "Экология",
            "keywords": ["экология", "климат", "окружающая среда"],
        },
        "government": {
            "name": "Государственные данные",
            "keywords": ["государство", "статистика", "госданные"],
        },
        "news": {
            "name": "Новости",
            "keywords": ["новости", "события", "актуальное"],
        },
    }

    def __init__(self):
        self.research_count = 0
        self.last_research = None

    def detect_direction(self, query):
        normalized = astra_normalize_text(query)

        scores = {}

        for direction, data in self.DIRECTIONS.items():
            score = sum(
                1
                for keyword in data["keywords"]
                if keyword in normalized
            )

            scores[direction] = score

        best = max(
            scores,
            key=scores.get,
        )

        return (
            best
            if scores[best] > 0
            else "science"
        )

    def rank_sources(self, query, sources):
        query_words = set(
            astra_extract_keywords(query)
        )

        ranked = []

        for source in sources:
            title = astra_normalize_text(
                source.get("title", "")
            )

            content = astra_normalize_text(
                source.get("content", "")
            )

            title_words = set(
                astra_extract_keywords(title)
            )

            content_words = set(
                astra_extract_keywords(content)
            )

            if not query_words:
                relevance = 0.0
            else:
                title_match = (
                    len(query_words & title_words)
                    / len(query_words)
                )

                content_match = (
                    len(query_words & content_words)
                    / len(query_words)
                )

                relevance = (
                    title_match * 0.65
                    + content_match * 0.35
                )

            quality = (
                ASTRA_TRUTH.source_quality(source)
            )

            freshness = (
                ASTRA_TRUTH.calculate_freshness(
                    source.get("published_at")
                )
            )

            score = (
                relevance * 0.60
                + quality * 0.25
                + freshness * 0.15
            )

            item = dict(source)
            item["relevance"] = round(relevance, 3)
            item["quality"] = quality
            item["freshness"] = freshness
            item["rank_score"] = round(score, 3)

            ranked.append(item)

        ranked.sort(
            key=lambda item: item["rank_score"],
            reverse=True,
        )

        return ranked

    def build_summary(self, query, ranked_sources, verification):
        if not ranked_sources:
            return (
                "По этому запросу не удалось получить "
                "доступные материалы."
            )

        verified = [
            item
            for item in verification.get("claims", [])
            if item.get("status") == "verified"
        ]

        partial = [
            item
            for item in verification.get("claims", [])
            if item.get("status") == "partially_supported"
        ]

        unverified = [
            item
            for item in verification.get("claims", [])
            if item.get("status") in {
                "unverified",
                "conflicting",
            }
        ]

        lines = [
            f"Исследовательский запрос: {query}",
            "",
            "Обнаружено материалов: "
            + str(len(ranked_sources)),
            "",
        ]

        if verified:
            lines.append("ПОДТВЕРЖДЁННЫЕ УТВЕРЖДЕНИЯ:")

            for item in verified[:10]:
                lines.append(
                    "• " + astra_clip(item["text"], 500)
                )

        if partial:
            lines.extend([
                "",
                "ЧАСТИЧНО ПОДТВЕРЖДЁННЫЕ СВЕДЕНИЯ:",
            ])

            for item in partial[:8]:
                lines.append(
                    "• " + astra_clip(item["text"], 500)
                )

        if unverified:
            lines.extend([
                "",
                "ТРЕБУЕТСЯ ДОПОЛНИТЕЛЬНАЯ ПРОВЕРКА:",
            ])

            for item in unverified[:8]:
                lines.append(
                    "• " + astra_clip(item["text"], 500)
                )

        if not verified and not partial:
            lines.extend([
                "",
                "Недостаточно независимых подтверждений "
                "для уверенного вывода.",
            ])

        return "\n".join(lines)

    def format_sources(self, sources, limit=15):
        lines = []

        for index, source in enumerate(
            sources[:limit],
            start=1,
        ):
            title = astra_escape_html(
                source.get("title", "Без названия")
            )

            url = source.get("url", "")

            if url.startswith(("http://", "https://")):
                safe_url = html.escape(
                    url,
                    quote=True,
                )

                lines.append(
                    f'{index}. <a href="{safe_url}">'
                    f"{title}</a>"
                )
            else:
                lines.append(
                    f"{index}. {title}"
                )

            lines.append(
                "   Источник: "
                + astra_escape_html(
                    source.get("provider", "Неизвестен")
                )
            )

            lines.append(
                "   Релевантность: "
                + str(source.get("relevance", 0))
            )

        return "\n".join(lines)

    async def research(
        self,
        query,
        mode="normal",
        user_id=None,
        live_session_id=None,
        bot=None,
    ):
        query = astra_validate_query(query)

        if mode not in {
            "normal",
            "deep",
            "all",
        }:
            mode = "normal"

        self.research_count += 1
        self.last_research = astra_timestamp()

        direction = self.detect_direction(query)

        if mode == "normal":
            limit = 20

        elif mode == "deep":
            limit = 60

        else:
            limit = 100

        selected_providers = ASTRA_SEARCH.select_providers(
            query
        )

        if live_session_id:
            for name in selected_providers:
                await ASTRA_LIVE.update_provider(
                    live_session_id,
                    name,
                    "running",
                )

            if bot:
                await ASTRA_LIVE.update_telegram_message(
                    bot,
                    live_session_id,
                    force=True,
                )

        async def progress_callback(name, result_count):
            if live_session_id:
                await ASTRA_LIVE.update_provider(
                    live_session_id,
                    name,
                    "online",
                    result_count,
                )

                if bot:
                    await ASTRA_LIVE.update_telegram_message(
                        bot,
                        live_session_id,
                    )

        try:
            search_result = await ASTRA_SEARCH.search(
                query=query,
                limit=limit,
                provider_names=selected_providers,
                progress_callback=progress_callback,
            )

            sources = search_result.get(
                "unique_results",
                [],
            )

            ranked = self.rank_sources(
                query,
                sources,
            )

            verification = await ASTRA_TRUTH.verify(
                ranked[:100]
            )

            agent_result = await ASTRA_AGENTS.run({
                "query": query,
                "sources": ranked,
                "verification": verification,
                "direction": direction,
                "mode": mode,
            })

            summary = self.build_summary(
                query,
                ranked,
                verification,
            )

            source_text = self.format_sources(
                ranked,
                limit=20,
            )

            result = {
                "success": True,
                "query": query,
                "mode": mode,
                "direction": direction,
                "direction_name": self.DIRECTIONS[
                    direction
                ]["name"],
                "summary": summary,
                "sources_text": source_text,
                "sources": ranked,
                "verification": verification,
                "agents": agent_result,
                "search": search_result,
                "statistics": {
                    "found": len(
                        search_result.get("results", [])
                    ),
                    "unique": len(sources),
                    "duplicates": search_result.get(
                        "duplicates",
                        0,
                    ),
                    "saved": search_result.get(
                        "saved",
                        0,
                    ),
                    "verified": verification.get(
                        "verified",
                        0,
                    ),
                    "conflicts": verification.get(
                        "conflicts_found",
                        0,
                    ),
                    "agents": agent_result.get(
                        "agent_count",
                        0,
                    ),
                },
            }

            if user_id is not None:
                ASTRA_DB.save_search_history(
                    user_id,
                    query,
                    mode,
                    len(sources),
                )

            if live_session_id:
                await ASTRA_LIVE.set_results(
                    live_session_id,
                    total_results=len(
                        search_result.get("results", [])
                    ),
                    unique_results=len(sources),
                    duplicates=search_result.get(
                        "duplicates",
                        0,
                    ),
                    saved=search_result.get(
                        "saved",
                        0,
                    ),
                )

                await ASTRA_LIVE.finish(
                    live_session_id
                )

                if bot:
                    await ASTRA_LIVE.update_telegram_message(
                        bot,
                        live_session_id,
                        force=True,
                    )

            return result

        except Exception as exc:
            logger.exception(
                "Research execution failed"
            )

            if live_session_id:
                await ASTRA_LIVE.finish(
                    live_session_id
                )

            return {
                "success": False,
                "query": query,
                "error": str(exc),
            }


ASTRA_RESEARCH = AstraResearchEngine()


# END OF PART 8/10

# ============================================================
# PART 9/10 — TELEGRAM INTERFACE
# ============================================================

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)


ASTRA_USER_SESSIONS = {}
ASTRA_LAST_RESULTS = {}


class AstraTelegramInterface:

    def __init__(self):
        self.application = None

    def main_keyboard(self):
        return InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🔎 Обычный поиск",
                    callback_data="mode:normal",
                ),
                InlineKeyboardButton(
                    "🧠 Deep Search",
                    callback_data="mode:deep",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🌐 Все источники",
                    callback_data="mode:all",
                ),
                InlineKeyboardButton(
                    "🛡 Проверка фактов",
                    callback_data="tool:fact",
                ),
            ],
            [
                InlineKeyboardButton(
                    "⚖ Сравнить источники",
                    callback_data="tool:compare",
                ),
                InlineKeyboardButton(
                    "💾 Сохранить знания",
                    callback_data="tool:save",
                ),
            ],
            [
                InlineKeyboardButton(
                    "📚 База знаний",
                    callback_data="menu:knowledge",
                ),
                InlineKeyboardButton(
                    "🕘 История",
                    callback_data="menu:history",
                ),
            ],
            [
                InlineKeyboardButton(
                    "⭐ Избранное",
                    callback_data="menu:favorites",
                ),
                InlineKeyboardButton(
                    "📊 Статистика",
                    callback_data="menu:stats",
                ),
            ],
            [
                InlineKeyboardButton(
                    "🧭 Направления",
                    callback_data="menu:directions",
                ),
                InlineKeyboardButton(
                    "ℹ О боте",
                    callback_data="menu:about",
                ),
            ],
        ])

    def directions_keyboard(self):
        buttons = []

        for direction, data in ASTRA_RESEARCH.DIRECTIONS.items():
            buttons.append(
                InlineKeyboardButton(
                    data["name"],
                    callback_data=f"direction:{direction}",
                )
            )

        rows = [
            buttons[index:index + 2]
            for index in range(0, len(buttons), 2)
        ]

        rows.append([
            InlineKeyboardButton(
                "⬅ Главное меню",
                callback_data="menu:main",
            )
        ])

        return InlineKeyboardMarkup(rows)

    async def start(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ):
        user = update.effective_user

        if not user:
            return

        ASTRA_USER_SESSIONS[user.id] = {
            "mode": "normal",
            "direction": None,
        }

        text = (
            "🔭 <b>NEAI ASTRA 8.2 ULTRA MAX</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Исследовательская система с поиском "
            "по научным и открытым источникам.\n\n"
            "Выберите режим работы или отправьте "
            "свой поисковый запрос сообщением.\n\n"
            "📡 Поисковые провайдеры: "
            f"{len(ASTRA_SEARCH.providers)}\n"
            "🤖 Алгоритмические агенты: "
            f"{len(ASTRA_AGENTS.agents)}\n"
            "🗄 Базы данных: 5"
        )

        await update.effective_message.reply_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=self.main_keyboard(),
        )

    async def show_main(self, query):
        await query.edit_message_text(
            "🔭 <b>NEAI ASTRA 8.2 ULTRA MAX</b>\n\n"
            "Выберите необходимую функцию.",
            parse_mode=ParseMode.HTML,
            reply_markup=self.main_keyboard(),
        )

    async def handle_callback(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ):
        query = update.callback_query
        await query.answer()

        user = update.effective_user

        if not user:
            return

        user_id = user.id
        data = query.data or ""

        session = ASTRA_USER_SESSIONS.setdefault(
            user_id,
            {
                "mode": "normal",
                "direction": None,
            },
        )

        if data == "menu:main":
            await self.show_main(query)
            return

        if data.startswith("mode:"):
            mode = data.split(":", 1)[1]

            if mode not in {"normal", "deep", "all"}:
                return

            session["mode"] = mode
            session["direction"] = None

            mode_names = {
                "normal": "Обычный поиск",
                "deep": "Deep Search",
                "all": "Все источники",
            }

            await query.edit_message_text(
                f"🔎 <b>{mode_names[mode]}</b>\n\n"
                "Отправьте поисковый запрос сообщением.",
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton(
                        "⬅ Главное меню",
                        callback_data="menu:main",
                    )
                ]]),
            )
            return

        if data.startswith("direction:"):
            direction = data.split(":", 1)[1]

            if direction not in ASTRA_RESEARCH.DIRECTIONS:
                return

            session["direction"] = direction

            await query.edit_message_text(
                "🧭 <b>"
                + astra_escape_html(
                    ASTRA_RESEARCH.DIRECTIONS[direction]["name"]
                )
                + "</b>\n\n"
                "Теперь отправьте поисковый запрос.",
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton(
                        "⬅ Главное меню",
                        callback_data="menu:main",
                    )
                ]]),
            )
            return

        if data == "menu:directions":
            await query.edit_message_text(
                "🧭 <b>Тематические направления</b>\n\n"
                "Выберите направление исследования.",
                parse_mode=ParseMode.HTML,
                reply_markup=self.directions_keyboard(),
            )
            return

        if data == "menu:about":
            await self.show_about(query)
            return

        if data == "menu:stats":
            await self.show_statistics(query)
            return

        if data == "menu:knowledge":
            await self.show_knowledge(query)
            return

        if data == "menu:history":
            await self.show_history(query, user_id)
            return

        if data == "menu:favorites":
            await self.show_favorites(query, user_id)
            return

        if data == "tool:fact":
            session["mode"] = "deep"
            session["tool"] = "fact"

            await query.edit_message_text(
                "🛡 <b>Проверка фактов</b>\n\n"
                "Отправьте утверждение или вопрос. "
                "Система найдёт материалы и оценит "
                "степень подтверждения.",
                parse_mode=ParseMode.HTML,
            )
            return

        if data == "tool:compare":
            session["mode"] = "all"
            session["tool"] = "compare"

            await query.edit_message_text(
                "⚖ <b>Сравнение источников</b>\n\n"
                "Отправьте запрос для поиска и сравнения "
                "доступных материалов.",
                parse_mode=ParseMode.HTML,
            )
            return

        if data == "tool:save":
            result = ASTRA_LAST_RESULTS.get(user_id)

            if not result:
                await query.edit_message_text(
                    "Сначала выполните поиск, "
                    "чтобы появились материалы для сохранения."
                )
                return

            saved = 0

            for source in result.get("sources", [])[:50]:
                outcome = ASTRA_DB.save_genesis_knowledge({
                    "id": astra_knowledge_id(
                        source.get("title", "")
                        + source.get("content", "")
                    ),
                    "title": source.get("title", ""),
                    "content": source.get("content", ""),
                    "source_id": source.get("id"),
                    "source_url": source.get("url"),
                    "provider": source.get("provider"),
                    "confidence": 0.0,
                    "verification_status": "unverified",
                    "created_at": astra_timestamp(),
                })

                if outcome.get("saved"):
                    saved += 1

            await query.edit_message_text(
                "💾 <b>Сохранение завершено</b>\n\n"
                f"Новых записей: {saved}\n"
                "Записи добавлены в ASTRA GENESIS DATABASE.\n"
                "Непроверенные записи не перенесены "
                "автоматически в основную базу.",
                parse_mode=ParseMode.HTML,
            )
            return

    async def handle_text(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ):
        if not update.effective_user or not update.effective_message:
            return

        user_id = update.effective_user.id
        query_text = update.effective_message.text or ""

        try:
            query_text = astra_validate_query(query_text)
        except Exception as exc:
            await update.effective_message.reply_text(
                str(exc)
            )
            return

        session = ASTRA_USER_SESSIONS.setdefault(
            user_id,
            {
                "mode": "normal",
                "direction": None,
            },
        )

        mode = session.get("mode", "normal")
        direction = session.get("direction")
        tool = session.pop("tool", None)

        status_message = await update.effective_message.reply_text(
            "🔭 <b>NEAI ASTRA</b>\n"
            "Подготовка исследовательского процесса...",
            parse_mode=ParseMode.HTML,
        )

        providers = ASTRA_SEARCH.select_providers(
            query_text
        )

        live_id = ASTRA_LIVE.create_session(
            query=query_text,
            providers=providers,
            mode=mode,
            user_id=user_id,
        )

        await ASTRA_LIVE.attach_message(
            live_id,
            status_message.chat_id,
            status_message.message_id,
        )

        await ASTRA_LIVE.update_telegram_message(
            context.bot,
            live_id,
            force=True,
        )

        try:
            result = await ASTRA_RESEARCH.research(
                query=query_text,
                mode=mode,
                user_id=user_id,
                live_session_id=live_id,
                bot=context.bot,
            )

            if not result.get("success"):
                await update.effective_message.reply_text(
                    "Не удалось выполнить исследование:\n"
                    + astra_clip(
                        result.get("error", "Неизвестная ошибка"),
                        1000,
                    )
                )
                return

            if direction:
                result["direction"] = direction
                result["direction_name"] = (
                    ASTRA_RESEARCH.DIRECTIONS[direction]["name"]
                )

            ASTRA_LAST_RESULTS[user_id] = result

            await self.send_research_result(
                update,
                result,
                tool,
            )

        except Exception:
            logger.exception(
                "Telegram research handler failed"
            )

            await update.effective_message.reply_text(
                "Произошла ошибка при обработке запроса."
            )

    async def send_research_result(
        self,
        update,
        result,
        tool=None,
    ):
        stats = result.get("statistics", {})

        heading = (
            "🛡 РЕЗУЛЬТАТ ПРОВЕРКИ"
            if tool == "fact"
            else "⚖ СРАВНЕНИЕ ИСТОЧНИКОВ"
            if tool == "compare"
            else "🔭 РЕЗУЛЬТАТ ИССЛЕДОВАНИЯ"
        )

        text = (
            f"<b>{heading}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"📝 Запрос: "
            f"{astra_escape_html(result['query'])}\n"
            f"🧭 Направление: "
            f"{astra_escape_html(result['direction_name'])}\n\n"
            f"{astra_escape_html(result['summary'])}\n\n"
            "<b>СТАТИСТИКА</b>\n"
            f"📚 Найдено: {stats.get('found', 0)}\n"
            f"💎 Уникальных: {stats.get('unique', 0)}\n"
            f"♻️ Дубликатов: {stats.get('duplicates', 0)}\n"
            f"💾 Сохранено источников: {stats.get('saved', 0)}\n"
            f"🛡 Проверено утверждений: "
            f"{result['verification'].get('claims_checked', 0)}\n"
            f"⚠️ Возможных конфликтов: "
            f"{stats.get('conflicts', 0)}\n"
            f"🤖 Агентов запущено: {stats.get('agents', 0)}"
        )

        await update.effective_message.reply_text(
            text[:3900],
            parse_mode=ParseMode.HTML,
        )

        sources_text = result.get("sources_text", "")

        if sources_text:
            await update.effective_message.reply_text(
                "<b>ИСТОЧНИКИ</b>\n\n" + sources_text,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )

        await update.effective_message.reply_text(
            "Вы можете сохранить найденные материалы "
            "в базу знаний или начать новое исследование.",
            reply_markup=self.main_keyboard(),
        )

    async def show_about(self, query):
        provider_count = len(ASTRA_SEARCH.providers)
        agent_count = len(ASTRA_AGENTS.agents)

        provider_status = ASTRA_SEARCH.provider_status()

        online = sum(
            1
            for item in provider_status.values()
            if item["last_status"] == "online"
        )

        databases = ASTRA_DB.database_status()

        db_lines = []

        for name, info in databases.items():
            db_lines.append(
                f"• {astra_escape_html(name)}: "
                + (
                    "🟢 доступна"
                    if info.get("healthy")
                    else "🔴 ошибка"
                )
            )

        text = (
            "🔭 <b>ПАСПОРТ NEAI ASTRA</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Версия: {ASTRA_VERSION}\n"
            f"Сборка: {ASTRA_BUILD}\n"
            f"Дата выпуска: {ASTRA_RELEASE}\n\n"
            "<b>ПОИСКОВАЯ СИСТЕМА</b>\n"
            f"Зарегистрировано провайдеров: {provider_count}\n"
            f"Успешно работали ранее: {online}\n"
            f"Целевой объём источников: "
            f"{Config.TARGET_SOURCES}\n\n"
            "<b>АЛГОРИТМИЧЕСКИЕ АГЕНТЫ</b>\n"
            f"Зарегистрировано: {agent_count}\n\n"
            "<b>БАЗЫ ДАННЫХ</b>\n"
            + "\n".join(db_lines)
            + "\n\n"
            "<b>ЦЕЛИ ПРОЕКТА</b>\n"
            f"Записей знаний: {Config.TARGET_KNOWLEDGE}\n"
            f"Направлений: {len(ASTRA_RESEARCH.DIRECTIONS)}\n\n"
            "<b>ОСОБЕННОСТИ</b>\n"
            "• Пять отдельных SQLite-баз.\n"
            "• Поиск по открытым источникам.\n"
            "• Алгоритмическая проверка утверждений.\n"
            "• Сохранение доказательств и истории.\n"
            "• Без платных внешних AI API.\n\n"
            "<i>Алгоритмические агенты не являются "
            "большими языковыми моделями. "
            "Результаты зависят от доступности источников.</i>"
        )

        await query.edit_message_text(
            text[:3900],
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "⬅ Главное меню",
                    callback_data="menu:main",
                )
            ]]),
        )

    async def show_statistics(self, query):
        stats = ASTRA_DB.statistics()

        lines = [
            "📊 <b>СТАТИСТИКА NEAI ASTRA</b>",
            "━━━━━━━━━━━━━━━━━━━━",
        ]

        for database, tables in stats.items():
            lines.append(
                "\n<b>" + astra_escape_html(database) + "</b>"
            )

            if isinstance(tables, dict):
                for table, count in tables.items():
                    lines.append(
                        f"• {astra_escape_html(str(table))}: {count}"
                    )

        lines.append(
            "\n<b>ПОИСК</b>\n"
            f"Провайдеров: {len(ASTRA_SEARCH.providers)}"
        )

        lines.append(
            "\n<b>АГЕНТЫ</b>\n"
            f"Модулей: {len(ASTRA_AGENTS.agents)}"
        )

        await query.edit_message_text(
            "\n".join(lines)[:3900],
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "⬅ Главное меню",
                    callback_data="menu:main",
                )
            ]]),
        )

    async def show_knowledge(self, query):
        main_count = ASTRA_DB.count(
            "main",
            "knowledge",
        )

        genesis_count = ASTRA_DB.count(
            "genesis",
            "genesis_knowledge",
        )

        source_count = ASTRA_DB.count(
            "main",
            "sources",
        )

        text = (
            "📚 <b>ASTRA KNOWLEDGE BASE</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Основная база знаний: {main_count}\n"
            f"Новая база GENESIS: {genesis_count}\n"
            f"Сохранено источников: {source_count}\n\n"
            f"Целевой объём знаний: "
            f"{Config.TARGET_KNOWLEDGE}\n"
            f"Целевой объём источников: "
            f"{Config.TARGET_SOURCES}\n\n"
            "Непроверенные записи GENESIS "
            "не считаются подтверждёнными знаниями."
        )

        await query.edit_message_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "⬅ Главное меню",
                    callback_data="menu:main",
                )
            ]]),
        )

    def read_user_table(self, table, user_id, limit=20):
        allowed = {
            "search_history",
            "favorites",
        }

        if table not in allowed:
            return []

        with ASTRA_DB.connect("main") as connection:
            columns = [
                row["name"]
                for row in connection.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            ]

            if "user_id" not in columns:
                return []

            rows = connection.execute(
                f"""
                SELECT *
                FROM {table}
                WHERE user_id = ?
                ORDER BY rowid DESC
                LIMIT ?
                """,
                (str(user_id), limit),
            ).fetchall()

            return [
                dict(row)
                for row in rows
            ]

    async def show_history(self, query, user_id):
        rows = self.read_user_table(
            "search_history",
            user_id,
        )

        if not rows:
            text = "🕘 История исследований пока пуста."
        else:
            lines = [
                "🕘 <b>ИСТОРИЯ ИССЛЕДОВАНИЙ</b>",
                "",
            ]

            for index, row in enumerate(rows, 1):
                search_query = (
                    row.get("query")
                    or row.get("search_query")
                    or "Без запроса"
                )

                lines.append(
                    f"{index}. "
                    + astra_escape_html(
                        str(search_query)
                    )
                )

            text = "\n".join(lines)

        await query.edit_message_text(
            text[:3900],
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "⬅ Главное меню",
                    callback_data="menu:main",
                )
            ]]),
        )

    async def show_favorites(self, query, user_id):
        rows = self.read_user_table(
            "favorites",
            user_id,
        )

        if not rows:
            text = "⭐ Избранное пока пусто."
        else:
            lines = [
                "⭐ <b>ИЗБРАННОЕ</b>",
                "",
            ]

            for index, row in enumerate(rows, 1):
                title = (
                    row.get("title")
                    or row.get("name")
                    or "Без названия"
                )

                lines.append(
                    f"{index}. "
                    + astra_escape_html(str(title))
                )

            text = "\n".join(lines)

        await query.edit_message_text(
            text[:3900],
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "⬅ Главное меню",
                    callback_data="menu:main",
                )
            ]]),
        )

    async def admin_command(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
    ):
        if not update.effective_user:
            return

        if not astra_is_admin(update.effective_user.id):
            await update.effective_message.reply_text(
                "Доступ запрещён."
            )
            return

        databases = ASTRA_DB.database_status()
        providers = ASTRA_SEARCH.provider_status()

        online = sum(
            1
            for item in providers.values()
            if item["last_status"] == "online"
        )

        errors = sum(
            item["errors"]
            for item in providers.values()
        )

        text = (
            "🛠 <b>ASTRA ADMIN PANEL</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Провайдеров: {len(providers)}\n"
            f"Успешно работали ранее: {online}\n"
            f"Ошибок провайдеров: {errors}\n"
            f"Агентов: {len(ASTRA_AGENTS.agents)}\n"
            f"Баз данных: {len(databases)}\n"
            f"Циклов эволюции: "
            f"{ASTRA_EVOLUTION.stats['cycles']}\n"
            f"Обработано источников: "
            f"{ASTRA_EVOLUTION.stats['sources_processed']}"
        )

        await update.effective_message.reply_text(
            text,
            parse_mode=ParseMode.HTML,
        )

    def register_handlers(self, application):
        application.add_handler(
            CommandHandler("start", self.start)
        )

        application.add_handler(
            CommandHandler("admin", self.admin_command)
        )

        application.add_handler(
            CallbackQueryHandler(self.handle_callback)
        )

        application.add_handler(
            MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                self.handle_text,
            )
        )


ASTRA_TELEGRAM = AstraTelegramInterface()

# END OF PART 9/10

# ============================================================
# PART 10/10 — SYSTEM STARTUP & FINAL INTEGRATION
# ============================================================

async def astra_call_maybe_async(function, *args, **kwargs):
    """Вызов синхронных и асинхронных функций."""
    result = function(*args, **kwargs)

    if inspect.isawaitable(result):
        return await result

    return result


async def astra_initialize_system():
    """Полная инициализация NEAI ASTRA."""

    print("=" * 60)
    print("NEAI ASTRA 8.2 ULTRA MAX")
    print("SYSTEM INITIALIZATION")
    print("=" * 60)

    Config.create_directories()
    Config.validate()

    # Инициализация пяти SQLite-баз.
    await astra_call_maybe_async(
        ASTRA_DB.initialize
    )

    logger.info("ASTRA DATABASES INITIALIZED")

    # Регистрация системных модулей.
    modules = {
        "database": ASTRA_DB,
        "search": ASTRA_SEARCH,
        "live_search": ASTRA_LIVE,
        "agents": ASTRA_AGENTS,
        "truth_engine": ASTRA_TRUTH,
        "knowledge_evolution": ASTRA_EVOLUTION,
        "research_engine": ASTRA_RESEARCH,
        "telegram": ASTRA_TELEGRAM,
    }

    for module_name, module in modules.items():
        ASTRA_CORE.register_module(
            module_name,
            module,
        )

        ASTRA_CORE.set_module_status(
            module_name,
            "ready",
        )

    # Проверка состояния баз данных.
    database_status = ASTRA_DB.database_status()

    for name, info in database_status.items():
        if info.get("healthy"):
            logger.info("DATABASE OK: %s", name)
        else:
            logger.error("DATABASE ERROR: %s", name)

    # Проверка основных компонентов.
    self_test = astra_core_self_test()

    logger.info(
        "CORE SELF TEST: %s",
        astra_safe_json(self_test),
    )

    logger.info(
        "SEARCH PROVIDERS REGISTERED: %s",
        len(ASTRA_SEARCH.providers),
    )

    logger.info(
        "ALGORITHMIC AGENTS REGISTERED: %s",
        len(ASTRA_AGENTS.agents),
    )

    logger.info(
        "KNOWLEDGE TARGET: %s",
        Config.TARGET_KNOWLEDGE,
    )

    logger.info(
        "SOURCE TARGET: %s",
        Config.TARGET_SOURCES,
    )

    print("=" * 60)
    print("NEAI ASTRA INITIALIZATION COMPLETE")
    print("=" * 60)

    return {
        "databases": database_status,
        "self_test": self_test,
        "providers": len(ASTRA_SEARCH.providers),
        "agents": len(ASTRA_AGENTS.agents),
    }


# ------------------------------------------------------------
# COMPATIBILITY HELPERS
# ------------------------------------------------------------

# В некоторых вариантах интерфейса обновление сообщения
# визуализации может называться иначе. Этот безопасный
# резервный метод не ломает работу поиска, если метода нет.

if not hasattr(ASTRA_LIVE, "update_telegram_message"):

    async def astra_live_update_fallback(
        self,
        bot,
        session_id,
        force=False,
    ):
        return None

    ASTRA_LIVE.update_telegram_message = (
        astra_live_update_fallback.__get__(
            ASTRA_LIVE,
            type(ASTRA_LIVE),
        )
    )


# ------------------------------------------------------------
# ADDITIONAL TELEGRAM COMMANDS
# ------------------------------------------------------------

async def astra_help_command(update, context):
    text = (
        "🔭 <b>NEAI ASTRA 8.2 ULTRA MAX</b>\n\n"
        "<b>Команды:</b>\n"
        "/start — главное меню\n"
        "/help — помощь\n"
        "/about — паспорт системы\n"
        "/stats — статистика\n"
        "/search запрос — обычный поиск\n"
        "/deep запрос — глубокий поиск\n"
        "/all запрос — поиск по всем подходящим источникам\n"
        "/evolve — обработка новых знаний\n"
        "/fact запрос — проверка утверждения\n"
        "/history — история исследований\n"
        "/favorites — избранное\n"
        "/kb — база знаний\n"
        "/save — сохранить последний результат\n"
        "/admin — панель администратора\n\n"
        "Также можно отправить поисковый запрос "
        "обычным сообщением."
    )

    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
    )


async def astra_about_command(update, context):
    await update.effective_message.reply_text(
        "ℹ️ Откройте паспорт системы через главное меню.",
        reply_markup=ASTRA_TELEGRAM.main_keyboard(),
    )


async def astra_stats_command(update, context):
    stats = ASTRA_DB.statistics()

    lines = [
        "📊 <b>СТАТИСТИКА NEAI ASTRA</b>",
        "",
    ]

    for database, tables in stats.items():
        lines.append(
            "<b>" + astra_escape_html(str(database)) + "</b>"
        )

        if isinstance(tables, dict):
            for table, count in tables.items():
                lines.append(
                    f"• {astra_escape_html(str(table))}: {count}"
                )

    lines.append(
        f"\nПровайдеров: {len(ASTRA_SEARCH.providers)}"
    )

    lines.append(
        f"Агентов: {len(ASTRA_AGENTS.agents)}"
    )

    await update.effective_message.reply_text(
        "\n".join(lines)[:3900],
        parse_mode=ParseMode.HTML,
    )


async def astra_search_command(update, context):
    if not context.args:
        await update.effective_message.reply_text(
            "Укажите запрос после команды.\n"
            "Пример: /search искусственный интеллект"
        )
        return

    user_id = update.effective_user.id
    query = " ".join(context.args)

    ASTRA_USER_SESSIONS[user_id] = {
        "mode": "normal",
        "direction": None,
    }

    await update.effective_message.reply_text(
        "Запрос принят. Отправьте его обычным сообщением "
        "или используйте кнопку поиска в меню."
    )

    ASTRA_USER_SESSIONS[user_id]["pending_query"] = query


async def astra_deep_command(update, context):
    if not context.args:
        await update.effective_message.reply_text(
            "Пример: /deep квантовые вычисления"
        )
        return

    user_id = update.effective_user.id
    query = " ".join(context.args)

    ASTRA_USER_SESSIONS[user_id] = {
        "mode": "deep",
        "direction": None,
        "pending_query": query,
    }

    await update.effective_message.reply_text(
        "Deep Search выбран. Отправьте запрос "
        "обычным сообщением для запуска."
    )


async def astra_all_command(update, context):
    if not context.args:
        await update.effective_message.reply_text(
            "Пример: /all история космических исследований"
        )
        return

    user_id = update.effective_user.id
    query = " ".join(context.args)

    ASTRA_USER_SESSIONS[user_id] = {
        "mode": "all",
        "direction": None,
        "pending_query": query,
    }

    await update.effective_message.reply_text(
        "Режим поиска по всем подходящим источникам выбран. "
        "Отправьте запрос обычным сообщением."
    )


async def astra_fact_command(update, context):
    if not context.args:
        await update.effective_message.reply_text(
            "Пример: /fact Вода кипит при 100 градусах"
        )
        return

    user_id = update.effective_user.id

    ASTRA_USER_SESSIONS[user_id] = {
        "mode": "deep",
        "direction": None,
        "tool": "fact",
        "pending_query": " ".join(context.args),
    }

    await update.effective_message.reply_text(
        "Проверка подготовлена. Отправьте утверждение "
        "обычным сообщением."
    )


async def astra_history_command(update, context):
    rows = ASTRA_TELEGRAM.read_user_table(
        "search_history",
        update.effective_user.id,
    )

    if not rows:
        await update.effective_message.reply_text(
            "История исследований пока пуста."
        )
        return

    lines = ["🕘 <b>ИСТОРИЯ</b>", ""]

    for index, row in enumerate(rows, 1):
        value = (
            row.get("query")
            or row.get("search_query")
            or "Без запроса"
        )

        lines.append(
            f"{index}. {astra_escape_html(str(value))}"
        )

    await update.effective_message.reply_text(
        "\n".join(lines)[:3900],
        parse_mode=ParseMode.HTML,
    )


async def astra_favorites_command(update, context):
    rows = ASTRA_TELEGRAM.read_user_table(
        "favorites",
        update.effective_user.id,
    )

    if not rows:
        await update.effective_message.reply_text(
            "Избранное пока пусто."
        )
        return

    lines = ["⭐ <b>ИЗБРАННОЕ</b>", ""]

    for index, row in enumerate(rows, 1):
        title = (
            row.get("title")
            or row.get("name")
            or "Без названия"
        )

        lines.append(
            f"{index}. {astra_escape_html(str(title))}"
        )

    await update.effective_message.reply_text(
        "\n".join(lines)[:3900],
        parse_mode=ParseMode.HTML,
    )


async def astra_kb_command(update, context):
    main_count = ASTRA_DB.count(
        "main",
        "knowledge",
    )

    genesis_count = ASTRA_DB.count(
        "genesis",
        "genesis_knowledge",
    )

    source_count = ASTRA_DB.count(
        "main",
        "sources",
    )

    await update.effective_message.reply_text(
        "📚 <b>ASTRA KNOWLEDGE BASE</b>\n\n"
        f"Основная база: {main_count}\n"
        f"GENESIS: {genesis_count}\n"
        f"Источники: {source_count}",
        parse_mode=ParseMode.HTML,
    )


async def astra_save_command(update, context):
    user_id = update.effective_user.id
    result = ASTRA_LAST_RESULTS.get(user_id)

    if not result:
        await update.effective_message.reply_text(
            "Сначала выполните поиск."
        )
        return

    saved = 0

    for source in result.get("sources", [])[:50]:
        outcome = ASTRA_DB.save_genesis_knowledge({
            "id": astra_knowledge_id(
                source.get("title", "")
                + source.get("content", "")
            ),
            "title": source.get("title", ""),
            "content": source.get("content", ""),
            "source_id": source.get("id"),
            "source_url": source.get("url"),
            "provider": source.get("provider"),
            "confidence": 0.0,
            "verification_status": "unverified",
            "created_at": astra_timestamp(),
        })

        if outcome.get("saved"):
            saved += 1

    await update.effective_message.reply_text(
        f"💾 Новых записей GENESIS: {saved}\n"
        "Непроверенные записи не считаются подтверждёнными."
    )


async def astra_evolve_command(update, context):
    if not astra_is_admin(update.effective_user.id):
        await update.effective_message.reply_text(
            "Доступ запрещён. Команда доступна администратору."
        )
        return

    status = await update.effective_message.reply_text(
        "🧠 Запущена обработка базы знаний..."
    )

    try:
        # Ищем доступный метод запуска эволюции.
        method = None

        for method_name in (
            "run_cycle",
            "run",
            "process",
            "evolve",
        ):
            candidate = getattr(
                ASTRA_EVOLUTION,
                method_name,
                None,
            )

            if callable(candidate):
                method = candidate
                break

        if method is None:
            await status.edit_text(
                "Метод запуска эволюции не найден."
            )
            return

        result = await astra_call_maybe_async(method)

        await status.edit_text(
            "🧠 <b>Обработка завершена</b>\n\n"
            + astra_escape_html(
                astra_clip(
                    astra_safe_json(result),
                    2500,
                )
            ),
            parse_mode=ParseMode.HTML,
        )

    except Exception:
        logger.exception("Knowledge evolution command failed")

        await status.edit_text(
            "Ошибка во время обработки базы знаний. "
            "Подробности записаны в журнал."
        )


# ------------------------------------------------------------
# APPLICATION SETUP
# ------------------------------------------------------------

def astra_register_all_handlers(application):
    ASTRA_TELEGRAM.register_handlers(application)

    application.add_handler(
        CommandHandler("help", astra_help_command)
    )

    application.add_handler(
        CommandHandler("about", astra_about_command)
    )

    application.add_handler(
        CommandHandler("stats", astra_stats_command)
    )

    application.add_handler(
        CommandHandler("search", astra_search_command)
    )

    application.add_handler(
        CommandHandler("deep", astra_deep_command)
    )

    application.add_handler(
        CommandHandler("all", astra_all_command)
    )

    application.add_handler(
        CommandHandler("fact", astra_fact_command)
    )

    application.add_handler(
        CommandHandler("history", astra_history_command)
    )

    application.add_handler(
        CommandHandler("favorites", astra_favorites_command)
    )

    application.add_handler(
        CommandHandler("kb", astra_kb_command)
    )

    application.add_handler(
        CommandHandler("save", astra_save_command)
    )

    application.add_handler(
        CommandHandler("evolve", astra_evolve_command)
    )


def astra_build_application():
    token = Config.BOT_TOKEN

    if not token:
        raise RuntimeError(
            "BOT_TOKEN is missing. "
            "Add Telegram bot token to environment variables."
        )

    application = (
        Application.builder()
        .token(token)
        .build()
    )

    astra_register_all_handlers(application)

    return application


# ------------------------------------------------------------
# STARTUP
# ------------------------------------------------------------

def main():
    try:
        Config.validate()

        asyncio.run(
            astra_initialize_system()
        )

        application = astra_build_application()

        logger.info(
            "Starting %s %s",
            ASTRA_NAME,
            ASTRA_VERSION,
        )

        print("Telegram bot is starting...")

        application.run_polling(
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=True,
        )

    except KeyboardInterrupt:
        logger.info("NEAI ASTRA stopped by user")

    except Exception:
        logger.exception(
            "FATAL STARTUP ERROR"
        )
        raise


if __name__ == "__main__":
    main()

# ============================================================
# END OF PART 10/10
# NEAI ASTRA 8.2 ULTRA MAX
# ============================================================
