
# ============================================================
# NEAI ASTRA 8.1 ULTRA MAX
# PART 1/10 — CORE SYSTEM
# ============================================================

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
import functools
import inspect
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import Counter, defaultdict
from typing import Any, Optional, Dict, List, Tuple

# ------------------------------------------------------------
# VERSION
# ------------------------------------------------------------

ASTRA_NAME = "NEAI ASTRA"
ASTRA_VERSION = "8.1 ULTRA MAX"
ASTRA_BUILD = "8101"
ASTRA_RELEASE = "2026-12-21"

# ------------------------------------------------------------
# CONFIGURATION
# ------------------------------------------------------------

class Config:

    BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
    ADMIN_IDS_RAW = os.getenv("ADMIN_IDS", "").strip()

    DATA_DIR = Path(
        os.getenv("DATA_DIR", "./astra_data")
    )

    BACKUP_DIR = DATA_DIR / "backups"
    LOG_DIR = DATA_DIR / "logs"
    EXPORT_DIR = DATA_DIR / "exports"
    CACHE_DIR = DATA_DIR / "cache"

    MAIN_DB = DATA_DIR / "astra_main.db"
    EVIDENCE_DB = DATA_DIR / "astra_evidence.db"
    GENESIS_DB = DATA_DIR / "astra_genesis.db"
    MEMORY_DB = DATA_DIR / "astra_memory.db"
    DATASET_DB = DATA_DIR / "astra_dataset.db"

    SOURCE_TARGET = 4000
    KNOWLEDGE_TARGET = 2500

    AGENT_COUNT = 6

    MAX_QUERY_LENGTH = 5000
    MAX_TEXT_LENGTH = 30000
    MAX_RESULTS = 100
    MAX_CONCURRENT_REQUESTS = 10

    REQUESTS_PER_MINUTE = 30
    REQUESTS_PER_HOUR = 500

    MAX_ACTIVE_USERS = 5000
    MAX_BACKUP_FILES = 20

    EXTERNAL_AI_ENABLED = False

    OPENALEX_ENABLED = True
    CROSSREF_ENABLED = True
    EUROPE_PMC_ENABLED = True
    ARXIV_ENABLED = True
    DATACITE_ENABLED = True
    PUBMED_ENABLED = True

    @classmethod
    def create_directories(cls):
        for directory in (
            cls.DATA_DIR,
            cls.BACKUP_DIR,
            cls.LOG_DIR,
            cls.EXPORT_DIR,
            cls.CACHE_DIR
        ):
            directory.mkdir(parents=True, exist_ok=True)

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
                "BOT_TOKEN is missing. "
                "Add Telegram bot token in Render Environment."
            )

        if ":" not in cls.BOT_TOKEN:
            raise RuntimeError(
                "BOT_TOKEN format is invalid."
            )

        if cls.SOURCE_TARGET < 1:
            raise RuntimeError("Invalid SOURCE_TARGET")

        if cls.KNOWLEDGE_TARGET < 1:
            raise RuntimeError("Invalid KNOWLEDGE_TARGET")

        return True


# ------------------------------------------------------------
# LOGGING
# ------------------------------------------------------------

Config.create_directories()

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    ),
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(
            Config.LOG_DIR / "astra.log",
            encoding="utf-8"
        )
    ]
)

logger = logging.getLogger("NEAI_ASTRA")


# ------------------------------------------------------------
# TIME UTILITIES
# ------------------------------------------------------------

def astra_now():
    return datetime.now(timezone.utc)


def astra_timestamp():
    return astra_now().isoformat()


def astra_parse_datetime(value):

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)

        return value

    if not value:
        return None

    try:
        parsed = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed

    except (ValueError, TypeError):
        return None


# ------------------------------------------------------------
# TEXT UTILITIES
# ------------------------------------------------------------

def astra_normalize_text(value):

    if value is None:
        return ""

    value = unicodedata.normalize(
        "NFKC",
        str(value)
    )

    value = value.lower().strip()
    value = re.sub(r"\s+", " ", value)

    return value


def astra_clean_text(value, max_length=None):

    if value is None:
        return ""

    value = html.unescape(str(value))
    value = re.sub(r"<[^>]*>", " ", value)
    value = re.sub(r"\s+", " ", value)
    value = value.strip()

    if max_length:
        value = value[:max_length]

    return value


def astra_extract_keywords(text, limit=30):

    text = astra_normalize_text(text)

    words = re.findall(
        r"[a-zа-яё0-9][a-zа-яё0-9_-]{2,}",
        text,
        flags=re.IGNORECASE
    )

    stop_words = {
        "это", "как", "что", "или", "для",
        "при", "над", "под", "они", "она",
        "его", "ее", "their", "with", "from",
        "this", "that", "have", "will", "been",
        "the", "and", "for", "are", "was"
    }

    filtered = [
        word for word in words
        if word not in stop_words
    ]

    counts = Counter(filtered)

    return [
        word
        for word, _ in counts.most_common(limit)
    ]


def astra_hash(value):

    value = astra_normalize_text(value)

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def astra_generate_id(prefix="ASTRA"):

    return (
        prefix.upper()
        + "_"
        + uuid.uuid4().hex[:16].upper()
    )


def astra_source_id(content):

    return "SRC_" + astra_hash(content)[:20].upper()


def astra_knowledge_id(content):

    return "KNW_" + astra_hash(content)[:20].upper()


def astra_safe_json(value, fallback=None):

    if fallback is None:
        fallback = {}

    if value is None:
        return fallback

    if isinstance(value, (dict, list)):
        return value

    try:
        return json.loads(value)

    except (ValueError, TypeError):
        return fallback


def astra_json_dumps(value):

    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            default=str
        )

    except Exception:
        return "{}"


def astra_escape_html(value):

    return html.escape(
        str(value or ""),
        quote=True
    )


def astra_clip(value, limit=1000):

    value = str(value or "")

    if len(value) <= limit:
        return value

    return value[:limit] + "..."


def astra_safe_filename(value):

    value = str(value or "astra_file")

    value = re.sub(
        r"[^a-zA-Zа-яА-ЯёЁ0-9_.-]+",
        "_",
        value
    )

    value = value.strip("._")

    return value[:100] or "astra_file"


def astra_validate_query(query):

    query = astra_clean_text(
        query,
        Config.MAX_QUERY_LENGTH
    )

    if len(query) < 2:
        return None

    return query


def astra_user_id(update):

    try:
        if update and update.effective_user:
            return int(update.effective_user.id)

    except Exception:
        pass

    return 0


def astra_is_admin(user_id):

    try:
        return int(user_id) in Config.get_admin_ids()

    except (TypeError, ValueError):
        return False


# ------------------------------------------------------------
# HEALTH MONITOR
# ------------------------------------------------------------

class AstraHealthMonitor:

    def __init__(self):

        self.started_at = time.time()

        self.metrics = {
            "requests": 0,
            "errors": 0,
            "successful_requests": 0,
            "sources_found": 0,
            "sources_saved": 0,
            "knowledge_saved": 0
        }

        self.modules = {}
        self.last_error = None

    def increment(self, metric, amount=1):

        self.metrics[metric] = (
            self.metrics.get(metric, 0) + amount
        )

    def register_module(
        self,
        name,
        status="initialized",
        details=None
    ):

        self.modules[name] = {
            "status": status,
            "details": details or {},
            "updated_at": astra_timestamp()
        }

    def error(self, error, module="unknown"):

        self.metrics["errors"] += 1

        self.last_error = {
            "module": module,
            "message": str(error)[:1000],
            "time": astra_timestamp()
        }

        logger.error(
            "ASTRA error in %s: %s",
            module,
            error
        )

    def status(self):

        return {
            "uptime": round(
                time.time() - self.started_at,
                2
            ),
            "metrics": dict(self.metrics),
            "modules": dict(self.modules),
            "last_error": self.last_error
        }


ASTRA_HEALTH = AstraHealthMonitor()


# ------------------------------------------------------------
# ASTRA CORE
# ------------------------------------------------------------

class AstraCore:

    def __init__(self):

        self.name = ASTRA_NAME
        self.version = ASTRA_VERSION
        self.build = ASTRA_BUILD

        self.initialized = False
        self.modules = {}

        self.started_at = None
        self.lock = asyncio.Lock()

    async def initialize(self):

        async with self.lock:

            if self.initialized:
                return True

            self.started_at = astra_timestamp()

            Config.create_directories()
            Config.validate()

            self.initialized = True

            logger.info(
                "%s %s core initialized",
                self.name,
                self.version
            )

            return True

    # IMPORTANT:
    # This method is synchronous.
    # NEVER use await ASTRA_CORE.register_module(...)

    def register_module(
        self,
        name,
        metadata=None
    ):

        name = str(name).strip()

        if not name:
            raise ValueError(
                "Module name cannot be empty"
            )

        self.modules[name] = {
            "name": name,
            "metadata": metadata or {},
            "status": "registered",
            "registered_at": astra_timestamp()
        }

        ASTRA_HEALTH.register_module(
            name,
            "registered",
            metadata or {}
        )

        logger.info(
            "Module registered: %s",
            name
        )

        return True

    def set_module_status(
        self,
        name,
        status,
        details=None
    ):

        if name not in self.modules:
            self.register_module(name)

        self.modules[name]["status"] = status

        self.modules[name]["updated_at"] = (
            astra_timestamp()
        )

        if details is not None:
            self.modules[name]["details"] = details

        ASTRA_HEALTH.register_module(
            name,
            status,
            details or {}
        )

    def module_status(self):

        return {
            name: dict(info)
            for name, info in self.modules.items()
        }

    def status(self):

        return {
            "name": self.name,
            "version": self.version,
            "build": self.build,
            "initialized": self.initialized,
            "started_at": self.started_at,
            "modules": self.module_status(),
            "health": ASTRA_HEALTH.status()
        }


ASTRA_CORE = AstraCore()


# ------------------------------------------------------------
# CORE SELF TEST
# ------------------------------------------------------------

def astra_core_self_test():

    results = {}

    try:
        results["text_normalization"] = (
            astra_normalize_text(" ASTRA TEST ")
            == "astra test"
        )

        results["hash"] = (
            len(astra_hash("ASTRA")) == 64
        )

        results["json"] = (
            astra_safe_json('{"ok": true}').get("ok")
            is True
        )

        results["id_generation"] = (
            astra_generate_id().startswith("ASTRA_")
        )

        results["html_escape"] = (
            "&lt;" in astra_escape_html("<")
        )

        results["directories"] = (
            Config.DATA_DIR.exists()
        )

    except Exception as error:

        ASTRA_HEALTH.error(
            error,
            "core_self_test"
        )

        results["fatal_error"] = str(error)

    passed = all(
        value is True
        for value in results.values()
    )

    return {
        "passed": passed,
        "tests": results,
        "timestamp": astra_timestamp()
    }


# ------------------------------------------------------------
# RUNTIME INFORMATION
# ------------------------------------------------------------

def astra_runtime_mode():

    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "version": ASTRA_VERSION,
        "build": ASTRA_BUILD,
        "external_ai": Config.EXTERNAL_AI_ENABLED,
        "data_directory": str(Config.DATA_DIR)
    }


logger.info(
    "NEAI ASTRA %s CORE LOADED",
    ASTRA_VERSION
)

# END OF PART 1/10

# ============================================================
# NEAI ASTRA 8.1 ULTRA MAX
# PART 2/10 — DATABASE INTELLIGENCE
# ============================================================

import threading
from contextlib import contextmanager


# ------------------------------------------------------------
# DATABASE BASE CLASS
# ------------------------------------------------------------

class AstraDatabase:

    def __init__(self, name, path):

        self.name = name
        self.path = Path(path)

        self.lock = threading.RLock()
        self.initialized = False

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

    @contextmanager
    def connect(self):

        connection = sqlite3.connect(
            str(self.path),
            timeout=30,
            check_same_thread=False
        )

        connection.row_factory = sqlite3.Row

        try:
            connection.execute(
                "PRAGMA foreign_keys = ON"
            )

            connection.execute(
                "PRAGMA busy_timeout = 30000"
            )

            yield connection

        except Exception:
            connection.rollback()
            raise

        finally:
            connection.close()

    @contextmanager
    def transaction(self):

        with self.lock:
            with self.connect() as connection:

                try:
                    connection.execute(
                        "BEGIN IMMEDIATE"
                    )

                    yield connection

                    connection.commit()

                except Exception:
                    connection.rollback()
                    raise

    async def execute(
        self,
        query,
        params=()
    ):

        def operation():

            with self.transaction() as connection:

                cursor = connection.execute(
                    query,
                    params
                )

                return {
                    "rowcount": cursor.rowcount,
                    "lastrowid": cursor.lastrowid
                }

        return await asyncio.to_thread(operation)

    async def executemany(
        self,
        query,
        params
    ):

        def operation():

            with self.transaction() as connection:

                cursor = connection.executemany(
                    query,
                    params
                )

                return cursor.rowcount

        return await asyncio.to_thread(operation)

    async def fetch_all(
        self,
        query,
        params=()
    ):

        def operation():

            with self.lock:
                with self.connect() as connection:

                    cursor = connection.execute(
                        query,
                        params
                    )

                    return [
                        dict(row)
                        for row in cursor.fetchall()
                    ]

        return await asyncio.to_thread(operation)

    async def fetch_one(
        self,
        query,
        params=()
    ):

        def operation():

            with self.lock:
                with self.connect() as connection:

                    cursor = connection.execute(
                        query,
                        params
                    )

                    row = cursor.fetchone()

                    return dict(row) if row else None

        return await asyncio.to_thread(operation)

    async def count(self, table):

        if not re.fullmatch(
            r"[A-Za-z_][A-Za-z0-9_]*",
            str(table)
        ):
            raise ValueError("Invalid table name")

        def operation():

            with self.lock:
                with self.connect() as connection:

                    exists = connection.execute(
                        """
                        SELECT name
                        FROM sqlite_master
                        WHERE type = 'table'
                        AND name = ?
                        """,
                        (table,)
                    ).fetchone()

                    if not exists:
                        return 0

                    result = connection.execute(
                        f'SELECT COUNT(*) AS total FROM "{table}"'
                    ).fetchone()

                    return int(result["total"])

        return await asyncio.to_thread(operation)

    async def integrity_check(self):

        result = await self.fetch_one(
            "PRAGMA quick_check"
        )

        return bool(
            result
            and result.get("quick_check") == "ok"
        )

    async def status(self):

        try:

            integrity = await self.integrity_check()

            size = (
                self.path.stat().st_size
                if self.path.exists()
                else 0
            )

            return {
                "name": self.name,
                "path": str(self.path),
                "exists": self.path.exists(),
                "size_bytes": size,
                "initialized": self.initialized,
                "integrity": integrity,
                "status": (
                    "healthy"
                    if integrity
                    else "warning"
                )
            }

        except Exception as error:

            return {
                "name": self.name,
                "status": "error",
                "error": str(error)
            }


# ------------------------------------------------------------
# MAIN DATABASE
# ------------------------------------------------------------

class AstraMainDatabase(AstraDatabase):

    def __init__(self):

        super().__init__(
            "main",
            Config.MAIN_DB
        )

    async def initialize(self):

        with self.transaction() as connection:

            connection.executescript("""
                CREATE TABLE IF NOT EXISTS metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT,
                    updated_at TEXT
                );

                CREATE TABLE IF NOT EXISTS knowledge (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    category TEXT DEFAULT 'general',
                    source TEXT DEFAULT '',
                    source_id TEXT DEFAULT '',
                    content_hash TEXT UNIQUE,
                    confidence REAL DEFAULT 0.5,
                    verification_status TEXT DEFAULT 'unverified',
                    keywords TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER,
                    query TEXT,
                    response TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS knowledge_tags (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    knowledge_id TEXT NOT NULL,
                    tag TEXT NOT NULL,
                    created_at TEXT,
                    UNIQUE(knowledge_id, tag),
                    FOREIGN KEY(knowledge_id)
                        REFERENCES knowledge(id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS knowledge_links (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    relationship TEXT DEFAULT 'related',
                    confidence REAL DEFAULT 0.5,
                    created_at TEXT,
                    UNIQUE(source_id, target_id, relationship)
                );

                CREATE INDEX IF NOT EXISTS idx_knowledge_category
                ON knowledge(category);

                CREATE INDEX IF NOT EXISTS idx_knowledge_hash
                ON knowledge(content_hash);

                CREATE INDEX IF NOT EXISTS idx_knowledge_created
                ON knowledge(created_at);

                CREATE INDEX IF NOT EXISTS idx_knowledge_source
                ON knowledge(source_id);

                CREATE INDEX IF NOT EXISTS idx_conversations_user
                ON conversations(user_id);
            """)

        self.initialized = True

        logger.info("MAIN database initialized")


# ------------------------------------------------------------
# EVIDENCE DATABASE
# ------------------------------------------------------------

class AstraEvidenceDatabase(AstraDatabase):

    def __init__(self):

        super().__init__(
            "evidence",
            Config.EVIDENCE_DB
        )

    async def initialize(self):

        with self.transaction() as connection:

            connection.executescript("""
                CREATE TABLE IF NOT EXISTS sources (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    url TEXT DEFAULT '',
                    doi TEXT DEFAULT '',
                    authors TEXT DEFAULT '',
                    publication_year INTEGER,
                    publisher TEXT DEFAULT '',
                    abstract TEXT DEFAULT '',
                    content TEXT DEFAULT '',
                    source_type TEXT DEFAULT 'unknown',
                    provider TEXT DEFAULT '',
                    content_hash TEXT,
                    reliability REAL DEFAULT 0.5,
                    verification_status TEXT DEFAULT 'unverified',
                    keywords TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                );

                CREATE UNIQUE INDEX IF NOT EXISTS
                idx_sources_doi_unique
                ON sources(doi)
                WHERE doi != '';

                CREATE INDEX IF NOT EXISTS idx_sources_hash
                ON sources(content_hash);

                CREATE INDEX IF NOT EXISTS idx_sources_year
                ON sources(publication_year);

                CREATE INDEX IF NOT EXISTS idx_sources_provider
                ON sources(provider);

                CREATE TABLE IF NOT EXISTS claims (
                    id TEXT PRIMARY KEY,
                    claim TEXT NOT NULL,
                    confidence REAL DEFAULT 0.5,
                    verification_status TEXT DEFAULT 'unverified',
                    evidence_count INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_claims_status
                ON claims(verification_status);

                CREATE TABLE IF NOT EXISTS source_claims (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    claim_id TEXT NOT NULL,
                    relationship TEXT DEFAULT 'supports',
                    confidence REAL DEFAULT 0.5,
                    created_at TEXT,
                    UNIQUE(source_id, claim_id, relationship),
                    FOREIGN KEY(source_id)
                        REFERENCES sources(id)
                        ON DELETE CASCADE,
                    FOREIGN KEY(claim_id)
                        REFERENCES claims(id)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_source_claims_source
                ON source_claims(source_id);

                CREATE INDEX IF NOT EXISTS idx_source_claims_claim
                ON source_claims(claim_id);

                CREATE TABLE IF NOT EXISTS source_checks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    check_type TEXT NOT NULL,
                    result TEXT DEFAULT '',
                    confidence REAL DEFAULT 0.5,
                    checked_at TEXT NOT NULL,
                    FOREIGN KEY(source_id)
                        REFERENCES sources(id)
                        ON DELETE CASCADE
                );
            """)

        self.initialized = True

        logger.info("EVIDENCE database initialized")


