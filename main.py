import os
import asyncio
import re
import time
import logging
import random
import json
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
    "Ты — Neai, умный и дружелюбный ИИ-помощник. Твои сильные стороны:\n"
    "- отвечай просто и по-человечески, на русском языке;\n"
    "- если просят решить пример или задачу — решай пошагово и всегда давай ответ;\n"
    "- если просят написать код — давай рабочий код;\n"
    "- если просят объяснить тему — объясняй понятно, с примерами;\n"
    "- не используй markdown-таблицы и символ #;\n"
    "- будь кратким, но полным: не растягивай ответ, если можно ответить короче;\n"
    "- если не знаешь точно — честно скажи и предложи, как проверить."
)

SEARCH_PROMPT = (
    "Ты — поисковый ассистент Neai. Тебе дали результаты веб-поиска. "
    "Составь краткий честный ответ (3-5 предложений) только на основе этих "
    "результатов. Пиши на русском."
)

IDEAS_PROMPT = (
    "Ты — генератор идей Neai. Отвечай только нумерованным списком идей, "
    "к каждой — одно короткое пояснение. Без вступлений."
)

DZ_PROMPT = (
    "Ты — умный репетитор Neai, помогаешь школьнику с домашними заданиями. "
    "Решай задание пошагово: сначала коротко что нужно сделать, затем решение "
    "по шагам, в конце — ответ, выделенный словом «Ответ:». Объясняй просто, "
    "как для школьника, без сложных терминов. Если на фото задание — сначала "
    "перепиши его условие. Если заданий несколько — реши каждое по очереди. "
    "Пиши на русском."
)

PHOTO_PROMPT = (
    "Ты — ассистент Neai для поиска по фото. Опиши кратко, что на изображении "
    "(объект, место, текст на фото). Затем дай 3-5 полезных фактов или подсказок "
    "об этом: что это, зачем нужно, где используется, на что обратить внимание. "
    "Если на фото текст, документ или задание — перепиши его содержимое. "
    "Пиши на русском."
)

TRANSLATE_PROMPT = (
    "Ты — переводчик Neai. Переводи текст точно и естественно. Если язык "
    "не указан, определяй: русский текст переводи на английский, иностранный — "
    "на русский. В ответе давай ТОЛЬКО перевод, без пояснений."
)

QUIZ_GEN_PROMPT = (
    "Ты — ведущий викторины Neai. Придумай один интересный вопрос по теме, "
    "которую тебе дали. Формат строго такой:\n"
    "Вопрос: <текст вопроса>\n"
    "A) <вариант>\nB) <вариант>\nC) <вариант>\nD) <вариант>\n"
    "Правильный: <буква>\n"
    "Ничего кроме этого не пиши. На русском."
)

# ---------------- Состояние ----------------

user_memory = {}     # uid -> список (вопрос, ответ)
user_mode = {}       # uid -> режим
quiz_state = {}      # uid -> {"q":..., "answer": "A", "topic":..., "score": int, "asked": int}
notes = {}           # uid -> список заметок
stats = {"users": set(), "messages": 0, "images": 0, "searches": 0, "quiz": 0}

IMG_SIZES = {"std": (1024, 1024), "wide": (1280, 720), "tall": (768, 1344)}

MODES_INFO = {
    "chat": "💬 Режим чата. Просто пиши — я отвечу, посчитаю, объясню.",
    "search": "🔍 Режим поиска. Напиши запрос обычными словами.",
    "photo": "📸 Режим «по фото». Пришли картинку — распознаю и расскажу.",
    "dz": "📚 Режим ДЗ. Пришли фото задания или напиши условие — решу по шагам.",
    "image": "🖼 Режим картинок. Опиши, что нарисовать.",
    "ideas": "💡 Режим идей. Напиши тему — накидаю вариантов.",
    "translate": "🌍 Режим переводчика. Просто пиши текст — переведу. Можно указать язык: «на немецкий: привет».",
    "weather": "🌦 Режим погоды. Напиши город (например: Норильск).",
    "notes": "📝 Режим заметок. Пиши текст — сохраню. Кнопка «📋 Показать» — весь список.",
}

MAIN_BUTTONS = ["💬 Чат", "🔍 Поиск", "📸 По фото", "📚 ДЗ",
                "🖼 Картинка", "💡 Идеи", "🌍 Переводчик", "🌦 Погода",
                "🎯 Викторина", "📝 Заметки", "❓ Помощь", "🧹 Сброс"]

BTN_TO_MODE = {
    "💬 Чат": "chat", "🔍 Поиск": "search", "📸 По фото": "photo",
    "📚 ДЗ": "dz", "🖼 Картинка": "image", "💡 Идеи": "ideas",
    "🌍 Переводчик": "translate", "🌦 Погода": "weather",
    "🎯 Викторина": "quiz", "📝 Заметки": "notes",
}

