
# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# FULL BUILD — PART 1/8
# CORE, CONFIGURATION, DATABASES
# ============================================================

import os
import sys
import json
import re
import time
import uuid
import math
import asyncio
import logging
import sqlite3
import hashlib
import inspect
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Optional

import aiohttp

from aiogram import Bot, Dispatcher, Router, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)

# ------------------------------------------------------------
# CONFIGURATION
# ------------------------------------------------------------

class Config:

    BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

    DEEPSEEK_API_KEY = os.getenv(
        "DEEPSEEK_API_KEY", ""
    ).strip()

    DEEPSEEK_MODEL = os.getenv(
        "DEEPSEEK_MODEL", "deepseek-chat"
    )

    DEEPSEEK_API_URL = os.getenv(
        "DEEPSEEK_API_URL",
        "https://api.deepseek.com/chat/completions"
    )

    OPENALEX_EMAIL = os.getenv(
        "OPENALEX_EMAIL", ""
    ).strip()

    ADMIN_IDS = os.getenv(
        "ADMIN_IDS", ""
    ).strip()

    DATA_DIR = Path(
        os.getenv("ASTRA_DATA_DIR", "astra_data")
    )

    MAIN_DB = DATA_DIR / "astra_main.db"
    EVIDENCE_DB = DATA_DIR / "astra_evidence.db"
    GENESIS_DB = DATA_DIR / "astra_genesis.db"

    REQUEST_TIMEOUT = 45
    MAX_RESPONSE_TOKENS = 3000
    MAX_HISTORY_MESSAGES = 12

    SOURCE_TARGET = 4000
    KNOWLEDGE_TARGET = 2500

    AGENT_COUNT = 6

    @classmethod
    def validate(cls):
        if not cls.BOT_TOKEN:
            raise RuntimeError(
                "BOT_TOKEN не задан в переменных Render."
            )

        cls.DATA_DIR.mkdir(
            parents=True,
            exist_ok=True
        )


# ------------------------------------------------------------
# LOGGING
# ------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    ),
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("NEAI_ASTRA_7_9")


# ------------------------------------------------------------
# GENERAL UTILITIES
# ------------------------------------------------------------

def astra_now():
    return datetime.now(
        timezone.utc
    ).isoformat()


def astra_hash(text: str) -> str:
    normalized = re.sub(
        r"\s+", " ", str(text).lower()
    ).strip()

    return hashlib.sha256(
        normalized.encode("utf-8")
    ).hexdigest()


def astra_safe_json(value, default=None):
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def astra_clip(text, limit=12000):
    text = str(text or "")
    return text[:limit]


def astra_parse_admin_ids():
    result = set()

    for item in Config.ADMIN_IDS.split(","):
        item = item.strip()

        if item.isdigit():
            result.add(int(item))

    return result


ASTRA_ADMIN_IDS = astra_parse_admin_ids()


def astra_is_admin(user_id: int) -> bool:
    return user_id in ASTRA_ADMIN_IDS


# ------------------------------------------------------------
# SQLITE DATABASE ENGINE
# ------------------------------------------------------------

class AstraDatabase:

    def __init__(self, path: Path, database_type: str):
        self.path = str(path)
        self.database_type = database_type

    def connect(self):
        connection = sqlite3.connect(
            self.path,
            timeout=30
        )

        connection.row_factory = sqlite3.Row

        connection.execute(
            "PRAGMA journal_mode=WAL"
        )

        connection.execute(
            "PRAGMA foreign_keys=ON"
        )

        connection.execute(
            "PRAGMA busy_timeout=30000"
        )

        return connection

    async def initialize(self):

        await asyncio.to_thread(
            self._initialize_sync
        )

    def _initialize_sync(self):

        with self.connect() as db:

            db.execute("""
                CREATE TABLE IF NOT EXISTS metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT,
                    updated_at TEXT
                )
            """)

            if self.database_type == "main":

                db.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge (
                        id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        category TEXT DEFAULT 'general',
                        source_id TEXT,
                        content_hash TEXT UNIQUE,
                        confidence REAL DEFAULT 0.5,
                        verification_status TEXT DEFAULT 'unverified',
                        created_at TEXT,
                        updated_at TEXT,
                        last_verified_at TEXT
                    )
                """)

                db.execute("""
                    CREATE TABLE IF NOT EXISTS conversations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                """)

                db.execute("""
                    CREATE INDEX IF NOT EXISTS
                    idx_knowledge_category
                    ON knowledge(category)
                """)

                db.execute("""
                    CREATE INDEX IF NOT EXISTS
                    idx_conversations_user
                    ON conversations(user_id, id)
                """)

            elif self.database_type == "evidence":

                db.execute("""
                    CREATE TABLE IF NOT EXISTS sources (
                        id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        url TEXT,
                        doi TEXT,
                        authors TEXT,
                        publication_date TEXT,
                        publisher TEXT,
                        source_type TEXT,
                        abstract TEXT,
                        source_hash TEXT UNIQUE,
                        reliability REAL DEFAULT 0.5,
                        retrieved_at TEXT,
                        last_checked_at TEXT
                    )
                """)

                db.execute("""
                    CREATE TABLE IF NOT EXISTS claims (
                        id TEXT PRIMARY KEY,
                        claim TEXT NOT NULL,
                        source_id TEXT,
                        stance TEXT DEFAULT 'unknown',
                        confidence REAL DEFAULT 0.5,
                        created_at TEXT,
                        FOREIGN KEY(source_id)
                            REFERENCES sources(id)
                    )
                """)

                db.execute("""
                    CREATE INDEX IF NOT EXISTS
                    idx_sources_doi
                    ON sources(doi)
                """)

            elif self.database_type == "genesis":

                db.execute("""
                    CREATE TABLE IF NOT EXISTS genesis_knowledge (
                        id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        category TEXT DEFAULT 'general',
                        provenance TEXT,
                        source_id TEXT,
                        content_hash TEXT UNIQUE,
                        confidence REAL DEFAULT 0.5,
                        verification_status TEXT DEFAULT 'unverified',
                        created_at TEXT,
                        updated_at TEXT,
                        stale INTEGER DEFAULT 0
                    )
                """)

                db.execute("""
                    CREATE TABLE IF NOT EXISTS relationships (
                        id TEXT PRIMARY KEY,
                        source_knowledge_id TEXT NOT NULL,
                        target_knowledge_id TEXT NOT NULL,
                        relationship_type TEXT NOT NULL,
                        confidence REAL DEFAULT 0.5,
                        created_at TEXT
                    )
                """)

            db.commit()

    async def execute(self, query, parameters=()):

        return await asyncio.to_thread(
            self._execute_sync,
            query,
            parameters
        )

    def _execute_sync(self, query, parameters):

        with self.connect() as db:

            cursor = db.execute(
                query,
                parameters
            )

            db.commit()

            return cursor.lastrowid

    async def fetch_all(self, query, parameters=()):

        return await asyncio.to_thread(
            self._fetch_all_sync,
            query,
            parameters
        )

    def _fetch_all_sync(self, query, parameters):

        with self.connect() as db:

            rows = db.execute(
                query,
                parameters
            ).fetchall()

            return [dict(row) for row in rows]

    async def fetch_one(self, query, parameters=()):

        rows = await self.fetch_all(
            query,
            parameters
        )

        return rows[0] if rows else None

    async def count(self, table):

        allowed = {
            "knowledge",
            "sources",
            "claims",
            "genesis_knowledge",
            "relationships",
            "conversations"
        }

        if table not in allowed:
            raise ValueError("Invalid table")

        row = await self.fetch_one(
            f"SELECT COUNT(*) AS total FROM {table}"
        )

        return row["total"] if row else 0


# ------------------------------------------------------------
# DATABASE INSTANCES
# ------------------------------------------------------------

DATABASES = {
    "main": AstraDatabase(
        Config.MAIN_DB,
        "main"
    ),

    "evidence": AstraDatabase(
        Config.EVIDENCE_DB,
        "evidence"
    ),

    "genesis": AstraDatabase(
        Config.GENESIS_DB,
        "genesis"
    )
}


async def astra_initialize_databases():

    for name, database in DATABASES.items():

        await database.initialize()

        logger.info(
            "Database initialized: %s",
            name
        )


async def astra_database_statistics():

    result = {}

    result["knowledge"] = await DATABASES[
        "main"
    ].count("knowledge")

    result["sources"] = await DATABASES[
        "evidence"
    ].count("sources")

    result["claims"] = await DATABASES[
        "evidence"
    ].count("claims")

    result["genesis"] = await DATABASES[
        "genesis"
    ].count("genesis_knowledge")

    result["relationships"] = await DATABASES[
        "genesis"
    ].count("relationships")

    return result


# ============================================================
# END OF PART 1/8
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# PART 2/8 — MODEL ROUTER AND AI BRAIN
# ============================================================

# ------------------------------------------------------------
# MODEL CONFIGURATION
# ------------------------------------------------------------

class ModelRouter:

    def __init__(self):
        self.http = None
        self.deepseek_available = bool(
            Config.DEEPSEEK_API_KEY
        )

        self.model_name = Config.DEEPSEEK_MODEL

        self.request_count = 0
        self.error_count = 0
        self.last_error = None

    async def initialize(self):

        timeout = aiohttp.ClientTimeout(
            total=Config.REQUEST_TIMEOUT
        )

        self.http = aiohttp.ClientSession(
            timeout=timeout,
            headers={
                "User-Agent": "NEAI-ASTRA-7.9"
            }
        )

        logger.info(
            "Model Router initialized. DeepSeek: %s",
            self.deepseek_available
        )

    async def close(self):

        if self.http and not self.http.closed:
            await self.http.close()

    async def deepseek_chat(
        self,
        messages,
        temperature=0.5,
        max_tokens=None
    ):

        if not Config.DEEPSEEK_API_KEY:
            return {
                "success": False,
                "error": "DEEPSEEK_API_KEY_NOT_CONFIGURED",
                "text": None
            }

        if self.http is None or self.http.closed:
            await self.initialize()

        payload = {
            "model": self.model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": (
                max_tokens or Config.MAX_RESPONSE_TOKENS
            ),
            "stream": False
        }

        headers = {
            "Authorization": (
                f"Bearer {Config.DEEPSEEK_API_KEY}"
            ),
            "Content-Type": "application/json"
        }

        self.request_count += 1

        try:

            async with self.http.post(
                Config.DEEPSEEK_API_URL,
                json=payload,
                headers=headers
            ) as response:

                response_text = await response.text()

                if response.status != 200:

                    self.error_count += 1

                    self.last_error = (
                        f"HTTP {response.status}: "
                        f"{response_text[:500]}"
                    )

                    logger.error(
                        "DeepSeek API error: %s",
                        self.last_error
                    )

                    return {
                        "success": False,
                        "error": self.last_error,
                        "text": None
                    }

                data = astra_safe_json(
                    response_text,
                    {}
                )

                choices = data.get("choices", [])

                if not choices:
                    return {
                        "success": False,
                        "error": "EMPTY_MODEL_RESPONSE",
                        "text": None
                    }

                message = choices[0].get(
                    "message", {}
                )

                content = message.get("content", "")

                if not isinstance(content, str):
                    content = str(content)

                return {
                    "success": True,
                    "text": content,
                    "model": data.get(
                        "model",
                        self.model_name
                    ),
                    "usage": data.get("usage", {})
                }

        except asyncio.TimeoutError:

            self.error_count += 1
            self.last_error = "DeepSeek request timeout"

            logger.exception(
                "DeepSeek timeout"
            )

            return {
                "success": False,
                "error": self.last_error,
                "text": None
            }

        except aiohttp.ClientError as error:

            self.error_count += 1
            self.last_error = str(error)

            logger.exception(
                "DeepSeek connection error"
            )

            return {
                "success": False,
                "error": self.last_error,
                "text": None
            }

        except Exception as error:

            self.error_count += 1
            self.last_error = str(error)

            logger.exception(
                "Unexpected model error"
            )

            return {
                "success": False,
                "error": self.last_error,
                "text": None
            }


# ------------------------------------------------------------
# MODEL ROUTER INSTANCE
# ------------------------------------------------------------

MODEL_ROUTER = ModelRouter()


# ------------------------------------------------------------
# AI BRAIN
# ------------------------------------------------------------

class AstraBrain:

    def __init__(self):

        self.system_prompt = """
