
# ============================================================
# NEAI ASTRA 8.0 ULTRA MAX
# PART 1/10 — CORE FOUNDATION
# Autonomous Architecture
# Python 3.10+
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

from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Optional
from collections import Counter


# ============================================================
# 1. VERSION
# ============================================================

ASTRA_NAME = "NEAI ASTRA"
ASTRA_VERSION = "8.0 ULTRA MAX"
ASTRA_BUILD = "8001"

ASTRA_AUTHOR = "ASTRA PROJECT"

ASTRA_DESCRIPTION = (
    "Autonomous scientific research and knowledge system"
)


# ============================================================
# 2. CONFIGURATION
# ============================================================

class Config:

    # Telegram connection
    BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

    # Administrator IDs
    ADMIN_IDS_RAW = os.getenv("ADMIN_IDS", "")

    # Storage
    DATA_DIR = Path(
        os.getenv("ASTRA_DATA_DIR", "astra_data")
    )

    DATABASE_DIR = DATA_DIR / "databases"
    ARCHIVE_DIR = DATA_DIR / "archive"
    BACKUP_DIR = DATA_DIR / "backups"
    EXPORT_DIR = DATA_DIR / "exports"
    LOG_DIR = DATA_DIR / "logs"
    CACHE_DIR = DATA_DIR / "cache"

    # Database files
    MAIN_DB = DATABASE_DIR / "astra_main.db"
    EVIDENCE_DB = DATABASE_DIR / "astra_evidence.db"
    GENESIS_DB = DATABASE_DIR / "astra_genesis.db"
    MEMORY_DB = DATABASE_DIR / "astra_memory.db"
    DATASET_DB = DATABASE_DIR / "astra_datasets.db"

    # Scientific research
    SOURCE_TARGET = 4000
    KNOWLEDGE_TARGET = 2500

    MAX_SOURCE_RESULTS = 100
    DEFAULT_SOURCE_RESULTS = 20

    # Knowledge system
    MAX_KNOWLEDGE_LENGTH = 30000
    MAX_SEARCH_RESULTS = 50

    # Runtime
    REQUEST_TIMEOUT = 35
    MAX_MESSAGE_LENGTH = 4000
    MAX_HISTORY = 15

    # Security
    MAX_QUERY_LENGTH = 5000
    MAX_JSON_SIZE = 2_000_000

    # Agents
    AGENT_COUNT = 6

    # External AI providers are disabled
    EXTERNAL_AI_ENABLED = False

    # Open scientific catalogs
    OPENALEX_ENABLED = True
    CROSSREF_ENABLED = True
    ARXIV_ENABLED = True
    PUBMED_ENABLED = True
    DATACITE_ENABLED = True
    OPENAIRE_ENABLED = True

    @classmethod
    def create_directories(cls):

        directories = [
            cls.DATA_DIR,
            cls.DATABASE_DIR,
            cls.ARCHIVE_DIR,
            cls.BACKUP_DIR,
            cls.EXPORT_DIR,
            cls.LOG_DIR,
            cls.CACHE_DIR,
        ]

        for directory in directories:
            directory.mkdir(
                parents=True,
                exist_ok=True
            )

    @classmethod
    def get_admin_ids(cls):

        result = set()

        for value in cls.ADMIN_IDS_RAW.split(","):

            value = value.strip()

            if not value:
                continue

            try:
                result.add(int(value))
            except ValueError:
                continue

        return result

    @classmethod
    def validate(cls):

        cls.create_directories()

        # Only Telegram token is mandatory.
        # External AI API keys are not required.

        if not cls.BOT_TOKEN:

            raise RuntimeError(
                "BOT_TOKEN is missing. "
                "Create a Telegram bot using @BotFather "
                "and add BOT_TOKEN to environment variables."
            )

        if len(cls.BOT_TOKEN) < 20:

            raise RuntimeError(
                "BOT_TOKEN appears to be invalid."
            )

        return True


# ============================================================
# 3. LOGGING
# ============================================================

def astra_setup_logging():

    Config.create_directories()

    log_file = Config.LOG_DIR / "astra.log"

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
                log_file,
                encoding="utf-8"
            )
        ],
        force=True
    )

    logging.getLogger("aiohttp").setLevel(
        logging.WARNING
    )

    logging.getLogger("aiogram").setLevel(
        logging.WARNING
    )


astra_setup_logging()

logger = logging.getLogger("ASTRA")


# ============================================================
# 4. TIME ENGINE
# ============================================================

def astra_now():

    return datetime.now(
        timezone.utc
    ).isoformat(timespec="seconds")


def astra_timestamp():

    return int(time.time())


def astra_parse_datetime(value):

    if not value:
        return None

    try:

        parsed = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            parsed = parsed.replace(
                tzinfo=timezone.utc
            )

        return parsed

    except (ValueError, TypeError):
        return None


# ============================================================
# 5. TEXT NORMALIZATION ENGINE
# ============================================================

def astra_normalize_text(value):

    if value is None:
        return ""

    text = str(value)

    text = unicodedata.normalize(
        "NFKC",
        text
    )

    text = text.lower()

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


def astra_clean_text(value, max_length=None):

    if value is None:
        return ""

    text = str(value)

    text = re.sub(
        r"[\x00-\x08\x0b\x0c\x0e-\x1f]",
        "",
        text
    )

    text = text.strip()

    if max_length is not None:

        text = text[:max_length]

    return text


def astra_extract_keywords(text):

    text = astra_normalize_text(text)

    words = re.findall(
        r"[a-zа-яё0-9]{2,}",
        text,
        flags=re.IGNORECASE
    )

    stopwords = {
        "это", "как", "что", "для",
        "или", "при", "над", "под",
        "the", "and", "for", "with",
        "from", "that", "this", "are",
        "was", "were", "into", "about"
    }

    return list(dict.fromkeys(
        word for word in words
        if word not in stopwords
    ))


# ============================================================
# 6. HASH AND ID ENGINE
# ============================================================

def astra_hash(value):

    if not isinstance(value, str):

        value = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            default=str
        )

    normalized = astra_normalize_text(value)

    return hashlib.sha256(
        normalized.encode("utf-8")
    ).hexdigest()


def astra_generate_id(prefix="ASTRA"):

    unique = uuid.uuid4().hex[:16].upper()

    return f"{prefix}-{unique}"


def astra_source_id(source):

    normalized = astra_normalize_text(
        source
    )

    return "SRC-" + astra_hash(
        normalized
    )[:20].upper()


def astra_knowledge_id(content):

    return "KNW-" + astra_hash(
        content
    )[:20].upper()


# ============================================================
# 7. JSON ENGINE
# ============================================================

def astra_safe_json(value, fallback=None):

    if fallback is None:
        fallback = {}

    if value is None:
        return fallback

    try:

        if isinstance(value, (dict, list)):
            return value

        if isinstance(value, bytes):
            value = value.decode(
                "utf-8",
                errors="replace"
            )

        if len(str(value)) > Config.MAX_JSON_SIZE:
            return fallback

        return json.loads(value)

    except (
        json.JSONDecodeError,
        TypeError,
        ValueError,
        UnicodeError
    ):

        return fallback


def astra_json_dumps(value):

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        default=str
    )


# ============================================================
# 8. OUTPUT SAFETY
# ============================================================

def astra_escape_html(value):

    return html.escape(
        str(value),
        quote=True
    )


def astra_clip(value, limit=4000):

    text = str(value or "")

    if len(text) <= limit:
        return text

    return text[:limit - 30] + "\n\n[TEXT TRUNCATED]"


def astra_safe_filename(value):

    value = astra_normalize_text(value)

    value = re.sub(
        r"[^a-z0-9а-яё_-]+",
        "_",
        value
    )

    value = value.strip("_")

    return value[:100] or "astra_file"


def astra_validate_query(query):

    query = astra_clean_text(
        query,
        Config.MAX_QUERY_LENGTH
    )

    if not query:
        return None

    if len(query) < 2:
        return None

    return query


# ============================================================
# 9. ADMIN AND ACCESS CONTROL
# ============================================================

def astra_is_admin(user_id):

    if user_id is None:
        return False

    try:

        return int(user_id) in (
            Config.get_admin_ids()
        )

    except (TypeError, ValueError):
        return False


def astra_user_id(user):

    if user is None:
        return None

    try:
        return int(user.id)
    except (AttributeError, TypeError, ValueError):
        return None


# ============================================================
# 10. SYSTEM HEALTH
# ============================================================

class AstraHealthMonitor:

    def __init__(self):

        self.started_at = time.time()

        self.errors = 0

        self.warnings = 0

        self.events = 0

        self.last_error = None

    def record_event(self):

        self.events += 1

    def record_warning(self, message):

        self.warnings += 1

        logger.warning(
            "ASTRA WARNING: %s",
            message
        )

    def record_error(self, message):

        self.errors += 1

        self.last_error = str(message)

        logger.error(
            "ASTRA ERROR: %s",
            message
        )

    def status(self):

        uptime = int(
            time.time() - self.started_at
        )

        return {
            "version": ASTRA_VERSION,
            "build": ASTRA_BUILD,
            "status": "operational",
            "uptime_seconds": uptime,
            "events": self.events,
            "warnings": self.warnings,
            "errors": self.errors,
            "last_error": self.last_error,
            "external_ai": False
        }


ASTRA_HEALTH = AstraHealthMonitor()


# ============================================================
# 11. CENTRAL CORE
# ============================================================

class AstraCore:

    def __init__(self):

        self.name = ASTRA_NAME

        self.version = ASTRA_VERSION

        self.initialized = False

        self.started_at = None

        self.modules = {}

        self.lock = asyncio.Lock()

    async def initialize(self):

        async with self.lock:

            if self.initialized:
                return True

            logger.info(
                "Initializing %s %s",
                self.name,
                self.version
            )

            Config.create_directories()

            self.started_at = astra_now()

            self.modules = {
                "core": True,
                "database": False,
                "research": False,
                "knowledge": False,
                "truth_engine": False,
                "agents": False,
                "evolution": False,
                "telegram": False
            }

            self.initialized = True

            ASTRA_HEALTH.record_event()

            logger.info(
                "ASTRA CORE initialized"
            )

            return True

    def register_module(self, name, metadata=None):

        if name not in self.modules:
            self.modules[name] = True
        else:
            self.modules[name] = True

        logger.info(
            "Module registered: %s",
            name
        )

    def module_status(self):

        return dict(self.modules)

    def status(self):

        return {
            "name": self.name,
            "version": self.version,
            "build": ASTRA_BUILD,
            "initialized": self.initialized,
            "started_at": self.started_at,
            "modules": self.module_status(),
            "health": ASTRA_HEALTH.status()
        }


ASTRA_CORE = AstraCore()


# ============================================================
# 12. OFFLINE MODE INFORMATION
# ============================================================

def astra_runtime_mode():

    return {
        "mode": "AUTONOMOUS",
        "external_ai": False,
        "deepseek": False,
        "openai": False,
        "api_keys_required": False,
        "telegram_token_required": True,
        "scientific_internet_required": True
    }


# ============================================================
# 13. CORE SELF TEST
# ============================================================

async def astra_core_self_test():

    results = {}

    try:

        results["directories"] = (
            Config.create_directories() is None
        )

    except Exception as exc:

        results["directories"] = False

        ASTRA_HEALTH.record_error(
            str(exc)
        )

    try:

        test_hash = astra_hash(
            "ASTRA CORE TEST"
        )

        results["hash_engine"] = (
            len(test_hash) == 64
        )

    except Exception:

        results["hash_engine"] = False

    try:

        test_json = astra_safe_json(
            '{"astra": true}'
        )

        results["json_engine"] = (
            test_json.get("astra") is True
        )

    except Exception:

        results["json_engine"] = False

    try:

        results["text_engine"] = (
            astra_normalize_text(
                "  ASTRA   CORE  "
            ) == "astra core"
        )

    except Exception:

        results["text_engine"] = False

    results["overall"] = all(
        results.values()
    )

    return results


# ============================================================
# PART 1/10 COMPLETE
# ============================================================

logger.info(
    "NEAI ASTRA 8.0 CORE FOUNDATION LOADED"
)

# ============================================================
# NEAI ASTRA 8.0 ULTRA MAX
# PART 2/10 — DATABASE SYSTEM
# ============================================================

import threading
from contextlib import contextmanager


# ============================================================
# 1. DATABASE CONFIGURATION
# ============================================================

ASTRA_DATABASE_CONFIG = {
    "main": Config.MAIN_DB,
    "evidence": Config.EVIDENCE_DB,
    "genesis": Config.GENESIS_DB,
    "memory": Config.MEMORY_DB,
    "datasets": Config.DATASET_DB,
}


# ============================================================
# 2. DATABASE MANAGER
# ============================================================

class AstraDatabase:

    def __init__(self, name, path):

        self.name = name
        self.path = Path(path)

        self.lock = threading.RLock()

        self.initialized = False

        self.query_count = 0

        self.error_count = 0

    def connect(self):

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        connection = sqlite3.connect(
            str(self.path),
            timeout=30,
            check_same_thread=False
        )

        connection.row_factory = sqlite3.Row

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        connection.execute(
            "PRAGMA busy_timeout = 30000"
        )

        return connection

    @contextmanager
    def transaction(self):

        with self.lock:

            connection = self.connect()

            try:

                connection.execute(
                    "BEGIN IMMEDIATE"
                )

                yield connection

                connection.commit()

            except Exception:

                connection.rollback()

                self.error_count += 1

                logger.exception(
                    "Database transaction failed: %s",
                    self.name
                )

                raise

            finally:

                connection.close()

    async def execute(
        self,
        query,
        parameters=()
    ):

        def operation():

            with self.transaction() as connection:

                cursor = connection.execute(
                    query,
                    parameters
                )

                return {
                    "lastrowid": cursor.lastrowid,
                    "rowcount": cursor.rowcount
                }

        result = await asyncio.to_thread(
            operation
        )

        self.query_count += 1

        return result

    async def executemany(
        self,
        query,
        parameters
    ):

        def operation():

            with self.transaction() as connection:

                cursor = connection.executemany(
                    query,
                    parameters
                )

                return cursor.rowcount

        result = await asyncio.to_thread(
            operation
        )

        self.query_count += 1

        return result

    async def fetch_all(
        self,
        query,
        parameters=()
    ):

        def operation():

            with self.lock:

                with self.connect() as connection:

                    cursor = connection.execute(
                        query,
                        parameters
                    )

                    return [
                        dict(row)
                        for row in cursor.fetchall()
                    ]

        result = await asyncio.to_thread(
            operation
        )

        self.query_count += 1

        return result

    async def fetch_one(
        self,
        query,
        parameters=()
    ):

        rows = await self.fetch_all(
            query,
            parameters
        )

        return rows[0] if rows else None

    async def count(self, table):

        allowed = {
            "metadata",
            "knowledge",
            "sources",
            "claims",
            "genesis_knowledge",
            "relationships",
            "conversations",
            "memory_records",
            "datasets",
            "dataset_records"
        }

        if table not in allowed:

            raise ValueError(
                "Invalid database table"
            )

        row = await self.fetch_one(
            f"SELECT COUNT(*) AS total FROM {table}"
        )

        return int(row["total"]) if row else 0

    async def initialize(self):

        raise NotImplementedError(
            "Database schema must be initialized by subclass"
        )

    def status(self):

        return {
            "name": self.name,
            "path": str(self.path),
            "initialized": self.initialized,
            "queries": self.query_count,
            "errors": self.error_count
        }


# ============================================================
# 3. MAIN DATABASE
# ============================================================

class AstraMainDatabase(AstraDatabase):

    async def initialize(self):

        schema = [

            """
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TEXT NOT NULL
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS knowledge (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                content_hash TEXT NOT NULL UNIQUE,
                category TEXT DEFAULT 'general',
                keywords TEXT DEFAULT '[]',
                source_id TEXT,
                confidence REAL DEFAULT 0.5,
                verification_status TEXT DEFAULT 'unverified',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS knowledge_tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                knowledge_id TEXT NOT NULL,
                tag TEXT NOT NULL,
                UNIQUE(knowledge_id, tag),
                FOREIGN KEY(knowledge_id)
                    REFERENCES knowledge(id)
                    ON DELETE CASCADE
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS knowledge_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_knowledge_id TEXT NOT NULL,
                target_knowledge_id TEXT NOT NULL,
                relation TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(
                    source_knowledge_id,
                    target_knowledge_id,
                    relation
                )
            )
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_knowledge_hash
            ON knowledge(content_hash)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_knowledge_category
            ON knowledge(category)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_knowledge_confidence
            ON knowledge(confidence)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_knowledge_updated
            ON knowledge(updated_at)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_conversations_user
            ON conversations(user_id, created_at)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_knowledge_tags_tag
            ON knowledge_tags(tag)
            """
        ]

        for statement in schema:

            await self.execute(statement)

        self.initialized = True


# ============================================================
# 4. EVIDENCE DATABASE
# ============================================================

class AstraEvidenceDatabase(AstraDatabase):

    async def initialize(self):

        schema = [

            """
            CREATE TABLE IF NOT EXISTS sources (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                authors TEXT DEFAULT '[]',
                publication_date TEXT,
                doi TEXT,
                url TEXT,
                publisher TEXT,
                abstract TEXT,
                provider TEXT,
                source_type TEXT DEFAULT 'scientific',
                metadata_score REAL DEFAULT 0,
                reliability_score REAL DEFAULT 0,
                content_hash TEXT NOT NULL UNIQUE,
                retrieved_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS claims (
                id TEXT PRIMARY KEY,
                claim TEXT NOT NULL,
                confidence REAL DEFAULT 0,
                verification_status TEXT DEFAULT 'unverified',
                evidence_count INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS source_claims (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                claim_id TEXT NOT NULL,
                relationship TEXT DEFAULT 'supports',
                created_at TEXT NOT NULL,
                UNIQUE(source_id, claim_id, relationship),
                FOREIGN KEY(source_id)
                    REFERENCES sources(id)
                    ON DELETE CASCADE,
                FOREIGN KEY(claim_id)
                    REFERENCES claims(id)
                    ON DELETE CASCADE
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS source_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                check_type TEXT NOT NULL,
                result TEXT NOT NULL,
                details TEXT DEFAULT '',
                checked_at TEXT NOT NULL,
                FOREIGN KEY(source_id)
                    REFERENCES sources(id)
                    ON DELETE CASCADE
            )
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_sources_doi
            ON sources(doi)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_sources_provider
            ON sources(provider)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_sources_hash
            ON sources(content_hash)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_claims_status
            ON claims(verification_status)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_source_claims_claim
            ON source_claims(claim_id)
            """
        ]

        for statement in schema:

            await self.execute(statement)

        self.initialized = True


# ============================================================
# 5. GENESIS DATABASE
# ============================================================

class AstraGenesisDatabase(AstraDatabase):

    async def initialize(self):

        schema = [

            """
            CREATE TABLE IF NOT EXISTS genesis_knowledge (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                content_hash TEXT NOT NULL UNIQUE,
                category TEXT DEFAULT 'general',
                provenance TEXT DEFAULT '{}',
                confidence REAL DEFAULT 0.5,
                verification_status TEXT DEFAULT 'unverified',
                freshness_status TEXT DEFAULT 'current',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS relationships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                relation TEXT NOT NULL,
                weight REAL DEFAULT 1.0,
                created_at TEXT NOT NULL,
                UNIQUE(source_id, target_id, relation)
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS evolution_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operation TEXT NOT NULL,
                record_id TEXT,
                details TEXT DEFAULT '{}',
                created_at TEXT NOT NULL
            )
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_genesis_hash
            ON genesis_knowledge(content_hash)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_genesis_category
            ON genesis_knowledge(category)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_genesis_freshness
            ON genesis_knowledge(freshness_status)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_relationship_source
            ON relationships(source_id)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_relationship_target
            ON relationships(target_id)
            """
        ]

        for statement in schema:

            await self.execute(statement)

        self.initialized = True


# ============================================================
# 6. MEMORY DATABASE
# ============================================================

class AstraMemoryDatabase(AstraDatabase):

    async def initialize(self):

        schema = [

            """
            CREATE TABLE IF NOT EXISTS memory_records (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                memory_type TEXT DEFAULT 'conversation',
                content TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                importance REAL DEFAULT 0.5,
                metadata TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS memory_sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT DEFAULT '',
                started_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS memory_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_memory_user
            ON memory_records(user_id)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_memory_hash
            ON memory_records(content_hash)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_memory_importance
            ON memory_records(importance)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_memory_events_session
            ON memory_events(session_id)
            """
        ]

        for statement in schema:

            await self.execute(statement)

        self.initialized = True


# ============================================================
# 7. DATASET DATABASE
# ============================================================

class AstraDatasetDatabase(AstraDatabase):

    async def initialize(self):

        schema = [

            """
            CREATE TABLE IF NOT EXISTS datasets (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                dataset_type TEXT DEFAULT 'knowledge',
                record_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'created',
                metadata TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS dataset_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id TEXT NOT NULL,
                record_id TEXT NOT NULL,
                record_type TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(dataset_id, content_hash),
                FOREIGN KEY(dataset_id)
                    REFERENCES datasets(id)
                    ON DELETE CASCADE
            )
            """,

            """
            CREATE TABLE IF NOT EXISTS dataset_exports (
                id TEXT PRIMARY KEY,
                dataset_id TEXT NOT NULL,
                format TEXT NOT NULL,
                file_path TEXT,
                export_status TEXT DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_dataset_records_dataset
            ON dataset_records(dataset_id)
            """,

            """
            CREATE INDEX IF NOT EXISTS idx_dataset_records_hash
            ON dataset_records(content_hash)
            """
        ]

        for statement in schema:

            await self.execute(statement)

        self.initialized = True


# ============================================================
# 8. DATABASE REGISTRY
# ============================================================

ASTRA_DATABASES = {

    "main": AstraMainDatabase(
        "main",
        Config.MAIN_DB
    ),

    "evidence": AstraEvidenceDatabase(
        "evidence",
        Config.EVIDENCE_DB
    ),

    "genesis": AstraGenesisDatabase(
        "genesis",
        Config.GENESIS_DB
    ),

    "memory": AstraMemoryDatabase(
        "memory",
        Config.MEMORY_DB
    ),

    "datasets": AstraDatasetDatabase(
        "datasets",
        Config.DATASET_DB
    )
}


# ============================================================
# 9. INITIALIZATION
# ============================================================

async def astra_initialize_databases():

    logger.info(
        "Initializing ASTRA DATABASE SYSTEM"
    )

    for name, database in ASTRA_DATABASES.items():

        try:

            await database.initialize()

            ASTRA_CORE.register_module(
                "database_" + name
            )

            logger.info(
                "Database initialized: %s",
                name
            )

        except Exception as exc:

            ASTRA_HEALTH.record_error(
                f"Database {name}: {exc}"
            )

            raise

    return True


