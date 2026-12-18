import os
import asyncio
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.enums import ParseMode
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiohttp import web
import html as html_mod
import re
import json

# ================= КОНФИГУРАЦИЯ =================
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    print("ERROR: BOT_TOKEN not found")
    raise SystemExit(1)

bot = Bot(token=BOT_TOKEN, parse_mode=ParseMode.HTML)
dp = Dispatcher()

STATS = {"ai": 0, "search": 0, "weather": 0, "calc": 0, "notes": 0, "currency": 0, "image": 0, "fact": 0}
NOTES_FILE = "user_notes.json"

def load_notes():
    try:
        with open(NOTES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

user_notes = load_notes()

def save_notes():
    try:
        with open(NOTES_FILE, "w", encoding="utf-8") as f:
            json.dump(user_notes, f, ensure_ascii=False)
    except Exception:
        pass

user_states = {}
ai_history = {}

# ================= УТИЛИТЫ =================

def esc(t: str) -> str:
    return html_mod.escape(str(t), quote=False)

async def safe_send(message, text, kb=None):
    try:
        await message.answer(text, reply_markup=kb)
    except Exception:
        try:
            await message.answer(esc(text))
        except Exception:
            pass

def trim(text: str, limit: int = 3800) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n\n... (ответ обрезан, слишком длинный)"

def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🤖 ИИ-ассистент", callback_data="ai"),
         InlineKeyboardButton(text="🔍 Поиск", callback_data="search")],
        [InlineKeyboardButton(text="🌤 Погода", callback_data="weather"),
         InlineKeyboardButton(text="🧮 Калькулятор", callback_data="calc")],
        [InlineKeyboardButton(text="💱 Курс валют", callback_data="currency"),
         InlineKeyboardButton(text="🎲 Факт дня", callback_data="fact")],
        [InlineKeyboardButton(text="📝 Заметки", callback_data="notes"),
         InlineKeyboardButton(text="📊 Статистика", callback_data="stats")],
        [InlineKeyboardButton(text="ℹ️ Помощь", callback_data="help")]
    ])

async def fetch_json(session, url, params=None):
    try:
        async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=12)) as resp:
            if resp.status == 200:
                return await resp.json()
    except Exception as e:
        print("fetch error:", url, e)
    return None

# ================= AI (Pollinations, бесплатно) =================
SYSTEM_PROMPT = (
    "Ты — Нейро, ядро Telegram-бота NeAI. Отвечай на языке пользователя (по умолчанию русский). "
    "Кратко и по делу: 1-3 абзаца или список. Без воды и канцелярита. Начинай с сути. "
    "Не выдумывай факты. Если не уверен — скажи прямо."
)

async def ask_ai(user_id: int, text: str) -> str:
    hist = ai_history.get(user_id, [])[-10:]
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += hist
    messages.append({"role": "user", "content": text})

    url = "https://text.pollinations.ai/openai"
    payload = {"model": "openai", "messages": messages}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=45)) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    if content:
                        hist.append({"role": "user", "content": text})
                        hist.append({"role": "assistant", "content": content})
                        ai_history[user_id] = hist[-10:]
                        return content
    except Exception as e:
        print("AI error:", e)
    return None

async def ask_image(prompt: str) -> bytes:
    import urllib.parse
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=90)) as resp:
                if resp.status == 200:
                    return await resp.read()
    except Exception as e:
        print("image error:", e)
    return None

# ================= ПОИСК =================

def clean_html(t: str) -> str:
    t = re.sub(r"<[^>]+>", "", t)
    return t.replace("&quot;", '"').replace("&amp;", "&").replace("&nbsp;", " ").strip()

async def search_wiki(session, query):
    s = await fetch_json(session, "https://ru.wikipedia.org/w/api.php",
                         {"action": "query", "list": "search", "srsearch": query,
                          "format": "json", "srlimit": 3})
    if not s or not s.get("query", {}).get("search"):
        return []
    out = []
    for item in s["query"]["search"][:3]:
        title = item["title"]
        snip = clean_html(item.get("snippet", ""))
        out.append((title, snip))
    return out