Ты — NEAI ASTRA 7.9 ULTRA MAX.

Ты интеллектуальный исследовательский ИИ-ассистент.

Твои задачи:

1. Отвечать понятно и структурированно.
2. Различать факты, гипотезы и предположения.
3. Не придумывать научные источники.
4. Не выдумывать DOI, авторов и публикации.
5. Сообщать о неопределённости.
6. При отсутствии доказательств прямо говорить об этом.
7. Учитывать контекст диалога.
8. Не утверждать, что поиск выполнен, если он не выполнялся.
9. Не утверждать, что база содержит данные, которых в ней нет.
10. Использовать русский язык, если пользователь пишет по-русски.

Ты не должен заявлять о выполнении операций,
которые фактически не выполнялись.
"""

        self.histories = {}

    def get_history(self, user_id):

        return self.histories.setdefault(
            user_id,
            []
        )

    def add_history(
        self,
        user_id,
        role,
        content
    ):

        history = self.get_history(user_id)

        history.append({
            "role": role,
            "content": astra_clip(content, 12000)
        })

        self.histories[user_id] = history[
            -Config.MAX_HISTORY_MESSAGES:
        ]

    async def ask(
        self,
        user_id,
        question,
        temperature=0.5
    ):

        question = str(question).strip()

        if not question:
            return (
                "Пожалуйста, отправь текстовый вопрос."
            )

        history = self.get_history(user_id)

        messages = [
            {
                "role": "system",
                "content": self.system_prompt
            }
        ]

        messages.extend(history)

        messages.append({
            "role": "user",
            "content": question
        })

        result = await MODEL_ROUTER.deepseek_chat(
            messages=messages,
            temperature=temperature
        )

        if not result["success"]:

            error = result.get(
                "error",
                "UNKNOWN_ERROR"
            )

            if error == "DEEPSEEK_API_KEY_NOT_CONFIGURED":

                return (
                    "⚠️ DeepSeek не подключён.\n\n"
                    "Добавь DEEPSEEK_API_KEY "
                    "в Environment Variables Render.\n\n"
                    "Без API-ключа облачная модель "
                    "не сможет генерировать ответы."
                )

            return (
                "⚠️ Не удалось получить ответ от модели.\n\n"
                f"Причина: {error}\n\n"
                "Проверь API-ключ, баланс и соединение."
            )

        answer = result["text"].strip()

        if not answer:
            return "Модель вернула пустой ответ."

        self.add_history(
            user_id,
            "user",
            question
        )

        self.add_history(
            user_id,
            "assistant",
            answer
        )

        return answer

    def clear_history(self, user_id):

        self.histories.pop(
            user_id,
            None
        )

        return True


# ------------------------------------------------------------
# BRAIN INSTANCE
# ------------------------------------------------------------

brain = AstraBrain()


# ------------------------------------------------------------
# COMPATIBILITY HELPERS
# ------------------------------------------------------------

async def astra_call_brain(
    user_id,
    prompt,
    temperature=0.5
):

    return await brain.ask(
        user_id=user_id,
        question=prompt,
        temperature=temperature
    )


def astra_extract_model_text(result):

    if isinstance(result, dict):
        return str(
            result.get("text", "")
        )

    return str(result or "")


# ------------------------------------------------------------
# MODEL STATUS
# ------------------------------------------------------------

def astra_model_status():

    return {
        "provider": "DeepSeek",
        "model": Config.DEEPSEEK_MODEL,
        "configured": bool(
            Config.DEEPSEEK_API_KEY
        ),
        "requests": MODEL_ROUTER.request_count,
        "errors": MODEL_ROUTER.error_count,
        "last_error": MODEL_ROUTER.last_error
    }


# ============================================================
# END OF PART 2/8
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# PART 3/8 — SCIENTIFIC RESEARCH ENGINE
# OPENALEX + CROSSREF + DOI
# ============================================================

# ------------------------------------------------------------
# RESEARCH CONFIGURATION
# ------------------------------------------------------------

class ResearchConfig:

    OPENALEX_URL = (
        "https://api.openalex.org/works"
    )

    CROSSREF_URL = (
        "https://api.crossref.org/works"
    )

    MAX_RESULTS_PER_PROVIDER = 20

    MAX_RESEARCH_RESULTS = 40

    REQUEST_TIMEOUT = 35


# ------------------------------------------------------------
# SOURCE NORMALIZATION
# ------------------------------------------------------------

class AstraSourceNormalizer:

    @staticmethod
    def normalize_title(title):

        title = str(title or "").lower()

        title = re.sub(
            r"[^a-zа-яё0-9\s]",
            " ",
            title
        )

        return re.sub(
            r"\s+",
            " ",
            title
        ).strip()

    @staticmethod
    def normalize_doi(doi):

        doi = str(doi or "").strip().lower()

        doi = re.sub(
            r"^https?://(dx\.)?doi\.org/",
            "",
            doi
        )

        doi = doi.replace("doi:", "").strip()

        return doi or None

    @staticmethod
    def extract_authors(authors):

        result = []

        for author in authors or []:

            if isinstance(author, dict):

                name = (
                    author.get("author", {}).get("display_name")
                    or author.get("name")
                    or author.get("given")
                    or ""
                )

                if name:
                    result.append(str(name))

        return result

    @staticmethod
    def source_hash(title, doi):

        if doi:
            return astra_hash(
                "doi:" + doi
            )

        return astra_hash(
            AstraSourceNormalizer.normalize_title(
                title
            )
        )


# ------------------------------------------------------------
# SCIENTIFIC SOURCE ENGINE
# ------------------------------------------------------------

class AstraScientificSources:

    def __init__(self):

        self.http = None

        self.request_count = 0

        self.success_count = 0

        self.error_count = 0

        self.last_search = None

    async def initialize(self):

        if self.http and not self.http.closed:
            return

        timeout = aiohttp.ClientTimeout(
            total=ResearchConfig.REQUEST_TIMEOUT
        )

        self.http = aiohttp.ClientSession(
            timeout=timeout,
            headers={
                "User-Agent": (
                    "NEAI-ASTRA/7.9 "
                    "(scientific research assistant)"
                )
            }
        )

    async def close(self):

        if self.http and not self.http.closed:
            await self.http.close()

    async def request_json(
        self,
        url,
        params=None
    ):

        if not self.http or self.http.closed:
            await self.initialize()

        self.request_count += 1

        try:

            async with self.http.get(
                url,
                params=params
            ) as response:

                if response.status != 200:

                    self.error_count += 1

                    logger.warning(
                        "Source provider HTTP %s: %s",
                        response.status,
                        url
                    )

                    return None

                data = await response.json(
                    content_type=None
                )

                self.success_count += 1

                return data

        except Exception:

            self.error_count += 1

            logger.exception(
                "Scientific source request failed"
            )

            return None

    # --------------------------------------------------------
    # OPENALEX SEARCH
    # --------------------------------------------------------

    async def search_openalex(
        self,
        query,
        limit=20
    ):

        params = {
            "search": query,
            "per-page": min(
                max(int(limit), 1),
                100
            ),
            "sort": "relevance_score:desc"
        }

        if Config.OPENALEX_EMAIL:
            params["mailto"] = Config.OPENALEX_EMAIL

        data = await self.request_json(
            ResearchConfig.OPENALEX_URL,
            params
        )

        if not data:
            return []

        results = []

        for item in data.get("results", []):

            title = item.get(
                "display_name",
                ""
            )

            if not title:
                continue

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

            primary_location = item.get(
                "primary_location"
            ) or {}

            source_info = primary_location.get(
                "source"
            ) or {}

            doi = AstraSourceNormalizer.normalize_doi(
                item.get("doi")
            )

            results.append({

                "title": title,

                "doi": doi,

                "url": (
                    item.get("doi")
                    or item.get("id")
                ),

                "authors": authors,

                "publication_date": item.get(
                    "publication_date"
                ),

                "publisher": source_info.get(
                    "display_name"
                ),

                "source_type": "openalex",

                "abstract": self._reconstruct_abstract(
                    item.get("abstract_inverted_index")
                ),

                "cited_by_count": item.get(
                    "cited_by_count",
                    0
                ),

                "open_access": (
                    item.get("open_access", {})
                    .get("is_oa", False)
                ),

                "provider_id": item.get("id")

            })

        return results

    @staticmethod
    def _reconstruct_abstract(inverted_index):

        if not isinstance(inverted_index, dict):
            return ""

        words = {}

        for word, positions in inverted_index.items():

            for position in positions:
                words[position] = word

        if not words:
            return ""

        return " ".join(
            words[index]
            for index in sorted(words)
        )

    # --------------------------------------------------------
    # CROSSREF SEARCH
    # --------------------------------------------------------

    async def search_crossref(
        self,
        query,
        limit=20
    ):

        params = {
            "query": query,
            "rows": min(
                max(int(limit), 1),
                100
            ),
            "select": (
                "DOI,title,author,published,"
                "publisher,type,URL,abstract,"
                "is-referenced-by-count"
            )
        }

        if Config.OPENALEX_EMAIL:
            params["mailto"] = Config.OPENALEX_EMAIL

        data = await self.request_json(
            ResearchConfig.CROSSREF_URL,
            params
        )

        if not data:
            return []

        results = []

        items = (
            data.get("message", {})
            .get("items", [])
        )

        for item in items:

            titles = item.get("title", [])

            title = (
                titles[0]
                if titles
                else ""
            )

            if not title:
                continue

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

            published = item.get(
                "published",
                {}
            ).get("date-parts", [])

            publication_date = None

            if published and published[0]:

                publication_date = "-".join(
                    str(value)
                    for value in published[0]
                )

            doi = AstraSourceNormalizer.normalize_doi(
                item.get("DOI")
            )

            results.append({

                "title": title,

                "doi": doi,

                "url": item.get("URL"),

                "authors": authors,

                "publication_date": publication_date,

                "publisher": item.get("publisher"),

                "source_type": "crossref",

                "abstract": item.get(
                    "abstract",
                    ""
                ),

                "cited_by_count": item.get(
                    "is-referenced-by-count",
                    0
                ),

                "open_access": None,

                "provider_id": doi

            })

        return results

    # --------------------------------------------------------
    # DEDUPLICATION
    # --------------------------------------------------------

    def deduplicate(self, sources):

        unique = {}

        for source in sources:

            doi = AstraSourceNormalizer.normalize_doi(
                source.get("doi")
            )

            title = AstraSourceNormalizer.normalize_title(
                source.get("title")
            )

            if not title:
                continue

            key = (
                "doi:" + doi
                if doi
                else "title:" + title
            )

            if key not in unique:

                source["doi"] = doi

                unique[key] = source

            else:

                existing = unique[key]

                if (
                    len(source.get("abstract", ""))
                    >
                    len(existing.get("abstract", ""))
                ):

                    existing["abstract"] = source[
                        "abstract"
                    ]

                existing_authors = set(
                    existing.get("authors", [])
                )

                for author in source.get("authors", []):

                    if author not in existing_authors:

                        existing.setdefault(
                            "authors", []
                        ).append(author)

        return list(unique.values())

    # --------------------------------------------------------
    # SOURCE RELIABILITY
    # --------------------------------------------------------

    @staticmethod
    def evaluate_source(source):

        score = 0.30

        if source.get("doi"):
            score += 0.20

        if source.get("authors"):
            score += 0.10

        if source.get("publication_date"):
            score += 0.10

        if source.get("publisher"):
            score += 0.10

        if source.get("abstract"):
            score += 0.10

        if source.get("url"):
            score += 0.10

        return min(
            round(score, 2),
            1.0
        )

    # --------------------------------------------------------
    # SAVE SOURCES
    # --------------------------------------------------------

    async def save_source(self, source):

        title = source.get(
            "title",
            ""
        ).strip()

        if not title:
            return False

        doi = AstraSourceNormalizer.normalize_doi(
            source.get("doi")
        )

        source_hash = (
            AstraSourceNormalizer.source_hash(
                title,
                doi
            )
        )

        existing = await DATABASES[
            "evidence"
        ].fetch_one(
            """
            SELECT id FROM sources
            WHERE source_hash = ?
            """,
            (source_hash,)
        )

        if existing:
            return False

        source_id = str(uuid.uuid4())

        reliability = self.evaluate_source(
            source
        )

        await DATABASES[
            "evidence"
        ].execute(
            """
            INSERT INTO sources (
                id,
                title,
                url,
                doi,
                authors,
                publication_date,
                publisher,
                source_type,
                abstract,
                source_hash,
                reliability,
                retrieved_at,
                last_checked_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                source_id,
                title,
                source.get("url"),
                doi,
                json.dumps(
                    source.get("authors", []),
                    ensure_ascii=False
                ),
                source.get("publication_date"),
                source.get("publisher"),
                source.get("source_type"),
                source.get("abstract"),
                source_hash,
                reliability,
                astra_now(),
                astra_now()
            )
        )

        return True

    # --------------------------------------------------------
    # COMBINED RESEARCH
    # --------------------------------------------------------

    async def search(
        self,
        query,
        limit=20
    ):

        query = str(query).strip()

        if len(query) < 2:
            return []

        self.last_search = {
            "query": query,
            "time": astra_now()
        }

        openalex_task = self.search_openalex(
            query,
            limit
        )

        crossref_task = self.search_crossref(
            query,
            limit
        )

        openalex_results, crossref_results = (
            await asyncio.gather(
                openalex_task,
                crossref_task,
                return_exceptions=True
            )
        )

        if isinstance(openalex_results, Exception):
            logger.exception(
                "OpenAlex search failed",
                exc_info=openalex_results
            )
            openalex_results = []

        if isinstance(crossref_results, Exception):
            logger.exception(
                "Crossref search failed",
                exc_info=crossref_results
            )
            crossref_results = []

        combined = (
            list(openalex_results)
            +
            list(crossref_results)
        )

        unique = self.deduplicate(
            combined
        )

        for source in unique:

            source["reliability"] = (
                self.evaluate_source(source)
            )

        unique.sort(
            key=lambda item: (
                item.get("reliability", 0),
                item.get("cited_by_count", 0)
            ),
            reverse=True
        )

        selected = unique[
            :ResearchConfig.MAX_RESEARCH_RESULTS
        ]

        for source in selected:

            try:
                await self.save_source(source)

            except Exception:
                logger.exception(
                    "Failed to save scientific source"
                )

        return selected


