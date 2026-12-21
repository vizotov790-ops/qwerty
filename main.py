
# ============================================================
# NeAI ASTRA 7.8 INFINITY OMEGA ULTRA MAX
# PART 1/10 — ASTRA OMEGA INTELLIGENCE CORE
# ============================================================

import re as astra78_re
import uuid as astra78_uuid
from datetime import datetime, timezone


class Astra78OmegaCore:

    VERSION = "7.8"
    NAME = "ASTRA OMEGA INTELLIGENCE CORE"

    TASK_TYPES = {
        "research": [
            "исследуй", "исследование", "найди информацию",
            "изучи", "источники", "research", "investigate"
        ],
        "analysis": [
            "проанализируй", "анализ", "сравни",
            "оцени", "compare", "analyze", "evaluate"
        ],
        "programming": [
            "python", "код", "программа", "программирование",
            "ошибка", "исправь код", "debug", "programming"
        ],
        "osint": [
            "osint", "открытые источники", "публичные сведения",
            "публичная информация"
        ],
        "education": [
            "объясни", "расскажи", "научи",
            "как работает", "обучение", "explain", "teach"
        ],
        "creative": [
            "придумай", "сочини", "напиши историю",
            "создай идею", "creative", "write a story"
        ],
    }

    COMPLEXITY_TERMS = [
        "подробно", "максимально", "глубоко",
        "доказательства", "проверь", "противоречия",
        "сравнение", "прогноз", "исследуй",
        "independent sources", "evidence",
        "deep analysis", "forecast"
    ]

    def __init__(self, max_history=200):
        self.max_history = max(1, int(max_history))
        self.task_history = []

    @staticmethod
    def normalize_query(query):
        if not isinstance(query, str):
            raise TypeError("Запрос должен быть строкой")

        query = astra78_re.sub(r"\s+", " ", query).strip()

        if not query:
            raise ValueError("Пустой запрос")

        return query

    def detect_task_type(self, query):
        text = query.casefold()

        for term in self.TASK_TYPES["osint"]:
            if term in text:
                return "osint"

        for task_type, terms in self.TASK_TYPES.items():
            if task_type == "osint":
                continue

            if any(term in text for term in terms):
                return task_type

        return "general"

    def calculate_complexity(self, query):
        text = query.casefold()
        words = query.split()

        score = 1

        if len(words) >= 20:
            score += 1

        if len(words) >= 50:
            score += 1

        if any(term in text for term in self.COMPLEXITY_TERMS):
            score += 1

        if query.count("?") >= 2:
            score += 1

        if any(x in text for x in [
            "несколько этапов",
            "с разных сторон",
            "все возможные варианты",
            "multiple stages",
            "from different perspectives"
        ]):
            score += 1

        return min(score, 5)

    def choose_strategy(self, task_type, complexity):
        strategies = {
            "research": "ASTRA_DEEP_RESEARCH",
            "analysis": "ASTRA_MULTI_STAGE_ANALYSIS",
            "programming": "ASTRA_CODE_INTELLIGENCE",
            "osint": "ASTRA_PUBLIC_SOURCE_ANALYSIS",
            "education": "ASTRA_STEP_BY_STEP_LEARNING",
            "creative": "ASTRA_CREATIVE_ENGINE",
            "general": "ASTRA_GENERAL_INTELLIGENCE"
        }

        strategy = strategies.get(
            task_type,
            "ASTRA_GENERAL_INTELLIGENCE"
        )

        if complexity >= 4:
            return strategy + "_OMEGA_DEEP"

        return strategy

    def build_plan(self, task_type, complexity):
        steps = [
            "UNDERSTAND_USER_REQUEST",
            "IDENTIFY_OBJECTIVE",
            "DETERMINE_REQUIRED_INFORMATION"
        ]

        if task_type in ("research", "analysis", "osint"):
            steps.extend([
                "EXPAND_SEARCH_QUERY",
                "COLLECT_RELEVANT_SOURCES",
                "EXTRACT_INFORMATION",
                "GROUP_RELATED_CLAIMS",
                "CHECK_SOURCE_QUALITY",
                "IDENTIFY_CONTRADICTIONS"
            ])

        if task_type == "programming":
            steps.extend([
                "UNDERSTAND_CODE_REQUIREMENTS",
                "INSPECT_EXISTING_ARCHITECTURE",
                "IDENTIFY_POTENTIAL_ERRORS",
                "DESIGN_MINIMAL_CHANGES",
                "PREPARE_TESTS"
            ])

        if task_type == "education":
            steps.extend([
                "IDENTIFY_KNOWLEDGE_LEVEL",
                "STRUCTURE_EXPLANATION",
                "PREPARE_EXAMPLES"
            ])

        if task_type == "creative":
            steps.extend([
                "IDENTIFY_CREATIVE_GOAL",
                "GENERATE_ALTERNATIVES",
                "SELECT_BEST_APPROACH"
            ])

        if complexity >= 3:
            steps.extend([
                "GENERATE_ALTERNATIVE_HYPOTHESES",
                "COMPARE_POSSIBLE_SOLUTIONS",
                "CHECK_LOGICAL_CONSISTENCY"
            ])

        if complexity >= 4:
            steps.extend([
                "PERFORM_ADVERSARIAL_REVIEW",
                "IDENTIFY_INFORMATION_GAPS",
                "REASSESS_CONCLUSIONS"
            ])

        steps.extend([
            "ASSESS_UNCERTAINTY",
            "STRUCTURE_FINAL_RESPONSE",
            "PERFORM_ANSWER_QUALITY_CHECK"
        ])

        return steps

    def create_task(self, query):
        query = self.normalize_query(query)

        task_type = self.detect_task_type(query)
        complexity = self.calculate_complexity(query)
        strategy = self.choose_strategy(
            task_type,
            complexity
        )

        task = {
            "task_id": str(astra78_uuid.uuid4()),
            "version": self.VERSION,
            "query": query,
            "task_type": task_type,
            "complexity": complexity,
            "strategy": strategy,
            "steps": self.build_plan(
                task_type,
                complexity
            ),
            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "status": "PLANNED"
        }

        self.task_history.append(task)

        if len(self.task_history) > self.max_history:
            self.task_history = self.task_history[
                -self.max_history:
            ]

        return task

    @staticmethod
    def evaluate_answer(
        answer,
        evidence_count=0,
        unresolved_conflicts=0,
        limitations_disclosed=False
    ):
        if not isinstance(answer, str) or not answer.strip():
            return {
                "score": 0.0,
                "status": "EMPTY",
                "warnings": ["Ответ отсутствует"]
            }

        score = 0.4
        warnings = []

        if len(answer.strip()) >= 150:
            score += 0.15

        if evidence_count > 0:
            score += 0.2
        else:
            warnings.append(
                "Нет переданных подтверждающих материалов"
            )

        if unresolved_conflicts > 0:
            warnings.append(
                "Остались неразрешённые противоречия"
            )

        if limitations_disclosed:
            score += 0.1

        score = round(min(score, 1.0), 2)

        return {
            "score": score,
            "status": "REQUIRES_REVIEW"
            if warnings else "CHECKED",
            "warnings": warnings
        }

    def get_status(self):
        return {
            "version": self.VERSION,
            "module": self.NAME,
            "tasks_processed": len(self.task_history),
            "status": "READY"
        }


astra78_omega = Astra78OmegaCore()

# ============================================================
# END OF PART 1/10
# ============================================================


# ============================================================
# NeAI ASTRA 7.8 INFINITY OMEGA ULTRA MAX
# PART 2/10 — ASTRA CORE DATABASE 2.0
# ============================================================

import sqlite3 as astra78_sqlite3
import hashlib as astra78_hashlib
import json as astra78_json
import threading as astra78_threading


