
# ============================================================
# NEAI ASTRA 7.9 — ULTRA MAX
# MAIN.PY — PART 1/8
# CORE CONFIGURATION + IMPORTS + MODES + HELPERS
# ============================================================

import os
import sys
import re
import io
import json
import time
import math
import html
import uuid
import shutil
import zipfile
import random
import hashlib
import logging
import sqlite3
import asyncio
import aiohttp

from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import deque
from typing import (
    Any, Optional, Dict, List, Tuple,
    Set, Callable
)

from contextlib import contextmanager


# ============================================================
# CONFIGURATION
# ============================================================

class Config:

    VERSION = "7.9"
    BOT_NAME = "NeAI ASTRA"
    EDITION = "ULTRA MAX"

    # --------------------------------------------------------
    # TELEGRAM
    # --------------------------------------------------------

    BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

    ADMIN_IDS = [
        int(x.strip())
        for x in os.getenv("ADMIN_IDS", "").split(",")
        if x.strip().isdigit()
    ]

    # --------------------------------------------------------
    # PRIMARY AI — DEEPSEEK
    # --------------------------------------------------------

    DEEPSEEK_API_KEY = os.getenv(
        "DEEPSEEK_API_KEY", ""
    ).strip()

    DEEPSEEK_BASE_URL = os.getenv(
        "DEEPSEEK_BASE_URL",
        "https://api.deepseek.com"
    ).rstrip("/")

    DEEPSEEK_CHAT_MODEL = os.getenv(
        "DEEPSEEK_CHAT_MODEL",
        "deepseek-chat"
    )

    DEEPSEEK_REASONER_MODEL = os.getenv(
        "DEEPSEEK_REASONER_MODEL",
        "deepseek-reasoner"
    )

    # --------------------------------------------------------
    # CUSTOM AI PROVIDERS
    # --------------------------------------------------------

    NEAI_API_URL = os.getenv("NEAI_API_URL", "").strip()
    NEAI_API_KEY = os.getenv("NEAI_API_KEY", "").strip()
    NEAI_MODEL = os.getenv("NEAI_MODEL", "").strip()

    BACKUP_API_URL = os.getenv("BACKUP_API_URL", "").strip()
    BACKUP_API_KEY = os.getenv("BACKUP_API_KEY", "").strip()
    BACKUP_MODEL = os.getenv("BACKUP_MODEL", "").strip()

    KEYLESS_AI_URL = os.getenv(
        "KEYLESS_AI_URL",
        "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1"
    ).rstrip("/")

    KEYLESS_AI_MODEL = os.getenv(
        "KEYLESS_AI_MODEL",
        "Qwen3.5-397B-A17B"
    )

    # --------------------------------------------------------
    # REAL SEARCH PROVIDERS
    # --------------------------------------------------------

    BRAVE_SEARCH_API_KEY = os.getenv(
        "BRAVE_SEARCH_API_KEY", ""
    ).strip()

    TAVILY_API_KEY = os.getenv(
        "TAVILY_API_KEY", ""
    ).strip()

    SERPAPI_KEY = os.getenv(
        "SERPAPI_KEY", ""
    ).strip()

    # --------------------------------------------------------
    # SCIENTIFIC AND OPEN KNOWLEDGE SOURCES
    # --------------------------------------------------------

    OPENALEX_API_KEY = os.getenv(
        "OPENALEX_API_KEY", ""
    ).strip()

    OPENALEX_EMAIL = os.getenv(
        "OPENALEX_EMAIL", ""
    ).strip()

    OPENALEX_URL = "https://api.openalex.org"

    CROSSREF_URL = "https://api.crossref.org"

    ARXIV_URL = "https://export.arxiv.org/api/query"

    EUROPE_PMC_URL = (
        "https://www.ebi.ac.uk/europepmc/webservices/rest"
    )

    WIKIDATA_URL = (
        "https://www.wikidata.org/w/api.php"
    )

    WIKIPEDIA_API_URL = (
        "https://en.wikipedia.org/w/api.php"
    )

    INTERNET_ARCHIVE_URL = (
        "https://archive.org/advancedsearch.php"
    )

    # --------------------------------------------------------
    # MEDIA PROVIDERS
    # --------------------------------------------------------

    FAL_KEY = os.getenv("FAL_KEY", "").strip()

    FAL_VIDEO_ENDPOINT = os.getenv(
        "FAL_VIDEO_ENDPOINT", ""
    ).strip()

    # --------------------------------------------------------
    # DATABASES
    # --------------------------------------------------------

    MAIN_DB = "neai_astra.db"

    EVIDENCE_DB = "astra_evidence.db"

    GENESIS_DB = "astra_genesis.db"

    DATABASE_TIMEOUT = 30

    DATABASE_BUSY_TIMEOUT = 30000

    DATABASE_BACKUP_DIR = "astra_backups"

    DATABASE_BACKUP_INTERVAL = 86400

    # --------------------------------------------------------
    # KNOWLEDGE TARGETS
    # --------------------------------------------------------

    TARGET_SOURCES = 4000

    TARGET_KNOWLEDGE = 2500

    MAX_SOURCE_SIZE = 2_000_000

    MAX_KNOWLEDGE_SIZE = 100_000

    SOURCE_REQUEST_DELAY = 1.0

    SOURCE_MAX_RETRIES = 3

    SOURCE_CONFIDENCE_MIN = 0.35

    KNOWLEDGE_CONFIDENCE_MIN = 0.40

    # --------------------------------------------------------
    # NETWORK
    # --------------------------------------------------------

    REQUEST_TIMEOUT = 45

    CONNECT_TIMEOUT = 15

    MAX_CONCURRENT_REQUESTS = 8

    MAX_RETRIES = 3

    RETRY_DELAY = 2

    USER_AGENT = (
        "NeAI-ASTRA/7.9 "
        "(research and open knowledge collector)"
    )

    # --------------------------------------------------------
    # AI LIMITS
    # --------------------------------------------------------

    MAX_HISTORY_MESSAGES = 30

    MAX_RESPONSE_TOKENS = 4000

    MAX_REASONING_TOKENS = 6000

    MODEL_TIMEOUT = 90

    MAX_AGENT_STEPS = 6

    MAX_AGENT_RETRIES = 2

    # --------------------------------------------------------
    # MODEL ROUTER
    # --------------------------------------------------------

    ENABLE_MODEL_ROUTER = True

    ENABLE_MODEL_FALLBACK = True

    ENABLE_REASONING_ROUTING = True

    ENABLE_PROVIDER_HEALTH_CHECK = True

    # --------------------------------------------------------
    # AGENTS
    # --------------------------------------------------------

    AGENT_ROLES = [
        "research",
        "analyst",
        "logic",
        "truth",
        "creative",
        "judge"
    ]

    # --------------------------------------------------------
    # TRUTH ENGINE
    # --------------------------------------------------------

    ENABLE_TRUTH_ENGINE = True

    ENABLE_SOURCE_VERIFICATION = True

    ENABLE_CLAIM_EXTRACTION = True

    ENABLE_CONFLICT_DETECTION = True

    ENABLE_SOURCE_DIVERSITY_CHECK = True

    ENABLE_FRESHNESS_CHECK = True

    MIN_INDEPENDENT_SOURCES = 2

    # --------------------------------------------------------
    # KNOWLEDGE EVOLUTION
    # --------------------------------------------------------

    ENABLE_KNOWLEDGE_EVOLUTION = True

    ENABLE_DEDUPLICATION = True

    ENABLE_KEYWORD_INDEX = True

    ENABLE_SEMANTIC_METADATA = True

    ENABLE_KNOWLEDGE_UPDATES = True

    # --------------------------------------------------------
    # MODEL PREPARATION
    # --------------------------------------------------------

    MODEL_WORKSPACE = "astra_model_workspace"

    MODEL_DATASET_DIR = "astra_model_workspace/datasets"

    MODEL_OUTPUT_DIR = "astra_model_workspace/output"

    MODEL_BASE_DIR = "astra_model_workspace/base"

    MODEL_TRAINING_ENABLED = False

    MODEL_DEFAULT_METHOD = "LoRA"

    MODEL_VALIDATION_RATIO = 0.10

    MODEL_TEST_RATIO = 0.10

    # --------------------------------------------------------
    # LOGGING
    # --------------------------------------------------------

    LOG_DIR = "logs"

    LOG_FILE = "logs/neai_astra_7_9.log"

    LOG_LEVEL = logging.INFO

    # --------------------------------------------------------
    # BOT BEHAVIOR
    # --------------------------------------------------------

    DEFAULT_MODE = "astra"

    ENABLE_USER_MEMORY = True

    ENABLE_CHAT_HISTORY = True

    ENABLE_RESEARCH = True

    ENABLE_MEDIA = True

    ENABLE_ADMIN_COMMANDS = True


# ============================================================
# DIRECTORY INITIALIZATION
# ============================================================

for directory in [
    Config.LOG_DIR,
    Config.DATABASE_BACKUP_DIR,
    Config.MODEL_WORKSPACE,
    Config.MODEL_DATASET_DIR,
    Config.MODEL_OUTPUT_DIR,
    Config.MODEL_BASE_DIR
]:
    Path(directory).mkdir(
        parents=True,
        exist_ok=True
    )


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=Config.LOG_LEVEL,
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    ),
    handlers=[
        logging.FileHandler(
            Config.LOG_FILE,
            encoding="utf-8"
        ),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger("NEAI-ASTRA-7.9")


# ============================================================
# AI MODES
# ============================================================

AI_MODES = {

    "astra": {
        "name": "ASTRA",
        "description": "Универсальный интеллектуальный режим",
        "model_type": "balanced"
    },

    "fast": {
        "name": "FAST",
        "description": "Быстрые ответы",
        "model_type": "fast"
    },

    "thinking": {
        "name": "THINKING",
        "description": "Глубокое рассуждение",
        "model_type": "reasoning"
    },

    "research": {
        "name": "RESEARCH",
        "description": "Исследования с источниками",
        "model_type": "research"
    },

    "max_research": {
        "name": "MAX RESEARCH",
        "description": "Расширенное многоэтапное исследование",
        "model_type": "research"
    },

    "code": {
        "name": "CODE",
        "description": "Программирование и анализ кода",
        "model_type": "coding"
    },

    "study": {
        "name": "STUDY",
        "description": "Обучение и объяснение",
        "model_type": "balanced"
    },

    "writer": {
        "name": "WRITER",
        "description": "Создание и редактирование текстов",
        "model_type": "creative"
    },

    "math": {
        "name": "MATH",
        "description": "Математика и вычисления",
        "model_type": "reasoning"
    },

    "translator": {
        "name": "TRANSLATOR",
        "description": "Перевод и работа с языками",
        "model_type": "fast"
    },

    "science": {
        "name": "SCIENCE",
        "description": "Научный анализ",
        "model_type": "research"
    },

    "analytics": {
        "name": "ANALYTICS",
        "description": "Аналитика и сравнение данных",
        "model_type": "reasoning"
    },

    "news": {
        "name": "NEWS",
        "description": "Актуальные события и новости",
        "model_type": "research"
    }
}


# ============================================================
# SYSTEM PROMPTS
# ============================================================

MODE_PROMPTS = {

    "astra": (
        "Ты NeAI ASTRA 7.9 — универсальный ИИ-помощник. "
        "Отвечай точно, понятно и структурированно. "
        "Не выдумывай факты, источники и ссылки."
    ),

    "fast": (
        "Отвечай быстро и кратко. "
        "Не жертвуй достоверностью ради скорости."
    ),

    "thinking": (
        "Тщательно анализируй задачу. "
        "Проверяй предположения и выводы. "
        "Показывай понятное обоснование результата."
    ),

    "research": (
        "Проводи исследование по доступным источникам. "
        "Разделяй подтверждённые факты и предположения. "
        "Сохраняй ссылки на первоисточники."
    ),

    "max_research": (
        "Проводи многоэтапное исследование. "
        "Сопоставляй независимые источники, "
        "проверяй даты, авторство и противоречия."
    ),

    "code": (
        "Работай как опытный разработчик. "
        "Предлагай исполняемый код, учитывай ошибки, "
        "совместимость и безопасность."
    ),

    "study": (
        "Объясняй материал последовательно, "
        "понятно и с примерами."
    ),

    "writer": (
        "Создавай качественные, грамотные "
        "и естественные тексты."
    ),

    "math": (
        "Проверяй вычисления и единицы измерения. "
        "Не пропускай важные условия задачи."
    ),

    "translator": (
        "Сохраняй смысл, стиль и контекст оригинала."
    ),

    "science": (
        "Используй научные данные и проверяемые публикации. "
        "Отмечай ограничения исследований."
    ),

    "analytics": (
        "Структурируй данные, сравнивай показатели "
        "и объясняй выводы."
    ),

    "news": (
        "Отделяй подтверждённые новости от сообщений "
        "без независимого подтверждения. "
        "Учитывай дату публикации."
    )
}


# ============================================================
# AGENT PROMPTS
# ============================================================

AGENT_PROMPTS = {

    "research": (
        "Ты Research Agent. Ищи релевантные сведения, "
        "выделяй первоисточники, авторов, даты и ссылки."
    ),

    "analyst": (
        "Ты Analyst Agent. Анализируй полученные сведения, "
        "выделяй закономерности и значимые детали."
    ),

    "logic": (
        "Ты Logic Agent. Проверяй логическую "
        "согласованность утверждений и выводов."
    ),

    "truth": (
        "Ты Truth Agent. Проверяй происхождение сведений, "
        "достоверность источников и противоречия."
    ),

    "creative": (
        "Ты Creative Agent. Предлагай новые идеи "
        "и варианты решений."
    ),

    "judge": (
        "Ты Judge Agent. Оценивай полноту, точность, "
        "обоснованность и качество итогового ответа."
    )
}


# ============================================================
# COMMON HELPERS
# ============================================================

def utc_now() -> str:
    return datetime.now(
        timezone.utc
    ).isoformat()


def unix_time() -> int:
    return int(time.time())


def make_hash(value: str) -> str:
    return hashlib.sha256(
        value.encode("utf-8", errors="ignore")
    ).hexdigest()


def make_id(prefix: str = "astra") -> str:
    return (
        f"{prefix}_"
        f"{uuid.uuid4().hex}"
    )


def safe_text(value: Any) -> str:
    if value is None:
        return ""

    return str(value).strip()


def html_escape(value: Any) -> str:
    return html.escape(
        safe_text(value),
        quote=False
    )


def truncate_text(
    value: Any,
    limit: int = 4000
) -> str:

    text = safe_text(value)

    if len(text) <= limit:
        return text

    return text[:limit] + "..."


def normalize_text(value: Any) -> str:

    text = safe_text(value).lower()

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


def ensure_directory(path: str) -> Path:

    directory = Path(path)

    directory.mkdir(
        parents=True,
        exist_ok=True
    )

    return directory


def valid_http_url(url: str) -> bool:

    if not url:
        return False

    return bool(
        re.match(
            r"^https?://",
            url.strip(),
            flags=re.IGNORECASE
        )
    )


def safe_json_loads(
    value: Any,
    default: Any = None
) -> Any:

    if default is None:
        default = {}

    try:
        if isinstance(value, (dict, list)):
            return value

        return json.loads(value)

    except (
        TypeError,
        ValueError,
        json.JSONDecodeError
    ):
        return default


def safe_json_dumps(value: Any) -> str:

    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            default=str
        )

    except Exception:
        return "{}"


def clamp(
    value: float,
    minimum: float,
    maximum: float
) -> float:

    return max(
        minimum,
        min(maximum, value)
    )


def calculate_confidence(
    values: List[float]
) -> float:

    valid = [
        clamp(float(x), 0.0, 1.0)
        for x in values
        if isinstance(x, (int, float))
    ]

    if not valid:
        return 0.0

    return sum(valid) / len(valid)


# ============================================================
# SOURCE NORMALIZATION
# ============================================================

def normalize_source_url(url: str) -> str:

    url = safe_text(url)

    if not valid_http_url(url):
        return ""

    url = url.split("#", 1)[0].strip()

    return url


def source_content_hash(
    title: str,
    content: str
) -> str:

    normalized = (
        normalize_text(title)
        + "\n"
        + normalize_text(content)
    )

    return make_hash(normalized)


def build_source_metadata(
    title: str,
    url: str,
    provider: str,
    published_at: Optional[str] = None,
    authors: Optional[List[str]] = None
) -> Dict[str, Any]:

    return {
        "id": make_id("source"),
        "title": safe_text(title),
        "url": normalize_source_url(url),
        "provider": safe_text(provider),
        "published_at": published_at,
        "authors": authors or [],
        "collected_at": utc_now(),
        "content_hash": "",
        "verification_status": "unverified"
    }


# ============================================================
# END OF PART 1
# NEXT: ASTRA DATABASE ENGINE 7.9
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 — PART 2/8
# ASTRA DATABASE ENGINE
# ============================================================

