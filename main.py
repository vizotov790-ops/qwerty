
# ============================================================
# NeAI ASTRA 2.0 — NEW GENERATION
# PART 1 / 3 — CORE ENGINE
# ============================================================

import os
import sys
import json
import time
import asyncio
import logging
import sqlite3
import random

from datetime import datetime
from typing import Optional, Dict, List, Any

import aiohttp

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode


# ============================================================
# CONFIGURATION
# ============================================================

class Config:

    NAME = "NeAI ASTRA"

    VERSION = "2.0"

    BOT_TOKEN = os.getenv("BOT_TOKEN", "")

    FAL_KEY = os.getenv("FAL_KEY", "")

    DATABASE = "neai_astra.db"

    REQUEST_TIMEOUT = 90

    MAX_HISTORY = 20

    MAX_MESSAGE_LENGTH = 4000

    MAX_RETRIES = 3

    VISUAL_STUDIO = True

    VISUAL_STYLE = "astra"

    VISUAL_FREQUENCY = 0.60

    FREE_IMAGE_GENERATION = True

    FREE_VIDEO_GENERATION = True


# ============================================================
# LOGGING
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("NEAI_ASTRA")


# ============================================================
# AI MODES
# ============================================================

AI_MODES = {

    "astra": "✨ ASTRA",

    "fast": "⚡ FAST",

    "thinking": "🧠 THINKING",

    "research": "🔎 RESEARCH",

    "max_research": "🌐 MAX RESEARCH",

    "code": "💻 CODE LAB",

    "study": "📚 STUDY",

    "writer": "✍️ WRITER",

    "math": "➗ MATH",

    "translator": "🌍 TRANSLATOR",

    "science": "🔬 SCIENCE",

    "analytics": "📊 ANALYTICS",

    "news": "📰 NEWS"
}


# ============================================================
# MODE INSTRUCTIONS
# ============================================================

MODE_PROMPTS = {

    "astra": (
        "Ты NeAI ASTRA — универсальный интеллектуальный "
        "помощник. Отвечай точно, полезно и понятно."
    ),

    "fast": (
        "Давай быстрые, короткие и точные ответы."
    ),

    "thinking": (
        "Глубоко анализируй задачи, проверяй логику "
        "и объясняй выводы."
    ),

    "research": (
        "Исследуй вопросы, используй доступные источники "
        "и отделяй факты от предположений."
    ),

    "max_research": (
        "Проводить максимально подробное исследование "
        "с проверкой информации и сравнением источников."
    ),

    "code": (
        "Ты эксперт по программированию. Создавай "
        "понятный, рабочий и безопасный код."
    ),

    "study": (
        "Обучай пользователя простыми словами, "
        "используй примеры и пошаговые объяснения."
    ),

    "writer": (
        "Создавай грамотные, естественные и качественные тексты."
    ),

    "math": (
        "Решай математические задачи пошагово "
        "и проверяй результаты."
    ),

    "translator": (
        "Выполняй точные переводы с сохранением смысла."
    ),

    "science": (
        "Объясняй научные вопросы на основе проверяемых фактов."
    ),

    "analytics": (
        "Анализируй информацию, данные и закономерности."
    ),

    "news": (
        "Помогай анализировать новости и проверять информацию."
    )
}


# ============================================================
# DATABASE ENGINE
# ============================================================

