# -*- coding: utf-8 -*-
# NeAI v4.0 — мощный Telegram-бот: ИИ-ассистент, мультипоиск, погода без ключей,
# калькулятор, картинки, заметки, курс валют, факты, статистика.
# Готов к деплою на Render (python main.py), токен — из переменной окружения BOT_TOKEN.

import os
import io
import re
import json
import math
import time
import asyncio
import aiohttp
from datetime import datetime
from typing import Dict, List, Optional

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import (InlineKeyboardMarkup, InlineKeyboardButton,
                           BufferedInputFile)
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

# ============ КОНФИГУРАЦИЯ ============
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("NeAI: BOT_TOKEN not found in environment!")

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

NOTES_FILE = "user_notes.json"
STATS_FILE = "user_stats.json"

# ============ ХРАНИЛИЩЕ ============
user_states: Dict[int, str] = {}
chat_history: Dict[int, List[dict]] = {}
user_notes: Dict[int, List[str]] = {}
user_stats: Dict[int, dict] = {}

def load_json(path: str, default: dict) -> dict:
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return default

def save_json(path: str, data: dict):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:
        pass

user_notes = {int(k): v for k, v in load_json(NOTES_FILE, {}).items()}
user_stats = {int(k): v for k, v in load_json(STATS_FILE, {}).items()}

def bump_stat(uid: int, kind: str):
    st = user_stats.setdefault(uid, {"total": 0})
    st[kind] = st.get(kind, 0) + 1
    st["total"] += 1
    save_json(STATS_FILE, user_stats)

def add_note(uid: int, text: str):
    user_notes.setdefault(uid, []).append(text)
    save_json(NOTES_FILE, user_notes)

def add_history(uid: int, role: str, content: str, limit: int = 10):
    hist = chat_history.setdefault(uid, [])
    hist.append({"role": role, "content": content})
    if len(hist) > limit:
        chat_history[uid] = hist[-limit:]

def html_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

# ============ БЕЗОПАСНАЯ ОТПРАВКА ============
async def safe_send(message: types.Message, text: str, keyboard=None):
    try:
        await message.answer(text, reply_markup=keyboard)
    except Exception:
        try:
            await message.answer(text)
        except Exception:
            pass

async def safe_edit(callback: types.CallbackQuery, text: str, keyboard=None):
    try:
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception:
        try:
            await callback.message.answer(text, reply_markup=keyboard)
        except Exception:
            pass

def cut(text: str, limit: int = 3800) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n\n…ответ слишком длинный, обрезан."

# ============ КЛАВИАТУРЫ ============
def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🤖 ИИ-ассистент", callback_data="ai"),
         InlineKeyboardButton(text="🔍 Поиск", callback_data="search")],
        [InlineKeyboardButton(text="🌤 Погода", callback_data="weather"),
         InlineKeyboardButton(text="🧮 Калькулятор", callback_data="calc")],
        [InlineKeyboardButton(text="🎨 Картинки", callback_data="image"),
         InlineKeyboardButton(text="📝 Заметки", callback_data="notes")],
        [InlineKeyboardButton(text="💱 Курс валют", callback_data="rates"),
         InlineKeyboardButton(text="🎲 Факт дня", callback_data="fact")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="stats"),
         InlineKeyboardButton(text="ℹ️ Помощь", callback_data="help")],
        [InlineKeyboardButton(text="🔙 Обновить меню", callback_data="menu")],
    ])

def back_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 В меню", callback_data="menu")],
    ])

# ============ СЕТЕВАЯ ЗАГРУЗКА ============
async def http_get_json(url: str, params: dict = None, timeout: int = 12):
    async with aiohttp.ClientSession() as session:
        async with session.get(url, params=params, timeout=timeout) as resp:
            return await resp.json(content_type=None)

async def http_get_text(url: str, params: dict = None, timeout: int = 12):
    async with aiohttp.ClientSession() as session:
        async with session.get(url, params=params, timeout=timeout) as resp:
            return await resp.text()

# ============ ИИ-АССИСТЕНТ (Pollinations, бесплатно, без ключей) ============
SYSTEM_PROMPT = (
    "Ты — Нейро, ядро Telegram-бота NeAI. Умный, быстрый и полезный ассистент. "
    "Отвечай на языке пользователя, по умолчанию на русском. "
    "Кратко и по делу: 1-3 абзаца или компактный список, максимум 300 слов. "
    "Начинай с сути. Не выдумывай факты: если не уверен — скажи прямо. "
    "Не используй markdown-символы *, _, ` в ответах — пиши обычным текстом, "
    "структуру делай абзацами, списками со значками и заголовками."
)