# ------------------------------------------------------------
# GENESIS DATABASE
# ------------------------------------------------------------

class AstraGenesisDatabase(AstraDatabase):

    def __init__(self):

        super().__init__(
            "genesis",
            Config.GENESIS_DB
        )

    async def initialize(self):

        with self.transaction() as connection:

            connection.executescript("""
                CREATE TABLE IF NOT EXISTS genesis_knowledge (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    category TEXT DEFAULT 'general',
                    source TEXT DEFAULT '',
                    source_id TEXT DEFAULT '',
                    content_hash TEXT UNIQUE,
                    confidence REAL DEFAULT 0.5,
                    verification_status TEXT DEFAULT 'unverified',
                    keywords TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT,
                    promoted INTEGER DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_genesis_hash
                ON genesis_knowledge(content_hash);

                CREATE INDEX IF NOT EXISTS idx_genesis_category
                ON genesis_knowledge(category);

                CREATE TABLE IF NOT EXISTS relationships (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    relationship TEXT DEFAULT 'related',
                    confidence REAL DEFAULT 0.5,
                    created_at TEXT,
                    UNIQUE(source_id, target_id, relationship)
                );

                CREATE INDEX IF NOT EXISTS idx_genesis_relationships
                ON relationships(source_id, target_id);

                CREATE TABLE IF NOT EXISTS evolution_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    object_id TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    metadata TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_evolution_type
                ON evolution_log(event_type);

                CREATE INDEX IF NOT EXISTS idx_evolution_date
                ON evolution_log(created_at);
            """)

        self.initialized = True

        logger.info("GENESIS database initialized")


# ------------------------------------------------------------
# MEMORY DATABASE
# ------------------------------------------------------------

class AstraMemoryDatabase(AstraDatabase):

    def __init__(self):

        super().__init__(
            "memory",
            Config.MEMORY_DB
        )

    async def initialize(self):

        with self.transaction() as connection:

            connection.executescript("""
                CREATE TABLE IF NOT EXISTS memory_records (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER,
                    category TEXT DEFAULT 'general',
                    content TEXT NOT NULL,
                    content_hash TEXT,
                    importance REAL DEFAULT 0.5,
                    metadata TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_memory_user
                ON memory_records(user_id);

                CREATE INDEX IF NOT EXISTS idx_memory_category
                ON memory_records(category);

                CREATE TABLE IF NOT EXISTS memory_sessions (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER,
                    title TEXT DEFAULT '',
                    summary TEXT DEFAULT '',
                    metadata TEXT DEFAULT '{}',
                    started_at TEXT NOT NULL,
                    updated_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_memory_sessions_user
                ON memory_sessions(user_id);

                CREATE TABLE IF NOT EXISTS memory_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    user_id INTEGER,
                    event_type TEXT NOT NULL,
                    content TEXT DEFAULT '',
                    metadata TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_memory_events_user
                ON memory_events(user_id);

                CREATE INDEX IF NOT EXISTS idx_memory_events_session
                ON memory_events(session_id);
            """)

        self.initialized = True

        logger.info("MEMORY database initialized")


# ------------------------------------------------------------
# DATASET DATABASE
# ------------------------------------------------------------

class AstraDatasetDatabase(AstraDatabase):

    def __init__(self):

        super().__init__(
            "datasets",
            Config.DATASET_DB
        )

    async def initialize(self):

        with self.transaction() as connection:

            connection.executescript("""
                CREATE TABLE IF NOT EXISTS datasets (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    category TEXT DEFAULT 'general',
                    record_count INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_datasets_category
                ON datasets(category);

                CREATE TABLE IF NOT EXISTS dataset_records (
                    id TEXT PRIMARY KEY,
                    dataset_id TEXT NOT NULL,
                    title TEXT DEFAULT '',
                    content TEXT NOT NULL,
                    category TEXT DEFAULT 'general',
                    source TEXT DEFAULT '',
                    source_id TEXT DEFAULT '',
                    content_hash TEXT,
                    confidence REAL DEFAULT 0.5,
                    verification_status TEXT DEFAULT 'unverified',
                    quality_score REAL DEFAULT 0.5,
                    keywords TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(dataset_id)
                        REFERENCES datasets(id)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_dataset_records_dataset
                ON dataset_records(dataset_id);

                CREATE INDEX IF NOT EXISTS idx_dataset_records_hash
                ON dataset_records(content_hash);

                CREATE INDEX IF NOT EXISTS idx_dataset_records_category
                ON dataset_records(category);

                CREATE TABLE IF NOT EXISTS dataset_exports (
                    id TEXT PRIMARY KEY,
                    dataset_id TEXT NOT NULL,
                    file_format TEXT NOT NULL,
                    file_path TEXT DEFAULT '',
                    record_count INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                );
            """)

        self.initialized = True

        logger.info("DATASETS database initialized")


# ------------------------------------------------------------
# DATABASE REGISTRY
# ------------------------------------------------------------

ASTRA_DATABASES = {

    "main": AstraMainDatabase(),

    "evidence": AstraEvidenceDatabase(),

    "genesis": AstraGenesisDatabase(),

    "memory": AstraMemoryDatabase(),

    "datasets": AstraDatasetDatabase()
}

# Compatibility alias for older code.
# Both names refer to the SAME database object.

ASTRA_DATABASES["dataset"] = ASTRA_DATABASES["datasets"]


# ------------------------------------------------------------
# INITIALIZE ALL DATABASES
# ------------------------------------------------------------

async def astra_initialize_databases():

    Config.create_directories()

    results = {}

    required = (
        "main",
        "evidence",
        "genesis",
        "memory",
        "datasets"
    )

    for name in required:

        database = ASTRA_DATABASES[name]

        try:

            await database.initialize()

            results[name] = {
                "success": True,
                "status": "initialized"
            }

            ASTRA_CORE.register_module(
                "database_" + name,
                {"database": name}
            )

        except Exception as error:

            results[name] = {
                "success": False,
                "error": str(error)
            }

            ASTRA_HEALTH.error(
                error,
                "database_" + name
            )

            raise RuntimeError(
                "Database initialization failed: "
                + name
                + ": "
                + str(error)
            ) from error

    logger.info(
        "All five ASTRA databases initialized"
    )

    return results


# ------------------------------------------------------------
# DATABASE STATISTICS
# ------------------------------------------------------------

async def astra_database_statistics():

    result = {}

    for name in (
        "main",
        "evidence",
        "genesis",
        "memory",
        "datasets"
    ):

        database = ASTRA_DATABASES[name]

        try:

            status = await database.status()

            result[name] = status

        except Exception as error:

            result[name] = {
                "status": "error",
                "error": str(error)
            }

    return result


# ------------------------------------------------------------
# DATABASE HEALTH
# ------------------------------------------------------------

async def astra_database_health():

    results = await astra_database_statistics()

    healthy = 0
    failed = 0

    for name, info in results.items():

        if info.get("integrity") is True:
            healthy += 1
        else:
            failed += 1

    return {
        "total": 5,
        "healthy": healthy,
        "failed": failed,
        "databases": results,
        "status": (
            "healthy"
            if failed == 0
            else "warning"
        )
    }


# ------------------------------------------------------------
# DATABASE COUNTERS
# ------------------------------------------------------------

async def astra_database_counts():

    counts = {}

    table_map = {
        "main": [
            "knowledge",
            "conversations"
        ],
        "evidence": [
            "sources",
            "claims"
        ],
        "genesis": [
            "genesis_knowledge",
            "relationships",
            "evolution_log"
        ],
        "memory": [
            "memory_records",
            "memory_sessions",
            "memory_events"
        ],
        "datasets": [
            "datasets",
            "dataset_records",
            "dataset_exports"
        ]
    }

    for database_name, tables in table_map.items():

        database = ASTRA_DATABASES[database_name]

        counts[database_name] = {}

        for table in tables:

            counts[database_name][table] = (
                await database.count(table)
            )

    return counts


logger.info(
    "ASTRA DATABASE INTELLIGENCE 8.1 LOADED"
)

# END OF PART 2/10

# ============================================================
# NEAI ASTRA 8.1 ULTRA MAX
# PART 3/10 — SCIENTIFIC SOURCES ENGINE 2.0
# ============================================================

import aiohttp
import xml.etree.ElementTree as ET
from urllib.parse import quote


# ------------------------------------------------------------
# SOURCE CONFIGURATION
# ------------------------------------------------------------

class AstraSourceConfig:

    REQUEST_TIMEOUT = 25
    MAX_RESULTS_PER_PROVIDER = 20
    MAX_TOTAL_RESULTS = 100
    MAX_CONCURRENT_SEARCHES = 6

    USER_AGENT = (
        "NEAI-ASTRA/8.1 "
        "(Scientific Research Engine)"
    )

    PROVIDERS = {
        "openalex": Config.OPENALEX_ENABLED,
        "crossref": Config.CROSSREF_ENABLED,
        "europepmc": Config.EUROPE_PMC_ENABLED,
        "arxiv": Config.ARXIV_ENABLED,
        "datacite": Config.DATACITE_ENABLED,
        "pubmed": Config.PUBMED_ENABLED
    }


# ------------------------------------------------------------
# SOURCE NORMALIZER
# ------------------------------------------------------------

class AstraSourceNormalizer:

    @staticmethod
    def normalize(raw, provider):

        if not isinstance(raw, dict):
            return None

        title = astra_clean_text(
            raw.get("title", ""),
            2000
        )

        abstract = astra_clean_text(
            raw.get("abstract", ""),
            15000
        )

        content = astra_clean_text(
            raw.get("content", "") or abstract,
            30000
        )

        doi = str(
            raw.get("doi", "") or ""
        ).strip()

        doi = re.sub(
            r"^https?://(dx\.)?doi\.org/",
            "",
            doi,
            flags=re.IGNORECASE
        )

        url = str(
            raw.get("url", "") or ""
        ).strip()

        if not title:
            title = astra_clip(content, 300)

        if not title:
            return None

        authors = raw.get("authors", "")

        if isinstance(authors, list):
            authors = ", ".join(
                str(item)
                for item in authors[:30]
            )

        authors = astra_clean_text(
            authors,
            3000
        )

        year = raw.get("publication_year")

        try:
            year = int(year) if year else None

            if year and not 1000 <= year <= 3000:
                year = None

        except (ValueError, TypeError):
            year = None

        source_content = (
            title + " " + content
        ).strip()

        content_hash = astra_hash(
            (doi.lower() if doi else source_content)
        )

        keywords = raw.get("keywords", [])

        if isinstance(keywords, str):
            keywords = astra_extract_keywords(
                keywords,
                20
            )

        if not isinstance(keywords, list):
            keywords = []

        keywords = list(dict.fromkeys(
            astra_clean_text(item, 100)
            for item in keywords
            if item
        ))[:30]

        return {
            "id": (
                astra_source_id(
                    doi if doi else source_content
                )
            ),
            "title": title,
            "url": url,
            "doi": doi,
            "authors": authors,
            "publication_year": year,
            "publisher": astra_clean_text(
                raw.get("publisher", ""),
                500
            ),
            "abstract": abstract,
            "content": content,
            "source_type": astra_clean_text(
                raw.get("source_type", "publication"),
                100
            ),
            "provider": provider,
            "content_hash": content_hash,
            "reliability": 0.5,
            "verification_status": "unverified",
            "keywords": keywords,
            "created_at": astra_timestamp(),
            "updated_at": astra_timestamp()
        }


# ------------------------------------------------------------
# HTTP CLIENT
# ------------------------------------------------------------

class AstraHTTPClient:

    def __init__(self):

        self.timeout = aiohttp.ClientTimeout(
            total=AstraSourceConfig.REQUEST_TIMEOUT
        )

        self.semaphore = asyncio.Semaphore(
            AstraSourceConfig.MAX_CONCURRENT_SEARCHES
        )

        self.session = None

    async def get_session(self):

        if self.session is None or self.session.closed:

            self.session = aiohttp.ClientSession(
                timeout=self.timeout,
                headers={
                    "User-Agent": (
                        AstraSourceConfig.USER_AGENT
                    ),
                    "Accept": "*/*"
                }
            )

        return self.session

    async def get_json(
        self,
        url,
        params=None
    ):

        async with self.semaphore:

            session = await self.get_session()

            try:

                async with session.get(
                    url,
                    params=params
                ) as response:

                    if response.status != 200:

                        logger.warning(
                            "HTTP provider error %s: %s",
                            response.status,
                            url
                        )

                        return None

                    return await response.json(
                        content_type=None
                    )

            except (
                aiohttp.ClientError,
                asyncio.TimeoutError,
                ValueError
            ) as error:

                logger.warning(
                    "HTTP request failed: %s",
                    error
                )

                return None

    async def get_text(
        self,
        url,
        params=None
    ):

        async with self.semaphore:

            session = await self.get_session()

            try:

                async with session.get(
                    url,
                    params=params
                ) as response:

                    if response.status != 200:
                        return None

                    return await response.text()

            except (
                aiohttp.ClientError,
                asyncio.TimeoutError
            ) as error:

                logger.warning(
                    "HTTP text request failed: %s",
                    error
                )

                return None

    async def close(self):

        if self.session and not self.session.closed:

            await self.session.close()

            self.session = None


# ------------------------------------------------------------
# PROVIDER BASE
# ------------------------------------------------------------

class AstraSourceProvider:

    name = "base"

    def __init__(self, client):

        self.client = client

    async def search(self, query, limit=20):

        raise NotImplementedError


# ------------------------------------------------------------
# OPENALEX
# ------------------------------------------------------------

class AstraOpenAlexProvider(AstraSourceProvider):

    name = "openalex"

    async def search(self, query, limit=20):

        data = await self.client.get_json(
            "https://api.openalex.org/works",
            params={
                "search": query,
                "per-page": min(limit, 100),
                "select": (
                    "id,doi,title,publication_year,"
                    "authorships,primary_location,"
                    "abstract_inverted_index"
                )
            }
        )

        if not data:
            return []

        results = []

        for item in data.get("results", []):

            title = item.get("title") or ""

            authors = []

            for author in item.get(
                "authorships", []
            )[:30]:

                name = (
                    author.get("author", {}).get("display_name")
                )

                if name:
                    authors.append(name)

            abstract = ""

            inverted = item.get(
                "abstract_inverted_index"
            ) or {}

            if inverted:

                words = []

                try:

                    positions = []

                    for word, indexes in inverted.items():

                        for index in indexes:
                            positions.append(
                                (index, word)
                            )

                    words = [
                        word
                        for _, word in sorted(positions)
                    ]

                    abstract = " ".join(words)

                except Exception:
                    abstract = ""

            location = item.get(
                "primary_location"
            ) or {}

            source = location.get(
                "source"
            ) or {}

            results.append({
                "title": title,
                "doi": item.get("doi") or "",
                "url": item.get("id") or "",
                "authors": authors,
                "publication_year": item.get(
                    "publication_year"
                ),
                "publisher": source.get(
                    "display_name", ""
                ),
                "abstract": abstract,
                "content": abstract,
                "source_type": "scientific_work"
            })

        return results


# ------------------------------------------------------------
# CROSSREF
# ------------------------------------------------------------

class AstraCrossrefProvider(AstraSourceProvider):

    name = "crossref"

    async def search(self, query, limit=20):

        data = await self.client.get_json(
            "https://api.crossref.org/works",
            params={
                "query.bibliographic": query,
                "rows": min(limit, 100),
                "select": (
                    "DOI,title,author,published,"
                    "URL,publisher,abstract,type"
                )
            }
        )

        if not data:
            return []

        message = data.get("message", {})

        results = []

        for item in message.get("items", []):

            titles = item.get("title") or []

            title = (
                titles[0]
                if titles
                else ""
            )

            authors = []

            for author in item.get(
                "author", []
            )[:30]:

                name = " ".join(
                    filter(
                        None,
                        [
                            author.get("given", ""),
                            author.get("family", "")
                        ]
                    )
                )

                if name:
                    authors.append(name)

            date_parts = (
                item.get("published", {}).get(
                    "date-parts", []
                )
            )

            year = (
                date_parts[0][0]
                if date_parts and date_parts[0]
                else None
            )

            results.append({
                "title": title,
                "doi": item.get("DOI", ""),
                "url": item.get("URL", ""),
                "authors": authors,
                "publication_year": year,
                "publisher": item.get(
                    "publisher", ""
                ),
                "abstract": item.get(
                    "abstract", ""
                ),
                "source_type": item.get(
                    "type", "publication"
                )
            })

        return results


# ------------------------------------------------------------
# EUROPE PMC
# ------------------------------------------------------------

class AstraEuropePMCProvider(AstraSourceProvider):

    name = "europepmc"

    async def search(self, query, limit=20):

        data = await self.client.get_json(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
            params={
                "query": query,
                "format": "json",
                "pageSize": min(limit, 100),
                "resultType": "core"
            }
        )

        if not data:
            return []

        results = []

        for item in data.get("resultList", {}).get(
            "result", []
        ):

            doi = item.get("doi", "")

            pmid = item.get("pmid", "")

            url = (
                "https://pubmed.ncbi.nlm.nih.gov/"
                + str(pmid)
                + "/"
                if pmid
                else (
                    "https://doi.org/" + doi
                    if doi
                    else ""
                )
            )

            results.append({
                "title": item.get("title", ""),
                "doi": doi,
                "url": url,
                "authors": item.get(
                    "authorString", ""
                ),
                "publication_year": item.get(
                    "pubYear"
                ),
                "publisher": item.get(
                    "journalTitle", ""
                ),
                "abstract": item.get(
                    "abstractText", ""
                ),
                "source_type": "biomedical"
            })

        return results