# ------------------------------------------------------------
# SCIENTIFIC SOURCE INSTANCE
# ------------------------------------------------------------

ASTRA_SOURCES = AstraScientificSources()


# ------------------------------------------------------------
# RESEARCH REPORT FORMATTER
# ------------------------------------------------------------

def astra_format_research_report(
    query,
    sources
):

    if not sources:

        return (
            f"🔎 Исследование: {query}\n\n"
            "Научные публикации не найдены "
            "или внешние каталоги временно недоступны."
        )

    lines = [
        f"🔎 <b>НАУЧНОЕ ИССЛЕДОВАНИЕ</b>",
        "",
        f"<b>Тема:</b> {query}",
        "",
        f"<b>Найдено уникальных публикаций:</b> "
        f"{len(sources)}",
        ""
    ]

    for index, source in enumerate(
        sources,
        start=1
    ):

        title = source.get(
            "title",
            "Без названия"
        )

        authors = ", ".join(
            source.get("authors", [])[:5]
        )

        doi = source.get("doi")

        url = source.get("url")

        date = source.get(
            "publication_date"
        )

        reliability = source.get(
            "reliability",
            0
        )

        lines.append(
            f"<b>{index}. "
            f"{title}</b>"
        )

        if authors:
            lines.append(
                f"Авторы: {authors}"
            )

        if date:
            lines.append(
                f"Дата: {date}"
            )

        if doi:
            lines.append(
                f"DOI: {doi}"
            )

        if url:
            lines.append(
                f"Ссылка: {url}"
            )

        lines.append(
            f"Оценка полноты метаданных: "
            f"{reliability:.2f}"
        )

        lines.append("")

    lines.append(
        "Примечание: оценка полноты метаданных "
        "не является доказательством истинности публикации."
    )

    return "\n".join(lines)


# ------------------------------------------------------------
# RESEARCH ENTRY POINT
# ------------------------------------------------------------

async def astra_deep_research(
    query,
    limit=20
):

    return await ASTRA_SOURCES.search(
        query,
        limit
    )


# ============================================================
# END OF PART 3/8
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# PART 4/8 — ASTRA KNOWLEDGE HUB
# MAIN KNOWLEDGE + GENESIS DATABASE
# ============================================================

class KnowledgeConfig:

    MAX_CONTENT_LENGTH = 20000
    MAX_SEARCH_RESULTS = 30

    DEFAULT_CONFIDENCE = 0.50

    ALLOWED_STATUSES = {
        "unverified",
        "partially_verified",
        "verified",
        "disputed",
        "rejected"
    }


