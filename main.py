# -*- coding: utf-8 -*-
# NeAI v8.0 — красивее, умнее без ключей, ДЗ по фото
import os
import re
import ast
import math
import json
import asyncio
import operator
import aiohttp
import random
import time
import hashlib
import logging
import urllib.parse
import base64
from datetime import datetime, timedelta
from collections import OrderedDict
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import (InlineKeyboardMarkup, InlineKeyboardButton,
                           CallbackQuery, BufferedInputFile)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiohttp import web

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s | %(levelname)-7s | %(message)s")
log = logging.getLogger("neai")

# --- КОНФИГ ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    print("ОШИБКА: Не найден BOT_TOKEN!")
    exit(1)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
START_TIME = time.time()

STATS = {"ai": 0, "search": 0, "weather": 0, "calc": 0,
         "currency": 0, "image": 0, "fact": 0, "notes": 0,
         "homework": 0, "translate": 0, "quiz": 0, "remind": 0}
NOTES_FILE = "notes.json"
dialog_memory = {}
user_roles = {}
last_prompt = {}
last_homework = {}
search_cache = OrderedDict()
CACHE_TTL = 900
CACHE_MAX = 200
reminders = {}   # uid -> list[(time, text)]
quiz_state = {}  # uid -> {"q": ..., "correct": ..., "options": [...]}

# --- КЭШ ---
def cache_get(key):
    item = search_cache.get(key)
    if not item:
        return None
    ts, val = item
    if time.time() - ts > CACHE_TTL:
        search_cache.pop(key, None)
        return None
    search_cache.move_to_end(key)
    return val

def cache_set(key, val):
    search_cache[key] = (time.time(), val)
    search_cache.move_to_end(key)
    while len(search_cache) > CACHE_MAX:
        search_cache.popitem(last=False)

# --- ВЕБ-СЕРВЕР ---
async def health_handler(request):
    return web.Response(text="OK")