# ------------------------------------------------------------
# ARXIV
# ------------------------------------------------------------

class AstraArxivProvider(AstraSourceProvider):

    name = "arxiv"

    async def search(self, query, limit=20):

        text = await self.client.get_text(
            "https://export.arxiv.org/api/query",
            params={
                "search_query": (
                    "all:" + query
                ),
                "start": 0,
                "max_results": min(limit, 100)
            }
        )

        if not text:
            return []

        try:

            root = ET.fromstring(text)

        except ET.ParseError:
            return []

        namespace = {
            "atom": "http://www.w3.org/2005/Atom"
        }

        results = []

        for entry in root.findall(
            "atom:entry",
            namespace
        ):

            title_node = entry.find(
                "atom:title",
                namespace
            )

            summary_node = entry.find(
                "atom:summary",
                namespace
            )

            title = (
                title_node.text
                if title_node is not None
                else ""
            )

            abstract = (
                summary_node.text
                if summary_node is not None
                else ""
            )

            authors = []

            for author in entry.findall(
                "atom:author",
                namespace
            ):

                name = author.find(
                    "atom:name",
                    namespace
                )

                if name is not None and name.text:
                    authors.append(name.text)

            published = entry.find(
                "atom:published",
                namespace
            )

            year = None

            if published is not None and published.text:

                try:
                    year = int(
                        published.text[:4]
                    )
                except ValueError:
                    pass

            link = entry.find(
                "atom:id",
                namespace
            )

            url = (
                link.text
                if link is not None
                else ""
            )

            results.append({
                "title": title,
                "doi": "",
                "url": url,
                "authors": authors,
                "publication_year": year,
                "publisher": "arXiv",
                "abstract": abstract,
                "source_type": "preprint"
            })

        return results


# ------------------------------------------------------------
# DATACITE
# ------------------------------------------------------------

class AstraDataCiteProvider(AstraSourceProvider):

    name = "datacite"

    async def search(self, query, limit=20):

        data = await self.client.get_json(
            "https://api.datacite.org/dois",
            params={
                "query": query,
                "page[size]": min(limit, 100)
            }
        )

        if not data:
            return []

        results = []

        for item in data.get("data", []):

            attributes = item.get(
                "attributes", {}
            )

            creators = []

            for creator in attributes.get(
                "creators", []
            )[:30]:

                name = creator.get("name")

                if name:
                    creators.append(name)

            titles = attributes.get(
                "titles", []
            )

            title = (
                titles[0].get("title", "")
                if titles
                else ""
            )

            publication_year = attributes.get(
                "publicationYear"
            )

            results.append({
                "title": title,
                "doi": attributes.get(
                    "doi", ""
                ),
                "url": attributes.get(
                    "url", ""
                ),
                "authors": creators,
                "publication_year": publication_year,
                "publisher": attributes.get(
                    "publisher", ""
                ),
                "abstract": "",
                "source_type": "research_data"
            })

        return results


# ------------------------------------------------------------
# PUBMED
# ------------------------------------------------------------

class AstraPubMedProvider(AstraSourceProvider):

    name = "pubmed"

    async def search(self, query, limit=20):

        search_data = await self.client.get_json(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
            params={
                "db": "pubmed",
                "term": query,
                "retmax": min(limit, 100),
                "retmode": "json"
            }
        )

        if not search_data:
            return []

        ids = search_data.get(
            "esearchresult", {}
        ).get("idlist", [])

        if not ids:
            return []

        summary = await self.client.get_json(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
            params={
                "db": "pubmed",
                "id": ",".join(ids),
                "retmode": "json"
            }
        )

        if not summary:
            return []

        results = []

        for pmid in ids:

            item = summary.get(
                "result", {}
            ).get(pmid, {})

            if not item:
                continue

            authors = [
                author.get("name", "")
                for author in item.get(
                    "authors", []
                )
            ]

            date = str(
                item.get("pubdate", "")
            )

            year_match = re.search(
                r"\b(19|20)\d{2}\b",
                date
            )

            year = (
                int(year_match.group(0))
                if year_match
                else None
            )

            results.append({
                "title": item.get(
                    "title", ""
                ),
                "doi": "",
                "url": (
                    "https://pubmed.ncbi.nlm.nih.gov/"
                    + str(pmid)
                    + "/"
                ),
                "authors": authors,
                "publication_year": year,
                "publisher": item.get(
                    "fulljournalname", ""
                ),
                "abstract": "",
                "source_type": "pubmed"
            })

        return results


# ------------------------------------------------------------
# SCIENTIFIC SOURCES ENGINE
# ------------------------------------------------------------

class AstraScientificSources:

    def __init__(self):

        self.database = ASTRA_DATABASES["evidence"]

        self.client = AstraHTTPClient()

        self.normalizer = AstraSourceNormalizer()

        self.providers = {
            "openalex": AstraOpenAlexProvider(
                self.client
            ),
            "crossref": AstraCrossrefProvider(
                self.client
            ),
            "europepmc": AstraEuropePMCProvider(
                self.client
            ),
            "arxiv": AstraArxivProvider(
                self.client
            ),
            "datacite": AstraDataCiteProvider(
                self.client
            ),
            "pubmed": AstraPubMedProvider(
                self.client
            )
        }

        self.statistics_cache = {
            "searches": 0,
            "found": 0,
            "saved": 0,
            "duplicates": 0,
            "errors": 0
        }

        self.initialized = False

        self.search_lock = asyncio.Lock()

    async def initialize(self):

        if not self.database.initialized:
            await self.database.initialize()

        self.initialized = True

        ASTRA_CORE.register_module(
            "scientific_sources_engine",
            {
                "providers": list(
                    self.providers.keys()
                )
            }
        )

        return True

    async def save_source(self, raw):

        if not self.initialized:
            await self.initialize()

        provider = raw.get(
            "provider",
            "unknown"
        )

        source = self.normalizer.normalize(
            raw,
            provider
        )

        if not source:
            return None

        try:

            with self.database.transaction() as connection:

                existing = None

                if source["doi"]:

                    existing = connection.execute(
                        """
                        SELECT id FROM sources
                        WHERE lower(doi) = lower(?)
                        LIMIT 1
                        """,
                        (source["doi"],)
                    ).fetchone()

                if not existing:

                    existing = connection.execute(
                        """
                        SELECT id FROM sources
                        WHERE content_hash = ?
                        LIMIT 1
                        """,
                        (source["content_hash"],)
                    ).fetchone()

                if existing:

                    existing_id = existing["id"]

                    connection.execute(
                        """
                        UPDATE sources
                        SET
                            title = CASE
                                WHEN length(?) > length(title)
                                THEN ?
                                ELSE title
                            END,
                            abstract = CASE
                                WHEN length(?) > length(abstract)
                                THEN ?
                                ELSE abstract
                            END,
                            url = CASE
                                WHEN url = '' THEN ?
                                ELSE url
                            END,
                            doi = CASE
                                WHEN doi = '' THEN ?
                                ELSE doi
                            END,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            source["title"],
                            source["title"],
                            source["abstract"],
                            source["abstract"],
                            source["url"],
                            source["doi"],
                            astra_timestamp(),
                            existing_id
                        )
                    )

                    self.statistics_cache[
                        "duplicates"
                    ] += 1

                    return existing_id

                connection.execute(
                    """
                    INSERT INTO sources (
                        id,
                        title,
                        url,
                        doi,
                        authors,
                        publication_year,
                        publisher,
                        abstract,
                        content,
                        source_type,
                        provider,
                        content_hash,
                        reliability,
                        verification_status,
                        keywords,
                        created_at,
                        updated_at
                    )
                    VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?, ?, ?
                    )
                    """,
                    (
                        source["id"],
                        source["title"],
                        source["url"],
                        source["doi"],
                        source["authors"],
                        source["publication_year"],
                        source["publisher"],
                        source["abstract"],
                        source["content"],
                        source["source_type"],
                        source["provider"],
                        source["content_hash"],
                        source["reliability"],
                        source["verification_status"],
                        astra_json_dumps(
                            source["keywords"]
                        ),
                        source["created_at"],
                        source["updated_at"]
                    )
                )

            self.statistics_cache["saved"] += 1

            ASTRA_HEALTH.increment(
                "sources_saved"
            )

            return source["id"]

        except Exception as error:

            self.statistics_cache["errors"] += 1

            ASTRA_HEALTH.error(
                error,
                "source_save"
            )

            return None

    async def search_provider(
        self,
        provider_name,
        query,
        limit
    ):

        provider = self.providers.get(
            provider_name
        )

        if not provider:
            return []

        try:

            results = await provider.search(
                query,
                limit
            )

            normalized = []

            for item in results:

                item["provider"] = provider_name

                source = self.normalizer.normalize(
                    item,
                    provider_name
                )

                if source:
                    normalized.append(source)

            return normalized

        except Exception as error:

            self.statistics_cache["errors"] += 1

            ASTRA_HEALTH.error(
                error,
                "provider_" + provider_name
            )

            return []

    async def search(
        self,
        query,
        limit=20,
        providers=None
    ):

        if not self.initialized:
            await self.initialize()

        query = astra_validate_query(query)

        if not query:
            return {
                "status": "invalid_query",
                "query": "",
                "results": [],
                "total": 0,
                "saved": 0
            }

        limit = max(
            1,
            min(
                int(limit),
                AstraSourceConfig.MAX_TOTAL_RESULTS
            )
        )

        enabled = [
            name
            for name, active
            in AstraSourceConfig.PROVIDERS.items()
            if active
        ]

        if providers:

            enabled = [
                name
                for name in enabled
                if name in providers
            ]

        if not enabled:

            return {
                "status": "no_providers",
                "query": query,
                "results": [],
                "total": 0,
                "saved": 0
            }

        async with self.search_lock:

            self.statistics_cache["searches"] += 1

            per_provider = max(
                1,
                min(
                    AstraSourceConfig.MAX_RESULTS_PER_PROVIDER,
                    math.ceil(limit / len(enabled))
                )
            )

            tasks = [
                self.search_provider(
                    name,
                    query,
                    per_provider
                )
                for name in enabled
            ]

            batches = await asyncio.gather(
                *tasks,
                return_exceptions=True
            )

            collected = []

            for batch in batches:

                if isinstance(batch, Exception):
                    continue

                collected.extend(batch)

            # Deduplicate before saving.
            unique = {}
            for source in collected:

                key = (
                    source.get("doi", "").lower()
                    or source.get("content_hash", "")
                )

                if key and key not in unique:
                    unique[key] = source

            results = list(unique.values())[:limit]

            saved_results = []

            for source in results:

                source_id = await self.save_source(
                    source
                )

                if source_id:

                    source["id"] = source_id

                    saved_results.append(source)

            self.statistics_cache["found"] += len(results)

            ASTRA_HEALTH.increment(
                "sources_found",
                len(results)
            )

            return {
                "status": (
                    "success"
                    if results
                    else "no_results"
                ),
                "query": query,
                "providers": enabled,
                "total": len(results),
                "saved": len(saved_results),
                "results": results,
                "timestamp": astra_timestamp()
            }

    async def search_saved(
        self,
        query,
        limit=30
    ):

        query = astra_validate_query(query)

        if not query:
            return []

        keywords = astra_extract_keywords(
            query,
            10
        )

        if not keywords:
            return []

        conditions = []
        params = []

        for keyword in keywords:

            conditions.append(
                "(lower(title) LIKE ? OR "
                "lower(abstract) LIKE ? OR "
                "lower(content) LIKE ?)"
            )

            pattern = "%" + keyword.lower() + "%"

            params.extend([
                pattern,
                pattern,
                pattern
            ])

        sql = (
            "SELECT * FROM sources WHERE "
            + " OR ".join(conditions)
            + " ORDER BY publication_year DESC "
            + "LIMIT ?"
        )

        params.append(
            max(1, min(int(limit), 200))
        )

        return await self.database.fetch_all(
            sql,
            tuple(params)
        )

    async def statistics(self):

        total = await self.database.count(
            "sources"
        )

        return {
            "total": total,
            "target": Config.SOURCE_TARGET,
            "progress_percent": round(
                min(
                    100,
                    total / Config.SOURCE_TARGET * 100
                ),
                2
            ),
            "searches": self.statistics_cache[
                "searches"
            ],
            "found": self.statistics_cache[
                "found"
            ],
            "saved": self.statistics_cache[
                "saved"
            ],
            "duplicates": self.statistics_cache[
                "duplicates"
            ],
            "errors": self.statistics_cache[
                "errors"
            ]
        }

    async def close(self):

        await self.client.close()


# ------------------------------------------------------------
# GLOBAL INSTANCE
# ------------------------------------------------------------

ASTRA_SOURCES = AstraScientificSources()


# ------------------------------------------------------------
# PUBLIC FUNCTIONS
# ------------------------------------------------------------

async def astra_search_sources(
    query,
    limit=20
):

    return await ASTRA_SOURCES.search(
        query,
        limit=limit
    )


async def astra_saved_sources(
    query,
    limit=30
):

    return await ASTRA_SOURCES.search_saved(
        query,
        limit=limit
    )


async def astra_source_statistics():

    return await ASTRA_SOURCES.statistics()


async def astra_initialize_sources():

    return await ASTRA_SOURCES.initialize()


logger.info(
    "ASTRA SCIENTIFIC SOURCES ENGINE 2.0 LOADED"
)

# END OF PART 3/10
# ============================================================
# NEAI ASTRA 8.1 ULTRA MAX
# PART 4/10 — KNOWLEDGE INTELLIGENCE 2.0
# ============================================================

class AstraKnowledgeConfig:
    MIN_CONFIDENCE = 0.10
    DEFAULT_CONFIDENCE = 0.50
    HIGH_CONFIDENCE = 0.85
    MAX_SEARCH_RESULTS = 100
    MAX_CONTENT_LENGTH = 30000
    MIN_CONTENT_LENGTH = 20


class AstraKnowledgeNormalizer:

    @staticmethod
    def normalize_title(title):
        title = astra_clean_text(title or "")
        return astra_clip(title, 1000)

    @staticmethod
    def normalize_content(content):
        content = astra_clean_text(content or "")
        return astra_clip(
            content,
            AstraKnowledgeConfig.MAX_CONTENT_LENGTH
        )

    @staticmethod
    def normalize_category(category):
        category = astra_clean_text(category or "general")
        category = category.lower()
        category = re.sub(r"[^a-zа-яё0-9_\- ]", "", category)
        return astra_clip(category or "general", 100)

    @staticmethod
    def normalize_confidence(value):
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = AstraKnowledgeConfig.DEFAULT_CONFIDENCE

        return max(0.0, min(1.0, value))

    @classmethod
    def normalize(cls, data):
        if not isinstance(data, dict):
            raise ValueError("Knowledge data must be a dictionary")

        title = cls.normalize_title(data.get("title"))
        content = cls.normalize_content(data.get("content"))

        if len(content) < AstraKnowledgeConfig.MIN_CONTENT_LENGTH:
            raise ValueError("Knowledge content is too short")

        category = cls.normalize_category(
            data.get("category")
        )

        confidence = cls.normalize_confidence(
            data.get("confidence")
        )

        keywords = data.get("keywords", [])

        if isinstance(keywords, str):
            keywords = astra_extract_keywords(keywords)

        if not isinstance(keywords, list):
            keywords = []

        keywords = list(dict.fromkeys(
            astra_normalize_text(str(item))
            for item in keywords
            if str(item).strip()
        ))

        normalized = {
            "id": data.get("id") or astra_knowledge_id(
                title + content
            ),
            "title": title or content[:120],
            "content": content,
            "category": category,
            "source": astra_clean_text(
                data.get("source", "NEAI ASTRA")
            ),
            "source_id": data.get("source_id"),
            "confidence": confidence,
            "verification_status": astra_clean_text(
                data.get(
                    "verification_status",
                    "unverified"
                )
            ),
            "keywords": astra_json_dumps(keywords),
            "content_hash": astra_hash(
                astra_normalize_text(content)
            ),
            "created_at": data.get("created_at")
                or astra_timestamp(),
            "updated_at": astra_timestamp()
        }

        return normalized


class AstraConfidenceEngine:

    @staticmethod
    def evaluate(
        content,
        source_count=0,
        source_reliability=None,
        verified=False
    ):
        text = astra_normalize_text(content)

        if not text:
            return {
                "confidence": 0.0,
                "level": "none",
                "reasons": ["empty_content"]
            }

        score = 0.35
        reasons = []

        if len(text) > 200:
            score += 0.05
            reasons.append("sufficient_content")

        if len(text) > 1000:
            score += 0.05
            reasons.append("detailed_content")

        try:
            source_count = max(0, int(source_count))
        except (TypeError, ValueError):
            source_count = 0

        if source_count >= 1:
            score += 0.10
            reasons.append("source_available")

        if source_count >= 2:
            score += 0.10
            reasons.append("multiple_sources")

        if source_count >= 3:
            score += 0.05
            reasons.append("independent_confirmation_possible")

        if source_reliability is not None:
            try:
                reliability = float(source_reliability)
                reliability = max(0.0, min(1.0, reliability))
                score += reliability * 0.20
                reasons.append("source_reliability_considered")
            except (TypeError, ValueError):
                pass

        if verified:
            score += 0.10
            reasons.append("verification_completed")

        score = max(0.0, min(1.0, score))

        if score >= 0.85:
            level = "high"
        elif score >= 0.65:
            level = "medium"
        elif score >= 0.40:
            level = "limited"
        else:
            level = "low"

        return {
            "confidence": round(score, 4),
            "level": level,
            "reasons": reasons
        }


class AstraKnowledgeHub:

    def __init__(self):
        self.main_db = ASTRA_DATABASES["main"]
        self.genesis_db = ASTRA_DATABASES["genesis"]
        self.evidence_db = ASTRA_DATABASES["evidence"]

        self.normalizer = AstraKnowledgeNormalizer()
        self.confidence_engine = AstraConfidenceEngine()

        self.stats = {
            "added": 0,
            "duplicates": 0,
            "updated": 0,
            "errors": 0,
            "genesis_added": 0
        }

        self.initialized = False
        self.lock = asyncio.Lock()

    async def initialize(self):
        await self.main_db.initialize()
        await self.genesis_db.initialize()

        self.initialized = True

        ASTRA_CORE.register_module(
            "knowledge_intelligence",
            {
                "version": "2.0",
                "status": "initialized"
            }
        )

        return True

    async def _source_exists(self, source_id):
        if not source_id:
            return False

        result = await self.evidence_db.fetch_one(
            """
            SELECT id
            FROM sources
            WHERE id = ?
            LIMIT 1
            """,
            (source_id,)
        )

        return result is not None

    async def add_knowledge(
        self,
        title,
        content,
        category="general",
        source="NEAI ASTRA",
        source_id=None,
        confidence=None,
        verification_status="unverified",
        keywords=None
    ):
        try:
            if source_id and not await self._source_exists(source_id):
                source_id = None

            evaluation = self.confidence_engine.evaluate(
                content,
                source_count=1 if source_id else 0
            )

            if confidence is None:
                confidence = evaluation["confidence"]

            record = self.normalizer.normalize({
                "title": title,
                "content": content,
                "category": category,
                "source": source,
                "source_id": source_id,
                "confidence": confidence,
                "verification_status": verification_status,
                "keywords": keywords or []
            })

            async with self.lock:
                existing = await self.main_db.fetch_one(
                    """
                    SELECT id
                    FROM knowledge
                    WHERE content_hash = ?
                    LIMIT 1
                    """,
                    (record["content_hash"],)
                )

                if existing:
                    self.stats["duplicates"] += 1
                    return {
                        "status": "duplicate",
                        "id": existing["id"],
                        "message": "Knowledge already exists"
                    }

                await self.main_db.execute(
                    """
                    INSERT INTO knowledge (
                        id,
                        title,
                        content,
                        category,
                        source,
                        source_id,
                        confidence,
                        verification_status,
                        keywords,
                        content_hash,
                        created_at,
                        updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record["id"],
                        record["title"],
                        record["content"],
                        record["category"],
                        record["source"],
                        record["source_id"],
                        record["confidence"],
                        record["verification_status"],
                        record["keywords"],
                        record["content_hash"],
                        record["created_at"],
                        record["updated_at"]
                    )
                )

            self.stats["added"] += 1
            ASTRA_HEALTH.increment("knowledge_saved")

            return {
                "status": "success",
                "id": record["id"],
                "confidence": record["confidence"],
                "category": record["category"]
            }

        except Exception as error:
            self.stats["errors"] += 1
            ASTRA_HEALTH.error(
                "knowledge_add",
                str(error)
            )

            return {
                "status": "error",
                "message": str(error)
            }

    async def add_genesis_knowledge(
        self,
        title,
        content,
        category="general",
        source="ASTRA GENESIS",
        source_id=None,
        confidence=None,
        verification_status="unverified",
        keywords=None
    ):
        try:
            if source_id and not await self._source_exists(source_id):
                source_id = None

            evaluation = self.confidence_engine.evaluate(
                content,
                source_count=1 if source_id else 0
            )

            if confidence is None:
                confidence = evaluation["confidence"]

            record = self.normalizer.normalize({
                "title": title,
                "content": content,
                "category": category,
                "source": source,
                "source_id": source_id,
                "confidence": confidence,
                "verification_status": verification_status,
                "keywords": keywords or []
            })

            async with self.lock:
                existing = await self.genesis_db.fetch_one(
                    """
                    SELECT id
                    FROM genesis_knowledge
                    WHERE content_hash = ?
                    LIMIT 1
                    """,
                    (record["content_hash"],)
                )

                if existing:
                    self.stats["duplicates"] += 1

                    return {
                        "status": "duplicate",
                        "id": existing["id"]
                    }

                await self.genesis_db.execute(
                    """
                    INSERT INTO genesis_knowledge (
                        id,
                        title,
                        content,
                        category,
                        source,
                        source_id,
                        content_hash,
                        confidence,
                        verification_status,
                        keywords,
                        created_at,
                        updated_at,
                        promoted
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record["id"],
                        record["title"],
                        record["content"],
                        record["category"],
                        record["source"],
                        record["source_id"],
                        record["content_hash"],
                        record["confidence"],
                        record["verification_status"],
                        record["keywords"],
                        record["created_at"],
                        record["updated_at"],
                        0
                    )
                )

            self.stats["genesis_added"] += 1
            ASTRA_HEALTH.increment("knowledge_saved")

            return {
                "status": "success",
                "id": record["id"],
                "database": "genesis"
            }

        except Exception as error:
            self.stats["errors"] += 1
            ASTRA_HEALTH.error(
                "genesis_knowledge_add",
                str(error)
            )

            return {
                "status": "error",
                "message": str(error)
            }

    async def search_main(self, query, limit=20):
        query = astra_validate_query(query)

        if not query:
            return []

        limit = max(
            1,
            min(int(limit), AstraKnowledgeConfig.MAX_SEARCH_RESULTS)
        )

        words = astra_extract_keywords(query)

        if not words:
            words = [query[:100]]

        conditions = []
        parameters = []

        for word in words[:10]:
            conditions.append(
                "(title LIKE ? OR content LIKE ? OR keywords LIKE ?)"
            )

            pattern = "%" + word + "%"

            parameters.extend([
                pattern,
                pattern,
                pattern
            ])

        sql = """
            SELECT *
            FROM knowledge
            WHERE
        """ + " OR ".join(conditions) + """
            ORDER BY confidence DESC, updated_at DESC
            LIMIT ?
        """

        parameters.append(limit)

        try:
            return await self.main_db.fetch_all(
                sql,
                tuple(parameters)
            )
        except Exception as error:
            ASTRA_HEALTH.error(
                "knowledge_search_main",
                str(error)
            )
            return []

    async def search_genesis(self, query, limit=20):
        query = astra_validate_query(query)

        if not query:
            return []

        limit = max(
            1,
            min(int(limit), AstraKnowledgeConfig.MAX_SEARCH_RESULTS)
        )

        words = astra_extract_keywords(query)

        if not words:
            words = [query[:100]]

        conditions = []
        parameters = []

        for word in words[:10]:
            conditions.append(
                "(title LIKE ? OR content LIKE ? OR keywords LIKE ?)"
            )

            pattern = "%" + word + "%"

            parameters.extend([
                pattern,
                pattern,
                pattern
            ])

        sql = """
            SELECT *
            FROM genesis_knowledge
            WHERE
        """ + " OR ".join(conditions) + """
            ORDER BY confidence DESC, updated_at DESC
            LIMIT ?
        """

        parameters.append(limit)

        try:
            return await self.genesis_db.fetch_all(
                sql,
                tuple(parameters)
            )
        except Exception as error:
            ASTRA_HEALTH.error(
                "knowledge_search_genesis",
                str(error)
            )
            return []

    async def search_all(self, query, limit=30):
        main_results, genesis_results = await asyncio.gather(
            self.search_main(query, limit),
            self.search_genesis(query, limit)
        )

        combined = []

        for item in main_results:
            record = dict(item)
            record["database"] = "main"
            combined.append(record)

        for item in genesis_results:
            record = dict(item)
            record["database"] = "genesis"
            combined.append(record)

        combined.sort(
            key=lambda item: (
                float(item.get("confidence") or 0),
                str(item.get("updated_at") or "")
            ),
            reverse=True
        )

        return combined[:max(1, int(limit))]

    async def add_relationship(
        self,
        source_id,
        target_id,
        relationship="related",
        confidence=0.5
    ):
        if not source_id or not target_id:
            return {
                "status": "error",
                "message": "Both IDs are required"
            }

        relationship = astra_clean_text(relationship)
        confidence = self.normalizer.normalize_confidence(
            confidence
        )

        try:
            existing = await self.genesis_db.fetch_one(
                """
                SELECT id
                FROM relationships
                WHERE source_id = ?
                  AND target_id = ?
                  AND relationship = ?
                LIMIT 1
                """,
                (
                    source_id,
                    target_id,
                    relationship
                )
            )

            if existing:
                return {
                    "status": "duplicate",
                    "id": existing["id"]
                }

            relation_id = astra_generate_id("REL")

            await self.genesis_db.execute(
                """
                INSERT INTO relationships (
                    id,
                    source_id,
                    target_id,
                    relationship,
                    confidence,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    relation_id,
                    source_id,
                    target_id,
                    relationship,
                    confidence,
                    astra_timestamp()
                )
            )

            return {
                "status": "success",
                "id": relation_id
            }

        except Exception as error:
            ASTRA_HEALTH.error(
                "knowledge_relationship",
                str(error)
            )

            return {
                "status": "error",
                "message": str(error)
            }

    async def import_source(self, source_record):
        if not isinstance(source_record, dict):
            return {
                "status": "error",
                "message": "Invalid source record"
            }

        title = source_record.get("title", "")
        abstract = source_record.get("abstract", "")
        content = source_record.get("content", "")

        combined_content = "\n\n".join(
            part for part in [abstract, content]
            if isinstance(part, str) and part.strip()
        )

        if len(combined_content.strip()) < 20:
            return {
                "status": "skipped",
                "message": "Source has insufficient content"
            }

        return await self.add_genesis_knowledge(
            title=title,
            content=combined_content,
            category="scientific_research",
            source=source_record.get("provider", "Scientific source"),
            source_id=source_record.get("id"),
            keywords=source_record.get("keywords", [])
        )

    async def statistics(self):
        try:
            main_count = await self.main_db.count(
                "knowledge"
            )

            genesis_count = await self.genesis_db.count(
                "genesis_knowledge"
            )

            return {
                "main_knowledge": main_count,
                "genesis_knowledge": genesis_count,
                "total_knowledge": main_count + genesis_count,
                "target": Config.KNOWLEDGE_TARGET,
                "progress_percent": round(
                    min(
                        100.0,
                        (
                            (main_count + genesis_count)
                            / max(1, Config.KNOWLEDGE_TARGET)
                        ) * 100
                    ),
                    2
                ),
                "added_session": self.stats["added"],
                "genesis_added_session": self.stats["genesis_added"],
                "duplicates_session": self.stats["duplicates"],
                "errors_session": self.stats["errors"]
            }

        except Exception as error:
            ASTRA_HEALTH.error(
                "knowledge_statistics",
                str(error)
            )

            return {
                "main_knowledge": 0,
                "genesis_knowledge": 0,
                "total_knowledge": 0,
                "target": Config.KNOWLEDGE_TARGET,
                "error": str(error)
            }