async def ask_ai(uid: int, user_text: str) -> str:
    add_history(uid, "user", user_text)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += chat_history.get(uid, [])[-10:]
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://text.pollinations.ai/openai",
                json={"model": "openai", "messages": messages},
                timeout=45,
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    if content:
                        add_history(uid, "assistant", content[:1000])
                        return content.strip()
    except Exception:
        pass
    # Резервный вариант: простой GET-эндпоинт
    try:
        import urllib.parse
        url = "https://text.pollinations.ai/" + urllib.parse.quote(user_text)
        text = await http_get_text(url, params={"model": "openai", "system": SYSTEM_PROMPT}, timeout=45)
        if text and len(text) > 2:
            add_history(uid, "assistant", text[:1000])
            return text.strip()
    except Exception:
        pass
    return "ИИ сейчас недоступен, попробуй ещё раз через минуту."

# ============ ПОИСК: DuckDuckGo + Википедия RU ============
async def search_ddg(query: str) -> str:
    try:
        data = await http_get_json("https://api.duckduckgo.com/",
                                   {"q": query, "format": "json", "no_html": 1, "skip_disambig": 1})
        parts = []
        if data.get("Heading"):
            parts.append(f"<b>{html_escape(str(data['Heading']))}</b>")
        if data.get("AbstractText"):
            parts.append(f"📜 {html_escape(data['AbstractText'][:400])}")
        if data.get("AbstractSource"):
            parts.append(f"<i>Источник: {html_escape(data['AbstractSource'])}</i>")
        count = 0
        for topic in (data.get("RelatedTopics") or []):
            if count >= 3:
                break
            if isinstance(topic, dict) and topic.get("Text"):
                count += 1
                parts.append(f"• {html_escape(topic['Text'][:180])}")
        if parts:
            return "\n".join(parts)
    except Exception:
        pass
    return ""

async def search_wiki(query: str) -> str:
    try:
        data = await http_get_json(
            "https://ru.wikipedia.org/w/api.php",
            {"action": "query", "list": "search", "srsearch": query,
             "format": "json", "srlimit": 3, "origin": "*"})
        hits = data.get("query", {}).get("search", [])
        if not hits:
            return ""
        clean = re.compile(r"<[^>]+>")
        lines = ["<b>📘 Википедия:</b>"]
        for h in hits:
            title = h.get("title", "")
            snippet = clean.sub("", h.get("snippet", "")).replace("&quot;", '"').replace("&amp;", "&")
            lines.append(f"• <b>{html_escape(title)}</b> — {html_escape(snippet)[:200]}…")
        return "\n".join(lines)
    except Exception:
        return ""

async def multi_search(query: str) -> str:
    ddg_task = asyncio.create_task(search_ddg(query))
    wiki_task = asyncio.create_task(search_wiki(query))
    ddg_res, wiki_res = await asyncio.gather(ddg_task, wiki_task)
    blocks = [f"<b>🔍 Результаты по запросу:</b> <i>{html_escape(query)}</i>", ""]
    if ddg_res:
        blocks += [ddg_res, ""]
    if wiki_res:
        blocks += [wiki_res, ""]
    if len(blocks) <= 3:
        blocks.append("Ничего не нашёл. Попробуй переформулировать запрос.")
    return cut("\n".join(blocks).strip())

# ============ ПОГОДА: Open-Meteo (без ключа) + wttr.in как резерв ============
WEATHER_CODES = {
    0: "☀️ Ясно", 1: "🌤 Преимущественно ясно", 2: "⛅ Переменная облачность",
    3: "☁️ Пасмурно", 45: "🌫 Туман", 48: "🌫 Изморозь",
    51: "🌦 Морось", 53: "🌦 Морось", 55: "🌧 Сильная морось",
    56: "🌧 Ледяная морось", 57: "🌧 Ледяная морось",
    61: "🌦 Слабый дождь", 63: "🌧 Дождь", 65: "🌧 Сильный дождь",
    66: "🌧 Ледяной дождь", 67: "🌧 Ледяной дождь",
    71: "🌨 Слабый снег", 73: "🌨 Снег", 75: "❄️ Сильный снег", 77: "🌨 Снежные зёрна",
    80: "🌦 Ливень", 81: "🌧 Ливень", 82: "⛈ Сильный ливень",
    85: "🌨 Снежный ливень", 86: "❄️ Сильный снежный ливень",
    95: "⛈ Гроза", 96: "⛈ Гроза с градом", 99: "⛈ Сильная гроза с градом",
}