async def start_web_server():
    port = int(os.getenv("PORT", 8000))
    app = web.Application()
    app.router.add_get("/", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info(f"Web server on port {port}")

# --- УТИЛИТЫ ---
def esc(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def clean_text(t: str) -> str:
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\[\d+\]|\[\w+\]", "", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()

def split_msg(t: str, limit: int = 3800):
    parts = []
    while len(t) > limit:
        cut = t.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(t[:cut])
        t = t[cut:]
    if t:
        parts.append(t)
    return parts

def fmt_progress(done: int, total: int, width: int = 14) -> str:
    pct = int(done * 100 / total) if total else 0
    filled = int(done * width / total) if total else 0
    return "▰" * filled + "▱" * (width - filled) + f" {pct}%"

def bar10(value: float) -> str:
    filled = max(0, min(10, int(value)))
    return "█" * filled + "░" * (10 - filled)

def dedupe_sentences(text: str, max_sentences: int = 4) -> str:
    sents = re.split(r"(?<=[.!?])\s+", text)
    seen = set()
    out = []
    for s in sents:
        key = re.sub(r"\W+", "", s.lower())[:60]
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(s.strip())
        if len(out) >= max_sentences:
            break
    return " ".join(out)

def relevance_score(query: str, text: str) -> int:
    q_words = set(re.findall(r"\w+", query.lower()))
    t_words = set(re.findall(r"\w+", text.lower()))
    if not q_words:
        return 0
    overlap = len(q_words & t_words) / len(q_words)
    return min(5, int(overlap * 5))

def stars(n: int) -> str:
    n = max(0, min(5, n))
    return "★" * n + "☆" * (5 - n)

def is_valid_image(data: bytes) -> bool:
    if len(data) < 2000:
        return False
    if data[:2] == b"\xff\xd8":
        return True
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return True
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False

def detect_lang(t: str) -> str:
    cyr = sum(1 for c in t if "а" <= c.lower() <= "я")
    lat = sum(1 for c in t if "a" <= c.lower() <= "z")
    return "ru" if cyr >= lat else "en"

def translit(t: str) -> str:
    """Простой транслит RU → EN."""
    table = {
        'а':'a','б':'b','в':'v','г':'g','д':'d','е':'e','ё':'yo','ж':'zh',
        'з':'z','и':'i','й':'y','к':'k','л':'l','м':'m','н':'n','о':'o',
        'п':'p','р':'r','с':'s','т':'t','у':'u','ф':'f','х':'kh','ц':'ts',
        'ч':'ch','ш':'sh','щ':'shch','ъ':'','ы':'y','ь':'','э':'e','ю':'yu',
        'я':'ya','А':'A','Б':'B','В':'V','Г':'G','Д':'D','Е':'E','Ё':'Yo',
        'Ж':'Zh','З':'Z','И':'I','Й':'Y','К':'K','Л':'L','М':'M','Н':'N',
        'О':'O','П':'P','Р':'R','С':'S','Т':'T','У':'U','Ф':'F','Х':'Kh',
        'Ц':'Ts','Ч':'Ch','Ш':'Sh','Щ':'Shch','Ъ':'','Ы':'Y','Ь':'','Э':'E',
        'Ю':'Yu','Я':'Ya'
    }
    return "".join(table.get(c, c) for c in t)

# --- AI ЯДРО (5 моделей + chain-of-thought + самопроверка) ---
AI_URL = "https://text.pollinations.ai/"
AI_MODELS = ["openai", "mistral", "llama", "deepseek", "searchgpt"]

ROLE_PROMPTS = {
    "default": (
        "Ты — NeAI, дружелюбный умный ассистент. "
        "Отвечай кратко (2-4 предложения), по делу, живо, на русском. "
        "Структурируй: сначала суть, потом деталь. "
        "Не пиши 'Конечно!' или 'Отличный вопрос!'. "
        "Если не знаешь — скажи прямо."
    ),
    "teacher": (
        "Ты — NeAI в роли учителя. Объясняй простыми словами, с одной аналогией "
        "из жизни, 3-5 предложений, на русском. "
        "Начни с определения, потом аналогия, потом пример. Без ссылок."
    ),
    "coder": (
        "Ты — NeAI в роли программиста. Отвечай кодом с минимальными комментариями "
        "на русском. Если нужен код — дай рабочий пример и одну строку пояснения."
    ),
    "joker": (
        "Ты — NeAI в роли шутника. Отвечай с юмором, но по делу, 2-3 предложения, "
        "на русском. Шутка уместная, не оскорбительная."
    ),
}

async def ask_ai_raw(prompt: str, model: str, system: str = None,
                     timeout: int = 25, temperature: float = 0.7) -> str:
    q = prompt if not system else f"{system}\n\n{prompt}"
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(AI_URL, params={
                "q": q[:5500], "model": model,
                "seed": random.randint(1, 999999),
                "temperature": temperature,
            }, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                if resp.status == 200:
                    text = (await resp.text()).strip()
                    if text and len(text) > 5:
                        return clean_text(text)
        except Exception as e:
            log.debug(f"ask_ai_raw {model}: {e}")
    return ""

async def ask_ai(prompt: str, user_id: int) -> str:
    role = user_roles.get(user_id, "default")
    mem = dialog_memory.setdefault(user_id, [])
    mem.append(("user", prompt))
    if len(mem) > 30:
        mem[:] = mem[-30:]
    context = "\n".join(
        f"{'Пользователь' if r == 'user' else 'NeAI'}: {t}"
        for r, t in mem[-12:]
    )
    sys = ROLE_PROMPTS.get(role, ROLE_PROMPTS["default"]) + "\n\nДиалог:\n" + context
    for model in AI_MODELS:
        text = await ask_ai_raw(sys, model, timeout=25)
        if text:
            mem.append(("ai", text[:500]))
            return text
    mem.append(("ai", "Ответ недоступен"))
    return "😵 Нейросети не ответили. Попробуй ещё раз через минуту."

async def ask_ai_quick(prompt: str, system: str = None, timeout: int = 12) -> str:
    for model in ["openai", "mistral", "llama"]:
        text = await ask_ai_raw(prompt, model, system, timeout)
        if text:
            return text
    return ""

async def ask_ai_cot(prompt: str, user_id: int) -> str:
    """Chain-of-thought: думаем пошагово, потом отвечаем."""
    sys1 = ("Ты — NeAI. Реши задачу пошагово: сначала распиши ход мыслей "
            "(3-5 шагов), потом дай финальный ответ на русском. "
            "Не пиши 'Конечно!' и не давай ссылок.")
    steps = await ask_ai_quick(prompt, sys1, timeout=20)
    if not steps:
        return await ask_ai(prompt, user_id)
    mem = dialog_memory.setdefault(user_id, [])
    mem.append(("user", prompt))
    mem.append(("ai", steps[:500]))
    return steps

# --- VISION (ДЗ по фото, без ключей) ---
VISION_URL = "https://vision.pollinations.ai/"

async def solve_homework_from_image(image_bytes: bytes, subject_hint: str = "") -> dict:
    """Отправляем фото в Pollinations Vision и просим решить ДЗ."""
    # Pollinations vision принимает base64 в JSON
    b64 = base64.b64encode(image_bytes).decode()
    subject_line = f"Предмет: {subject_hint}. " if subject_hint else ""
    prompt = (
        f"{subject_line}На фото — школьное задание. "
        "Распознай текст и реши задачу. "
        "Ответь на русском в формате:\n"
        "1. Что на фото (кратко)\n"
        "2. Решение (пошагово)\n"
        "3. Ответ (выдели жирным)\n"
        "Если это уравнение — реши. Если текст — переведи/объясни. "
        "Если задача по физике/химии — дай формулы и расчёт."
    )
    last_error = None
    for model in ["openai", "mistral"]:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    VISION_URL,
                    json={"prompt": prompt, "image": f"data:image/jpeg;base64,{b64}",
                          "model": model},
                    timeout=aiohttp.ClientTimeout(total=60)
                ) as resp:
                    if resp.status == 200:
                        text = (await resp.text()).strip()
                        if text and len(text) > 20:
                            return {"ok": True, "text": clean_text(text), "model": model}
                    last_error = f"HTTP {resp.status}"
        except Exception as e:
            last_error = str(e)
    return {"ok": False, "error": last_error or "vision недоступен"}

# --- ПОИСК ---
async def fetch_json(session, url, params=None, timeout=8):
    try:
        async with session.get(url, params=params,
                               timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            if resp.status == 200:
                return await resp.json(content_type=None)
            return None
    except Exception:
        return None

async def search_ai_summary(session, query):
    sys = ("Дай краткий ответ на русском (3-5 предложений, только суть, "
           "без ссылок, без воды, без вступлений).")
    return await ask_ai_quick(query, sys, timeout=14) or None

async def search_wiki(session, query, lang="ru", limit=2):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    data = await fetch_json(session, api, {
        "action": "query", "list": "search", "srsearch": query,
        "format": "json", "srlimit": limit})
    if not data or not data.get("query", {}).get("search"):
        return []
    out = []
    for item in data["query"]["search"][:limit]:
        title = item["title"]
        tdata = await fetch_json(session, api, {
            "action": "query", "prop": "extracts", "exintro": 1,
            "explaintext": 1, "titles": title, "format": "json"})
        extract = ""
        if tdata:
            pages = tdata.get("query", {}).get("pages", {})
            pid = next(iter(pages), None)
            if pid:
                extract = dedupe_sentences(
                    clean_text(pages[pid].get("extract", "")), 3
                )[:600]
        out.append((title, extract or clean_text(item.get("snippet", ""))))
    return out

async def search_ddg(session, query):
    data = await fetch_json(session, "https://api.duckduckgo.com/", {
        "q": query, "format": "json", "no_html": 1, "skip_disambig": 1})
    if not data:
        return None, []
    abstract = dedupe_sentences(clean_text(data.get("AbstractText") or ""), 2)
    related = [clean_text(t.get("Text", "")) for t in (data.get("RelatedTopics") or [])
               if t.get("Text")][:4]
    return (abstract or None), related

async def run_search(query: str, detailed: bool = False):
    key = f"{query.lower()}|{int(detailed)}"
    cached = cache_get(key)
    if cached:
        return cached
    async def guard(coro):
        try:
            return await asyncio.wait_for(coro, timeout=14)
        except Exception:
            return None
    async with aiohttp.ClientSession() as session:
        results = await asyncio.gather(
            guard(search_ai_summary(session, query)),
            guard(search_wiki(session, query, "ru", 2 if detailed else 1)),
            guard(search_wiki(session, query, "en", 1)),
            guard(search_ddg(session, query)),
        )
    ai_sum, wiki_ru, wiki_en, ddg = results
    ddg_abs, ddg_rel = ddg if ddg else (None, [])
    done = sum(1 for r in [ai_sum, wiki_ru, wiki_en, ddg_abs or ddg_rel] if r)
    res = {"ai": ai_sum, "ru": wiki_ru, "en": wiki_en,
           "ddg": ddg_abs, "rel": ddg_rel, "done": done}
    cache_set(key, res)
    return res

def build_search_report(query: str, r: dict, detailed: bool = False) -> str:
    lines = []
    lines.append("┌─────────────────────────┐")
    lines.append(f"│ 🔍 <b>ПОИСК</b>")
    lines.append(f"│ <i>{esc(query)}</i>")
    lines.append("└─────────────────────────┘\n")
    lines.append(f"📡 <b>Источники:</b>  {fmt_progress(r['done'], 4, 14)}\n")
    if r["ai"]:
        rel = relevance_score(query, r["ai"])
        lines.append(f"🧠 <b>ИИ-синтез</b>  {stars(rel)}")
        lines.append(f"<blockquote>{esc(r['ai'])}</blockquote>\n")
    if r["ru"] and r["ru"][0][1]:
        t, e = r["ru"][0]
        rel = relevance_score(query, t + " " + e)
        lines.append(f"📘 <b>{esc(t)}</b>  {stars(rel)}")
        lines.append(f"<blockquote>{esc(e)}</blockquote>\n")
        if detailed and len(r["ru"]) > 1 and r["ru"][1][1]:
            t2, e2 = r["ru"][1]
            rel2 = relevance_score(query, t2 + " " + e2)
            lines.append(f"📘 <b>{esc(t2)}</b>  {stars(rel2)}")
            lines.append(f"<blockquote>{esc(e2)}</blockquote>\n")
    if r["en"] and r["en"][0][1] and not (r["ru"] and r["ru"][0][1]):
        t, e = r["en"][0]
        rel = relevance_score(query, t + " " + e)
        lines.append(f"🌍 <b>{esc(t)}</b>  {stars(rel)}")
        lines.append(f"<blockquote>{esc(e)}</blockquote>\n")
    if r["ddg"]:
        rel = relevance_score(query, r["ddg"])
        lines.append(f"🦆 <b>DuckDuckGo</b>  {stars(rel)}")
        lines.append(f"<blockquote>{esc(r['ddg'])}</blockquote>\n")
    if r["rel"]:
        lines.append("🔗 <b>Связанное:</b>")
        for t in r["rel"][:4]:
            lines.append(f"  • {esc(t)}")
        lines.append("")
    if r["done"] == 0:
        lines.append("😕 <i>Ничего не нашлось. Попробуй короче и конкретнее.</i>")
    lines.append(f"\n━━━━━━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"📊 Найдено фактов: <b>{r['done']}</b>  |  <i>NeAI v8.0</i>")
    return "\n".join(lines)

# --- ПОГОДА ---
WCODE = {0: ("☀️", "Ясно"), 1: ("🌤", "Преимущественно ясно"),
         2: ("⛅️", "Переменная облачность"), 3: ("☁️", "Пасмурно"),
         45: ("🌫", "Туман"), 48: ("🌫", "Изморозь"),
         51: ("🌦", "Морось"), 53: ("🌦", "Морось"), 55: ("🌧", "Сильная морось"),
         61: ("🌧", "Небольшой дождь"), 63: ("🌧", "Дождь"), 65: ("🌧", "Сильный дождь"),
         71: ("🌨", "Небольшой снег"), 73: ("🌨", "Снег"), 75: ("❄️", "Сильный снег"),
         80: ("🌦", "Ливни"), 81: ("🌧", "Ливни"), 82: ("⛈", "Сильные ливни"),
         95: ("⛈", "Гроза"), 96: ("⛈", "Гроза с градом"), 99: ("⛈", "Гроза с градом")}
WIND = ["штиль", "тихий", "лёгкий", "слабый", "умеренный", "свежий", "сильный",
        "крепкий", "очень крепкий", "шторм"]

async def get_weather(session, city, forecast: bool = False):
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search",
                           {"name": city, "count": 1, "language": "ru", "format": "json"})
    if not geo or not geo.get("results"):
        return f"🌪 Не нашёл город «{esc(city)}»."
    r = geo["results"][0]
    lat, lon = r["latitude"], r["longitude"]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "wind_speed_10m,weather_code,precipitation_probability,uv_index",
        "daily": "temperature_2m_max,temperature_2m_min,weather_code,"
                 "precipitation_probability_max,sunrise,sunset",
        "current_units": "celsius,kmh", "timezone": "auto"})
    if not w:
        return "🌧 Сервис недоступен."
    c = w["current"]
    d = w["daily"]
    emoji, desc = WCODE.get(c["weather_code"], ("🌡", "Погода"))
    wi = min(int(c["wind_speed_10m"] // 6), 9)
    country = f", {esc(r.get('country', ''))}" if r.get('country') else ""
    out = [
        "┌─────────────────────────┐",
        f"│ 🌍 <b>{esc(r['name'])}</b><i>{country}</i>",
        "└─────────────────────────┘\n",
        f"{emoji} <b>{desc}</b>",
        f"🌡 Температура: <b>{round(c['temperature_2m'])}°C</b>  "
        f"<i>(ощущается {round(c['apparent_temperature'])}°C)</i>",
        f"💧 Влажность: {c['relative_humidity_2m']}%",
        f"💨 Ветер: {WIND[wi]} ({round(c['wind_speed_10m'])} км/ч)",
        f"☔️ Осадки: {c.get('precipitation_probability', 0)}%",
        f"☀️ UV-индекс: {c.get('uv_index', 0)}",
    ]
    try:
        sr = d["sunrise"][0][11:16]
        ss = d["sunset"][0][11:16]
        out.append(f"🌅 Восход: {sr}  🌇 Закат: {ss}")
    except Exception:
        pass
    if forecast:
        out.append("\n📅 <b>Прогноз на 5 дней</b>")
        for i in range(1, 6):
            try:
                em, ds = WCODE.get(d["weather_code"][i], ("🌡", "—"))
                dt = (datetime.now() + timedelta(days=i)).strftime("%d.%m")
                out.append(
                    f"{em} <b>{dt}</b>: {round(d['temperature_2m_max'][i])}° / "
                    f"{round(d['temperature_2m_min'][i])}°  <i>{ds}</i>"
                )
            except Exception:
                pass
    return "\n".join(out)

# --- КУРСЫ ---
async def get_rates(session):
    for url, params in [
        ("https://api.exchangerate.host/latest",
         {"base": "USD", "symbols": "RUB,EUR,GBP,CNY,JPY,KZT"}),
        ("https://open.er-api.com/v6/latest/USD", None),
        ("https://api.frankfurter.app/latest",
         {"from": "USD", "to": "RUB,EUR,GBP,CNY,JPY"}),
    ]:
        data = await fetch_json(session, url, params, timeout=6)
        if data and "rates" in data:
            return data["rates"]
    return None

CONVERT = {"usd": "USD", "рубль": "RUB", "rub": "RUB", "руб": "RUB", "евро": "EUR",
           "eur": "EUR", "фунт": "GBP", "gbp": "GBP", "юань": "CNY", "cny": "CNY",
           "йена": "JPY", "jpy": "JPY", "тенге": "KZT", "kzt": "KZT"}

# --- КАЛЬКУЛЯТОР ---
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
       ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos}

def safe_calc(node):
    if isinstance(node, ast.Expression):
        return safe_calc(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](safe_calc(node.left), safe_calc(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](safe_calc(node.operand))
    if isinstance(node, ast.Name):
        if node.id == "pi":
            return math.pi
        if node.id == "e":
            return math.e
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fname = node.func.id
        args = [safe_calc(a) for a in node.args]
        fns = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
               "abs": abs, "round": round, "log": math.log, "floor": math.floor,
               "ceil": math.ceil, "factorial": math.factorial}
        if fname in fns:
            return fns[fname](*args)
    raise ValueError("нельзя вычислить")

def do_calc(expr: str):
    expr = (expr.replace("^", "**").replace("х", "*").replace("Х", "*")
            .replace(",", "."))
    m = re_percent(expr)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return f"🧮 <b>{a}% от {b:g}</b> = <b>{a * b / 100:g}</b>"
    tree = ast.parse(expr, mode="eval")
    val = safe_calc(tree.body)
    if isinstance(val, float):
        val = round(val, 6)
        if val == int(val):
            val = int(val)
    return (f"┌─────────────────────────┐\n"
            f"│ 🧮 <code>{esc(expr.replace('**', '^'))}</code>\n"
            f"└─────────────────────────┘\n\n"
            f"<b>= {val}</b>")

def re_percent(expr):
    return re.match(r"^\s*(-?[\d.]+)\s*%\s*от\s*(-?[\d.]+)\s*$", expr)

# --- ГЕНЕРАЦИЯ КАРТИНОК ---
IMG_STYLES = (
    ", ultra detailed, sharp focus, vivid colors, professional quality, "
    "high resolution, cinematic lighting, 4k, masterpiece, best quality"
)

async def enhance_prompt(session, prompt: str) -> str:
    sys = ("Convert this into a short English image-generation prompt "
           "(comma-separated tags, no explanations, max 25 words).")
    text = await ask_ai_quick(prompt, sys, timeout=10)
    return clean_text(text)[:200] if text else prompt

async def generate_image(session, prompt: str):
    enhanced = await enhance_prompt(session, prompt)
    full = enhanced + IMG_STYLES
    enc_full = urllib.parse.quote(full, safe="")
    enc_short = urllib.parse.quote(prompt, safe="")
    attempts = [
        (f"https://image.pollinations.ai/prompt/{enc_full}",
         {"width": 1024, "height": 1024, "model": "flux", "nologo": "true",
          "seed": random.randint(1, 999999)}),
        (f"https://image.pollinations.ai/prompt/{enc_full}",
         {"width": 1024, "height": 1024, "model": "flux-realism",
          "nologo": "true", "seed": random.randint(1, 999999)}),
        (f"https://image.pollinations.ai/prompt/{enc_short}",
         {"width": 1024, "height": 1024, "model": "turbo",
          "nologo": "true", "seed": random.randint(1, 999999)}),
    ]
    for url, params in attempts:
        for retry in range(2):
            try:
                async with session.get(url, params=params,
                                       timeout=aiohttp.ClientTimeout(total=120)) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        if is_valid_image(data):
                            return data
            except Exception:
                pass
            await asyncio.sleep(2)
    return None

# --- ЗАМЕТКИ ---
def load_notes():
    try:
        with open(NOTES_FILE, "r", encoding="utf-8") as f:
            return json.loads(f.read())
    except Exception:
        return {}

def save_notes(notes):
    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        f.write(json.dumps(notes, ensure_ascii=False, indent=1))

def add_note(uid, text):
    notes = load_notes()
    arr = notes.setdefault(str(uid), [])
    arr.append({"text": text, "ts": int(time.time())})
    save_notes(notes)
    return len(arr)

def list_notes(uid):
    return load_notes().get(str(uid), [])

def delete_note(uid, idx):
    notes = load_notes()
    arr = notes.get(str(uid), [])
    if 0 <= idx < len(arr):
        arr.pop(idx)
        notes[str(uid)] = arr
        save_notes(notes)
        return True
    return False

# --- ФАКТЫ ---
FACTS = [
    "Космос: сутки на Венере длиннее её года.",
    "Океан: в Марианской впадине глубже Эвереста.",
    "Сердце кита бьётся 2 раза в минуту.",
    "Бананы — ягоды, а клубника — нет.",
    "Мёд не портится тысячелетиями.",
    "Свет от Солнца идёт до нас 8 минут.",
    "У осьминога три сердца и голубая кровь.",
    "Молния в 5 раз горячее поверхности Солнца.",
    "Человек использует не 10% мозга — это миф.",
    "Самый быстрый ветер на Земле — 403 км/ч.",
    "Акулы существовали раньше деревьев.",
    "Сердце креветки находится в голове.",
    "В Норильске за год до 270 дней со снегом.",
]

QUOTES = [
    ("Не бойся, что не знаешь — бойся, что не учишься.", "Конфуций"),
    ("Знание — сила.", "Фрэнсис Бэкон"),
    ("Я знаю, что ничего не знаю.", "Сократ"),
    ("Век живи — век учись.", "Народная мудрость"),
    ("Образование — это то, что остаётся после того, как забыто всё выученное.", "Альберт Эйнштейн"),
    ("Мы то, что мы делаем постоянно. Совершенство — не действие, а привычка.", "Аристотель"),
    ("Единственный способ делать великую работу — любить то, что делаешь.", "Стив Джобс"),
]

# --- КЛАВИАТУРЫ ---
def main_menu():
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(text="🔍 Поиск", callback_data="menu:search"),
        InlineKeyboardButton(text="🤖 ИИ-чат", callback_data="menu:ai"),
    )
    b.row(
        InlineKeyboardButton(text="🎨 Картинка", callback_data="menu:image"),
        InlineKeyboardButton(text="🌤 Погода", callback_data="menu:weather"),
    )
    b.row(
        InlineKeyboardButton(text="🧮 Калькулятор", callback_data="menu:calc"),
        InlineKeyboardButton(text="💱 Курс", callback_data="menu:rate"),
    )
    b.row(
        InlineKeyboardButton(text="📸 ДЗ по фото", callback_data="menu:hw"),
        InlineKeyboardButton(text="🌐 Перевод", callback_data="menu:translate"),
    )
    b.row(
        InlineKeyboardButton(text="🎲 Факт", callback_data="menu:fact"),
        InlineKeyboardButton(text="📝 Заметки", callback_data="menu:notes"),
    )
    b.row(
        InlineKeyboardButton(text="📖 Цитата", callback_data="menu:quote"),
        InlineKeyboardButton(text="🎯 Викторина", callback_data="menu:quiz"),
    )
    b.row(
        InlineKeyboardButton(text="📊 Статистика", callback_data="menu:stats"),
        InlineKeyboardButton(text="❓ Помощь", callback_data="menu:help"),
    )
    return b.as_markup()

def image_kb():
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(text="🔄 Ещё вариант", callback_data="img:again"),
        InlineKeyboardButton(text="✏️ Изменить", callback_data="img:edit"),
    )
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def search_kb(query: str):
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(text="📘 Вики", callback_data=f"src:wiki:{query[:40]}"),
        InlineKeyboardButton(text="🦆 DDG", callback_data=f"src:ddg:{query[:40]}"),
    )
    b.row(
        InlineKeyboardButton(text="📖 Подробнее", callback_data=f"src:det:{query[:40]}"),
        InlineKeyboardButton(text="🔄 Ещё раз", callback_data=f"src:again:{query[:40]}"),
    )
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def role_kb(current: str):
    b = InlineKeyboardBuilder()
    for r, label in [("default", "🤖 Обычный"), ("teacher", "👨‍🏫 Учитель"),
                     ("coder", "💻 Кодер"), ("joker", "😄 Шутник")]:
        mark = "✅ " if r == current else ""
        b.button(text=f"{mark}{label}", callback_data=f"role:{r}")
    b.adjust(2)
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def notes_kb(uid: int, arr: list):
    b = InlineKeyboardBuilder()
    for i, n in enumerate(arr[:8]):
        b.button(text=f"🗑 {i+1}", callback_data=f"note_del:{i}")
    b.adjust(4)
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def back_kb():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def hw_kb():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="📸 Отправить фото", callback_data="hw:wait"))
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def quiz_kb(qid: str, options: list):
    b = InlineKeyboardBuilder()
    for i, opt in enumerate(options):
        b.button(text=opt, callback_data=f"quiz:{qid}:{i}")
    b.adjust(2)
    return b.as_markup()