ASTRA_KNOWLEDGE_HUB = AstraKnowledgeHub()


async def astra_add_knowledge(
    title,
    content,
    category="general",
    source="NEAI ASTRA",
    source_id=None,
    confidence=None,
    verification_status="unverified",
    keywords=None
):
    return await ASTRA_KNOWLEDGE_HUB.add_knowledge(
        title=title,
        content=content,
        category=category,
        source=source,
        source_id=source_id,
        confidence=confidence,
        verification_status=verification_status,
        keywords=keywords
    )


async def astra_add_genesis_knowledge(
    title,
    content,
    category="general",
    source="ASTRA GENESIS",
    source_id=None,
    confidence=None,
    verification_status="unverified",
    keywords=None
):
    return await ASTRA_KNOWLEDGE_HUB.add_genesis_knowledge(
        title=title,
        content=content,
        category=category,
        source=source,
        source_id=source_id,
        confidence=confidence,
        verification_status=verification_status,
        keywords=keywords
    )


async def astra_search_knowledge(query, limit=30):
    return await ASTRA_KNOWLEDGE_HUB.search_all(
        query,
        limit
    )


async def astra_knowledge_statistics():
    return await ASTRA_KNOWLEDGE_HUB.statistics()


async def astra_initialize_knowledge():
    return await ASTRA_KNOWLEDGE_HUB.initialize()


logging.info(
    "ASTRA KNOWLEDGE INTELLIGENCE 2.0 loaded"
)

# ============================================================
# END OF PART 4/10
# ============================================================
# ============================================================
# NEAI ASTRA 8.1 ULTRA MAX
# PART 5/10 — ASTRA UNIFIED TRUTH ENGINE 2.0
# ============================================================

class AstraTruthConfig:
    MAX_EVIDENCE = 100
    MAX_CLAIMS = 100
    MIN_CLAIM_LENGTH = 25
    MIN_CONFIDENCE = 0.10
    MAX_OUTPUT_LENGTH = 12000


class AstraClaimExtractor:

    STOP_WORDS = {
        "это", "как", "что", "для", "или", "при",
        "the", "and", "for", "with", "from",
        "this", "that", "are", "was", "were",
        "have", "has", "not", "but", "into"
    }

    @classmethod
    def extract(cls, text):
        text = astra_clean_text(text or "")

        if not text:
            return []

        sentences = re.split(
            r"(?<=[.!?])\s+|\n+",
            text
        )

        claims = []

        for sentence in sentences:
            sentence = sentence.strip()

            if len(sentence) < AstraTruthConfig.MIN_CLAIM_LENGTH:
                continue

            if len(sentence) > 2000:
                sentence = sentence[:2000]

            normalized = astra_normalize_text(sentence)

            if not normalized:
                continue

            if normalized in {
                astra_normalize_text(item)
                for item in claims
            }:
                continue

            claims.append(sentence)

            if len(claims) >= AstraTruthConfig.MAX_CLAIMS:
                break

        return claims

    @classmethod
    def keywords(cls, text):
        words = astra_extract_keywords(text)

        return [
            word for word in words
            if word not in cls.STOP_WORDS
        ]


class AstraEvidenceEvaluator:

    @staticmethod
    def evaluate(source):
        if not isinstance(source, dict):
            return 0.0

        score = 0.30

        reliability = source.get("reliability", 0.5)

        try:
            reliability = float(reliability)
        except (TypeError, ValueError):
            reliability = 0.5

        score += max(
            0.0,
            min(1.0, reliability)
        ) * 0.35

        verification = str(
            source.get("verification_status", "")
        ).lower()

        if verification in ("verified", "confirmed"):
            score += 0.20

        if source.get("doi"):
            score += 0.05

        if source.get("url"):
            score += 0.05

        if source.get("publication_year"):
            score += 0.05

        return round(
            max(0.0, min(1.0, score)),
            4
        )


class AstraConflictDetector:

    @staticmethod
    def similarity(first, second):
        a = set(
            AstraClaimExtractor.keywords(first)
        )

        b = set(
            AstraClaimExtractor.keywords(second)
        )

        if not a or not b:
            return 0.0

        return len(a & b) / max(
            1,
            len(a | b)
        )

    @classmethod
    def detect(cls, claims):
        conflicts = []

        if not isinstance(claims, list):
            return conflicts

        for index, first in enumerate(claims):
            for second in claims[index + 1:]:
                similarity = cls.similarity(
                    first["claim"],
                    second["claim"]
                )

                if similarity < 0.45:
                    continue

                first_text = astra_normalize_text(
                    first["claim"]
                )

                second_text = astra_normalize_text(
                    second["claim"]
                )

                negative_words = {
                    "not", "no", "never",
                    "не", "нет", "никогда",
                    "отсутствует", "исключает"
                }

                first_negative = any(
                    word in first_text.split()
                    for word in negative_words
                )

                second_negative = any(
                    word in second_text.split()
                    for word in negative_words
                )

                if first_negative != second_negative:
                    conflicts.append({
                        "first": first["claim"],
                        "second": second["claim"],
                        "similarity": round(
                            similarity,
                            3
                        ),
                        "type": "possible_opposition",
                        "status": "requires_verification"
                    })

        return conflicts


class AstraTruthSynthesizer:

    @staticmethod
    def synthesize(query, evidence, knowledge, conflicts):
        query = astra_clean_text(query)

        ranked = []

        for item in evidence:
            item = dict(item)

            score = AstraEvidenceEvaluator.evaluate(
                item
            )

            ranked.append({
                "title": item.get("title", "Без названия"),
                "content": item.get("abstract")
                    or item.get("content")
                    or "",
                "url": item.get("url", ""),
                "doi": item.get("doi", ""),
                "provider": item.get("provider", "unknown"),
                "score": score,
                "kind": "source"
            })

        for item in knowledge:
            item = dict(item)

            try:
                score = float(
                    item.get("confidence", 0.5)
                )
            except (TypeError, ValueError):
                score = 0.5

            ranked.append({
                "title": item.get("title", "Запись базы знаний"),
                "content": item.get("content", ""),
                "url": "",
                "doi": "",
                "provider": item.get("source", "ASTRA"),
                "score": max(0.0, min(1.0, score)),
                "kind": "knowledge"
            })

        ranked.sort(
            key=lambda item: item["score"],
            reverse=True
        )

        selected = ranked[:20]

        paragraphs = []

        for item in selected:
            content = astra_clean_text(
                item.get("content", "")
            )

            if not content:
                continue

            paragraphs.append({
                "title": item["title"],
                "content": astra_clip(content, 1800),
                "score": item["score"],
                "kind": item["kind"],
                "url": item["url"],
                "doi": item["doi"],
                "provider": item["provider"]
            })

        if not paragraphs:
            answer = (
                "По этому запросу пока недостаточно "
                "сохранённых материалов для обоснованного ответа. "
                "Попробуйте изменить формулировку или выполнить "
                "поиск по научным источникам."
            )

        else:
            answer_parts = []

            answer_parts.append(
                "Результат анализа материалов:\n"
            )

            for index, item in enumerate(
                paragraphs[:8],
                start=1
            ):
                answer_parts.append(
                    f"{index}. {item['title']}\n"
                    f"{item['content']}"
                )

            answer = "\n\n".join(answer_parts)

        if conflicts:
            answer += (
                "\n\nОбнаружены потенциальные противоречия "
                "между отдельными утверждениями. "
                "Они требуют дополнительной проверки."
            )

        answer = astra_clip(
            answer,
            AstraTruthConfig.MAX_OUTPUT_LENGTH
        )

        return {
            "answer": answer,
            "evidence": paragraphs,
            "conflicts": conflicts,
            "evidence_count": len(evidence),
            "knowledge_count": len(knowledge),
            "confidence": (
                round(
                    sum(
                        item["score"]
                        for item in paragraphs
                    ) / len(paragraphs),
                    4
                )
                if paragraphs else 0.0
            )
        }