class AstraDatabase:

    def __init__(self, path):

        self.path = path

        self.lock = asyncio.Lock()

    def connect(self):

        connection = sqlite3.connect(self.path)

        connection.row_factory = sqlite3.Row

        return connection

    async def initialize(self):

        async with self.lock:

            await asyncio.to_thread(
                self._initialize
            )

    def _initialize(self):

        with self.connect() as connection:

            connection.execute("""
                CREATE TABLE IF NOT EXISTS users (

                    user_id INTEGER PRIMARY KEY,

                    mode TEXT DEFAULT 'astra',

                    created_at TEXT,

                    requests INTEGER DEFAULT 0

                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS messages (

                    id INTEGER PRIMARY KEY AUTOINCREMENT,

                    user_id INTEGER,

                    role TEXT,

                    content TEXT,

                    created_at TEXT

                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS memories (

                    user_id INTEGER PRIMARY KEY,

                    summary TEXT DEFAULT ''

                )
            """)

            connection.commit()

    async def create_user(self, user_id):

        async with self.lock:

            await asyncio.to_thread(
                self._create_user,
                user_id
            )

    def _create_user(self, user_id):

        with self.connect() as connection:

            connection.execute("""
                INSERT OR IGNORE INTO users
                (user_id, created_at)

                VALUES (?, ?)
            """, (
                user_id,
                datetime.now().isoformat()
            ))

            connection.commit()

    async def get_user(self, user_id):

        async with self.lock:

            return await asyncio.to_thread(
                self._get_user,
                user_id
            )

    def _get_user(self, user_id):

        with self.connect() as connection:

            row = connection.execute(
                "SELECT * FROM users WHERE user_id = ?",
                (user_id,)
            ).fetchone()

            return dict(row) if row else None

    async def set_mode(self, user_id, mode):

        if mode not in AI_MODES:

            return False

        async with self.lock:

            await asyncio.to_thread(
                self._set_mode,
                user_id,
                mode
            )

        return True

    def _set_mode(self, user_id, mode):

        with self.connect() as connection:

            connection.execute(
                "UPDATE users SET mode = ? WHERE user_id = ?",
                (mode, user_id)
            )

            connection.commit()

    async def add_message(
        self,
        user_id,
        role,
        content
    ):

        async with self.lock:

            await asyncio.to_thread(
                self._add_message,
                user_id,
                role,
                content
            )

    def _add_message(
        self,
        user_id,
        role,
        content
    ):

        with self.connect() as connection:

            connection.execute("""
                INSERT INTO messages
                (user_id, role, content, created_at)

                VALUES (?, ?, ?, ?)
            """, (
                user_id,
                role,
                content,
                datetime.now().isoformat()
            ))

            if role == "user":

                connection.execute("""
                    UPDATE users
                    SET requests = requests + 1
                    WHERE user_id = ?
                """, (user_id,))

            connection.commit()

    async def get_history(self, user_id, limit=20):

        async with self.lock:

            return await asyncio.to_thread(
                self._get_history,
                user_id,
                limit
            )

    def _get_history(self, user_id, limit):

        with self.connect() as connection:

            rows = connection.execute("""
                SELECT role, content

                FROM messages

                WHERE user_id = ?

                ORDER BY id DESC

                LIMIT ?
            """, (
                user_id,
                limit
            )).fetchall()

            return [
                dict(row)
                for row in reversed(rows)
            ]

    async def clear_history(self, user_id):

        async with self.lock:

            await asyncio.to_thread(
                self._clear_history,
                user_id
            )

    def _clear_history(self, user_id):

        with self.connect() as connection:

            connection.execute(
                "DELETE FROM messages WHERE user_id = ?",
                (user_id,)
            )

            connection.commit()


# ============================================================
# GLOBAL DATABASE
# ============================================================

database = AstraDatabase(Config.DATABASE)


# ============================================================
# BOT INITIALIZATION
# ============================================================

if not Config.BOT_TOKEN:

    raise RuntimeError(
        "BOT_TOKEN не найден! Добавь токен бота в переменные окружения."
    )

bot = Bot(
    token=Config.BOT_TOKEN,

    default=DefaultBotProperties(
        parse_mode=ParseMode.HTML
    )
)

dp = Dispatcher()


# ============================================================
# USER REQUEST LOCKS
# ============================================================

USER_LOCKS = {}


def get_user_lock(user_id):

    if user_id not in USER_LOCKS:

        USER_LOCKS[user_id] = asyncio.Lock()

    return USER_LOCKS[user_id]


# ============================================================
# END OF PART 1
# ============================================================


# ============================================================
# NeAI ASTRA 2.0 — PART 2 / 3
# AI ENGINE, RESEARCH AND MEDIA
# ============================================================

import urllib.parse
import html


# ============================================================
# AI PROVIDER CONFIGURATION
# ============================================================