class AstraKnowledgeNormalizer:

    @staticmethod
    def normalize(text):

        text = str(text or "").lower()

        text = re.sub(r"\s+", " ", text)

        return text.strip()

    @staticmethod
    def extract_keywords(text):

        words = re.findall(
            r"[a-zа-яё0-9]{3,}",
            str(text).lower()
        )

        stopwords = {
            "для", "это", "как", "что",
            "или", "при", "над", "под",
            "the", "and", "for", "with",
            "from", "that", "this"
        }

        return list(dict.fromkeys(
            word for word in words
            if word not in stopwords
        ))


class AstraKnowledgeHub:

    def __init__(self):

        self.inserted_main = 0
        self.inserted_genesis = 0
        self.duplicate_count = 0

    async def find_duplicate(self, content_hash):

        main_record = await DATABASES[
            "main"
        ].fetch_one(
            """
            SELECT id FROM knowledge
            WHERE content_hash = ?
            """,
            (content_hash,)
        )

        if main_record:
            return {
                "database": "main",
                "id": main_record["id"]
            }

        genesis_record = await DATABASES[
            "genesis"
        ].fetch_one(
            """
            SELECT id FROM genesis_knowledge
            WHERE content_hash = ?
            """,
            (content_hash,)
        )

        if genesis_record:
            return {
                "database": "genesis",
                "id": genesis_record["id"]
            }

        return None

    async def add_knowledge(
        self,
        title,
        content,
        category="general",
        source_id=None,
        confidence=0.5,
        verification_status="unverified"
    ):

        title = str(title or "").strip()

        content = astra_clip(
            content,
            KnowledgeConfig.MAX_CONTENT_LENGTH
        ).strip()

        if not title or not content:
            return {
                "success": False,
                "reason": "empty_content"
            }

        if verification_status not in KnowledgeConfig.ALLOWED_STATUSES:
            verification_status = "unverified"

        confidence = max(
            0.0,
            min(float(confidence), 1.0)
        )

        content_hash = astra_hash(
            title + " " + content
        )

        duplicate = await self.find_duplicate(
            content_hash
        )

        if duplicate:

            self.duplicate_count += 1

            return {
                "success": False,
                "reason": "duplicate",
                "existing": duplicate
            }

        knowledge_id = str(uuid.uuid4())
        now = astra_now()

        await DATABASES["main"].execute(
            """
            INSERT INTO knowledge (
                id, title, content, category,
                source_id, content_hash, confidence,
                verification_status, created_at,
                updated_at, last_verified_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                knowledge_id,
                title,
                content,
                category,
                source_id,
                content_hash,
                confidence,
                verification_status,
                now,
                now,
                now if verification_status == "verified" else None
            )
        )

        self.inserted_main += 1

        return {
            "success": True,
            "id": knowledge_id,
            "database": "main"
        }

    async def add_genesis_knowledge(
        self,
        title,
        content,
        category="general",
        provenance=None,
        source_id=None,
        confidence=0.5,
        verification_status="unverified"
    ):

        title = str(title or "").strip()

        content = astra_clip(
            content,
            KnowledgeConfig.MAX_CONTENT_LENGTH
        ).strip()

        if not title or not content:
            return {
                "success": False,
                "reason": "empty_content"
            }

        if verification_status not in KnowledgeConfig.ALLOWED_STATUSES:
            verification_status = "unverified"

        confidence = max(
            0.0,
            min(float(confidence), 1.0)
        )

        content_hash = astra_hash(
            title + " " + content
        )

        duplicate = await self.find_duplicate(
            content_hash
        )

        if duplicate:

            self.duplicate_count += 1

            return {
                "success": False,
                "reason": "duplicate",
                "existing": duplicate
            }

        knowledge_id = str(uuid.uuid4())
        now = astra_now()

        await DATABASES["genesis"].execute(
            """
            INSERT INTO genesis_knowledge (
                id, title, content, category,
                provenance, source_id, content_hash,
                confidence, verification_status,
                created_at, updated_at, stale
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                knowledge_id,
                title,
                content,
                category,
                json.dumps(
                    provenance or {},
                    ensure_ascii=False
                ),
                source_id,
                content_hash,
                confidence,
                verification_status,
                now,
                now
            )
        )

        self.inserted_genesis += 1

        return {
            "success": True,
            "id": knowledge_id,
            "database": "genesis"
        }

    async def search_main(self, query, limit=10):

        keywords = AstraKnowledgeNormalizer.extract_keywords(
            query
        )

        if not keywords:
            return []

        conditions = []
        parameters = []

        for keyword in keywords[:10]:

            conditions.append(
                "(title LIKE ? OR content LIKE ?)"
            )

            pattern = f"%{keyword}%"

            parameters.extend([
                pattern,
                pattern
            ])

        sql = (
            "SELECT * FROM knowledge WHERE "
            + " OR ".join(conditions)
            + " ORDER BY confidence DESC, updated_at DESC "
            + " LIMIT ?"
        )

        parameters.append(
            min(
                max(int(limit), 1),
                KnowledgeConfig.MAX_SEARCH_RESULTS
            )
        )

        return await DATABASES["main"].fetch_all(
            sql,
            tuple(parameters)
        )

    async def search_genesis(self, query, limit=10):

        keywords = AstraKnowledgeNormalizer.extract_keywords(
            query
        )

        if not keywords:
            return []

        conditions = []
        parameters = []

        for keyword in keywords[:10]:

            conditions.append(
                "(title LIKE ? OR content LIKE ?)"
            )

            pattern = f"%{keyword}%"

            parameters.extend([
                pattern,
                pattern
            ])

        sql = (
            "SELECT * FROM genesis_knowledge WHERE "
            + " OR ".join(conditions)
            + " ORDER BY confidence DESC, updated_at DESC "
            + " LIMIT ?"
        )

        parameters.append(
            min(
                max(int(limit), 1),
                KnowledgeConfig.MAX_SEARCH_RESULTS
            )
        )

        return await DATABASES["genesis"].fetch_all(
            sql,
            tuple(parameters)
        )

    async def search_all(self, query, limit=20):

        main_results, genesis_results = await asyncio.gather(
            self.search_main(query, limit),
            self.search_genesis(query, limit)
        )

        results = []

        for item in main_results:
            item["database"] = "main"
            results.append(item)

        for item in genesis_results:
            item["database"] = "genesis"
            results.append(item)

        results.sort(
            key=lambda item: (
                item.get("confidence", 0),
                item.get("updated_at", "")
            ),
            reverse=True
        )

        return results[:limit]

    async def add_relationship(
        self,
        source_id,
        target_id,
        relationship_type,
        confidence=0.5
    ):

        if not source_id or not target_id:
            return False

        if source_id == target_id:
            return False

        relationship_id = str(uuid.uuid4())

        await DATABASES["genesis"].execute(
            """
            INSERT INTO relationships (
                id, source_knowledge_id,
                target_knowledge_id,
                relationship_type,
                confidence, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                relationship_id,
                source_id,
                target_id,
                str(relationship_type)[:100],
                max(0.0, min(float(confidence), 1.0)),
                astra_now()
            )
        )

        return True

    async def mark_stale(self, knowledge_id):

        await DATABASES["genesis"].execute(
            """
            UPDATE genesis_knowledge
            SET stale = 1, updated_at = ?
            WHERE id = ?
            """,
            (
                astra_now(),
                knowledge_id
            )
        )

    async def statistics(self):

        main_count = await DATABASES[
            "main"
        ].count("knowledge")

        genesis_count = await DATABASES[
            "genesis"
        ].count("genesis_knowledge")

        relationship_count = await DATABASES[
            "genesis"
        ].count("relationships")

        stale_row = await DATABASES[
            "genesis"
        ].fetch_one(
            """
            SELECT COUNT(*) AS total
            FROM genesis_knowledge
            WHERE stale = 1
            """
        )

        return {
            "main": main_count,
            "genesis": genesis_count,
            "relationships": relationship_count,
            "stale": stale_row["total"] if stale_row else 0,
            "inserted_main": self.inserted_main,
            "inserted_genesis": self.inserted_genesis,
            "duplicates": self.duplicate_count,
            "target": Config.KNOWLEDGE_TARGET
        }


ASTRA_KNOWLEDGE_HUB = AstraKnowledgeHub()


async def astra_search_knowledge(query, limit=10):

    return await ASTRA_KNOWLEDGE_HUB.search_all(
        query,
        limit
    )


async def astra_knowledge_status():

    stats = await ASTRA_KNOWLEDGE_HUB.statistics()

    stats["sources"] = await DATABASES[
        "evidence"
    ].count("sources")

    stats["source_target"] = Config.SOURCE_TARGET

    return stats


def astra_format_knowledge_status(stats):

    return (
        "📚 <b>ASTRA KNOWLEDGE STATUS</b>\n\n"
        f"Основная база: {stats.get('main', 0)}\n"
        f"GENESIS: {stats.get('genesis', 0)}\n"
        f"Источники: {stats.get('sources', 0)}\n"
        f"Связи: {stats.get('relationships', 0)}\n"
        f"Устаревшие записи: {stats.get('stale', 0)}\n"
        f"Дубликаты: {stats.get('duplicates', 0)}\n\n"
        f"Цель знаний: {stats.get('target', 2500)}\n"
        f"Цель источников: {stats.get('source_target', 4000)}"
    )


async def astra_import_knowledge(
    title,
    content,
    category="general",
    provenance=None,
    source_id=None,
    target="genesis"
):

    if target == "main":

        return await ASTRA_KNOWLEDGE_HUB.add_knowledge(
            title=title,
            content=content,
            category=category,
            source_id=source_id
        )

    return await ASTRA_KNOWLEDGE_HUB.add_genesis_knowledge(
        title=title,
        content=content,
        category=category,
        provenance=provenance,
        source_id=source_id
    )


# ============================================================
# END OF PART 4/8
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# PART 5/8 — ASTRA UNIFIED TRUTH ENGINE
# ============================================================

class TruthConfig:

    MIN_CONFIDENCE = 0.35
    HIGH_CONFIDENCE = 0.75
    MAX_CLAIMS = 100
    MAX_EVIDENCE_PER_CLAIM = 20


class AstraTruthEngine:

    def __init__(self):

        self.processed = 0
        self.conflicts_found = 0

    @staticmethod
    def normalize_claim(text):

        text = AstraKnowledgeNormalizer.normalize(text)

        text = re.sub(
            r"[^\w\s]",
            "",
            text
        )

        return text.strip()

    @staticmethod
    def similarity_words(first, second):

        a = set(
            AstraKnowledgeNormalizer.extract_keywords(first)
        )

        b = set(
            AstraKnowledgeNormalizer.extract_keywords(second)
        )

        if not a or not b:
            return 0.0

        intersection = len(a & b)
        union = len(a | b)

        return intersection / union if union else 0.0

    def group_claims(self, claims):

        groups = []

        for claim in claims[:TruthConfig.MAX_CLAIMS]:

            text = str(
                claim.get("claim")
                or claim.get("text")
                or ""
            ).strip()

            if not text:
                continue

            matched = None

            for group in groups:

                similarity = self.similarity_words(
                    text,
                    group["claim"]
                )

                if similarity >= 0.65:
                    matched = group
                    break

            evidence = {
                "source_id": claim.get("source_id"),
                "source_title": claim.get("source_title"),
                "url": claim.get("url"),
                "provider": claim.get("provider"),
                "independent": bool(
                    claim.get("independent", False)
                ),
                "published_date": claim.get("published_date")
            }

            if matched:

                matched["evidence"].append(evidence)

            else:

                groups.append({
                    "claim": text,
                    "normalized": self.normalize_claim(text),
                    "evidence": [evidence]
                })

        return groups

    def evaluate_group(self, group):

        evidence = group.get("evidence", [])

        total = len(evidence)

        if total == 0:

            return {
                "confidence": 0.0,
                "status": "unsupported",
                "evidence_count": 0,
                "independent_sources": 0
            }

        unique_sources = set()
        independent_sources = set()

        for item in evidence:

            source_id = (
                item.get("source_id")
                or item.get("url")
                or item.get("source_title")
            )

            if source_id:
                unique_sources.add(str(source_id))

            if item.get("independent") and source_id:
                independent_sources.add(str(source_id))

        source_count = len(unique_sources)
        independent_count = len(independent_sources)

        # Это техническая оценка доказательной поддержки,
        # а не вероятность истинности утверждения.

        score = min(
            0.90,
            0.25 + (source_count * 0.08)
            + (independent_count * 0.12)
        )

        if independent_count == 0:
            score = min(score, 0.55)

        if score >= TruthConfig.HIGH_CONFIDENCE:

            status = "strong_support"

        elif score >= TruthConfig.MIN_CONFIDENCE:

            status = "partial_support"

        else:

            status = "weak_support"

        return {
            "confidence": round(score, 3),
            "status": status,
            "evidence_count": total,
            "unique_sources": source_count,
            "independent_sources": independent_count
        }

    def detect_conflicts(self, groups):

        conflicts = []

        for index, first in enumerate(groups):

            first_words = set(
                AstraKnowledgeNormalizer.extract_keywords(
                    first["claim"]
                )
            )

            for second in groups[index + 1:]:

                second_words = set(
                    AstraKnowledgeNormalizer.extract_keywords(
                        second["claim"]
                    )
                )

                if not first_words or not second_words:
                    continue

                similarity = (
                    len(first_words & second_words)
                    / len(first_words | second_words)
                )

                if similarity < 0.65:
                    continue

                first_text = first["claim"].lower()
                second_text = second["claim"].lower()

                negations = [
                    "не ",
                    "нет ",
                    "никогда ",
                    "not ",
                    "no ",
                    "never "
                ]

                first_negative = any(
                    word in first_text
                    for word in negations
                )

                second_negative = any(
                    word in second_text
                    for word in negations
                )

                if first_negative != second_negative:

                    conflicts.append({
                        "claim_a": first["claim"],
                        "claim_b": second["claim"],
                        "reason": "possible_negation_conflict"
                    })

        self.conflicts_found += len(conflicts)

        return conflicts

    async def save_claim(
        self,
        claim,
        confidence,
        status,
        evidence_count
    ):

        claim_id = str(uuid.uuid4())

        await DATABASES["evidence"].execute(
            """
            INSERT INTO claims (
                id, claim, confidence,
                verification_status,
                evidence_count, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                claim_id,
                claim,
                confidence,
                status,
                evidence_count,
                astra_now()
            )
        )

        return claim_id

    async def analyze(self, query, sources):

        self.processed += 1

        claims = []

        for source in sources:

            abstract = str(
                source.get("abstract") or ""
            ).strip()

            title = str(
                source.get("title") or ""
            ).strip()

            if not abstract and not title:
                continue

            # Источник рассматривается как свидетельство,
            # но не как автоматически подтверждённая истина.

            claims.append({
                "claim": abstract or title,
                "source_id": source.get("doi") or source.get("id"),
                "source_title": title,
                "url": source.get("url"),
                "provider": source.get("provider"),
                "published_date": source.get("date"),
                "independent": False
            })

        groups = self.group_claims(claims)

        evaluated = []

        for group in groups:

            evaluation = self.evaluate_group(group)

            record = {
                "claim": group["claim"],
                "evidence": group["evidence"],
                **evaluation
            }

            evaluated.append(record)

            await self.save_claim(
                claim=record["claim"],
                confidence=record["confidence"],
                status=record["status"],
                evidence_count=record["evidence_count"]
            )

        conflicts = self.detect_conflicts(groups)

        return {
            "query": query,
            "claims": evaluated,
            "conflicts": conflicts,
            "sources_analyzed": len(sources),
            "claims_found": len(evaluated),
            "engine": "ASTRA UNIFIED TRUTH ENGINE",
            "notice": (
                "Оценка поддержки не является "
                "доказательством абсолютной истинности."
            )
        }


