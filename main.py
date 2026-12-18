# -*- coding: utf-8 -*-
"""
NeAI v4.1 - Telegram-bot
Usilennyi poisk (4 istochnika + vizualizaciya progressa), II-chat,
pogoda, kursy valyut, kalkulyator, kartinki, fakty, zametki, statistika.
Vshityi web-server dlya Render (bot ne usnet i deploi ne povisnet).
"""

import os
import re
import json
import html as html_mod
import asyncio
import aiohttp
import random
import math
from datetime import datetime
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import BufferedInputFile

# ---------------- KONFIGURACIYA ----------------
BOT_TOKEN = os.getenv("BOT_TOKEN")
DATA_DIR = os.getenv("DATA_DIR", "/tmp/neai_data")
NOTES_FILE = os.path.join(DATA_DIR, "notes.json")
STATS_FILE = os.path.join(DATA_DIR, "stats.json")
AI_MEMORY_LIMIT = 10
HTTP_TIMEOUT = 12
SEARCH_TIMEOUT = 22

if not BOT_TOKEN:
    print("OШИБКА: ne naiden BOT_TOKEN v peremennyh okruzheniya!")
    raise SystemExit(1)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
HTTP: aiohttp.ClientSession = None

user_memory = {}  # user_id -> list of (question, answer)

# ---------------- DANNYE: ZAMETKI I STATISTIKA ----------------

def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def save_json(path, data):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception as e:
        print("save_json error:", e)

notes: dict = load_json(NOTES_FILE, {})
stats: dict = load_json(STATS_FILE, {
    "ai": 0, "search": 0, "weather": 0, "calc": 0,
    "currency": 0, "facts": 0, "images": 0, "notes": 0, "start": 0,
})

def bump(key):
    stats[key] = stats.get(key, 0) + 1
    save_json(STATS_FILE, stats)

# ---------------- POMOSHNIKI ----------------

def esc(text):
    """Bezopasnoe ekranirovanie dlya HTML-rezhima Telegram."""
    return html_mod.escape(str(text), quote=False)

def strip_urls(text):
    """Udalyaet vse ssylki iz teksta - tolko sut."""
    text = re.sub(r"https?://\S+", "", str(text))
    text = re.sub(r"www\.\S+", "", text)
    return text