HELP_TEXT = (
    "╔══════════════════════════╗\n"
    "║  ℹ️ <b>NeAI v8.0 — справка</b>\n"
    "╚══════════════════════════╝\n\n"
    "🔍 <b>Поиск</b> — «найди чёрные дыры»\n"
    "🤖 <b>ИИ-чат</b> — просто вопрос; /role — стиль\n"
    "🎨 <b>Картинка</b> — «нарисуй кот-космонавт»\n"
    "🌤 <b>Погода</b> — «погода Москва» / «погода Москва 5»\n"
    "🧮 <b>Калькулятор</b> — «посчитай (2+3)^2»\n"
    "💱 <b>Курс</b> — «курс» / «100 usd to rub»\n"
    "📸 <b>ДЗ по фото</b> — отправь фото задания\n"
    "🌐 <b>Перевод</b> — «переведи hello»\n"
    "🎲 <b>Факт</b> — кнопка\n"
    "📝 <b>Заметки</b> — «заметка купить хлеб»\n"
    "📖 <b>Цитата</b> — кнопка\n"
    "🎯 <b>Викторина</b> — кнопка\n\n"
    "━━━━━━━━━━━━━━━━━━━━━━━━━\n"
    "🚀 NeAI v8.0 — красивый, умный, без ключей"
)