# ============================================================
# 10. DATABASE STATISTICS
# ============================================================

async def astra_database_statistics():

    statistics = {}

    for name, database in ASTRA_DATABASES.items():

        tables = {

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
                "relationships"
            ],

            "memory": [
                "memory_records",
                "memory_sessions"
            ],

            "datasets": [
                "datasets",
                "dataset_records"
            ]

        }.get(name, [])

        table_stats = {}

        for table in tables:

            table_stats[table] = (
                await database.count(table)
            )

        statistics[name] = {
            "tables": table_stats,
            "database": database.status()
        }

    return statistics


# ============================================================
# 11. CROSS-DATABASE DUPLICATE CHECK
# ============================================================

async def astra_find_duplicate_hash(content_hash):

    locations = []

    checks = [
        ("main", "knowledge"),
        ("evidence", "sources"),
        ("genesis", "genesis_knowledge")
    ]

    for database_name, table in checks:

        database = ASTRA_DATABASES[
            database_name
        ]

        row = await database.fetch_one(
            f"""
            SELECT id
            FROM {table}
            WHERE content_hash = ?
            LIMIT 1
            """,
            (content_hash,)
        )

        if row:

            locations.append({
                "database": database_name,
                "table": table,
                "id": row["id"]
            })

    return locations


# ============================================================
# 12. DATABASE HEALTH CHECK
# ============================================================

async def astra_database_health():

    result = {}

    for name, database in ASTRA_DATABASES.items():

        try:

            row = await database.fetch_one(
                "PRAGMA quick_check"
            )

            result[name] = {
                "healthy": bool(
                    row and list(row.values())[0] == "ok"
                ),
                "details": row
            }

        except Exception as exc:

            result[name] = {
                "healthy": False,
                "error": str(exc)
            }

    result["overall"] = all(
        item.get("healthy", False)
        for item in result.values()
    )

    return result


# ============================================================
# 13. DATABASE SUMMARY
# ============================================================

async def astra_database_summary():

    statistics = await astra_database_statistics()

    total = 0

    for database_data in statistics.values():

        for count in database_data["tables"].values():

            total += count

    return {
        "database_count": len(ASTRA_DATABASES),
        "record_count": total,
        "statistics": statistics,
        "health": await astra_database_health()
    }


# ============================================================
# PART 2/10 COMPLETE
# ============================================================

logger.info(
    "ASTRA DATABASE SYSTEM 8.0 LOADED"
)

# ============================================================
# NEAI ASTRA 8.0 ULTRA MAX
# PART 3/10 — SCIENTIFIC SOURCES ENGINE
# ============================================================

import aiohttp
import xml.etree.ElementTree as ET
from urllib.parse import quote


# ============================================================
# 1. RESEARCH CONFIGURATION
# ============================================================

class AstraResearchConfig:

    OPENALEX_URL = "https://api.openalex.org/works"

    CROSSREF_URL = "https://api.crossref.org/works"

    EUROPE_PMC_URL = (
        "https://www.ebi.ac.uk/europepmc/webservices/rest"
    )

    ARXIV_URL = "https://export.arxiv.org/api/query"

    DATACITE_URL = "https://api.datacite.org/dois"

    PUBMED_URL = (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
    )

    TIMEOUT = 35

    DEFAULT_LIMIT = 20

    MAX_LIMIT = 100

    USER_AGENT = (
        "NEAI-ASTRA/8.0 "
        "(autonomous scientific research system)"
    )


# ============================================================
# 2. SOURCE NORMALIZER
# ============================================================

class AstraSourceNormalizer:

    @staticmethod
    def normalize_title(title):

        title = astra_normalize_text(title)

        title = re.sub(
            r"[^\w\s]",
            " ",
            title
        )

        title = re.sub(
            r"\s+",
            " ",
            title
        )

        return title.strip()

    @staticmethod
    def normalize_doi(doi):

        if not doi:
            return ""

        doi = str(doi).strip()

        doi = re.sub(
            r"^https?://(dx\.)?doi\.org/",
            "",
            doi,
            flags=re.IGNORECASE
        )

        doi = doi.strip().lower()

        if not re.match(
            r"^10\.\d{4,9}/\S+$",
            doi
        ):
            return ""

        return doi

    @staticmethod
    def normalize_authors(authors):

        result = []

        for author in authors or []:

            if isinstance(author, str):

                name = author

            elif isinstance(author, dict):

                name = (
                    author.get("name")
                    or author.get("display_name")
                    or author.get("family")
                    or ""
                )

            else:
                continue

            name = astra_clean_text(
                name,
                200
            )

            if name and name not in result:

                result.append(name)

        return result[:100]

    @staticmethod
    def abstract_from_inverted_index(index):

        if not isinstance(index, dict):
            return ""

        positions = {}

        for word, offsets in index.items():

            for offset in offsets:

                try:

                    offset = int(offset)

                    positions[offset] = word

                except (ValueError, TypeError):
                    continue

        if not positions:
            return ""

        return " ".join(
            positions[position]
            for position in sorted(positions)
        )[:15000]

    @staticmethod
    def source_hash(source):

        doi = AstraSourceNormalizer.normalize_doi(
            source.get("doi")
        )

        if doi:

            identity = "doi:" + doi

        else:

            title = (
                AstraSourceNormalizer.normalize_title(
                    source.get("title", "")
                )
            )

            year = str(
                source.get("publication_date", "")
            )[:4]

            identity = f"title:{title}|year:{year}"

        return astra_hash(identity)

    @staticmethod
    def normalize(source):

        title = astra_clean_text(
            source.get("title"),
            1000
        )

        doi = AstraSourceNormalizer.normalize_doi(
            source.get("doi")
        )

        authors = AstraSourceNormalizer.normalize_authors(
            source.get("authors")
        )

        abstract = astra_clean_text(
            source.get("abstract"),
            15000
        )

        publication_date = astra_clean_text(
            source.get("publication_date"),
            50
        )

        url = astra_clean_text(
            source.get("url"),
            2000
        )

        publisher = astra_clean_text(
            source.get("publisher"),
            500
        )

        provider = astra_clean_text(
            source.get("provider"),
            100
        )

        if not title:
            return None

        if not url and doi:

            url = "https://doi.org/" + doi

        result = {
            "id": astra_generate_id("SRC"),
            "title": title,
            "authors": authors,
            "publication_date": publication_date,
            "doi": doi,
            "url": url,
            "publisher": publisher,
            "abstract": abstract,
            "provider": provider,
            "source_type": source.get(
                "source_type",
                "scientific"
            )
        }

        result["content_hash"] = (
            AstraSourceNormalizer.source_hash(
                result
            )
        )

        # Completeness of bibliographic metadata.
        # This is NOT a scientific truth score.

        fields = [
            result["title"],
            bool(result["authors"]),
            bool(result["publication_date"]),
            bool(result["doi"]),
            bool(result["url"]),
            bool(result["abstract"]),
            bool(result["publisher"])
        ]

        result["metadata_score"] = (
            sum(bool(item) for item in fields)
            / len(fields)
        )

        result["reliability_score"] = 0.0

        return result


# ============================================================
# 3. SCIENTIFIC SOURCES ENGINE
# ============================================================

