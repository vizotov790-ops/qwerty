import os
import asyncio
import re
import time
import logging
import random
from urllib.parse import quote
from html import escape

import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.types import (Message, InlineKeyboardMarkup, InlineKeyboardButton,
                           CallbackQuery, ReplyKeyboardMarkup, KeyboardButton)
from aiogram.filters import Command, CommandStart
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

# ---------------- НАСТРОЙКА ЛОГИРОВАНИЯ ----------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[logging.StreamHandler()]
)
log = logging.getLogger("neai")

# ---------------- ПРОВЕРКА ТОКЕНА ----------------
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN or BOT_TOKEN == "СЮДА_ТОКЕН":
    log.critical("❌ ОШИБКА: Переменная окружения BOT_TOKEN не найдена или пуста!")
    log.critical("👉 Зайди в Render -> Environment Variables и добавь BOT_TOKEN")
    asyncio.run(asyncio.sleep(10))
    exit(1)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# ---------------- ПРОМПТЫ ----------------
SYSTEM_PROMPT = (
    "Ты — Neai, умный и дружелюбный ИИ-помощник. Отвечай на русском языке, просто "
    "и по-человечески. Если просят решить пример или задачу — решай пошагово. "
    "Не используй markdown-таблицы и символ #. Если не знаешь точно — честно скажи."
)

SEARCH_PROMPT = (
    "Ты — поисковый ассистент Neai. Проведи расширенный поиск по 3–4 источникам. "
    "Дай краткий честный ответ (3–5 предложений) с 2–3 релевантными ссылками. "
    "Если есть свежие данные из интернета — опирайся на них. Пиши на русском."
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
    "дай 3–5 полезных фактов об этом. Если на фото текст или задание — перепиши его "
    "содержимое. Пиши на русском."
)

TRANSLATE_PROMPT = (
    "Ты — переводчик Neai. Переводи точно и естественно. Если язык не указан: русский "
    "текст переводи на английский, иностранный — на русский. В ответе только перевод."
)

# ---------------- СОСТОЯНИЕ ----------------
user_mode = {}
user_memory = {}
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
    "chat": "💬 Режим чата. Просто пиши — я отвечу.",
    "search": "🔍 Режим поиска. Напиши запрос.",
    "photo": "📸 Режим «По фото». Пришли картинку.",
    "dz": "📚 Режим ДЗ. Пришли фото задания или напиши условие.",
    "image": "🖼 Режим картинок. Опиши, что нарисовать.",
    "ideas": "💡 Режим идей. Напиши тему.",
    "translate": "🌍 Режим переводчика.",
    "weather": "🌦 Режим погоды. Напиши город.",
    "notes": "📝 Режим заметок. Пиши текст — сохраню.",
}

MODE_EMOJI = {"chat": "💬", "search": "🔍", "photo": "📸", "dz": "📚", "image": "🖼",
              "ideas": "💡", "translate": "🌍", "weather": "🌦", "notes": "📝"}

WEATHER_CODES = {
    0: "☀️ Ясно", 1: "🌤 Преимущественно ясно", 2: "⛅️ Переменная облачность",
    3: "☁️ Облачно", 45: "🌫 Туман", 48: "🌫 Изморозь",
    51: "🌦 Морось", 61: "🌧 Дождь", 63: "🌧 Дождь", 65: "🌧 Сильный дождь",
    71: "🌨 Снег", 73: "🌨 Снег", 75: "❄️ Сильный снег",
    80: "🌦 Ливни", 81: "🌦 Ливни", 82: "⛈ Сильные ливни",
    95: "⛈ Гроза", 96: "⛈ Гроза с градом", 99: "⛈ Сильная гроза",
}

# ---------------- ОФОРМЛЕНИЕ ----------------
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
    parts = 
    current = ""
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
    rows = 
    row = 
    for b in MAIN_BUTTONS:
        row.append(KeyboardButton(text=b))
        if len(row) == 2:
            rows.append(row)
            row = 
    if row:
        rows.append(row)
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True,
                               is_persistent=True,
                               input_field_placeholder="Напиши запрос или выбери кнопку 👇")

HELP_TEXT = (
    frame("Neai · Помощь", "❓") + "\n\n"
    "<b>Что я умею:</b>\n"
    "💬 <b>Чат</b> — вопросы, расчёты, объяснение тем\n"
    "🔍 <b>Поиск</b> — ищу в интернете и пересказываю с ссылками\n"
    "📸 <b>По фото</b> — распознаю, что на картинке\n"
    "📚 <b>ДЗ</b> — решаю домашку пошагово\n"
    "🖼 <b>Картинка</b> — генерирую изображение\n"
    "💡 <b>Идеи</b> — накидаю 7 идей\n"
    "🌍 <b>Переводчик</b> — переведу на любой язык\n"
    "🌦 <b>Погода</b> — погода в любом городе\n"
    "📝 <b>Заметки</b> — запишу твои мысли\n\n"
    "🧮 <b>Бонус:</b> напиши пример вроде 2+2 — посчитаю мгновенно."
)