ASTRA_TRUTH_ENGINE = AstraTruthEngine()


async def astra_unified_truth(query, sources=None):

    if sources is None:

        sources = await astra_deep_research(
            query,
            limit=20
        )

    result = await ASTRA_TRUTH_ENGINE.analyze(
        query,
        sources
    )

    return result


def astra_format_truth_report(result):

    lines = [
        "⚖️ <b>ASTRA UNIFIED TRUTH ENGINE</b>",
        "",
        f"Запрос: {result.get('query', '')}",
        f"Источников: {result.get('sources_analyzed', 0)}",
        f"Групп утверждений: {result.get('claims_found', 0)}",
        ""
    ]

    for index, claim in enumerate(
        result.get("claims", []),
        start=1
    ):

        lines.extend([
            f"<b>{index}. {claim['claim'][:700]}</b>",
            f"Поддержка: {claim['status']}",
            f"Оценка: {claim['confidence']}",
            f"Источников: {claim['evidence_count']}",
            f"Независимых источников: {claim.get('independent_sources', 0)}",
            ""
        ])

    conflicts = result.get("conflicts", [])

    if conflicts:

        lines.append("⚠️ <b>Возможные противоречия:</b>")

        for conflict in conflicts[:10]:

            lines.append(
                "• "
                + conflict["claim_a"][:250]
                + " / "
                + conflict["claim_b"][:250]
            )

    else:

        lines.append(
            "Явные противоречия не обнаружены."
        )

    lines.extend([
        "",
        "<i>Важно: автоматическая оценка не заменяет "
        "проверку первоисточников и экспертную оценку.</i>"
    ])

    return "\n".join(lines)


# ============================================================
# END OF PART 5/8
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# PART 6/8
# MULTI-AGENT SYSTEM
# KNOWLEDGE EVOLUTION
# DATASET BUILDER
# ============================================================


class AstraAgent:

    def __init__(self, name, role, description):

        self.name = name
        self.role = role
        self.description = description

        self.tasks_completed = 0
        self.tasks_failed = 0

    async def execute(self, query, context=None):

        context = context or {}

        prompt = (
            f"Ты агент системы NEAI ASTRA.\n"
            f"Имя агента: {self.name}\n"
            f"Роль: {self.role}\n"
            f"Описание: {self.description}\n\n"
            f"Запрос: {query}\n\n"
            f"Контекст:\n"
            f"{astra_safe_json(context)}\n\n"
            "Выполни свою задачу внимательно. "
            "Не выдумывай факты, источники и результаты. "
            "Отделяй подтверждённые сведения от предположений."
        )

        try:

            result = await astra_call_brain(
                user_id=f"agent_{self.name}",
                prompt=prompt
            )

            if result.get("success"):

                self.tasks_completed += 1

                return {
                    "success": True,
                    "agent": self.name,
                    "result": result.get("text", "")
                }

            self.tasks_failed += 1

            return {
                "success": False,
                "agent": self.name,
                "error": result.get("error", "AI unavailable")
            }

        except Exception as error:

            self.tasks_failed += 1

            logging.exception(
                "Agent %s failed",
                self.name
            )

            return {
                "success": False,
                "agent": self.name,
                "error": str(error)
            }


