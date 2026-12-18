import os
import asyncio
import aiohttp
import re
import json
import time
import math
import random
from urllib.parse import quote
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.client.default import DefaultBotProperties
from aiohttp import web
from datetime import datetime

# ============================================================
#  NeAI v5.0 — быстрый поиск + генерация картинок на максимуме
# ============================================================

BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    print("ОШИБКА: Не найден BOT_TOKEN в переменных окружения!")
    raise SystemExit(1)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
dp = Dispatcher()

START_TIME = time.time()
STATS = {"search": 0, "ai": 0, "weather": 0, "images": 0,
         "calc": 0, "currency": 0, "facts": 0, "notes": 0}

# ============================================================
#  ВЕБ-СЕРВЕР
# ============================================================

async def health_handler(request):
    return web.Response(text="NeAI is alive")

async def start_web_server():
    port = int(os.getenv("PORT", 10000))
    app = web.Application()
    app.router.add_get("/", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"Web server started on port {port}")

# ============================================================
#  УТИЛИТЫ
# ============================================================

def clean_text(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"\[\d+\]|\[править\]|\[edit\]", "", text)
    text = re.sub(r"[=*_`#]{1,3}", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()

def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

async def fetch_json(session, url, params=None, timeout=8):
    try:
        async with session.get(url, params=params,
                               timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            if resp.status == 200:
                return await resp.json(content_type=None)
            return None
    except Exception as e:
        print(f"fetch_json error {url}: {e}")
        return None

async def fetch_text(session, url, params=None, timeout=8):
    try:
        async with session.get(url, params=params,
                               timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            if resp.status == 200:
                return await resp.text()
            return None
    except Exception as e:
        print(f"fetch_text error {url}: {e}")
        return None

# ============================================================
#  ПОИСК
# ============================================================

async def src_wiki_ru(session, query):
    data = await fetch_json(session, "https://ru.wikipedia.org/w/api.php", {
        "action": "query", "list": "search", "srsearch": query,
        "format": "json", "srlimit": 2})
    if not data or not data.get("query", {}).get("search"):
        return None
    parts = []
    for item in data["query"]["search"][:2]:
        tdata = await fetch_json(session, "https://ru.wikipedia.org/w/api.php", {
            "action": "query", "prop": "extracts", "exintro": 1,
            "explaintext": 1, "titles": item["title"], "format": "json"}, timeout=6)
        if not tdata:
            continue
        pages = tdata.get("query", {}).get("pages", {})
        for _, page in pages.items():
            extract = clean_text(page.get("extract", ""))
            if len(extract) > 60:
                if len(extract) > 700:
                    cut = extract.rfind(".", 0, 700)
                    extract = extract[:cut + 1] if cut > 0 else extract[:700]
                parts.append(f"<b>{esc(item['title'])}</b>\n{esc(extract)}")
    return "\n\n".join(parts) if parts else None

async def src_wiki_en(session, query):
    data = await fetch_json(session, "https://en.wikipedia.org/w/api.php", {
        "action": "query", "list": "search", "srsearch": query,
        "format": "json", "srlimit": 1})
    if not data or not data.get("query", {}).get("search"):
        return None
    title = data["query"]["search"][0]["title"]
    tdata = await fetch_json(session, "https://en.wikipedia.org/w/api.php", {
        "action": "query", "prop": "extracts", "exintro": 1,
        "explaintext": 1, "titles": title, "format": "json"}, timeout=6)
    if not tdata:
        return None
    pages = tdata.get("query", {}).get("pages", {})
    for _, page in pages.items():
        extract = clean_text(page.get("extract", ""))
        if len(extract) > 60:
            if len(extract) > 500:
                cut = extract.rfind(".", 0, 500)
                extract = extract[:cut + 1] if cut > 0 else extract[:500]
            return f"<i>(из английской Википедии)</i>\n{esc(extract)}"
    return None

async def src_ddg(session, query):
    data = await fetch_json(session, "https://api.duckduckgo.com/", {
        "q": query, "format": "json", "no_html": 1}, timeout=6)
    if not data:
        return None
    parts = []
    abstract = clean_text(data.get("AbstractText", ""))
    if abstract:
        parts.append(f"<b>Основное:</b> {esc(abstract[:600])}")
    heading = data.get("Heading")
    if heading and not abstract:
        parts.append(f"Тема: {esc(heading)}")
    related = data.get("RelatedTopics", [])
    for rel in related[:3]:
        text = clean_text(rel.get("Text", ""))
        if text:
            parts.append(f"• {esc(text[:200])}")
    return "\n".join(parts) if parts else None

async def src_ai_synthesis(session, query):
    prompt = (f"Кратко и по существу объясни на русском: {query}. "
              f"Максимум 900 символов, только факты, без ссылок и приветствий.")
    url = "https://text.pollinations.ai/" + quote(prompt, safe="")
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status == 200:
                text = clean_text(await resp.text())
                if len(text) > 60:
                    return f"<b>Объяснение:</b>\n{esc(text[:900])}"
    except Exception as e:
        print(f"ai synthesis error: {e}")
    return None

async def deep_search(session, query):
    tasks = {
        "ai":  asyncio.create_task(src_ai_synthesis(session, query)),
        "ru":  asyncio.create_task(src_wiki_ru(session, query)),
        "en":  asyncio.create_task(src_wiki_en(session, query)),
        "ddg": asyncio.create_task(src_ddg(session, query)),
    }
    done, pending = await asyncio.wait(tasks.values(), timeout=12)
    for t in pending:
        t.cancel()
    results = {}
    for k, t in tasks.items():
        if t in done:
            try:
                results[k] = t.result() if not t.exception() else None
            except Exception:
                results[k] = None
        else:
            results[k] = None
    sources_ok = sum(1 for v in results.values() if v)
    facts = sum(len(v.split("\n")) for v in results.values() if v)
    bar = "█" * sources_ok + "░" * (4 - sources_ok)
    head = (f"🔍 <b>ПОИСК</b>\n"
            f"Запрос: «{esc(query)}»\n\n"
            f"📊 Проверено источников: {sources_ok}/4  {bar}\n"
            f"📄 Найдено фактов: ~{facts}\n"
            f"✅ Только текст — без ссылок\n\n")
    body_parts = []
    if results["ai"]:
        body_parts.append(f"🧠 {results['ai']}")
    if results["ru"]:
        body_parts.append(f"📘 <b>Википедия</b>\n{results['ru']}")
    if results["ddg"]:
        body_parts.append(f"🦆 <b>DuckDuckGo</b>\n{results['ddg']}")
    if results["en"]:
        body_parts.append(f"🌍 <b>English Wikipedia</b>\n{results['en']}")
    if not body_parts:
        return head + ("Ничего не нашёл. Попробуй переформулировать запрос — "
                       "например, одним-двумя словами.")
    answer = head + "\n\n".join(body_parts)
    if len(answer) > 3800:
        answer = answer[:3800] + "\n\n<i>…обрезано</i>"
    return answer

# ============================================================
#  ГЕНЕРАЦИЯ КАРТИНОК
# ============================================================

async def generate_image(session, prompt):
    enhanced = (prompt + ", highly detailed, sharp focus, "
                "professional lighting, 4k, masterpiece")
    variants = [
        ("flux", enhanced),
        ("flux", prompt),
        ("turbo", enhanced),
    ]
    for model, p in variants:
        url = (f"https://image.pollinations.ai/prompt/{quote(p, safe='')}"
               f"?width=1024&height=1024&model={model}&nologo=true&seed={int(time.time())}")
        try:
            async with session.get(url,
                                   timeout=aiohttp.ClientTimeout(total=90)) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    if len(data) > 5000:
                        return data, model
        except Exception as e:
            print(f"image error ({model}): {e}")
    return None, None

# ============================================================
#  ПОГОДА
# ============================================================

WIND_DIRS = ["северный", "северо-восточный", "восточный", "юго-восточный",
             "южный", "юго-западный", "западный", "северо-западный"]

async def get_weather(session, city):
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search",
                           {"name": city, "count": 1, "language": "ru", "format": "json"})
    if not geo or not geo.get("results"):
        return f"Город «{esc(city)}» не нашёл. Попробуй написать иначе."
    r = geo["results"][0]
    lat, lon, name = r["latitude"], r["longitude"], r.get("name", city)
    country = r.get("country", "")
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "wind_speed_10m,wind_direction_10m,precipitation_probability",
        "daily": "temperature_2m_max,temperature_2m_min", "timezone": "auto"})
    if not w:
        return "Сервис погоды недоступен."
    c, d = w["current"], w["daily"]
    wind_dir = WIND_DIRS[int((c["wind_direction_10m"] + 22) // 45) % 8]
    return (f"🌤 <b>Погода: {esc(name)}, {esc(country)}</b>\n\n"
            f"🌡 Температура: {c['temperature_2m']}°C\n"
            f"🤚 Ощущается как: {c['apparent_temperature']}°C\n"
            f"💧 Влажность: {c['relative_humidity_2m']}%\n"
            f"💨 Ветер: {wind_dir}, {c['wind_speed_10m']} км/ч\n"
            f"🌧 Вероятность осадков: {c.get('precipitation_probability', 0)}%\n"
            f"📈 Сегодня: от {d['temperature_2m_min'][0]}° до {d['temperature_2m_max'][0]}°")

# ============================================================
#  КАЛЬКУЛЯТОР (безопасный, без eval)
# ============================================================

import ast

ALLOWED_NODES = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Num, ast.Constant,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.USub, ast.UAdd,
    ast.Call, ast.Name, ast.Load, ast.Attribute,
)
ALLOWED_FUNCS = {"sqrt", "sin", "cos", "tan", "log", "pi"}
ALLOWED_NAMES = {"pi", "math"}

def _safe_eval_node(node):
    if isinstance(node, ast.Expression):
        return _safe_eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError("bad constant")
    if isinstance(node, ast.Num):
        return node.n
    if isinstance(node, ast.BinOp):
        left = _safe_eval_node(node.left)
        right = _safe_eval_node(node.right)
        if isinstance(node.op, ast.Add): return left + right
        if isinstance(node.op, ast.Sub): return left - right
        if isinstance(node.op, ast.Mult): return left * right
        if isinstance(node.op, ast.Div): return left / right
        if isinstance(node.op, ast.Pow): return left ** right
        if isinstance(node.op, ast.Mod): return left % right
        raise ValueError("bad op")
    if isinstance(node, ast.UnaryOp):
        val = _safe_eval_node(node.operand)
        if isinstance(node.op, ast.USub): return -val
        if isinstance(node.op, ast.UAdd): return +val
        raise ValueError("bad unary")
    if isinstance(node, ast.Name):
        if node.id == "pi": return math.pi
        if node.id == "math": return math
        raise ValueError("bad name")
    if isinstance(node, ast.Attribute):
        if node.attr in ALLOWED_FUNCS:
            return getattr(math, node.attr)
        raise ValueError("bad attr")
    if isinstance(node, ast.Call):
        func = _safe_eval_node(node.func)
        args = [_safe_eval_node(a) for a in node.args]
        if callable(func):
            return func(*args)
        raise ValueError("not callable")
    raise ValueError("bad node")

def safe_calc(expr):
    expr = expr.strip().replace(",", ".")
    if not expr or len(expr) > 200:
        return None
    # процент: "15% от 2000"
    m = re.match(r"^(.+?)\s*%\s*от\s*(.+)$", expr, re.IGNORECASE)
    if m:
        try:
            a = _safe_eval_node(ast.parse(m.group(1).strip(), mode="eval"))
            b = _safe_eval_node(ast.parse(m.group(2).strip(), mode="eval"))
            return str(round(a / 100 * b, 4))
        except Exception:
            return None
    expr = expr.replace("^", "**")
    expr = re.sub(r"\b(sin|cos|tan|sqrt|log)\b", r"math.\1", expr)
    expr = re.sub(r"\bpi\b", "math.pi", expr)
    try:
        tree = ast.parse(expr, mode="eval")
        result = _safe_eval_node(tree)
        return str(round(result, 6))
    except Exception:
        return None

# ============================================================
#  КУРСЫ (open.er-api.com — бесплатно, без ключа)
# ============================================================

async def get_rates(session):
    data = await fetch_json(session, "https://open.er-api.com/v6/latest/USD")
    if data and data.get("result") == "success" and "rates" in data:
        return data["rates"]
    return None

# ============================================================
#  ЗАМЕТКИ
# ============================================================

NOTES_FILE = "notes.json"

def load_notes():
    try:
        with open(NOTES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_notes(notes):
    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        json.dump(notes, f, ensure_ascii=False)

# ============================================================
#  ФАКТЫ
# ============================================================

FACTS = [
    "🌌 В наблюдаемой Вселенной больше звёзд, чем песчинок на всех пляжах Земли.",
    "🐙 У осьминога три сердца, а кровь голубого цвета.",
    "🍯 Мёд не портится — археологи находили съедобный мёд возрастом 3000 лет.",
    "⚡ Разряд молнии горячее поверхности Солнца — около 30 000°C.",
    "🧠 Мозг человека вырабатывает около 12 Ватт энергии — хватит на лампочку.",
    "🚀 Свет от Солнца идёт до Земли 8 минут 20 секунд.",
    "🦈 Акулы существовали ещё до появления деревьев.",
    "❄️ Самая низкая температура на Земле — около −89°C, Антарктида.",
    "🐜 Муравьи не спят — они чередуют короткие фазы отдыха.",
    "🍌 Бананы слегка радиоактивны из-за калия-40 — это безопасно.",
    "🌊 Мы исследовали меньше 5% океана Земли.",
    "🌑 На Луне есть «лунотрясения» — её трясёт, но слабее Земли.",
    "🦩 Фламинго розовые из-за креветок и водорослей в их рационе.",
    "🛰 Каждый день Землю облетают тысячи спутников — связь, погода, навигация.",
    "🧊 Лёд скользкий не потому, что гладкий — верхний слой тает при контакте.",
]

# ============================================================
#  МЕНЮ И ОБРАБОТЧИКИ
# ============================================================

def main_menu():
    return types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="🔍 Поиск", callback_data="help_search"),
         types.InlineKeyboardButton(text="🤖 ИИ-чат", callback_data="help_ai")],
        [types.InlineKeyboardButton(text="🎨 Картинка", callback_data="help_img"),
         types.InlineKeyboardButton(text="🌤 Погода", callback_data="help_weather")],
        [types.InlineKeyboardButton(text="🧮 Калькулятор", callback_data="help_calc"),
         types.InlineKeyboardButton(text="💱 Курс", callback_data="help_cur")],
        [types.InlineKeyboardButton(text="🎲 Факт", callback_data="fact"),
         types.InlineKeyboardButton(text="📊 Статистика", callback_data="stats")],
    ])

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        f"👋 Привет, <b>{esc(message.from_user.first_name)}</b>!\n\n"
        f"Я <b>NeAI</b> — твой быстрый помощник.\n\n"
        f"🔍 <b>найди …</b> — усиленный поиск из 4 источников, без ссылок\n"
        f"🤖 Любой вопрос — отвечу как ИИ\n"
        f"🎨 <b>нарисуй …</b> — генерация фото прямо в чат\n"
        f"🌤 <b>погода город</b> — полная сводка\n"
        f"🧮 <b>посчитай …</b>, 💱 <b>100 usd to rub</b>, 🎲 факт, 📝 заметки\n\n"
        f"⚡ Всё быстро: поиск не дольше 12 секунд.",
        reply_markup=main_menu())