class AstraScientificSources:

    def __init__(self):

        self.session = None

        self.timeout = aiohttp.ClientTimeout(
            total=AstraResearchConfig.TIMEOUT
        )

        self.stats = {
            "requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "received": 0,
            "saved": 0,
            "duplicates": 0
        }

        self.provider_status = {}

    async def initialize(self):

        if (
            self.session is None
            or self.session.closed
        ):

            headers = {
                "User-Agent": (
                    AstraResearchConfig.USER_AGENT
                ),
                "Accept": "*/*"
            }

            self.session = aiohttp.ClientSession(
                timeout=self.timeout,
                headers=headers
            )

        logger.info(
            "Scientific Sources Engine initialized"
        )

        return True

    async def close(self):

        if self.session and not self.session.closed:

            await self.session.close()

        self.session = None

    async def request_json(
        self,
        url,
        params=None
    ):

        await self.initialize()

        self.stats["requests"] += 1

        try:

            async with self.session.get(
                url,
                params=params
            ) as response:

                if response.status != 200:

                    self.stats["failed_requests"] += 1

                    return None

                data = await response.json(
                    content_type=None
                )

                self.stats["successful_requests"] += 1

                return data

        except (
            aiohttp.ClientError,
            asyncio.TimeoutError,
            ValueError
        ) as exc:

            self.stats["failed_requests"] += 1

            logger.warning(
                "Scientific request failed: %s",
                exc
            )

            return None

    async def request_text(
        self,
        url,
        params=None
    ):

        await self.initialize()

        self.stats["requests"] += 1

        try:

            async with self.session.get(
                url,
                params=params
            ) as response:

                if response.status != 200:

                    self.stats["failed_requests"] += 1

                    return None

                data = await response.text()

                self.stats["successful_requests"] += 1

                return data

        except (
            aiohttp.ClientError,
            asyncio.TimeoutError
        ) as exc:

            self.stats["failed_requests"] += 1

            logger.warning(
                "Scientific text request failed: %s",
                exc
            )

            return None

    # ========================================================
    # 4. OPENALEX
    # ========================================================

    async def search_openalex(
        self,
        query,
        limit=20
    ):

        data = await self.request_json(
            AstraResearchConfig.OPENALEX_URL,
            params={
                "search": query,
                "per-page": limit,
                "sort": "relevance_score:desc"
            }
        )

        if not data:
            return []

        results = []

        for item in data.get("results", []):

            title = (
                item.get("title")
                or item.get("display_name")
                or ""
            )

            authors = []

            for authorship in item.get(
                "authorships",
                []
            ):

                author = authorship.get(
                    "author",
                    {}
                )

                name = author.get(
                    "display_name"
                )

                if name:
                    authors.append(name)

            primary_location = (
                item.get("primary_location") or {}
            )

            source_info = (
                primary_location.get("source") or {}
            )

            doi = item.get("doi")

            abstract = (
                AstraSourceNormalizer.abstract_from_inverted_index(
                    item.get("abstract_inverted_index")
                )
            )

            results.append({

                "title": title,

                "authors": authors,

                "publication_date": (
                    item.get("publication_date")
                    or ""
                ),

                "doi": doi,

                "url": (
                    item.get("doi")
                    or item.get("id")
                    or ""
                ),

                "publisher": (
                    source_info.get("display_name")
                    or ""
                ),

                "abstract": abstract,

                "provider": "OpenAlex"

            })

        self.provider_status["OpenAlex"] = True

        return results

    # ========================================================
    # 5. CROSSREF
    # ========================================================

    async def search_crossref(
        self,
        query,
        limit=20
    ):

        data = await self.request_json(
            AstraResearchConfig.CROSSREF_URL,
            params={
                "query.bibliographic": query,
                "rows": limit,
                "select": (
                    "DOI,title,author,published,"
                    "created,publisher,URL,abstract,"
                    "type,is-referenced-by-count"
                )
            }
        )

        if not data:
            return []

        items = (
            data.get("message", {})
            .get("items", [])
        )

        results = []

        for item in items:

            titles = item.get("title") or []

            title = (
                titles[0]
                if titles else ""
            )

            authors = []

            for author in item.get(
                "author",
                []
            ):

                name = " ".join(
                    filter(
                        None,
                        [
                            author.get("given"),
                            author.get("family")
                        ]
                    )
                )

                if name:
                    authors.append(name)

            published = (
                item.get("published")
                or item.get("created")
                or {}
            )

            date_parts = (
                published.get("date-parts")
                or [[]]
            )

            publication_date = ""

            if date_parts and date_parts[0]:

                publication_date = "-".join(
                    str(value)
                    for value in date_parts[0]
                )

            abstract = item.get(
                "abstract",
                ""
            )

            abstract = re.sub(
                r"<[^>]+>",
                " ",
                abstract
            )

            results.append({

                "title": title,

                "authors": authors,

                "publication_date": publication_date,

                "doi": item.get("DOI"),

                "url": item.get("URL", ""),

                "publisher": item.get(
                    "publisher",
                    ""
                ),

                "abstract": abstract,

                "provider": "Crossref"

            })

        self.provider_status["Crossref"] = True

        return results

    # ========================================================
    # 6. EUROPE PMC
    # ========================================================

    async def search_europepmc(
        self,
        query,
        limit=20
    ):

        url = (
            AstraResearchConfig.EUROPE_PMC_URL
            + "/search"
        )

        data = await self.request_json(
            url,
            params={
                "query": query,
                "format": "json",
                "pageSize": limit,
                "resultType": "core"
            }
        )

        if not data:
            return []

        results = []

        for item in data.get("resultList", {}).get(
            "result",
            []
        ):

            authors = []

            author_string = item.get(
                "authorString",
                ""
            )

            if author_string:

                authors = [
                    value.strip()
                    for value in author_string.split(",")
                    if value.strip()
                ]

            doi = item.get("doi")

            pmid = item.get("pmid")

            url = ""

            if doi:

                url = "https://doi.org/" + doi

            elif pmid:

                url = (
                    "https://pubmed.ncbi.nlm.nih.gov/"
                    + str(pmid)
                    + "/"
                )

            results.append({

                "title": item.get("title", ""),

                "authors": authors,

                "publication_date": (
                    item.get("firstPublicationDate")
                    or item.get("pubYear")
                    or ""
                ),

                "doi": doi,

                "url": url,

                "publisher": item.get(
                    "journalTitle",
                    ""
                ),

                "abstract": item.get(
                    "abstractText",
                    ""
                ),

                "provider": "Europe PMC"

            })

        self.provider_status["Europe PMC"] = True

        return results

    # ========================================================
    # 7. ARXIV
    # ========================================================

    async def search_arxiv(
        self,
        query,
        limit=20
    ):

        data = await self.request_text(
            AstraResearchConfig.ARXIV_URL,
            params={
                "search_query": "all:" + query,
                "start": 0,
                "max_results": limit,
                "sortBy": "relevance",
                "sortOrder": "descending"
            }
        )

        if not data:
            return []

        results = []

        try:

            root = ET.fromstring(data)

            namespace = {
                "atom": (
                    "http://www.w3.org/2005/Atom"
                )
            }

            for entry in root.findall(
                "atom:entry",
                namespace
            ):

                title = entry.findtext(
                    "atom:title",
                    default="",
                    namespaces=namespace
                )

                summary = entry.findtext(
                    "atom:summary",
                    default="",
                    namespaces=namespace
                )

                published = entry.findtext(
                    "atom:published",
                    default="",
                    namespaces=namespace
                )

                entry_url = entry.findtext(
                    "atom:id",
                    default="",
                    namespaces=namespace
                )

                authors = []

                for author in entry.findall(
                    "atom:author",
                    namespace
                ):

                    name = author.findtext(
                        "atom:name",
                        default="",
                        namespaces=namespace
                    )

                    if name:
                        authors.append(name)

                results.append({

                    "title": title,

                    "authors": authors,

                    "publication_date": published,

                    "doi": "",

                    "url": entry_url,

                    "publisher": "arXiv",

                    "abstract": summary,

                    "provider": "arXiv"

                })

            self.provider_status["arXiv"] = True

        except ET.ParseError:

            logger.warning(
                "arXiv XML parsing failed"
            )

        return results

    # ========================================================
    # 8. DATACITE
    # ========================================================

    async def search_datacite(
        self,
        query,
        limit=20
    ):

        data = await self.request_json(
            AstraResearchConfig.DATACITE_URL,
            params={
                "query": query,
                "page[size]": limit
            }
        )

        if not data:
            return []

        results = []

        for item in data.get("data", []):

            attributes = item.get(
                "attributes",
                {}
            )

            titles = attributes.get(
                "titles",
                []
            )

            title = (
                titles[0].get("title", "")
                if titles else ""
            )

            creators = []

            for creator in attributes.get(
                "creators",
                []
            ):

                name = creator.get(
                    "name",
                    ""
                )

                if name:
                    creators.append(name)

            dates = attributes.get(
                "publicationYear"
            )

            doi = attributes.get("doi")

            results.append({

                "title": title,

                "authors": creators,

                "publication_date": (
                    str(dates) if dates else ""
                ),

                "doi": doi,

                "url": (
                    "https://doi.org/" + doi
                    if doi else ""
                ),

                "publisher": attributes.get(
                    "publisher",
                    ""
                ),

                "abstract": "",

                "provider": "DataCite"

            })

        self.provider_status["DataCite"] = True

        return results

    # ========================================================
    # 9. PUBMED
    # ========================================================

    async def search_pubmed(
        self,
        query,
        limit=20
    ):

        search_data = await self.request_json(
            AstraResearchConfig.PUBMED_URL
            + "/esearch.fcgi",
            params={
                "db": "pubmed",
                "term": query,
                "retmax": limit,
                "retmode": "json"
            }
        )

        if not search_data:
            return []

        ids = (
            search_data.get("esearchresult", {})
            .get("idlist", [])
        )

        if not ids:
            return []

        xml_data = await self.request_text(
            AstraResearchConfig.PUBMED_URL
            + "/efetch.fcgi",
            params={
                "db": "pubmed",
                "id": ",".join(ids),
                "retmode": "xml"
            }
        )

        if not xml_data:
            return []

        results = []

        try:

            root = ET.fromstring(xml_data)

            for article in root.findall(
                ".//PubmedArticle"
            ):

                title_element = article.find(
                    ".//ArticleTitle"
                )

                title = (
                    "".join(title_element.itertext())
                    if title_element is not None
                    else ""
                )

                abstract_parts = []

                for element in article.findall(
                    ".//Abstract/AbstractText"
                ):

                    abstract_parts.append(
                        "".join(element.itertext())
                    )

                abstract = " ".join(
                    abstract_parts
                )

                authors = []

                for author in article.findall(
                    ".//Author"
                ):

                    fore = author.findtext(
                        "ForeName",
                        default=""
                    )

                    last = author.findtext(
                        "LastName",
                        default=""
                    )

                    name = " ".join(
                        filter(None, [fore, last])
                    )

                    if name:
                        authors.append(name)

                doi = ""

                for identifier in article.findall(
                    ".//ArticleId"
                ):

                    if identifier.get("IdType") == "doi":

                        doi = identifier.text or ""

                        break

                pmid = article.findtext(
                    ".//PMID",
                    default=""
                )

                publication_date = article.findtext(
                    ".//PubDate/Year",
                    default=""
                )

                if not publication_date:

                    publication_date = article.findtext(
                        ".//PubDate/MedlineDate",
                        default=""
                    )

                results.append({

                    "title": title,

                    "authors": authors,

                    "publication_date": publication_date,

                    "doi": doi,

                    "url": (
                        "https://pubmed.ncbi.nlm.nih.gov/"
                        + str(pmid)
                        + "/"
                    ),

                    "publisher": "PubMed",

                    "abstract": abstract,

                    "provider": "PubMed"

                })

            self.provider_status["PubMed"] = True

        except ET.ParseError:

            logger.warning(
                "PubMed XML parsing failed"
            )

        return results

    # ========================================================
    # 10. SAVE SOURCE
    # ========================================================

    async def save_source(self, raw_source):

        source = AstraSourceNormalizer.normalize(
            raw_source
        )

        if not source:
            return None

        database = ASTRA_DATABASES[
            "evidence"
        ]

        existing = await database.fetch_one(
            """
            SELECT id
            FROM sources
            WHERE content_hash = ?
               OR (
                    doi IS NOT NULL
                    AND doi != ''
                    AND doi = ?
               )
            LIMIT 1
            """,
            (
                source["content_hash"],
                source["doi"]
            )
        )

        if existing:

            self.stats["duplicates"] += 1

            return {
                "saved": False,
                "duplicate": True,
                "id": existing["id"]
            }

        now = astra_now()

        try:

            await database.execute(
                """
                INSERT INTO sources (
                    id,
                    title,
                    authors,
                    publication_date,
                    doi,
                    url,
                    publisher,
                    abstract,
                    provider,
                    source_type,
                    metadata_score,
                    reliability_score,
                    content_hash,
                    retrieved_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source["id"],
                    source["title"],
                    astra_json_dumps(
                        source["authors"]
                    ),
                    source["publication_date"],
                    source["doi"],
                    source["url"],
                    source["publisher"],
                    source["abstract"],
                    source["provider"],
                    source["source_type"],
                    source["metadata_score"],
                    0.0,
                    source["content_hash"],
                    now,
                    now
                )
            )

            self.stats["saved"] += 1

            return {
                "saved": True,
                "duplicate": False,
                "id": source["id"]
            }

        except sqlite3.IntegrityError:

            self.stats["duplicates"] += 1

            return {
                "saved": False,
                "duplicate": True
            }

    # ========================================================
    # 11. MULTI-SOURCE SEARCH
    # ========================================================

    async def search(
        self,
        query,
        limit=20,
        providers=None
    ):

        query = astra_validate_query(query)

        if not query:
            return []

        limit = max(
            1,
            min(
                int(limit),
                AstraResearchConfig.MAX_LIMIT
            )
        )

        if providers is None:

            providers = [
                "openalex",
                "crossref",
                "europepmc",
                "arxiv",
                "datacite",
                "pubmed"
            ]

        tasks = []

        provider_functions = {

            "openalex": self.search_openalex,

            "crossref": self.search_crossref,

            "europepmc": self.search_europepmc,

            "arxiv": self.search_arxiv,

            "datacite": self.search_datacite,

            "pubmed": self.search_pubmed

        }

        for provider in providers:

            function = provider_functions.get(
                provider.lower()
            )

            if function is None:
                continue

            tasks.append(
                function(
                    query,
                    limit
                )
            )

        if not tasks:
            return []

        responses = await asyncio.gather(
            *tasks,
            return_exceptions=True
        )

        collected = []

        for response in responses:

            if isinstance(response, Exception):

                logger.warning(
                    "Provider search error: %s",
                    response
                )

                continue

            if not response:
                continue

            collected.extend(response)

        self.stats["received"] += len(
            collected
        )

        # Deduplication within current search.

        unique = {}

        for item in collected:

            normalized = (
                AstraSourceNormalizer.normalize(
                    item
                )
            )

            if not normalized:
                continue

            key = (
                normalized["doi"]
                or normalized["content_hash"]
            )

            if key not in unique:

                unique[key] = normalized

            else:

                # Prefer record with richer metadata.

                previous = unique[key]

                if (
                    normalized["metadata_score"]
                    > previous["metadata_score"]
                ):

                    unique[key] = normalized

        results = list(unique.values())

        results.sort(
            key=lambda item: (
                item["metadata_score"],
                bool(item["abstract"]),
                bool(item["doi"])
            ),
            reverse=True
        )

        # Persist results.

        for source in results:

            await self.save_source(
                source
            )

        return results[:limit]

    # ========================================================
    # 12. SEARCH STORED SOURCES
    # ========================================================

    async def search_saved(
        self,
        query,
        limit=20
    ):

        query = astra_validate_query(query)

        if not query:
            return []

        words = astra_extract_keywords(
            query
        )

        if not words:
            return []

        conditions = []

        parameters = []

        for word in words[:10]:

            pattern = "%" + word + "%"

            conditions.append(
                "(title LIKE ? OR abstract LIKE ?)"
            )

            parameters.extend([
                pattern,
                pattern
            ])

        sql = (
            "SELECT * FROM sources WHERE "
            + " OR ".join(conditions)
            + " ORDER BY metadata_score DESC "
            + "LIMIT ?"
        )

        parameters.append(
            max(1, min(int(limit), 100))
        )

        return await ASTRA_DATABASES[
            "evidence"
        ].fetch_all(
            sql,
            tuple(parameters)
        )

    # ========================================================
    # 13. SOURCE STATISTICS
    # ========================================================

    async def statistics(self):

        total = await ASTRA_DATABASES[
            "evidence"
        ].count("sources")

        return {
            "total_sources": total,
            "target_sources": Config.SOURCE_TARGET,
            "remaining": max(
                0,
                Config.SOURCE_TARGET - total
            ),
            "collection_progress": round(
                total / Config.SOURCE_TARGET * 100,
                2
            ) if Config.SOURCE_TARGET else 0,
            "requests": self.stats["requests"],
            "successful_requests": (
                self.stats["successful_requests"]
            ),
            "failed_requests": (
                self.stats["failed_requests"]
            ),
            "received": self.stats["received"],
            "saved": self.stats["saved"],
            "duplicates": self.stats["duplicates"],
            "providers": dict(
                self.provider_status
            )
        }


# ============================================================
# 14. GLOBAL RESEARCH ENGINE
# ============================================================

ASTRA_SOURCES = AstraScientificSources()


# ============================================================
# 15. PUBLIC FUNCTIONS
# ============================================================

async def astra_scientific_search(
    query,
    limit=20
):

    return await ASTRA_SOURCES.search(
        query,
        limit
    )


async def astra_saved_sources(
    query,
    limit=20
):

    return await ASTRA_SOURCES.search_saved(
        query,
        limit
    )


async def astra_source_statistics():

    return await ASTRA_SOURCES.statistics()


# ============================================================
# 16. SOURCE REPORT
# ============================================================

def astra_format_source_report(
    query,
    sources
):

    lines = [

        "ASTRA SCIENTIFIC RESEARCH REPORT",

        "",

        "Query: " + astra_escape_html(query),

        "Results: " + str(len(sources)),

        ""
    ]

    for index, source in enumerate(
        sources,
        1
    ):

        lines.append(
            f"<b>{index}. "
            f"{astra_escape_html(source.get('title', ''))}"
            f"</b>"
        )

        authors = source.get(
            "authors",
            []
        )

        if authors:

            lines.append(
                "Authors: "
                + astra_escape_html(
                    ", ".join(authors[:8])
                )
            )

        if source.get("publication_date"):

            lines.append(
                "Date: "
                + astra_escape_html(
                    source["publication_date"]
                )
            )

        if source.get("doi"):

            doi = astra_escape_html(
                source["doi"]
            )

            lines.append(
                "DOI: "
                + doi
            )

        if source.get("url"):

            url = source["url"]

            if (
                url.startswith("https://")
                or url.startswith("http://")
            ):

                lines.append(
                    "URL: "
                    + astra_escape_html(url)
                )

        lines.append(
            "Provider: "
            + astra_escape_html(
                source.get("provider", "")
            )
        )

        lines.append(
            "Metadata completeness: "
            + str(
                round(
                    source.get(
                        "metadata_score",
                        0
                    ) * 100
                )
            )
            + "%"
        )

        lines.append("")

    lines.append(
        "Note: Metadata completeness is not "
        "a measure of scientific truth."
    )

    return "\n".join(lines)


# ============================================================
# PART 3/10 COMPLETE
# ============================================================

logger.info(
    "ASTRA SCIENTIFIC SOURCES 8.0 LOADED"
)

# ============================================================
# NEAI ASTRA 8.0 ULTRA MAX
# PART 4/10 — KNOWLEDGE INTELLIGENCE ENGINE
# ============================================================


# ============================================================
# 1. KNOWLEDGE CONFIGURATION
# ============================================================

class AstraKnowledgeConfig:

    MAX_CONTENT_LENGTH = 30000

    MAX_TITLE_LENGTH = 1000

    MAX_KEYWORDS = 100

    DEFAULT_CONFIDENCE = 0.5

    MAX_SEARCH_RESULTS = 50

    VERIFICATION_STATUSES = {
        "unverified",
        "partially_verified",
        "verified",
        "disputed",
        "rejected"
    }

    FRESHNESS_STATUSES = {
        "current",
        "possibly_stale",
        "stale",
        "archived"
    }


# ============================================================
# 2. KNOWLEDGE NORMALIZER
# ============================================================

class AstraKnowledgeNormalizer:

    @staticmethod
    def normalize_content(content):

        content = astra_clean_text(
            content,
            AstraKnowledgeConfig.MAX_CONTENT_LENGTH
        )

        content = astra_normalize_text(
            content
        )

        return content

    @staticmethod
    def normalize_title(title):

        title = astra_clean_text(
            title,
            AstraKnowledgeConfig.MAX_TITLE_LENGTH
        )

        return title.strip()

    @staticmethod
    def extract_keywords(content):

        keywords = astra_extract_keywords(
            content
        )

        return keywords[
            :AstraKnowledgeConfig.MAX_KEYWORDS
        ]

    @staticmethod
    def content_hash(content):

        normalized = (
            AstraKnowledgeNormalizer.normalize_content(
                content
            )
        )

        return astra_hash(normalized)

    @staticmethod
    def prepare_record(
        title,
        content,
        category="general"
    ):

        title = (
            AstraKnowledgeNormalizer.normalize_title(
                title
            )
        )

        content = (
            AstraKnowledgeNormalizer.normalize_content(
                content
            )
        )

        if not title or not content:
            return None

        return {
            "id": astra_knowledge_id(
                content
            ),
            "title": title,
            "content": content,
            "content_hash": astra_hash(content),
            "category": astra_safe_filename(
                category
            )[:80],
            "keywords": (
                AstraKnowledgeNormalizer.extract_keywords(
                    content
                )
            )
        }


# ============================================================
# 3. KNOWLEDGE CONFIDENCE ENGINE
# ============================================================

class AstraConfidenceEngine:

    @staticmethod
    def evaluate(
        content,
        source_count=0,
        verified=False,
        has_primary_source=False
    ):

        score = 0.0

        content = str(content or "")

        if len(content) >= 100:
            score += 0.15

        if len(content) >= 500:
            score += 0.10

        if source_count >= 1:
            score += 0.15

        if source_count >= 2:
            score += 0.15

        if source_count >= 3:
            score += 0.10

        if has_primary_source:
            score += 0.15

        if verified:
            score += 0.20

        return round(
            min(score, 1.0),
            4
        )

    @staticmethod
    def classify(score):

        score = float(score)

        if score >= 0.85:
            return "high"

        if score >= 0.60:
            return "moderate"

        if score >= 0.30:
            return "limited"

        return "low"


# ============================================================
# 4. KNOWLEDGE HUB
# ============================================================

class AstraKnowledgeHub:

    def __init__(self):

        self.stats = {
            "added": 0,
            "duplicates": 0,
            "updated": 0,
            "searches": 0,
            "genesis_added": 0,
            "relationships_added": 0
        }

        self.lock = asyncio.Lock()

    # --------------------------------------------------------
    # Duplicate detection
    # --------------------------------------------------------

    async def find_duplicate(self, content_hash):

        matches = []

        databases = [
            ("main", "knowledge"),
            ("genesis", "genesis_knowledge")
        ]

        for database_name, table in databases:

            database = ASTRA_DATABASES[
                database_name
            ]

            row = await database.fetch_one(
                f"""
                SELECT id, title
                FROM {table}
                WHERE content_hash = ?
                LIMIT 1
                """,
                (content_hash,)
            )

            if row:

                matches.append({
                    "database": database_name,
                    "table": table,
                    "id": row["id"],
                    "title": row["title"]
                })

        return matches

    # --------------------------------------------------------
    # Add main knowledge
    # --------------------------------------------------------

    async def add_knowledge(
        self,
        title,
        content,
        category="general",
        source_id=None,
        confidence=None,
        verification_status="unverified"
    ):

        record = (
            AstraKnowledgeNormalizer.prepare_record(
                title,
                content,
                category
            )
        )

        if not record:
            return {
                "success": False,
                "reason": "empty_record"
            }

        if verification_status not in (
            AstraKnowledgeConfig.VERIFICATION_STATUSES
        ):

            verification_status = "unverified"

        if confidence is None:

            confidence = (
                AstraKnowledgeConfig.DEFAULT_CONFIDENCE
            )

        confidence = max(
            0.0,
            min(float(confidence), 1.0)
        )

        async with self.lock:

            duplicates = await self.find_duplicate(
                record["content_hash"]
            )

            if duplicates:

                self.stats["duplicates"] += 1

                return {
                    "success": False,
                    "duplicate": True,
                    "matches": duplicates
                }

            now = astra_now()

            try:

                await ASTRA_DATABASES["main"].execute(
                    """
                    INSERT INTO knowledge (
                        id,
                        title,
                        content,
                        content_hash,
                        category,
                        keywords,
                        source_id,
                        confidence,
                        verification_status,
                        created_at,
                        updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record["id"],
                        record["title"],
                        record["content"],
                        record["content_hash"],
                        record["category"],
                        astra_json_dumps(
                            record["keywords"]
                        ),
                        source_id,
                        confidence,
                        verification_status,
                        now,
                        now
                    )
                )

                self.stats["added"] += 1

                return {
                    "success": True,
                    "duplicate": False,
                    "id": record["id"],
                    "confidence": confidence
                }

            except sqlite3.IntegrityError:

                self.stats["duplicates"] += 1

                return {
                    "success": False,
                    "duplicate": True
                }

    # --------------------------------------------------------
    # Add Genesis knowledge
    # --------------------------------------------------------

    async def add_genesis_knowledge(
        self,
        title,
        content,
        category="general",
        provenance=None,
        confidence=None,
        verification_status="unverified"
    ):

        record = (
            AstraKnowledgeNormalizer.prepare_record(
                title,
                content,
                category
            )
        )

        if not record:
            return {
                "success": False,
                "reason": "empty_record"
            }

        if verification_status not in (
            AstraKnowledgeConfig.VERIFICATION_STATUSES
        ):

            verification_status = "unverified"

        if confidence is None:

            confidence = (
                AstraKnowledgeConfig.DEFAULT_CONFIDENCE
            )

        confidence = max(
            0.0,
            min(float(confidence), 1.0)
        )

        provenance = provenance or {}

        async with self.lock:

            duplicates = await self.find_duplicate(
                record["content_hash"]
            )

            if duplicates:

                self.stats["duplicates"] += 1

                return {
                    "success": False,
                    "duplicate": True,
                    "matches": duplicates
                }

            now = astra_now()

            try:

                await ASTRA_DATABASES["genesis"].execute(
                    """
                    INSERT INTO genesis_knowledge (
                        id,
                        title,
                        content,
                        content_hash,
                        category,
                        provenance,
                        confidence,
                        verification_status,
                        freshness_status,
                        created_at,
                        updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record["id"],
                        record["title"],
                        record["content"],
                        record["content_hash"],
                        record["category"],
                        astra_json_dumps(
                            provenance
                        ),
                        confidence,
                        verification_status,
                        "current",
                        now,
                        now
                    )
                )

                await ASTRA_DATABASES["genesis"].execute(
                    """
                    INSERT INTO evolution_log (
                        operation,
                        record_id,
                        details,
                        created_at
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        "knowledge_created",
                        record["id"],
                        astra_json_dumps({
                            "category": record["category"]
                        }),
                        now
                    )
                )

                self.stats["genesis_added"] += 1

                return {
                    "success": True,
                    "id": record["id"],
                    "database": "genesis"
                }

            except sqlite3.IntegrityError:

                self.stats["duplicates"] += 1

                return {
                    "success": False,
                    "duplicate": True
                }

    # --------------------------------------------------------
    # Keyword search
    # --------------------------------------------------------

    async def _search_database(
        self,
        database_name,
        table,
        query,
        limit
    ):

        words = AstraKnowledgeNormalizer.extract_keywords(
            query
        )

        if not words:
            return []

        conditions = []

        parameters = []

        for word in words[:12]:

            pattern = "%" + word + "%"

            conditions.append(
                """
                (
                    title LIKE ?
                    OR content LIKE ?
                    OR keywords LIKE ?
                )
                """
            )

            parameters.extend([
                pattern,
                pattern,
                pattern
            ])

        sql = (
            "SELECT * FROM "
            + table
            + " WHERE "
            + " OR ".join(conditions)
            + " ORDER BY confidence DESC, updated_at DESC "
            + " LIMIT ?"
        )

        parameters.append(limit)

        rows = await ASTRA_DATABASES[
            database_name
        ].fetch_all(
            sql,
            tuple(parameters)
        )

        return rows

    # --------------------------------------------------------
    # Search main
    # --------------------------------------------------------

    async def search_main(
        self,
        query,
        limit=20
    ):

        limit = max(
            1,
            min(
                int(limit),
                AstraKnowledgeConfig.MAX_SEARCH_RESULTS
            )
        )

        return await self._search_database(
            "main",
            "knowledge",
            query,
            limit
        )

    # --------------------------------------------------------
    # Search Genesis
    # --------------------------------------------------------

    async def search_genesis(
        self,
        query,
        limit=20
    ):

        limit = max(
            1,
            min(
                int(limit),
                AstraKnowledgeConfig.MAX_SEARCH_RESULTS
            )
        )

        return await self._search_database(
            "genesis",
            "genesis_knowledge",
            query,
            limit
        )

    # --------------------------------------------------------
    # Combined search
    # --------------------------------------------------------

    async def search_all(
        self,
        query,
        limit=20
    ):

        self.stats["searches"] += 1

        main_task = self.search_main(
            query,
            limit
        )

        genesis_task = self.search_genesis(
            query,
            limit
        )

        main, genesis = await asyncio.gather(
            main_task,
            genesis_task
        )

        results = []

        for item in main:

            item["database"] = "main"

            results.append(item)

        for item in genesis:

            item["database"] = "genesis"

            results.append(item)

        results.sort(
            key=lambda item: (
                float(item.get("confidence", 0)),
                item.get("updated_at", "")
            ),
            reverse=True
        )

        return results[:limit]

    # --------------------------------------------------------
    # Knowledge relationship
    # --------------------------------------------------------

    async def add_relationship(
        self,
        source_id,
        target_id,
        relation,
        weight=1.0
    ):

        source_id = astra_clean_text(
            source_id,
            100
        )

        target_id = astra_clean_text(
            target_id,
            100
        )

        relation = astra_clean_text(
            relation,
            100
        )

        if (
            not source_id
            or not target_id
            or not relation
            or source_id == target_id
        ):

            return {
                "success": False,
                "reason": "invalid_relationship"
            }

        weight = max(
            0.0,
            min(float(weight), 1.0)
        )

        now = astra_now()

        try:

            await ASTRA_DATABASES["genesis"].execute(
                """
                INSERT INTO relationships (
                    source_id,
                    target_id,
                    relation,
                    weight,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    source_id,
                    target_id,
                    relation,
                    weight,
                    now
                )
            )

            self.stats["relationships_added"] += 1

            return {
                "success": True
            }

        except sqlite3.IntegrityError:

            return {
                "success": False,
                "duplicate": True
            }

    # --------------------------------------------------------
    # Get relationships
    # --------------------------------------------------------

    async def get_relationships(
        self,
        knowledge_id,
        limit=50
    ):

        return await ASTRA_DATABASES[
            "genesis"
        ].fetch_all(
            """
            SELECT *
            FROM relationships
            WHERE source_id = ?
               OR target_id = ?
            ORDER BY weight DESC
            LIMIT ?
            """,
            (
                knowledge_id,
                knowledge_id,
                max(1, min(int(limit), 200))
            )
        )

    # --------------------------------------------------------
    # Mark stale records
    # --------------------------------------------------------

    async def mark_stale(
        self,
        older_than_days=365
    ):

        older_than_days = max(
            1,
            min(int(older_than_days), 36500)
        )

        cutoff = datetime.now(
            timezone.utc
        ).timestamp() - (
            older_than_days * 86400
        )

        cutoff_date = datetime.fromtimestamp(
            cutoff,
            timezone.utc
        ).isoformat(timespec="seconds")

        result = await ASTRA_DATABASES[
            "genesis"
        ].execute(
            """
            UPDATE genesis_knowledge
            SET freshness_status = 'possibly_stale',
                updated_at = ?
            WHERE created_at < ?
              AND freshness_status = 'current'
            """,
            (
                astra_now(),
                cutoff_date
            )
        )

        return result["rowcount"]

    # --------------------------------------------------------
    # Statistics
    # --------------------------------------------------------

    async def statistics(self):

        main_count = await ASTRA_DATABASES[
            "main"
        ].count("knowledge")

        genesis_count = await ASTRA_DATABASES[
            "genesis"
        ].count("genesis_knowledge")

        return {
            "main_knowledge": main_count,
            "genesis_knowledge": genesis_count,
            "total_knowledge": (
                main_count + genesis_count
            ),
            "target": Config.KNOWLEDGE_TARGET,
            "remaining": max(
                0,
                Config.KNOWLEDGE_TARGET
                - main_count
                - genesis_count
            ),
            "progress": round(
                (
                    (main_count + genesis_count)
                    / Config.KNOWLEDGE_TARGET
                ) * 100,
                2
            ) if Config.KNOWLEDGE_TARGET else 0,
            "operations": dict(self.stats)
        }


# ============================================================
# 5. KNOWLEDGE GRAPH ENGINE
# ============================================================

class AstraKnowledgeGraph:

    def __init__(self, hub):

        self.hub = hub

    async def connect(
        self,
        first_id,
        second_id,
        relation="related",
        weight=0.5
    ):

        return await self.hub.add_relationship(
            first_id,
            second_id,
            relation,
            weight
        )

    async def get_connections(
        self,
        knowledge_id,
        limit=50
    ):

        return await self.hub.get_relationships(
            knowledge_id,
            limit
        )

    async def build_local_graph(
        self,
        knowledge_id,
        limit=50
    ):

        relationships = await self.get_connections(
            knowledge_id,
            limit
        )

        nodes = {
            knowledge_id
        }

        edges = []

        for relationship in relationships:

            source = relationship["source_id"]

            target = relationship["target_id"]

            nodes.add(source)

            nodes.add(target)

            edges.append({
                "source": source,
                "target": target,
                "relation": relationship["relation"],
                "weight": relationship["weight"]
            })

        return {
            "nodes": list(nodes),
            "edges": edges
        }


# ============================================================
# 6. KNOWLEDGE IMPORTER
# ============================================================

class AstraKnowledgeImporter:

    def __init__(self, hub):

        self.hub = hub

        self.stats = {
            "processed": 0,
            "imported": 0,
            "duplicates": 0,
            "failed": 0
        }

    async def import_source(
        self,
        source,
        save_to_genesis=True
    ):

        title = source.get(
            "title",
            ""
        )

        abstract = source.get(
            "abstract",
            ""
        )

        if not title or not abstract:

            self.stats["failed"] += 1

            return {
                "success": False,
                "reason": "insufficient_source_content"
            }

        content = (
            "Title: "
            + title
            + "\n\nAbstract: "
            + abstract
        )

        provenance = {
            "source_id": source.get("id"),
            "doi": source.get("doi"),
            "url": source.get("url"),
            "provider": source.get("provider"),
            "publication_date": source.get(
                "publication_date"
            )
        }

        self.stats["processed"] += 1

        if save_to_genesis:

            result = await self.hub.add_genesis_knowledge(
                title=title,
                content=content,
                category="scientific_research",
                provenance=provenance,
                confidence=0.5,
                verification_status="unverified"
            )

        else:

            result = await self.hub.add_knowledge(
                title=title,
                content=content,
                category="scientific_research",
                source_id=source.get("id"),
                confidence=0.5,
                verification_status="unverified"
            )

        if result.get("success"):

            self.stats["imported"] += 1

        elif result.get("duplicate"):

            self.stats["duplicates"] += 1

        else:

            self.stats["failed"] += 1

        return result

    async def import_sources(
        self,
        sources,
        save_to_genesis=True
    ):

        results = []

        for source in sources:

            try:

                result = await self.import_source(
                    source,
                    save_to_genesis
                )

                results.append(result)

            except Exception as exc:

                self.stats["failed"] += 1

                logger.exception(
                    "Knowledge import failed: %s",
                    exc
                )

                results.append({
                    "success": False,
                    "error": str(exc)
                })

        return results


# ============================================================
# 7. GLOBAL KNOWLEDGE SYSTEM
# ============================================================

ASTRA_KNOWLEDGE_HUB = AstraKnowledgeHub()

ASTRA_KNOWLEDGE_GRAPH = AstraKnowledgeGraph(
    ASTRA_KNOWLEDGE_HUB
)

ASTRA_KNOWLEDGE_IMPORTER = AstraKnowledgeImporter(
    ASTRA_KNOWLEDGE_HUB
)


# ============================================================
# 8. PUBLIC API
# ============================================================

async def astra_add_knowledge(
    title,
    content,
    category="general",
    source_id=None,
    confidence=None,
    verification_status="unverified"
):

    return await ASTRA_KNOWLEDGE_HUB.add_knowledge(
        title,
        content,
        category,
        source_id,
        confidence,
        verification_status
    )


async def astra_add_genesis_knowledge(
    title,
    content,
    category="general",
    provenance=None,
    confidence=None,
    verification_status="unverified"
):

    return await (
        ASTRA_KNOWLEDGE_HUB.add_genesis_knowledge(
            title,
            content,
            category,
            provenance,
            confidence,
            verification_status
        )
    )


async def astra_search_knowledge(
    query,
    limit=20
):

    return await ASTRA_KNOWLEDGE_HUB.search_all(
        query,
        limit
    )


async def astra_knowledge_status():

    return await ASTRA_KNOWLEDGE_HUB.statistics()


async def astra_import_knowledge(
    sources,
    save_to_genesis=True
):

    return await ASTRA_KNOWLEDGE_IMPORTER.import_sources(
        sources,
        save_to_genesis
    )


# ============================================================
# 9. KNOWLEDGE REPORT
# ============================================================

async def astra_format_knowledge_status():

    stats = await astra_knowledge_status()

    lines = [

        "ASTRA KNOWLEDGE INTELLIGENCE 8.0",

        "",

        "Main database: "
        + str(stats["main_knowledge"]),

        "Genesis database: "
        + str(stats["genesis_knowledge"]),

        "Total records: "
        + str(stats["total_knowledge"]),

        "Target: "
        + str(stats["target"]),

        "Remaining: "
        + str(stats["remaining"]),

        "Progress: "
        + str(stats["progress"])
        + "%",

        "",

        "Imported: "
        + str(
            ASTRA_KNOWLEDGE_IMPORTER.stats["imported"]
        ),

        "Duplicates: "
        + str(
            ASTRA_KNOWLEDGE_IMPORTER.stats["duplicates"]
        )

    ]

    return "\n".join(lines)


# ============================================================
# PART 4/10 COMPLETE
# ============================================================

logger.info(
    "ASTRA KNOWLEDGE INTELLIGENCE 8.0 LOADED"
)

# ============================================================
# NEAI ASTRA 8.0 ULTRA MAX
# PART 5/10 — ASTRA UNIFIED TRUTH ENGINE 2.0
# ============================================================

import itertools


class AstraTruthConfig:
    MIN_CLAIM_LENGTH = 35
    MAX_CLAIM_LENGTH = 700
    MIN_SIMILARITY = 0.48
    CONFLICT_SIMILARITY = 0.52
    MAX_CLAIMS_PER_SOURCE = 30
    MAX_SOURCES_PER_ANALYSIS = 100

    NEGATION_WORDS = {
        "not", "no", "never", "without", "neither",
        "не", "нет", "никогда", "без", "ни",
        "отсутствует", "отсутствие"
    }

    POSITIVE_WORDS = {
        "increase", "increased", "higher", "improve",
        "improved", "positive", "effective", "benefit",
        "повышение", "увеличение", "рост", "улучшение",
        "эффективен", "эффективность"
    }

    NEGATIVE_WORDS = {
        "decrease", "decreased", "lower", "reduce",
        "reduced", "worsen", "worsened", "negative",
        "снижение", "уменьшение", "падение", "ухудшение",
        "неэффективен"
    }


class AstraClaimNormalizer:

    @staticmethod
    def normalize(text):
        text = astra_normalize_text(text or "")
        text = text.lower()
        text = re.sub(r"https?://\S+", " ", text)
        text = re.sub(r"\bdoi:\s*\S+", " ", text)
        text = re.sub(r"[^\w\s%.,+-]", " ", text)
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    @staticmethod
    def tokens(text):
        normalized = AstraClaimNormalizer.normalize(text)

        words = re.findall(
            r"[a-zа-яё][a-zа-яё0-9_-]*|\d+(?:[.,]\d+)?%?",
            normalized,
            flags=re.IGNORECASE
        )

        stopwords = {
            "the", "and", "for", "with", "from", "that",
            "this", "were", "was", "are", "is", "has",
            "have", "had", "into", "than", "then",
            "при", "для", "это", "что", "как", "или",
            "при этом", "также", "был", "были", "есть",
            "его", "ее", "они", "оно", "все", "этот"
        }

        return {
            word for word in words
            if len(word) > 2 and word not in stopwords
        }

    @staticmethod
    def fingerprint(text):
        normalized = AstraClaimNormalizer.normalize(text)
        return astra_hash(normalized)

    @staticmethod
    def similarity(first, second):
        a = AstraClaimNormalizer.tokens(first)
        b = AstraClaimNormalizer.tokens(second)

        if not a or not b:
            return 0.0

        intersection = len(a & b)
        union = len(a | b)

        if not union:
            return 0.0

        return intersection / union

    @staticmethod
    def extract_sentences(text):
        if not text:
            return []

        text = re.sub(r"\s+", " ", str(text)).strip()

        sentences = re.split(
            r"(?<=[.!?])\s+(?=[A-ZА-ЯЁ0-9])",
            text
        )

        output = []

        for sentence in sentences:
            sentence = sentence.strip()

            if not sentence:
                continue

            if len(sentence) < AstraTruthConfig.MIN_CLAIM_LENGTH:
                continue

            if len(sentence) > AstraTruthConfig.MAX_CLAIM_LENGTH:
                sentence = sentence[:AstraTruthConfig.MAX_CLAIM_LENGTH]

            output.append(sentence)

            if len(output) >= AstraTruthConfig.MAX_CLAIMS_PER_SOURCE:
                break

        return output


class AstraEvidenceScorer:
    """
    Техническая оценка качества подтверждения.
    Это НЕ вероятность истинности утверждения.
    """

    @staticmethod
    def score(sources):
        if not sources:
            return {
                "score": 0.0,
                "level": "no_evidence",
                "details": {}
            }

        unique_dois = set()
        unique_hashes = set()
        providers = set()

        metadata_count = 0
        dated_count = 0

        for source in sources:
            doi = str(source.get("doi") or "").strip().lower()
            content_hash = str(source.get("content_hash") or "")
            provider = str(source.get("provider") or "").lower()

            if doi:
                unique_dois.add(doi)

            if content_hash:
                unique_hashes.add(content_hash)

            if provider:
                providers.add(provider)

            if source.get("title") and source.get("url"):
                metadata_count += 1

            if source.get("year"):
                dated_count += 1

        # Считаем DOI и хеши, чтобы не завышать
        # число доказательств из-за повторных записей.
        unique_count = max(
            len(unique_dois),
            len(unique_hashes),
            1
        )

        provider_count = len(providers)

        source_component = min(unique_count / 5, 1.0) * 40
        provider_component = min(provider_count / 4, 1.0) * 20
        metadata_component = (
            metadata_count / len(sources)
        ) * 20

        date_component = (
            dated_count / len(sources)
        ) * 20

        score = round(
            source_component
            + provider_component
            + metadata_component
            + date_component,
            2
        )

        if score >= 75:
            level = "strong_support"
        elif score >= 50:
            level = "moderate_support"
        elif score >= 25:
            level = "limited_support"
        else:
            level = "weak_support"

        return {
            "score": min(score, 100.0),
            "level": level,
            "details": {
                "unique_sources": unique_count,
                "providers": provider_count,
                "metadata_complete": metadata_count,
                "dated_sources": dated_count
            }
        }


class AstraConflictDetector:

    @staticmethod
    def polarity(text):
        tokens = AstraClaimNormalizer.tokens(text)

        has_negation = bool(
            tokens & AstraTruthConfig.NEGATION_WORDS
        )

        has_positive = bool(
            tokens & AstraTruthConfig.POSITIVE_WORDS
        )

        has_negative = bool(
            tokens & AstraTruthConfig.NEGATIVE_WORDS
        )

        if has_positive and has_negative:
            direction = "mixed"
        elif has_positive:
            direction = "positive"
        elif has_negative:
            direction = "negative"
        else:
            direction = "neutral"

        return has_negation, direction

    @staticmethod
    def numbers(text):
        values = re.findall(
            r"(?<!\w)-?\d+(?:[.,]\d+)?%?",
            str(text)
        )

        return {
            value.replace(",", ".")
            for value in values
        }

    @staticmethod
    def detect(first, second):
        similarity = AstraClaimNormalizer.similarity(
            first, second
        )

        if similarity < AstraTruthConfig.CONFLICT_SIMILARITY:
            return None

        first_negation, first_direction = (
            AstraConflictDetector.polarity(first)
        )

        second_negation, second_direction = (
            AstraConflictDetector.polarity(second)
        )

        first_numbers = AstraConflictDetector.numbers(first)
        second_numbers = AstraConflictDetector.numbers(second)

        reasons = []

        if first_negation != second_negation:
            reasons.append("different_negation")

        if (
            first_direction != second_direction
            and first_direction != "neutral"
            and second_direction != "neutral"
            and first_direction != "mixed"
            and second_direction != "mixed"
        ):
            reasons.append("opposite_direction")

        if (
            first_numbers
            and second_numbers
            and first_numbers != second_numbers
        ):
            reasons.append("different_numeric_values")

        if not reasons:
            return None

        return {
            "similarity": round(similarity, 3),
            "reasons": reasons,
            "status": "potential_conflict"
        }


class AstraUnifiedTruthEngine:

    def __init__(self):
        self.database = ASTRA_DATABASES["evidence"]
        self.initialized = False
        self.analysis_lock = asyncio.Lock()

    async def initialize(self):
        """
        Использует таблицы claims и source_claims,
        созданные в ASTRA Evidence Database.
        """

        await self.database.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_astra_claims_status
            ON claims(verification_status)
        """)

        await self.database.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_astra_claims_created
            ON claims(created_at)
        """)

        await self.database.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_astra_source_claims_claim
            ON source_claims(claim_id)
        """)

        self.initialized = True

        await ASTRA_CORE.register_module(
            "unified_truth_engine",
            {
                "version": "2.0",
                "status": "initialized",
                "mode": "deterministic_evidence_analysis"
            }
        )

        logger.info("ASTRA Unified Truth Engine initialized")

        return True

    async def _find_stored_source(self, source):
        """
        Находит реальную запись источника в Evidence DB.

        Важно: ID нормализованного результата поиска
        может отличаться от ID сохранённой записи.
        Поэтому сначала ищем по DOI и content_hash.
        """

        doi = str(source.get("doi") or "").strip()
        content_hash = str(
            source.get("content_hash") or ""
        ).strip()

        if doi:
            row = await self.database.fetch_one(
                """
                SELECT *
                FROM sources
                WHERE lower(doi) = lower(?)
                LIMIT 1
                """,
                (doi,)
            )

            if row:
                return dict(row)

        if content_hash:
            row = await self.database.fetch_one(
                """
                SELECT *
                FROM sources
                WHERE content_hash = ?
                LIMIT 1
                """,
                (content_hash,)
            )

            if row:
                return dict(row)

        source_id = source.get("id")

        if source_id:
            row = await self.database.fetch_one(
                """
                SELECT *
                FROM sources
                WHERE id = ?
                LIMIT 1
                """,
                (str(source_id),)
            )

            if row:
                return dict(row)

        return None

    def _prepare_sources(self, sources):
        prepared = []

        for source in sources[:AstraTruthConfig.MAX_SOURCES_PER_ANALYSIS]:
            if not isinstance(source, dict):
                continue

            title = str(source.get("title") or "").strip()
            abstract = str(source.get("abstract") or "").strip()

            if not title and not abstract:
                continue

            prepared.append(source)

        return prepared

    def _extract_claims(self, source):
        abstract = str(source.get("abstract") or "").strip()
        title = str(source.get("title") or "").strip()

        text = abstract if abstract else title

        sentences = AstraClaimNormalizer.extract_sentences(
            text
        )

        output = []

        for sentence in sentences:
            fingerprint = (
                AstraClaimNormalizer.fingerprint(sentence)
            )

            output.append({
                "text": sentence,
                "fingerprint": fingerprint,
                "source": source
            })

        return output

    def _group_claims(self, extracted):
        """
        Группирует лексически похожие утверждения.

        Это не полноценное семантическое понимание.
        Сходство рассчитывается по пересечению слов.
        """

        groups = []

        for item in extracted:
            best_group = None
            best_similarity = 0.0

            for group in groups:
                similarity = AstraClaimNormalizer.similarity(
                    item["text"],
                    group["representative"]
                )

                if similarity > best_similarity:
                    best_similarity = similarity
                    best_group = group

            if (
                best_group is not None
                and best_similarity >= AstraTruthConfig.MIN_SIMILARITY
            ):
                best_group["items"].append(item)
            else:
                groups.append({
                    "representative": item["text"],
                    "items": [item]
                })

        return groups

    async def _save_claim(self, group):
        representative = group["representative"]

        fingerprint = AstraClaimNormalizer.fingerprint(
            representative
        )

        claim_id = "CLM-" + fingerprint[:24]

        stored_sources = []

        for item in group["items"]:
            stored = await self._find_stored_source(
                item["source"]
            )

            if stored:
                stored_sources.append(stored)

        # Удаляем повторные источники по ID.
        unique_sources = {}

        for source in stored_sources:
            source_id = str(source.get("id") or "")

            if source_id:
                unique_sources[source_id] = source

        unique_sources_list = list(
            unique_sources.values()
        )

        evidence = AstraEvidenceScorer.score(
            unique_sources_list
        )

        evidence_count = len(unique_sources_list)

        if evidence_count >= 3:
            verification_status = "partially_verified"
        elif evidence_count >= 1:
            verification_status = "unverified"
        else:
            verification_status = "unverified"

        now = datetime.now(timezone.utc).isoformat()

        existing = await self.database.fetch_one(
            """
            SELECT id
            FROM claims
            WHERE id = ?
            LIMIT 1
            """,
            (claim_id,)
        )

        if existing:
            await self.database.execute(
                """
                UPDATE claims
                SET claim = ?,
                    confidence = ?,
                    evidence_count = ?
                WHERE id = ?
                """,
                (
                    representative,
                    evidence["score"],
                    evidence_count,
                    claim_id
                )
            )
        else:
            await self.database.execute(
                """
                INSERT INTO claims (
                    id,
                    claim,
                    confidence,
                    verification_status,
                    evidence_count,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    claim_id,
                    representative,
                    evidence["score"],
                    verification_status,
                    evidence_count,
                    now
                )
            )

        # Добавляем связи только с реально сохранёнными источниками.
        for source in unique_sources_list:
            source_id = str(source.get("id") or "")

            if not source_id:
                continue

            existing_link = await self.database.fetch_one(
                """
                SELECT source_id
                FROM source_claims
                WHERE source_id = ?
                  AND claim_id = ?
                LIMIT 1
                """,
                (source_id, claim_id)
            )

            if not existing_link:
                await self.database.execute(
                    """
                    INSERT INTO source_claims (
                        source_id,
                        claim_id,
                        relationship
                    )
                    VALUES (?, ?, ?)
                    """,
                    (
                        source_id,
                        claim_id,
                        "mentions"
                    )
                )

        return {
            "id": claim_id,
            "claim": representative,
            "evidence_count": evidence_count,
            "evidence_score": evidence["score"],
            "evidence_level": evidence["level"],
            "verification_status": verification_status,
            "sources": unique_sources_list
        }

    def _detect_conflicts(self, claims):
        conflicts = []

        for first, second in itertools.combinations(claims, 2):
            result = AstraConflictDetector.detect(
                first["claim"],
                second["claim"]
            )

            if result is None:
                continue

            conflicts.append({
                "first_claim_id": first["id"],
                "second_claim_id": second["id"],
                "first_claim": first["claim"],
                "second_claim": second["claim"],
                "similarity": result["similarity"],
                "reasons": result["reasons"],
                "status": result["status"]
            })

        return conflicts

    async def analyze(self, query, sources=None):
        """
        Полный цикл:
        1. Получение источников.
        2. Извлечение предложений.
        3. Группировка похожих утверждений.
        4. Оценка доказательной поддержки.
        5. Поиск потенциальных противоречий.
        6. Сохранение утверждений и связей.
        """

        query = astra_validate_query(query)

        if not query:
            return {
                "success": False,
                "error": "Пустой поисковый запрос"
            }

        async with self.analysis_lock:

            if sources is None:
                sources = await ASTRA_SOURCES.search(
                    query,
                    limit=20
                )

            sources = self._prepare_sources(
                sources or []
            )

            extracted = []

            for source in sources:
                extracted.extend(
                    self._extract_claims(source)
                )

            groups = self._group_claims(extracted)

            saved_claims = []

            for group in groups:
                try:
                    claim = await self._save_claim(group)
                    saved_claims.append(claim)

                except Exception as error:
                    logger.exception(
                        "Failed to save truth claim: %s",
                        error
                    )

            conflicts = self._detect_conflicts(
                saved_claims
            )

            # Не называем утверждения истинными только
            # из-за количества найденных публикаций.
            summary = {
                "sources_found": len(sources),
                "sentences_extracted": len(extracted),
                "claim_groups": len(saved_claims),
                "potential_conflicts": len(conflicts),
                "supported_claims": sum(
                    1 for claim in saved_claims
                    if claim["evidence_count"] > 0
                ),
                "unsupported_claims": sum(
                    1 for claim in saved_claims
                    if claim["evidence_count"] == 0
                )
            }

            return {
                "success": True,
                "query": query,
                "created_at": datetime.now(
                    timezone.utc
                ).isoformat(),
                "summary": summary,
                "claims": saved_claims,
                "conflicts": conflicts,
                "method": "deterministic_lexical_evidence_synthesis",
                "limitations": [
                    "Извлечение утверждений основано на разделении текста на предложения.",
                    "Группировка использует лексическое сходство.",
                    "Потенциальные противоречия требуют проверки человеком.",
                    "Разные поставщики могут публиковать одну и ту же первичную работу.",
                    "Оценка поддержки не является вероятностью истинности."
                ]
            }

    async def search_claims(self, query, limit=20):
        query = astra_validate_query(query)

        if not query:
            return []

        limit = max(1, min(int(limit), 100))

        words = list(
            AstraClaimNormalizer.tokens(query)
        )[:10]

        if not words:
            return []

        conditions = []
        params = []

        for word in words:
            conditions.append("claim LIKE ?")
            params.append("%" + word + "%")

        sql = f"""
            SELECT *
            FROM claims
            WHERE {" OR ".join(conditions)}
            ORDER BY evidence_count DESC, created_at DESC
            LIMIT ?
        """

        params.append(limit)

        rows = await self.database.fetch_all(
            sql,
            tuple(params)
        )

        return [dict(row) for row in rows]

    async def get_claim_sources(self, claim_id):
        rows = await self.database.fetch_all(
            """
            SELECT
                s.*,
                sc.relationship
            FROM source_claims sc
            JOIN sources s
              ON s.id = sc.source_id
            WHERE sc.claim_id = ?
            """,
            (claim_id,)
        )

        return [dict(row) for row in rows]

    async def statistics(self):
        claims_count = await self.database.count(
            "claims"
        )

        links_count = await self.database.count(
            "source_claims"
        )

        sources_count = await self.database.count(
            "sources"
        )

        disputed = await self.database.fetch_one(
            """
            SELECT COUNT(*) AS total
            FROM claims
            WHERE verification_status = 'disputed'
            """
        )

        return {
            "claims": claims_count,
            "source_links": links_count,
            "sources": sources_count,
            "disputed_claims": (
                int(disputed["total"])
                if disputed else 0
            )
        }


# ============================================================
# ASTRA TRUTH REPORT FORMATTER
# ============================================================

def astra_format_truth_report(result):
    if not result or not result.get("success"):
        error = astra_escape_html(
            str((result or {}).get("error", "Неизвестная ошибка"))
        )

        return (
            "<b>ASTRA UNIFIED TRUTH ENGINE</b>\n\n"
            f"Ошибка: {error}"
        )

    query = astra_escape_html(
        result.get("query", "")
    )

    summary = result.get("summary", {})

    lines = [
        "<b>ASTRA UNIFIED TRUTH ENGINE 2.0</b>",
        "",
        f"<b>Запрос:</b> {query}",
        "",
        "<b>Результаты анализа</b>",
        f"Источников: {summary.get('sources_found', 0)}",
        f"Извлечено предложений: {summary.get('sentences_extracted', 0)}",
        f"Групп утверждений: {summary.get('claim_groups', 0)}",
        f"Есть источники: {summary.get('supported_claims', 0)}",
        f"Без источников: {summary.get('unsupported_claims', 0)}",
        f"Возможных противоречий: {summary.get('potential_conflicts', 0)}",
        "",
        "<b>Утверждения</b>"
    ]

    for index, claim in enumerate(
        result.get("claims", [])[:15],
        start=1
    ):
        text = astra_escape_html(
            astra_clip(claim.get("claim", ""), 450)
        )

        lines.append(
            f"\n{index}. {text}"
        )

        lines.append(
            "   Поддержка: "
            f"{claim.get('evidence_count', 0)} источников"
        )

        lines.append(
            "   Техническая оценка: "
            f"{claim.get('evidence_score', 0)}/100"
        )

        lines.append(
            "   Статус: "
            f"{astra_escape_html(claim.get('verification_status', 'unverified'))}"
        )

    conflicts = result.get("conflicts", [])

    if conflicts:
        lines.extend([
            "",
            "<b>Потенциальные противоречия</b>"
        ])

        for index, conflict in enumerate(conflicts[:10], 1):
            first = astra_escape_html(
                astra_clip(conflict["first_claim"], 180)
            )

            second = astra_escape_html(
                astra_clip(conflict["second_claim"], 180)
            )

            lines.append(
                f"\n{index}. Возможное расхождение:"
            )

            lines.append(f"   A: {first}")
            lines.append(f"   B: {second}")

            lines.append(
                "   Причины: "
                + astra_escape_html(
                    ", ".join(conflict["reasons"])
                )
            )

    lines.extend([
        "",
        "<b>Метод анализа</b>",
        "Алгоритмическая группировка и оценка доказательной поддержки.",
        "",
        "<i>Важно: техническая оценка не является вероятностью истинности. "
        "Потенциальные противоречия требуют проверки первоисточников.</i>"
    ])

    return "\n".join(lines)


# ============================================================
# GLOBAL INSTANCE AND PUBLIC API
# ============================================================

ASTRA_TRUTH_ENGINE = AstraUnifiedTruthEngine()


async def astra_unified_truth(query, sources=None):
    return await ASTRA_TRUTH_ENGINE.analyze(
        query,
        sources=sources
    )


async def astra_truth_claim_search(query, limit=20):
    return await ASTRA_TRUTH_ENGINE.search_claims(
        query,
        limit=limit
    )


async def astra_truth_claim_sources(claim_id):
    return await ASTRA_TRUTH_ENGINE.get_claim_sources(
        claim_id
    )


async def astra_truth_statistics():
    return await ASTRA_TRUTH_ENGINE.statistics()


def astra_truth_report(result):
    return astra_format_truth_report(result)


async def astra_initialize_truth_engine():
    return await ASTRA_TRUTH_ENGINE.initialize()


# ============================================================
# END OF PART 5/10
# ============================================================

# ============================================================
# NEAI ASTRA 8.0 ULTRA MAX
# PART 6/10 — MULTI-AGENT SYSTEM
# + KNOWLEDGE EVOLUTION
# ============================================================

from collections import defaultdict


# ============================================================
# AGENT CONFIGURATION
# ============================================================

class AstraAgentConfig:

    AGENTS = {
        "researcher": {
            "name": "ASTRA RESEARCHER",
            "role": "Поиск научной информации",
            "priority": 1
        },
        "analyst": {
            "name": "ASTRA ANALYST",
            "role": "Анализ и структурирование",
            "priority": 2
        },
        "verifier": {
            "name": "ASTRA VERIFIER",
            "role": "Проверка доказательств",
            "priority": 3
        },
        "critic": {
            "name": "ASTRA CRITIC",
            "role": "Поиск ошибок и противоречий",
            "priority": 4
        },
        "knowledge": {
            "name": "ASTRA KNOWLEDGE",
            "role": "Работа с базами знаний",
            "priority": 5
        },
        "synthesizer": {
            "name": "ASTRA SYNTHESIZER",
            "role": "Объединение результатов",
            "priority": 6
        }
    }

    MAX_AGENT_OUTPUT = 30
    MAX_AGENT_HISTORY = 100


# ============================================================
# BASE AGENT
# ============================================================

class AstraBaseAgent:

    def __init__(self, agent_id, config):
        self.agent_id = agent_id
        self.config = config
        self.calls = 0
        self.errors = 0
        self.last_run = None

    async def execute(self, context):
        raise NotImplementedError

    async def run(self, context):
        self.calls += 1
        self.last_run = astra_now()

        try:
            result = await self.execute(context)

            return {
                "agent": self.agent_id,
                "success": True,
                "result": result,
                "timestamp": astra_timestamp()
            }

        except Exception as error:
            self.errors += 1

            logger.exception(
                "Agent %s failed: %s",
                self.agent_id,
                error
            )

            return {
                "agent": self.agent_id,
                "success": False,
                "error": str(error)[:500],
                "timestamp": astra_timestamp()
            }

    def status(self):
        return {
            "id": self.agent_id,
            "name": self.config["name"],
            "role": self.config["role"],
            "calls": self.calls,
            "errors": self.errors,
            "last_run": self.last_run
        }


# ============================================================
# RESEARCHER AGENT
# ============================================================

class AstraResearcherAgent(AstraBaseAgent):

    async def execute(self, context):
        query = context.get("query", "")

        if not query:
            return {
                "sources": [],
                "count": 0
            }

        sources = await ASTRA_SOURCES.search(
            query,
            limit=20
        )

        return {
            "sources": sources,
            "count": len(sources),
            "providers": list({
                str(source.get("provider", "unknown"))
                for source in sources
            })
        }


# ============================================================
# ANALYST AGENT
# ============================================================

class AstraAnalystAgent(AstraBaseAgent):

    async def execute(self, context):
        query = context.get("query", "")

        sources = context.get("sources", [])

        knowledge = await ASTRA_KNOWLEDGE_HUB.search_all(
            query,
            limit=20
        )

        keywords = astra_extract_keywords(query)

        source_titles = [
            source.get("title", "")
            for source in sources
        ]

        return {
            "query": query,
            "keywords": keywords,
            "source_titles": source_titles[:30],
            "knowledge_records": knowledge[:20],
            "source_count": len(sources),
            "knowledge_count": len(knowledge)
        }


# ============================================================
# VERIFIER AGENT
# ============================================================

class AstraVerifierAgent(AstraBaseAgent):

    async def execute(self, context):
        sources = context.get("sources", [])

        unique = {}
        missing_metadata = []

        for source in sources:
            doi = str(source.get("doi") or "").lower().strip()
            content_hash = str(
                source.get("content_hash") or ""
            )

            key = doi or content_hash

            if not key:
                key = astra_hash(
                    source.get("title", "")
                )

            unique[key] = source

            if not source.get("title") or not source.get("url"):
                missing_metadata.append(
                    source.get("title", "Без названия")
                )

        unique_sources = list(unique.values())

        score = AstraEvidenceScorer.score(
            unique_sources
        )

        return {
            "original_count": len(sources),
            "unique_count": len(unique_sources),
            "duplicate_count": (
                len(sources) - len(unique_sources)
            ),
            "missing_metadata": missing_metadata[:20],
            "evidence_assessment": score,
            "warning": (
                "Разные поставщики могут ссылаться "
                "на одну первичную публикацию."
            )
        }


# ============================================================
# CRITIC AGENT
# ============================================================

class AstraCriticAgent(AstraBaseAgent):

    async def execute(self, context):
        sources = context.get("sources", [])

        warnings = []

        if not sources:
            warnings.append(
                "Источники не найдены."
            )

        for source in sources:
            if not source.get("abstract"):
                warnings.append(
                    "Нет аннотации: "
                    + str(source.get("title", "Без названия"))[:150]
                )

            if not source.get("doi") and not source.get("url"):
                warnings.append(
                    "Нет DOI и URL: "
                    + str(source.get("title", "Без названия"))[:150]
                )

        truth_result = context.get("truth_result") or {}

        conflicts = truth_result.get("conflicts", [])

        if conflicts:
            warnings.append(
                f"Обнаружено потенциальных противоречий: {len(conflicts)}"
            )

        return {
            "warnings": warnings[:50],
            "warning_count": len(warnings),
            "requires_manual_review": bool(warnings or conflicts)
        }


# ============================================================
# KNOWLEDGE AGENT
# ============================================================

class AstraKnowledgeAgent(AstraBaseAgent):

    async def execute(self, context):
        query = context.get("query", "")

        sources = context.get("sources", [])

        imported = {
            "main": 0,
            "genesis": 0,
            "duplicates": 0,
            "errors": 0
        }

        for source in sources:
            try:
                result = await ASTRA_KNOWLEDGE_IMPORTER.import_source(
                    source,
                    destination="main"
                )

                if result:
                    imported["main"] += 1
                else:
                    imported["duplicates"] += 1

            except Exception as error:
                imported["errors"] += 1

                logger.warning(
                    "Knowledge agent import failed: %s",
                    error
                )

        knowledge = await ASTRA_KNOWLEDGE_HUB.search_all(
            query,
            limit=20
        )

        return {
            "import_statistics": imported,
            "knowledge_found": len(knowledge),
            "knowledge": knowledge[:20]
        }


# ============================================================
# SYNTHESIZER AGENT
# ============================================================

class AstraSynthesizerAgent(AstraBaseAgent):

    async def execute(self, context):
        query = context.get("query", "")

        sources = context.get("sources", [])

        knowledge = context.get("knowledge_result", {})

        verification = context.get("verification_result", {})

        criticism = context.get("criticism_result", {})

        truth = context.get("truth_result", {})

        source_count = len(sources)

        claim_count = len(
            truth.get("claims", [])
        )

        conflicts = len(
            truth.get("conflicts", [])
        )

        if source_count == 0:
            reliability = "insufficient_data"
        elif conflicts:
            reliability = "requires_review"
        elif source_count >= 5:
            reliability = "multiple_sources_found"
        else:
            reliability = "limited_sources"

        return {
            "query": query,
            "source_count": source_count,
            "claim_count": claim_count,
            "potential_conflicts": conflicts,
            "knowledge": knowledge,
            "verification": verification,
            "criticism": criticism,
            "reliability": reliability,
            "conclusion": (
                "Результаты объединены из доступных источников "
                "и локальных баз знаний. Автоматический анализ "
                "не заменяет проверку первоисточников."
            )
        }


# ============================================================
# MULTI-AGENT ORCHESTRATOR
# ============================================================

class AstraMultiAgentSystem:

    def __init__(self):
        self.agents = {}
        self.initialized = False
        self.execution_lock = asyncio.Lock()
        self.history = []

    async def initialize(self):
        self.agents = {
            "researcher": AstraResearcherAgent(
                "researcher",
                AstraAgentConfig.AGENTS["researcher"]
            ),
            "analyst": AstraAnalystAgent(
                "analyst",
                AstraAgentConfig.AGENTS["analyst"]
            ),
            "verifier": AstraVerifierAgent(
                "verifier",
                AstraAgentConfig.AGENTS["verifier"]
            ),
            "critic": AstraCriticAgent(
                "critic",
                AstraAgentConfig.AGENTS["critic"]
            ),
            "knowledge": AstraKnowledgeAgent(
                "knowledge",
                AstraAgentConfig.AGENTS["knowledge"]
            ),
            "synthesizer": AstraSynthesizerAgent(
                "synthesizer",
                AstraAgentConfig.AGENTS["synthesizer"]
            )
        }

        self.initialized = True

        await ASTRA_CORE.register_module(
            "multi_agent_system",
            {
                "agents": len(self.agents),
                "status": "initialized"
            }
        )

        logger.info(
            "ASTRA Multi-Agent System initialized: %s agents",
            len(self.agents)
        )

        return True

    async def analyze(self, query):
        query = astra_validate_query(query)

        if not query:
            return {
                "success": False,
                "error": "Пустой запрос"
            }

        if not self.initialized:
            await self.initialize()

        async with self.execution_lock:

            started = time.time()

            context = {
                "query": query,
                "sources": []
            }

            # 1. Поиск источников.
            research = await self.agents[
                "researcher"
            ].run(context)

            if research["success"]:
                context["sources"] = (
                    research["result"].get("sources", [])
                )

            # 2. Аналитика.
            analysis = await self.agents[
                "analyst"
            ].run(context)

            # 3. Проверка источников.
            verification = await self.agents[
                "verifier"
            ].run(context)

            # 4. Unified Truth Engine.
            try:
                truth_result = await ASTRA_TRUTH_ENGINE.analyze(
                    query,
                    sources=context["sources"]
                )
            except Exception as error:
                logger.exception(
                    "Truth engine failed: %s",
                    error
                )

                truth_result = {
                    "success": False,
                    "error": str(error)
                }

            context["truth_result"] = truth_result

            # 5. Поиск ошибок и слабых мест.
            criticism = await self.agents[
                "critic"
            ].run(context)

            # 6. Обновление локальных знаний.
            knowledge = await self.agents[
                "knowledge"
            ].run(context)

            # 7. Финальное объединение.
            context["knowledge_result"] = (
                knowledge.get("result", {})
            )

            context["verification_result"] = (
                verification.get("result", {})
            )

            context["criticism_result"] = (
                criticism.get("result", {})
            )

            synthesis = await self.agents[
                "synthesizer"
            ].run(context)

            duration = round(
                time.time() - started,
                3
            )

            result = {
                "success": True,
                "query": query,
                "duration": duration,
                "agents": {
                    "researcher": research,
                    "analyst": analysis,
                    "verifier": verification,
                    "critic": criticism,
                    "knowledge": knowledge,
                    "synthesizer": synthesis
                },
                "sources": context["sources"],
                "truth": truth_result,
                "final": synthesis.get("result", {})
            }

            self.history.append({
                "query": query,
                "duration": duration,
                "timestamp": astra_timestamp(),
                "source_count": len(context["sources"])
            })

            self.history = self.history[
                -AstraAgentConfig.MAX_AGENT_HISTORY:
            ]

            return result

    def status(self):
        return {
            "initialized": self.initialized,
            "agent_count": len(self.agents),
            "agents": {
                key: agent.status()
                for key, agent in self.agents.items()
            },
            "history_count": len(self.history)
        }


ASTRA_AGENTS = AstraMultiAgentSystem()


async def astra_multi_agent_analyze(query):
    return await ASTRA_AGENTS.analyze(query)


async def astra_agent_status():
    if not ASTRA_AGENTS.initialized:
        await ASTRA_AGENTS.initialize()

    return ASTRA_AGENTS.status()


# ============================================================
# KNOWLEDGE EVOLUTION SYSTEM
# ============================================================

class AstraKnowledgeEvolution:

    def __init__(self):
        self.database = ASTRA_DATABASES["genesis"]
        self.initialized = False
        self.lock = asyncio.Lock()

    async def initialize(self):
        await self.database.execute("""
            CREATE TABLE IF NOT EXISTS evolution_metrics (
                id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                metric_name TEXT NOT NULL,
                metric_value REAL NOT NULL,
                details TEXT,
                created_at TEXT NOT NULL
            )
        """)

        await self.database.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_evolution_metrics_name
            ON evolution_metrics(metric_name)
        """)

        self.initialized = True

        await ASTRA_CORE.register_module(
            "knowledge_evolution",
            {
                "status": "initialized"
            }
        )

        return True

    async def record_metric(
        self,
        metric_name,
        metric_value,
        event_type="observation",
        details=None
    ):
        if not self.initialized:
            await self.initialize()

        metric_name = str(metric_name)[:100]

        try:
            metric_value = float(metric_value)
        except (ValueError, TypeError):
            return False

        if not math.isfinite(metric_value):
            return False

        record_id = astra_generate_id("EVO")

        await self.database.execute(
            """
            INSERT INTO evolution_metrics (
                id,
                event_type,
                metric_name,
                metric_value,
                details,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                record_id,
                str(event_type)[:100],
                metric_name,
                metric_value,
                astra_json_dumps(details or {}),
                astra_now()
            )
        )

        return record_id

    async def evaluate(self):
        main_stats = await ASTRA_KNOWLEDGE_HUB.statistics()

        source_stats = await ASTRA_SOURCES.statistics()

        genesis_stats = await ASTRA_DATABASES[
            "genesis"
        ].count("genesis_knowledge")

        result = {
            "main_knowledge": main_stats,
            "sources": source_stats,
            "genesis_knowledge": genesis_stats,
            "targets": {
                "sources": Config.SOURCE_TARGET,
                "knowledge": Config.KNOWLEDGE_TARGET
            }
        }

        source_count = int(
            source_stats.get("total", 0)
        )

        knowledge_count = int(
            main_stats.get("main_knowledge", 0)
        )

        await self.record_metric(
            "source_count",
            source_count,
            details=result["targets"]
        )

        await self.record_metric(
            "knowledge_count",
            knowledge_count,
            details=result["targets"]
        )

        return result

    async def evolution_report(self, limit=30):
        limit = max(1, min(int(limit), 100))

        rows = await self.database.fetch_all(
            """
            SELECT *
            FROM evolution_metrics
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,)
        )

        return [dict(row) for row in rows]

    async def stale_knowledge_review(self, days=365):
        """
        Находит старые записи для повторной проверки.

        Возраст записи сам по себе не доказывает,
        что информация устарела.
        """

        days = max(1, min(int(days), 3650))

        cutoff = datetime.now(
            timezone.utc
        ).timestamp() - days * 86400

        rows = await ASTRA_DATABASES[
            "genesis"
        ].fetch_all(
            """
            SELECT id, title, created_at, verification_status
            FROM genesis_knowledge
            ORDER BY created_at ASC
            LIMIT 500
            """
        )

        candidates = []

        for row in rows:
            created = astra_parse_datetime(
                row["created_at"]
            )

            if not created:
                continue

            try:
                timestamp = created.timestamp()
            except Exception:
                continue

            if timestamp < cutoff:
                candidates.append(dict(row))

        return {
            "days_threshold": days,
            "candidates": candidates,
            "count": len(candidates),
            "warning": (
                "Это кандидаты на повторную проверку, "
                "а не автоматически устаревшие факты."
            )
        }

    async def promote_genesis_knowledge(self, knowledge_id):
        """
        Переносит проверенную запись из Genesis
        в основную базу знаний.

        Не выполняет автоматическое повышение статуса
        проверки: решение должно быть обосновано.
        """

        row = await self.database.fetch_one(
            """
            SELECT *
            FROM genesis_knowledge
            WHERE id = ?
            LIMIT 1
            """,
            (knowledge_id,)
        )

        if not row:
            return {
                "success": False,
                "error": "Запись не найдена"
            }

        record = dict(row)

        if record.get("verification_status") != "verified":
            return {
                "success": False,
                "error": "Запись не имеет статуса verified"
            }

        result = await ASTRA_KNOWLEDGE_HUB.add_knowledge(
            title=record.get("title", ""),
            content=record.get("content", ""),
            category=record.get("category", "general"),
            source=record.get("source", ""),
            confidence=record.get("confidence", 0.0),
            verification_status="verified"
        )

        return {
            "success": bool(result),
            "knowledge_id": result,
            "genesis_id": knowledge_id
        }

    async def status(self):
        if not self.initialized:
            await self.initialize()

        metrics = await self.database.count(
            "evolution_metrics"
        )

        genesis = await self.database.count(
            "genesis_knowledge"
        )

        return {
            "initialized": self.initialized,
            "genesis_records": genesis,
            "evolution_metrics": metrics,
            "mode": "controlled_knowledge_evolution"
        }