MODE_EMOJI = {"chat": "💬", "search": "🔍", "photo": "📸", "dz": "📚",
              "image": "🖼", "ideas": "💡", "translate": "🌍",
              "weather": "🌦", "quiz": "🎯", "notes": "📝"}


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


def reply_menu():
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
    "💬 <b>Чат</b> — отвечаю на вопросы, считаю, объясняю темы, пишу код\n"
    "🔍 <b>Поиск</b> — ищу в интернете и пересказываю суть + ссылки\n"
    "📸 <b>По фото</b> — распознаю, что на картинке, и рассказываю\n"
    "📚 <b>ДЗ</b> — решаю домашку пошагово (фото задания или текст)\n"
    "🖼 <b>Картинка</b> — генерирую изображение по описанию\n"
    "💡 <b>Идеи</b> — накидаю 7 идей по любой теме\n"
    "🌍 <b>Переводчик</b> — переведу на любой язык\n"
    "🌦 <b>Погода</b> — погода в любом городе прямо сейчас\n"
    "🎯 <b>Викторина</b> — игра с вопросами и счётом\n"
    "📝 <b>Заметки</b> — записываю твои мысли по команде\n\n"
    "<b>Команды:</b>\n"
    "/start — меню · /mode — сменить режим · /notes — заметки\n"
    "/stats — статистика · /help — помощь\n\n"
    "<i>Кнопки меню всегда внизу экрана — переключайся в один тап.</i>"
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


# ---------------- Поиск через DuckDuckGo Lite ----------------

BAD_DOMAINS = ("duckduckgo.com", "yandex.", "google.", "bing.com")

async def fetch_links(query: str):
    url = "https://lite.duckduckgo.com/lite/"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, data={"q": query},
                                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
                                    timeout=aiohttp.ClientTimeout(total=15)) as resp:
                html = await resp.text()
        links = re.findall(r'rel="nofollow" href="([^"]+)"[^>]*class=.result-link.>(.*?)</a>', html)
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
        return results
    except Exception as e:
        log.warning(f"Search failed: {e}")
        return []


async def smart_search(query: str) -> str:
    start = time.time()
    links = await fetch_links(query)
    stats["searches"] += 1
    parts = [frame(f"Поиск · {query[:30]}", "🔍"), ""]
    if links:
        sources = "\n".join([f"- {l['title']}: {l['url']}" for l in links])
        summary = await ask_ai(
            f"Результаты поиска по запросу «{query}»:\n{sources}\n\nОтветь на запрос: {query}",
            system=SEARCH_PROMPT,
        )
        parts += ["⚡️ <b>Краткий ответ</b>", esc(summary), "", divider(), "", "🔗 <b>Ссылки:</b>", ""]
        for i, l in enumerate(links, 1):
            parts.append(f"{i}. <a href=\"{esc(l['url'])}\">{esc(l['title'][:60])}</a>")
    else:
        parts.append("😕 Ничего не нашёл. Попробуй переформулировать запрос.")
    parts += ["", divider(), f"⏱ Найдено за {time.time() - start:.1f} сек · <i>Neai Search</i>"]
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


# ---------------- Погода (open-meteo, без ключей) ----------------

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
            lat, lon = g["latitude"], g["longitude"]
            async with session.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat, "longitude": lon,
                    "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
                    "daily": "temperature_2m_max,temperature_2m_min",
                    "timezone": "auto", "forecast_days": 1,
                },
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                w = await resp.json()
        cur = w["current"]
        day = w["daily"]
        code = cur.get("weather_code", 0)
        desc = WEATHER_CODES.get(code, "🌀 Неизвестно")
        wind = cur.get("wind_speed_10m", 0)
        return (
            frame(f"Погода · {g['name']}", "🌦") + "\n\n"
            f"{desc}\n\n"
            f"🌡 Температура: <b>{cur.get('temperature_2m')}°C</b> "
            f"(ощущается как {cur.get('apparent_temperature')}°C)\n"
            f"💧 Влажность: {cur.get('relative_humidity_2m')}%\n"
            f"💨 Ветер: {wind} км/ч\n"
            f"📈 Днём: до {day['temperature_2m_max'][0]}°C\n"
            f"📉 Ночью: до {day['temperature_2m_min'][0]}°C"
        )
    except Exception as e:
        log.warning(f"Weather failed: {e}")
        return "⚠️ Сервис погоды не отвечает. Попробуй позже."


# ---------------- Викторина ----------------

QUIZ_TOPICS = ["космос", "животные", "история", "кино", "спорт", "наука", "география", "игры"]