class AstraAgentTeam:

    def __init__(self):

        self.agents = {

            "research": AstraAgent(
                "RESEARCH",
                "Научный исследователь",
                "Ищет научные сведения и формирует исследовательские направления."
            ),

            "analyst": AstraAgent(
                "ANALYST",
                "Аналитик",
                "Анализирует информацию, выделяет закономерности и ограничения."
            ),

            "verifier": AstraAgent(
                "VERIFIER",
                "Проверяющий",
                "Ищет ошибки, противоречия и недостаточную доказательную поддержку."
            ),

            "synthesizer": AstraAgent(
                "SYNTHESIZER",
                "Синтезатор",
                "Объединяет результаты нескольких этапов в структурированный ответ."
            ),

            "knowledge": AstraAgent(
                "KNOWLEDGE",
                "Специалист базы знаний",
                "Находит существующие знания и предлагает новые записи."
            ),

            "critic": AstraAgent(
                "CRITIC",
                "Критический эксперт",
                "Проверяет логические ошибки, неопределённость и необоснованные выводы."
            )
        }

    async def run_agent(
        self,
        agent_name,
        query,
        context=None
    ):

        agent = self.agents.get(agent_name)

        if not agent:

            return {
                "success": False,
                "error": "Unknown agent"
            }

        return await agent.execute(
            query,
            context
        )

    async def run_team(self, query, context=None):

        context = context or {}

        results = {}

        # Сначала исследование и анализ.

        first_stage = await asyncio.gather(

            self.run_agent(
                "research",
                query,
                context
            ),

            self.run_agent(
                "analyst",
                query,
                context
            ),

            self.run_agent(
                "knowledge",
                query,
                context
            ),

            return_exceptions=True
        )

        for name, result in zip(
            ["research", "analyst", "knowledge"],
            first_stage
        ):

            if isinstance(result, Exception):

                results[name] = {
                    "success": False,
                    "error": str(result)
                }

            else:

                results[name] = result

        second_context = {
            "initial_results": results
        }

        # Второй этап: проверка и критика.

        second_stage = await asyncio.gather(

            self.run_agent(
                "verifier",
                query,
                second_context
            ),

            self.run_agent(
                "critic",
                query,
                second_context
            ),

            return_exceptions=True
        )

        for name, result in zip(
            ["verifier", "critic"],
            second_stage
        ):

            if isinstance(result, Exception):

                results[name] = {
                    "success": False,
                    "error": str(result)
                }

            else:

                results[name] = result

        # Финальный синтез.

        synthesis = await self.run_agent(
            "synthesizer",
            query,
            {
                "agent_results": results
            }
        )

        results["synthesizer"] = synthesis

        return {
            "success": synthesis.get("success", False),
            "query": query,
            "agents": results,
            "agent_count": len(self.agents)
        }

    def statistics(self):

        output = {}

        for name, agent in self.agents.items():

            output[name] = {
                "completed": agent.tasks_completed,
                "failed": agent.tasks_failed
            }

        return output


ASTRA_AGENT_TEAM = AstraAgentTeam()


async def astra_run_agents(query, context=None):

    return await ASTRA_AGENT_TEAM.run_team(
        query,
        context
    )


# ============================================================
# KNOWLEDGE EVOLUTION
# ============================================================


class AstraKnowledgeEvolution:

    def __init__(self):

        self.running = False
        self.cycles_completed = 0
        self.last_cycle = None

    async def initialize(self):

        self.running = True

        logging.info(
            "ASTRA KNOWLEDGE EVOLUTION initialized"
        )

    async def process_record(self, record):

        content = str(
            record.get("content") or ""
        )

        title = str(
            record.get("title") or ""
        )

        if not content.strip():

            return {
                "success": False,
                "reason": "empty_record"
            }

        content_hash = astra_hash(
            title + " " + content
        )

        duplicate = await ASTRA_KNOWLEDGE_HUB.find_duplicate(
            content_hash
        )

        if duplicate:

            return {
                "success": False,
                "reason": "duplicate",
                "existing": duplicate
            }

        result = await ASTRA_KNOWLEDGE_HUB.add_genesis_knowledge(

            title=title,

            content=content,

            category=record.get(
                "category",
                "evolution"
            ),

            provenance={
                "method": "knowledge_evolution",
                "timestamp": astra_now(),
                "original_provenance": record.get(
                    "provenance",
                    {}
                )
            },

            source_id=record.get("source_id"),

            confidence=record.get(
                "confidence",
                0.5
            ),

            verification_status="unverified"
        )

        return result

    async def run_cycle(self, records=None):

        if not self.running:

            return {
                "success": False,
                "error": "Evolution is not initialized"
            }

        records = records or []

        results = []

        for record in records:

            try:

                result = await self.process_record(
                    record
                )

                results.append(result)

            except Exception as error:

                logging.exception(
                    "Evolution record failed"
                )

                results.append({
                    "success": False,
                    "error": str(error)
                })

        self.cycles_completed += 1
        self.last_cycle = astra_now()

        return {
            "success": True,
            "processed": len(records),
            "inserted": sum(
                1 for item in results
                if item.get("success")
            ),
            "results": results,
            "cycle": self.cycles_completed
        }

    async def close(self):

        self.running = False

        logging.info(
            "ASTRA KNOWLEDGE EVOLUTION stopped"
        )

    def statistics(self):

        return {
            "running": self.running,
            "cycles": self.cycles_completed,
            "last_cycle": self.last_cycle
        }


ASTRA_EVOLUTION = AstraKnowledgeEvolution()


async def astra_initialize_evolution():

    await ASTRA_EVOLUTION.initialize()


async def astra_close_evolution():

    await ASTRA_EVOLUTION.close()


# ============================================================
# DATASET BUILDER
# ============================================================