ASTRA_EVOLUTION = AstraKnowledgeEvolution()


async def astra_evolution_evaluate():
    return await ASTRA_EVOLUTION.evaluate()


async def astra_evolution_report(limit=30):
    return await ASTRA_EVOLUTION.evolution_report(limit)


async def astra_evolution_stale_review(days=365):
    return await ASTRA_EVOLUTION.stale_knowledge_review(days)


async def astra_evolution_status():
    return await ASTRA_EVOLUTION.status()


async def astra_promote_genesis_knowledge(knowledge_id):
    return await ASTRA_EVOLUTION.promote_genesis_knowledge(
        knowledge_id
    )


# ============================================================
# END OF PART 6/10
# ============================================================

# ============================================================
# NEAI ASTRA 8.0 ULTRA MAX
# PART 7/10 — DATASET BUILDER + EXPORT ENGINE
# ============================================================

import csv
import io


# ============================================================
# DATASET CONFIGURATION
# ============================================================

class AstraDatasetConfig:

    MAX_DATASET_RECORDS = 100000
    MAX_EXPORT_RECORDS = 50000
    MAX_DATASET_NAME = 120
    MAX_CATEGORY_LENGTH = 100
    MAX_QUERY_TERMS = 30

    ALLOWED_FORMATS = {
        "json",
        "jsonl",
        "csv"
    }