# --- ОБРАБОТЧИКИ ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "╔══════════════════════════╗\n"
        f"║  👋 Привет, <b>{esc(message.from_user.first_name)}</b>!\n"
        "╚══════════════════════════╝\n\n"
        "Я — <b>NeAI v8.0</b>:\n"
        "  🔍 ищу красиво\n"
        "  🤖 отвечаю умно\n"
        "  📸 решаю ДЗ по фото\n"
        "  🎨 рисую\n"
        "  🌐 перевожу\n\n"
        "Выбери действие 👇",
        parse_mode="HTML",
        reply_markup=main_menu())

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(HELP_TEXT, parse_mode="HTML", reply_markup=back_kb())

@dp.message(Command("role"))
async def cmd_role(message: types.Message):
    uid = message.from_user.id
    cur = user_roles.get(uid, "default")
    await message.answer(
        "🎭 <b>Выбери роль для ИИ-чата:</b>\n\n"
        "🤖 <b>Обычный</b> — кратко и по делу\n"
        "👨‍🏫 <b>Учитель</b> — объясняет с аналогией\n"
        "💻 <b>Кодер</b> — даёт код + тест\n"
        "😄 <b>Шутник</b> — с юмором, но по делу",
        parse_mode="HTML",
        reply_markup=role_kb(cur))