class AstraUnifiedTruthEngine:

    def __init__(self):
        self.database = ASTRA_DATABASES["evidence"]
        self.knowledge = ASTRA_KNOWLEDGE_HUB

        self.extractor = AstraClaimExtractor()
        self.conflict_detector = AstraConflictDetector()
        self.synthesizer = AstraTruthSynthesizer()

        self.stats = {
            "analyses": 0,
            "claims": 0,
            "conflicts": 0,
            "empty_results": 0,
            "errors": 0
        }

        self.initialized = False

    async def initialize(self):
        await self.database.initialize()
        await self.knowledge.initialize()

        self.initialized = True

        ASTRA_CORE.register_module(
            "unified_truth_engine",
            {
                "version": "2.0",
                "status": "initialized"
            }
        )

        return True

    async def search_evidence(self, query, limit=30):
        query = astra_validate_query(query)

        if not query:
            return []

        words = astra_extract_keywords(query)

        if not words:
            words = [query[:100]]

        conditions = []
        parameters = []

        for word in words[:10]:
            pattern = "%" + word + "%"

            conditions.append(
                """
                (
                    title LIKE ?
                    OR abstract LIKE ?
                    OR content LIKE ?
                    OR keywords LIKE ?
                )
                """
            )

            parameters.extend([
                pattern,
                pattern,
                pattern,
                pattern
            ])

        sql = """
            SELECT *
            FROM sources
            WHERE
        """ + " OR ".join(conditions) + """
            ORDER BY reliability DESC, updated_at DESC
            LIMIT ?
        """

        parameters.append(
            max(1, min(int(limit), 100))
        )

        try:
            return await self.database.fetch_all(
                sql,
                tuple(parameters)
            )

        except Exception as error:
            ASTRA_HEALTH.error(
                "truth_evidence_search",
                str(error)
            )

            return []

    async def analyze(self, query, limit=30):
        query = astra_validate_query(query)

        if not query:
            return {
                "status": "error",
                "message": "Empty query"
            }

        try:
            evidence, knowledge = await asyncio.gather(
                self.search_evidence(query, limit),
                self.knowledge.search_all(
                    query,
                    limit
                )
            )

            evidence = [
                dict(item)
                for item in evidence
            ]

            knowledge = [
                dict(item)
                for item in knowledge
            ]

            claims = []

            for item in evidence:
                content = (
                    item.get("abstract", "")
                    or item.get("content", "")
                )

                for claim in self.extractor.extract(
                    content
                ):
                    claims.append({
                        "claim": claim,
                        "source_id": item.get("id"),
                        "provider": item.get("provider"),
                        "reliability": item.get(
                            "reliability", 0.5
                        )
                    })

            for item in knowledge:
                for claim in self.extractor.extract(
                    item.get("content", "")
                ):
                    claims.append({
                        "claim": claim,
                        "source_id": item.get("source_id"),
                        "provider": item.get("source", "ASTRA"),
                        "reliability": item.get(
                            "confidence", 0.5
                        )
                    })

            claims = claims[
                :AstraTruthConfig.MAX_CLAIMS
            ]

            conflicts = self.conflict_detector.detect(
                claims
            )

            result = self.synthesizer.synthesize(
                query=query,
                evidence=evidence,
                knowledge=knowledge,
                conflicts=conflicts
            )

            self.stats["analyses"] += 1
            self.stats["claims"] += len(claims)
            self.stats["conflicts"] += len(conflicts)

            if not evidence and not knowledge:
                self.stats["empty_results"] += 1

            ASTRA_HEALTH.increment("requests")

            result.update({
                "status": "success",
                "query": query,
                "claims_count": len(claims),
                "timestamp": astra_timestamp(),
                "engine": "ASTRA UNIFIED TRUTH ENGINE 2.0"
            })

            return result

        except Exception as error:
            self.stats["errors"] += 1

            ASTRA_HEALTH.error(
                "unified_truth_analysis",
                str(error)
            )

            return {
                "status": "error",
                "message": str(error),
                "query": query
            }

    async def statistics(self):
        return {
            "analyses": self.stats["analyses"],
            "claims": self.stats["claims"],
            "conflicts": self.stats["conflicts"],
            "empty_results": self.stats["empty_results"],
            "errors": self.stats["errors"],
            "initialized": self.initialized
        }


ASTRA_TRUTH_ENGINE = AstraUnifiedTruthEngine()


async def astra_unified_analysis(query, limit=30):
    return await ASTRA_TRUTH_ENGINE.analyze(
        query,
        limit
    )


async def astra_truth_statistics():
    return await ASTRA_TRUTH_ENGINE.statistics()


async def astra_initialize_truth_engine():
    return await ASTRA_TRUTH_ENGINE.initialize()


logging.info(
    "ASTRA UNIFIED TRUTH ENGINE 2.0 loaded"
)

# ============================================================
# END OF PART 5/10
# ============================================================
# ============================================================
# NEAI ASTRA 8.1 ULTRA MAX
# PART 6/10 — MULTI-AGENT INTELLIGENCE 2.0
# ============================================================

class AstraAgentConfig:
    MAX_AGENTS = 6
    MAX_AGENT_OUTPUT = 10000
    MAX_RESEARCH_RESULTS = 30
    MAX_AGENT_ERRORS = 50


class AstraBaseAgent:

    def __init__(self, name, role):
        self.name = name
        self.role = role

        self.stats = {
            "runs": 0,
            "success": 0,
            "errors": 0
        }

        self.last_run = None

    async def execute(self, context):
        raise NotImplementedError

    def success(self):
        self.stats["runs"] += 1
        self.stats["success"] += 1
        self.last_run = astra_timestamp()

    def failure(self):
        self.stats["runs"] += 1
        self.stats["errors"] += 1
        self.last_run = astra_timestamp()

    def status(self):
        return {
            "name": self.name,
            "role": self.role,
            "runs": self.stats["runs"],
            "success": self.stats["success"],
            "errors": self.stats["errors"],
            "last_run": self.last_run
        }


class AstraResearchAgent(AstraBaseAgent):

    def __init__(self):
        super().__init__(
            "ASTRA RESEARCHER",
            "Поиск научной информации"
        )

    async def execute(self, context):
        try:
            query = context.get("query", "")

            if not query:
                return {
                    "status": "error",
                    "agent": self.name,
                    "results": []
                }

            result = await ASTRA_SOURCES.search(
                query,
                limit=AstraAgentConfig.MAX_RESEARCH_RESULTS
            )

            self.success()

            return {
                "status": "success",
                "agent": self.name,
                "results": result.get("results", []),
                "total": result.get("total", 0),
                "saved": result.get("saved", 0)
            }

        except Exception as error:
            self.failure()

            ASTRA_HEALTH.error(
                "research_agent",
                str(error)
            )

            return {
                "status": "error",
                "agent": self.name,
                "results": [],
                "message": str(error)
            }


class AstraAnalystAgent(AstraBaseAgent):

    def __init__(self):
        super().__init__(
            "ASTRA ANALYST",
            "Анализ и структурирование информации"
        )

    async def execute(self, context):
        try:
            query = context.get("query", "")

            sources = context.get("sources", [])
            knowledge = context.get("knowledge", [])

            combined = []

            for source in sources:
                combined.append({
                    "title": source.get("title", ""),
                    "content": (
                        source.get("abstract", "")
                        or source.get("content", "")
                    ),
                    "type": "source"
                })

            for item in knowledge:
                combined.append({
                    "title": item.get("title", ""),
                    "content": item.get("content", ""),
                    "type": "knowledge"
                })

            keywords = astra_extract_keywords(query)

            analyzed = []

            for item in combined:
                content = astra_normalize_text(
                    item.get("content", "")
                )

                if not content:
                    continue

                matches = sum(
                    1 for word in keywords
                    if word in content
                )

                analyzed.append({
                    "title": item["title"],
                    "type": item["type"],
                    "relevance": round(
                        matches / max(1, len(keywords)),
                        4
                    ),
                    "content": astra_clip(
                        item["content"],
                        2500
                    )
                })

            analyzed.sort(
                key=lambda item: item["relevance"],
                reverse=True
            )

            self.success()

            return {
                "status": "success",
                "agent": self.name,
                "query": query,
                "analyzed": analyzed[:30],
                "total": len(analyzed)
            }

        except Exception as error:
            self.failure()

            ASTRA_HEALTH.error(
                "analyst_agent",
                str(error)
            )

            return {
                "status": "error",
                "agent": self.name,
                "message": str(error)
            }


class AstraVerifierAgent(AstraBaseAgent):

    def __init__(self):
        super().__init__(
            "ASTRA VERIFIER",
            "Оценка подтверждений и происхождения данных"
        )

    async def execute(self, context):
        try:
            sources = context.get("sources", [])
            claims = context.get("claims", [])

            verified_sources = []

            for source in sources:
                source = dict(source)

                score = AstraEvidenceEvaluator.evaluate(
                    source
                )

                verified_sources.append({
                    "id": source.get("id"),
                    "title": source.get("title", ""),
                    "url": source.get("url", ""),
                    "doi": source.get("doi", ""),
                    "provider": source.get("provider", ""),
                    "score": score,
                    "verification_status": source.get(
                        "verification_status",
                        "unverified"
                    )
                })

            verified_sources.sort(
                key=lambda item: item["score"],
                reverse=True
            )

            claim_results = []

            for claim in claims:
                reliability = claim.get(
                    "reliability",
                    0.5
                )

                try:
                    reliability = float(reliability)
                except (TypeError, ValueError):
                    reliability = 0.5

                claim_results.append({
                    "claim": claim.get("claim", ""),
                    "source_id": claim.get("source_id"),
                    "reliability": max(
                        0.0,
                        min(1.0, reliability)
                    )
                })

            self.success()

            return {
                "status": "success",
                "agent": self.name,
                "sources": verified_sources,
                "claims": claim_results,
                "total_sources": len(verified_sources),
                "total_claims": len(claim_results)
            }

        except Exception as error:
            self.failure()

            ASTRA_HEALTH.error(
                "verifier_agent",
                str(error)
            )

            return {
                "status": "error",
                "agent": self.name,
                "message": str(error)
            }


class AstraCriticAgent(AstraBaseAgent):

    def __init__(self):
        super().__init__(
            "ASTRA CRITIC",
            "Выявление слабых мест и неопределённости"
        )

    async def execute(self, context):
        try:
            sources = context.get("sources", [])
            answer = context.get("answer", "")

            warnings = []

            if not sources:
                warnings.append(
                    "Отсутствуют научные источники."
                )

            if len(sources) == 1:
                warnings.append(
                    "Найден только один источник; "
                    "независимое подтверждение отсутствует."
                )

            if not answer or len(answer.strip()) < 50:
                warnings.append(
                    "Недостаточно содержательного материала "
                    "для полноценного вывода."
                )

            weak_sources = []

            for source in sources:
                score = AstraEvidenceEvaluator.evaluate(
                    source
                )

                if score < 0.50:
                    weak_sources.append({
                        "title": source.get(
                            "title",
                            "Без названия"
                        ),
                        "score": score
                    })

            if weak_sources:
                warnings.append(
                    "Часть источников имеет низкую "
                    "предварительную оценку надёжности."
                )

            if not warnings:
                warnings.append(
                    "Критических технических недостатков "
                    "по доступным признакам не обнаружено."
                )

            self.success()

            return {
                "status": "success",
                "agent": self.name,
                "warnings": warnings,
                "weak_sources": weak_sources,
                "risk_level": (
                    "high" if len(warnings) >= 3
                    else "medium" if len(warnings) == 2
                    else "low"
                )
            }

        except Exception as error:
            self.failure()

            ASTRA_HEALTH.error(
                "critic_agent",
                str(error)
            )

            return {
                "status": "error",
                "agent": self.name,
                "message": str(error)
            }


class AstraKnowledgeAgent(AstraBaseAgent):

    def __init__(self):
        super().__init__(
            "ASTRA KNOWLEDGE",
            "Работа с накопленными знаниями"
        )

    async def execute(self, context):
        try:
            query = context.get("query", "")

            knowledge = await ASTRA_KNOWLEDGE_HUB.search_all(
                query,
                limit=30
            )

            self.success()

            return {
                "status": "success",
                "agent": self.name,
                "knowledge": [
                    dict(item)
                    for item in knowledge
                ],
                "total": len(knowledge)
            }

        except Exception as error:
            self.failure()

            ASTRA_HEALTH.error(
                "knowledge_agent",
                str(error)
            )

            return {
                "status": "error",
                "agent": self.name,
                "knowledge": [],
                "message": str(error)
            }


class AstraSynthesisAgent(AstraBaseAgent):

    def __init__(self):
        super().__init__(
            "ASTRA SYNTHESIZER",
            "Формирование итогового результата"
        )

    async def execute(self, context):
        try:
            query = context.get("query", "")

            result = await ASTRA_TRUTH_ENGINE.analyze(
                query,
                limit=30
            )

            if result.get("status") != "success":
                self.failure()

                return {
                    "status": "error",
                    "agent": self.name,
                    "message": result.get(
                        "message",
                        "Analysis failed"
                    )
                }

            self.success()

            return {
                "status": "success",
                "agent": self.name,
                "answer": result.get("answer", ""),
                "confidence": result.get("confidence", 0),
                "evidence": result.get("evidence", []),
                "conflicts": result.get("conflicts", []),
                "claims_count": result.get("claims_count", 0)
            }

        except Exception as error:
            self.failure()

            ASTRA_HEALTH.error(
                "synthesis_agent",
                str(error)
            )

            return {
                "status": "error",
                "agent": self.name,
                "message": str(error)
            }


class AstraMultiAgentSystem:

    def __init__(self):
        self.researcher = AstraResearchAgent()
        self.analyst = AstraAnalystAgent()
        self.verifier = AstraVerifierAgent()
        self.critic = AstraCriticAgent()
        self.knowledge_agent = AstraKnowledgeAgent()
        self.synthesizer = AstraSynthesisAgent()

        self.agents = [
            self.researcher,
            self.analyst,
            self.verifier,
            self.critic,
            self.knowledge_agent,
            self.synthesizer
        ]

        self.stats = {
            "tasks": 0,
            "successful_tasks": 0,
            "failed_tasks": 0
        }

        self.initialized = False
        self.execution_lock = asyncio.Lock()

    async def initialize(self):
        for agent in self.agents:
            ASTRA_CORE.register_module(
                "agent_" + agent.name.lower().replace(
                    " ",
                    "_"
                ),
                {
                    "role": agent.role,
                    "status": "initialized"
                }
            )

        self.initialized = True

        ASTRA_CORE.register_module(
            "multi_agent_system",
            {
                "agents": len(self.agents),
                "version": "2.0",
                "status": "initialized"
            }
        )

        return True

    async def run(self, query):
        query = astra_validate_query(query)

        if not query:
            return {
                "status": "error",
                "message": "Пустой запрос."
            }

        async with self.execution_lock:
            self.stats["tasks"] += 1

            try:
                # 1. Поиск научных источников
                research_result = await self.researcher.execute({
                    "query": query
                })

                sources = research_result.get(
                    "results",
                    []
                )

                # 2. Поиск существующих знаний
                knowledge_result = await self.knowledge_agent.execute({
                    "query": query
                })

                knowledge = knowledge_result.get(
                    "knowledge",
                    []
                )

                # 3. Анализ материалов
                analysis_result = await self.analyst.execute({
                    "query": query,
                    "sources": sources,
                    "knowledge": knowledge
                })

                # 4. Объединённый анализ доказательств
                truth_result = await ASTRA_TRUTH_ENGINE.analyze(
                    query,
                    limit=30
                )

                claims = []

                if truth_result.get("status") == "success":
                    for item in truth_result.get(
                        "evidence",
                        []
                    ):
                        for claim in AstraClaimExtractor.extract(
                            item.get("content", "")
                        ):
                            claims.append({
                                "claim": claim,
                                "source_id": None,
                                "reliability": item.get(
                                    "score",
                                    0.5
                                )
                            })

                # 5. Проверка
                verification_result = await self.verifier.execute({
                    "sources": sources,
                    "claims": claims
                })

                # 6. Критическая оценка
                critic_result = await self.critic.execute({
                    "sources": sources,
                    "answer": truth_result.get(
                        "answer",
                        ""
                    )
                })

                # 7. Итоговый синтез
                synthesis_result = await self.synthesizer.execute({
                    "query": query
                })

                answer = synthesis_result.get(
                    "answer",
                    "Не удалось сформировать ответ."
                )

                self.stats["successful_tasks"] += 1

                return {
                    "status": "success",
                    "query": query,
                    "answer": answer,
                    "engine": "ASTRA MULTI-AGENT 2.0",
                    "agents": {
                        "research": research_result.get(
                            "status"
                        ),
                        "knowledge": knowledge_result.get(
                            "status"
                        ),
                        "analysis": analysis_result.get(
                            "status"
                        ),
                        "verification": verification_result.get(
                            "status"
                        ),
                        "criticism": critic_result.get(
                            "status"
                        ),
                        "synthesis": synthesis_result.get(
                            "status"
                        )
                    },
                    "statistics": {
                        "sources_found": len(sources),
                        "knowledge_found": len(knowledge),
                        "claims_analyzed": len(claims),
                        "conflicts": len(
                            synthesis_result.get(
                                "conflicts",
                                []
                            )
                        )
                    },
                    "confidence": synthesis_result.get(
                        "confidence",
                        0
                    ),
                    "warnings": critic_result.get(
                        "warnings",
                        []
                    ),
                    "evidence": synthesis_result.get(
                        "evidence",
                        []
                    ),
                    "timestamp": astra_timestamp()
                }

            except Exception as error:
                self.stats["failed_tasks"] += 1

                ASTRA_HEALTH.error(
                    "multi_agent_system",
                    str(error)
                )

                return {
                    "status": "error",
                    "message": str(error)
                }

    async def status(self):
        return {
            "initialized": self.initialized,
            "agents_count": len(self.agents),
            "tasks": self.stats["tasks"],
            "successful_tasks": self.stats["successful_tasks"],
            "failed_tasks": self.stats["failed_tasks"],
            "agents": [
                agent.status()
                for agent in self.agents
            ]
        }


ASTRA_MULTI_AGENT = AstraMultiAgentSystem()


async def astra_multi_agent_run(query):
    return await ASTRA_MULTI_AGENT.run(query)


async def astra_multi_agent_status():
    return await ASTRA_MULTI_AGENT.status()


async def astra_initialize_multi_agent():
    return await ASTRA_MULTI_AGENT.initialize()


logging.info(
    "ASTRA MULTI-AGENT INTELLIGENCE 2.0 loaded"
)

# ============================================================
# END OF PART 6/10
# ============================================================
# ============================================================
# NEAI ASTRA 8.1 ULTRA MAX
# PART 7/10 — ASTRA KNOWLEDGE EVOLUTION 2.0
# ============================================================


