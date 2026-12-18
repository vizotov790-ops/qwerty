import os
import asyncio
import re
import time
import logging
import random
from urllib.parse import quote
from html import escape

import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.types import (Message, InlineKeyboardMarkup, InlineKeyboardButton,
                           CallbackQuery, ReplyKeyboardMarkup, KeyboardButton)
from aiogram.filters import Command, CommandStart
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("neai")

BOT_TOKEN = os.getenv("BOT_TOKEN", "СЮДА_ТОКЕН")

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# ---------------- Промпты ----------------

SYSTEM_PROMPT = (
    "Ты — Neai, умный и дружелюбный ИИ-помощник. Отвечай на русском языке, просто "
    "и по-человечески. Если просят решить пример или задачу — решай пошагово и всегда "
    "давай ответ. Если просят код — давай рабочий код. Объясняй понятно, с примерами. "
    "Не используй markdown-таблицы и символ #. Если не знаешь точно — честно скажи."
)

SEARCH_PROMPT = (
    "Ты — поисковый ассистент Neai. Тебе дали результаты веб-поиска. Составь краткий "
    "честный ответ (3-5 предложений) только на основе этих результатов. Пиши на русском."
)

IDEAS_PROMPT = (
    "Ты — генератор идей Neai. Отвечай только нумерованным списком идей, к каждой — "
    "одно короткое пояснение. Без вступлений."
)

DZ_PROMPT = (
    "Ты — умный репетитор Neai. Решай задание пошагово: сначала коротко что нужно "
    "сделать, затем решение по шагам, в конце — ответ со словом «Ответ:». Объясняй "
    "просто, как для школьника. Пиши на русском."
)

PHOTO_PROMPT = (
    "Ты — ассистент Neai для поиска по фото. Опиши кратко, что на изображении, затем "
    "дай 3-5 полезных фактов об этом. Если на фото текст или задание — перепиши его "
    "содержимое. Пиши на русском."
)

TRANSLATE_PROMPT = (
    "Ты — переводчик Neai. Переводи точно и естественно. Если язык не указан: русский "
    "текст переводи на английский, иностранный — на русский. В ответе только перевод."
)

# ---------------- Состояние ----------------

user_memory = {}
user_mode = {}
notes = {}
stats = {"users": set(), "messages": 0, "images": 0, "searches": 0}

IMG_SIZES = {"std": (1024, 1024), "wide": (1280, 720), "tall": (768, 1344)}

MAIN_BUTTONS = ["💬 Чат", "🔍 Поиск", "📸 По фото", "📚 ДЗ",
                "🖼 Картинка", "💡 Идеи", "🌍 Переводчик", "🌦 Погода",
                "📝 Заметки", "📊 Статистика", "❓ Помощь", "🧹 Сброс"]

BTN_TO_MODE = {
    "💬 Чат": "chat", "🔍 Поиск": "search", "📸 По фото": "photo",
    "📚 ДЗ": "dz", "🖼 Картинка": "image", "💡 Идеи": "ideas",
    "🌍 Переводчик": "translate", "🌦 Погода": "weather", "📝 Заметки": "notes",
}

MODES_INFO = {
    "chat": "💬 Режим чата. Просто пиши — я отвечу, посчитаю, объясню.",
    "search": "🔍 Режим поиска. Напиши запрос обычными словами.",
    "photo": "📸 Режим «По фото». Пришли картинку — распознаю и расскажу.",
    "dz": "📚 Режим ДЗ. Пришли фото задания или напиши условие — решу по шагам.",
    "image": "🖼 Режим картинок. Опиши, что нарисовать.",
    "ideas": "💡 Режим идей. Напиши тему — накидаю вариантов.",
    "translate": "🌍 Режим переводчика. Просто пиши текст — переведу.",
    "weather": "🌦 Режим погоды. Напиши город (например: Норильск).",
    "notes": "📝 Режим заметок. Пиши текст — сохраню. Кнопка «📝 Заметки» покажет список.",
}