def wind_dir(deg: int) -> str:
    names = ["северный", "северо-восточный", "восточный", "юго-восточный",
             "южный", "юго-западный", "западный", "северо-западный"]
    return names[round(deg / 45) % 8]

async def weather_open_meteo(city: str) -> Optional[str]:
    try:
        geo = await http_get_json(
            "https://geocoding-api.open-meteo.com/v1/search",
            {"name": city, "count": 1, "language": "ru", "format": "json"})
        results = geo.get("results") or []
        if not results:
            return None
        g = results[0]
        lat, lon = g["latitude"], g["longitude"]
        place = g.get("name", city)
        region = g.get("admin1", "")
        country = g.get("country", "")
        data = await http_get_json(
            "https://api.open-meteo.com/v1/forecast",
            {"latitude": lat, "longitude": lon,
             "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,wind_direction_10m",
             "daily": "temperature_2m_max,temperature_2m_min",
             "timezone": "auto", "forecast_days": 1})
        cur = data.get("current", {})
        daily = data.get("daily", {})
        code = cur.get("weather_code", 0)
        desc = WEATHER_CODES.get(code, "🌀 Непогода")
        t = cur.get("temperature_2m")
        feels = cur.get("apparent_temperature")
        hum = cur.get("relative_humidity_2m")
        wind = cur.get("wind_speed_10m")
        wdir = wind_dir(cur.get("wind_direction_10m", 0))
        tmax = (daily.get("temperature_2m_max") or [None])[0]
        tmin = (daily.get("temperature_2m_min") or [None])[0]
        title = place
        if region:
            title += f", {region}"
        if country:
            title += f" ({country})"
        return (
            f"🌤 <b>Погода: {html_escape(title)}</b>\n\n"
            f"{desc}\n"
            f"🌡 Температура: <b>{t}°C</b>\n"
            f"🤔 Ощущается как: {feels}°C\n"
            f"💧 Влажность: {hum}%\n"
            f"💨 Ветер: {wind} км/ч, {wdir}\n"
            f"📈 Днём до: {tmax}°C\n"
            f"📉 Ночью до: {tmin}°C"
        )
    except Exception:
        return None

async def weather_wttr(city: str) -> Optional[str]:
    try:
        text = await http_get_text(f"https://wttr.in/{city}?format=j1", timeout=15)
        data = json.loads(text)
        cur = data["current_condition"][0]
        t = cur["temp_C"]
        feels = cur["FeelsLikeC"]
        hum = cur["humidity"]
        wind = cur["windspeedKmph"]
        desc = cur.get("lang_ru", [{}])[0].get("value", cur.get("weatherDesc", [{}])[0].get("value", ""))
        return (
            f"🌤 <b>Погода (резервный источник):</b>\n\n"
            f"{html_escape(desc)}\n"
            f"🌡 Температура: <b>{t}°C</b>\n"
            f"🤔 Ощущается как: {feels}°C\n"
            f"💧 Влажность: {hum}%\n"
            f"💨 Ветер: {wind} км/ч"
        )
    except Exception:
        return None

async def get_weather(city: str) -> str:
    res = await weather_open_meteo(city)
    if res:
        return res
    res = await weather_wttr(city)
    if res:
        return res
    return "Не смог определить погоду. Проверь название города, например: <b>погода Норильск</b>"

# ============ КАЛЬКУЛЯТОР ============
CALC_ALLOWED = re.compile(r'^[0-9+\-*/().,\s^%eπsin coqrtlgxdpi]*$', re.IGNORECASE)

def calc_expr(expr: str):
    expr = expr.replace(",", ".").replace("х", "*").replace("×", "*")
    expr = expr.replace(":", "/").replace("^", "**").replace("π", "math.pi")
    if not re.fullmatch(r'[0-9+\-*/().\s%e]|math\.pi|math\.sqrt|math\.log|math\.log10|math\.sin|math\.cos|math\.tan|math\.factorial', expr.replace(" ", "")) and not re.fullmatch(r'[0-9+\-*/().\s%]*', expr.replace("math.pi", "")):
        # мягкая проверка: разрешаем слова функций math.*
        if not re.fullmatch(r"[0-9+\-*/().\s%]|math\.[a-z0-9_]+", expr.replace(" ", "").replace("math.pi", "X").replace("math.sqrt", "Y").replace("math.log", "Z").replace("math.sin", "S").replace("math.cos", "C").replace("math.tan", "T").replace("math.factorial", "F").replace("math.log10", "L")):
            raise ValueError("Недопустимые символы")
    names = {k: getattr(math, k) for k in ("sqrt", "log", "log10", "sin", "cos", "tan", "factorial")}
    names["pi"] = math.pi
    names["e"] = math.e
    return eval(expr, {"__builtins__": {}, "math": math}, names)  # noqa: S307