def clean_text(text):
    text = strip_urls(text)
    text = re.sub(r"\[\d+\]|\[edit\]|\[citation needed\]", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()

def progress_bar(pct, width=12):
    filled = max(0, min(width, int(round(pct / 100 * width))))
    return "▓" * filled + "░" * (width - filled)

async def http_get_json(url, params=None, timeout=HTTP_TIMEOUT):
    try:
        async with HTTP.get(url, params=params,
                            timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            if resp.status == 200:
                return await resp.json(content_type=None)
    except Exception as e:
        print("http_get_json error:", url, e)
    return None

async def http_get_text(url, params=None, timeout=HTTP_TIMEOUT):
    try:
        async with HTTP.get(url, params=params,
                            timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            if resp.status == 200:
                return await resp.text()
    except Exception as e:
        print("http_get_text error:", url, e)
    return None

async def http_get_bytes(url, timeout=60):
    try:
        async with HTTP.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            if resp.status == 200:
                return await resp.read()
    except Exception as e:
        print("http_get_bytes error:", url, e)
    return None

async def send_html(chat_id, text, reply_markup=None):
    """Otpravka s avtomaticheskim obrahotchikom oshibok razmetki."""
    try:
        return await bot.send_message(chat_id, text, parse_mode="HTML",
                                      reply_markup=reply_markup,
                                      disable_web_page_preview=True)
    except Exception:
        try:
            return await bot.send_message(chat_id, esc(re.sub("<[^>]+>", "", text)),
                                          reply_markup=reply_markup,
                                          disable_web_page_preview=True)
        except Exception as e:
            print("send_html error:", e)
            return None

async def edit_html(msg, text):
    try:
        return await bot.edit_message_text(text, chat_id=msg.chat.id,
                                           message_id=msg.message_id,
                                           parse_mode="HTML",
                                           disable_web_page_preview=True)
    except Exception:
        try:
            plain = esc(re.sub("<[^>]+>", "", text))
            return await bot.edit_message_text(plain, chat_id=msg.chat.id,
                                               message_id=msg.message_id,
                                               disable_web_page_preview=True)
        except Exception:
            return None

# ---------------- WEB-SERVER DLYA RENDER ----------------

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

# ---------------- ISTOCHNIKI POISKA ----------------

async def search_wiki_ru(query):
    """Russkaya Vikipediya: do 3 statey s abzacami."""
    params = {
        "action": "query", "format": "json",
        "generator": "search", "gsrsearch": query, "gsrlimit": 3,
        "prop": "extracts", "exintro": 1, "explaintext": 1, "exlimit": 3,
    }
    data = await http_get_json("https://ru.wikipedia.org/w/api.php", params)
    if not data or "query" not in data or "pages" not in data["query"]:
        return None
    pages = data["query"]["pages"]
    results = []
    for page in pages.values():
        title = esc(page.get("title", ""))
        extract = clean_text(page.get("extract", ""))
        if extract:
            if len(extract) > 500:
                cut = extract.rfind(".", 0, 500)
                extract = extract[:cut + 1] if cut > 0 else extract[:500] + "..."
            results.append(f"<b>{title}</b>\n{esc(extract)}")
    return results if results else None

async def search_wiki_en(query):
    """Angliiskaya Vikipediya: do 2 statey (strahovka dlya uzkikh tem)."""
    params = {
        "action": "query", "format": "json",
        "generator": "search", "gsrsearch": query, "gsrlimit": 2,
        "prop": "extracts", "exintro": 1, "explaintext": 1, "exlimit": 2,
    }
    data = await http_get_json("https://en.wikipedia.org/w/api.php", params)
    if not data or "query" not in data or "pages" not in data["query"]:
        return None
    pages = data["query"]["pages"]
    results = []
    for page in pages.values():
        title = esc(page.get("title", ""))
        extract = clean_text(page.get("extract", ""))
        if extract:
            if len(extract) > 400:
                cut = extract.rfind(".", 0, 400)
                extract = extract[:cut + 1] if cut > 0 else extract[:400] + "..."
            results.append(f"<b>{title}</b>\n{esc(extract)}")
    return results if results else None

async def search_ddg_ia(query):
    """DuckDuckGo Instant Answer: opisanie temy."""
    data = await http_get_json("https://api.duckduckgo.com/",
                               {"q": query, "format": "json", "no_html": 1,
                                "skip_disambig": 1})
    if not data:
        return None
    results = []
    abstract = data.get("AbstractText")
    if abstract:
        results.append(f"<b>Osnovnoe:</b> {esc(clean_text(abstract))}")
    elif data.get("Heading"):
        results.append(f"<b>Tematika:</b> {esc(data['Heading'])}")
    related = data.get("RelatedTopics") or []
    count = 0
    for topic in related:
        if isinstance(topic, dict) and topic.get("Text") and count < 3:
            results.append("• " + esc(clean_text(topic["Text"])))
            count += 1
    return results if results else None

def strip_tags(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()

async def search_ddg_html(query):
    """DuckDuckGo zhivaya vydacha: do 4 zagolovkov i snippetov."""
    text = await http_get_text("https://html.duckduckgo.com/html/",
                               params={"q": query}, timeout=15)
    if not text:
        return None
    titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', text)
    snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', text, re.S)
    results = []
    for i in range(min(4, len(titles))):
        title = strip_tags(titles[i])
        snippet = strip_tags(snippets[i]) if i < len(snippets) else ""
        if title:
            block = f"<b>{esc(title)}</b>"
            if snippet:
                block += f"\n{esc(clean_text(snippet)[:220])}"
            results.append(block)
    return results if results else None

SEARCH_SOURCES = [
    ("Википедия · русская", search_wiki_ru, "📘"),
    ("Википедия · английская", search_wiki_en, "🌍"),
    ("DuckDuckGo · база знаний", search_ddg_ia, "🦆"),
    ("DuckDuckGo · живая выдача", search_ddg_html, "🌐"),
]

# ---------------- ORKESTR POISKA S VIZUALIZACIEY ----------------

async def run_search(message: types.Message, query: str):
    """Usilennyi poisk s zhivym ekranom progressa."""
    bump("search")
    header = (
        "<b>🔍 УСИЛЕННЫЙ ПОИСК</b>\n"
        f"Запрос: «{esc(query)}»\n\n"
        "<b>Проверяю источники:</b>\n"
    )
    state = {name: "⏳" for name, _, _ in SEARCH_SOURCES}
    msg = await send_html(message.chat.id, header + "\n".join(
        f"{sym} ⏳ {esc(name)}" for name, _, sym in SEARCH_SOURCES
    ) + "\n\n📊 Найдено фактов: 0")
    if not msg:
        return

    async def render():
        done = sum(1 for v in state.values() if v in ("✅", "✖"))
        checked = sum(1 for v in state.values() if v == "✅")
        facts = sum(len(r) for r, st in zip(results, state.values()) if st == "✅" and r)
        pct = int(done / len(SEARCH_SOURCES) * 100)
        lines = [f"{sym} {state[name]} {esc(name)}"
                 for name, _, sym in SEARCH_SOURCES]
        text = (
            header + "\n".join(lines) +
            f"\n\n📊 Проверено источников: {done} из {len(SEARCH_SOURCES)}"
            f"  {progress_bar(pct, 12)} {pct}%\n"
            f"📄 Найдено фактов: {facts}"
        )
        await edit_html(msg, text)

    async def updater():
        while any(v == "⏳" for v in state.values()):
            try:
                await render()
            except Exception:
                pass
            await asyncio.sleep(2)

    updater_task = asyncio.create_task(updater())
    results = [None] * len(SEARCH_SOURCES)

    async def runner(idx, name, fn):
        try:
            res = await asyncio.wait_for(fn(query), timeout=SEARCH_TIMEOUT)
        except Exception:
            res = None
        results[idx] = res
        state[name] = "✅" if res else "✖"

    await asyncio.gather(*[
        runner(i, name, fn) for i, (name, fn, _) in enumerate(SEARCH_SOURCES)
    ])
    try:
        updater_task.cancel()
    except Exception:
        pass

    # Sintez otveta
    ai_part = await ai_synthesis(query, results)

    sections = [
        f"✅ <b>Проверено источников: {sum(1 for v in state.values() if v == '✅')} из {len(SEARCH_SOURCES)}</b>",
        "🚫 Ссылки вычищены - только суть\n",
    ]
    if ai_part:
        sections.append(f"🧠 <b>Суть (синтез):</b>\n{esc(strip_urls(ai_part))}\n")
    labels = {"Википедия · русская": "📘 Из русской Википедии",
              "Википедия · английская": "🌍 Из английской Википедии",
              "DuckDuckGo · база знаний": "🦆 DuckDuckGo: знание",
              "DuckDuckGo · живая выдача": "🌐 DuckDuckGo: живая выдача"}
    for (name, _, _), res in zip(SEARCH_SOURCES, results):
        if res:
            sections.append(f"<b>{labels[name]}:</b>")
            sections.extend(res)
            sections.append("")
    total_facts = sum(len(r) for r in results if r)
    if total_facts == 0 and not ai_part:
        sections.append(
            "😔 Ничего не нашел. Попробуй переформулировать запрос: "
            "проще и конкретнее, например «найди черные дыры».")
    answer = f"📄 <b>Найдено фактов: {total_facts}</b>\n\n" + "\n".join(sections)
    if len(answer) > 3800:
        answer = answer[:3800] + "\n\n…"
    await edit_html(msg, answer)

# ---------------- II: SYNTEZ I CHAT ----------------

async def ai_request(prompt, timeout=30):
    """Zapros k besplatnoy II-modeli (bez klyuchey i registracii)."""
    import urllib.parse
    url = "https://text.pollinations.ai/" + urllib.parse.quote(prompt[:1500])
    text = await http_get_text(url, timeout=timeout)
    if text and len(text.strip()) > 3:
        return strip_urls(text.strip())
    return None

async def ai_synthesis(query, source_results):
    """II svodit vse istochniki v odin svyaznyi tekst."""
    snippets = []
    for res in source_results:
        if res:
            snippets.extend(r for r in res)
    context = "\n".join(re.sub("<[^>]+>", "", s) for s in snippets)[:2500]
    prompt = (
        f"Ответь на русском языке, кратко и по делу, максимум 700 символов, "
        f"без ссылок и упоминания источников. Тема вопроса: {query}. "
        f"Дополнительный контекст: {context}. "
        f"Дай суть: что это такое, ключевые факты и цифры."
    )
    return await ai_request(prompt)

async def ai_chat(user_id, user_text):
    """II-chat s pamyatyu dialoga."""
    bump("ai")
    history = user_memory.get(user_id, [])[-AI_MEMORY_LIMIT:]
    dialog = "\n".join(f"Пользователь: {q}\nАссистент: {a}" for q, a in history)
    prompt = (
        "Ты - дружелюбный умный ассистент NeAI. Отвечай на русском, "
        "полезно и живо, максимум 900 символов, без ссылок.\n"
        f"Предыдущий диалог:\n{dialog}\nПользователь: {user_text}\nАссистент:"
    )
    answer = await ai_request(prompt)
    if not answer:
        answer = ("Похоже, нейросеть сейчас занята. Попробуй еще раз через "
                  "пару секунд или переформулируй вопрос.")
    user_memory.setdefault(user_id, []).append((user_text, answer[:300]))
    user_memory[user_id] = user_memory[user_id][-AI_MEMORY_LIMIT:]
    return strip_urls(answer)

# ---------------- GENERACIYA KARTINOK ----------------

async def generate_image(prompt):
    """Realnaya generaciya izobrazheniy (besplatno, bez klyuchey)."""
    bump("images")
    enhanced = (prompt + ", высокодетализированно, профессиональное качество, "
                "хорошее освещение, резкость")
    import urllib.parse
    url = ("https://image.pollinations.ai/prompt/"
           + urllib.parse.quote(enhanced[:800])
           + f"?width=1024&height=1024&nologo=true&seed={random.randint(1, 999999)}")
    data = await http_get_bytes(url, timeout=60)
    if data and len(data) > 1000:
        return data
    url2 = ("https://image.pollinations.ai/prompt/"
            + urllib.parse.quote(prompt[:500]) + "?nologo=true")
    data2 = await http_get_bytes(url2, timeout=60)
    if data2 and len(data2) > 1000:
        return data2
    return None

# ---------------- POGODA ----------------

WEATHER_CODES = {
    0: "☀️ Ясно", 1: "🌤 Преимущественно ясно", 2: "⛅ Переменная облачность",
    3: "☁️ Пасмурно", 45: "🌫 Туман", 48: "🌫 Изморозь",
    51: "🌦 Слабая морось", 53: "🌦 Морось", 55: "🌦 Сильная морось",
    56: "🌧 Ледяная морось", 57: "🌧 Сильная ледяная морось",
    61: "🌦 Слабый дождь", 63: "🌧 Дождь", 65: "🌧 Сильный дождь",
    66: "🌧 Ледяной дождь", 67: "🌧 Сильный ледяной дождь",
    71: "🌨 Слабый снег", 73: "🌨 Снег", 75: "❄️ Сильный снегопад",
    77: "🌨 Снежные зерна", 80: "🌦 Слабый ливень", 81: "🌧 Ливень",
    82: "⛈ Сильный ливень", 85: "🌨 Снежный ливень", 86: "🌨 Сильный снежный ливень",
    95: "⛈ Гроза", 96: "⛈ Гроза с градом", 99: "⛈ Сильная гроза с градом",
}

WIND_DIRS = ["северный", "северо-восточный", "восточный", "юго-восточный",
             "южный", "юго-западный", "западный", "северо-западный"]

async def get_weather(city):
    bump("weather")
    geo = await http_get_json("https://geocoding-api.open-meteo.com/v1/search",
                              {"name": city, "count": 1, "language": "ru", "format": "json"})
    if not geo or not geo.get("results"):
        return f"🌪 Не нашел город «{esc(city)}». Попробуй написать по-другому."
    r = geo["results"][0]
    lat, lon = r["latitude"], r["longitude"]
    region = r.get("admin1") or ""
    country = r.get("country") or ""
    place = ", ".join(x for x in (r.get("name"), region, country) if x)
    w = await http_get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "wind_speed_10m,wind_direction_10m,weather_code,precipitation,"
                   "precipitation_probability",
        "daily": "temperature_2m_max,temperature_2m_min",
        "timezone": "auto",
    })
    if not w or "current" not in w:
        return "🌧 Сервис погоды временно недоступен."
    c = w["current"]
    code = c.get("weather_code", 0)
    desc = WEATHER_CODES.get(code, "🌤 Облачно")
    wind_deg = int(c.get("wind_direction_10m") or 0)
    wind_dir = WIND_DIRS[int((wind_deg + 22) % 360 // 45)]
    daily = w.get("daily", {})
    tmax = daily.get("temperature_2m_max", ["?"])[0] if daily.get("temperature_2m_max") else "?"
    tmin = daily.get("temperature_2m_min", ["?"])[0] if daily.get("temperature_2m_min") else "?"
    prob = c.get("precipitation_probability")
    prob_line = f"\n☔ Вероятность осадков: {prob}%" if prob is not None else ""
    return (
        f"🌤 <b>Погода: {esc(place)}</b>\n\n"
        f"{desc}\n"
        f"🌡 Температура: <b>{c.get('temperature_2m')}°C</b> "
        f"(ощущается как {c.get('apparent_temperature')}°C)\n"
        f"💧 Влажность: {c.get('relative_humidity_2m')}%\n"
        f"💨 Ветер: {c.get('wind_speed_10m')} км/ч, {wind_dir}\n"
        f"🌧 Осадки: {c.get('precipitation', 0)} мм{prob_line}\n"
        f"📈 Сегодня: от {tmin}°C до {tmax}°C\n\n"
        f"🌍 Координаты: {lat:.2f}, {lon:.2f}"
    )

# ---------------- KURS VALYUT ----------------

async def get_currency(text):
    bump("currency")
    data = await http_get_json("https://open.er-api.com/v6/latest/USD")
    if not data or "rates" not in data:
        return "💱 Сервис курсов временно недоступен."
    rates = data["rates"]
    rub = rates.get("RUB")
    eur = rates.get("EUR")
    lines = []
    if rub:
        lines.append(f"💵 1 USD = {rub:.2f} ₽")
    if eur and rub:
        lines.append(f"💶 1 EUR = {rub / eur:.2f} ₽")
    cny = rates.get("CNY")
    if cny and rub:
        lines.append(f"💴 1 CNY = {rub / cny:.2f} ₽")
    answer = "💱 <b>Курсы валют:</b>\n\n" + "\n".join(lines)
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*([a-zа-я]{3})\s*(?:to|в|в)\s*([a-zа-я]{3})",
                  text.lower())
    if m:
        amount = float(m.group(1).replace(",", "."))
        code_from, code_to = m.group(2).upper(), m.group(3).upper()
        alias = {"РУБ": "RUB", "РУБЛЬ": "RUB", "ДОЛ": "USD",
                 "ЕВР": "EUR", "ЮАН": "CNY"}
        code_from = alias.get(code_from, code_from)
        code_to = alias.get(code_to, code_to)
        try:
            usd_from = rates.get(code_from)
            usd_to = rates.get(code_to)
            if usd_from and usd_to:
                result = amount / usd_from * usd_to
                answer += (f"\n\n🔄 <b>{amount:g} {code_from} = "
                           f"{result:.2f} {code_to}</b>")
        except Exception:
            pass
    return answer

# ---------------- KALKULYATOR ----------------

SAFE_FUNCS = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "log": math.log10, "ln": math.log, "abs": abs, "round": round,
    "pi": math.pi, "e": math.e,
}

def safe_calc(expr):
    bump("calc")
    original = expr
    expr = expr.lower().replace(",", ".").replace("^", "**")
    expr = expr.replace("х", "*").replace("×", "*").replace("÷", "/")
    expr = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*от\s*(\d+(?:\.\d+)?)", r"(\1/100)*\2", expr)
    expr = expr.strip().strip("?").strip()
    if not re.fullmatch(r"[0-9a-z+\-*/(). ]+", expr):
        return None
    try:
        value = eval(expr, {"__builtins__": {}}, dict(SAFE_FUNCS))  # noqa: S307
    except Exception:
        return None
    if isinstance(value, float):
        if abs(value) < 1e15 and value == int(value):
            value = int(value)
        else:
            value = round(value, 6)
    return f"🧮 <b>{esc(original.strip('? ').strip())} = {value}</b>"

# ---------------- FAKTY ----------------

FACTS = [
    "Мед - единственный продукт, который не портится: археологи находили съедобный мед в гробницах возрастом 3000 лет.",
    "Сердце кита синего весит около 400 кг - это самое большое сердце на планете.",
    "Осьминоги имеют три сердца и голубую кровь.",
    "Свет от Солнца добирается до Земли за 8 минут 20 секунд.",
    "Банан - это ягода, а земляника - нет с точки зрения ботаники.",
    "На Венере день длиннее года: планета вращается вокруг оси медленнее, чем летит вокруг Солнца.",
    "Первый компьютерный баг был настоящим жуком: мотылька достали из реле компьютера Mark II в 1947 году.",
    "Человеческий мозг потребляет около 20% всей энергии организма.",
    "Гора Эверест растет примерно на 4 мм в год из-за движения тектонических плит.",
    "Улитки могут спать до трех лет подряд.",
    "Самая длинная река мира - Нил, около 6650 км.",
    "Молния разогревает воздух вокруг себя до 30 000 °C - это в 5 раз горячее поверхности Солнца.",
    "Акулы существовали еще до появления деревьев на Земле.",
    "Если бы тело человека было масштабом Земли, все нейроны в мозге превысили бы число людей на планете.",
]

# ---------------- KLAVIATURY ----------------

def main_menu():
    rows = [
        [types.KeyboardButton(text="🔎 Усиленный поиск"),
         types.KeyboardButton(text="🤖 ИИ-ассистент")],
        [types.KeyboardButton(text="🌤 Погода"), types.KeyboardButton(text="💱 Курс валют")],
        [types.KeyboardButton(text="🧮 Калькулятор"), types.KeyboardButton(text="🎲 Факт дня")],
        [types.KeyboardButton(text="📝 Заметки"), types.KeyboardButton(text="📊 Статистика")],
    ]
    return types.ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)

HELP_TEXT = (
    "<b>🤖 NeAI - умный помощник</b>\n\n"
    "<b>Команды:</b>\n"
    "/start - главное меню\n/help - эта справка\n/stats - статистика\n\n"
    "<b>Что я умею:</b>\n"
    "• 🔍 Усиленный поиск: «найди как устроен интернет» - проверю 4 источника "
    "параллельно, покажу живой прогресс и выдам только суть, без ссылок\n"
    "• 🤖 ИИ-ассистент: просто задай любой вопрос - отвечу с памятью диалога\n"
    "• 🌤 Погода: «погода Москва»\n"
    "• 🧮 Калькулятор: «посчитай (2+3)^10», «sqrt(144)», «15% от 2000»\n"
    "• 💱 Валюты: «курс», «100 usd to rub»\n"
    "• 🎨 Картинки: «нарисуй кот-космонавт на Луне»\n"
    "• 📝 Заметки: «заметка купить хлеб», «заметки»\n"
    "• 🎲 Факт дня: «факт»"
)

# ---------------- OBSHCHIE FUNKCII OTVETOV ----------------

async def answer_facts(message: types.Message):
    bump("facts")
    fact = random.choice(FACTS)
    await send_html(message.chat.id, f"🎲 <b>Факт дня:</b>\n\n{esc(fact)}")

async def answer_notes(message: types.Message):
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or parts[1].strip().lower() == "список":
        if not notes:
            await send_html(message.chat.id,
                            "📝 Заметок пока нет. Напиши: <b>заметка купить хлеб</b>")
            return
        items = "\n".join(f"{i}. {esc(t)}" for i, t in enumerate(notes.values(), 1))
        await send_html(message.chat.id, f"📝 <b>Твои заметки:</b>\n\n{items}")
        return
    note_text = parts[1].strip()
    note_id = str(max([int(k) for k in notes.keys()] or [0]) + 1)
    notes[note_id] = note_text
    bump("notes")
    save_json(NOTES_FILE, notes)
    await send_html(message.chat.id, f"✅ Заметка сохранена: «{esc(note_text)}»")

async def answer_stats(message: types.Message):
    total = sum(stats.values())
    if total == 0:
        await send_html(message.chat.id, "📊 Статистики пока нет - попользуйся ботом!")
        return
    items = [("🤖 ИИ-запросов", "ai"), ("🔍 Поисков", "search"),
             ("🌤 Погод", "weather"), ("🧮 Калькуляций", "calc"),
             ("💱 Курсов", "currency"), ("🎲 Фактов", "facts"),
             ("🎨 Картинок", "images"), ("📝 Заметок", "notes"),
             ("👋 Запусков", "start")]
    max_val = max((stats.get(k, 0) for _, k in items), default=1) or 1
    lines = []
    for label, key in items:
        val = stats.get(key, 0)
        pct = int(val / max_val * 100) if val else 0
        lines.append(f"{label}: <b>{val}</b> {progress_bar(pct, 10)}")
    await send_html(message.chat.id,
                    "📊 <b>Статистика бота</b>\n\n" + "\n".join(lines) +
                    f"\n\nВсего действий: <b>{total}</b>")

# ---------------- OBRABOTCHIKI ----------------

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    bump("start")
    name = message.from_user.first_name or "друг"
    await send_html(
        message.chat.id,
        f"👋 Привет, <b>{esc(name)}</b>! Я NeAI - твой умный помощник.\n\n"
        "Я умею:\n"
        "• 🔍 <b>Усиленный поиск</b> по 4 источникам с живым прогрессом - "
        "только суть, без ссылок\n"
        "• 🤖 <b>ИИ-ассистент</b> с памятью диалога\n"
        "• 🌤 Погоду без всяких API-ключей\n"
        "• 🧮 Калькулятор, 💱 курсы валют, 🎨 генерацию картинок\n"
        "• 📝 Заметки и 📊 статистику\n\n"
        "Просто напиши мне что-нибудь или выбери кнопку ниже 👇",
        reply_markup=main_menu(),
    )

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await send_html(message.chat.id, HELP_TEXT)

@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    await answer_stats(message)

@dp.message(F.text)
async def handle_text(message: types.Message):
    text = (message.text or "").strip()
    low = text.lower()
    chat_id = message.chat.id

    if low.startswith("заметка"):
        return await answer_notes(message)

    if low.startswith("погода") or low.startswith("weather"):
        city = re.sub(r"^(погода|weather)[,:]?\s*", "", low).strip() or "Москва"
        msg = await send_html(chat_id, f"🌦 Проверяю погоду в «{esc(city)}»...")
        result = await get_weather(city)
        if msg:
            await edit_html(msg, result)
        else:
            await send_html(chat_id, result)
        return

    if any(k in low for k in ("найди", "что такое", "кто такой", "объясни",
                              "расскажи про", "поиск")):
        query = low
        for k in ("найди", "что такое", "кто такой", "объясни",
                  "расскажи про", "поиск"):
            query = query.replace(k, " ")
        query = query.strip(" ,.:!?")
        if not query:
            query = low
        return await run_search(message, query)

    if low.startswith("нарисуй") or low.startswith("картинка") or low.startswith("/картинка"):
        prompt = re.sub(r"^(нарисуй|картинка)\s*", "", low).strip()
        if not prompt:
            await send_html(chat_id, "🎨 Напиши, что нарисовать: «нарисуй кот на Луне»")
            return
        msg = await send_html(chat_id,
                              "🎨 <b>Генерирую картинку…</b>\n\n"
                              f"Запрос: «{esc(prompt)}»\n"
                              "Прогресс: 10% ▓░░░░░░░░░")
        data = await generate_image(prompt)
        if data:
            if msg:
                try:
                    await edit_html(msg, f"🎨 Запрос: «{esc(prompt)}» — готово!")
                except Exception:
                    pass
            photo = BufferedInputFile(data, filename="image.jpg")
            try:
                await bot.send_photo(chat_id, photo,
                                     caption=f"🎨 «{esc(prompt)}»")
            except Exception as e:
                print("send_photo error:", e)
                await send_html(chat_id, "😅 Картинка сгенерировалась, но не отправилась. Попробуй еще раз.")
        else:
            await edit_html(msg, "😔 Генератор занят. Попробуй еще раз через минуту.")
        return

    if low.startswith(("посчитай", "сколько будет", "calc")) or re.match(r"^[\d(]", low):
        expr = re.sub(r"^(посчитай|сколько будет|calc)\s*", "", low).strip()
        result = safe_calc(expr)
        if result:
            await send_html(chat_id, result)
            return

    if "курс" in low or "доллар" in low or re.search(r"\d+\s*[a-zа-я]{3}\s*(to|в)\s*[a-zа-я]{3}", low):
        result = await get_currency(low)
        await send_html(chat_id, result)
        return

    if low in ("факт", "факт дня", "интересный факт", "🎲 факт дня"):
        return await answer_facts(message)

    if low == "📊 статистика" or low.startswith("статистика"):
        return await answer_stats(message)

    if low == "🔎 усиленный поиск":
        await send_html(chat_id,
                        "🔍 Напиши: «найди квантовая физика» или "
                        "«что такое черная дыра» - я проверю 4 источника "
                        "и выдам только суть.")
        return

    if low == "🤖 ии-ассистент":
        await send_html(chat_id, "🤖 Просто задай мне любой вопрос текстом!")
        return

    if low == "🧮 калькулятор":
        await send_html(chat_id,
                        "🧮 Напиши пример: «посчитай (2+3)^10», «sqrt(144)», "
                        "«15% от 2000»")
        return

    if low == "📝 заметки":
        return await answer_notes(message)

    if low == "💱 курс валют":
        await send_html(chat_id, await get_currency("курс"))
        return

    if low == "🌤 погода":
        await send_html(chat_id, "🌤 Напиши: «погода Москва»")
        return

    if low in ("меню", "menu", "/menu"):
        await send_html(chat_id, "📋 Главное меню:", reply_markup=main_menu())
        return

    # Inache - II-chat
    thinking = await send_html(chat_id, "⏳ Думаю…")
    answer = await ai_chat(message.from_user.id, text)
    if thinking:
        try:
            await edit_html(thinking, answer)
            return
        except Exception:
            pass
    await send_html(chat_id, answer)

# ---------------- ZAPUSK ----------------

async def on_startup():
    print(f"NeAI v4.1 started OK | notes={len(notes)} | datetime={datetime.utcnow()}")

async def polling_loop():
    while True:
        try:
            await dp.start_polling(bot, skip_updates=True)
        except Exception as e:
            print("Polling error, restart in 5 sec:", e)
            await asyncio.sleep(5)

async def main():
    global HTTP
    HTTP = aiohttp.ClientSession(
        headers={"User-Agent": "NeAI-Bot/4.1 (+https://t.me)"})
    await on_startup()
    asyncio.create_task(start_web_server())
    await polling_loop()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot stopped manually")
    except Exception as e:
        print(f"Kriticheskaya oshibka: {e}")
        raise