class AstraEvolutionConfig:

    SOURCE_TARGET = Config.SOURCE_TARGET
    KNOWLEDGE_TARGET = Config.KNOWLEDGE_TARGET

    MAX_BATCH_SIZE = 100
    MIN_SOURCE_CONTENT = 30
    MAX_HISTORY_RECORDS = 1000


class AstraEvolutionEngine:

    def __init__(self):
        self.sources_db = ASTRA_DATABASES["evidence"]
        self.main_db = ASTRA_DATABASES["main"]
        self.genesis_db = ASTRA_DATABASES["genesis"]

        self.knowledge = ASTRA_KNOWLEDGE_HUB
        self.source_engine = ASTRA_SOURCES

        self.stats = {
            "cycles": 0,
            "sources_processed": 0,
            "knowledge_created": 0,
            "duplicates": 0,
            "errors": 0,
            "last_cycle": None
        }

        self.initialized = False
        self.evolution_lock = asyncio.Lock()

    async def initialize(self):

        await self.sources_db.initialize()
        await self.main_db.initialize()
        await self.genesis_db.initialize()

        await self._initialize_history()

        self.initialized = True

        ASTRA_CORE.register_module(
            "knowledge_evolution",
            {
                "version": "2.0",
                "status": "initialized"
            }
        )

        return True

    async def _initialize_history(self):

        await self.main_db.execute(
            """
            CREATE TABLE IF NOT EXISTS evolution_history (
                id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                details TEXT,
                sources_count INTEGER DEFAULT 0,
                knowledge_count INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )

    async def _record_event(
        self,
        event_type,
        details=None
    ):

        try:
            record_id = astra_generate_id("EVOL")

            counts = await self.get_counts()

            await self.main_db.execute(
                """
                INSERT INTO evolution_history (
                    id,
                    event_type,
                    details,
                    sources_count,
                    knowledge_count,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    event_type,
                    astra_json_dumps(
                        details or {}
                    ),
                    counts["sources"],
                    counts["knowledge"],
                    astra_timestamp()
                )
            )

            return record_id

        except Exception as error:

            ASTRA_HEALTH.error(
                "evolution_history",
                str(error)
            )

            return None

    async def get_counts(self):

        sources = await self.sources_db.count(
            "sources"
        )

        main_knowledge = await self.main_db.count(
            "knowledge"
        )

        genesis_knowledge = await self.genesis_db.count(
            "genesis_knowledge"
        )

        return {
            "sources": sources,
            "main_knowledge": main_knowledge,
            "genesis_knowledge": genesis_knowledge,
            "knowledge": (
                main_knowledge + genesis_knowledge
            )
        }

    @staticmethod
    def _progress(current, target):

        target = max(1, int(target))

        return round(
            min(
                100.0,
                current / target * 100
            ),
            2
        )

    async def get_statistics(self):

        counts = await self.get_counts()

        source_progress = self._progress(
            counts["sources"],
            AstraEvolutionConfig.SOURCE_TARGET
        )

        knowledge_progress = self._progress(
            counts["knowledge"],
            AstraEvolutionConfig.KNOWLEDGE_TARGET
        )

        total_progress = round(
            (
                source_progress
                + knowledge_progress
            ) / 2,
            2
        )

        return {
            "version": ASTRA_VERSION,

            "sources": counts["sources"],

            "main_knowledge": counts[
                "main_knowledge"
            ],

            "genesis_knowledge": counts[
                "genesis_knowledge"
            ],

            "knowledge": counts["knowledge"],

            "source_target": AstraEvolutionConfig.SOURCE_TARGET,

            "knowledge_target": AstraEvolutionConfig.KNOWLEDGE_TARGET,

            "source_progress": source_progress,

            "knowledge_progress": knowledge_progress,

            "total_progress": total_progress,

            "cycles": self.stats["cycles"],

            "sources_processed": self.stats[
                "sources_processed"
            ],

            "knowledge_created": self.stats[
                "knowledge_created"
            ],

            "duplicates": self.stats["duplicates"],

            "errors": self.stats["errors"],

            "last_cycle": self.stats["last_cycle"]
        }

    async def process_source(self, source):

        if not isinstance(source, dict):

            return {
                "status": "error",
                "message": "Invalid source"
            }

        title = astra_clean_text(
            source.get("title", "")
        )

        abstract = astra_clean_text(
            source.get("abstract", "")
        )

        content = astra_clean_text(
            source.get("content", "")
        )

        combined = "\n\n".join(
            item
            for item in [abstract, content]
            if item
        )

        if len(combined) < AstraEvolutionConfig.MIN_SOURCE_CONTENT:

            return {
                "status": "skipped",
                "reason": "insufficient_content"
            }

        result = await self.knowledge.add_genesis_knowledge(
            title=title or combined[:120],

            content=combined,

            category="scientific_research",

            source=source.get(
                "provider",
                "Scientific source"
            ),

            source_id=source.get("id"),

            confidence=source.get(
                "reliability",
                0.5
            ),

            verification_status=source.get(
                "verification_status",
                "unverified"
            ),

            keywords=source.get(
                "keywords",
                []
            )
        )

        if result.get("status") == "success":

            self.stats["knowledge_created"] += 1

            return result

        if result.get("status") == "duplicate":

            self.stats["duplicates"] += 1

            return result

        self.stats["errors"] += 1

        return result

    async def process_saved_sources(
        self,
        limit=50
    ):

        limit = max(
            1,
            min(
                int(limit),
                AstraEvolutionConfig.MAX_BATCH_SIZE
            )
        )

        sources = await self.sources_db.fetch_all(
            """
            SELECT *
            FROM sources
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (limit,)
        )

        processed = 0
        created = 0
        duplicates = 0
        errors = 0

        for source in sources:

            result = await self.process_source(
                dict(source)
            )

            processed += 1

            if result.get("status") == "success":
                created += 1

            elif result.get("status") == "duplicate":
                duplicates += 1

            elif result.get("status") == "error":
                errors += 1

        self.stats["sources_processed"] += processed

        return {
            "processed": processed,
            "created": created,
            "duplicates": duplicates,
            "errors": errors
        }

    async def run_cycle(
        self,
        query=None,
        search_limit=20
    ):

        async with self.evolution_lock:

            self.stats["cycles"] += 1

            self.stats["last_cycle"] = astra_timestamp()

            search_result = None

            try:

                if query:

                    search_result = await self.source_engine.search(
                        query,
                        limit=max(
                            1,
                            min(
                                int(search_limit),
                                50
                            )
                        )
                    )

                processing_result = await self.process_saved_sources(
                    limit=AstraEvolutionConfig.MAX_BATCH_SIZE
                )

                counts = await self.get_counts()

                await self._record_event(
                    "evolution_cycle",
                    {
                        "query": query,
                        "processing": processing_result,
                        "search_status": (
                            search_result.get("status")
                            if search_result
                            else "not_requested"
                        )
                    }
                )

                return {
                    "status": "success",

                    "search": search_result,

                    "processing": processing_result,

                    "counts": counts,

                    "statistics": await self.get_statistics()
                }

            except Exception as error:

                self.stats["errors"] += 1

                ASTRA_HEALTH.error(
                    "evolution_cycle",
                    str(error)
                )

                await self._record_event(
                    "evolution_error",
                    {
                        "error": str(error)
                    }
                )

                return {
                    "status": "error",
                    "message": str(error)
                }

    async def history(self, limit=30):

        limit = max(
            1,
            min(
                int(limit),
                AstraEvolutionConfig.MAX_HISTORY_RECORDS
            )
        )

        try:

            records = await self.main_db.fetch_all(
                """
                SELECT *
                FROM evolution_history
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,)
            )

            result = []

            for record in records:

                item = dict(record)

                item["details"] = astra_safe_json(
                    item.get("details"),
                    {}
                )

                result.append(item)

            return result

        except Exception as error:

            ASTRA_HEALTH.error(
                "evolution_history_read",
                str(error)
            )

            return []

    async def health(self):

        counts = await self.get_counts()

        return {
            "initialized": self.initialized,

            "database_accessible": True,

            "sources": counts["sources"],

            "knowledge": counts["knowledge"],

            "errors": self.stats["errors"],

            "cycles": self.stats["cycles"]
        }


ASTRA_EVOLUTION = AstraEvolutionEngine()


async def astra_evolution_statistics():

    return await ASTRA_EVOLUTION.get_statistics()


async def astra_evolution_run(
    query=None,
    search_limit=20
):

    return await ASTRA_EVOLUTION.run_cycle(
        query=query,
        search_limit=search_limit
    )


async def astra_evolution_history(limit=30):

    return await ASTRA_EVOLUTION.history(
        limit
    )


async def astra_evolution_health():

    return await ASTRA_EVOLUTION.health()


async def astra_initialize_evolution():

    return await ASTRA_EVOLUTION.initialize()


logging.info(
    "ASTRA KNOWLEDGE EVOLUTION 2.0 loaded"
)


# ============================================================
# END OF PART 7/10
# ============================================================
# ============================================================
# NEAI ASTRA 8.1 ULTRA MAX
# PART 8/10 — ASTRA DATASET BUILDER 2.0
# ============================================================

class AstraDatasetConfig:

    MAX_EXPORT_RECORDS = 100000
    MAX_CONTENT_LENGTH = 30000
    MIN_CONTENT_LENGTH = 20

    SUPPORTED_FORMATS = {
        "json",
        "jsonl",
        "csv"
    }


class AstraDatasetNormalizer:

    @staticmethod
    def normalize(record):

        if not isinstance(record, dict):
            return None

        title = astra_clean_text(
            record.get("title", "")
        )

        content = astra_clean_text(
            record.get("content", "")
        )

        if len(content) < AstraDatasetConfig.MIN_CONTENT_LENGTH:
            return None

        content = astra_clip(
            content,
            AstraDatasetConfig.MAX_CONTENT_LENGTH
        )

        category = astra_clean_text(
            record.get("category", "general")
        )

        source = astra_clean_text(
            record.get("source", "NEAI ASTRA")
        )

        try:
            confidence = float(
                record.get("confidence", 0.5)
            )
        except (TypeError, ValueError):
            confidence = 0.5

        confidence = max(
            0.0,
            min(1.0, confidence)
        )

        normalized = {
            "id": record.get("id")
                or astra_generate_id("DATA"),

            "title": title or content[:120],

            "content": content,

            "category": category,

            "source": source,

            "source_id": record.get("source_id"),

            "confidence": confidence,

            "verification_status": record.get(
                "verification_status",
                "unverified"
            ),

            "content_hash": astra_hash(
                astra_normalize_text(content)
            ),

            "created_at": record.get(
                "created_at",
                astra_timestamp()
            )
        }

        return normalized


class AstraDatasetQuality:

    @staticmethod
    def evaluate(record):

        if not isinstance(record, dict):
            return {
                "score": 0.0,
                "level": "invalid",
                "issues": ["invalid_record"]
            }

        score = 0.30
        issues = []

        title = record.get("title", "")
        content = record.get("content", "")

        if title:
            score += 0.10
        else:
            issues.append("missing_title")

        if len(content) >= 100:
            score += 0.15

        elif len(content) >= 30:
            score += 0.08

        else:
            issues.append("short_content")

        if record.get("source"):
            score += 0.10
        else:
            issues.append("missing_source")

        if record.get("source_id"):
            score += 0.10

        if record.get("category"):
            score += 0.05

        if record.get("verification_status") in (
            "verified",
            "confirmed"
        ):
            score += 0.10

        if record.get("confidence") is not None:
            score += 0.10

        score = min(
            1.0,
            max(0.0, score)
        )

        if score >= 0.85:
            level = "high"

        elif score >= 0.65:
            level = "medium"

        elif score >= 0.40:
            level = "limited"

        else:
            level = "low"

        return {
            "score": round(score, 4),
            "level": level,
            "issues": issues
        }


class AstraDatasetExporter:

    def __init__(self):
        self.export_dir = Config.EXPORT_DIR

    def export_json(
        self,
        records,
        filename
    ):

        path = self.export_dir / astra_safe_filename(
            filename
        )

        with open(
            path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                records,
                file,
                ensure_ascii=False,
                indent=2
            )

        return str(path)

    def export_jsonl(
        self,
        records,
        filename
    ):

        path = self.export_dir / astra_safe_filename(
            filename
        )

        with open(
            path,
            "w",
            encoding="utf-8"
        ) as file:

            for record in records:

                file.write(
                    json.dumps(
                        record,
                        ensure_ascii=False
                    ) + "\n"
                )

        return str(path)

    def export_csv(
        self,
        records,
        filename
    ):

        path = self.export_dir / astra_safe_filename(
            filename
        )

        fields = [
            "id",
            "title",
            "content",
            "category",
            "source",
            "source_id",
            "confidence",
            "verification_status",
            "content_hash",
            "created_at"
        ]

        with open(
            path,
            "w",
            encoding="utf-8-sig",
            newline=""
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=fields,
                extrasaction="ignore"
            )

            writer.writeheader()

            writer.writerows(records)

        return str(path)


class AstraDatasetBuilder:

    def __init__(self):

        self.database = ASTRA_DATABASES["datasets"]

        self.main_db = ASTRA_DATABASES["main"]

        self.genesis_db = ASTRA_DATABASES["genesis"]

        self.evidence_db = ASTRA_DATABASES["evidence"]

        self.normalizer = AstraDatasetNormalizer()

        self.quality = AstraDatasetQuality()

        self.exporter = AstraDatasetExporter()

        self.stats = {
            "builds": 0,
            "records_processed": 0,
            "records_saved": 0,
            "duplicates": 0,
            "rejected": 0,
            "exports": 0,
            "errors": 0
        }

        self.initialized = False

        self.build_lock = asyncio.Lock()

    async def initialize(self):

        await self.database.initialize()

        self.initialized = True

        ASTRA_CORE.register_module(
            "dataset_builder",
            {
                "version": "2.0",
                "status": "initialized"
            }
        )

        return True

    async def create_dataset(
        self,
        name,
        description="",
        category="general"
    ):

        name = astra_clean_text(name)

        if not name:
            return {
                "status": "error",
                "message": "Dataset name is required"
            }

        dataset_id = astra_generate_id("DS")

        try:

            await self.database.execute(
                """
                INSERT INTO datasets (
                    id,
                    name,
                    description,
                    category,
                    record_count,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dataset_id,
                    name,
                    astra_clean_text(description),
                    astra_clean_text(category),
                    0,
                    astra_timestamp(),
                    astra_timestamp()
                )
            )

            return {
                "status": "success",
                "dataset_id": dataset_id,
                "name": name
            }

        except Exception as error:

            self.stats["errors"] += 1

            ASTRA_HEALTH.error(
                "dataset_create",
                str(error)
            )

            return {
                "status": "error",
                "message": str(error)
            }

    async def add_record(
        self,
        dataset_id,
        record
    ):

        normalized = self.normalizer.normalize(
            record
        )

        if normalized is None:

            self.stats["rejected"] += 1

            return {
                "status": "rejected",
                "message": "Invalid or insufficient content"
            }

        quality = self.quality.evaluate(
            normalized
        )

        try:

            dataset = await self.database.fetch_one(
                """
                SELECT id
                FROM datasets
                WHERE id = ?
                LIMIT 1
                """,
                (dataset_id,)
            )

            if not dataset:

                return {
                    "status": "error",
                    "message": "Dataset not found"
                }

            async with self.build_lock:

                existing = await self.database.fetch_one(
                    """
                    SELECT id
                    FROM dataset_records
                    WHERE dataset_id = ?
                      AND content_hash = ?
                    LIMIT 1
                    """,
                    (
                        dataset_id,
                        normalized["content_hash"]
                    )
                )

                if existing:

                    self.stats["duplicates"] += 1

                    return {
                        "status": "duplicate",
                        "id": existing["id"]
                    }

                record_id = astra_generate_id("DREC")

                await self.database.execute(
                    """
                    INSERT INTO dataset_records (
                        id,
                        dataset_id,
                        title,
                        content,
                        category,
                        source,
                        source_id,
                        confidence,
                        verification_status,
                        content_hash,
                        quality_score,
                        created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record_id,
                        dataset_id,
                        normalized["title"],
                        normalized["content"],
                        normalized["category"],
                        normalized["source"],
                        normalized["source_id"],
                        normalized["confidence"],
                        normalized["verification_status"],
                        normalized["content_hash"],
                        quality["score"],
                        normalized["created_at"]
                    )
                )

                await self.database.execute(
                    """
                    UPDATE datasets
                    SET record_count = record_count + 1,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        astra_timestamp(),
                        dataset_id
                    )
                )

            self.stats["records_saved"] += 1

            return {
                "status": "success",
                "id": record_id,
                "quality": quality
            }

        except Exception as error:

            self.stats["errors"] += 1

            ASTRA_HEALTH.error(
                "dataset_add_record",
                str(error)
            )

            return {
                "status": "error",
                "message": str(error)
            }

    async def collect_sources(
        self,
        dataset_id,
        limit=100
    ):

        limit = max(
            1,
            min(
                int(limit),
                AstraDatasetConfig.MAX_EXPORT_RECORDS
            )
        )

        records = await self.evidence_db.fetch_all(
            """
            SELECT *
            FROM sources
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (limit,)
        )

        results = {
            "processed": 0,
            "saved": 0,
            "duplicates": 0,
            "rejected": 0,
            "errors": 0
        }

        for source in records:

            source = dict(source)

            content = (
                source.get("abstract", "")
                or source.get("content", "")
            )

            record = {
                "id": source.get("id"),
                "title": source.get("title"),
                "content": content,
                "category": source.get(
                    "source_type",
                    "scientific"
                ),
                "source": source.get(
                    "provider",
                    "scientific_source"
                ),
                "source_id": source.get("id"),
                "confidence": source.get(
                    "reliability",
                    0.5
                ),
                "verification_status": source.get(
                    "verification_status",
                    "unverified"
                ),
                "created_at": source.get(
                    "created_at",
                    astra_timestamp()
                )
            }

            result = await self.add_record(
                dataset_id,
                record
            )

            results["processed"] += 1

            if result["status"] == "success":
                results["saved"] += 1

            elif result["status"] == "duplicate":
                results["duplicates"] += 1

            elif result["status"] == "rejected":
                results["rejected"] += 1

            else:
                results["errors"] += 1

        self.stats["records_processed"] += results["processed"]

        return results

    async def collect_knowledge(
        self,
        dataset_id,
        limit=100
    ):

        limit = max(
            1,
            min(
                int(limit),
                AstraDatasetConfig.MAX_EXPORT_RECORDS
            )
        )

        main_records, genesis_records = await asyncio.gather(
            self.main_db.fetch_all(
                """
                SELECT *
                FROM knowledge
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,)
            ),

            self.genesis_db.fetch_all(
                """
                SELECT *
                FROM genesis_knowledge
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,)
            )
        )

        results = {
            "processed": 0,
            "saved": 0,
            "duplicates": 0,
            "rejected": 0,
            "errors": 0
        }

        combined = [
            dict(item)
            for item in main_records
        ] + [
            dict(item)
            for item in genesis_records
        ]

        for item in combined:

            result = await self.add_record(
                dataset_id,
                item
            )

            results["processed"] += 1

            if result["status"] == "success":
                results["saved"] += 1

            elif result["status"] == "duplicate":
                results["duplicates"] += 1

            elif result["status"] == "rejected":
                results["rejected"] += 1

            else:
                results["errors"] += 1

        self.stats["records_processed"] += results["processed"]

        return results

    async def get_records(
        self,
        dataset_id,
        limit=1000
    ):

        limit = max(
            1,
            min(
                int(limit),
                AstraDatasetConfig.MAX_EXPORT_RECORDS
            )
        )

        records = await self.database.fetch_all(
            """
            SELECT *
            FROM dataset_records
            WHERE dataset_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (
                dataset_id,
                limit
            )
        )

        return [
            dict(item)
            for item in records
        ]

    async def export_dataset(
        self,
        dataset_id,
        format="jsonl"
    ):

        format = str(format).lower().strip()

        if format not in AstraDatasetConfig.SUPPORTED_FORMATS:

            return {
                "status": "error",
                "message": "Unsupported export format"
            }

        try:

            dataset = await self.database.fetch_one(
                """
                SELECT *
                FROM datasets
                WHERE id = ?
                LIMIT 1
                """,
                (dataset_id,)
            )

            if not dataset:

                return {
                    "status": "error",
                    "message": "Dataset not found"
                }

            records = await self.get_records(
                dataset_id,
                AstraDatasetConfig.MAX_EXPORT_RECORDS
            )

            filename = (
                str(dataset_id)
                + "_"
                + str(int(time.time()))
                + "."
                + format
            )

            if format == "json":

                path = await asyncio.to_thread(
                    self.exporter.export_json,
                    records,
                    filename
                )

            elif format == "jsonl":

                path = await asyncio.to_thread(
                    self.exporter.export_jsonl,
                    records,
                    filename
                )

            else:

                path = await asyncio.to_thread(
                    self.exporter.export_csv,
                    records,
                    filename
                )

            export_id = astra_generate_id("EXP")

            await self.database.execute(
                """
                INSERT INTO dataset_exports (
                    id,
                    dataset_id,
                    format,
                    file_path,
                    record_count,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    export_id,
                    dataset_id,
                    format,
                    path,
                    len(records),
                    astra_timestamp()
                )
            )

            self.stats["exports"] += 1

            return {
                "status": "success",
                "export_id": export_id,
                "path": path,
                "format": format,
                "records": len(records)
            }

        except Exception as error:

            self.stats["errors"] += 1

            ASTRA_HEALTH.error(
                "dataset_export",
                str(error)
            )

            return {
                "status": "error",
                "message": str(error)
            }

    async def statistics(self):

        datasets = await self.database.count(
            "datasets"
        )

        records = await self.database.count(
            "dataset_records"
        )

        exports = await self.database.count(
            "dataset_exports"
        )

        return {
            "datasets": datasets,
            "records": records,
            "exports": exports,
            "builds": self.stats["builds"],
            "records_processed": self.stats[
                "records_processed"
            ],
            "records_saved": self.stats[
                "records_saved"
            ],
            "duplicates": self.stats["duplicates"],
            "rejected": self.stats["rejected"],
            "errors": self.stats["errors"]
        }

    async def build_from_sources(
        self,
        name="ASTRA SCIENTIFIC DATASET",
        limit=100
    ):

        created = await self.create_dataset(
            name=name,
            description="Scientific records collected by NEAI ASTRA",
            category="scientific"
        )

        if created.get("status") != "success":
            return created

        dataset_id = created["dataset_id"]

        result = await self.collect_sources(
            dataset_id,
            limit
        )

        self.stats["builds"] += 1

        return {
            "status": "success",
            "dataset_id": dataset_id,
            "collection": result,
            "statistics": await self.statistics()
        }


