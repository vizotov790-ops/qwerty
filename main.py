# -*- coding: utf-8 -*-
# NeAI v4.2 — Telegram-бот для Render (исправлен ast.Num -> ast.Constant)
import os
import io
import ast
import math
import asyncio
import operator
import aiohttp
import random
import time
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.markdown import hbold, hitalic
from aiohttp import web

# --- КОНФИГУРАЦИЯ ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    print("ОШИБКА: Не найден BOT_TOKEN!")
    exit(1)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
START_TIME = time.time()

STATS = {"ai": 0, "search": 0, "weather": 0, "calc": 0, "currency": 0,
         "image": 0, "fact": 0, "notes": 0}
NOTES_FILE = "notes.txt"
dialog_memory = {}  # user_id -> list[(role, text)]

# --- ВЕБ-СЕРВЕР ДЛЯ RENDER ---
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
    print(f"Web server started on port {port}")

# --- УТИЛИТЫ ---
def esc(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def clean_text(t: str) -> str:
    import re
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

def fmt_progress(done: int, total: int, width: int = 12) -> str:
    pct = int(done * 100 / total) if total else 0
    filled = int(done * width / total) if total else 0
    return "█" * filled + "░" * (width - filled) + f" {pct}%"

def bar10(value: float) -> str:
    filled = max(0, min(10, int(value)))
    return "▓" * filled + "░" * (10 - filled)

# --- AI (Pollinations, без ключей) ---
AI_URL = "https://text.pollinations.ai/"
AI_MODELS = ["openai", "mistral", "llama"]

async def ask_ai(prompt: str, user_id: int) -> str:
    mem = dialog_memory.setdefault(user_id, [])
    mem.append(("user", prompt))
    if len(mem) > 10:
        mem[:] = mem[-10:]
    context = "\n".join(f"{'Пользователь' if r == 'user' else 'NeAI'}: {t}" for r, t in mem)
    sys_prompt = ("Ты — NeAI, дружелюбный умный ассистент. Отвечай кратко, по делу и живо "
                  "на русском. Не давай ссылок. Сегодня ты полезный собеседник.\n\nДиалог:\n" + context)
    last_error = None
    async with aiohttp.ClientSession() as session:
        for model in AI_MODELS:
            try:
                async with session.get(AI_URL, params={
                    "q": sys_prompt[:6000], "model": model, "seed": random.randint(1, 999999)
                }, timeout=aiohttp.ClientTimeout(total=25)) as resp:
                    if resp.status == 200:
                        text = (await resp.text()).strip()
                        if text and len(text) > 5:
                            mem.append(("ai", text[:500]))
                            return clean_text(text)
            except Exception as e:
                last_error = e
    print(f"AI error: {last_error}")
    mem.append(("ai", "Ответ недоступен"))
    return "😵 Нейросети не ответили. Попробуй ещё раз через минуту."

# --- ПОИСК: 4 источника параллельно ---
async def fetch_json(session, url, params=None):
    try:
        async with session.get(url, params=params,
                               timeout=aiohttp.ClientTimeout(total=8)) as resp:
            if resp.status == 200:
                return await resp.json(content_type=None)
            return None
    except Exception:
        return None

async def search_ai_summary(session, query):
    try:
        async with session.get(AI_URL, params={
            "q": f"Объясни кратко и фактами на русском (5-7 предложений, без ссылок): {query}",
            "model": "openai", "seed": random.randint(1, 999999)
        }, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status == 200:
                text = (await resp.text()).strip()
                if text and len(text) > 50:
                    return clean_text(text[:1500])
    except Exception:
        pass
    return None

async def search_wiki_ru(session, query):
    data = await fetch_json(session, "https://ru.wikipedia.org/w/api.php", {
        "action": "query", "list": "search", "srsearch": query,
        "format": "json", "srlimit": 3})
    if not data or not data.get("query", {}).get("search"):
        return []
    out = []
    for item in data["query"]["search"][:3]:
        title = item["title"]
        tdata = await fetch_json(session, "https://ru.wikipedia.org/w/api.php", {
            "action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1,
            "titles": title, "format": "json"})
        extract = ""
        if tdata:
            pages = tdata.get("query", {}).get("pages", {})
            pid = next(iter(pages), None)
            if pid:
                extract = clean_text(pages[pid].get("extract", ""))[:600]
        out.append((title, extract or clean_text(item.get("snippet", ""))))
    return out

async def search_wiki_en(session, query):
    data = await fetch_json(session, "https://en.wikipedia.org/w/api.php", {
        "action": "query", "list": "search", "srsearch": query,
        "format": "json", "srlimit": 2})
    if not data or not data.get("query", {}).get("search"):
        return []
    out = []
    for item in data["query"]["search"][:2]:
        tdata = await fetch_json(session, "https://en.wikipedia.org/w/api.php", {
            "action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1,
            "titles": item["title"], "format": "json"})
        extract = ""
        if tdata:
            pages = tdata.get("query", {}).get("pages", {})
            pid = next(iter(pages), None)
            if pid:
                extract = clean_text(pages[pid].get("extract", ""))[:400]
        out.append((item["title"], extract))
    return out

async def search_ddg(session, query):
    data = await fetch_json(session, "https://api.duckduckgo.com/", {
        "q": query, "format": "json", "no_html": 1, "skip_disambig": 1})
    if not data:
        return None, []
    abstract = clean_text(data.get("AbstractText") or "")
    related = [clean_text(t.get("Text", "")) for t in (data.get("RelatedTopics") or [])
               if t.get("Text")][:4]
    return (abstract or None), related

async def run_search(query: str):
    """Все 4 источника параллельно, общий лимит 12 секунд."""
    async def guard(coro):
        try:
            return await asyncio.wait_for(coro, timeout=11)
        except Exception:
            return None

    async with aiohttp.ClientSession() as session:
        results = await asyncio.gather(
            guard(search_ai_summary(session, query)),
            guard(search_wiki_ru(session, query)),
            guard(search_wiki_en(session, query)),
            guard(search_ddg(session, query)),
        )
    ai_sum, wiki_ru, wiki_en, (ddg_abs, ddg_rel) = results
    sources_done = sum(1 for r in [ai_sum, wiki_ru, wiki_en, ddg_abs or ddg_rel] if r)
    facts = 0
    facts += 1 if ai_sum else 0
    facts += len(wiki_ru)
    facts += len(wiki_en)
    facts += len(ddg_rel) + (1 if ddg_abs else 0)
    return {"ai": ai_sum, "ru": wiki_ru, "en": wiki_en,
            "ddg": ddg_abs, "rel": ddg_rel, "done": sources_done, "facts": facts}

def build_search_report(query: str, r: dict) -> str:
    lines = [
        f"🔍 <b>УСИЛЕННЫЙ ПОИСК</b>",
        f"Запрос: «{esc(query)}»\n",
        f"📊 Проверено источников: <b>{r['done']} из 4</b>  {fmt_progress(r['done'], 4)}",
        f"🧩 Найдено фактов: <b>{r['facts']}</b>",
        f"🚫 Ссылок не выдаю — только суть\n",
    ]
    if r["ai"]:
        lines.append(f"🧠 <b>Синтез ИИ</b>\n{esc(r['ai'])}\n")
    if r["ru"]:
        lines.append("📘 <b>Википедия (русская)</b>")
        for i, (t, e) in enumerate(r["ru"], 1):
            if e:
                lines.append(f"<b>{i}. {esc(t)}</b>\n{esc(e)}")
        lines.append("")
    if r["en"]:
        lines.append("🌍 <b>Wikipedia (english)</b>")
        for i, (t, e) in enumerate(r["en"], 1):
            if e:
                lines.append(f"<b>{i}. {esc(t)}</b>\n{esc(e)}")
        lines.append("")
    if r["ddg"]:
        lines.append(f"🦆 <b>DuckDuckGo</b>\n{esc(r['ddg'])}\n")
    if r["rel"]:
        lines.append("🔗 <b>Связанные факты:</b>")
        for t in r["rel"]:
            lines.append(f"• {esc(t)}")
        lines.append("")
    if r["done"] == 0:
        lines.append("😕 Ничего не нашлось. Попробуй переформулировать: короче и конкретнее.")
    return "\n".join(lines)

# --- ПОГОДА (Open-Meteo) ---
WCODE = {0: ("☀️", "Ясно"), 1: ("🌤", "Преимущественно ясно"), 2: ("⛅️", "Переменная облачность"),
         3: ("☁️", "Пасмурно"), 45: ("🌫", "Туман"), 48: ("🌫", "Изморозь"),
         51: ("🌦", "Морось"), 53: ("🌦", "Морось"), 55: ("🌧", "Сильная морось"),
         61: ("🌧", "Небольшой дождь"), 63: ("🌧", "Дождь"), 65: ("🌧", "Сильный дождь"),
         71: ("🌨", "Небольшой снег"), 73: ("🌨", "Снег"), 75: ("❄️", "Сильный снег"),
         80: ("🌦", "Ливни"), 81: ("🌧", "Ливни"), 82: ("⛈", "Сильные ливни"),
         95: ("⛈", "Гроза"), 96: ("⛈", "Гроза с градом"), 99: ("⛈", "Гроза с градом")}
WIND = ["штиль", "тихий", "лёгкий", "слабый", "умеренный", "свежий", "сильный",
        "крепкий", "очень крепкий", "шторм"]

async def get_weather(session, city):
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search",
                           {"name": city, "count": 1, "language": "ru", "format": "json"})
    if not geo or not geo.get("results"):
        return f"🌪 Не нашёл город «{esc(city)}». Попробуй написать иначе."
    r = geo["results"][0]
    lat, lon = r["latitude"], r["longitude"]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "wind_speed_10m,weather_code,precipitation_probability",
        "daily": "temperature_2m_max,temperature_2m_min",
        "current_units": "celsius,kmh", "timezone": "auto"})
    if not w:
        return "🌧 Сервис погоды временно недоступен."
    c = w["current"]
    emoji, desc = WCODE.get(c["weather_code"], ("🌡", "Погода"))
    wi = min(int(c["wind_speed_10m"] // 6), 9)
    return (
        f"🌍 <b>{esc(r['name'])}</b>"
        f"<i>{', ' + esc(r.get('country', '')) if r.get('country') else ''}</i>\n\n"
        f"{emoji} <b>{desc}</b>\n"
        f"🌡 Температура: <b>{round(c['temperature_2m'])}°C</b>\n"
        f"🤔 Ощущается как: {round(c['apparent_temperature'])}°C\n"
        f"💧 Влажность: {c['relative_humidity_2m']}%\n"
        f"💨 Ветер: {WIND[wi]} ({round(c['wind_speed_10m'])} км/ч)\n"
        f"☔️ Осадки: {c.get('precipitation_probability', 0)}%\n"
        f"🔺 Днём до {round(w['daily']['temperature_2m_max'][0])}°C, "
        f"🔻 ночью до {round(w['daily']['temperature_2m_min'][0])}°C")

# --- КУРСЫ ВАЛЮТ ---
async def get_rates(session):
    data = await fetch_json(session, "https://api.exchangerate.host/latest",
                            {"base": "USD", "symbols": "RUB,EUR,GBP,CNY,JPY,KZT"})
    if not data or "rates" not in data:
        return None
    return data["rates"]

CONVERT = {"usd": "USD", "рубль": "RUB", "rub": "RUB", "руб": "RUB", "евро": "EUR",
           "eur": "EUR", "фунт": "GBP", "gbp": "GBP", "юань": "CNY", "cny": "CNY",
           "йена": "JPY", "jpy": "JPY", "тенге": "KZT", "kzt": "KZT"}

# --- КАЛЬКУЛЯТОР (исправлен для Python 3.12+) ---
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
               "ceil": math.ceil}
        if fname in fns:
            return fns[fname](*args)
    raise ValueError("нельзя вычислить")

def do_calc(expr: str):
    expr = (expr.replace("^", "**").replace("х", "*").replace("Х", "*")
            .replace(",", "."))
    m = re_percent(expr)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return f"{a}% от {b:g} = <b>{a * b / 100:g}</b>"
    tree = ast.parse(expr, mode="eval")
    val = safe_calc(tree.body)
    if isinstance(val, float):
        val = round(val, 6)
        if val == int(val):
            val = int(val)
    return f"🧮 <code>{esc(expr.replace('**', '^'))}</code> = <b>{val}</b>"

def re_percent(expr):
    import re
    return re.match(r"^\s*(-?[\d.]+)\s*%\s*от\s*(-?[\d.]+)\s*$", expr)

# --- ГЕНЕРАЦИЯ КАРТИНОК (Pollinations flux) ---
IMG_STYLES = ", ultra detailed, sharp focus, vivid colors, professional quality, 4k"

async def generate_image(session, prompt: str):
    full_prompt = prompt + IMG_STYLES
    attempts = [
        (f"https://image.pollinations.ai/prompt/{full_prompt}", {"width": 1024, "height": 1024, "model": "flux", "nologo": "true"}),
        (f"https://image.pollinations.ai/prompt/{prompt}", {"width": 1024, "height": 1024, "model": "flux"}),
        (f"https://image.pollinations.ai/prompt/{prompt}", {"width": 1024, "height": 1024, "model": "turbo"}),
    ]
    for url, params in attempts:
        for retry in range(2):
            try:
                async with session.get(url, params=params,
                                       timeout=aiohttp.ClientTimeout(total=90)) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        if len(data) > 5000:
                            return data
            except Exception:
                pass
            await asyncio.sleep(3)
    return None

# --- ЗАМЕТКИ ---
def load_notes():
    try:
        with open(NOTES_FILE, "r", encoding="utf-8") as f:
            return eval(f.read())
    except Exception:
        return {}

def save_notes(notes):
    with open(NOTES_FILE, "w", encoding="utf-8") as f:
        f.write(repr(notes))

# --- ФАКТЫ ---
FACTS = ["Космос: сутки на Венере длиннее её года.", "Океан: в Марианской впадине глубже Эвереста.", "Сердце кита бьётся 2 раза в минуту.", "Бананы — ягоды, а клубника — нет.", "Мёд не портится тысячелетиями.", "Свет от Солнца идёт до нас 8 минут.", "У осьминога три сердца и голубая кровь.", "Молния в 5 раз горячее поверхности Солнца.", "Человек использует только 10% мозговой мощи — это миф.", "Самый быстрый ветер на Земле — 403 км/ч.", "Акулы существовали раньше деревьев.", "Сердце креветки находится в голове.", "В Норильске за год до 270 дней со снегом."]

# --- КЛАВИАТУРА ---
def main_menu():
    kb = [
        [types.KeyboardButton(text="🔍 Поиск"), types.KeyboardButton(text="🤖 ИИ-чат")],
        [types.KeyboardButton(text="🎨 Картинка"), types.KeyboardButton(text="🌤 Погода")],
        [types.KeyboardButton(text="🧮 Калькулятор"), types.KeyboardButton(text="💱 Курс")],
        [types.KeyboardButton(text="🎲 Факт"), types.KeyboardButton(text="📝 Заметки")],
        [types.KeyboardButton(text="📊 Статистика"), types.KeyboardButton(text="❓ Помощь")],
    ]
    return types.ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

HELP_TEXT = ("ℹ️ <b>NeAI — справка</b>\n\n"
             "🔍 <b>Поиск</b>: напиши «найди …» или целое предложение — «найди как работает интернет»\n"
             "🤖 <b>ИИ</b>: просто пиши вопрос\n"
             "🎨 <b>Картинка</b>: «нарисуй кот-космонавт»\n"
             "🌤 <b>Погода</b>: «погода Москва»\n"
             "🧮 <b>Калькулятор</b>: «посчитай (2+3)^2 + sqrt(16)», «15% от 2000»\n"
             "💱 <b>Курс</b>: «курс», «100 usd to rub»\n"
             "📝 <b>Заметки</b>: «заметка купить хлеб»\n\n"
             "Бот живой: не спит, не теряет память диалога и всегда на связи 🚀")

# --- ОБРАБОТЧИКИ ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        f"👋 Привет, <b>{esc(message.from_user.first_name)}</b>!\n\n"
        f"Я — <b>NeAI v4.2</b>: ищу без ссылок, болтаю с памятью, рисую, считаю и смотрю погоду.\n\n"
        f"Напиши «найди чёрные дыры» или жми кнопку 👇",
        parse_mode="HTML", reply_markup=main_menu())

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(HELP_TEXT, parse_mode="HTML")