# ============ КАРТИНКИ (Pollinations, бесплатно) ============
async def generate_image(description: str):
    import urllib.parse
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(description)
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=90) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    if len(data) > 1000:
                        return BufferedInputFile(data, filename="neai_art.jpg")
    except Exception:
        pass
    return None

# ============ КУРС ВАЛЮТ (open.er-api.com, без ключа) ============
async def get_rates(amount: float, from_cur: str, to_cur: str) -> str:
    from_cur, to_cur = from_cur.upper(), to_cur.upper()
    try:
        data = await http_get_json(f"https://open.er-api.com/v6/latest/{from_cur}")
        rates = data.get("rates", {})
        if to_cur not in rates:
            return f"Не знаю валюту <b>{html_escape(to_cur)}</b>. Попробуй: USD, EUR, RUB, KZT, CNY, GBP, JPY."
        result = amount * rates[to_cur]
        date = data.get("time_last_update_utc", "")[:16]
        return (
            f"💱 <b>{amount} {from_cur} = {round(result, 4)} {to_cur}</b>\n\n"
            f"<i>Курс ЦБ-агрегатора, обновлён {html_escape(date)}</i>\n"
            f"Полезно: 1 {from_cur} = {round(rates[to_cur], 4)} {to_cur}"
        )
    except Exception:
        return "Сервис курсов валют недоступен, попробуй позже."

# ============ ФАКТ ДНЯ ============
async def get_fact() -> str:
    try:
        data = await http_get_json("https://uselessfacts.jsph.pl/api/v2/facts/random",
                                   params={"language": "ru"})
        return "🎲 <b>Факт:</b>\n\n" + html_escape(data.get("text", ""))
    except Exception:
        return "Факт-сервис недоступен, попробуй позже."

# ============ ХЕНДЛЕРЫ: КОМАНДЫ ============
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user_states.pop(message.from_user.id, None)
    name = html_escape(message.from_user.first_name or "друг")
    bump_stat(message.from_user.id, "start")
    await safe_send(message,
        f"👋 Привет, <b>{name}</b>! Я <b>NeAI v4.0</b> — умный бот.\n\n"
        "Что я умею:\n"
        "• 🤖 <b>ИИ-ассистент</b> — отвечает на любые вопросы\n"
        "• 🔍 <b>Поиск</b> — DuckDuckGo + Википедия сразу\n"
        "• 🌤 <b>Погода</b> — точный прогноз без ключей\n"
        "• 🧮 <b>Калькулятор</b> — выражения любой сложности\n"
        "• 🎨 <b>Картинки</b> — генерация по описанию\n"
        "• 📝 <b>Заметки</b> — сохраняются на сервере\n"
        "• 💱 <b>Курс валют</b> — по живому курсу\n"
        "• 🎲 <b>Факт дня</b> — случайный интересный факт\n\n"
        "Выбери кнопку в меню или напиши мне что-нибудь!",
        keyboard=main_menu())

@dp.message(Command("menu"))
async def cmd_menu(message: types.Message):
    user_states.pop(message.from_user.id, None)
    await safe_send(message, "📋 <b>Главное меню:</b>", keyboard=main_menu())

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await safe_send(message,
        "ℹ️ <b>Как пользоваться NeAI</b>\n\n"
        "🤖 Просто напиши вопрос — ответит ИИ-ассистент.\n"
        "🔍 <b>найди ...</b> — поиск по DuckDuckGo и Википедии.\n"
        "🌤 <b>погода Город</b> — погода (например: погода Норильск).\n"
        "🧮 <b>посчитай (2+3)*4</b> — калькулятор, работает везде.\n"
        "🎨 <b>нарисуй описание</b> — генерация картинки.\n"
        "📝 <b>заметка текст</b> — сохранить; «заметки» — показать список.\n"
        "💱 <b>100 usd to rub</b> — курс валют.\n"
        "🎲 «факт» — случайный интересный факт.\n"
        "📊 /stats — твоя статистика.\n"
        "Все кнопки продублированы в меню ниже.",
        keyboard=main_menu())