# ============================================================
# DATASET NORMALIZER
# ============================================================

class AstraDatasetNormalizer:

    @staticmethod
    def normalize_record(record):
        if not isinstance(record, dict):
            return None

        title = astra_clean_text(
            str(record.get("title") or "")
        )

        content = astra_clean_text(
            str(record.get("content") or "")
        )

        if not title and not content:
            return None

        combined = (
            title + "\n" + content
        ).strip()

        return {
            "title": title,
            "content": content,
            "category": str(
                record.get("category") or "general"
            )[:AstraDatasetConfig.MAX_CATEGORY_LENGTH],
            "source": str(
                record.get("source") or ""
            )[:2000],
            "source_id": str(
                record.get("source_id") or ""
            )[:200],
            "verification_status": str(
                record.get("verification_status") or "unverified"
            ),
            "confidence": max(
                0.0,
                min(
                    1.0,
                    float(record.get("confidence") or 0.0)
                )
            ),
            "content_hash": astra_hash(combined),
            "keywords": astra_extract_keywords(combined),
            "created_at": str(
                record.get("created_at") or astra_now()
            )
        }

    @staticmethod
    def quality_score(record):
        score = 0.0

        title = record.get("title", "")
        content = record.get("content", "")

        if len(title) >= 10:
            score += 15

        if len(content) >= 100:
            score += 25

        if len(content) >= 500:
            score += 15

        if record.get("source"):
            score += 15

        if record.get("source_id"):
            score += 10

        if record.get("verification_status") == "verified":
            score += 15

        if record.get("confidence", 0) >= 0.7:
            score += 5

        return min(score, 100.0)


# ============================================================
# DATASET BUILDER
# ============================================================