ASTRA_DATASET_BUILDER = AstraDatasetBuilder()


async def astra_dataset_create(
    name,
    description="",
    category="general"
):

    return await ASTRA_DATASET_BUILDER.create_dataset(
        name,
        description,
        category
    )


async def astra_dataset_add(
    dataset_id,
    record
):

    return await ASTRA_DATASET_BUILDER.add_record(
        dataset_id,
        record
    )


async def astra_dataset_collect_sources(
    dataset_id,
    limit=100
):

    return await ASTRA_DATASET_BUILDER.collect_sources(
        dataset_id,
        limit
    )


async def astra_dataset_collect_knowledge(
    dataset_id,
    limit=100
):

    return await ASTRA_DATASET_BUILDER.collect_knowledge(
        dataset_id,
        limit
    )


async def astra_dataset_export(
    dataset_id,
    format="jsonl"
):

    return await ASTRA_DATASET_BUILDER.export_dataset(
        dataset_id,
        format
    )


async def astra_dataset_statistics():

    return await ASTRA_DATASET_BUILDER.statistics()


async def astra_dataset_build(
    name="ASTRA SCIENTIFIC DATASET",
    limit=100
):

    return await ASTRA_DATASET_BUILDER.build_from_sources(
        name,
        limit
    )


async def astra_initialize_dataset_builder():

    return await ASTRA_DATASET_BUILDER.initialize()


logging.info(
    "ASTRA DATASET BUILDER 2.0 loaded"
)


# ============================================================
# END OF PART 8/10
# ============================================================

# ============================================================
# NEAI ASTRA 8.1 ULTRA MAX
# PART 9/10 — SECURITY, BACKUP & DIAGNOSTICS
# ============================================================

import zipfile
import secrets
from datetime import datetime


# ============================================================
# SECURITY CONFIGURATION
# ============================================================

class AstraSecurityConfig:
    MAX_INPUT_LENGTH = 5000
    MAX_FILENAME_LENGTH = 120
    BLOCKED_USERS = set()


# ============================================================
# ASTRA SECURITY ENGINE
# ============================================================

class AstraSecurity:

    def __init__(self):
        self.blocked_users = set()
        self.stats = {
            "checked": 0,
            "blocked": 0,
            "invalid": 0,
            "blocked_actions": 0
        }

    def block_user(self, user_id):
        try:
            user_id = int(user_id)
            self.blocked_users.add(user_id)
            self.stats["blocked"] += 1
            logging.warning(
                "ASTRA SECURITY: user blocked: %s",
                user_id
            )
            return True
        except (ValueError, TypeError):
            return False

    def unblock_user(self, user_id):
        try:
            user_id = int(user_id)

            if user_id in self.blocked_users:
                self.blocked_users.remove(user_id)
                return True

            return False

        except (ValueError, TypeError):
            return False

    def is_blocked(self, user_id):
        try:
            return int(user_id) in self.blocked_users
        except (ValueError, TypeError):
            return True

    def check_user(self, user_id):
        self.stats["checked"] += 1

        if self.is_blocked(user_id):
            self.stats["blocked_actions"] += 1
            return False

        return True

    async def check_rate_limit(self, user_id):
        # Ограничение количества запросов отключено.
        # Блокировка пользователей продолжает работать.
        return True

    def sanitize_text(self, text):
        if not isinstance(text, str):
            self.stats["invalid"] += 1
            return ""

        text = text.strip()

        if len(text) > AstraSecurityConfig.MAX_INPUT_LENGTH:
            self.stats["invalid"] += 1
            text = text[:AstraSecurityConfig.MAX_INPUT_LENGTH]

        return text

    def validate_filename(self, filename):
        if not isinstance(filename, str):
            return None

        filename = os.path.basename(filename)
        filename = re.sub(
            r"[^a-zA-Z0-9._-]",
            "_",
            filename
        )

        if not filename:
            return None

        if len(filename) > AstraSecurityConfig.MAX_FILENAME_LENGTH:
            return None

        return filename

    def statistics(self):
        return {
            **self.stats,
            "currently_blocked": len(self.blocked_users),
            "rate_limit": "disabled"
        }


ASTRA_SECURITY = AstraSecurity()


# ============================================================
# BACKUP MANAGER
# ============================================================

class AstraBackupManager:

    DATABASE_NAMES = (
        "main",
        "evidence",
        "genesis",
        "memory",
        "datasets"
    )

    def __init__(self):
        self.backup_dir = Config.BACKUP_DIR
        self.backup_dir.mkdir(
            parents=True,
            exist_ok=True
        )

    async def create_backup(self):

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        backup_name = (
            f"astra_backup_{timestamp}_"
            f"{secrets.token_hex(3)}.zip"
        )

        backup_path = self.backup_dir / backup_name

        temporary_dir = (
            self.backup_dir /
            f"temp_{secrets.token_hex(5)}"
        )

        temporary_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        copied = []

        try:
            for name in self.DATABASE_NAMES:

                database = ASTRA_DATABASES[name]
                source_path = database.path

                if not source_path.exists():
                    continue

                target_path = temporary_dir / source_path.name

                def copy_database(src, dst):
                    source = sqlite3.connect(str(src))
                    target = sqlite3.connect(str(dst))

                    try:
                        source.backup(target)
                        target.commit()
                    finally:
                        target.close()
                        source.close()

                await asyncio.to_thread(
                    copy_database,
                    source_path,
                    target_path
                )

                copied.append(target_path.name)

            manifest = {
                "name": ASTRA_NAME,
                "version": ASTRA_VERSION,
                "created_at": astra_timestamp(),
                "databases": copied
            }

            (temporary_dir / "manifest.json").write_text(
                json.dumps(
                    manifest,
                    ensure_ascii=False,
                    indent=2
                ),
                encoding="utf-8"
            )

            with zipfile.ZipFile(
                backup_path,
                "w",
                compression=zipfile.ZIP_DEFLATED
            ) as archive:

                for file_path in temporary_dir.iterdir():
                    if file_path.is_file():
                        archive.write(
                            file_path,
                            arcname=file_path.name
                        )

            self.cleanup_old_backups()

            return {
                "status": "success",
                "file": str(backup_path),
                "databases": len(copied),
                "name": backup_name
            }

        except Exception as error:

            logging.exception(
                "ASTRA BACKUP ERROR"
            )

            return {
                "status": "error",
                "message": str(error)
            }

        finally:
            shutil.rmtree(
                temporary_dir,
                ignore_errors=True
            )

    def cleanup_old_backups(self):

        files = sorted(
            self.backup_dir.glob("astra_backup_*.zip"),
            key=lambda item: item.stat().st_mtime,
            reverse=True
        )

        for old_file in files[Config.MAX_BACKUP_FILES:]:
            try:
                old_file.unlink()
            except OSError:
                logging.warning(
                    "Cannot delete old backup: %s",
                    old_file
                )

    def list_backups(self):

        result = []

        for path in sorted(
            self.backup_dir.glob("astra_backup_*.zip"),
            key=lambda item: item.stat().st_mtime,
            reverse=True
        ):

            result.append({
                "name": path.name,
                "size": path.stat().st_size,
                "created": datetime.fromtimestamp(
                    path.stat().st_mtime
                ).isoformat()
            })

        return result

    async def restore_backup(self, filename):
        """
        Проверяет резервную копию и распаковывает
        базы в отдельную папку подготовки.

        Активные базы автоматически не заменяются.
        """

        safe_name = ASTRA_SECURITY.validate_filename(
            filename
        )

        if not safe_name:
            return {
                "status": "error",
                "message": "Invalid backup filename"
            }

        backup_path = self.backup_dir / safe_name

        if not backup_path.is_file():
            return {
                "status": "error",
                "message": "Backup not found"
            }

        staging_dir = (
            self.backup_dir /
            f"restore_ready_{secrets.token_hex(5)}"
        )

        staging_dir.mkdir(
            parents=True,
            exist_ok=False
        )

        try:
            with zipfile.ZipFile(
                backup_path,
                "r"
            ) as archive:

                allowed = {
                    "main",
                    "evidence",
                    "genesis",
                    "memory",
                    "datasets"
                }

                manifest_data = archive.read(
                    "manifest.json"
                )

                manifest = json.loads(
                    manifest_data.decode("utf-8")
                )

                extracted = []

                for name in manifest.get("databases", []):

                    safe_member = os.path.basename(name)

                    if safe_member != name:
                        raise ValueError(
                            "Unsafe archive member"
                        )

                    if not safe_member.endswith(".db"):
                        raise ValueError(
                            "Unexpected database file"
                        )

                    if safe_member not in {
                        ASTRA_DATABASES[key].path.name
                        for key in allowed
                    }:
                        raise ValueError(
                            "Unknown database"
                        )

                    data = archive.read(safe_member)

                    target = staging_dir / safe_member

                    target.write_bytes(data)

                    check = sqlite3.connect(
                        str(target)
                    )

                    try:
                        result = check.execute(
                            "PRAGMA integrity_check"
                        ).fetchone()

                        if not result or result[0] != "ok":
                            raise ValueError(
                                f"Database integrity failed: {safe_member}"
                            )
                    finally:
                        check.close()

                    extracted.append(str(target))

            return {
                "status": "validated",
                "staging_directory": str(staging_dir),
                "databases": extracted,
                "message": (
                    "Backup validated. Active databases "
                    "were not replaced."
                )
            }

        except Exception as error:

            shutil.rmtree(
                staging_dir,
                ignore_errors=True
            )

            logging.exception(
                "ASTRA RESTORE VALIDATION ERROR"
            )

            return {
                "status": "error",
                "message": str(error)
            }


ASTRA_BACKUPS = AstraBackupManager()


# ============================================================
# DIAGNOSTICS ENGINE
# ============================================================

class AstraDiagnostics:

    def __init__(self):
        self.last_report = None

    async def run(self):

        report = {
            "name": ASTRA_NAME,
            "version": ASTRA_VERSION,
            "timestamp": astra_timestamp(),
            "system": {},
            "databases": {},
            "modules": {},
            "security": {},
            "health": {}
        }

        report["system"] = {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "data_directory": str(Config.DATA_DIR),
            "external_ai": False
        }

        for name in (
            "main",
            "evidence",
            "genesis",
            "memory",
            "datasets"
        ):

            database = ASTRA_DATABASES[name]

            try:
                report["databases"][name] = (
                    await database.integrity_check()
                )

            except Exception as error:

                report["databases"][name] = {
                    "status": "error",
                    "message": str(error)
                }

        try:
            report["modules"] = ASTRA_CORE.status()
        except Exception as error:
            report["modules"] = {
                "status": "error",
                "message": str(error)
            }

        try:
            report["security"] = (
                ASTRA_SECURITY.statistics()
            )
        except Exception:
            report["security"] = {}

        try:
            report["health"] = ASTRA_HEALTH.status()
        except Exception:
            report["health"] = {}

        self.last_report = report

        return report

    async def summary(self):

        report = await self.run()

        healthy = 0
        failed = 0

        for item in report["databases"].values():

            if isinstance(item, dict):
                status = str(
                    item.get("status", "")
                ).lower()

                if status in ("ok", "success", "healthy"):
                    healthy += 1
                else:
                    failed += 1

        return {
            "healthy_databases": healthy,
            "failed_databases": failed,
            "blocked_users": len(
                ASTRA_SECURITY.blocked_users
            ),
            "version": ASTRA_VERSION,
            "timestamp": report["timestamp"]
        }


ASTRA_DIAGNOSTICS = AstraDiagnostics()


# ============================================================
# INITIALIZATION
# ============================================================

async def astra_initialize_security():

    ASTRA_CORE.register_module(
        "security",
        {
            "version": "2.0",
            "rate_limit": "disabled",
            "user_blocking": True
        }
    )

    ASTRA_CORE.register_module(
        "backup",
        {
            "version": "2.0",
            "databases": 5
        }
    )

    ASTRA_CORE.register_module(
        "diagnostics",
        {
            "version": "2.0"
        }
    )

    logging.info(
        "ASTRA SECURITY 2.0 INITIALIZED"
    )

    logging.info(
        "ASTRA BACKUP MANAGER INITIALIZED"
    )

    logging.info(
        "ASTRA DIAGNOSTICS INITIALIZED"
    )

    return True


# ============================================================
# END OF PART 9/10
# ============================================================

# ============================================================
# NEAI ASTRA 8.1 ULTRA MAX
# PART 10/10 — TELEGRAM INTERFACE & FINAL INTEGRATION
# ============================================================

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)


# ============================================================
# PERSISTENT SECURITY STORAGE
# ============================================================

async def astra_initialize_block_storage():

    database = ASTRA_DATABASES["memory"]

    await database.execute("""
        CREATE TABLE IF NOT EXISTS astra_blocked_users (
            user_id INTEGER PRIMARY KEY,
            reason TEXT DEFAULT '',
            blocked_at TEXT NOT NULL
        )
    """)

    rows = await database.fetch_all(
        "SELECT user_id FROM astra_blocked_users"
    )

    ASTRA_SECURITY.blocked_users = {
        int(row["user_id"]) for row in rows
    }

    logging.info(
        "ASTRA BLOCK STORAGE: loaded %s users",
        len(ASTRA_SECURITY.blocked_users)
    )


async def astra_persist_block(user_id, reason=""):

    user_id = int(user_id)

    await ASTRA_DATABASES["memory"].execute(
        """
        INSERT OR REPLACE INTO astra_blocked_users
        (user_id, reason, blocked_at)
        VALUES (?, ?, ?)
        """,
        (
            user_id,
            str(reason)[:500],
            astra_timestamp()
        )
    )


async def astra_persist_unblock(user_id):

    await ASTRA_DATABASES["memory"].execute(
        "DELETE FROM astra_blocked_users WHERE user_id = ?",
        (int(user_id),)
    )


# ============================================================
# TELEGRAM HELPERS
# ============================================================

def astra_get_user_id(update):

    if update.effective_user:
        return int(update.effective_user.id)

    return 0