class ProviderConfig:

    # Любой OpenAI-совместимый API можно подключить
    # через переменные окружения.

    API_URL = os.getenv("NEAI_API_URL", "")
    API_KEY = os.getenv("NEAI_API_KEY", "")
    MODEL = os.getenv("NEAI_MODEL", "")

    # Дополнительный резервный провайдер
    BACKUP_API_URL = os.getenv("NEAI_BACKUP_API_URL", "")
    BACKUP_API_KEY = os.getenv("NEAI_BACKUP_API_KEY", "")
    BACKUP_MODEL = os.getenv("NEAI_BACKUP_MODEL", "")

    # Настраиваемый endpoint для генерации видео через fal
    FAL_VIDEO_ENDPOINT = os.getenv("FAL_VIDEO_ENDPOINT", "")


# ============================================================
# HTTP SESSION MANAGER
# ============================================================

class AstraHTTP:

    def __init__(self):

        self.session = None

    async def start(self):

        if self.session is None or self.session.closed:

            timeout = aiohttp.ClientTimeout(
                total=Config.REQUEST_TIMEOUT
            )

            self.session = aiohttp.ClientSession(
                timeout=timeout,
                headers={
                    "User-Agent": "NeAI-ASTRA/2.0"
                }
            )

    async def close(self):

        if self.session and not self.session.closed:

            await self.session.close()

    async def request(
        self,
        method,
        url,
        **kwargs
    ):

        await self.start()

        async with self.session.request(
            method,
            url,
            **kwargs
        ) as response:

            text = await response.text()

            if response.status >= 400:

                raise RuntimeError(
                    f"HTTP {response.status}: {text[:500]}"
                )

            try:
                return json.loads(text)

            except json.JSONDecodeError:
                return text


http = AstraHTTP()


# ============================================================
# AI PROVIDER ENGINE
# ============================================================

class AstraBrain:

    def __init__(self):

        self.providers = []

        self.cooldowns = {}

        self.failures = {}

        self._load_providers()

    def _load_providers(self):

        if ProviderConfig.API_URL and ProviderConfig.MODEL:

            self.providers.append({
                "name": "primary",
                "url": ProviderConfig.API_URL,
                "key": ProviderConfig.API_KEY,
                "model": ProviderConfig.MODEL
            })

        if (
            ProviderConfig.BACKUP_API_URL
            and ProviderConfig.BACKUP_MODEL
        ):

            self.providers.append({
                "name": "backup",
                "url": ProviderConfig.BACKUP_API_URL,
                "key": ProviderConfig.BACKUP_API_KEY,
                "model": ProviderConfig.BACKUP_MODEL
            })

    def available(self, name):

        return self.cooldowns.get(name, 0) <= time.time()

    def mark_failure(self, name):

        count = self.failures.get(name, 0) + 1

        self.failures[name] = count

        delay = min(60, 3 * (2 ** min(count - 1, 4)))

        self.cooldowns[name] = time.time() + delay

        logger.warning(
            "Provider %s temporarily unavailable for %s seconds",
            name,
            delay
        )

    def mark_success(self, name):

        self.failures[name] = 0

        self.cooldowns[name] = 0

    async def _openai_request(
        self,
        provider,
        messages
    ):

        headers = {
            "Content-Type": "application/json"
        }

        if provider["key"]:

            headers["Authorization"] = (
                f"Bearer {provider['key']}"
            )

        url = provider["url"].rstrip("/")

        if not url.endswith("/chat/completions"):

            url += "/chat/completions"

        payload = {
            "model": provider["model"],
            "messages": messages,
            "temperature": 0.7
        }

        result = await http.request(
            "POST",
            url,
            headers=headers,
            json=payload
        )

        answer = (
            result.get("choices", [{}])[0]
            .get("message", {})
            .get("content")
        )

        if not answer:

            raise RuntimeError(
                "Провайдер вернул пустой ответ"
            )

        return answer

    async def _pollinations_request(self, messages):

        prompt = "\n\n".join(
            f"{item['role']}: {item['content']}"
            for item in messages
        )

        encoded = urllib.parse.quote(
            prompt,
            safe=""
        )

        url = (
            "https://text.pollinations.ai/"
            + encoded
        )

        result = await http.request(
            "GET",
            url
        )

        if not isinstance(result, str) or not result.strip():

            raise RuntimeError(
                "Резервный сервис не вернул ответ"
            )

        return result.strip()

    async def ask(self, messages):

        errors = []

        for provider in self.providers:

            name = provider["name"]

            if not self.available(name):

                continue

            try:

                answer = await self._openai_request(
                    provider,
                    messages
                )

                self.mark_success(name)

                return answer

            except asyncio.CancelledError:

                raise

            except Exception as error:

                self.mark_failure(name)

                errors.append(
                    f"{name}: {str(error)[:200]}"
                )

                logger.exception(
                    "AI provider failed: %s",
                    name
                )

        # Резервный сервис пробуем отдельно.
        try:

            answer = await self._pollinations_request(
                messages
            )

            return answer

        except asyncio.CancelledError:

            raise

        except Exception as error:

            errors.append(
                f"pollinations: {str(error)[:200]}"
            )

            logger.warning(
                "Fallback provider failed: %s",
                error
            )

        raise RuntimeError(
            "Сейчас не удалось получить ответ от ИИ. "
            + " | ".join(errors)
        )