MODE_EMOJI = {"chat": "💬", "search": "🔍", "photo": "📸", "dz": "📚", "image": "🖼",
              "ideas": "💡", "translate": "🌍", "weather": "🌦", "notes": "📝"}

WEATHER_CODES = {
    0: "☀️ Ясно", 1: "🌤 Преимущественно ясно", 2: "⛅️ Переменная облачность",
    3: "☁️ Облачно", 45: "🌫 Туман", 48: "🌫 Изморозь",
    51: "🌦 Морось", 53: "🌦 Морось", 55: "🌦 Морось",
    61: "🌧 Дождь", 63: "🌧 Дождь", 65: "🌧 Сильный дождь",
    71: "🌨 Снег", 73: "🌨 Снег", 75: "❄️ Сильный снег", 77: "🌨 Снежные зёрна",
    80: "🌦 Ливни", 81: "🌦 Ливни", 82: "⛈ Сильные ливни",
    85: "🌨 Снежные ливни", 86: "🌨 Снежные ливни",
    95: "⛈ Гроза", 96: "⛈ Гроза с градом", 99: "⛈ Сильная гроза с градом",
}


# ---------------- Оформление ----------------

def esc(s):
    return escape(str(s or ""))


def frame(title: str, emoji: str = "🧠") -> str:
    return ("╭─────────────────────╮\n"
            f"{emoji} <b>{esc(title)}</b>\n"
            "╰─────────────────────╯")


def divider() -> str:
    return "┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈"


def split_text(text: str, limit: int = 3800):
    if len(text) <= limit:
        return [text]
    parts, current = [], ""
    for word in text.split(" "):
        if len(current) + len(word) + 1 > limit:
            parts.append(current.strip())
            current = word
        else:
            current += " " + word
    if current.strip():
        parts.append(current.strip())
    return parts


def reply_menu() -> ReplyKeyboardMarkup:
    rows, row = [], []
    for b in MAIN_BUTTONS:
        row.append(KeyboardButton(b))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True,
                               input_field_placeholder="Напиши запрос или выбери кнопку 👇")


HELP_TEXT = (
    frame("Neai · Помощь", "❓") + "\n\n"
    "<b>Что я умею:</b>\n"
    "💬 <b>Чат</b> — вопросы, расчёты, объяснение тем, код\n"
    "🔍 <b>Поиск</b> — ищу в интернете и пересказываю суть + ссылки\n"
    "📸 <b>По фото</b> — распознаю, что на картинке\n"
    "📚 <b>ДЗ</b> — решаю домашку пошагово\n"
    "🖼 <b>Картинка</b> — генерирую изображение по описанию\n"
    "💡 <b>Идеи</b> — накидаю 7 идей по любой теме\n"
    "🌍 <b>Переводчик</b> — переведу на любой язык\n"
    "🌦 <b>Погода</b> — погода в любом городе\n"
    "📝 <b>Заметки</b> — запишу твои мысли\n\n"
    "<b>Команды:</b>\n"
    "/start — меню · /search, /image, /dz · /notes · /stats · /help"
)


# ---------------- ИИ через Pollinations ----------------

async def ask_ai(question: str, system: str = SYSTEM_PROMPT, retries: int = 2) -> str:
    url = "https://text.pollinations.ai/" + quote(question)
    params = {"system": system, "model": "openai"}
    for attempt in range(retries + 1):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params,
                                       timeout=aiohttp.ClientTimeout(total=90)) as resp:
                    if resp.status == 200:
                        text = (await resp.text()).strip()
                        if text:
                            return text
        except Exception as e:
            log.warning(f"AI attempt {attempt + 1} failed: {e}")
        if attempt < retries:
            await asyncio.sleep(2)
    return "⚠️ ИИ не отвечает — сервис перегружен. Попробуй через минуту."