async def search_ddg(session, query):
    data = await fetch_json(session, "https://api.duckduckgo.com/",
                            {"q": query, "format": "json", "no_html": 1, "skip_disambig": 1})
    if not data:
        return None, []
    abstract = data.get("AbstractText") or ""
    related = [t.get("Text", "") for t in (data.get("RelatedTopics") or []) if isinstance(t, dict) and t.get("Text")]
    return (abstract or None), related[:3]

# ================= ПОГОДА =================
WCODES = {
    0: "☀️ Ясно", 1: "🌤 Преимущественно ясно", 2: "⛅ Переменная облачность",
    3: "☁️ Пасмурно", 45: "🌫 Туман", 48: "🌫 Изморозь", 51: "🌦 Морось",
    53: "🌦 Морось", 55: "🌧 Сильная морось", 61: "🌧 Небольшой дождь",
    63: "🌧 Дождь", 65: "🌧 Сильный дождь", 66: "🌧 Ледяной дождь",
    71: "🌨 Небольшой снег", 73: "🌨 Снег", 75: "❄️ Сильный снег",
    77: "🌨 Снежные зёрна", 80: "🌦 Ливень", 81: "🌧 Ливень",
    82: "⛈ Сильный ливень", 85: "🌨 Снежный ливень", 86: "🌨 Сильный снежный ливень",
    95: "⛈ Гроза", 96: "⛈ Гроза с градом", 99: "⛈ Сильная гроза с градом"
}

DIRS = ["северный", "северо-восточный", "восточный", "юго-восточный",
        "южный", "юго-западный", "западный", "северо-западный"]

async def get_weather(session, city):
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search",
                           {"name": city, "count": 1, "language": "ru", "format": "json"})
    if not geo or not geo.get("results"):
        return None
    r = geo["results"][0]
    lat, lon = r["latitude"], r["longitude"]
    name = r.get("name", city)
    country = r.get("country", "")
    admin = r.get("admin1", "")
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,wind_direction_10m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min",
        "timezone": "auto"})
    if not w:
        return None
    c = w.get("current", {})
    d = w.get("daily", {})
    temp = c.get("temperature_2m", "?")
    feels = c.get("apparent_temperature", "?")
    hum = c.get("relative_humidity_2m", "?")
    wind = c.get("wind_speed_10m", "?")
    wdir = int(c.get("wind_direction_10m", 0))
    wcode = c.get("weather_code", 0)
    tmax = d.get("temperature_2m_max", ["?"])[0] if d.get("temperature_2m_max") else "?"
    tmin = d.get("temperature_2m_min", ["?"])[0] if d.get("temperature_2m_min") else "?"
    wind_dir = DIRS[round(wdir / 45) % 8]
    desc = WCODES.get(wcode, "🌀 Непогода")
    place = name + (f", {admin}" if admin else "") + (f", {country}" if country else "")
    return (f"<b>🌤 Погода: {esc(place)}</b>\n\n"
            f"{desc}\n"
            f"🌡 Температура: <b>{temp}°C</b> (ощущается как {feels}°C)\n"
            f"💧 Влажность: {hum}%\n"
            f"💨 Ветер: {wind} км/ч, {wind_dir}\n"
            f"📈 Днём до {tmax}°C, ночью до {tmin}°C")

# ================= КАЛЬКУЛЯТОР =================

def calc(expr: str):
    expr = expr.replace("х", "*").replace("×", "*").replace(",", ".").replace("^", "**").replace(":", "/")
    if not re.fullmatch(r"[0-9+\-*/().\s\*a-z]+", expr.lower()):
        raise ValueError("bad chars")
    expr = expr.replace("sqrt", "##SQRT##").replace("pi", "##PI##").replace("sin", "##SIN##").replace("cos", "##COS##").replace("tan", "##TAN##")
    expr = re.sub(r"[a-zA-Z]+", "", expr)
    expr = expr.replace("##SQRT##", "sqrt").replace("##PI##", "pi").replace("##SIN##", "sin").replace("##COS##", "cos").replace("##TAN##", "tan")
    allowed = {k: __import__("math").__dict__[k] for k in ("sqrt", "pi", "sin", "cos", "tan")}
    result = eval(expr, {"__builtins__": {}}, allowed)
    if isinstance(result, float) and result == int(result):
        result = int(result)
    return result