@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    await send_stats(message)

async def send_stats(message: types.Message):
    up = int(time.time() - START_TIME)
    hours, rem = divmod(up, 3600)
    minutes = rem // 60
    total = sum(STATS.values())
    lines = [f"📊 <b>Статистика NeAI</b>\n",
             f"⏱ Аптайм: {hours} ч {minutes} мин\n",
             f"⚡️ Всего запросов: <b>{total}</b>\n"]
    icons = {"ai": "🤖", "search": "🔍", "weather": "🌤", "calc": "🧮",
             "currency": "💱", "image": "🎨", "fact": "🎲", "notes": "📝"}
    for k, v in STATS.items():
        lines.append(f"{icons[k]} {k.capitalize()}: {bar10(min(v, 10))} {v}")
    await message.answer("\n".join(lines), parse_mode="HTML")

@dp.message(F.text)
async def handle_text(message: types.Message):
    text = (message.text or "").strip()
    tl = text.lower()
    uid = message.from_user.id

    if text == "🔍 Поиск":
        await message.answer("🔍 Напиши: «найди …» — хоть одно слово, хоть целое предложение.")
        return
    if text == "🤖 ИИ-чат":
        await message.answer("🤖 Просто напиши любой вопрос — я помню наш диалог!")
        return
    if text == "🎨 Картинка":
        await message.answer("🎨 Напиши: «нарисуй …» — например, «нарисуй город будущего».")
        return
    if text == "🌤 Погода":
        await message.answer("🌤 Напиши: «погода Москва» или «погода Норильск».")
        return
    if text == "🧮 Калькулятор":
        await message.answer("🧮 Напиши: «посчитай (2+3)^2», «sqrt(144)», «15% от 2000».")
        return
    if text == "💱 Курс":
        STATS["currency"] += 1
        async with aiohttp.ClientSession() as session:
            rates = await get_rates(session)
        if rates:
            await message.answer(
                f"💱 <b>Курсы (на 1 USD)</b>\n\n"
                f"🇷🇺 Рубль: {rates.get('RUB', '—')}\n"
                f"🇪🇺 Евро: {round(rates.get('RUB', 0) / rates.get('EUR', 1), 3)}\n"
                f"🇬🇧 Фунт: {round(rates.get('RUB', 0) / rates.get('GBP', 1), 3)}\n"
                f"🇨🇳 Юань: {round(rates.get('RUB', 0) / rates.get('CNY', 1), 3)}\n"
                f"🇰🇿 Тенге: {rates.get('KZT', '—')}\n\n"
                f"Конвертация: «100 usd to rub»", parse_mode="HTML")
        else:
            await message.answer("💱 Курсы временно недоступны.")
        return
    if text == "🎲 Факт":
        STATS["fact"] += 1
        await message.answer(f"🎲 <b>Факт:</b>\n\n{esc(random.choice(FACTS))}", parse_mode="HTML")
        return
    if text == "📝 Заметки":
        notes = load_notes().get(uid, [])
        if not notes:
            await message.answer("📝 Заметок нет. Добавь: «заметка купить хлеб».")
        else:
            body = "\n".join(f"{i}. {esc(n)}" for i, n in enumerate(notes, 1))
            await message.answer(f"📝 <b>Твои заметки:</b>\n\n{body}", parse_mode="HTML")
        return
    if text == "📊 Статистика":
        await send_stats(message)
        return
    if text == "❓ Помощь":
        await message.answer(HELP_TEXT, parse_mode="HTML")
        return

    # --- заметка ---
    if tl.startswith("заметка "):
        note = text[8:].strip()
        notes = load_notes()
        notes.setdefault(uid, []).append(note)
        save_notes(notes)
        STATS["notes"] += 1
        await message.answer(f"📝 Сохранил: «{esc(note)}» (всего заметок: {len(notes[uid])})",
                             parse_mode="HTML")
        return

    # --- погода ---
    if tl.startswith("погода "):
        STATS["weather"] += 1
        city = text[7:].strip()
        await message.answer(f"🌦 Смотрю погоду в «{esc(city)}»…", parse_mode="HTML")
        async with aiohttp.ClientSession() as session:
            res = await get_weather(session, city)
        await message.answer(res, parse_mode="HTML")
        return

    # --- калькулятор ---
    if tl.startswith("посчитай") or tl.startswith("сколько будет"):
        STATS["calc"] += 1
        expr = text.replace("посчитай", "").replace("сколько будет", "").strip()
        try:
            await message.answer(do_calc(expr), parse_mode="HTML")
        except Exception:
            await message.answer("🧮 Не смог вычислить. Пример: «посчитай (2+3)^2 + sqrt(16)».")
        return

    # --- конвертация валют ---
    import re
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
                    await message.answer(f"💱 {amount:g} {n1} = <b>{round(result, 2):g} {n2}</b>",
                                         parse_mode="HTML")
                    return
                except KeyError:
                    pass
        await message.answer("💱 Не понял валюты. Пример: «100 usd to rub».")
        return

    # --- картинка ---
    if tl.startswith(("нарисуй", "картинка ", "сгенерируй")):
        STATS["image"] += 1
        prompt = text
        for p in ("нарисуй ", "картинка ", "сгенерируй "):
            if tl.startswith(p):
                prompt = text[len(p):].strip()
                break
        wait_msg = await message.answer(f"🎨 Рисую «{esc(prompt)}»…flux старается, это 10–40 сек ⏳")
        async with aiohttp.ClientSession() as session:
            img = await generate_image(session, prompt)
        if img:
            photo = types.BufferedInputFile(img, filename="neai.png")
            await wait_msg.delete()
            await message.answer_photo(photo, caption=f"🎨 «{esc(prompt)}» — NeAI art")
        else:
            await wait_msg.edit_text("😵 Генератор перегружен. Попробуй ещё раз через минуту.")
        return

    # --- усиленный поиск ---
    if tl.startswith(("найди", "что такое", "кто такой", "объясни", "расскажи про", "поиск ")):
        STATS["search"] += 1
        query = text
        for p in ("найди ", "что такое ", "кто такой ", "объясни ", "расскажи про ", "поиск "):
            if tl.startswith(p):
                query = text[len(p):].strip()
                break
        if not query:
            query = text
        status = await message.answer(
            f"🔍 <b>УСИЛЕННЫЙ ПОИСК</b>\nЗапрос: «{esc(query)}»\n\n"
            f"🧠 ИИ-синтез ⏳\n📘 Википедия RU ⏳\n🌍 Wikipedia EN ⏳\n🦆 DuckDuckGo ⏳\n\n"
            f"📊 Проверено источников: 0 из 4  {fmt_progress(0, 4)}",
            parse_mode="HTML")
        task = asyncio.create_task(run_search(query))
        done_count = 0
        while not task.done() and done_count < 3:
            await asyncio.sleep(4)
            done_count += 1
            try:
                await status.edit_text(
                    f"🔍 <b>УСИЛЕННЫЙ ПОИСК</b>\nЗапрос: «{esc(query)}»\n\n"
                    f"🧠 ИИ-синтез ⏳\n📘 Википедия RU ⏳\n🌍 Wikipedia EN ⏳\n🦆 DuckDuckGo ⏳\n\n"
                    f"📊 Опрос источников… {fmt_progress(done_count, 3, 10)}",
                    parse_mode="HTML")
            except Exception:
                pass
        r = await task
        report = build_search_report(query, r)
        for part in split_msg(report):
            await message.answer(part, parse_mode="HTML")
        try:
            await status.delete()
        except Exception:
            pass
        return

    # --- иначе: ИИ-чат ---
    STATS["ai"] += 1
    thinking = await message.answer("🤖 Думаю…")
    answer = await ask_ai(text, uid)
    for part in split_msg(esc(answer)):
        await message.answer(part, parse_mode="HTML")
    try:
        await thinking.delete()
    except Exception:
        pass

# --- ГЛАВНЫЙ ЦИКЛ ---
async def main():
    await start_web_server()
    print("NeAI started OK")
    while True:
        try:
            await dp.start_polling(bot)
        except Exception as e:
            print(f"Polling error: {e}, restart in 5s")
            await asyncio.sleep(5)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        print(f"Критическая ошибка: {e}")