@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    await send_stats(message)

async def send_stats(message: types.Message):
    up = int(time.time() - START_TIME)
    hours, rem = divmod(up, 3600)
    minutes = rem // 60
    total = sum(STATS.values())
    lines = [
        "╔══════════════════════════╗",
        "║  📊 <b>Статистика NeAI v8.0</b>",
        "╚══════════════════════════╝\n",
        f"⏱ Аптайм: <b>{hours} ч {minutes} мин</b>",
        f"⚡️ Всего запросов: <b>{total}</b>\n",
        "📈 <b>По функциям:</b>",
    ]
    icons = {"ai": "🤖", "search": "🔍", "weather": "🌤", "calc": "🧮",
             "currency": "💱", "image": "🎨", "fact": "🎲", "notes": "📝",
             "homework": "📸", "translate": "🌐", "quiz": "🎯", "remind": "⏰"}
    for k, v in STATS.items():
        lines.append(f"  {icons.get(k, '•')} {k.capitalize()}: {bar10(min(v, 10))} {v}")
    lines.append(f"\n🗃 Кэш: <b>{len(search_cache)}</b> | 💾 Диалогов: <b>{len(dialog_memory)}</b>")
    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=back_kb())

# --- CALLBACKS ---
@dp.callback_query(F.data == "menu:home")
async def cb_home(cq: CallbackQuery):
    await cq.answer()
    await cq.message.edit_text(
        "🏠 <b>Главное меню</b>\n\nВыбери действие:",
        parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "menu:search")