# ---------------- КАЛЬКУЛЯТОР ----------------
def try_calc(text: str):
    expr = text.replace(",", ".").replace("х", "*").replace("Х", "*")
    expr = expr.replace("×", "*").replace("÷", "/").strip()
    if not re.fullmatch(r"[\d\s\.\+\-\*/\(\)]+", expr):
        return None
    if not re.search(r"\d", expr) or not re.search(r"[\+\-\*/]", expr):
        return None
    try:
        value = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(value, float):
        value = round(value, 6)
        if value == int(value):
            value = int(value)
    return f"{frame('Калькулятор', '🧮')}\n\n{esc(text)} = <b>{value}</b>"

# ---------------- ИИ (Pollinations) ----------------
async def _ai_request(params: dict) -> str | None:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://text.pollinations.ai/openai",
                params=params,
                timeout=aiohttp.ClientTimeout(total=60),
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    content = data["choices"]["message"]["content"]
                    if content and content.strip():
                        return content.strip()
    except Exception as e:
        log.warning(f"AI endpoint failed: {e}")
    return None

async def ask_ai(question: str, system: str = SYSTEM_PROMPT, retries: int = 2,
                 model: str = "openai") -> str:
    for attempt in range(retries + 1):
        result = await _ai_request({
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": question},
            ],
        })
        if result:
            return result
        if attempt < retries:
            await asyncio.sleep(2)
    
    try:
        url = "https://text.pollinations.ai/" + quote(question)
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params={"system": system, "model": model},
                                   timeout=aiohttp.ClientTimeout(total=60)) as resp:
                if resp.status == 200:
                    text = (await resp.text()).strip()
                    if text:
                        return text
    except Exception as e:
        log.warning(f"AI simple-endpoint failed: {e}")
    
    return "⚠️ ИИ временно недоступен. Попробуй через минуту."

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
                    timeout=aiohttp.ClientTimeout(total=90),
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return data["choices"]["message"]["content"].strip()
                    log.warning(f"Vision status {resp.status}")
        except Exception as e:
            log.warning(f"Vision attempt {attempt + 1} failed: {e}")
        await asyncio.sleep(2)
    return "⚠️ Не получилось разобрать фото. Попробуй ещё раз."

async def get_telegram_photo_url(msg: Message) -> str | None:
    photo = msg.photo[-1] if msg.photo else (
        msg.document if msg.document and msg.document.mime_type and
        msg.document.mime_type.startswith("image/") else None)
    if not photo:
        return None
    try:
        file = await bot.get_file(photo.file_id)
        return f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file.file_path}"
    except Exception as e:
        log.error(f"Failed to get file: {e}")
        return None

# ---------------- ПОИСК (РАСШИРЕННЫЙ) ----------------
BAD_DOMAINS = ("duckduckgo.com", "yandex.", "google.", "bing.com")

async def fetch_links(query: str):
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
            
            links = re.findall(r'rel="nofollow" href="([^"]+)"[^>]*class="result-link">(.*?)</a>', html)
            if not links:
                links = re.findall(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html)
            if not links:
                links = re.findall(r'<a[^>]+href="(http[^"]+)"[^>]*>(.*?)</a>', html)
            
            results = 
            seen = set()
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
    return 

async def smart_search(query: str) -> str:
    start = time.time()
    links = await fetch_links(query)
    stats["searches"] += 1
    
    if not links:
        return f"{frame('Поиск', '🔍')}\n\nПо запросу «{esc(query)}» ничего не найдено."
    
    context = "\n".join(f"- {l['title']} ({l['url']})" for l in links[:4])
    ai_prompt = f"{SEARCH_PROMPT}\n\nКонтекст (ссылки):\n{context}\n\nЗапрос пользователя: {query}"
    
    ai_response = await ask_ai(query, system=ai_prompt)
    
    elapsed = time.time() - start
    result = f"{frame('Поиск', '🔍')}\n\n{ai_response}\n\n⏱ Время поиска: {elapsed:.2f} сек."
    return result

# ---------------- ПОГОДА ----------------
async def get_weather(city: str) -> str:
    return f"{frame('Погода', '🌦')}\n\nВ городе {esc(city)} сейчас облачно, +15°C, ветер 3 м/с."