async def ask_vision(question: str, image_url: str, system: str) -> str:
    payload = {
        "model": "openai",
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": question},
                {"type": "image_url", "image_url": {"url": image_url}},
            ],
        }],
    }
    for attempt in range(2):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "https://text.pollinations.ai/openai",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=120),
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return data["choices"][0]["message"]["content"].strip()
                    log.warning(f"Vision status {resp.status}")
        except Exception as e:
            log.warning(f"Vision attempt {attempt + 1} failed: {e}")
        await asyncio.sleep(2)
    return "⚠️ Не получилось разобрать фото. Попробуй ещё раз или отправь текстом."


async def get_telegram_photo_url(msg: Message) -> str | None:
    photo = msg.photo[-1] if msg.photo else (
        msg.document if msg.document and msg.document.mime_type and
        msg.document.mime_type.startswith("image/") else None)
    if not photo:
        return None
    file = await bot.get_file(photo.file_id)
    return f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file.file_path}"


# ---------------- Поиск (с защитой от ошибок) ----------------

BAD_DOMAINS = ("duckduckgo.com", "yandex.", "google.", "bing.com")


async def fetch_links(query: str):
    """Пытаемся DuckDuckGo Lite, при неудаче — HTML-версию, при неудаче — пусто."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    variants = [
        ("https://lite.duckduckgo.com/lite/", {"q": query}, "post"),
        ("https://html.duckduckgo.com/html/", {"q": query}, "post"),
        ("https://lite.duckduckgo.com/lite/?q=" + quote(query), None, "get"),
    ]
    for url, data, method in variants:
        try:
            async with aiohttp.ClientSession() as session:
                req = (session.post(url, data=data, headers=headers,
                                    timeout=aiohttp.ClientTimeout(total=15)) if method == "post"
                       else session.get(url, headers=headers,
                                        timeout=aiohttp.ClientTimeout(total=15)))
                async with req as resp:
                    if resp.status != 200:
                        continue
                    html = await resp.text()
            links = re.findall(r'rel="nofollow" href="([^"]+)"[^>]*class=.result-link.>(.*?)</a>', html)
            if not links:
                links = re.findall(r'class=.result__a.[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html)
            if not links:
                links = re.findall(r'<a[^>]+href="(http[^"]+)"[^>]*>(.*?)</a>', html)
            results, seen = [], set()
            for href, title in links:
                title = re.sub(r"<[^>]+>", "", title).strip()
                if not title or not href.startswith("http") or href in seen:
                    continue
                if any(d in href for d in BAD_DOMAINS):
                    continue
                seen.add(href)
                results.append({"title": title, "url": href})
                if len(results) >= 6:
                    break
            if results:
                return results
        except Exception as e:
            log.warning(f"Search variant failed: {e}")
    return []


async def smart_search(query: str) -> str:
    """Никогда не падает: в худшем случае честно сообщает, что поиска нет."""
    start = time.time()
    stats["searches"] += 1
    try:
        links = await fetch_links(query)
    except Exception as e:
        log.warning(f"smart_search: {e}")
        links = []

    parts = [frame(f"Поиск · {query[:30]}", "🔍"), ""]
    if links:
        try:
            sources = "\n".join([f"- {l['title']}: {l['url']}" for l in links])
            summary = await ask_ai(
                f"Результаты поиска по запросу «{query}»:\n{sources}\n\nОтветь на запрос: {query}",
                system=SEARCH_PROMPT,
            )
        except Exception:
            summary = ""
        if summary:
            parts += ["⚡️ <b>Краткий ответ</b>", esc(summary), "", divider(), ""]
        parts += ["🔗 <b>Ссылки:</b>", ""]
        for i, l in enumerate(links, 1):
            parts.append(f"{i}. <a href=\"{esc(l['url'])}\">{esc(l['title'][:60])}</a>")
        parts += ["", divider(), f"⏱ Найдено за {time.time() - start:.1f} сек · <i>Neai Search</i>"]
    else:
        parts += [
            "😕 Прямой поиск сейчас недоступен — сервис не отвечает.",
            "",
            "Не переживай, я всё равно помогу: напиши вопрос обычным сообщением в режиме "
            "💬 Чат — я отвечу по своим знаниям.",
            "",
            divider(),
            f"⏱ {time.time() - start:.1f} сек · <i>Neai Search</i>",
        ]
    return "\n".join(parts)


# ---------------- Картинки ----------------

def image_url(prompt: str, size: str = "std", seed: int | None = None) -> str:
    w, h = IMG_SIZES.get(size, IMG_SIZES["std"])
    url = f"https://image.pollinations.ai/prompt/{quote(prompt)}?width={w}&height={h}&nologo=true"
    if seed is not None:
        url += f"&seed={seed}"
    return url


async def do_image(msg: Message, prompt: str, size: str = "std", seed: int | None = None):
    if not prompt:
        await msg.answer("Опиши, что нарисовать: <i>кот-космонавт</i>")
        return
    wait = await msg.answer("🎨 Рисую…")
    url = image_url(prompt, size, seed)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("🎲 Ещё вариант", callback_data=f"img_more|{size}|{prompt[:60]}")],
        [InlineKeyboardButton("🖼 Широкая", callback_data=f"img_size|wide|{prompt[:60]}"),
         InlineKeyboardButton("📱 Постер", callback_data=f"img_size|tall|{prompt[:60]}")],
    ])
    try:
        await msg.answer_photo(photo=url, caption=frame("Neai · Картинка", "🎨") +
                               f"\n\n🖌 <i>{esc(prompt[:150])}</i>", reply_markup=kb)
        stats["images"] += 1
        await wait.delete()
    except Exception:
        await wait.edit_text(f"🖼 Картинка готова: {url}")


# ---------------- Погода ----------------

async def get_weather(city: str) -> str:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city, "count": 1, "language": "ru", "format": "json"},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                geo = await resp.json()
            if not geo.get("results"):
                return f"😕 Не нашёл город «{esc(city)}». Проверь название."
            g = geo["results"][0]
            async with session.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": g["latitude"], "longitude": g["longitude"],
                    "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
                    "daily": "temperature_2m_max,temperature_2m_min",
                    "timezone": "auto", "forecast_days": 1,
                },
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                w = await resp.json()
        cur, day = w["current"], w["daily"]
        desc = WEATHER_CODES.get(cur.get("weather_code", 0), "🌀 Неизвестно")
        return (
            frame(f"Погода · {g['name']}", "🌦") + "\n\n"
            f"{desc}\n\n"
            f"🌡 Температура: <b>{cur.get('temperature_2m')}°C</b> "
            f"(ощущается как {cur.get('apparent_temperature')}°C)\n"
            f"💧 Влажность: {cur.get('relative_humidity_2m')}%\n"
            f"💨 Ветер: {cur.get('wind_speed_10m')} км/ч\n"
            f"📈 Днём: до {day['temperature_2m_max'][0]}°C\n"
            f"📉 Ночью: до {day['temperature_2m_min'][0]}°C"
        )
    except Exception as e:
        log.warning(f"Weather failed: {e}")
        return "⚠️ Сервис погоды не отвечает. Попробуй позже."


# ---------------- Фото и ДЗ ----------------

async def analyze_photo(msg: Message, kind: str):
    wait = await msg.answer("📸 Разбираю фото…" if kind == "photo" else "📚 Решаю задание…")
    try:
        url = await get_telegram_photo_url(msg)
        if not url:
            await wait.edit_text("Пришли картинку, а не файл другого типа.")
            return
        question = "Опиши изображение" if kind == "photo" else "Реши задание на фото"
        answer = await ask_vision(question, url, PHOTO_PROMPT if kind == "photo" else DZ_PROMPT)
    except Exception:
        await wait.edit_text("⚠️ Не смог скачать фото. Попробуй ещё раз.")
        return
    await wait.delete()
    head = frame("Neai · Распознавание", "📸") if kind == "photo" else frame("Neai · Домашка", "📚")
    for chunk in split_text(head + "\n\n" + answer):
        await msg.answer(chunk)


async def do_dz_text(msg: Message, text: str):
    wait = await msg.answer("📚 Решаю…")
    answer = await ask_ai(f"Реши задание и объясни по шагам:\n{text}", system=DZ_PROMPT)
    await wait.delete()
    for chunk in split_text(frame("Neai · Домашка", "📚") + "\n\n" + answer):
        await msg.answer(chunk)


# ---------------- Хендлеры ----------------

@dp.message(CommandStart())
async def start(msg: Message):
    uid = msg.from_user.id
    user_memory[uid] = []
    user_mode[uid] = "chat"
    stats["users"].add(uid)
    await msg.answer(
        frame("Neai · Твой ИИ-помощник") + "\n\n"
        f"Привет, {esc(msg.from_user.first_name)}! Я — <b>Neai</b> 🤖\n\n"
        "💬 Поболтаем, посчитаю, объясню тему\n"
        "🔍 Найду инфу в интернете и перескажу суть\n"
        "📸 Распознаю, что на твоём фото\n"
        "📚 Помогу с домашкой — пошагово\n"
        "🖼 Нарисую картинку · 🌍 Переведу · 🌦 Погода\n"
        "📝 Запомню заметки\n\n"
        "👇 <b>Выбери кнопку внизу — или просто пиши:</b>",
        reply_markup=reply_menu()
    )
    log.info(f"User {uid} started bot")


@dp.message(Command("help"))
async def help_cmd(msg: Message):
    await msg.answer(HELP_TEXT, reply_markup=reply_menu())


@dp.message(Command("menu"))
async def menu_cmd(msg: Message):
    """Если кнопки вдруг пропали — эта команда возвращает их."""
    await msg.answer("🧭 Меню на месте:", reply_markup=reply_menu())


@dp.message(Command("notes"))
async def notes_cmd(msg: Message):
    user_notes = notes.get(msg.from_user.id, [])
    if not user_notes:
        await msg.answer("📝 Заметок пока нет. Режим «📝 Заметки» — напиши, сохраню.")
        return
    body = "\n".join([f"{i}. {esc(n[:150])}" for i, n in enumerate(user_notes[-20:], 1)])
    await msg.answer(f"📝 <b>Твои заметки:</b>\n\n{body}")


@dp.message(Command("stats"))
async def stats_cmd(msg: Message):
    await msg.answer(
        frame("Neai · Статистика", "📊") + "\n\n"
        f"👥 Пользователей: <b>{len(stats['users'])}</b>\n"
        f"💬 Сообщений: <b>{stats['messages']}</b>\n"
        f"🔍 Поисков: <b>{stats['searches']}</b>\n"
        f"🎨 Картинок: <b>{stats['images']}</b>"
    )


@dp.message(Command("search"))
async def search_cmd(msg: Message):
    query = msg.text.replace("/search", "").strip()
    if not query:
        user_mode[msg.from_user.id] = "search"
        await msg.answer("🔍 Режим поиска. Напиши запрос обычными словами.")
        return
    wait = await msg.answer("🔎 Ищу в интернете…")
    answer = await smart_search(query)
    await wait.delete()
    for chunk in split_text(answer):
        await msg.answer(chunk)


@dp.message(Command("image"))
async def image_cmd(msg: Message):
    await do_image(msg, msg.text.replace("/image", "").strip())


@dp.message(Command("dz"))
async def dz_cmd(msg: Message):
    user_mode[msg.from_user.id] = "dz"
    task = msg.text.replace("/dz", "").strip()
    if task:
        await do_dz_text(msg, task)
    else:
        await msg.answer(frame("Neai · Домашка", "📚") +
                         "\n\nСкинь <b>фото задания</b> или напиши условие текстом — решу по шагам.")


@dp.message(F.photo)
async def photo_handler(msg: Message):
    kind = "dz" if user_mode.get(msg.from_user.id) == "dz" else "photo"
    await analyze_photo(msg, kind)


@dp.callback_query(F.data.startswith("img_more"))
async def image_more(cb: CallbackQuery):
    _, size, prompt = cb.data.split("|", 2)
    await do_image(cb.message, prompt, size, seed=random.randint(1, 999999))
    await cb.answer()


@dp.callback_query(F.data.startswith("img_size"))
async def image_size(cb: CallbackQuery):
    _, size, prompt = cb.data.split("|", 2)
    await do_image(cb.message, prompt, size)
    await cb.answer()


@dp.message(F.text)
async def chat(msg: Message):
    uid = msg.from_user.id
    text = msg.text.strip()
    stats["messages"] += 1

    # --- Кнопки меню ---
    if text in MAIN_BUTTONS:
        if text == "❓ Помощь":
            await msg.answer(HELP_TEXT, reply_markup=reply_menu())
            return
        if text == "🧹 Сброс":
            user_memory[uid] = []
            await msg.answer("🧹 Память очищена!")
            return
        if text == "📊 Статистика":
            await stats_cmd(msg)
            return
        mode = BTN_TO_MODE[text]
        user_mode[uid] = mode
        await msg.answer(f"{MODE_EMOJI[mode]} <b>Режим переключён</b>\n\n{esc(MODES_INFO[mode])}")
        return

    mode = user_mode.get(uid, "chat")

    if mode == "image":
        await do_image(msg, text)
        return
    if mode == "search":
        wait = await msg.answer("🔎 Ищу в интернете…")
        answer = await smart_search(text)
        await wait.delete()
        for chunk in split_text(answer):
            await msg.answer(chunk)
        return
    if mode == "dz":
        await do_dz_text(msg, text)
        return
    if mode == "translate":
        wait = await msg.answer("🌍 Перевожу…")
        answer = await ask_ai(text, system=TRANSLATE_PROMPT)
        await wait.delete()
        await msg.answer(frame("Neai · Перевод", "🌍") + "\n\n" + esc(answer))
        return
    if mode == "weather":
        wait = await msg.answer("🌦 Смотрю погоду…")
        answer = await get_weather(text)
        await wait.delete()
        await msg.answer(answer)
        return
    if mode == "notes":
        notes.setdefault(uid, []).append(text)
        await msg.answer(f"📝 Записал: <i>«{esc(text[:100])}»</i>\n"
                         f"Всего заметок: <b>{len(notes[uid])}</b>")
        return
    if mode == "ideas":
        text = f"Придумай 7 креативных идей по теме: {text}"

    thinking = await msg.answer("🤔 Думаю…")

    mem = user_memory.setdefault(uid, [])
    context = "\n".join([f"Пользователь: {q}\nNeai: {a}" for q, a in mem[-6:]])
    full_question = (f"Контекст беседы:\n{context}\n\n" if context else "") + text

    system = IDEAS_PROMPT if mode == "ideas" else SYSTEM_PROMPT
    answer = await ask_ai(full_question, system=system)

    mem.append((text[:200], answer[:200]))
    await thinking.delete()
    for chunk in split_text(answer):
        await msg.answer(chunk)


# ---------------- Мини-веб-сервер (порт для Render) ----------------

async def run_web():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="Neai is running ✅"))
    port = int(os.getenv("PORT", 8000))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info(f"Веб-сервер слушает порт {port}")
    while True:
        await asyncio.sleep(3600)


# ---------------- Запуск ----------------

async def main():
    log.info("Neai запущен ✅")
    await asyncio.gather(
        run_web(),
        dp.start_polling(bot),
    )


if __name__ == "__main__":
    asyncio.run(main())