def astra_user_allowed(update):

    user_id = astra_get_user_id(update)

    if not user_id:
        return False

    return ASTRA_SECURITY.check_user(user_id)


async def astra_require_admin(update):

    user_id = astra_get_user_id(update)

    if not astra_is_admin(user_id):
        if update.effective_message:
            await update.effective_message.reply_text(
                "У вас нет доступа к этой административной команде."
            )
        return False

    return True


async def astra_send_long(message, text, limit=4000):

    if not text:
        text = "ASTRA не получила содержательный результат."

    text = str(text)

    for position in range(0, len(text), limit):

        chunk = text[position:position + limit]

        await message.reply_text(
            chunk,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )


def astra_format_search_result(result):

    if not isinstance(result, dict):
        return str(result)

    answer = (
        result.get("answer")
        or result.get("response")
        or result.get("text")
        or result.get("summary")
        or ""
    )

    if isinstance(answer, dict):
        answer = json.dumps(
            answer,
            ensure_ascii=False,
            indent=2
        )

    if not answer:
        answer = (
            "Исследование завершено, но система не "
            "вернула отдельный текстовый вывод."
        )

    output = (
        "<b>NEAI ASTRA 8.1</b>\n\n"
        + html.escape(str(answer))
    )

    confidence = result.get("confidence")

    if confidence is not None:
        try:
            output += (
                "\n\n<b>Уверенность:</b> "
                + html.escape(str(confidence))
            )
        except Exception:
            pass

    sources = result.get("sources", [])

    if isinstance(sources, list) and sources:

        output += "\n\n<b>Источники:</b>"

        for source in sources[:8]:

            if isinstance(source, dict):

                title = source.get("title", "Источник")
                url = source.get("url", "")

                title = html.escape(str(title))

                if (
                    isinstance(url, str)
                    and url.startswith(("https://", "http://"))
                ):
                    safe_url = html.escape(
                        url,
                        quote=True
                    )

                    output += (
                        f'\n• <a href="{safe_url}">'
                        f'{title}</a>'
                    )
                else:
                    output += f"\n• {title}"

            else:
                output += (
                    "\n• "
                    + html.escape(str(source))
                )

    return output


# ============================================================
# START COMMAND
# ============================================================

async def astra_start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ к NEAI ASTRA заблокирован."
        )
        return

    keyboard = [
        [
            InlineKeyboardButton(
                "Начать исследование",
                callback_data="astra_research"
            )
        ],
        [
            InlineKeyboardButton(
                "Статистика",
                callback_data="astra_stats"
            ),
            InlineKeyboardButton(
                "Помощь",
                callback_data="astra_help"
            )
        ]
    ]

    await update.effective_message.reply_text(
        (
            f"<b>{ASTRA_NAME} {ASTRA_VERSION}</b>\n\n"
            "Исследовательская система ASTRA запущена.\n\n"
            "Возможности:\n"
            "• Поиск по научным источникам.\n"
            "• Анализ и объединение сведений.\n"
            "• Проверка доказательств.\n"
            "• Работа с базами знаний.\n"
            "• Шесть алгоритмических агентов.\n"
            "• Накопление и развитие базы знаний.\n\n"
            "Отправьте вопрос обычным сообщением."
        ),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# ============================================================
# HELP COMMAND
# ============================================================

async def astra_help(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    message = """
<b>NEAI ASTRA 8.1 — команды</b>

/start — запуск
/help — помощь
/ask вопрос — исследование
/sources вопрос — поиск источников
/stats — статистика
/id — ваш Telegram ID

<b>Административные команды</b>

/admin — список команд администратора
/diagnostics — диагностика
/backup — резервная копия
/evolve вопрос — цикл развития знаний
/dataset — создание набора данных
/block ID причина — блокировка
/unblock ID — разблокировка

Количество запросов не ограничивается.
"""

    await update.effective_message.reply_text(
        message,
        parse_mode=ParseMode.HTML
    )


# ============================================================
# RESEARCH ENGINE
# ============================================================

async def astra_process_question(update, query):

    message = update.effective_message

    if not astra_user_allowed(update):

        await message.reply_text(
            "Ваш доступ к NEAI ASTRA заблокирован."
        )
        return

    query = ASTRA_SECURITY.sanitize_text(query)

    if not query:

        await message.reply_text(
            "Введите непустой вопрос."
        )
        return

    if not astra_validate_query(query):

        await message.reply_text(
            "Запрос не прошёл проверку."
        )
        return

    processing = await message.reply_text(
        "ASTRA анализирует запрос и собирает сведения..."
    )

    try:

        result = await ASTRA_MULTI_AGENT.run(query)

        answer = astra_format_search_result(result)

        await processing.edit_text(
            answer[:4000],
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )

        if len(answer) > 4000:

            await astra_send_long(
                message,
                answer[4000:]
            )

        ASTRA_HEALTH.increment(
            "successful_requests"
        )

    except Exception as error:

        logging.exception(
            "ASTRA RESEARCH ERROR"
        )

        ASTRA_HEALTH.error(
            "research",
            str(error)
        )

        await processing.edit_text(
            "Во время исследования произошла ошибка. "
            "Попробуйте повторить запрос позже."
        )


async def astra_ask(update, context):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    query = " ".join(context.args).strip()

    if not query:

        await update.effective_message.reply_text(
            "Использование: /ask ваш вопрос"
        )
        return

    await astra_process_question(update, query)


async def astra_handle_message(update, context):

    if not update.effective_message:
        return

    query = update.effective_message.text or ""

    if not query.strip():
        return

    await astra_process_question(
        update,
        query
    )


# ============================================================
# SCIENTIFIC SOURCES COMMAND
# ============================================================

async def astra_sources_command(update, context):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    query = " ".join(context.args).strip()

    if not query:

        await update.effective_message.reply_text(
            "Использование: /sources ваш запрос"
        )
        return

    query = ASTRA_SECURITY.sanitize_text(query)

    status = await update.effective_message.reply_text(
        "Ищу научные публикации..."
    )

    try:

        result = await ASTRA_SOURCES.search(
            query,
            limit=30
        )

        sources = result.get("results", [])

        if not sources:

            await status.edit_text(
                "Подходящих научных источников не найдено."
            )
            return

        lines = [
            "<b>Найденные источники ASTRA</b>",
            ""
        ]

        for index, source in enumerate(sources[:15], 1):

            title = html.escape(
                str(source.get("title", "Без названия"))
            )

            url = source.get("url", "")

            lines.append(f"{index}. {title}")

            if isinstance(url, str) and url.startswith(
                ("https://", "http://")
            ):
                lines.append(
                    html.escape(url, quote=True)
                )

            lines.append("")

        await status.edit_text(
            "\n".join(lines)[:4000],
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )

    except Exception:

        logging.exception(
            "ASTRA SOURCE SEARCH ERROR"
        )

        await status.edit_text(
            "Ошибка поиска научных источников."
        )


# ============================================================
# STATISTICS
# ============================================================

async def astra_stats(update, context):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    try:

        source_stats = await ASTRA_SOURCES.statistics()

        knowledge_stats = await ASTRA_KNOWLEDGE_HUB.statistics()

        database_stats = await astra_database_statistics()

        lines = [
            f"<b>{ASTRA_NAME} {ASTRA_VERSION}</b>",
            "",
            "<b>Научные источники</b>",
            html.escape(
                json.dumps(
                    source_stats,
                    ensure_ascii=False,
                    indent=2
                )[:1200]
            ),
            "",
            "<b>База знаний</b>",
            html.escape(
                json.dumps(
                    knowledge_stats,
                    ensure_ascii=False,
                    indent=2
                )[:1200]
            ),
            "",
            "<b>Базы данных</b>",
            html.escape(
                json.dumps(
                    database_stats,
                    ensure_ascii=False,
                    indent=2
                )[:1000]
            )
        ]

        await astra_send_long(
            update.effective_message,
            "\n".join(lines)
        )

    except Exception:

        logging.exception(
            "ASTRA STATISTICS ERROR"
        )

        await update.effective_message.reply_text(
            "Не удалось получить статистику."
        )


# ============================================================
# USER ID
# ============================================================

async def astra_id_command(update, context):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    await update.effective_message.reply_text(
        f"Ваш Telegram ID: {astra_get_user_id(update)}"
    )


# ============================================================
# ADMIN MENU
# ============================================================

async def astra_admin_command(update, context):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    if not await astra_require_admin(update):
        return

    message = """
<b>ASTRA ADMIN PANEL</b>

/diagnostics — диагностика системы
/backup — создать резервную копию
/evolve запрос — развитие базы знаний
/dataset — создание датасета
/block ID причина — заблокировать
/unblock ID — разблокировать
/stats — статистика
"""

    await update.effective_message.reply_text(
        message,
        parse_mode=ParseMode.HTML
    )


# ============================================================
# BLOCK USER
# ============================================================

async def astra_block_command(update, context):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    if not await astra_require_admin(update):
        return

    if not context.args:

        await update.effective_message.reply_text(
            "Использование: /block TELEGRAM_ID причина"
        )
        return

    try:

        target_id = int(context.args[0])

        if target_id <= 0:
            raise ValueError("Invalid ID")

    except ValueError:

        await update.effective_message.reply_text(
            "Некорректный Telegram ID."
        )
        return

    reason = " ".join(context.args[1:]) or "Не указана"

    if target_id in Config.get_admin_ids():

        await update.effective_message.reply_text(
            "Нельзя заблокировать администратора."
        )
        return

    ASTRA_SECURITY.block_user(target_id)

    await astra_persist_block(
        target_id,
        reason
    )

    await update.effective_message.reply_text(
        (
            f"Пользователь {target_id} заблокирован.\n"
            f"Причина: {html.escape(reason)}"
        ),
        parse_mode=ParseMode.HTML
    )


# ============================================================
# UNBLOCK USER
# ============================================================

async def astra_unblock_command(update, context):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    if not await astra_require_admin(update):
        return

    if not context.args:

        await update.effective_message.reply_text(
            "Использование: /unblock TELEGRAM_ID"
        )
        return

    try:

        target_id = int(context.args[0])

    except ValueError:

        await update.effective_message.reply_text(
            "Некорректный Telegram ID."
        )
        return

    was_blocked = ASTRA_SECURITY.unblock_user(
        target_id
    )

    await astra_persist_unblock(
        target_id
    )

    if was_blocked:

        await update.effective_message.reply_text(
            f"Пользователь {target_id} разблокирован."
        )

    else:

        await update.effective_message.reply_text(
            "Пользователь не был заблокирован."
        )


# ============================================================
# DIAGNOSTICS COMMAND
# ============================================================

async def astra_diagnostics_command(update, context):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    if not await astra_require_admin(update):
        return

    status = await update.effective_message.reply_text(
        "Выполняется диагностика ASTRA..."
    )

    try:

        report = await ASTRA_DIAGNOSTICS.run()

        output = json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
            default=str
        )

        await astra_send_long(
            update.effective_message,
            "<b>ASTRA DIAGNOSTICS</b>\n"
            + html.escape(output)
        )

        await status.delete()

    except Exception:

        logging.exception(
            "ASTRA DIAGNOSTICS ERROR"
        )

        await status.edit_text(
            "Не удалось выполнить диагностику."
        )


# ============================================================
# BACKUP COMMAND
# ============================================================

async def astra_backup_command(update, context):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    if not await astra_require_admin(update):
        return

    status = await update.effective_message.reply_text(
        "Создаю резервную копию пяти баз данных..."
    )

    result = await ASTRA_BACKUPS.create_backup()

    if result.get("status") != "success":

        await status.edit_text(
            "Ошибка создания резервной копии: "
            + str(result.get("message", "Unknown error"))
        )
        return

    backup_path = result.get("file")

    await status.edit_text(
        (
            "Резервная копия создана.\n"
            f"Баз данных: {result.get('databases', 0)}\n"
            f"Файл: {result.get('name')}"
        )
    )

    if backup_path and os.path.isfile(backup_path):

        try:

            with open(backup_path, "rb") as file:

                await update.effective_message.reply_document(
                    document=file,
                    filename=os.path.basename(backup_path),
                    caption="NEAI ASTRA — резервная копия"
                )

        except Exception:

            logging.exception(
                "ASTRA BACKUP SEND ERROR"
            )


# ============================================================
# KNOWLEDGE EVOLUTION COMMAND
# ============================================================

async def astra_evolve_command(update, context):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    if not await astra_require_admin(update):
        return

    query = " ".join(context.args).strip()

    status = await update.effective_message.reply_text(
        "Запускаю цикл развития базы знаний..."
    )

    try:

        if query:

            await ASTRA_SOURCES.search(
                query,
                limit=30
            )

        result = await ASTRA_EVOLUTION.run_cycle(
            query=query or None
        )

        output = json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
            default=str
        )

        await status.edit_text(
            "<b>ASTRA KNOWLEDGE EVOLUTION</b>\n\n"
            + html.escape(output[:3500]),
            parse_mode=ParseMode.HTML
        )

    except Exception:

        logging.exception(
            "ASTRA EVOLUTION ERROR"
        )

        await status.edit_text(
            "Ошибка цикла развития знаний."
        )


# ============================================================
# DATASET COMMAND
# ============================================================

async def astra_dataset_command(update, context):

    if not astra_user_allowed(update):
        await update.effective_message.reply_text(
            "Ваш доступ заблокирован."
        )
        return

    if not await astra_require_admin(update):
        return

    status = await update.effective_message.reply_text(
        "Формирую набор данных ASTRA..."
    )

    try:

        result = await ASTRA_DATASET_BUILDER.build_from_sources(
            limit=100
        )

        output = json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
            default=str
        )

        await status.edit_text(
            "<b>ASTRA DATASET BUILDER</b>\n\n"
            + html.escape(output[:3500]),
            parse_mode=ParseMode.HTML
        )

    except Exception:

        logging.exception(
            "ASTRA DATASET ERROR"
        )

        await status.edit_text(
            "Ошибка формирования датасета."
        )


# ============================================================
# CALLBACKS
# ============================================================

async def astra_callback(update, context):

    query = update.callback_query

    await query.answer()

    user_id = int(query.from_user.id)

    if not ASTRA_SECURITY.check_user(user_id):

        await query.edit_message_text(
            "Ваш доступ заблокирован."
        )
        return

    if query.data == "astra_help":

        await query.edit_message_text(
            "Отправьте свой вопрос сообщением или "
            "используйте команду /ask."
        )

    elif query.data == "astra_stats":

        await query.edit_message_text(
            "Для просмотра статистики используйте /stats."
        )

    elif query.data == "astra_research":

        await query.edit_message_text(
            "Напишите вопрос, который нужно исследовать."
        )


# ============================================================
# ERROR HANDLER
# ============================================================

async def astra_error_handler(update, context):

    error = context.error

    logging.error(
        "ASTRA TELEGRAM ERROR: %s",
        error,
        exc_info=(
            type(error),
            error,
            error.__traceback__
        ) if error else None
    )

    ASTRA_HEALTH.error(
        "telegram",
        str(error)
    )


# ============================================================
# STARTUP INITIALIZATION
# ============================================================

async def astra_post_init(application):

    logging.info(
        "ASTRA 8.1 STARTUP INITIALIZATION"
    )

    await ASTRA_CORE.initialize()

    await astra_initialize_databases()

    await astra_initialize_block_storage()

    await astra_initialize_sources()

    await ASTRA_KNOWLEDGE_HUB.initialize()

    await ASTRA_TRUTH_ENGINE.initialize()

    await ASTRA_MULTI_AGENT.initialize()

    await ASTRA_EVOLUTION.initialize()

    await ASTRA_DATASET_BUILDER.initialize()

    await astra_initialize_security()

    await ASTRA_DIAGNOSTICS.run()

    logging.info(
        "ASTRA 8.1 ALL MODULES INITIALIZED"
    )


# ============================================================
# SHUTDOWN
# ============================================================

async def astra_post_shutdown(application):

    try:
        await ASTRA_SOURCES.close()
    except Exception:
        logging.exception(
            "ASTRA SOURCE CLIENT SHUTDOWN ERROR"
        )

    logging.info(
        "ASTRA 8.1 SHUTDOWN COMPLETE"
    )


# ============================================================
# APPLICATION BUILDER
# ============================================================

def astra_build_application():

    Config.create_directories()
    Config.validate()

    application = (
        Application.builder()
        .token(Config.BOT_TOKEN)
        .post_init(astra_post_init)
        .post_shutdown(astra_post_shutdown)
        .build()
    )

    application.add_handler(
        CommandHandler("start", astra_start)
    )

    application.add_handler(
        CommandHandler("help", astra_help)
    )

    application.add_handler(
        CommandHandler("ask", astra_ask)
    )

    application.add_handler(
        CommandHandler("sources", astra_sources_command)
    )

    application.add_handler(
        CommandHandler("stats", astra_stats)
    )

    application.add_handler(
        CommandHandler("id", astra_id_command)
    )

    application.add_handler(
        CommandHandler("admin", astra_admin_command)
    )

    application.add_handler(
        CommandHandler("block", astra_block_command)
    )

    application.add_handler(
        CommandHandler("unblock", astra_unblock_command)
    )

    application.add_handler(
        CommandHandler(
            "diagnostics",
            astra_diagnostics_command
        )
    )

    application.add_handler(
        CommandHandler(
            "backup",
            astra_backup_command
        )
    )

    application.add_handler(
        CommandHandler(
            "evolve",
            astra_evolve_command
        )
    )

    application.add_handler(
        CommandHandler(
            "dataset",
            astra_dataset_command
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            astra_callback,
            pattern="^astra_"
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            astra_handle_message
        )
    )

    application.add_error_handler(
        astra_error_handler
    )

    return application


# ============================================================
# MAIN ENTRY POINT
# ============================================================

def main():

    print("=" * 60)
    print(f"{ASTRA_NAME} {ASTRA_VERSION}")
    print("ASTRA ULTRA MAX STARTING")
    print("=" * 60)

    try:

        application = astra_build_application()

        application.run_polling(
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=True
        )

    except KeyboardInterrupt:

        logging.info(
            "ASTRA STOPPED BY USER"
        )

    except Exception as error:

        logging.exception(
            "ASTRA FATAL STARTUP ERROR"
        )

        print(
            "ASTRA STARTUP ERROR:",
            str(error)
        )

        raise


# ============================================================
# FINAL ENTRY
# ============================================================

if __name__ == "__main__":
    main()

# ============================================================
# END OF NEAI ASTRA 8.1 ULTRA MAX
# ============================================================