brain = AstraBrain()


# ============================================================
# PROMPT BUILDER
# ============================================================

async def build_ai_messages(
    user_id,
    user_text
):

    user = await database.get_user(user_id)

    mode = (
        user.get("mode", "astra")
        if user else "astra"
    )

    system_prompt = MODE_PROMPTS.get(
        mode,
        MODE_PROMPTS["astra"]
    )

    messages = [
        {
            "role": "system",
            "content": (
                system_prompt
                + "\nНе выдумывай факты и источники. "
                + "Если не уверен — прямо сообщи об этом."
            )
        }
    ]

    history = await database.get_history(
        user_id,
        Config.MAX_HISTORY
    )

    for item in history:

        if item["role"] not in ("user", "assistant"):

            continue

        messages.append({
            "role": item["role"],
            "content": item["content"][:Config.MAX_MESSAGE_LENGTH]
        })

    messages.append({
        "role": "user",
        "content": user_text[:Config.MAX_MESSAGE_LENGTH]
    })

    return messages


# ============================================================
# UNIFIED CHAT ENGINE
# ============================================================

async def ask_astra(
    user_id,
    user_text
):

    async with get_user_lock(user_id):

        await database.create_user(user_id)

        await database.add_message(
            user_id,
            "user",
            user_text
        )

        messages = await build_ai_messages(
            user_id,
            user_text
        )

        answer = await brain.ask(messages)

        if not isinstance(answer, str):

            answer = str(answer)

        answer = answer.strip()

        if not answer:

            raise RuntimeError(
                "ИИ вернул пустой ответ"
            )

        await database.add_message(
            user_id,
            "assistant",
            answer
        )

        return answer


# ============================================================
# RESEARCH ENGINE
# ============================================================