@dp.callback_query(F.data == "help_search")
async def cb_search(call: types.CallbackQuery):
    await call.message.answer("🔍 Напиши: <b>найди чёрные дыры</b>")
    await call.answer()

@dp.callback_query(F.data == "help_ai")
async def cb_ai(call: types.CallbackQuery):
    await call.message.answer("🤖 Просто задай любой вопрос текстом")
    await call.answer()

@dp.callback_query(F.data == "help_img")
async def cb_img(call: types.CallbackQuery):
    await call.message.answer("🎨 Напиши: <b>нарисуй кот-космонавт на Луне</b>")
    await call.answer()

@dp.callback_query(F.data == "help_weather")
async def cb_weather(call: types.CallbackQuery):
    await call.message.answer("🌤 Напиши: <b>погода Норильск</b>")
    await call.answer()

@dp.callback_query(F.data == "help_calc")
async def cb_calc(call: types.CallbackQuery):
    await call.message.answer("🧮 Напиши: <b>посчитай (2+3)*4^2</b> или <b>15% от 2000</b>")
    await call.answer()

@dp.callback_query(F.data == "help_cur")
async def cb_cur(call: types.CallbackQuery):
    await call.message.answer("💱 Напиши: <b>курс</b> или <b>100 usd to rub</b>")
    await call.answer()