class Astra78CoreDatabase:

    VERSION = "2.0"
    DATABASE = "astra_core_v2.db"

    def __init__(self, database=None):
        self.database = database or self.DATABASE
        self.lock = astra78_threading.RLock()
        self._initialize()

    def _connect(self):
        conn = astra78_sqlite3.connect(
            self.database,
            timeout=30
        )
        conn.row_factory = astra78_sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    @staticmethod
    def _normalize(text):
        return " ".join(str(text or "").casefold().split())

    @classmethod
    def _make_hash(cls, category, content):
        raw = (
            cls._normalize(category)
            + "|"
            + cls._normalize(content)
        )
        return astra78_hashlib.sha256(
            raw.encode("utf-8")
        ).hexdigest()

    def _initialize(self):
        with self.lock:
            with self._connect() as conn:

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        external_id TEXT UNIQUE,
                        category TEXT NOT NULL,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        normalized_hash TEXT NOT NULL UNIQUE,
                        source_name TEXT,
                        source_url TEXT,
                        provenance TEXT,
                        confidence REAL DEFAULT 0.5,
                        verification_status TEXT DEFAULT 'unverified',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        last_verified_at TEXT,
                        stale INTEGER DEFAULT 0,
                        metadata TEXT DEFAULT '{}'
                    )
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge_versions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        knowledge_id INTEGER NOT NULL,
                        old_content TEXT,
                        new_content TEXT NOT NULL,
                        change_reason TEXT,
                        source_url TEXT,
                        changed_at TEXT NOT NULL,
                        FOREIGN KEY(knowledge_id)
                            REFERENCES knowledge(id)
                            ON DELETE CASCADE
                    )
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge_links (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source_id INTEGER NOT NULL,
                        target_id INTEGER NOT NULL,
                        relation TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        UNIQUE(source_id, target_id, relation),
                        FOREIGN KEY(source_id)
                            REFERENCES knowledge(id)
                            ON DELETE CASCADE,
                        FOREIGN KEY(target_id)
                            REFERENCES knowledge(id)
                            ON DELETE CASCADE
                    )
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_category
                    ON knowledge(category)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_hash
                    ON knowledge(normalized_hash)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_updated
                    ON knowledge(updated_at)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_status
                    ON knowledge(verification_status, stale)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_links
                    ON knowledge_links(source_id, target_id)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_versions
                    ON knowledge_versions(knowledge_id, changed_at)
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS database_metadata (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                """)

                conn.execute("""
                    INSERT OR REPLACE INTO database_metadata
                    (key, value)
                    VALUES ('schema_version', ?)
                """, (self.VERSION,))

                conn.commit()

    def add_knowledge(
        self,
        category,
        title,
        content,
        source_name=None,
        source_url=None,
        provenance=None,
        confidence=0.5,
        verification_status="unverified",
        metadata=None
    ):
        category = str(category or "general").strip()
        title = str(title or "").strip()
        content = str(content or "").strip()

        if not title or not content:
            raise ValueError(
                "Название и содержание обязательны"
            )

        confidence = max(
            0.0,
            min(float(confidence), 1.0)
        )

        allowed_statuses = {
            "unverified",
            "pending",
            "verified",
            "disputed",
            "rejected"
        }

        if verification_status not in allowed_statuses:
            verification_status = "unverified"

        now = datetime.now(timezone.utc).isoformat()

        content_hash = self._make_hash(
            category,
            content
        )

        metadata_json = astra78_json.dumps(
            metadata or {},
            ensure_ascii=False
        )

        with self.lock:
            with self._connect() as conn:

                existing = conn.execute("""
                    SELECT id FROM knowledge
                    WHERE normalized_hash = ?
                """, (content_hash,)).fetchone()

                if existing:
                    return {
                        "id": existing["id"],
                        "created": False,
                        "duplicate": True
                    }

                cursor = conn.execute("""
                    INSERT INTO knowledge (
                        category,
                        title,
                        content,
                        normalized_hash,
                        source_name,
                        source_url,
                        provenance,
                        confidence,
                        verification_status,
                        created_at,
                        updated_at,
                        metadata
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    category,
                    title,
                    content,
                    content_hash,
                    source_name,
                    source_url,
                    provenance,
                    confidence,
                    verification_status,
                    now,
                    now,
                    metadata_json
                ))

                knowledge_id = cursor.lastrowid

                conn.commit()

                return {
                    "id": knowledge_id,
                    "created": True,
                    "duplicate": False
                }

    def search_knowledge(
        self,
        query,
        category=None,
        limit=10,
        include_unverified=True
    ):
        terms = [
            word for word in self._normalize(query).split()
            if len(word) >= 2
        ]

        if not terms:
            return []

        limit = max(1, min(int(limit), 50))

        conditions = []
        params = []

        for term in terms:
            conditions.append("""
                (
                    lower(title) LIKE ?
                    OR lower(content) LIKE ?
                    OR lower(category) LIKE ?
                )
            """)

            pattern = "%" + term + "%"
            params.extend([pattern, pattern, pattern])

        sql = """
            SELECT *
            FROM knowledge
            WHERE
        """ + " AND ".join(conditions)

        if category:
            sql += " AND category = ?"
            params.append(category)

        if not include_unverified:
            sql += """
                AND verification_status = 'verified'
            """

        sql += """
            ORDER BY
                stale ASC,
                confidence DESC,
                updated_at DESC
            LIMIT ?
        """

        params.append(limit)

        with self.lock:
            with self._connect() as conn:
                rows = conn.execute(
                    sql,
                    params
                ).fetchall()

                return [
                    dict(row) for row in rows
                ]

    def update_knowledge(
        self,
        knowledge_id,
        new_content,
        reason,
        source_url=None,
        confidence=None
    ):
        new_content = str(new_content or "").strip()

        if not new_content:
            raise ValueError("Новое содержание пустое")

        now = datetime.now(timezone.utc).isoformat()

        with self.lock:
            with self._connect() as conn:

                row = conn.execute("""
                    SELECT * FROM knowledge
                    WHERE id = ?
                """, (int(knowledge_id),)).fetchone()

                if not row:
                    return False

                old_content = row["content"]

                if old_content == new_content:
                    return False

                new_hash = self._make_hash(
                    row["category"],
                    new_content
                )

                duplicate = conn.execute("""
                    SELECT id FROM knowledge
                    WHERE normalized_hash = ?
                    AND id != ?
                """, (
                    new_hash,
                    int(knowledge_id)
                )).fetchone()

                if duplicate:
                    return False

                conn.execute("""
                    INSERT INTO knowledge_versions (
                        knowledge_id,
                        old_content,
                        new_content,
                        change_reason,
                        source_url,
                        changed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    int(knowledge_id),
                    old_content,
                    new_content,
                    reason,
                    source_url,
                    now
                ))

                if confidence is None:
                    conn.execute("""
                        UPDATE knowledge
                        SET content = ?,
                            normalized_hash = ?,
                            updated_at = ?,
                            source_url = COALESCE(?, source_url),
                            stale = 0
                        WHERE id = ?
                    """, (
                        new_content,
                        new_hash,
                        now,
                        source_url,
                        int(knowledge_id)
                    ))
                else:
                    confidence = max(
                        0.0,
                        min(float(confidence), 1.0)
                    )

                    conn.execute("""
                        UPDATE knowledge
                        SET content = ?,
                            normalized_hash = ?,
                            updated_at = ?,
                            source_url = COALESCE(?, source_url),
                            confidence = ?,
                            stale = 0
                        WHERE id = ?
                    """, (
                        new_content,
                        new_hash,
                        now,
                        source_url,
                        confidence,
                        int(knowledge_id)
                    ))

                conn.commit()
                return True

    def link_knowledge(
        self,
        source_id,
        target_id,
        relation="related"
    ):
        if int(source_id) == int(target_id):
            return False

        with self.lock:
            with self._connect() as conn:
                cursor = conn.execute("""
                    INSERT OR IGNORE INTO knowledge_links (
                        source_id,
                        target_id,
                        relation,
                        created_at
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    int(source_id),
                    int(target_id),
                    str(relation),
                    datetime.now(timezone.utc).isoformat()
                ))

                conn.commit()
                return cursor.rowcount > 0

    def get_related(self, knowledge_id, limit=20):
        limit = max(1, min(int(limit), 100))

        with self.lock:
            with self._connect() as conn:
                rows = conn.execute("""
                    SELECT
                        k.*,
                        l.relation
                    FROM knowledge_links l
                    JOIN knowledge k
                    ON k.id = l.target_id
                    WHERE l.source_id = ?

                    UNION

                    SELECT
                        k.*,
                        l.relation
                    FROM knowledge_links l
                    JOIN knowledge k
                    ON k.id = l.source_id
                    WHERE l.target_id = ?

                    LIMIT ?
                """, (
                    int(knowledge_id),
                    int(knowledge_id),
                    limit
                )).fetchall()

                return [
                    dict(row) for row in rows
                ]

    def mark_stale(self, older_than_days=365):
        older_than_days = max(
            1,
            min(int(older_than_days), 36500)
        )

        with self.lock:
            with self._connect() as conn:
                cursor = conn.execute("""
                    UPDATE knowledge
                    SET stale = 1
                    WHERE updated_at < datetime(
                        'now',
                        ?
                    )
                    AND stale = 0
                """, (
                    "-" + str(older_than_days) + " days",
                ))

                conn.commit()
                return cursor.rowcount

    def get_status(self):
        with self.lock:
            with self._connect() as conn:

                total = conn.execute("""
                    SELECT COUNT(*) FROM knowledge
                """).fetchone()[0]

                verified = conn.execute("""
                    SELECT COUNT(*) FROM knowledge
                    WHERE verification_status = 'verified'
                """).fetchone()[0]

                stale = conn.execute("""
                    SELECT COUNT(*) FROM knowledge
                    WHERE stale = 1
                """).fetchone()[0]

                categories = conn.execute("""
                    SELECT COUNT(DISTINCT category)
                    FROM knowledge
                """).fetchone()[0]

                return {
                    "database": self.database,
                    "version": self.VERSION,
                    "total_knowledge": total,
                    "verified_knowledge": verified,
                    "stale_knowledge": stale,
                    "categories": categories,
                    "status": "READY"
                }

    def check_integrity(self):
        with self.lock:
            with self._connect() as conn:
                result = conn.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0]

                return {
                    "integrity": result,
                    "healthy": result == "ok"
                }


# Initialize ASTRA CORE DATABASE 2.0.
astra78_core_db = Astra78CoreDatabase()

# ============================================================
# END OF PART 2/10
# ============================================================


# ============================================================
# NeAI ASTRA 7.8 INFINITY OMEGA ULTRA MAX
# PART 2/10 — ASTRA CORE DATABASE 2.0
# ============================================================

import sqlite3 as astra78_sqlite3
import hashlib as astra78_hashlib
import json as astra78_json
import threading as astra78_threading