class AstraSQLite:

    def __init__(self, path):
        self.path = str(path)
        ensure_directory(
            str(Path(self.path).parent)
        )
        self.initialize()

    def connect(self):
        conn = sqlite3.connect(
            self.path,
            timeout=Config.DATABASE_TIMEOUT
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(
            f"PRAGMA busy_timeout={Config.DATABASE_BUSY_TIMEOUT}"
        )
        return conn

    def initialize(self):
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")

    def execute(self, query, params=()):
        with self.connect() as conn:
            cursor = conn.execute(query, params)
            return cursor.lastrowid

    def fetchone(self, query, params=()):
        with self.connect() as conn:
            row = conn.execute(
                query, params
            ).fetchone()

            return dict(row) if row else None

    def fetchall(self, query, params=()):
        with self.connect() as conn:
            rows = conn.execute(
                query, params
            ).fetchall()

            return [dict(row) for row in rows]

    def count(self, table):
        allowed = {
            "users", "messages", "memories",
            "user_settings", "sources",
            "evidence_log", "knowledge",
            "datasets", "dataset_records",
            "relations", "keywords"
        }

        if table not in allowed:
            raise ValueError("Invalid table")

        result = self.fetchone(
            f"SELECT COUNT(*) AS total FROM {table}"
        )

        return int(result["total"])

    def integrity_check(self):
        result = self.fetchone(
            "PRAGMA integrity_check"
        )

        return bool(
            result and
            result.get("integrity_check") == "ok"
        )

    def backup(self, destination):
        ensure_directory(
            str(Path(destination).parent)
        )

        source = self.connect()
        target = sqlite3.connect(destination)

        try:
            source.backup(target)
            target.commit()
        finally:
            target.close()
            source.close()

        return destination


# ============================================================
# MAIN DATABASE
# ============================================================

class AstraDatabase(AstraSQLite):

    def __init__(self, path=None):
        super().__init__(
            path or Config.MAIN_DB
        )
        self.create_tables()

    def create_tables(self):

        with self.connect() as conn:

            conn.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    mode TEXT DEFAULT 'astra',
                    language TEXT DEFAULT 'ru',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(user_id)
                    REFERENCES users(user_id)
                    ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_messages_user
                ON messages(user_id, id);

                CREATE TABLE IF NOT EXISTS memories (
                    user_id INTEGER PRIMARY KEY,
                    content TEXT DEFAULT '',
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(user_id)
                    REFERENCES users(user_id)
                    ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS user_settings (
                    user_id INTEGER NOT NULL,
                    setting_key TEXT NOT NULL,
                    setting_value TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(user_id, setting_key),
                    FOREIGN KEY(user_id)
                    REFERENCES users(user_id)
                    ON DELETE CASCADE
                );
            """)

    def create_user(
        self,
        user_id,
        username=None,
        first_name=None
    ):

        now = utc_now()

        self.execute("""
            INSERT INTO users (
                user_id,
                username,
                first_name,
                mode,
                language,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(user_id)
            DO UPDATE SET
                username=excluded.username,
                first_name=excluded.first_name,
                updated_at=excluded.updated_at
        """, (
            int(user_id),
            username,
            first_name,
            Config.DEFAULT_MODE,
            "ru",
            now,
            now
        ))

        return self.get_user(user_id)

    def get_user(self, user_id):

        return self.fetchone(
            "SELECT * FROM users WHERE user_id=?",
            (int(user_id),)
        )

    def set_mode(self, user_id, mode):

        if mode not in AI_MODES:
            raise ValueError("Неизвестный режим")

        self.create_user(user_id)

        self.execute("""
            UPDATE users
            SET mode=?, updated_at=?
            WHERE user_id=?
        """, (
            mode,
            utc_now(),
            int(user_id)
        ))

        return True

    def get_mode(self, user_id):

        user = self.get_user(user_id)

        if not user:
            return Config.DEFAULT_MODE

        return user["mode"]

    def add_message(
        self,
        user_id,
        role,
        content
    ):

        self.create_user(user_id)

        content = safe_text(content)

        if not content:
            return None

        return self.execute("""
            INSERT INTO messages (
                user_id,
                role,
                content,
                created_at
            )
            VALUES (?, ?, ?, ?)
        """, (
            int(user_id),
            str(role)[:30],
            content,
            utc_now()
        ))

    def get_history(
        self,
        user_id,
        limit=None
    ):

        limit = int(
            limit or Config.MAX_HISTORY_MESSAGES
        )

        limit = max(1, min(limit, 200))

        rows = self.fetchall("""
            SELECT role, content, created_at
            FROM messages
            WHERE user_id=?
            ORDER BY id DESC
            LIMIT ?
        """, (
            int(user_id),
            limit
        ))

        rows.reverse()

        return rows

    def clear_history(self, user_id):

        self.execute(
            "DELETE FROM messages WHERE user_id=?",
            (int(user_id),)
        )

        return True

    def set_memory(self, user_id, content):

        self.create_user(user_id)

        self.execute("""
            INSERT INTO memories (
                user_id, content, updated_at
            )
            VALUES (?, ?, ?)

            ON CONFLICT(user_id)
            DO UPDATE SET
                content=excluded.content,
                updated_at=excluded.updated_at
        """, (
            int(user_id),
            safe_text(content),
            utc_now()
        ))

        return True

    def get_memory(self, user_id):

        result = self.fetchone("""
            SELECT content
            FROM memories
            WHERE user_id=?
        """, (int(user_id),))

        return result["content"] if result else ""

    def set_setting(
        self,
        user_id,
        key,
        value
    ):

        self.create_user(user_id)

        self.execute("""
            INSERT INTO user_settings (
                user_id,
                setting_key,
                setting_value,
                updated_at
            )
            VALUES (?, ?, ?, ?)

            ON CONFLICT(user_id, setting_key)
            DO UPDATE SET
                setting_value=excluded.setting_value,
                updated_at=excluded.updated_at
        """, (
            int(user_id),
            str(key),
            safe_json_dumps(value),
            utc_now()
        ))

    def get_setting(
        self,
        user_id,
        key,
        default=None
    ):

        result = self.fetchone("""
            SELECT setting_value
            FROM user_settings
            WHERE user_id=? AND setting_key=?
        """, (
            int(user_id),
            str(key)
        ))

        if not result:
            return default

        return safe_json_loads(
            result["setting_value"],
            default
        )

    def statistics(self):

        return {
            "users": self.count("users"),
            "messages": self.count("messages"),
            "memories": self.count("memories"),
            "integrity": self.integrity_check()
        }


# ============================================================
# EVIDENCE DATABASE
# ============================================================

class AstraEvidenceDatabase(AstraSQLite):

    def __init__(self, path=None):

        super().__init__(
            path or Config.EVIDENCE_DB
        )

        self.create_tables()

    def create_tables(self):

        with self.connect() as conn:

            conn.executescript("""
                CREATE TABLE IF NOT EXISTS sources (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_hash TEXT NOT NULL UNIQUE,
                    url TEXT NOT NULL,
                    canonical_url TEXT,
                    title TEXT,
                    publisher TEXT,
                    authors TEXT,
                    published_at TEXT,
                    retrieved_at TEXT NOT NULL,
                    source_type TEXT DEFAULT 'web',
                    domain TEXT,
                    doi TEXT,
                    abstract TEXT,
                    content_hash TEXT,
                    credibility REAL DEFAULT 0.0,
                    verification_status TEXT DEFAULT 'unverified',
                    license TEXT,
                    metadata_json TEXT DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_sources_domain
                ON sources(domain);

                CREATE INDEX IF NOT EXISTS idx_sources_doi
                ON sources(doi);

                CREATE INDEX IF NOT EXISTS idx_sources_status
                ON sources(verification_status);

                CREATE TABLE IF NOT EXISTS evidence_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id INTEGER,
                    claim TEXT NOT NULL,
                    evidence_text TEXT,
                    relation TEXT DEFAULT 'supports',
                    confidence REAL DEFAULT 0.0,
                    checked_at TEXT NOT NULL,
                    checker TEXT DEFAULT 'astra',
                    metadata_json TEXT DEFAULT '{}',
                    FOREIGN KEY(source_id)
                    REFERENCES sources(id)
                    ON DELETE SET NULL
                );

                CREATE INDEX IF NOT EXISTS idx_evidence_source
                ON evidence_log(source_id);
            """)

    def add_source(
        self,
        url,
        title="",
        publisher="",
        authors=None,
        published_at=None,
        source_type="web",
        doi=None,
        abstract="",
        content_hash=None,
        credibility=0.0,
        verification_status="unverified",
        license_name=None,
        metadata=None
    ):

        canonical = normalize_source_url(url)

        if not canonical:
            return None

        identity = (
            str(doi).lower().strip()
            if doi
            else canonical.lower()
        )

        source_hash = make_hash(identity)

        try:
            from urllib.parse import urlparse
            domain = urlparse(canonical).netloc.lower()
        except Exception:
            domain = ""

        metadata = metadata or {}

        with self.connect() as conn:

            conn.execute("""
                INSERT INTO sources (
                    source_hash,
                    url,
                    canonical_url,
                    title,
                    publisher,
                    authors,
                    published_at,
                    retrieved_at,
                    source_type,
                    domain,
                    doi,
                    abstract,
                    content_hash,
                    credibility,
                    verification_status,
                    license,
                    metadata_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT(source_hash)
                DO UPDATE SET
                    title=CASE
                        WHEN excluded.title != ''
                        THEN excluded.title
                        ELSE sources.title
                    END,
                    publisher=CASE
                        WHEN excluded.publisher != ''
                        THEN excluded.publisher
                        ELSE sources.publisher
                    END,
                    abstract=CASE
                        WHEN excluded.abstract != ''
                        THEN excluded.abstract
                        ELSE sources.abstract
                    END,
                    retrieved_at=excluded.retrieved_at,
                    metadata_json=excluded.metadata_json
            """, (
                source_hash,
                canonical,
                canonical,
                safe_text(title),
                safe_text(publisher),
                safe_json_dumps(authors or []),
                published_at,
                utc_now(),
                source_type,
                domain,
                doi,
                safe_text(abstract),
                content_hash,
                clamp(float(credibility), 0, 1),
                verification_status,
                license_name,
                safe_json_dumps(metadata)
            ))

            row = conn.execute("""
                SELECT id FROM sources
                WHERE source_hash=?
            """, (source_hash,)).fetchone()

            return int(row["id"]) if row else None

    def find_source(
        self,
        url=None,
        doi=None
    ):

        if doi:

            result = self.fetchone("""
                SELECT * FROM sources
                WHERE doi=?
            """, (doi,))

            if result:
                return result

        canonical = normalize_source_url(url)

        if canonical:

            identity = (
                str(doi).lower().strip()
                if doi
                else canonical.lower()
            )

            return self.fetchone("""
                SELECT * FROM sources
                WHERE source_hash=?
            """, (make_hash(identity),))

        return None

    def get_source(self, source_id):

        return self.fetchone("""
            SELECT * FROM sources
            WHERE id=?
        """, (int(source_id),))

    def add_evidence(
        self,
        source_id,
        claim,
        evidence_text,
        relation="supports",
        confidence=0.0,
        checker="astra",
        metadata=None
    ):

        if source_id is not None:

            if not self.get_source(source_id):
                source_id = None

        return self.execute("""
            INSERT INTO evidence_log (
                source_id,
                claim,
                evidence_text,
                relation,
                confidence,
                checked_at,
                checker,
                metadata_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            source_id,
            safe_text(claim),
            safe_text(evidence_text),
            relation,
            clamp(float(confidence), 0, 1),
            utc_now(),
            checker,
            safe_json_dumps(metadata or {})
        ))

    def search_sources(
        self,
        query,
        limit=20
    ):

        pattern = "%" + safe_text(query) + "%"

        return self.fetchall("""
            SELECT * FROM sources
            WHERE title LIKE ?
               OR abstract LIKE ?
               OR publisher LIKE ?
               OR domain LIKE ?
            ORDER BY retrieved_at DESC
            LIMIT ?
        """, (
            pattern,
            pattern,
            pattern,
            pattern,
            max(1, min(int(limit), 100))
        ))

    def statistics(self):

        return {
            "sources": self.count("sources"),
            "evidence": self.count("evidence_log"),
            "integrity": self.integrity_check()
        }


# ============================================================
# GENESIS KNOWLEDGE DATABASE
# ============================================================

class AstraGenesisDatabase(AstraSQLite):

    def __init__(self, path=None):

        super().__init__(
            path or Config.GENESIS_DB
        )

        self.fts_available = False

        self.create_tables()

    def create_tables(self):

        with self.connect() as conn:

            conn.executescript("""
                CREATE TABLE IF NOT EXISTS knowledge (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    knowledge_id TEXT NOT NULL UNIQUE,
                    content_hash TEXT NOT NULL UNIQUE,
                    category TEXT NOT NULL,
                    title TEXT,
                    content TEXT NOT NULL,
                    source_id INTEGER,
                    source_url TEXT,
                    provenance TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    confidence REAL DEFAULT 0.0,
                    verification_status TEXT DEFAULT 'unverified',
                    language TEXT DEFAULT 'unknown',
                    freshness_at TEXT,
                    metadata_json TEXT DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_knowledge_category
                ON knowledge(category);

                CREATE INDEX IF NOT EXISTS idx_knowledge_source
                ON knowledge(source_id);

                CREATE INDEX IF NOT EXISTS idx_knowledge_status
                ON knowledge(verification_status);

                CREATE TABLE IF NOT EXISTS datasets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    record_count INTEGER DEFAULT 0,
                    metadata_json TEXT DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS dataset_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dataset_id INTEGER NOT NULL,
                    knowledge_id INTEGER NOT NULL,
                    added_at TEXT NOT NULL,
                    UNIQUE(dataset_id, knowledge_id),
                    FOREIGN KEY(dataset_id)
                    REFERENCES datasets(id)
                    ON DELETE CASCADE,
                    FOREIGN KEY(knowledge_id)
                    REFERENCES knowledge(id)
                    ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS relations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    from_id INTEGER NOT NULL,
                    to_id INTEGER NOT NULL,
                    relation_type TEXT NOT NULL,
                    confidence REAL DEFAULT 0.0,
                    created_at TEXT NOT NULL,
                    UNIQUE(from_id, to_id, relation_type),
                    FOREIGN KEY(from_id)
                    REFERENCES knowledge(id)
                    ON DELETE CASCADE,
                    FOREIGN KEY(to_id)
                    REFERENCES knowledge(id)
                    ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS keywords (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    knowledge_id INTEGER NOT NULL,
                    keyword TEXT NOT NULL,
                    keyword_hash TEXT NOT NULL,
                    UNIQUE(knowledge_id, keyword_hash),
                    FOREIGN KEY(knowledge_id)
                    REFERENCES knowledge(id)
                    ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_keywords_hash
                ON keywords(keyword_hash);

                CREATE TABLE IF NOT EXISTS ingestion_state (
                    source_name TEXT PRIMARY KEY,
                    cursor_value TEXT,
                    last_success TEXT,
                    last_attempt TEXT,
                    records_received INTEGER DEFAULT 0,
                    records_inserted INTEGER DEFAULT 0,
                    error TEXT,
                    metadata_json TEXT DEFAULT '{}'
                );
            """)

            try:

                conn.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS
                    knowledge_fts USING fts5(
                        title,
                        content,
                        category,
                        content='knowledge',
                        content_rowid='id'
                    )
                """)

                conn.executescript("""
                    CREATE TRIGGER IF NOT EXISTS knowledge_ai
                    AFTER INSERT ON knowledge BEGIN
                        INSERT INTO knowledge_fts(
                            rowid, title, content, category
                        )
                        VALUES (
                            new.id,
                            new.title,
                            new.content,
                            new.category
                        );
                    END;

                    CREATE TRIGGER IF NOT EXISTS knowledge_ad
                    AFTER DELETE ON knowledge BEGIN
                        INSERT INTO knowledge_fts(
                            knowledge_fts,
                            rowid,
                            title,
                            content,
                            category
                        )
                        VALUES (
                            'delete',
                            old.id,
                            old.title,
                            old.content,
                            old.category
                        );
                    END;

                    CREATE TRIGGER IF NOT EXISTS knowledge_au
                    AFTER UPDATE ON knowledge BEGIN
                        INSERT INTO knowledge_fts(
                            knowledge_fts,
                            rowid,
                            title,
                            content,
                            category
                        )
                        VALUES (
                            'delete',
                            old.id,
                            old.title,
                            old.content,
                            old.category
                        );

                        INSERT INTO knowledge_fts(
                            rowid,
                            title,
                            content,
                            category
                        )
                        VALUES (
                            new.id,
                            new.title,
                            new.content,
                            new.category
                        );
                    END;
                """)

                self.fts_available = True

            except sqlite3.Error as exc:

                logger.warning(
                    "FTS5 unavailable: %s",
                    exc
                )

                self.fts_available = False

    def add_knowledge(
        self,
        category,
        content,
        title="",
        source_id=None,
        source_url=None,
        provenance=None,
        confidence=0.0,
        verification_status="unverified",
        language="unknown",
        metadata=None
    ):

        content = safe_text(content)

        if len(content) < 10:
            return None

        normalized = normalize_text(content)

        content_hash = make_hash(normalized)

        knowledge_id = (
            "ASTRA-"
            + content_hash[:20].upper()
        )

        now = utc_now()

        with self.connect() as conn:

            conn.execute("""
                INSERT INTO knowledge (
                    knowledge_id,
                    content_hash,
                    category,
                    title,
                    content,
                    source_id,
                    source_url,
                    provenance,
                    created_at,
                    updated_at,
                    confidence,
                    verification_status,
                    language,
                    freshness_at,
                    metadata_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT(content_hash)
                DO NOTHING
            """, (
                knowledge_id,
                content_hash,
                safe_text(category or "general"),
                safe_text(title),
                content,
                source_id,
                source_url,
                safe_text(provenance or ""),
                now,
                now,
                clamp(float(confidence), 0, 1),
                verification_status,
                language,
                now,
                safe_json_dumps(metadata or {})
            ))

            row = conn.execute("""
                SELECT id, knowledge_id
                FROM knowledge
                WHERE content_hash=?
            """, (content_hash,)).fetchone()

            if not row:
                return None

            words = re.findall(
                r"[A-Za-zА-Яа-яЁё0-9_-]{3,}",
                safe_text(title) + " " + content
            )

            for word in set(words[:500]):

                normalized_word = word.lower()

                conn.execute("""
                    INSERT OR IGNORE INTO keywords (
                        knowledge_id,
                        keyword,
                        keyword_hash
                    )
                    VALUES (?, ?, ?)
                """, (
                    int(row["id"]),
                    normalized_word,
                    make_hash(normalized_word)
                ))

            return {
                "id": int(row["id"]),
                "knowledge_id": row["knowledge_id"],
                "duplicate": False
            }

    def get_knowledge(self, knowledge_id):

        return self.fetchone("""
            SELECT * FROM knowledge
            WHERE knowledge_id=? OR id=?
        """, (
            str(knowledge_id),
            knowledge_id
        ))

    def search_knowledge(
        self,
        query,
        limit=20
    ):

        query = safe_text(query).strip()

        limit = max(
            1,
            min(int(limit), 100)
        )

        if not query:
            return []

        if self.fts_available:

            tokens = re.findall(
                r"[A-Za-zА-Яа-яЁё0-9_-]{2,}",
                query
            )

            if tokens:

                match_query = " AND ".join(
                    '"' + token.replace('"', '""') + '"'
                    for token in tokens[:8]
                )

                try:

                    return self.fetchall("""
                        SELECT k.*
                        FROM knowledge_fts f
                        JOIN knowledge k
                        ON k.id=f.rowid
                        WHERE knowledge_fts MATCH ?
                        ORDER BY rank
                        LIMIT ?
                    """, (
                        match_query,
                        limit
                    ))

                except sqlite3.Error:
                    pass

        pattern = "%" + query[:200] + "%"

        return self.fetchall("""
            SELECT * FROM knowledge
            WHERE title LIKE ?
               OR content LIKE ?
               OR category LIKE ?
            ORDER BY updated_at DESC
            LIMIT ?
        """, (
            pattern,
            pattern,
            pattern,
            limit
        ))

    def update_knowledge(
        self,
        knowledge_id,
        content=None,
        verification_status=None,
        confidence=None
    ):

        record = self.get_knowledge(
            knowledge_id
        )

        if not record:
            return False

        fields = []
        params = []

        if content is not None:

            content = safe_text(content)

            if len(content) < 10:
                return False

            fields.extend([
                "content=?",
                "content_hash=?"
            ])

            params.extend([
                content,
                make_hash(
                    normalize_text(content)
                )
            ])

        if verification_status is not None:

            fields.append(
                "verification_status=?"
            )

            params.append(
                str(verification_status)
            )

        if confidence is not None:

            fields.append("confidence=?")

            params.append(
                clamp(float(confidence), 0, 1)
            )

        if not fields:
            return True

        fields.append("updated_at=?")

        params.append(utc_now())

        params.append(int(record["id"]))

        try:

            self.execute(
                "UPDATE knowledge SET "
                + ", ".join(fields)
                + " WHERE id=?",
                tuple(params)
            )

            return True

        except sqlite3.IntegrityError:

            logger.warning(
                "Knowledge update rejected: duplicate"
            )

            return False

    def add_relation(
        self,
        from_id,
        to_id,
        relation_type,
        confidence=0.0
    ):

        if int(from_id) == int(to_id):
            return False

        try:

            self.execute("""
                INSERT OR IGNORE INTO relations (
                    from_id,
                    to_id,
                    relation_type,
                    confidence,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                int(from_id),
                int(to_id),
                str(relation_type),
                clamp(float(confidence), 0, 1),
                utc_now()
            ))

            return True

        except sqlite3.IntegrityError:
            return False

    def create_dataset(
        self,
        name,
        description=""
    ):

        self.execute("""
            INSERT OR IGNORE INTO datasets (
                name,
                description,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?)
        """, (
            str(name),
            safe_text(description),
            utc_now(),
            utc_now()
        ))

        return self.fetchone(
            "SELECT * FROM datasets WHERE name=?",
            (str(name),)
        )

    def add_to_dataset(
        self,
        dataset_id,
        knowledge_id
    ):

        try:

            self.execute("""
                INSERT OR IGNORE INTO dataset_records (
                    dataset_id,
                    knowledge_id,
                    added_at
                )
                VALUES (?, ?, ?)
            """, (
                int(dataset_id),
                int(knowledge_id),
                utc_now()
            ))

            self.execute("""
                UPDATE datasets
                SET record_count=(
                    SELECT COUNT(*)
                    FROM dataset_records
                    WHERE dataset_id=?
                ),
                updated_at=?
                WHERE id=?
            """, (
                int(dataset_id),
                utc_now(),
                int(dataset_id)
            ))

            return True

        except sqlite3.IntegrityError:
            return False

    def set_ingestion_state(
        self,
        source_name,
        cursor_value=None,
        success=False,
        received=0,
        inserted=0,
        error=None,
        metadata=None
    ):

        now = utc_now()

        self.execute("""
            INSERT INTO ingestion_state (
                source_name,
                cursor_value,
                last_success,
                last_attempt,
                records_received,
                records_inserted,
                error,
                metadata_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(source_name)
            DO UPDATE SET
                cursor_value=excluded.cursor_value,
                last_success=CASE
                    WHEN ?=1
                    THEN excluded.last_attempt
                    ELSE ingestion_state.last_success
                END,
                last_attempt=excluded.last_attempt,
                records_received=
                    ingestion_state.records_received
                    + excluded.records_received,
                records_inserted=
                    ingestion_state.records_inserted
                    + excluded.records_inserted,
                error=excluded.error,
                metadata_json=excluded.metadata_json
        """, (
            str(source_name),
            cursor_value,
            now if success else None,
            now,
            int(received),
            int(inserted),
            safe_text(error or ""),
            safe_json_dumps(metadata or {}),
            1 if success else 0
        ))

    def get_ingestion_state(self, source_name):

        return self.fetchone("""
            SELECT * FROM ingestion_state
            WHERE source_name=?
        """, (str(source_name),))

    def statistics(self):

        return {
            "knowledge": self.count("knowledge"),
            "datasets": self.count("datasets"),
            "dataset_records": self.count("dataset_records"),
            "relations": self.count("relations"),
            "keywords": self.count("keywords"),
            "fts5": self.fts_available,
            "integrity": self.integrity_check()
        }


# ============================================================
# DATABASE MANAGER
# ============================================================

class AstraDatabaseManager:

    def __init__(self):

        self.main = AstraDatabase()

        self.evidence = AstraEvidenceDatabase()

        self.genesis = AstraGenesisDatabase()

    def statistics(self):

        return {
            "main": self.main.statistics(),
            "evidence": self.evidence.statistics(),
            "genesis": self.genesis.statistics()
        }

    def integrity_check(self):

        return {
            "main": self.main.integrity_check(),
            "evidence": self.evidence.integrity_check(),
            "genesis": self.genesis.integrity_check()
        }

    def backup_all(self, directory=None):

        directory = (
            directory
            or Config.DATABASE_BACKUP_DIR
        )

        ensure_directory(directory)

        stamp = datetime.now(
            timezone.utc
        ).strftime("%Y%m%d_%H%M%S")

        paths = {
            "main": os.path.join(
                directory,
                f"main_{stamp}.db"
            ),
            "evidence": os.path.join(
                directory,
                f"evidence_{stamp}.db"
            ),
            "genesis": os.path.join(
                directory,
                f"genesis_{stamp}.db"
            )
        }

        self.main.backup(paths["main"])

        self.evidence.backup(
            paths["evidence"]
        )

        self.genesis.backup(
            paths["genesis"]
        )

        return paths


# ============================================================
# GLOBAL DATABASE INSTANCES
# ============================================================

DATABASES = AstraDatabaseManager()

db = DATABASES.main

evidence_db = DATABASES.evidence

genesis_db = DATABASES.genesis


logger.info(
    "ASTRA DATABASE ENGINE 7.9 initialized"
)


# ============================================================
# END OF PART 2
# NEXT: HTTP CLIENT + MODEL ROUTER
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 — PART 3/8
# HTTP CLIENT + MODEL ROUTER + ASTRA BRAIN
# ============================================================

from dataclasses import dataclass, field


# ============================================================
# MODEL RESPONSE
# ============================================================

@dataclass
class ModelResponse:

    text: str = ""

    provider: str = ""

    model: str = ""

    success: bool = False

    error: Optional[str] = None

    latency: float = 0.0

    usage: Dict[str, Any] = field(
        default_factory=dict
    )

    raw: Dict[str, Any] = field(
        default_factory=dict
    )


# ============================================================
# HTTP CLIENT
# ============================================================

class AstraHTTPClient:

    def __init__(self):

        self.session = None

        self.timeout = aiohttp.ClientTimeout(
            total=Config.REQUEST_TIMEOUT,
            connect=Config.CONNECT_TIMEOUT
        )

        self.semaphore = asyncio.Semaphore(
            Config.MAX_CONCURRENT_REQUESTS
        )

    async def start(self):

        if self.session and not self.session.closed:
            return

        connector = aiohttp.TCPConnector(
            limit=Config.MAX_CONCURRENT_REQUESTS,
            ttl_dns_cache=300
        )

        self.session = aiohttp.ClientSession(
            timeout=self.timeout,
            connector=connector,
            headers={
                "User-Agent": Config.USER_AGENT
            }
        )

    async def close(self):

        if self.session and not self.session.closed:
            await self.session.close()

        self.session = None

    async def request(
        self,
        method,
        url,
        headers=None,
        params=None,
        json_data=None,
        data=None,
        retries=None
    ):

        if not valid_http_url(url):
            raise ValueError("Invalid HTTP URL")

        await self.start()

        retries = (
            Config.MAX_RETRIES
            if retries is None
            else int(retries)
        )

        last_error = None

        for attempt in range(retries + 1):

            try:

                async with self.semaphore:

                    async with self.session.request(
                        method.upper(),
                        url,
                        headers=headers,
                        params=params,
                        json=json_data,
                        data=data
                    ) as response:

                        body = await response.text()

                        if response.status >= 400:

                            if response.status in (
                                429, 500, 502, 503, 504
                            ) and attempt < retries:

                                await asyncio.sleep(
                                    Config.RETRY_DELAY * (
                                        attempt + 1
                                    )
                                )

                                continue

                            raise RuntimeError(
                                f"HTTP {response.status}: "
                                f"{body[:1000]}"
                            )

                        try:
                            return json.loads(body)
                        except json.JSONDecodeError:
                            return {
                                "text": body,
                                "status": response.status
                            }

            except (
                aiohttp.ClientError,
                asyncio.TimeoutError,
                RuntimeError
            ) as exc:

                last_error = exc

                if attempt < retries:

                    await asyncio.sleep(
                        Config.RETRY_DELAY * (
                            attempt + 1
                        )
                    )

        raise RuntimeError(
            f"HTTP request failed: {last_error}"
        )


# ============================================================
# PROVIDER CONFIGURATION
# ============================================================

@dataclass
class AIProvider:

    name: str

    base_url: str

    api_key: str

    model: str

    priority: int

    enabled: bool = True

    supports_reasoning: bool = False

    failures: int = 0

    successes: int = 0

    last_error: Optional[str] = None

    last_success: Optional[str] = None

    cooldown_until: float = 0.0


# ============================================================
# MODEL ROUTER
# ============================================================

class AstraModelRouter:

    def __init__(self, http=None):

        self.http = http or AstraHTTPClient()

        self.providers = {}

        self.register_default_providers()

    def register(
        self,
        name,
        base_url,
        api_key,
        model,
        priority,
        supports_reasoning=False
    ):

        if not base_url or not model:
            return False

        self.providers[name] = AIProvider(
            name=name,
            base_url=base_url.rstrip("/"),
            api_key=api_key,
            model=model,
            priority=priority,
            supports_reasoning=supports_reasoning
        )

        return True

    def register_default_providers(self):

        self.register(
            name="deepseek",
            base_url=Config.DEEPSEEK_BASE_URL,
            api_key=Config.DEEPSEEK_API_KEY,
            model=Config.DEEPSEEK_CHAT_MODEL,
            priority=1,
            supports_reasoning=True
        )

        self.register(
            name="neai_custom",
            base_url=Config.NEAI_API_URL,
            api_key=Config.NEAI_API_KEY,
            model=Config.NEAI_MODEL,
            priority=2
        )

        self.register(
            name="backup",
            base_url=Config.BACKUP_API_URL,
            api_key=Config.BACKUP_API_KEY,
            model=Config.BACKUP_MODEL,
            priority=3
        )

        # OVH / keyless endpoint:
        # Используется только если endpoint действительно
        # предоставляет совместимый OpenAI API.
        if Config.KEYLESS_AI_URL:

            self.register(
                name="keyless",
                base_url=Config.KEYLESS_AI_URL,
                api_key="",
                model=Config.KEYLESS_AI_MODEL,
                priority=4
            )

    def available_providers(
        self,
        reasoning=False
    ):

        now = time.time()

        result = []

        for provider in self.providers.values():

            if not provider.enabled:
                continue

            if provider.cooldown_until > now:
                continue

            if (
                reasoning
                and provider.name == "deepseek"
            ):
                result.append(provider)
                continue

            if (
                reasoning
                and not provider.supports_reasoning
                and provider.name != "keyless"
            ):
                result.append(provider)
                continue

            result.append(provider)

        return sorted(
            result,
            key=lambda item: (
                item.priority,
                -item.successes,
                item.failures
            )
        )

    def select_provider(
        self,
        task_type="balanced"
    ):

        reasoning = task_type in (
            "reasoning",
            "research",
            "coding"
        )

        providers = self.available_providers(
            reasoning=reasoning
        )

        if not providers:
            return None

        return providers[0]

    async def call_provider(
        self,
        provider,
        messages,
        task_type="balanced",
        temperature=0.7,
        max_tokens=None
    ):

        started = time.monotonic()

        model = provider.model

        if (
            provider.name == "deepseek"
            and task_type == "reasoning"
        ):
            model = Config.DEEPSEEK_REASONER_MODEL

        endpoint = (
            provider.base_url.rstrip("/")
            + "/chat/completions"
        )

        headers = {
            "Content-Type": "application/json"
        }

        if provider.api_key:

            headers["Authorization"] = (
                "Bearer " + provider.api_key
            )

        payload = {
            "model": model,
            "messages": messages,
            "stream": False
        }

        # Некоторые reasoning-модели не принимают
        # стандартные параметры temperature.
        is_reasoner = (
            provider.name == "deepseek"
            and model == Config.DEEPSEEK_REASONER_MODEL
        )

        if not is_reasoner:

            payload["temperature"] = float(
                clamp(temperature, 0, 2)
            )

        if max_tokens is not None:

            payload["max_tokens"] = int(
                clamp(max_tokens, 1, 12000)
            )

        try:

            result = await self.http.request(
                "POST",
                endpoint,
                headers=headers,
                json_data=payload
            )

            choices = result.get("choices", [])

            if not choices:

                raise RuntimeError(
                    "Provider returned no choices"
                )

            message = choices[0].get(
                "message", {}
            )

            text = message.get("content", "")

            if isinstance(text, list):

                text = "\n".join(
                    str(part.get("text", ""))
                    for part in text
                    if isinstance(part, dict)
                )

            if not text:

                reasoning_content = message.get(
                    "reasoning_content"
                )

                if reasoning_content:
                    text = reasoning_content

            if not text:

                raise RuntimeError(
                    "Provider returned empty response"
                )

            provider.successes += 1

            provider.failures = 0

            provider.last_success = utc_now()

            provider.last_error = None

            provider.cooldown_until = 0

            return ModelResponse(
                text=str(text),
                provider=provider.name,
                model=model,
                success=True,
                latency=(
                    time.monotonic() - started
                ),
                usage=result.get("usage", {}),
                raw=result
            )

        except Exception as exc:

            provider.failures += 1

            provider.last_error = str(exc)[:500]

            provider.cooldown_until = (
                time.time()
                + min(
                    300,
                    10 * provider.failures
                )
            )

            logger.warning(
                "Provider %s failed: %s",
                provider.name,
                exc
            )

            return ModelResponse(
                provider=provider.name,
                model=model,
                success=False,
                error=str(exc),
                latency=(
                    time.monotonic() - started
                )
            )

    async def generate(
        self,
        messages,
        task_type="balanced",
        temperature=0.7,
        max_tokens=None,
        preferred_provider=None
    ):

        providers = self.available_providers(
            reasoning=task_type in (
                "reasoning",
                "research",
                "coding"
            )
        )

        if preferred_provider:

            providers.sort(
                key=lambda item: (
                    item.name != preferred_provider,
                    item.priority
                )
            )

        if not providers:

            return ModelResponse(
                success=False,
                error=(
                    "Нет доступных AI-провайдеров. "
                    "Проверь API-ключи и настройки."
                )
            )

        last_response = None

        for provider in providers:

            response = await self.call_provider(
                provider=provider,
                messages=messages,
                task_type=task_type,
                temperature=temperature,
                max_tokens=max_tokens
            )

            if response.success:
                return response

            last_response = response

            if not Config.ENABLE_MODEL_FALLBACK:
                break

        return last_response or ModelResponse(
            success=False,
            error="All providers failed"
        )

    def health(self):

        result = {}

        for name, provider in self.providers.items():

            result[name] = {
                "model": provider.model,
                "enabled": provider.enabled,
                "successes": provider.successes,
                "failures": provider.failures,
                "last_error": provider.last_error,
                "last_success": provider.last_success,
                "cooldown": max(
                    0,
                    int(
                        provider.cooldown_until
                        - time.time()
                    )
                )
            }

        return result


# ============================================================
# ASTRA BRAIN
# Main AI interface
# ============================================================

class AstraBrain:

    def __init__(self, router=None):

        self.http = AstraHTTPClient()

        self.router = (
            router
            or AstraModelRouter(self.http)
        )

    def build_system_prompt(
        self,
        mode="astra",
        additional_context=None
    ):

        base = MODE_PROMPTS.get(
            mode,
            MODE_PROMPTS["astra"]
        )

        system = (
            "Ты NeAI ASTRA 7.9 ULTRA MAX.\n"
            "Работай точно, безопасно и честно.\n"
            "Не выдумывай источники, цитаты, "
            "ссылки и результаты поиска.\n"
            "Если информации недостаточно, "
            "прямо сообщи об ограничениях.\n\n"
            + base
        )

        if additional_context:

            system += (
                "\n\nДополнительный контекст:\n"
                + truncate_text(
                    additional_context,
                    12000
                )
            )

        return system

    async def ask(
        self,
        user_id,
        prompt,
        mode=None,
        history=None,
        memory=None,
        additional_context=None,
        preferred_provider=None
    ):

        prompt = safe_text(prompt)

        if not prompt:

            return ModelResponse(
                success=False,
                error="Пустой запрос"
            )

        if mode not in AI_MODES:
            mode = "astra"

        messages = [
            {
                "role": "system",
                "content": self.build_system_prompt(
                    mode,
                    additional_context
                )
            }
        ]

        if memory:

            messages.append({
                "role": "system",
                "content": (
                    "Сохранённая память пользователя:\n"
                    + truncate_text(memory, 5000)
                )
            })

        if history:

            for item in history[-Config.MAX_HISTORY_MESSAGES:]:

                role = item.get("role", "user")

                if role not in (
                    "user",
                    "assistant"
                ):
                    continue

                messages.append({
                    "role": role,
                    "content": truncate_text(
                        item.get("content", ""),
                        12000
                    )
                })

        messages.append({
            "role": "user",
            "content": prompt
        })

        mode_data = AI_MODES.get(mode, {})

        task_type = mode_data.get(
            "model_type",
            "balanced"
        )

        response = await self.router.generate(
            messages=messages,
            task_type=task_type,
            max_tokens=Config.MAX_RESPONSE_TOKENS,
            preferred_provider=preferred_provider
        )

        return response

    async def close(self):

        await self.http.close()


# ============================================================
# GLOBAL AI ENGINE
# ============================================================

MODEL_ROUTER = AstraModelRouter()

brain = AstraBrain(MODEL_ROUTER)


logger.info(
    "ASTRA MODEL ROUTER 7.9 initialized"
)


# ============================================================
# END OF PART 3
# NEXT: REAL SOURCE SEARCH + DEEP RESEARCH
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# PART 4/8 — REAL SOURCE SEARCH ENGINE
# Crossref + OpenAlex + Europe PMC + arXiv
# ============================================================

import xml.etree.ElementTree as ET
import inspect
from urllib.parse import quote


@dataclass
class AstraSourceRecord:
    title: str = ""
    url: str = ""
    doi: str = ""
    authors: str = ""
    abstract: str = ""
    publisher: str = ""
    publication_date: str = ""
    provider: str = ""
    external_id: str = ""
    source_type: str = "scientific"
    verification_status: str = "metadata_confirmed"
    collected_at: str = field(default_factory=utc_now)
    metadata: dict = field(default_factory=dict)

    def to_dict(self):
        return {
            "title": self.title,
            "url": self.url,
            "doi": self.doi,
            "authors": self.authors,
            "abstract": self.abstract,
            "publisher": self.publisher,
            "publication_date": self.publication_date,
            "provider": self.provider,
            "external_id": self.external_id,
            "source_type": self.source_type,
            "verification_status": self.verification_status,
            "collected_at": self.collected_at,
            "metadata": self.metadata,
        }


class AstraRealSourceEngine:

    def __init__(self):
        self.timeout = aiohttp.ClientTimeout(total=25)
        self.semaphore = asyncio.Semaphore(5)
        self.session = None

        self.providers = {
            "crossref": True,
            "openalex": True,
            "europe_pmc": True,
            "arxiv": True,
        }

        self.statistics = {
            "requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "records_found": 0,
            "records_saved": 0,
            "duplicates": 0,
        }

    async def start(self):
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(
                timeout=self.timeout,
                headers={
                    "User-Agent": "NeAI-ASTRA/7.9 research-engine"
                }
            )

    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()

    async def request_json(self, url, params=None, headers=None):
        await self.start()

        async with self.semaphore:
            self.statistics["requests"] += 1

            try:
                async with self.session.get(
                    url,
                    params=params,
                    headers=headers
                ) as response:

                    if response.status != 200:
                        self.statistics["failed_requests"] += 1
                        logger.warning(
                            "Source API HTTP %s: %s",
                            response.status,
                            url
                        )
                        return None

                    self.statistics["successful_requests"] += 1
                    return await response.json(content_type=None)

            except Exception as exc:
                self.statistics["failed_requests"] += 1
                logger.warning("Source API error: %s", exc)
                return None

    async def request_text(self, url, params=None):
        await self.start()

        async with self.semaphore:
            self.statistics["requests"] += 1

            try:
                async with self.session.get(
                    url,
                    params=params
                ) as response:

                    if response.status != 200:
                        self.statistics["failed_requests"] += 1
                        return None

                    self.statistics["successful_requests"] += 1
                    return await response.text()

            except Exception as exc:
                self.statistics["failed_requests"] += 1
                logger.warning("Source text error: %s", exc)
                return None

    @staticmethod
    def clean_doi(value):
        if not value:
            return ""

        value = str(value).strip()
        value = re.sub(
            r"^(https?://)?(dx\.)?doi\.org/",
            "",
            value,
            flags=re.I
        )

        return value.strip()

    @staticmethod
    def make_doi_url(doi):
        doi = AstraRealSourceEngine.clean_doi(doi)

        if not doi:
            return ""

        return "https://doi.org/" + quote(doi, safe="/")

    @staticmethod
    def extract_crossref_date(item):
        for key in (
            "published-online",
            "published-print",
            "published",
            "created"
        ):
            date_data = item.get(key, {})
            parts = date_data.get("date-parts", [])

            if parts and parts[0]:
                return "-".join(
                    str(x).zfill(2) if i > 0 else str(x)
                    for i, x in enumerate(parts[0])
                )

        return ""

    @staticmethod
    def reconstruct_openalex_abstract(index):
        if not isinstance(index, dict):
            return ""

        words = []

        try:
            positions = []

            for word, indexes in index.items():
                for position in indexes:
                    positions.append((int(position), word))

            positions.sort(key=lambda x: x[0])
            words = [word for _, word in positions]

        except Exception:
            return ""

        return " ".join(words)

    # --------------------------------------------------------
    # CROSSREF
    # --------------------------------------------------------

    async def search_crossref(self, query, limit=5):
        url = "https://api.crossref.org/works"

        params = {
            "query.bibliographic": query,
            "rows": min(max(int(limit), 1), 20),
            "select": (
                "DOI,title,author,publisher,container-title,"
                "published,published-online,published-print,"
                "created,abstract,type,URL"
            )
        }

        email = getattr(Config, "OPENALEX_EMAIL", "")
        if email:
            params["mailto"] = email

        data = await self.request_json(url, params)

        if not data:
            return []

        items = data.get("message", {}).get("items", [])
        records = []

        for item in items:
            titles = item.get("title", [])
            title = titles[0] if titles else ""

            doi = self.clean_doi(item.get("DOI", ""))
            source_url = item.get("URL") or self.make_doi_url(doi)

            authors = []

            for author in item.get("author", []):
                name = " ".join(
                    x for x in [
                        author.get("given", ""),
                        author.get("family", "")
                    ] if x
                )

                if name:
                    authors.append(name)

            journal = item.get("container-title", [])
            publisher = (
                item.get("publisher")
                or (journal[0] if journal else "")
            )

            record = AstraSourceRecord(
                title=safe_text(title),
                url=source_url if valid_http_url(source_url) else "",
                doi=doi,
                authors=", ".join(authors),
                abstract=safe_text(item.get("abstract", "")),
                publisher=safe_text(publisher),
                publication_date=self.extract_crossref_date(item),
                provider="Crossref",
                external_id=doi,
                metadata={
                    "crossref_type": item.get("type"),
                    "journal": journal,
                    "raw_doi": item.get("DOI"),
                }
            )

            if record.title:
                records.append(record)

        return records

    # --------------------------------------------------------
    # OPENALEX
    # --------------------------------------------------------

    async def search_openalex(self, query, limit=5):
        url = "https://api.openalex.org/works"

        params = {
            "search": query,
            "per-page": min(max(int(limit), 1), 20),
        }

        api_key = getattr(Config, "OPENALEX_API_KEY", "")
        email = getattr(Config, "OPENALEX_EMAIL", "")

        if api_key:
            params["api_key"] = api_key

        if email:
            params["mailto"] = email

        data = await self.request_json(url, params)

        if not data:
            return []

        records = []

        for item in data.get("results", []):
            title = item.get("title", "")
            doi = self.clean_doi(item.get("doi", ""))

            primary = item.get("primary_location") or {}
            source = primary.get("source") or {}

            source_url = (
                primary.get("landing_page_url")
                or self.make_doi_url(doi)
                or item.get("id", "")
            )

            authors = []

            for authorship in item.get("authorships", []):
                author = authorship.get("author") or {}
                name = author.get("display_name", "")

                if name:
                    authors.append(name)

            abstract = self.reconstruct_openalex_abstract(
                item.get("abstract_inverted_index")
            )

            record = AstraSourceRecord(
                title=safe_text(title),
                url=source_url if valid_http_url(source_url) else "",
                doi=doi,
                authors=", ".join(authors),
                abstract=safe_text(abstract),
                publisher=safe_text(source.get("display_name", "")),
                publication_date=item.get("publication_date", ""),
                provider="OpenAlex",
                external_id=item.get("id", ""),
                metadata={
                    "openalex_id": item.get("id"),
                    "type": item.get("type"),
                    "cited_by_count": item.get("cited_by_count"),
                    "is_retracted": item.get("is_retracted"),
                    "open_access": item.get("open_access"),
                }
            )

            if record.title:
                records.append(record)

        return records

    # --------------------------------------------------------
    # EUROPE PMC
    # --------------------------------------------------------

    async def search_europe_pmc(self, query, limit=5):
        url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

        params = {
            "query": query,
            "format": "json",
            "pageSize": min(max(int(limit), 1), 20),
            "resultType": "core",
        }

        data = await self.request_json(url, params)

        if not data:
            return []

        records = []

        for item in data.get("resultList", {}).get("result", []):
            doi = self.clean_doi(item.get("doi", ""))
            pmid = item.get("pmid", "")
            pmcid = item.get("pmcid", "")

            if pmcid:
                source_url = (
                    "https://europepmc.org/articles/" + pmcid
                )
            elif pmid:
                source_url = (
                    "https://europepmc.org/article/MED/" + pmid
                )
            else:
                source_url = self.make_doi_url(doi)

            record = AstraSourceRecord(
                title=safe_text(item.get("title", "")),
                url=source_url if valid_http_url(source_url) else "",
                doi=doi,
                authors=safe_text(item.get("authorString", "")),
                abstract=safe_text(item.get("abstractText", "")),
                publisher=safe_text(item.get("journalTitle", "")),
                publication_date=item.get("firstPublicationDate", ""),
                provider="Europe PMC",
                external_id=pmid or pmcid or doi,
                metadata={
                    "pmid": pmid,
                    "pmcid": pmcid,
                    "journal_id": item.get("journalId"),
                    "pub_type": item.get("pubType"),
                    "is_open_access": item.get("isOpenAccess"),
                }
            )

            if record.title:
                records.append(record)

        return records

    # --------------------------------------------------------
    # ARXIV
    # --------------------------------------------------------

    async def search_arxiv(self, query, limit=5):
        url = "https://export.arxiv.org/api/query"

        params = {
            "search_query": "all:" + query,
            "start": 0,
            "max_results": min(max(int(limit), 1), 20),
            "sortBy": "relevance",
            "sortOrder": "descending",
        }

        xml_text = await self.request_text(url, params)

        if not xml_text:
            return []

        try:
            root = ET.fromstring(xml_text)
        except Exception:
            logger.exception("Could not parse arXiv XML")
            return []

        namespace = {
            "atom": "http://www.w3.org/2005/Atom",
            "arxiv": "http://arxiv.org/schemas/atom",
        }

        records = []

        for entry in root.findall("atom:entry", namespace):
            title = entry.findtext(
                "atom:title", default="", namespaces=namespace
            )

            abstract = entry.findtext(
                "atom:summary", default="", namespaces=namespace
            )

            published = entry.findtext(
                "atom:published", default="", namespaces=namespace
            )

            entry_url = entry.findtext(
                "atom:id", default="", namespaces=namespace
            )

            authors = []

            for author in entry.findall("atom:author", namespace):
                name = author.findtext(
                    "atom:name", default="", namespaces=namespace
                )

                if name:
                    authors.append(name)

            doi = self.clean_doi(
                entry.findtext(
                    "arxiv:doi", default="", namespaces=namespace
                )
            )

            record = AstraSourceRecord(
                title=safe_text(title),
                url=entry_url if valid_http_url(entry_url) else "",
                doi=doi,
                authors=", ".join(authors),
                abstract=safe_text(abstract),
                publication_date=published,
                provider="arXiv",
                external_id=entry_url,
                metadata={
                    "categories": [
                        category.attrib.get("term", "")
                        for category in entry.findall(
                            "atom:category", namespace
                        )
                    ]
                }
            )

            if record.title:
                records.append(record)

        return records

    # --------------------------------------------------------
    # DATABASE INTEGRATION
    # --------------------------------------------------------

    @staticmethod
    def call_database_method(method, values):
        """
        Adapts to the database method signature from Part 2.
        Only passes arguments accepted by that method.
        """

        try:
            signature = inspect.signature(method)
            parameters = signature.parameters

            aliases = {
                "name": "title",
                "source_name": "title",
                "source_url": "url",
                "link": "url",
                "body": "content",
                "text": "content",
                "description": "content",
                "source": "source_id",
                "source_type": "category",
                "date": "publication_date",
                "metadata_json": "metadata",
                "confidence_score": "confidence",
            }

            kwargs = {}

            for name, parameter in parameters.items():
                if name == "self":
                    continue

                key = aliases.get(name, name)

                if key in values:
                    kwargs[name] = values[key]

                elif parameter.default is inspect.Parameter.empty:
                    logger.warning(
                        "Database method requires unsupported parameter: %s",
                        name
                    )
                    return None

            return method(**kwargs)

        except Exception as exc:
            logger.warning("Database save error: %s", exc)
            return None

    def save_record(self, record):
        data = record.to_dict()

        content = (
            record.title + "\n\n"
            + record.abstract
        ).strip()

        metadata_json = safe_json_dumps(data)

        source_values = {
            "title": record.title,
            "url": record.url,
            "doi": record.doi,
            "authors": record.authors,
            "abstract": record.abstract,
            "publisher": record.publisher,
            "publication_date": record.publication_date,
            "provider": record.provider,
            "external_id": record.external_id,
            "source_type": record.source_type,
            "content": content,
            "metadata": metadata_json,
            "verification_status": record.verification_status,
            "collected_at": record.collected_at,
        }

        source_id = None

        add_source = getattr(evidence_db, "add_source", None)

        if callable(add_source):
            source_id = self.call_database_method(
                add_source,
                source_values
            )

        knowledge_values = {
            "title": record.title,
            "content": content,
            "category": "research",
            "source_id": source_id,
            "source_url": record.url,
            "source": source_id,
            "confidence": 0.65,
            "metadata": metadata_json,
            "provider": record.provider,
            "created_at": record.collected_at,
        }

        add_knowledge = getattr(
            genesis_db,
            "add_knowledge",
            None
        )

        if callable(add_knowledge):
            self.call_database_method(
                add_knowledge,
                knowledge_values
            )

        self.statistics["records_saved"] += 1
        return source_id

    # --------------------------------------------------------
    # DEDUPLICATION
    # --------------------------------------------------------

    @staticmethod
    def record_identity(record):
        if record.doi:
            return "doi:" + record.doi.lower()

        if record.url:
            return "url:" + normalize_source_url(record.url)

        return make_hash(
            normalize_text(record.title)
        )

    def deduplicate(self, records):
        unique = {}
        duplicates = 0

        for record in records:
            identity = self.record_identity(record)

            if not identity or identity == "url:":
                identity = make_hash(record.title)

            if identity in unique:
                duplicates += 1

                existing = unique[identity]

                if len(record.abstract) > len(existing.abstract):
                    existing.abstract = record.abstract

                if not existing.authors and record.authors:
                    existing.authors = record.authors

                continue

            unique[identity] = record

        self.statistics["duplicates"] += duplicates

        return list(unique.values())

    # --------------------------------------------------------
    # MULTI-SOURCE SEARCH
    # --------------------------------------------------------

    async def search_all(self, query, limit_each=5, save=True):
        query = safe_text(query).strip()

        if not query:
            return {
                "success": False,
                "query": query,
                "sources": [],
                "errors": ["Empty search query"],
            }

        tasks = [
            self.search_crossref(query, limit_each),
            self.search_openalex(query, limit_each),
            self.search_europe_pmc(query, limit_each),
            self.search_arxiv(query, limit_each),
        ]

        results = await asyncio.gather(
            *tasks,
            return_exceptions=True
        )

        all_records = []
        errors = []

        provider_names = [
            "Crossref",
            "OpenAlex",
            "Europe PMC",
            "arXiv",
        ]

        for provider, result in zip(provider_names, results):
            if isinstance(result, Exception):
                errors.append(provider + ": " + str(result))
                logger.warning(
                    "Research provider failed: %s",
                    provider,
                    exc_info=result
                )
                continue

            if result:
                all_records.extend(result)

        unique_records = self.deduplicate(all_records)

        self.statistics["records_found"] += len(unique_records)

        if save:
            for record in unique_records:
                self.save_record(record)

        return {
            "success": bool(unique_records),
            "query": query,
            "total_found": len(all_records),
            "unique_found": len(unique_records),
            "sources": [
                record.to_dict()
                for record in unique_records
            ],
            "errors": errors,
            "statistics": dict(self.statistics),
        }

    # --------------------------------------------------------
    # SOURCE REPORT
    # --------------------------------------------------------

    def format_sources(self, result, max_sources=15):
        sources = result.get("sources", [])

        if not sources:
            return "По этому запросу источники не найдены."

        output = [
            "ASTRA — РЕЗУЛЬТАТЫ ПОИСКА",
            "Запрос: " + result.get("query", ""),
            "Уникальных источников: " + str(len(sources)),
            "",
        ]

        for index, source in enumerate(
            sources[:max_sources], 1
        ):
            output.extend([
                str(index) + ". " + source.get("title", "Без названия"),
                "Провайдер: " + source.get("provider", "Неизвестен"),
                "Авторы: " + (
                    source.get("authors") or "Не указаны"
                ),
                "Дата: " + (
                    source.get("publication_date") or "Не указана"
                ),
                "DOI: " + (
                    source.get("doi") or "Не указан"
                ),
                "Ссылка: " + (
                    source.get("url") or "Не предоставлена"
                ),
                "Статус: " + source.get(
                    "verification_status", "unverified"
                ),
                "",
            ])

        if result.get("errors"):
            output.append("Ошибки отдельных каталогов:")
            output.extend(result["errors"])

        return "\n".join(output)


# ============================================================
# GLOBAL RESEARCH ENGINE
# ============================================================

ASTRA_SOURCES = AstraRealSourceEngine()


async def astra_search_sources(query, limit=5):
    return await ASTRA_SOURCES.search_all(
        query=query,
        limit_each=limit,
        save=True
    )


async def astra_close_sources():
    await ASTRA_SOURCES.close()


def astra_source_statistics():
    return dict(ASTRA_SOURCES.statistics)


# ============================================================
# END OF PART 4
# NEXT: SIX AGENTS + UNIFIED TRUTH ENGINE
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# PART 5/8 — SIX AGENTS + UNIFIED TRUTH ENGINE
# ============================================================

import difflib
from collections import Counter


# ============================================================
# AGENT CONFIGURATION
# ============================================================

ASTRA_AGENT_ROLES = {
    "coordinator": {
        "name": "ASTRA COORDINATOR",
        "role": "Планирование исследования и постановка задач.",
        "prompt": """
Ты главный координатор исследовательской системы ASTRA.
Определи, что именно нужно выяснить.
Раздели сложный вопрос на проверяемые задачи.
Не выдумывай факты и источники.
"""
    },

    "researcher": {
        "name": "ASTRA RESEARCHER",
        "role": "Поиск и анализ информации.",
        "prompt": """
Ты исследователь ASTRA.
Изучи предоставленные материалы.
Выдели важные факты, даты, определения и закономерности.
Отделяй подтверждённую информацию от предположений.
Не создавай несуществующие источники.
"""
    },

    "verifier": {
        "name": "ASTRA VERIFIER",
        "role": "Проверка источников и утверждений.",
        "prompt": """
Ты проверяющий агент ASTRA.
Для каждого важного утверждения оцени:
1. Есть ли источник?
2. Можно ли открыть оригинальную ссылку?
3. Есть ли DOI или идентификатор?
4. Есть ли независимое подтверждение?
5. Не устарела ли информация?

Не называй утверждение доказанным только потому,
что оно встречается в поисковой выдаче.
"""
    },

    "critic": {
        "name": "ASTRA CRITIC",
        "role": "Поиск ошибок и слабых мест.",
        "prompt": """
Ты критический аналитик ASTRA.
Ищи логические ошибки, неподтверждённые выводы,
неполные данные, сомнительные предположения
и возможные ошибки интерпретации.
Не соглашайся с выводом без проверки.
"""
    },

    "contradiction": {
        "name": "ASTRA CONTRADICTION",
        "role": "Поиск противоречий.",
        "prompt": """
Ты агент поиска противоречий ASTRA.
Сравни найденные утверждения.
Найди расхождения в цифрах, датах, определениях
и выводах разных источников.
Не скрывай противоречия.
Если данных недостаточно, прямо укажи это.
"""
    },

    "synthesizer": {
        "name": "ASTRA SYNTHESIZER",
        "role": "Создание итогового ответа.",
        "prompt": """
Ты синтезирующий агент ASTRA.
Создай ясный и структурированный ответ
на основании результатов остальных агентов.
Используй только доступные доказательства.
Добавляй ссылки на источники в формате [S1], [S2].
Не придумывай ссылки, даты, авторов и факты.
Отдельно обозначай неопределённость.
"""
    }
}


# ============================================================
# COMMON MODEL ADAPTER
# ============================================================

def astra_extract_model_text(response):
    if response is None:
        return ""

    if isinstance(response, str):
        return response

    if isinstance(response, dict):
        for key in ("content", "text", "answer", "response"):
            value = response.get(key)

            if isinstance(value, str) and value.strip():
                return value

    for key in ("content", "text", "answer", "response"):
        value = getattr(response, key, None)

        if isinstance(value, str) and value.strip():
            return value

    return str(response)


async def astra_call_brain(
    prompt,
    mode="research",
    additional_context=""
):
    """
    Compatibility adapter for AstraBrain from Part 3.
    Supports different ask() parameter names.
    """

    ask_method = getattr(brain, "ask", None)

    if not callable(ask_method):
        return ""

    try:
        signature = inspect.signature(ask_method)
        parameters = signature.parameters

        values = {
            "message": prompt,
            "query": prompt,
            "prompt": prompt,
            "text": prompt,
            "user_message": prompt,
            "mode": mode,
            "additional_context": additional_context,
            "context": additional_context,
            "system_context": additional_context,
        }

        kwargs = {}

        for name, parameter in parameters.items():
            if name == "self":
                continue

            if name in values:
                kwargs[name] = values[name]

        if not any(
            key in kwargs
            for key in ("message", "query", "prompt", "text", "user_message")
        ):
            result = ask_method(prompt)
        else:
            result = ask_method(**kwargs)

        if inspect.isawaitable(result):
            result = await result

        return astra_extract_model_text(result)

    except Exception as exc:
        logger.warning("ASTRA brain call failed: %s", exc)
        return ""


# ============================================================
# AGENT RESULT
# ============================================================

@dataclass
class AstraAgentResult:
    agent_id: str
    agent_name: str
    success: bool
    output: str
    error: str = ""
    duration: float = 0.0

    def to_dict(self):
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "success": self.success,
            "output": self.output,
            "error": self.error,
            "duration": round(self.duration, 3),
        }


# ============================================================
# SIX AGENT ORCHESTRATOR
# ============================================================

class AstraAgentTeam:

    def __init__(self):
        self.roles = ASTRA_AGENT_ROLES
        self.semaphore = asyncio.Semaphore(2)

        self.statistics = {
            "runs": 0,
            "successful_agents": 0,
            "failed_agents": 0,
        }

    async def run_agent(
        self,
        agent_id,
        task,
        research_context=""
    ):
        config = self.roles.get(agent_id)

        if not config:
            return AstraAgentResult(
                agent_id=agent_id,
                agent_name="UNKNOWN",
                success=False,
                output="",
                error="Unknown agent"
            )

        started = time.monotonic()

        prompt = (
            config["prompt"]
            + "\n\nЗАДАЧА:\n"
            + safe_text(task)
            + "\n\nМАТЕРИАЛЫ:\n"
            + safe_text(research_context)
        )

        async with self.semaphore:
            try:
                output = await astra_call_brain(
                    prompt,
                    mode="research"
                )

                duration = time.monotonic() - started

                if output.strip():
                    self.statistics["successful_agents"] += 1

                    return AstraAgentResult(
                        agent_id=agent_id,
                        agent_name=config["name"],
                        success=True,
                        output=output,
                        duration=duration
                    )

                self.statistics["failed_agents"] += 1

                return AstraAgentResult(
                    agent_id=agent_id,
                    agent_name=config["name"],
                    success=False,
                    output="",
                    error="AI provider unavailable",
                    duration=duration
                )

            except Exception as exc:
                self.statistics["failed_agents"] += 1

                return AstraAgentResult(
                    agent_id=agent_id,
                    agent_name=config["name"],
                    success=False,
                    output="",
                    error=str(exc),
                    duration=time.monotonic() - started
                )

    async def run_team(
        self,
        task,
        research_context=""
    ):
        self.statistics["runs"] += 1

        agent_ids = [
            "coordinator",
            "researcher",
            "verifier",
            "critic",
            "contradiction",
        ]

        tasks = [
            self.run_agent(
                agent_id,
                task,
                research_context
            )
            for agent_id in agent_ids
        ]

        results = await asyncio.gather(
            *tasks,
            return_exceptions=True
        )

        normalized = []

        for agent_id, result in zip(agent_ids, results):
            if isinstance(result, Exception):
                normalized.append(
                    AstraAgentResult(
                        agent_id=agent_id,
                        agent_name=self.roles[agent_id]["name"],
                        success=False,
                        output="",
                        error=str(result)
                    )
                )
            else:
                normalized.append(result)

        return normalized

    async def synthesize(
        self,
        task,
        research_context,
        agent_results
    ):
        successful = [
            result for result in agent_results
            if result.success
        ]

        if not successful:
            return ""

        agent_text = "\n\n".join(
            result.agent_name + ":\n" + result.output
            for result in successful
        )

        prompt = (
            self.roles["synthesizer"]["prompt"]
            + "\n\nВОПРОС:\n"
            + safe_text(task)
            + "\n\nИСТОЧНИКИ:\n"
            + safe_text(research_context)
            + "\n\nАНАЛИЗ АГЕНТОВ:\n"
            + agent_text
        )

        return await astra_call_brain(
            prompt,
            mode="research"
        )


ASTRA_AGENTS = AstraAgentTeam()


# ============================================================
# TRUTH ENGINE — CLAIM EXTRACTION
# ============================================================

class AstraUnifiedTruthEngine:

    def __init__(self):
        self.minimum_independent_sources = 2

        self.statistics = {
            "analyses": 0,
            "claims_detected": 0,
            "conflicts_detected": 0,
        }

    @staticmethod
    def clean_claim(text):
        text = safe_text(text)
        text = re.sub(r"\s+", " ", text)
        return text.strip(" \t\r\n-•")

    @staticmethod
    def extract_sentences(text):
        if not text:
            return []

        parts = re.split(
            r"(?<=[.!?])\s+|\n+",
            text
        )

        return [
            AstraUnifiedTruthEngine.clean_claim(part)
            for part in parts
            if len(part.strip()) >= 25
        ]

    @staticmethod
    def tokenize(text):
        words = re.findall(
            r"[a-zа-яё0-9]{3,}",
            normalize_text(text),
            flags=re.I
        )

        ignored = {
            "это", "как", "что", "для", "при", "или",
            "the", "and", "for", "with", "from",
            "this", "that", "were", "have"
        }

        return set(
            word for word in words
            if word not in ignored
        )

    @staticmethod
    def similarity(first, second):
        a = AstraUnifiedTruthEngine.tokenize(first)
        b = AstraUnifiedTruthEngine.tokenize(second)

        if not a or not b:
            return 0.0

        intersection = len(a & b)
        union = len(a | b)

        jaccard = intersection / max(union, 1)

        sequence = difflib.SequenceMatcher(
            None,
            normalize_text(first),
            normalize_text(second)
        ).ratio()

        return max(jaccard, sequence * 0.7)

    @staticmethod
    def has_negation(text):
        normalized = normalize_text(text)

        markers = (
            "не ",
            "нет ",
            "никогда ",
            "невозможно ",
            "отсутствует ",
            "not ",
            "no ",
            "never ",
            "without ",
            "false ",
        )

        return any(
            marker in normalized
            for marker in markers
        )

    # --------------------------------------------------------
    # SOURCE QUALITY ESTIMATION
    # --------------------------------------------------------

    def evaluate_source(self, source):
        score = 0.0
        reasons = []

        provider = source.get("provider", "").lower()

        if provider in (
            "crossref",
            "openalex",
            "europe pmc",
            "arxiv"
        ):
            score += 0.20
            reasons.append("Получены метаданные научного каталога")

        if source.get("doi"):
            score += 0.15
            reasons.append("Есть DOI")

        if source.get("url") and valid_http_url(source["url"]):
            score += 0.10
            reasons.append("Есть HTTP(S) ссылка")

        if source.get("authors"):
            score += 0.05
            reasons.append("Указаны авторы")

        if source.get("publication_date"):
            score += 0.05
            reasons.append("Указана дата публикации")

        if source.get("abstract"):
            score += 0.05
            reasons.append("Есть аннотация")

        metadata = source.get("metadata") or {}

        if metadata.get("is_retracted") is True:
            score -= 0.40
            reasons.append("Обнаружена отметка о ретракции")

        if metadata.get("is_open_access") is True:
            reasons.append("Указан открытый доступ")

        return {
            "score": round(clamp(score, 0.0, 1.0), 3),
            "reasons": reasons,
            "provider": source.get("provider", ""),
            "status": source.get(
                "verification_status",
                "unverified"
            ),
        }

    # --------------------------------------------------------
    # CLAIM COMPARISON
    # --------------------------------------------------------

    def detect_conflicts(self, claims):
        conflicts = []
        used = set()

        for i, first in enumerate(claims):
            for j in range(i + 1, len(claims)):
                second = claims[j]

                similarity = self.similarity(
                    first["text"],
                    second["text"]
                )

                if similarity < 0.38:
                    continue

                opposite = (
                    self.has_negation(first["text"])
                    != self.has_negation(second["text"])
                )

                if opposite:
                    key = (i, j)

                    if key not in used:
                        conflicts.append({
                            "claim_a": first["text"],
                            "claim_b": second["text"],
                            "similarity": round(similarity, 3),
                            "type": "possible_opposition",
                            "requires_manual_review": True,
                        })

                        used.add(key)

        return conflicts

    # --------------------------------------------------------
    # SOURCE DIVERSITY
    # --------------------------------------------------------

    @staticmethod
    def source_diversity(sources):
        providers = set()

        for source in sources:
            provider = source.get("provider")

            if provider:
                providers.add(provider.lower())

        return {
            "unique_providers": len(providers),
            "providers": sorted(providers),
        }

    # --------------------------------------------------------
    # MAIN TRUTH ANALYSIS
    # --------------------------------------------------------

    def analyze(self, research_result):
        self.statistics["analyses"] += 1

        sources = research_result.get("sources", [])

        claims = []

        for index, source in enumerate(sources, 1):
            abstract = source.get("abstract", "")
            title = source.get("title", "")

            combined = (title + ". " + abstract).strip()

            for sentence in self.extract_sentences(combined):
                claims.append({
                    "text": sentence,
                    "source_index": index,
                    "provider": source.get("provider", ""),
                    "source_url": source.get("url", ""),
                })

        conflicts = self.detect_conflicts(claims)

        source_scores = []

        for index, source in enumerate(sources, 1):
            evaluation = self.evaluate_source(source)

            evaluation["source_index"] = index
            source_scores.append(evaluation)

        diversity = self.source_diversity(sources)

        valid_sources = [
            source for source in sources
            if source.get("url")
            and valid_http_url(source["url"])
        ]

        unique_dois = {
            source.get("doi", "").lower()
            for source in sources
            if source.get("doi")
        }

        unique_urls = {
            normalize_source_url(source.get("url", ""))
            for source in valid_sources
        }

        independent_count = len(
            unique_dois | unique_urls
        )

        # This is an evidence-coverage indicator,
        # not a probability that the answer is true.
        coverage = 0.0

        if sources:
            coverage += min(len(sources) / 5, 1.0) * 0.35

        coverage += min(
            diversity["unique_providers"] / 4,
            1.0
        ) * 0.30

        coverage += min(
            independent_count / 4,
            1.0
        ) * 0.20

        if valid_sources:
            coverage += 0.15

        coverage = round(
            clamp(coverage, 0.0, 1.0),
            3
        )

        self.statistics["claims_detected"] += len(claims)
        self.statistics["conflicts_detected"] += len(conflicts)

        return {
            "source_count": len(sources),
            "claim_count": len(claims),
            "conflicts": conflicts,
            "source_scores": source_scores,
            "source_diversity": diversity,
            "independent_source_count": independent_count,
            "evidence_coverage": coverage,
            "evidence_level": (
                "insufficient"
                if not sources
                else "limited"
                if coverage < 0.35
                else "moderate"
                if coverage < 0.70
                else "broad"
            ),
            "warning": (
                "Показатель охвата доказательствами не является "
                "вероятностью истинности утверждения."
            ),
        }


ASTRA_TRUTH = AstraUnifiedTruthEngine()


# ============================================================
# RESEARCH CONTEXT BUILDER
# ============================================================

def astra_build_research_context(
    research_result,
    max_sources=12,
    max_chars=18000
):
    sources = research_result.get("sources", [])

    blocks = []
    used = 0

    for index, source in enumerate(sources[:max_sources], 1):
        block = (
            f"[S{index}]\n"
            f"Название: {source.get('title', '')}\n"
            f"Провайдер: {source.get('provider', '')}\n"
            f"Авторы: {source.get('authors', '')}\n"
            f"Дата: {source.get('publication_date', '')}\n"
            f"DOI: {source.get('doi', '')}\n"
            f"Ссылка: {source.get('url', '')}\n"
            f"Аннотация: {source.get('abstract', '')}\n"
        )

        if used + len(block) > max_chars:
            break

        blocks.append(block)
        used += len(block)

    return "\n\n".join(blocks)


# ============================================================
# FULL RESEARCH PIPELINE
# ============================================================

async def astra_deep_research(
    query,
    limit_each=5,
    use_agents=True
):
    query = safe_text(query).strip()

    if not query:
        return {
            "success": False,
            "error": "Пустой запрос"
        }

    # STEP 1 — Search real catalogs
    research_result = await ASTRA_SOURCES.search_all(
        query=query,
        limit_each=limit_each,
        save=True
    )

    # STEP 2 — Build source context
    context = astra_build_research_context(
        research_result
    )

    # STEP 3 — Analyze evidence
    truth_report = ASTRA_TRUTH.analyze(
        research_result
    )

    # STEP 4 — Run six agents
    agent_results = []
    final_answer = ""

    if use_agents and context:
        agent_results = await ASTRA_AGENTS.run_team(
            task=query,
            research_context=context
        )

        final_answer = await ASTRA_AGENTS.synthesize(
            task=query,
            research_context=context,
            agent_results=agent_results
        )

    # STEP 5 — Safe fallback without external AI
    if not final_answer:
        final_answer = (
            "ASTRA нашла материалы, но сейчас не удалось "
            "подключить языковую модель для полноценного синтеза.\n\n"
            "Ниже приведены найденные источники. "
            "Их содержание можно изучить отдельно."
        )

    return {
        "success": bool(research_result.get("sources")),
        "query": query,
        "answer": final_answer,
        "sources": research_result.get("sources", []),
        "source_count": research_result.get("unique_found", 0),
        "truth_report": truth_report,
        "agents": [
            result.to_dict()
            for result in agent_results
        ],
        "agent_statistics": dict(ASTRA_AGENTS.statistics),
        "errors": research_result.get("errors", []),
    }


# ============================================================
# USER-FRIENDLY REPORT
# ============================================================

def astra_format_research_report(result):
    if not result.get("success"):
        return (
            "ASTRA: не удалось получить источники.\n"
            "Проверь интернет-соединение и доступность каталогов."
        )

    truth = result.get("truth_report", {})

    lines = [
        "ASTRA NEURAL RESEARCH",
        "",
        "ВОПРОС:",
        result.get("query", ""),
        "",
        "ИТОГОВЫЙ АНАЛИЗ:",
        result.get("answer", ""),
        "",
        "ПРОВЕРКА ДОКАЗАТЕЛЬСТВ:",
        "Источников: " + str(truth.get("source_count", 0)),
        "Выделено фрагментов: " + str(truth.get("claim_count", 0)),
        "Возможных противоречий: " + str(
            len(truth.get("conflicts", []))
        ),
        "Охват доказательствами: " + str(
            truth.get("evidence_coverage", 0)
        ),
        "Уровень: " + str(
            truth.get("evidence_level", "unknown")
        ),
        "",
        "ИСТОЧНИКИ:",
    ]

    for index, source in enumerate(
        result.get("sources", []),
        1
    ):
        lines.extend([
            f"[S{index}] {source.get('title', '')}",
            "Провайдер: " + source.get("provider", ""),
            "DOI: " + (source.get("doi") or "Нет"),
            "Ссылка: " + (source.get("url") or "Нет"),
            "",
        ])

    if truth.get("conflicts"):
        lines.extend([
            "ВНИМАНИЕ: обнаружены возможные противоречия.",
            "Автоматическое сравнение требует проверки человеком.",
        ])

    return "\n".join(lines)


# ============================================================
# END OF PART 5
# NEXT: KNOWLEDGE EVOLUTION + AUTOMATIC INGESTION
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# PART 6/8 — ASTRA KNOWLEDGE EVOLUTION
# REAL DATA INGESTION + DEDUPLICATION + PROGRESS
# ============================================================

import hashlib


class AstraKnowledgeEvolution:

    TARGET_SOURCES = 4000
    TARGET_KNOWLEDGE = 2500

    def __init__(self):
        self.evidence_path = Config.EVIDENCE_DB
        self.genesis_path = Config.GENESIS_DB

        self.session = None
        self.lock = asyncio.Lock()

        self.timeout = aiohttp.ClientTimeout(total=40)

        self.statistics = {
            "runs": 0,
            "pages": 0,
            "sources_added": 0,
            "knowledge_added": 0,
            "duplicates": 0,
            "errors": 0,
        }

    # --------------------------------------------------------
    # DATABASE CONNECTIONS
    # --------------------------------------------------------

    @staticmethod
    def connect(path):
        connection = sqlite3.connect(
            path,
            timeout=30
        )

        connection.row_factory = sqlite3.Row

        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=30000")

        return connection

    async def initialize(self):
        def create_tables():
            with self.connect(self.evidence_path) as evidence:
                evidence.executescript("""
                    CREATE TABLE IF NOT EXISTS
                    astra_evolution_sources (
                        source_id TEXT PRIMARY KEY,
                        provider TEXT NOT NULL,
                        external_id TEXT,
                        title TEXT NOT NULL,
                        doi TEXT,
                        url TEXT,
                        publication_date TEXT,
                        authors TEXT,
                        abstract TEXT,
                        metadata_json TEXT NOT NULL,
                        content_hash TEXT NOT NULL,
                        collected_at TEXT NOT NULL
                    );

                    CREATE UNIQUE INDEX IF NOT EXISTS
                    idx_astra_evolution_doi
                    ON astra_evolution_sources(doi)
                    WHERE doi IS NOT NULL AND doi != '';

                    CREATE INDEX IF NOT EXISTS
                    idx_astra_evolution_provider
                    ON astra_evolution_sources(provider);
                """)

            with self.connect(self.genesis_path) as genesis:
                genesis.executescript("""
                    CREATE TABLE IF NOT EXISTS
                    astra_evolution_knowledge (
                        knowledge_id TEXT PRIMARY KEY,
                        source_id TEXT NOT NULL,
                        category TEXT NOT NULL,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        content_hash TEXT NOT NULL UNIQUE,
                        source_url TEXT,
                        confidence REAL NOT NULL DEFAULT 0.5,
                        verification_status TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS
                    idx_astra_evolution_category
                    ON astra_evolution_knowledge(category);

                    CREATE INDEX IF NOT EXISTS
                    idx_astra_evolution_source
                    ON astra_evolution_knowledge(source_id);

                    CREATE TABLE IF NOT EXISTS
                    astra_evolution_keywords (
                        knowledge_id TEXT NOT NULL,
                        keyword TEXT NOT NULL,
                        PRIMARY KEY(knowledge_id, keyword)
                    );

                    CREATE TABLE IF NOT EXISTS
                    astra_evolution_state (
                        provider TEXT PRIMARY KEY,
                        cursor TEXT,
                        updated_at TEXT NOT NULL,
                        completed INTEGER NOT NULL DEFAULT 0
                    );
                """)

        await asyncio.to_thread(create_tables)

    # --------------------------------------------------------
    # HTTP SESSION
    # --------------------------------------------------------

    async def start(self):
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(
                timeout=self.timeout,
                headers={
                    "User-Agent": "NeAI-ASTRA/7.9 Knowledge Evolution"
                }
            )

    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()

    # --------------------------------------------------------
    # DATABASE COUNTS
    # --------------------------------------------------------

    async def counts(self):
        def read_counts():
            with self.connect(self.evidence_path) as evidence:
                sources = evidence.execute("""
                    SELECT COUNT(*)
                    FROM astra_evolution_sources
                """).fetchone()[0]

            with self.connect(self.genesis_path) as genesis:
                knowledge = genesis.execute("""
                    SELECT COUNT(*)
                    FROM astra_evolution_knowledge
                """).fetchone()[0]

            return {
                "sources": sources,
                "knowledge": knowledge,
                "target_sources": self.TARGET_SOURCES,
                "target_knowledge": self.TARGET_KNOWLEDGE,
                "sources_remaining": max(
                    0, self.TARGET_SOURCES - sources
                ),
                "knowledge_remaining": max(
                    0, self.TARGET_KNOWLEDGE - knowledge
                ),
            }

        return await asyncio.to_thread(read_counts)

    # --------------------------------------------------------
    # IMPORT STATE
    # --------------------------------------------------------

    async def get_cursor(self):
        def read_cursor():
            with self.connect(self.genesis_path) as connection:
                row = connection.execute("""
                    SELECT cursor, completed
                    FROM astra_evolution_state
                    WHERE provider = ?
                """, ("openalex",)).fetchone()

                if not row:
                    return None, False

                return row["cursor"], bool(row["completed"])

        return await asyncio.to_thread(read_cursor)

    async def save_cursor(self, cursor, completed=False):
        now = utc_now()

        def save():
            with self.connect(self.genesis_path) as connection:
                connection.execute("""
                    INSERT INTO astra_evolution_state
                    (provider, cursor, updated_at, completed)
                    VALUES (?, ?, ?, ?)

                    ON CONFLICT(provider)
                    DO UPDATE SET
                        cursor = excluded.cursor,
                        updated_at = excluded.updated_at,
                        completed = excluded.completed
                """, (
                    "openalex",
                    cursor,
                    now,
                    int(completed)
                ))

        await asyncio.to_thread(save)

    # --------------------------------------------------------
    # ABSTRACT RECONSTRUCTION
    # --------------------------------------------------------

    @staticmethod
    def reconstruct_abstract(index):
        if not isinstance(index, dict):
            return ""

        words = []

        try:
            for word, positions in index.items():
                for position in positions:
                    words.append((int(position), word))

            words.sort(key=lambda item: item[0])

            return " ".join(
                word for _, word in words
            )

        except Exception:
            return ""

    # --------------------------------------------------------
    # KEYWORD EXTRACTION
    # --------------------------------------------------------

    @staticmethod
    def extract_keywords(title, content, limit=80):
        combined = normalize_text(
            (title or "") + " " + (content or "")[:5000]
        )

        words = re.findall(
            r"[a-zа-яё0-9-]{4,}",
            combined,
            flags=re.I
        )

        ignored = {
            "this", "that", "with", "from",
            "were", "have", "been", "their",
            "which", "these", "those", "using",
            "для", "это", "того", "также",
            "были", "может", "через", "если",
        }

        unique = []

        for word in words:
            word = word.casefold()

            if word not in ignored and word not in unique:
                unique.append(word)

            if len(unique) >= limit:
                break

        return unique

    # --------------------------------------------------------
    # OPENALEX REQUEST
    # --------------------------------------------------------

    async def fetch_openalex_page(
        self,
        cursor,
        page_size=100
    ):
        await self.start()

        params = {
            "per-page": min(max(int(page_size), 1), 100),
            "cursor": cursor or "*",
            "filter": "has_abstract:true",
            "sort": "cited_by_count:desc",
            "select": (
                "id,doi,title,publication_date,"
                "abstract_inverted_index,type,"
                "authorships,primary_location,"
                "cited_by_count,open_access,"
                "is_retracted"
            ),
        }

        api_key = getattr(
            Config,
            "OPENALEX_API_KEY",
            ""
        )

        email = getattr(
            Config,
            "OPENALEX_EMAIL",
            ""
        )

        if api_key:
            params["api_key"] = api_key

        if email:
            params["mailto"] = email

        url = getattr(
            Config,
            "OPENALEX_URL",
            "https://api.openalex.org/works"
        )

        for attempt in range(3):
            try:
                async with self.session.get(
                    url,
                    params=params
                ) as response:

                    if response.status == 429:
                        await asyncio.sleep(5 * (attempt + 1))
                        continue

                    if response.status >= 500:
                        await asyncio.sleep(3 * (attempt + 1))
                        continue

                    if response.status != 200:
                        body = await response.text()

                        raise RuntimeError(
                            "OpenAlex HTTP "
                            + str(response.status)
                            + ": "
                            + body[:300]
                        )

                    return await response.json(
                        content_type=None
                    )

            except asyncio.CancelledError:
                raise

            except Exception:
                if attempt == 2:
                    raise

                await asyncio.sleep(2 * (attempt + 1))

        return None

    # --------------------------------------------------------
    # AUTHOR EXTRACTION
    # --------------------------------------------------------

    @staticmethod
    def extract_authors(item):
        authors = []

        for authorship in item.get("authorships", []):
            author = authorship.get("author") or {}

            name = author.get("display_name", "")

            if name:
                authors.append(name)

        return ", ".join(authors)

    # --------------------------------------------------------
    # NORMALIZE OPENALEX RECORD
    # --------------------------------------------------------

    def normalize_openalex_record(self, item):
        external_id = safe_text(item.get("id", ""))

        title = safe_text(
            item.get("title", "")
        ).strip()

        doi = AstraRealSourceEngine.clean_doi(
            item.get("doi", "")
        )

        abstract = self.reconstruct_abstract(
            item.get("abstract_inverted_index")
        )

        primary = item.get("primary_location") or {}

        landing = (
            primary.get("landing_page_url")
            if isinstance(primary, dict)
            else ""
        )

        source_url = (
            landing
            or AstraRealSourceEngine.make_doi_url(doi)
            or external_id
        )

        if not valid_http_url(source_url):
            source_url = ""

        if not external_id or not title:
            return None

        authors = self.extract_authors(item)

        metadata = {
            "openalex_id": external_id,
            "type": item.get("type"),
            "cited_by_count": item.get("cited_by_count"),
            "open_access": item.get("open_access"),
            "is_retracted": item.get("is_retracted"),
            "authorships": item.get("authorships") or [],
            "primary_location": primary,
        }

        return {
            "external_id": external_id,
            "title": title,
            "doi": doi,
            "url": source_url,
            "abstract": safe_text(abstract),
            "authors": authors,
            "publication_date": item.get(
                "publication_date",
                ""
            ),
            "category": item.get("type") or "research",
            "metadata": metadata,
        }

    # --------------------------------------------------------
    # SAVE ONE BATCH
    # --------------------------------------------------------

    async def save_batch(self, items):
        now = utc_now()

        def save_records():
            source_added = 0
            knowledge_added = 0
            duplicates = 0

            with self.connect(self.evidence_path) as evidence, \
                 self.connect(self.genesis_path) as genesis:

                for item in items:
                    record = self.normalize_openalex_record(item)

                    if not record:
                        continue

                    title = record["title"]
                    abstract = record["abstract"]
                    doi = record["doi"]
                    external_id = record["external_id"]

                    identity = (
                        "doi:" + doi.casefold()
                        if doi
                        else external_id
                    )

                    source_id = "oa_" + hashlib.sha256(
                        identity.encode("utf-8")
                    ).hexdigest()[:28]

                    source_hash = make_hash(
                        title + "\n" + abstract
                    )

                    metadata_json = safe_json_dumps(
                        record["metadata"]
                    )

                    existing = evidence.execute("""
                        SELECT source_id
                        FROM astra_evolution_sources
                        WHERE source_id = ?
                           OR (
                               doi IS NOT NULL
                               AND doi != ''
                               AND doi = ?
                           )
                        LIMIT 1
                    """, (
                        source_id,
                        doi
                    )).fetchone()

                    if existing:
                        source_id = existing["source_id"]
                        duplicates += 1

                    else:
                        evidence.execute("""
                            INSERT OR IGNORE INTO
                            astra_evolution_sources (
                                source_id,
                                provider,
                                external_id,
                                title,
                                doi,
                                url,
                                publication_date,
                                authors,
                                abstract,
                                metadata_json,
                                content_hash,
                                collected_at
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (
                            source_id,
                            "OpenAlex",
                            external_id,
                            title,
                            doi or None,
                            record["url"],
                            record["publication_date"],
                            record["authors"],
                            abstract,
                            metadata_json,
                            source_hash,
                            now,
                        ))

                        source_added += 1

                    # Knowledge is stored only when a real abstract
                    # has been returned by OpenAlex.
                    if len(abstract.strip()) < 80:
                        continue

                    content = abstract.strip()

                    content_hash = hashlib.sha256(
                        normalize_text(content).encode("utf-8")
                    ).hexdigest()

                    knowledge_id = (
                        "oa_knowledge_"
                        + content_hash[:28]
                    )

                    existing_knowledge = genesis.execute("""
                        SELECT knowledge_id
                        FROM astra_evolution_knowledge
                        WHERE content_hash = ?
                    """, (content_hash,)).fetchone()

                    if existing_knowledge:
                        duplicates += 1
                        continue

                    genesis.execute("""
                        INSERT OR IGNORE INTO
                        astra_evolution_knowledge (
                            knowledge_id,
                            source_id,
                            category,
                            title,
                            content,
                            content_hash,
                            source_url,
                            confidence,
                            verification_status,
                            created_at,
                            updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        knowledge_id,
                        source_id,
                        record["category"],
                        title,
                        content,
                        content_hash,
                        record["url"],
                        0.55,
                        "source-imported",
                        now,
                        now,
                    ))

                    inserted = genesis.execute("""
                        SELECT changes()
                    """).fetchone()[0]

                    if inserted:
                        knowledge_added += 1

                        keywords = self.extract_keywords(
                            title,
                            content
                        )

                        genesis.executemany("""
                            INSERT OR IGNORE INTO
                            astra_evolution_keywords (
                                knowledge_id,
                                keyword
                            )
                            VALUES (?, ?)
                        """, [
                            (knowledge_id, keyword)
                            for keyword in keywords
                        ])

            return (
                source_added,
                knowledge_added,
                duplicates
            )

        return await asyncio.to_thread(save_records)

    # --------------------------------------------------------
    # AUTOMATIC OPENALEX INGESTION
    # --------------------------------------------------------

    async def ingest_openalex(
        self,
        max_sources=4000,
        page_size=100,
        max_pages=50,
        resume=True
    ):
        async with self.lock:
            self.statistics["runs"] += 1

            await self.initialize()

            counts = await self.counts()

            remaining_sources = max(
                0,
                min(
                    int(max_sources),
                    self.TARGET_SOURCES - counts["sources"]
                )
            )

            remaining_knowledge = max(
                0,
                self.TARGET_KNOWLEDGE - counts["knowledge"]
            )

            if remaining_sources <= 0:
                return {
                    "success": True,
                    "message": "Source target already reached",
                    "added_sources": 0,
                    "added_knowledge": 0,
                    "counts": counts,
                }

            if not resume:
                cursor = "*"
                await self.save_cursor(cursor)
            else:
                cursor, completed = await self.get_cursor()

                if completed:
                    cursor = "*"
                    await self.save_cursor(cursor)

                if not cursor:
                    cursor = "*"

            added_sources = 0
            added_knowledge = 0
            total_duplicates = 0
            errors = []

            for page_number in range(max_pages):
                if added_sources >= remaining_sources:
                    break

                if added_knowledge >= remaining_knowledge:
                    break

                try:
                    payload = await self.fetch_openalex_page(
                        cursor,
                        page_size
                    )

                    if not payload:
                        break

                    items = payload.get("results") or []

                    if not items:
                        await self.save_cursor(
                            cursor,
                            completed=True
                        )
                        break

                    source_count, knowledge_count, duplicate_count = (
                        await self.save_batch(items)
                    )

                    added_sources += source_count
                    added_knowledge += knowledge_count
                    total_duplicates += duplicate_count

                    self.statistics["pages"] += 1
                    self.statistics["sources_added"] += source_count
                    self.statistics["knowledge_added"] += knowledge_count
                    self.statistics["duplicates"] += duplicate_count

                    next_cursor = (
                        payload.get("meta") or {}
                    ).get("next_cursor")

                    if not next_cursor or next_cursor == cursor:
                        await self.save_cursor(
                            next_cursor,
                            completed=True
                        )
                        break

                    cursor = next_cursor

                    # Persist progress after every successful page.
                    await self.save_cursor(cursor)

                    if len(items) < 1:
                        break

                    await asyncio.sleep(0.2)

                except asyncio.CancelledError:
                    await self.save_cursor(cursor)
                    raise

                except Exception as exc:
                    self.statistics["errors"] += 1

                    errors.append(str(exc)[:300])

                    logger.exception(
                        "ASTRA OpenAlex ingestion failed"
                    )

                    await self.save_cursor(cursor)
                    break

            final_counts = await self.counts()

            return {
                "success": not bool(errors),
                "provider": "OpenAlex",
                "added_sources": added_sources,
                "added_knowledge": added_knowledge,
                "duplicates": total_duplicates,
                "counts": final_counts,
                "errors": errors,
                "statistics": dict(self.statistics),
            }

    # --------------------------------------------------------
    # LOCAL KNOWLEDGE SEARCH
    # --------------------------------------------------------

    async def search_knowledge(
        self,
        query,
        limit=10
    ):
        query = safe_text(query).strip()

        if not query:
            return []

        keywords = self.extract_keywords(
            query,
            "",
            limit=12
        )

        if not keywords:
            return []

        def search():
            placeholders = ",".join(
                "?" for _ in keywords
            )

            sql = f"""
                SELECT
                    k.knowledge_id,
                    k.source_id,
                    k.category,
                    k.title,
                    k.content,
                    k.source_url,
                    k.confidence,
                    k.verification_status,
                    k.created_at,
                    COUNT(w.keyword) AS matches
                FROM astra_evolution_knowledge k
                JOIN astra_evolution_keywords w
                    ON w.knowledge_id = k.knowledge_id
                WHERE w.keyword IN ({placeholders})
                GROUP BY k.knowledge_id
                ORDER BY matches DESC, k.confidence DESC
                LIMIT ?
            """

            with self.connect(self.genesis_path) as connection:
                rows = connection.execute(
                    sql,
                    (*keywords, min(max(int(limit), 1), 50))
                ).fetchall()

                return [
                    dict(row)
                    for row in rows
                ]

        return await asyncio.to_thread(search)

    # --------------------------------------------------------
    # STATUS REPORT
    # --------------------------------------------------------

    async def status_report(self):
        counts = await self.counts()

        return {
            "counts": counts,
            "statistics": dict(self.statistics),
            "targets_reached": {
                "sources": (
                    counts["sources"]
                    >= self.TARGET_SOURCES
                ),
                "knowledge": (
                    counts["knowledge"]
                    >= self.TARGET_KNOWLEDGE
                ),
            },
        }


# ============================================================
# GLOBAL KNOWLEDGE EVOLUTION ENGINE
# ============================================================

ASTRA_EVOLUTION = AstraKnowledgeEvolution()


async def astra_initialize_evolution():
    await ASTRA_EVOLUTION.initialize()


async def astra_import_knowledge(
    max_sources=4000,
    max_pages=50
):
    return await ASTRA_EVOLUTION.ingest_openalex(
        max_sources=max_sources,
        max_pages=max_pages
    )


async def astra_search_knowledge(query, limit=10):
    return await ASTRA_EVOLUTION.search_knowledge(
        query,
        limit
    )


async def astra_knowledge_status():
    return await ASTRA_EVOLUTION.status_report()


async def astra_close_evolution():
    await ASTRA_EVOLUTION.close()


# ============================================================
# KNOWLEDGE EVOLUTION — HUMAN-READABLE STATUS
# ============================================================

def astra_format_knowledge_status(report):
    counts = report["counts"]
    stats = report["statistics"]

    return "\n".join([
        "ASTRA KNOWLEDGE EVOLUTION",
        "",
        "Источники: "
        + str(counts["sources"])
        + " / "
        + str(counts["target_sources"]),
        "Записи знаний: "
        + str(counts["knowledge"])
        + " / "
        + str(counts["target_knowledge"]),
        "",
        "Осталось источников: "
        + str(counts["sources_remaining"]),
        "Осталось записей знаний: "
        + str(counts["knowledge_remaining"]),
        "",
        "Импортов: " + str(stats["runs"]),
        "Обработано страниц: " + str(stats["pages"]),
        "Новых источников: " + str(stats["sources_added"]),
        "Новых знаний: " + str(stats["knowledge_added"]),
        "Дубликатов: " + str(stats["duplicates"]),
        "Ошибок: " + str(stats["errors"]),
    ])


# ============================================================
# END OF PART 6
# NEXT: MODEL PREPARATION + DATASET BUILDER
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# PART 7/8 — ASTRA MODEL PREPARATION
# DATASET BUILDER + CLEANING + JSONL
# ============================================================

import csv
from collections import defaultdict


# ============================================================
# MODEL PREPARATION CONFIGURATION
# ============================================================

class AstraTrainingConfig:

    DATASET_DIRECTORY = "astra_datasets"

    TRAIN_FILE = "train.jsonl"
    VALIDATION_FILE = "validation.jsonl"
    TEST_FILE = "test.jsonl"

    METADATA_FILE = "dataset_metadata.json"
    REPORT_FILE = "dataset_report.json"

    MIN_TEXT_LENGTH = 100
    MAX_TEXT_LENGTH = 12000

    TRAIN_RATIO = 0.80
    VALIDATION_RATIO = 0.10
    TEST_RATIO = 0.10

    RANDOM_SEED = 42

    MIN_CONFIDENCE = 0.30

    # Dataset preparation is enabled.
    # Actual model training remains disabled.
    MODEL_TRAINING_ENABLED = False

    MAX_DATASET_RECORDS = 100000

    @classmethod
    def validate(cls):
        total = (
            cls.TRAIN_RATIO
            + cls.VALIDATION_RATIO
            + cls.TEST_RATIO
        )

        if abs(total - 1.0) > 0.0001:
            raise ValueError(
                "Dataset ratios must add up to 1.0"
            )

        if cls.MIN_TEXT_LENGTH < 1:
            raise ValueError(
                "MIN_TEXT_LENGTH must be positive"
            )

        if cls.MAX_TEXT_LENGTH <= cls.MIN_TEXT_LENGTH:
            raise ValueError(
                "MAX_TEXT_LENGTH must exceed MIN_TEXT_LENGTH"
            )


# ============================================================
# DATASET RECORD
# ============================================================

@dataclass
class AstraTrainingRecord:

    record_id: str
    instruction: str
    input_text: str
    output_text: str

    category: str = "general"

    source_id: str = ""
    source_url: str = ""

    confidence: float = 0.5
    verification_status: str = "unverified"

    created_at: str = field(default_factory=utc_now)

    def to_training_dict(self):
        return {
            "instruction": self.instruction,
            "input": self.input_text,
            "output": self.output_text,
        }

    def to_metadata_dict(self):
        return {
            "record_id": self.record_id,
            "category": self.category,
            "source_id": self.source_id,
            "source_url": self.source_url,
            "confidence": self.confidence,
            "verification_status": self.verification_status,
            "created_at": self.created_at,
        }


# ============================================================
# DATA CLEANER
# ============================================================

class AstraDatasetCleaner:

    @staticmethod
    def normalize_text(text):
        text = safe_text(text)

        text = html.unescape(text)

        text = re.sub(
            r"<script.*?</script>",
            " ",
            text,
            flags=re.I | re.S
        )

        text = re.sub(
            r"<style.*?</style>",
            " ",
            text,
            flags=re.I | re.S
        )

        text = re.sub(
            r"<[^>]+>",
            " ",
            text
        )

        text = re.sub(
            r"\s+",
            " ",
            text
        )

        return text.strip()

    @staticmethod
    def content_hash(text):
        normalized = normalize_text(text)

        return hashlib.sha256(
            normalized.encode("utf-8")
        ).hexdigest()

    @staticmethod
    def is_valid_url(url):
        return bool(
            url and valid_http_url(url)
        )

    @staticmethod
    def has_meaningful_content(text):
        if not text:
            return False

        words = re.findall(
            r"[a-zа-яё0-9]{2,}",
            text,
            flags=re.I
        )

        return len(words) >= 15

    @staticmethod
    def remove_repeated_sentences(text):
        sentences = re.split(
            r"(?<=[.!?])\s+",
            text
        )

        seen = set()
        result = []

        for sentence in sentences:
            sentence = sentence.strip()

            if not sentence:
                continue

            key = normalize_text(sentence)

            if key in seen:
                continue

            seen.add(key)
            result.append(sentence)

        return " ".join(result)


# ============================================================
# DATASET BUILDER
# ============================================================

class AstraDatasetBuilder:

    def __init__(self):
        self.directory = Path(
            AstraTrainingConfig.DATASET_DIRECTORY
        )

        ensure_directory(str(self.directory))

        self.cleaner = AstraDatasetCleaner()

        self.statistics = {
            "loaded": 0,
            "accepted": 0,
            "rejected": 0,
            "duplicates": 0,
            "exported": 0,
        }

    # --------------------------------------------------------
    # DATABASE ACCESS
    # --------------------------------------------------------

    async def load_records(self, limit=None):
        """
        Load only records with real source provenance
        from ASTRA's evolution database.
        """

        limit = min(
            int(limit or AstraTrainingConfig.MAX_DATASET_RECORDS),
            AstraTrainingConfig.MAX_DATASET_RECORDS
        )

        def read():
            with ASTRA_EVOLUTION.connect(
                ASTRA_EVOLUTION.genesis_path
            ) as connection:

                rows = connection.execute("""
                    SELECT
                        knowledge_id,
                        source_id,
                        category,
                        title,
                        content,
                        source_url,
                        confidence,
                        verification_status,
                        created_at
                    FROM astra_evolution_knowledge
                    ORDER BY created_at DESC
                    LIMIT ?
                """, (limit,)).fetchall()

                return [
                    dict(row)
                    for row in rows
                ]

        records = await asyncio.to_thread(read)

        self.statistics["loaded"] += len(records)

        return records

    # --------------------------------------------------------
    # RECORD VALIDATION
    # --------------------------------------------------------

    def validate_record(self, item):
        title = self.cleaner.normalize_text(
            item.get("title", "")
        )

        content = self.cleaner.normalize_text(
            item.get("content", "")
        )

        source_id = safe_text(
            item.get("source_id", "")
        )

        source_url = safe_text(
            item.get("source_url", "")
        )

        confidence = clamp(
            float(item.get("confidence", 0.5) or 0.5),
            0.0,
            1.0
        )

        if len(content) < AstraTrainingConfig.MIN_TEXT_LENGTH:
            return None

        if len(content) > AstraTrainingConfig.MAX_TEXT_LENGTH:
            content = content[
                :AstraTrainingConfig.MAX_TEXT_LENGTH
            ]

        if not self.cleaner.has_meaningful_content(content):
            return None

        if not title:
            return None

        if not source_id:
            return None

        if confidence < AstraTrainingConfig.MIN_CONFIDENCE:
            return None

        verification = safe_text(
            item.get(
                "verification_status",
                "unverified"
            )
        )

        # A source-imported record is not equivalent
        # to an independently verified scientific claim.
        return {
            "title": title,
            "content": content,
            "source_id": source_id,
            "source_url": (
                source_url
                if self.cleaner.is_valid_url(source_url)
                else ""
            ),
            "confidence": confidence,
            "verification_status": verification,
            "category": safe_text(
                item.get("category", "general")
            ),
            "created_at": safe_text(
                item.get("created_at", utc_now())
            ),
        }

    # --------------------------------------------------------
    # TRAINING CONVERSION
    # --------------------------------------------------------

    def convert_to_training_record(self, item):
        title = item["title"]
        content = item["content"]

        instruction = (
            "Проанализируй предоставленный материал. "
            "Сформулируй точный и структурированный ответ. "
            "Не добавляй сведения, которых нет в материале."
        )

        input_text = (
            "Тема: " + title + "\n\n"
            "Материал:\n" + content
        )

        output_text = (
            "На основании предоставленного материала "
            "можно сделать следующие выводы:\n\n"
            + content
        )

        record_id = make_id("train")

        return AstraTrainingRecord(
            record_id=record_id,
            instruction=instruction,
            input_text=input_text,
            output_text=output_text,
            category=item["category"],
            source_id=item["source_id"],
            source_url=item["source_url"],
            confidence=item["confidence"],
            verification_status=item["verification_status"],
            created_at=item["created_at"],
        )

    # --------------------------------------------------------
    # BUILD DATASET
    # --------------------------------------------------------

    async def build(self, limit=None):
        AstraTrainingConfig.validate()

        raw_records = await self.load_records(limit)

        accepted = []
        seen_hashes = set()

        for item in raw_records:
            cleaned = self.validate_record(item)

            if not cleaned:
                self.statistics["rejected"] += 1
                continue

            digest = self.cleaner.content_hash(
                cleaned["content"]
            )

            if digest in seen_hashes:
                self.statistics["duplicates"] += 1
                continue

            seen_hashes.add(digest)

            training_record = (
                self.convert_to_training_record(cleaned)
            )

            accepted.append(training_record)

            self.statistics["accepted"] += 1

        return accepted

    # --------------------------------------------------------
    # TRAIN / VALIDATION / TEST SPLIT
    # --------------------------------------------------------

    @staticmethod
    def split_dataset(records):
        import random

        shuffled = list(records)

        generator = random.Random(
            AstraTrainingConfig.RANDOM_SEED
        )

        generator.shuffle(shuffled)

        total = len(shuffled)

        train_end = int(
            total * AstraTrainingConfig.TRAIN_RATIO
        )

        validation_end = train_end + int(
            total * AstraTrainingConfig.VALIDATION_RATIO
        )

        return {
            "train": shuffled[:train_end],
            "validation": shuffled[
                train_end:validation_end
            ],
            "test": shuffled[validation_end:],
        }

    # --------------------------------------------------------
    # JSONL EXPORT
    # --------------------------------------------------------

    @staticmethod
    def write_jsonl(path, records):
        with open(
            path,
            "w",
            encoding="utf-8"
        ) as file:
            for record in records:
                if isinstance(
                    record,
                    AstraTrainingRecord
                ):
                    data = record.to_training_dict()
                else:
                    data = record

                file.write(
                    json.dumps(
                        data,
                        ensure_ascii=False
                    )
                    + "\n"
                )

    @staticmethod
    def write_metadata(path, records):
        metadata = [
            record.to_metadata_dict()
            for record in records
        ]

        with open(
            path,
            "w",
            encoding="utf-8"
        ) as file:
            json.dump(
                metadata,
                file,
                ensure_ascii=False,
                indent=2
            )

    # --------------------------------------------------------
    # DATASET REPORT
    # --------------------------------------------------------

    def create_report(self, split):
        categories = Counter(
            record.category
            for records in split.values()
            for record in records
        )

        statuses = Counter(
            record.verification_status
            for records in split.values()
            for record in records
        )

        return {
            "version": "7.9",
            "created_at": utc_now(),
            "total_records": sum(
                len(records)
                for records in split.values()
            ),
            "train_records": len(split["train"]),
            "validation_records": len(split["validation"]),
            "test_records": len(split["test"]),
            "categories": dict(categories),
            "verification_statuses": dict(statuses),
            "statistics": dict(self.statistics),
            "training_enabled": (
                AstraTrainingConfig.MODEL_TRAINING_ENABLED
            ),
            "source_policy": (
                "Only records with source IDs are accepted."
            ),
        }

    # --------------------------------------------------------
    # FULL EXPORT
    # --------------------------------------------------------

    async def export(self, limit=None):
        records = await self.build(limit)

        if not records:
            return {
                "success": False,
                "message": (
                    "Недостаточно качественных записей "
                    "для создания датасета."
                ),
                "statistics": dict(self.statistics),
            }

        split = self.split_dataset(records)

        train_path = (
            self.directory
            / AstraTrainingConfig.TRAIN_FILE
        )

        validation_path = (
            self.directory
            / AstraTrainingConfig.VALIDATION_FILE
        )

        test_path = (
            self.directory
            / AstraTrainingConfig.TEST_FILE
        )

        metadata_path = (
            self.directory
            / AstraTrainingConfig.METADATA_FILE
        )

        report_path = (
            self.directory
            / AstraTrainingConfig.REPORT_FILE
        )

        self.write_jsonl(
            str(train_path),
            split["train"]
        )

        self.write_jsonl(
            str(validation_path),
            split["validation"]
        )

        self.write_jsonl(
            str(test_path),
            split["test"]
        )

        self.write_metadata(
            str(metadata_path),
            records
        )

        report = self.create_report(split)

        with open(
            report_path,
            "w",
            encoding="utf-8"
        ) as file:
            json.dump(
                report,
                file,
                ensure_ascii=False,
                indent=2
            )

        self.statistics["exported"] += len(records)

        return {
            "success": True,
            "directory": str(self.directory),
            "train": str(train_path),
            "validation": str(validation_path),
            "test": str(test_path),
            "metadata": str(metadata_path),
            "report": str(report_path),
            "records": len(records),
            "statistics": dict(self.statistics),
        }


# ============================================================
# DATASET QUALITY CHECKER
# ============================================================

class AstraDatasetQualityChecker:

    @staticmethod
    def inspect_jsonl(path):
        result = {
            "records": 0,
            "invalid_json": 0,
            "empty_instruction": 0,
            "empty_output": 0,
            "duplicate_records": 0,
        }

        seen = set()

        if not os.path.exists(path):
            return result

        with open(
            path,
            "r",
            encoding="utf-8"
        ) as file:

            for line in file:
                try:
                    item = json.loads(line)

                    result["records"] += 1

                    instruction = safe_text(
                        item.get("instruction", "")
                    )

                    output = safe_text(
                        item.get("output", "")
                    )

                    if not instruction:
                        result["empty_instruction"] += 1

                    if not output:
                        result["empty_output"] += 1

                    digest = make_hash(
                        instruction + output
                    )

                    if digest in seen:
                        result["duplicate_records"] += 1

                    seen.add(digest)

                except Exception:
                    result["invalid_json"] += 1

        return result

    @classmethod
    def inspect_directory(cls, directory):
        directory = Path(directory)

        files = {
            "train": directory / "train.jsonl",
            "validation": directory / "validation.jsonl",
            "test": directory / "test.jsonl",
        }

        return {
            name: cls.inspect_jsonl(str(path))
            for name, path in files.items()
        }


# ============================================================
# GLOBAL MODEL PREPARATION
# ============================================================

ASTRA_DATASET_BUILDER = AstraDatasetBuilder()

ASTRA_DATASET_CHECKER = AstraDatasetQualityChecker()


async def astra_build_dataset(limit=None):
    return await ASTRA_DATASET_BUILDER.export(limit)


def astra_check_dataset():
    return ASTRA_DATASET_CHECKER.inspect_directory(
        AstraTrainingConfig.DATASET_DIRECTORY
    )


# ============================================================
# FUTURE TRAINING CONFIGURATION
# ============================================================

ASTRA_LORA_CONFIG = {
    "method": "LoRA",
    "quantization": "4-bit",
    "adapter_type": "QLoRA",
    "base_model": None,
    "dataset_directory": (
        AstraTrainingConfig.DATASET_DIRECTORY
    ),
    "training_enabled": False,
    "note": (
        "Training requires a compatible model, "
        "training framework and sufficient compute."
    ),
}


def astra_training_status():
    return {
        "dataset_builder": "ready",
        "dataset_directory": (
            AstraTrainingConfig.DATASET_DIRECTORY
        ),
        "training_enabled": (
            AstraTrainingConfig.MODEL_TRAINING_ENABLED
        ),
        "training_method": "LoRA / QLoRA",
        "training_configuration": dict(
            ASTRA_LORA_CONFIG
        ),
    }


# ============================================================
# END OF PART 7
# NEXT: TELEGRAM BOT INTEGRATION + FINAL STARTUP
# ============================================================

# ============================================================
# PART 8 / 8
# TELEGRAM BOT INTEGRATION + STARTUP
# NeAI ASTRA 7.9 ULTRA MAX
# ============================================================

import inspect
import logging
import asyncio
import html
import sys
import os

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties


# ------------------------------------------------------------
# TELEGRAM CONFIGURATION
# ------------------------------------------------------------

ASTRA_BOT_TOKEN = (
    getattr(Config, "BOT_TOKEN", "")
    or os.getenv("BOT_TOKEN", "")
)

ASTRA_ADMIN_IDS_RAW = getattr(Config, "ADMIN_IDS", "")

def astra_get_admin_ids():
    raw = ASTRA_ADMIN_IDS_RAW

    if isinstance(raw, (list, tuple, set)):
        values = raw
    else:
        values = str(raw or "").split(",")

    result = set()

    for value in values:
        try:
            result.add(int(str(value).strip()))
        except (ValueError, TypeError):
            continue

    return result


ASTRA_ADMIN_IDS = astra_get_admin_ids()

ASTRA_USER_MODES = {}
ASTRA_USER_LOCKS = {}
ASTRA_LAST_REQUEST = {}

ASTRA_TELEGRAM_ROUTER = Router()
ASTRA_TELEGRAM_DP = Dispatcher()
ASTRA_TELEGRAM_DP.include_router(ASTRA_TELEGRAM_ROUTER)


# ------------------------------------------------------------
# ACCESS CONTROL
# ------------------------------------------------------------

def astra_is_admin(user_id):
    return int(user_id or 0) in ASTRA_ADMIN_IDS


def astra_get_user_mode(user_id):
    return ASTRA_USER_MODES.get(int(user_id), "astra")


# ------------------------------------------------------------
# MESSAGE UTILITIES
# ------------------------------------------------------------

def astra_split_message(text, limit=3900):
    text = str(text or "")
    chunks = []

    while len(text) > limit:
        position = text.rfind("\n", 0, limit)

        if position < limit // 2:
            position = limit

        chunks.append(text[:position])
        text = text[position:].lstrip()

    if text:
        chunks.append(text)

    return chunks or ["Пустой ответ."]


async def astra_send_text(message, text):
    for chunk in astra_split_message(text):
        await message.answer(
            html.escape(chunk),
            parse_mode=ParseMode.HTML
        )


async def astra_send_status(message, text):
    await message.answer(
        html.escape(str(text)),
        parse_mode=ParseMode.HTML
    )


# ------------------------------------------------------------
# AI REQUEST ADAPTER
# ------------------------------------------------------------

async def astra_telegram_ai_request(prompt, mode="astra"):
    """
    Connects Telegram requests to the existing ASTRA brain.
    Uses the adapter from Part 5 when available.
    """

    if "astra_call_brain" in globals():
        result = await astra_call_brain(
            prompt,
            mode=mode
        )
        return astra_extract_model_text(result)

    if "brain" not in globals():
        return (
            "ИИ-модуль не инициализирован. "
            "Проверь предыдущие части сборки."
        )

    ask = getattr(brain, "ask", None)

    if ask is None:
        return "Метод brain.ask не найден."

    signature = inspect.signature(ask)
    parameters = signature.parameters

    kwargs = {}

    if "mode" in parameters:
        kwargs["mode"] = mode

    result = ask(prompt, **kwargs)

    if inspect.isawaitable(result):
        result = await result

    if isinstance(result, str):
        return result

    return astra_extract_model_text(result)


# ------------------------------------------------------------
# USER REQUEST PROTECTION
# ------------------------------------------------------------

async def astra_user_request_lock(user_id):
    if user_id not in ASTRA_USER_LOCKS:
        ASTRA_USER_LOCKS[user_id] = asyncio.Lock()

    return ASTRA_USER_LOCKS[user_id]


def astra_request_allowed(user_id, cooldown=2.0):
    now = time.time()
    previous = ASTRA_LAST_REQUEST.get(user_id, 0)

    if now - previous < cooldown:
        return False

    ASTRA_LAST_REQUEST[user_id] = now
    return True


# ------------------------------------------------------------
# START COMMAND
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(CommandStart())
async def astra_start_handler(message: Message):

    user_id = message.from_user.id if message.from_user else 0

    welcome = (
        "<b>NEAI ASTRA 7.9 ULTRA MAX</b>\n\n"
        "Интеллектуальная исследовательская система.\n\n"
        "🧠 ИИ-ассистент\n"
        "🔎 Поиск научных источников\n"
        "📚 Базы знаний ASTRA\n"
        "⚖️ Unified Truth Engine\n"
        "🤖 Командная система агентов\n"
        "🧬 Knowledge Evolution\n"
        "📊 Dataset Builder\n\n"
        "Отправь сообщение, чтобы начать диалог.\n\n"
        "<b>Основные команды:</b>\n"
        "/help — помощь\n"
        "/modes — режимы\n"
        "/research — исследование\n"
        "/knowledge — поиск знаний\n"
        "/knowledge_status — состояние баз\n"
        "/status — состояние системы"
    )

    await message.answer(
        welcome,
        parse_mode=ParseMode.HTML
    )


# ------------------------------------------------------------
# HELP COMMAND
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(Command("help"))
async def astra_help_handler(message: Message):

    text = (
        "<b>NEAI ASTRA 7.9 — СПРАВКА</b>\n\n"
        "<b>Основные команды</b>\n"
        "/start — запуск\n"
        "/help — помощь\n"
        "/status — состояние системы\n"
        "/modes — список режимов\n"
        "/mode название — сменить режим\n\n"
        "<b>ИИ</b>\n"
        "/ask текст — задать вопрос\n"
        "/research запрос — глубокое исследование\n\n"
        "<b>Знания</b>\n"
        "/knowledge запрос — поиск по базе\n"
        "/knowledge_status — статистика баз\n\n"
        "<b>Администрирование</b>\n"
        "/import — импорт источников\n"
        "/dataset — создание набора данных\n"
        "/backup — резервное копирование\n\n"
        "Также можно просто отправить обычное сообщение."
    )

    await message.answer(text, parse_mode=ParseMode.HTML)


# ------------------------------------------------------------
# MODES
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(Command("modes"))
async def astra_modes_handler(message: Message):

    modes = [
        "astra",
        "fast",
        "thinking",
        "research",
        "max_research",
        "code",
        "study",
        "writer",
        "math",
        "translator",
        "science",
        "analytics",
        "news"
    ]

    text = "<b>РЕЖИМЫ ASTRA</b>\n\n"

    for mode in modes:
        text += f"• <code>{mode}</code>\n"

    text += "\nСмена режима: /mode research"

    await message.answer(text, parse_mode=ParseMode.HTML)


@ASTRA_TELEGRAM_ROUTER.message(Command("mode"))
async def astra_mode_handler(message: Message):

    if not message.from_user:
        return

    parts = (message.text or "").split(maxsplit=1)

    if len(parts) < 2:
        await message.answer(
            "Укажи режим. Например: /mode research"
        )
        return

    mode = parts[1].strip().lower()

    allowed = {
        "astra", "fast", "thinking", "research",
        "max_research", "code", "study", "writer",
        "math", "translator", "science", "analytics", "news"
    }

    if mode not in allowed:
        await message.answer("Такого режима нет. Используй /modes.")
        return

    ASTRA_USER_MODES[message.from_user.id] = mode

    await message.answer(
        f"Режим ASTRA изменён: {mode}"
    )


# ------------------------------------------------------------
# ASK COMMAND
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(Command("ask"))
async def astra_ask_handler(message: Message):

    if not message.from_user:
        return

    parts = (message.text or "").split(maxsplit=1)

    if len(parts) < 2:
        await message.answer("Использование: /ask твой вопрос")
        return

    prompt = parts[1].strip()

    if not prompt:
        await message.answer("Напиши вопрос.")
        return

    user_id = message.from_user.id

    if not astra_request_allowed(user_id):
        await message.answer("Подожди немного перед следующим запросом.")
        return

    status = await message.answer("🧠 ASTRA анализирует запрос...")

    try:
        lock = await astra_user_request_lock(user_id)

        async with lock:
            result = await astra_telegram_ai_request(
                prompt,
                astra_get_user_mode(user_id)
            )

        await status.delete()
        await astra_send_text(message, result)

    except asyncio.CancelledError:
        raise

    except Exception:
        logging.exception("ASTRA ask error")
        await status.edit_text(
            "Не удалось получить ответ от ИИ. Проверь настройки провайдера."
        )


# ------------------------------------------------------------
# NORMAL TEXT MESSAGES
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message()
async def astra_text_handler(message: Message):

    if not message.from_user:
        return

    if not message.text:
        return

    prompt = message.text.strip()

    if not prompt or prompt.startswith("/"):
        return

    user_id = message.from_user.id

    if not astra_request_allowed(user_id):
        await message.answer("Подожди немного перед следующим запросом.")
        return

    status = await message.answer("🧠 ASTRA обрабатывает сообщение...")

    try:
        lock = await astra_user_request_lock(user_id)

        async with lock:
            result = await astra_telegram_ai_request(
                prompt,
                astra_get_user_mode(user_id)
            )

        await status.delete()
        await astra_send_text(message, result)

    except asyncio.CancelledError:
        raise

    except Exception:
        logging.exception("ASTRA text handler error")
        await status.edit_text(
            "Ошибка обработки сообщения. Подробности записаны в журнал."
        )


# ------------------------------------------------------------
# RESEARCH COMMAND
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(Command("research"))
async def astra_research_handler(message: Message):

    parts = (message.text or "").split(maxsplit=1)

    if len(parts) < 2:
        await message.answer(
            "Использование: /research тема исследования"
        )
        return

    query = parts[1].strip()

    if not query:
        await message.answer("Укажи тему исследования.")
        return

    status = await message.answer(
        "🔎 ASTRA запускает исследовательский процесс..."
    )

    try:
        if "astra_deep_research" not in globals():
            raise RuntimeError("Research engine не найден.")

        report = await astra_deep_research(
            query,
            limit_each=5,
            use_agents=True
        )

        formatted = astra_format_research_report(report)

        await status.delete()
        await astra_send_text(message, formatted)

    except asyncio.CancelledError:
        raise

    except Exception:
        logging.exception("Research error")
        await status.edit_text(
            "Исследование не удалось завершить. Проверь доступность источников."
        )


# ------------------------------------------------------------
# KNOWLEDGE SEARCH
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(Command("knowledge"))
async def astra_knowledge_handler(message: Message):

    parts = (message.text or "").split(maxsplit=1)

    if len(parts) < 2:
        await message.answer(
            "Использование: /knowledge поисковый запрос"
        )
        return

    query = parts[1].strip()

    try:
        results = await astra_search_knowledge(
            query,
            limit=10
        )

        if not results:
            await message.answer(
                "В локальной базе пока не найдено подходящих записей."
            )
            return

        output = ["<b>РЕЗУЛЬТАТЫ ПОИСКА ASTRA</b>\n"]

        for index, item in enumerate(results, 1):
            title = html.escape(str(item.get("title", "Без названия")))
            content = html.escape(
                str(item.get("content", ""))[:900]
            )

            output.append(
                f"<b>{index}. {title}</b>\n{content}"
            )

        await astra_send_text(
            message,
            "\n\n".join(output)
        )

    except Exception:
        logging.exception("Knowledge search error")
        await message.answer("Ошибка поиска по базе знаний.")


# ------------------------------------------------------------
# KNOWLEDGE STATUS
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(Command("knowledge_status"))
async def astra_knowledge_status_handler(message: Message):

    try:
        report = astra_knowledge_status()

        formatted = astra_format_knowledge_status(report)

        await astra_send_text(message, formatted)

    except Exception:
        logging.exception("Knowledge status error")
        await message.answer(
            "Не удалось получить статистику баз знаний."
        )


# ------------------------------------------------------------
# SYSTEM STATUS
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(Command("status"))
async def astra_status_handler(message: Message):

    lines = [
        "NEAI ASTRA 7.9 ULTRA MAX",
        "",
        "Состояние компонентов:"
    ]

    components = [
        ("AI Brain", "brain"),
        ("Model Router", "MODEL_ROUTER"),
        ("Main Database", "db"),
        ("Evidence Database", "evidence_db"),
        ("Genesis Database", "genesis_db"),
        ("Research Engine", "ASTRA_SOURCES"),
        ("Agent Team", "ASTRA_AGENTS"),
        ("Truth Engine", "ASTRA_TRUTH"),
        ("Knowledge Evolution", "ASTRA_EVOLUTION"),
        ("Dataset Builder", "ASTRA_DATASET_BUILDER")
    ]

    for label, variable in components:
        state = "READY" if variable in globals() else "NOT LOADED"
        lines.append(f"{label}: {state}")

    lines.extend([
        "",
        f"Версия: {getattr(Config, 'VERSION', '7.9')}",
        f"DeepSeek API key configured: "
        f"{'YES' if getattr(Config, 'DEEPSEEK_API_KEY', '') else 'NO'}"
    ])

    await astra_send_text(message, "\n".join(lines))


# ------------------------------------------------------------
# ADMIN IMPORT
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(Command("import"))
async def astra_import_handler(message: Message):

    user_id = message.from_user.id if message.from_user else 0

    if not astra_is_admin(user_id):
        await message.answer("Команда доступна только администратору.")
        return

    status = await message.answer(
        "📚 Запускаю импорт знаний из доступных источников..."
    )

    try:
        result = await astra_import_knowledge(
            max_sources=100,
            max_pages=3
        )

        await status.edit_text(
            html.escape(str(result)[:3500]),
            parse_mode=ParseMode.HTML
        )

    except asyncio.CancelledError:
        raise

    except Exception:
        logging.exception("Knowledge import error")
        await status.edit_text("Ошибка импорта. Проверь журнал.")


# ------------------------------------------------------------
# DATASET BUILDER
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(Command("dataset"))
async def astra_dataset_handler(message: Message):

    user_id = message.from_user.id if message.from_user else 0

    if not astra_is_admin(user_id):
        await message.answer("Команда доступна только администратору.")
        return

    status = await message.answer(
        "📊 Создаю набор данных ASTRA..."
    )

    try:
        result = await asyncio.to_thread(
            astra_build_dataset
        )

        await status.edit_text(
            html.escape(str(result)[:3500]),
            parse_mode=ParseMode.HTML
        )

    except asyncio.CancelledError:
        raise

    except Exception:
        logging.exception("Dataset builder error")
        await status.edit_text(
            "Не удалось создать набор данных."
        )


# ------------------------------------------------------------
# DATASET QUALITY CHECK
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(Command("dataset_check"))
async def astra_dataset_check_handler(message: Message):

    user_id = message.from_user.id if message.from_user else 0

    if not astra_is_admin(user_id):
        await message.answer("Команда доступна только администратору.")
        return

    try:
        result = await asyncio.to_thread(
            astra_check_dataset
        )

        await astra_send_text(
            message,
            str(result)
        )

    except Exception:
        logging.exception("Dataset check error")
        await message.answer(
            "Ошибка проверки набора данных."
        )


# ------------------------------------------------------------
# DATABASE BACKUP
# ------------------------------------------------------------

@ASTRA_TELEGRAM_ROUTER.message(Command("backup"))
async def astra_backup_handler(message: Message):

    user_id = message.from_user.id if message.from_user else 0

    if not astra_is_admin(user_id):
        await message.answer("Команда доступна только администратору.")
        return

    try:
        result = await asyncio.to_thread(
            DATABASES.backup_all
        )

        await astra_send_text(
            message,
            f"Результат резервного копирования:\n{result}"
        )

    except Exception:
        logging.exception("Backup error")
        await message.answer(
            "Не удалось выполнить резервное копирование."
        )


# ------------------------------------------------------------
# STARTUP INITIALIZATION
# ------------------------------------------------------------

async def astra_startup_initialize():

    logging.info("Initializing ASTRA 7.9 components...")

    if "astra_initialize_evolution" in globals():
        await astra_initialize_evolution()

    logging.info("ASTRA databases and modules initialized.")


# ------------------------------------------------------------
# SAFE SHUTDOWN
# ------------------------------------------------------------

async def astra_safe_close_object(obj):

    if obj is None:
        return

    close_method = getattr(obj, "close", None)

    if close_method is None:
        return

    try:
        result = close_method()

        if inspect.isawaitable(result):
            await result

    except Exception:
        logging.exception("Error closing resource")


async def astra_shutdown():

    logging.info("Stopping ASTRA 7.9...")

    if "astra_close_evolution" in globals():
        try:
            await astra_close_evolution()
        except Exception:
            logging.exception("Evolution shutdown error")

    if "MODEL_ROUTER" in globals():
        await astra_safe_close_object(
            getattr(MODEL_ROUTER, "http", None)
        )

    if "ASTRA_SOURCES" in globals():
        await astra_safe_close_object(
            getattr(ASTRA_SOURCES, "http", None)
        )

    logging.info("ASTRA shutdown completed.")


# ------------------------------------------------------------
# MAIN APPLICATION
# ------------------------------------------------------------

async def main():

    if not ASTRA_BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN не задан. "
            "Добавь токен Telegram-бота в переменные окружения."
        )

    logging.info("Starting NeAI ASTRA 7.9 ULTRA MAX")

    bot = Bot(
        token=ASTRA_BOT_TOKEN,
        default=DefaultBotProperties(
            parse_mode=ParseMode.HTML
        )
    )

    try:
        await astra_startup_initialize()

        logging.info("Telegram bot is starting.")

        await bot.delete_webhook(
            drop_pending_updates=True
        )

        await ASTRA_TELEGRAM_DP.start_polling(
            bot,
            allowed_updates=ASTRA_TELEGRAM_DP.resolve_used_update_types()
        )

    finally:
        await astra_shutdown()

        await bot.session.close()

        logging.info("NeAI ASTRA stopped.")


# ------------------------------------------------------------
# APPLICATION ENTRY POINT
# ------------------------------------------------------------

if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        logging.info("Stopped by user.")

    except Exception:
        logging.exception("Fatal ASTRA error")
        sys.exit(1)


# ============================================================
# END OF PART 8 / 8
# NEAI ASTRA 7.9 ULTRA MAX
# ============================================================