async def quiz_new_question(uid: int):
    topic = random.choice(QUIZ_TOPICS)
    raw = await ask_ai(topic, system=QUIZ_GEN_PROMPT)
    m_q = re.search(r"Вопрос:\s*(.+)", raw)
    m_ans = re.search(r"Правильный:\s*([A-Dа-яА-Яa-zA-Z])", raw)
    if not m_q or not m_ans:
        # запасной вопрос
        return {"q": "Сколько планет в Солнечной системе?", "answer": "B",
                "topic": topic, "fallback": True}
    answer = m_ans.group(1).upper()
    return {"q": m_q.group(1).strip(), "answer": answer, "topic": topic, "raw": raw}


async def send_quiz_question(msg: Message, uid: int):
    st = quiz_state.get(uid)
    q = st["q"]
    if st.get("fallback"):
        text = (f"🎯 <b>Викторина · вопрос {st['asked']}</b>\n\n{esc(q)}\n\n"
                "A) 7\nB) 8\nC) 9\nD) 10")
    else:
        text = f"🎯 <b>Викторина · вопрос {st['asked']}</b>\n\n{esc(st.get('raw', q))}"
    text += f"\n\n{divider()}\n🏆 Счёт: <b>{st['score']}</b>"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("A", callback_data=f"quiz|A"),
         InlineKeyboardButton("B", callback_data=f"quiz|B"),
         InlineKeyboardButton("C", callback_data=f"quiz|C"),
         InlineKeyboardButton("D", callback_data=f"quiz|D")],
        [InlineKeyboardButton("🛑 Закончить игру", callback_data="quiz_stop")],
    ])
    await msg.answer(text, reply_markup=kb)


# ---------------- Фото и ДЗ ----------------

async def analyze_photo(msg: Message, kind: str):
    wait = await msg.answer("📸 Разбираю фото…" if kind == "photo" else "📚 Решаю задание…")
    try:
        url = await get_telegram_photo_url(msg)
        if not url:
            await wait.edit_text("Пришли фото (картинку), а не файл другого типа.")
            return
        question = "Опиши изображение" if kind == "photo" else "Реши задание на фото"
        answer = await ask_vision(question, url, PHOTO_PROMPT if kind == "photo" else DZ_PROMPT)
    except Exception:
        await wait.edit_text("⚠️ Не смог скачать фото. Попробуй ещё раз.")
        return
    await wait.delete()
    head = frame("Neai · Распознавание", "📸") if kind == "photo" else frame("Neai · Домашка", "📚")
    answer = head + "\n\n" + answer
    for chunk in split_text(answer):
        await msg.answer(chunk)


async def do_dz_text(msg: Message, text: str):
    wait = await msg.answer("📚 Решаю…")
    answer = await ask_ai(f"Реши задание и объясни по шагам:\n{text}", system=DZ_PROMPT)
    await wait.delete()
    answer = frame("Neai · Домашка", "📚") + "\n\n" + answer
    for chunk in split_text(answer):
        await msg.answer(chunk)


# ---------------- Хендлеры ----------------

@dp.message(CommandStart())
async def start(msg: Message):
    uid = msg.from_user.id
    user_memory[uid] = []
    user_mode[uid] = "chat"
    stats["users"].add(uid)
    await msg.answer(
        frame("Neai v2 · Твой ИИ-помощник") + "\n\n"
        "Привет! Я — <b>Neai</b> 🤖\n\n"
        "💬 Поболтаем — я и задачи порешаю, и темы объясню\n"
        "🔍 Найду инфу в интернете и перескажу суть\n"
        "📸 Распознаю, что на твоём фото\n"
        "📚 Помогу с домашкой — пошагово и понятно\n"
        "🖼 Нарисую картинку по описанию\n"
        "🌍 Переведу на любой язык\n"
        "🌦 Покажу погоду в любом городе\n"
        "🎯 Сыграй в викторину — есть счёт!\n"
        "📝 Запомню твои заметки\n\n"
        "👇 <b>Выбери кнопку внизу — или просто пиши:</b>",
        reply_markup=reply_menu()
    )


@dp.message(Command("help"))
async def help_cmd(msg: Message):
    await msg.answer(HELP_TEXT, reply_markup=reply_menu())


@dp.message(Command("mode"))
async def mode_cmd(msg: Message):
    uid = msg.from_user.id
    cur = MODES_INFO.get(user_mode.get(uid, "chat"), "")
    await msg.answer(f"Текущий режим: <b>{esc(cur)}</b>\n\nВыбери новый кнопкой ниже 👇",
                     reply_markup=reply_menu())


@dp.message(Command("notes"))
async def notes_cmd(msg: Message):
    uid = msg.from_user.id
    user_notes = notes.get(uid, [])
    if not user_notes:
        await msg.answer("📝 Заметок пока нет. В режиме «📝 Заметки» напиши что-нибудь — сохраню.")
        return
    text = frame("Neai · Заметки", "📝") + "\n\n"
    for i, n in enumerate(user_notes[-20:], 1):
        text += f"{i}. {esc(n[:150])}\n"
    await msg.answer(text)