class AstraDatasetBuilder:

    def __init__(self):
        self.database = ASTRA_DATABASES["datasets"]
        self.initialized = False
        self.lock = asyncio.Lock()

    async def initialize(self):
        await self.database.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_dataset_records_dataset
            ON dataset_records(dataset_id)
        """)

        await self.database.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_dataset_records_hash
            ON dataset_records(content_hash)
        """)

        await self.database.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_datasets_created
            ON datasets(created_at)
        """)

        self.initialized = True

        await ASTRA_CORE.register_module(
            "dataset_builder",
            {
                "status": "initialized",
                "formats": sorted(
                    AstraDatasetConfig.ALLOWED_FORMATS
                )
            }
        )

        logger.info("ASTRA Dataset Builder initialized")

        return True

    async def _ensure_initialized(self):
        if not self.initialized:
            await self.initialize()

    async def create_dataset(
        self,
        name,
        description="",
        category="general"
    ):
        await self._ensure_initialized()

        name = astra_clean_text(
            str(name or "")
        )[:AstraDatasetConfig.MAX_DATASET_NAME]

        description = astra_clean_text(
            str(description or "")
        )[:2000]

        category = str(
            category or "general"
        )[:AstraDatasetConfig.MAX_CATEGORY_LENGTH]

        if not name:
            return {
                "success": False,
                "error": "Название датасета обязательно"
            }

        dataset_id = astra_generate_id("DATASET")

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
                description,
                category,
                0,
                astra_now(),
                astra_now()
            )
        )

        return {
            "success": True,
            "dataset_id": dataset_id,
            "name": name
        }

    async def get_dataset(self, dataset_id):
        await self._ensure_initialized()

        row = await self.database.fetch_one(
            """
            SELECT *
            FROM datasets
            WHERE id = ?
            LIMIT 1
            """,
            (dataset_id,)
        )

        return dict(row) if row else None

    async def list_datasets(self, limit=50):
        await self._ensure_initialized()

        limit = max(1, min(int(limit), 200))

        rows = await self.database.fetch_all(
            """
            SELECT *
            FROM datasets
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,)
        )

        return [dict(row) for row in rows]

    async def add_record(self, dataset_id, record):
        await self._ensure_initialized()

        normalized = (
            AstraDatasetNormalizer.normalize_record(
                record
            )
        )

        if not normalized:
            return {
                "success": False,
                "error": "Пустая запись"
            }

        async with self.lock:
            dataset = await self.get_dataset(dataset_id)

            if not dataset:
                return {
                    "success": False,
                    "error": "Датасет не найден"
                }

            current_count = int(
                dataset.get("record_count", 0)
            )

            if current_count >= AstraDatasetConfig.MAX_DATASET_RECORDS:
                return {
                    "success": False,
                    "error": "Достигнут лимит записей"
                }

            duplicate = await self.database.fetch_one(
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

            if duplicate:
                return {
                    "success": False,
                    "duplicate": True,
                    "error": "Дубликат записи"
                }

            record_id = astra_generate_id("DREC")

            quality = AstraDatasetNormalizer.quality_score(
                normalized
            )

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
                    content_hash,
                    confidence,
                    verification_status,
                    quality_score,
                    keywords,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    dataset_id,
                    normalized["title"],
                    normalized["content"],
                    normalized["category"],
                    normalized["source"],
                    normalized["source_id"],
                    normalized["content_hash"],
                    normalized["confidence"],
                    normalized["verification_status"],
                    quality,
                    astra_json_dumps(
                        normalized["keywords"]
                    ),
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
                    astra_now(),
                    dataset_id
                )
            )

            return {
                "success": True,
                "record_id": record_id,
                "quality_score": quality
            }

    async def add_many(self, dataset_id, records):
        await self._ensure_initialized()

        statistics = {
            "added": 0,
            "duplicates": 0,
            "invalid": 0,
            "errors": 0
        }

        for record in records:
            try:
                result = await self.add_record(
                    dataset_id,
                    record
                )

                if result.get("success"):
                    statistics["added"] += 1

                elif result.get("duplicate"):
                    statistics["duplicates"] += 1

                else:
                    statistics["invalid"] += 1

            except Exception as error:
                statistics["errors"] += 1

                logger.warning(
                    "Dataset record import failed: %s",
                    error
                )

        return statistics

    async def get_records(
        self,
        dataset_id,
        limit=100,
        offset=0
    ):
        await self._ensure_initialized()

        limit = max(
            1,
            min(int(limit), AstraDatasetConfig.MAX_EXPORT_RECORDS)
        )

        offset = max(0, int(offset))

        rows = await self.database.fetch_all(
            """
            SELECT *
            FROM dataset_records
            WHERE dataset_id = ?
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
            """,
            (
                dataset_id,
                limit,
                offset
            )
        )

        return [dict(row) for row in rows]

    async def search_records(
        self,
        dataset_id,
        query,
        limit=50
    ):
        await self._ensure_initialized()

        query = astra_validate_query(query)

        if not query:
            return []

        words = list(
            AstraDatasetNormalizer.normalize_record({
                "title": query,
                "content": query
            }).get("keywords", [])
        )

        words = words[
            :AstraDatasetConfig.MAX_QUERY_TERMS
        ]

        if not words:
            return []

        conditions = []
        params = []

        for word in words:
            conditions.append(
                "(title LIKE ? OR content LIKE ? OR keywords LIKE ?)"
            )

            pattern = "%" + word + "%"

            params.extend([
                pattern,
                pattern,
                pattern
            ])

        sql = f"""
            SELECT *
            FROM dataset_records
            WHERE dataset_id = ?
              AND ({" OR ".join(conditions)})
            ORDER BY quality_score DESC, created_at DESC
            LIMIT ?
        """

        params.insert(0, dataset_id)
        params.append(max(1, min(int(limit), 100)))

        rows = await self.database.fetch_all(
            sql,
            tuple(params)
        )

        return [dict(row) for row in rows]

    async def delete_record(self, dataset_id, record_id):
        await self._ensure_initialized()

        result = await self.database.execute(
            """
            DELETE FROM dataset_records
            WHERE id = ?
              AND dataset_id = ?
            """,
            (
                record_id,
                dataset_id
            )
        )

        if result.get("rowcount", 0) > 0:
            await self.database.execute(
                """
                UPDATE datasets
                SET record_count = MAX(record_count - 1, 0),
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    astra_now(),
                    dataset_id
                )
            )

            return True

        return False

    async def statistics(self):
        await self._ensure_initialized()

        datasets_count = await self.database.count(
            "datasets"
        )

        records_count = await self.database.count(
            "dataset_records"
        )

        quality = await self.database.fetch_one(
            """
            SELECT
                AVG(quality_score) AS average_quality,
                AVG(confidence) AS average_confidence
            FROM dataset_records
            """
        )

        return {
            "datasets": datasets_count,
            "records": records_count,
            "average_quality": (
                round(float(quality["average_quality"] or 0), 2)
                if quality else 0
            ),
            "average_confidence": (
                round(float(quality["average_confidence"] or 0), 3)
                if quality else 0
            )
        }


# ============================================================
# DATASET EXPORT ENGINE
# ============================================================

class AstraDatasetExporter:

    def __init__(self):
        self.database = ASTRA_DATABASES["datasets"]
        self.initialized = False
        self.lock = asyncio.Lock()

    async def export(
        self,
        dataset_id,
        file_format="json",
        limit=10000
    ):
        file_format = str(
            file_format or "json"
        ).lower().strip()

        if file_format not in AstraDatasetConfig.ALLOWED_FORMATS:
            return {
                "success": False,
                "error": "Неподдерживаемый формат"
            }

        dataset = await ASTRA_DATASETS.get_dataset(
            dataset_id
        )

        if not dataset:
            return {
                "success": False,
                "error": "Датасет не найден"
            }

        limit = max(
            1,
            min(
                int(limit),
                AstraDatasetConfig.MAX_EXPORT_RECORDS
            )
        )

        records = await ASTRA_DATASETS.get_records(
            dataset_id,
            limit=limit
        )

        export_records = []

        for record in records:
            item = dict(record)

            try:
                item["keywords"] = json.loads(
                    item.get("keywords") or "[]"
                )
            except Exception:
                item["keywords"] = []

            export_records.append(item)

        if file_format == "json":
            content = json.dumps(
                {
                    "dataset": dataset,
                    "record_count": len(export_records),
                    "records": export_records
                },
                ensure_ascii=False,
                indent=2
            )

            extension = "json"

        elif file_format == "jsonl":
            content = "\n".join(
                json.dumps(
                    item,
                    ensure_ascii=False
                )
                for item in export_records
            )

            extension = "jsonl"

        else:
            output = io.StringIO()

            if export_records:
                writer = csv.DictWriter(
                    output,
                    fieldnames=list(export_records[0].keys()),
                    extrasaction="ignore"
                )

                writer.writeheader()

                for item in export_records:
                    item = dict(item)

                    item["keywords"] = json.dumps(
                        item.get("keywords", []),
                        ensure_ascii=False
                    )

                    writer.writerow(item)

            content = output.getvalue()

            extension = "csv"

        filename = astra_safe_filename(
            dataset.get("name", "astra_dataset")
        )

        filename = (
            f"{filename}_{dataset_id}.{extension}"
        )

        export_path = (
            Config.EXPORT_DIR / filename
        )

        # Экспорт ограничен заданным лимитом.
        # Создаём файл через временный файл,
        # чтобы не оставлять частично записанный результат.
        temporary_path = export_path.with_suffix(
            export_path.suffix + ".tmp"
        )

        try:
            temporary_path.write_text(
                content,
                encoding="utf-8"
            )

            temporary_path.replace(export_path)

        except Exception:
            if temporary_path.exists():
                temporary_path.unlink(missing_ok=True)

            raise

        export_id = astra_generate_id("EXPORT")

        await self.database.execute(
            """
            INSERT INTO dataset_exports (
                id,
                dataset_id,
                file_format,
                file_path,
                record_count,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                export_id,
                dataset_id,
                file_format,
                str(export_path),
                len(export_records),
                astra_now()
            )
        )

        return {
            "success": True,
            "export_id": export_id,
            "dataset_id": dataset_id,
            "format": file_format,
            "record_count": len(export_records),
            "filename": filename,
            "path": str(export_path)
        }

    async def export_history(self, dataset_id=None, limit=30):
        limit = max(1, min(int(limit), 100))

        if dataset_id:
            rows = await self.database.fetch_all(
                """
                SELECT *
                FROM dataset_exports
                WHERE dataset_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (dataset_id, limit)
            )
        else:
            rows = await self.database.fetch_all(
                """
                SELECT *
                FROM dataset_exports
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,)
            )

        return [dict(row) for row in rows]


# ============================================================
# IMPORT FROM ASTRA KNOWLEDGE DATABASES
# ============================================================

class AstraDatasetKnowledgeImporter:

    async def import_main_knowledge(
        self,
        dataset_id,
        limit=1000
    ):
        rows = await ASTRA_DATABASES[
            "main"
        ].fetch_all(
            """
            SELECT *
            FROM knowledge
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (max(1, min(int(limit), 5000)),)
        )

        records = []

        for row in rows:
            records.append({
                "title": row["title"],
                "content": row["content"],
                "category": row["category"],
                "source": row["source"],
                "source_id": row["source"],
                "confidence": row["confidence"],
                "verification_status": row["verification_status"],
                "created_at": row["created_at"]
            })

        return await ASTRA_DATASETS.add_many(
            dataset_id,
            records
        )

    async def import_genesis_knowledge(
        self,
        dataset_id,
        limit=1000
    ):
        rows = await ASTRA_DATABASES[
            "genesis"
        ].fetch_all(
            """
            SELECT *
            FROM genesis_knowledge
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (max(1, min(int(limit), 5000)),)
        )

        records = []

        for row in rows:
            records.append({
                "title": row["title"],
                "content": row["content"],
                "category": row["category"],
                "source": row["source"],
                "source_id": row["source"],
                "confidence": row["confidence"],
                "verification_status": row["verification_status"],
                "created_at": row["created_at"]
            })

        return await ASTRA_DATASETS.add_many(
            dataset_id,
            records
        )


# ============================================================
# GLOBAL INSTANCES
# ============================================================

ASTRA_DATASETS = AstraDatasetBuilder()

ASTRA_DATASET_EXPORTER = AstraDatasetExporter()

ASTRA_DATASET_IMPORTER = AstraDatasetKnowledgeImporter()


# ============================================================
# PUBLIC API
# ============================================================

async def astra_create_dataset(
    name,
    description="",
    category="general"
):
    return await ASTRA_DATASETS.create_dataset(
        name,
        description,
        category
    )


async def astra_add_dataset_record(dataset_id, record):
    return await ASTRA_DATASETS.add_record(
        dataset_id,
        record
    )


async def astra_add_dataset_records(dataset_id, records):
    return await ASTRA_DATASETS.add_many(
        dataset_id,
        records
    )


async def astra_list_datasets(limit=50):
    return await ASTRA_DATASETS.list_datasets(limit)


async def astra_dataset_records(
    dataset_id,
    limit=100,
    offset=0
):
    return await ASTRA_DATASETS.get_records(
        dataset_id,
        limit,
        offset
    )


async def astra_search_dataset(
    dataset_id,
    query,
    limit=50
):
    return await ASTRA_DATASETS.search_records(
        dataset_id,
        query,
        limit
    )


async def astra_export_dataset(
    dataset_id,
    file_format="json",
    limit=10000
):
    return await ASTRA_DATASET_EXPORTER.export(
        dataset_id,
        file_format,
        limit
    )


async def astra_dataset_export_history(
    dataset_id=None,
    limit=30
):
    return await ASTRA_DATASET_EXPORTER.export_history(
        dataset_id,
        limit
    )


async def astra_dataset_statistics():
    return await ASTRA_DATASETS.statistics()


async def astra_dataset_import_main(
    dataset_id,
    limit=1000
):
    return await ASTRA_DATASET_IMPORTER.import_main_knowledge(
        dataset_id,
        limit
    )


async def astra_dataset_import_genesis(
    dataset_id,
    limit=1000
):
    return await ASTRA_DATASET_IMPORTER.import_genesis_knowledge(
        dataset_id,
        limit
    )


async def astra_initialize_dataset_system():
    return await ASTRA_DATASETS.initialize()


# ============================================================
# END OF PART 7/10
# ============================================================

# ============================================================
# NEAI ASTRA 8.0 ULTRA MAX
# PART 8/10 — TELEGRAM INTERFACE
# ============================================================

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    BotCommand
)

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
# TELEGRAM CONFIGURATION
# ============================================================

class AstraTelegramConfig:

    BOT_NAME = "NEAI ASTRA 8.0 ULTRA MAX"

    MAX_TELEGRAM_TEXT = 3900
    MAX_SEARCH_RESULTS = 20

    CALLBACK_PREFIX = "astra:"
    ADMIN_ONLY_COMMANDS = {
        "backup",
        "health",
        "admin",
        "evolution"
    }


# ============================================================
# TELEGRAM MESSAGE HELPERS
# ============================================================

def astra_telegram_escape(text):
    return html.escape(
        str(text or ""),
        quote=False
    )


def astra_telegram_chunks(text, limit=None):
    text = str(text or "")

    limit = limit or AstraTelegramConfig.MAX_TELEGRAM_TEXT

    chunks = []

    while len(text) > limit:
        split_at = text.rfind("\n", 0, limit)

        if split_at < 1:
            split_at = limit

        chunks.append(text[:split_at])

        text = text[split_at:].lstrip()

    if text:
        chunks.append(text)

    return chunks


async def astra_telegram_send(
    update,
    text,
    reply_markup=None,
    parse_mode=ParseMode.HTML
):
    chunks = astra_telegram_chunks(text)

    if not chunks:
        chunks = ["Пустой результат."]

    for index, chunk in enumerate(chunks):
        markup = (
            reply_markup
            if index == 0
            else None
        )

        if update.callback_query:
            await update.callback_query.message.reply_text(
                chunk,
                reply_markup=markup,
                parse_mode=parse_mode
            )
        elif update.effective_message:
            await update.effective_message.reply_text(
                chunk,
                reply_markup=markup,
                parse_mode=parse_mode
            )


def astra_telegram_user_id(update):
    user = update.effective_user

    if not user:
        return None

    return str(user.id)


def astra_telegram_is_admin(update):
    user_id = astra_telegram_user_id(update)

    if not user_id:
        return False

    try:
        return int(user_id) in Config.get_admin_ids()
    except Exception:
        return False


async def astra_telegram_require_admin(update):
    if astra_telegram_is_admin(update):
        return True

    await astra_telegram_send(
        update,
        "<b>Доступ запрещён.</b>\n"
        "Эта команда доступна только администратору."
    )

    return False


# ============================================================
# MAIN MENU
# ============================================================