@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    uid = message.from_user.id
    st = user_stats.get(uid, {})
    total = st.get("total", 0)
    filled = min(10, max(1, total // 5))
    bar = "▓" * filled + "░" * (10 - filled)
    await safe_send(message,
        f"📊 <b>Твоя статистика</b>\n\n"
        f"Всего запросов: <b>{total}</b>\n"
        f"Запросов к ИИ: {st.get('ai', 0)}\n"
        f"Поисков: {st.get('search', 0)}\n"
        f"Погод: {st.get('weather', 0)}\n"
        f"Картинок: {st.get('image', 0)}\n"
        f"Заметок: {len(user_notes.get(uid, []))}\n\n"
        f"Активность: {bar}",
        keyboard=back_menu())

# ============ ХЕНДЛЕРЫ: КНОПКИ ============
@dp.callback_query(F.data == "menu")
async def cb_menu(callback: types.CallbackQuery):
    user_states.pop(callback.from_user.id, None)
    await safe_edit(callback, "📋 <b>Главное меню:</b>", keyboard=main_menu())
    await callback.answer()

@dp.callback_query(F.data.in_({"ai", "search", "calc", "weather", "image", "notes", "rates", "fact", "help", "stats"}))
async def cb_mode(callback: types.CallbackQuery):
    uid = callback.from_user.id
    data = callback.data
    if data == "ai":
        user_states[uid] = "ai"
        await safe_edit(callback, "🤖 <b>ИИ-ассистент активен.</b>\n\nНапиши любой вопрос — отвечу с памятью диалога.", keyboard=back_menu())
    elif data == "search":
        user_states[uid] = "search"
        await safe_edit(callback, "🔍 <b>Режим поиска.</b>\n\nНапиши запрос — ищу в DuckDuckGo и Википедии одновременно.", keyboard=back_menu())
    elif data == "calc":
        user_states[uid] = "calc"
        await safe_edit(callback, "🧮 <b>Калькулятор.</b>\n\nНапиши выражение: <code>(2+3)*4</code>, <code>2^10</code>, <code>sqrt(144)</code>.", keyboard=back_menu())
    elif data == "weather":
        user_states[uid] = "weather"
        await safe_edit(callback, "🌤 <b>Погода.</b>\n\nНапиши название города, например: <i>Норильск</i>.", keyboard=back_menu())
    elif data == "image":
        user_states[uid] = "image"
        await safe_edit(callback, "🎨 <b>Генерация картинок.</b>\n\nОпиши, что нарисовать: <i>кот-космонавт, акварель</i>.", keyboard=back_menu())
    elif data == "notes":
        await show_notes(callback)
    elif data == "rates":
        user_states[uid] = "rates"
        await safe_edit(callback, "💱 <b>Курс валют.</b>\n\nНапиши: <code>100 usd to rub</code> или <code>500 rub to kzt</code>.", keyboard=back_menu())
    elif data == "fact":
        bump_stat(uid, "fact")
        await safe_edit(callback, "🎲 Запрашиваю факт...")
        await safe_send(callback.message, await get_fact(), keyboard=back_menu())
    elif data == "help":
        await safe_edit(callback,
            "ℹ️ <b>Подсказки</b>\n\n"
            "• Просто пиши текст — сработает ИИ.\n"
            "• <b>найди ...</b> — поиск.\n"
            "• <b>погода Город</b> — погода.\n"
            "• <b>посчитай ...</b> — калькулятор.\n"
            "• <b>нарисуй ...</b> — картинка.\n"
            "• <b>заметка ...</b> — заметка.\n"
            "• <b>100 usd to rub</b> — курс валют.",
            keyboard=back_menu())
    elif data == "stats":
        st = user_stats.get(uid, {})
        await safe_edit(callback, f"📊 Запросов всего: <b>{st.get('total', 0)}</b>", keyboard=back_menu())
    await callback.answer()

@dp.callback_query(F.data == "notes_add")
async def cb_notes_add(callback: types.CallbackQuery):
    user_states[callback.from_user.id] = "notes_add"
    await safe_edit(callback, "📝 Напиши текст заметки — сохраню:")
    await callback.answer()

@dp.callback_query(F.data == "notes_clear")
async def cb_notes_clear(callback: types.CallbackQuery):
    user_notes[callback.from_user.id] = []
    save_json(NOTES_FILE, user_notes)
    await safe_edit(callback, "🗑 Все заметки удалены.", keyboard=back_menu())
    await callback.answer()

async def show_notes(callback: types.CallbackQuery):
    uid = callback.from_user.id
    notes = user_notes.get(uid, [])
    if not notes:
        text = "📝 Заметок пока нет. Нажми «➕ Добавить» или напиши: <i>заметка купить хлеб</i>"
    else:
        lines = [f"<b>📝 Твои заметки ({len(notes)}):</b>", ""]
        for i, n in enumerate(notes[-15:], 1):
            lines.append(f"{i}. {html_escape(n[:120])}")
        text = "\n".join(lines)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить заметку", callback_data="notes_add"),
         InlineKeyboardButton(text="🗑 Очистить", callback_data="notes_clear")],
        [InlineKeyboardButton(text="🔙 В меню", callback_data="menu")],
    ])
    await safe_edit(callback, text, keyboard=kb)
    await callback.answer()