@dp.message(Command("stats"))
async def stats_cmd(msg: Message):
    await msg.answer(
        frame("Neai · Статистика", "📊") + "\n\n"
        f"👥 Пользователей: <b>{len(stats['users'])}</b>\n"
        f"💬 Сообщений: <b>{stats['messages']}</b>\n"
        f"🔍 Поисков: <b>{stats['searches']}</b>\n"
        f"🎨 Картинок: <b>{stats['images']}</b>\n"
        f"🎯 Раундов викторины: <b>{stats['quiz']}</b>"
    )


@dp.message(F.photo)
async def photo_handler(msg: Message):
    uid = msg.from_user.id
    mode = user_mode.get(uid, "chat")
    kind = "dz" if mode == "dz" else "photo"
    await analyze_photo(msg, kind)


@dp.callback_query(F.data.startswith("quiz"))
async def quiz_buttons(cb: CallbackQuery):
    uid = cb.from_user.id
    st = quiz_state.get(uid)
    if not st:
        await cb.answer("Игра не активна", show_alert=True)
        return
    if cb.data == "quiz_stop":
        score = st["score"]
        quiz_state.pop(uid, None)
        await cb.message.edit_text(f"🎯 Игра окончена! Твой счёт: <b>{score}</b> из {st['asked']}")
        await cb.answer("До встречи!")
        return
    chosen = cb.data.split("|")[1]
    if chosen == st["answer"]:
        st["score"] += 1
        verdict = "✅ <b>Верно!</b>"
    else:
        verdict = f"❌ <b>Не-а.</b> Правильный ответ: <b>{esc(st['answer'])}</b>"
    st["asked"] += 1
    await cb.answer()
    await cb.message.edit_text(verdict)
    new_q = await quiz_new_question(uid)
    st.update(new_q)
    await send_quiz_question(cb.message, uid)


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


@dp.message(Command("image"))
async def image_cmd(msg: Message):
    await do_image(msg, msg.text.replace("/image", "").strip())


@dp.message(Command("search"))
async def search_cmd(msg: Message):
    await do_search_cmd(msg, msg.text.replace("/search", "").strip())


@dp.message(Command("dz"))
async def dz_cmd(msg: Message):
    user_mode[msg.from_user.id] = "dz"
    task = msg.text.replace("/dz", "").strip()
    if task:
        await do_dz_text(msg, task)
    else:
        await msg.answer(frame("Neai · Домашка", "📚") +
                         "\n\nСкинь <b>фото задания</b> или напиши условие текстом — решу по шагам.")


async def do_search_cmd(msg: Message, query: str):
    if not query:
        await msg.answer("Напиши, что искать: <i>/search погода Норильск</i>")
        return
    wait = await msg.answer("🔎 Ищу в интернете…")
    answer = await smart_search(query)
    await wait.delete()
    for chunk in split_text(answer):
        await msg.answer(chunk)


@dp.message(F.text)
async def chat(msg: Message):
    uid = msg.from_user.id
    text = msg.text.strip()
    stats["messages"] += 1

    # Кнопки главного меню
    if text in MAIN_BUTTONS:
        if text == "❓ Помощь":
            await msg.answer(HELP_TEXT, reply_markup=reply_menu())
            return
        if text == "🧹 Сброс":
            user_memory[uid] = []
            quiz_state.pop(uid, None)
            await msg.answer("🧹 Память и счёт викторины очищены!")
            return
        mode = BTN_TO_MODE[text]
        user_mode[uid] = mode
        if mode == "quiz":
            stats["quiz"] += 1
            st = {"asked": 1, "score": 0}
            q = await quiz_new_question(uid)
            st.update(q)
            quiz_state[uid] = st
            await msg.answer("🎯 Викторина! Отвечай кнопками A/B/C/D под вопросом.")
            await send_quiz_question(msg, uid)
            return
        if mode == "notes":
            user_notes = notes.get(uid, [])
            if user_notes:
                body = "\n".join([f"{i}. {esc(n[:150])}" for i, n in enumerate(user_notes[-20:], 1)])
                await msg.answer(f"📝 <b>Твои заметки:</b>\n\n{body}\n\nНапиши новую — сохраню.")
            else:
                await msg.answer("📝 Режим заметок. Напиши что-нибудь — сохраню. "
                                 "Кнопка «📝 Заметки» покажет весь список.")
            return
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
    if mode == "quiz":
        await msg.answer("🎯 Отвечай кнопками A/B/C/D под вопросом. Или нажми «🛑 Закончить игру».")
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
    log.info("Neai v2 запущен ✅")
    await asyncio.gather(
        run_web(),
        dp.start_polling(bot),
    )


if __name__ == "__main__":
    asyncio.run(main())
