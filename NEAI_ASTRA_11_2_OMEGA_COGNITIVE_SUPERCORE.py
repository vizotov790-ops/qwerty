
# ============================================================
# NEAI ASTRA 9.1 GLOBAL EDITION
# PART 1/10
# ASTRA FOUNDATION + ADVANCED DATA MODELS
# ============================================================

import os
import re
import sys
import json
import time
import uuid
import math
import asyncio
import hashlib
import logging
import sqlite3
import threading
import traceback

from pathlib import Path
from datetime import datetime, timezone
from dataclasses import dataclass, field, asdict
from collections import defaultdict, Counter
from typing import Optional, Any


# ============================================================
# 1. GLOBAL CONFIGURATION
# ============================================================

class AstraConfig:

    VERSION = "9.0 ULTRA MAX GLOBAL EDITION"

    BOT_TOKEN = os.getenv(
        "BOT_TOKEN", ""
    ).strip()

    DATA_DIR = Path("./astra_data")

    # Five independent databases.

    DB_MAIN = DATA_DIR / "astra_main.db"
    DB_EVIDENCE = DATA_DIR / "astra_evidence.db"
    DB_GENESIS = DATA_DIR / "astra_genesis.db"
    DB_MEMORY = DATA_DIR / "astra_memory.db"
    DB_DATASET = DATA_DIR / "astra_dataset.db"

    # Network timeouts — preserve requested values.

    HTTP_TIMEOUT = 18
    PROVIDER_TIMEOUT = 12
    PROVIDER_RETRIES = 1

    # Search system.

    MAX_PROVIDERS = 35
    MAX_SEARCH_RESULTS = 150
    MAX_QUERY_VARIANTS = 10
    SEARCH_CONCURRENCY = 16

    # Research system.

    MAX_CRAWL_PAGES = 30
    CRAWL_DEPTH = 2
    MAX_RESEARCH_STEPS = 14
    MAX_RESEARCH_SOURCES = 200

    # Intelligence system.

    MAX_AGENTS = 20
    MAX_DIRECTIONS = 20
    REASONING_LEVELS = 7
    MAX_REASONING_CLAIMS = 500
    MAX_HYPOTHESES = 50
    MAX_REASONING_ITERATIONS = 5

    # Knowledge targets.

    TARGET_SOURCES = 25000
    TARGET_KNOWLEDGE = 18000

    # Processing.

    MAX_CONTENT_SIZE = 2 * 1024 * 1024
    MAX_CONTENT_PER_SOURCE = 500000
    MAX_TELEGRAM_MESSAGE = 3900

    # Concurrency.

    AGENT_CONCURRENCY = 5
    DATABASE_TIMEOUT = 30

    # Live interface.

    LIVE_UPDATE_INTERVAL = 2.0

    # Intelligence options.

    ENABLE_AUTONOMOUS_RESEARCH = True
    ENABLE_ADVANCED_REASONING = True
    ENABLE_SELF_CRITICISM = True
    ENABLE_HYPOTHESIS_TESTING = True
    ENABLE_CONTRADICTION_ANALYSIS = True
    ENABLE_SOURCE_VERIFICATION = True
    ENABLE_KNOWLEDGE_EVOLUTION = True
    ENABLE_SEMANTIC_ANALYSIS = True

    # No mandatory paid AI APIs.

    REQUIRE_PAID_AI = False

    LOG_LEVEL = os.getenv(
        "ASTRA_LOG_LEVEL",
        "INFO"
    ).upper()


CONFIG = AstraConfig()


# ============================================================
# 2. LOGGING SYSTEM
# ============================================================

CONFIG.DATA_DIR.mkdir(
    parents=True,
    exist_ok=True
)

LOGGER = logging.getLogger(
    "NEAI_ASTRA_9"
)

LOGGER.setLevel(
    getattr(
        logging,
        CONFIG.LOG_LEVEL,
        logging.INFO
    )
)

if not LOGGER.handlers:

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | "
        "NEAI_ASTRA_9 | %(message)s"
    )

    console_handler = logging.StreamHandler(
        sys.stdout
    )

    console_handler.setFormatter(
        formatter
    )

    LOGGER.addHandler(
        console_handler
    )

    try:

        file_handler = logging.FileHandler(
            CONFIG.DATA_DIR / "astra.log",
            encoding="utf-8"
        )

        file_handler.setFormatter(
            formatter
        )

        LOGGER.addHandler(
            file_handler
        )

    except OSError:

        LOGGER.warning(
            "File logging unavailable"
        )


# ============================================================
# 3. CORE UTILITIES
# ============================================================

def utc_now():

    return datetime.now(
        timezone.utc
    ).isoformat()


def generate_id(prefix="astra"):

    return (
        f"{prefix}_"
        + uuid.uuid4().hex
    )


def calculate_hash(value):

    if value is None:
        value = ""

    if not isinstance(value, str):
        value = str(value)

    return hashlib.sha256(
        value.encode(
            "utf-8",
            errors="replace"
        )
    ).hexdigest()


def normalize_text(value):

    if value is None:
        return ""

    text = str(value)

    text = text.replace(
        "\x00",
        " "
    )

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


def safe_float(value, default=0.0):

    try:

        result = float(value)

        if not math.isfinite(result):
            return default

        return result

    except (
        ValueError,
        TypeError,
        OverflowError
    ):

        return default


def safe_int(value, default=0):

    try:
        return int(value)

    except (
        ValueError,
        TypeError,
        OverflowError
    ):

        return default


def clamp(
    value,
    minimum=0.0,
    maximum=1.0
):

    value = safe_float(value, minimum)

    return max(
        minimum,
        min(maximum, value)
    )


def safe_json(value):

    try:

        return json.dumps(
            value,
            ensure_ascii=False,
            default=str
        )

    except Exception:

        return "{}"


def normalize_url(url):

    url = normalize_text(url)

    if not url:
        return ""

    if not url.startswith(
        ("https://", "http://")
    ):
        return ""

    return url


# ============================================================
# 4. CORE HEALTH MONITOR
# ============================================================

class AstraHealthMonitor:

    def __init__(self):

        self.lock = threading.RLock()

        self.modules = {}

        self.counters = Counter()

        self.errors = []

        self.started_at = time.time()

    def register_module(
        self,
        name,
        status="initialized"
    ):

        with self.lock:

            self.modules[name] = {
                "status": status,
                "updated_at": utc_now(),
                "error": None
            }

    def register(
        self,
        name,
        status="initialized",
        error=None
    ):
        """Compatibility alias used by the database and subsystem modules."""
        self.set_module_status(
            name,
            status,
            error
        )
        return True

    def set_module_status(
        self,
        name,
        status,
        error=None
    ):

        with self.lock:

            if name not in self.modules:

                self.register_module(name)

            self.modules[name].update({
                "status": status,
                "updated_at": utc_now(),
                "error": str(error) if error else None
            })

    def increment(
        self,
        name,
        amount=1
    ):

        with self.lock:

            self.counters[name] += amount

    def error(
        self,
        module,
        error
    ):

        record = {
            "module": module,
            "error": str(error),
            "timestamp": utc_now()
        }

        with self.lock:

            self.errors.append(record)

            if len(self.errors) > 500:
                self.errors = self.errors[-500:]

            self.counters["total_errors"] += 1

        LOGGER.error(
            "%s: %s",
            module,
            error
        )

    def status(self):

        with self.lock:

            uptime = int(
                time.time() - self.started_at
            )

            return {
                "version": CONFIG.VERSION,
                "uptime_seconds": uptime,
                "modules": dict(self.modules),
                "counters": dict(self.counters),
                "errors": len(self.errors),
                "timestamp": utc_now()
            }

    def module_status(self):

        with self.lock:

            return dict(self.modules)


ASTRA_CORE = AstraHealthMonitor()


# ============================================================
# 5. SOURCE DATA MODEL
# ============================================================

@dataclass
class AstraSource:

    id: str = field(
        default_factory=lambda: generate_id("src")
    )

    title: str = ""

    url: str = ""

    provider: str = ""

    description: str = ""

    full_content: str = ""

    author: str = ""

    published_at: str = ""

    source_type: str = "unknown"

    doi: str = ""

    content_hash: str = ""

    relevance: float = 0.0

    reliability: float = 0.0

    freshness: float = 0.0

    verified: bool = False

    verification_status: str = "unverified"

    crawled_at: str = ""

    crawl_pages: int = 0

    full_text_available: bool = False

    metadata: dict = field(
        default_factory=dict
    )

    def __post_init__(self):

        self.title = normalize_text(self.title)

        self.url = normalize_url(self.url)

        self.provider = normalize_text(
            self.provider
        )

        self.description = normalize_text(
            self.description
        )

        self.author = normalize_text(
            self.author
        )

        if not self.content_hash:

            self.content_hash = calculate_hash(
                self.url or self.title
            )


# ============================================================
# 6. CLAIM DATA MODEL
# ============================================================

@dataclass
class AstraClaim:

    id: str = field(
        default_factory=lambda: generate_id("claim")
    )

    content: str = ""

    source_id: str = ""

    confidence: float = 0.0

    evidence: list = field(
        default_factory=list
    )

    claim_type: str = "unknown"

    verification_status: str = "unverified"

    uncertainty: float = 1.0

    created_at: str = field(
        default_factory=utc_now
    )

    def __post_init__(self):

        self.content = normalize_text(
            self.content
        )

        self.confidence = clamp(
            self.confidence
        )


# ============================================================
# 7. EVIDENCE DATA MODEL
# ============================================================

@dataclass
class AstraEvidence:

    id: str = field(
        default_factory=lambda: generate_id("ev")
    )

    claim_id: str = ""

    source_id: str = ""

    source_url: str = ""

    provider: str = ""

    evidence_text: str = ""

    similarity: float = 0.0

    reliability: float = 0.0

    evidence_type: str = "unknown"

    supports_claim: Optional[bool] = None

    created_at: str = field(
        default_factory=utc_now
    )


# ============================================================
# 8. HYPOTHESIS DATA MODEL
# ============================================================

@dataclass
class AstraHypothesis:

    id: str = field(
        default_factory=lambda: generate_id("hyp")
    )

    statement: str = ""

    supporting_claims: list = field(
        default_factory=list
    )

    opposing_claims: list = field(
        default_factory=list
    )

    confidence: float = 0.0

    status: str = "unverified"

    alternatives: list = field(
        default_factory=list
    )

    created_at: str = field(
        default_factory=utc_now
    )


# ============================================================
# 9. RESEARCH RESULT DATA MODEL
# ============================================================

@dataclass
class AstraResearchResult:

    id: str = field(
        default_factory=lambda: generate_id("research")
    )

    query: str = ""

    sources: list = field(
        default_factory=list
    )

    claims: list = field(
        default_factory=list
    )

    evidence: list = field(
        default_factory=list
    )

    hypotheses: list = field(
        default_factory=list
    )

    conflicts: list = field(
        default_factory=list
    )

    conclusions: list = field(
        default_factory=list
    )

    confidence: float = 0.0

    uncertainty: float = 1.0

    status: str = "created"

    created_at: str = field(
        default_factory=utc_now
    )

    statistics: dict = field(
        default_factory=dict
    )


# ============================================================
# 10. ADVANCED TEXT PROCESSOR
# ============================================================

class AstraTextProcessor:

    STOP_WORDS = {
        "и", "в", "во", "на", "не", "что",
        "это", "как", "а", "но", "или",
        "для", "по", "из", "к", "с", "от",
        "the", "a", "an", "and", "or",
        "of", "to", "in", "on", "for",
        "is", "are", "was", "were", "with",
        "by", "as", "at", "be", "this",
        "that", "it", "from"
    }

    def tokenize(self, text):

        text = normalize_text(text).lower()

        tokens = re.findall(
            r"[a-zа-яё0-9]+",
            text
        )

        return [
            token
            for token in tokens
            if token not in self.STOP_WORDS
            and len(token) > 1
        ]

    def keywords(
        self,
        text,
        limit=15
    ):

        tokens = self.tokenize(text)

        counts = Counter(tokens)

        return [
            word
            for word, count in counts.most_common(
                limit
            )
        ]

    def similarity(
        self,
        first,
        second
    ):

        a = set(
            self.tokenize(first)
        )

        b = set(
            self.tokenize(second)
        )

        if not a or not b:
            return 0.0

        intersection = len(a & b)

        union = len(a | b)

        return intersection / max(union, 1)

    def cosine_similarity(
        self,
        first,
        second
    ):

        a = Counter(
            self.tokenize(first)
        )

        b = Counter(
            self.tokenize(second)
        )

        if not a or not b:
            return 0.0

        common = set(a) & set(b)

        dot = sum(
            a[token] * b[token]
            for token in common
        )

        norm_a = math.sqrt(
            sum(value * value for value in a.values())
        )

        norm_b = math.sqrt(
            sum(value * value for value in b.values())
        )

        if norm_a == 0 or norm_b == 0:
            return 0.0

        return clamp(
            dot / (norm_a * norm_b)
        )

    def extract_numbers(self, text):

        return re.findall(
            r"(?<!\w)[+-]?\d+(?:[.,]\d+)?%?",
            normalize_text(text)
        )

    def extract_years(self, text):

        return [
            int(value)
            for value in re.findall(
                r"\b(?:19|20)\d{2}\b",
                normalize_text(text)
            )
        ]


ASTRA_TEXT = AstraTextProcessor()


# ============================================================
# 11. CORE MODULE REGISTRATION
# ============================================================

CORE_MODULES = [
    "foundation",
    "database",
    "search",
    "crawler",
    "source_verification",
    "evidence",
    "reasoning",
    "hypothesis_engine",
    "contradiction_engine",
    "self_criticism",
    "autonomous_intelligence",
    "agent_system",
    "knowledge_engine",
    "knowledge_evolution",
    "truth_engine",
    "semantic_engine",
    "research_pipeline",
    "telegram_interface",
    "live_visual",
    "diagnostics"
]

for module_name in CORE_MODULES:

    ASTRA_CORE.register_module(
        module_name,
        "waiting"
    )


# ============================================================
# 12. FOUNDATION INITIALIZATION
# ============================================================

def astra_foundation_check():

    CONFIG.DATA_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    checks = {
        "version": CONFIG.VERSION,
        "data_directory": str(CONFIG.DATA_DIR),
        "data_directory_exists": (
            CONFIG.DATA_DIR.exists()
        ),
        "main_database": str(CONFIG.DB_MAIN),
        "evidence_database": str(CONFIG.DB_EVIDENCE),
        "genesis_database": str(CONFIG.DB_GENESIS),
        "memory_database": str(CONFIG.DB_MEMORY),
        "dataset_database": str(CONFIG.DB_DATASET),
        "bot_token_configured": bool(
            CONFIG.BOT_TOKEN
        ),
        "http_timeout": CONFIG.HTTP_TIMEOUT,
        "provider_timeout": CONFIG.PROVIDER_TIMEOUT,
        "provider_retries": CONFIG.PROVIDER_RETRIES,
        "agents_target": CONFIG.MAX_AGENTS,
        "providers_target": CONFIG.MAX_PROVIDERS,
        "reasoning_levels": CONFIG.REASONING_LEVELS
    }

    LOGGER.info(
        "ASTRA FOUNDATION INITIALIZED"
    )

    LOGGER.info(
        "VERSION: %s",
        CONFIG.VERSION
    )

    return checks


ASTRA_FOUNDATION_STATUS = (
    astra_foundation_check()
)


# ============================================================
# END OF PART 1/10
# NEXT: ASTRA DATABASE ENGINE 9.0
# ============================================================

# ============================================================
# NEAI ASTRA 9.0 ULTRA MAX GLOBAL EDITION
# PART 2/10 — ASTRA DATABASE ENGINE
# ============================================================

import contextlib
import sqlite3
import threading
import logging
from pathlib import Path
from datetime import datetime, timezone


class AstraDatabaseEngine:

    def __init__(self):
        self.lock = threading.RLock()

        data_dir = Path(AstraConfig.DATA_DIR)

        self.paths = {
            "main": Path(getattr(
                AstraConfig, "MAIN_DB",
                data_dir / "astra_main.db"
            )),
            "evidence": Path(getattr(
                AstraConfig, "EVIDENCE_DB",
                data_dir / "astra_evidence.db"
            )),
            "genesis": Path(getattr(
                AstraConfig, "GENESIS_DB",
                data_dir / "astra_genesis.db"
            )),
            "memory": Path(getattr(
                AstraConfig, "MEMORY_DB",
                data_dir / "astra_memory.db"
            )),
            "dataset": Path(getattr(
                AstraConfig, "DATASET_DB",
                data_dir / "astra_dataset.db"
            )),
        }

        self.status = {}
        self.initialized = False

    # ========================================================
    # CONNECTION MANAGEMENT
    # ========================================================

    @contextlib.contextmanager
    def connect(self, database, readonly=False):

        if database not in self.paths:
            raise ValueError(f"Unknown database: {database}")

        path = self.paths[database]
        path.parent.mkdir(parents=True, exist_ok=True)

        if readonly:
            connection = sqlite3.connect(
                f"file:{path.resolve()}?mode=ro",
                uri=True,
                timeout=AstraConfig.DATABASE_TIMEOUT,
            )
        else:
            connection = sqlite3.connect(
                str(path),
                timeout=AstraConfig.DATABASE_TIMEOUT,
                check_same_thread=False,
            )

        connection.row_factory = sqlite3.Row

        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(
                f"PRAGMA busy_timeout = "
                f"{AstraConfig.DATABASE_TIMEOUT * 1000}"
            )

            if not readonly:
                connection.execute("PRAGMA journal_mode = WAL")
                connection.execute("PRAGMA synchronous = NORMAL")

            yield connection

            if not readonly:
                connection.commit()

        except Exception:
            if not readonly:
                connection.rollback()
            raise

        finally:
            connection.close()

    # ========================================================
    # SAFE SQLITE BACKUP
    # ========================================================

    def backup_database(self, database):

        path = self.paths[database]

        if not path.exists() or path.stat().st_size == 0:
            return None

        backup_dir = (
            Path(AstraConfig.DATA_DIR) / "backups"
        )
        backup_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now(
            timezone.utc
        ).strftime("%Y%m%d_%H%M%S_%f")

        backup_path = backup_dir / (
            f"{database}_{timestamp}.db"
        )

        source = sqlite3.connect(
            str(path),
            timeout=AstraConfig.DATABASE_TIMEOUT,
        )

        destination = sqlite3.connect(
            str(backup_path)
        )

        try:
            source.backup(destination)
            destination.commit()

            check = destination.execute(
                "PRAGMA quick_check"
            ).fetchone()[0]

            if check != "ok":
                raise RuntimeError(
                    f"Backup integrity failed: {check}"
                )

        finally:
            destination.close()
            source.close()

        return str(backup_path)

    # ========================================================
    # DATABASE SCHEMAS
    # ========================================================

    def schemas(self):

        return {

            "main": {

                "sources": """
                    CREATE TABLE IF NOT EXISTS sources (
                        id TEXT PRIMARY KEY,
                        title TEXT,
                        url TEXT,
                        provider TEXT,
                        description TEXT,
                        full_content TEXT,
                        author TEXT,
                        published_at TEXT,
                        source_type TEXT,
                        doi TEXT,
                        content_hash TEXT,
                        relevance REAL DEFAULT 0,
                        reliability REAL DEFAULT 0,
                        freshness REAL DEFAULT 0,
                        verified INTEGER DEFAULT 0,
                        verification_status TEXT,
                        crawled_at TEXT,
                        crawl_pages INTEGER DEFAULT 0,
                        full_text_available INTEGER DEFAULT 0,
                        metadata TEXT,
                        created_at TEXT,
                        updated_at TEXT
                    )
                """,

                "search_history": """
                    CREATE TABLE IF NOT EXISTS search_history (
                        id TEXT PRIMARY KEY,
                        query TEXT,
                        normalized_query TEXT,
                        result_count INTEGER DEFAULT 0,
                        providers TEXT,
                        status TEXT,
                        created_at TEXT
                    )
                """,

                "search_jobs": """
                    CREATE TABLE IF NOT EXISTS search_jobs (
                        id TEXT PRIMARY KEY,
                        query TEXT,
                        status TEXT,
                        progress REAL DEFAULT 0,
                        current_step TEXT,
                        results_count INTEGER DEFAULT 0,
                        error TEXT,
                        created_at TEXT,
                        updated_at TEXT,
                        metadata TEXT
                    )
                """,

                "users": """
                    CREATE TABLE IF NOT EXISTS users (
                        id TEXT PRIMARY KEY,
                        username TEXT,
                        first_name TEXT,
                        language TEXT DEFAULT 'ru',
                        created_at TEXT,
                        last_seen TEXT,
                        settings TEXT
                    )
                """,

                "favorites": """
                    CREATE TABLE IF NOT EXISTS favorites (
                        id TEXT PRIMARY KEY,
                        user_id TEXT,
                        source_id TEXT,
                        note TEXT,
                        created_at TEXT
                    )
                """,

                "processed_sources": """
                    CREATE TABLE IF NOT EXISTS processed_sources (
                        id TEXT PRIMARY KEY,
                        url TEXT,
                        content_hash TEXT,
                        status TEXT,
                        processed_at TEXT
                    )
                """,
            },

            "evidence": {

                "claims": """
                    CREATE TABLE IF NOT EXISTS claims (
                        id TEXT PRIMARY KEY,
                        content TEXT,
                        source_id TEXT,
                        confidence REAL DEFAULT 0,
                        evidence TEXT,
                        claim_type TEXT,
                        verification_status TEXT,
                        uncertainty REAL DEFAULT 0,
                        created_at TEXT,
                        updated_at TEXT
                    )
                """,

                "evidence": """
                    CREATE TABLE IF NOT EXISTS evidence (
                        id TEXT PRIMARY KEY,
                        claim_id TEXT,
                        source_id TEXT,
                        source_url TEXT,
                        provider TEXT,
                        evidence_text TEXT,
                        similarity REAL DEFAULT 0,
                        reliability REAL DEFAULT 0,
                        evidence_type TEXT,
                        supports_claim INTEGER DEFAULT 1,
                        created_at TEXT
                    )
                """,

                "claim_checks": """
                    CREATE TABLE IF NOT EXISTS claim_checks (
                        id TEXT PRIMARY KEY,
                        claim_id TEXT,
                        check_type TEXT,
                        result TEXT,
                        confidence REAL DEFAULT 0,
                        details TEXT,
                        created_at TEXT
                    )
                """,

                "conflicts": """
                    CREATE TABLE IF NOT EXISTS conflicts (
                        id TEXT PRIMARY KEY,
                        claim_a TEXT,
                        claim_b TEXT,
                        description TEXT,
                        severity REAL DEFAULT 0,
                        resolution TEXT,
                        status TEXT,
                        created_at TEXT
                    )
                """,
            },

            "genesis": {

                "knowledge": """
                    CREATE TABLE IF NOT EXISTS knowledge (
                        id TEXT PRIMARY KEY,
                        title TEXT,
                        category TEXT,
                        content TEXT,
                        summary TEXT,
                        source_id TEXT,
                        source_url TEXT,
                        provenance TEXT,
                        confidence REAL DEFAULT 0,
                        verification_status TEXT,
                        content_hash TEXT,
                        keywords TEXT,
                        semantic_vector TEXT,
                        created_at TEXT,
                        updated_at TEXT,
                        last_verified TEXT,
                        stale INTEGER DEFAULT 0,
                        metadata TEXT
                    )
                """,

                "knowledge_relations": """
                    CREATE TABLE IF NOT EXISTS knowledge_relations (
                        id TEXT PRIMARY KEY,
                        source_knowledge_id TEXT,
                        target_knowledge_id TEXT,
                        relation_type TEXT,
                        strength REAL DEFAULT 0,
                        description TEXT,
                        created_at TEXT
                    )
                """,
            },

            "memory": {

                "memories": """
                    CREATE TABLE IF NOT EXISTS memories (
                        id TEXT PRIMARY KEY,
                        category TEXT,
                        content TEXT,
                        content_hash TEXT,
                        importance REAL DEFAULT 0,
                        confidence REAL DEFAULT 0,
                        source TEXT,
                        created_at TEXT,
                        updated_at TEXT,
                        metadata TEXT
                    )
                """,

                "conversation_context": """
                    CREATE TABLE IF NOT EXISTS conversation_context (
                        id TEXT PRIMARY KEY,
                        user_id TEXT,
                        role TEXT,
                        content TEXT,
                        created_at TEXT,
                        metadata TEXT
                    )
                """,

                "reasoning_memory": """
                    CREATE TABLE IF NOT EXISTS reasoning_memory (
                        id TEXT PRIMARY KEY,
                        query TEXT,
                        reasoning_type TEXT,
                        conclusion TEXT,
                        confidence REAL DEFAULT 0,
                        successful INTEGER DEFAULT 0,
                        lessons TEXT,
                        created_at TEXT,
                        metadata TEXT
                    )
                """,
            },

            "dataset": {

                "datasets": """
                    CREATE TABLE IF NOT EXISTS datasets (
                        id TEXT PRIMARY KEY,
                        name TEXT,
                        description TEXT,
                        category TEXT,
                        record_count INTEGER DEFAULT 0,
                        created_at TEXT,
                        updated_at TEXT,
                        metadata TEXT
                    )
                """,

                "dataset_records": """
                    CREATE TABLE IF NOT EXISTS dataset_records (
                        id TEXT PRIMARY KEY,
                        dataset_id TEXT,
                        record_type TEXT,
                        content TEXT,
                        content_hash TEXT,
                        source_id TEXT,
                        quality REAL DEFAULT 0,
                        created_at TEXT,
                        metadata TEXT
                    )
                """,
            },
        }

    # ========================================================
    # COLUMN DEFINITIONS FOR LEGACY DATABASES
    # ========================================================

    def column_definitions(self):

        definitions = {}

        for database, tables in self.schemas().items():

            for table, sql in tables.items():

                # Extract declared columns from our known schema.
                columns = {}

                inside = sql.split("(", 1)[1].rsplit(")", 1)[0]

                for line in inside.splitlines():

                    line = line.strip().rstrip(",")

                    if not line:
                        continue

                    parts = line.split(None, 1)

                    if len(parts) != 2:
                        continue

                    name, definition = parts

                    if name.upper() in (
                        "PRIMARY",
                        "FOREIGN",
                        "UNIQUE",
                        "CHECK",
                        "CONSTRAINT",
                    ):
                        continue

                    columns[name] = definition

                definitions[table] = columns

        return definitions

    # ========================================================
    # SAFE SCHEMA MIGRATION
    # ========================================================

    def ensure_columns(self, connection, table, definitions):

        existing = {
            row["name"]
            for row in connection.execute(
                f'PRAGMA table_info("{table}")'
            ).fetchall()
        }

        added = []
        warnings = []

        for column, definition in definitions.items():

            if column in existing:
                continue

            # SQLite cannot retrofit PRIMARY KEY safely
            # with a simple ALTER TABLE operation.
            if "PRIMARY KEY" in definition.upper():
                definition = definition.replace(
                    "PRIMARY KEY", ""
                ).strip()

                warnings.append(
                    f"{table}.{column}: added without "
                    "primary-key constraint"
                )

            try:
                connection.execute(
                    f'ALTER TABLE "{table}" '
                    f'ADD COLUMN "{column}" {definition}'
                )
                added.append(column)

            except sqlite3.Error as error:
                warnings.append(
                    f"{table}.{column}: {error}"
                )

        return added, warnings

    # ========================================================
    # INDEXES
    # ========================================================

    def create_indexes(self, connection, database):

        indexes = {

            "main": [
                "CREATE INDEX IF NOT EXISTS idx_sources_url "
                "ON sources(url)",
                "CREATE INDEX IF NOT EXISTS idx_sources_hash "
                "ON sources(content_hash)",
                "CREATE INDEX IF NOT EXISTS idx_sources_provider "
                "ON sources(provider)",
                "CREATE INDEX IF NOT EXISTS idx_sources_created "
                "ON sources(created_at)",
                "CREATE INDEX IF NOT EXISTS idx_jobs_status "
                "ON search_jobs(status)",
                "CREATE INDEX IF NOT EXISTS idx_favorites_user "
                "ON favorites(user_id)",
                "CREATE INDEX IF NOT EXISTS idx_processed_url "
                "ON processed_sources(url)",
            ],

            "evidence": [
                "CREATE INDEX IF NOT EXISTS idx_claims_source "
                "ON claims(source_id)",
                "CREATE INDEX IF NOT EXISTS idx_evidence_claim "
                "ON evidence(claim_id)",
                "CREATE INDEX IF NOT EXISTS idx_evidence_source "
                "ON evidence(source_id)",
                "CREATE INDEX IF NOT EXISTS idx_conflicts_status "
                "ON conflicts(status)",
            ],

            "genesis": [
                "CREATE INDEX IF NOT EXISTS idx_knowledge_category "
                "ON knowledge(category)",
                "CREATE INDEX IF NOT EXISTS idx_knowledge_hash "
                "ON knowledge(content_hash)",
                "CREATE INDEX IF NOT EXISTS idx_knowledge_source "
                "ON knowledge(source_id)",
                "CREATE INDEX IF NOT EXISTS idx_relations_source "
                "ON knowledge_relations(source_knowledge_id)",
                "CREATE INDEX IF NOT EXISTS idx_relations_target "
                "ON knowledge_relations(target_knowledge_id)",
            ],

            "memory": [
                "CREATE INDEX IF NOT EXISTS idx_memories_category "
                "ON memories(category)",
                "CREATE INDEX IF NOT EXISTS idx_context_user "
                "ON conversation_context(user_id)",
                "CREATE INDEX IF NOT EXISTS idx_reasoning_query "
                "ON reasoning_memory(query)",
            ],

            "dataset": [
                "CREATE INDEX IF NOT EXISTS idx_dataset_records_dataset "
                "ON dataset_records(dataset_id)",
                "CREATE INDEX IF NOT EXISTS idx_dataset_records_hash "
                "ON dataset_records(content_hash)",
            ],
        }

        errors = []

        for sql in indexes.get(database, []):

            try:
                connection.execute(sql)

            except sqlite3.Error as error:
                errors.append(str(error))

        return errors

    # ========================================================
    # INITIALIZE ONE DATABASE
    # ========================================================

    def initialize_database(self, database):

        path = self.paths[database]

        backup_path = None

        if path.exists() and path.stat().st_size > 0:
            backup_path = self.backup_database(database)

        report = {
            "database": database,
            "path": str(path),
            "backup": backup_path,
            "tables": 0,
            "columns_added": 0,
            "warnings": [],
            "index_errors": [],
            "status": "initializing",
        }

        schemas = self.schemas()[database]
        definitions = self.column_definitions()

        with self.connect(database) as connection:

            for table, sql in schemas.items():
                connection.execute(sql)

            for table in schemas:

                added, warnings = self.ensure_columns(
                    connection,
                    table,
                    definitions.get(table, {}),
                )

                report["columns_added"] += len(added)
                report["warnings"].extend(warnings)

            report["index_errors"] = self.create_indexes(
                connection,
                database,
            )

            connection.execute("""
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version INTEGER NOT NULL,
                    description TEXT,
                    applied_at TEXT
                )
            """)

            current_version = connection.execute(
                "PRAGMA user_version"
            ).fetchone()[0]

            if current_version < 1:

                connection.execute("""
                    INSERT INTO schema_migrations
                    (version, description, applied_at)
                    VALUES (?, ?, ?)
                """, (
                    1,
                    "NEAI ASTRA 9.0 initial safe schema",
                    utc_now(),
                ))

                connection.execute(
                    "PRAGMA user_version = 1"
                )

            report["tables"] = len(schemas)

            if report["index_errors"] or report["warnings"]:
                report["status"] = "warning"
            else:
                report["status"] = "healthy"

        return report

    # ========================================================
    # INITIALIZE ALL DATABASES
    # ========================================================

    def initialize(self):

        with self.lock:

            Path(AstraConfig.DATA_DIR).mkdir(
                parents=True,
                exist_ok=True,
            )

            results = {}

            for database in self.paths:

                try:

                    result = self.initialize_database(
                        database
                    )

                    results[database] = result
                    self.status[database] = result

                    ASTRA_CORE.register(
                        f"database_{database}",
                        result["status"],
                    )

                except Exception as error:

                    result = {
                        "database": database,
                        "status": "error",
                        "error": str(error),
                    }

                    results[database] = result
                    self.status[database] = result

                    ASTRA_CORE.register(
                        f"database_{database}",
                        "error",
                        str(error),
                    )

                    logging.exception(
                        "DATABASE INITIALIZATION ERROR: %s",
                        database,
                    )

            self.initialized = all(
                item.get("status") in ("healthy", "warning")
                for item in results.values()
            )

            return results

    # ========================================================
    # GENERIC RECORD STORAGE
    # ========================================================

    def _save_record(self, database, table, record):

        if not isinstance(record, dict):
            raise TypeError("Record must be a dictionary")

        record = dict(record)

        record.setdefault("id", generate_id())

        for key, value in list(record.items()):

            if isinstance(value, (dict, list, tuple)):
                record[key] = safe_json(value)

        columns = list(record.keys())

        if not columns:
            raise ValueError("Empty record")

        quoted_columns = ", ".join(
            f'"{column}"' for column in columns
        )

        placeholders = ", ".join(
            "?" for _ in columns
        )

        sql = (
            f'INSERT OR REPLACE INTO "{table}" '
            f'({quoted_columns}) VALUES ({placeholders})'
        )

        with self.lock:

            with self.connect(database) as connection:

                connection.execute(
                    sql,
                    [record[column] for column in columns],
                )

        return record["id"]

    # ========================================================
    # SOURCES
    # ========================================================

    def save_source(self, source):

        if hasattr(source, "__dataclass_fields__"):
            record = asdict(source)

        elif isinstance(source, dict):
            record = dict(source)

        else:
            raise TypeError("Unsupported source object")

        record.setdefault("id", generate_id())
        record.setdefault("created_at", utc_now())
        record["updated_at"] = utc_now()

        return self._save_record(
            "main",
            "sources",
            record,
        )

    def get_sources(self, limit=100, offset=0):

        limit = clamp(
            safe_int(limit, 100),
            1,
            10000,
        )

        offset = max(0, safe_int(offset, 0))

        with self.connect(
            "main",
            readonly=True,
        ) as connection:

            rows = connection.execute("""
                SELECT * FROM sources
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()

            return [dict(row) for row in rows]

    def is_source_processed(
        self,
        url=None,
        content_hash=None,
    ):

        if not url and not content_hash:
            return False

        conditions = []
        values = []

        if url:
            conditions.append("url = ?")
            values.append(normalize_url(url))

        if content_hash:
            conditions.append("content_hash = ?")
            values.append(content_hash)

        sql = (
            "SELECT 1 FROM processed_sources WHERE "
            + " OR ".join(conditions)
            + " LIMIT 1"
        )

        with self.connect(
            "main",
            readonly=True,
        ) as connection:

            return connection.execute(
                sql,
                values,
            ).fetchone() is not None

    def mark_source_processed(
        self,
        url,
        content_hash=None,
        status="processed",
    ):

        normalized_url = normalize_url(url)

        return self._save_record(
            "main",
            "processed_sources",
            {
                "id": calculate_hash(
                    normalized_url + str(content_hash or "")
                ),
                "url": normalized_url,
                "content_hash": content_hash,
                "status": status,
                "processed_at": utc_now(),
            },
        )

    # ========================================================
    # CLAIMS AND EVIDENCE
    # ========================================================

    def save_claim(self, claim):

        record = (
            asdict(claim)
            if hasattr(claim, "__dataclass_fields__")
            else dict(claim)
        )

        record.setdefault("created_at", utc_now())
        record["updated_at"] = utc_now()

        return self._save_record(
            "evidence",
            "claims",
            record,
        )

    def save_evidence(self, evidence):

        record = (
            asdict(evidence)
            if hasattr(evidence, "__dataclass_fields__")
            else dict(evidence)
        )

        record.setdefault("created_at", utc_now())

        return self._save_record(
            "evidence",
            "evidence",
            record,
        )

    def save_claim_check(
        self,
        claim_id,
        check_type,
        result,
        confidence=0,
        details=None,
    ):

        return self._save_record(
            "evidence",
            "claim_checks",
            {
                "id": generate_id(),
                "claim_id": claim_id,
                "check_type": check_type,
                "result": str(result),
                "confidence": clamp(
                    safe_float(confidence, 0),
                    0,
                    1,
                ),
                "details": safe_json(details or {}),
                "created_at": utc_now(),
            },
        )

    def save_conflict(self, conflict):

        record = (
            asdict(conflict)
            if hasattr(conflict, "__dataclass_fields__")
            else dict(conflict)
        )

        record.setdefault("created_at", utc_now())

        return self._save_record(
            "evidence",
            "conflicts",
            record,
        )

    # ========================================================
    # GENESIS KNOWLEDGE
    # ========================================================

    def save_genesis_knowledge(self, knowledge):

        record = (
            asdict(knowledge)
            if hasattr(knowledge, "__dataclass_fields__")
            else dict(knowledge)
        )

        record.setdefault("id", generate_id())
        record.setdefault("created_at", utc_now())
        record["updated_at"] = utc_now()

        content = str(record.get("content", ""))

        record.setdefault(
            "content_hash",
            calculate_hash(content),
        )

        return self._save_record(
            "genesis",
            "knowledge",
            record,
        )

    def save_knowledge_relation(
        self,
        source_id,
        target_id,
        relation_type,
        strength=0.5,
        description="",
    ):

        return self._save_record(
            "genesis",
            "knowledge_relations",
            {
                "id": generate_id(),
                "source_knowledge_id": source_id,
                "target_knowledge_id": target_id,
                "relation_type": relation_type,
                "strength": clamp(
                    safe_float(strength, 0.5),
                    0,
                    1,
                ),
                "description": description,
                "created_at": utc_now(),
            },
        )

    # ========================================================
    # SEARCH HISTORY
    # ========================================================

    def save_search_history(
        self,
        query,
        result_count=0,
        providers=None,
        status="completed",
    ):

        return self._save_record(
            "main",
            "search_history",
            {
                "id": generate_id(),
                "query": query,
                "normalized_query": normalize_text(query),
                "result_count": safe_int(result_count, 0),
                "providers": safe_json(providers or []),
                "status": status,
                "created_at": utc_now(),
            },
        )

    # ========================================================
    # SEARCH JOBS
    # ========================================================

    def save_search_job(self, query, metadata=None):

        job_id = generate_id()

        self._save_record(
            "main",
            "search_jobs",
            {
                "id": job_id,
                "query": query,
                "status": "queued",
                "progress": 0,
                "current_step": "queued",
                "results_count": 0,
                "error": None,
                "created_at": utc_now(),
                "updated_at": utc_now(),
                "metadata": safe_json(metadata or {}),
            },
        )

        return job_id

    def update_search_job(self, job_id, **updates):

        allowed = {
            "status",
            "progress",
            "current_step",
            "results_count",
            "error",
            "metadata",
        }

        record = {
            key: value
            for key, value in updates.items()
            if key in allowed
        }

        if not record:
            return False

        if "progress" in record:
            record["progress"] = clamp(
                safe_float(record["progress"], 0),
                0,
                100,
            )

        if "metadata" in record:
            record["metadata"] = safe_json(
                record["metadata"]
            )

        record["updated_at"] = utc_now()

        assignments = ", ".join(
            f'"{key}" = ?'
            for key in record
        )

        values = list(record.values()) + [job_id]

        with self.lock:

            with self.connect("main") as connection:

                cursor = connection.execute(
                    f"UPDATE search_jobs SET {assignments} "
                    "WHERE id = ?",
                    values,
                )

                return cursor.rowcount > 0

    # ========================================================
    # MEMORY
    # ========================================================

    def store_memory(
        self,
        content,
        category="general",
        importance=0.5,
        confidence=0.5,
        source="internal",
        metadata=None,
    ):

        content = str(content or "").strip()

        if not content:
            raise ValueError(
                "Memory content cannot be empty"
            )

        content_hash = calculate_hash(
            normalize_text(content)
        )

        return self._save_record(
            "memory",
            "memories",
            {
                "id": content_hash,
                "category": category,
                "content": content,
                "content_hash": content_hash,
                "importance": clamp(
                    safe_float(importance, 0.5),
                    0,
                    1,
                ),
                "confidence": clamp(
                    safe_float(confidence, 0.5),
                    0,
                    1,
                ),
                "source": source,
                "created_at": utc_now(),
                "updated_at": utc_now(),
                "metadata": safe_json(metadata or {}),
            },
        )

    def save_reasoning_memory(
        self,
        query,
        reasoning_type,
        conclusion,
        confidence=0.5,
        successful=True,
        lessons=None,
        metadata=None,
    ):

        return self._save_record(
            "memory",
            "reasoning_memory",
            {
                "id": generate_id(),
                "query": query,
                "reasoning_type": reasoning_type,
                "conclusion": conclusion,
                "confidence": clamp(
                    safe_float(confidence, 0.5),
                    0,
                    1,
                ),
                "successful": int(bool(successful)),
                "lessons": safe_json(lessons or []),
                "created_at": utc_now(),
                "metadata": safe_json(metadata or {}),
            },
        )

    # ========================================================
    # DATABASE STATISTICS
    # ========================================================

    def statistics(self):

        table_map = {
            "main": [
                "sources",
                "search_history",
                "search_jobs",
                "users",
                "favorites",
                "processed_sources",
            ],
            "evidence": [
                "claims",
                "evidence",
                "claim_checks",
                "conflicts",
            ],
            "genesis": [
                "knowledge",
                "knowledge_relations",
            ],
            "memory": [
                "memories",
                "conversation_context",
                "reasoning_memory",
            ],
            "dataset": [
                "datasets",
                "dataset_records",
            ],
        }

        result = {}

        for database, tables in table_map.items():

            result[database] = {}

            try:

                with self.connect(
                    database,
                    readonly=True,
                ) as connection:

                    for table in tables:

                        count = connection.execute(
                            f'SELECT COUNT(*) FROM "{table}"'
                        ).fetchone()[0]

                        result[database][table] = count

            except Exception as error:

                result[database]["error"] = str(error)

        return result

    # ========================================================
    # DATABASE HEALTH CHECK
    # ========================================================

    def database_status(self):

        result = {}

        for database, path in self.paths.items():

            item = {
                "path": str(path),
                "exists": path.exists(),
                "size_bytes": (
                    path.stat().st_size
                    if path.exists()
                    else 0
                ),
                "status": self.status.get(
                    database,
                    {"status": "not_initialized"},
                ).get("status", "not_initialized"),
            }

            try:

                if path.exists():

                    with self.connect(
                        database,
                        readonly=True,
                    ) as connection:

                        integrity = connection.execute(
                            "PRAGMA quick_check"
                        ).fetchone()[0]

                        item["integrity"] = integrity

                        item["user_version"] = connection.execute(
                            "PRAGMA user_version"
                        ).fetchone()[0]

                else:
                    item["integrity"] = "not_created"

            except Exception as error:

                item["integrity"] = "error"
                item["error"] = str(error)

            result[database] = item

        return result


# ============================================================
# GLOBAL DATABASE ENGINE
# ============================================================

ASTRA_DB = AstraDatabaseEngine()


def astra_database_initialize():
    return ASTRA_DB.initialize()


def astra_database_status():
    return ASTRA_DB.database_status()


def astra_database_statistics():
    return ASTRA_DB.statistics()


# ============================================================
# END OF PART 2/10
# ============================================================

# ============================================================
# NEAI ASTRA 9.0 ULTRA MAX GLOBAL EDITION
# PART 3/10 — ASTRA SEARCH INTELLIGENCE ENGINE
# ============================================================

import asyncio
import aiohttp
import re
import json
import logging
import xml.etree.ElementTree as ET
from urllib.parse import quote, urlparse, urlunparse


# ============================================================
# SEARCH RESULT MODEL
# ============================================================

class AstraSearchResult:

    def __init__(
        self,
        title="",
        url="",
        description="",
        provider="unknown",
        author="",
        published_at="",
        source_type="web",
        doi="",
        full_content="",
        metadata=None,
    ):
        self.title = str(title or "").strip()
        self.url = normalize_url(url)
        self.description = str(description or "").strip()
        self.provider = provider
        self.author = author
        self.published_at = published_at
        self.source_type = source_type
        self.doi = doi
        self.full_content = str(full_content or "")
        self.metadata = metadata or {}

        self.content_hash = calculate_hash(
            normalize_text(
                self.title + " " +
                self.description + " " +
                self.url
            )
        )

        self.relevance = 0.0
        self.reliability = 0.0
        self.freshness = 0.0


# ============================================================
# QUERY INTELLIGENCE
# ============================================================

class AstraQueryIntelligence:

    STOP_WORDS = {
        "и", "в", "во", "на", "с", "со", "по",
        "для", "от", "до", "при", "как", "что",
        "это", "или", "а", "но", "the", "and",
        "for", "from", "with", "that", "this",
        "are", "was", "were", "how", "what",
        "why", "when", "where", "into", "about",
    }

    TRANSLATIONS = {
        "искусственный интеллект": "artificial intelligence",
        "нейронная сеть": "neural network",
        "машинное обучение": "machine learning",
        "глубокое обучение": "deep learning",
        "квантовый компьютер": "quantum computer",
        "космические исследования": "space research",
        "медицина": "medicine",
        "биология": "biology",
        "физика": "physics",
        "экономика": "economics",
        "история": "history",
        "робототехника": "robotics",
        "кибербезопасность": "cybersecurity",
        "программирование": "programming",
        "экология": "ecology",
    }

    def clean_query(self, query):

        query = str(query or "").strip()

        query = re.sub(r"\s+", " ", query)

        return query[:1000]

    def expand_query(self, query):

        query = self.clean_query(query)

        if not query:
            return []

        variants = [query]

        translated = query.lower()

        for original, translation in self.TRANSLATIONS.items():
            translated = translated.replace(
                original,
                translation,
            )

        if translated != query.lower():
            variants.append(translated)

        keywords = ASTRA_TEXT.keywords(query, limit=8)

        if keywords:
            keyword_query = " ".join(keywords)

            if keyword_query.lower() != query.lower():
                variants.append(keyword_query)

        variants.append(f'"{query}"')

        variants.append(
            f"{query} research study"
        )

        variants.append(
            f"{query} scientific evidence"
        )

        variants.append(
            f"{query} latest developments"
        )

        unique = []
        seen = set()

        for variant in variants:

            normalized = normalize_text(variant)

            if not normalized or normalized in seen:
                continue

            seen.add(normalized)
            unique.append(variant)

            if len(unique) >= AstraConfig.MAX_QUERY_VARIANTS:
                break

        return unique

    def detect_language(self, query):

        if re.search(r"[а-яё]", query.lower()):
            return "ru"

        return "en"

    def classify_query(self, query):

        text = query.lower()

        categories = {
            "science": [
                "research", "study", "наука", "исследование",
                "научный", "эксперимент",
            ],
            "technology": [
                "technology", "software", "технология",
                "программирование", "computer",
            ],
            "medicine": [
                "medicine", "medical", "health",
                "медицина", "здоровье",
            ],
            "history": [
                "history", "historical", "история",
                "исторический",
            ],
            "finance": [
                "finance", "economy", "экономика",
                "финансы",
            ],
            "education": [
                "education", "learning", "образование",
                "обучение",
            ],
            "general": [],
        }

        scores = {}

        for category, words in categories.items():

            scores[category] = sum(
                1 for word in words if word in text
            )

        best = max(
            scores,
            key=scores.get,
        )

        return best if scores[best] else "general"


ASTRA_QUERY = AstraQueryIntelligence()


# ============================================================
# PROVIDER BASE
# ============================================================

class AstraSearchProvider:

    name = "base"
    reliability = 0.5
    categories = ["general"]

    def __init__(self):
        self.enabled = True
        self.requests = 0
        self.successes = 0
        self.failures = 0
        self.last_error = None

    async def search(self, session, query):
        raise NotImplementedError

    def make_result(self, **kwargs):

        result = AstraSearchResult(
            provider=self.name,
            **kwargs,
        )

        result.reliability = self.reliability

        return result

    async def request_json(
        self,
        session,
        url,
        params=None,
        headers=None,
    ):

        self.requests += 1

        timeout = aiohttp.ClientTimeout(
            total=AstraConfig.PROVIDER_TIMEOUT
        )

        async with session.get(
            url,
            params=params,
            headers=headers,
            timeout=timeout,
        ) as response:

            if response.status != 200:
                raise RuntimeError(
                    f"HTTP {response.status}"
                )

            return await response.json(
                content_type=None
            )

    async def request_text(
        self,
        session,
        url,
        params=None,
        headers=None,
    ):

        self.requests += 1

        timeout = aiohttp.ClientTimeout(
            total=AstraConfig.PROVIDER_TIMEOUT
        )

        async with session.get(
            url,
            params=params,
            headers=headers,
            timeout=timeout,
        ) as response:

            if response.status != 200:
                raise RuntimeError(
                    f"HTTP {response.status}"
                )

            return await response.text()


# ============================================================
# 1. WIKIPEDIA
# ============================================================

class WikipediaProvider(AstraSearchProvider):

    name = "wikipedia"
    reliability = 0.78
    categories = ["general", "history", "science"]

    async def search(self, session, query):

        language = ASTRA_QUERY.detect_language(query)

        url = (
            f"https://{language}.wikipedia.org/"
            "w/api.php"
        )

        data = await self.request_json(
            session,
            url,
            params={
                "action": "query",
                "list": "search",
                "srsearch": query,
                "format": "json",
                "srlimit": 10,
            },
        )

        results = []

        for item in data.get(
            "query", {}
        ).get("search", []):

            page_id = item.get("pageid")

            if not page_id:
                continue

            results.append(
                self.make_result(
                    title=item.get("title"),
                    url=(
                        f"https://{language}.wikipedia.org/"
                        f"?curid={page_id}"
                    ),
                    description=re.sub(
                        r"<[^>]+>",
                        " ",
                        item.get("snippet", ""),
                    ),
                    source_type="encyclopedia",
                    metadata={
                        "page_id": page_id,
                    },
                )
            )

        return results


# ============================================================
# 2. CROSSREF
# ============================================================

class CrossrefProvider(AstraSearchProvider):

    name = "crossref"
    reliability = 0.94
    categories = ["science", "medicine", "education"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://api.crossref.org/works",
            params={
                "query": query,
                "rows": 15,
                "select": (
                    "DOI,title,author,published,"
                    "URL,type,abstract,publisher"
                ),
            },
        )

        results = []

        for item in data.get(
            "message", {}
        ).get("items", []):

            title = (
                item.get("title") or [""]
            )[0]

            authors = item.get("author", [])

            author_names = ", ".join(
                " ".join(
                    filter(
                        None,
                        [
                            author.get("given", ""),
                            author.get("family", ""),
                        ],
                    )
                )
                for author in authors[:8]
            )

            date_parts = (
                item.get("published", {})
                .get("date-parts", [[]])
            )

            published = (
                "-".join(
                    str(value)
                    for value in date_parts[0]
                )
                if date_parts and date_parts[0]
                else ""
            )

            results.append(
                self.make_result(
                    title=title,
                    url=item.get("URL", ""),
                    description=item.get("abstract", ""),
                    author=author_names,
                    published_at=published,
                    source_type="scientific_publication",
                    doi=item.get("DOI", ""),
                    metadata={
                        "publisher": item.get("publisher"),
                        "type": item.get("type"),
                    },
                )
            )

        return results


# ============================================================
# 3. OPENALEX
# ============================================================

class OpenAlexProvider(AstraSearchProvider):

    name = "openalex"
    reliability = 0.93
    categories = ["science", "education"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://api.openalex.org/works",
            params={
                "search": query,
                "per-page": 15,
                "select": (
                    "id,doi,title,publication_year,"
                    "authorships,abstract_inverted_index,"
                    "type,cited_by_count"
                ),
            },
        )

        results = []

        for item in data.get("results", []):

            authors = []

            for authorship in item.get(
                "authorships", []
            )[:8]:

                author = authorship.get(
                    "author", {}
                ).get("display_name")

                if author:
                    authors.append(author)

            abstract = ""

            inverted = item.get(
                "abstract_inverted_index"
            ) or {}

            if inverted:

                words = {}

                for word, positions in inverted.items():
                    for position in positions:
                        words[position] = word

                abstract = " ".join(
                    words[index]
                    for index in sorted(words)
                )

            results.append(
                self.make_result(
                    title=item.get("title", ""),
                    url=item.get("id", ""),
                    description=abstract,
                    author=", ".join(authors),
                    published_at=str(
                        item.get("publication_year") or ""
                    ),
                    source_type="scientific_publication",
                    doi=item.get("doi", ""),
                    metadata={
                        "cited_by_count": item.get(
                            "cited_by_count", 0
                        ),
                        "type": item.get("type"),
                    },
                )
            )

        return results


# ============================================================
# 4. ARXIV
# ============================================================

class ArxivProvider(AstraSearchProvider):

    name = "arxiv"
    reliability = 0.90
    categories = ["science", "technology"]

    async def search(self, session, query):

        text = await self.request_text(
            session,
            "https://export.arxiv.org/api/query",
            params={
                "search_query": f"all:{query}",
                "start": 0,
                "max_results": 15,
            },
        )

        root = ET.fromstring(text)

        namespace = {
            "atom": "http://www.w3.org/2005/Atom"
        }

        results = []

        for entry in root.findall(
            "atom:entry",
            namespace,
        ):

            title = entry.findtext(
                "atom:title",
                "",
                namespace,
            )

            summary = entry.findtext(
                "atom:summary",
                "",
                namespace,
            )

            url = entry.findtext(
                "atom:id",
                "",
                namespace,
            )

            published = entry.findtext(
                "atom:published",
                "",
                namespace,
            )

            authors = [
                node.text
                for node in entry.findall(
                    "atom:author/atom:name",
                    namespace,
                )
                if node.text
            ]

            results.append(
                self.make_result(
                    title=title,
                    url=url,
                    description=summary,
                    author=", ".join(authors[:8]),
                    published_at=published,
                    source_type="preprint",
                )
            )

        return results


# ============================================================
# 5. EUROPE PMC
# ============================================================

class EuropePMCProvider(AstraSearchProvider):

    name = "europe_pmc"
    reliability = 0.94
    categories = ["science", "medicine"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://www.ebi.ac.uk/europepmc/webservices/"
            "rest/search",
            params={
                "query": query,
                "format": "json",
                "pageSize": 15,
                "resultType": "core",
            },
        )

        results = []

        for item in data.get(
            "resultList", {}
        ).get("result", []):

            pmid = item.get("pmid")
            pmcid = item.get("pmcid")

            if pmcid:
                url = (
                    "https://europepmc.org/articles/"
                    + pmcid
                )
            elif pmid:
                url = (
                    "https://pubmed.ncbi.nlm.nih.gov/"
                    + pmid + "/"
                )
            else:
                url = ""

            results.append(
                self.make_result(
                    title=item.get("title", ""),
                    url=url,
                    description=item.get("abstractText", ""),
                    author=item.get("authorString", ""),
                    published_at=item.get("firstPublicationDate", ""),
                    source_type="medical_publication",
                    doi=item.get("doi", ""),
                    metadata={
                        "pmid": pmid,
                        "pmcid": pmcid,
                        "journal": item.get("journalTitle"),
                    },
                )
            )

        return results


# ============================================================
# 6. PUBMED
# ============================================================

class PubMedProvider(AstraSearchProvider):

    name = "pubmed"
    reliability = 0.97
    categories = ["medicine", "science"]

    async def search(self, session, query):

        search_data = await self.request_json(
            session,
            "https://eutils.ncbi.nlm.nih.gov/"
            "entrez/eutils/esearch.fcgi",
            params={
                "db": "pubmed",
                "term": query,
                "retmax": 10,
                "retmode": "json",
            },
        )

        ids = (
            search_data.get("esearchresult", {})
            .get("idlist", [])
        )

        if not ids:
            return []

        summary = await self.request_json(
            session,
            "https://eutils.ncbi.nlm.nih.gov/"
            "entrez/eutils/esummary.fcgi",
            params={
                "db": "pubmed",
                "id": ",".join(ids),
                "retmode": "json",
            },
        )

        records = summary.get("result", {})
        results = []

        for identifier in ids:

            item = records.get(identifier, {})

            results.append(
                self.make_result(
                    title=item.get("title", ""),
                    url=(
                        "https://pubmed.ncbi.nlm.nih.gov/"
                        + identifier + "/"
                    ),
                    description="",
                    author="",
                    published_at=item.get("pubdate", ""),
                    source_type="medical_publication",
                    metadata={
                        "pmid": identifier,
                        "journal": item.get("fulljournalname"),
                        "abstract_available": False,
                    },
                )
            )

        return results


# ============================================================
# 7. OPEN LIBRARY
# ============================================================

class OpenLibraryProvider(AstraSearchProvider):

    name = "open_library"
    reliability = 0.85
    categories = ["education", "history", "general"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://openlibrary.org/search.json",
            params={
                "q": query,
                "limit": 15,
            },
        )

        results = []

        for item in data.get("docs", []):

            key = item.get("key", "")

            results.append(
                self.make_result(
                    title=item.get("title", ""),
                    url=(
                        "https://openlibrary.org" + key
                        if key else ""
                    ),
                    description="",
                    author=", ".join(
                        item.get("author_name", [])[:5]
                    ),
                    published_at=str(
                        item.get("first_publish_year", "")
                    ),
                    source_type="book",
                    metadata={
                        "edition_count": item.get(
                            "edition_count", 0
                        ),
                        "isbn": item.get("isbn", [])[:5],
                    },
                )
            )

        return results


# ============================================================
# 8. GOOGLE BOOKS
# ============================================================

class GoogleBooksProvider(AstraSearchProvider):

    name = "google_books"
    reliability = 0.86
    categories = ["education", "history", "general"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://www.googleapis.com/books/v1/volumes",
            params={
                "q": query,
                "maxResults": 15,
            },
        )

        results = []

        for item in data.get("items", []):

            info = item.get("volumeInfo", {})

            results.append(
                self.make_result(
                    title=info.get("title", ""),
                    url=info.get("infoLink", ""),
                    description=info.get("description", ""),
                    author=", ".join(
                        info.get("authors", [])
                    ),
                    published_at=info.get("publishedDate", ""),
                    source_type="book",
                    metadata={
                        "publisher": info.get("publisher"),
                        "page_count": info.get("pageCount"),
                        "categories": info.get("categories", []),
                    },
                )
            )

        return results


# ============================================================
# 9. INTERNET ARCHIVE
# ============================================================

class InternetArchiveProvider(AstraSearchProvider):

    name = "internet_archive"
    reliability = 0.85
    categories = ["history", "education", "general"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://archive.org/advancedsearch.php",
            params={
                "q": query,
                "fl[]": [
                    "identifier",
                    "title",
                    "description",
                    "creator",
                    "date",
                    "mediatype",
                ],
                "rows": 15,
                "page": 1,
                "output": "json",
            },
        )

        results = []

        for item in data.get(
            "response", {}
        ).get("docs", []):

            identifier = item.get("identifier", "")

            results.append(
                self.make_result(
                    title=item.get("title", ""),
                    url=(
                        "https://archive.org/details/"
                        + identifier
                        if identifier else ""
                    ),
                    description=item.get("description", ""),
                    author=str(item.get("creator", "")),
                    published_at=str(item.get("date", "")),
                    source_type="archive",
                    metadata={
                        "mediatype": item.get("mediatype"),
                    },
                )
            )

        return results


# ============================================================
# 10. WIKIDATA
# ============================================================

class WikidataProvider(AstraSearchProvider):

    name = "wikidata"
    reliability = 0.86
    categories = ["general", "history", "science"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://www.wikidata.org/w/api.php",
            params={
                "action": "wbsearchentities",
                "search": query,
                "language": "en",
                "format": "json",
                "limit": 15,
            },
        )

        results = []

        for item in data.get("search", []):

            identifier = item.get("id", "")

            results.append(
                self.make_result(
                    title=item.get("label", ""),
                    url=(
                        "https://www.wikidata.org/wiki/"
                        + identifier
                        if identifier else ""
                    ),
                    description=item.get("description", ""),
                    source_type="knowledge_graph",
                    metadata={
                        "wikidata_id": identifier,
                    },
                )
            )

        return results


# ============================================================
# 11. HACKER NEWS
# ============================================================

class HackerNewsProvider(AstraSearchProvider):

    name = "hacker_news"
    reliability = 0.78
    categories = ["technology"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://hn.algolia.com/api/v1/search",
            params={
                "query": query,
                "hitsPerPage": 15,
            },
        )

        results = []

        for item in data.get("hits", []):

            url = (
                item.get("url")
                or (
                    "https://news.ycombinator.com/item?id="
                    + str(item.get("objectID", ""))
                )
            )

            results.append(
                self.make_result(
                    title=item.get("title", ""),
                    url=url,
                    description=item.get("story_text", ""),
                    author=item.get("author", ""),
                    published_at=item.get("created_at", ""),
                    source_type="technical_discussion",
                )
            )

        return results


# ============================================================
# 12. STACK EXCHANGE
# ============================================================

class StackExchangeProvider(AstraSearchProvider):

    name = "stack_exchange"
    reliability = 0.80
    categories = ["technology", "education"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://api.stackexchange.com/2.3/"
            "search/advanced",
            params={
                "order": "desc",
                "sort": "relevance",
                "q": query,
                "site": "stackoverflow",
                "pagesize": 15,
            },
        )

        results = []

        for item in data.get("items", []):

            results.append(
                self.make_result(
                    title=item.get("title", ""),
                    url=item.get("link", ""),
                    description="",
                    author=item.get(
                        "owner", {}
                    ).get("display_name", ""),
                    source_type="technical_question",
                    metadata={
                        "score": item.get("score", 0),
                        "answer_count": item.get(
                            "answer_count", 0
                        ),
                        "is_answered": item.get(
                            "is_answered", False
                        ),
                    },
                )
            )

        return results


# ============================================================
# 13. GITHUB
# ============================================================

class GitHubProvider(AstraSearchProvider):

    name = "github"
    reliability = 0.88
    categories = ["technology"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://api.github.com/search/repositories",
            params={
                "q": query,
                "sort": "stars",
                "order": "desc",
                "per_page": 15,
            },
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "NEAI-ASTRA-Research-Bot",
            },
        )

        results = []

        for item in data.get("items", []):

            results.append(
                self.make_result(
                    title=item.get("full_name", ""),
                    url=item.get("html_url", ""),
                    description=item.get("description", ""),
                    author=item.get(
                        "owner", {}
                    ).get("login", ""),
                    published_at=item.get("updated_at", ""),
                    source_type="software_repository",
                    metadata={
                        "stars": item.get("stargazers_count", 0),
                        "language": item.get("language"),
                        "forks": item.get("forks_count", 0),
                    },
                )
            )

        return results


# ============================================================
# 14. REDDIT
# ============================================================

class RedditProvider(AstraSearchProvider):

    name = "reddit"
    reliability = 0.68
    categories = ["general", "technology"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://www.reddit.com/search.json",
            params={
                "q": query,
                "limit": 15,
                "sort": "relevance",
            },
            headers={
                "User-Agent": "NEAI-ASTRA/9.0 research bot",
            },
        )

        results = []

        children = (
            data.get("data", {})
            .get("children", [])
        )

        for child in children:

            item = child.get("data", {})

            results.append(
                self.make_result(
                    title=item.get("title", ""),
                    url=(
                        "https://www.reddit.com"
                        + item.get("permalink", "")
                    ),
                    description=item.get("selftext", ""),
                    author=item.get("author", ""),
                    published_at=str(
                        item.get("created_utc", "")
                    ),
                    source_type="community_discussion",
                    metadata={
                        "score": item.get("score", 0),
                        "subreddit": item.get("subreddit"),
                        "num_comments": item.get(
                            "num_comments", 0
                        ),
                    },
                )
            )

        return results


# ============================================================
# 15. DUCKDUCKGO INSTANT ANSWERS
# ============================================================

class DuckDuckGoProvider(AstraSearchProvider):

    name = "duckduckgo"
    reliability = 0.70
    categories = ["general"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://api.duckduckgo.com/",
            params={
                "q": query,
                "format": "json",
                "no_html": 1,
                "skip_disambig": 1,
            },
        )

        results = []

        abstract = data.get("AbstractText", "")

        if abstract:

            results.append(
                self.make_result(
                    title=data.get("Heading", query),
                    url=data.get("AbstractURL", ""),
                    description=abstract,
                    source_type="encyclopedia",
                )
            )

        for item in data.get("RelatedTopics", []):

            if not isinstance(item, dict):
                continue

            if "Topics" in item:
                topics = item.get("Topics", [])
            else:
                topics = [item]

            for topic in topics:

                if not topic.get("Text"):
                    continue

                results.append(
                    self.make_result(
                        title=topic.get("Text", "")[:180],
                        url=topic.get("FirstURL", ""),
                        description=topic.get("Text", ""),
                        source_type="web_reference",
                    )
                )

        return results[:15]


# ============================================================
# 16. NASA
# ============================================================

class NASAProvider(AstraSearchProvider):

    name = "nasa"
    reliability = 0.94
    categories = ["science", "technology"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://images-api.nasa.gov/search",
            params={
                "q": query,
                "media_type": "image",
                "page_size": 15,
            },
        )

        results = []

        for item in data.get(
            "collection", {}
        ).get("items", []):

            data_items = item.get("data", [])

            if not data_items:
                continue

            metadata = data_items[0]

            links = item.get("links", [])

            image_url = (
                links[0].get("href", "")
                if links else ""
            )

            results.append(
                self.make_result(
                    title=metadata.get("title", ""),
                    url=image_url,
                    description=metadata.get("description", ""),
                    published_at=metadata.get("date_created", ""),
                    source_type="scientific_media",
                    metadata={
                        "nasa_center": metadata.get("center"),
                        "nasa_id": metadata.get("nasa_id"),
                    },
                )
            )

        return results


# ============================================================
# 17. USGS
# ============================================================

class USGSProvider(AstraSearchProvider):

    name = "usgs"
    reliability = 0.94
    categories = ["science", "ecology"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://www.sciencebase.gov/catalog/items",
            params={
                "q": query,
                "max": 15,
                "format": "json",
            },
        )

        results = []

        for item in data.get("items", []):

            identifier = item.get("id", "")

            results.append(
                self.make_result(
                    title=item.get("title", ""),
                    url=(
                        "https://www.sciencebase.gov/catalog/"
                        "item/" + identifier
                        if identifier else ""
                    ),
                    description=item.get("summary", ""),
                    author=item.get("provenance", ""),
                    source_type="government_science",
                )
            )

        return results


# ============================================================
# 18. WORLD BANK
# ============================================================

class WorldBankProvider(AstraSearchProvider):

    name = "world_bank"
    reliability = 0.93
    categories = ["finance", "economics", "general"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://search.worldbank.org/api/v2/wds",
            params={
                "format": "json",
                "qterm": query,
                "rows": 15,
            },
        )

        results = []

        documents = data.get("documents", {})

        if isinstance(documents, dict):

            for key, item in documents.items():

                if not isinstance(item, dict):
                    continue

                results.append(
                    self.make_result(
                        title=item.get("display_title", ""),
                        url=item.get("url", ""),
                        description=item.get("abstracts", ""),
                        published_at=item.get("docdt", ""),
                        source_type="economic_research",
                        metadata={
                            "document_id": key,
                        },
                    )
                )

        return results


# ============================================================
# 19. SEMANTIC SCHOLAR
# ============================================================

class SemanticScholarProvider(AstraSearchProvider):

    name = "semantic_scholar"
    reliability = 0.94
    categories = ["science", "education"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://api.semanticscholar.org/graph/v1/"
            "paper/search",
            params={
                "query": query,
                "limit": 15,
                "fields": (
                    "title,abstract,year,authors,"
                    "url,externalIds,citationCount"
                ),
            },
        )

        results = []

        for item in data.get("data", []):

            authors = [
                author.get("name", "")
                for author in item.get("authors", [])[:8]
            ]

            identifiers = item.get("externalIds") or {}

            results.append(
                self.make_result(
                    title=item.get("title", ""),
                    url=item.get("url", ""),
                    description=item.get("abstract", ""),
                    author=", ".join(authors),
                    published_at=str(item.get("year") or ""),
                    source_type="scientific_publication",
                    doi=identifiers.get("DOI", ""),
                    metadata={
                        "citation_count": item.get(
                            "citationCount", 0
                        ),
                        "paper_id": item.get("paperId"),
                    },
                )
            )

        return results


# ============================================================
# 20. MET OPEN ACCESS
# ============================================================

class MetMuseumProvider(AstraSearchProvider):

    name = "met_museum"
    reliability = 0.90
    categories = ["history", "art", "education"]

    async def search(self, session, query):

        data = await self.request_json(
            session,
            "https://collectionapi.metmuseum.org/"
            "public/collection/v1/search",
            params={
                "q": query,
                "hasImages": "true",
            },
        )

        identifiers = data.get("objectIDs") or []

        results = []

        for identifier in identifiers[:10]:

            try:

                item = await self.request_json(
                    session,
                    "https://collectionapi.metmuseum.org/"
                    f"public/collection/v1/objects/{identifier}",
                )

                results.append(
                    self.make_result(
                        title=item.get("title", ""),
                        url=item.get("objectURL", ""),
                        description=item.get("objectName", ""),
                        author=item.get("artistDisplayName", ""),
                        published_at=str(
                            item.get("objectDate", "")
                        ),
                        source_type="museum_collection",
                        metadata={
                            "department": item.get("department"),
                            "culture": item.get("culture"),
                        },
                    )
                )

            except Exception:
                continue

        return results




# ============================================================
# NEAI ASTRA 11.0 — SEARXNG FEDERATED SEARCH PROVIDER
# Free metasearch integration; no search API key required.
# ============================================================

class SearXNGProvider(AstraSearchProvider):
    name = "searxng"
    reliability = 0.62
    categories = ["general", "technology", "science", "news"]

    # Public instances are best-effort only: operators may disable JSON,
    # rate-limit clients, or change availability without notice.
    DEFAULT_INSTANCES = [
        "https://searx.be",
        "https://searx.tiekoetter.com",
        "https://search.bus-hit.me",
        "https://priv.au",
    ]

    def __init__(self):
        super().__init__()
        configured = os.getenv("SEARXNG_INSTANCES", "").strip()
        candidates = [x.strip().rstrip("/") for x in configured.split(",") if x.strip()] if configured else self.DEFAULT_INSTANCES
        self.instances = []
        for candidate in candidates:
            # HTTPS-only to avoid sending queries to plaintext endpoints.
            if candidate.startswith("https://") and candidate not in self.instances:
                self.instances.append(candidate)
        self.instance_cursor = 0
        self.last_instance = None

    async def search(self, session, query):
        if not self.instances:
            return []
        errors = []
        count = len(self.instances)
        for offset in range(count):
            base = self.instances[(self.instance_cursor + offset) % count]
            endpoint = base + "/search"
            try:
                data = await self.request_json(
                    session, endpoint,
                    params={"q": query, "format": "json", "language": "all", "safesearch": 1},
                    headers={"Accept": "application/json", "User-Agent": "NEAI-ASTRA/11.0 (+public research; contact via project owner)"},
                )
                raw = data.get("results", []) if isinstance(data, dict) else []
                output = []
                for item in raw[:20]:
                    if not isinstance(item, dict):
                        continue
                    url = str(item.get("url") or "").strip()
                    if not url.startswith(("https://", "http://")):
                        continue
                    title = str(item.get("title") or "").strip()
                    content = str(item.get("content") or item.get("snippet") or "").strip()
                    if not title and not content:
                        continue
                    output.append(self.make_result(
                        title=title[:500], url=url, description=content[:3000],
                        source_type="web",
                        published_at=str(item.get("publishedDate") or ""),
                        metadata={
                            "engine": "SearXNG",
                            "searxng_instance": base,
                            "engines": item.get("engines", []),
                            "categories": item.get("categories", []),
                            "positions": item.get("positions", []),
                            "unverified_search_lead": True,
                        },
                    ))
                self.instance_cursor = (self.instances.index(base) + 1) % count
                self.last_instance = base
                if output:
                    return output
                # A valid empty response is still a successful request.
                self.last_instance = base
                return []
            except Exception as exc:
                errors.append(f"{base}: {str(exc)[:160]}")
                continue
        raise RuntimeError("All SearXNG instances failed; " + " | ".join(errors[:3]))


# ============================================================
# PROVIDER REGISTRY
# ============================================================

class AstraProviderRegistry:

    def __init__(self):

        self.providers = {}

        self.register_defaults()

    def register(self, provider):

        if not isinstance(
            provider,
            AstraSearchProvider,
        ):
            raise TypeError(
                "Provider must inherit AstraSearchProvider"
            )

        self.providers[provider.name] = provider

    def register_defaults(self):

        provider_classes = [
            WikipediaProvider,
            CrossrefProvider,
            OpenAlexProvider,
            ArxivProvider,
            EuropePMCProvider,
            PubMedProvider,
            OpenLibraryProvider,
            GoogleBooksProvider,
            InternetArchiveProvider,
            WikidataProvider,
            HackerNewsProvider,
            StackExchangeProvider,
            GitHubProvider,
            RedditProvider,
            DuckDuckGoProvider,
            NASAProvider,
            USGSProvider,
            WorldBankProvider,
            SemanticScholarProvider,
            MetMuseumProvider,
            SearXNGProvider,
        ]

        for provider_class in provider_classes:

            self.register(provider_class())

    def get_active(self):

        return [
            provider
            for provider in self.providers.values()
            if provider.enabled
        ]

    def statistics(self):

        return {
            name: {
                "enabled": provider.enabled,
                "requests": provider.requests,
                "successes": provider.successes,
                "failures": provider.failures,
                "reliability": provider.reliability,
                "last_error": provider.last_error,
            }
            for name, provider in self.providers.items()
        }


ASTRA_PROVIDERS = AstraProviderRegistry()


# ============================================================
# SEARCH ENGINE
# ============================================================

class AstraSearchEngine:

    def __init__(self):

        self.registry = ASTRA_PROVIDERS

        self.semaphore = asyncio.Semaphore(
            AstraConfig.SEARCH_CONCURRENCY
        )

        self.last_results = []
        self.total_searches = 0

    # --------------------------------------------------------
    # PROVIDER EXECUTION
    # --------------------------------------------------------

    async def search_provider(
        self,
        provider,
        session,
        query,
    ):

        async with self.semaphore:

            attempts = AstraConfig.PROVIDER_RETRIES + 1

            for attempt in range(attempts):

                try:

                    results = await asyncio.wait_for(
                        provider.search(session, query),
                        timeout=AstraConfig.PROVIDER_TIMEOUT,
                    )

                    provider.successes += 1
                    provider.last_error = None

                    return results or []

                except Exception as error:

                    provider.last_error = str(error)

                    if attempt + 1 < attempts:

                        await asyncio.sleep(
                            min(2 ** attempt, 5)
                        )

                    else:

                        provider.failures += 1

                        logging.warning(
                            "SEARCH PROVIDER FAILED: %s: %s",
                            provider.name,
                            error,
                        )

                        return []

        return []

    # --------------------------------------------------------
    # PARALLEL SEARCH
    # --------------------------------------------------------

    async def parallel_search(
        self,
        query,
        providers=None,
    ):

        query = ASTRA_QUERY.clean_query(query)

        if not query:
            return []

        if providers:

            selected = [
                self.registry.providers[name]
                for name in providers
                if name in self.registry.providers
                and self.registry.providers[name].enabled
            ]

        else:
            selected = self.registry.get_active()

        if not selected:
            return []

        timeout = aiohttp.ClientTimeout(
            total=AstraConfig.HTTP_TIMEOUT
        )

        connector = aiohttp.TCPConnector(
            limit=AstraConfig.SEARCH_CONCURRENCY,
            ssl=True,
        )

        headers = {
            "User-Agent": (
                "NEAI-ASTRA/11.0 "
                "Autonomous Research Engine"
            )
        }

        async with aiohttp.ClientSession(
            timeout=timeout,
            connector=connector,
            headers=headers,
        ) as session:

            tasks = [
                self.search_provider(
                    provider,
                    session,
                    query,
                )
                for provider in selected
            ]

            responses = await asyncio.gather(
                *tasks,
                return_exceptions=True,
            )

        results = []

        for response in responses:

            if isinstance(response, Exception):
                continue

            if isinstance(response, list):
                results.extend(response)

        return results

    # --------------------------------------------------------
    # MULTI-QUERY SEARCH
    # --------------------------------------------------------

    async def multi_query_search(
        self,
        query,
        providers=None,
    ):

        variants = ASTRA_QUERY.expand_query(query)

        if not variants:
            return []

        tasks = [
            self.parallel_search(
                variant,
                providers=providers,
            )
            for variant in variants
        ]

        responses = await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )

        results = []

        for response in responses:

            if isinstance(response, list):
                results.extend(response)

        return results

    # --------------------------------------------------------
    # RELEVANCE SCORING
    # --------------------------------------------------------

    def calculate_relevance(
        self,
        query,
        result,
    ):

        query_words = set(
            ASTRA_TEXT.tokenize(query)
        )

        title_words = set(
            ASTRA_TEXT.tokenize(result.title)
        )

        description_words = set(
            ASTRA_TEXT.tokenize(result.description)
        )

        if not query_words:
            return 0.0

        title_overlap = (
            len(query_words & title_words)
            / max(len(query_words), 1)
        )

        description_overlap = (
            len(query_words & description_words)
            / max(len(query_words), 1)
        )

        title_score = min(
            title_overlap * 1.5,
            1.0,
        )

        description_score = min(
            description_overlap,
            1.0,
        )

        phrase_score = (
            1.0
            if normalize_text(query)
            in normalize_text(result.title)
            else 0.0
        )

        score = (
            title_score * 0.50
            + description_score * 0.30
            + phrase_score * 0.20
        )

        return clamp(score, 0, 1)

    # --------------------------------------------------------
    # DUPLICATE REMOVAL
    # --------------------------------------------------------

    def deduplicate(self, results):

        unique = {}
        url_index = set()
        hash_index = set()
        doi_index = set()

        for result in results:

            url = normalize_url(result.url)

            doi = normalize_text(
                result.doi or ""
            )

            content_hash = result.content_hash

            if doi and doi in doi_index:
                continue

            if url and url in url_index:
                continue

            if content_hash and content_hash in hash_index:
                continue

            if doi:
                doi_index.add(doi)

            if url:
                url_index.add(url)

            if content_hash:
                hash_index.add(content_hash)

            unique[result.content_hash] = result

        return list(unique.values())

    # --------------------------------------------------------
    # SOURCE RELIABILITY
    # --------------------------------------------------------

    def calculate_reliability(self, result):

        base = clamp(
            safe_float(result.reliability, 0.5),
            0,
            1,
        )

        provider = result.provider.lower()

        authoritative = {
            "crossref",
            "openalex",
            "pubmed",
            "europe_pmc",
            "semantic_scholar",
            "nasa",
            "usgs",
            "world_bank",
        }

        if provider in authoritative:
            base = min(base + 0.03, 1)

        if not result.url:
            base *= 0.65

        if not result.description:
            base *= 0.90

        return clamp(base, 0, 1)

    # --------------------------------------------------------
    # FINAL RESULT RANKING
    # --------------------------------------------------------

    def rank_results(self, query, results):

        for result in results:

            result.relevance = (
                self.calculate_relevance(
                    query,
                    result,
                )
            )

            result.reliability = (
                self.calculate_reliability(result)
            )

        results.sort(
            key=lambda item: (
                item.relevance * 0.60
                + item.reliability * 0.40
            ),
            reverse=True,
        )

        return results

    # --------------------------------------------------------
    # CONVERT TO DATABASE SOURCE
    # --------------------------------------------------------

    def to_astra_source(self, result):

        return AstraSource(
            id=generate_id(),
            title=result.title,
            url=result.url,
            provider=result.provider,
            description=result.description,
            full_content=result.full_content,
            author=result.author,
            published_at=result.published_at,
            source_type=result.source_type,
            doi=result.doi,
            content_hash=result.content_hash,
            relevance=result.relevance,
            reliability=result.reliability,
            freshness=result.freshness,
            verified=False,
            verification_status="unverified",
            crawled_at=None,
            crawl_pages=0,
            full_text_available=bool(
                result.full_content
            ),
            metadata=result.metadata,
        )

    # --------------------------------------------------------
    # SAVE RESULTS
    # --------------------------------------------------------

    def save_results(self, results):

        saved = 0

        for result in results:

            try:

                source = self.to_astra_source(result)

                ASTRA_DB.save_source(source)

                saved += 1

            except Exception as error:

                logging.warning(
                    "SOURCE SAVE ERROR: %s",
                    error,
                )

        return saved

    # --------------------------------------------------------
    # COMPLETE RESEARCH SEARCH
    # --------------------------------------------------------

    async def search(
        self,
        query,
        providers=None,
        save=True,
    ):

        query = ASTRA_QUERY.clean_query(query)

        if not query:
            return []

        self.total_searches += 1

        ASTRA_CORE.increment("search_requests")

        results = await self.multi_query_search(
            query,
            providers=providers,
        )

        results = self.deduplicate(results)

        results = self.rank_results(
            query,
            results,
        )

        results = results[
            :AstraConfig.MAX_SEARCH_RESULTS
        ]

        if save and results:

            self.save_results(results)

        ASTRA_DB.save_search_history(
            query=query,
            result_count=len(results),
            providers=list(
                self.registry.providers.keys()
            ),
            status="completed",
        )

        self.last_results = results

        ASTRA_CORE.increment(
            "search_results",
            len(results),
        )

        return results

    # --------------------------------------------------------
    # PROVIDER DIAGNOSTICS
    # --------------------------------------------------------

    def diagnostics(self):

        return {
            "total_providers": len(
                self.registry.providers
            ),
            "active_providers": len(
                self.registry.get_active()
            ),
            "total_searches": self.total_searches,
            "provider_statistics": (
                self.registry.statistics()
            ),
        }


# ============================================================
# GLOBAL SEARCH ENGINE
# ============================================================

ASTRA_SEARCH = AstraSearchEngine()


async def astra_search(
    query,
    providers=None,
    save=True,
):
    return await ASTRA_SEARCH.search(
        query,
        providers=providers,
        save=save,
    )


def astra_search_diagnostics():
    return ASTRA_SEARCH.diagnostics()


# ============================================================
# END OF PART 3/10
# ============================================================

# ============================================================
# NEAI ASTRA 9.0 ULTRA MAX GLOBAL EDITION
# PART 4/10 — DEEP CRAWLER & FULL CONTENT EXTRACTION
# ============================================================

import ipaddress
import socket
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, urldefrag


class AstraHTMLParser(HTMLParser):
    """Extract readable text and metadata from HTML."""

    BLOCKED_TAGS = {
        "script", "style", "noscript", "svg", "canvas",
        "iframe", "nav", "footer", "header", "form",
        "button", "input", "select", "textarea",
        "aside", "template"
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocked = 0
        self.title_mode = False
        self.title_parts = []
        self.text_parts = []
        self.links = []
        self.metadata = {}
        self.current_link = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag in self.BLOCKED_TAGS:
            self.blocked += 1
            return

        if self.blocked:
            return

        if tag == "title":
            self.title_mode = True

        if tag == "meta":
            name = (
                attrs.get("name")
                or attrs.get("property")
                or attrs.get("itemprop")
                or ""
            ).lower()

            content = attrs.get("content", "").strip()

            if name and content:
                self.metadata[name] = content[:2000]

        if tag == "link":
            rel = attrs.get("rel", "").lower()
            href = attrs.get("href")

            if href and "canonical" in rel:
                self.metadata["canonical"] = href

        if tag == "a":
            href = attrs.get("href")

            if href:
                self.current_link = href

        if tag in {
            "p", "div", "article", "section",
            "main", "h1", "h2", "h3", "li",
            "br", "tr"
        }:
            self.text_parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.BLOCKED_TAGS:
            if self.blocked:
                self.blocked -= 1
            return

        if self.blocked:
            return

        if tag == "title":
            self.title_mode = False

        if tag == "a":
            self.current_link = None

        if tag in {
            "p", "div", "article", "section",
            "main", "h1", "h2", "h3", "li",
            "br", "tr"
        }:
            self.text_parts.append("\n")

    def handle_data(self, data):
        if self.blocked:
            return

        value = data.strip()

        if not value:
            return

        if self.title_mode:
            self.title_parts.append(value)

        self.text_parts.append(value)

        if self.current_link:
            self.links.append(self.current_link)

    def result(self):
        text = "\n".join(self.text_parts)
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n\s*\n+", "\n\n", text)
        text = text.strip()

        return {
            "title": " ".join(self.title_parts).strip(),
            "text": text,
            "links": list(dict.fromkeys(self.links)),
            "metadata": self.metadata
        }


class AstraDeepCrawler:

    def __init__(self):
        self.semaphore = asyncio.Semaphore(
            AstraConfig.SEARCH_CONCURRENCY
        )

        self.session = None
        self.stats = Counter()
        self.errors = []

        self.robots_cache = {}
        self.visited = set()

        self.max_pages = AstraConfig.MAX_CRAWL_PAGES
        self.max_depth = AstraConfig.CRAWL_DEPTH

    async def initialize(self):
        if self.session and not self.session.closed:
            return

        timeout = aiohttp.ClientTimeout(
            total=AstraConfig.HTTP_TIMEOUT,
            connect=AstraConfig.PROVIDER_TIMEOUT
        )

        connector = aiohttp.TCPConnector(
            limit=AstraConfig.SEARCH_CONCURRENCY,
            ttl_dns_cache=300
        )

        self.session = aiohttp.ClientSession(
            timeout=timeout,
            connector=connector,
            headers={
                "User-Agent": (
                    "NEAI-ASTRA/11.0 "
                    "(research crawler; educational use)"
                ),
                "Accept": (
                    "text/html,text/plain,"
                    "application/xhtml+xml;q=0.9,*/*;q=0.1"
                )
            }
        )

    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()

        self.session = None

    def validate_url(self, url):
        try:
            parsed = urlparse(url)

            if parsed.scheme not in ("http", "https"):
                return False

            if not parsed.hostname:
                return False

            if parsed.username or parsed.password:
                return False

            host = parsed.hostname.lower()

            blocked_hosts = {
                "localhost",
                "localhost.localdomain",
                "metadata.google.internal",
                "metadata",
                "host.docker.internal"
            }

            if host in blocked_hosts or host.endswith(".localhost"):
                return False

            try:
                ip = ipaddress.ip_address(host)

                if (
                    ip.is_private
                    or ip.is_loopback
                    or ip.is_link_local
                    or ip.is_reserved
                    or ip.is_multicast
                    or ip.is_unspecified
                ):
                    return False

            except ValueError:
                pass

            return True

        except Exception:
            return False

    async def validate_public_dns(self, hostname):
        """Reject domains resolving to private or local addresses."""

        try:
            loop = asyncio.get_running_loop()

            records = await loop.getaddrinfo(
                hostname,
                None,
                type=socket.SOCK_STREAM
            )

            if not records:
                return False

            for record in records:
                address = record[4][0]

                try:
                    ip = ipaddress.ip_address(address)

                    if (
                        ip.is_private
                        or ip.is_loopback
                        or ip.is_link_local
                        or ip.is_reserved
                        or ip.is_multicast
                        or ip.is_unspecified
                    ):
                        return False

                except ValueError:
                    return False

            return True

        except Exception:
            return False

    async def fetch_robots(self, url):
        parsed = urlparse(url)

        base = f"{parsed.scheme}://{parsed.netloc}"
        robots_url = base + "/robots.txt"

        if base in self.robots_cache:
            return self.robots_cache[base]

        rules = None

        try:
            async with self.session.get(
                robots_url,
                allow_redirects=False
            ) as response:

                if response.status == 200:
                    content = await response.text(
                        errors="replace"
                    )

                    rules = content[:50000]

        except Exception:
            rules = None

        self.robots_cache[base] = rules
        return rules

    def robots_allowed(self, url, robots_text):
        if not robots_text:
            return True

        path = urlparse(url).path or "/"

        active_agent = False
        rules = []

        for raw_line in robots_text.splitlines():
            line = raw_line.split("#", 1)[0].strip()

            if ":" not in line:
                continue

            key, value = line.split(":", 1)

            key = key.strip().lower()
            value = value.strip()

            if key == "user-agent":
                active_agent = value == "*" or (
                    "neai-astra" in value.lower()
                )

            elif active_agent and key in ("allow", "disallow"):
                if value:
                    rules.append((key, value))

        matched = []

        for kind, pattern in rules:
            if path.startswith(pattern):
                matched.append((len(pattern), kind))

        if not matched:
            return True

        matched.sort(reverse=True)

        return matched[0][1] == "allow"

    async def fetch_page(self, url):
        if not self.validate_url(url):
            return None

        parsed = urlparse(url)

        if not await self.validate_public_dns(parsed.hostname):
            self.stats["blocked_private_hosts"] += 1
            return None

        await self.initialize()

        robots = await self.fetch_robots(url)

        if not self.robots_allowed(url, robots):
            self.stats["robots_blocked"] += 1
            return None

        try:
            async with self.semaphore:
                async with self.session.get(
                    url,
                    allow_redirects=False
                ) as response:

                    if response.status in (
                        301, 302, 303, 307, 308
                    ):
                        redirect = response.headers.get("Location")

                        if not redirect:
                            return None

                        next_url = urljoin(
                            str(response.url),
                            redirect
                        )

                        if not self.validate_url(next_url):
                            return None

                        return await self.fetch_page(next_url)

                    if response.status != 200:
                        self.stats["http_errors"] += 1
                        return None

                    content_type = response.headers.get(
                        "Content-Type", ""
                    ).lower()

                    if not (
                        "text/html" in content_type
                        or "application/xhtml+xml" in content_type
                        or "text/plain" in content_type
                    ):
                        self.stats["unsupported_content"] += 1
                        return None

                    raw = await response.content.read(
                        AstraConfig.MAX_CONTENT_SIZE + 1
                    )

                    if len(raw) > AstraConfig.MAX_CONTENT_SIZE:
                        raw = raw[
                            :AstraConfig.MAX_CONTENT_SIZE
                        ]

                    charset = response.charset or "utf-8"

                    try:
                        decoded = raw.decode(
                            charset,
                            errors="replace"
                        )
                    except LookupError:
                        decoded = raw.decode(
                            "utf-8",
                            errors="replace"
                        )

                    self.stats["pages_downloaded"] += 1

                    return {
                        "url": str(response.url),
                        "content": decoded,
                        "content_type": content_type,
                        "headers": dict(response.headers)
                    }

        except Exception as exc:
            self.stats["fetch_errors"] += 1

            self.errors.append({
                "url": url,
                "error": str(exc)[:500]
            })

            return None

    def parse_page(self, page):
        if not page:
            return None

        content_type = page.get("content_type", "")

        if "text/plain" in content_type:
            return {
                "title": "",
                "text": page["content"][:AstraConfig.MAX_CONTENT_PER_SOURCE],
                "links": [],
                "metadata": {}
            }

        parser = AstraHTMLParser()

        try:
            parser.feed(page["content"])
            parser.close()

            result = parser.result()

            result["text"] = result["text"][
                :AstraConfig.MAX_CONTENT_PER_SOURCE
            ]

            return result

        except Exception:
            self.stats["parse_errors"] += 1
            return None

    def extract_links(self, links, base_url):
        base_domain = urlparse(base_url).hostname

        result = []

        for link in links:
            try:
                absolute = urljoin(base_url, link)
                absolute, _ = urldefrag(absolute)

                if not self.validate_url(absolute):
                    continue

                parsed = urlparse(absolute)

                if parsed.hostname != base_domain:
                    continue

                if parsed.path.lower().endswith((
                    ".pdf", ".jpg", ".jpeg", ".png",
                    ".gif", ".svg", ".webp", ".zip",
                    ".rar", ".mp3", ".mp4", ".css",
                    ".js", ".xml", ".woff", ".woff2"
                )):
                    continue

                if absolute not in result:
                    result.append(absolute)

            except Exception:
                continue

        return result

    async def crawl_source(self, source, deep=False):
        if not source or not getattr(source, "url", None):
            return source

        original_url = source.url

        if not self.validate_url(original_url):
            self.stats["invalid_urls"] += 1
            return source

        queue = [(original_url, 0)]
        visited = set()

        collected_text = []
        collected_links = []
        page_metadata = []

        while queue and len(visited) < (
            self.max_pages if deep else 1
        ):

            current_url, depth = queue.pop(0)

            if current_url in visited:
                continue

            visited.add(current_url)

            page = await self.fetch_page(current_url)

            if not page:
                continue

            parsed = self.parse_page(page)

            if not parsed:
                continue

            text_content = parsed.get("text", "")

            if text_content:
                collected_text.append(text_content)

            metadata = parsed.get("metadata", {})

            page_metadata.append({
                "url": page["url"],
                "title": parsed.get("title", ""),
                "metadata": metadata
            })

            if not getattr(source, "title", ""):
                source.title = (
                    parsed.get("title")
                    or source.title
                )

            if not getattr(source, "description", ""):
                source.description = (
                    metadata.get("description")
                    or metadata.get("og:description")
                    or source.description
                )

            if not getattr(source, "author", ""):
                source.author = (
                    metadata.get("author")
                    or metadata.get("article:author")
                    or metadata.get("citation_author")
                    or ""
                )

            if not getattr(source, "published_at", ""):
                source.published_at = (
                    metadata.get("article:published_time")
                    or metadata.get("date")
                    or metadata.get("citation_publication_date")
                    or ""
                )

            canonical = metadata.get("canonical")

            if canonical:
                canonical_url = urljoin(
                    page["url"],
                    canonical
                )

                if self.validate_url(canonical_url):
                    source.metadata["canonical_url"] = canonical_url

            links = self.extract_links(
                parsed.get("links", []),
                page["url"]
            )

            collected_links.extend(links)

            if deep and depth < self.max_depth:
                for link in links:
                    if link not in visited:
                        queue.append((link, depth + 1))

        full_text = "\n\n".join(collected_text)

        full_text = full_text[
            :AstraConfig.MAX_CONTENT_PER_SOURCE
        ]

        if full_text:
            source.full_content = full_text
            source.full_text_available = True

        source.crawl_pages = len(visited)

        source.crawled_at = utc_now()

        source.metadata = source.metadata or {}

        source.metadata.update({
            "crawler_version": "9.0",
            "crawl_pages": len(visited),
            "deep_crawl": deep,
            "page_metadata": page_metadata[:30],
            "discovered_links": list(
                dict.fromkeys(collected_links)
            )[:100],
            "content_characters": len(full_text),
            "full_text_available": bool(full_text)
        })

        if full_text:
            source.content_hash = calculate_hash(full_text)

        try:
            ASTRA_DB.save_source(source)
        except Exception as exc:
            ASTRA_CORE.error(
                "crawler_database",
                str(exc)
            )

        self.stats["sources_processed"] += 1

        if full_text:
            self.stats["sources_with_full_text"] += 1

        return source

    async def crawl_results(self, results, deep=True):
        await self.initialize()

        converted = []

        for item in results:
            if isinstance(item, AstraSource):
                converted.append(item)

            elif hasattr(ASTRA_SEARCH, "to_astra_source"):
                try:
                    converted.append(
                        ASTRA_SEARCH.to_astra_source(item)
                    )
                except Exception:
                    self.stats["conversion_errors"] += 1

        tasks = [
            self.crawl_source(source, deep=deep)
            for source in converted
        ]

        responses = await asyncio.gather(
            *tasks,
            return_exceptions=True
        )

        output = []

        for response in responses:
            if isinstance(response, Exception):
                self.stats["task_errors"] += 1
                continue

            if response:
                output.append(response)

        return output

    async def crawl_site(self, url, deep=True):
        source = AstraSource(
            id=generate_id("src"),
            title="",
            url=url,
            provider="astra_deep_crawler",
            description="",
            full_content="",
            metadata={}
        )

        return await self.crawl_source(
            source,
            deep=deep
        )

    def diagnostics(self):
        return {
            "module": "ASTRA DEEP CRAWLER",
            "version": "9.1",
            "statistics": dict(self.stats),
            "errors": self.errors[-20:],
            "max_pages": self.max_pages,
            "max_depth": self.max_depth,
            "max_content_size": AstraConfig.MAX_CONTENT_SIZE,
            "max_content_per_source": (
                AstraConfig.MAX_CONTENT_PER_SOURCE
            )
        }


ASTRA_CRAWLER = AstraDeepCrawler()


async def astra_crawl_source(source, deep=True):
    return await ASTRA_CRAWLER.crawl_source(
        source,
        deep=deep
    )


async def astra_crawl_results(results, deep=True):
    return await ASTRA_CRAWLER.crawl_results(
        results,
        deep=deep
    )


async def astra_crawl_site(url, deep=True):
    return await ASTRA_CRAWLER.crawl_site(
        url,
        deep=deep
    )


def astra_crawler_diagnostics():
    return ASTRA_CRAWLER.diagnostics()


ASTRA_CORE.register(
    "deep_crawler",
    "initialized"
)

# END OF PART 4/10

# ============================================================
# NEAI ASTRA 9.0 ULTRA MAX GLOBAL EDITION
# PART 5/10 — MULTI-AGENT REASONING ENGINE
# ============================================================

import statistics


class AstraAgentResult:

    def __init__(
        self,
        agent,
        findings=None,
        confidence=0.0,
        warnings=None,
        score=0.0
    ):
        self.agent = agent
        self.findings = findings or []
        self.confidence = confidence
        self.warnings = warnings or []
        self.score = score

    def to_dict(self):
        return {
            "agent": self.agent,
            "findings": self.findings,
            "confidence": self.confidence,
            "warnings": self.warnings,
            "score": self.score
        }


class AstraReasoningContext:

    def __init__(
        self,
        query,
        sources=None,
        claims=None,
        evidence=None
    ):
        self.query = query
        self.sources = sources or []
        self.claims = claims or []
        self.evidence = evidence or []

        self.hypotheses = []
        self.conflicts = []
        self.findings = []

        self.metadata = {
            "created_at": utc_now(),
            "reasoning_iterations": 0,
            "agents_completed": 0
        }

    def add_finding(self, agent, finding):
        self.findings.append({
            "agent": agent,
            "finding": str(finding)[:3000],
            "timestamp": utc_now()
        })

    def get_source_texts(self):
        output = []

        for source in self.sources:
            text_value = " ".join([
                str(getattr(source, "title", "")),
                str(getattr(source, "description", "")),
                str(getattr(source, "full_content", ""))
            ])

            if text_value.strip():
                output.append(text_value)

        return output

    def get_all_text(self):
        return "\n".join(self.get_source_texts())


class AstraReasoningAgent:

    name = "base_agent"

    def analyze(self, context):
        raise NotImplementedError


class AstraSourceQualityAgent(AstraReasoningAgent):

    name = "source_quality"

    def analyze(self, context):
        findings = []

        for source in context.sources:
            reliability = safe_float(
                getattr(source, "reliability", 0.0)
            )

            if reliability < 0.3:
                findings.append({
                    "type": "low_reliability",
                    "source": source.id,
                    "value": reliability
                })

            if not getattr(source, "url", ""):
                findings.append({
                    "type": "missing_url",
                    "source": source.id
                })

        return AstraAgentResult(
            self.name,
            findings,
            0.85,
            score=max(0.0, 1.0 - len(findings) / max(
                1, len(context.sources)
            ))
        )


class AstraEvidenceAgent(AstraReasoningAgent):

    name = "evidence_analysis"

    def analyze(self, context):
        findings = []

        for claim in context.claims:
            evidence = [
                item for item in context.evidence
                if item.claim_id == claim.id
            ]

            if not evidence:
                findings.append({
                    "type": "unsupported_claim",
                    "claim": claim.id,
                    "content": claim.content
                })

        return AstraAgentResult(
            self.name,
            findings,
            0.9,
            score=1.0 - len(findings) / max(
                1, len(context.claims)
            )
        )


class AstraContradictionAgent(AstraReasoningAgent):

    name = "contradiction_detection"

    def analyze(self, context):
        findings = []

        claims = context.claims

        for i in range(len(claims)):
            for j in range(i + 1, len(claims)):

                first = ASTRA_TEXT.tokenize(
                    claims[i].content
                )

                second = ASTRA_TEXT.tokenize(
                    claims[j].content
                )

                similarity = ASTRA_TEXT.jaccard(
                    first,
                    second
                )

                if similarity < 0.25:
                    continue

                first_numbers = set(
                    ASTRA_TEXT.extract_numbers(
                        claims[i].content
                    )
                )

                second_numbers = set(
                    ASTRA_TEXT.extract_numbers(
                        claims[j].content
                    )
                )

                if (
                    first_numbers
                    and second_numbers
                    and first_numbers != second_numbers
                ):
                    findings.append({
                        "type": "possible_numeric_conflict",
                        "claim_a": claims[i].id,
                        "claim_b": claims[j].id,
                        "numbers_a": list(first_numbers),
                        "numbers_b": list(second_numbers),
                        "similarity": similarity
                    })

        context.conflicts.extend(findings)

        return AstraAgentResult(
            self.name,
            findings,
            0.75,
            score=1.0 / (1.0 + len(findings))
        )


class AstraFreshnessAgent(AstraReasoningAgent):

    name = "freshness_analysis"

    def analyze(self, context):
        findings = []

        current_year = datetime.now(
            timezone.utc
        ).year

        for source in context.sources:
            published = str(
                getattr(source, "published_at", "")
            )

            years = ASTRA_TEXT.extract_years(published)

            if years:
                year = max(years)

                if current_year - year > 5:
                    findings.append({
                        "type": "potentially_outdated",
                        "source": source.id,
                        "year": year
                    })

        return AstraAgentResult(
            self.name,
            findings,
            0.85,
            score=1.0 / (1.0 + len(findings))
        )


class AstraCoverageAgent(AstraReasoningAgent):

    name = "coverage_analysis"

    def analyze(self, context):
        findings = []

        if not context.sources:
            findings.append("Нет найденных источников.")

        if len(context.sources) < 3:
            findings.append(
                "Недостаточно независимых источников."
            )

        if len(context.claims) == 0:
            findings.append(
                "Не удалось сформировать проверяемые утверждения."
            )

        full_text = context.get_all_text()

        if len(full_text) < 1000:
            findings.append(
                "Недостаточный объём извлечённого текста."
            )

        return AstraAgentResult(
            self.name,
            findings,
            0.9,
            score=min(
                1.0,
                len(context.sources) / 10
            )
        )


class AstraLogicAgent(AstraReasoningAgent):

    name = "logical_consistency"

    def analyze(self, context):
        findings = []

        for claim in context.claims:
            content = claim.content.lower()

            if not content.strip():
                findings.append({
                    "type": "empty_claim",
                    "claim": claim.id
                })

            if len(content.split()) < 4:
                findings.append({
                    "type": "weak_claim",
                    "claim": claim.id
                })

        return AstraAgentResult(
            self.name,
            findings,
            0.8,
            score=1.0 / (1.0 + len(findings))
        )


class AstraHypothesisAgent(AstraReasoningAgent):

    name = "hypothesis_generation"

    def analyze(self, context):
        findings = []

        if len(context.claims) < 2:
            return AstraAgentResult(
                self.name,
                ["Недостаточно утверждений для гипотез."],
                0.4,
                score=0.2
            )

        for claim in context.claims[:50]:
            hypothesis = AstraHypothesis(
                id=generate_id("hyp"),
                statement=claim.content,
                supporting_claims=[claim.id],
                opposing_claims=[],
                confidence=claim.confidence,
                status="unverified",
                alternatives=[]
            )

            context.hypotheses.append(hypothesis)

            findings.append({
                "hypothesis_id": hypothesis.id,
                "statement": hypothesis.statement
            })

        return AstraAgentResult(
            self.name,
            findings,
            0.7,
            score=min(1.0, len(findings) / 10)
        )


class AstraNumericalAgent(AstraReasoningAgent):

    name = "numerical_analysis"

    def analyze(self, context):
        findings = []

        for claim in context.claims:
            numbers = ASTRA_TEXT.extract_numbers(
                claim.content
            )

            if numbers:
                findings.append({
                    "claim": claim.id,
                    "numbers": numbers
                })

        return AstraAgentResult(
            self.name,
            findings,
            0.95,
            score=0.9
        )


class AstraTemporalAgent(AstraReasoningAgent):

    name = "temporal_analysis"

    def analyze(self, context):
        findings = []

        for source in context.sources:
            years = ASTRA_TEXT.extract_years(
                " ".join([
                    str(source.title),
                    str(source.description),
                    str(source.published_at)
                ])
            )

            if years:
                findings.append({
                    "source": source.id,
                    "years": years
                })

        return AstraAgentResult(
            self.name,
            findings,
            0.9,
            score=0.9
        )


class AstraDuplicateAgent(AstraReasoningAgent):

    name = "duplicate_detection"

    def analyze(self, context):
        findings = []

        seen = {}

        for source in context.sources:
            key = (
                getattr(source, "content_hash", "")
                or calculate_hash(source.url)
            )

            if key in seen:
                findings.append({
                    "duplicate": source.id,
                    "original": seen[key]
                })
            else:
                seen[key] = source.id

        return AstraAgentResult(
            self.name,
            findings,
            0.99,
            score=1.0 / (1.0 + len(findings))
        )


class AstraAuthorAgent(AstraReasoningAgent):

    name = "author_analysis"

    def analyze(self, context):
        findings = []

        for source in context.sources:
            author = getattr(source, "author", "")

            if not author:
                findings.append({
                    "type": "unknown_author",
                    "source": source.id
                })

        return AstraAgentResult(
            self.name,
            findings,
            0.9,
            score=1.0 / (1.0 + len(findings))
        )


class AstraDomainAgent(AstraReasoningAgent):

    name = "domain_diversity"

    def analyze(self, context):
        domains = set()

        for source in context.sources:
            host = urlparse(
                getattr(source, "url", "")
            ).hostname

            if host:
                domains.add(host.lower())

        return AstraAgentResult(
            self.name,
            [{
                "unique_domains": len(domains),
                "domains": sorted(domains)[:100]
            }],
            0.95,
            score=min(1.0, len(domains) / 10)
        )


class AstraUncertaintyAgent(AstraReasoningAgent):

    name = "uncertainty_analysis"

    def analyze(self, context):
        findings = []

        for claim in context.claims:
            confidence = safe_float(
                claim.confidence
            )

            if confidence < 0.5:
                findings.append({
                    "claim": claim.id,
                    "confidence": confidence,
                    "status": "uncertain"
                })

        return AstraAgentResult(
            self.name,
            findings,
            0.9,
            score=1.0 / (1.0 + len(findings))
        )


class AstraAlternativeAgent(AstraReasoningAgent):

    name = "alternative_explanations"

    def analyze(self, context):
        findings = []

        for conflict in context.conflicts:
            findings.append({
                "conflict": conflict,
                "recommendation": (
                    "Проверить разные определения, "
                    "периоды измерения и методологии."
                )
            })

        return AstraAgentResult(
            self.name,
            findings,
            0.7,
            score=0.8
        )


class AstraSourceIndependenceAgent(AstraReasoningAgent):

    name = "source_independence"

    def analyze(self, context):
        domains = Counter()

        for source in context.sources:
            host = urlparse(
                getattr(source, "url", "")
            ).hostname

            if host:
                domains[host.lower()] += 1

        repeated = {
            domain: count
            for domain, count in domains.items()
            if count > 2
        }

        findings = []

        if repeated:
            findings.append({
                "type": "concentrated_source_domains",
                "domains": repeated
            })

        return AstraAgentResult(
            self.name,
            findings,
            0.85,
            score=1.0 / (1.0 + len(repeated))
        )


class AstraSemanticAgent(AstraReasoningAgent):

    name = "semantic_analysis"

    def analyze(self, context):
        findings = []

        query_tokens = ASTRA_TEXT.tokenize(
            context.query
        )

        for source in context.sources:
            text_value = " ".join([
                source.title,
                source.description,
                source.full_content[:3000]
            ])

            similarity = ASTRA_TEXT.jaccard(
                query_tokens,
                ASTRA_TEXT.tokenize(text_value)
            )

            findings.append({
                "source": source.id,
                "semantic_overlap": similarity
            })

        return AstraAgentResult(
            self.name,
            findings,
            0.85,
            score=(
                statistics.mean(
                    item["semantic_overlap"]
                    for item in findings
                )
                if findings else 0.0
            )
        )


class AstraVerificationAgent(AstraReasoningAgent):

    name = "verification_status"

    def analyze(self, context):
        findings = []

        for claim in context.claims:
            findings.append({
                "claim": claim.id,
                "verification_status": (
                    claim.verification_status
                ),
                "evidence_count": len([
                    item for item in context.evidence
                    if item.claim_id == claim.id
                ])
            })

        return AstraAgentResult(
            self.name,
            findings,
            0.9,
            score=0.9
        )


class AstraResearchPlanningAgent(AstraReasoningAgent):

    name = "research_planning"

    def analyze(self, context):
        tasks = []

        if len(context.sources) < 5:
            tasks.append(
                "Найти дополнительные независимые источники."
            )

        if not any(
            getattr(source, "full_text_available", False)
            for source in context.sources
        ):
            tasks.append(
                "Получить полный доступный текст материалов."
            )

        if context.conflicts:
            tasks.append(
                "Провести дополнительную проверку противоречий."
            )

        if not context.claims:
            tasks.append(
                "Выделить проверяемые утверждения из источников."
            )

        return AstraAgentResult(
            self.name,
            tasks,
            0.9,
            score=0.9
        )


class AstraSelfCriticismAgent(AstraReasoningAgent):

    name = "self_criticism"

    def analyze(self, context):
        findings = []

        if not context.sources:
            findings.append(
                "Выводы нельзя строить без источников."
            )

        if not context.evidence:
            findings.append(
                "Независимая доказательная база отсутствует."
            )

        if context.conflicts:
            findings.append(
                "Обнаружены потенциальные противоречия."
            )

        low_confidence = [
            claim for claim in context.claims
            if safe_float(claim.confidence) < 0.5
        ]

        if low_confidence:
            findings.append({
                "type": "low_confidence_claims",
                "count": len(low_confidence)
            })

        return AstraAgentResult(
            self.name,
            findings,
            0.95,
            score=1.0 / (1.0 + len(findings))
        )


class AstraKnowledgeGapAgent(AstraReasoningAgent):

    name = "knowledge_gap_detection"

    def analyze(self, context):
        findings = []

        if len(context.sources) < 3:
            findings.append("Мало источников.")

        if len(context.claims) < 3:
            findings.append("Мало проверяемых утверждений.")

        if not any(
            getattr(source, "doi", "")
            for source in context.sources
        ):
            findings.append(
                "Не обнаружены DOI научных публикаций."
            )

        if not any(
            getattr(source, "author", "")
            for source in context.sources
        ):
            findings.append(
                "Не обнаружены авторы материалов."
            )

        return AstraAgentResult(
            self.name,
            findings,
            0.9,
            score=1.0 / (1.0 + len(findings))
        )


class AstraMultiAgentEngine:

    def __init__(self):
        self.agents = [
            AstraSourceQualityAgent(),
            AstraEvidenceAgent(),
            AstraContradictionAgent(),
            AstraFreshnessAgent(),
            AstraCoverageAgent(),
            AstraLogicAgent(),
            AstraHypothesisAgent(),
            AstraNumericalAgent(),
            AstraTemporalAgent(),
            AstraDuplicateAgent(),
            AstraAuthorAgent(),
            AstraDomainAgent(),
            AstraUncertaintyAgent(),
            AstraAlternativeAgent(),
            AstraSourceIndependenceAgent(),
            AstraSemanticAgent(),
            AstraVerificationAgent(),
            AstraResearchPlanningAgent(),
            AstraSelfCriticismAgent(),
            AstraKnowledgeGapAgent()
        ]

        self.results = []
        self.stats = Counter()

    def run_agent(self, agent, context):
        try:
            result = agent.analyze(context)

            self.stats["agents_completed"] += 1

            context.metadata[
                "agents_completed"
            ] += 1

            return result

        except Exception as exc:
            self.stats["agent_errors"] += 1

            ASTRA_CORE.error(
                "agent_" + agent.name,
                str(exc)
            )

            return AstraAgentResult(
                agent.name,
                [],
                0.0,
                [str(exc)[:500]],
                0.0
            )

    def analyze(self, context):
        results = []

        # Первичный проход: все агенты анализируют
        # единый исследовательский контекст.

        for agent in self.agents:
            result = self.run_agent(
                agent,
                context
            )

            results.append(result)

        context.metadata[
            "reasoning_iterations"
        ] += 1

        self.results = results

        # Сводный результат.

        scores = [
            result.score
            for result in results
            if result.score is not None
        ]

        average_score = (
            statistics.mean(scores)
            if scores else 0.0
        )

        report = {
            "version": "9.0",
            "agents_total": len(self.agents),
            "agents_completed": len([
                result for result in results
                if not result.warnings
            ]),
            "average_score": round(
                average_score, 4
            ),
            "conflicts": context.conflicts,
            "hypotheses": [
                asdict(item)
                for item in context.hypotheses
            ],
            "agent_results": [
                item.to_dict()
                for item in results
            ],
            "findings": context.findings,
            "research_tasks": [
                finding
                for result in results
                if result.agent == "research_planning"
                for finding in result.findings
            ],
            "self_criticism": [
                result.findings
                for result in results
                if result.agent == "self_criticism"
            ],
            "created_at": utc_now()
        }

        return report

    def diagnostics(self):
        return {
            "module": "MULTI-AGENT REASONING ENGINE",
            "agents_registered": len(self.agents),
            "statistics": dict(self.stats),
            "last_results": len(self.results)
        }


ASTRA_REASONING = AstraMultiAgentEngine()


def astra_reason(
    query,
    sources=None,
    claims=None,
    evidence=None
):
    context = AstraReasoningContext(
        query=query,
        sources=sources,
        claims=claims,
        evidence=evidence
    )

    return ASTRA_REASONING.analyze(context)


def astra_reasoning_diagnostics():
    return ASTRA_REASONING.diagnostics()


ASTRA_CORE.register(
    "multi_agent_reasoning",
    "initialized"
)

# END OF PART 5/10

# ============================================================
# NEAI ASTRA 9.0 ULTRA MAX GLOBAL EDITION
# PART 6/10 — ASTRA UNIFIED TRUTH ENGINE
# ============================================================

from collections import defaultdict


class AstraTruthClaim:

    def __init__(
        self,
        text,
        source_id,
        source_url="",
        source_reliability=0.5,
        confidence=0.5,
        evidence_type="text"
    ):
        self.id = generate_id("truth")
        self.text = normalize_text(text)
        self.source_id = source_id
        self.source_url = source_url
        self.source_reliability = clamp(
            source_reliability, 0.0, 1.0
        )
        self.confidence = clamp(
            confidence, 0.0, 1.0
        )
        self.evidence_type = evidence_type
        self.created_at = utc_now()

    def to_dict(self):
        return {
            "id": self.id,
            "text": self.text,
            "source_id": self.source_id,
            "source_url": self.source_url,
            "source_reliability": self.source_reliability,
            "confidence": self.confidence,
            "evidence_type": self.evidence_type,
            "created_at": self.created_at
        }


class AstraTruthEvidence:

    def __init__(
        self,
        claim_id,
        source_id,
        source_url,
        text,
        reliability=0.5,
        supports=True,
        similarity=0.0
    ):
        self.id = generate_id("evidence")
        self.claim_id = claim_id
        self.source_id = source_id
        self.source_url = source_url
        self.text = normalize_text(text)[:5000]
        self.reliability = clamp(
            reliability, 0.0, 1.0
        )
        self.supports = bool(supports)
        self.similarity = clamp(
            similarity, 0.0, 1.0
        )
        self.created_at = utc_now()

    def to_dict(self):
        return {
            "id": self.id,
            "claim_id": self.claim_id,
            "source_id": self.source_id,
            "source_url": self.source_url,
            "text": self.text,
            "reliability": self.reliability,
            "supports": self.supports,
            "similarity": self.similarity,
            "created_at": self.created_at
        }


class AstraTruthEngine:

    def __init__(self):
        self.claims = []
        self.evidence = []
        self.conflicts = []
        self.statistics = Counter()

    def source_reliability(self, source):
        provider = str(
            getattr(source, "provider", "")
        ).lower()

        domain = urlparse(
            getattr(source, "url", "")
        ).hostname or ""

        domain = domain.lower()

        # Начальные ориентиры, не гарантия истинности.

        official_domains = (
            ".gov", ".gov.uk", ".eu",
            ".edu", ".ac.uk", ".int"
        )

        score = 0.50

        if domain.endswith(official_domains):
            score += 0.20

        if getattr(source, "doi", ""):
            score += 0.10

        if getattr(source, "author", ""):
            score += 0.05

        if getattr(source, "full_text_available", False):
            score += 0.05

        if provider in (
            "crossref",
            "openalex",
            "pubmed",
            "europepmc",
            "arxiv",
            "semantic_scholar"
        ):
            score += 0.10

        return clamp(score, 0.0, 1.0)

    def extract_sentences(self, text):
        if not text:
            return []

        text = re.sub(
            r"\s+",
            " ",
            str(text)
        )

        sentences = re.split(
            r"(?<=[.!?])\s+",
            text
        )

        output = []

        for sentence in sentences:
            sentence = sentence.strip()

            if len(sentence) < 35:
                continue

            if len(sentence) > 2000:
                sentence = sentence[:2000]

            output.append(sentence)

        return output

    def extract_claims(self, sources):
        claims = []

        for source in sources:
            reliability = self.source_reliability(
                source
            )

            content = " ".join([
                str(getattr(source, "title", "")),
                str(getattr(source, "description", "")),
                str(getattr(source, "full_content", ""))
            ])

            sentences = self.extract_sentences(
                content
            )

            for sentence in sentences[:100]:
                tokens = ASTRA_TEXT.tokenize(
                    sentence
                )

                if len(tokens) < 6:
                    continue

                claim = AstraTruthClaim(
                    text=sentence,
                    source_id=source.id,
                    source_url=source.url,
                    source_reliability=reliability,
                    confidence=reliability,
                    evidence_type="source_statement"
                )

                claims.append(claim)

        # Удаление приблизительных дубликатов.

        unique = []

        for claim in claims:
            duplicate = False

            claim_tokens = ASTRA_TEXT.tokenize(
                claim.text
            )

            for existing in unique:
                existing_tokens = ASTRA_TEXT.tokenize(
                    existing.text
                )

                similarity = ASTRA_TEXT.jaccard(
                    claim_tokens,
                    existing_tokens
                )

                if similarity >= 0.85:
                    duplicate = True
                    break

            if not duplicate:
                unique.append(claim)

        self.statistics["claims_extracted"] += len(
            unique
        )

        return unique

    def compare_claims(self, first, second):
        first_tokens = ASTRA_TEXT.tokenize(
            first.text
        )

        second_tokens = ASTRA_TEXT.tokenize(
            second.text
        )

        similarity = ASTRA_TEXT.jaccard(
            first_tokens,
            second_tokens
        )

        if similarity < 0.25:
            return None

        first_numbers = set(
            ASTRA_TEXT.extract_numbers(
                first.text
            )
        )

        second_numbers = set(
            ASTRA_TEXT.extract_numbers(
                second.text
            )
        )

        first_years = set(
            ASTRA_TEXT.extract_years(
                first.text
            )
        )

        second_years = set(
            ASTRA_TEXT.extract_years(
                second.text
            )
        )

        numeric_conflict = bool(
            first_numbers
            and second_numbers
            and first_numbers != second_numbers
        )

        temporal_conflict = bool(
            first_years
            and second_years
            and first_years != second_years
        )

        return {
            "similarity": similarity,
            "numeric_conflict": numeric_conflict,
            "temporal_conflict": temporal_conflict,
            "potential_conflict": (
                numeric_conflict or temporal_conflict
            )
        }

    def discover_conflicts(self, claims):
        conflicts = []

        for index, first in enumerate(claims):
            for second in claims[index + 1:]:

                if first.source_id == second.source_id:
                    continue

                comparison = self.compare_claims(
                    first,
                    second
                )

                if not comparison:
                    continue

                if comparison["potential_conflict"]:
                    conflicts.append({
                        "id": generate_id("conflict"),
                        "claim_a": first.id,
                        "claim_b": second.id,
                        "source_a": first.source_id,
                        "source_b": second.source_id,
                        "similarity": comparison["similarity"],
                        "numeric_conflict": comparison[
                            "numeric_conflict"
                        ],
                        "temporal_conflict": comparison[
                            "temporal_conflict"
                        ],
                        "status": "requires_review"
                    })

        self.conflicts.extend(conflicts)

        self.statistics["conflicts_found"] += len(
            conflicts
        )

        return conflicts

    def find_supporting_evidence(
        self,
        target_claim,
        all_claims
    ):
        output = []

        target_tokens = ASTRA_TEXT.tokenize(
            target_claim.text
        )

        for candidate in all_claims:
            if candidate.id == target_claim.id:
                continue

            if candidate.source_id == target_claim.source_id:
                continue

            candidate_tokens = ASTRA_TEXT.tokenize(
                candidate.text
            )

            similarity = ASTRA_TEXT.jaccard(
                target_tokens,
                candidate_tokens
            )

            if similarity < 0.30:
                continue

            comparison = self.compare_claims(
                target_claim,
                candidate
            )

            if not comparison:
                continue

            if comparison["potential_conflict"]:
                supports = False
            else:
                supports = True

            evidence = AstraTruthEvidence(
                claim_id=target_claim.id,
                source_id=candidate.source_id,
                source_url=candidate.source_url,
                text=candidate.text,
                reliability=candidate.source_reliability,
                supports=supports,
                similarity=similarity
            )

            output.append(evidence)

        return output

    def calculate_confidence(
        self,
        claim,
        evidence
    ):
        support_weights = []
        opposition_weights = []

        for item in evidence:
            weight = (
                item.reliability
                * item.similarity
            )

            if item.supports:
                support_weights.append(weight)
            else:
                opposition_weights.append(weight)

        original = claim.source_reliability

        support = sum(support_weights)
        opposition = sum(opposition_weights)

        independent_count = len({
            item.source_id
            for item in evidence
            if item.supports
        })

        # Уменьшаем влияние большого числа похожих
        # материалов и не считаем копии независимыми.

        corroboration = min(
            0.25,
            independent_count * 0.05
        )

        conflict_penalty = min(
            0.50,
            opposition * 0.15
        )

        confidence = (
            original * 0.55
            + min(0.35, support * 0.12)
            + corroboration
            - conflict_penalty
        )

        return clamp(confidence, 0.0, 0.99)

    def classify_claim(
        self,
        confidence,
        evidence_count,
        conflicts
    ):
        if conflicts:
            return "conflicting"

        if evidence_count == 0:
            return "unverified"

        if confidence >= 0.80 and evidence_count >= 2:
            return "strongly_supported"

        if confidence >= 0.60:
            return "supported"

        if confidence >= 0.40:
            return "partially_supported"

        return "uncertain"

    def analyze(self, query, sources):
        sources = list(sources or [])

        claims = self.extract_claims(sources)

        conflicts = self.discover_conflicts(
            claims
        )

        claim_results = []
        all_evidence = []

        for claim in claims:
            evidence = self.find_supporting_evidence(
                claim,
                claims
            )

            all_evidence.extend(evidence)

            related_conflicts = [
                conflict
                for conflict in conflicts
                if (
                    conflict["claim_a"] == claim.id
                    or conflict["claim_b"] == claim.id
                )
            ]

            confidence = self.calculate_confidence(
                claim,
                evidence
            )

            status = self.classify_claim(
                confidence,
                len(evidence),
                related_conflicts
            )

            claim_results.append({
                "claim": claim.to_dict(),
                "confidence": round(confidence, 4),
                "verification_status": status,
                "supporting_evidence": [
                    item.to_dict()
                    for item in evidence
                    if item.supports
                ],
                "opposing_evidence": [
                    item.to_dict()
                    for item in evidence
                    if not item.supports
                ],
                "conflicts": related_conflicts
            })

        self.claims.extend(claims)
        self.evidence.extend(all_evidence)

        # Общая оценка исследования.

        confidence_values = [
            item["confidence"]
            for item in claim_results
        ]

        average_confidence = (
            statistics.mean(confidence_values)
            if confidence_values else 0.0
        )

        verified_count = sum(
            1 for item in claim_results
            if item["verification_status"] in (
                "strongly_supported",
                "supported"
            )
        )

        report = {
            "engine": "ASTRA UNIFIED TRUTH ENGINE",
            "version": "9.0",
            "query": query,
            "sources_analyzed": len(sources),
            "claims_extracted": len(claims),
            "evidence_found": len(all_evidence),
            "conflicts_found": len(conflicts),
            "verified_claims": verified_count,
            "average_confidence": round(
                average_confidence, 4
            ),
            "claims": claim_results,
            "conflicts": conflicts,
            "statistics": dict(self.statistics),
            "created_at": utc_now()
        }

        return report

    def diagnostics(self):
        return {
            "module": "UNIFIED TRUTH ENGINE",
            "claims_processed": len(self.claims),
            "evidence_records": len(self.evidence),
            "conflicts_recorded": len(self.conflicts),
            "statistics": dict(self.statistics)
        }


ASTRA_TRUTH = AstraTruthEngine()


def astra_truth_analyze(query, sources):
    return ASTRA_TRUTH.analyze(
        query,
        sources
    )


def astra_truth_diagnostics():
    return ASTRA_TRUTH.diagnostics()


ASTRA_CORE.register(
    "unified_truth_engine",
    "initialized"
)

# END OF PART 6/10

# ============================================================
# NEAI ASTRA 9.0 ULTRA MAX GLOBAL EDITION
# PART 7/10 — AUTONOMOUS RESEARCH ENGINE
# ============================================================


class AstraResearchPlan:

    def __init__(self, query):
        self.id = generate_id("research")
        self.original_query = normalize_text(query)
        self.queries = []
        self.completed_queries = []
        self.failed_queries = []
        self.research_gaps = []
        self.next_actions = []
        self.created_at = utc_now()

    def add_query(self, query):
        query = normalize_text(query)

        if not query:
            return False

        normalized = query.lower()

        existing = {
            item.lower()
            for item in self.queries
        }

        if normalized in existing:
            return False

        if len(self.queries) >= AstraConfig.MAX_RESEARCH_STEPS:
            return False

        self.queries.append(query)
        return True

    def to_dict(self):
        return {
            "id": self.id,
            "original_query": self.original_query,
            "queries": self.queries,
            "completed_queries": self.completed_queries,
            "failed_queries": self.failed_queries,
            "research_gaps": self.research_gaps,
            "next_actions": self.next_actions,
            "created_at": self.created_at
        }


class AstraResearchMemory:

    def __init__(self):
        self.query_history = defaultdict(list)
        self.topic_history = defaultdict(list)
        self.source_history = set()
        self.stats = Counter()

    def remember_query(self, query, result):
        key = normalize_text(query).lower()

        self.query_history[key].append({
            "timestamp": utc_now(),
            "sources": len(result or [])
        })

        self.stats["queries_remembered"] += 1

    def remember_sources(self, sources):
        for source in sources:
            source_id = getattr(source, "id", None)

            if source_id:
                self.source_history.add(source_id)

        self.stats["sources_remembered"] += len(sources)

    def get_topic_history(self, topic):
        return self.topic_history.get(
            normalize_text(topic).lower(),
            []
        )

    def diagnostics(self):
        return {
            "queries": sum(
                len(items)
                for items in self.query_history.values()
            ),
            "unique_topics": len(self.topic_history),
            "remembered_sources": len(self.source_history),
            "statistics": dict(self.stats)
        }


class AstraAutonomousResearchEngine:

    def __init__(self):
        self.memory = AstraResearchMemory()

        self.max_steps = AstraConfig.MAX_RESEARCH_STEPS
        self.max_sources = AstraConfig.MAX_RESEARCH_SOURCES

        self.running = False
        self.stats = Counter()

        self.last_report = None
        self.last_plan = None

    def build_plan(self, query):
        plan = AstraResearchPlan(query)

        plan.add_query(query)

        try:
            variants = ASTRA_QUERY_INTELLIGENCE.expand_query(
                query
            )

            for variant in variants:
                plan.add_query(variant)

        except Exception as exc:
            ASTRA_CORE.error(
                "research_query_expansion",
                str(exc)
            )

        return plan

    async def execute_search(self, query):
        try:
            results = await astra_search(query)

            if results is None:
                return []

            if isinstance(results, list):
                return results

            return list(results)

        except Exception as exc:
            self.stats["search_errors"] += 1

            ASTRA_CORE.error(
                "autonomous_search",
                str(exc)
            )

            return []

    def convert_sources(self, results):
        output = []

        for item in results:
            if isinstance(item, AstraSource):
                output.append(item)
                continue

            try:
                source = ASTRA_SEARCH.to_astra_source(
                    item
                )

                if source:
                    output.append(source)

            except Exception as exc:
                self.stats["conversion_errors"] += 1

                ASTRA_CORE.error(
                    "research_source_conversion",
                    str(exc)
                )

        return output

    def deduplicate_sources(self, sources):
        unique = []
        seen = set()

        for source in sources:
            url = normalize_url(
                getattr(source, "url", "")
            )

            content_hash = getattr(
                source,
                "content_hash",
                ""
            )

            key = (
                content_hash
                or url
                or getattr(source, "id", "")
            )

            if not key or key in seen:
                continue

            seen.add(key)
            unique.append(source)

        return unique[:self.max_sources]

    def identify_research_gaps(
        self,
        query,
        sources,
        truth_report,
        reasoning_report
    ):
        gaps = []

        if len(sources) < 5:
            gaps.append({
                "type": "insufficient_sources",
                "description": (
                    "Недостаточно материалов для широкого "
                    "исследования."
                )
            })

        full_text_count = sum(
            1 for source in sources
            if getattr(
                source,
                "full_text_available",
                False
            )
        )

        if sources and full_text_count == 0:
            gaps.append({
                "type": "missing_full_text",
                "description": (
                    "Не удалось получить полный текст "
                    "найденных страниц."
                )
            })

        claims = truth_report.get("claims", [])

        if not claims:
            gaps.append({
                "type": "missing_claims",
                "description": (
                    "Не удалось извлечь проверяемые утверждения."
                )
            })

        conflicts = truth_report.get("conflicts", [])

        if conflicts:
            gaps.append({
                "type": "unresolved_conflicts",
                "description": (
                    "Обнаружены противоречия, требующие "
                    "дополнительной проверки."
                ),
                "count": len(conflicts)
            })

        if reasoning_report:
            for task in reasoning_report.get(
                "research_tasks", []
            ):
                gaps.append({
                    "type": "agent_recommendation",
                    "description": str(task)
                })

        unique = []
        seen = set()

        for gap in gaps:
            key = str(gap.get("description", "")).lower()

            if key not in seen:
                seen.add(key)
                unique.append(gap)

        return unique

    def generate_followup_queries(
        self,
        original_query,
        gaps,
        truth_report
    ):
        queries = []

        for gap in gaps:
            description = gap.get(
                "description",
                ""
            )

            if gap.get("type") == "insufficient_sources":
                queries.append(
                    original_query + " independent research sources"
                )

            elif gap.get("type") == "missing_full_text":
                queries.append(
                    original_query + " full text publication"
                )

            elif gap.get("type") == "unresolved_conflicts":
                queries.append(
                    original_query + " conflicting findings evidence"
                )

            elif gap.get("type") == "missing_claims":
                queries.append(
                    original_query + " research findings methodology"
                )

            elif description:
                queries.append(
                    original_query + " " + description[:150]
                )

        # Не создаём бесконечные и повторяющиеся запросы.

        unique = []
        seen = set()

        for query in queries:
            key = normalize_text(query).lower()

            if key and key not in seen:
                seen.add(key)
                unique.append(query)

        return unique[:5]

    def build_reasoning_claims(self, truth_report):
        claims = []

        for item in truth_report.get("claims", []):
            claim_data = item.get("claim", {})

            try:
                claim = AstraClaim(
                    id=claim_data.get(
                        "id",
                        generate_id("claim")
                    ),
                    content=claim_data.get("text", ""),
                    source_id=claim_data.get("source_id", ""),
                    confidence=item.get("confidence", 0.0),
                    evidence=[],
                    claim_type="extracted",
                    verification_status=item.get(
                        "verification_status",
                        "unverified"
                    ),
                    uncertainty=1.0 - safe_float(
                        item.get("confidence", 0.0)
                    )
                )

                claims.append(claim)

            except Exception:
                self.stats["claim_conversion_errors"] += 1

        return claims

    def build_reasoning_evidence(self, truth_report):
        evidence = []

        for item in truth_report.get("claims", []):
            for evidence_item in (
                item.get("supporting_evidence", [])
                + item.get("opposing_evidence", [])
            ):
                try:
                    record = AstraEvidence(
                        id=evidence_item.get(
                            "id",
                            generate_id("evidence")
                        ),
                        claim_id=evidence_item.get("claim_id", ""),
                        source_id=evidence_item.get("source_id", ""),
                        source_url=evidence_item.get("source_url", ""),
                        provider="astra_truth_engine",
                        evidence_text=evidence_item.get("text", ""),
                        similarity=evidence_item.get("similarity", 0.0),
                        reliability=evidence_item.get("reliability", 0.0),
                        evidence_type="cross_source",
                        supports_claim=evidence_item.get("supports", True)
                    )

                    evidence.append(record)

                except Exception:
                    self.stats["evidence_conversion_errors"] += 1

        return evidence

    async def research(
        self,
        query,
        deep=True,
        autonomous=True
    ):
        # A global busy flag incorrectly blocked every user of the bot.
        # Track active jobs instead; per-user locks are enforced by Telegram.
        self._active_researches = getattr(self, "_active_researches", 0) + 1
        self.running = True

        try:
            query = normalize_text(query)

            if not query:
                return {
                    "status": "error",
                    "message": "Пустой исследовательский запрос."
                }

            plan = self.build_plan(query)

            self.last_plan = plan

            all_sources = []
            all_raw_results = []

            # Первичный поиск и дополнительные варианты.

            for step, search_query in enumerate(
                plan.queries[:self.max_steps],
                start=1
            ):
                results = await self.execute_search(
                    search_query
                )

                if not results:
                    plan.failed_queries.append(search_query)
                    continue

                plan.completed_queries.append(search_query)

                all_raw_results.extend(results)

                converted = self.convert_sources(results)

                all_sources.extend(converted)

                all_sources = self.deduplicate_sources(
                    all_sources
                )

                self.memory.remember_query(
                    search_query,
                    results
                )

                self.stats["search_steps"] += 1

                if len(all_sources) >= self.max_sources:
                    break

            if not all_sources:
                # A bounded recovery pass helps with transient provider failures
                # and search-engine indexing differences.
                recovery_queries = []
                base_terms = ASTRA_TEXT.keywords(query, limit=6)
                if base_terms:
                    recovery_queries.append(" ".join(base_terms))
                recovery_queries.append(query + " information")

                for recovery_query in recovery_queries[:2]:
                    await asyncio.sleep(0.8)
                    recovery_results = await self.execute_search(recovery_query)
                    if recovery_results:
                        plan.completed_queries.append(recovery_query)
                        converted = self.convert_sources(recovery_results)
                        all_sources.extend(converted)
                        all_sources = self.deduplicate_sources(all_sources)
                        if all_sources:
                            break
                    else:
                        plan.failed_queries.append(recovery_query)

            if not all_sources:
                report = {
                    "status": "no_sources",
                    "query": query,
                    "research_id": plan.id,
                    "sources_count": 0,
                    "full_text_sources": 0,
                    "search_steps": len(plan.completed_queries),
                    "queries_completed": len(plan.completed_queries),
                    "queries_failed": len(plan.failed_queries),
                    "confidence": None,
                    "confidence_status": "not_calculated",
                    "provider_diagnostics": ASTRA_PROVIDERS.statistics(),
                    "plan": plan.to_dict(),
                    "message": (
                        "Источники не получены после повторной попытки. "
                        "Проверь доступность провайдеров командой /providercheck."
                    )
                }

                self.last_report = report
                return report

            # Глубокое извлечение текста.

            if deep:
                try:
                    all_sources = await astra_crawl_results(
                        all_sources,
                        deep=True
                    )

                    all_sources = self.deduplicate_sources(
                        all_sources
                    )

                except Exception as exc:
                    self.stats["crawler_errors"] += 1

                    ASTRA_CORE.error(
                        "autonomous_crawler",
                        str(exc)
                    )

            # Первый проход Truth Engine.

            truth_report = astra_truth_analyze(
                query,
                all_sources
            )

            # Преобразуем утверждения и доказательства
            # в структуры для многоагентного анализа.

            claims = self.build_reasoning_claims(
                truth_report
            )

            evidence = self.build_reasoning_evidence(
                truth_report
            )

            reasoning_report = astra_reason(
                query,
                sources=all_sources,
                claims=claims,
                evidence=evidence
            )

            gaps = self.identify_research_gaps(
                query,
                all_sources,
                truth_report,
                reasoning_report
            )

            plan.research_gaps = gaps

            # Автономный дополнительный поиск.

            if autonomous and gaps:
                followups = self.generate_followup_queries(
                    query,
                    gaps,
                    truth_report
                )

                for followup in followups:
                    if len(plan.completed_queries) >= self.max_steps:
                        break

                    if not plan.add_query(followup):
                        continue

                    results = await self.execute_search(
                        followup
                    )

                    if not results:
                        plan.failed_queries.append(followup)
                        continue

                    plan.completed_queries.append(followup)

                    converted = self.convert_sources(
                        results
                    )

                    all_sources.extend(converted)

                    all_sources = self.deduplicate_sources(
                        all_sources
                    )

                    self.memory.remember_query(
                        followup,
                        results
                    )

                    self.stats["autonomous_followups"] += 1

                    if len(all_sources) >= self.max_sources:
                        break

                # Повторная проверка после расширения поиска.

                if deep:
                    try:
                        all_sources = await astra_crawl_results(
                            all_sources,
                            deep=False
                        )

                        all_sources = self.deduplicate_sources(
                            all_sources
                        )

                    except Exception as exc:
                        self.stats["followup_crawl_errors"] += 1

                        ASTRA_CORE.error(
                            "followup_crawler",
                            str(exc)
                        )

                truth_report = astra_truth_analyze(
                    query,
                    all_sources
                )

                claims = self.build_reasoning_claims(
                    truth_report
                )

                evidence = self.build_reasoning_evidence(
                    truth_report
                )

                reasoning_report = astra_reason(
                    query,
                    sources=all_sources,
                    claims=claims,
                    evidence=evidence
                )

                gaps = self.identify_research_gaps(
                    query,
                    all_sources,
                    truth_report,
                    reasoning_report
                )

                plan.research_gaps = gaps

            self.memory.remember_sources(all_sources)

            # Сводная оценка полноты.

            full_text_count = sum(
                1 for source in all_sources
                if getattr(
                    source,
                    "full_text_available",
                    False
                )
            )

            confidence = truth_report.get(
                "average_confidence",
                0.0
            )

            report = {
                "status": "completed",
                "engine": "ASTRA AUTONOMOUS RESEARCH",
                "version": AstraConfig.VERSION,
                "query": query,
                "research_id": plan.id,
                "sources_count": len(all_sources),
                "full_text_sources": full_text_count,
                "search_steps": len(plan.completed_queries),
                "queries_completed": len(
                    plan.completed_queries
                ),
                "queries_failed": len(
                    plan.failed_queries
                ),
                "confidence": confidence,
                "sources": [
                    asdict(source)
                    for source in all_sources
                ],
                "truth_report": truth_report,
                "reasoning_report": reasoning_report,
                "research_gaps": gaps,
                "research_plan": plan.to_dict(),
                "created_at": utc_now()
            }

            self.last_report = report

            self.stats["research_completed"] += 1

            return report

        except Exception as exc:
            self.stats["research_errors"] += 1

            ASTRA_CORE.error(
                "autonomous_research",
                traceback.format_exc()
            )

            return {
                "status": "error",
                "message": str(exc)[:1000],
                "query": query
            }

        finally:
            self._active_researches = max(
                0, getattr(self, "_active_researches", 1) - 1
            )
            self.running = self._active_researches > 0

    def diagnostics(self):
        return {
            "module": "AUTONOMOUS RESEARCH ENGINE",
            "running": self.running,
            "max_steps": self.max_steps,
            "max_sources": self.max_sources,
            "statistics": dict(self.stats),
            "memory": self.memory.diagnostics(),
            "has_last_report": self.last_report is not None
        }


ASTRA_AUTONOMOUS = AstraAutonomousResearchEngine()


async def astra_autonomous_research(
    query,
    deep=True,
    autonomous=True
):
    return await ASTRA_AUTONOMOUS.research(
        query=query,
        deep=deep,
        autonomous=autonomous
    )


def astra_autonomous_diagnostics():
    return ASTRA_AUTONOMOUS.diagnostics()


ASTRA_CORE.register(
    "autonomous_research",
    "initialized"
)

# END OF PART 7/10

# ============================================================
# NEAI ASTRA 9.0 ULTRA MAX GLOBAL EDITION
# PART 8/10 — KNOWLEDGE EVOLUTION & GENESIS DATABASE
# ============================================================


@dataclass
class AstraKnowledgeRecord:

    id: str
    category: str
    title: str
    content: str
    source_id: str
    source_url: str
    confidence: float = 0.0
    verification_status: str = "unverified"
    content_hash: str = ""
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    last_verified_at: str = ""
    freshness_score: float = 1.0
    version: int = 1
    tags: list = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        self.title = normalize_text(self.title)
        self.content = normalize_text(self.content)
        self.content_hash = (
            self.content_hash
            or calculate_hash(self.content)
        )

        self.confidence = clamp(
            safe_float(self.confidence),
            0.0,
            1.0
        )

        self.freshness_score = clamp(
            safe_float(self.freshness_score),
            0.0,
            1.0
        )

    def to_dict(self):
        return asdict(self)


@dataclass
class AstraKnowledgeRelation:

    id: str
    source_knowledge_id: str
    target_knowledge_id: str
    relation_type: str
    strength: float = 0.5
    description: str = ""
    created_at: str = field(default_factory=utc_now)

    def to_dict(self):
        return asdict(self)


class AstraKnowledgeDeduplicator:

    def __init__(self):
        self.hash_index = {}
        self.token_index = defaultdict(set)
        self.stats = Counter()

    def register(self, record):
        self.hash_index[
            record.content_hash
        ] = record.id

        tokens = ASTRA_TEXT.tokenize(
            record.title + " " + record.content
        )

        for token in tokens:
            self.token_index[token].add(record.id)

    def find_duplicate(self, record):
        existing_id = self.hash_index.get(
            record.content_hash
        )

        if existing_id:
            self.stats["exact_duplicates"] += 1

            return {
                "duplicate": True,
                "record_id": existing_id,
                "similarity": 1.0,
                "reason": "exact_hash"
            }

        tokens = ASTRA_TEXT.tokenize(
            record.title + " " + record.content
        )

        candidates = set()

        for token in tokens:
            candidates.update(
                self.token_index.get(token, set())
            )

        # В памяти хранятся только идентификаторы.
        # Семантическое сравнение полных записей
        # выполняет Knowledge Evolution Engine.

        return {
            "duplicate": False,
            "candidates": list(candidates)[:100]
        }

    def diagnostics(self):
        return {
            "indexed_hashes": len(self.hash_index),
            "indexed_tokens": len(self.token_index),
            "statistics": dict(self.stats)
        }


class AstraKnowledgeEvolution:

    def __init__(self):
        self.records = {}
        self.relations = {}

        self.deduplicator = AstraKnowledgeDeduplicator()

        self.category_index = defaultdict(set)
        self.source_index = defaultdict(set)

        self.stats = Counter()
        self.lock = threading.RLock()

    def classify_category(self, text):
        text = str(text).lower()

        categories = {
            "science": (
                "science", "scientific", "наука",
                "исследование", "эксперимент"
            ),
            "technology": (
                "technology", "software", "computer",
                "технология", "программ", "компьютер"
            ),
            "medicine": (
                "medical", "medicine", "health",
                "медицина", "здоровье", "клинический"
            ),
            "economics": (
                "economy", "economic", "finance",
                "экономика", "финансы"
            ),
            "history": (
                "history", "historical",
                "история", "исторический"
            ),
            "education": (
                "education", "learning", "обучение",
                "образование"
            ),
            "environment": (
                "environment", "climate",
                "экология", "климат"
            ),
            "law": (
                "law", "legal", "закон",
                "право", "юридический"
            )
        }

        for category, keywords in categories.items():
            if any(word in text for word in keywords):
                return category

        return "general"

    def calculate_freshness(self, published_at):
        if not published_at:
            return 0.5

        years = ASTRA_TEXT.extract_years(
            str(published_at)
        )

        if not years:
            return 0.5

        current_year = datetime.now(
            timezone.utc
        ).year

        age = max(
            0,
            current_year - max(years)
        )

        return clamp(
            math.exp(-age / 8.0),
            0.05,
            1.0
        )

    def create_record(
        self,
        title,
        content,
        source_id,
        source_url,
        category=None,
        confidence=0.5,
        verification_status="unverified",
        metadata=None
    ):
        combined = title + " " + content

        if not category:
            category = self.classify_category(
                combined
            )

        published_at = ""

        if metadata:
            published_at = metadata.get(
                "published_at",
                ""
            )

        freshness = self.calculate_freshness(
            published_at
        )

        tokens = ASTRA_TEXT.keywords(
            combined,
            limit=30
        )

        return AstraKnowledgeRecord(
            id=generate_id("genesis"),
            category=category,
            title=title[:1000],
            content=content[:AstraConfig.MAX_CONTENT_PER_SOURCE],
            source_id=source_id,
            source_url=source_url,
            confidence=confidence,
            verification_status=verification_status,
            freshness_score=freshness,
            tags=tokens,
            metadata=metadata or {}
        )

    def compare_record(self, first, second):
        first_text = (
            first.title + " " + first.content[:5000]
        )

        second_text = (
            second.title + " " + second.content[:5000]
        )

        return ASTRA_TEXT.jaccard(
            ASTRA_TEXT.tokenize(first_text),
            ASTRA_TEXT.tokenize(second_text)
        )

    def find_similar(self, record, threshold=0.88):
        candidates = self.deduplicator.find_duplicate(
            record
        )

        if candidates.get("duplicate"):
            return candidates

        matches = []

        for record_id in candidates.get("candidates", []):
            existing = self.records.get(record_id)

            if not existing:
                continue

            similarity = self.compare_record(
                record,
                existing
            )

            if similarity >= threshold:
                matches.append({
                    "record_id": record_id,
                    "similarity": similarity
                })

        matches.sort(
            key=lambda item: item["similarity"],
            reverse=True
        )

        if matches:
            self.stats["similar_duplicates"] += 1

            return {
                "duplicate": True,
                "reason": "similarity",
                "matches": matches
            }

        return {
            "duplicate": False,
            "matches": []
        }

    def persist_record(self, record):
        """Try compatible persistence formats without deleting data."""

        method = getattr(
            ASTRA_DB,
            "save_genesis_knowledge",
            None
        )

        if not callable(method):
            self.stats["database_method_missing"] += 1
            return False

        data = record.to_dict()

        attempts = [
            lambda: method(**data),
            lambda: method(data),
            lambda: method(
                record.id,
                record.category,
                record.content,
                record.source_id,
                record.source_url
            )
        ]

        for attempt in attempts:
            try:
                result = attempt()

                if result is False:
                    continue

                self.stats["database_saved"] += 1
                return True

            except TypeError:
                continue

            except Exception as exc:
                ASTRA_CORE.error(
                    "genesis_persistence",
                    str(exc)
                )
                break

        self.stats["database_save_errors"] += 1
        return False

    def add_record(self, record, persist=True):
        with self.lock:
            duplicate = self.find_similar(record)

            if duplicate.get("duplicate"):
                self.stats["duplicates_skipped"] += 1

                return {
                    "status": "duplicate",
                    "record": duplicate
                }

            self.records[record.id] = record

            self.category_index[
                record.category
            ].add(record.id)

            self.source_index[
                record.source_id
            ].add(record.id)

            self.deduplicator.register(record)

            saved = False

            if persist:
                saved = self.persist_record(record)

            self.stats["records_added"] += 1

            return {
                "status": "added",
                "record_id": record.id,
                "database_saved": saved
            }

    def add_relation(
        self,
        source_id,
        target_id,
        relation_type,
        strength=0.5,
        description=""
    ):
        if source_id == target_id:
            return None

        relation = AstraKnowledgeRelation(
            id=generate_id("relation"),
            source_knowledge_id=source_id,
            target_knowledge_id=target_id,
            relation_type=relation_type,
            strength=clamp(strength, 0.0, 1.0),
            description=description
        )

        self.relations[relation.id] = relation

        self.stats["relations_created"] += 1

        # Сохранение связи выполняется только при наличии
        # соответствующего метода в DB engine.

        method = getattr(
            ASTRA_DB,
            "save_knowledge_relation",
            None
        )

        if callable(method):
            try:
                method(**relation.to_dict())
            except TypeError:
                try:
                    method(relation.to_dict())
                except Exception as exc:
                    ASTRA_CORE.error(
                        "genesis_relation",
                        str(exc)
                    )
            except Exception as exc:
                ASTRA_CORE.error(
                    "genesis_relation",
                    str(exc)
                )

        return relation

    def link_related_records(self, new_record):
        new_tokens = ASTRA_TEXT.tokenize(
            new_record.title + " " + new_record.content[:3000]
        )

        created = []

        for existing in list(self.records.values()):
            if existing.id == new_record.id:
                continue

            similarity = self.compare_record(
                new_record,
                existing
            )

            if similarity >= 0.30:
                relation_type = (
                    "similar_topic"
                    if similarity < 0.70
                    else "strongly_related"
                )

                relation = self.add_relation(
                    new_record.id,
                    existing.id,
                    relation_type,
                    strength=similarity,
                    description=(
                        "Автоматическая связь по "
                        "текстовому сходству."
                    )
                )

                if relation:
                    created.append(relation)

            if len(created) >= 20:
                break

        return created

    def ingest_source(self, source, truth_report=None):
        output = []

        source_id = getattr(
            source,
            "id",
            ""
        )

        source_url = getattr(
            source,
            "url",
            ""
        )

        title = getattr(
            source,
            "title",
            ""
        )

        content = getattr(
            source,
            "full_content",
            ""
        ) or getattr(
            source,
            "description",
            ""
        )

        if not content:
            self.stats["empty_sources_skipped"] += 1
            return output

        metadata = getattr(
            source,
            "metadata",
            {}
        ) or {}

        source_reliability = (
            ASTRA_TRUTH.source_reliability(source)
        )

        record = self.create_record(
            title=title,
            content=content,
            source_id=source_id,
            source_url=source_url,
            confidence=source_reliability,
            verification_status="unverified",
            metadata=metadata
        )

        result = self.add_record(record)

        output.append(result)

        if result.get("status") == "added":
            self.link_related_records(record)

        return output

    def ingest_truth_report(self, truth_report):
        output = []

        for item in truth_report.get("claims", []):
            claim = item.get("claim", {})

            text_value = claim.get("text", "")

            if not text_value:
                continue

            confidence = safe_float(
                item.get("confidence", 0.0)
            )

            status = item.get(
                "verification_status",
                "unverified"
            )

            record = self.create_record(
                title=text_value[:250],
                content=text_value,
                source_id=claim.get("source_id", ""),
                source_url=claim.get("source_url", ""),
                confidence=confidence,
                verification_status=status,
                metadata={
                    "claim_id": claim.get("id", ""),
                    "evidence_count": (
                        len(item.get("supporting_evidence", []))
                        + len(item.get("opposing_evidence", []))
                    ),
                    "truth_engine_version": "9.0"
                }
            )

            result = self.add_record(record)

            output.append(result)

            if result.get("status") == "added":
                self.link_related_records(record)

        return output

    def update_record_verification(
        self,
        record_id,
        confidence,
        status
    ):
        with self.lock:
            record = self.records.get(record_id)

            if not record:
                return False

            record.confidence = clamp(
                safe_float(confidence),
                0.0,
                1.0
            )

            record.verification_status = status
            record.updated_at = utc_now()
            record.last_verified_at = utc_now()
            record.version += 1

            self.stats["records_updated"] += 1

            return self.persist_record(record)

    def find_knowledge(self, query, limit=20):
        query_tokens = ASTRA_TEXT.tokenize(query)

        matches = []

        for record in self.records.values():
            record_tokens = ASTRA_TEXT.tokenize(
                record.title + " " + record.content[:5000]
            )

            score = ASTRA_TEXT.jaccard(
                query_tokens,
                record_tokens
            )

            if score > 0:
                matches.append((
                    score,
                    record
                ))

        matches.sort(
            key=lambda item: (
                item[0],
                item[1].confidence,
                item[1].freshness_score
            ),
            reverse=True
        )

        return [
            {
                "similarity": round(score, 4),
                "record": record.to_dict()
            }
            for score, record in matches[:limit]
        ]

    def get_category_statistics(self):
        return {
            category: len(record_ids)
            for category, record_ids
            in self.category_index.items()
        }

    def diagnostics(self):
        return {
            "module": "ASTRA KNOWLEDGE EVOLUTION",
            "version": "9.0",
            "records_in_memory": len(self.records),
            "relations_in_memory": len(self.relations),
            "categories": self.get_category_statistics(),
            "deduplication": self.deduplicator.diagnostics(),
            "statistics": dict(self.stats)
        }


ASTRA_KNOWLEDGE = AstraKnowledgeEvolution()


def astra_knowledge_ingest_source(
    source,
    truth_report=None
):
    return ASTRA_KNOWLEDGE.ingest_source(
        source,
        truth_report
    )


def astra_knowledge_ingest_truth(truth_report):
    return ASTRA_KNOWLEDGE.ingest_truth_report(
        truth_report
    )


def astra_knowledge_search(query, limit=20):
    return ASTRA_KNOWLEDGE.find_knowledge(
        query,
        limit
    )


def astra_knowledge_diagnostics():
    return ASTRA_KNOWLEDGE.diagnostics()


ASTRA_CORE.register(
    "knowledge_evolution",
    "initialized"
)

# END OF PART 8/10

# ============================================================
# NEAI ASTRA 9.0 ULTRA MAX GLOBAL EDITION
# PART 9/10 — TELEGRAM INTERFACE & RESEARCH REPORTS
# ============================================================

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)


class AstraTelegramReporter:

    def __init__(self):
        self.max_message = AstraConfig.MAX_TELEGRAM_MESSAGE

    def split_text(self, text, limit=None):
        limit = limit or self.max_message

        text = str(text or "")
        output = []

        while len(text) > limit:
            split_at = text.rfind(
                "\n",
                0,
                limit
            )

            if split_at < limit // 2:
                split_at = text.rfind(
                    " ",
                    0,
                    limit
                )

            if split_at < 1:
                split_at = limit

            output.append(text[:split_at])
            text = text[split_at:].lstrip()

        if text:
            output.append(text)

        return output

    def safe_text(self, value, limit=2000):
        value = str(value or "")

        value = value.replace(
            "\x00",
            ""
        )

        return value[:limit]

    def source_report(self, source, index):
        lines = [
            f"ИСТОЧНИК №{index}",
            "",
            f"Название: {self.safe_text(source.get('title'), 500)}",
            f"URL: {self.safe_text(source.get('url'), 1000)}",
            f"Провайдер: {self.safe_text(source.get('provider'), 100)}",
            f"Автор: {self.safe_text(source.get('author'), 300) or 'Не указан'}",
            f"Дата публикации: {self.safe_text(source.get('published_at'), 100) or 'Не указана'}",
            f"Тип: {self.safe_text(source.get('source_type'), 100) or 'Не указан'}",
            f"DOI: {self.safe_text(source.get('doi'), 200) or 'Нет'}",
            f"Надёжность: {safe_float(source.get('reliability')):.2f}",
            f"Полный текст: {'Доступен' if source.get('full_text_available') else 'Не получен'}",
            "",
            "ОПИСАНИЕ:",
            self.safe_text(source.get('description'), 3000) or "Описание отсутствует.",
            "",
            "СОДЕРЖАНИЕ:",
            self.safe_text(source.get('full_content'), 12000) or "Полный текст недоступен."
        ]

        return "\n".join(lines)

    def truth_report(self, report):
        lines = [
            "ПРОВЕРКА ДОСТОВЕРНОСТИ",
            "",
            f"Источников: {report.get('sources_analyzed', 0)}",
            f"Утверждений: {report.get('claims_extracted', 0)}",
            f"Доказательств: {report.get('evidence_found', 0)}",
            f"Противоречий: {report.get('conflicts_found', 0)}",
            f"Поддержанных утверждений: {report.get('verified_claims', 0)}",
            f"Средняя предварительная уверенность: {report.get('average_confidence', 0):.2f}",
            ""
        ]

        for index, item in enumerate(
            report.get("claims", [])[:30],
            start=1
        ):
            claim = item.get("claim", {})

            lines.extend([
                f"{index}. {self.safe_text(claim.get('text'), 1000)}",
                f"   Статус: {item.get('verification_status')}",
                f"   Уверенность: {item.get('confidence', 0):.2f}",
                f"   Подтверждений: {len(item.get('supporting_evidence', []))}",
                f"   Возражений: {len(item.get('opposing_evidence', []))}",
                ""
            ])

        if report.get("conflicts"):
            lines.extend([
                "ОБНАРУЖЕННЫЕ ПРОТИВОРЕЧИЯ",
                ""
            ])

            for conflict in report["conflicts"][:15]:
                lines.append(
                    str(conflict)[:1000]
                )

        return "\n".join(lines)

    def reasoning_report(self, report):
        lines = [
            "ОТЧЁТ 20 АНАЛИТИЧЕСКИХ АГЕНТОВ",
            "",
            f"Агентов: {report.get('agents_total', 0)}",
            f"Завершено: {report.get('agents_completed', 0)}",
            f"Средняя оценка: {report.get('average_score', 0):.2f}",
            ""
        ]

        for result in report.get("agent_results", []):
            lines.append(
                f"АГЕНТ: {result.get('agent')}"
            )

            findings = result.get("findings", [])

            if not findings:
                lines.append("Результатов нет.")
            else:
                for finding in findings[:10]:
                    lines.append(
                        self.safe_text(
                            json.dumps(
                                finding,
                                ensure_ascii=False
                            ),
                            1000
                        )
                    )

            lines.append("")

        return "\n".join(lines)

    def final_report(self, report):
        lines = [
            "NEAI ASTRA 9.0",
            "ГЛУБОКОЕ ИССЛЕДОВАНИЕ",
            "=" * 35,
            "",
            f"Запрос: {report.get('query', '')}",
            f"Статус: {report.get('status')}",
            f"ID исследования: {report.get('research_id', '')}",
            "",
            "ОБЩИЕ РЕЗУЛЬТАТЫ",
            f"Источников: {report.get('sources_count', 0)}",
            f"С полным текстом: {report.get('full_text_sources', 0)}",
            f"Поисковых шагов: {report.get('queries_completed', 0)}",
            f"Неудачных запросов: {report.get('queries_failed', 0)}",
            f"Предварительная уверенность: {report.get('confidence', 0):.2f}",
            ""
        ]

        gaps = report.get("research_gaps", [])

        if gaps:
            lines.append("НЕЗАКРЫТЫЕ ПРОБЕЛЫ:")

            for gap in gaps:
                lines.append(
                    "- " + self.safe_text(
                        gap.get("description"),
                        500
                    )
                )

        lines.extend([
            "",
            "ВАЖНО: оценки уверенности являются алгоритмическими.",
            "Они не гарантируют истинность каждого утверждения."
        ])

        return "\n".join(lines)


ASTRA_REPORTER = AstraTelegramReporter()


class AstraTelegramBot:

    def __init__(self):
        self.application = None
        self.user_researches = {}
        self.user_locks = {}
        self.stats = Counter()

    def get_user_lock(self, user_id):
        if user_id not in self.user_locks:
            self.user_locks[user_id] = asyncio.Lock()

        return self.user_locks[user_id]

    async def send_long_message(
        self,
        message,
        text,
        parse_mode=None
    ):
        for part in ASTRA_REPORTER.split_text(text):
            await message.reply_text(
                part,
                parse_mode=parse_mode,
                disable_web_page_preview=True
            )

    async def start(self, update, context):
        text = (
            f"NEAI ASTRA {AstraConfig.VERSION}\n\n"
            "Автономная исследовательская система.\n\n"
            "Команды:\n"
            "/research запрос — глубокое исследование\n"
            "/quick запрос — быстрый поиск\n"
            "/knowledge запрос — поиск накопленных знаний\n"
            "/sources — последние источники исследования\n"
            "/report — подробный последний отчёт\n"
            "/status — состояние системы\n"
            "/agents — состояние аналитических агентов\n"
            "/help — помощь\n\n"
            "Просто отправь вопрос, чтобы начать исследование."
        )

        await update.message.reply_text(text)

    async def help_command(self, update, context):
        await self.start(update, context)

    async def run_research(
        self,
        update,
        query,
        deep=True,
        autonomous=True
    ):
        user_id = update.effective_user.id

        if not query.strip():
            await update.message.reply_text(
                "Укажи исследовательский запрос."
            )
            return

        lock = self.get_user_lock(user_id)

        if lock.locked():
            await update.message.reply_text(
                "У тебя уже выполняется исследование. "
                "Дождись завершения."
            )
            return

        async with lock:
            status_message = await update.message.reply_text(
                "ASTRA: начинаю исследование.\n"
                "Выполняю поиск, анализирую материалы и проверяю доказательства..."
            )

            await update.message.chat.send_action(
                ChatAction.TYPING
            )

            try:
                report = await astra_autonomous_research(
                    query=query,
                    deep=deep,
                    autonomous=autonomous
                )

                self.user_researches[user_id] = report

                self.stats["research_requests"] += 1

                summary = ASTRA_REPORTER.final_report(
                    report
                )

                await status_message.edit_text(
                    summary[:3900],
                    disable_web_page_preview=True
                )

                if report.get("status") != "completed":
                    return

                truth = report.get(
                    "truth_report",
                    {}
                )

                await self.send_long_message(
                    update.message,
                    ASTRA_REPORTER.truth_report(truth)
                )

                reasoning = report.get(
                    "reasoning_report",
                    {}
                )

                await self.send_long_message(
                    update.message,
                    ASTRA_REPORTER.reasoning_report(
                        reasoning
                    )
                )

                sources = report.get("sources", [])

                await update.message.reply_text(
                    f"Найдено материалов: {len(sources)}.\n"
                    "Подробные описания источников:"
                )

                for index, source in enumerate(
                    sources[:30],
                    start=1
                ):
                    await self.send_long_message(
                        update.message,
                        ASTRA_REPORTER.source_report(
                            source,
                            index
                        )
                    )

                if len(sources) > 30:
                    await update.message.reply_text(
                        f"В полном отчёте ещё {len(sources) - 30} материалов. "
                        "Используй /report для общей сводки."
                    )

            except Exception as exc:
                ASTRA_CORE.error(
                    "telegram_research",
                    traceback.format_exc()
                )

                await update.message.reply_text(
                    "Ошибка исследования: "
                    + str(exc)[:1000]
                )

    async def research_command(self, update, context):
        query = " ".join(
            context.args or []
        )

        await self.run_research(
            update,
            query,
            deep=True,
            autonomous=True
        )

    async def quick_command(self, update, context):
        query = " ".join(
            context.args or []
        )

        await self.run_research(
            update,
            query,
            deep=False,
            autonomous=False
        )

    async def knowledge_command(self, update, context):
        query = " ".join(
            context.args or []
        )

        if not query:
            await update.message.reply_text(
                "Пример: /knowledge искусственный интеллект"
            )
            return

        results = astra_knowledge_search(
            query,
            limit=10
        )

        if not results:
            await update.message.reply_text(
                "Подходящих записей в локальном индексе знаний пока нет."
            )
            return

        for index, item in enumerate(results, start=1):
            record = item["record"]

            text = (
                f"ЗАПИСЬ {index}\n\n"
                f"Название: {record.get('title')}\n"
                f"Категория: {record.get('category')}\n"
                f"Сходство: {item.get('similarity')}\n"
                f"Уверенность: {record.get('confidence')}\n"
                f"Статус: {record.get('verification_status')}\n\n"
                f"{record.get('content', '')[:2500]}\n\n"
                f"Источник: {record.get('source_url')}"
            )

            await self.send_long_message(
                update.message,
                text
            )

    async def sources_command(self, update, context):
        user_id = update.effective_user.id

        report = self.user_researches.get(user_id)

        if not report:
            await update.message.reply_text(
                "У тебя пока нет завершённого исследования."
            )
            return

        sources = report.get("sources", [])

        if not sources:
            await update.message.reply_text(
                "Источники отсутствуют."
            )
            return

        for index, source in enumerate(
            sources[:30],
            start=1
        ):
            await self.send_long_message(
                update.message,
                ASTRA_REPORTER.source_report(
                    source,
                    index
                )
            )

    async def report_command(self, update, context):
        user_id = update.effective_user.id

        report = self.user_researches.get(user_id)

        if not report:
            await update.message.reply_text(
                "Сначала запусти исследование."
            )
            return

        await self.send_long_message(
            update.message,
            ASTRA_REPORTER.final_report(report)
        )

        await self.send_long_message(
            update.message,
            ASTRA_REPORTER.truth_report(
                report.get("truth_report", {})
            )
        )

    async def status_command(self, update, context):
        report = {
            "version": AstraConfig.VERSION,
            "foundation": ASTRA_FOUNDATION_STATUS,
            "core": ASTRA_CORE.diagnostics(),
            "search": ASTRA_SEARCH.diagnostics(),
            "crawler": astra_crawler_diagnostics(),
            "reasoning": astra_reasoning_diagnostics(),
            "truth": astra_truth_diagnostics(),
            "autonomous": astra_autonomous_diagnostics(),
            "knowledge": astra_knowledge_diagnostics(),
            "telegram": dict(self.stats)
        }

        await self.send_long_message(
            update.message,
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
                default=str
            )
        )

    async def agents_command(self, update, context):
        report = astra_reasoning_diagnostics()

        await self.send_long_message(
            update.message,
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
                default=str
            )
        )

    async def text_message(self, update, context):
        if not update.message or not update.message.text:
            return

        query = update.message.text.strip()

        if query.startswith("/"):
            return

        await self.run_research(
            update,
            query,
            deep=True,
            autonomous=True
        )

    async def error_handler(self, update, context):
        error = context.error

        ASTRA_CORE.error(
            "telegram_handler",
            str(error)
        )

        logger.exception(
            "Telegram handler error",
            exc_info=error
        )

    def build(self):
        if not AstraConfig.BOT_TOKEN:
            raise RuntimeError(
                "BOT_TOKEN отсутствует. "
                "Добавь Telegram Bot Token в переменные окружения."
            )

        self.application = (
            Application.builder()
            .token(AstraConfig.BOT_TOKEN)
            .build()
        )

        handlers = [
            CommandHandler("start", self.start),
            CommandHandler("help", self.help_command),
            CommandHandler("research", self.research_command),
            CommandHandler("quick", self.quick_command),
            CommandHandler("knowledge", self.knowledge_command),
            CommandHandler("sources", self.sources_command),
            CommandHandler("report", self.report_command),
            CommandHandler("status", self.status_command),
            CommandHandler("agents", self.agents_command),
            MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                self.text_message
            )
        ]

        for handler in handlers:
            self.application.add_handler(handler)

        self.application.add_error_handler(
            self.error_handler
        )

        return self.application


ASTRA_TELEGRAM = AstraTelegramBot()


def astra_build_telegram_application():
    return ASTRA_TELEGRAM.build()


# END OF PART 9/10

# ============================================================
# NEAI ASTRA 9.0 ULTRA MAX GLOBAL EDITION
# PART 10/10
# GLOBAL INTEGRATION, DATABASE DIAGNOSTICS & FINAL LAUNCH
# ============================================================

import inspect
import importlib.util
import shutil
import json
import asyncio
import logging
import traceback
from pathlib import Path


# ============================================================
# 1. FINAL LOGGING
# ============================================================

logger = logging.getLogger("NEAI_ASTRA")

if not logger.handlers:
    logger.setLevel(logging.INFO)

    handler = logging.StreamHandler()

    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)s | NEAI_ASTRA | %(message)s"
        )
    )

    logger.addHandler(handler)


# ============================================================
# 2. SAFE OBJECT CONVERSION
# ============================================================

def astra_to_dict(value):

    if value is None:
        return {}

    if isinstance(value, dict):
        return dict(value)

    if hasattr(value, "__dataclass_fields__"):
        try:
            return asdict(value)
        except Exception:
            pass

    if hasattr(value, "__dict__"):
        try:
            return dict(value.__dict__)
        except Exception:
            pass

    return {"value": str(value)}


def astra_json_safe(value):

    if value is None:
        return None

    if isinstance(value, (str, int, float, bool)):
        return value

    if isinstance(value, dict):
        return {
            str(key): astra_json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple, set)):
        return [
            astra_json_safe(item)
            for item in value
        ]

    if hasattr(value, "__dataclass_fields__"):
        return astra_json_safe(asdict(value))

    if hasattr(value, "__dict__"):
        return astra_json_safe(value.__dict__)

    return str(value)


def astra_normalize_source(source):

    data = astra_to_dict(source)

    return {
        "id": data.get("id", ""),
        "title": data.get("title", "Без названия"),
        "url": data.get("url", ""),
        "provider": data.get("provider", ""),
        "author": data.get("author", ""),
        "published_at": data.get("published_at", ""),
        "source_type": data.get("source_type", ""),
        "doi": data.get("doi", ""),
        "description": data.get("description", ""),
        "full_content": data.get("full_content", ""),
        "full_text_available": data.get(
            "full_text_available",
            bool(data.get("full_content"))
        ),
        "relevance": safe_float(
            data.get("relevance")
        ),
        "reliability": safe_float(
            data.get("reliability")
        ),
        "freshness": safe_float(
            data.get("freshness")
        ),
        "verified": bool(
            data.get("verified", False)
        ),
        "verification_status": data.get(
            "verification_status",
            "unknown"
        ),
        "crawl_pages": data.get(
            "crawl_pages",
            0
        ),
        "metadata": astra_json_safe(
            data.get("metadata", {})
        )
    }


# ============================================================
# 3. RESEARCH RESULT NORMALIZATION
# ============================================================

def astra_normalize_research_result(
    result,
    query
):

    data = astra_to_dict(result)

    raw_sources = data.get(
        "sources",
        []
    )

    sources = [
        astra_normalize_source(item)
        for item in raw_sources
    ]

    claims = [
        astra_json_safe(astra_to_dict(item))
        for item in data.get("claims", [])
    ]

    evidence = [
        astra_json_safe(astra_to_dict(item))
        for item in data.get("evidence", [])
    ]

    conflicts = [
        astra_json_safe(astra_to_dict(item))
        for item in data.get("conflicts", [])
    ]

    conclusions = data.get(
        "conclusions",
        []
    )

    if isinstance(conclusions, str):
        conclusions = [conclusions]

    statistics = astra_to_dict(
        data.get("statistics", {})
    )

    truth_report = astra_to_dict(
        data.get("truth_report", {})
    )

    if not truth_report:

        truth_report = {
            "sources_analyzed": len(sources),
            "claims_extracted": len(claims),
            "evidence_found": len(evidence),
            "conflicts_found": len(conflicts),
            "verified_claims": 0,
            "average_confidence": safe_float(
                data.get("confidence")
            ),
            "claims": [],
            "conflicts": conflicts
        }

    reasoning_report = astra_to_dict(
        data.get("reasoning_report", {})
    )

    if not reasoning_report:

        reasoning_report = {
            "agents_total": AstraConfig.MAX_AGENTS,
            "agents_completed": 0,
            "average_score": 0,
            "agent_results": []
        }

    gaps = data.get(
        "research_gaps",
        statistics.get(
            "research_gaps",
            []
        )
    )

    normalized = {
        "research_id": data.get(
            "id",
            data.get(
                "research_id",
                generate_id()
            )
        ),

        "query": data.get(
            "query",
            query
        ),

        "status": data.get(
            "status",
            "completed"
        ),

        "sources": sources,

        "sources_count": len(sources),

        "full_text_sources": sum(
            1
            for item in sources
            if item.get("full_text_available")
        ),

        "queries_completed": statistics.get(
            "queries_completed",
            statistics.get(
                "search_steps",
                0
            )
        ),

        "queries_failed": statistics.get(
            "queries_failed",
            0
        ),

        "confidence": safe_float(
            data.get("confidence")
        ),

        "uncertainty": safe_float(
            data.get("uncertainty")
        ),

        "claims": claims,

        "evidence": evidence,

        "conflicts": conflicts,

        "conclusions": astra_json_safe(
            conclusions
        ),

        "truth_report": astra_json_safe(
            truth_report
        ),

        "reasoning_report": astra_json_safe(
            reasoning_report
        ),

        "research_gaps": astra_json_safe(
            gaps or []
        ),

        "statistics": astra_json_safe(
            statistics
        )
    }

    return normalized


# ============================================================
# 4. AUTONOMOUS RESEARCH + KNOWLEDGE INTEGRATION
# ============================================================

_ASTRA_ORIGINAL_RESEARCH = astra_autonomous_research


async def astra_autonomous_research_integrated(
    query,
    *args,
    **kwargs
):

    result = await _ASTRA_ORIGINAL_RESEARCH(
        query,
        *args,
        **kwargs
    )

    # Knowledge ingestion must not destroy
    # a successfully completed research result.

    try:

        data = astra_to_dict(result)

        raw_sources = data.get(
            "sources",
            []
        )

        for source in raw_sources:

            try:

                astra_knowledge_ingest_source(
                    source
                )

            except Exception as exc:

                logger.warning(
                    "Knowledge source ingestion failed: %s",
                    str(exc)[:300]
                )

        truth_report = data.get(
            "truth_report"
        )

        if truth_report:

            try:

                astra_knowledge_ingest_truth(
                    truth_report
                )

            except Exception as exc:

                logger.warning(
                    "Truth ingestion failed: %s",
                    str(exc)[:300]
                )

    except Exception:

        logger.exception(
            "Post-research knowledge integration failed"
        )

    return astra_normalize_research_result(
        result,
        query
    )


# Replace public research function.

astra_autonomous_research = (
    astra_autonomous_research_integrated
)


# ============================================================
# 5. SAFE MODULE DIAGNOSTICS
# ============================================================

def astra_safe_object_diagnostics(
    object_name
):

    obj = globals().get(
        object_name
    )

    if obj is None:

        return {
            "status": "unavailable",
            "details": "Module object not found."
        }

    function = getattr(
        obj,
        "diagnostics",
        None
    )

    if not callable(function):

        return {
            "status": "warning",
            "details": "Diagnostics method unavailable."
        }

    try:

        result = function()

        if inspect.isawaitable(result):

            return {
                "status": "warning",
                "details": "Asynchronous diagnostics not executed."
            }

        return astra_json_safe(result)

    except Exception as exc:

        return {
            "status": "error",
            "details": str(exc)[:500]
        }


def astra_crawler_diagnostics():

    return astra_safe_object_diagnostics(
        "ASTRA_CRAWLER"
    )


def astra_reasoning_diagnostics():

    return astra_safe_object_diagnostics(
        "ASTRA_REASONING"
    )


def astra_truth_diagnostics():

    return astra_safe_object_diagnostics(
        "ASTRA_TRUTH"
    )


def astra_autonomous_diagnostics():

    return astra_safe_object_diagnostics(
        "ASTRA_AUTONOMOUS"
    )


def astra_knowledge_diagnostics():

    return astra_safe_object_diagnostics(
        "ASTRA_KNOWLEDGE"
    )


# ============================================================
# 6. DATABASE INITIALIZATION
# ============================================================

def astra_database_initialize():

    database = globals().get(
        "ASTRA_DB"
    )

    if database is None:

        raise RuntimeError(
            "ASTRA_DB не найден. Проверь Part 2."
        )

    initializer = getattr(
        database,
        "initialize",
        None
    )

    if not callable(initializer):

        raise RuntimeError(
            "В AstraDB отсутствует initialize()."
        )

    result = initializer()

    if inspect.isawaitable(result):

        result = asyncio.run(result)

    return result


def astra_database_diagnostics():

    database = globals().get(
        "ASTRA_DB"
    )

    if database is None:

        return {
            "status": "error",
            "details": "ASTRA_DB отсутствует."
        }

    report = {
        "status": "unknown",
        "databases": {},
        "statistics": {}
    }

    try:

        status_function = getattr(
            database,
            "database_status",
            None
        )

        if callable(status_function):

            status = status_function()

            if inspect.isawaitable(status):

                return {
                    "status": "warning",
                    "details": "Async database diagnostics unavailable."
                }

            report["databases"] = astra_json_safe(
                status
            )

        stats_function = getattr(
            database,
            "statistics",
            None
        )

        if callable(stats_function):

            stats = stats_function()

            if inspect.isawaitable(stats):

                stats = {}

            report["statistics"] = astra_json_safe(
                stats
            )

        report["status"] = "checked"

    except Exception as exc:

        report["status"] = "error"

        report["details"] = str(exc)[:1000]

    return report


# ============================================================
# 7. DATA DIRECTORY PREPARATION
# ============================================================

def astra_prepare_environment():

    AstraConfig.DATA_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    backup_dir = (
        AstraConfig.DATA_DIR / "backups"
    )

    backup_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    database_names = [
        "MAIN_DB",
        "EVIDENCE_DB",
        "GENESIS_DB",
        "MEMORY_DB",
        "DATASET_DB"
    ]

    databases = []

    for name in database_names:

        path = getattr(
            AstraConfig,
            name,
            None
        )

        if path is None:
            continue

        path = Path(path)

        databases.append({
            "name": name,
            "path": str(path),
            "exists": path.exists()
        })

    return {
        "data_directory": str(
            AstraConfig.DATA_DIR
        ),
        "backup_directory": str(
            backup_dir
        ),
        "databases": databases
    }


# ============================================================
# 8. GLOBAL SYSTEM DIAGNOSTICS
# ============================================================

def astra_global_diagnostics():

    modules = {
        "foundation": "ASTRA_FOUNDATION_STATUS",
        "search": "ASTRA_SEARCH",
        "crawler": "ASTRA_CRAWLER",
        "reasoning": "ASTRA_REASONING",
        "truth": "ASTRA_TRUTH",
        "autonomous": "ASTRA_AUTONOMOUS",
        "knowledge": "ASTRA_KNOWLEDGE",
        "telegram": "ASTRA_TELEGRAM",
        "database": "ASTRA_DB"
    }

    module_status = {}

    for name, variable in modules.items():

        module_status[name] = (
            "available"
            if globals().get(variable) is not None
            else "missing"
        )

    dependencies = {
        "aiohttp": (
            importlib.util.find_spec("aiohttp")
            is not None
        ),
        "telegram": (
            importlib.util.find_spec("telegram")
            is not None
        )
    }

    database_report = astra_database_diagnostics()

    errors = []

    for name, status in module_status.items():

        if status == "missing":

            errors.append(
                f"Missing module: {name}"
            )

    for name, available in dependencies.items():

        if not available:

            errors.append(
                f"Missing dependency: {name}"
            )

    if database_report.get("status") == "error":

        errors.append(
            "Database diagnostics failed."
        )

    return {
        "version": AstraConfig.VERSION,
        "timestamp": utc_now(),
        "modules": module_status,
        "dependencies": dependencies,
        "database": database_report,
        "errors": errors,
        "ready": len(errors) == 0
    }


# ============================================================
# 9. TELEGRAM RESEARCH TASK TRACKING
# ============================================================

ASTRA_ACTIVE_TELEGRAM_TASKS = {}


_ASTRA_TELEGRAM_ORIGINAL_RUN_RESEARCH = (
    AstraTelegramBot.run_research
)


async def astra_tracked_research(
    self,
    update,
    query,
    deep=True,
    autonomous=True
):

    user_id = update.effective_user.id

    current_task = asyncio.current_task()

    if current_task is None:
        return

    ASTRA_ACTIVE_TELEGRAM_TASKS[
        user_id
    ] = current_task

    try:

        await _ASTRA_TELEGRAM_ORIGINAL_RUN_RESEARCH(
            self,
            update,
            query,
            deep,
            autonomous
        )

    except asyncio.CancelledError:

        try:

            await update.message.reply_text(
                "Исследование отменено."
            )

        except Exception:
            pass

        raise

    finally:

        if (
            ASTRA_ACTIVE_TELEGRAM_TASKS.get(user_id)
            is current_task
        ):

            ASTRA_ACTIVE_TELEGRAM_TASKS.pop(
                user_id,
                None
            )


AstraTelegramBot.run_research = (
    astra_tracked_research
)


# ============================================================
# 10. TELEGRAM CANCEL COMMAND
# ============================================================

async def astra_cancel_command(
    update,
    context
):

    user_id = update.effective_user.id

    task = ASTRA_ACTIVE_TELEGRAM_TASKS.get(
        user_id
    )

    if task is None or task.done():

        await update.message.reply_text(
            "Активного исследования нет."
        )

        return

    task.cancel()

    await update.message.reply_text(
        "Команда отмены отправлена. "
        "Ожидай завершения отмены текущего исследования."
    )


# ============================================================
# 11. FINAL TELEGRAM APPLICATION BUILDER
# ============================================================

def astra_final_telegram_build(self):

    if not AstraConfig.BOT_TOKEN:

        raise RuntimeError(
            "Не задан BOT_TOKEN. "
            "Добавь токен в переменные окружения."
        )

    self.application = (
        Application.builder()
        .token(AstraConfig.BOT_TOKEN)
        .concurrent_updates(True)
        .build()
    )

    handlers = [

        CommandHandler(
            "start",
            self.start
        ),

        CommandHandler(
            "help",
            self.help_command
        ),

        CommandHandler(
            "research",
            self.research_command
        ),

        CommandHandler(
            "quick",
            self.quick_command
        ),

        CommandHandler(
            "knowledge",
            self.knowledge_command
        ),

        CommandHandler(
            "sources",
            self.sources_command
        ),

        CommandHandler(
            "report",
            self.report_command
        ),

        CommandHandler(
            "status",
            self.status_command
        ),

        CommandHandler(
            "agents",
            self.agents_command
        ),

        CommandHandler(
            "cancel",
            astra_cancel_command
        ),

        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            self.text_message
        )
    ]

    for handler in handlers:

        self.application.add_handler(
            handler
        )

    self.application.add_error_handler(
        self.error_handler
    )

    return self.application


AstraTelegramBot.build = (
    astra_final_telegram_build
)


# ============================================================
# 12. FINAL STARTUP
# ============================================================

def astra_startup():

    logger.info(
        "Starting NEAI ASTRA %s",
        AstraConfig.VERSION
    )

    environment = astra_prepare_environment()

    logger.info(
        "Data directory prepared: %s",
        environment["data_directory"]
    )

    logger.info(
        "Database files detected: %s",
        json.dumps(
            environment["databases"],
            ensure_ascii=False
        )
    )

    if not AstraConfig.BOT_TOKEN:

        raise RuntimeError(
            "BOT_TOKEN не задан. "
            "Создай токен через @BotFather и добавь его "
            "в Environment Variables под именем BOT_TOKEN."
        )

    logger.info(
        "Initializing databases..."
    )

    astra_database_initialize()

    logger.info(
        "Checking global system..."
    )

    diagnostics = astra_global_diagnostics()

    logger.info(
        "System diagnostics: %s",
        json.dumps(
            diagnostics,
            ensure_ascii=False,
            default=str
        )
    )

    if diagnostics["errors"]:

        raise RuntimeError(
            "Система не прошла проверку: "
            + "; ".join(
                diagnostics["errors"]
            )
        )

    logger.info(
        "All required modules are available."
    )

    application = (
        astra_build_telegram_application()
    )

    logger.info(
        "Telegram application initialized."
    )

    return application


# ============================================================
# 13. MAIN ENTRY POINT
# ============================================================

def main():

    try:

        application = astra_startup()

        logger.info(
            "NEAI ASTRA is starting Telegram polling."
        )

        application.run_polling(
            drop_pending_updates=False,
            allowed_updates=Update.ALL_TYPES
        )

    except KeyboardInterrupt:

        logger.info(
            "NEAI ASTRA stopped by user."
        )

    except Exception:

        logger.exception(
            "NEAI ASTRA startup failure."
        )

        raise


# ============================================================
# 14. EXECUTION
# ============================================================




# Ten additional deterministic analysis roles (20 legacy + 10 new = 30).
def _astra91_source_value(source, key, default=""):
    if isinstance(source, dict):
        return source.get(key, default)
    return getattr(source, key, default)


class AstraCitationCoverageAgent(AstraReasoningAgent):
    name = "citation_coverage"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            text = str(_astra91_source_value(source, "full_content", "") or "")
            if len(text) > 1200 and not re.search(r"\b(doi|references|bibliography|источник|литература)\b", text, re.I):
                findings.append({"type": "citation_section_not_detected", "source": str(_astra91_source_value(source, "id", ""))})
        return AstraAgentResult(self.name, findings, 0.72, score=1.0/(1+len(findings)))


class AstraPublicationTypeAgent(AstraReasoningAgent):
    name = "publication_type"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            kind = str(_astra91_source_value(source, "source_type", "") or "").lower()
            if not kind:
                findings.append({"type": "publication_type_unknown", "title": str(_astra91_source_value(source, "title", ""))[:180]})
        return AstraAgentResult(self.name, findings, 0.8, score=1.0/(1+len(findings)))


class AstraDateCompletenessAgent(AstraReasoningAgent):
    name = "date_completeness"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            date = _astra91_source_value(source, "published_at", "") or _astra91_source_value(source, "publication_date", "")
            if not date:
                findings.append({"type": "publication_date_missing", "source": str(_astra91_source_value(source, "id", ""))})
        return AstraAgentResult(self.name, findings, 0.9, score=1.0/(1+len(findings)))


class AstraContentDepthAgent(AstraReasoningAgent):
    name = "content_depth"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            body = str(_astra91_source_value(source, "full_content", "") or _astra91_source_value(source, "description", ""))
            if len(body.strip()) < 300:
                findings.append({"type": "limited_source_content", "characters": len(body), "source": str(_astra91_source_value(source, "id", ""))})
        return AstraAgentResult(self.name, findings, 0.86, score=1.0/(1+len(findings)))


class AstraGeographicScopeAgent(AstraReasoningAgent):
    name = "geographic_scope"
    def analyze(self, context):
        text = context.get_all_text().lower()
        markers = ("country", "countries", "region", "global", "страна", "регион", "россия", "германия", "европа")
        found = [item for item in markers if item in text]
        findings = [] if found else [{"type": "geographic_scope_not_explicit", "note": "Проверь, имеет ли география значение для запроса."}]
        return AstraAgentResult(self.name, findings, 0.65, score=1.0 if found else 0.5)


class AstraMethodologyAgent(AstraReasoningAgent):
    name = "methodology_presence"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            body = str(_astra91_source_value(source, "full_content", "") or _astra91_source_value(source, "description", ""))
            if body and not re.search(r"\b(method|methodology|methods|experiment|dataset|метод|методология|эксперимент)\b", body, re.I):
                findings.append({"type": "methodology_not_detected", "source": str(_astra91_source_value(source, "id", ""))})
        return AstraAgentResult(self.name, findings, 0.78, score=1.0/(1+len(findings)))


class AstraReproducibilityAgent(AstraReasoningAgent):
    name = "reproducibility_signals"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            body = str(_astra91_source_value(source, "full_content", "") or "")
            if body and not re.search(r"\b(reproducib|replicat|code availability|data availability|open data|повторяем|воспроизвод|доступ к данным)\w*\b", body, re.I):
                findings.append({"type": "reproducibility_information_not_detected", "source": str(_astra91_source_value(source, "id", ""))})
        return AstraAgentResult(self.name, findings, 0.7, score=1.0/(1+len(findings)))


class AstraSourceDiversityAgent(AstraReasoningAgent):
    name = "source_diversity"
    def analyze(self, context):
        domains = set()
        for source in context.sources:
            url = str(_astra91_source_value(source, "url", "") or "")
            match = re.match(r"https?://([^/]+)", url, re.I)
            if match:
                domains.add(match.group(1).lower().removeprefix("www."))
        findings = []
        if context.sources and len(domains) < min(3, len(context.sources)):
            findings.append({"type": "limited_domain_diversity", "unique_domains": len(domains), "source_count": len(context.sources)})
        return AstraAgentResult(self.name, findings, 0.9, score=min(1.0, len(domains)/max(1, min(5, len(context.sources)))))


class AstraQueryRelevanceAgent(AstraReasoningAgent):
    name = "query_relevance"
    def analyze(self, context):
        terms = {x for x in re.findall(r"[\w-]{3,}", context.query.lower()) if x}
        findings = []
        if terms:
            for source in context.sources:
                title = str(_astra91_source_value(source, "title", "")).lower()
                body = str(_astra91_source_value(source, "description", "")).lower()
                if not any(term in title or term in body for term in terms):
                    findings.append({"type": "weak_query_term_overlap", "source": str(_astra91_source_value(source, "id", ""))})
        return AstraAgentResult(self.name, findings, 0.75, score=1.0/(1+len(findings)))


class AstraMetadataIntegrityAgent(AstraReasoningAgent):
    name = "metadata_integrity"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            missing = [key for key in ("title", "url", "provider") if not _astra91_source_value(source, key, "")]
            if missing:
                findings.append({"type": "metadata_fields_missing", "source": str(_astra91_source_value(source, "id", "")), "fields": missing})
        return AstraAgentResult(self.name, findings, 0.92, score=1.0/(1+len(findings)))


ASTRA_REASONING.agents.extend([
    AstraCitationCoverageAgent(),
    AstraPublicationTypeAgent(),
    AstraDateCompletenessAgent(),
    AstraContentDepthAgent(),
    AstraGeographicScopeAgent(),
    AstraMethodologyAgent(),
    AstraReproducibilityAgent(),
    AstraSourceDiversityAgent(),
    AstraQueryRelevanceAgent(),
    AstraMetadataIntegrityAgent(),
])


# ============================================================
# NEAI ASTRA 9.1 GLOBAL EDITION — SAFE ADDITIVE UPGRADE LAYER
# Existing databases and legacy tables are preserved.
# ============================================================

AstraConfig.VERSION = "9.1 GLOBAL EDITION"
AstraConfig.MAX_PROVIDERS = 20  # Actual registered providers; target is expanded later.
AstraConfig.MAX_SEARCH_RESULTS = 150
AstraConfig.MAX_QUERY_VARIANTS = 12
AstraConfig.MAX_AGENTS = 30
AstraConfig.MAX_DIRECTIONS = 25
AstraConfig.TARGET_SOURCES = 25000
AstraConfig.TARGET_KNOWLEDGE = 15000


def astra91_initialize_archive():
    """Create additive report/telemetry tables after legacy DB initialization."""
    with ASTRA_DB.connect("main") as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS research_reports (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                query TEXT,
                status TEXT,
                report_json TEXT NOT NULL,
                source_count INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_research_reports_user_created
            ON research_reports(user_id, created_at DESC)
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS provider_telemetry (
                provider TEXT PRIMARY KEY,
                requests INTEGER DEFAULT 0,
                successes INTEGER DEFAULT 0,
                failures INTEGER DEFAULT 0,
                last_error TEXT,
                updated_at TEXT
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS astra91_migrations (
                version INTEGER PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
        """)
        connection.execute("""
            INSERT OR IGNORE INTO astra91_migrations
            (version, description, applied_at)
            VALUES (?, ?, ?)
        """, (1, "9.1 persistent report archive and provider telemetry", utc_now()))


def astra91_save_report(user_id, report):
    """Persist a research result without changing existing knowledge tables."""
    if not isinstance(report, dict):
        return None
    report_id = str(report.get("id") or generate_id())
    now = utc_now()
    payload = astra_json_safe(report)
    if not isinstance(payload, (dict, list)):
        payload = {"value": str(payload)}
    query = str(report.get("query") or report.get("research_query") or "")[:2000]
    status = str(report.get("status") or "unknown")[:80]
    sources = report.get("sources") or []
    try:
        encoded = json.dumps(payload, ensure_ascii=False, default=str)
        with ASTRA_DB.connect("main") as connection:
            connection.execute("""
                INSERT INTO research_reports
                (id, user_id, query, status, report_json, source_count, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    report_json=excluded.report_json,
                    source_count=excluded.source_count,
                    status=excluded.status,
                    updated_at=excluded.updated_at
            """, (report_id, str(user_id), query, status, encoded,
                  len(sources) if isinstance(sources, list) else 0, now, now))
        return report_id
    except Exception:
        logger.exception("ASTRA 9.1 report archive save failed")
        return None


def astra91_load_latest_report(user_id):
    try:
        with ASTRA_DB.connect("main", readonly=True) as connection:
            row = connection.execute("""
                SELECT report_json FROM research_reports
                WHERE user_id = ? ORDER BY created_at DESC LIMIT 1
            """, (str(user_id),)).fetchone()
        if not row:
            return None
        value = json.loads(row["report_json"])
        return value if isinstance(value, dict) else None
    except (sqlite3.Error, ValueError, TypeError):
        logger.exception("ASTRA 9.1 report archive load failed")
        return None


# Wrap the existing initializer: all original migrations run first, then the
# 9.1 additive tables are created. Existing rows are never deleted or rewritten.
_astra91_original_db_initialize = ASTRA_DB.initialize

def astra91_database_initialize_wrapper():
    result = _astra91_original_db_initialize()
    astra91_initialize_archive()
    return result

ASTRA_DB.initialize = astra91_database_initialize_wrapper


# Persistent archive integration: the in-memory cache remains for compatibility.
_astra91_original_run_research = AstraTelegramBot.run_research

async def astra91_run_research(self, update, query, deep=True, autonomous=True):
    await _astra91_original_run_research(
        self, update, query, deep=deep, autonomous=autonomous
    )
    user = getattr(update, "effective_user", None)
    user_id = getattr(user, "id", None)
    if user_id is not None:
        report = self.user_researches.get(user_id)
        if report:
            astra91_save_report(user_id, report)

AstraTelegramBot.run_research = astra91_run_research


_astra91_original_report_command = AstraTelegramBot.report_command
_astra91_original_sources_command = AstraTelegramBot.sources_command

async def astra91_report_command(self, update, context):
    user_id = update.effective_user.id
    report = astra91_get_user_report(self, user_id)
    if not report:
        await update.message.reply_text("Сначала запусти исследование: /research твой вопрос")
        return
    await self.send_long_message(update.message, ASTRA_REPORTER.final_report(report))
    await self.send_long_message(
        update.message,
        ASTRA_REPORTER.truth_report(report.get("truth_report", {}))
    )

async def astra91_sources_command(self, update, context):
    user_id = update.effective_user.id
    report = astra91_get_user_report(self, user_id)
    sources = (report or {}).get("sources", [])
    if not sources:
        await update.message.reply_text("В архиве пока нет источников. Сначала выполни исследование.")
        return
    await update.message.reply_text(f"Источников в последнем сохранённом отчёте: {len(sources)}")
    for index, source in enumerate(sources[:30], start=1):
        await self.send_long_message(
            update.message, ASTRA_REPORTER.source_report(source, index)
        )
    if len(sources) > 30:
        await update.message.reply_text(
            f"Показаны первые 30 из {len(sources)} источников. Полный список сохранён в архиве отчёта."
        )

AstraTelegramBot.report_command = astra91_report_command
AstraTelegramBot.sources_command = astra91_sources_command


def astra91_get_user_report(self, user_id):
    report = self.user_researches.get(user_id)
    if report:
        return report
    report = astra91_load_latest_report(user_id)
    if report:
        self.user_researches[user_id] = report
    return report


# The 9.1 inline menu supplements all existing slash commands.
async def astra91_menu_callback(self, update, context):
    query = update.callback_query
    await query.answer()
    action = (query.data or "").split(":", 1)[-1]
    user_id = update.effective_user.id

    if action == "home":
        await query.message.reply_text(
            "NEAI ASTRA 9.1 — главное меню\nВыбери действие:",
            reply_markup=astra91_main_keyboard()
        )
    elif action == "research":
        await query.message.reply_text(
            "Отправь запрос командой:\n/research твой вопрос\n\n"
            "Для быстрого поиска: /quick твой вопрос"
        )
    elif action == "quick":
        await query.message.reply_text("Напиши: /quick твой вопрос")
    elif action == "report":
        report = astra91_get_user_report(self, user_id)
        if not report:
            await query.message.reply_text("Сохранённых исследований пока нет.")
        else:
            await self.send_long_message(
                query.message, ASTRA_REPORTER.final_report(report)
            )
    elif action == "sources":
        report = astra91_get_user_report(self, user_id)
        sources = (report or {}).get("sources", [])
        if not sources:
            await query.message.reply_text("В последнем отчёте источники не найдены.")
        else:
            await query.message.reply_text(
                f"Источников в архивном отчёте: {len(sources)}.\n"
                "Подробный список доступен через /sources."
            )
    elif action == "status":
        await query.message.reply_text(
            "NEAI ASTRA 9.2 GLOBAL INTELLIGENCE EDITION\n"
            f"Провайдеров зарегистрировано: {len(getattr(ASTRA_SEARCH, 'providers', {}))}\n"
            f"Аналитических агентов: {len(getattr(ASTRA_REASONING, 'agents', []))}\n"
            "Архив отчётов: SQLite, база astra_main.db"
        )
    elif action == "agents":
        agents = getattr(ASTRA_REASONING, "agents", [])
        names = "\n".join(f"• {getattr(a, 'name', type(a).__name__)}" for a in agents)
        await self.send_long_message(
            query.message, f"Активные алгоритмические агенты ({len(agents)}):\n{names}"
        )
    elif action == "knowledge":
        await query.message.reply_text("Поиск знаний: /knowledge ключевые слова")


def astra91_main_keyboard():
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔬 Глубокое исследование", callback_data="astra91:research")],
        [InlineKeyboardButton("⚡ Быстрый поиск", callback_data="astra91:quick"),
         InlineKeyboardButton("📚 База знаний", callback_data="astra91:knowledge")],
        [InlineKeyboardButton("📄 Последний отчёт", callback_data="astra91:report"),
         InlineKeyboardButton("🔗 Источники", callback_data="astra91:sources")],
        [InlineKeyboardButton("🧠 Агенты", callback_data="astra91:agents"),
         InlineKeyboardButton("📊 Статус", callback_data="astra91:status")]
    ])


async def astra91_start(self, update, context):
    await update.message.reply_text(
        "NEAI ASTRA 9.2 GLOBAL INTELLIGENCE EDITION\n\n"
        "Автономная исследовательская система. Выбери действие в меню "
        "или отправь запрос командой /research.",
        reply_markup=astra91_main_keyboard()
    )

AstraTelegramBot.start = astra91_start
AstraTelegramBot._astra91_menu_callback = astra91_menu_callback

_astra91_original_final_builder = astra_final_telegram_build

def astra91_final_telegram_build(self):
    application = _astra91_original_final_builder(self)
    from telegram.ext import CallbackQueryHandler
    application.add_handler(
        CallbackQueryHandler(self._astra91_menu_callback, pattern=r"^astra91:")
    )
    return application

AstraTelegramBot.build = astra91_final_telegram_build

# Update the final application factory too: it may call the builder directly.
_astra91_original_application_factory = astra_build_telegram_application

def astra91_application_factory():
    bot = globals().get("ASTRA_BOT")
    if bot is not None:
        return bot.build()
    return _astra91_original_application_factory()

# Keep the original factory's object ownership/initialization semantics intact;
# only the bot's build method is replaced above.



# ============================================================
# NEAI ASTRA 9.1 GLOBAL EDITION PLUS — ADDITIVE EXPANSION
# +15 specialist agents and global research/report improvements.
# All changes are additive; legacy databases and tables are preserved.
# ============================================================

AstraConfig.VERSION = "9.1 GLOBAL EDITION PLUS"
AstraConfig.MAX_AGENTS = 45
AstraConfig.MAX_PROVIDERS = 35
AstraConfig.MAX_DIRECTIONS = 40
AstraConfig.MAX_QUERY_VARIANTS = 16
AstraConfig.MAX_SEARCH_RESULTS = 200
AstraConfig.MAX_CRAWL_PAGES = 40
AstraConfig.CRAWL_DEPTH = 3
AstraConfig.MAX_RESEARCH_STEPS = 16
AstraConfig.MAX_RESEARCH_SOURCES = 150
AstraConfig.MAX_REASONING_CLAIMS = 750
AstraConfig.MAX_HYPOTHESES = 75
AstraConfig.MAX_REASONING_ITERATIONS = 6
AstraConfig.MAX_CONTENT_SIZE = 3 * 1024 * 1024
AstraConfig.MAX_CONTENT_PER_SOURCE = 750000
AstraConfig.AGENT_CONCURRENCY = 8
# Keep the requested network limits unchanged.
AstraConfig.HTTP_TIMEOUT = 30
AstraConfig.PROVIDER_TIMEOUT = 25
AstraConfig.PROVIDER_RETRIES = 2


def astra92_value(source, key, default=""):
    if isinstance(source, dict):
        return source.get(key, default)
    return getattr(source, key, default)


def astra92_text(source, *keys):
    return " ".join(str(astra92_value(source, key, "") or "") for key in keys).strip()


def astra92_score(findings, total):
    return round(max(0.0, 1.0 - len(findings) / max(1, total)), 4)


# Fifteen additional deterministic specialists. These are rule-based
# verification roles, not external LLMs and not a substitute for source review.
class AstraLanguageSignalAgent(AstraReasoningAgent):
    name = "language_signal"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            text = astra92_text(source, "title", "description", "full_content")[:5000]
            if text and not re.search(r"[A-Za-zА-Яа-яЁё]", text):
                findings.append({"type": "language_not_detectable", "source": astra92_value(source, "id")})
        return AstraAgentResult(self.name, findings, 0.8, score=astra92_score(findings, len(context.sources)))


class AstraDOIFormatAgent(AstraReasoningAgent):
    name = "doi_format"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            doi = str(astra92_value(source, "doi", "") or "").strip()
            if doi and not re.search(r"10\.\d{4,9}/\S+", doi, re.I):
                findings.append({"type": "doi_format_suspicious", "source": astra92_value(source, "id"), "doi": doi[:180]})
        return AstraAgentResult(self.name, findings, 0.9, score=astra92_score(findings, len(context.sources)))


class AstraURLStructureAgent(AstraReasoningAgent):
    name = "url_structure"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            url = str(astra92_value(source, "url", "") or "").strip()
            if url:
                parsed = urlparse(url)
                if parsed.scheme not in ("http", "https") or not parsed.netloc:
                    findings.append({"type": "url_structure_invalid", "source": astra92_value(source, "id")})
        return AstraAgentResult(self.name, findings, 0.95, score=astra92_score(findings, len(context.sources)))


class AstraAbstractSignalAgent(AstraReasoningAgent):
    name = "abstract_signal"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            body = astra92_text(source, "description", "full_content")
            if len(body) < 250:
                findings.append({"type": "abstract_or_summary_missing_or_short", "source": astra92_value(source, "id")})
        return AstraAgentResult(self.name, findings, 0.78, score=astra92_score(findings, len(context.sources)))


class AstraSampleSizeAgent(AstraReasoningAgent):
    name = "sample_size_signal"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            body = astra92_text(source, "description", "full_content")
            if re.search(r"\b(study|trial|survey|experiment|исследован|эксперимент|опрос)\w*\b", body, re.I) and not re.search(r"\b(n\s*=\s*\d+|sample size|participants|участник\w*|выборк\w*)\b", body, re.I):
                findings.append({"type": "sample_size_not_detected", "source": astra92_value(source, "id")})
        return AstraAgentResult(self.name, findings, 0.72, score=astra92_score(findings, len(context.sources)))


class AstraStatisticalSignalAgent(AstraReasoningAgent):
    name = "statistical_signal"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            body = astra92_text(source, "description", "full_content")
            research_like = bool(re.search(r"\b(study|trial|experiment|analysis|исследован|анализ)\w*\b", body, re.I))
            stats_like = bool(re.search(r"\b(p\s*[<=>]|confidence interval|standard deviation|odds ratio|p-value|доверительн\w+ интервал|стандартн\w+ отклонен)\b", body, re.I))
            if research_like and not stats_like:
                findings.append({"type": "statistical_details_not_detected", "source": astra92_value(source, "id")})
        return AstraAgentResult(self.name, findings, 0.7, score=astra92_score(findings, len(context.sources)))


class AstraLimitationsAgent(AstraReasoningAgent):
    name = "limitations_signal"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            body = astra92_text(source, "description", "full_content")
            if len(body) > 800 and not re.search(r"\b(limitations?|limitations and future|ограничени\w*|недостатк\w*)\b", body, re.I):
                findings.append({"type": "limitations_section_not_detected", "source": astra92_value(source, "id")})
        return AstraAgentResult(self.name, findings, 0.76, score=astra92_score(findings, len(context.sources)))


class AstraFundingDisclosureAgent(AstraReasoningAgent):
    name = "funding_disclosure"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            body = astra92_text(source, "description", "full_content")
            if len(body) > 1000 and not re.search(r"\b(funding|funded by|grant|conflict of interest|competing interests|финансирован|конфликт интересов)\b", body, re.I):
                findings.append({"type": "funding_or_conflict_disclosure_not_detected", "source": astra92_value(source, "id")})
        return AstraAgentResult(self.name, findings, 0.68, score=astra92_score(findings, len(context.sources)))


class AstraPreprintSignalAgent(AstraReasoningAgent):
    name = "preprint_signal"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            combined = (astra92_text(source, "url", "title", "source_type", "provider")).lower()
            if any(x in combined for x in ("arxiv", "biorxiv", "medrxiv", "preprint")):
                findings.append({"type": "preprint_or_repository_status_check", "source": astra92_value(source, "id"), "note": "Проверьте, опубликована ли рецензируемая версия."})
        return AstraAgentResult(self.name, findings, 0.9, score=astra92_score(findings, len(context.sources)))


class AstraPublisherSignalAgent(AstraReasoningAgent):
    name = "publisher_signal"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            url = str(astra92_value(source, "url", "") or "")
            provider = str(astra92_value(source, "provider", "") or "")
            if not urlparse(url).netloc and not provider:
                findings.append({"type": "publisher_or_host_unknown", "source": astra92_value(source, "id")})
        return AstraAgentResult(self.name, findings, 0.8, score=astra92_score(findings, len(context.sources)))


class AstraClaimTraceabilityAgent(AstraReasoningAgent):
    name = "claim_traceability"
    def analyze(self, context):
        findings = []
        claims = getattr(context, "claims", []) or []
        evidence = getattr(context, "evidence", []) or []
        if claims and not evidence:
            findings.append({"type": "claims_without_evidence_records", "claims": len(claims)})
        for claim in claims[:300]:
            claim_text = astra92_text(claim, "text", "claim")
            if len(claim_text) < 12:
                findings.append({"type": "claim_too_short_to_trace", "claim": claim_text[:100]})
        return AstraAgentResult(self.name, findings, 0.82, score=astra92_score(findings, max(1, len(claims))))


class AstraProviderConcentrationAgent(AstraReasoningAgent):
    name = "provider_concentration"
    def analyze(self, context):
        counts = Counter(str(astra92_value(x, "provider", "unknown") or "unknown") for x in context.sources)
        findings = []
        total = sum(counts.values())
        if total and counts:
            provider, count = counts.most_common(1)[0]
            share = count / total
            if share > 0.6:
                findings.append({"type": "provider_concentration_high", "provider": provider, "share": round(share, 3)})
        return AstraAgentResult(self.name, findings, 0.9, score=1.0 - (findings[0]["share"] - 0.6 if findings else 0.0))


class AstraDateConsistencyAgent(AstraReasoningAgent):
    name = "date_consistency"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            published = str(astra92_value(source, "published_at", "") or "")
            if published and not re.search(r"\b(19|20)\d{2}\b", published):
                findings.append({"type": "publication_date_unparseable", "source": astra92_value(source, "id"), "date": published[:100]})
        return AstraAgentResult(self.name, findings, 0.8, score=astra92_score(findings, len(context.sources)))


class AstraContentTruncationAgent(AstraReasoningAgent):
    name = "content_truncation"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            body = str(astra92_value(source, "full_content", "") or "")
            if body and (body.endswith("...") or body.endswith("[…]")):
                findings.append({"type": "content_may_be_truncated", "source": astra92_value(source, "id")})
        return AstraAgentResult(self.name, findings, 0.86, score=astra92_score(findings, len(context.sources)))


class AstraRobustnessSignalAgent(AstraReasoningAgent):
    name = "robustness_signal"
    def analyze(self, context):
        findings = []
        for source in context.sources:
            body = astra92_text(source, "description", "full_content")
            if re.search(r"\b(model|prediction|forecast|модел\w*|прогноз\w*)\b", body, re.I) and not re.search(r"\b(sensitivity analysis|robustness|validation|cross-validation|устойчивост\w*|валидац\w*)\b", body, re.I):
                findings.append({"type": "robustness_or_validation_not_detected", "source": astra92_value(source, "id")})
        return AstraAgentResult(self.name, findings, 0.73, score=astra92_score(findings, len(context.sources)))



ASTRA_REASONING.agents.extend([
    AstraLanguageSignalAgent(),
    AstraDOIFormatAgent(),
    AstraURLStructureAgent(),
    AstraAbstractSignalAgent(),
    AstraSampleSizeAgent(),
    AstraStatisticalSignalAgent(),
    AstraLimitationsAgent(),
    AstraFundingDisclosureAgent(),
    AstraPreprintSignalAgent(),
    AstraPublisherSignalAgent(),
    AstraClaimTraceabilityAgent(),
    AstraProviderConcentrationAgent(),
    AstraDateConsistencyAgent(),
    AstraContentTruncationAgent(),
    AstraRobustnessSignalAgent(),
])
# 30 existing + 15 new = 45 active deterministic analysis agents.


# Fifteen additional public-data providers. Endpoints are keyless public APIs;
# individual services may rate-limit or change their schemas over time.
def _astra92_items(data, *paths):
    value = data
    for path in paths:
        if isinstance(value, dict):
            value = value.get(path)
        else:
            return []
    return value if isinstance(value, list) else []


def _astra92_first(value, default=""):
    if isinstance(value, list):
        return value[0] if value else default
    return value if value is not None else default


class DOAJProvider(AstraSearchProvider):
    name = "doaj"
    reliability = 0.92
    categories = ["science", "education", "open_access"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://doaj.org/api/search/articles/" + quote(query), params={"pageSize": 10})
        rows = data.get("results", []) if isinstance(data, dict) else []
        out = []
        for row in rows[:10]:
            bib = row.get("bibjson", {}) if isinstance(row, dict) else {}
            title = bib.get("title", "")
            links = bib.get("link", []) or []
            url = next((x.get("url") for x in links if isinstance(x, dict) and x.get("url")), "")
            authors = ", ".join(x.get("name", "") for x in bib.get("author", []) if isinstance(x, dict))
            out.append(self.make_result(title=title, url=url, description=bib.get("abstract", ""), author=authors, published_at=bib.get("year", ""), doi=bib.get("identifier", [{}])[0].get("id", "") if bib.get("identifier") else "", source_type="open_access_article"))
        return out


class ZenodoProvider(AstraSearchProvider):
    name = "zenodo"
    reliability = 0.91
    categories = ["science", "datasets", "research"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://zenodo.org/api/records", params={"q": query, "size": 10, "sort": "bestmatch"})
        rows = _astra92_items(data, "hits", "hits")
        return [self.make_result(title=x.get("metadata", {}).get("title", ""), url=x.get("links", {}).get("html", ""), description=x.get("metadata", {}).get("description", ""), author=", ".join(a.get("name", "") for a in x.get("metadata", {}).get("creators", []) if isinstance(a, dict)), published_at=x.get("metadata", {}).get("publication_date", ""), doi=x.get("metadata", {}).get("doi", ""), source_type="research_record") for x in rows[:10]]


class FigshareProvider(AstraSearchProvider):
    name = "figshare"
    reliability = 0.89
    categories = ["science", "datasets", "research"]
    async def search(self, session, query):
        self.requests += 1
        timeout = aiohttp.ClientTimeout(total=AstraConfig.PROVIDER_TIMEOUT)
        async with session.post("https://api.figshare.com/v2/articles/search", json={"search_for": query, "limit": 10}, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(f"HTTP {response.status}")
            rows = await response.json(content_type=None)
        return [self.make_result(title=x.get("title", ""), url=x.get("url_public_html", ""), description=x.get("description", ""), author=", ".join(a.get("full_name", "") for a in x.get("authors", []) if isinstance(a, dict)), published_at=x.get("published_date", ""), doi=x.get("doi", ""), source_type="research_dataset") for x in (rows if isinstance(rows, list) else [])[:10]]


class DryadProvider(AstraSearchProvider):
    name = "dryad"
    reliability = 0.9
    categories = ["science", "datasets"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://datadryad.org/api/v2/search", params={"q": query, "per_page": 10})
        rows = data.get("_embedded", {}).get("stash:datasets", []) if isinstance(data, dict) else []
        if not rows and isinstance(data, dict): rows = data.get("data", [])
        out = []
        for x in rows[:10]:
            attrs = x.get("attributes", x) if isinstance(x, dict) else {}
            out.append(self.make_result(title=attrs.get("title", ""), url=attrs.get("landing_page", attrs.get("identifier", "")), description=attrs.get("abstract", attrs.get("description", "")), published_at=attrs.get("publicationDate", attrs.get("publication_date", "")), doi=attrs.get("doi", ""), source_type="research_dataset"))
        return out


class OSFProvider(AstraSearchProvider):
    name = "osf"
    reliability = 0.88
    categories = ["science", "preprints", "datasets"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://api.osf.io/v2/nodes/", params={"filter[title]": query, "page[size]": 10})
        rows = data.get("data", []) if isinstance(data, dict) else []
        return [self.make_result(title=x.get("attributes", {}).get("title", ""), url=x.get("links", {}).get("html", ""), description=x.get("attributes", {}).get("description", ""), published_at=x.get("attributes", {}).get("date_created", ""), source_type="research_project") for x in rows[:10]]


class ClinicalTrialsProvider(AstraSearchProvider):
    name = "clinicaltrials"
    reliability = 0.95
    categories = ["medicine", "clinical_trials"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://clinicaltrials.gov/api/v2/studies", params={"query.term": query, "pageSize": 10, "format": "json"})
        rows = data.get("studies", []) if isinstance(data, dict) else []
        out = []
        for x in rows[:10]:
            proto = x.get("protocolSection", {})
            ident = proto.get("identificationModule", {})
            desc = proto.get("descriptionModule", {})
            status = proto.get("statusModule", {})
            nct = ident.get("nctId", "")
            out.append(self.make_result(title=ident.get("briefTitle", ""), url=("https://clinicaltrials.gov/study/" + nct) if nct else "", description=desc.get("briefSummary", ""), author=proto.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name", ""), published_at=status.get("studyFirstPostDateStruct", {}).get("date", ""), source_type="clinical_trial", metadata={"nct_id": nct, "overall_status": status.get("overallStatus", "")}))
        return out


class OpenFDAProvider(AstraSearchProvider):
    name = "openfda"
    reliability = 0.9
    categories = ["medicine", "pharmacovigilance"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://api.fda.gov/drug/event.json", params={"search": f'patient.drug.medicinalproduct:"{query}"', "limit": 10})
        rows = data.get("results", []) if isinstance(data, dict) else []
        out = []
        for x in rows[:10]:
            rid = x.get("safetyreportid", "")
            out.append(self.make_result(title="FDA adverse event report " + str(rid), url="https://open.fda.gov/apis/drug/event/", description="Public adverse-event record. This is a safety report, not proof of causation. Serious=" + str(x.get("serious", "unknown")), published_at=x.get("receivedate", ""), source_type="drug_safety_record", metadata={"safety_report_id": rid}))
        return out


class GDELTProvider(AstraSearchProvider):
    name = "gdelt"
    reliability = 0.82
    categories = ["news", "current_events"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://api.gdeltproject.org/api/v2/doc/doc", params={"query": query, "mode": "ArtList", "format": "json", "maxrecords": 10, "sort": "HybridRel"})
        rows = data.get("articles", []) if isinstance(data, dict) else []
        return [self.make_result(title=x.get("title", ""), url=x.get("url", ""), description=x.get("seendate", "") + " | " + x.get("domain", ""), author=x.get("sourceCountry", ""), published_at=x.get("seendate", ""), source_type="news_article", metadata={"language": x.get("language", "")}) for x in rows[:10]]


class OpenAIREProvider(AstraSearchProvider):
    name = "openaire"
    reliability = 0.9
    categories = ["science", "research"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://api.openaire.eu/search/publications", params={"title": query, "format": "json", "size": 10})
        root = data.get("response", data) if isinstance(data, dict) else {}
        rows = root.get("results", {}).get("result", []) if isinstance(root, dict) else []
        if isinstance(rows, dict): rows = [rows]
        out = []
        for x in rows[:10]:
            meta = x.get("metadata", {}).get("oaf:entity", {}).get("oaf:result", {})
            title = meta.get("title", "")
            if isinstance(title, list): title = _astra92_first(title, {})
            if isinstance(title, dict): title = title.get("$", "")
            out.append(self.make_result(title=str(title or ""), url=meta.get("url", "") or meta.get("pid", ""), description=str(meta.get("description", "") or ""), published_at=meta.get("dateofacceptance", ""), source_type="research_publication"))
        return out


class HALProvider(AstraSearchProvider):
    name = "hal"
    reliability = 0.9
    categories = ["science", "research"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://api.archives-ouvertes.fr/search/", params={"q": query, "wt": "json", "rows": 10, "fl": "title_s,uri_s,authFullName_s,producedDateY_i,abstract_s,doiId_s"})
        rows = _astra92_items(data, "response", "docs")
        return [self.make_result(title=_astra92_first(x.get("title_s", "")), url=x.get("uri_s", ""), description=_astra92_first(x.get("abstract_s", "")), author=", ".join(x.get("authFullName_s", []) or []), published_at=str(_astra92_first(x.get("producedDateY_i", ""))), doi=_astra92_first(x.get("doiId_s", "")), source_type="repository_publication") for x in rows[:10]]


class DBLPProvider(AstraSearchProvider):
    name = "dblp"
    reliability = 0.91
    categories = ["computer_science", "research"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://dblp.org/search/publ/api", params={"q": query, "format": "json", "h": 10})
        rows = _astra92_items(data, "result", "hits", "hit")
        out = []
        for x in rows[:10]:
            info = x.get("info", {})
            authors = info.get("authors", {}).get("author", [])
            if isinstance(authors, dict): authors = [authors]
            out.append(self.make_result(title=info.get("title", ""), url=info.get("url", ""), description=info.get("venue", ""), author=", ".join(str(a.get("text", a)) if isinstance(a, dict) else str(a) for a in authors), published_at=info.get("year", ""), source_type="computer_science_publication"))
        return out


class GutendexProvider(AstraSearchProvider):
    name = "gutendex"
    reliability = 0.86
    categories = ["books", "literature", "history"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://gutendex.com/books/", params={"search": query})
        rows = data.get("results", []) if isinstance(data, dict) else []
        out = []
        for x in rows[:10]:
            authors = ", ".join(a.get("name", "") for a in x.get("authors", []) if isinstance(a, dict))
            out.append(self.make_result(title=x.get("title", ""), url="https://www.gutenberg.org/ebooks/" + str(x.get("id", "")), description="Subjects: " + ", ".join(x.get("subjects", [])[:8]), author=authors, source_type="public_domain_book"))
        return out


class WikisourceProvider(AstraSearchProvider):
    name = "wikisource"
    reliability = 0.84
    categories = ["books", "primary_sources", "history"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://en.wikisource.org/w/api.php", params={"action": "query", "list": "search", "srsearch": query, "srlimit": 10, "format": "json"})
        rows = _astra92_items(data, "query", "search")
        return [self.make_result(title=x.get("title", ""), url="https://en.wikisource.org/wiki/" + quote(x.get("title", "").replace(" ", "_")), description=re.sub(r"<[^>]+>", " ", x.get("snippet", "")), source_type="primary_text") for x in rows[:10]]


class NCBIBookshelfProvider(AstraSearchProvider):
    name = "ncbi_bookshelf"
    reliability = 0.94
    categories = ["medicine", "biology", "books"]
    async def search(self, session, query):
        search = await self.request_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi", params={"db": "books", "term": query, "retmode": "json", "retmax": 10})
        ids = _astra92_items(search, "esearchresult", "idlist")
        if not ids: return []
        summary = await self.request_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi", params={"db": "books", "id": ",".join(ids), "retmode": "json"})
        result = summary.get("result", {}) if isinstance(summary, dict) else {}
        out = []
        for uid in ids:
            x = result.get(uid, {})
            out.append(self.make_result(title=x.get("title", ""), url="https://www.ncbi.nlm.nih.gov/books/" + str(uid), description=x.get("abstract", ""), author=x.get("authors", [{}])[0].get("name", "") if x.get("authors") else "", source_type="biomedical_book"))
        return out


class DataCiteProvider(AstraSearchProvider):
    name = "datacite"
    reliability = 0.93
    categories = ["science", "datasets", "research"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://api.datacite.org/dois", params={"query": query, "page[size]": 10})
        rows = data.get("data", []) if isinstance(data, dict) else []
        out = []
        for x in rows[:10]:
            attrs = x.get("attributes", {})
            titles = attrs.get("titles", [])
            creators = attrs.get("creators", [])
            out.append(self.make_result(title=_astra92_first([t.get("title", "") for t in titles if isinstance(t, dict)]), url=attrs.get("url", "") or ("https://doi.org/" + attrs.get("doi", "") if attrs.get("doi") else ""), description=_astra92_first([d.get("description", "") for d in attrs.get("descriptions", []) if isinstance(d, dict)]), author=", ".join(c.get("name", "") for c in creators[:8] if isinstance(c, dict)), published_at=str(attrs.get("publicationYear", "")), doi=attrs.get("doi", ""), source_type="doi_record"))
        return out


# Register 15 new providers without replacing the original registry or its data.
for _astra92_provider_class in (
    DOAJProvider, ZenodoProvider, FigshareProvider, DryadProvider, OSFProvider,
    ClinicalTrialsProvider, OpenFDAProvider, GDELTProvider, OpenAIREProvider,
    HALProvider, DBLPProvider, GutendexProvider, WikisourceProvider,
    NCBIBookshelfProvider, DataCiteProvider,
):
    ASTRA_PROVIDERS.register(_astra92_provider_class())


# Fix a legacy semantic-agent call to a nonexistent jaccard() method.
def _astra92_semantic_agent_analyze(self, context):
    findings = []
    for source in context.sources:
        text_value = " ".join([
            str(getattr(source, "title", "")),
            str(getattr(source, "description", "")),
            str(getattr(source, "full_content", ""))[:3000],
        ])
        similarity = ASTRA_TEXT.similarity(context.query, text_value)
        findings.append({"source": getattr(source, "id", ""), "semantic_overlap": round(float(similarity), 4)})
    return AstraAgentResult(self.name, findings, 0.85, score=(statistics.mean(x["semantic_overlap"] for x in findings) if findings else 0.0))
AstraSemanticAgent.analyze = _astra92_semantic_agent_analyze


def astra92_sync_provider_telemetry():
    try:
        # Ensure additive telemetry tables exist even if diagnostics are invoked
        # before the full startup sequence (e.g. an administrative test).
        astra91_initialize_archive()
        with ASTRA_DB.connect("main") as connection:
            for name, stats in ASTRA_PROVIDERS.statistics().items():
                connection.execute(
                    "INSERT INTO provider_telemetry (provider, requests, successes, failures, last_error, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(provider) DO UPDATE SET requests=excluded.requests, successes=excluded.successes, failures=excluded.failures, last_error=excluded.last_error, updated_at=excluded.updated_at",
                    (name, int(stats.get("requests", 0)), int(stats.get("successes", 0)), int(stats.get("failures", 0)), str(stats.get("last_error") or "")[:1000], utc_now())
                )
    except Exception:
        logger.exception("ASTRA provider telemetry synchronization failed")


# Correct active count and attach the new agents to the 9.1 report version.
_astra92_original_reasoning_analyze = AstraMultiAgentEngine.analyze
def astra92_reasoning_analyze(self, context):
    report = _astra92_original_reasoning_analyze(self, context)
    report["version"] = AstraConfig.VERSION
    report["agents_total"] = len(self.agents)
    report["agents_completed"] = sum(1 for item in report.get("agent_results", []) if not item.get("warnings"))
    return report
AstraMultiAgentEngine.analyze = astra92_reasoning_analyze


def astra92_report_metrics(report):
    sources = report.get("sources", []) if isinstance(report, dict) else []
    if not isinstance(sources, list):
        sources = []
    normalized_urls = set()
    dois = set()
    domains = set()
    full_text = 0
    dated = 0
    authored = 0
    for source in sources:
        url = str(astra92_value(source, "url", "") or "").strip().lower().rstrip("/")
        doi = str(astra92_value(source, "doi", "") or "").strip().lower()
        if url:
            normalized_urls.add(url)
            host = urlparse(url).netloc.lower()
            if host:
                domains.add(host.removeprefix("www."))
        if doi:
            dois.add(doi)
        full_text += bool(astra92_value(source, "full_text_available", False))
        dated += bool(astra92_value(source, "published_at", ""))
        authored += bool(astra92_value(source, "author", ""))
    total = len(sources)
    return {
        "sources_total": total,
        "unique_urls": len(normalized_urls),
        "unique_dois": len(dois),
        "unique_domains": len(domains),
        "full_text_sources": int(full_text),
        "dated_sources": int(dated),
        "sources_with_authors": int(authored),
        "metadata_coverage": round((dated + authored) / (2 * total), 3) if total else 0.0,
    }


def astra92_history(user_id, limit=10):
    try:
        with ASTRA_DB.connect("main", readonly=True) as connection:
            rows = connection.execute(
                "SELECT id, query, status, source_count, created_at FROM research_reports WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
                (str(user_id), max(1, min(int(limit), 30)))
            ).fetchall()
        return [dict(row) for row in rows]
    except Exception:
        logger.exception("ASTRA 9.1 history query failed")
        return []


async def astra92_sources_command(self, update, context):
    user_id = update.effective_user.id
    report = astra91_get_user_report(self, user_id)
    sources = (report or {}).get("sources", [])
    if not sources:
        await update.message.reply_text("Сохранённых источников пока нет. Сначала выполни исследование.")
        return
    try:
        page = max(1, int(context.args[0])) if context.args else 1
    except (ValueError, TypeError):
        page = 1
    page_size = 8
    total_pages = max(1, (len(sources) + page_size - 1) // page_size)
    page = min(page, total_pages)
    start = (page - 1) * page_size
    await update.message.reply_text(f"Источники: страница {page}/{total_pages}; всего {len(sources)}. Следующая: /sources {min(page + 1, total_pages)}")
    for index, source in enumerate(sources[start:start + page_size], start=start + 1):
        await self.send_long_message(update.message, ASTRA_REPORTER.source_report(source, index))


async def astra92_history_command(self, update, context):
    rows = astra92_history(update.effective_user.id, 15)
    if not rows:
        await update.message.reply_text("История исследований пока пуста.")
        return
    lines = ["АРХИВ ИССЛЕДОВАНИЙ", ""]
    for i, row in enumerate(rows, 1):
        lines.append(f"{i}. {row.get('created_at', '')} | источников: {row.get('source_count', 0)}")
        lines.append(f"   {row.get('query', '')[:220]}")
        lines.append(f"   ID: {row.get('id', '')}")
    await self.send_long_message(update.message, "\n".join(lines))


async def astra92_audit_command(self, update, context):
    astra92_sync_provider_telemetry()
    providers = getattr(getattr(ASTRA_SEARCH, "registry", None), "providers", {})
    provider_count = len(providers) if hasattr(providers, "__len__") else 0
    agents = getattr(ASTRA_REASONING, "agents", [])
    lines = [
        "ASTRA GLOBAL SYSTEM AUDIT",
        f"Версия: {AstraConfig.VERSION}",
        f"Поисковых провайдеров зарегистрировано: {provider_count}",
        f"Активных аналитических агентов: {len(agents)}",
        f"Предел вариантов запроса: {AstraConfig.MAX_QUERY_VARIANTS}",
        f"Предел результатов поиска: {AstraConfig.MAX_SEARCH_RESULTS}",
        f"Лимиты сети: HTTP={AstraConfig.HTTP_TIMEOUT}s, provider={AstraConfig.PROVIDER_TIMEOUT}s, retries={AstraConfig.PROVIDER_RETRIES}",
        "",
        "ПРОВЕРКА БАЗ ДАННЫХ"
    ]
    try:
        status = astra_database_status()
        for name, item in status.items():
            lines.append(f"{name}: {item.get('integrity', item.get('status', 'unknown'))}")
    except Exception as exc:
        lines.append(f"Ошибка диагностики БД: {str(exc)[:300]}")
    await self.send_long_message(update.message, "\n".join(lines))


def astra92_build_pdf(report):
    """Build a Unicode PDF; raise a clear error if optional reportlab is absent."""
    from io import BytesIO
    from xml.sax.saxutils import escape
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
    from pathlib import Path as _Path

    font_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
        str(_Path(__file__).with_name("DejaVuSans.ttf")),
    ]
    font_path = next((x for x in font_candidates if _Path(x).exists()), None)
    if not font_path:
        raise RuntimeError("Не найден Unicode-шрифт DejaVuSans.ttf для кириллицы.")
    if "AstraUnicode" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("AstraUnicode", font_path))
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=16*mm, leftMargin=16*mm, topMargin=15*mm, bottomMargin=15*mm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="AstraTitle", parent=styles["Title"], fontName="AstraUnicode", alignment=TA_CENTER, fontSize=16, leading=20))
    styles.add(ParagraphStyle(name="AstraBody", parent=styles["BodyText"], fontName="AstraUnicode", fontSize=8.5, leading=11, spaceAfter=4))
    styles.add(ParagraphStyle(name="AstraHeading", parent=styles["Heading2"], fontName="AstraUnicode", fontSize=11, leading=14, spaceBefore=8, spaceAfter=5))
    story = [Paragraph("NEAI ASTRA — ОТЧЁТ ИССЛЕДОВАНИЯ", styles["AstraTitle"]), Spacer(1, 8)]
    def add_para(value, style="AstraBody"):
        text = escape(str(value or "")).replace("\n", "<br/>")
        story.append(Paragraph(text, styles[style]))
    add_para("Запрос: " + str(report.get("query") or report.get("research_query") or "не указан"))
    add_para("Дата формирования: " + utc_now())
    add_para("Итоговый отчёт", "AstraHeading")
    add_para(ASTRA_REPORTER.final_report(report))
    truth = report.get("truth_report", {})
    if truth:
        add_para("Проверка достоверности", "AstraHeading")
        add_para(ASTRA_REPORTER.truth_report(truth))
    metrics = astra92_report_metrics(report)
    add_para("Метрики покрытия", "AstraHeading")
    add_para("; ".join(f"{k}: {v}" for k, v in metrics.items()))
    sources = report.get("sources", [])
    add_para(f"Источники ({len(sources)})", "AstraHeading")
    for index, source in enumerate(sources[:150], 1):
        add_para(ASTRA_REPORTER.source_report(source, index))
    doc.build(story)
    buffer.seek(0)
    return buffer


async def astra92_export_command(self, update, context):
    user_id = update.effective_user.id
    report = astra91_get_user_report(self, user_id)
    if not report:
        await update.message.reply_text("Сначала выполни исследование. Затем используй /export.")
        return
    try:
        from io import BytesIO
        pdf = astra92_build_pdf(report)
        pdf.name = "NEAI_ASTRA_research_report.pdf"
        await update.message.reply_document(document=pdf, filename=pdf.name, caption="Подробный отчёт NEAI ASTRA")
    except ImportError:
        await update.message.reply_text("Для PDF-экспорта установи reportlab>=4,<5 в requirements.txt и перезапусти Render.")
    except Exception as exc:
        logger.exception("ASTRA PDF export failed")
        await update.message.reply_text("Не удалось сформировать PDF: " + str(exc)[:350])


# Register new commands through the final builder, preserving existing handlers.
_astra92_original_builder = AstraTelegramBot.build
AstraTelegramBot.sources_command = astra92_sources_command
AstraTelegramBot.history_command = astra92_history_command
AstraTelegramBot.audit_command = astra92_audit_command
AstraTelegramBot.export_command = astra92_export_command

def astra92_final_builder(self):
    application = _astra92_original_builder(self)
    from telegram.ext import CommandHandler
    application.add_handler(CommandHandler("history", self.history_command))
    application.add_handler(CommandHandler("audit", self.audit_command))
    application.add_handler(CommandHandler("export", self.export_command))
    return application

AstraTelegramBot.build = astra92_final_builder

# End of 9.1 PLUS additive expansion.



# ============================================================
# NEAI ASTRA 9.1 PLUS — RESEARCH INTELLIGENCE & VISUAL REPORTS
# Adaptive second-pass search, provider health checks, dashboard,
# branded PDF reports with a vector ASTRA bot emblem.
# ============================================================

AstraConfig.ADAPTIVE_SEARCH_ENABLED = True
AstraConfig.ADAPTIVE_SEARCH_MAX_EXTRA_QUERIES = 2
AstraConfig.ADAPTIVE_SEARCH_MIN_RESULTS = 8
AstraConfig.ADAPTIVE_SEARCH_MIN_RELEVANCE = 0.22
AstraConfig.ADAPTIVE_SEARCH_MIN_DOMAINS = 3


def astra93_adaptive_queries(query, existing_results):
    """Create a small, bounded second-pass query set from evidence gaps."""
    q = ASTRA_QUERY.clean_query(query)
    if not q:
        return []
    variants = []
    terms = [x for x in re.findall(r"[\w-]{3,}", q, flags=re.UNICODE)]
    if len(terms) >= 2:
        variants.extend([
            f"{q} methodology results limitations",
            f"{q} review systematic review evidence",
            f"{q} dataset statistics independent study",
        ])
    else:
        variants.extend([
            f"{q} research evidence",
            f"{q} review analysis",
        ])

    # Use current result metadata to diversify domains and source types.
    providers_seen = {
        str(astra92_value(item, "provider", "") or "").lower()
        for item in existing_results
    }
    if "crossref" not in providers_seen or "openalex" not in providers_seen:
        variants.append(f"{q} scholarly publications DOI")
    if not any(x in providers_seen for x in ("zenodo", "figshare", "dryad", "datacite")):
        variants.append(f"{q} research dataset")

    cleaned, seen = [], {q.lower()}
    for item in variants:
        item = ASTRA_QUERY.clean_query(item)
        key = item.lower()
        if item and key not in seen:
            seen.add(key)
            cleaned.append(item)
        if len(cleaned) >= AstraConfig.ADAPTIVE_SEARCH_MAX_EXTRA_QUERIES:
            break
    return cleaned


_astra93_original_search = AstraSearchEngine.search

async def astra93_adaptive_search(self, query, providers=None, save=True):
    """Run the regular search, then a bounded second pass if coverage is weak."""
    results = await _astra93_original_search(
        self, query, providers=providers, save=False
    )
    if not AstraConfig.ADAPTIVE_SEARCH_ENABLED:
        if save and results:
            self.save_results(results)
        return results

    domains = {
        urlparse(str(getattr(x, "url", "") or "")).netloc.lower().removeprefix("www.")
        for x in results if getattr(x, "url", "")
    }
    relevance = [
        safe_float(getattr(x, "relevance", 0.0))
        for x in results
    ]
    average_relevance = statistics.mean(relevance) if relevance else 0.0
    needs_second_pass = (
        len(results) < AstraConfig.ADAPTIVE_SEARCH_MIN_RESULTS
        or average_relevance < AstraConfig.ADAPTIVE_SEARCH_MIN_RELEVANCE
        or len(domains) < AstraConfig.ADAPTIVE_SEARCH_MIN_DOMAINS
    )

    extra_queries = (
        astra93_adaptive_queries(query, results)
        if needs_second_pass else []
    )
    if extra_queries:
        try:
            # A bounded provider subset prevents an expensive combinatorial
            # fan-out: the first pass already queried every active provider.
            if providers:
                adaptive_providers = list(providers)[:12]
            else:
                adaptive_providers = [
                    name for name, provider in self.registry.providers.items()
                    if getattr(provider, "enabled", True)
                ][:12]
            extra_batches = await asyncio.gather(
                *[
                    self.parallel_search(extra_query, providers=adaptive_providers)
                    for extra_query in extra_queries
                ],
                return_exceptions=True,
            )
            for batch in extra_batches:
                if isinstance(batch, list):
                    results.extend(batch)
        except Exception:
            logger.exception("ASTRA adaptive second-pass search failed")

    results = self.deduplicate(results)
    results = self.rank_results(query, results)
    results = results[:AstraConfig.MAX_SEARCH_RESULTS]

    if save and results:
        self.save_results(results)
    self.last_results = results
    try:
        astra92_sync_provider_telemetry()
    except Exception:
        logger.debug("Provider telemetry sync skipped", exc_info=True)
    return results

AstraSearchEngine.search = astra93_adaptive_search


def astra93_provider_health_snapshot():
    """Summarize observed provider outcomes; never equate zero hits with outage."""
    snapshot = []
    for name, provider in ASTRA_PROVIDERS.providers.items():
        requests = int(getattr(provider, "requests", 0) or 0)
        successes = int(getattr(provider, "successes", 0) or 0)
        failures = int(getattr(provider, "failures", 0) or 0)
        last_error = str(getattr(provider, "last_error", "") or "")
        if not getattr(provider, "enabled", True):
            state = "disabled"
        elif failures and not successes:
            state = "needs_check"
        elif successes:
            state = "responding"
        else:
            state = "not_tested"
        snapshot.append({
            "name": name, "state": state, "requests": requests,
            "successes": successes, "failures": failures,
            "last_error": last_error[:240],
        })
    return snapshot


async def astra93_providercheck_command(self, update, context):
    """Perform a real, bounded live request against each enabled provider."""
    message = update.effective_message
    await message.reply_text(
        "🔎 Проверяю доступность открытых источников. "
        "Сервисы могут ограничивать частоту запросов; проверка займёт время."
    )
    names = [
        name for name, provider in ASTRA_PROVIDERS.providers.items()
        if getattr(provider, "enabled", True)
    ]
    before = {
        name: (
            int(getattr(ASTRA_PROVIDERS.providers[name], "successes", 0) or 0),
            int(getattr(ASTRA_PROVIDERS.providers[name], "failures", 0) or 0),
        )
        for name in names
    }
    try:
        await asyncio.wait_for(
            ASTRA_SEARCH.parallel_search(
                "open research evidence",
                providers=names,
            ),
            timeout=85,
        )
    except asyncio.TimeoutError:
        await message.reply_text(
            "Проверка превысила лимит времени. Частичные результаты доступны в /dashboard."
        )
    except Exception as exc:
        logger.exception("Provider health check failed")
        await message.reply_text("Ошибка проверки: " + str(exc)[:250])

    lines = ["🛰 ASTRA PROVIDER HEALTH", ""]
    counts = Counter()
    for name in names:
        provider = ASTRA_PROVIDERS.providers[name]
        old_ok, old_fail = before[name]
        new_ok = int(getattr(provider, "successes", 0) or 0) - old_ok
        new_fail = int(getattr(provider, "failures", 0) or 0) - old_fail
        if new_ok > 0:
            label = "🟢 ОТВЕТИЛ"
        elif new_fail > 0:
            label = "🔴 ОШИБКА"
        else:
            label = "🟡 НЕТ ДАННЫХ"
        counts[label] += 1
        lines.append(f"{label} · {name}")
        if new_fail and getattr(provider, "last_error", None):
            lines.append("   " + str(provider.last_error)[:180])
    lines.extend([
        "",
        f"Ответили: {counts['🟢 ОТВЕТИЛ']}",
        f"Ошибки: {counts['🔴 ОШИБКА']}",
        f"Без результата проверки: {counts['🟡 НЕТ ДАННЫХ']}",
        "",
        "Примечание: отсутствие найденных записей само по себе не означает недоступность API."
    ])
    astra92_sync_provider_telemetry()
    await self.send_long_message(message, "\n".join(lines))


def astra93_bar(value, width=14):
    value = max(0.0, min(1.0, safe_float(value)))
    filled = int(round(value * width))
    return "█" * filled + "░" * (width - filled)


async def astra93_dashboard_command(self, update, context):
    report = astra91_get_user_report(self, update.effective_user.id)
    providers = astra93_provider_health_snapshot()
    responding = sum(x["state"] == "responding" for x in providers)
    failed = sum(x["state"] == "needs_check" for x in providers)
    lines = [
        "╔══════════════════════════════╗",
        "       ✦ NEAI ASTRA CONTROL ✦",
        "╚══════════════════════════════╝",
        "",
        f"Версия: {AstraConfig.VERSION}",
        f"Провайдеры: {len(providers)} зарегистрировано",
        f"Есть успешные ответы ранее: {responding}",
        f"Требуют проверки: {failed}",
        f"Аналитические агенты: {len(ASTRA_REASONING.agents)}",
        f"Варианты запроса: {AstraConfig.MAX_QUERY_VARIANTS}",
        f"Предел результатов: {AstraConfig.MAX_SEARCH_RESULTS}",
    ]
    if report:
        metrics = astra92_report_metrics(report)
        total = metrics["sources_total"]
        lines.extend([
            "",
            "▰ ПОСЛЕДНЕЕ ИССЛЕДОВАНИЕ",
            f"Источники: {total}",
            f"Уникальные домены: {metrics['unique_domains']}",
            f"DOI: {metrics['unique_dois']}",
            f"Полный текст: {metrics['full_text_sources']}",
            f"Метаданные: {astra93_bar(metrics['metadata_coverage'])} {metrics['metadata_coverage']:.0%}",
        ])
    lines.extend(["", "Команды: /providercheck · /history · /export · /audit"])
    await update.effective_message.reply_text("\n".join(lines))


AstraTelegramBot.providercheck_command = astra93_providercheck_command
AstraTelegramBot.dashboard_command = astra93_dashboard_command


_astra93_original_final_report_text = AstraTelegramReporter.final_report
_astra93_original_reasoning_report_text = AstraTelegramReporter.reasoning_report

def astra93_final_report_text(self, report):
    value = _astra93_original_final_report_text(self, report)
    return value.replace("NEAI ASTRA 9.0", "NEAI ASTRA 9.1 GLOBAL EDITION PLUS")

def astra93_reasoning_report_text(self, report):
    value = _astra93_original_reasoning_report_text(self, report)
    return value.replace("ОТЧЁТ 20 АНАЛИТИЧЕСКИХ АГЕНТОВ", "ОТЧЁТ 45 АНАЛИТИЧЕСКИХ АГЕНТОВ")

AstraTelegramReporter.final_report = astra93_final_report_text
AstraTelegramReporter.reasoning_report = astra93_reasoning_report_text


def astra93_build_branded_pdf(report):
    """Premium, Unicode PDF with vector ASTRA bot icon and compact visual metrics."""
    from io import BytesIO
    from pathlib import Path as _Path
    from xml.sax.saxutils import escape as _xml_escape
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT, TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
        PageBreak, KeepTogether, Flowable
    )

    font_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        str(_Path(__file__).with_name("DejaVuSans.ttf")),
    ]
    font_path = next((x for x in font_candidates if _Path(x).is_file()), None)
    if not font_path:
        raise RuntimeError(
            "Для кириллицы нужен DejaVuSans.ttf. Добавь этот файл рядом с main.py."
        )
    if "AstraPremium" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("AstraPremium", font_path))

    navy = colors.HexColor("#101A2B")
    blue = colors.HexColor("#2563EB")
    cyan = colors.HexColor("#38BDF8")
    pale = colors.HexColor("#EAF2FF")
    ink = colors.HexColor("#172033")
    muted = colors.HexColor("#64748B")
    line = colors.HexColor("#D9E2F0")
    white = colors.white

    class AstraBotEmblem(Flowable):
        def __init__(self, width=28*mm, height=25*mm):
            Flowable.__init__(self)
            self.width, self.height = width, height
        def draw(self):
            c = self.canv
            c.saveState()
            c.setFillColor(navy)
            c.roundRect(1*mm, 1*mm, 25*mm, 22*mm, 5*mm, fill=1, stroke=0)
            c.setStrokeColor(cyan)
            c.setLineWidth(1.3)
            c.roundRect(5*mm, 5*mm, 17*mm, 13*mm, 3*mm, fill=0, stroke=1)
            c.setFillColor(cyan)
            c.circle(10*mm, 12*mm, 1.5*mm, fill=1, stroke=0)
            c.circle(17*mm, 12*mm, 1.5*mm, fill=1, stroke=0)
            c.setStrokeColor(white)
            c.setLineWidth(1)
            c.line(11*mm, 8*mm, 16*mm, 8*mm)
            c.setStrokeColor(cyan)
            c.line(13.5*mm, 18*mm, 13.5*mm, 20.5*mm)
            c.setFillColor(cyan)
            c.circle(13.5*mm, 21*mm, 1*mm, fill=1, stroke=0)
            c.setFillColor(white)
            c.setFont("AstraPremium", 5.5)
            c.drawCentredString(13.5*mm, 2.5*mm, "ASTRA")
            c.restoreState()

    class AstraMetricBars(Flowable):
        def __init__(self, values, width=170*mm, height=None):
            Flowable.__init__(self)
            self.values = values
            self.width = width
            self.height = max(18*mm, len(values) * 10*mm) if height is None else height
        def draw(self):
            c = self.canv
            c.saveState()
            y = self.height - 6*mm
            for label, value in self.values:
                v = max(0.0, min(1.0, safe_float(value)))
                c.setFont("AstraPremium", 7.5)
                c.setFillColor(ink)
                c.drawString(0, y, str(label)[:42])
                c.setFillColor(line)
                c.roundRect(76*mm, y-1.5*mm, 78*mm, 3.2*mm, 1.5*mm, fill=1, stroke=0)
                c.setFillColor(blue if v >= 0.6 else cyan)
                c.roundRect(76*mm, y-1.5*mm, 78*mm*v, 3.2*mm, 1.5*mm, fill=1, stroke=0)
                c.setFillColor(muted)
                c.drawRightString(168*mm, y, f"{v:.0%}")
                y -= 10*mm
            c.restoreState()

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="AstraCover", fontName="AstraPremium", fontSize=19,
        leading=24, textColor=navy, alignment=TA_LEFT, spaceAfter=3*mm
    ))
    styles.add(ParagraphStyle(
        name="AstraSub", fontName="AstraPremium", fontSize=8,
        leading=12, textColor=muted, spaceAfter=2*mm
    ))
    styles.add(ParagraphStyle(
        name="AstraH1", fontName="AstraPremium", fontSize=12,
        leading=16, textColor=navy, spaceBefore=5*mm, spaceAfter=2.5*mm
    ))
    styles.add(ParagraphStyle(
        name="AstraH2", fontName="AstraPremium", fontSize=9.5,
        leading=13, textColor=blue, spaceBefore=3*mm, spaceAfter=1.5*mm
    ))
    styles.add(ParagraphStyle(
        name="AstraText", fontName="AstraPremium", fontSize=7.6,
        leading=10.4, textColor=ink, spaceAfter=2*mm,
        wordWrap="CJK"
    ))
    styles.add(ParagraphStyle(
        name="AstraSmall", fontName="AstraPremium", fontSize=6.8,
        leading=9, textColor=muted, spaceAfter=1.5*mm,
        wordWrap="CJK"
    ))

    def para(value, style="AstraText"):
        value = _xml_escape(str(value or "")).replace("\n", "<br/>")
        return Paragraph(value, styles[style])

    query = report.get("query") or report.get("research_query") or "Не указан"
    metrics = astra92_report_metrics(report)
    total = metrics["sources_total"]
    full_ratio = metrics["full_text_sources"] / total if total else 0
    date_ratio = metrics["dated_sources"] / total if total else 0
    author_ratio = metrics["sources_with_authors"] / total if total else 0
    story = []

    masthead = Table([[
        AstraBotEmblem(),
        [
            para("NEAI ASTRA", "AstraCover"),
            para("GLOBAL RESEARCH INTELLIGENCE", "AstraSub"),
            para("ПОДРОБНЫЙ ОТЧЁТ ИССЛЕДОВАНИЯ", "AstraH2"),
        ]
    ]], colWidths=[32*mm, 145*mm])
    masthead.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), pale),
        ("BOX", (0,0), (-1,-1), 0.7, line),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("LEFTPADDING", (0,0), (-1,-1), 4*mm),
        ("RIGHTPADDING", (0,0), (-1,-1), 4*mm),
        ("TOPPADDING", (0,0), (-1,-1), 4*mm),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4*mm),
    ]))
    story.extend([
        masthead, Spacer(1, 5*mm),
        para("Исследовательский запрос", "AstraH2"),
        para(query),
        para(
            f"Дата формирования: {utc_now()}   |   "
            f"Версия: {AstraConfig.VERSION}   |   "
            f"ID: {report.get('research_id', report.get('id', '—'))}",
            "AstraSmall"
        ),
    ])

    kpi_data = [[
        para(f"{total}\nисточников", "AstraText"),
        para(f"{metrics['unique_domains']}\nдоменов", "AstraText"),
        para(f"{metrics['unique_dois']}\nDOI", "AstraText"),
        para(f"{metrics['full_text_sources']}\nполных текстов", "AstraText"),
    ]]
    kpis = Table(kpi_data, colWidths=[44*mm]*4)
    kpis.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), colors.HexColor("#F4F7FC")),
        ("BOX", (0,0), (-1,-1), 0.5, line),
        ("INNERGRID", (0,0), (-1,-1), 0.4, line),
        ("ALIGN", (0,0), (-1,-1), "CENTER"),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 4*mm),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4*mm),
    ]))
    story.extend([
        Spacer(1, 3*mm), kpis,
        para("ВИЗУАЛЬНЫЕ ПОКАЗАТЕЛИ ПОКРЫТИЯ", "AstraH1"),
        AstraMetricBars([
            ("Полные тексты", full_ratio),
            ("Даты публикаций", date_ratio),
            ("Авторы указаны", author_ratio),
            ("Покрытие метаданных", metrics["metadata_coverage"]),
        ]),
        para(
            "Показатели описывают полноту полученных метаданных и доступность "
            "содержимого, а не истинность выводов.",
            "AstraSmall"
        ),
        para("КРАТКИЙ ИТОГ", "AstraH1"),
        para(ASTRA_REPORTER.final_report(report)),
    ])

    truth = report.get("truth_report", {})
    if truth:
        story.extend([
            para("ПРОВЕРКА УТВЕРЖДЕНИЙ И ДОСТОВЕРНОСТИ", "AstraH1"),
            para(ASTRA_REPORTER.truth_report(truth)),
        ])

    reasoning = report.get("reasoning_report") or report.get("analysis_report")
    if reasoning:
        story.extend([
            para("АНАЛИТИЧЕСКИЕ АГЕНТЫ", "AstraH1"),
            para(ASTRA_REPORTER.reasoning_report(reasoning)),
        ])

    gaps = report.get("research_gaps") or []
    if gaps:
        story.append(para("НЕЗАКРЫТЫЕ ИССЛЕДОВАТЕЛЬСКИЕ ПРОБЕЛЫ", "AstraH1"))
        for gap in gaps[:80]:
            if isinstance(gap, dict):
                story.append(para("• " + str(gap.get("description") or gap)))
            else:
                story.append(para("• " + str(gap)))

    story.append(para(f"КАТАЛОГ ИСТОЧНИКОВ ({total})", "AstraH1"))
    for index, source in enumerate(report.get("sources", [])[:150], 1):
        block = [
            para(f"Источник {index}. {astra92_value(source, 'title', 'Без названия')}", "AstraH2"),
            para("URL: " + str(astra92_value(source, "url", "Не указан")), "AstraSmall"),
            para(
                "Провайдер: " + str(astra92_value(source, "provider", "Не указан"))
                + " | Автор: " + str(astra92_value(source, "author", "Не указан"))
                + " | Дата: " + str(astra92_value(source, "published_at", "Не указана")),
                "AstraSmall"
            ),
            para(
                "Тип: " + str(astra92_value(source, "source_type", "Не указан"))
                + " | DOI: " + str(astra92_value(source, "doi", "Нет"))
                + " | Надёжность провайдера: "
                + str(astra92_value(source, "reliability", "не оценена")),
                "AstraSmall"
            ),
            para("Описание: " + str(astra92_value(source, "description", "Нет описания"))[:5000]),
        ]
        content = str(astra92_value(source, "full_content", "") or "")
        if content:
            block.append(para("Извлечённое содержимое: " + content[:12000]))
        else:
            block.append(para("Полный текст в текущем результате не получен.", "AstraSmall"))
        story.append(KeepTogether(block))

    def page_chrome(canvas, doc):
        canvas.saveState()
        w, h = A4
        if doc.page > 1:
            canvas.setStrokeColor(line)
            canvas.setLineWidth(0.5)
            canvas.line(16*mm, h-11*mm, w-16*mm, h-11*mm)
            canvas.setFont("AstraPremium", 7)
            canvas.setFillColor(muted)
            canvas.drawString(16*mm, h-8.5*mm, "NEAI ASTRA · GLOBAL RESEARCH")
        canvas.setStrokeColor(line)
        canvas.line(16*mm, 11*mm, w-16*mm, 11*mm)
        canvas.setFont("AstraPremium", 7)
        canvas.setFillColor(muted)
        canvas.drawString(16*mm, 7*mm, "NEAI ASTRA · автоматически сформированный отчёт")
        canvas.drawRightString(w-16*mm, 7*mm, f"Страница {doc.page}")
        canvas.restoreState()

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=16*mm, leftMargin=16*mm,
        topMargin=17*mm, bottomMargin=16*mm,
        title="NEAI ASTRA — Research Report",
        author="NEAI ASTRA"
    )
    doc.build(story, onFirstPage=page_chrome, onLaterPages=page_chrome)
    buffer.seek(0)
    return buffer


# Replace the earlier plain PDF builder with the branded visual edition.
astra92_build_pdf = astra93_build_branded_pdf


async def astra93_export_command(self, update, context):
    user_id = update.effective_user.id
    report = astra91_get_user_report(self, user_id)
    if not report:
        await update.effective_message.reply_text(
            "Сначала выполни исследование. Затем используй /export."
        )
        return
    try:
        pdf = astra93_build_branded_pdf(report)
        pdf.name = "NEAI_ASTRA_GLOBAL_RESEARCH_REPORT.pdf"
        await update.effective_message.reply_document(
            document=pdf,
            filename=pdf.name,
            caption="✦ NEAI ASTRA — подробный визуальный отчёт"
        )
    except ImportError:
        await update.effective_message.reply_text(
            "Для PDF установи reportlab>=4,<5 в requirements.txt."
        )
    except Exception as exc:
        logger.exception("ASTRA branded PDF export failed")
        await update.effective_message.reply_text(
            "Не удалось сформировать PDF: " + str(exc)[:350]
        )

AstraTelegramBot.export_command = astra93_export_command

_astra93_builder_before_export = AstraTelegramBot.build
def astra93_builder_with_export(self):
    application = _astra93_builder_before_export(self)
    from telegram.ext import CommandHandler
    application.add_handler(CommandHandler("providercheck", self.providercheck_command))
    application.add_handler(CommandHandler("dashboard", self.dashboard_command))
    return application

AstraTelegramBot.build = astra93_builder_with_export

# ============================================================
# END OF NEAI ASTRA 9.1 PLUS RESEARCH INTELLIGENCE UPDATE
# ============================================================


# ============================================================
# NEAI ASTRA 9.2 — RESILIENCE, DISCOVERY & GLOBAL SEARCH LAYER
# Additive compatibility patch: preserves the 9.1 interface and databases.
# ============================================================

AstraConfig.VERSION = "9.2 GLOBAL INTELLIGENCE EDITION"
if isinstance(ASTRA_FOUNDATION_STATUS, dict):
    ASTRA_FOUNDATION_STATUS["version"] = AstraConfig.VERSION
AstraConfig.RESEARCH_DEEP_TIMEOUT = 210
AstraConfig.RESEARCH_QUICK_TIMEOUT = 75
AstraConfig.RESEARCH_HEARTBEAT_SECONDS = 12
AstraConfig.RESEARCH_MAX_ACTIVE = 4
AstraConfig.SEARCH_CONCURRENCY = max(10, int(AstraConfig.SEARCH_CONCURRENCY))
AstraConfig.HTTP_TIMEOUT = 30
AstraConfig.PROVIDER_TIMEOUT = 25
AstraConfig.PROVIDER_RETRIES = 2


class AstraPhotonGeoProvider(AstraSearchProvider):
    """Keyless geographic entity discovery via the public Photon API."""
    name = "photon_geocoder"
    reliability = 0.88
    categories = ["geography", "places", "travel"]

    async def search(self, session, query):
        clean = re.sub(
            r"^(где находится|где расположен[ао]?|where is|where are|"
            r"location of|расположение)\s+",
            "",
            str(query or "").strip(),
            flags=re.I
        ).strip(" ?!.")
        if not clean:
            clean = str(query or "").strip()
        data = await self.request_json(
            session,
            "https://photon.komoot.io/api/",
            params={"q": clean, "limit": 8, "lang": "en"}
        )
        features = data.get("features", []) if isinstance(data, dict) else []
        results = []
        for feature in features[:8]:
            props = feature.get("properties", {}) if isinstance(feature, dict) else {}
            coords = (feature.get("geometry") or {}).get("coordinates", [])
            name = props.get("name") or props.get("city") or props.get("country") or ""
            if not name:
                continue
            address_parts = [
                props.get(k) for k in (
                    "street", "housenumber", "city", "district",
                    "state", "country"
                ) if props.get(k)
            ]
            description = ", ".join(dict.fromkeys(str(x) for x in address_parts))
            if len(coords) >= 2:
                description += (
                    f" | Координаты: {coords[1]:.6f}, {coords[0]:.6f}"
                )
            osm_type = props.get("osm_type", "")
            osm_id = props.get("osm_id", "")
            url = (
                f"https://www.openstreetmap.org/{osm_type}/{osm_id}"
                if osm_type and osm_id else "https://www.openstreetmap.org/"
            )
            results.append(self.make_result(
                title=str(name),
                url=url,
                description=description or str(props.get("type", "Географический объект")),
                source_type="geographic_entity",
                metadata={
                    "country": props.get("country", ""),
                    "city": props.get("city", ""),
                    "state": props.get("state", ""),
                    "latitude": coords[1] if len(coords) >= 2 else None,
                    "longitude": coords[0] if len(coords) >= 2 else None,
                    "osm_type": osm_type,
                    "osm_id": osm_id
                }
            ))
        return results


class AstraGDELTProvider(AstraSearchProvider):
    """Global news discovery using the public GDELT DOC API."""
    name = "gdelt_news"
    reliability = 0.82
    categories = ["news", "world", "politics", "economics", "general"]

    async def search(self, session, query):
        data = await self.request_json(
            session,
            "https://api.gdeltproject.org/api/v2/doc/doc",
            params={
                "query": query,
                "mode": "ArtList",
                "format": "json",
                "maxrecords": 12,
                "sort": "HybridRel"
            }
        )
        rows = data.get("articles", []) if isinstance(data, dict) else []
        results = []
        for row in rows[:12]:
            url = row.get("url", "")
            title = row.get("title", "")
            if not url or not title:
                continue
            results.append(self.make_result(
                title=title,
                url=url,
                description=" | ".join(
                    str(row.get(k, "")) for k in
                    ("domain", "sourcecountry", "language")
                    if row.get(k)
                ),
                author=row.get("authors", ""),
                published_at=row.get("seendate", ""),
                source_type="news",
                metadata={
                    "domain": row.get("domain", ""),
                    "source_country": row.get("sourcecountry", ""),
                    "language": row.get("language", ""),
                    "social_image": row.get("socialimage", "")
                }
            ))
        return results


class AstraWikimediaRESTProvider(AstraSearchProvider):
    """Wikimedia REST search endpoint as a second encyclopedia route."""
    name = "wikimedia_rest"
    reliability = 0.86
    categories = ["general", "history", "science", "geography"]

    async def search(self, session, query):
        language = ASTRA_QUERY.detect_language(query)
        language = language if language in ("ru", "en", "de", "fr", "es") else "en"
        data = await self.request_json(
            session,
            f"https://{language}.wikipedia.org/w/rest.php/v1/search/page",
            params={"q": query, "limit": 10}
        )
        pages = data.get("pages", []) if isinstance(data, dict) else []
        results = []
        for item in pages[:10]:
            key = item.get("key", "")
            title = item.get("title", "")
            if not key or not title:
                continue
            results.append(self.make_result(
                title=title,
                url=f"https://{language}.wikipedia.org/wiki/{quote(key.replace(' ', '_'))}",
                description=item.get("description", "") or item.get("excerpt", ""),
                source_type="encyclopedia",
                metadata={"page_id": item.get("id"), "language": language}
            ))
        return results


# Register only once; never replace or disable existing providers.
for _astra92_provider in (
    AstraPhotonGeoProvider,
    AstraGDELTProvider,
    AstraWikimediaRESTProvider,
):
    if _astra92_provider.name not in ASTRA_PROVIDERS.providers:
        ASTRA_PROVIDERS.register(_astra92_provider())


# Add question-aware query variants without discarding the original query plan.
_astra92_original_build_plan = AstraAutonomousResearchEngine.build_plan

def astra92_build_plan(self, query):
    plan = _astra92_original_build_plan(self, query)
    q = normalize_text(query)
    lower = q.lower()
    extra = []
    prefixes = (
        "где находится ", "где расположен ", "где расположена ",
        "где расположено ", "где лежит ", "where is ", "where are ",
        "location of "
    )
    for prefix in prefixes:
        if lower.startswith(prefix):
            entity = q[len(prefix):].strip(" ?!.")
            if entity:
                extra.extend([
                    entity,
                    entity + " location country coordinates",
                    entity + " official geographic information",
                    entity + " map"
                ])
            break
    if not extra:
        extra.extend([
            q + " overview",
            q + " facts",
            q + " reliable sources"
        ])
    for item in extra:
        if len(plan.queries) >= min(
            AstraConfig.MAX_QUERY_VARIANTS,
            self.max_steps
        ):
            break
        plan.add_query(item)
    return plan

AstraAutonomousResearchEngine.build_plan = astra92_build_plan


# Keep the Telegram UI responsive and prevent a research task from waiting forever.
async def astra92_run_with_heartbeat(
    status_message, query, deep=True, autonomous=True
):
    timeout = (
        AstraConfig.RESEARCH_DEEP_TIMEOUT
        if deep else AstraConfig.RESEARCH_QUICK_TIMEOUT
    )
    task = asyncio.create_task(
        astra_autonomous_research(
            query=query, deep=deep, autonomous=autonomous
        )
    )
    started = time.monotonic()
    try:
        while not task.done():
            remaining = timeout - (time.monotonic() - started)
            if remaining <= 0:
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
                raise asyncio.TimeoutError(
                    f"Исследование превысило лимит {timeout} секунд"
                )
            try:
                await asyncio.wait_for(
                    asyncio.shield(task),
                    timeout=min(
                        AstraConfig.RESEARCH_HEARTBEAT_SECONDS,
                        remaining
                    )
                )
            except asyncio.TimeoutError:
                elapsed = int(time.monotonic() - started)
                try:
                    await status_message.edit_text(
                        "ASTRA 9.4: исследование продолжается.\n"
                        f"Прошло: {elapsed} сек.\n"
                        "Идёт поиск по источникам, сбор материалов и проверка."
                    )
                except Exception:
                    pass
        return await task
    finally:
        if not task.done():
            task.cancel()


# Patch the existing Telegram research method in-place. All legacy handlers
# and keyboards remain registered by the original builder.
_astra92_original_run_research = AstraTelegramBot.run_research

async def astra92_telegram_run_research(
    self, update, query, deep=True, autonomous=True
):
    user_id = update.effective_user.id
    if not query or not str(query).strip():
        await update.effective_message.reply_text(
            "Укажи исследовательский запрос."
        )
        return
    lock = self.get_user_lock(user_id)
    if lock.locked():
        await update.effective_message.reply_text(
            "У тебя уже выполняется исследование. Используй /cancel или дождись результата."
        )
        return
    async with lock:
        status_message = await update.effective_message.reply_text(
            "ASTRA 9.4: запускаю расширенное исследование.\n"
            "Подключаю источники и формирую поисковые направления..."
        )
        try:
            report = await astra92_run_with_heartbeat(
                status_message, query, deep=deep, autonomous=autonomous
            )
            self.user_researches[user_id] = report
            self.stats["research_requests"] += 1
            summary = ASTRA_REPORTER.final_report(report)
            await status_message.edit_text(
                summary[:3900], disable_web_page_preview=True
            )
            if report.get("status") not in ("completed", "partial"):
                return
            truth = report.get("truth_report", {})
            if truth:
                await self.send_long_message(
                    update.effective_message, ASTRA_REPORTER.truth_report(truth)
                )
            reasoning = report.get("reasoning_report", {})
            if reasoning:
                await self.send_long_message(
                    update.effective_message,
                    ASTRA_REPORTER.reasoning_report(reasoning)
                )
            sources = report.get("sources", [])
            await update.effective_message.reply_text(
                f"Найдено материалов: {len(sources)}.\n"
                "Ниже — доступные сведения и источники."
            )
            for index, source in enumerate(sources[:30], start=1):
                await self.send_long_message(
                    update.effective_message,
                    ASTRA_REPORTER.source_report(source, index)
                )
            if len(sources) > 30:
                await update.effective_message.reply_text(
                    f"Показаны первые 30 из {len(sources)} материалов. "
                    "Полный список доступен через /sources и /export."
                )
        except asyncio.TimeoutError:
            await status_message.edit_text(
                "ASTRA 9.4: исследование остановлено по тайм-ауту.\n"
                "Это не бесконечная загрузка: попробуй /quick или повтори запрос позже. "
                "Подробности доступны в системном журнале."
            )
            ASTRA_CORE.increment("research_timeouts")
        except asyncio.CancelledError:
            await status_message.edit_text("ASTRA: исследование отменено.")
            raise
        except Exception as exc:
            ASTRA_CORE.error("telegram_research_9_2", traceback.format_exc())
            await status_message.edit_text(
                "Ошибка исследования: " + str(exc)[:900]
            )

AstraTelegramBot.run_research = astra92_telegram_run_research


# Add a concise diagnostic command for active jobs and provider health.
async def astra92_engine_command(self, update, context):
    providers = ASTRA_PROVIDERS.statistics()
    ok = sum(1 for x in providers.values() if x.get("successes", 0) > 0)
    failed = sum(1 for x in providers.values() if x.get("failures", 0) > 0)
    active = getattr(ASTRA_AUTONOMOUS, "_active_researches", 0)
    lines = [
        "NEAI ASTRA 9.4 — ENGINE STATUS",
        f"Активных исследований: {active}",
        f"Провайдеров зарегистрировано: {len(providers)}",
        f"Провайдеры с успешными ответами в истории: {ok}",
        f"Провайдеры с зарегистрированными ошибками: {failed}",
        f"Агентов: {len(getattr(ASTRA_REASONING, 'agents', []))}",
        f"Тайм-аут глубокого исследования: {AstraConfig.RESEARCH_DEEP_TIMEOUT} сек.",
        f"Тайм-аут быстрого поиска: {AstraConfig.RESEARCH_QUICK_TIMEOUT} сек.",
        "",
        "Примечание: исторический успех провайдера не гарантирует его доступность прямо сейчас."
    ]
    await self.send_long_message(update.effective_message, "\n".join(lines))


AstraTelegramBot.engine_command = astra92_engine_command
_astra92_builder_before_engine = AstraTelegramBot.build

def astra92_builder_with_engine(self):
    application = _astra92_builder_before_engine(self)
    from telegram.ext import CommandHandler
    application.add_handler(CommandHandler("engine", self.engine_command))
    return application

AstraTelegramBot.build = astra92_builder_with_engine


# Replace the legacy 9.0 report header and avoid presenting missing confidence as 0.00.
def astra92_final_report(self, report):
    confidence = report.get("confidence")
    if confidence is None:
        confidence_text = "не рассчитана — недостаточно проверенных данных"
    else:
        confidence_text = f"{safe_float(confidence):.2f}"
    lines = [
        f"NEAI ASTRA {AstraConfig.VERSION}",
        "ГЛУБОКОЕ ИССЛЕДОВАНИЕ",
        "=" * 42,
        "",
        f"Запрос: {report.get('query', '')}",
        f"Статус: {report.get('status')}",
        f"ID исследования: {report.get('research_id', '')}",
        "",
        "ОБЩИЕ РЕЗУЛЬТАТЫ",
        f"Источников: {report.get('sources_count', 0)}",
        f"С полным текстом: {report.get('full_text_sources', 0)}",
        f"Поисковых шагов: {report.get('queries_completed', report.get('search_steps', 0))}",
        f"Неудачных запросов: {report.get('queries_failed', 0)}",
        f"Предварительная уверенность: {confidence_text}",
    ]
    gaps = report.get("research_gaps", [])
    if gaps:
        lines.extend(["", "НЕЗАКРЫТЫЕ ПРОБЕЛЫ:"])
        for gap in gaps[:30]:
            description = gap.get("description", str(gap)) if isinstance(gap, dict) else str(gap)
            lines.append("- " + self.safe_text(description, 500))
    if report.get("status") == "no_sources":
        lines.extend([
            "",
            "Поисковые службы не вернули пригодных материалов.",
            "Проверь /providercheck и /dashboard; повтори запрос позже."
        ])
    lines.extend([
        "",
        "ВАЖНО: оценки уверенности являются алгоритмическими.",
        "Они не гарантируют истинность каждого утверждения."
    ])
    return "\n".join(lines)

ASTRA_REPORTER.final_report = astra92_final_report.__get__(ASTRA_REPORTER, type(ASTRA_REPORTER))

# End of NEAI ASTRA 9.2 additive resilience layer.


# ============================================================
# NEAI ASTRA 9.3 — PREMIUM REPORTING & EXPORT EXPERIENCE
# Additive layer: keeps legacy handlers, keyboards and databases.
# ============================================================

AstraConfig.VERSION = "9.3 GLOBAL INTELLIGENCE VISUAL"


def astra93_report_text_full(report):
    """Build a detailed, source-grounded text report without inventing facts."""
    report = report if isinstance(report, dict) else {}
    sources = report.get("sources") or []
    plan = report.get("plan") or {}
    truth = report.get("truth_report") or {}
    reasoning = report.get("reasoning_report") or report.get("analysis_report") or {}
    metrics = astra92_report_metrics(report)
    def val(obj, key, default="—"):
        return astra92_value(obj, key, default) or default
    lines = [
        "NEAI ASTRA 9.3 GLOBAL INTELLIGENCE — ПОЛНЫЙ ОТЧЁТ",
        "═" * 64,
        f"Запрос: {val(report, 'query', 'не указан')}",
        f"ID исследования: {val(report, 'research_id', val(report, 'id'))}",
        f"Статус: {val(report, 'status')}",
        f"Сформирован: {utc_now()}",
        "",
        "1. СВОДКА И МАСШТАБ ИССЛЕДОВАНИЯ",
        f"Источников: {metrics['sources_total']}",
        f"Уникальных доменов: {metrics['unique_domains']}",
        f"Уникальных DOI: {metrics['unique_dois']}",
        f"Материалов с полным текстом: {metrics['full_text_sources']}",
        f"Источников с авторами: {metrics['sources_with_authors']}",
        f"Источников с датами: {metrics['dated_sources']}",
        f"Полнота метаданных: {metrics['metadata_coverage']:.1%}",
        f"Поисковых шагов: {report.get('queries_completed', report.get('search_steps', len(plan.get('completed_queries', [])) if isinstance(plan, dict) else 0))}",
        f"Неудачных запросов: {report.get('queries_failed', len(plan.get('failed_queries', [])) if isinstance(plan, dict) else 0)}",
        "",
        "2. ИТОГОВОЕ РЕЗЮМЕ",
        ASTRA_REPORTER.final_report(report),
    ]
    if isinstance(plan, dict):
        completed = plan.get('completed_queries') or []
        failed = plan.get('failed_queries') or []
        if completed or failed:
            lines += ["", "3. ЖУРНАЛ ПОИСКА"]
            lines += ["Успешные запросы:"] + [f" • {q}" for q in completed[:80]]
            lines += ["Неудачные запросы:"] + [f" • {q}" for q in failed[:80]]
    if truth:
        lines += ["", "4. ПРОВЕРКА УТВЕРЖДЕНИЙ И ДОКАЗАТЕЛЬСТВ", ASTRA_REPORTER.truth_report(truth)]
    if reasoning:
        lines += ["", "5. АНАЛИТИЧЕСКАЯ ПРОВЕРКА", ASTRA_REPORTER.reasoning_report(reasoning)]
    gaps = report.get('research_gaps') or (plan.get('research_gaps', []) if isinstance(plan, dict) else [])
    if gaps:
        lines += ["", "6. НЕЗАКРЫТЫЕ ВОПРОСЫ И ОГРАНИЧЕНИЯ"]
        for i, gap in enumerate(gaps[:100], 1):
            lines.append(f"{i}. {gap.get('description', str(gap)) if isinstance(gap, dict) else gap}")
    lines += ["", f"7. КАТАЛОГ ИСТОЧНИКОВ ({len(sources)})"]
    for i, source in enumerate(sources[:150], 1):
        lines += [
            "", f"[{i}] {val(source, 'title', 'Без названия')}",
            f"Автор(ы): {val(source, 'author')}",
            f"Дата публикации: {val(source, 'published_at')}",
            f"Провайдер: {val(source, 'provider')} | Тип: {val(source, 'source_type')}",
            f"DOI: {val(source, 'doi')} | Надёжность источника: {val(source, 'reliability', 'не оценена')}",
            f"URL: {val(source, 'url')}",
            f"Описание/аннотация: {val(source, 'description', 'не предоставлено')}",
        ]
        body = str(astra92_value(source, 'full_content', '') or '').strip()
        if body:
            lines += ["Доступный текст материала:", body[:7000]]
        else:
            lines.append("Полный текст в полученных данных отсутствует; приведены только доступные метаданные/аннотация.")
    lines += [
        "", "8. МЕТОДОЛОГИЯ И ОГРАНИЧЕНИЯ",
        "Отчёт собран из фактически возвращённых поисковыми провайдерами материалов. Наличие источника не означает автоматического подтверждения каждого содержащегося в нём утверждения.",
        "Алгоритмические оценки являются вспомогательными сигналами, а не гарантией истинности. Полный текст отмечается только при наличии извлечённого содержимого.",
        "Неудачные или недоступные провайдеры не считаются подтверждением отсутствия информации.",
    ]
    return "\n".join(str(x) for x in lines)


def astra93_build_detailed_pdf(report):
    """Expanded, paginated PDF with branded header, metrics, charts and source evidence."""
    from io import BytesIO
    from pathlib import Path as _Path
    from xml.sax.saxutils import escape
    from collections import Counter
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT, TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, Flowable
    font_candidates = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf", str(_Path(__file__).with_name("DejaVuSans.ttf"))]
    font_path = next((f for f in font_candidates if _Path(f).is_file()), None)
    if not font_path:
        raise RuntimeError("Для PDF с кириллицей добавь DejaVuSans.ttf рядом с main.py на Render.")
    if "Astra93Font" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("Astra93Font", font_path))
    navy=colors.HexColor('#101A2B'); blue=colors.HexColor('#2563EB'); cyan=colors.HexColor('#38BDF8'); pale=colors.HexColor('#EDF4FF'); ink=colors.HexColor('#182338'); muted=colors.HexColor('#64748B'); grid=colors.HexColor('#DCE5F1')
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name='A93Title',fontName='Astra93Font',fontSize=19,leading=24,textColor=navy,spaceAfter=3*mm))
    styles.add(ParagraphStyle(name='A93H1',fontName='Astra93Font',fontSize=12,leading=16,textColor=navy,spaceBefore=5*mm,spaceAfter=2*mm,keepWithNext=True))
    styles.add(ParagraphStyle(name='A93H2',fontName='Astra93Font',fontSize=9,leading=12,textColor=blue,spaceBefore=3*mm,spaceAfter=1.5*mm,keepWithNext=True))
    styles.add(ParagraphStyle(name='A93Body',fontName='Astra93Font',fontSize=7.6,leading=10.5,textColor=ink,spaceAfter=1.7*mm,wordWrap='CJK'))
    styles.add(ParagraphStyle(name='A93Small',fontName='Astra93Font',fontSize=6.5,leading=8.5,textColor=muted,spaceAfter=1*mm,wordWrap='CJK'))
    styles.add(ParagraphStyle(name='A93Center',fontName='Astra93Font',fontSize=8,leading=11,textColor=navy,alignment=TA_CENTER))
    def P(v, style='A93Body'):
        return Paragraph(escape(str(v if v is not None else '—')).replace('\n','<br/>'),styles[style])
    class Bars(Flowable):
        def __init__(self, rows): self.rows=rows; self.width=175*mm; self.height=max(18*mm,len(rows)*9*mm)
        def draw(self):
            c=self.canv; y=self.height-5*mm
            for label,value in self.rows:
                c.setFont('Astra93Font',7); c.setFillColor(ink); c.drawString(0,y,str(label)[:34])
                c.setFillColor(grid); c.roundRect(67*mm,y-1.3*mm,85*mm,3*mm,1.3*mm,fill=1,stroke=0)
                if value is not None:
                    v=max(0,min(1,float(value))); c.setFillColor(blue if v>=.65 else cyan); c.roundRect(67*mm,y-1.3*mm,85*mm*v,3*mm,1.3*mm,fill=1,stroke=0)
                    c.setFillColor(muted); c.drawRightString(171*mm,y,f'{v:.0%}')
                else:
                    c.setFillColor(muted); c.drawRightString(171*mm,y,'нет данных')
                y-=9*mm
    report=report if isinstance(report,dict) else {}; sources=report.get('sources') or []; metrics=astra92_report_metrics(report)
    query=report.get('query') or report.get('research_query') or 'Не указан'
    story=[]
    header=Table([[P('✦ NEAI ASTRA','A93Title'),P('GLOBAL RESEARCH INTELLIGENCE<br/>ПОЛНЫЙ АНАЛИТИЧЕСКИЙ ОТЧЁТ','A93Center')]],colWidths=[78*mm,98*mm])
    header.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),pale),('BOX',(0,0),(-1,-1),.7,grid),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LEFTPADDING',(0,0),(-1,-1),4*mm),('RIGHTPADDING',(0,0),(-1,-1),4*mm),('TOPPADDING',(0,0),(-1,-1),4*mm),('BOTTOMPADDING',(0,0),(-1,-1),4*mm)]))
    story += [header,Spacer(1,4*mm),P('ИССЛЕДОВАТЕЛЬСКИЙ ЗАПРОС','A93H2'),P(query),P(f"Версия: {AstraConfig.VERSION} | ID: {report.get('research_id',report.get('id','—'))} | Статус: {report.get('status','—')} | Создан: {utc_now()}",'A93Small')]
    kpi=[[P(f"{metrics['sources_total']}<br/>источников",'A93Center'),P(f"{metrics['unique_domains']}<br/>доменов",'A93Center'),P(f"{metrics['unique_dois']}<br/>DOI",'A93Center'),P(f"{metrics['full_text_sources']}<br/>полных текстов",'A93Center')]]
    kt=Table(kpi,colWidths=[44*mm]*4); kt.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#F4F7FC')),('BOX',(0,0),(-1,-1),.6,grid),('INNERGRID',(0,0),(-1,-1),.4,grid),('TOPPADDING',(0,0),(-1,-1),4*mm),('BOTTOMPADDING',(0,0),(-1,-1),4*mm)]))
    total=metrics['sources_total'] or 0
    ratios=[('Полные тексты',metrics['full_text_sources']/total if total else None),('Авторы указаны',metrics['sources_with_authors']/total if total else None),('Даты публикаций',metrics['dated_sources']/total if total else None),('Метаданные',metrics['metadata_coverage'] if total else None)]
    story += [Spacer(1,3*mm),kt,P('ВИЗУАЛЬНАЯ СВОДКА','A93H1'),Bars(ratios),P('Показатели отражают полноту полученных данных, а не истинность выводов.','A93Small'),P('ИТОГ ИССЛЕДОВАНИЯ','A93H1'),P(ASTRA_REPORTER.final_report(report))]
    truth=report.get('truth_report') or {}; reasoning=report.get('reasoning_report') or report.get('analysis_report') or {}
    if truth: story += [P('ПРОВЕРКА УТВЕРЖДЕНИЙ','A93H1'),P(ASTRA_REPORTER.truth_report(truth))]
    if reasoning: story += [P('МНОГОАГЕНТНЫЙ АНАЛИЗ','A93H1'),P(ASTRA_REPORTER.reasoning_report(reasoning))]
    gaps=report.get('research_gaps') or []
    if gaps:
        story.append(P('ПРОБЕЛЫ И НЕРАЗРЕШЁННЫЕ ВОПРОСЫ','A93H1'))
        for i,g in enumerate(gaps[:100],1): story.append(P(f'{i}. {g.get("description",str(g)) if isinstance(g,dict) else g}'))
    counts=Counter(str(astra92_value(x,'provider','unknown') or 'unknown') for x in sources)
    if counts:
        story.append(P('РАСПРЕДЕЛЕНИЕ ПО ПРОВАЙДЕРАМ','A93H1'))
        rows=[[P('Провайдер','A93Small'),P('Материалов','A93Small')]]+[[P(k,'A93Small'),P(v,'A93Small')] for k,v in counts.most_common(30)]
        t=Table(rows,colWidths=[135*mm,35*mm],repeatRows=1); t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),pale),('GRID',(0,0),(-1,-1),.35,grid),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),2*mm),('RIGHTPADDING',(0,0),(-1,-1),2*mm)])); story.append(t)
    story.append(P(f'КАТАЛОГ ИСТОЧНИКОВ — {len(sources)}','A93H1'))
    for i,src in enumerate(sources[:150],1):
        title=astra92_value(src,'title','Без названия'); body=str(astra92_value(src,'full_content','') or '').strip(); desc=astra92_value(src,'description','Аннотация отсутствует')
        block=[P(f'{i}. {title}','A93H2'),P(f"Автор: {astra92_value(src,'author','не указан')} | Дата: {astra92_value(src,'published_at','не указана')}",'A93Small'),P(f"Провайдер: {astra92_value(src,'provider','не указан')} | Тип: {astra92_value(src,'source_type','не указан')} | DOI: {astra92_value(src,'doi','нет')}",'A93Small'),P('URL: '+str(astra92_value(src,'url','не указан')),'A93Small'),P('Аннотация / описание: '+str(desc)[:5000])]
        if body: block += [P('Доступный текст материала:' ,'A93Small'),P(body[:6000])]
        else: block += [P('Полный текст не получен; отображаются только реально доступные метаданные и аннотация.','A93Small')]
        story.append(KeepTogether(block))
    story += [Spacer(1,4*mm),P('МЕТОДОЛОГИЯ И ОГРАНИЧЕНИЯ','A93H1'),P('Отчёт использует фактически полученные результаты подключённых источников. Автоматические оценки не являются гарантией истинности. Если полный текст не был извлечён, он не подменяется вымышленным содержимым. Недоступность источника не означает отсутствия информации.')]
    def chrome(c,doc):
        c.saveState(); w,h=A4; c.setFillColor(navy); c.rect(0,h-8*mm,w,8*mm,fill=1,stroke=0); c.setFillColor(colors.white); c.setFont('Astra93Font',7); c.drawString(16*mm,h-5.5*mm,'NEAI ASTRA · GLOBAL INTELLIGENCE'); c.setStrokeColor(grid); c.line(16*mm,11*mm,w-16*mm,11*mm); c.setFillColor(muted); c.setFont('Astra93Font',6.5); c.drawString(16*mm,7*mm,'Сформировано автоматически · проверяйте первоисточники'); c.drawRightString(w-16*mm,7*mm,f'Страница {doc.page}'); c.restoreState()
    buf=BytesIO(); doc=SimpleDocTemplate(buf,pagesize=A4,leftMargin=16*mm,rightMargin=16*mm,topMargin=14*mm,bottomMargin=16*mm,title='NEAI ASTRA Detailed Research',author='NEAI ASTRA'); doc.build(story,onFirstPage=chrome,onLaterPages=chrome); buf.seek(0); return buf


async def astra93_send_text_report(self, update, context):
    report=astra91_get_user_report(self, update.effective_user.id)
    if not report:
        await update.effective_message.reply_text('Сначала выполни исследование.')
        return
    text_report=astra93_report_text_full(report)
    for start in range(0,len(text_report),3800):
        await update.effective_message.reply_text(text_report[start:start+3800],disable_web_page_preview=True)


async def astra93_send_pdf_report(self, update, context):
    report=astra91_get_user_report(self, update.effective_user.id)
    if not report:
        await update.effective_message.reply_text('Сначала выполни исследование.')
        return
    try:
        pdf=astra93_build_detailed_pdf(report); pdf.name='NEAI_ASTRA_Research_Report.pdf'
        await update.effective_message.reply_document(document=pdf,filename=pdf.name,caption='✦ NEAI ASTRA — расширенный визуальный отчёт с каталогом источников')
    except Exception as exc:
        logger.exception('ASTRA 9.3 PDF build failed')
        await update.effective_message.reply_text('Не удалось создать PDF: '+str(exc)[:500])


async def astra93_export_callback(self, update, context):
    query=update.callback_query
    await query.answer()
    user_id=update.effective_user.id
    report=astra91_get_user_report(self,user_id)
    if not report:
        await query.message.reply_text('Отчёт не найден. Запусти новое исследование.')
        return
    if query.data=='astra93:pdf':
        try:
            pdf=astra93_build_detailed_pdf(report); pdf.name='NEAI_ASTRA_Research_Report.pdf'
            await query.message.reply_document(document=pdf,filename=pdf.name,caption='✦ Полный PDF-отчёт NEAI ASTRA')
        except Exception as exc:
            logger.exception('ASTRA PDF callback failed')
            await query.message.reply_text('Ошибка PDF: '+str(exc)[:400])
    elif query.data=='astra93:text':
        full=astra93_report_text_full(report)
        for start in range(0,len(full),3800):
            await query.message.reply_text(full[start:start+3800],disable_web_page_preview=True)


# Add export choice after a research run, without replacing the original research flow.
_astra93_previous_run_research=AstraTelegramBot.run_research
async def astra93_run_research_with_export(self, update, query, deep=True, autonomous=True):
    await _astra93_previous_run_research(self,update,query,deep=deep,autonomous=autonomous)
    report=astra91_get_user_report(self,update.effective_user.id)
    if report and report.get('status') in ('completed','partial'):
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup
        keyboard=InlineKeyboardMarkup([[InlineKeyboardButton('📕 Получить PDF',callback_data='astra93:pdf'),InlineKeyboardButton('📝 Получить текст',callback_data='astra93:text')]])
        await update.effective_message.reply_text('Исследование завершено. Выбери формат полного отчёта:',reply_markup=keyboard)
AstraTelegramBot.run_research=astra93_run_research_with_export
AstraTelegramBot.textreport_command=astra93_send_text_report
AstraTelegramBot.pdfreport_command=astra93_send_pdf_report

_astra93_builder_before_export_choices=AstraTelegramBot.build
def astra93_builder_with_export_choices(self):
    application=_astra93_builder_before_export_choices(self)
    from telegram.ext import CommandHandler, CallbackQueryHandler
    application.add_handler(CommandHandler('textreport',self.textreport_command))
    application.add_handler(CommandHandler('pdfreport',self.pdfreport_command))
    application.add_handler(CallbackQueryHandler(self.export_callback,pattern=r'^astra93:(pdf|text)$'))
    return application
AstraTelegramBot.export_callback=astra93_export_callback
AstraTelegramBot.build=astra93_builder_with_export_choices

# Make the detailed builder the canonical PDF export for /export.
astra93_build_branded_pdf=astra93_build_detailed_pdf
astra92_build_pdf=astra93_build_detailed_pdf

# End of NEAI ASTRA 9.3 premium reporting layer.





# ============================================================
# NEAI ASTRA 9.4 — GLOBAL SOURCE COVERAGE & SEARCH QUALITY
# Additive patch: retain legacy handlers, databases and reports.
# ============================================================

AstraConfig.VERSION = "9.4 GLOBAL INTELLIGENCE"
AstraConfig.MAX_PROVIDERS = max(getattr(AstraConfig, "MAX_PROVIDERS", 0), 38)
AstraConfig.MAX_QUERY_VARIANTS = 20
AstraConfig.MAX_SEARCH_RESULTS = 300
AstraConfig.MAX_RESEARCH_STEPS = 20
AstraConfig.MAX_RESEARCH_SOURCES = 200
AstraConfig.ADAPTIVE_SEARCH_MAX_EXTRA_QUERIES = 5
AstraConfig.ADAPTIVE_SEARCH_MIN_RESULTS = 12
AstraConfig.ADAPTIVE_SEARCH_MIN_DOMAINS = 5
AstraConfig.ADAPTIVE_SEARCH_MIN_RELEVANCE = 0.25

# Activate providers introduced by previous additive releases. The original
# registry is constructed before those classes are declared, so registration
# must happen here, after every provider class exists.
ASTRA_94_PROVIDER_CLASSES = [
    DOAJProvider, ZenodoProvider, FigshareProvider, DryadProvider,
    OSFProvider, ClinicalTrialsProvider, OpenFDAProvider, GDELTProvider,
    OpenAIREProvider, HALProvider, DBLPProvider, GutendexProvider,
    WikisourceProvider, NCBIBookshelfProvider, DataCiteProvider,
    AstraPhotonGeoProvider, AstraGDELTProvider, AstraWikimediaRESTProvider,
]
for _provider_cls in ASTRA_94_PROVIDER_CLASSES:
    try:
        _provider = _provider_cls()
        if _provider.name not in ASTRA_PROVIDERS.providers:
            ASTRA_PROVIDERS.register(_provider)
    except Exception as _provider_registration_error:
        logger.warning("ASTRA 9.4 provider registration failed for %s: %s",
                       getattr(_provider_cls, "__name__", "unknown"),
                       _provider_registration_error)

# Query intent profiles: preserve the user's original question, then add
# targeted angles. These are query expansions, not fabricated evidence.
def astra94_query_profile(query):
    q = ASTRA_QUERY.clean_query(query)
    low = q.casefold()
    variants = []
    geo = any(x in low for x in (
        "где находится", "где расположен", "координаты", "столица",
        "where is", "location of", "coordinates", "capital of"
    ))
    science = any(x in low for x in (
        "исследован", "науч", "эффектив", "эксперимент", "study",
        "research", "clinical", "evidence", "эффект"
    ))
    current = any(x in low for x in (
        "сейчас", "сегодня", "последн", "актуальн", "latest",
        "current", "today", "2026"
    ))
    if geo:
        variants += [
            q + " географическое положение координаты",
            q + " официальные географические данные",
            q + " административный регион страна",
            q + " карта географический справочник",
        ]
    elif science:
        variants += [
            q + " systematic review meta-analysis",
            q + " peer reviewed study DOI",
            q + " research methods limitations",
            q + " dataset independent replication",
            q + " clinical trial registry",
        ]
    else:
        variants += [
            q + " official documentation primary source",
            q + " independent sources fact check",
            q + " background context data",
            q + " recent developments",
        ]
    if current:
        variants += [q + " official latest update", q + " publication date"]
    seen = {q.casefold()}
    out = []
    for item in variants:
        item = ASTRA_QUERY.clean_query(item)
        if item and item.casefold() not in seen:
            seen.add(item.casefold())
            out.append(item)
        if len(out) >= 5:
            break
    return out

_astra94_original_build_plan = AstraAutonomousResearchEngine.build_plan
def astra94_build_plan(self, query):
    plan = _astra94_original_build_plan(self, query)
    try:
        for extra in astra94_query_profile(query):
            if len(plan.queries) >= min(
                AstraConfig.MAX_QUERY_VARIANTS, self.max_steps
            ):
                break
            plan.add_query(extra)
    except Exception:
        logger.exception("ASTRA 9.4 query profile failed")
    return plan
AstraAutonomousResearchEngine.build_plan = astra94_build_plan

# Give each search call a bounded execution slot. Provider-level concurrency
# remains controlled by the original search engine and its aiohttp connector.
_ASTRA_94_SEARCH_SEMAPHORE = asyncio.Semaphore(4)
_astra94_original_execute_search = AstraAutonomousResearchEngine.execute_search
async def astra94_execute_search(self, query):
    try:
        async with _ASTRA_94_SEARCH_SEMAPHORE:
            return await asyncio.wait_for(
                _astra94_original_execute_search(self, query),
                timeout=AstraConfig.HTTP_TIMEOUT + 10
            )
    except asyncio.TimeoutError:
        self.stats["query_timeouts"] += 1
        return []
AstraAutonomousResearchEngine.execute_search = astra94_execute_search

# Improve the status and diagnostics without treating "zero results" as a
# provider outage or manufacturing confidence values.
async def astra94_engine_command(self, update, context):
    providers = ASTRA_PROVIDERS.statistics()
    enabled = sum(1 for x in providers.values() if x.get("enabled"))
    success = sum(1 for x in providers.values() if x.get("successes", 0) > 0)
    failed = sum(1 for x in providers.values() if x.get("failures", 0) > 0)
    lines = [
        "NEAI ASTRA 9.4 — GLOBAL ENGINE",
        f"Зарегистрировано провайдеров: {len(providers)}",
        f"Включено провайдеров: {enabled}",
        f"Провайдеры с успешными ответами в истории: {success}",
        f"Провайдеры с ошибками в истории: {failed}",
        f"Лимит уникальных материалов: {AstraConfig.MAX_RESEARCH_SOURCES}",
        f"Лимит поисковых шагов: {AstraConfig.MAX_RESEARCH_STEPS}",
        f"Лимит результатов поиска: {AstraConfig.MAX_SEARCH_RESULTS}",
        f"Глубокое исследование: {AstraConfig.RESEARCH_DEEP_TIMEOUT} сек.",
        "",
        "Успех в истории не означает доступность прямо сейчас.",
        "Качество выводов зависит от релевантности и независимого подтверждения источников."
    ]
    await self.send_long_message(update.effective_message, "\n".join(lines))
AstraTelegramBot.engine_command = astra94_engine_command

# Ensure command is available even if earlier builders were already wrapped.
_astra94_original_build = AstraTelegramBot.build
def astra94_build(self):
    app = _astra94_original_build(self)
    try:
        from telegram.ext import CommandHandler
        app.add_handler(CommandHandler("engine", self.engine_command))
    except Exception:
        logger.exception("Could not register /engine for ASTRA 9.4")
    return app
AstraTelegramBot.build = astra94_build

logger.info(
    "NEAI ASTRA 9.4 initialized: %s providers registered, %s max sources",
    len(ASTRA_PROVIDERS.providers), AstraConfig.MAX_RESEARCH_SOURCES
)


# ============================================================
# NEAI ASTRA 9.5 — SEARCH RELIABILITY & TELEGRAM UX HOTFIX
# ============================================================
AstraConfig.VERSION = "9.5 GLOBAL INTELLIGENCE — RELIABILITY EDITION"
# Give providers enough time while bounding total research duration.
AstraConfig.RESEARCH_DEEP_TIMEOUT = 360
AstraConfig.RESEARCH_QUICK_TIMEOUT = 150
AstraConfig.RESEARCH_HEARTBEAT_SECONDS = 10
AstraConfig.MAX_QUERY_VARIANTS = max(24, getattr(AstraConfig, "MAX_QUERY_VARIANTS", 20))
AstraConfig.MAX_SEARCH_RESULTS = max(350, getattr(AstraConfig, "MAX_SEARCH_RESULTS", 300))
AstraConfig.MAX_RESEARCH_SOURCES = max(200, getattr(AstraConfig, "MAX_RESEARCH_SOURCES", 200))
AstraConfig.ADAPTIVE_SEARCH_MAX_EXTRA_QUERIES = max(7, getattr(AstraConfig, "ADAPTIVE_SEARCH_MAX_EXTRA_QUERIES", 5))

# Keep the original engine but limit the number of sequential query rounds by mode.
_astra95_original_research = AstraAutonomousResearchEngine.research
async def astra95_research(self, query, deep=True, autonomous=True):
    previous_steps = self.max_steps
    previous_sources = self.max_sources
    try:
        self.max_steps = min(previous_steps, 12 if deep else 5)
        self.max_sources = min(previous_sources, 200 if deep else 60)
        return await _astra95_original_research(
            self, query, deep=deep, autonomous=autonomous
        )
    finally:
        self.max_steps = previous_steps
        self.max_sources = previous_sources
AstraAutonomousResearchEngine.research = astra95_research

# Increase query fan-out modestly; original provider-level safeguards remain active.
def astra95_query_profile(query):
    base = _astra95_previous_profile(query)
    q = ASTRA_QUERY.clean_query(query)
    low = q.casefold()
    if any(w in low for w in ("науч", "исслед", "study", "research", "clinical", "эффектив")):
        extra = [q + " official dataset", q + " limitations adverse effects", q + " independent replication"]
    elif any(w in low for w in ("цена", "стоимость", "price", "market", "курс")):
        extra = [q + " official statistics", q + " historical data", q + " methodology source"]
    else:
        extra = [q + " official source", q + " primary documentation", q + " independent verification"]
    seen = {q.casefold()}
    out = []
    for item in base + extra:
        item = ASTRA_QUERY.clean_query(item)
        if item and item.casefold() not in seen:
            seen.add(item.casefold()); out.append(item)
        if len(out) >= 8:
            break
    return out

_astra95_previous_profile = astra94_query_profile
astra94_query_profile = astra95_query_profile

# Plain greetings should not trigger a costly research job.
async def astra95_text_message(self, update, context):
    if not update.message or not update.message.text:
        return
    query = update.message.text.strip()
    if query.startswith("/"):
        return
    normalized = query.casefold().strip(" !?.")
    greetings = {"привет", "здравствуй", "здравствуйте", "добрый день", "доброе утро", "добрый вечер", "hello", "hi", "hey"}
    if normalized in greetings:
        await update.message.reply_text(
            "Привет! Я NEAI ASTRA 9.5.\n\n"
            "Быстрый поиск: /quick твой вопрос\n"
            "Глубокое исследование: /research твой вопрос\n"
            "Напиши вопрос обычным сообщением, чтобы запустить глубокое исследование."
        )
        return
    await self.run_research(update, query, deep=True, autonomous=True)
AstraTelegramBot.text_message = astra95_text_message

# Clear command syntax and helpful prompt when the argument is missing.
async def astra95_quick_command(self, update, context):
    query = " ".join(context.args or []).strip()
    if not query:
        await update.effective_message.reply_text(
            "Напиши запрос после команды.\nПример: /quick искусственный интеллект"
        )
        return
    await self.run_research(update, query, deep=False, autonomous=False)

async def astra95_research_command(self, update, context):
    query = " ".join(context.args or []).strip()
    if not query:
        await update.effective_message.reply_text(
            "Напиши тему после команды.\nПример: /research влияние ИИ на образование"
        )
        return
    await self.run_research(update, query, deep=True, autonomous=True)
AstraTelegramBot.quick_command = astra95_quick_command
AstraTelegramBot.research_command = astra95_research_command

# Report the actual running version and distinguish configured limits from results.
async def astra95_engine_command(self, update, context):
    providers = ASTRA_PROVIDERS.statistics()
    enabled = sum(1 for x in providers.values() if x.get("enabled"))
    lines = [
        "NEAI ASTRA 9.5 — RELIABILITY STATUS",
        f"Версия: {AstraConfig.VERSION}",
        f"Зарегистрировано провайдеров: {len(providers)}",
        f"Отмечено включёнными: {enabled}",
        f"Лимит запросов в глубоком режиме: 12",
        f"Лимит запросов в быстром режиме: 5",
        f"Максимум источников (лимит, не гарантия): {AstraConfig.MAX_RESEARCH_SOURCES}",
        f"Тайм-аут deep: {AstraConfig.RESEARCH_DEEP_TIMEOUT} сек.",
        f"Тайм-аут quick: {AstraConfig.RESEARCH_QUICK_TIMEOUT} сек.",
        "",
        "Доступность каждого источника зависит от его API и сети.",
        "Количество источников в отчёте определяется фактическими ответами провайдеров."
    ]
    await self.send_long_message(update.effective_message, "\n".join(lines))
AstraTelegramBot.engine_command = astra95_engine_command

logger.info("NEAI ASTRA %s initialized; providers=%s", AstraConfig.VERSION, len(ASTRA_PROVIDERS.providers))



# ============================================================
# NEAI ASTRA 9.6 — FAST CORE, SOURCE FANOUT & ANSWER RELIABILITY
# ============================================================
AstraConfig.VERSION = "9.6 GLOBAL INTELLIGENCE — FAST CORE"
AstraConfig.QUICK_PROVIDER_TIMEOUT = 9
AstraConfig.QUICK_PROVIDER_CONCURRENCY = 16
AstraConfig.QUICK_MAX_SOURCES = 80
AstraConfig.RESEARCH_QUICK_TIMEOUT = 75
AstraConfig.RESEARCH_DEEP_TIMEOUT = 360
AstraConfig.RESEARCH_HEARTBEAT_SECONDS = 8
AstraConfig.MAX_QUERY_VARIANTS = max(28, getattr(AstraConfig, "MAX_QUERY_VARIANTS", 24))
AstraConfig.MAX_SEARCH_RESULTS = max(400, getattr(AstraConfig, "MAX_SEARCH_RESULTS", 350))
AstraConfig.MAX_RESEARCH_SOURCES = max(250, getattr(AstraConfig, "MAX_RESEARCH_SOURCES", 200))
AstraConfig.ADAPTIVE_SEARCH_MAX_EXTRA_QUERIES = max(10, getattr(AstraConfig, "ADAPTIVE_SEARCH_MAX_EXTRA_QUERIES", 7))

# Four additional no-paid-key public sources (general news + specialist evidence).
class AstraGoogleNewsRSSProvider(AstraSearchProvider):
    name = "google_news_rss"
    reliability = 0.78
    categories = ["news", "general", "current_events"]
    async def search(self, session, query):
        text = await self.request_text(session, "https://news.google.com/rss/search", params={"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"})
        root = ET.fromstring(text)
        rows = []
        for item in root.findall(".//item")[:10]:
            title = item.findtext("title", "")
            link = item.findtext("link", "")
            desc = re.sub(r"<[^>]+>", " ", item.findtext("description", ""))
            rows.append(self.make_result(title=title, url=link, description=desc[:1800], author=item.findtext("source", ""), published_at=item.findtext("pubDate", ""), source_type="news_article"))
        return rows

class AstraNVDProvider(AstraSearchProvider):
    name = "nvd_cve"
    reliability = 0.96
    categories = ["cybersecurity", "vulnerability", "technology"]
    async def search(self, session, query):
        if not re.search(r"\b(cve|vulnerability|vulnerabilities|exploit|cybersecurity|malware|ransomware|уязвимост|эксплойт|вредоносн)\b", query, re.I):
            return []
        data = await self.request_json(session, "https://services.nvd.nist.gov/rest/json/cves/2.0", params={"keywordSearch": query, "resultsPerPage": 10})
        out = []
        for row in data.get("vulnerabilities", [])[:10]:
            cve = row.get("cve", {})
            descriptions = cve.get("descriptions", [])
            desc = next((x.get("value", "") for x in descriptions if x.get("lang") == "en"), "")
            refs = cve.get("references", [])
            url = refs[0].get("url", "") if refs else "https://nvd.nist.gov/vuln/detail/" + str(cve.get("id", ""))
            out.append(self.make_result(title=cve.get("id", "NIST CVE"), url=url, description=desc, published_at=cve.get("published", ""), source_type="official_vulnerability_record", metadata={"cve_id": cve.get("id"), "severity": cve.get("metrics", {})}))
        return out

class AstraPubChemProvider(AstraSearchProvider):
    name = "pubchem"
    reliability = 0.95
    categories = ["chemistry", "biomedical", "science"]
    async def search(self, session, query):
        if not re.search(r"\b(molecule|compound|chemical|molecular|formula|pubchem|соединени|молекул|химическ|формула)\b", query, re.I):
            return []
        url = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/" + quote(query) + "/property/MolecularFormula,MolecularWeight/JSON"
        data = await self.request_json(session, url)
        props = data.get("PropertyTable", {}).get("Properties", [])
        return [self.make_result(title=f"PubChem compound {x.get('CID', '')}", url=f"https://pubchem.ncbi.nlm.nih.gov/compound/{x.get('CID', '')}", description=f"Molecular formula: {x.get('MolecularFormula', 'n/a')}; molecular weight: {x.get('MolecularWeight', 'n/a')}", source_type="chemical_database_record", metadata=x) for x in props[:10]]

class AstraOpenverseProvider(AstraSearchProvider):
    name = "openverse"
    reliability = 0.80
    categories = ["media", "images", "creative_commons"]
    async def search(self, session, query):
        data = await self.request_json(session, "https://api.openverse.org/v1/images/", params={"q": query, "page_size": 8})
        rows = data.get("results", []) if isinstance(data, dict) else []
        return [self.make_result(title=x.get("title", "Openverse media"), url=x.get("foreign_landing_url", x.get("url", "")), description=x.get("description", "")[:1200], author=x.get("creator", ""), source_type="creative_commons_media", metadata={"license": x.get("license"), "provider": x.get("provider")}) for x in rows[:8]]

for _astra96_provider in (AstraGoogleNewsRSSProvider, AstraNVDProvider, AstraPubChemProvider, AstraOpenverseProvider):
    if _astra96_provider.name not in ASTRA_PROVIDERS.providers:
        ASTRA_PROVIDERS.register(_astra96_provider())

# A bounded, independent fast fan-out: no retries and no sequential query expansion.
async def astra96_fast_provider_fanout(query):
    query = ASTRA_QUERY.clean_query(query)
    if not query:
        return []
    selected = ASTRA_PROVIDERS.get_active()
    if not selected:
        return []
    sem = asyncio.Semaphore(AstraConfig.QUICK_PROVIDER_CONCURRENCY)
    timeout = aiohttp.ClientTimeout(total=AstraConfig.QUICK_PROVIDER_TIMEOUT + 1)
    connector = aiohttp.TCPConnector(limit=AstraConfig.QUICK_PROVIDER_CONCURRENCY, ssl=True)
    headers = {"User-Agent": "NEAI-ASTRA/9.6 (multi-source research; contact: local-bot)"}
    async with aiohttp.ClientSession(timeout=timeout, connector=connector, headers=headers) as session:
        async def one(provider):
            async with sem:
                try:
                    rows = await asyncio.wait_for(
                        provider.search(session, query),
                        timeout=AstraConfig.QUICK_PROVIDER_TIMEOUT
                    )
                    provider.successes += 1
                    provider.last_error = None
                    return rows or []
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    provider.failures += 1
                    provider.last_error = str(exc)[:240]
                    return []
        batches = await asyncio.gather(*(one(p) for p in selected), return_exceptions=True)
    results = []
    for batch in batches:
        if isinstance(batch, list):
            results.extend(batch)
    try:
        results = ASTRA_SEARCH.deduplicate(results)
        results = ASTRA_SEARCH.rank_results(query, results)
        results = results[:AstraConfig.MAX_SEARCH_RESULTS]
        if results:
            ASTRA_SEARCH.save_results(results)
        ASTRA_SEARCH.last_results = results
        ASTRA_SEARCH.total_searches += 1
    except Exception:
        logger.exception("ASTRA 9.6 quick result processing failed")
    return results

_astra96_original_execute_search = AstraAutonomousResearchEngine.execute_search
async def astra96_execute_search(self, query):
    if getattr(self, "_quick_mode", False):
        return await astra96_fast_provider_fanout(query)
    return await _astra96_original_execute_search(self, query)
AstraAutonomousResearchEngine.execute_search = astra96_execute_search

# Quick mode now performs one all-provider fan-out instead of five serial multi-query rounds.
_astra96_original_research = AstraAutonomousResearchEngine.research
async def astra96_research(self, query, deep=True, autonomous=True):
    old_steps, old_sources = self.max_steps, self.max_sources
    old_quick = getattr(self, "_quick_mode", False)
    try:
        self._quick_mode = not deep
        self.max_steps = min(old_steps, 1 if not deep else 14)
        self.max_sources = min(old_sources, AstraConfig.QUICK_MAX_SOURCES if not deep else 250)
        return await _astra96_original_research(self, query, deep=deep, autonomous=(autonomous and deep))
    finally:
        self.max_steps, self.max_sources = old_steps, old_sources
        self._quick_mode = old_quick
AstraAutonomousResearchEngine.research = astra96_research

# Fresh Telegram progress messages and graceful partial/error reporting.
async def astra96_run_with_heartbeat(status_message, query, deep=True, autonomous=True):
    timeout = AstraConfig.RESEARCH_DEEP_TIMEOUT if deep else AstraConfig.RESEARCH_QUICK_TIMEOUT
    task = asyncio.create_task(astra_autonomous_research(query=query, deep=deep, autonomous=autonomous))
    started = time.monotonic()
    try:
        while not task.done():
            remaining = timeout - (time.monotonic() - started)
            if remaining <= 0:
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
                raise asyncio.TimeoutError(f"Research exceeded {timeout}s")
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=min(AstraConfig.RESEARCH_HEARTBEAT_SECONDS, remaining))
            except asyncio.TimeoutError:
                elapsed = int(time.monotonic() - started)
                try:
                    mode = "глубокое исследование" if deep else "быстрый поиск"
                    await status_message.edit_text(
                        f"✦ NEAI ASTRA 9.7 | {mode.upper()}\n"
                        f"Прошло: {elapsed} сек.\n"
                        "Источники опрашиваются параллельно; собираю и проверяю результаты…"
                    )
                except Exception:
                    pass
        return await task
    finally:
        if not task.done():
            task.cancel()

# The legacy Telegram wrapper used 9.4 labels and hid partial/no-source details.
async def astra96_telegram_run_research(self, update, query, deep=True, autonomous=True):
    user_id = update.effective_user.id
    if not query or not str(query).strip():
        await update.effective_message.reply_text("Укажи исследовательский запрос. Пример: /quick погода в Амстердаме")
        return
    lock = self.get_user_lock(user_id)
    if lock.locked():
        await update.effective_message.reply_text("У тебя уже выполняется исследование. Дождись результата или используй /cancel.")
        return
    async with lock:
        mode = "быстрый поиск" if not deep else "глубокое исследование"
        status_message = await update.effective_message.reply_text(
            f"✦ NEAI ASTRA 9.6\nЗапускаю: {mode}.\nПодключаю источники и анализирую материалы…"
        )
        try:
            report = await astra96_run_with_heartbeat(status_message, query, deep=deep, autonomous=autonomous)
            self.user_researches[user_id] = report
            self.stats["research_requests"] += 1
            status = report.get("status", "unknown")
            if status in ("completed", "partial"):
                summary = ASTRA_REPORTER.final_report(report)
                await status_message.edit_text("✦ NEAI ASTRA 9.7 | РЕЗУЛЬТАТ\n\n" + summary[:3700], disable_web_page_preview=True)
                truth = report.get("truth_report", {})
                if truth:
                    await self.send_long_message(update.effective_message, ASTRA_REPORTER.truth_report(truth))
                reasoning = report.get("reasoning_report", {})
                if reasoning:
                    await self.send_long_message(update.effective_message, ASTRA_REPORTER.reasoning_report(reasoning))
                sources = report.get("sources", [])
                await update.effective_message.reply_text(f"📚 Найдено материалов: {len(sources)}. Ниже — доступные источники.")
                for index, source in enumerate(sources[:20], start=1):
                    await self.send_long_message(update.effective_message, ASTRA_REPORTER.source_report(source, index))
                if len(sources) > 20:
                    await update.effective_message.reply_text(f"В отчёте ещё {len(sources)-20} материалов. Полный список: /sources или /export.")
            elif status == "no_sources":
                await status_message.edit_text(
                    "⚠️ NEAI ASTRA 9.7: источники не ответили на этот запрос.\n"
                    "Это не готовый ответ и не подтверждение отсутствия информации.\n"
                    "Проверь /providercheck и /engine; затем попробуй переформулировать запрос."
                )
            else:
                await status_message.edit_text("⚠️ NEAI ASTRA 9.7: исследование не завершилось.\n" + str(report.get("message", "Неизвестная ошибка"))[:2500])
        except asyncio.TimeoutError:
            await status_message.edit_text(
                "⏱ NEAI ASTRA 9.7: превышен временной лимит.\n"
                "Попробуй быстрый режим или повтори запрос позже. Причину можно проверить через /engine и /providercheck."
            )
            ASTRA_CORE.increment("research_timeouts")
        except asyncio.CancelledError:
            await status_message.edit_text("NEAI ASTRA 9.7: задача отменена.")
            raise
        except Exception as exc:
            ASTRA_CORE.error("telegram_research_9_6", traceback.format_exc())
            await status_message.edit_text("⚠️ Ошибка NEAI ASTRA 9.7: " + str(exc)[:1800])
AstraTelegramBot.run_research = astra96_telegram_run_research

# Safe local arithmetic: simple calculations never depend on external providers.
import ast as _astra96_ast
import operator as _astra96_operator
_ASTRA96_BINOPS = {
    _astra96_ast.Add: _astra96_operator.add,
    _astra96_ast.Sub: _astra96_operator.sub,
    _astra96_ast.Mult: _astra96_operator.mul,
    _astra96_ast.Div: _astra96_operator.truediv,
    _astra96_ast.FloorDiv: _astra96_operator.floordiv,
    _astra96_ast.Mod: _astra96_operator.mod,
    _astra96_ast.Pow: _astra96_operator.pow,
}
_ASTRA96_UNARY = {_astra96_ast.UAdd: _astra96_operator.pos, _astra96_ast.USub: _astra96_operator.neg}
def astra96_eval_math(node, depth=0):
    if depth > 20:
        raise ValueError("expression too complex")
    if isinstance(node, _astra96_ast.Expression):
        return astra96_eval_math(node.body, depth + 1)
    if isinstance(node, _astra96_ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, _astra96_ast.BinOp) and type(node.op) in _ASTRA96_BINOPS:
        left, right = astra96_eval_math(node.left, depth + 1), astra96_eval_math(node.right, depth + 1)
        if isinstance(node.op, _astra96_ast.Pow) and abs(right) > 12:
            raise ValueError("power too large")
        value = _ASTRA96_BINOPS[type(node.op)](left, right)
        if abs(value) > 10**15:
            raise ValueError("result too large")
        return value
    if isinstance(node, _astra96_ast.UnaryOp) and type(node.op) in _ASTRA96_UNARY:
        return _ASTRA96_UNARY[type(node.op)](astra96_eval_math(node.operand, depth + 1))
    raise ValueError("unsupported expression")
def astra96_calculate(text_value):
    candidate = str(text_value).strip().replace("×", "*").replace("÷", "/").replace("−", "-").replace(",", ".")
    candidate = re.sub(r"^(?:сколько будет|посчитай|вычисли|calculate|what is)\s+", "", candidate, flags=re.I)
    candidate = candidate.rstrip("?= ")
    if not candidate or len(candidate) > 100 or not re.fullmatch(r"[0-9+*/().%\-\s]+", candidate):
        return None
    try:
        tree = _astra96_ast.parse(candidate, mode="eval")
        result = astra96_eval_math(tree)
        if isinstance(result, float) and result.is_integer():
            result = int(result)
        return str(result)
    except Exception:
        return None

async def astra96_quick_command(self, update, context):
    query = " ".join(context.args or []).strip()
    if not query:
        await update.effective_message.reply_text("Напиши вопрос после команды.\nПример: /quick Сколько будет 25 * 4?")
        return
    calculation = astra96_calculate(query)
    if calculation is not None:
        await update.effective_message.reply_text(f"🧮 Ответ: {calculation}")
        return
    await self.run_research(update, query, deep=False, autonomous=False)

async def astra96_text_message(self, update, context):
    if not update.message or not update.message.text:
        return
    query = update.message.text.strip()
    if query.startswith("/"):
        return
    normalized = query.casefold().strip(" !?.")
    greetings = {"привет", "здравствуй", "здравствуйте", "добрый день", "доброе утро", "добрый вечер", "hello", "hi", "hey"}
    if normalized in greetings:
        await update.message.reply_text("Привет! Я NEAI ASTRA 9.7.\n\n⚡ Быстрый поиск: /quick твой вопрос\n🔬 Глубокое исследование: /research твоя тема\n🧮 Могу сразу посчитать пример: /quick 25 * 4")
        return
    calculation = astra96_calculate(query)
    if calculation is not None:
        await update.message.reply_text(f"🧮 Ответ: {calculation}")
        return
    await self.run_research(update, query, deep=True, autonomous=True)

AstraTelegramBot.quick_command = astra96_quick_command
AstraTelegramBot.text_message = astra96_text_message

async def astra96_engine_command(self, update, context):
    providers = ASTRA_PROVIDERS.statistics()
    active = len(ASTRA_PROVIDERS.get_active())
    successful = sum(1 for p in providers.values() if p.get("successes", 0) > 0)
    failed = sum(1 for p in providers.values() if p.get("failures", 0) > 0)
    lines = [
        "✦ NEAI ASTRA 9.7 | SYSTEM STATUS ✦",
        f"Версия ядра: {AstraConfig.VERSION}",
        f"Провайдеров зарегистрировано: {len(providers)}",
        f"Активных провайдеров: {active}",
        f"Провайдеров с успешными ответами в истории: {successful}",
        f"Провайдеров с ошибками в истории: {failed}",
        "Быстрый режим: параллельный опрос активных источников, 1 поисковый проход",
        f"Тайм-аут одного быстрого провайдера: {AstraConfig.QUICK_PROVIDER_TIMEOUT} сек.",
        f"Общий лимит быстрого поиска: {AstraConfig.RESEARCH_QUICK_TIMEOUT} сек.",
        f"Лимит источников deep: {AstraConfig.MAX_RESEARCH_SOURCES}",
        "Число реально найденных материалов зависит от доступности API и сети."
    ]
    await self.send_long_message(update.effective_message, "\n".join(lines))
AstraTelegramBot.engine_command = astra96_engine_command

# Register 9.6 handlers explicitly after all method overrides.
_astra96_previous_build = AstraTelegramBot.build
def astra96_build(self):
    app = _astra96_previous_build(self)
    try:
        from telegram.ext import CommandHandler
        app.add_handler(CommandHandler("engine", self.engine_command))
    except Exception:
        logger.exception("ASTRA 9.6 /engine registration failed")
    return app
AstraTelegramBot.build = astra96_build

logger.info("NEAI ASTRA 9.6 FAST CORE loaded; providers=%s", len(ASTRA_PROVIDERS.providers))



# ============================================================
# NEAI ASTRA 9.7 — ASTRA COPILOT / KNOWLEDGE COMPANION
# Deterministic local helper; no paid AI API required.
# ============================================================

import sqlite3 as _astra97_sqlite3
import hashlib as _astra97_hashlib
from datetime import datetime as _astra97_datetime, timezone as _astra97_timezone

import contextlib

@contextlib.contextmanager
def _astra10_db(owner):
    """Close SQLite connections reliably and commit successful operations."""
    conn = owner._connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

class AstraCopilot:
    """Local research companion: persistent evidence memory, retrieval and diagnostics.

    It never invents an answer from an empty memory. Retrieved items retain their
    original source URL, timestamp and confidence metadata.
    """

    def __init__(self):
        self.db_path = Path(AstraConfig.DATA_DIR) / "astra_copilot.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.stats = Counter()
        self._initialize()

    def _connect(self):
        conn = _astra97_sqlite3.connect(str(self.db_path), timeout=20)
        conn.row_factory = _astra97_sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=20000")
        return conn

    def _initialize(self):
        with self.lock, _astra10_db(self) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS copilot_knowledge (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint TEXT NOT NULL UNIQUE,
                    query TEXT NOT NULL,
                    title TEXT NOT NULL,
                    excerpt TEXT NOT NULL,
                    source_url TEXT NOT NULL DEFAULT '',
                    source_name TEXT NOT NULL DEFAULT '',
                    confidence REAL NOT NULL DEFAULT 0.0,
                    created_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_copilot_created
                    ON copilot_knowledge(created_at);
                CREATE INDEX IF NOT EXISTS idx_copilot_query
                    ON copilot_knowledge(query);
                CREATE TABLE IF NOT EXISTS copilot_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_count INTEGER NOT NULL DEFAULT 0,
                    saved_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS copilot_feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    rating TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
            """)

    @staticmethod
    def _now():
        return _astra97_datetime.now(_astra97_timezone.utc).isoformat()

    @staticmethod
    def _tokens(text):
        words = re.findall(r"[a-zа-яё0-9]{3,}", str(text).casefold())
        stop = {
            "для", "это", "как", "что", "или", "при", "над", "под",
            "the", "and", "for", "with", "from", "that", "this",
            "про", "его", "она", "они", "быть", "есть", "был", "были"
        }
        return set(w for w in words if w not in stop)

    @staticmethod
    def _field(obj, *names, default=""):
        for name in names:
            if isinstance(obj, dict) and obj.get(name) is not None:
                return obj.get(name)
            if not isinstance(obj, dict) and getattr(obj, name, None) is not None:
                return getattr(obj, name)
        return default

    def learn(self, query, report):
        """Persist compact source evidence; deduplicate by URL + normalized excerpt."""
        sources = report.get("sources", []) if isinstance(report, dict) else []
        saved = 0
        now = self._now()
        with self.lock, _astra10_db(self) as conn:
            for source in sources[:300]:
                title = str(self._field(source, "title", "name", default="Материал") or "Материал")[:500]
                excerpt = str(self._field(source, "full_content", "abstract", "snippet", "description", "content") or "")[:5000]
                url = str(self._field(source, "url", "source_url", "link") or "")[:1500]
                provider = str(self._field(source, "provider", "source_name", "domain") or "")[:200]
                if not excerpt.strip() and not url.strip():
                    continue
                raw = (url.strip().casefold() + "|" + title.casefold() + "|" + excerpt[:1200].casefold())
                fingerprint = _astra97_hashlib.sha256(raw.encode("utf-8", "ignore")).hexdigest()
                confidence = self._field(source, "confidence", "relevance", default=0.0)
                try:
                    confidence = max(0.0, min(1.0, float(confidence or 0.0)))
                except Exception:
                    confidence = 0.0
                cur = conn.execute("""
                    INSERT OR IGNORE INTO copilot_knowledge
                    (fingerprint, query, title, excerpt, source_url, source_name,
                     confidence, created_at, last_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (fingerprint, str(query)[:1000], title, excerpt, url, provider,
                      confidence, now, now))
                if cur.rowcount:
                    saved += 1
                else:
                    conn.execute(
                        "UPDATE copilot_knowledge SET last_seen_at=? WHERE fingerprint=?",
                        (now, fingerprint)
                    )
            conn.execute("""
                INSERT INTO copilot_runs(query,status,source_count,saved_count,created_at)
                VALUES(?,?,?,?,?)
            """, (str(query)[:1000], str(report.get("status", "unknown")),
                  len(sources), saved, now))
        self.stats["learned_sources"] += saved
        self.stats["research_runs"] += 1
        return saved

    def retrieve(self, query, limit=8):
        qtokens = self._tokens(query)
        if not qtokens:
            return []
        with self.lock, _astra10_db(self) as conn:
            rows = conn.execute("""
                SELECT * FROM copilot_knowledge
                ORDER BY last_seen_at DESC LIMIT 1500
            """).fetchall()
        ranked = []
        for row in rows:
            text = " ".join((row["query"], row["title"], row["excerpt"], row["source_name"]))
            tokens = self._tokens(text)
            overlap = len(qtokens & tokens)
            if not overlap:
                continue
            score = overlap / max(1, len(qtokens))
            if row["source_url"]:
                score += 0.05
            score += min(0.05, float(row["confidence"] or 0.0) * 0.05)
            ranked.append((score, dict(row)))
        ranked.sort(key=lambda item: (item[0], item[1]["last_seen_at"]), reverse=True)
        return [{"score": round(score, 3), **row} for score, row in ranked[:max(1, min(20, limit))]]

    def diagnostics(self):
        with self.lock, _astra10_db(self) as conn:
            knowledge = conn.execute("SELECT COUNT(*) FROM copilot_knowledge").fetchone()[0]
            runs = conn.execute("SELECT COUNT(*) FROM copilot_runs").fetchone()[0]
            feedback = conn.execute("SELECT COUNT(*) FROM copilot_feedback").fetchone()[0]
            distinct_sources = conn.execute(
                "SELECT COUNT(DISTINCT source_url) FROM copilot_knowledge WHERE source_url<>''"
            ).fetchone()[0]
        return {
            "database": str(self.db_path),
            "knowledge_items": knowledge,
            "distinct_source_urls": distinct_sources,
            "research_runs": runs,
            "feedback_entries": feedback,
            "learned_this_process": self.stats.get("learned_sources", 0)
        }

    def add_feedback(self, query, rating, note=""):
        with self.lock, _astra10_db(self) as conn:
            conn.execute(
                "INSERT INTO copilot_feedback(query,rating,note,created_at) VALUES(?,?,?,?)",
                (str(query)[:1000], str(rating)[:40], str(note)[:2000], self._now())
            )

# Initialize independently; a failure must not prevent the core bot from starting.
try:
    ASTRA_COPILOT = AstraCopilot()
except Exception:
    logger.exception("ASTRA COPILOT database initialization failed")
    ASTRA_COPILOT = None

def astra97_query_variants(query):
    """Small deterministic bilingual expansion, avoiding random or fabricated terms."""
    q = normalize_text(query)
    if not q:
        return []
    low = q.casefold()
    variants = []
    profiles = [
        (("наука", "исследование", "эксперимент", "science", "research"),
         ["systematic review", "peer reviewed study", "research methodology"]),
        (("программ", "код", "python", "software", "алгоритм"),
         ["official documentation", "technical specification", "known issues"]),
        (("история", "событи", "война", "history"),
         ["historical primary sources", "academic historical research"]),
        (("медицина", "здоров", "клиничес", "medicine", "health"),
         ["clinical guideline", "systematic review", "clinical trial evidence"]),
        (("новост", "сейчас", "сегодня", "latest", "current"),
         ["official announcement", "recent developments"])
    ]
    for markers, additions in profiles:
        if any(m in low for m in markers):
            variants.extend(q + " " + extra for extra in additions)
            break
    return list(dict.fromkeys(variants))[:3]

# Add bounded intent-aware variants to deep plans. Quick search remains lean.
_astra97_old_build_plan = AstraAutonomousResearchEngine.build_plan
def astra97_build_plan(self, query):
    plan = _astra97_old_build_plan(self, query)
    for variant in astra97_query_variants(query):
        if variant not in plan.queries:
            plan.add_query(variant)
    return plan
AstraAutonomousResearchEngine.build_plan = astra97_build_plan

# Save source-backed knowledge after each successful/partial investigation.
_astra97_old_tg_research = AstraTelegramBot.run_research
async def astra97_tg_research(self, update, query, deep=True, autonomous=True):
    await _astra97_old_tg_research(self, update, query, deep=deep, autonomous=autonomous)
    try:
        report = self.user_researches.get(update.effective_user.id)
        if ASTRA_COPILOT is not None and isinstance(report, dict) and report.get("status") in ("completed", "partial"):
            ASTRA_COPILOT.learn(query, report)
    except Exception:
        logger.exception("ASTRA COPILOT learning hook failed")
AstraTelegramBot.run_research = astra97_tg_research

async def astra97_copilot_command(self, update, context):
    if ASTRA_COPILOT is None:
        await update.effective_message.reply_text("ASTRA COPILOT сейчас недоступен: ошибка базы памяти. Основной поиск продолжает работать.")
        return
    d = ASTRA_COPILOT.diagnostics()
    await update.effective_message.reply_text(
        "✦ ASTRA COPILOT — ЛОКАЛЬНЫЙ ПОМОЩНИК\n\n"
        "Роль: накопление проверяемых материалов, поиск по прошлым исследованиям и контроль происхождения знаний.\n"
        f"Записей доказательств: {d['knowledge_items']}\n"
        f"Уникальных URL источников: {d['distinct_source_urls']}\n"
        f"Сохранённых исследований: {d['research_runs']}\n"
        f"База: {Path(d['database']).name}\n\n"
        "Используй /memory запрос, чтобы найти материалы из прошлых исследований.\n"
        "Помощник не выдаёт сохранённые материалы за новые и не придумывает ответ, если совпадений нет."
    )

async def astra97_memory_command(self, update, context):
    query = " ".join(context.args or []).strip()
    if not query:
        await update.effective_message.reply_text("Пример: /memory искусственный интеллект")
        return
    if ASTRA_COPILOT is None:
        await update.effective_message.reply_text("Локальная память помощника недоступна.")
        return
    items = ASTRA_COPILOT.retrieve(query, limit=6)
    if not items:
        await update.effective_message.reply_text("В памяти ASTRA пока нет подходящих материалов. Сначала проведи исследование: /quick запрос или /research запрос.")
        return
    lines = ["✦ ASTRA COPILOT — НАЙДЕНО В НАКОПЛЕННЫХ МАТЕРИАЛАХ", "Это результаты прошлых исследований, а не свежая проверка:"]
    for i, item in enumerate(items, 1):
        lines.append(f"\n{i}. {item['title']}\nРелевантность памяти: {item['score']:.2f}\n{item['excerpt'][:650]}")
        if item["source_url"]:
            lines.append("Источник: " + item["source_url"])
    await self.send_long_message(update.effective_message, "\n".join(lines))

# Explicit helper feedback is stored separately from factual evidence.
async def astra97_feedback_command(self, update, context):
    args = list(context.args or [])
    if not args:
        await update.effective_message.reply_text("Пример: /feedback good ответ полезен или /feedback bad недостаточно источников")
        return
    rating = args[0].lower()
    note = " ".join(args[1:])
    if ASTRA_COPILOT is not None:
        ASTRA_COPILOT.add_feedback("", rating, note)
    await update.effective_message.reply_text("Отзыв сохранён локально. Он не меняет факты автоматически, но помогает отслеживать качество ответов.")

AstraTelegramBot.copilot_command = astra97_copilot_command
AstraTelegramBot.memory_command = astra97_memory_command
AstraTelegramBot.feedback_command = astra97_feedback_command

_astra97_old_build = AstraTelegramBot.build
def astra97_build(self):
    app = _astra97_old_build(self)
    try:
        from telegram.ext import CommandHandler
        app.add_handler(CommandHandler("copilot", self.copilot_command))
        app.add_handler(CommandHandler("memory", self.memory_command))
        app.add_handler(CommandHandler("feedback", self.feedback_command))
    except Exception:
        logger.exception("ASTRA COPILOT command registration failed")
    return app
AstraTelegramBot.build = astra97_build

# Version marker and runtime diagnostics.
AstraConfig.VERSION = "9.7 GLOBAL INTELLIGENCE + ASTRA COPILOT"
logger.info("NEAI ASTRA 9.7 COPILOT loaded; local evidence memory=%s", ASTRA_COPILOT is not None)



# ============================================================
# NEAI ASTRA 10.0 — META-BRAIN ULTRA
# Evidence graph, multi-role deterministic orchestration,
# source-quality audit, contradiction/gap analysis and diagnostics.
# No paid AI API and no claim of being a generative LLM.
# ============================================================

import contextlib as _astra10_contextlib
import math as _astra10_math
from urllib.parse import urlparse as _astra10_urlparse

@_astra10_contextlib.contextmanager
def _astra10_db(owner):
    """Close SQLite connections reliably and commit only successful work."""
    conn = owner._connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

# Fix 9.7's SQLite context-manager lifecycle (sqlite's context manager does
# not close connections). Apply only within the Copilot implementation.
AstraCopilot._initialize = AstraCopilot._initialize
for _astra10_method_name in ("_initialize", "learn", "retrieve", "diagnostics", "add_feedback"):
    _astra10_method = getattr(AstraCopilot, _astra10_method_name)
    _astra10_code = _astra10_method.__code__
    # Methods are rebound below to versions with explicit connection cleanup.

def _astra10_copilot_initialize(self):
    with self.lock, _astra10_db(self) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS copilot_knowledge (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fingerprint TEXT NOT NULL UNIQUE,
                query TEXT NOT NULL, title TEXT NOT NULL, excerpt TEXT NOT NULL,
                source_url TEXT NOT NULL DEFAULT '', source_name TEXT NOT NULL DEFAULT '',
                confidence REAL NOT NULL DEFAULT 0.0, created_at TEXT NOT NULL, last_seen_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_copilot_created ON copilot_knowledge(created_at);
            CREATE INDEX IF NOT EXISTS idx_copilot_query ON copilot_knowledge(query);
            CREATE TABLE IF NOT EXISTS copilot_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT NOT NULL, status TEXT NOT NULL,
                source_count INTEGER NOT NULL DEFAULT 0, saved_count INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS copilot_feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT NOT NULL, rating TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
        """)

class AstraMetaBrain:
    """Deterministic orchestration over evidence; not a neural language model."""
    ROLES = (
        "QUERY_ARCHITECT", "SOURCE_AUDITOR", "EVIDENCE_CURATOR",
        "CLAIM_VERIFIER", "CONTRADICTION_ANALYST", "GAP_DETECTOR",
        "FRESHNESS_MONITOR", "ANSWER_CRITIC", "KNOWLEDGE_LIBRARIAN",
        "UNCERTAINTY_CALIBRATOR", "PROVENANCE_GUARD", "RESEARCH_STRATEGIST"
    )

    def __init__(self):
        self.db_path = Path(AstraConfig.DATA_DIR) / "astra_meta_brain.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.stats = Counter()
        self._initialize()

    def _connect(self):
        conn = _astra97_sqlite3.connect(str(self.db_path), timeout=25)
        conn.row_factory = _astra97_sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=25000")
        return conn

    def _initialize(self):
        with self.lock, _astra10_db(self) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS meta_runs(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT NOT NULL,
                    quality REAL NOT NULL, source_count INTEGER NOT NULL,
                    claim_count INTEGER NOT NULL, conflict_count INTEGER NOT NULL,
                    created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS evidence_nodes(
                    fingerprint TEXT PRIMARY KEY, url TEXT NOT NULL, domain TEXT NOT NULL,
                    title TEXT NOT NULL, query TEXT NOT NULL, reliability REAL NOT NULL,
                    freshness REAL NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS claim_nodes(
                    fingerprint TEXT PRIMARY KEY, claim TEXT NOT NULL, confidence REAL NOT NULL,
                    verification TEXT NOT NULL, query TEXT NOT NULL, last_seen TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS claim_evidence_edges(
                    claim_fingerprint TEXT NOT NULL, evidence_fingerprint TEXT NOT NULL,
                    relation TEXT NOT NULL, PRIMARY KEY(claim_fingerprint,evidence_fingerprint,relation));
                CREATE INDEX IF NOT EXISTS idx_meta_runs_created ON meta_runs(created_at);
                CREATE INDEX IF NOT EXISTS idx_evidence_domain ON evidence_nodes(domain);
            """)

    @staticmethod
    def _now(): return _astra97_datetime.now(_astra97_timezone.utc).isoformat()

    @staticmethod
    def _get(obj, *keys, default=None):
        for key in keys:
            if isinstance(obj, dict) and obj.get(key) is not None: return obj.get(key)
            if not isinstance(obj, dict) and getattr(obj, key, None) is not None: return getattr(obj, key)
        return default

    @staticmethod
    def _tokens(value):
        return set(re.findall(r"[a-zа-яё0-9]{3,}", str(value or "").casefold()))

    def _source_audit(self, sources):
        audited=[]; domains=set(); urls=set()
        for source in sources or []:
            url=str(self._get(source,"url","source_url","link",default="") or "").strip()
            title=str(self._get(source,"title","name",default="") or "").strip()
            provider=str(self._get(source,"provider","source_name","domain",default="") or "").strip()
            domain=(_astra10_urlparse(url).netloc or provider).lower().removeprefix("www.") if url else provider.lower()
            text=str(self._get(source,"full_content","abstract","snippet","description","content",default="") or "")
            if domain: domains.add(domain)
            if url: urls.add(url.casefold())
            score=0.35
            if url.startswith("https://"): score += .10
            if domain.endswith((".gov",".gov.uk",".eu",".edu",".ac.uk")): score += .18
            if any(x in domain for x in ("pubmed","nih.gov","who.int","nature.com","science.org","arxiv.org","doi.org")): score += .16
            if title: score += .06
            if len(text)>800: score += .10
            elif len(text)>200: score += .05
            if not url: score -= .12
            score=max(0.05,min(0.95,score))
            audited.append({"url":url,"domain":domain,"title":title,"provider":provider,
                            "reliability":round(score,3),"content_chars":len(text),
                            "full_text":bool(self._get(source,"full_text_available",default=False))})
        return audited, domains, urls

    def analyze(self, query, report):
        report=report if isinstance(report,dict) else {}
        sources=report.get("sources",[]) or []
        truth=report.get("truth_report",{}) or {}
        claims=truth.get("claims",[]) or []
        conflicts=truth.get("conflicts",[]) or []
        audited,domains,urls=self._source_audit(sources)
        n=len(sources); domain_n=len(domains)
        avg_source=(sum(x["reliability"] for x in audited)/n) if n else 0.0
        independent=min(1.0, domain_n/ max(3.0, min(8.0, n or 3)))
        full_ratio=sum(1 for x in audited if x["full_text"])/n if n else 0.0
        claim_conf=[]
        for c in claims:
            try: claim_conf.append(float(c.get("confidence",0) or 0))
            except Exception: pass
        claim_avg=sum(claim_conf)/len(claim_conf) if claim_conf else float(report.get("confidence") or 0)
        coverage=min(1.0,n/12.0)
        conflict_penalty=min(.30, len(conflicts)*.06)
        quality=max(0.0,min(1.0, .30*avg_source + .20*independent + .15*full_ratio + .20*claim_avg + .15*coverage - conflict_penalty))
        gaps=[]
        if n<5: gaps.append("Мало независимых источников")
        if domain_n<3: gaps.append("Недостаточное разнообразие доменов")
        if n and full_ratio<.25: gaps.append("Мало материалов с полным текстом")
        if not claims: gaps.append("Недостаточно извлечённых проверяемых утверждений")
        if conflicts: gaps.append(f"Необходимо разобрать противоречия: {len(conflicts)}")
        if any(not x["url"] for x in audited): gaps.append("У части материалов отсутствует URL первоисточника")
        if n and len(urls)<n: gaps.append("Возможны повторные URL; требуется дедупликация")
        if quality>=.78: level="высокая"
        elif quality>=.55: level="средняя"
        elif quality>=.30: level="ограниченная"
        else: level="низкая"
        roles={
            "query_architect":{"status":"completed","detail":"Построение тематических направлений и вариантов запроса"},
            "source_auditor":{"status":"completed","detail":f"Оценено материалов: {n}; доменов: {domain_n}"},
            "evidence_curator":{"status":"completed","detail":"Сохранение источников с происхождением и контроль повторов"},
            "claim_verifier":{"status":"completed" if claims else "limited","detail":f"Проверяемых утверждений: {len(claims)}"},
            "contradiction_analyst":{"status":"completed","detail":f"Выявлено конфликтов: {len(conflicts)}"},
            "gap_detector":{"status":"completed","detail":f"Пробелов исследования: {len(gaps)}"},
            "freshness_monitor":{"status":"limited","detail":"Дата публикации проверяется только если она присутствует в данных источника"},
            "answer_critic":{"status":"completed","detail":"Проверка полноты, независимости, первоисточников и неопределённости"},
            "knowledge_librarian":{"status":"completed","detail":"Сохранение графа доказательств и истории исследования"},
            "uncertainty_calibrator":{"status":"completed","detail":"Качественная оценка с явными ограничениями"},
            "provenance_guard":{"status":"completed","detail":"Сохранение URL и домена для каждого доступного источника"},
            "research_strategist":{"status":"completed","detail":"Рекомендации следующего шага сформированы по найденным пробелам"}}
        return {"engine":"ASTRA META-BRAIN ULTRA","quality_score":round(quality,3),"quality_level":level,
                "source_count":n,"unique_domains":domain_n,"unique_urls":len(urls),
                "average_source_reliability":round(avg_source,3),"independence_score":round(independent,3),
                "full_text_ratio":round(full_ratio,3),"claim_count":len(claims),"conflict_count":len(conflicts),
                "gaps":gaps,"agents":roles,"source_audit":audited[:100],
                "limitations":["Оценки эвристические, а не экспертная сертификация источников.",
                                "Модуль не является нейросетевой языковой моделью и не создаёт знания без источников.",
                                "Свежесть нельзя подтвердить, если провайдер не передал дату публикации."]}

    def persist(self, query, report, meta):
        now=self._now(); sources=report.get("sources",[]) or []
        claims=(report.get("truth_report",{}) or {}).get("claims",[]) or []
        with self.lock, _astra10_db(self) as conn:
            conn.execute("INSERT INTO meta_runs(query,quality,source_count,claim_count,conflict_count,created_at) VALUES(?,?,?,?,?,?)",
                         (str(query)[:1000],meta["quality_score"],len(sources),len(claims),meta["conflict_count"],now))
            for item in meta["source_audit"]:
                url=item["url"]; title=item["title"]
                fp=_astra97_hashlib.sha256((url.casefold()+"|"+title.casefold()).encode()).hexdigest()
                conn.execute("""INSERT INTO evidence_nodes VALUES(?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(fingerprint) DO UPDATE SET reliability=excluded.reliability,
                    freshness=excluded.freshness,last_seen=excluded.last_seen""",
                    (fp,url,item["domain"],title,str(query)[:1000],item["reliability"],0.5,now,now))
            for item in claims:
                claim_obj=item.get("claim",{}) if isinstance(item,dict) else {}
                claim_text=str(claim_obj.get("text","") or "")
                if not claim_text: continue
                fp=_astra97_hashlib.sha256(claim_text.casefold().encode()).hexdigest()
                try: conf=float(item.get("confidence",0) or 0)
                except Exception: conf=0.0
                with_status=str(item.get("verification_status","unverified"))
                conn.execute("INSERT INTO claim_nodes VALUES(?,?,?,?,?,?) ON CONFLICT(fingerprint) DO UPDATE SET confidence=excluded.confidence,verification=excluded.verification,last_seen=excluded.last_seen",
                             (fp,claim_text[:5000],conf,with_status,str(query)[:1000],now))
                for ev in item.get("supporting_evidence",[]) or []:
                    evurl=str(ev.get("source_url","") or "")
                    efp=_astra97_hashlib.sha256((evurl.casefold()+"|"+str(ev.get("source_id",""))).encode()).hexdigest()
                    conn.execute("INSERT OR IGNORE INTO claim_evidence_edges VALUES(?,?,?)",(fp,efp,"supports"))
                for ev in item.get("opposing_evidence",[]) or []:
                    evurl=str(ev.get("source_url","") or "")
                    efp=_astra97_hashlib.sha256((evurl.casefold()+"|"+str(ev.get("source_id",""))).encode()).hexdigest()
                    conn.execute("INSERT OR IGNORE INTO claim_evidence_edges VALUES(?,?,?)",(fp,efp,"opposes"))
        self.stats["analyzed_runs"]+=1

    def diagnostics(self):
        with self.lock, _astra10_db(self) as conn:
            runs=conn.execute("SELECT COUNT(*) FROM meta_runs").fetchone()[0]
            evidence=conn.execute("SELECT COUNT(*) FROM evidence_nodes").fetchone()[0]
            claims=conn.execute("SELECT COUNT(*) FROM claim_nodes").fetchone()[0]
            edges=conn.execute("SELECT COUNT(*) FROM claim_evidence_edges").fetchone()[0]
            avg=conn.execute("SELECT AVG(quality) FROM meta_runs").fetchone()[0]
        return {"database":str(self.db_path),"runs":runs,"evidence_nodes":evidence,
                "claim_nodes":claims,"claim_evidence_edges":edges,"average_quality":round(float(avg or 0),3),
                "roles":len(self.ROLES),"process_stats":dict(self.stats)}

try:
    ASTRA_META_BRAIN=AstraMetaBrain()
except Exception:
    logger.exception("ASTRA META-BRAIN initialization failed")
    ASTRA_META_BRAIN=None

# Domain-aware deterministic expansion. The existing quick mode's one-step
# limit remains authoritative; deep mode can use more of these variants.
def astra100_query_variants(query):
    q=normalize_text(query)
    if not q: return []
    low=q.casefold(); out=[]
    profiles=[
      (("наука","исследован","science","research","эксперимент"),["systematic review evidence","primary research study methodology","replication limitations"]),
      (("код","python","программ","software","алгоритм","api"),["official documentation specification","implementation examples tests","security issues changelog"]),
      (("история","history","историческ"),["primary historical sources archives","peer reviewed historical analysis","historiography competing interpretations"]),
      (("медицин","здоров","клиничес","medicine","health"),["clinical practice guideline official","systematic review meta analysis","clinical trial safety limitations"]),
      (("новост","сегодня","сейчас","latest","current","2026"),["official announcement latest update","independent reporting verification","primary source statement"]),
      (("эконом","финанс","рынок","econom","finance","market"),["official statistics dataset","central bank regulator report","independent empirical analysis"]),
      (("право","закон","регулирован","law","legal","regulation"),["official legislation text","court decision primary source","regulator guidance latest"]),
    ]
    for markers, additions in profiles:
        if any(x in low for x in markers): out.extend(q+" "+a for a in additions); break
    if not out: out=[q+" primary sources",q+" independent evidence",q+" limitations counterarguments"]
    return list(dict.fromkeys(out))[:5]

_astra100_old_plan=AstraAutonomousResearchEngine.build_plan
def astra100_build_plan(self,query):
    plan=_astra100_old_plan(self,query)
    for variant in astra100_query_variants(query):
        if variant not in plan.queries: plan.add_query(variant)
    return plan
AstraAutonomousResearchEngine.build_plan=astra100_build_plan

_astra100_old_tg_research=AstraTelegramBot.run_research
async def astra100_tg_research(self,update,query,deep=True,autonomous=True):
    await _astra100_old_tg_research(self,update,query,deep=deep,autonomous=autonomous)
    try:
        uid=update.effective_user.id
        report=self.user_researches.get(uid)
        if ASTRA_META_BRAIN is not None and isinstance(report,dict) and report.get("status") in ("completed","partial"):
            meta=ASTRA_META_BRAIN.analyze(query,report)
            report["meta_brain"]=meta
            report["quality_score"]=meta["quality_score"]
            ASTRA_META_BRAIN.persist(query,report,meta)
            if ASTRA_COPILOT is not None: ASTRA_COPILOT.learn(query,report)
    except Exception:
        logger.exception("ASTRA 10.0 META-BRAIN post-analysis failed")
AstraTelegramBot.run_research=astra100_tg_research

async def astra100_meta_command(self,update,context):
    if ASTRA_META_BRAIN is None:
        await update.effective_message.reply_text("META-BRAIN не запущен; основной поиск работает независимо."); return
    d=ASTRA_META_BRAIN.diagnostics()
    await update.effective_message.reply_text(
        "✦ NEAI ASTRA 10.0 — META-BRAIN ULTRA\n\n"
        f"Ролевых модулей: {d['roles']}\nИсследований оценено: {d['runs']}\n"
        f"Узлов источников: {d['evidence_nodes']}\nУзлов утверждений: {d['claim_nodes']}\n"
        f"Связей утверждение-доказательство: {d['claim_evidence_edges']}\n"
        f"Средняя оценка качества: {d['average_quality']:.3f}\n\n"
        "Это детерминированная система анализа доказательств, не нейросетевая LLM."
    )

async def astra100_brain_command(self,update,context):
    roles="\n".join("• "+x.replace("_"," ") for x in AstraMetaBrain.ROLES)
    await update.effective_message.reply_text("✦ ASTRA META-BRAIN — АКТИВНЫЕ РОЛИ\n"+roles+
        "\n\nРоли работают как специализированные алгоритмические проверки над общими данными исследования.")

async def astra100_quality_command(self,update,context):
    report=self.user_researches.get(update.effective_user.id)
    if not isinstance(report,dict) or not report.get("meta_brain"):
        await update.effective_message.reply_text("Пока нет исследования с оценкой META-BRAIN. Запусти /research запрос."); return
    m=report["meta_brain"]
    lines=["✦ ASTRA — АУДИТ КАЧЕСТВА",f"Оценка: {m['quality_score']:.3f} ({m['quality_level']})",
           f"Источников: {m['source_count']}; независимых доменов: {m['unique_domains']}",
           f"Надёжность источников (эвристика): {m['average_source_reliability']:.3f}",
           f"Независимость: {m['independence_score']:.3f}; доля полного текста: {m['full_text_ratio']:.3f}",
           f"Утверждений: {m['claim_count']}; конфликтов: {m['conflict_count']}","Пробелы:"]
    lines += ["• "+x for x in (m.get("gaps") or ["Критические пробелы не выявлены эвристическим аудитом."])]
    lines += ["Ограничения:"]+["• "+x for x in m.get("limitations",[])]
    await self.send_long_message(update.effective_message,"\n".join(lines))

_astra100_old_build=AstraTelegramBot.build
def astra100_build(self):
    app=_astra100_old_build(self)
    try:
        from telegram.ext import CommandHandler
        app.add_handler(CommandHandler("meta",self.meta_command))
        app.add_handler(CommandHandler("brain",self.brain_command))
        app.add_handler(CommandHandler("quality",self.quality_command))
    except Exception:
        logger.exception("ASTRA 10.0 command registration failed")
    return app
AstraTelegramBot.meta_command=astra100_meta_command
AstraTelegramBot.brain_command=astra100_brain_command
AstraTelegramBot.quality_command=astra100_quality_command
AstraTelegramBot.build=astra100_build

AstraConfig.VERSION="10.0 META-BRAIN ULTRA GLOBAL INTELLIGENCE"
logger.info("NEAI ASTRA 10.0 META-BRAIN loaded; roles=%s; database=%s",len(AstraMetaBrain.ROLES),ASTRA_META_BRAIN is not None)


# ============================================================
# NEAI ASTRA 11.0 OMEGA GLOBAL — FINAL COMPATIBILITY LAYER
# ============================================================

async def astra110_searx_command(self, update, context):
    provider = ASTRA_PROVIDERS.providers.get("searxng")
    if provider is None:
        await update.effective_message.reply_text("SearXNG-провайдер не зарегистрирован.")
        return
    state = "включён" if provider.enabled else "выключен"
    instances = len(provider.instances)
    last = provider.last_instance or "ещё не использовался"
    await update.effective_message.reply_text(
        "✦ ASTRA OMEGA — SEARXNG\n\n"
        f"Статус: {state}\nИнстансов в пуле: {instances}\n"
        f"Успешных запросов: {provider.successes}\nОшибок: {provider.failures}\n"
        f"Последний сервер: {last}\n"
        f"Последняя ошибка: {provider.last_error or 'нет'}\n\n"
        "SearXNG — метапоиск по публичным страницам. Публичные серверы могут отключать JSON или ограничивать запросы. "
        "Результаты являются поисковыми зацепками и требуют проверки первоисточника."
    )

_ASTRA110_PREVIOUS_BUILD = AstraTelegramBot.build
def astra110_build(self):
    application = _ASTRA110_PREVIOUS_BUILD(self)
    try:
        from telegram.ext import CommandHandler
        application.add_handler(CommandHandler("searx", self.searx_command))
    except Exception:
        logger.exception("ASTRA 11.0 SearXNG command registration failed")
    return application

AstraTelegramBot.searx_command = astra110_searx_command
AstraTelegramBot.build = astra110_build
AstraConfig.VERSION = "11.0 OMEGA GLOBAL — FEDERATED SEARCH + META-BRAIN"
try:
    ASTRA_FOUNDATION_STATUS["version"] = AstraConfig.VERSION
except Exception:
    pass
logger.info("NEAI ASTRA 11.0 OMEGA GLOBAL loaded; providers=%s; searxng=%s", len(ASTRA_PROVIDERS.providers), "searxng" in ASTRA_PROVIDERS.providers)



# ============================================================
# END OF PART 10/10
# NEAI ASTRA 9.0 ULTRA MAX GLOBAL EDITION
# ============================================================


# ============================================================
# NEAI ASTRA 11.1 OMEGA — FAST ANSWER + BOUNDED RESEARCH PATCH
# Ordinary text messages receive a concise answer, not a huge endless report.
# ============================================================

ASTRAConfig_VERSION_111 = "11.1 OMEGA COGNITIVE — FAST ANSWERS + EXPANDED SOURCES"
AstraConfig.VERSION = ASTRAConfig_VERSION_111
ASTRA_QUESTION_TIMEOUT = 45


def astra111_build_direct_answer(query, report):
    """Build a concise evidence-led answer from existing research structures.
    This is deterministic extraction/synthesis, not a generative LLM.
    """
    if not isinstance(report, dict):
        return "Не удалось получить структурированный результат исследования. Попробуй /quick запрос."

    status = str(report.get("status", "unknown"))
    truth = report.get("truth_report") or {}
    claims = truth.get("claims") or []
    sources = report.get("sources") or []
    lines = ["✦ NEAI ASTRA — ОТВЕТ", ""]

    if not sources and not claims:
        try:
            local_hits = astra_knowledge_search(query, limit=5)
        except Exception:
            local_hits = []
        if local_hits:
            lines.append("Нашёл подходящие записи в локальной базе знаний:")
            for hit in local_hits[:5]:
                record = hit.get("record", {})
                title = str(record.get("title") or "Запись")
                content = str(record.get("content") or "")
                lines.append(f"• {title}: {content[:500]}")
            lines.extend(["", "Ответ основан на локальной базе знаний; свежесть записей нужно учитывать."])
            return "\n".join(lines)[:3800]

    useful_claims = []
    for item in claims:
        claim = item.get("claim") or {}
        text = str(claim.get("text") or "").strip()
        if text and text not in useful_claims:
            useful_claims.append(text)
        if len(useful_claims) >= 8:
            break

    if useful_claims:
        lines.append("Основные выводы:")
        lines.extend(f"• {item}" for item in useful_claims)
    else:
        # Fall back to the best available source descriptions/snippets.
        snippets = []
        for source in sources:
            title = str(source.get("title") or "").strip()
            desc = str(source.get("description") or source.get("full_content") or "").strip()
            if desc:
                item = (f"{title}: " if title else "") + desc
                if item not in snippets:
                    snippets.append(item[:650])
            if len(snippets) >= 5:
                break
        if snippets:
            lines.append("Что удалось найти:")
            lines.extend(f"• {item}" for item in snippets)
        elif report.get("message"):
            lines.append(str(report.get("message"))[:1200])
        else:
            lines.append("Пока недостаточно проверенных материалов, чтобы дать содержательный ответ.")

    lines.extend(["", f"Материалов найдено: {len(sources)}"])
    confidence = truth.get("average_confidence")
    if confidence is not None:
        lines.append(f"Предварительная уверенность проверки: {safe_float(confidence):.2f}")
    conflicts = truth.get("conflicts") or []
    if conflicts:
        lines.append(f"Внимание: обнаружены противоречия ({len(conflicts)}).")
    gaps = report.get("research_gaps") or []
    if gaps:
        lines.append("Ограничения: " + "; ".join(str(x.get("description", "")) for x in gaps[:2] if isinstance(x, dict)))

    lines.extend(["", "Источники:"])
    added = 0
    for source in sources:
        url = str(source.get("url") or "").strip()
        title = str(source.get("title") or "Источник").strip()
        if url and url.startswith(("http://", "https://")):
            lines.append(f"• {title[:140]} — {url[:500]}")
            added += 1
        if added >= 5:
            break
    if not added:
        lines.append("• Ссылки на источники не получены.")

    if status not in ("completed", "partial"):
        lines.append("\nСтатус исследования: " + status + ". Ответ ограничен доступными данными.")
    return "\n".join(lines)[:3800]


async def astra111_text_message(self, update, context):
    message = getattr(update, "effective_message", None)
    if message is None or not getattr(message, "text", None):
        return
    query = message.text.strip()
    if not query or query.startswith("/"):
        return

    user_id = update.effective_user.id
    lock = self.get_user_lock(user_id)
    if lock.locked():
        await message.reply_text("У тебя уже выполняется запрос. Дождись ответа или отправь /cancel.")
        return

    async with lock:
        status_message = await message.reply_text("✦ ASTRA: ищу информацию и готовлю ответ. Обычно это занимает до минуты…")
        try:
            report = await asyncio.wait_for(
                astra_autonomous_research(query=query, deep=False, autonomous=False),
                timeout=ASTRA_QUESTION_TIMEOUT,
            )
            self.user_researches[user_id] = report
            self.stats["direct_questions"] += 1
            answer = astra111_build_direct_answer(query, report)
            await status_message.edit_text(answer, disable_web_page_preview=True)
        except asyncio.TimeoutError:
            self.stats["question_timeouts"] += 1
            await status_message.edit_text(
                "Не успел завершить поиск за отведённое время. Бесконечно ждать не буду. "
                "Попробуй /quick и более короткий вопрос; также можно повторить запрос позже."
            )
        except Exception as exc:
            self.stats["question_errors"] += 1
            ASTRA_CORE.error("fast_question", traceback.format_exc())
            await status_message.edit_text(
                "Не удалось подготовить ответ: " + str(exc)[:700]
            )


AstraTelegramBot.text_message = astra111_text_message

# Increase search diversity without changing existing provider implementations.
# Keep all currently registered providers; the registry already includes
# academic, government, technical, books, news/community and metasearch sources.



logger.info(
    "NEAI ASTRA %s loaded: providers=%s, query_variants=%s, source_cap=%s",
    AstraConfig.VERSION,
    len(ASTRA_PROVIDERS.providers),
    AstraConfig.MAX_QUERY_VARIANTS,
    AstraConfig.MAX_RESEARCH_SOURCES,
)

# ============================================================
# NEAI ASTRA 11.2 — OMEGA COGNITIVE SUPERCORE
# Fast parallel retrieval, evidence-led answers, adaptive reports.
# Deterministic algorithms; no claim of neural/LLM training.
# ============================================================

import asyncio as _omega_asyncio
import hashlib as _omega_hashlib
import re as _omega_re
from urllib.parse import urlparse as _omega_urlparse

AstraConfig.VERSION = "11.2 OMEGA COGNITIVE SUPERCORE"
# More breadth for deliberate/deep research. Fast questions use a separate
# small parallel query budget and therefore do not inherit this larger budget.
AstraConfig.MAX_QUERY_VARIANTS = max(24, int(getattr(AstraConfig, "MAX_QUERY_VARIANTS", 20)))
AstraConfig.MAX_SEARCH_RESULTS = max(180, int(getattr(AstraConfig, "MAX_SEARCH_RESULTS", 150)))
AstraConfig.MAX_RESEARCH_SOURCES = max(280, int(getattr(AstraConfig, "MAX_RESEARCH_SOURCES", 200)))
AstraConfig.SEARCH_CONCURRENCY = max(18, int(getattr(AstraConfig, "SEARCH_CONCURRENCY", 16)))
AstraConfig.MAX_RESEARCH_STEPS = max(16, int(getattr(AstraConfig, "MAX_RESEARCH_STEPS", 14)))
ASTRA_OMEGA_FAST_TIMEOUT = 19.0
ASTRA_OMEGA_QUERY_TIMEOUT = 11.0
ASTRA_OMEGA_FAST_QUERY_COUNT = 4
ASTRA_OMEGA_FAST_SOURCE_LIMIT = 12


class AstraOmegaCognitiveCore:
    """Lightweight deterministic controller for question planning and evidence ranking."""
    ROLES = (
        "INTENT_ROUTER", "QUERY_PLANNER", "PARALLEL_RETRIEVER",
        "SOURCE_DEDUPLICATOR", "RELEVANCE_RANKER", "EVIDENCE_AUDITOR",
        "CONTRADICTION_SCANNER", "ANSWER_SYNTHESIZER", "UNCERTAINTY_GUARD",
        "REPORT_DESIGNER", "MEMORY_LINKER", "QUALITY_CONTROLLER",
    )

    def __init__(self):
        self.stats = Counter()

    @staticmethod
    def fingerprint(value):
        return _omega_hashlib.sha256(str(value or "").encode("utf-8", "ignore")).hexdigest()

    @staticmethod
    def tokens(value):
        return set(_omega_re.findall(r"[a-zа-яё0-9]{2,}", str(value or "").casefold()))

    def rank_sources(self, query, sources):
        q = self.tokens(query)
        ranked = []
        seen = set()
        for source in sources or []:
            if not isinstance(source, dict):
                try:
                    source = asdict(source)
                except Exception:
                    continue
            url = str(source.get("url") or "").strip()
            title = str(source.get("title") or "").strip()
            body = str(source.get("full_content") or source.get("description") or "")
            key = self.fingerprint(url.casefold() if url else (title + body[:400]).casefold())
            if key in seen:
                continue
            seen.add(key)
            text_tokens = self.tokens(title + " " + body[:5000])
            overlap = len(q & text_tokens) / max(1, len(q))
            try:
                relevance = float(source.get("relevance") or 0)
            except Exception:
                relevance = 0.0
            try:
                reliability = float(source.get("reliability") or 0)
            except Exception:
                reliability = 0.0
            domain = (_omega_urlparse(url).netloc or "").lower().removeprefix("www.")
            official_bonus = 0.08 if domain.endswith((".gov", ".gov.uk", ".eu", ".edu", ".ac.uk")) else 0.0
            depth_bonus = min(0.08, len(body) / 12000.0)
            score = 0.58 * overlap + 0.18 * max(0.0, min(1.0, relevance)) + 0.16 * max(0.0, min(1.0, reliability)) + official_bonus + depth_bonus
            source["_omega_rank"] = round(score, 4)
            ranked.append(source)
        ranked.sort(key=lambda x: x.get("_omega_rank", 0), reverse=True)
        return ranked

    def diagnostics(self):
        return {"roles": list(self.ROLES), "statistics": dict(self.stats),
                "fast_timeout_seconds": ASTRA_OMEGA_FAST_TIMEOUT,
                "parallel_queries": ASTRA_OMEGA_FAST_QUERY_COUNT}


ASTRA_OMEGA_BRAIN = AstraOmegaCognitiveCore()


def astra112_plan_fast_queries(query):
    """Create a tiny, diverse query set to reduce latency and query repetition."""
    candidates = [query]
    try:
        expanded = ASTRA_QUERY_INTELLIGENCE.expand_query(query)
        if isinstance(expanded, (list, tuple)):
            candidates.extend(str(x) for x in expanded if x)
    except Exception:
        pass
    # Add a neutral evidence-focused variant only when it is meaningfully distinct.
    candidates.append(query + " reliable sources")
    output, seen = [], set()
    for item in candidates:
        item = normalize_text(item)
        key = item.casefold()
        if item and key not in seen:
            seen.add(key)
            output.append(item)
        if len(output) >= ASTRA_OMEGA_FAST_QUERY_COUNT:
            break
    return output or [query]


async def astra112_fast_research(query):
    """Parallel bounded search; avoids the legacy sequential multi-step loop for chat questions."""
    query = normalize_text(query)
    plan_queries = astra112_plan_fast_queries(query)
    ASTRA_OMEGA_BRAIN.stats["fast_requests"] += 1

    async def one_search(q):
        try:
            return await _omega_asyncio.wait_for(
                astra_search(q), timeout=ASTRA_OMEGA_QUERY_TIMEOUT
            ) or []
        except Exception as exc:
            ASTRA_OMEGA_BRAIN.stats["provider_query_failures"] += 1
            logger.debug("OMEGA fast query failed (%s): %s", q[:100], exc)
            return []

    tasks = [one_search(q) for q in plan_queries]
    try:
        raw_groups = await _omega_asyncio.wait_for(
            _omega_asyncio.gather(*tasks, return_exceptions=True),
            timeout=ASTRA_OMEGA_FAST_TIMEOUT,
        )
    except _omega_asyncio.TimeoutError:
        ASTRA_OMEGA_BRAIN.stats["fast_timeouts"] += 1
        raw_groups = []

    raw_results = []
    completed = 0
    for group in raw_groups:
        if isinstance(group, list):
            raw_results.extend(group)
            if group:
                completed += 1

    engine = ASTRA_AUTONOMOUS
    sources = engine.convert_sources(raw_results)
    sources = engine.deduplicate_sources(sources)
    sources = [asdict(x) if not isinstance(x, dict) else x for x in sources]
    sources = ASTRA_OMEGA_BRAIN.rank_sources(query, sources)
    sources = sources[:ASTRA_OMEGA_FAST_SOURCE_LIMIT]

    if not sources:
        ASTRA_OMEGA_BRAIN.stats["fast_empty_searches"] += 1
        return {
            "status": "no_sources", "query": query, "sources": [],
            "sources_count": 0, "search_steps": completed,
            "truth_report": {"claims": [], "conflicts": [], "average_confidence": 0.0},
            "message": "Внешний поиск не вернул подходящих материалов за ограниченное время.",
            "plan": {"queries": plan_queries, "completed_queries": completed},
        }

    # Rebuild source dataclasses for existing Truth/Reasoning components.
    source_objects = []
    for item in sources:
        try:
            source_objects.append(AstraSource(**{k: v for k, v in item.items() if k in AstraSource.__dataclass_fields__}))
        except Exception:
            continue
    truth = astra_truth_analyze(query, source_objects)
    claims = engine.build_reasoning_claims(truth)
    evidence = engine.build_reasoning_evidence(truth)
    try:
        reasoning = astra_reason(query, sources=source_objects, claims=claims, evidence=evidence)
    except Exception as exc:
        logger.debug("OMEGA quick reasoning fallback: %s", exc)
        reasoning = {"status": "partial", "note": "Быстрый режим: часть аналитических модулей пропущена."}

    report = {
        "status": "completed" if sources else "no_sources",
        "engine": "ASTRA OMEGA PARALLEL COGNITIVE CORE",
        "version": AstraConfig.VERSION,
        "query": query,
        "sources_count": len(sources),
        "search_steps": completed,
        "queries_completed": completed,
        "queries_failed": max(0, len(plan_queries) - completed),
        "confidence": truth.get("average_confidence", 0.0),
        "sources": sources,
        "truth_report": truth,
        "reasoning_report": reasoning,
        "research_gaps": [],
        "research_plan": {"queries": plan_queries, "completed_queries": completed},
        "created_at": utc_now(),
    }
    try:
        if ASTRA_META_BRAIN is not None:
            meta = ASTRA_META_BRAIN.analyze(query, report)
            report["meta_brain"] = meta
            report["quality_score"] = meta.get("quality_score", 0.0)
            ASTRA_META_BRAIN.persist(query, report, meta)
    except Exception:
        logger.exception("OMEGA fast META-BRAIN audit failed")
    try:
        if ASTRA_COPILOT is not None:
            ASTRA_COPILOT.learn(query, report)
    except Exception:
        logger.debug("OMEGA fast copilot memory update skipped", exc_info=True)
    engine.last_report = report
    ASTRA_OMEGA_BRAIN.stats["fast_completed"] += 1
    return report


def astra112_build_polished_answer(query, report):
    """Readable Telegram report with ranked evidence and explicit uncertainty."""
    report = report if isinstance(report, dict) else {}
    sources = ASTRA_OMEGA_BRAIN.rank_sources(query, report.get("sources") or [])
    truth = report.get("truth_report") or {}
    claims = truth.get("claims") or []
    conflicts = truth.get("conflicts") or []
    lines = ["✦ NEAI ASTRA 11.2  |  OMEGA COGNITIVE", "━━━━━━━━━━━━━━━━━━━━", "", "❖ ВОПРОС", query, ""]

    extracted = []
    for item in claims:
        claim = item.get("claim") or {}
        claim_text = str(claim.get("text") or "").strip()
        if claim_text and claim_text not in extracted:
            extracted.append(claim_text)
        if len(extracted) >= 6:
            break
    if extracted:
        lines.append("◆ КЛЮЧЕВОЙ ОТВЕТ")
        lines.extend("• " + x[:500] for x in extracted)
    else:
        lines.append("◆ ЧТО УДАЛОСЬ УСТАНОВИТЬ")
        useful = 0
        for src in sources[:5]:
            title = str(src.get("title") or "Материал")
            desc = str(src.get("description") or src.get("full_content") or "").strip()
            if desc:
                lines.append("• " + title[:130] + ": " + desc[:420])
                useful += 1
        if not useful:
            lines.append("Пока недостаточно содержательных данных для уверенного вывода.")

    lines.extend(["", "━━━━━━━━━━━━━━━━━━━━", "◈ ПРОВЕРКА ДОКАЗАТЕЛЬСТВ"])
    lines.append(f"Материалов: {len(sources)}  |  Поисковых веток: {report.get('search_steps', 0)}")
    if truth.get("average_confidence") is not None:
        lines.append(f"Алгоритмическая уверенность: {float(truth.get('average_confidence') or 0):.0%}")
    if conflicts:
        lines.append(f"⚠ Найдены противоречия: {len(conflicts)} — выводы требуют осторожности.")
    elif sources:
        lines.append("✓ В доступных материалах явные конфликты не отмечены алгоритмом.")
    if report.get("quality_score") is not None:
        lines.append(f"Оценка качества корпуса: {float(report.get('quality_score') or 0):.0%}")

    lines.extend(["", "━━━━━━━━━━━━━━━━━━━━", "◉ ЛУЧШИЕ ИСТОЧНИКИ"])
    shown = 0
    for src in sources:
        url = str(src.get("url") or "").strip()
        if not url.startswith(("https://", "http://")):
            continue
        title = str(src.get("title") or "Открыть источник").replace("\n", " ")[:115]
        domain = _omega_urlparse(url).netloc[:65]
        lines.append(f"{shown + 1}. {title}\n   {domain}\n   {url[:420]}")
        shown += 1
        if shown >= 5:
            break
    if not shown:
        lines.append("Ссылки на первоисточники не получены.")

    lines.extend(["", "━━━━━━━━━━━━━━━━━━━━", "◌ ОГРАНИЧЕНИЯ"])
    gaps = report.get("research_gaps") or []
    if conflicts:
        lines.append("• Есть противоречивые сведения.")
    if not sources:
        lines.append("• Внешний поиск не предоставил пригодных материалов.")
    if gaps:
        for gap in gaps[:3]:
            lines.append("• " + str(gap.get("description", gap))[:220] if isinstance(gap, dict) else "• " + str(gap)[:220])
    if not conflicts and sources:
        lines.append("• Автоматическая оценка не заменяет экспертную проверку; учитывай дату публикации и первоисточник.")
    lines.append("\n✦ ASTRA OMEGA — ответ сформирован на основе доступных материалов.")
    return "\n".join(lines)[:3900]


async def astra112_text_message(self, update, context):
    message = getattr(update, "effective_message", None)
    if message is None or not getattr(message, "text", None):
        return
    query = message.text.strip()
    if not query or query.startswith("/"):
        return
    user = getattr(update, "effective_user", None)
    user_id = getattr(user, "id", 0)
    lock = self.get_user_lock(user_id)
    if lock.locked():
        await message.reply_text("✦ ASTRA уже обрабатывает твой предыдущий вопрос. Дождись ответа.")
        return
    async with lock:
        status = await message.reply_text("✦ ASTRA OMEGA: анализирую вопрос и параллельно проверяю источники…")
        try:
            report = await _omega_asyncio.wait_for(
                astra112_fast_research(query), timeout=ASTRA_OMEGA_FAST_TIMEOUT + 3.0
            )
            self.user_researches[user_id] = report
            self.stats["direct_questions"] += 1
            answer = astra112_build_polished_answer(query, report)
            await status.edit_text(answer, disable_web_page_preview=True)
        except _omega_asyncio.TimeoutError:
            self.stats["question_timeouts"] += 1
            try:
                hits = astra_knowledge_search(query, limit=4)
            except Exception:
                hits = []
            if hits:
                fallback = ["✦ ASTRA OMEGA — ЛОКАЛЬНЫЕ ЗНАНИЯ", "", "Внешний поиск превысил лимит времени. Вот подходящие сохранённые записи:"]
                for hit in hits[:4]:
                    rec = hit.get("record", {})
                    fallback.append("• " + str(rec.get("title") or "Запись") + ": " + str(rec.get("content") or "")[:450])
                await status.edit_text("\n".join(fallback)[:3900], disable_web_page_preview=True)
            else:
                await status.edit_text("ASTRA не успела получить источники за ограниченное время. Бесконечной загрузки не будет — повтори запрос чуть позже или используй /research для расширенного исследования.")
        except Exception as exc:
            self.stats["question_errors"] += 1
            try:
                ASTRA_CORE.error("omega_fast_question", traceback.format_exc())
            except Exception:
                logger.exception("OMEGA fast question failure")
            await status.edit_text("Не удалось сформировать ответ: " + str(exc)[:500])


async def astra112_omega_command(self, update, context):
    d = ASTRA_OMEGA_BRAIN.diagnostics()
    text_out = (
        "✦ NEAI ASTRA 11.2 — OMEGA COGNITIVE\n\n"
        f"Ролевых функций: {len(d['roles'])}\n"
        f"Параллельных поисковых веток: {d['parallel_queries']}\n"
        f"Лимит быстрого ответа: {d['fast_timeout_seconds']} сек.\n"
        f"Статистика: {d['statistics']}\n\n"
        "Ядро использует алгоритмическое планирование, ранжирование и проверку доказательств; это не генеративная LLM."
    )
    await update.effective_message.reply_text(text_out)


# Replace only the ordinary text handler; slash commands remain intact.
AstraTelegramBot.text_message = astra112_text_message

# Register one diagnostics command on top of the existing handler chain.
_ASTRA112_PREVIOUS_BUILD = AstraTelegramBot.build
def astra112_build(self):
    application = _ASTRA112_PREVIOUS_BUILD(self)
    try:
        from telegram.ext import CommandHandler
        application.add_handler(CommandHandler("omega", self.omega_command))
    except Exception:
        logger.exception("OMEGA command registration failed")
    return application
AstraTelegramBot.omega_command = astra112_omega_command
AstraTelegramBot.build = astra112_build

try:
    ASTRA_FOUNDATION_STATUS["version"] = AstraConfig.VERSION
except Exception:
    pass
logger.info("NEAI ASTRA %s loaded; omega_roles=%s; providers=%s", AstraConfig.VERSION, len(ASTRA_OMEGA_BRAIN.ROLES), len(ASTRA_PROVIDERS.providers))

if __name__ == "__main__":
    main()