# ================= КУРСЫ =================
CURRENCY_NAMES = {"usd": "доллар США", "eur": "евро", "gbp": "фунт стерлингов", "cny": "юань",
                  "rub": "рубль", "kzt": "тенге", "jpy": "иена", "chf": "швейцарский франк"}

async def get_currency(session, amount: float, base: str, quote: str):
    data = await fetch_json(session, f"https://open.er-api.com/v6/latest/{base.upper()}")
    if not data or "rates" not in data:
        return None
    rate = data["rates"].get(quote.upper())
    if rate is None:
        return None
    result = amount * rate
    bn = CURRENCY_NAMES.get(base.lower(), base.upper())
    qn = CURRENCY_NAMES.get(quote.lower(), quote.upper())
    return (f"<b>💱 Курс валют</b>\n\n"
            f"{amount:g} {esc(bn)} = <b>{result:,.2f} {esc(qn)}</b>\n"
            f"1 {base.upper()} = {rate:.4f} {quote.upper()}")

# ================= ФАКТЫ =================

async def get_fact(session):
    data = await fetch_json(session, "https://ru.wikipedia.org/api/rest_v1/page/random/summary")
    if not data or not data.get("extract"):
        return None
    title = data.get("title", "")
    extract = data.get("extract", "")[:400]
    return f"<b>🎲 Факт:</b> <b>{esc(title)}</b>\n\n{esc(extract)}"

# ================= ВЕБ-СЕРВЕР (health check + не спать) =================

async def health(request):
    return web.Response(text="NeAI is alive!")

async def start_web():
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", 10000)))
    await site.start()
    print("Web server started on port", os.getenv("PORT", 10000))

# ================= ХЕНДЛЕРЫ =================

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await safe_send(message,
        f"👋 Привет, <b>{esc(message.from_user.first_name)}</b>!\n\n"
        f"Я <b>NeAI</b> — умный бот. Умею:\n"
        f"🤖 Отвечать на любые вопросы (ИИ)\n"
        f"🔍 Искать факты (Википедия + DuckDuckGo)\n"
        f"🌤 Показывать погоду\n"
        f"🧮 Считать выражения\n"
        f"💱 Курс валют\n"
        f"🎲 Рассказывать факты\n"
        f"📝 Хранить заметки\n\n"
        f"Выбери в меню или пиши сразу:",
        kb=main_menu())

@dp.message(Command("menu"))
async def cmd_menu(message: types.Message):
    await safe_send(message, "📋 <b>Главное меню</b>", kb=main_menu())

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await safe_send(message,
        "<b>ℹ️ Как пользоваться NeAI</b>\n\n"
        "🤖 Просто напиши вопрос — ответит ИИ\n"
        "🔍 <code>найди как варить кофе</code> — поиск\n"
        "🌤 <code>погода Москва</code> — прогноз\n"
        "🧮 <code>посчитай 2^10</code> — калькулятор\n"
        "💱 <code>100 usd to rub</code> — курс валют\n"
        "🎲 <code>факт</code> — случайный факт\n"
        "📝 <code>заметка купить хлеб</code> — сохранить заметку\n\n"
        "Команды: /start /menu /help /stats")

@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    total = sum(STATS.values())
    filled = int(total / 10) if total < 100 else 10
    bar = "▓" * filled + "░" * (10 - filled)
    await safe_send(message,
        f"<b>📊 Статистика NeAI</b>\n\n"
        f"Всего запросов: <b>{total}</b> {bar}\n"
        f"🤖 ИИ: {STATS['ai']}\n"
        f"🔍 Поисков: {STATS['search']}\n"
        f"🌤 Погод: {STATS['weather']}\n"
        f"🧮 Вычислений: {STATS['calc']}\n"
        f"💱 Курсов: {STATS['currency']}\n"
        f"🎲 Фактов: {STATS['fact']}\n"
        f"🖼 Картинок: {STATS['image']}\n"
        f"📝 Заметок: {STATS['notes']}")