class AstraResearch:

    async def wikipedia(self, query):

        url = (
            "https://en.wikipedia.org/api/rest_v1/page/summary/"
            + urllib.parse.quote(query.replace(" ", "_"))
        )

        try:

            result = await http.request(
                "GET",
                url,
                headers={
                    "Accept": "application/json"
                }
            )

            if not isinstance(result, dict):

                return None

            extract = result.get("extract")

            if not extract:

                return None

            return {
                "title": result.get("title", query),
                "text": extract,
                "url": result.get("content_urls", {})
                .get("desktop", {})
                .get("page", "")
            }

        except Exception as error:

            logger.warning(
                "Wikipedia search failed: %s",
                error
            )

            return None

    async def duckduckgo(self, query):

        url = "https://api.duckduckgo.com/"

        try:

            result = await http.request(
                "GET",
                url,
                params={
                    "q": query,
                    "format": "json",
                    "no_html": 1,
                    "skip_disambig": 1
                }
            )

            if not isinstance(result, dict):

                return None

            abstract = result.get("AbstractText")

            if abstract:

                return {
                    "title": result.get("Heading", query),
                    "text": abstract,
                    "url": result.get("AbstractURL", "")
                }

            return None

        except Exception as error:

            logger.warning(
                "DuckDuckGo search failed: %s",
                error
            )

            return None

    async def search(self, query):

        results = await asyncio.gather(
            self.wikipedia(query),
            self.duckduckgo(query),
            return_exceptions=True
        )

        cleaned = []

        for item in results:

            if isinstance(item, dict):

                cleaned.append(item)

        return cleaned

    async def answer(self, user_id, query):

        results = await self.search(query)

        if not results:

            return await ask_astra(
                user_id,
                query
            )

        source_text = "\n\n".join(
            (
                f"Источник: {item['title']}\n"
                f"{item['text']}\n"
                f"Ссылка: {item['url']}"
            )
            for item in results
        )

        prompt = (
            "Ответь на вопрос пользователя, используя "
            "предоставленные справочные материалы.\n\n"
            f"Вопрос: {query}\n\n"
            f"Материалы:\n{source_text}\n\n"
            "Не приписывай материалам то, чего в них нет. "
            "Если информации недостаточно, скажи об этом."
        )

        return await ask_astra(
            user_id,
            prompt
        )


research = AstraResearch()


# ============================================================
# IMAGE GENERATION ENGINE
# ============================================================

class AstraMedia:

    IMAGE_ENDPOINT = (
        "https://image.pollinations.ai/prompt/"
    )

    async def generate_image(self, prompt):

        if not prompt or not prompt.strip():

            raise ValueError(
                "Описание изображения не может быть пустым"
            )

        encoded = urllib.parse.quote(
            prompt.strip(),
            safe=""
        )

        url = self.IMAGE_ENDPOINT + encoded

        # Сервис может иметь ограничения или быть недоступен.
        # Возвращаем ссылку для последующей проверки в части 3.

        return url

    async def generate_video(self, prompt):

        if not Config.FAL_KEY:

            raise RuntimeError(
                "Для видео не настроен FAL_KEY. "
                "Нужен доступный видеосервис."
            )

        if not ProviderConfig.FAL_VIDEO_ENDPOINT:

            raise RuntimeError(
                "Не задан FAL_VIDEO_ENDPOINT. "
                "Укажи endpoint выбранной модели fal.ai."
            )

        headers = {
            "Authorization": f"Key {Config.FAL_KEY}",
            "Content-Type": "application/json"
        }

        result = await http.request(
            "POST",
            ProviderConfig.FAL_VIDEO_ENDPOINT,
            headers=headers,
            json={
                "prompt": prompt
            }
        )

        return result


media = AstraMedia()


# ============================================================
# PROVIDER STATUS
# ============================================================

def get_provider_status():

    status = []

    for provider in brain.providers:

        name = provider["name"]

        status.append({
            "name": name,
            "available": brain.available(name),
            "failures": brain.failures.get(name, 0)
        })

    status.append({
        "name": "pollinations",
        "available": True,
        "failures": 0
    })

    return status


# ============================================================
# END OF PART 2
# ============================================================


# ============================================================
# NeAI ASTRA 2.0 — PART 3 / 3
# TELEGRAM INTERFACE AND APPLICATION
# ============================================================


# ============================================================
# KEYBOARDS
# ============================================================

def main_keyboard():

    return InlineKeyboardMarkup(
        inline_keyboard=[

            [
                InlineKeyboardButton(
                    text="✨ Чат ASTRA",
                    callback_data="chat"
                ),
                InlineKeyboardButton(
                    text="🧠 Режимы",
                    callback_data="modes"
                )
            ],

            [
                InlineKeyboardButton(
                    text="🎨 Генерация фото",
                    callback_data="image"
                ),
                InlineKeyboardButton(
                    text="🎬 Генерация видео",
                    callback_data="video"
                )
            ],

            [
                InlineKeyboardButton(
                    text="🔎 Исследования",
                    callback_data="research"
                ),
                InlineKeyboardButton(
                    text="📊 VISUAL STUDIO",
                    callback_data="visual"
                )
            ],

            [
                InlineKeyboardButton(
                    text="💾 Память",
                    callback_data="memory"
                ),
                InlineKeyboardButton(
                    text="📚 История",
                    callback_data="history"
                )
            ],

            [
                InlineKeyboardButton(
                    text="📡 Статус",
                    callback_data="status"
                ),
                InlineKeyboardButton(
                    text="⚙️ Настройки",
                    callback_data="settings"
                )
            ]

        ]
    )