@dp.callback_query(F.data == "fact")
async def cb_fact(call: types.CallbackQuery):
    STATS["facts"] += 1
    await call.message.answer("🎲 " + random.choice(FACTS))
    await call.answer()

@dp.callback_query(F.data == "stats")
async def cb_stats(call: types.CallbackQuery):
    await call.message.answer(stats_text())
    await call.answer()

def stats_text():
    up = int(time.time() - START_TIME)
    hours, rem = divmod(up, 3600)
    minutes = rem // 60
    total = sum(STATS.values())
    lines = [f"📊 <b>Статистика NeAI</b>\n",
             f"⏱ Работаю: {hours} ч {minutes} мин\n"]
    icons = {"search": "🔍 Поиск", "ai": "🤖 ИИ-ответы", "weather": "🌤 Погода",
             "images": "🎨 Картинки", "calc": "🧮 Калькулятор",
             "currency": "💱 Курсы", "facts": "🎲 Факты", "notes": "📝 Заметки"}
    for key, label in icons.items():
        val = STATS.get(key, 0)
        bar = "▓" * min(val, 10) + "░" * (10 - min(val, 10))
        lines.append(f"{label}: {val} {bar}")
    lines.append(f"\nВсего запросов: {total}")
    return "\n".join(lines)

# ============================================================
#  ГЛАВНЫЙ ТЕКСТОВЫЙ ОБРАБОТЧИК
# ============================================================