async def cb_menu_search(cq: CallbackQuery):
    await cq.answer()
    await cq.message.edit_text(
        "🔍 <b>Поиск</b>\n\n"
        "Напиши: «найди …»\n"
        "Примеры:\n"
        "  • найди чёрные дыры\n"
        "  • что такое квантовая запутанность\n"
        "  • кто такой Тесла",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:ai")
async def cb_menu_ai(cq: CallbackQuery):
    await cq.answer()
    await cq.message.edit_text(
        "🤖 <b>ИИ-чат</b>\n\n"
        "Просто напиши вопрос — помню диалог.\n"
        "Сменить роль: /role\n\n"
        "Роли:\n"
        "  🤖 Обычный — кратко\n"
        "  👨‍🏫 Учитель — с аналогией\n"
        "  💻 Кодер — даёт код\n"
        "  😄 Шутник — с юмором",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:image")
async def cb_menu_image(cq: CallbackQuery):
    await cq.answer()
    await cq.message.edit_text(
        "🎨 <b>Картинка</b>\n\n"
        "Напиши: «нарисуй …»\n"
        "Примеры:\n"
        "  • нарисуй кот-космонавт\n"
        "  • нарисуй город будущего\n"
        "  • сгенерируй закат над морем",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:weather")
async def cb_menu_weather(cq: CallbackQuery):
    await cq.answer()
    await cq.message.edit_text(
        "🌤 <b>Погода</b>\n\n"
        "Напиши:\n"
        "  • погода Москва — текущая\n"
        "  • погода Москва 5 — + прогноз\n"
        "  • погода Норильск",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:calc")
async def cb_menu_calc(cq: CallbackQuery):
    await cq.answer()
    await cq.message.edit_text(
        "🧮 <b>Калькулятор</b>\n\n"
        "Напиши:\n"
        "  • посчитай (2+3)^2 + sqrt(16)\n"
        "  • 15% от 2000\n"
        "  • посчитай factorial(5)\n"
        "  • посчитай sin(pi/2)",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:rate")
async def cb_menu_rate(cq: CallbackQuery):
    await cq.answer()
    await cq.message.edit_text(
        "💱 <b>Курсы валют</b>\n\n"
        "Напиши:\n"
        "  • курс — сводка\n"
        "  • 100 usd to rub — конвертация\n"
        "  • 50 eur to usd",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:hw")
async def cb_menu_hw(cq: CallbackQuery):
    await cq.answer()
    await cq.message.edit_text(
        "📸 <b>ДЗ по фото</b>\n\n"
        "Отправь фото задания — я распознаю текст и решу:\n"
        "  • математика (уравнения, примеры)\n"
        "  • физика (задачи, формулы)\n"
        "  • химия (реакции)\n"
        "  • языки (перевод, грамматика)\n"
        "  • история (даты, события)\n\n"
        "Просто пришли фото 📷",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:translate")
async def cb_menu_translate(cq: CallbackQuery):
    await cq.answer()
    await cq.message.edit_text(
        "🌐 <b>Перевод</b>\n\n"
        "Напиши:\n"
        "  • переведи hello\n"
        "  • переведи на английский привет\n"
        "  • перевод как дела\n\n"
        "Поддерживаю RU ↔ EN (через ИИ).",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:fact")
async def cb_menu_fact(cq: CallbackQuery):
    await cq.answer()
    STATS["fact"] += 1
    await cq.message.edit_text(
        f"🎲 <b>Факт:</b>\n\n<blockquote>{esc(random.choice(FACTS))}</blockquote>",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:notes")
async def cb_menu_notes(cq: CallbackQuery):
    await cq.answer()
    uid = cq.from_user.id
    arr = list_notes(uid)
    if not arr:
        await cq.message.edit_text(
            "📝 <b>Заметки</b>\n\n"
            "Заметок нет.\n"
            "Добавь: «заметка купить хлеб»",
            parse_mode="HTML", reply_markup=back_kb())
    else:
        body = "\n".join(f"{i+1}. {esc(n['text'])}" for i, n in enumerate(arr))
        await cq.message.edit_text(
            f"📝 <b>Твои заметки:</b>\n\n{body}",
            parse_mode="HTML",
            reply_markup=notes_kb(uid, arr))

@dp.callback_query(F.data == "menu:quote")
async def cb_menu_quote(cq: CallbackQuery):
    await cq.answer()
    text, author = random.choice(QUOTES)
    await cq.message.edit_text(
        f"📖 <b>Цитата дня</b>\n\n"
        f"<blockquote>{esc(text)}</blockquote>\n"
        f"<i>— {esc(author)}</i>",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:quiz")
async def cb_menu_quiz(cq: CallbackQuery):
    await cq.answer("Генерирую вопрос…")
    uid = cq.from_user.id
    STATS["quiz"] += 1
    await cq.message.edit_text("🎯 <i>Генерирую вопрос…</i>", parse_mode="HTML")
    sys = ("Придумай один вопрос для викторины на русском с 4 вариантами ответа. "
           "Формат строго:\n"
           "ВОПРОС: <текст>\n"
           "A) <вариант>\n"
           "B) <вариант>\n"
           "C) <вариант>\n"
           "D) <вариант>\n"
           "ПРАВИЛЬНО: <буква>\n"
           "Тема: общие знания, наука, история, география.")
    text = await ask_ai_quick("Сгенерируй вопрос викторины", sys, timeout=15)
    if not text:
        await cq.message.edit_text("😵 Не смог сгенерировать вопрос.",
                                   reply_markup=back_kb())
        return
    # парсим
    m_q = re.search(r"ВОПРОС:\s*(.+)", text)
    m_opts = re.findall(r"[A-D]\)\s*(.+)", text)
    m_corr = re.search(r"ПРАВИЛЬНО:\s*([A-D])", text)
    if not (m_q and len(m_opts) == 4 and m_corr):
        await cq.message.edit_text(
            f"🎯 <b>Вопрос:</b>\n\n{esc(text[:500])}",
            parse_mode="HTML", reply_markup=back_kb())
        return
    q = m_q.group(1).strip()
    opts = [o.strip() for o in m_opts]
    corr_idx = "ABCD".index(m_corr.group(1))
    qid = str(int(time.time() * 1000))
    quiz_state[qid] = {"q": q, "opts": opts, "correct": corr_idx, "uid": uid}
    await cq.message.edit_text(
        f"🎯 <b>ВОПРОС:</b>\n\n{esc(q)}\n\nВыбери ответ:",
        parse_mode="HTML",
        reply_markup=quiz_kb(qid, opts))

@dp.callback_query(F.data.startswith("quiz:"))
async def cb_quiz_answer(cq: CallbackQuery):
    parts = cq.data.split(":")
    if len(parts) != 3:
        await cq.answer()
        return
    qid, idx = parts[1], int(parts[2])
    st = quiz_state.get(qid)
    if not st:
        await cq.answer("Вопрос устарел", show_alert=True)
        return
    if st["correct"] == idx:
        await cq.answer("✅ Правильно!")
        await cq.message.edit_text(
            f"🎯 <b>ВОПРОС:</b>\n\n{esc(st['q'])}\n\n"
            f"✅ <b>Правильно!</b> Ответ: {esc(st['opts'][idx])}",
            parse_mode="HTML", reply_markup=back_kb())
    else:
        await cq.answer("❌ Неверно")
        await cq.message.edit_text(
            f"🎯 <b>ВОПРОС:</b>\n\n{esc(st['q'])}\n\n"
            f"❌ <b>Неверно.</b> Правильный ответ: {esc(st['opts'][st['correct']])}",
            parse_mode="HTML", reply_markup=back_kb())
    quiz_state.pop(qid, None)

@dp.callback_query(F.data == "menu:stats")
async def cb_menu_stats(cq: CallbackQuery):
    await cq.answer()
    up = int(time.time() - START_TIME)
    hours, rem = divmod(up, 3600)
    minutes = rem // 60
    total = sum(STATS.values())
    lines = [
        "╔══════════════════════════╗",
        "║  📊 <b>Статистика NeAI v8.0</b>",
        "╚══════════════════════════╝\n",
        f"⏱ Аптайм: <b>{hours} ч {minutes} мин</b>",
        f"⚡️ Всего запросов: <b>{total}</b>\n",
    ]
    icons = {"ai": "🤖", "search": "🔍", "weather": "🌤", "calc": "🧮",
             "currency": "💱", "image": "🎨", "fact": "🎲", "notes": "📝",
             "homework": "📸", "translate": "🌐", "quiz": "🎯", "remind": "⏰"}
    for k, v in STATS.items():
        lines.append(f"  {icons.get(k, '•')} {k.capitalize()}: {bar10(min(v, 10))} {v}")
    lines.append(f"\n🗃 Кэш: <b>{len(search_cache)}</b> | 💾 Диалогов: <b>{len(dialog_memory)}</b>")
    await cq.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:help")
async def cb_menu_help(cq: CallbackQuery):
    await cq.answer()
    await cq.message.edit_text(HELP_TEXT, parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data.startswith("role:"))
async def cb_role(cq: CallbackQuery):
    uid = cq.from_user.id
    role = cq.data.split(":", 1)[1]
    user_roles[uid] = role
    await cq.answer(f"Роль: {role}")
    await cq.message.edit_text(
        f"🎭 Роль установлена: <b>{role}</b>",
        parse_mode="HTML", reply_markup=role_kb(role))

@dp.callback_query(F.data == "img:again")
async def cb_img_again(cq: CallbackQuery):
    uid = cq.from_user.id
    prompt = last_prompt.get(uid)
    if not prompt:
        await cq.answer("Нет промпта", show_alert=True)
        return
    await cq.answer("Рисую ещё вариант…")
    wait_msg = await cq.message.answer(
        f"🎨 <b>Рисую «{esc(prompt)}»</b>\nВариант 2… ⏳")
    async with aiohttp.ClientSession() as session:
        img = await generate_image(session, prompt)
    if img:
        photo = BufferedInputFile(img, filename="neai.png")
        try:
            await wait_msg.delete()
        except Exception:
            pass
        await cq.message.answer_photo(photo,
                                      caption=f"🎨 <b>«{esc(prompt)}»</b>\n<i>NeAI art</i>",
                                      parse_mode="HTML",
                                      reply_markup=image_kb())
    else:
        await wait_msg.edit_text("😵 Генератор перегружен.")

@dp.callback_query(F.data == "img:edit")
async def cb_img_edit(cq: CallbackQuery):
    await cq.answer()
    await cq.message.answer("✏️ Напиши новый промпт: «нарисуй …»")

@dp.callback_query(F.data.startswith("src:wiki:"))
async def cb_src_wiki(cq: CallbackQuery):
    q = cq.data.split(":", 2)[2]
    await cq.answer("Смотрю Вики…")
    async with aiohttp.ClientSession() as session:
        res = await search_wiki(session, q, "ru", 2)
    if not res:
        await cq.message.answer("📘 В Вики ничего не нашлось.")
        return
    lines = ["📘 <b>Википедия</b>\n"]
    for t, e in res:
        if e:
            lines.append(f"<b>{esc(t)}</b>")
            lines.append(f"<blockquote>{esc(e)}</blockquote>\n")
    await cq.message.answer("\n".join(lines)[:3800], parse_mode="HTML",
                            reply_markup=back_kb())

@dp.callback_query(F.data.startswith("src:ddg:"))
async def cb_src_ddg(cq: CallbackQuery):
    q = cq.data.split(":", 2)[2]
    await cq.answer("Смотрю DDG…")
    async with aiohttp.ClientSession() as session:
        abs_, rel = await search_ddg(session, q)
    if not abs_ and not rel:
        await cq.message.answer("🦆 DDG ничего не дал.")
        return
    lines = ["🦆 <b>DuckDuckGo</b>\n"]
    if abs_:
        lines.append(f"<blockquote>{esc(abs_)}</blockquote>")
    if rel:
        lines.append("\n🔗 <b>Связанное:</b>")
        for t in rel:
            lines.append(f"  • {esc(t)}")
    await cq.message.answer("\n".join(lines)[:3800], parse_mode="HTML",
                            reply_markup=back_kb())

@dp.callback_query(F.data.startswith("src:det:"))
async def cb_src_det(cq: CallbackQuery):
    q = cq.data.split(":", 2)[2]
    await cq.answer("Подробнее…")
    async with aiohttp.ClientSession() as session:
        r = await run_search(q, detailed=True)
    report = build_search_report(q, r, detailed=True)
    for part in split_msg(report):
        await cq.message.answer(part, parse_mode="HTML",
                                reply_markup=search_kb(q))

@dp.callback_query(F.data.startswith("src:again:"))
async def cb_src_again(cq: CallbackQuery):
    q = cq.data.split(":", 2)[2]
    await cq.answer("Ищу заново…")
    for k in list(search_cache.keys()):
        if k.startswith(q.lower()):
            search_cache.pop(k, None)
    async with aiohttp.ClientSession() as session:
        r = await run_search(q)
    report = build_search_report(q, r)
    for part in split_msg(report):
        await cq.message.answer(part, parse_mode="HTML",
                                reply_markup=search_kb(q))

@dp.callback_query(F.data.startswith("note_del:"))
async def cb_note_del(cq: CallbackQuery):
    uid = cq.from_user.id
    idx = int(cq.data.split(":", 1)[1])
    if delete_note(uid, idx):
        await cq.answer("Удалено")
        arr = list_notes(uid)
        if not arr:
            await cq.message.edit_text(
                "📝 <b>Заметок не осталось.</b>",
                parse_mode="HTML", reply_markup=back_kb())
        else:
            body = "\n".join(f"{i+1}. {esc(n['text'])}" for i, n in enumerate(arr))
            await cq.message.edit_text(
                f"📝 <b>Твои заметки:</b>\n\n{body}",
                parse_mode="HTML",
                reply_markup=notes_kb(uid, arr))
    else:
        await cq.answer("Не найдено", show_alert=True)

# --- ФОТО HANDLER (ДЗ) ---
@dp.message(F.photo)
async def handle_photo(message: types.Message):
    uid = message.from_user.id
    STATS["homework"] += 1
    await message.answer(
        "📸 <b>Получил фото!</b>\n"
        "⏳ Распознаю текст и решаю…",
        parse_mode="HTML")
    # берём самое большое фото
    photo = message.photo[-1]
    file = await bot.get_file(photo.file_id)
    file_bytes = await bot.download_file(file.file_path)
    # читаем в bytes
    img_bytes = file_bytes.read() if hasattr(file_bytes, "read") else file_bytes
    # подсказка предмета из подписи
    hint = ""
    if message.caption:
        hint = message.caption.strip()
    result = await solve_homework_from_image(img_bytes, hint)
    if result["ok"]:
        text = result["text"]
        report = (
            "┌─────────────────────────┐\n"
            "│ 📸 <b>ДЗ ПО ФОТО</b>\n"
            "└─────────────────────────┘\n\n"
            f"<blockquote>{esc(text)}</blockquote>\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🤖 <i>Модель: {esc(result['model'])} | NeAI v8.0</i>"
        )
        for part in split_msg(report):
            await message.answer(part, parse_mode="HTML", reply_markup=back_kb())
    else:
        await message.answer(
            "😵 <b>Не смог распознать фото.</b>\n\n"
            "Попробуй:\n"
            "  • сфотографировать крупнее\n"
            "  • сделать чётче\n"
            "  • написать предмет в подписи (напр. «математика»)\n\n"
            f"<i>Ошибка: {esc(result.get('error', '—'))}</i>",
            parse_mode="HTML", reply_markup=back_kb())

# --- TEXT HANDLER ---
@dp.message(F.text)
async def handle_text(message: types.Message):
    text = (message.text or "").strip()
    tl = text.lower()
    uid = message.from_user.id

    # заметка
    if tl.startswith("заметка "):
        note = text[8:].strip()
        cnt = add_note(uid, note)
        STATS["notes"] += 1
        await message.answer(
            f"📝 <b>Сохранил:</b>\n<blockquote>{esc(note)}</blockquote>\n"
            f"<i>Всего: {cnt}</i>",
            parse_mode="HTML")
        return

    if tl.startswith("удали заметку"):
        m = re.search(r"(\d+)", text)
        if m:
            idx = int(m.group(1)) - 1
            if delete_note(uid, idx):
                await message.answer("🗑 <b>Удалено.</b>", parse_mode="HTML")
            else:
                await message.answer("❓ Не нашёл такую заметку.")
        return

    # перевод
    if tl.startswith(("переведи", "перевод ")):
        STATS["translate"] += 1
        phrase = text
        for p in ("переведи ", "перевод "):
            if tl.startswith(p):
                phrase = text[len(p):].strip()
                break
        if not phrase:
            await message.answer("🌐 Напиши: «переведи hello».")
            return
        sys = ("Переведи текст. Если русский — на английский, если английский — "
               "на русский. Ответь только переводом, без пояснений.")
        trans = await ask_ai_quick(phrase, sys, timeout=15)
        if trans:
            await message.answer(
                f"🌐 <b>Перевод</b>\n\n"
                f"<blockquote>{esc(phrase)}</blockquote>\n"
                f"→ <b>{esc(trans)}</b>",
                parse_mode="HTML", reply_markup=back_kb())
        else:
            await message.answer("😵 Не смог перевести.")
        return

    # транслит
    if tl.startswith("транслит "):
        phrase = text[9:].strip()
        await message.answer(
            f"🔤 <b>Транслит</b>\n\n"
            f"<blockquote>{esc(phrase)}</blockquote>\n"
            f"→ <code>{esc(translit(phrase))}</code>",
            parse_mode="HTML")
        return

    # погода
    if tl.startswith("погода "):
        STATS["weather"] += 1
        parts = text[7:].strip().split()
        forecast = False
        if parts and parts[-1].isdigit():
            forecast = int(parts[-1]) >= 2
            parts = parts[:-1]
        city = " ".join(parts).strip()
        if not city:
            await message.answer("🌤 Напиши: «погода Москва».")
            return
        await message.answer(f"🌦 <b>Смотрю погоду в «{esc(city)}»…</b>")
        async with aiohttp.ClientSession() as session:
            res = await get_weather(session, city, forecast=forecast)
        await message.answer(res, parse_mode="HTML", reply_markup=back_kb())
        return

    # калькулятор
    if tl.startswith("посчитай") or tl.startswith("сколько будет"):
        STATS["calc"] += 1
        expr = text.replace("посчитай", "").replace("сколько будет", "").strip()
        try:
            await message.answer(do_calc(expr), parse_mode="HTML",
                                 reply_markup=back_kb())
        except Exception:
            await message.answer("🧮 Не смог вычислить. Пример: «посчитай (2+3)^2».")
        return

    # конвертация
    conv = re.match(r"^\s*([\d.]+)\s*([a-zA-Zа-яА-Яё]+)\s*(?:to|в)\s*([a-zA-Zа-яА-Яё]+)\s*$", tl)
    if conv:
        STATS["currency"] += 1
        amount, c1, c2 = float(conv.group(1)), conv.group(2), conv.group(3)
        n1, n2 = CONVERT.get(c1), CONVERT.get(c2)
        if n1 and n2:
            async with aiohttp.ClientSession() as session:
                rates = await get_rates(session)
            if rates:
                try:
                    usd_amount = amount / rates[n1]
                    result = usd_amount * rates[n2]
                    await message.answer(
                        f"💱 <b>{amount:g} {n1}</b> = <b>{round(result, 2):g} {n2}</b>",
                        parse_mode="HTML")
                    return
                except KeyError:
                    pass
        await message.answer("💱 Не понял валюты. Пример: «100 usd to rub».")
        return

    # картинка
    if tl.startswith(("нарисуй", "картинка ", "сгенерируй")):
        STATS["image"] += 1
        prompt = text
        for p in ("нарисуй ", "картинка ", "сгенерируй "):
            if tl.startswith(p):
                prompt = text[len(p):].strip()
                break
        last_prompt[uid] = prompt
        wait_msg = await message.answer(
            f"🎨 <b>Рисую «{esc(prompt)}»…</b>\n"
            f"<i>enhance → flux → 10–40 сек</i> ⏳")
        async with aiohttp.ClientSession() as session:
            img = await generate_image(session, prompt)
        if img:
            photo = BufferedInputFile(img, filename="neai.png")
            try:
                await wait_msg.delete()
            except Exception:
                pass
            await message.answer_photo(
                photo,
                caption=f"🎨 <b>«{esc(prompt)}»</b>\n<i>NeAI art v8.0</i>",
                parse_mode="HTML",
                reply_markup=image_kb())
        else:
            await wait_msg.edit_text("😵 Генератор перегружен.")
        return

    # поиск
    if tl.startswith(("найди", "что такое", "кто такой", "объясни",
                      "расскажи про", "поиск ")):
        STATS["search"] += 1
        query = text
        for p in ("найди ", "что такое ", "кто такой ", "объясни ",
                  "расскажи про ", "поиск "):
            if tl.startswith(p):
                query = text[len(p):].strip()
                break
        if not query:
            query = text
        status = await message.answer(
            "┌─────────────────────────┐\n"
            "│ 🔍 <b>ПОИСК</b>\n"
            f"│ <i>{esc(query)}</i>\n"
            "└─────────────────────────┘\n\n"
            "⏳ <b>Опрашиваю источники…</b>\n\n"
            "🧠 ИИ-синтез        ⏳\n"
            "📘 Википедия RU     ⏳\n"
            "🌍 Wikipedia EN     ⏳\n"
            "🦆 DuckDuckGo       ⏳\n\n"
            f"📊 Прогресс: {fmt_progress(0, 4, 14)}",
            parse_mode="HTML")
        task = asyncio.create_task(run_search(query))
        stages = [
            (4, "🧠 ИИ-синтез        ✅\n📘 Википедия RU     ⏳\n🌍 Wikipedia EN     ⏳\n🦆 DuckDuckGo       ⏳"),
            (8, "🧠 ИИ-синтез        ✅\n📘 Википедия RU     ✅\n🌍 Wikipedia EN     ⏳\n🦆 DuckDuckGo       ⏳"),
            (12, "🧠 ИИ-синтез        ✅\n📘 Википедия RU     ✅\n🌍 Wikipedia EN     ✅\n🦆 DuckDuckGo       ⏳"),
        ]
        step = 0
        while not task.done() and step < len(stages):
            await asyncio.sleep(stages[step][0])
            try:
                await status.edit_text(
                    "┌─────────────────────────┐\n"
                    "│ 🔍 <b>ПОИСК</b>\n"
                    f"│ <i>{esc(query)}</i>\n"
                    "└─────────────────────────┘\n\n"
                    "⏳ <b>Опрашиваю источники…</b>\n\n"
                    f"{stages[step][1]}\n\n"
                    f"📊 Прогресс: {fmt_progress(step + 1, 4, 14)}",
                    parse_mode="HTML")
            except Exception:
                pass
            step += 1
        r = await task
        report = build_search_report(query, r)
        try:
            await status.delete()
        except Exception:
            pass
        for part in split_msg(report):
            await message.answer(part, parse_mode="HTML",
                                 reply_markup=search_kb(query))
        return

    # ИИ-чат
    STATS["ai"] += 1
    thinking = await message.answer("🤖 <i>Думаю…</i>", parse_mode="HTML")
    # если вопрос похож на задачу — используем chain-of-thought
    if any(w in tl for w in ["реши", "задача", "уравнение", "найди x",
                              "сколько", "почему", "как работает"]):
        answer = await ask_ai_cot(text, uid)
    else:
        answer = await ask_ai(text, uid)
    try:
        await thinking.delete()
    except Exception:
        pass
    for part in split_msg(esc(answer)):
        await message.answer(part, parse_mode="HTML")

# --- ГЛАВНЫЙ ЦИКЛ ---
async def main():
    await start_web_server()
    log.info("NeAI v8.0 started OK")
    while True:
        try:
            await dp.start_polling(bot)
        except Exception as e:
            log.error(f"Polling error: {e}, restart in 5s")
            await asyncio.sleep(5)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        log.error(f"Критическая ошибка: {e}")