def modes_keyboard():

    buttons = []

    for mode, title in AI_MODES.items():

        buttons.append([
            InlineKeyboardButton(
                text=title,
                callback_data=f"mode:{mode}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text="⬅️ Назад",
            callback_data="home"
        )
    ])

    return InlineKeyboardMarkup(
        inline_keyboard=buttons
    )


# ============================================================
# USER SESSION STATE
# ============================================================

USER_ACTIONS = {}


def set_action(user_id, action):

    USER_ACTIONS[user_id] = action


def get_action(user_id):

    return USER_ACTIONS.get(user_id)


def clear_action(user_id):

    USER_ACTIONS.pop(user_id, None)


# ============================================================
# SAFE MESSAGE SENDER
# ============================================================

async def send_long_message(
    message,
    text,
    reply_markup=None
):

    text = str(text)

    limit = 4000

    chunks = []

    while len(text) > limit:

        position = text.rfind(
            "\n",
            0,
            limit
        )

        if position < limit // 2:

            position = limit

        chunks.append(text[:position])

        text = text[position:].lstrip()

    if text:

        chunks.append(text)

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
# START COMMAND
# ============================================================

@dp.message(CommandStart())
async def start_handler(message: Message):

    user_id = message.from_user.id

    await database.create_user(user_id)

    welcome = (
        "✨ <b>NeAI ASTRA 2.0</b>\n\n"
        "Добро пожаловать в новую интеллектуальную систему!\n\n"
        "🧠 ИИ-помощник\n"
        "🔎 Исследования\n"
        "💻 Программирование\n"
        "🎨 Генерация изображений\n"
        "🎬 Генерация видео\n"
        "📊 Визуализация\n\n"
        "Выбери нужную функцию ниже."
    )

    await message.answer(
        welcome,
        reply_markup=main_keyboard()
    )


# ============================================================
# HELP COMMAND
# ============================================================

@dp.message(Command("help"))
async def help_handler(message: Message):

    await message.answer(
        "<b>NeAI ASTRA — помощь</b>\n\n"
        "/start — главное меню\n"
        "/help — помощь\n"
        "/modes — режимы ИИ\n"
        "/status — состояние сервисов\n"
        "/clear — очистить историю\n\n"
        "Также можно отправить обычное сообщение, "
        "чтобы начать диалог."
    )


# ============================================================
# MODE COMMAND
# ============================================================

@dp.message(Command("modes"))
async def modes_command(message: Message):

    await message.answer(
        "🧠 <b>Выбери режим ASTRA:</b>",
        reply_markup=modes_keyboard()
    )


# ============================================================
# STATUS COMMAND
# ============================================================

@dp.message(Command("status"))
async def status_command(message: Message):

    lines = [
        "📡 <b>Состояние NeAI ASTRA</b>",
        ""
    ]

    for item in get_provider_status():

        state = (
            "🟢 Доступен"
            if item["available"]
            else "🔴 Временно недоступен"
        )

        lines.append(
            f"{item['name']}: {state}"
        )

    await message.answer(
        "\n".join(lines)
    )


# ============================================================
# CLEAR HISTORY
# ============================================================

@dp.message(Command("clear"))
async def clear_command(message: Message):

    await database.clear_history(
        message.from_user.id
    )

    await message.answer(
        "🧹 История диалога очищена."
    )


# ============================================================
# MAIN MENU CALLBACKS
# ============================================================