class Astra78CoreDatabase:

    VERSION = "2.0"
    DATABASE = "astra_core_v2.db"

    def __init__(self, database=None):
        self.database = database or self.DATABASE
        self.lock = astra78_threading.RLock()
        self._initialize()

    def _connect(self):
        conn = astra78_sqlite3.connect(
            self.database,
            timeout=30
        )
        conn.row_factory = astra78_sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    @staticmethod
    def _normalize(text):
        return " ".join(str(text or "").casefold().split())

    @classmethod
    def _make_hash(cls, category, content):
        raw = (
            cls._normalize(category)
            + "|"
            + cls._normalize(content)
        )
        return astra78_hashlib.sha256(
            raw.encode("utf-8")
        ).hexdigest()

    def _initialize(self):
        with self.lock:
            with self._connect() as conn:

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        external_id TEXT UNIQUE,
                        category TEXT NOT NULL,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        normalized_hash TEXT NOT NULL UNIQUE,
                        source_name TEXT,
                        source_url TEXT,
                        provenance TEXT,
                        confidence REAL DEFAULT 0.5,
                        verification_status TEXT DEFAULT 'unverified',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        last_verified_at TEXT,
                        stale INTEGER DEFAULT 0,
                        metadata TEXT DEFAULT '{}'
                    )
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge_versions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        knowledge_id INTEGER NOT NULL,
                        old_content TEXT,
                        new_content TEXT NOT NULL,
                        change_reason TEXT,
                        source_url TEXT,
                        changed_at TEXT NOT NULL,
                        FOREIGN KEY(knowledge_id)
                            REFERENCES knowledge(id)
                            ON DELETE CASCADE
                    )
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge_links (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source_id INTEGER NOT NULL,
                        target_id INTEGER NOT NULL,
                        relation TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        UNIQUE(source_id, target_id, relation),
                        FOREIGN KEY(source_id)
                            REFERENCES knowledge(id)
                            ON DELETE CASCADE,
                        FOREIGN KEY(target_id)
                            REFERENCES knowledge(id)
                            ON DELETE CASCADE
                    )
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_category
                    ON knowledge(category)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_hash
                    ON knowledge(normalized_hash)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_updated
                    ON knowledge(updated_at)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_status
                    ON knowledge(verification_status, stale)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_links
                    ON knowledge_links(source_id, target_id)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_versions
                    ON knowledge_versions(knowledge_id, changed_at)
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS database_metadata (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                """)

                conn.execute("""
                    INSERT OR REPLACE INTO database_metadata
                    (key, value)
                    VALUES ('schema_version', ?)
                """, (self.VERSION,))

                conn.commit()

    def add_knowledge(
        self,
        category,
        title,
        content,
        source_name=None,
        source_url=None,
        provenance=None,
        confidence=0.5,
        verification_status="unverified",
        metadata=None
    ):
        category = str(category or "general").strip()
        title = str(title or "").strip()
        content = str(content or "").strip()

        if not title or not content:
            raise ValueError(
                "Название и содержание обязательны"
            )

        confidence = max(
            0.0,
            min(float(confidence), 1.0)
        )

        allowed_statuses = {
            "unverified",
            "pending",
            "verified",
            "disputed",
            "rejected"
        }

        if verification_status not in allowed_statuses:
            verification_status = "unverified"

        now = datetime.now(timezone.utc).isoformat()

        content_hash = self._make_hash(
            category,
            content
        )

        metadata_json = astra78_json.dumps(
            metadata or {},
            ensure_ascii=False
        )

        with self.lock:
            with self._connect() as conn:

                existing = conn.execute("""
                    SELECT id FROM knowledge
                    WHERE normalized_hash = ?
                """, (content_hash,)).fetchone()

                if existing:
                    return {
                        "id": existing["id"],
                        "created": False,
                        "duplicate": True
                    }

                cursor = conn.execute("""
                    INSERT INTO knowledge (
                        category,
                        title,
                        content,
                        normalized_hash,
                        source_name,
                        source_url,
                        provenance,
                        confidence,
                        verification_status,
                        created_at,
                        updated_at,
                        metadata
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    category,
                    title,
                    content,
                    content_hash,
                    source_name,
                    source_url,
                    provenance,
                    confidence,
                    verification_status,
                    now,
                    now,
                    metadata_json
                ))

                knowledge_id = cursor.lastrowid

                conn.commit()

                return {
                    "id": knowledge_id,
                    "created": True,
                    "duplicate": False
                }

    def search_knowledge(
        self,
        query,
        category=None,
        limit=10,
        include_unverified=True
    ):
        terms = [
            word for word in self._normalize(query).split()
            if len(word) >= 2
        ]

        if not terms:
            return []

        limit = max(1, min(int(limit), 50))

        conditions = []
        params = []

        for term in terms:
            conditions.append("""
                (
                    lower(title) LIKE ?
                    OR lower(content) LIKE ?
                    OR lower(category) LIKE ?
                )
            """)

            pattern = "%" + term + "%"
            params.extend([pattern, pattern, pattern])

        sql = """
            SELECT *
            FROM knowledge
            WHERE
        """ + " AND ".join(conditions)

        if category:
            sql += " AND category = ?"
            params.append(category)

        if not include_unverified:
            sql += """
                AND verification_status = 'verified'
            """

        sql += """
            ORDER BY
                stale ASC,
                confidence DESC,
                updated_at DESC
            LIMIT ?
        """

        params.append(limit)

        with self.lock:
            with self._connect() as conn:
                rows = conn.execute(
                    sql,
                    params
                ).fetchall()

                return [
                    dict(row) for row in rows
                ]

    def update_knowledge(
        self,
        knowledge_id,
        new_content,
        reason,
        source_url=None,
        confidence=None
    ):
        new_content = str(new_content or "").strip()

        if not new_content:
            raise ValueError("Новое содержание пустое")

        now = datetime.now(timezone.utc).isoformat()

        with self.lock:
            with self._connect() as conn:

                row = conn.execute("""
                    SELECT * FROM knowledge
                    WHERE id = ?
                """, (int(knowledge_id),)).fetchone()

                if not row:
                    return False

                old_content = row["content"]

                if old_content == new_content:
                    return False

                new_hash = self._make_hash(
                    row["category"],
                    new_content
                )

                duplicate = conn.execute("""
                    SELECT id FROM knowledge
                    WHERE normalized_hash = ?
                    AND id != ?
                """, (
                    new_hash,
                    int(knowledge_id)
                )).fetchone()

                if duplicate:
                    return False

                conn.execute("""
                    INSERT INTO knowledge_versions (
                        knowledge_id,
                        old_content,
                        new_content,
                        change_reason,
                        source_url,
                        changed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    int(knowledge_id),
                    old_content,
                    new_content,
                    reason,
                    source_url,
                    now
                ))

                if confidence is None:
                    conn.execute("""
                        UPDATE knowledge
                        SET content = ?,
                            normalized_hash = ?,
                            updated_at = ?,
                            source_url = COALESCE(?, source_url),
                            stale = 0
                        WHERE id = ?
                    """, (
                        new_content,
                        new_hash,
                        now,
                        source_url,
                        int(knowledge_id)
                    ))
                else:
                    confidence = max(
                        0.0,
                        min(float(confidence), 1.0)
                    )

                    conn.execute("""
                        UPDATE knowledge
                        SET content = ?,
                            normalized_hash = ?,
                            updated_at = ?,
                            source_url = COALESCE(?, source_url),
                            confidence = ?,
                            stale = 0
                        WHERE id = ?
                    """, (
                        new_content,
                        new_hash,
                        now,
                        source_url,
                        confidence,
                        int(knowledge_id)
                    ))

                conn.commit()
                return True

    def link_knowledge(
        self,
        source_id,
        target_id,
        relation="related"
    ):
        if int(source_id) == int(target_id):
            return False

        with self.lock:
            with self._connect() as conn:
                cursor = conn.execute("""
                    INSERT OR IGNORE INTO knowledge_links (
                        source_id,
                        target_id,
                        relation,
                        created_at
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    int(source_id),
                    int(target_id),
                    str(relation),
                    datetime.now(timezone.utc).isoformat()
                ))

                conn.commit()
                return cursor.rowcount > 0

    def get_related(self, knowledge_id, limit=20):
        limit = max(1, min(int(limit), 100))

        with self.lock:
            with self._connect() as conn:
                rows = conn.execute("""
                    SELECT
                        k.*,
                        l.relation
                    FROM knowledge_links l
                    JOIN knowledge k
                    ON k.id = l.target_id
                    WHERE l.source_id = ?

                    UNION

                    SELECT
                        k.*,
                        l.relation
                    FROM knowledge_links l
                    JOIN knowledge k
                    ON k.id = l.source_id
                    WHERE l.target_id = ?

                    LIMIT ?
                """, (
                    int(knowledge_id),
                    int(knowledge_id),
                    limit
                )).fetchall()

                return [
                    dict(row) for row in rows
                ]

    def mark_stale(self, older_than_days=365):
        older_than_days = max(
            1,
            min(int(older_than_days), 36500)
        )

        with self.lock:
            with self._connect() as conn:
                cursor = conn.execute("""
                    UPDATE knowledge
                    SET stale = 1
                    WHERE updated_at < datetime(
                        'now',
                        ?
                    )
                    AND stale = 0
                """, (
                    "-" + str(older_than_days) + " days",
                ))

                conn.commit()
                return cursor.rowcount

    def get_status(self):
        with self.lock:
            with self._connect() as conn:

                total = conn.execute("""
                    SELECT COUNT(*) FROM knowledge
                """).fetchone()[0]

                verified = conn.execute("""
                    SELECT COUNT(*) FROM knowledge
                    WHERE verification_status = 'verified'
                """).fetchone()[0]

                stale = conn.execute("""
                    SELECT COUNT(*) FROM knowledge
                    WHERE stale = 1
                """).fetchone()[0]

                categories = conn.execute("""
                    SELECT COUNT(DISTINCT category)
                    FROM knowledge
                """).fetchone()[0]

                return {
                    "database": self.database,
                    "version": self.VERSION,
                    "total_knowledge": total,
                    "verified_knowledge": verified,
                    "stale_knowledge": stale,
                    "categories": categories,
                    "status": "READY"
                }

    def check_integrity(self):
        with self.lock:
            with self._connect() as conn:
                result = conn.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0]

                return {
                    "integrity": result,
                    "healthy": result == "ok"
                }


# Initialize ASTRA CORE DATABASE 2.0.
astra78_core_db = Astra78CoreDatabase()

# ============================================================
# END OF PART 2/10
# ============================================================


# ============================================================
# NeAI ASTRA 7.8 INFINITY OMEGA ULTRA MAX
# PART 2/10 — ASTRA CORE DATABASE 2.0
# ============================================================

import sqlite3 as astra78_sqlite3
import hashlib as astra78_hashlib
import json as astra78_json
import threading as astra78_threading