# ============ ГЛАВНЫЙ ТЕКСТОВЫЙ ХЕНДЛЕР ============
@dp.message(F.text)
async def handle_text(message: types.Message):
    uid = message.from_user.id
    text = (message.text or "").strip()
    state = user_states.get(uid, "ai")
    low = text.lower()

    # Калькулятор работает в любом режиме
    if low.startswith("посчитай ") or low.startswith("calc ") or (state == "calc"):
        expr = text
        for prefix in ("посчитай ", "calc ", "посчитать "):
            if low.startswith(prefix):
                expr = text[len(prefix):]
                break
        try:
            result = calc_expr(expr)
            pretty = f"{result:,.4f}".rstrip("0").rstrip(".") if isinstance(result, float) else str(result)
            bump_stat(uid, "calc")
            await safe_send(message, f"🧮 <code>{html_escape(expr)}</code>\n\n= <b>{pretty}</b>")
        except Exception:
            await safe_send(message, "❌ Не смог вычислить. Примеры: <code>(2+3)*4</code>, <code>2^10</code>, <code>sqrt(144)</code>")
        user_states.pop(uid, None)
        return

    # Поиск
    if low.startswith("найди ") or low.startswith("поиск ") or state == "search":
        query = text
        for prefix in ("найди ", "поиск ", "найти "):
            if low.startswith(prefix):
                query = text[len(prefix):]
                break
        if query:
            await safe_send(message, f"🔍 Ищу <b>{html_escape(query)}</b> в двух источниках...")
            bump_stat(uid, "search")
            await safe_send(message, await multi_search(query), keyboard=back_menu())
            user_states.pop(uid, None)
            return

    # Погода
    if low.startswith("погода ") or state == "weather":
        city = text[len("погода "):] if low.startswith("погода ") else text
        await safe_send(message, f"🌤 Проверяю погоду: <b>{html_escape(city)}</b>...")
        bump_stat(uid, "weather")
        await safe_send(message, await get_weather(city), keyboard=back_menu())
        user_states.pop(uid, None)
        return

    # Картинки
    if low.startswith("нарисуй ") or low.startswith("картинка ") or state == "image":
        desc = text
        for prefix in ("нарисуй ", "картинка ", "нарисовать "):
            if low.startswith(prefix):
                desc = text[len(prefix):]
                break
        await safe_send(message, f"🎨 Рисую: <b>{html_escape(desc)}</b>... это займёт до минуты.")
        bump_stat(uid, "image")
        photo = await generate_image(desc)
        if photo:
            await message.answer_photo(photo, caption=f"🎨 {html_escape(desc[:200])}")
        else:
            await safe_send(message, "Не смог нарисовать, попробуй другое описание.")
        user_states.pop(uid, None)
        return

    # Заметки
    if low.startswith("заметка ") or low.startswith("запомни "):
        note = text[text.find(" ") + 1:]
        add_note(uid, note)
        bump_stat(uid, "note")
        await safe_send(message, f"✅ Заметка сохранена:\n<i>{html_escape(note)}</i>")
        return
    if low == "заметки":
        notes = user_notes.get(uid, [])
        if notes:
            lines = [f"<b>📝 Твои заметки ({len(notes)}):</b>", ""]
            for i, n in enumerate(notes[-15:], 1):
                lines.append(f"{i}. {html_escape(n[:120])}")
            await safe_send(message, "\n".join(lines), keyboard=back_menu())
        else:
            await safe_send(message, "📝 Заметок нет. Напиши: <i>