@dp.callback_query(F.data == "home")
async def home_callback(callback: CallbackQuery):

    clear_action(callback.from_user.id)

    await callback.message.edit_text(
        "✨ <b>NeAI ASTRA 2.0</b>\n\n"
        "Главное меню:",
        reply_markup=main_keyboard()
    )

    await callback.answer()


@dp.callback_query(F.data == "chat")
async def chat_callback(callback: CallbackQuery):

    clear_action(callback.from_user.id)

    await callback.message.answer(
        "✨ Напиши свой вопрос. ASTRA готова помочь."
    )

    await callback.answer()


@dp.callback_query(F.data == "modes")
async def modes_callback(callback: CallbackQuery):

    await callback.message.edit_text(
        "🧠 <b>Выбери режим:</b>",
        reply_markup=modes_keyboard()
    )

    await callback.answer()


# ============================================================
# MODE SELECTION
# ============================================================

@dp.callback_query(F.data.startswith("mode:"))
async def mode_callback(callback: CallbackQuery):

    mode = callback.data.split(":", 1)[1]

    if mode not in AI_MODES:

        await callback.answer(
            "Неизвестный режим",
            show_alert=True
        )

        return

    user_id = callback.from_user.id

    await database.create_user(user_id)

    await database.set_mode(
        user_id,
        mode
    )

    await callback.message.edit_text(
        f"✅ Режим изменён:\n\n"
        f"<b>{AI_MODES[mode]}</b>\n\n"
        "Можешь отправлять запросы.",
        reply_markup=main_keyboard()
    )

    await callback.answer("Режим активирован")


# ============================================================
# IMAGE GENERATION
# ============================================================

@dp.callback_query(F.data == "image")
async def image_callback(callback: CallbackQuery):

    set_action(
        callback.from_user.id,
        "image"
    )

    await callback.message.answer(
        "🎨 <b>Генерация изображений</b>\n\n"
        "Напиши описание картинки."
    )

    await callback.answer()


# ============================================================
# VIDEO GENERATION
# ============================================================

@dp.callback_query(F.data == "video")
async def video_callback(callback: CallbackQuery):

    set_action(
        callback.from_user.id,
        "video"
    )

    await callback.message.answer(
        "🎬 <b>Генерация видео</b>\n\n"
        "Напиши, какое видео хочешь создать."
    )

    await callback.answer()


# ============================================================
# RESEARCH
# ============================================================

@dp.callback_query(F.data == "research")
async def research_callback(callback: CallbackQuery):

    set_action(
        callback.from_user.id,
        "research"
    )

    await callback.message.answer(
        "🔎 <b>Режим исследования</b>\n\n"
        "Напиши тему или вопрос для поиска."
    )

    await callback.answer()


# ============================================================
# VISUAL STUDIO
# ============================================================

@dp.callback_query(F.data == "visual")
async def visual_callback(callback: CallbackQuery):

    await callback.message.answer(
        "📊 <b>VISUAL STUDIO</b>\n\n"
        "Режим визуализации включён.\n"
        "Я могу подготовить данные и описать "
        "график или диаграмму. "
        "Полноценное построение изображений графиков "
        "потребует отдельного визуализатора."
    )

    await callback.answer()


# ============================================================
# MEMORY
# ============================================================

@dp.callback_query(F.data == "memory")
async def memory_callback(callback: CallbackQuery):

    user = await database.get_user(
        callback.from_user.id
    )

    requests = (
        user.get("requests", 0)
        if user else 0
    )

    await callback.message.answer(
        "💾 <b>Память ASTRA</b>\n\n"
        f"Всего сообщений пользователя: {requests}\n"
        "История хранится локально в SQLite."
    )

    await callback.answer()


# ============================================================
# HISTORY
# ============================================================

@dp.callback_query(F.data == "history")
async def history_callback(callback: CallbackQuery):

    history = await database.get_history(
        callback.from_user.id,
        10
    )

    if not history:

        await callback.message.answer(
            "📚 История пока пуста."
        )

        await callback.answer()

        return

    lines = [
        "📚 <b>Последние сообщения</b>",
        ""
    ]

    for item in history:

        role = (
            "Ты"
            if item["role"] == "user"
            else "ASTRA"
        )

        lines.append(
            f"<b>{role}:</b> "
            f"{html.escape(item['content'][:300])}"
        )

    await send_long_message(
        callback.message,
        "\n\n".join(lines)
    )

    await callback.answer()