class Astra78CoreDatabase:

    VERSION = "2.0"
    DATABASE = "astra_core_v2.db"

    def __init__(self, database=None):
        self.database = database or self.DATABASE
        self.lock = astra78_threading.RLock()
        self._initialize()

    def _connect(self):
        conn = astra78_sqlite3.connect(
            self.database,
            timeout=30
        )
        conn.row_factory = astra78_sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    @staticmethod
    def _normalize(text):
        return " ".join(str(text or "").casefold().split())

    @classmethod
    def _make_hash(cls, category, content):
        raw = (
            cls._normalize(category)
            + "|"
            + cls._normalize(content)
        )
        return astra78_hashlib.sha256(
            raw.encode("utf-8")
        ).hexdigest()

    def _initialize(self):
        with self.lock:
            with self._connect() as conn:

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        external_id TEXT UNIQUE,
                        category TEXT NOT NULL,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        normalized_hash TEXT NOT NULL UNIQUE,
                        source_name TEXT,
                        source_url TEXT,
                        provenance TEXT,
                        confidence REAL DEFAULT 0.5,
                        verification_status TEXT DEFAULT 'unverified',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        last_verified_at TEXT,
                        stale INTEGER DEFAULT 0,
                        metadata TEXT DEFAULT '{}'
                    )
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge_versions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        knowledge_id INTEGER NOT NULL,
                        old_content TEXT,
                        new_content TEXT NOT NULL,
                        change_reason TEXT,
                        source_url TEXT,
                        changed_at TEXT NOT NULL,
                        FOREIGN KEY(knowledge_id)
                            REFERENCES knowledge(id)
                            ON DELETE CASCADE
                    )
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS knowledge_links (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source_id INTEGER NOT NULL,
                        target_id INTEGER NOT NULL,
                        relation TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        UNIQUE(source_id, target_id, relation),
                        FOREIGN KEY(source_id)
                            REFERENCES knowledge(id)
                            ON DELETE CASCADE,
                        FOREIGN KEY(target_id)
                            REFERENCES knowledge(id)
                            ON DELETE CASCADE
                    )
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_category
                    ON knowledge(category)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_hash
                    ON knowledge(normalized_hash)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_updated
                    ON knowledge(updated_at)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_status
                    ON knowledge(verification_status, stale)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_links
                    ON knowledge_links(source_id, target_id)
                """)

                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_core_versions
                    ON knowledge_versions(knowledge_id, changed_at)
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS database_metadata (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                """)

                conn.execute("""
                    INSERT OR REPLACE INTO database_metadata
                    (key, value)
                    VALUES ('schema_version', ?)
                """, (self.VERSION,))

                conn.commit()

    def add_knowledge(
        self,
        category,
        title,
        content,
        source_name=None,
        source_url=None,
        provenance=None,
        confidence=0.5,
        verification_status="unverified",
        metadata=None
    ):
        category = str(category or "general").strip()
        title = str(title or "").strip()
        content = str(content or "").strip()

        if not title or not content:
            raise ValueError(
                "Название и содержание обязательны"
            )

        confidence = max(
            0.0,
            min(float(confidence), 1.0)
        )

        allowed_statuses = {
            "unverified",
            "pending",
            "verified",
            "disputed",
            "rejected"
        }

        if verification_status not in allowed_statuses:
            verification_status = "unverified"

        now = datetime.now(timezone.utc).isoformat()

        content_hash = self._make_hash(
            category,
            content
        )

        metadata_json = astra78_json.dumps(
            metadata or {},
            ensure_ascii=False
        )

        with self.lock:
            with self._connect() as conn:

                existing = conn.execute("""
                    SELECT id FROM knowledge
                    WHERE normalized_hash = ?
                """, (content_hash,)).fetchone()

                if existing:
                    return {
                        "id": existing["id"],
                        "created": False,
                        "duplicate": True
                    }

                cursor = conn.execute("""
                    INSERT INTO knowledge (
                        category,
                        title,
                        content,
                        normalized_hash,
                        source_name,
                        source_url,
                        provenance,
                        confidence,
                        verification_status,
                        created_at,
                        updated_at,
                        metadata
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    category,
                    title,
                    content,
                    content_hash,
                    source_name,
                    source_url,
                    provenance,
                    confidence,
                    verification_status,
                    now,
                    now,
                    metadata_json
                ))

                knowledge_id = cursor.lastrowid

                conn.commit()

                return {
                    "id": knowledge_id,
                    "created": True,
                    "duplicate": False
                }

    def search_knowledge(
        self,
        query,
        category=None,
        limit=10,
        include_unverified=True
    ):
        terms = [
            word for word in self._normalize(query).split()
            if len(word) >= 2
        ]

        if not terms:
            return []

        limit = max(1, min(int(limit), 50))

        conditions = []
        params = []

        for term in terms:
            conditions.append("""
                (
                    lower(title) LIKE ?
                    OR lower(content) LIKE ?
                    OR lower(category) LIKE ?
                )
            """)

            pattern = "%" + term + "%"
            params.extend([pattern, pattern, pattern])

        sql = """
            SELECT *
            FROM knowledge
            WHERE
        """ + " AND ".join(conditions)

        if category:
            sql += " AND category = ?"
            params.append(category)

        if not include_unverified:
            sql += """
                AND verification_status = 'verified'
            """

        sql += """
            ORDER BY
                stale ASC,
                confidence DESC,
                updated_at DESC
            LIMIT ?
        """

        params.append(limit)

        with self.lock:
            with self._connect() as conn:
                rows = conn.execute(
                    sql,
                    params
                ).fetchall()

                return [
                    dict(row) for row in rows
                ]

    def update_knowledge(
        self,
        knowledge_id,
        new_content,
        reason,
        source_url=None,
        confidence=None
    ):
        new_content = str(new_content or "").strip()

        if not new_content:
            raise ValueError("Новое содержание пустое")

        now = datetime.now(timezone.utc).isoformat()

        with self.lock:
            with self._connect() as conn:

                row = conn.execute("""
                    SELECT * FROM knowledge
                    WHERE id = ?
                """, (int(knowledge_id),)).fetchone()

                if not row:
                    return False

                old_content = row["content"]

                if old_content == new_content:
                    return False

                new_hash = self._make_hash(
                    row["category"],
                    new_content
                )

                duplicate = conn.execute("""
                    SELECT id FROM knowledge
                    WHERE normalized_hash = ?
                    AND id != ?
                """, (
                    new_hash,
                    int(knowledge_id)
                )).fetchone()

                if duplicate:
                    return False

                conn.execute("""
                    INSERT INTO knowledge_versions (
                        knowledge_id,
                        old_content,
                        new_content,
                        change_reason,
                        source_url,
                        changed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    int(knowledge_id),
                    old_content,
                    new_content,
                    reason,
                    source_url,
                    now
                ))

                if confidence is None:
                    conn.execute("""
                        UPDATE knowledge
                        SET content = ?,
                            normalized_hash = ?,
                            updated_at = ?,
                            source_url = COALESCE(?, source_url),
                            stale = 0
                        WHERE id = ?
                    """, (
                        new_content,
                        new_hash,
                        now,
                        source_url,
                        int(knowledge_id)
                    ))
                else:
                    confidence = max(
                        0.0,
                        min(float(confidence), 1.0)
                    )

                    conn.execute("""
                        UPDATE knowledge
                        SET content = ?,
                            normalized_hash = ?,
                            updated_at = ?,
                            source_url = COALESCE(?, source_url),
                            confidence = ?,
                            stale = 0
                        WHERE id = ?
                    """, (
                        new_content,
                        new_hash,
                        now,
                        source_url,
                        confidence,
                        int(knowledge_id)
                    ))

                conn.commit()
                return True

    def link_knowledge(
        self,
        source_id,
        target_id,
        relation="related"
    ):
        if int(source_id) == int(target_id):
            return False

        with self.lock:
            with self._connect() as conn:
                cursor = conn.execute("""
                    INSERT OR IGNORE INTO knowledge_links (
                        source_id,
                        target_id,
                        relation,
                        created_at
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    int(source_id),
                    int(target_id),
                    str(relation),
                    datetime.now(timezone.utc).isoformat()
                ))

                conn.commit()
                return cursor.rowcount > 0

    def get_related(self, knowledge_id, limit=20):
        limit = max(1, min(int(limit), 100))

        with self.lock:
            with self._connect() as conn:
                rows = conn.execute("""
                    SELECT
                        k.*,
                        l.relation
                    FROM knowledge_links l
                    JOIN knowledge k
                    ON k.id = l.target_id
                    WHERE l.source_id = ?

                    UNION

                    SELECT
                        k.*,
                        l.relation
                    FROM knowledge_links l
                    JOIN knowledge k
                    ON k.id = l.source_id
                    WHERE l.target_id = ?

                    LIMIT ?
                """, (
                    int(knowledge_id),
                    int(knowledge_id),
                    limit
                )).fetchall()

                return [
                    dict(row) for row in rows
                ]

    def mark_stale(self, older_than_days=365):
        older_than_days = max(
            1,
            min(int(older_than_days), 36500)
        )

        with self.lock:
            with self._connect() as conn:
                cursor = conn.execute("""
                    UPDATE knowledge
                    SET stale = 1
                    WHERE updated_at < datetime(
                        'now',
                        ?
                    )
                    AND stale = 0
                """, (
                    "-" + str(older_than_days) + " days",
                ))

                conn.commit()
                return cursor.rowcount

    def get_status(self):
        with self.lock:
            with self._connect() as conn:

                total = conn.execute("""
                    SELECT COUNT(*) FROM knowledge
                """).fetchone()[0]

                verified = conn.execute("""
                    SELECT COUNT(*) FROM knowledge
                    WHERE verification_status = 'verified'
                """).fetchone()[0]

                stale = conn.execute("""
                    SELECT COUNT(*) FROM knowledge
                    WHERE stale = 1
                """).fetchone()[0]

                categories = conn.execute("""
                    SELECT COUNT(DISTINCT category)
                    FROM knowledge
                """).fetchone()[0]

                return {
                    "database": self.database,
                    "version": self.VERSION,
                    "total_knowledge": total,
                    "verified_knowledge": verified,
                    "stale_knowledge": stale,
                    "categories": categories,
                    "status": "READY"
                }

    def check_integrity(self):
        with self.lock:
            with self._connect() as conn:
                result = conn.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0]

                return {
                    "integrity": result,
                    "healthy": result == "ok"
                }


# Initialize ASTRA CORE DATABASE 2.0.
astra78_core_db = Astra78CoreDatabase()

# ============================================================
# END OF PART 2/10
# ============================================================


# ============================================================
# NeAI ASTRA 7.8 INFINITY OMEGA ULTRA MAX
# PART 5/10 — ASTRA TRIPLE DATABASE ENGINE
# ============================================================

import os as astra78_os
import shutil as astra78_shutil


class Astra78TripleDatabaseEngine:

    VERSION = "1.0"

    def __init__(self, core, evidence, genesis):
        self.core = core
        self.evidence = evidence
        self.genesis = genesis
        self.lock = astra78_threading.RLock()

    def get_all_status(self):
        results = {}

        for name, database in (
            ("CORE", self.core),
            ("EVIDENCE", self.evidence),
            ("GENESIS", self.genesis)
        ):
            try:
                results[name] = database.get_status()
            except Exception as error:
                results[name] = {
                    "status": "ERROR",
                    "error": str(error)
                }

        return results

    def search_all(self, query, limit=10):
        """
        Searches the three databases.
        Each database retains its own record structure.
        """

        results = {
            "core": [],
            "evidence": [],
            "genesis": []
        }

        try:
            results["core"] = self.core.search_knowledge(
                query,
                limit=limit
            )
        except Exception:
            pass

        try:
            results["evidence"] = (
                self._search_evidence(query, limit)
            )
        except Exception:
            pass

        try:
            results["genesis"] = self.genesis.search(
                query,
                limit=limit
            )
        except Exception:
            pass

        return results

    def _search_evidence(self, query, limit):
        keywords = Astra78GenesisDatabase._extract_keywords(
            query,
            ""
        )

        if not keywords:
            return []

        limit = max(1, min(int(limit), 50))

        conditions = []
        params = []

        for word in keywords:
            conditions.append(
                "(claim_text LIKE ?)"
            )
            params.append("%" + word + "%")

        sql = """
            SELECT *
            FROM claims
            WHERE
        """ + " OR ".join(conditions) + """
            ORDER BY updated_at DESC
            LIMIT ?
        """

        params.append(limit)

        with self.evidence._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(row) for row in rows]

    def find_exact_duplicates(self):
        """
        Finds exact normalized content duplicates
        across CORE and GENESIS.
        """

        duplicates = []

        try:
            with self.core._connect() as core_conn:
                core_rows = core_conn.execute("""
                    SELECT id, content
                    FROM knowledge
                """).fetchall()

            with self.genesis._connect() as genesis_conn:
                genesis_rows = genesis_conn.execute("""
                    SELECT id, category, content
                    FROM genesis_knowledge
                """).fetchall()

            core_hashes = {}

            for row in core_rows:
                digest = Astra78GenesisDatabase._hash(
                    "general",
                    row["content"]
                )
                core_hashes[digest] = row["id"]

            for row in genesis_rows:
                digest = Astra78GenesisDatabase._hash(
                    "general",
                    row["content"]
                )

                if digest in core_hashes:
                    duplicates.append({
                        "core_id": core_hashes[digest],
                        "genesis_id": row["id"],
                        "type": "exact_content_match"
                    })

        except Exception as error:
            return {
                "success": False,
                "error": str(error),
                "duplicates": duplicates
            }

        return {
            "success": True,
            "count": len(duplicates),
            "duplicates": duplicates
        }

    def check_all_integrity(self):
        results = {}

        for name, database in (
            ("CORE", self.core),
            ("EVIDENCE", self.evidence),
            ("GENESIS", self.genesis)
        ):
            try:
                results[name] = database.check_integrity()
            except Exception as error:
                results[name] = {
                    "healthy": False,
                    "error": str(error)
                }

        healthy = all(
            item.get("healthy", False)
            for item in results.values()
        )

        return {
            "healthy": healthy,
            "databases": results
        }

    def backup_all(self, backup_directory="astra_backups"):
        """
        Creates consistent SQLite backups using SQLite backup API.
        """

        astra78_os.makedirs(
            backup_directory,
            exist_ok=True
        )

        databases = {
            "core": self.core,
            "evidence": self.evidence,
            "genesis": self.genesis
        }

        backups = {}

        with self.lock:
            for name, database in databases.items():

                source_path = database.database

                if not astra78_os.path.exists(source_path):
                    backups[name] = {
                        "success": False,
                        "error": "Database file not found"
                    }
                    continue

                timestamp = datetime.now(
                    timezone.utc
                ).strftime("%Y%m%d_%H%M%S")

                destination = astra78_os.path.join(
                    backup_directory,
                    name + "_" + timestamp + ".db"
                )

                try:
                    source = astra78_sqlite3.connect(
                        source_path,
                        timeout=30
                    )

                    target = astra78_sqlite3.connect(
                        destination
                    )

                    try:
                        source.backup(target)
                        target.commit()
                    finally:
                        target.close()
                        source.close()

                    backups[name] = {
                        "success": True,
                        "path": destination
                    }

                except Exception as error:
                    backups[name] = {
                        "success": False,
                        "error": str(error)
                    }

        return {
            "success": all(
                item.get("success", False)
                for item in backups.values()
            ),
            "backups": backups
        }

    def get_global_report(self):
        status = self.get_all_status()
        integrity = self.check_all_integrity()
        duplicates = self.find_exact_duplicates()

        return {
            "engine": "ASTRA TRIPLE DATABASE ENGINE",
            "version": self.VERSION,
            "databases": status,
            "integrity": integrity,
            "duplicates": duplicates,
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat()
        }

# ============================================================
# MISSING PART 3/10 — ASTRA EVIDENCE DATABASE
# ============================================================

class Astra78EvidenceDatabase:

    VERSION = "1.0"
    DATABASE = "astra_evidence_v1.db"

    def __init__(self, database=None):
        self.database = database or self.DATABASE
        self.lock = astra78_threading.RLock()
        self._initialize()

    def _connect(self):
        conn = astra78_sqlite3.connect(self.database, timeout=30)
        conn.row_factory = astra78_sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    def _initialize(self):
        with self.lock:
            with self._connect() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS claims (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        claim_text TEXT NOT NULL,
                        status TEXT DEFAULT 'unverified',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                """)
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS evidence (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        claim_id INTEGER NOT NULL,
                        source_name TEXT,
                        source_url TEXT,
                        source_type TEXT DEFAULT 'unknown',
                        published_at TEXT,
                        content TEXT,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY(claim_id) REFERENCES claims(id) ON DELETE CASCADE
                    )
                """)
                conn.commit()

    def add_claim(self, claim_text):
        now = datetime.now(timezone.utc).isoformat()
        with self.lock:
            with self._connect() as conn:
                cur = conn.execute(
                    "INSERT INTO claims (claim_text, status, created_at, updated_at) VALUES (?, 'unverified', ?, ?)",
                    (str(claim_text), now, now)
                )
                conn.commit()
                return {"id": cur.lastrowid, "created": True}

    def add_evidence(self, claim_id, source_name=None, source_url=None,
                     source_type="unknown", published_at=None, content=None):
        now = datetime.now(timezone.utc).isoformat()
        with self.lock:
            with self._connect() as conn:
                cur = conn.execute("""
                    INSERT INTO evidence
                    (claim_id, source_name, source_url, source_type, published_at, content, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (int(claim_id), source_name, source_url, source_type,
                      published_at, content, now))
                conn.commit()
                return {"id": cur.lastrowid, "created": True}

    def get_claim_report(self, claim_id):
        with self.lock:
            with self._connect() as conn:
                claim = conn.execute(
                    "SELECT * FROM claims WHERE id = ?", (int(claim_id),)
                ).fetchone()
                if not claim:
                    return None
                evidence = conn.execute(
                    "SELECT * FROM evidence WHERE claim_id = ?", (int(claim_id),)
                ).fetchall()
                return {
                    "claim": dict(claim),
                    "evidence": [dict(r) for r in evidence],
                    "conflicts": []
                }

    def check_integrity(self):
        with self.lock:
            with self._connect() as conn:
                result = conn.execute("PRAGMA integrity_check").fetchone()[0]
                return {"integrity": result, "healthy": result == "ok"}

    def get_status(self):
        with self.lock:
            with self._connect() as conn:
                claims = conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
                evidence = conn.execute("SELECT COUNT(*) FROM evidence").fetchone()[0]
                return {
                    "database": self.database,
                    "version": self.VERSION,
                    "claims": claims,
                    "evidence": evidence,
                    "status": "READY"
                }