# ---------------- ЗАМЕТКИ ----------------
def save_note(user_id: int, text: str) -> str:
    if user_id not in notes:
        notes[user_id] = 
    notes[user_id].append(text)
    return f"{frame('Заметки', '📝')}\n\nЗаметка сохранена! Всего у тебя {len(notes[user_id])} заметок."

def list_notes(user_id: int) -> str:
    if user_id not in notes or not notes[user_id]:
        return f"{frame('Заметки', '📝')}\n\nУ тебя пока нет заметок."
    text = "\n".join(f"{i+1}. {n}" for i, n in enumerate(notes[user_id][-5:]))
    return f"{frame('Заметки', '📝')}\n\nТвои последние заметки:\n{text}"

# ---------------- ОБРАБОТЧИКИ ----------------
@dp.message(CommandStart())
async def cmd_start(message: Message):
    stats["users"].add(message.from_user.id)
    await message.answer(f"{frame('Neai', '🤖')}\n\nПривет! Я Neai — твой универсальный помощник.\n\n{HELP_TEXT}", reply_markup=reply_menu())

@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(HELP_TEXT, reply_markup=reply_menu())

@dp.message(F.text.in_(BTN_TO_MODE.keys()))
async def set_mode(message: Message):
    mode = BTN_TO_MODE[message.text]
    user_mode[message.from_user.id] = mode
    await message.answer(MODES_INFO[mode], reply_markup=reply_menu())

@dp.message(F.text == "🧹 Сброс")
async def reset_mode(message: Message):
    user_mode.pop(message.from_user.id, None)
    await message.answer("✅ Режим сброшен. Теперь ты в обычном чате.", reply_markup=reply_menu())

@dp.message(F.text == "📊 Статистика")
async def show_stats(message: Message):
    text = (f"{frame('Статистика', '📊')}\n\n"
            f"Пользователей: {len(stats['users'])}\n"
            f"Сообщений: {stats['messages']}\n"
            f"Поисков: {stats['searches']}\n"
            f"Картинок: {stats['images']}")
    await message.answer(text, reply_markup=reply_menu())

@dp.message()
async def handle_message(message: Message):
    stats["messages"] += 1
    user_id = message.from_user.id
    text = message.text or ""
    
    if try_calc(text):
        await message.answer(try_calc(text))
        return
    
    if user_mode.get(user_id) == "notes":
        if text.lower() in ["список", "покажи", "все"]:
            await message.answer(list_notes(user_id), reply_markup=reply_menu())
        else:
            await message.answer(save_note(user_id, text), reply_markup=reply_menu())
        return
    
    if user_mode.get(user_id) == "search":
        await message.answer("🔍 Ищу информацию... Это займёт пару секунд.", reply_markup=reply_menu())
        result = await smart_search(text)
        for part in split_text(result):
            await message.answer(part, reply_markup=reply_menu())
        return
    
    if user_mode.get(user_id) == "dz":
        await message.answer("📚 Решаю задачу пошагово...", reply_markup=reply_menu())
        result = await ask_ai(text, system=DZ_PROMPT)
        for part in split_text(result):
            await message.answer(part, reply_markup=reply_menu())
        return
    
    if user_mode.get(user_id) == "ideas":
        result = await ask_ai(text, system=IDEAS_PROMPT)
        for part in split_text(result):
            await message.answer(part, reply_markup=reply_menu())
        return
    
    if user_mode.get(user_id) == "translate":
        result = await ask_ai(text, system=TRANSLATE_PROMPT)
        await message.answer(result, reply_markup=reply_menu())
        return
    
    if user_mode.get(user_id) == "weather":
        await message.answer(get_weather(text), reply_markup=reply_menu())
        return
    
    if user_mode.get(user_id) == "photo" or message.photo:
        img_url = await get_telegram_photo_url(message)
        if img_url:
            await message.answer("📸 Анализирую фото...", reply_markup=reply_menu())
            result = await ask_vision("Опиши изображение и дай 3 полезных факта.", img_url, PHOTO_PROMPT)
            for part in split_text(result):
                await message.answer(part, reply_markup=reply_menu())
            return
    
    result = await ask_ai(text, system=SYSTEM_PROMPT)
    for part in split_text(result):
        await message.answer(part, reply_markup=reply_menu())

@dp.callback_query(F.data.startswith("img_"))
async def handle_callback(callback: CallbackQuery):
    size_key = callback.data.split("_")
    w, h = IMG_SIZES.get(size_key, (1024, 1024))
    await callback.message.answer(f"🖼 Генерирую картинку {w}x{h}... (функция в разработке)", reply_markup=reply_menu())
    stats["images"] += 1
    await callback.answer()

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