@dp.message(F.text)
async def handle_text(message: types.Message):
    text = (message.text or "").strip()
    if not text:
        return
    low = text.lower()
    session = aiohttp.ClientSession()
    try:
        # ---------- ПОИСК ----------
        m = re.match(r"^(?:найди|что такое|кто такой|объясни|расскажи про)\s+(.+)", low)
        if m:
            query = m.group(1).strip()
            STATS["search"] += 1
            status = await message.answer("🔍 Ищу по 4 источникам…")
            result = await deep_search(session, query)
            try:
                await status.edit_text(result)
            except Exception:
                await message.answer(result)
            return

        # ---------- КАРТИНКА ----------
        m = re.match(r"^(?:нарисуй|сгенерируй|сделай картинку|картинка)\s+(.+)", low)
        if m:
            prompt = text.split(" ", 1)[1].strip() if " " in text else text
            STATS["images"] += 1
            status = await message.answer("🎨 Генерирую в максимальном качестве (flux)… "
                                          "это 10–30 секунд, ожидание того стоит")
            data, model = await generate_image(session, prompt)
            if data:
                photo = types.BufferedInputFile(data, filename="neai.jpg")
                await message.answer_photo(photo,
                    caption=f"🎨 <b>{esc(prompt)}</b>\nМодель: {model} · 1024×1024")
                await status.delete()
            else:
                await status.edit_text("😔 Генераторы заняты. Попробуй ещё раз через минуту.")
            return

        # ---------- ПОГОДА ----------
        if low.startswith("погода "):
            STATS["weather"] += 1
            city = text.split(" ", 1)[1].strip()
            status = await message.answer("🌦 Смотрю погоду…")
            res = await get_weather(session, city)
            await status.edit_text(res)
            return

        # ---------- КАЛЬКУЛЯТОР ----------
        m = re.match(r"^(?:посчитай|сколько будет|calculate)\s+(.+)", low)
        if m:
            STATS["calc"] += 1
            expr = text[m.start(1):].strip()
            result = safe_calc(expr)
            if result is not None:
                await message.answer(f"🧮 <b>{esc(expr)}</b> = <b>{esc(result)}</b>")
            else:
                await message.answer("🧮 Не смог разобрать выражение. Пример: "
                                     "<b>посчитай (2+3)*4^2</b>")
            return

        # ---------- КУРСЫ ----------
        conv = re.match(r"^(\d+(?:[.,]\d+)?)\s*([a-zа-я]{3})\s*(?:to|в)\s*([a-zа-я]{3})", low)
        if conv:
            STATS["currency"] += 1
            amount, f1, f2 = conv.groups()
            amount = float(amount.replace(",", "."))
            rates = await get_rates(session)
            if not rates:
                await message.answer("💱 Сервис курсов недоступен.")
                return
            rates_all = {k.lower(): v for k, v in rates.items()}
            rates_all["usd"] = 1.0
            f1, f2 = f1.lower(), f2.lower()
            if f1 in rates_all and f2 in rates_all:
                result = amount / rates_all[f1] * rates_all[f2]
                await message.answer(
                    f"💱 {amount:g} {f1.upper()} = <b>{result:,.2f} {f2.upper()}</b>")
            else:
                await message.answer("💱 Поддерживаю: usd, eur, rub, cny, gbp")
            return
        if low in ("курс", "курс валют"):
            STATS["currency"] += 1
            rates = await get_rates(session)
            if rates:
                rub = rates.get("RUB", 0)
                await message.answer(
                    "💱 <b>Курсы к рублю</b>\n\n"
                    f"💵 USD: {rub:.2f} ₽\n"
                    f"💶 EUR: {rub / rates.get('EUR', 1):.2f} ₽\n"
                    f"🇨🇳 CNY: {rub / rates.get('CNY', 1):.2f} ₽\n"
                    f"🇬🇧 GBP: {rub / rates.get('GBP', 1):.2f} ₽")
            else:
                await message.answer("💱 Сервис курсов недоступен.")
            return

        # ---------- ФАКТ ----------
        if low in ("факт", "дай факт"):
            STATS["facts"] += 1
            await message.answer("🎲 " + random.choice(FACTS))
            return

        # ---------- ЗАМЕТКИ ----------
        m = re.match(r"^заметка\s+(.+)", low)
        if m:
            STATS["notes"] += 1
            notes = load_notes()
            uid = str(message.from_user.id)
            notes.setdefault(uid, []).append(text.split(" ", 1)[1].strip())
            save_notes(notes)
            await message.answer(f"📝 Сохранил. Всего заметок: {len(notes[uid])}")
            return
        if low in ("заметки", "мои заметки"):
            notes = load_notes().get(str(message.from_user.id), [])
            if notes:
                body = "\n".join(f"• {esc(n)}" for n in notes[-15:])
                await message.answer(f"📝 <b>Твои заметки:</b>\n\n{body}")
            else:
                await message.answer("📝 Заметок нет. Добавь: <b>заметка купить хлеб</b>")
            return

        # ---------- СТАТИСТИКА ----------
        if low in ("/stats", "статистика"):
            await message.answer(stats_text())
            return

        # ---------- ИИ-ЧАТ ----------
        STATS["ai"] += 1
        status = await message.answer("🤖 Думаю…")
        prompt = ("Ты дружелюбный ИИ-помощник NeAI. Отвечай кратко и по делу на русском.\n\n"
                  "Пользователь: " + text)
        url = "https://text.pollinations.ai/" + quote(prompt, safe="")
        ai_text = await fetch_text(session, url, timeout=20)
        if ai_text and len(clean_text(ai_text)) > 10:
            answer = esc(clean_text(ai_text)[:3500])
        else:
            answer = "🤔 Не смог получить ответ. Попробуй ещё раз или переформулируй."
        try:
            await status.edit_text(answer)
        except Exception:
            await message.answer(answer)
    finally:
        await session.close()

# ============================================================
#  ЗАПУСК
# ============================================================

async def polling_loop():
    while True:
        try:
            await dp.start_polling(bot)
        except Exception as e:
            print(f"Polling error: {e}, перезапуск через 5 сек")
            await asyncio.sleep(5)

async def main():
    await start_web_server()
    print("NeAI started OK")
    await polling_loop()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        print(f"Критическая ошибка: {e}")