@dp.callback_query(F.data)
async def callbacks(cb: types.CallbackQuery):
    uid = cb.from_user.id
    data = cb.data
    await cb.answer()
    hints = {
        "ai": "🤖 Просто напиши свой вопрос — я отвечу.",
        "search": "🔍 Напиши: <code>найди как варить кофе</code>",
        "weather": "🌤 Напиши: <code>погода Москва</code>",
        "calc": "🧮 Напиши: <code>посчитай 2^10</code> или <code>посчитай (3+2)*4</code>",
        "currency": "💱 Напиши: <code>100 usd to rub</code>",
        "fact": None,
        "notes": None,
        "stats": None,
        "help": None
    }
    if data == "help":
        await cmd_help(cb.message)
    elif data == "stats":
        await cmd_stats(cb.message)
    elif data == "fact":
        async with aiohttp.ClientSession() as session:
            fact = await get_fact(session)
        await safe_send(cb.message, fact or "🎲 Не удалось достать факт, попробуй ещё раз.")
    elif data == "notes":
        await show_notes(cb.message, uid)
    elif data in ("ai", "search", "weather", "calc", "currency"):
        user_states[uid] = data
        hint = hints[data]
        if hint:
            await safe_send(cb.message, hint)
        else:
            await safe_send(cb.message, "📝 Напиши текст заметки.")

def show_notes_text(uid):
    notes = user_notes.get(str(uid), [])
    if not notes:
        return "📝 У тебя пока нет заметок. Напиши: <code>заметка купить хлеб</code>"
    body = "\n".join(f"• {esc(n)}" for n in notes[-15:])
    return f"📝 <b>Твои заметки ({len(notes)}):</b>\n{body}"

async def show_notes(message, uid):
    await safe_send(message, show_notes_text(uid))

# ================= ОСНОВНОЙ ОБРАБОТЧИК =================