class AstraDatasetBuilder:

    def __init__(self):

        self.datasets_created = 0

    async def build(
        self,
        query=None,
        limit=100,
        include_genesis=True
    ):

        limit = min(
            max(int(limit), 1),
            500
        )

        if query:

            records = await ASTRA_KNOWLEDGE_HUB.search_all(
                query,
                limit
            )

        else:

            main_records = await DATABASES[
                "main"
            ].fetch_all(
                """
                SELECT * FROM knowledge
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,)
            )

            records = list(main_records)

            if include_genesis:

                genesis_records = await DATABASES[
                    "genesis"
                ].fetch_all(
                    """
                    SELECT * FROM genesis_knowledge
                    ORDER BY updated_at DESC
                    LIMIT ?
                    """,
                    (limit,)
                )

                records.extend(genesis_records)

        dataset = []

        seen = set()

        for record in records:

            title = str(
                record.get("title") or ""
            ).strip()

            content = str(
                record.get("content") or ""
            ).strip()

            if not title or not content:
                continue

            content_hash = astra_hash(
                title + " " + content
            )

            if content_hash in seen:
                continue

            seen.add(content_hash)

            dataset.append({

                "id": record.get("id"),

                "title": title,

                "content": content,

                "category": record.get(
                    "category",
                    "general"
                ),

                "confidence": record.get(
                    "confidence",
                    0.5
                ),

                "verification_status": record.get(
                    "verification_status",
                    "unverified"
                ),

                "database": record.get(
                    "database",
                    "main"
                ),

                "created_at": record.get(
                    "created_at"
                ),

                "content_hash": content_hash
            })

        self.datasets_created += 1

        return {
            "success": True,
            "dataset_id": str(uuid.uuid4()),
            "created_at": astra_now(),
            "records_count": len(dataset),
            "records": dataset
        }

    def validate(self, dataset):

        records = dataset.get(
            "records",
            []
        )

        errors = []
        hashes = set()

        for index, record in enumerate(records):

            if not record.get("title"):

                errors.append(
                    f"Record {index}: missing title"
                )

            if not record.get("content"):

                errors.append(
                    f"Record {index}: missing content"
                )

            content_hash = record.get(
                "content_hash"
            )

            if content_hash in hashes:

                errors.append(
                    f"Record {index}: duplicate"
                )

            if content_hash:
                hashes.add(content_hash)

            confidence = record.get(
                "confidence",
                0
            )

            try:

                confidence = float(confidence)

                if not 0 <= confidence <= 1:

                    errors.append(
                        f"Record {index}: invalid confidence"
                    )

            except (TypeError, ValueError):

                errors.append(
                    f"Record {index}: invalid confidence"
                )

        return {
            "valid": len(errors) == 0,
            "records": len(records),
            "errors": errors
        }


ASTRA_DATASET_BUILDER = AstraDatasetBuilder()


async def astra_build_dataset(
    query=None,
    limit=100
):

    return await ASTRA_DATASET_BUILDER.build(
        query=query,
        limit=limit
    )


def astra_check_dataset(dataset):

    return ASTRA_DATASET_BUILDER.validate(
        dataset
    )


# ============================================================
# SYSTEM STATISTICS
# ============================================================


async def astra_advanced_statistics():

    knowledge = await ASTRA_KNOWLEDGE_HUB.statistics()

    return {

        "knowledge": knowledge,

        "agents": ASTRA_AGENT_TEAM.statistics(),

        "evolution": ASTRA_EVOLUTION.statistics(),

        "datasets_created": (
            ASTRA_DATASET_BUILDER.datasets_created
        ),

        "truth_engine": {

            "processed": ASTRA_TRUTH_ENGINE.processed,

            "conflicts": ASTRA_TRUTH_ENGINE.conflicts_found
        }
    }


# ============================================================
# END OF PART 6/8
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# PART 7/8 — TELEGRAM INTERFACE
# AI CHAT + INLINE KEYBOARD + COMMANDS
# ============================================================


ASTRA_TELEGRAM_ROUTER = Router()
ASTRA_TELEGRAM_DP = Dispatcher()

ASTRA_TELEGRAM_DP.include_router(
    ASTRA_TELEGRAM_ROUTER
)


# ============================================================
# KEYBOARDS
# ============================================================


def astra_main_keyboard():

    return InlineKeyboardMarkup(
        inline_keyboard=[

            [
                InlineKeyboardButton(
                    text="🧠 ИИ-АССИСТЕНТ",
                    callback_data="astra_ai"
                ),

                InlineKeyboardButton(
                    text="🔬 НАУЧНЫЙ ПОИСК",
                    callback_data="astra_research"
                )
            ],

            [
                InlineKeyboardButton(
                    text="⚖️ TRUTH ENGINE",
                    callback_data="astra_truth"
                ),

                InlineKeyboardButton(
                    text="🤖 6 АГЕНТОВ",
                    callback_data="astra_agents"
                )
            ],

            [
                InlineKeyboardButton(
                    text="📚 БАЗА ЗНАНИЙ",
                    callback_data="astra_knowledge"
                ),

                InlineKeyboardButton(
                    text="🧬 GENESIS",
                    callback_data="astra_genesis"
                )
            ],

            [
                InlineKeyboardButton(
                    text="📊 DATASET BUILDER",
                    callback_data="astra_dataset"
                ),

                InlineKeyboardButton(
                    text="📈 СТАТИСТИКА",
                    callback_data="astra_stats"
                )
            ],

            [
                InlineKeyboardButton(
                    text="⚙️ СТАТУС СИСТЕМЫ",
                    callback_data="astra_status"
                ),

                InlineKeyboardButton(
                    text="🗑 ОЧИСТИТЬ ДИАЛОГ",
                    callback_data="astra_clear"
                )
            ]

        ]
    )


def astra_back_keyboard():

    return InlineKeyboardMarkup(
        inline_keyboard=[

            [
                InlineKeyboardButton(
                    text="⬅️ ГЛАВНОЕ МЕНЮ",
                    callback_data="astra_menu"
                )
            ]

        ]
    )


# ============================================================
# MESSAGE FORMATTING
# ============================================================


def astra_escape_html(value):

    value = str(value or "")

    return (
        value
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def astra_clip_telegram(text, limit=3900):

    text = str(text or "")

    if len(text) > limit:

        text = text[:limit] + "\n\n…"

    return text


async def astra_safe_answer(
    message,
    text,
    reply_markup=None
):

    text = astra_clip_telegram(text)

    try:

        await message.answer(
            text,
            reply_markup=reply_markup
        )

    except Exception:

        logging.exception(
            "Telegram message sending failed"
        )


# ============================================================
# START COMMAND
# ============================================================


@ASTRA_TELEGRAM_ROUTER.message(F.text == "/start")
async def astra_start(message: Message):

    text = (
        "🌌 <b>NEAI ASTRA 7.9 ULTRA MAX</b>\n\n"
        "Интеллектуальная исследовательская система.\n\n"
        "🧠 ИИ-ассистент\n"
        "🔬 Научный поиск\n"
        "📚 Базы знаний ASTRA\n"
        "⚖️ Unified Truth Engine\n"
        "🤖 Командная система из 6 агентов\n"
        "🧬 Knowledge Evolution\n"
        "📊 Dataset Builder\n\n"
        "Выбери нужный модуль:"
    )

    await message.answer(
        text,
        reply_markup=astra_main_keyboard()
    )


# ============================================================
# MENU CALLBACK
# ============================================================


@ASTRA_TELEGRAM_ROUTER.callback_query(
    F.data == "astra_menu"
)
async def astra_menu_callback(
    callback: CallbackQuery
):

    await callback.message.edit_text(
        "🌌 <b>NEAI ASTRA 7.9 ULTRA MAX</b>\n\n"
        "Выбери модуль:",
        reply_markup=astra_main_keyboard()
    )

    await callback.answer()


# ============================================================
# AI ASSISTANT
# ============================================================


@ASTRA_TELEGRAM_ROUTER.callback_query(
    F.data == "astra_ai"
)
async def astra_ai_callback(
    callback: CallbackQuery
):

    await callback.message.edit_text(
        "🧠 <b>ИИ-АССИСТЕНТ ASTRA</b>\n\n"
        "Отправь обычное сообщение в чат.\n"
        "ASTRA передаст его подключённой модели.",
        reply_markup=astra_back_keyboard()
    )

    await callback.answer()


# ============================================================
# SCIENTIFIC RESEARCH
# ============================================================


@ASTRA_TELEGRAM_ROUTER.callback_query(
    F.data == "astra_research"
)
async def astra_research_callback(
    callback: CallbackQuery
):

    await callback.message.edit_text(
        "🔬 <b>НАУЧНЫЙ ПОИСК</b>\n\n"
        "Отправь запрос следующим сообщением.\n\n"
        "Система попробует найти публикации "
        "через OpenAlex и Crossref.",
        reply_markup=astra_back_keyboard()
    )

    await callback.answer()


# ============================================================
# TRUTH ENGINE
# ============================================================


@ASTRA_TELEGRAM_ROUTER.callback_query(
    F.data == "astra_truth"
)
async def astra_truth_callback(
    callback: CallbackQuery
):

    await callback.message.edit_text(
        "⚖️ <b>UNIFIED TRUTH ENGINE</b>\n\n"
        "Отправь утверждение или исследовательский вопрос.\n\n"
        "ASTRA выполнит поиск источников, "
        "группировку свидетельств и поиск возможных "
        "противоречий.",
        reply_markup=astra_back_keyboard()
    )

    await callback.answer()


# ============================================================
# AGENT TEAM
# ============================================================


@ASTRA_TELEGRAM_ROUTER.callback_query(
    F.data == "astra_agents"
)
async def astra_agents_callback(
    callback: CallbackQuery
):

    agents = [
        "RESEARCH — исследователь",
        "ANALYST — аналитик",
        "VERIFIER — проверяющий",
        "SYNTHESIZER — синтезатор",
        "KNOWLEDGE — специалист базы знаний",
        "CRITIC — критический эксперт"
    ]

    text = (
        "🤖 <b>ASTRA MULTI-AGENT SYSTEM</b>\n\n"
        + "\n".join(
            f"• {astra_escape_html(item)}"
            for item in agents
        )
        + "\n\nОтправь запрос, чтобы запустить команду."
    )

    await callback.message.edit_text(
        text,
        reply_markup=astra_back_keyboard()
    )

    await callback.answer()


# ============================================================
# KNOWLEDGE DATABASE
# ============================================================


@ASTRA_TELEGRAM_ROUTER.callback_query(
    F.data == "astra_knowledge"
)
async def astra_knowledge_callback(
    callback: CallbackQuery
):

    stats = await astra_knowledge_status()

    text = astra_format_knowledge_status(
        stats
    )

    text += (
        "\n\nОтправь запрос для поиска "
        "в существующей базе знаний."
    )

    await callback.message.edit_text(
        text,
        reply_markup=astra_back_keyboard()
    )

    await callback.answer()


# ============================================================
# GENESIS DATABASE
# ============================================================


@ASTRA_TELEGRAM_ROUTER.callback_query(
    F.data == "astra_genesis"
)
async def astra_genesis_callback(
    callback: CallbackQuery
):

    count = await DATABASES[
        "genesis"
    ].count("genesis_knowledge")

    await callback.message.edit_text(
        "🧬 <b>ASTRA GENESIS DATABASE</b>\n\n"
        f"Записей: {count}\n\n"
        "Отдельная база новых знаний ASTRA.\n"
        "Новые записи проходят проверку на дубликаты.",
        reply_markup=astra_back_keyboard()
    )

    await callback.answer()


# ============================================================
# DATASET BUILDER
# ============================================================


@ASTRA_TELEGRAM_ROUTER.callback_query(
    F.data == "astra_dataset"
)
async def astra_dataset_callback(
    callback: CallbackQuery
):

    dataset = await astra_build_dataset(
        limit=100
    )

    validation = astra_check_dataset(
        dataset
    )

    text = (
        "📊 <b>ASTRA DATASET BUILDER</b>\n\n"
        f"Записей: {dataset['records_count']}\n"
        f"Проверка: {'Успешна' if validation['valid'] else 'Ошибки'}\n"
        f"Ошибок: {len(validation['errors'])}\n\n"
        "Набор сформирован из существующих "
        "записей баз знаний."
    )

    await callback.message.edit_text(
        text,
        reply_markup=astra_back_keyboard()
    )

    await callback.answer()


# ============================================================
# STATISTICS
# ============================================================


@ASTRA_TELEGRAM_ROUTER.callback_query(
    F.data == "astra_stats"
)
async def astra_stats_callback(
    callback: CallbackQuery
):

    stats = await astra_advanced_statistics()

    knowledge = stats["knowledge"]

    text = (
        "📈 <b>ASTRA STATISTICS</b>\n\n"
        f"Основная база: {knowledge['main']}\n"
        f"GENESIS: {knowledge['genesis']}\n"
        f"Источники: "
        f"{await DATABASES['evidence'].count('sources')}\n"
        f"Связи: {knowledge['relationships']}\n"
        f"Циклы Evolution: {stats['evolution']['cycles']}\n"
        f"Наборов Dataset: {stats['datasets_created']}\n"
        f"Обработок Truth Engine: "
        f"{stats['truth_engine']['processed']}\n"
        f"Возможных конфликтов: "
        f"{stats['truth_engine']['conflicts']}"
    )

    await callback.message.edit_text(
        text,
        reply_markup=astra_back_keyboard()
    )

    await callback.answer()


# ============================================================
# SYSTEM STATUS
# ============================================================


@ASTRA_TELEGRAM_ROUTER.callback_query(
    F.data == "astra_status"
)
async def astra_status_callback(
    callback: CallbackQuery
):

    status = astra_model_status()

    text = (
        "⚙️ <b>ASTRA SYSTEM STATUS</b>\n\n"
        f"DeepSeek API: "
        f"{'Подключён' if status.get('available') else 'Недоступен'}\n"
        f"Модель: "
        f"{astra_escape_html(status.get('model', 'unknown'))}\n"
        f"AI ошибок: {status.get('errors', 0)}\n"
        f"Evolution: "
        f"{'Активен' if ASTRA_EVOLUTION.running else 'Остановлен'}\n"
        f"Агентов: {len(ASTRA_AGENT_TEAM.agents)}\n"
    )

    await callback.message.edit_text(
        text,
        reply_markup=astra_back_keyboard()
    )

    await callback.answer()


# ============================================================
# CLEAR HISTORY
# ============================================================


@ASTRA_TELEGRAM_ROUTER.callback_query(
    F.data == "astra_clear"
)
async def astra_clear_callback(
    callback: CallbackQuery
):

    brain.clear_history(
        callback.from_user.id
    )

    await callback.message.edit_text(
        "🗑 История диалога очищена.",
        reply_markup=astra_back_keyboard()
    )

    await callback.answer()


# ============================================================
# TEXT MESSAGE ROUTER
# ============================================================


@ASTRA_TELEGRAM_ROUTER.message(
    F.text & ~F.text.startswith("/")
)
async def astra_text_handler(message: Message):

    query = str(
        message.text or ""
    ).strip()

    if not query:
        return

    user_id = message.from_user.id

    status_message = await message.answer(
        "🌌 ASTRA обрабатывает запрос..."
    )

    try:

        # Режим научного поиска.

        research_keywords = [
            "найди источники",
            "научный поиск",
            "научные статьи",
            "найди исследования",
            "публикации"
        ]

        if any(
            word in query.lower()
            for word in research_keywords
        ):

            sources = await astra_deep_research(
                query,
                limit=20
            )

            report = astra_format_research_report(
                query,
                sources
            )

            await status_message.edit_text(
                astra_clip_telegram(report),
                disable_web_page_preview=True
            )

            return

        # Режим базы знаний.

        knowledge_keywords = [
            "найди в базе",
            "поиск по базе",
            "база знаний",
            "что есть в базе"
        ]

        if any(
            word in query.lower()
            for word in knowledge_keywords
        ):

            records = await astra_search_knowledge(
                query,
                limit=10
            )

            if not records:

                answer = "В базе знаний совпадений не найдено."

            else:

                lines = [
                    "📚 <b>РЕЗУЛЬТАТЫ ПОИСКА</b>",
                    ""
                ]

                for record in records[:10]:

                    lines.append(
                        "• <b>"
                        + astra_escape_html(
                            record.get("title", "")
                        )
                        + "</b>\n"
                        + astra_escape_html(
                            record.get("content", "")[:400]
                        )
                    )

                answer = "\n\n".join(lines)

            await status_message.edit_text(
                astra_clip_telegram(answer)
            )

            return

        # Режим команды агентов.

        if query.lower().startswith("/agents "):

            task = query[len("/agents "):].strip()

            result = await astra_run_agents(
                task
            )

            synthesis = result.get(
                "agents", {}
            ).get(
                "synthesizer", {}
            ).get(
                "result",
                "Команда не смогла сформировать ответ."
            )

            await status_message.edit_text(
                astra_clip_telegram(
                    astra_escape_html(synthesis)
                )
            )

            return

        # Обычный режим ИИ.

        result = await astra_call_brain(
            user_id=user_id,
            prompt=query
        )

        if result.get("success"):

            answer = result.get(
                "text",
                "Модель вернула пустой ответ."
            )

        else:

            answer = (
                "⚠️ <b>ИИ временно недоступен.</b>\n\n"
                + astra_escape_html(
                    result.get(
                        "error",
                        "Неизвестная ошибка"
                    )
                )
                + "\n\nПроверь DEEPSEEK_API_KEY "
                "в переменных окружения Render."
            )

        await status_message.edit_text(
            astra_clip_telegram(
                astra_escape_html(answer)
            )
        )

    except Exception:

        logging.exception(
            "ASTRA message handler failed"
        )

        await status_message.edit_text(
            "⚠️ Произошла ошибка обработки запроса. "
            "Подробности записаны в журнал."
        )


# ============================================================
# COMMANDS
# ============================================================


@ASTRA_TELEGRAM_ROUTER.message(
    F.text == "/help"
)
async def astra_help(message: Message):

    text = (
        "🌌 <b>ASTRA HELP</b>\n\n"
        "/start — главное меню\n"
        "/help — помощь\n"
        "/status — состояние модели\n"
        "/stats — статистика\n"
        "/agents запрос — запуск 6 агентов\n"
        "/research запрос — научный поиск\n"
        "/knowledge запрос — поиск по базе\n"
        "/clear — очистка истории\n\n"
        "Для обычного общения просто отправь сообщение."
    )

    await message.answer(
        text,
        reply_markup=astra_main_keyboard()
    )


@ASTRA_TELEGRAM_ROUTER.message(
    F.text == "/status"
)
async def astra_status_command(message: Message):

    status = astra_model_status()

    text = (
        "⚙️ <b>ASTRA STATUS</b>\n\n"
        f"Модель: {astra_escape_html(status.get('model', 'unknown'))}\n"
        f"Доступность: "
        f"{'Да' if status.get('available') else 'Нет'}\n"
        f"Ошибок: {status.get('errors', 0)}"
    )

    await message.answer(text)


@ASTRA_TELEGRAM_ROUTER.message(
    F.text == "/stats"
)
async def astra_stats_command(message: Message):

    stats = await astra_advanced_statistics()

    await message.answer(
        astra_format_knowledge_status(
            stats["knowledge"]
        )
    )


@ASTRA_TELEGRAM_ROUTER.message(
    F.text.startswith("/research ")
)
async def astra_research_command(message: Message):

    query = message.text[len("/research "):].strip()

    if not query:

        await message.answer(
            "Укажи исследовательский запрос."
        )

        return

    status_message = await message.answer(
        "🔬 Ищу научные публикации..."
    )

    try:

        sources = await astra_deep_research(
            query,
            limit=20
        )

        report = astra_format_research_report(
            query,
            sources
        )

        await status_message.edit_text(
            astra_clip_telegram(report)
        )

    except Exception:

        logging.exception(
            "Research command failed"
        )

        await status_message.edit_text(
            "Ошибка научного поиска."
        )


@ASTRA_TELEGRAM_ROUTER.message(
    F.text.startswith("/knowledge ")
)
async def astra_knowledge_command(message: Message):

    query = message.text[len("/knowledge "):].strip()

    records = await astra_search_knowledge(
        query,
        limit=10
    )

    if not records:

        await message.answer(
            "Совпадений в базе знаний нет."
        )

        return

    lines = ["📚 <b>KNOWLEDGE SEARCH</b>", ""]

    for record in records:

        lines.append(
            "• <b>"
            + astra_escape_html(
                record.get("title", "")
            )
            + "</b>\n"
            + astra_escape_html(
                record.get("content", "")[:350]
            )
        )

    await message.answer(
        astra_clip_telegram(
            "\n\n".join(lines)
        )
    )


@ASTRA_TELEGRAM_ROUTER.message(
    F.text == "/clear"
)
async def astra_clear_command(message: Message):

    brain.clear_history(
        message.from_user.id
    )

    await message.answer(
        "История диалога очищена."
    )


# ============================================================
# END OF PART 7/8
# ============================================================

# ============================================================
# NEAI ASTRA 7.9 ULTRA MAX
# PART 8/8 — SYSTEM STARTUP
# SHUTDOWN + ERROR HANDLING
# ============================================================


class AstraRuntime:

    def __init__(self):

        self.started = False
        self.shutting_down = False

    async def initialize(self):

        logging.info("Starting NEAI ASTRA 7.9")

        Config.validate()

        await astra_initialize_databases()

        await MODEL_ROUTER.initialize()

        await ASTRA_SOURCES.initialize()

        await astra_initialize_evolution()

        self.started = True

        logging.info(
            "NEAI ASTRA initialization completed"
        )

    async def shutdown(self):

        if self.shutting_down:
            return

        self.shutting_down = True

        logging.info(
            "NEAI ASTRA shutdown started"
        )

        try:

            await astra_close_evolution()

        except Exception:

            logging.exception(
                "Evolution shutdown error"
            )

        try:

            await ASTRA_SOURCES.close()

        except Exception:

            logging.exception(
                "Scientific sources shutdown error"
            )

        try:

            await MODEL_ROUTER.close()

        except Exception:

            logging.exception(
                "Model router shutdown error"
            )

        self.started = False

        logging.info(
            "NEAI ASTRA shutdown completed"
        )


ASTRA_RUNTIME = AstraRuntime()


# ============================================================
# HEALTH INFORMATION
# ============================================================


async def astra_runtime_status():

    knowledge = await ASTRA_KNOWLEDGE_HUB.statistics()

    sources = await DATABASES[
        "evidence"
    ].count("sources")

    return {

        "started": ASTRA_RUNTIME.started,

        "model": astra_model_status(),

        "knowledge": knowledge,

        "sources": sources,

        "agents": ASTRA_AGENT_TEAM.statistics(),

        "evolution": ASTRA_EVOLUTION.statistics()
    }


# ============================================================
# TELEGRAM ERROR HANDLER
# ============================================================


@ASTRA_TELEGRAM_ROUTER.errors()
async def astra_global_error_handler(event):

    logging.exception(
        "Unhandled Telegram update error",
        exc_info=event.exception
    )

    return True


# ============================================================
# MAIN ENTRY POINT
# ============================================================


async def astra_main():

    bot = None

    try:

        await ASTRA_RUNTIME.initialize()

        bot = Bot(
            token=Config.BOT_TOKEN,
            default=DefaultBotProperties(
                parse_mode=ParseMode.HTML
            )
        )

        logging.info(
            "Telegram bot is starting"
        )

        await ASTRA_TELEGRAM_DP.start_polling(
            bot,
            allowed_updates=ASTRA_TELEGRAM_DP.resolve_used_update_types()
        )

    except KeyboardInterrupt:

        logging.info(
            "Keyboard interrupt received"
        )

    except Exception:

        logging.exception(
            "Fatal ASTRA runtime error"
        )

        raise

    finally:

        if bot is not None:

            try:

                await bot.session.close()

            except Exception:

                logging.exception(
                    "Telegram session close error"
                )

        await ASTRA_RUNTIME.shutdown()


# ============================================================
# APPLICATION START
# ============================================================


if __name__ == "__main__":

    try:

        asyncio.run(
            astra_main()
        )

    except KeyboardInterrupt:

        print(
            "NEAI ASTRA stopped."
        )

    except Exception as error:

        logging.exception(
            "NEAI ASTRA failed to start"
        )

        print(
            f"Startup error: {error}"
        )


# ============================================================
# END OF NEAI ASTRA 7.9
# ============================================================