# ============================================================
# MISSING PART 4/10 — ASTRA GENESIS DATABASE
# ============================================================

class Astra78GenesisDatabase:

    VERSION = "1.0"
    DATABASE = "astra_genesis_v1.db"

    def __init__(self, database=None):
        self.database = database or self.DATABASE
        self.lock = astra78_threading.RLock()
        self._initialize()

    def _connect(self):
        conn = astra78_sqlite3.connect(self.database, timeout=30)
        conn.row_factory = astra78_sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    def _initialize(self):
        with self.lock:
            with self._connect() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS genesis_knowledge (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        category TEXT,
                        title TEXT,
                        content TEXT,
                        source_name TEXT,
                        source_url TEXT,
                        source_type TEXT DEFAULT 'unknown',
                        provenance TEXT,
                        confidence REAL DEFAULT 0.0,
                        verification_status TEXT DEFAULT 'pending',
                        metadata TEXT DEFAULT '{}',
                        stale INTEGER DEFAULT 0,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                """)
                conn.commit()

    @staticmethod
    def _extract_keywords(query, extra=""):
        text = (str(query) + " " + str(extra)).casefold()
        return [w for w in astra78_re.findall(r"\w+", text) if len(w) >= 2]

    @classmethod
    def _hash(cls, category, content):
        raw = (str(category or "").casefold() + "|" + str(content or "").casefold()).strip()
        return astra78_hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def add_knowledge(self, category, title, content, source_name=None,
                      source_url=None, source_type="unknown", provenance=None,
                      confidence=0.0, verification_status="pending", metadata=None):
        now = datetime.now(timezone.utc).isoformat()
        meta = astra78_json.dumps(metadata or {}, ensure_ascii=False)
        with self.lock:
            with self._connect() as conn:
                existing = conn.execute(
                    "SELECT id FROM genesis_knowledge WHERE title = ? AND content = ?",
                    (title, content)
                ).fetchone()
                if existing:
                    return {"id": existing["id"], "created": False, "duplicate": True}
                cur = conn.execute("""
                    INSERT INTO genesis_knowledge
                    (category, title, content, source_name, source_url, source_type,
                     provenance, confidence, verification_status, metadata, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (category, title, content, source_name, source_url, source_type,
                      provenance, float(confidence), verification_status, meta, now, now))
                conn.commit()
                return {"id": cur.lastrowid, "created": True, "duplicate": False}

    def search(self, query, limit=20):
        keywords = self._extract_keywords(query)
        if not keywords:
            return []
        conditions = []
        params = []
        for w in keywords:
            conditions.append("(lower(title) LIKE ? OR lower(content) LIKE ?)")
            params.extend(["%" + w + "%", "%" + w + "%"])
        sql = "SELECT * FROM genesis_knowledge WHERE " + " OR ".join(conditions) + " LIMIT ?"
        params.append(int(limit))
        with self.lock:
            with self._connect() as conn:
                rows = conn.execute(sql, params).fetchall()
                return [dict(r) for r in rows]

    def mark_stale(self, older_than_days=365):
        with self.lock:
            with self._connect() as conn:
                cur = conn.execute(
                    "UPDATE genesis_knowledge SET stale = 1 WHERE stale = 0"
                )
                conn.commit()
                return cur.rowcount

    def check_integrity(self):
        with self.lock:
            with self._connect() as conn:
                result = conn.execute("PRAGMA integrity_check").fetchone()[0]
                return {"integrity": result, "healthy": result == "ok"}

    def get_status(self):
        with self.lock:
            with self._connect() as conn:
                total = conn.execute("SELECT COUNT(*) FROM genesis_knowledge").fetchone()[0]
                return {
                    "database": self.database,
                    "version": self.VERSION,
                    "total_knowledge": total,
                    "status": "READY"
                }


# ============================================================
# INITIALIZE MISSING DATABASES
# ============================================================

astra78_evidence_db = Astra78EvidenceDatabase()
astra78_genesis_db = Astra78GenesisDatabase()
# Initialize triple database engine.
astra78_triple_db = Astra78TripleDatabaseEngine(
    core=astra78_core_db,
    evidence=astra78_evidence_db,
    genesis=astra78_genesis_db
)

# ============================================================
# END OF PART 5/10
# ============================================================


# ============================================================
# NeAI ASTRA 7.8 INFINITY OMEGA ULTRA MAX
# PART 6/10 — ASTRA UNIFIED TRUTH ENGINE
# ============================================================

class Astra78UnifiedTruthEngine:

    VERSION = "1.0"

    SOURCE_TYPES = {
        "primary": 1.0,
        "official": 0.95,
        "academic": 0.90,
        "reputable": 0.80,
        "secondary": 0.65,
        "community": 0.45,
        "unknown": 0.25
    }

    def __init__(self, evidence_db, triple_db):
        self.evidence = evidence_db
        self.triple = triple_db
        self.lock = astra78_threading.RLock()

    @staticmethod
    def normalize_claim(text):
        text = str(text or "").casefold()
        text = astra78_re.sub(r"https?://\S+", " ", text)
        text = astra78_re.sub(r"[^\w\s]", " ", text)
        return " ".join(text.split())

    @staticmethod
    def clamp(value):
        return max(0.0, min(float(value), 1.0))

    def classify_source(self, source_type):
        return self.SOURCE_TYPES.get(
            str(source_type or "unknown").lower(),
            0.25
        )

    def evaluate_source(
        self,
        source_name=None,
        source_type="unknown",
        published_at=None,
        retrieved_at=None,
        independence_group=None
    ):
        reliability = self.classify_source(source_type)

        freshness = 0.75

        if published_at:
            try:
                published = datetime.fromisoformat(
                    published_at.replace("Z", "+00:00")
                )

                if published.tzinfo is None:
                    published = published.replace(
                        tzinfo=timezone.utc
                    )

                age_days = max(
                    0,
                    (datetime.now(timezone.utc) - published).days
                )

                freshness = max(
                    0.1,
                    1.0 - age_days / 3650
                )
            except Exception:
                freshness = 0.5

        return {
            "source_name": source_name,
            "source_type": source_type,
            "reliability": reliability,
            "freshness": round(freshness, 4),
            "independence_group": (
                independence_group
                or source_name
                or "unknown"
            )
        }

    def calculate_confidence(self, evidence_items):
        """
        Estimates support using source reliability,
        freshness and independent source groups.

        This is a heuristic score, not a probability of truth.
        """

        if not evidence_items:
            return {
                "score": 0.0,
                "level": "insufficient_evidence",
                "independent_sources": 0
            }

        groups = {}

        for item in evidence_items:
            source = self.evaluate_source(
                source_name=item.get("source_name"),
                source_type=item.get("source_type"),
                published_at=item.get("published_at"),
                independence_group=item.get(
                    "independence_group"
                )
            )

            group = source["independence_group"]

            weight = (
                source["reliability"] * 0.7
                + source["freshness"] * 0.3
            )

            groups[group] = max(
                groups.get(group, 0.0),
                weight
            )

        values = sorted(
            groups.values(),
            reverse=True
        )

        # Multiple independent sources increase support,
        # but repeated copies from one source do not.
        combined = 1.0

        for value in values:
            combined *= (1.0 - value)

        score = 1.0 - combined

        score = self.clamp(score)

        if len(values) < 2:
            score = min(score, 0.65)

        if score >= 0.85:
            level = "strong_support"
        elif score >= 0.65:
            level = "moderate_support"
        elif score >= 0.35:
            level = "limited_support"
        else:
            level = "weak_support"

        return {
            "score": round(score, 4),
            "level": level,
            "independent_sources": len(values)
        }

    def detect_conflicts(self, claims):
        """
        Detects explicit contradiction markers.
        Semantic contradiction detection requires
        an AI model and is handled by later integration.
        """

        conflict_pairs = []

        contradiction_words = {
            "not", "never", "false", "incorrect",
            "не", "никогда", "ложно", "неверно",
            "отсутствует", "невозможно"
        }

        normalized = [
            self.normalize_claim(claim)
            for claim in claims
        ]

        for i in range(len(normalized)):
            for j in range(i + 1, len(normalized)):

                words_a = set(normalized[i].split())
                words_b = set(normalized[j].split())

                common = words_a & words_b

                if not common:
                    continue

                opposite = (
                    bool(words_a & contradiction_words)
                    != bool(words_b & contradiction_words)
                )

                if opposite:
                    conflict_pairs.append({
                        "claim_a": claims[i],
                        "claim_b": claims[j],
                        "type": "possible_negation_conflict",
                        "requires_review": True
                    })

        return conflict_pairs

    def build_evidence_report(self, claim_id):
        report = self.evidence.get_claim_report(
            int(claim_id)
        )

        if not report:
            return {
                "success": False,
                "error": "Claim not found"
            }

        evidence_items = report.get(
            "evidence",
            []
        )

        confidence = self.calculate_confidence(
            evidence_items
        )

        return {
            "success": True,
            "claim": report.get("claim"),
            "evidence": evidence_items,
            "confidence": confidence,
            "conflicts": report.get(
                "conflicts",
                []
            )
        }

    def synthesize(
        self,
        question,
        claims,
        evidence_items
    ):
        """
        Builds a structured evidence-based result.
        It does not generate unsupported factual claims.
        """

        confidence = self.calculate_confidence(
            evidence_items
        )

        conflicts = self.detect_conflicts(
            claims
        )

        if not evidence_items:
            conclusion = (
                "Недостаточно проверяемых доказательств "
                "для уверенного вывода."
            )
        elif conflicts:
            conclusion = (
                "Обнаружены возможные противоречия. "
                "Требуется дополнительная проверка."
            )
        elif confidence["score"] >= 0.65:
            conclusion = (
                "Имеющиеся независимые источники "
                "поддерживают представленные утверждения."
            )
        else:
            conclusion = (
                "Поддержка утверждений ограничена. "
                "Необходимо больше независимых источников."
            )

        return {
            "engine": "ASTRA UNIFIED TRUTH ENGINE",
            "version": self.VERSION,
            "question": question,
            "claims": claims,
            "confidence": confidence,
            "conflicts": conflicts,
            "conclusion": conclusion,
            "limitations": [
                "Оценка достоверности является эвристической.",
                "Тип источника сам по себе не доказывает истинность.",
                "Возможные противоречия требуют проверки."
            ],
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat()
        }

    def verify_claim(
        self,
        claim_text,
        evidence_items
    ):
        claim_text = str(claim_text or "").strip()

        if not claim_text:
            raise ValueError("Claim cannot be empty")

        confidence = self.calculate_confidence(
            evidence_items
        )

        claims = [claim_text]

        for item in evidence_items:
            text = item.get("claim_text")

            if text:
                claims.append(text)

        conflicts = self.detect_conflicts(claims)

        if not evidence_items:
            status = "insufficient_information"
        elif conflicts:
            status = "needs_review"
        elif confidence["score"] >= 0.85:
            status = "strong_support"
        elif confidence["score"] >= 0.65:
            status = "supported"
        else:
            status = "weak_support"

        return {
            "claim": claim_text,
            "status": status,
            "confidence": confidence,
            "conflicts": conflicts,
            "evidence_count": len(evidence_items),
            "verified_as_truth": False
        }


# Initialize ASTRA UNIFIED TRUTH ENGINE.
astra78_truth_engine = Astra78UnifiedTruthEngine(
    evidence_db=astra78_evidence_db,
    triple_db=astra78_triple_db
)

# ============================================================
# END OF PART 6/10
# ============================================================


# ============================================================
# NeAI ASTRA 7.8 INFINITY OMEGA ULTRA MAX
# PART 7/10 — ASTRA META-INTELLIGENCE CORE
# ============================================================

class Astra78MetaIntelligenceCore:

    VERSION = "1.0"

    STRATEGIES = {
        "research": [
            "source_discovery",
            "evidence_collection",
            "cross_validation",
            "synthesis"
        ],
        "analysis": [
            "problem_decomposition",
            "hypothesis_generation",
            "multi_path_analysis",
            "self_check"
        ],
        "programming": [
            "requirements_analysis",
            "architecture_design",
            "implementation",
            "testing",
            "debugging"
        ],
        "osint": [
            "scope_definition",
            "public_source_discovery",
            "identity_disambiguation",
            "cross_validation",
            "reporting"
        ],
        "creative": [
            "idea_generation",
            "concept_selection",
            "development",
            "quality_review"
        ],
        "education": [
            "knowledge_assessment",
            "concept_explanation",
            "examples",
            "comprehension_check"
        ]
    }

    COMPLEXITY_MARKERS = {
        "deep", "advanced", "complex", "comprehensive",
        "глубокий", "сложный", "подробный",
        "исследование", "проанализируй",
        "сравни", "докажи", "разработай"
    }

    def __init__(self, omega_core, truth_engine):
        self.omega = omega_core
        self.truth = truth_engine
        self.lock = astra78_threading.RLock()
        self.task_history = []

    @staticmethod
    def normalize(text):
        return " ".join(
            str(text or "").casefold().split()
        )

    def classify_task(self, query):
        query = self.normalize(query)

        keywords = {
            "research": [
                "research", "источники",
                "исследование", "найди информацию",
                "изучи"
            ],
            "programming": [
                "python", "код", "программа",
                "debug", "ошибка", "разработай"
            ],
            "analysis": [
                "анализ", "сравни", "оцени",
                "почему", "причина", "вывод"
            ],
            "osint": [
                "osint", "открытые источники",
                "публичные данные"
            ],
            "creative": [
                "придумай", "создай идею",
                "сценарий", "дизайн"
            ],
            "education": [
                "объясни", "научи",
                "урок", "обучение"
            ]
        }

        scores = {
            task: sum(
                1 for word in words
                if word in query
            )
            for task, words in keywords.items()
        }

        selected = max(
            scores,
            key=scores.get
        )

        return (
            selected
            if scores[selected] > 0
            else "analysis"
        )

    def detect_complexity(self, query):
        query = self.normalize(query)

        words = query.split()

        score = min(
            10,
            len(words) // 12
            + sum(
                2 for marker in self.COMPLEXITY_MARKERS
                if marker in query
            )
        )

        if score >= 7:
            level = "very_high"
        elif score >= 4:
            level = "high"
        elif score >= 2:
            level = "medium"
        else:
            level = "low"

        return {
            "score": score,
            "level": level
        }

    def generate_hypotheses(self, query):
        """
        Creates structured hypotheses to investigate.
        These are not established facts.
        """

        return [
            {
                "id": str(astra78_uuid.uuid4()),
                "type": "direct_explanation",
                "hypothesis": (
                    "The most direct explanation "
                    "may account for the observed problem."
                ),
                "requires_testing": True
            },
            {
                "id": str(astra78_uuid.uuid4()),
                "type": "alternative_explanation",
                "hypothesis": (
                    "An alternative factor may explain "
                    "the same observations."
                ),
                "requires_testing": True
            },
            {
                "id": str(astra78_uuid.uuid4()),
                "type": "combined_explanation",
                "hypothesis": (
                    "Multiple interacting factors may "
                    "contribute to the result."
                ),
                "requires_testing": True
            }
        ]

    def build_causal_analysis(self, query):
        return {
            "question": query,
            "stages": [
                "Identify the observed result",
                "Identify possible contributing factors",
                "Separate correlation from causation",
                "Check alternative explanations",
                "Evaluate supporting evidence",
                "State limitations"
            ],
            "causality_confirmed": False
        }

    def build_multi_path_plan(self, query):
        task_type = self.classify_task(query)

        primary = self.STRATEGIES.get(
            task_type,
            self.STRATEGIES["analysis"]
        )

        return {
            "task_type": task_type,
            "primary_path": primary,
            "alternative_paths": [
                [
                    "independent_analysis",
                    "alternative_hypotheses",
                    "cross_check"
                ],
                [
                    "evidence_first",
                    "source_validation",
                    "independent_synthesis"
                ]
            ]
        }

    def create_reasoning_blueprint(self, query):
        complexity = self.detect_complexity(query)
        task_type = self.classify_task(query)

        plan = self.build_multi_path_plan(query)

        hypotheses = self.generate_hypotheses(
            query
        )

        causal = self.build_causal_analysis(
            query
        )

        return {
            "engine": "ASTRA META-INTELLIGENCE CORE",
            "version": self.VERSION,
            "task_type": task_type,
            "complexity": complexity,
            "plan": plan,
            "hypotheses": hypotheses,
            "causal_analysis": causal,
            "self_check": [
                "Check relevance",
                "Check factual support",
                "Check logical consistency",
                "Check missing information",
                "Check uncertainty",
                "Check answer completeness"
            ],
            "created_at": datetime.now(
                timezone.utc
            ).isoformat()
        }

    def evaluate_result(
        self,
        query,
        answer,
        evidence_items=None
    ):
        answer = str(answer or "").strip()

        if not answer:
            return {
                "score": 0.0,
                "quality": "empty",
                "issues": ["Empty answer"]
            }

        issues = []
        score = 1.0

        if len(answer) < 30:
            score -= 0.2
            issues.append("Answer may lack detail")

        if len(answer) > 20000:
            score -= 0.1
            issues.append("Answer may be excessively long")

        if not evidence_items:
            issues.append("Evidence not supplied")
            score -= 0.15

        if "не уверен" in answer.casefold():
            issues.append("Uncertainty explicitly stated")

        score = max(0.0, min(score, 1.0))

        if score >= 0.85:
            quality = "good"
        elif score >= 0.60:
            quality = "acceptable"
        else:
            quality = "needs_improvement"

        return {
            "score": round(score, 3),
            "quality": quality,
            "issues": issues,
            "evidence_count": len(
                evidence_items or []
            ),
            "note": (
                "Heuristic quality score, "
                "not a factual accuracy probability."
            )
        }

    def run_meta_analysis(
        self,
        query,
        answer=None,
        evidence_items=None
    ):
        blueprint = self.create_reasoning_blueprint(
            query
        )

        result_evaluation = None

        if answer is not None:
            result_evaluation = self.evaluate_result(
                query,
                answer,
                evidence_items
            )

        report = {
            "blueprint": blueprint,
            "evaluation": result_evaluation,
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat()
        }

        with self.lock:
            self.task_history.append(report)

            if len(self.task_history) > 100:
                self.task_history = self.task_history[-100:]

        return report

    def get_status(self):
        with self.lock:
            return {
                "engine": "ASTRA META-INTELLIGENCE CORE",
                "version": self.VERSION,
                "tasks_analyzed": len(self.task_history),
                "status": "READY"
            }


# Initialize ASTRA META-INTELLIGENCE CORE.
astra78_meta_core = Astra78MetaIntelligenceCore(
    omega_core=astra78_omega,
    truth_engine=astra78_truth_engine
)

# ============================================================
# END OF PART 7/10
# ============================================================


# ============================================================
# NeAI ASTRA 7.8 INFINITY OMEGA ULTRA MAX
# PART 8/10 — DEEP RESEARCH 2.0 + MULTI-AGENT COUNCIL
# ============================================================

import concurrent.futures as astra78_futures
import time as astra78_time


class Astra78DeepResearch:

    VERSION = "2.0"

    AGENTS = {
        "researcher": (
            "Find relevant information, facts and sources. "
            "Separate facts from assumptions."
        ),
        "analyst": (
            "Analyze the collected information, "
            "identify patterns and important details."
        ),
        "logic": (
            "Check logical consistency, reasoning "
            "and alternative explanations."
        ),
        "truth": (
            "Identify unsupported claims, conflicts, "
            "source weaknesses and uncertainty."
        ),
        "creative": (
            "Suggest useful alternative approaches "
            "and original ideas without inventing facts."
        ),
        "final_judge": (
            "Evaluate all previous analyses and prepare "
            "a balanced, complete final response."
        )
    }

    def __init__(
        self,
        triple_db,
        truth_engine,
        meta_core,
        max_workers=4,
        timeout=90
    ):
        self.triple = triple_db
        self.truth = truth_engine
        self.meta = meta_core

        self.max_workers = max(
            1,
            min(int(max_workers), 6)
        )

        self.timeout = max(
            10,
            min(int(timeout), 300)
        )

        self.lock = astra78_threading.RLock()
        self.research_history = []

    @staticmethod
    def _normalize_text(value):
        return " ".join(
            str(value or "").casefold().split()
        )

    def normalize_sources(self, sources):
        """
        Normalizes research results and removes exact duplicates.
        Expected source fields: title, url, snippet,
        source_name, source_type, published_at.
        """

        normalized = []
        seen = set()

        for source in sources or []:

            if not isinstance(source, dict):
                continue

            title = str(
                source.get("title") or ""
            ).strip()

            url = str(
                source.get("url") or ""
            ).strip()

            snippet = str(
                source.get("snippet")
                or source.get("content")
                or ""
            ).strip()

            if not title and not snippet:
                continue

            identity = (
                self._normalize_text(url)
                or self._normalize_text(title + snippet)
            )

            if identity in seen:
                continue

            seen.add(identity)

            normalized.append({
                "title": title,
                "url": url,
                "snippet": snippet,
                "source_name": source.get(
                    "source_name",
                    title
                ),
                "source_type": source.get(
                    "source_type",
                    "unknown"
                ),
                "published_at": source.get(
                    "published_at"
                )
            })

        return normalized

    def build_research_context(
        self,
        query,
        sources,
        database_results=None
    ):
        sections = []

        sections.append("RESEARCH QUESTION:")
        sections.append(str(query))

        sections.append("\nEXTERNAL SOURCES:")

        for index, source in enumerate(
            sources,
            start=1
        ):
            sections.append(
                "\nSOURCE " + str(index)
            )

            sections.append(
                "Title: " + source["title"]
            )

            sections.append(
                "URL: " + source["url"]
            )

            sections.append(
                "Type: " + source["source_type"]
            )

            sections.append(
                "Content: " + source["snippet"][:5000]
            )

        if database_results:
            sections.append("\nINTERNAL DATABASE RESULTS:")

            for database_name, records in (
                database_results.items()
            ):
                sections.append(
                    "\n" + database_name.upper()
                )

                for record in records[:10]:
                    sections.append(
                        str(record)[:1500]
                    )

        return "\n".join(sections)

    def _run_agent(
        self,
        agent_name,
        query,
        context,
        model_fn
    ):
        instruction = self.AGENTS[agent_name]

        prompt = (
            "You are an ASTRA specialist agent.\n"
            "ROLE: " + agent_name + "\n"
            "INSTRUCTIONS: " + instruction + "\n\n"
            "QUESTION:\n" + str(query) + "\n\n"
            "RESEARCH CONTEXT:\n" + str(context) + "\n\n"
            "RULES:\n"
            "- Do not invent sources.\n"
            "- Mark uncertainty.\n"
            "- Distinguish facts from assumptions.\n"
            "- Use source URLs when available.\n"
            "- Identify missing information.\n"
        )

        started = astra78_time.time()

        try:
            result = model_fn(
                agent_name,
                prompt
            )

            return {
                "agent": agent_name,
                "success": True,
                "answer": str(result or ""),
                "duration": round(
                    astra78_time.time() - started,
                    3
                )
            }

        except Exception as error:
            return {
                "agent": agent_name,
                "success": False,
                "answer": "",
                "error": str(error),
                "duration": round(
                    astra78_time.time() - started,
                    3
                )
            }

    def run_agents(
        self,
        query,
        context,
        model_fn,
        agents=None
    ):
        selected_agents = agents or [
            "researcher",
            "analyst",
            "logic",
            "truth",
            "creative"
        ]

        selected_agents = [
            name for name in selected_agents
            if name in self.AGENTS
        ]

        results = {}

        with astra78_futures.ThreadPoolExecutor(
            max_workers=self.max_workers
        ) as executor:

            futures = {
                executor.submit(
                    self._run_agent,
                    name,
                    query,
                    context,
                    model_fn
                ): name
                for name in selected_agents
            }

            try:
                for future in astra78_futures.as_completed(
                    futures,
                    timeout=self.timeout
                ):
                    name = futures[future]

                    try:
                        results[name] = future.result()
                    except Exception as error:
                        results[name] = {
                            "agent": name,
                            "success": False,
                            "error": str(error),
                            "answer": ""
                        }

            except TimeoutError:
                pass

            for name in selected_agents:
                if name not in results:
                    results[name] = {
                        "agent": name,
                        "success": False,
                        "answer": "",
                        "error": "Agent timeout"
                    }

        return results

    def build_final_prompt(
        self,
        query,
        context,
        agent_results
    ):
        parts = [
            "You are ASTRA FINAL JUDGE.",
            "Prepare the final answer using the research.",
            "Do not blindly accept agent conclusions.",
            "Resolve disagreements where evidence permits.",
            "Clearly identify uncertainty.",
            "Never invent citations.",
            "",
            "QUESTION:",
            str(query),
            "",
            "RESEARCH CONTEXT:",
            str(context),
            "",
            "AGENT ANALYSES:"
        ]

        for name, result in agent_results.items():
            parts.append(
                "\nAGENT: " + name
            )

            parts.append(
                "SUCCESS: " + str(
                    result.get("success", False)
                )
            )

            parts.append(
                str(result.get("answer", ""))[:10000]
            )

        parts.append(
            "\nCreate a clear, structured and evidence-aware answer."
        )

        return "\n".join(parts)

    def research(
        self,
        query,
        research_fn,
        model_fn,
        use_internal_database=True
    ):
        """
        Full research pipeline.

        research_fn(query) -> list of source dictionaries
        model_fn(agent_name, prompt) -> text response

        Both callbacks must be connected to real providers
        by the main application.
        """

        started = astra78_time.time()

        if not callable(research_fn):
            raise ValueError(
                "research_fn must be callable"
            )

        if not callable(model_fn):
            raise ValueError(
                "model_fn must be callable"
            )

        source_results = research_fn(query)

        if isinstance(source_results, dict):
            source_results = source_results.get(
                "results",
                []
            )

        sources = self.normalize_sources(
            source_results
        )

        database_results = {}

        if use_internal_database:
            try:
                database_results = self.triple.search_all(
                    query,
                    limit=10
                )
            except Exception:
                database_results = {}

        context = self.build_research_context(
            query,
            sources,
            database_results
        )

        blueprint = self.meta.create_reasoning_blueprint(
            query
        )

        agent_results = self.run_agents(
            query,
            context,
            model_fn
        )

        successful_agents = {
            name: result
            for name, result in agent_results.items()
            if result.get("success")
        }

        final_answer = ""

        if successful_agents:
            final_prompt = self.build_final_prompt(
                query,
                context,
                successful_agents
            )

            final_result = self._run_agent(
                "final_judge",
                query,
                final_prompt,
                model_fn
            )

            if final_result.get("success"):
                final_answer = final_result.get(
                    "answer",
                    ""
                )

        report = {
            "engine": "ASTRA DEEP RESEARCH 2.0",
            "version": self.VERSION,
            "query": query,
            "blueprint": blueprint,
            "sources": sources,
            "source_count": len(sources),
            "database_results": database_results,
            "agents": agent_results,
            "successful_agents": len(successful_agents),
            "final_answer": final_answer,
            "duration": round(
                astra78_time.time() - started,
                3
            ),
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat()
        }

        with self.lock:
            self.research_history.append({
                "query": query,
                "source_count": len(sources),
                "successful_agents": len(successful_agents),
                "timestamp": report["timestamp"]
            })

            self.research_history = (
                self.research_history[-100:]
            )

        return report

    def get_status(self):
        with self.lock:
            return {
                "engine": "ASTRA DEEP RESEARCH 2.0",
                "version": self.VERSION,
                "agents": len(self.AGENTS),
                "max_workers": self.max_workers,
                "research_sessions": len(
                    self.research_history
                ),
                "status": "READY"
            }


# Initialize ASTRA DEEP RESEARCH 2.0.
astra78_deep_research = Astra78DeepResearch(
    triple_db=astra78_triple_db,
    truth_engine=astra78_truth_engine,
    meta_core=astra78_meta_core
)

# ============================================================
# END OF PART 8/10
# ============================================================


# ============================================================
# NeAI ASTRA 7.8 INFINITY OMEGA ULTRA MAX
# PART 9/10 — KNOWLEDGE EVOLUTION + AUTO LEARN
# ============================================================

class Astra78KnowledgeEvolution:

    VERSION = "1.0"

    def __init__(
        self,
        genesis_db,
        truth_engine,
        meta_core
    ):
        self.genesis = genesis_db
        self.truth = truth_engine
        self.meta = meta_core
        self.lock = astra78_threading.RLock()

        self.ingestion_stats = {
            "processed": 0,
            "added": 0,
            "duplicates": 0,
            "rejected": 0,
            "errors": 0
        }

    def validate_research_record(self, record):
        if not isinstance(record, dict):
            return False, "Invalid record format"

        title = str(
            record.get("title") or ""
        ).strip()

        content = str(
            record.get("content")
            or record.get("snippet")
            or ""
        ).strip()

        source_url = str(
            record.get("url") or ""
        ).strip()

        if len(title) < 3:
            return False, "Title is too short"

        if len(content) < 40:
            return False, "Insufficient content"

        if not source_url.startswith(("http://", "https://")):
            return False, "Missing valid source URL"

        return True, {
            "title": title,
            "content": content,
            "url": source_url
        }

    def ingest_research(
        self,
        research_report,
        category="research",
        minimum_content_length=40
    ):
        """
        Stores source-backed research records.
        Does not automatically mark them as verified.
        """

        if not isinstance(research_report, dict):
            raise ValueError("Invalid research report")

        sources = research_report.get(
            "sources",
            []
        )

        results = []

        for source in sources:

            with self.lock:
                self.ingestion_stats["processed"] += 1

            content = str(
                source.get("snippet") or ""
            ).strip()

            if len(content) < minimum_content_length:
                with self.lock:
                    self.ingestion_stats["rejected"] += 1

                results.append({
                    "success": False,
                    "reason": "Content too short"
                })
                continue

            valid, validated = self.validate_research_record({
                "title": source.get("title"),
                "content": content,
                "url": source.get("url")
            })

            if not valid:
                with self.lock:
                    self.ingestion_stats["rejected"] += 1

                results.append({
                    "success": False,
                    "reason": validated
                })
                continue

            try:
                result = self.genesis.add_knowledge(
                    category=category,
                    title=validated["title"],
                    content=validated["content"],
                    source_name=source.get("source_name"),
                    source_url=validated["url"],
                    source_type=source.get(
                        "source_type",
                        "unknown"
                    ),
                    provenance="ASTRA DEEP RESEARCH 2.0",
                    confidence=0.0,
                    verification_status="pending",
                    metadata={
                        "ingestion_method": "controlled_auto_learn",
                        "research_query": research_report.get(
                            "query",
                            ""
                        ),
                        "research_timestamp": research_report.get(
                            "timestamp",
                            ""
                        )
                    }
                )

                if result.get("created"):
                    with self.lock:
                        self.ingestion_stats["added"] += 1
                elif result.get("duplicate"):
                    with self.lock:
                        self.ingestion_stats["duplicates"] += 1

                results.append(result)

            except Exception as error:
                with self.lock:
                    self.ingestion_stats["errors"] += 1

                results.append({
                    "success": False,
                    "error": str(error)
                })

        return {
            "processed": len(sources),
            "results": results,
            "statistics": self.get_status()
        }

    def analyze_knowledge_gaps(self, query):
        """
        Identifies missing information using existing
        database search results.
        """

        records = self.genesis.search(
            query,
            limit=20
        )

        if not records:
            return {
                "query": query,
                "knowledge_found": False,
                "gaps": [
                    "No matching Genesis records",
                    "More external research is needed"
                ]
            }

        gaps = []

        if len(records) < 3:
            gaps.append(
                "Limited number of matching records"
            )

        if not any(
            item.get("source_url")
            for item in records
        ):
            gaps.append(
                "Source URLs are missing"
            )

        if not any(
            item.get("verification_status") == "verified"
            for item in records
        ):
            gaps.append(
                "No verified matching records"
            )

        if any(
            item.get("stale")
            for item in records
        ):
            gaps.append(
                "Some matching records may be outdated"
            )

        return {
            "query": query,
            "knowledge_found": True,
            "records_found": len(records),
            "gaps": gaps,
            "records": records
        }

    def refresh_stale_knowledge(self, older_than_days=365):
        marked = self.genesis.mark_stale(
            older_than_days=older_than_days
        )

        return {
            "marked_stale": marked,
            "database": self.genesis.database,
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat()
        }

    def get_status(self):
        with self.lock:
            return {
                "engine": "ASTRA KNOWLEDGE EVOLUTION",
                "version": self.VERSION,
                "statistics": dict(
                    self.ingestion_stats
                ),
                "database": self.genesis.get_status()
            }


# ============================================================
# ASTRA ANSWER QUALITY ENGINE
# ============================================================

class Astra78AnswerQualityEngine:

    VERSION = "1.0"

    def __init__(self, truth_engine, meta_core):
        self.truth = truth_engine
        self.meta = meta_core
        self.lock = astra78_threading.RLock()
        self.evaluations = 0

    @staticmethod
    def _normalize(text):
        return " ".join(
            str(text or "").casefold().split()
        )

    def evaluate(
        self,
        question,
        answer,
        sources=None,
        evidence_items=None
    ):
        question = str(question or "").strip()
        answer = str(answer or "").strip()

        sources = sources or []
        evidence_items = evidence_items or []

        issues = []
        score = 1.0

        if not question:
            issues.append("Question is empty")
            score -= 0.3

        if not answer:
            issues.append("Answer is empty")
            score -= 0.7

        if len(answer) < 50 and answer:
            issues.append("Answer may be incomplete")
            score -= 0.15

        if not sources and not evidence_items:
            issues.append("No supporting sources supplied")
            score -= 0.15

        if len(answer) > 25000:
            issues.append("Answer may be unnecessarily long")
            score -= 0.05

        uncertainty_markers = [
            "неизвестно",
            "недостаточно данных",
            "не подтверждено",
            "unknown",
            "uncertain",
            "insufficient evidence"
        ]

        uncertainty_present = any(
            marker in answer.casefold()
            for marker in uncertainty_markers
        )

        if not uncertainty_present and not evidence_items:
            issues.append(
                "Uncertainty should be considered"
            )

        unique_urls = {
            item.get("url")
            for item in sources
            if isinstance(item, dict)
            and item.get("url")
        }

        if len(unique_urls) < 2 and sources:
            issues.append(
                "Independent source confirmation is limited"
            )

        score = max(0.0, min(score, 1.0))

        if score >= 0.85:
            quality = "excellent"
        elif score >= 0.70:
            quality = "good"
        elif score >= 0.50:
            quality = "acceptable"
        else:
            quality = "needs_improvement"

        with self.lock:
            self.evaluations += 1

        return {
            "engine": "ASTRA ANSWER QUALITY ENGINE",
            "version": self.VERSION,
            "score": round(score, 3),
            "quality": quality,
            "issues": issues,
            "sources_count": len(unique_urls),
            "evidence_count": len(evidence_items),
            "uncertainty_detected": uncertainty_present,
            "score_is_accuracy_probability": False
        }

    def improve_prompt(self, question, draft, evaluation):
        """
        Produces a correction prompt for an available AI provider.
        """

        issues = evaluation.get("issues", [])

        return (
            "Improve the following draft answer.\n\n"
            "QUESTION:\n"
            + str(question)
            + "\n\nDRAFT:\n"
            + str(draft)
            + "\n\nISSUES TO ADDRESS:\n"
            + "\n".join("- " + str(item) for item in issues)
            + "\n\nREQUIREMENTS:\n"
            "- Preserve supported facts.\n"
            "- Do not invent sources or citations.\n"
            "- Explain uncertainty.\n"
            "- Remove contradictions.\n"
            "- Improve structure and readability.\n"
            "- Answer the actual question completely.\n"
        )

    def get_status(self):
        with self.lock:
            return {
                "engine": "ASTRA ANSWER QUALITY ENGINE",
                "version": self.VERSION,
                "evaluations": self.evaluations,
                "status": "READY"
            }


# ============================================================
# ASTRA ANSWER DESIGNER
# ============================================================

class Astra78AnswerDesigner:

    VERSION = "1.0"

    def format_answer(
        self,
        answer,
        task_type="general",
        include_sources=True
    ):
        answer = str(answer or "").strip()

        if not answer:
            return "Не удалось сформировать ответ."

        if task_type == "research":
            heading = "РЕЗУЛЬТАТ ИССЛЕДОВАНИЯ"
        elif task_type == "programming":
            heading = "ТЕХНИЧЕСКОЕ РЕШЕНИЕ"
        elif task_type == "analysis":
            heading = "АНАЛИТИЧЕСКИЙ ОТЧЁТ"
        elif task_type == "education":
            heading = "ОБУЧАЮЩЕЕ ОБЪЯСНЕНИЕ"
        elif task_type == "osint":
            heading = "OSINT-ОТЧЁТ"
        else:
            heading = "ASTRA RESPONSE"

        return heading + "\n\n" + answer

    def get_status(self):
        return {
            "engine": "ASTRA ANSWER DESIGNER",
            "version": self.VERSION,
            "status": "READY"
        }


# ============================================================
# INITIALIZATION
# ============================================================

astra78_knowledge_evolution = Astra78KnowledgeEvolution(
    genesis_db=astra78_genesis_db,
    truth_engine=astra78_truth_engine,
    meta_core=astra78_meta_core
)

astra78_answer_quality = Astra78AnswerQualityEngine(
    truth_engine=astra78_truth_engine,
    meta_core=astra78_meta_core
)

astra78_answer_designer = Astra78AnswerDesigner()

# ============================================================
# END OF PART 9/10
# ============================================================


# ============================================================
# NeAI ASTRA 7.8 INFINITY OMEGA ULTRA MAX
# PART 10/10 — INTEGRATION & CONTROL CENTER
# ============================================================

class Astra78ControlCenter:

    VERSION = "1.0"

    def __init__(self):
        self.lock = astra78_threading.RLock()
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.ai_adapter = None
        self.research_adapter = None
        self.last_diagnostics = None

        self.modules = {
            "OMEGA": astra78_omega,
            "CORE_DATABASE": astra78_core_db,
            "EVIDENCE_DATABASE": astra78_evidence_db,
            "GENESIS_DATABASE": astra78_genesis_db,
            "TRIPLE_DATABASE": astra78_triple_db,
            "UNIFIED_TRUTH": astra78_truth_engine,
            "META_INTELLIGENCE": astra78_meta_core,
            "DEEP_RESEARCH": astra78_deep_research,
            "KNOWLEDGE_EVOLUTION": astra78_knowledge_evolution,
            "ANSWER_QUALITY": astra78_answer_quality,
            "ANSWER_DESIGNER": astra78_answer_designer
        }

    def register_ai_adapter(self, callback):
        """
        Registers a synchronous AI callback.

        Signature:
            callback(agent_name, prompt) -> text

        Do not pass an async function here.
        """

        if not callable(callback):
            raise TypeError("AI adapter must be callable")

        with self.lock:
            self.ai_adapter = callback

        return True

    def register_research_adapter(self, callback):
        """
        Registers a synchronous research callback.

        Signature:
            callback(query) -> list of source dictionaries
        """

        if not callable(callback):
            raise TypeError("Research adapter must be callable")

        with self.lock:
            self.research_adapter = callback

        return True

    def get_provider_status(self, existing_brain=None):
        """
        Reads provider information from the existing 7.7 brain.
        Does not change provider configuration.
        """

        if existing_brain is None:
            return {
                "available": False,
                "reason": "Existing AstraBrain was not supplied"
            }

        providers = getattr(
            existing_brain,
            "providers",
            None
        )

        if providers is None:
            return {
                "available": False,
                "reason": "Provider list not found"
            }

        return {
            "available": True,
            "provider_count": len(providers),
            "provider_names": [
                str(item.get("name", "unknown"))
                for item in providers
                if isinstance(item, dict)
            ]
        }

    def module_status(self):
        results = {}

        for name, module in self.modules.items():
            try:
                if hasattr(module, "get_status"):
                    results[name] = module.get_status()
                else:
                    results[name] = {
                        "status": "AVAILABLE"
                    }

            except Exception as error:
                results[name] = {
                    "status": "ERROR",
                    "error": str(error)
                }

        return results

    def run_diagnostics(self, existing_brain=None):
        """
        Non-destructive diagnostics.
        Does not modify old databases or Telegram handlers.
        """

        modules = self.module_status()

        integrity = astra78_triple_db.check_all_integrity()

        checks = {
            "modules_loaded": all(
                item.get("status") != "ERROR"
                for item in modules.values()
            ),
            "database_integrity": integrity.get(
                "healthy",
                False
            ),
            "ai_adapter_registered": (
                self.ai_adapter is not None
            ),
            "research_adapter_registered": (
                self.research_adapter is not None
            )
        }

        report = {
            "product": "NeAI ASTRA",
            "version": "7.8",
            "edition": "INFINITY OMEGA ULTRA MAX",
            "control_center": self.VERSION,
            "started_at": self.started_at,
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat(),
            "checks": checks,
            "modules": modules,
            "database_integrity": integrity,
            "existing_77_brain": self.get_provider_status(
                existing_brain
            ),
            "adapters": {
                "ai": self.ai_adapter is not None,
                "research": self.research_adapter is not None
            }
        }

        report["ready"] = all(checks.values())

        with self.lock:
            self.last_diagnostics = report

        return report

    def run_research(self, query):
        """
        Runs the research pipeline only after
        real adapters have been registered.
        """

        with self.lock:
            research_fn = self.research_adapter
            model_fn = self.ai_adapter

        if research_fn is None:
            raise RuntimeError(
                "Research adapter is not connected"
            )

        if model_fn is None:
            raise RuntimeError(
                "AI adapter is not connected"
            )

        return astra78_deep_research.research(
            query=query,
            research_fn=research_fn,
            model_fn=model_fn
        )

    def save_research_knowledge(
        self,
        research_report,
        category="research"
    ):
        return astra78_knowledge_evolution.ingest_research(
            research_report,
            category=category
        )

    def evaluate_answer(
        self,
        question,
        answer,
        sources=None,
        evidence_items=None
    ):
        return astra78_answer_quality.evaluate(
            question=question,
            answer=answer,
            sources=sources,
            evidence_items=evidence_items
        )

    def backup_databases(self):
        return astra78_triple_db.backup_all()

    def global_report(self):
        return {
            "diagnostics": self.run_diagnostics(),
            "database_report": (
                astra78_triple_db.get_global_report()
            ),
            "knowledge_evolution": (
                astra78_knowledge_evolution.get_status()
            ),
            "answer_quality": (
                astra78_answer_quality.get_status()
            ),
            "deep_research": (
                astra78_deep_research.get_status()
            )
        }


# ============================================================
# ASTRA 7.8 INITIALIZATION
# ============================================================

astra78_control = Astra78ControlCenter()


def astra78_status():
    return astra78_control.run_diagnostics()


def astra78_full_report():
    return astra78_control.global_report()


def astra78_backup():
    return astra78_control.backup_databases()


def astra78_search(query, limit=10):
    return astra78_triple_db.search_all(
        query,
        limit=limit
    )


# ============================================================
# END OF PART 10/10
# ASTRA 7.8 CONTROL CENTER CREATED
# ============================================================

# ============================================================
# RENDER HEALTH CHECK SERVER
# ============================================================

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class Astra78HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"ASTRA 7.8 OK")

    def log_message(self, format, *args):
        pass


def astra78_start_health_server():
    port = int(astra78_os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), Astra78HealthHandler)
    server.serve_forever()


threading.Thread(
    target=astra78_start_health_server,
    daemon=True
).start()