# ============================================================
# SETTINGS
# ============================================================

@dp.callback_query(F.data == "settings")
async def settings_callback(callback: CallbackQuery):

    await callback.message.answer(
        "⚙️ <b>Настройки NeAI ASTRA</b>\n\n"
        f"Версия: {Config.VERSION}\n"
        f"Визуальный стиль: {Config.VISUAL_STYLE}\n"
        f"VISUAL STUDIO: "
        f"{'Включён' if Config.VISUAL_STUDIO else 'Выключен'}\n"
        f"Частота визуализации: "
        f"{int(Config.VISUAL_FREQUENCY * 100)}%"
    )

    await callback.answer()


# ============================================================
# TEXT MESSAGE ROUTER
# ============================================================

@dp.message(F.text)
async def text_handler(message: Message):

    user_id = message.from_user.id

    user_text = message.text.strip()

    if not user_text:

        return

    if user_text.startswith("/"):

        return

    action = get_action(user_id)

    try:

        if action == "image":

            clear_action(user_id)

            status = await message.answer(
                "🎨 Создаю изображение..."
            )

            image_url = await media.generate_image(
                user_text
            )

            try:

                await message.answer_photo(
                    image_url,
                    caption="✨ NeAI ASTRA"
                )

            except Exception:

                await message.answer(
                    "Сервис вернул ссылку на изображение, "
                    "но Telegram не смог загрузить картинку:\n"
                    f"{html.escape(image_url)}"
                )

            await status.delete()

            return

        if action == "video":

            clear_action(user_id)

            await message.answer(
                "🎬 Отправляю запрос на генерацию видео..."
            )

            result = await media.generate_video(
                user_text
            )

            await send_long_message(
                message,
                "Результат сервиса:\n"
                + html.escape(
                    json.dumps(
                        result,
                        ensure_ascii=False
                    )[:3500]
                )
            )

            return

        if action == "research":

            clear_action(user_id)

            status = await message.answer(
                "🔎 Ищу справочную информацию..."
            )

            answer = await research.answer(
                user_id,
                user_text
            )

            await status.delete()

            await send_long_message(
                message,
                html.escape(answer)
            )

            return

        await database.create_user(user_id)

        status = await message.answer(
            "✨ ASTRA анализирует запрос..."
        )

        answer = await ask_astra(
            user_id,
            user_text
        )

        await status.delete()

        await send_long_message(
            message,
            html.escape(answer)
        )

    except asyncio.CancelledError:

        raise

    except Exception as error:

        logger.exception(
            "Message processing failed"
        )

        clear_action(user_id)

        await message.answer(
            "⚠️ <b>Не удалось обработать запрос.</b>\n\n"
            "Попробуй ещё раз немного позже.\n\n"
            f"<i>{html.escape(str(error)[:300])}</i>"
        )


# ============================================================
# GLOBAL ERROR HANDLER
# ============================================================

@dp.errors()
async def global_error_handler(event):

    logger.exception(
        "Unhandled Telegram update error",
        exc_info=event.exception
    )

    return True


# ============================================================
# APPLICATION STARTUP
# ============================================================

async def main():

    logger.info(
        "Starting %s version %s",
        Config.NAME,
        Config.VERSION
    )

    await database.initialize()

    await http.start()

    try:

        await bot.delete_webhook(
            drop_pending_updates=True
        )

        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types()
        )

    finally:

        await http.close()

        await bot.session.close()

        logger.info(
            "NeAI ASTRA stopped"
        )


# ============================================================
# APPLICATION ENTRY POINT
# ============================================================

if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        logger.info(
            "Application stopped by user"
        )

    except Exception:

        logger.exception(
            "Fatal application error"
        )

        sys.exit(1)


# ============================================================
# END OF NeAI ASTRA 2.0
# ============================================================