def astra_telegram_main_keyboard():
    keyboard = [
        [
            InlineKeyboardButton(
                "🧠 Анализ ASTRA",
                callback_data="astra:analyze"
            ),
            InlineKeyboardButton(
                "🔎 Научный поиск",
                callback_data="astra:research"
            )
        ],
        [
            InlineKeyboardButton(
                "📚 База знаний",
                callback_data="astra:knowledge"
            ),
            InlineKeyboardButton(
                "⚖️ Truth Engine",
                callback_data="astra:truth"
            )
        ],
        [
            InlineKeyboardButton(
                "🤖 Шесть агентов",
                callback_data="astra:agents"
            ),
            InlineKeyboardButton(
                "📊 Статистика",
                callback_data="astra:stats"
            )
        ],
        [
            InlineKeyboardButton(
                "🧬 Knowledge Evolution",
                callback_data="astra:evolution"
            ),
            InlineKeyboardButton(
                "📦 Dataset Builder",
                callback_data="astra:datasets"
            )
        ],
        [
            InlineKeyboardButton(
                "ℹ️ О системе",
                callback_data="astra:about"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


async def astra_telegram_start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user = update.effective_user

    username = (
        user.first_name
        if user
        else "пользователь"
    )

    text = (
        "<b>NEAI ASTRA 8.0 ULTRA MAX</b>\n\n"
        "Интеллектуальная исследовательская система.\n\n"
        "🧠 ASTRA CORE\n"
        "🔎 Scientific Research Engine\n"
        "📚 Knowledge Intelligence\n"
        "⚖️ Unified Truth Engine\n"
        "🤖 Multi-Agent System\n"
        "🧬 Knowledge Evolution\n"
        "📊 Dataset Builder\n\n"
        "Выберите функцию в меню или отправьте "
        "исследовательский запрос сообщением.\n\n"
        f"Добро пожаловать, {astra_telegram_escape(username)}!"
    )

    await astra_telegram_send(
        update,
        text,
        reply_markup=astra_telegram_main_keyboard()
    )


async def astra_telegram_help(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    text = (
        "<b>КОМАНДЫ NEAI ASTRA 8.0</b>\n\n"
        "/start — главное меню\n"
        "/help — список команд\n"
        "/research запрос — научный поиск\n"
        "/analyze запрос — анализ шестью агентами\n"
        "/truth запрос — Unified Truth Engine\n"
        "/knowledge запрос — поиск в базе знаний\n"
        "/add текст — добавить знание\n"
        "/agents — состояние агентов\n"
        "/stats — статистика системы\n"
        "/datasets — список датасетов\n"
        "/dataset_create название — создать датасет\n"
        "/health — диагностика администратора\n"
        "/evolution — развитие базы знаний\n\n"
        "<b>Пример:</b>\n"
        "<code>/research artificial intelligence</code>\n\n"
        "<code>/analyze quantum computing</code>\n\n"
        "<code>/knowledge neural networks</code>"
    )

    await astra_telegram_send(update, text)


# ============================================================
# RESEARCH COMMAND
# ============================================================

async def astra_telegram_research(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = " ".join(
        context.args
    ).strip()

    if not query:
        await astra_telegram_send(
            update,
            "Использование:\n"
            "<code>/research ваш запрос</code>"
        )
        return

    query = astra_validate_query(query)

    if not query:
        await astra_telegram_send(
            update,
            "Некорректный запрос."
        )
        return

    await astra_telegram_send(
        update,
        "🔎 <b>ASTRA выполняет научный поиск...</b>"
    )

    try:
        sources = await ASTRA_SOURCES.search(
            query,
            limit=AstraTelegramConfig.MAX_SEARCH_RESULTS
        )

        if not sources:
            await astra_telegram_send(
                update,
                "По этому запросу источники не найдены."
            )
            return

        lines = [
            "<b>ASTRA SCIENTIFIC SEARCH</b>",
            "",
            f"<b>Запрос:</b> {astra_telegram_escape(query)}",
            f"<b>Найдено:</b> {len(sources)}",
            ""
        ]

        for index, source in enumerate(sources[:15], 1):
            title = astra_telegram_escape(
                source.get("title", "Без названия")
            )

            year = astra_telegram_escape(
                source.get("year", "")
            )

            provider = astra_telegram_escape(
                source.get("provider", "")
            )

            url = str(
                source.get("url") or ""
            ).strip()

            lines.append(
                f"<b>{index}. {title}</b>"
            )

            if year:
                lines.append(f"Год: {year}")

            if provider:
                lines.append(f"Источник: {provider}")

            if url.startswith(("https://", "http://")):
                safe_url = html.escape(url, quote=True)

                lines.append(
                    f'<a href="{safe_url}">Открыть публикацию</a>'
                )

            lines.append("")

        await astra_telegram_send(
            update,
            "\n".join(lines)
        )

    except Exception as error:
        logger.exception(
            "Telegram research failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Ошибка научного поиска. "
            "Проверьте доступность интернет-источников."
        )


# ============================================================
# MULTI-AGENT ANALYSIS COMMAND
# ============================================================

async def astra_telegram_analyze(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = " ".join(
        context.args
    ).strip()

    if not query:
        await astra_telegram_send(
            update,
            "Использование:\n"
            "<code>/analyze ваш запрос</code>"
        )
        return

    query = astra_validate_query(query)

    if not query:
        await astra_telegram_send(
            update,
            "Некорректный запрос."
        )
        return

    await astra_telegram_send(
        update,
        "🤖 <b>ASTRA MULTI-AGENT SYSTEM</b>\n\n"
        "Шесть агентов начинают совместный анализ..."
    )

    try:
        result = await ASTRA_AGENTS.analyze(query)

        if not result.get("success"):
            await astra_telegram_send(
                update,
                "Не удалось выполнить анализ."
            )
            return

        final = result.get("final", {})

        lines = [
            "<b>NEAI ASTRA — РЕЗУЛЬТАТ АНАЛИЗА</b>",
            "",
            f"<b>Запрос:</b> {astra_telegram_escape(query)}",
            f"Источников: {len(result.get('sources', []))}",
            f"Время обработки: {result.get('duration', 0)} сек.",
            "",
            "<b>Оценка результата:</b>",
            astra_telegram_escape(
                final.get("reliability", "unknown")
            ),
            "",
            astra_telegram_escape(
                final.get("conclusion", "")
            )
        ]

        truth = result.get("truth", {})

        if truth.get("success"):
            summary = truth.get("summary", {})

            lines.extend([
                "",
                "<b>UNIFIED TRUTH ENGINE</b>",
                f"Групп утверждений: {summary.get('claim_groups', 0)}",
                f"Потенциальных противоречий: {summary.get('potential_conflicts', 0)}"
            ])

        await astra_telegram_send(
            update,
            "\n".join(lines)
        )

    except Exception as error:
        logger.exception(
            "Multi-agent analysis failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Ошибка многоагентного анализа."
        )


# ============================================================
# TRUTH ENGINE COMMAND
# ============================================================

async def astra_telegram_truth(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = " ".join(
        context.args
    ).strip()

    if not query:
        await astra_telegram_send(
            update,
            "Использование:\n"
            "<code>/truth ваш запрос</code>"
        )
        return

    await astra_telegram_send(
        update,
        "⚖️ <b>UNIFIED TRUTH ENGINE</b>\n"
        "Извлекаю и сопоставляю утверждения..."
    )

    try:
        result = await ASTRA_TRUTH_ENGINE.analyze(query)

        report = astra_format_truth_report(result)

        await astra_telegram_send(
            update,
            report
        )

    except Exception as error:
        logger.exception(
            "Truth analysis failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Ошибка анализа доказательств."
        )


# ============================================================
# KNOWLEDGE SEARCH COMMAND
# ============================================================

async def astra_telegram_knowledge(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = " ".join(
        context.args
    ).strip()

    if not query:
        await astra_telegram_send(
            update,
            "Использование:\n"
            "<code>/knowledge ваш запрос</code>"
        )
        return

    try:
        results = await ASTRA_KNOWLEDGE_HUB.search_all(
            query,
            limit=20
        )

        if not results:
            await astra_telegram_send(
                update,
                "В базах знаний пока ничего не найдено."
            )
            return

        lines = [
            "<b>ASTRA KNOWLEDGE INTELLIGENCE</b>",
            "",
            f"Найдено записей: {len(results)}",
            ""
        ]

        for index, item in enumerate(results[:15], 1):
            title = astra_telegram_escape(
                item.get("title", "Без названия")
            )

            category = astra_telegram_escape(
                item.get("category", "general")
            )

            content = astra_telegram_escape(
                astra_clip(item.get("content", ""), 250)
            )

            database = astra_telegram_escape(
                item.get("database", "unknown")
            )

            lines.extend([
                f"<b>{index}. {title}</b>",
                f"Категория: {category}",
                f"База: {database}",
                content,
                ""
            ])

        await astra_telegram_send(
            update,
            "\n".join(lines)
        )

    except Exception as error:
        logger.exception(
            "Knowledge search failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Ошибка поиска по базе знаний."
        )


# ============================================================
# ADD KNOWLEDGE COMMAND
# ============================================================

async def astra_telegram_add(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if not await astra_telegram_require_admin(update):
        return

    content = " ".join(
        context.args
    ).strip()

    if len(content) < 20:
        await astra_telegram_send(
            update,
            "Укажите более подробное знание.\n"
            "Минимум 20 символов."
        )
        return

    try:
        result = await ASTRA_KNOWLEDGE_HUB.add_knowledge(
            title=astra_clip(content, 150),
            content=content,
            category="manual",
            source="telegram_admin",
            confidence=0.5,
            verification_status="unverified"
        )

        if result:
            await astra_telegram_send(
                update,
                "📚 <b>Запись добавлена.</b>\n\n"
                f"ID: <code>{astra_telegram_escape(result)}</code>\n"
                "Статус: unverified"
            )
        else:
            await astra_telegram_send(
                update,
                "Запись не добавлена: возможно, дубликат."
            )

    except Exception as error:
        logger.exception(
            "Knowledge insertion failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Ошибка добавления знания."
        )


# ============================================================
# AGENT STATUS COMMAND
# ============================================================

async def astra_telegram_agents(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    try:
        status = await astra_agent_status()

        lines = [
            "<b>ASTRA MULTI-AGENT STATUS</b>",
            ""
        ]

        for key, agent in status["agents"].items():
            lines.extend([
                f"<b>{astra_telegram_escape(agent['name'])}</b>",
                f"Роль: {astra_telegram_escape(agent['role'])}",
                f"Запусков: {agent['calls']}",
                f"Ошибок: {agent['errors']}",
                ""
            ])

        await astra_telegram_send(
            update,
            "\n".join(lines)
        )

    except Exception as error:
        logger.exception(
            "Agent status failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Не удалось получить состояние агентов."
        )


# ============================================================
# SYSTEM STATISTICS
# ============================================================

async def astra_telegram_stats(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    try:
        source_stats = await ASTRA_SOURCES.statistics()

        knowledge_stats = await ASTRA_KNOWLEDGE_HUB.statistics()

        dataset_stats = await ASTRA_DATASETS.statistics()

        truth_stats = await ASTRA_TRUTH_ENGINE.statistics()

        genesis_count = await ASTRA_DATABASES[
            "genesis"
        ].count("genesis_knowledge")

        lines = [
            "<b>NEAI ASTRA 8.0 — STATISTICS</b>",
            "",
            "<b>Источники</b>",
            f"Сохранено: {source_stats.get('total', 0)}",
            f"Цель: {Config.SOURCE_TARGET}",
            "",
            "<b>Базы знаний</b>",
            f"Основная база: {knowledge_stats.get('main_knowledge', 0)}",
            f"Genesis: {genesis_count}",
            f"Цель: {Config.KNOWLEDGE_TARGET}",
            "",
            "<b>Unified Truth Engine</b>",
            f"Утверждения: {truth_stats.get('claims', 0)}",
            f"Связи: {truth_stats.get('source_links', 0)}",
            "",
            "<b>Dataset Builder</b>",
            f"Датасеты: {dataset_stats.get('datasets', 0)}",
            f"Записи: {dataset_stats.get('records', 0)}"
        ]

        await astra_telegram_send(
            update,
            "\n".join(lines)
        )

    except Exception as error:
        logger.exception(
            "Statistics command failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Ошибка получения статистики."
        )


# ============================================================
# EVOLUTION COMMAND
# ============================================================

async def astra_telegram_evolution(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if not await astra_telegram_require_admin(update):
        return

    try:
        report = await ASTRA_EVOLUTION.evaluate()

        sources = report["sources"]

        lines = [
            "<b>ASTRA KNOWLEDGE EVOLUTION</b>",
            "",
            f"Источники: {sources.get('total', 0)}",
            f"Цель источников: {Config.SOURCE_TARGET}",
            f"Основная база знаний: {report['main_knowledge'].get('main_knowledge', 0)}",
            f"Genesis: {report['genesis_knowledge']}",
            "",
            "Система отслеживает накопление знаний "
            "и сохраняет метрики развития."
        ]

        await astra_telegram_send(
            update,
            "\n".join(lines)
        )

    except Exception as error:
        logger.exception(
            "Evolution command failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Ошибка Knowledge Evolution."
        )


# ============================================================
# DATASET COMMANDS
# ============================================================

async def astra_telegram_datasets(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    try:
        datasets = await ASTRA_DATASETS.list_datasets(
            limit=30
        )

        if not datasets:
            await astra_telegram_send(
                update,
                "Датасетов пока нет.\n\n"
                "Создать: <code>/dataset_create название</code>"
            )
            return

        lines = [
            "<b>ASTRA DATASET BUILDER</b>",
            ""
        ]

        for dataset in datasets:
            lines.extend([
                f"<b>{astra_telegram_escape(dataset['name'])}</b>",
                f"ID: <code>{astra_telegram_escape(dataset['id'])}</code>",
                f"Записей: {dataset.get('record_count', 0)}",
                ""
            ])

        await astra_telegram_send(
            update,
            "\n".join(lines)
        )

    except Exception as error:
        logger.exception(
            "Dataset listing failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Ошибка получения датасетов."
        )


async def astra_telegram_dataset_create(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if not await astra_telegram_require_admin(update):
        return

    name = " ".join(
        context.args
    ).strip()

    if not name:
        await astra_telegram_send(
            update,
            "Использование:\n"
            "<code>/dataset_create название</code>"
        )
        return

    try:
        result = await ASTRA_DATASETS.create_dataset(
            name=name,
            description="Created through Telegram",
            category="general"
        )

        if result.get("success"):
            await astra_telegram_send(
                update,
                "📦 <b>Датасет создан.</b>\n\n"
                f"Название: {astra_telegram_escape(name)}\n"
                f"ID: <code>{astra_telegram_escape(result['dataset_id'])}</code>"
            )
        else:
            await astra_telegram_send(
                update,
                astra_telegram_escape(result.get("error"))
            )

    except Exception as error:
        logger.exception(
            "Dataset creation failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Ошибка создания датасета."
        )


# ============================================================
# HEALTH COMMAND
# ============================================================

async def astra_telegram_health(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if not await astra_telegram_require_admin(update):
        return

    try:
        core = await ASTRA_CORE.status()

        databases = await astra_database_health()

        lines = [
            "<b>ASTRA SYSTEM HEALTH</b>",
            "",
            f"Версия: {ASTRA_VERSION}",
            f"Режим: {astra_telegram_escape(astra_runtime_mode())}",
            f"Модули: {len(core.get('modules', {}))}",
            ""
        ]

        for name, status in databases.items():
            lines.append(
                f"{astra_telegram_escape(name)}: "
                f"{astra_telegram_escape(status.get('status', 'unknown'))}"
            )

        await astra_telegram_send(
            update,
            "\n".join(lines)
        )

    except Exception as error:
        logger.exception(
            "Health command failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Ошибка диагностики."
        )


# ============================================================
# ABOUT COMMAND
# ============================================================

async def astra_telegram_about(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    text = (
        "<b>NEAI ASTRA 8.0 ULTRA MAX</b>\n\n"
        "Автономная исследовательская система.\n\n"
        "<b>Архитектура:</b>\n"
        "• ASTRA CORE\n"
        "• 5 SQLite-баз\n"
        "• Scientific Sources Engine\n"
        "• Knowledge Intelligence\n"
        "• Unified Truth Engine\n"
        "• 6 алгоритмических агентов\n"
        "• Knowledge Evolution\n"
        "• Dataset Builder\n\n"
        "<b>Внешние AI API:</b> отключены.\n"
        "<b>Научные источники:</b> публичные интернет-каталоги.\n\n"
        "Для поиска нужен доступ к интернету. "
        "Локальное ядро не является полноценной LLM."
    )

    await astra_telegram_send(update, text)


# ============================================================
# CALLBACK MENU HANDLER
# ============================================================

async def astra_telegram_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query

    await query.answer()

    action = str(
        query.data or ""
    ).replace(
        AstraTelegramConfig.CALLBACK_PREFIX,
        "",
        1
    )

    if action == "analyze":
        await query.message.reply_text(
            "Отправьте запрос командой:\n"
            "<code>/analyze ваш запрос</code>",
            parse_mode=ParseMode.HTML
        )

    elif action == "research":
        await query.message.reply_text(
            "Отправьте запрос командой:\n"
            "<code>/research ваш запрос</code>",
            parse_mode=ParseMode.HTML
        )

    elif action == "knowledge":
        await query.message.reply_text(
            "Отправьте запрос командой:\n"
            "<code>/knowledge ваш запрос</code>",
            parse_mode=ParseMode.HTML
        )

    elif action == "truth":
        await query.message.reply_text(
            "Отправьте запрос командой:\n"
            "<code>/truth ваш запрос</code>",
            parse_mode=ParseMode.HTML
        )

    elif action == "agents":
        await astra_telegram_agents(update, context)

    elif action == "stats":
        await astra_telegram_stats(update, context)

    elif action == "evolution":
        await astra_telegram_evolution(update, context)

    elif action == "datasets":
        await astra_telegram_datasets(update, context)

    elif action == "about":
        await astra_telegram_about(update, context)

    else:
        await query.message.reply_text(
            "Неизвестный пункт меню."
        )


# ============================================================
# FREE TEXT HANDLER
# ============================================================

async def astra_telegram_text(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if not update.effective_message:
        return

    message = update.effective_message.text or ""

    query = astra_validate_query(message)

    if not query:
        await astra_telegram_send(
            update,
            "Отправьте текстовый исследовательский запрос."
        )
        return

    await astra_telegram_send(
        update,
        "🧠 <b>ASTRA приняла запрос.</b>\n\n"
        "Запускаю многоагентный анализ..."
    )

    try:
        result = await ASTRA_AGENTS.analyze(query)

        final = result.get("final", {})

        if not result.get("success"):
            await astra_telegram_send(
                update,
                "Не удалось обработать запрос."
            )
            return

        lines = [
            "<b>ASTRA ANALYSIS</b>",
            "",
            f"<b>Запрос:</b> {astra_telegram_escape(query)}",
            f"Источников: {len(result.get('sources', []))}",
            f"Время: {result.get('duration', 0)} сек.",
            "",
            astra_telegram_escape(
                final.get("conclusion", "")
            ),
            "",
            "<b>Статус:</b> "
            + astra_telegram_escape(
                final.get("reliability", "unknown")
            )
        ]

        await astra_telegram_send(
            update,
            "\n".join(lines)
        )

    except Exception as error:
        logger.exception(
            "Free text processing failed: %s",
            error
        )

        await astra_telegram_send(
            update,
            "Ошибка обработки запроса."
        )


# ============================================================
# TELEGRAM COMMAND REGISTRATION
# ============================================================

async def astra_telegram_register_commands(application):
    commands = [
        BotCommand("start", "Главное меню"),
        BotCommand("help", "Помощь"),
        BotCommand("research", "Научный поиск"),
        BotCommand("analyze", "Многоагентный анализ"),
        BotCommand("truth", "Проверка утверждений"),
        BotCommand("knowledge", "Поиск базы знаний"),
        BotCommand("add", "Добавить знание"),
        BotCommand("agents", "Статус агентов"),
        BotCommand("stats", "Статистика"),
        BotCommand("datasets", "Датасеты"),
        BotCommand("dataset_create", "Создать датасет"),
        BotCommand("evolution", "Knowledge Evolution"),
        BotCommand("health", "Диагностика")
    ]

    await application.bot.set_my_commands(
        commands
    )


# ============================================================
# TELEGRAM ERROR HANDLER
# ============================================================

async def astra_telegram_error(
    update: object,
    context: ContextTypes.DEFAULT_TYPE
):
    error = context.error

    logger.error(
        "Telegram application error: %s",
        error,
        exc_info=(
            type(error),
            error,
            error.__traceback__
        ) if error else None
    )


# ============================================================
# APPLICATION BUILDER
# ============================================================

def astra_build_telegram_application():
    if not Config.BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN не задан. "
            "Добавьте токен Telegram-бота в переменные окружения."
        )

    application = (
        Application.builder()
        .token(Config.BOT_TOKEN)
        .build()
    )

    application.add_handler(
        CommandHandler(
            "start",
            astra_telegram_start
        )
    )

    application.add_handler(
        CommandHandler(
            "help",
            astra_telegram_help
        )
    )

    application.add_handler(
        CommandHandler(
            "research",
            astra_telegram_research
        )
    )

    application.add_handler(
        CommandHandler(
            "analyze",
            astra_telegram_analyze
        )
    )

    application.add_handler(
        CommandHandler(
            "truth",
            astra_telegram_truth
        )
    )

    application.add_handler(
        CommandHandler(
            "knowledge",
            astra_telegram_knowledge
        )
    )

    application.add_handler(
        CommandHandler(
            "add",
            astra_telegram_add
        )
    )

    application.add_handler(
        CommandHandler(
            "agents",
            astra_telegram_agents
        )
    )

    application.add_handler(
        CommandHandler(
            "stats",
            astra_telegram_stats
        )
    )

    application.add_handler(
        CommandHandler(
            "evolution",
            astra_telegram_evolution
        )
    )

    application.add_handler(
        CommandHandler(
            "datasets",
            astra_telegram_datasets
        )
    )

    application.add_handler(
        CommandHandler(
            "dataset_create",
            astra_telegram_dataset_create
        )
    )

    application.add_handler(
        CommandHandler(
            "health",
            astra_telegram_health
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            astra_telegram_callback,
            pattern=r"^astra:"
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            astra_telegram_text
        )
    )

    application.add_error_handler(
        astra_telegram_error
    )

    return application


# ============================================================
# TELEGRAM INITIALIZATION
# ============================================================

async def astra_initialize_telegram(application):
    await astra_telegram_register_commands(
        application
    )

    logger.info(
        "ASTRA Telegram commands registered"
    )

    return True


# ============================================================
# END OF PART 8/10
# ============================================================

# ============================================================
# NEAI ASTRA 8.0 ULTRA MAX
# PART 9/10
# SECURITY + BACKUP + SYSTEM DIAGNOSTICS
# ============================================================

import shutil
import platform
from collections import defaultdict


# ============================================================
# 1. SECURITY CONFIGURATION
# ============================================================

class AstraSecurityConfig:

    # Облегчённые ограничения
    MAX_REQUESTS_PER_MINUTE = 30
    MAX_REQUESTS_PER_HOUR = 500

    MAX_ACTIVE_USERS = 5000

    MAX_QUERY_LENGTH = 5000
    MAX_TEXT_LENGTH = 30000

    MAX_BACKUP_FILES = 20

    LOCKOUT_SECONDS = 300
    MAX_FAILED_ACTIONS = 10

    ALLOWED_EXPORT_FORMATS = {
        "json",
        "jsonl",
        "csv"
    }


# ============================================================
# 2. REQUEST RATE LIMITER
# ============================================================

class AstraRateLimiter:

    def __init__(self):
        self.requests = defaultdict(list)
        self.lock = asyncio.Lock()

    async def check(self, user_id):

        now = time.time()
        user_id = str(user_id)

        async with self.lock:

            history = self.requests[user_id]

            history[:] = [
                timestamp
                for timestamp in history
                if now - timestamp < 3600
            ]

            minute_count = sum(
                1
                for timestamp in history
                if now - timestamp < 60
            )

            hour_count = len(history)

            if minute_count >= AstraSecurityConfig.MAX_REQUESTS_PER_MINUTE:

                return {
                    "allowed": False,
                    "reason": "minute_limit",
                    "retry_after": 60
                }

            if hour_count >= AstraSecurityConfig.MAX_REQUESTS_PER_HOUR:

                return {
                    "allowed": False,
                    "reason": "hour_limit",
                    "retry_after": 3600
                }

            history.append(now)

            return {
                "allowed": True,
                "minute_count": minute_count + 1,
                "hour_count": hour_count + 1
            }

    async def cleanup(self):

        now = time.time()

        async with self.lock:

            expired = []

            for user_id, history in self.requests.items():

                history[:] = [
                    timestamp
                    for timestamp in history
                    if now - timestamp < 3600
                ]

                if not history:
                    expired.append(user_id)

            for user_id in expired:
                self.requests.pop(user_id, None)


ASTRA_RATE_LIMITER = AstraRateLimiter()


# ============================================================
# 3. SECURITY AUDIT
# ============================================================

class AstraSecurityAudit:

    def __init__(self):

        self.events = []
        self.max_events = 1000

    def record(
        self,
        event,
        user_id=None,
        details=None,
        severity="info"
    ):

        record = {
            "id": astra_generate_id("AUDIT"),
            "event": str(event)[:150],

            "user_id": (
                str(user_id)[:100]
                if user_id is not None
                else None
            ),

            "details": details or {},
            "severity": severity,
            "created_at": astra_now()
        }

        self.events.append(record)

        self.events = self.events[
            -self.max_events:
        ]

        if severity == "critical":

            logger.critical(
                "SECURITY EVENT: %s",
                record
            )

        elif severity == "warning":

            logger.warning(
                "SECURITY EVENT: %s",
                record
            )

        else:

            logger.info(
                "SECURITY EVENT: %s",
                record
            )

        return record

    def recent(self, limit=50):

        limit = max(
            1,
            min(int(limit), 200)
        )

        return list(
            reversed(self.events[-limit:])
        )


ASTRA_SECURITY_AUDIT = AstraSecurityAudit()


# ============================================================
# 4. ACCESS CONTROL
# ============================================================

class AstraAccessControl:

    @staticmethod
    def user_id(update):

        user = update.effective_user

        if not user:
            return None

        return str(user.id)

    @staticmethod
    def is_admin(update):

        return astra_telegram_is_admin(update)

    @staticmethod
    def can_access(update, permission="user"):

        if permission == "admin":

            return AstraAccessControl.is_admin(update)

        if permission == "user":

            return update.effective_user is not None

        return False

    @staticmethod
    def validate_text(
        value,
        max_length=None
    ):

        if not isinstance(value, str):
            return None

        value = value.strip()

        max_length = (
            max_length
            or AstraSecurityConfig.MAX_TEXT_LENGTH
        )

        if not value:
            return None

        if len(value) > max_length:
            return None

        return value

    @staticmethod
    def validate_export_format(value):

        value = str(value or "").lower().strip()

        if value not in AstraSecurityConfig.ALLOWED_EXPORT_FORMATS:
            return None

        return value


ASTRA_ACCESS_CONTROL = AstraAccessControl()


# ============================================================
# 5. TELEGRAM SECURITY MIDDLEWARE
# ============================================================

async def astra_security_middleware(
    update,
    context
):

    user = update.effective_user

    if not user:
        return False

    user_id = str(user.id)

    result = await ASTRA_RATE_LIMITER.check(
        user_id
    )

    if not result["allowed"]:

        ASTRA_SECURITY_AUDIT.record(
            "rate_limit_exceeded",
            user_id=user_id,
            details=result,
            severity="warning"
        )

        if update.effective_message:

            await update.effective_message.reply_text(
                "Слишком много запросов. "
                "Попробуйте немного позже."
            )

        elif update.callback_query:

            await update.callback_query.answer(
                "Слишком много запросов.",
                show_alert=True
            )

        return False

    return True


# ============================================================
# 6. SQLITE BACKUP MANAGER
# ============================================================

class AstraBackupManager:

    def __init__(self):

        self.backup_dir = Path(
            Config.BACKUP_DIR
        )

        self.lock = asyncio.Lock()

        self.database_paths = {

            "main": Config.MAIN_DB,

            "evidence": Config.EVIDENCE_DB,

            "genesis": Config.GENESIS_DB,

            "memory": Config.MEMORY_DB,

            "dataset": Config.DATASET_DB
        }

    # --------------------------------------------------------
    # Backup one database
    # --------------------------------------------------------

    def backup_database_sync(
        self,
        name,
        path
    ):

        path = Path(path)

        if not path.exists():

            return {
                "success": False,
                "database": name,
                "error": "Database file not found"
            }

        timestamp = datetime.now(
            timezone.utc
        ).strftime("%Y%m%d_%H%M%S")

        destination = (
            self.backup_dir
            / (
                f"{name}_{timestamp}_"
                f"{uuid.uuid4().hex[:6]}.sqlite3"
            )
        )

        temporary = destination.with_suffix(
            ".sqlite3.tmp"
        )

        source_connection = None
        target_connection = None

        try:

            source_connection = sqlite3.connect(
                str(path),
                timeout=30
            )

            target_connection = sqlite3.connect(
                str(temporary),
                timeout=30
            )

            source_connection.backup(
                target_connection,
                pages=256,
                sleep=0.01
            )

            target_connection.commit()

            check = target_connection.execute(
                "PRAGMA quick_check"
            ).fetchone()

            if not check or check[0] != "ok":

                raise RuntimeError(
                    "Backup integrity check failed"
                )

            target_connection.close()
            target_connection = None

            source_connection.close()
            source_connection = None

            temporary.replace(destination)

            checksum = hashlib.sha256(
                destination.read_bytes()
            ).hexdigest()

            return {

                "success": True,

                "database": name,

                "path": str(destination),

                "size": destination.stat().st_size,

                "sha256": checksum
            }

        except Exception as error:

            logger.exception(
                "Backup failed for %s: %s",
                name,
                error
            )

            return {

                "success": False,

                "database": name,

                "error": str(error)
            }

        finally:

            if source_connection:
                source_connection.close()

            if target_connection:
                target_connection.close()

            if temporary.exists():
                temporary.unlink(missing_ok=True)

    # --------------------------------------------------------
    # Full backup
    # --------------------------------------------------------

    async def create_full_backup(self):

        async with self.lock:

            self.backup_dir.mkdir(
                parents=True,
                exist_ok=True
            )

            results = []

            for name, path in self.database_paths.items():

                result = await asyncio.to_thread(
                    self.backup_database_sync,
                    name,
                    path
                )

                results.append(result)

            successful = sum(
                1
                for item in results
                if item["success"]
            )

            manifest = {

                "id": astra_generate_id("BACKUP"),

                "created_at": astra_now(),

                "database_count": len(results),

                "successful": successful,

                "failed": len(results) - successful,

                "databases": results
            }

            manifest_path = (
                self.backup_dir
                / f"manifest_{manifest['id']}.json"
            )

            manifest_path.write_text(
                astra_json_dumps(manifest),
                encoding="utf-8"
            )

            self.cleanup_old_backups()

            ASTRA_SECURITY_AUDIT.record(
                "full_backup_created",
                details={
                    "successful": successful,
                    "total": len(results)
                }
            )

            return manifest

    # --------------------------------------------------------
    # Backup cleanup
    # --------------------------------------------------------

    def cleanup_old_backups(self):

        files = sorted(
            self.backup_dir.glob("*.sqlite3"),
            key=lambda item: item.stat().st_mtime,
            reverse=True
        )

        keep = AstraSecurityConfig.MAX_BACKUP_FILES

        for old_file in files[keep:]:

            old_file.unlink(
                missing_ok=True
            )

    # --------------------------------------------------------
    # List backups
    # --------------------------------------------------------

    def list_backups(self):

        if not self.backup_dir.exists():
            return []

        files = sorted(
            self.backup_dir.glob("manifest_*.json"),
            key=lambda item: item.stat().st_mtime,
            reverse=True
        )

        results = []

        for path in files[:50]:

            try:

                results.append(
                    json.loads(
                        path.read_text(
                            encoding="utf-8"
                        )
                    )
                )

            except Exception:
                continue

        return results

    # --------------------------------------------------------
    # Restore database
    # --------------------------------------------------------

    async def restore_database(
        self,
        name,
        backup_path
    ):

        if name not in self.database_paths:

            return {
                "success": False,
                "error": "Unknown database"
            }

        source = Path(
            backup_path
        ).resolve()

        backup_root = self.backup_dir.resolve()

        if not source.is_relative_to(backup_root):

            return {
                "success": False,
                "error": "Backup path is outside backup directory"
            }

        if not source.exists() or not source.is_file():

            return {
                "success": False,
                "error": "Backup file not found"
            }

        target = Path(
            self.database_paths[name]
        )

        temporary = target.with_suffix(
            target.suffix + ".restore.tmp"
        )

        try:

            check_connection = sqlite3.connect(
                str(source)
            )

            integrity = check_connection.execute(
                "PRAGMA quick_check"
            ).fetchone()

            check_connection.close()

            if not integrity or integrity[0] != "ok":

                raise RuntimeError(
                    "Backup integrity check failed"
                )

            shutil.copy2(
                source,
                temporary
            )

            temporary.replace(target)

            ASTRA_SECURITY_AUDIT.record(
                "database_restored",
                details={
                    "database": name
                },
                severity="warning"
            )

            return {
                "success": True,
                "database": name
            }

        except Exception as error:

            if temporary.exists():
                temporary.unlink(missing_ok=True)

            return {
                "success": False,
                "error": str(error)
            }


ASTRA_BACKUPS = AstraBackupManager()


async def astra_create_backup():

    return await ASTRA_BACKUPS.create_full_backup()


async def astra_list_backups():

    return ASTRA_BACKUPS.list_backups()


# ============================================================
# 7. DATABASE INTEGRITY CHECKER
# ============================================================

class AstraIntegrityChecker:

    async def check_database(
        self,
        name,
        database
    ):

        try:

            result = await database.fetch_one(
                "PRAGMA quick_check"
            )

            status = (
                result[0]
                if result
                else "unknown"
            )

            return {

                "database": name,

                "success": status == "ok",

                "integrity": status
            }

        except Exception as error:

            return {

                "database": name,

                "success": False,

                "integrity": str(error)
            }

    async def check_all(self):

        results = {}

        for name, database in ASTRA_DATABASES.items():

            results[name] = await self.check_database(
                name,
                database
            )

        return {

            "success": all(
                item["success"]
                for item in results.values()
            ),

            "databases": results
        }


ASTRA_INTEGRITY = AstraIntegrityChecker()


async def astra_check_integrity():

    return await ASTRA_INTEGRITY.check_all()


# ============================================================
# 8. SYSTEM DIAGNOSTICS
# ============================================================

class AstraSystemDiagnostics:

    async def collect(self):

        database_health = await astra_database_health()

        integrity = await ASTRA_INTEGRITY.check_all()

        knowledge_stats = await ASTRA_KNOWLEDGE_HUB.statistics()

        source_stats = await ASTRA_SOURCES.statistics()

        dataset_stats = await ASTRA_DATASETS.statistics()

        truth_stats = await ASTRA_TRUTH_ENGINE.statistics()

        agent_status = ASTRA_AGENTS.status()

        disk_usage = shutil.disk_usage(
            Config.DATA_DIR
        )

        return {

            "version": ASTRA_VERSION,

            "build": ASTRA_BUILD,

            "runtime": astra_runtime_mode(),

            "python": platform.python_version(),

            "platform": platform.platform(),

            "timestamp": astra_now(),

            "disk": {

                "total": disk_usage.total,

                "used": disk_usage.used,

                "free": disk_usage.free
            },

            "databases": database_health,

            "integrity": integrity,

            "knowledge": knowledge_stats,

            "sources": source_stats,

            "datasets": dataset_stats,

            "truth": truth_stats,

            "agents": agent_status
        }

    async def report(self):

        data = await self.collect()

        lines = [

            "ASTRA SYSTEM DIAGNOSTICS",

            "=" * 40,

            f"Version: {data['version']}",

            f"Build: {data['build']}",

            f"Python: {data['python']}",

            f"Runtime: {data['runtime']}",

            f"Timestamp: {data['timestamp']}",

            "",

            "DATABASE INTEGRITY"
        ]

        for name, item in data["integrity"]["databases"].items():

            lines.append(
                f"{name}: {item['integrity']}"
            )

        lines.extend([

            "",

            "KNOWLEDGE",

            str(data["knowledge"]),

            "",

            "SOURCES",

            str(data["sources"]),

            "",

            "DATASETS",

            str(data["datasets"]),

            "",

            "TRUTH ENGINE",

            str(data["truth"]),

            "",

            "AGENTS",

            str(data["agents"])
        ])

        return "\n".join(lines)

    async def health_score(self):

        data = await self.collect()

        checks = []

        checks.append(
            data["integrity"]["success"]
        )

        checks.append(
            data["disk"]["free"] > 100 * 1024 * 1024
        )

        score = (
            sum(
                1
                for item in checks
                if item
            )
            / max(len(checks), 1)
        ) * 100

        return {

            "score": round(score, 2),

            "checks_passed": sum(checks),

            "checks_total": len(checks),

            "status": (
                "healthy"
                if score == 100
                else "degraded"
            )
        }


ASTRA_DIAGNOSTICS = AstraSystemDiagnostics()


async def astra_system_diagnostics():

    return await ASTRA_DIAGNOSTICS.collect()


async def astra_system_health_score():

    return await ASTRA_DIAGNOSTICS.health_score()


# ============================================================
# 9. TELEGRAM BACKUP COMMAND
# ============================================================

async def astra_telegram_backup(
    update,
    context
):

    if not await astra_telegram_require_admin(update):
        return

    await astra_telegram_send(

        update,

        "🛡 <b>ASTRA BACKUP</b>\n\n"

        "Создаю резервные копии пяти баз данных..."
    )

    try:

        result = await astra_create_backup()

        lines = [

            "<b>РЕЗЕРВНОЕ КОПИРОВАНИЕ</b>",

            "",

            f"Успешно: {result['successful']}",

            f"Ошибок: {result['failed']}",

            ""
        ]

        for item in result["databases"]:

            status = (
                "OK"
                if item["success"]
                else "ERROR"
            )

            lines.append(
                f"{html.escape(item['database'])}: {status}"
            )

        await astra_telegram_send(
            update,
            "\n".join(lines)
        )

    except Exception as error:

        logger.exception(
            "Telegram backup failed: %s",
            error
        )

        await astra_telegram_send(

            update,

            "Ошибка создания резервной копии."
        )


# ============================================================
# 10. TELEGRAM ADMIN AUDIT COMMAND
# ============================================================

async def astra_telegram_admin(
    update,
    context
):

    if not await astra_telegram_require_admin(update):
        return

    events = ASTRA_SECURITY_AUDIT.recent(20)

    lines = [

        "<b>ASTRA SECURITY AUDIT</b>",

        ""
    ]

    for event in events:

        lines.extend([

            f"<b>{html.escape(event['event'])}</b>",

            f"Severity: {html.escape(event['severity'])}",

            f"Time: {html.escape(event['created_at'])}",

            ""
        ])

    if not events:

        lines.append(
            "Событий пока нет."
        )

    await astra_telegram_send(
        update,
        "\n".join(lines)
    )


# ============================================================
# 11. EXTENDED HEALTH COMMAND
# ============================================================

async def astra_telegram_health_extended(
    update,
    context
):

    if not await astra_telegram_require_admin(update):
        return

    try:

        health = await ASTRA_DIAGNOSTICS.health_score()

        report = await ASTRA_DIAGNOSTICS.report()

        text = (

            "<b>ASTRA HEALTH SCORE</b>\n"

            f"Оценка: {health['score']}/100\n"

            f"Статус: {html.escape(health['status'])}\n\n"

            "<pre>"

            + html.escape(report[:2500])

            + "</pre>"
        )

        await astra_telegram_send(
            update,
            text
        )

    except Exception as error:

        logger.exception(
            "Extended health failed: %s",
            error
        )

        await astra_telegram_send(

            update,

            "Ошибка расширенной диагностики."
        )


# ============================================================
# 12. REGISTER SECURITY HANDLERS
# ============================================================

def astra_register_security_handlers(application):

    application.add_handler(
        CommandHandler(
            "backup",
            astra_telegram_backup
        )
    )

    application.add_handler(
        CommandHandler(
            "admin",
            astra_telegram_admin
        )
    )

    application.add_handler(
        CommandHandler(
            "healthfull",
            astra_telegram_health_extended
        )
    )


# ============================================================
# 13. SECURITY INITIALIZATION
# ============================================================

async def astra_initialize_security():

    Config.BACKUP_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    Config.LOG_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    ASTRA_SECURITY_AUDIT.record(

        "security_initialized",

        details={

            "rate_limit_per_minute": (
                AstraSecurityConfig.MAX_REQUESTS_PER_MINUTE
            ),

            "rate_limit_per_hour": (
                AstraSecurityConfig.MAX_REQUESTS_PER_HOUR
            ),

            "backup_manager": True,

            "integrity_checker": True
        }
    )

    await ASTRA_CORE.register_module(

        "security_system",

        {

            "status": "initialized",

            "rate_limiter": True,

            "backup_manager": True,

            "integrity_checker": True
        }
    )

    return True


# ============================================================
# 14. PUBLIC SECURITY API
# ============================================================

async def astra_security_check(user_id):

    return await ASTRA_RATE_LIMITER.check(
        user_id
    )


def astra_security_log(
    event,
    user_id=None,
    details=None,
    severity="info"
):

    return ASTRA_SECURITY_AUDIT.record(

        event,

        user_id=user_id,

        details=details,

        severity=severity
    )


def astra_security_events(limit=50):

    return ASTRA_SECURITY_AUDIT.recent(
        limit
    )


# ============================================================
# END OF PART 9/10
# ============================================================

# ============================================================
# NEAI ASTRA 8.0 ULTRA MAX
# PART 10/10 — FINAL INTEGRATION + STARTUP
# ============================================================

import functools
import inspect
import traceback

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)


# ============================================================
# 1. FINAL CONFIGURATION
# ============================================================

class AstraFinalConfig:

    APPLICATION_NAME = "NEAI ASTRA"

    VERSION = "8.0 ULTRA MAX"

    BUILD = "8001"

    POLLING_TIMEOUT = 30

    DROP_PENDING_UPDATES = True

    CLOSE_LOOP_ON_SHUTDOWN = True

    STARTUP_DIAGNOSTICS = True

    ENABLE_SECURITY = True

    ENABLE_BACKUP_COMMAND = True

    ENABLE_ADMIN_COMMAND = True


ASTRA_FINAL_CONFIG = AstraFinalConfig()


# ============================================================
# 2. SAFE ASYNC HELPERS
# ============================================================

async def astra_await_if_needed(value):

    if inspect.isawaitable(value):
        return await value

    return value


async def astra_call_optional(
    function_name,
    *args,
    **kwargs
):

    function = globals().get(function_name)

    if not callable(function):
        return None

    try:

        result = function(
            *args,
            **kwargs
        )

        return await astra_await_if_needed(result)

    except Exception:

        logger.exception(
            "Optional initialization failed: %s",
            function_name
        )

        return None


# ============================================================
# 3. INITIALIZE ALL ASTRA DATABASES
# ============================================================

async def astra_final_initialize_databases():

    initializer = globals().get(
        "astra_initialize_databases"
    )

    if callable(initializer):

        result = await astra_await_if_needed(
            initializer()
        )

        return result

    # Fallback for database implementations
    # exposing individual initialize methods.

    for name, database in ASTRA_DATABASES.items():

        method = getattr(
            database,
            "initialize",
            None
        )

        if callable(method):

            await astra_await_if_needed(
                method()
            )

        else:

            logger.warning(
                "Database %s has no initialize method",
                name
            )

    return True


# ============================================================
# 4. CORE INITIALIZATION
# ============================================================

async def astra_final_initialize_core():

    try:

        result = await ASTRA_CORE.initialize()

        logger.info(
            "ASTRA CORE initialized"
        )

        return result

    except Exception:

        logger.exception(
            "ASTRA CORE initialization failed"
        )

        raise


# ============================================================
# 5. FINAL SECURITY WRAPPER
# ============================================================

def astra_secure_handler(handler):

    @functools.wraps(handler)
    async def wrapper(update, context):

        if ASTRA_FINAL_CONFIG.ENABLE_SECURITY:

            allowed = await astra_security_middleware(
                update,
                context
            )

            if not allowed:
                return

        message = update.effective_message

        if message and message.text:

            if len(message.text) > AstraSecurityConfig.MAX_TEXT_LENGTH:

                await astra_telegram_send(
                    update,
                    "Сообщение слишком длинное. "
                    "Пожалуйста, сократите текст."
                )

                ASTRA_SECURITY_AUDIT.record(
                    "oversized_message_rejected",
                    user_id=(
                        str(update.effective_user.id)
                        if update.effective_user
                        else None
                    ),
                    details={
                        "length": len(message.text)
                    },
                    severity="warning"
                )

                return

        try:

            return await handler(
                update,
                context
            )

        except Exception as error:

            logger.exception(
                "Telegram handler error: %s",
                error
            )

            ASTRA_SECURITY_AUDIT.record(
                "telegram_handler_error",
                user_id=(
                    str(update.effective_user.id)
                    if update.effective_user
                    else None
                ),
                details={
                    "handler": handler.__name__,
                    "error": str(error)[:300]
                },
                severity="warning"
            )

            try:

                if update.effective_message:

                    await update.effective_message.reply_text(
                        "Произошла внутренняя ошибка ASTRA. "
                        "Попробуйте повторить запрос."
                    )

                elif update.callback_query:

                    await update.callback_query.answer(
                        "Произошла ошибка.",
                        show_alert=True
                    )

            except Exception:

                logger.exception(
                    "Could not send handler error message"
                )

            return None

    return wrapper


# ============================================================
# 6. TELEGRAM ERROR HANDLER
# ============================================================

async def astra_final_error_handler(
    update,
    context
):

    error = context.error

    logger.error(
        "Unhandled Telegram error: %s",
        error,
        exc_info=(
            type(error),
            error,
            error.__traceback__
        ) if error else None
    )

    ASTRA_SECURITY_AUDIT.record(
        "unhandled_telegram_error",
        details={
            "error": str(error)[:500]
            if error else "Unknown error"
        },
        severity="warning"
    )


# ============================================================
# 7. TELEGRAM HANDLER REGISTRATION
# ============================================================

def astra_register_command(
    application,
    command,
    function_name
):

    handler = globals().get(
        function_name
    )

    if not callable(handler):

        logger.warning(
            "Telegram handler not found: %s",
            function_name
        )

        return False

    application.add_handler(
        CommandHandler(
            command,
            astra_secure_handler(handler)
        )
    )

    logger.info(
        "Registered Telegram command: /%s",
        command
    )

    return True


def astra_register_message_handler(
    application,
    function_name
):

    handler = globals().get(
        function_name
    )

    if not callable(handler):
        return False

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            astra_secure_handler(handler)
        )
    )

    return True


def astra_register_callback_handler(
    application,
    function_name
):

    handler = globals().get(
        function_name
    )

    if not callable(handler):
        return False

    application.add_handler(
        CallbackQueryHandler(
            astra_secure_handler(handler)
        )
    )

    return True


def astra_register_all_handlers(application):

    # Main commands

    commands = {

        "start": "astra_telegram_start",

        "help": "astra_telegram_help",

        "research": "astra_telegram_research",

        "analyze": "astra_telegram_analyze",

        "truth": "astra_telegram_truth",

        "knowledge": "astra_telegram_knowledge",

        "add": "astra_telegram_add",

        "agents": "astra_telegram_agents",

        "stats": "astra_telegram_stats",

        "evolution": "astra_telegram_evolution",

        "datasets": "astra_telegram_datasets",

        "dataset_create": "astra_telegram_dataset_create",

        "health": "astra_telegram_health",

        "about": "astra_telegram_about"
    }

    registered = []

    for command, function_name in commands.items():

        if astra_register_command(
            application,
            command,
            function_name
        ):

            registered.append(command)

    # Security commands

    if ASTRA_FINAL_CONFIG.ENABLE_BACKUP_COMMAND:

        if astra_register_command(
            application,
            "backup",
            "astra_telegram_backup"
        ):

            registered.append("backup")

    if ASTRA_FINAL_CONFIG.ENABLE_ADMIN_COMMAND:

        if astra_register_command(
            application,
            "admin",
            "astra_telegram_admin"
        ):

            registered.append("admin")

        if astra_register_command(
            application,
            "healthfull",
            "astra_telegram_health_extended"
        ):

            registered.append("healthfull")

    # Callback buttons

    astra_register_callback_handler(
        application,
        "astra_telegram_callback"
    )

    # Free text

    astra_register_message_handler(
        application,
        "astra_telegram_text"
    )

    logger.info(
        "Registered commands: %s",
        registered
    )

    return registered


# ============================================================
# 8. CREATE TELEGRAM APPLICATION
# ============================================================

def astra_final_build_application():

    if not Config.BOT_TOKEN:

        raise RuntimeError(
            "BOT_TOKEN is missing. "
            "Set it in environment variables."
        )

    application = (
        Application.builder()
        .token(Config.BOT_TOKEN)
        .build()
    )

    astra_register_all_handlers(
        application
    )

    application.add_error_handler(
        astra_final_error_handler
    )

    logger.info(
        "Telegram application created"
    )

    return application


# ============================================================
# 9. INITIALIZE ASTRA MODULES
# ============================================================

async def astra_final_initialize_all():

    logger.info(
        "=" * 60
    )

    logger.info(
        "NEAI ASTRA 8.0 ULTRA MAX STARTING"
    )

    logger.info(
        "=" * 60
    )

    # Create directories

    Config.create_directories()

    # Validate configuration

    Config.validate()

    # Initialize core

    await astra_final_initialize_core()

    # Initialize five databases

    await astra_final_initialize_databases()

    # Initialize Truth Engine

    await astra_call_optional(
        "astra_initialize_truth_engine"
    )

    # Initialize Security

    if ASTRA_FINAL_CONFIG.ENABLE_SECURITY:

        await astra_initialize_security()

    # Register core modules

    modules = {

        "scientific_sources": ASTRA_SOURCES,

        "knowledge_intelligence": ASTRA_KNOWLEDGE_HUB,

        "unified_truth_engine": ASTRA_TRUTH_ENGINE,

        "multi_agent_system": ASTRA_AGENTS,

        "knowledge_evolution": ASTRA_EVOLUTION,

        "dataset_builder": ASTRA_DATASETS,

        "security_system": ASTRA_SECURITY_AUDIT,

        "backup_system": ASTRA_BACKUPS,

        "diagnostics": ASTRA_DIAGNOSTICS
    }

    for name, module in modules.items():

        try:

            await ASTRA_CORE.register_module(
                name,
                {
                    "status": "registered",
                    "class": module.__class__.__name__
                }
            )

        except Exception:

            logger.exception(
                "Module registration failed: %s",
                name
            )

    # Run self-test

    try:

        self_test = astra_core_self_test()

        logger.info(
            "ASTRA CORE SELF TEST: %s",
            self_test
        )

    except Exception:

        logger.exception(
            "ASTRA self-test failed"
        )

    # Integrity check

    try:

        integrity = await astra_check_integrity()

        logger.info(
            "DATABASE INTEGRITY: %s",
            integrity
        )

    except Exception:

        logger.exception(
            "Database integrity check failed"
        )

    # Diagnostics

    if ASTRA_FINAL_CONFIG.STARTUP_DIAGNOSTICS:

        try:

            health = await astra_system_health_score()

            logger.info(
                "ASTRA HEALTH SCORE: %s",
                health
            )

        except Exception:

            logger.exception(
                "Startup diagnostics failed"
            )

    ASTRA_SECURITY_AUDIT.record(
        "astra_initialized",
        details={
            "version": ASTRA_VERSION,
            "build": ASTRA_BUILD
        }
    )

    logger.info(
        "NEAI ASTRA INITIALIZATION COMPLETE"
    )

    return True


# ============================================================
# 10. STARTUP BANNER
# ============================================================

def astra_startup_banner():

    banner = r"""
    _   _ _____    _    ___
   | \ | | ____|  / \  |_ _|
   |  \| |  _|   / _ \  | |
   | |\  | |___ / ___ \ | |
   |_| \_|_____/_/   \_\___|

       ASTRA 8.0 ULTRA MAX
       AUTONOMOUS RESEARCH SYSTEM
    """

    print(banner)

    print(
        "Version:",
        ASTRA_VERSION
    )

    print(
        "Build:",
        ASTRA_BUILD
    )

    print(
        "External AI APIs:",
        "DISABLED"
    )

    print(
        "Scientific sources:",
        "ENABLED"
    )

    print(
        "Knowledge databases:",
        len(ASTRA_DATABASES)
    )

    print(
        "Agents:",
        Config.AGENT_COUNT
    )

    print("=" * 60)


# ============================================================
# 11. FINAL START FUNCTION
# ============================================================

def astra_main():

    astra_startup_banner()

    if not Config.BOT_TOKEN:

        raise RuntimeError(
            "BOT_TOKEN is not configured."
        )

    # Initialize all ASTRA modules.

    asyncio.run(
        astra_final_initialize_all()
    )

    # Build Telegram application.

    application = astra_final_build_application()

    logger.info(
        "NEAI ASTRA TELEGRAM BOT STARTING"
    )

    # Start polling.

    application.run_polling(
        drop_pending_updates=(
            ASTRA_FINAL_CONFIG.DROP_PENDING_UPDATES
        ),

        timeout=(
            ASTRA_FINAL_CONFIG.POLLING_TIMEOUT
        ),

        close_loop=(
            ASTRA_FINAL_CONFIG.CLOSE_LOOP_ON_SHUTDOWN
        )
    )


# ============================================================
# 12. MAIN ENTRY POINT
# ============================================================

if __name__ == "__main__":

    try:

        astra_main()

    except KeyboardInterrupt:

        logger.info(
            "NEAI ASTRA stopped by user"
        )

    except Exception as error:

        logger.critical(
            "NEAI ASTRA FATAL ERROR: %s",
            error,
            exc_info=True
        )

        raise


# ============================================================
# END OF NEAI ASTRA 8.0 ULTRA MAX
# ============================================================