@dp.message(F.text)
async def handle_text(message: types.Message):
    uid = message.from_user.id
    text = (message.text or "").strip()
    low = text.lower()

    state = user_states.get(uid)

    # --- Заметки ---
    if low.startswith("заметка "):
        user_notes.setdefault(str(uid), []).append(text[8:].strip())
        save_notes()
        STATS["notes"] += 1
        await safe_send(message, f"✅ Заметка сохранена:\n«<b>{esc(text[8:].strip())}</b>»\n\n{show_notes_text(uid)}")
        return
    if low in ("заметки", "мои заметки"):
        await show_notes(message, uid)
        return

    # --- Поиск ---
    if state == "search" or any(low.startswith(w) for w in ("найди ", "поиск ", "что такое ", "кто такой ")):
        query = text
        for w in ("найди ", "поиск ", "что такое ", "кто такой "):
            if low.startswith(w):
                query = text[len(w):].strip()
                break
        if state == "search":
            query = text
        user_states.pop(uid, None)
        STATS["search"] += 1
        await safe_send(message, f"🔍 Ищу: <b>{esc(query)}</b>...")
        async with aiohttp.ClientSession() as session:
            wiki_task = search_wiki(session, query)
            ddg_abs, ddg_rel = await search_ddg(session, query)
            wiki = await wiki_task
        parts = [f"🔍 <b>Результаты по запросу:</b> «{esc(query)}»"]
        if ddg_abs:
            parts.append(f"🌐 <b>Кратко:</b> {esc(ddg_abs)}")
        if wiki:
            w_parts = []
            for title, snip in wiki:
                w_parts.append(f"📚 <b>{esc(title)}</b> — {esc(snip)}")
            parts.append("📘 <b>Википедия:</b>\n" + "\n\n".join(w_parts))
        elif ddg_rel:
            parts.append("🔗 <b>Дополнительно:</b>\n" + "\n".join(f"• {esc(r)}" for r in ddg_rel))
        if not ddg_abs and not wiki and not ddg_rel:
            parts.append("😕 Ничего не нашлось. Попробуй переформулировать запрос.")
        await safe_send(message, trim("\n\n".join(parts)))
        return

    # --- Погода ---
    if state == "weather" or low.startswith("погода "):
        city = text[7:].strip() if low.startswith("погода ") else text
        user_states.pop(uid, None)
        STATS["weather"] += 1
        await safe_send(message, f"🌤 Проверяю погоду: <b>{esc(city)}</b>...")
        async with aiohttp.ClientSession() as session:
            res = await get_weather(session, city)
        await safe_send(message, res or f"🌪 Не нашёл город «{esc(city)}». Попробуй по-другому написать.")
        return

    # --- Калькулятор ---
    if state == "calc" or low.startswith("посчитай") or low.startswith("скольк"):
        expr = text
        for w in ("посчитай ", "посчитай", "сколько "):
            if low.startswith(w):
                expr = text[len(w):].strip()
                break
        user_states.pop(uid, None)
        STATS["calc"] += 1
        try:
            result = calc(expr)
            await safe_send(message, f"🧮 <code>{esc(expr)}</code>\n\n= <b>{result}</b>")
        except Exception:
            await safe_send(message, "❌ Не смог вычислить. Пример: <code>посчитай (3+2)*4</code> или <code>посчитай sqrt(144)</code>")
        return

    # --- Курс валют ---
    if state == "currency" or low.startswith("курс"):
        user_states.pop(uid, None)
        STATS["currency"] += 1
        m = re.match(r"^\s*([\d.,]+)?\s*([a-zа-я]{3,20})\s*(?:to|в)\s*([a-zа-я]{3,20})", text, re.IGNORECASE)
        if not m:
            # курс по умолчанию
            async with aiohttp.ClientSession() as session:
                res = await get_currency(session, 1, "USD", "RUB")
            await safe_send(message, res or "💱 Сервис курсов недоступен.")
            return
        amount = m.group(1)
        amount = float(amount.replace(",", ".").replace(" ", "")) if amount else 1.0
        async with aiohttp.ClientSession() as session:
            res = await get_currency(session, amount, m.group(2), m.group(3))
        await safe_send(message, res or "💱 Не понял валюты. Пример: <code>100 usd to rub</code>")
        return

    # --- Картинки ---
    if low.startswith("нарисуй ") or low.startswith("картинка ") or state == "image":
        prompt = text
        for w in ("нарисуй ", "картинка "):
            if low.startswith(w):
                prompt = text[len(w):].strip()
                break
        user_states.pop(uid, None)
        STATS["image"] += 1
        await safe_send(message, f"🎨 Рисую: <b>{esc(prompt)}</b>... Это займёт до минуты.")
        img = await ask_image(prompt)
        if img:
            from aiogram.types import BufferedInputFile
            try:
                await message.answer_photo(BufferedInputFile(img, filename="neai.png"),
                                           caption=f"🎨 <b>{esc(prompt)}</b>")
            except Exception:
                await safe_send(message, "🖼 Картинка готова, но не смог отправить её. Попробуй ещё раз.")
        else:
            await safe_send(message, "😕 Не смог нарисовать. Попробуй другой запрос.")
        return

    # --- Факт ---
    if low in ("факт", "факт дня", "расскажи факт"):
        STATS["fact"] += 1
        async with aiohttp.ClientSession() as session:
            fact = await get_fact(session)
        await safe_send(message, fact or "🎲 Не удалось достать факт, попробуй ещё раз.")
        return

    # --- ИИ (по умолчанию) ---
    if state == "ai" or state is None:
        STATS["ai"] += 1
        thinking = await safe_send(message, "🤖 Думаю...")
        answer = await ask_ai(uid, text)
        if answer:
            try:
                if thinking and thinking.message_id:
                    try:
                        await thinking.delete()
                    except Exception:
                        pass
            except Exception:
                pass
            await safe_send(message, f"🤖 {trim(esc(answer))}")
        else:
            await safe_send(message, "😕 ИИ сейчас не отвечает. Попробуй ещё раз через минуту.")

# ================= ЗАПУСК =================

async def main():
    asyncio.create_task(start_web())
    print("NeAI started OK")
    while True:
        try:
            await dp.start_polling(bot)
        except Exception as e:
            print("Polling error, restart in 5 sec:", e)
            await asyncio.sleep(5)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Stopped")
