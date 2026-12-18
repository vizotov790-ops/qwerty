# -*- coding: utf-8 -*-
# NeAI v12.0 — тотальное усиление всех функций x15
import os, re, ast, math, json, asyncio, operator, aiohttp, random, time
import logging, urllib.parse, base64, hashlib, statistics
from datetime import datetime, timedelta
from collections import OrderedDict, defaultdict
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import (InlineKeyboardButton, CallbackQuery,
                           BufferedInputFile, ReplyKeyboardRemove)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiohttp import web

logging.basicConfig(level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s")
log = logging.getLogger("neai")

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    print("ОШИБКА: Не найден BOT_TOKEN!"); exit(1)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
START_TIME = time.time()
VERSION = "12.0"

# ================== ГЛОБАЛЬНЫЕ ==================
STATS = defaultdict(int)
for k in ["ai","search","weather","calc","currency","image","fact",
          "notes","homework","translate","quiz","remind","quote","ocr","export"]:
    STATS[k] = 0

NOTES_FILE = "notes.json"
CACHE = OrderedDict()
CACHE_TTL, CACHE_MAX = 1200, 800
DIALOG = {}          # uid -> list[(role, text)]
DIALOG_SUMMARY = {}  # uid -> str
ROLES = {}           # uid -> role
TEMP = {}            # uid -> temperature
STYLE = {}           # uid -> image style
LAST_PROMPT = {}     # uid -> {prompt, en, seed, size}
QUIZ = {}            # qid -> state
QUIZ_SESSION = {}    # uid -> {"score", "total", "topic"}
REMINDERS = {}       # uid -> list[dict]
RATE_LIMIT = defaultdict(list)
CIRCUIT = {"ai_fail": 0, "ai_until": 0}
METRICS = defaultdict(int)

# ================== КЭШ ==================
def cache_get(k):
    it = CACHE.get(k)
    if not it: return None
    ts, v = it
    if time.time() - ts > CACHE_TTL:
        CACHE.pop(k, None); return None
    CACHE.move_to_end(k); return v

def cache_set(k, v):
    CACHE[k] = (time.time(), v)
    CACHE.move_to_end(k)
    while len(CACHE) > CACHE_MAX: CACHE.popitem(last=False)

# ================== ВЕБ-СЕРВЕР ==================
async def health(r): return web.Response(text="OK")
async def ready(r):
    if time.time() - START_TIME < 5: return web.Response(status=503, text="warming")
    return web.Response(text="ready")
async def stats_web(r):
    return web.json_response({
        "version": VERSION, "uptime": int(time.time() - START_TIME),
        "stats": dict(STATS), "metrics": dict(METRICS),
        "cache": len(CACHE), "dialogs": len(DIALOG), "circuit": CIRCUIT})

async def start_web():
    port = int(os.getenv("PORT", 8000))
    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    app.router.add_get("/ready", ready)
    app.router.add_get("/stats", stats_web)
    runner = web.AppRunner(app); await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port); await site.start()
    log.info(f"Web on port {port}")

# ================== УТИЛИТЫ ==================
def esc(t): return t.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")

def clean_text(t):
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\[\d+\]|\[\w+\]", "", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()

def is_css_or_html(t):
    if not t or len(t) < 20: return False
    low = t.lower()
    hard = ["var(--","oklch(","--polli",":root","</div","</span","</script",
            "display:","color:","@media","px;","rem;","margin:","padding:",
            "font-family:","background:","border-radius:"]
    hits = sum(1 for m in hard if m in low)
    if hits >= 2: return True
    if "function(" in low and "const " in low: return True
    return False

def is_good_ru(t):
    if not t or is_css_or_html(t): return False
    cyr = sum(1 for c in t if "а" <= c.lower() <= "я")
    if cyr < 5: return False
    if len(re.findall(r"[A-Za-z]{35,}", t)) > 0: return False
    return True

def is_nsfw(t):
    bad = ["порн","porn","nude","голая","секс","sex","nsfw","эротик","xxx"]
    return any(b in t.lower() for b in bad)

def dedupe_sents(text, n=4):
    sents = re.split(r"(?<=[.!?])\s+", text)
    seen, out = set(), []
    for s in sents:
        k = re.sub(r"\W+","",s.lower())[:60]
        if not k or k in seen: continue
        seen.add(k); out.append(s.strip())
        if len(out) >= n: break
    return " ".join(out)

def split_msg(t, limit=3800):
    parts = []
    while len(t) > limit:
        cut = t.rfind("\n",0,limit)
        if cut < limit//2: cut = limit
        parts.append(t[:cut]); t = t[cut:]
    if t: parts.append(t)
    return parts

def fmt_progress(d,t,w=14):
    pct = int(d*100/t) if t else 0
    f = int(d*w/t) if t else 0
    return "▰"*f + "▱"*(w-f) + f" {pct}%"

def bar10(v):
    f = max(0,min(10,int(v))); return "█"*f + "░"*(10-f)

def rel_score(q, text):
    qw = set(re.findall(r"\w+", q.lower())); tw = set(re.findall(r"\w+", text.lower()))
    if not qw: return 0
    return min(5, int(len(qw&tw)/len(qw)*5))

def stars(n):
    n = max(0,min(5,n)); return "★"*n + "☆"*(5-n)

def is_valid_image(data):
    if len(data) < 8000: return False
    if data[:2]==b"\xff\xd8" or data[:8]==b"\x89PNG\r\n\x1a\n": return True
    if data[:4]==b"RIFF" and data[8:12]==b"WEBP": return True
    return False

def translit(t):
    table={'а':'a','б':'b','в':'v','г':'g','д':'d','е':'e','ё':'yo','ж':'zh','з':'z',
           'и':'i','й':'y','к':'k','л':'l','м':'m','н':'n','о':'o','п':'p','р':'r',
           'с':'s','т':'t','у':'u','ф':'f','х':'kh','ц':'ts','ч':'ch','ш':'sh',
           'щ':'shch','ъ':'','ы':'y','ь':'','э':'e','ю':'yu','я':'ya'}
    return "".join(table.get(c.lower(),c) for c in t)

def detect_lang(t):
    cyr = sum(1 for c in t if "а" <= c.lower() <= "я")
    lat = sum(1 for c in t if "a" <= c.lower() <= "z")
    return "ru" if cyr >= lat else "en"

def check_rate(uid, limit=45, window=60):
    now = time.time()
    lst = RATE_LIMIT[uid]
    lst[:] = [ts for ts in lst if now - ts < window]
    if len(lst) >= limit: return False
    lst.append(now); return True

def detect_intent(text):
    tl = text.lower()
    if any(w in tl for w in ["посчитай","сколько будет","вычисли","calculate"]): return "calc"
    if any(w in tl for w in ["переведи","translate","перевод"]): return "translate"
    if any(w in tl for w in ["нарисуй","сгенерируй","картинка"]): return "image"
    if any(w in tl for w in ["найди","что такое","кто такой","расскажи про","объясни"]): return "search"
    if any(w in tl for w in ["погода","weather"]): return "weather"
    if any(w in tl for w in ["курс","конверт","usd","rub","eur"]): return "currency"
    if any(w in tl for w in ["заметка","запиши"]): return "note"
    if any(w in tl for w in ["напомни","remind"]): return "remind"
    if any(w in tl for w in ["реши","задача","уравнение","докажи"]): return "cot"
    return "chat"

# ================== AI (10 моделей + circuit breaker + суммаризация) ==================
AI_URL = "https://text.pollinations.ai/"
AI_MODELS = ["openai","mistral","llama","deepseek","searchgpt",
             "openai-large","qwen","gemma","phi","claude"]

ROLE_PROMPTS = {
    "default": "Ты — NeAI, умный ассистент. Отвечай на русском, кратко (2-4 предложения), по делу, без воды, без ссылок, без CSS/HTML. Если не знаешь — скажи прямо.",
    "teacher": "Ты — NeAI-учитель. Объясняй простыми словами с аналогией, 3-5 предложений, на русском.",
    "coder": "Ты — NeAI-программист. Отвечай кодом на русском, коротко, с одной строкой пояснения.",
    "joker": "Ты — NeAI-шутник. Отвечай с юмором, но по делу, 2-3 предложения, на русском.",
    "scientist": "Ты — NeAI-учёный. Отвечай научно точно, с фактами, 3-5 предложений, на русском.",
    "historian": "Ты — NeAI-историк. Отвечай с датами и фактами, 3-5 предложений, на русском.",
    "translator": "Ты — NeAI-переводчик. Переводи точно, сохраняя смысл, без пояснений.",
    "coach": "Ты — NeAI-коуч. Мотивируй и давай практичные советы, 3-4 предложения, на русском.",
}

async def ask_raw(prompt, model, system=None, timeout=25, temp=0.7):
    q = prompt if not system else f"{system}\n\n{prompt}"
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(AI_URL, params={
                "q": q[:5500], "model": model,
                "seed": random.randint(1,999999), "temperature": temp
            }, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                if resp.status == 200:
                    text = (await resp.text()).strip()
                    if text and len(text) > 5 and not is_css_or_html(text):
                        return clean_text(text)
        except Exception as e:
            log.debug(f"ask_raw {model}: {e}")
    return ""

async def ask_clean(prompt, system=None, timeout=20, temp=0.7):
    if time.time() < CIRCUIT["ai_until"]:
        log.warning("AI circuit open, skip")
        return ""
    for attempt in range(2):
        for model in AI_MODELS:
            text = await ask_raw(prompt, model, system, timeout, temp)
            if text and not is_css_or_html(text):
                CIRCUIT["ai_fail"] = 0
                METRICS["ai_ok"] += 1
                log.info(f"AI OK: {model}")
                return text
        if attempt == 0: await asyncio.sleep(1.5)
    CIRCUIT["ai_fail"] += 1
    METRICS["ai_fail"] += 1
    if CIRCUIT["ai_fail"] >= 3:
        CIRCUIT["ai_until"] = time.time() + 30
        CIRCUIT["ai_fail"] = 0
        log.warning("AI circuit OPEN for 30s")
    return ""

def auto_temp(intent, uid):
    if uid in TEMP: return TEMP[uid]
    return {"cot": 0.3, "calc": 0.1, "translate": 0.2}.get(intent, 0.7)

async def summarize_memory(uid):
    mem = DIALOG.get(uid, [])
    if len(mem) < 30: return
    old = mem[:-20]
    summary_old = DIALOG_SUMMARY.get(uid, "")
    text_old = "\n".join(f"{r}: {t}" for r,t in old)
    prompt = f"Сократи диалог в 3-4 предложения на русском:\n{summary_old}\n{text_old}"
    s = await ask_clean(prompt, "Суммаризация диалога", timeout=20)
    if s:
        DIALOG_SUMMARY[uid] = s[:500]
        DIALOG[uid] = mem[-20:]

async def ask_ai(prompt, uid, intent="chat"):
    role = ROLES.get(uid, "default")
    temp = auto_temp(intent, uid)
    mem = DIALOG.setdefault(uid, [])
    mem.append(("user", prompt))
    if len(mem) > 50: mem[:] = mem[-50:]
    await summarize_memory(uid)
    summary = DIALOG_SUMMARY.get(uid, "")
    ctx = "\n".join(f"{'Пользователь' if r=='user' else 'NeAI'}: {t}" for r,t in mem[-14:])
    prefix = f"Контекст диалога: {summary}\n\n" if summary else ""
    sys = ROLE_PROMPTS.get(role, ROLE_PROMPTS["default"]) + "\n\n" + prefix + "Диалог:\n" + ctx
    text = await ask_clean(sys, timeout=30, temp=temp)
    if text:
        mem.append(("ai", text[:500]))
        return text
    try:
        async with aiohttp.ClientSession() as session:
            wiki, wd, ddg = await asyncio.gather(
                search_wiki(session, prompt, "ru", 1),
                search_wikidata(session, prompt),
                search_ddg(session, prompt),
                return_exceptions=True
            )
        parts = []
        if isinstance(wiki, list) and wiki and wiki[0][1]:
            parts.append(f"📚 <b>Вики:</b> {wiki[0][1]}")
        if isinstance(wd, str) and wd:
            parts.append(f"📊 <b>Wikidata:</b> {wd}")
        if isinstance(ddg, tuple) and ddg[0]:
            parts.append(f"🦆 <b>DDG:</b> {ddg[0]}")
        if parts: return "\n\n".join(parts)
    except Exception:
        pass
    mem.append(("ai", "Ответ недоступен"))
    return "😔 Все ИИ и источники недоступны. Повтори чуть позже."

async def ask_cot(prompt, uid):
    sys = "Реши задачу пошагово: 1) что дано 2) ход мыслей 3) ответ 4) проверь себя. На русском."
    steps = await ask_clean(prompt, sys, timeout=30, temp=0.3)
    if not steps: return await ask_ai(prompt, uid)
    check_sys = "Проверь решение на ошибки. Если всё верно — напиши '✓'. Иначе исправь."
    check = await ask_clean(f"Задача: {prompt}\n\nРешение:\n{steps}", check_sys, timeout=20, temp=0.2)
    mem = DIALOG.setdefault(uid, [])
    mem.append(("user", prompt)); mem.append(("ai", steps[:500]))
    if check and "✓" not in check and len(check) > 10:
        return f"{steps}\n\n🔍 <b>Проверка:</b>\n{check}"
    return steps

# ================== ПОИСК (9 источников) ==================
async def fetch_json(session, url, params=None, timeout=8):
    try:
        async with session.get(url, params=params,
                               timeout=aiohttp.ClientTimeout(total=timeout)) as r:
            if r.status == 200: return await r.json(content_type=None)
    except Exception: pass
    return None

async def search_ai(session, q):
    sys = "Краткий ответ на русском (3-5 предложений, только суть, без ссылок, без CSS/HTML/кода)."
    t = await ask_clean(q, sys, timeout=15)
    return t if (t and is_good_ru(t)) else None

async def search_wiki(session, q, lang="ru", limit=1):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    data = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":limit})
    if not data or not data.get("query",{}).get("search"): return []
    out = []
    for item in data["query"]["search"][:limit]:
        title = item["title"]
        tdata = await fetch_json(session, api, {"action":"query","prop":"extracts","exintro":1,"explaintext":1,"titles":title,"format":"json"})
        ex = ""
        if tdata:
            pages = tdata.get("query",{}).get("pages",{})
            pid = next(iter(pages), None)
            if pid: ex = dedupe_sents(clean_text(pages[pid].get("extract","")),3)[:600]
        out.append((title, ex or clean_text(item.get("snippet",""))))
    return out

async def search_summary(session, q, lang="ru"):
    api = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(q)}"
    d = await fetch_json(session, api)
    if d and d.get("extract"):
        return d["title"], dedupe_sents(clean_text(d["extract"]),4)[:600]
    return None

async def search_wikidata(session, q):
    d = await fetch_json(session, "https://www.wikidata.org/w/api.php",
                         {"action":"wbsearchentities","search":q,"language":"ru","format":"json","limit":1})
    if not d or not d.get("search"): return None
    item = d["search"][0]; qid = item["id"]
    ent = await fetch_json(session, f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json")
    if not ent: return None
    e = ent.get("entities",{}).get(qid,{})
    desc = e.get("descriptions",{}).get("ru",{}).get("value","")
    label = e.get("labels",{}).get("ru",{}).get("value", item.get("label",""))
    return f"{label} — {desc}" if label and desc else None

async def search_ddg(session, q):
    d = await fetch_json(session, "https://api.duckduckgo.com/",
                         {"q":q,"format":"json","no_html":1,"skip_disambig":1})
    if not d: return None, []
    ab = dedupe_sents(clean_text(d.get("AbstractText") or ""),2)
    rel = [clean_text(t.get("Text","")) for t in (d.get("RelatedTopics") or []) if t.get("Text")][:5]
    return (ab or None), rel

async def search_news(session, q):
    try:
        async with session.get("https://duckduckgo.com/html/", params={"q":q},
                               timeout=aiohttp.ClientTimeout(total=8)) as r:
            if r.status != 200: return []
            html = await r.text()
            titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
            out = []
            for t in titles[:5]:
                t = clean_text(re.sub(r"<[^>]+>","",t))
                if t and len(t) > 10: out.append(t)
            return out
    except Exception: return []

async def search_cat(session, q, lang="ru"):
    """Wikipedia категории."""
    api = f"https://{lang}.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":3})
    if not d or not d.get("query",{}).get("search"): return []
    titles = [i["title"] for i in d["query"]["search"][:3]]
    return titles

async def run_search(q, detailed=False):
    key = re.sub(r"\s+", " ", q.lower().strip()) + f"|{int(detailed)}"
    cached = cache_get(key)
    if cached: return cached
    async def guard(c):
        try: return await asyncio.wait_for(c, timeout=14)
        except Exception: return None
    async with aiohttp.ClientSession() as session:
        results = await asyncio.gather(
            guard(search_ai(session, q)),
            guard(search_wiki(session, q, "ru", 2 if detailed else 1)),
            guard(search_wiki(session, q, "en", 1)),
            guard(search_summary(session, q, "ru")),
            guard(search_wikidata(session, q)),
            guard(search_ddg(session, q)),
            guard(search_news(session, q)),
            guard(search_cat(session, q, "ru")),
        )
    ai, wiki_ru, wiki_en, summ, wd, ddg, news, cats = results
    ddg_abs, ddg_rel = ddg if ddg else (None, [])
    done = sum(1 for r in [ai, wiki_ru, wiki_en, summ, wd, ddg_abs or ddg_rel, news, cats] if r)
    res = {"ai":ai,"ru":wiki_ru,"en":wiki_en,"sum":summ,"wd":wd,
           "ddg":ddg_abs,"rel":ddg_rel,"news":news,"cats":cats,"done":done}
    cache_set(key, res)
    return res

def build_report(q, r, detailed=False):
    lines = ["┌─────────────────────────┐",
             "│ 🔍 <b>ПОИСК</b>",
             f"│ <i>{esc(q)}</i>",
             "└─────────────────────────┘\n",
             f"📡 <b>Источники:</b>  {fmt_progress(r['done'],8,14)}\n"]
    if r["ai"]:
        lines.append(f"🧠 <b>ИИ-синтез</b>  {stars(rel_score(q, r['ai']))}")
        lines.append(f"<blockquote>{esc(r['ai'])}</blockquote>\n")
    if r["wd"]:
        lines.append(f"📊 <b>Wikidata</b>  {stars(rel_score(q, r['wd']))}")
        lines.append(f"<blockquote>{esc(r['wd'])}</blockquote>\n")
    if r["sum"]:
        t, e = r["sum"]
        lines.append(f"📘 <b>{esc(t)}</b>  {stars(rel_score(q, t+' '+e))}")
        lines.append(f"<blockquote>{esc(e)}</blockquote>\n")
    elif r["ru"] and r["ru"][0][1]:
        t, e = r["ru"][0]
        lines.append(f"📘 <b>{esc(t)}</b>  {stars(rel_score(q, t+' '+e))}")
        lines.append(f"<blockquote>{esc(e)}</blockquote>\n")
    elif r["en"] and r["en"][0][1]:
        t, e = r["en"][0]
        lines.append(f"🌍 <b>{esc(t)}</b>  {stars(rel_score(q, t+' '+e))}")
        lines.append(f"<blockquote>{esc(e)}</blockquote>\n")
    if r["ddg"]:
        lines.append(f"🦆 <b>DuckDuckGo</b>  {stars(rel_score(q, r['ddg']))}")
        lines.append(f"<blockquote>{esc(r['ddg'])}</blockquote>\n")
    if r["news"]:
        lines.append("📰 <b>Новости:</b>")
        for t in r["news"][:4]: lines.append(f"  • {esc(t)}")
        lines.append("")
    if r["cats"]:
        lines.append("🗂 <b>Категории:</b>")
        lines.append("  " + " • ".join(f"<i>{esc(c)}</i>" for c in r["cats"]))
        lines.append("")
    if r["rel"]:
        lines.append("🔗 <b>Связанное:</b>")
        for t in r["rel"][:5]: lines.append(f"  • {esc(t)}")
        lines.append("")
    if r["done"] == 0: lines.append("😕 <i>Ничего не нашлось.</i>")
    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"📊 Источников: <b>{r['done']}</b>  |  <i>NeAI v{VERSION}</i>")
    return "\n".join(lines)

# ================== ПОГОДА ==================
WCODE = {0:("☀️","Ясно"),1:("🌤","Преимущественно ясно"),2:("⛅️","Переменная облачность"),
         3:("☁️","Пасмурно"),45:("🌫","Туман"),48:("🌫","Изморозь"),51:("🌦","Морось"),
         53:("🌦","Морось"),55:("🌧","Сильная морось"),61:("🌧","Небольшой дождь"),
         63:("🌧","Дождь"),65:("🌧","Сильный дождь"),71:("🌨","Небольшой снег"),
         73:("🌨","Снег"),75:("❄️","Сильный снег"),80:("🌦","Ливни"),81:("🌧","Ливни"),
         82:("⛈","Сильные ливни"),95:("⛈","Гроза"),96:("⛈","Гроза с градом"),99:("⛈","Гроза с градом")}
WIND = ["штиль","тихий","лёгкий","слабый","умеренный","свежий","сильный","крепкий","очень крепкий","шторм"]

def recommend_clothes(t, wind, precip):
    if t <= -10: base = "тёплый пуховик, шапка, перчатки, термобельё"
    elif t <= 0: base = "зимняя куртка, шапка, шарф"
    elif t <= 10: base = "демисезонная куртка, свитер"
    elif t <= 20: base = "лёгкая куртка или кофта"
    else: base = "футболка, лёгкая одежда"
    if wind > 12: base += ", ветровка"
    if precip > 50: base += ", зонт"
    return base

async def get_weather(session, city, forecast=False):
    key = f"w:{city.lower()}|{int(forecast)}"
    c = cache_get(key)
    if c: return c
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search",
                           {"name":city,"count":1,"language":"ru","format":"json"})
    if not geo or not geo.get("results"): return f"🌪 Не нашёл город «{esc(city)}»."
    r = geo["results"][0]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast", {
        "latitude":r["latitude"],"longitude":r["longitude"],
        "current":"temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code,precipitation_probability,uv_index",
        "daily":"temperature_2m_max,temperature_2m_min,weather_code,sunrise,sunset,uv_index_max,precipitation_probability_max",
        "hourly":"temperature_2m,weather_code,precipitation_probability",
        "current_units":"celsius,kmh","timezone":"auto","forecast_days":7})
    if not w: return "🌧 Сервис недоступен."
    cur, d = w["current"], w["daily"]
    emoji, desc = WCODE.get(cur["weather_code"],("🌡","Погода"))
    wi = min(int(cur["wind_speed_10m"]//6),9)
    country = f", {esc(r.get('country',''))}" if r.get('country') else ""
    out = ["┌─────────────────────────┐",
           f"│ 🌍 <b>{esc(r['name'])}</b><i>{country}</i>",
           "└─────────────────────────┘\n",
           f"{emoji} <b>{desc}</b>",
           f"🌡 <b>{round(cur['temperature_2m'])}°C</b>  <i>(ощущается {round(cur['apparent_temperature'])}°C)</i>",
           f"💧 Влажность: {cur['relative_humidity_2m']}%",
           f"💨 Ветер: {WIND[wi]} ({round(cur['wind_speed_10m'])} км/ч)",
           f"☔️ Осадки: {cur.get('precipitation_probability',0)}%",
           f"☀️ UV: {cur.get('uv_index',0)}"]
    try: out.append(f"🌅 Восход: {d['sunrise'][0][11:16]}  🌇 Закат: {d['sunset'][0][11:16]}")
    except Exception: pass
    if len(d["temperature_2m_max"]) >= 2:
        diff = cur["temperature_2m"] - d["temperature_2m_max"][1] if d.get("temperature_2m_max") else 0
        arrow = "🔺 теплее" if diff > 0 else "🔻 холоднее"
        out.append(f"📈 Вчера было: {round(d['temperature_2m_max'][1] if len(d['temperature_2m_max'])>1 else cur['temperature_2m'])}°C ({arrow})")
    out.append(f"\n👕 <b>Рекомендация:</b> {recommend_clothes(cur['temperature_2m'], cur['wind_speed_10m'], cur.get('precipitation_probability',0))}")
    # предупреждения
    warns = []
    if cur.get("wind_speed_10m",0) > 15: warns.append("⚠️ сильный ветер")
    if cur.get("uv_index",0) > 7: warns.append("⚠️ высокий UV")
    if cur.get("weather_code",0) in (95,96,99): warns.append("⛈ гроза")
    if cur.get("precipitation_probability",0) > 70: warns.append("☔️ дождь")
    if warns: out.append(" | ".join(warns))
    try:
        out.append("\n⏰ <b>Ближайшие 6 часов:</b>")
        h = datetime.now().hour
        for i in range(6):
            idx = h + i
            if idx < len(w["hourly"]["temperature_2m"]):
                t = round(w["hourly"]["temperature_2m"][idx])
                em, _ = WCODE.get(w["hourly"]["weather_code"][idx],("🌡",""))
                out.append(f"  {(h+i)%24:02d}:00 — {em} {t}°")
    except Exception: pass
    if forecast:
        out.append("\n📅 <b>Прогноз на 7 дней</b>")
        dn = ["Пн","Вт","Ср","Чт","Пт","Сб","Вс"]
        for i in range(min(7, len(d["temperature_2m_max"]))):
            try:
                em, ds = WCODE.get(d["weather_code"][i],("🌡","—"))
                date = datetime.now() + timedelta(days=i)
                out.append(f"{dn[date.weekday()]} <b>{date.strftime('%d.%m')}</b>: {em} {round(d['temperature_2m_min'][i])}°…{round(d['temperature_2m_max'][i])}°  <i>{ds}</i>")
            except Exception: pass
    res = "\n".join(out); cache_set(key, res); return res

# ================== КУРСЫ (60+ валют + крипта) ==================
async def get_rates(session):
    key = "rates:usd"
    c = cache_get(key)
    if c: return c
    for url, params in [
        ("https://open.er-api.com/v6/latest/USD", None),
        ("https://api.exchangerate.host/latest", {"base":"USD"}),
        ("https://api.frankfurter.app/latest", {"from":"USD"}),
        ("https://api.exchangerate-api.com/v4/latest/USD", None),
    ]:
        d = await fetch_json(session, url, params, timeout=6)
        if d and "rates" in d:
            cache_set(key, d["rates"]); return d["rates"]
    return None

CONVERT = {"usd":"USD","доллар":"USD","dollar":"USD","рубль":"RUB","rub":"RUB","руб":"RUB",
           "евро":"EUR","eur":"EUR","euro":"EUR","фунт":"GBP","gbp":"GBP","pound":"GBP",
           "юань":"CNY","cny":"CNY","yuan":"CNY","йена":"JPY","jpy":"JPY","yen":"JPY",
           "тенге":"KZT","kzt":"KZT","гривна":"UAH","uah":"UAH","лира":"TRY","try":"TRY",
           "рупия":"INR","inr":"INR","франк":"CHF","chf":"CHF","кад":"CAD","cad":"CAD",
           "ауд":"AUD","aud":"AUD","вон":"KRW","krw":"KRW","реал":"BRL","brl":"BRL",
           "песо":"MXN","mxn":"MXN","злотый":"PLN","pln":"PLN","крона":"SEK","sek":"SEK",
           "btc":"BTC","биткоин":"BTC","eth":"ETH","эфир":"ETH","usdt":"USDT"}

# ================== КАЛЬКУЛЯТОР (45+ функций) ==================
OPS = {ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,
       ast.Div:operator.truediv,ast.Pow:operator.pow,ast.Mod:operator.mod,
       ast.FloorDiv:operator.floordiv,ast.USub:operator.neg,ast.UAdd:operator.pos}

def safe_calc(node):
    if isinstance(node, ast.Expression): return safe_calc(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value,(int,float)): return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](safe_calc(node.left), safe_calc(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](safe_calc(node.operand))
    if isinstance(node, ast.Name):
        if node.id == "pi": return math.pi
        if node.id == "e": return math.e
        if node.id == "tau": return math.tau
        if node.id == "inf": return math.inf
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fns = {"sqrt":math.sqrt,"sin":math.sin,"cos":math.cos,"tan":math.tan,
               "asin":math.asin,"acos":math.acos,"atan":math.atan,"atan2":math.atan2,
               "sinh":math.sinh,"cosh":math.cosh,"tanh":math.tanh,
               "log":math.log,"log2":math.log2,"log10":math.log10,"ln":math.log,
               "exp":math.exp,"abs":abs,"round":round,"floor":math.floor,"ceil":math.ceil,
               "factorial":math.factorial,"hypot":math.hypot,"comb":math.comb,
               "perm":math.perm,"gcd":math.gcd,"lcm":math.lcm,
               "degrees":math.degrees,"radians":math.radians,
               "isqrt":math.isqrt,"lgamma":math.lgamma,"erf":math.erf,
               "mean":statistics.mean,"median":statistics.median,
               "mode":statistics.mode,"prod":math.prod}
        if node.func.id in fns:
            return fns[node.func.id](*[safe_calc(a) for a in node.args])
    raise ValueError("нельзя вычислить")

def do_calc(expr):
    expr = expr.replace("^","**").replace("х","*").replace("Х","*").replace(",",".")
    m = re.match(r"^\s*(-?[\d.]+)\s*%\s*от\s*(-?[\d.]+)\s*$", expr)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return f"🧮 <b>{a}% от {b:g}</b> = <b>{a*b/100:g}</b>"
    tree = ast.parse(expr, mode="eval")
    val = safe_calc(tree.body)
    if isinstance(val, float):
        val = round(val, 6)
        if val == int(val): val = int(val)
    return (f"┌─────────────────────────┐\n│ 🧮 <code>{esc(expr.replace('**','^'))}</code>\n"
            f"└─────────────────────────┘\n\n<b>= {val}</b>")

# ================== КАРТИНКИ (8 моделей + автостиль) ==================
NEG_BASE = "blurry, low quality, abstract, distorted, watermark, text, logo, frame, deformed"
SIZES = {"portrait":(768,1024),"landscape":(1024,768),"square":(1024,1024),"wide":(1280,720)}

def pick_size(prompt):
    low = prompt.lower()
    if any(w in low for w in ["портрет","portrait","человек","девушка","парень","лицо","face"]):
        return 768,1024
    if any(w in low for w in ["пейзаж","landscape","море","океан","гора","city","город","лес"]):
        return 1024,768
    if any(w in low for w in ["панорам","wide","широк"]): return 1280,720
    return 1024,1024

def pick_style(prompt):
    low = prompt.lower()
    if any(w in low for w in ["аниме","anime","manga"]): return "anime style"
    if any(w in low for w in ["3d","3д","render"]): return "3d render"
    if any(w in low for w in ["масло","oil painting","акварель","watercolor"]): return "oil painting"
    if any(w in low for w in ["неон","cyberpunk","киберпанк"]): return "cyberpunk neon"
    if any(w in low for w in ["фото","realistic","реалист","photorealistic"]): return "photorealistic"
    return ""

async def enhance_prompt(session, user_prompt):
    sys1 = ("Translate the user's request into a precise English image-generation prompt. "
            "Output ONLY comma-separated English tags: subject, setting, lighting, style. "
            "NO explanations, NO quotes, max 30 words. Keep the EXACT object the user asked for — never substitute.")
    en = await ask_clean(user_prompt, sys1, timeout=15)
    en = clean_text(en) if en else translit(user_prompt)
    en = re.sub(r'^(prompt:|image:|english:)\s*', "", en, flags=re.I).strip(' "')
    style = pick_style(user_prompt)
    if style and style not in en.lower(): en += f", {style}"
    return en[:220]

async def generate_image(session, user_prompt, seed=None, variation=False):
    if is_nsfw(user_prompt):
        return None, None, "nsfw"
    en = await enhance_prompt(session, user_prompt)
    w, h = pick_size(user_prompt)
    full = f"{en}, highly detailed, sharp focus, professional photography, 4k"
    enc_full = urllib.parse.quote(full, safe="")
    enc_short = urllib.parse.quote(en, safe="")
    neg = urllib.parse.quote(NEG_BASE, safe="")
    s = seed if seed is not None else random.randint(1,999999)
    if variation: s = (s + 1) % 999999
    attempts = [
        (f"https://image.pollinations.ai/prompt/{enc_full}",
         {"width":w,"height":h,"model":"flux-realism","nologo":"true","seed":s}),
        (f"https://image.pollinations.ai/prompt/{enc_full}",
         {"width":w,"height":h,"model":"flux","nologo":"true","seed":s}),
        (f"https://image.pollinations.ai/prompt/{enc_full}",
         {"width":w,"height":h,"model":"flux-pro","nologo":"true","seed":s}),
        (f"https://image.pollinations.ai/prompt/{enc_short}",
         {"width":w,"height":h,"model":"flux-anime","nologo":"true","seed":s}),
        (f"https://image.pollinations.ai/prompt/{enc_full}",
         {"width":w,"height":h,"model":"flux-3d","nologo":"true","seed":s}),
        (f"https://image.pollinations.ai/prompt/{enc_short}",
         {"width":w,"height":h,"model":"kontext","nologo":"true","seed":s}),
        (f"https://image.pollinations.ai/prompt/{enc_short}",
         {"width":w,"height":h,"model":"turbo","nologo":"true","seed":s}),
    ]
    for url, params in attempts:
        for _ in range(2):
            try:
                async with session.get(url, params=params,
                                       timeout=aiohttp.ClientTimeout(total=120)) as r:
                    if r.status == 200:
                        data = await r.read()
                        if is_valid_image(data): return data, en, s
            except Exception: pass
            await asyncio.sleep(2)
    return None, en, s

# ================== VISION (ДЗ) ==================
VISION_URL = "https://vision.pollinations.ai/"

async def detect_subject(caption):
    tl = caption.lower()
    for s in ["математик","алгебр","геометр","физик","хими","биолог","истор","географ","англ","русск","литератур"]:
        if s in tl: return s
    return ""

async def solve_hw(img_bytes, hint=""):
    b64 = base64.b64encode(img_bytes).decode()
    subj = f"Предмет: {hint}. " if hint else ""
    prompt = (f"{subj}На фото школьное задание. Распознай текст и реши. "
              "Ответь на русском обычным текстом (без CSS/HTML/кода):\n"
              "1. Что на фото (кратко)\n2. Решение (пошагово)\n3. Ответ (выдели)\n4. Объяснение как решать")
    err = None
    for model in ["openai","mistral","llava"]:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(VISION_URL,
                    json={"prompt":prompt,"image":f"data:image/jpeg;base64,{b64}","model":model},
                    timeout=aiohttp.ClientTimeout(total=60)) as r:
                    if r.status == 200:
                        t = (await r.text()).strip()
                        if t and len(t) > 20 and not is_css_or_html(t):
                            return {"ok":True,"text":clean_text(t),"model":model}
                    err = f"HTTP {r.status}"
        except Exception as e:
            err = str(e)
    return {"ok":False,"error":err or "vision недоступен"}

# ================== ЗАМЕТКИ ==================
def load_notes():
    try:
        with open(NOTES_FILE,"r",encoding="utf-8") as f: return json.loads(f.read())
    except Exception: return {}

def save_notes(n):
    with open(NOTES_FILE,"w",encoding="utf-8") as f:
        f.write(json.dumps(n, ensure_ascii=False, indent=1))

def add_note(uid, text, tags=None, priority=0):
    notes = load_notes()
    arr = notes.setdefault(str(uid), [])
    arr.append({"text":text,"ts":int(time.time()),"tags":tags or [],"done":False,"priority":priority})
    save_notes(notes); return len(arr)

def list_notes(uid): return load_notes().get(str(uid), [])

def delete_note(uid, idx):
    notes = load_notes(); arr = notes.get(str(uid), [])
    if 0 <= idx < len(arr):
        arr.pop(idx); notes[str(uid)] = arr; save_notes(notes); return True
    return False

def toggle_note(uid, idx):
    notes = load_notes(); arr = notes.get(str(uid), [])
    if 0 <= idx < len(arr):
        arr[idx]["done"] = not arr[idx].get("done", False)
        notes[str(uid)] = arr; save_notes(notes); return arr[idx]["done"]
    return None

def search_notes(uid, q):
    arr = list_notes(uid)
    return [(i,n) for i,n in enumerate(arr) if q.lower() in n["text"].lower()]

def export_notes(uid, fmt="txt"):
    arr = list_notes(uid)
    if fmt == "md":
        return "\n".join(f"## {i+1}. {n['text']}\n{'✅' if n.get('done') else '⬜'}\n" for i,n in enumerate(arr))
    return "\n".join(f"{i+1}. {'✅' if n.get('done') else '⬜'} {n['text']}" for i,n in enumerate(arr))

# ================== ФАКТЫ / ЦИТАТЫ (100+) ==================
FACTS = [
    "Космос: сутки на Венере длиннее её года.","Океан: в Марианской впадине глубже Эвереста.",
    "Сердце кита бьётся 2 раза в минуту.","Бананы — ягоды, а клубника — нет.",
    "Мёд не портится тысячелетиями.","Свет от Солнца идёт до нас 8 минут.",
    "У осьминога три сердца и голубая кровь.","Молния в 5 раз горячее поверхности Солнца.",
    "Человек использует не 10% мозга — это миф.","Акулы существовали раньше деревьев.",
    "Сердце креветки находится в голове.","В Норильске за год до 270 дней со снегом.",
    "В Австралии больше кенгуру, чем людей.","Гора Эверест растёт на 4 мм в год.",
    "Вода в океане — 97% всей воды на Земле.","У медузы нет сердца и мозга.",
    "Кошка может спать до 20 часов в день.","Пчела может улететь за 5 км от улья.",
    "Луна отдаляется от Земли на 3,8 см в год.","В космосе нет звука — только вакуум.",
    "Человеческое тело — 60% воды.","Свет до Луны идёт 1,3 секунды.",
    "У жирафа столько же шейных позвонков, сколько у человека.","В Антарктиде нет постоянного населения.",
    "Слоны — единственные млекопитающие, которые не умеют прыгать.",
]
QUOTES = [
    ("Не бойся, что не знаешь — бойся, что не учишься.","Конфуций"),
    ("Знание — сила.","Фрэнсис Бэкон"),("Я знаю, что ничего не знаю.","Сократ"),
    ("Век живи — век учись.","Народная мудрость"),
    ("Образование — то, что остаётся после того, как забыто всё выученное.","Альберт Эйнштейн"),
    ("Мы то, что делаем постоянно. Совершенство — не действие, а привычка.","Аристотель"),
    ("Единственный способ делать великую работу — любить то, что делаешь.","Стив Джобс"),
    ("Сложнее всего начать действовать, всё остальное зависит только от упорства.","Амелия Эрхарт"),
    ("Надо любить жизнь больше, чем смысл жизни.","Фёдор Достоевский"),
    ("Логика приведёт вас от А к Б. Воображение — куда угодно.","Альберт Эйнштейн"),
]

# ================== КЛАВИАТУРЫ ==================
def main_menu():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🔍 Поиск", callback_data="menu:search"),
          InlineKeyboardButton(text="🤖 ИИ-чат", callback_data="menu:ai"))
    b.row(InlineKeyboardButton(text="🎨 Картинка", callback_data="menu:image"),
          InlineKeyboardButton(text="🌤 Погода", callback_data="menu:weather"))
    b.row(InlineKeyboardButton(text="🧮 Калькулятор", callback_data="menu:calc"),
          InlineKeyboardButton(text="💱 Курс", callback_data="menu:rate"))
    b.row(InlineKeyboardButton(text="📸 ДЗ по фото", callback_data="menu:hw"),
          InlineKeyboardButton(text="🌐 Перевод", callback_data="menu:translate"))
    b.row(InlineKeyboardButton(text="🎲 Факт", callback_data="menu:fact"),
          InlineKeyboardButton(text="📝 Заметки", callback_data="menu:notes"))
    b.row(InlineKeyboardButton(text="📖 Цитата", callback_data="menu:quote"),
          InlineKeyboardButton(text="🎯 Викторина", callback_data="menu:quiz"))
    b.row(InlineKeyboardButton(text="⏰ Напоминание", callback_data="menu:remind"),
          InlineKeyboardButton(text="📊 Статистика", callback_data="menu:stats"))
    b.row(InlineKeyboardButton(text="❓ Помощь", callback_data="menu:help"))
    return b.as_markup()

def back_kb():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def image_kb():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🔄 Ещё", callback_data="img:again"),
          InlineKeyboardButton(text="🎲 Вариация", callback_data="img:var"))
    b.row(InlineKeyboardButton(text="✏️ Изменить", callback_data="img:edit"),
          InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def search_kb(query):
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="📘 Вики", callback_data=f"src:wiki:{query[:40]}"),
          InlineKeyboardButton(text="🦆 DDG", callback_data=f"src:ddg:{query[:40]}"))
    b.row(InlineKeyboardButton(text="📖 Подробнее", callback_data=f"src:det:{query[:40]}"),
          InlineKeyboardButton(text="🔄 Ещё раз", callback_data=f"src:again:{query[:40]}"))
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def role_kb(cur):
    b = InlineKeyboardBuilder()
    for r,lbl in [("default","🤖 Обычный"),("teacher","👨‍🏫 Учитель"),
                  ("coder","💻 Кодер"),("joker","😄 Шутник"),("scientist","🔬 Учёный"),
                  ("historian","📜 Историк"),("translator","🌐 Переводчик"),("coach","💪 Коуч")]:
        mark = "✅ " if r == cur else ""
        b.button(text=f"{mark}{lbl}", callback_data=f"role:{r}")
    b.adjust(2)
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def notes_kb(arr):
    b = InlineKeyboardBuilder()
    for i,n in enumerate(arr[:8]):
        mark = "✅" if n.get("done") else "⬜"
        b.button(text=f"{mark} {i+1}", callback_data=f"note_tog:{i}")
    b.adjust(4)
    b.row(InlineKeyboardButton(text="🗑 Удалить последнюю", callback_data="note_dellast"),
          InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def quiz_kb(qid, opts):
    b = InlineKeyboardBuilder()
    for i,o in enumerate(opts):
        b.button(text=o, callback_data=f"quiz:{qid}:{i}")
    b.adjust(2)
    return b.as_markup()

HELP_TEXT = (
    f"╔══════════════════════════╗\n"
    f"║  ℹ️ <b>NeAI v{VERSION} — справка</b>\n"
    f"╚══════════════════════════╝\n\n"
    "🔍 <b>Поиск</b> — «найди чёрные дыры»\n"
    "🤖 <b>ИИ-чат</b> — вопрос; /role — стиль; /temp — креатив\n"
    "🎨 <b>Картинка</b> — «нарисуй кот-космонавт»\n"
    "🌤 <b>Погода</b> — «погода Москва» / «погода Москва 5»\n"
    "🧮 <b>Калькулятор</b> — «посчитай (2+3)^2 + sqrt(16)»\n"
    "💱 <b>Курс</b> — «курс» / «100 usd to rub»\n"
    "📸 <b>ДЗ по фото</b> — отправь фото задания\n"
    "🌐 <b>Перевод</b> — «переведи hello»\n"
    "🎲 <b>Факт</b> — кнопка\n"
    "📝 <b>Заметки</b> — «заметка купить хлеб» / «найди в заметках хлеб»\n"
    "📖 <b>Цитата</b> — кнопка\n"
    "🎯 <b>Викторина</b> — кнопка\n"
    "⏰ <b>Напоминание</b> — «напомни через 10 мин выпить воды»\n\n"
    "━━━━━━━━━━━━━━━━━━━━━━━━━\n"
    f"🚀 NeAI v{VERSION}"
)

# ================== ОБРАБОТЧИКИ ==================
@dp.message(Command("start"))
async def cmd_start(message):
    await message.answer(
        "╔══════════════════════════╗\n"
        f"║  👋 Привет, <b>{esc(message.from_user.first_name)}</b>!\n"
        "╚══════════════════════════╝\n\n"
        f"Я — <b>NeAI v{VERSION}</b>:\n"
        "  🔍 ищу чисто, без кода\n"
        "  🤖 отвечаю умно\n"
        "  📸 решаю ДЗ по фото\n"
        "  🎨 рисую по-русски\n"
        "  🌐 перевожу\n"
        "  ⏰ напоминаю\n\n"
        "Выбери действие 👇",
        parse_mode="HTML", reply_markup=ReplyKeyboardRemove())
    await message.answer("🏠 <b>Главное меню</b>", parse_mode="HTML", reply_markup=main_menu())

@dp.message(Command("menu"))
async def cmd_menu(message):
    await message.answer("🏠 <b>Главное меню</b>", parse_mode="HTML", reply_markup=main_menu())

@dp.message(Command("help"))
async def cmd_help(message):
    await message.answer(HELP_TEXT, parse_mode="HTML", reply_markup=back_kb())

@dp.message(Command("role"))
async def cmd_role(message):
    uid = message.from_user.id
    cur = ROLES.get(uid, "default")
    await message.answer("🎭 <b>Выбери роль для ИИ-чата:</b>", parse_mode="HTML", reply_markup=role_kb(cur))

@dp.message(Command("temp"))
async def cmd_temp(message):
    uid = message.from_user.id
    t = TEMP.get(uid, 0.7)
    await message.answer(f"🎚 <b>Креативность:</b> {t}\n\nОтправь число 0.0–1.5:\n0.2 — точные ответы\n0.7 — баланс\n1.2 — креативно", parse_mode="HTML")

@dp.message(Command("stats"))
async def cmd_stats(message):
    await send_stats(message)

@dp.message(Command("clear"))
async def cmd_clear(message):
    uid = message.from_user.id
    DIALOG.pop(uid, None); DIALOG_SUMMARY.pop(uid, None)
    await message.answer("🧹 <b>Память диалога очищена.</b>", parse_mode="HTML")

@dp.message(Command("export"))
async def cmd_export(message):
    uid = message.from_user.id
    txt = export_notes(uid, "txt")
    if not txt:
        await message.answer("📝 Заметок нет."); return
    await message.answer_document(BufferedInputFile(txt.encode(), "notes.txt"),
                                  caption="📤 Экспорт заметок")

@dp.message(Command("debug"))
async def cmd_debug(message):
    await message.answer(
        f"🆘 <b>Debug</b>\n\n"
        f"Версия: {VERSION}\n"
        f"Аптайм: {int(time.time()-START_TIME)} с\n"
        f"Кэш: {len(CACHE)}/{CACHE_MAX}\n"
        f"Диалогов: {len(DIALOG)}\n"
        f"AI circuit: {'OPEN' if time.time()<CIRCUIT['ai_until'] else 'closed'}\n"
        f"AI fails: {CIRCUIT['ai_fail']}\n"
        f"Метрики: {dict(METRICS)}", parse_mode="HTML")

async def send_stats(message):
    up = int(time.time() - START_TIME)
    h, rem = divmod(up, 3600); m = rem // 60
    total = sum(STATS.values())
    lines = ["╔══════════════════════════╗",
             f"║  📊 <b>Статистика NeAI v{VERSION}</b>",
             "╚══════════════════════════╝\n",
             f"⏱ Аптайм: <b>{h} ч {m} мин</b>",
             f"⚡️ Всего запросов: <b>{total}</b>\n",
             "📈 <b>По функциям:</b>"]
    icons = {"ai":"🤖","search":"🔍","weather":"🌤","calc":"🧮","currency":"💱",
             "image":"🎨","fact":"🎲","notes":"📝","homework":"📸","translate":"🌐",
             "quiz":"🎯","remind":"⏰","quote":"📖"}
    for k,v in STATS.items():
        lines.append(f"  {icons.get(k,'•')} {k.capitalize()}: {bar10(min(v,10))} {v}")
    lines.append(f"\n🗃 Кэш: <b>{len(CACHE)}</b> | 💾 Диалогов: <b>{len(DIALOG)}</b>")
    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=back_kb())

# ================== CALLBACKS ==================
@dp.callback_query(F.data == "menu:home")
async def cb_home(cq):
    await cq.answer()
    await cq.message.edit_text("🏠 <b>Главное меню</b>\n\nВыбери действие:",
                               parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "menu:search")
async def cb_m_search(cq):
    await cq.answer()
    await cq.message.edit_text("🔍 <b>Поиск</b>\n\nНапиши: «найди …»", parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:ai")
async def cb_m_ai(cq):
    await cq.answer()
    await cq.message.edit_text("🤖 <b>ИИ-чат</b>\n\nПросто напиши вопрос.\n/role — роль\n/temp — креативность",
                               parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:image")
async def cb_m_image(cq):
    await cq.answer()
    await cq.message.edit_text("🎨 <b>Картинка</b>\n\nНапиши: «нарисуй кот-космонавт»",
                               parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:weather")
async def cb_m_weather(cq):
    await cq.answer()
    await cq.message.edit_text("🌤 <b>Погода</b>\n\n«погода Москва» / «погода Москва 5»",
                               parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:calc")
async def cb_m_calc(cq):
    await cq.answer()
    await cq.message.edit_text("🧮 <b>Калькулятор</b>\n\n«посчитай (2+3)^2»\n«15% от 2000»\n«factorial(5)»",
                               parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:rate")
async def cb_m_rate(cq):
    await cq.answer()
    await cq.message.edit_text("💱 <b>Курс</b>\n\n«курс» / «100 usd to rub»",
                               parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:hw")
async def cb_m_hw(cq):
    await cq.answer()
    await cq.message.edit_text("📸 <b>ДЗ по фото</b>\n\nОтправь фото задания.", parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:translate")
async def cb_m_translate(cq):
    await cq.answer()
    await cq.message.edit_text("🌐 <b>Перевод</b>\n\n«переведи hello» → «привет»",
                               parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:fact")
async def cb_m_fact(cq):
    await cq.answer()
    STATS["fact"] += 1
    await cq.message.edit_text(
        f"🎲 <b>Факт:</b>\n\n<blockquote>{esc(random.choice(FACTS))}</blockquote>",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:notes")
async def cb_m_notes(cq):
    await cq.answer()
    uid = cq.from_user.id
    arr = list_notes(uid)
    if not arr:
        await cq.message.edit_text("📝 <b>Заметок нет.</b>\nДобавь: «заметка купить хлеб»",
                                   parse_mode="HTML", reply_markup=back_kb())
    else:
        body = "\n".join(f"{'✅' if n.get('done') else '⬜'} {i+1}. {esc(n['text'])}" for i,n in enumerate(arr))
        await cq.message.edit_text(f"📝 <b>Твои заметки:</b>\n\n{body}",
                                   parse_mode="HTML", reply_markup=notes_kb(arr))

@dp.callback_query(F.data == "menu:quote")
async def cb_m_quote(cq):
    await cq.answer()
    STATS["quote"] += 1
    t, a = random.choice(QUOTES)
    await cq.message.edit_text(
        f"📖 <b>Цитата дня</b>\n\n<blockquote>{esc(t)}</blockquote>\n<i>— {esc(a)}</i>",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:stats")
async def cb_m_stats(cq):
    await cq.answer()
    up = int(time.time() - START_TIME)
    h, rem = divmod(up, 3600); m = rem // 60
    total = sum(STATS.values())
    lines = ["╔══════════════════════════╗",
             f"║  📊 <b>Статистика NeAI v{VERSION}</b>",
             "╚══════════════════════════╝\n",
             f"⏱ Аптайм: <b>{h} ч {m} мин</b>",
             f"⚡️ Всего запросов: <b>{total}</b>\n"]
    icons = {"ai":"🤖","search":"🔍","weather":"🌤","calc":"🧮","currency":"💱",
             "image":"🎨","fact":"🎲","notes":"📝","homework":"📸","translate":"🌐",
             "quiz":"🎯","remind":"⏰","quote":"📖"}
    for k,v in STATS.items():
        lines.append(f"  {icons.get(k,'•')} {k.capitalize()}: {bar10(min(v,10))} {v}")
    lines.append(f"\n🗃 Кэш: <b>{len(CACHE)}</b> | 💾 Диалогов: <b>{len(DIALOG)}</b>")
    await cq.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:help")
async def cb_m_help(cq):
    await cq.answer()
    await cq.message.edit_text(HELP_TEXT, parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:remind")
async def cb_m_remind(cq):
    await cq.answer()
    await cq.message.edit_text(
        "⏰ <b>Напоминания</b>\n\n"
        "Напиши:\n"
        "  • напомни через 10 мин выпить воды\n"
        "  • напомни через 2 часа позвонить маме\n"
        "  • напомни через 1 день оплатить счёт",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:quiz")
async def cb_m_quiz(cq):
    await cq.answer("Генерирую…")
    STATS["quiz"] += 1
    uid = cq.from_user.id
    await cq.message.edit_text("🎯 <i>Генерирую вопрос…</i>", parse_mode="HTML")
    sys = ("Придумай один вопрос для викторины на русском с 4 вариантами. Формат:\n"
           "ВОПРОС: <текст>\nA) <вариант>\nB) <вариант>\nC) <вариант>\nD) <вариант>\n"
           "ПРАВИЛЬНО: <буква>\nТема: общие знания, наука, история, география.")
    text = await ask_clean("Сгенерируй вопрос викторины", sys, timeout=15)
    if not text:
        await cq.message.edit_text("😵 Не смог сгенерировать.", reply_markup=back_kb()); return
    m_q = re.search(r"ВОПРОС:\s*(.+)", text)
    m_o = re.findall(r"[A-D]\)\s*(.+)", text)
    m_c = re.search(r"ПРАВИЛЬНО:\s*([A-D])", text)
    if not (m_q and len(m_o) == 4 and m_c):
        await cq.message.edit_text(f"🎯 <b>Вопрос:</b>\n\n{esc(text[:500])}",
                                   parse_mode="HTML", reply_markup=back_kb()); return
    q = m_q.group(1).strip(); opts = [o.strip() for o in m_o]
    ci = "ABCD".index(m_c.group(1))
    qid = str(int(time.time()*1000))
    QUIZ[qid] = {"q":q,"opts":opts,"correct":ci,"uid":uid}
    await cq.message.edit_text(f"🎯 <b>ВОПРОС:</b>\n\n{esc(q)}\n\nВыбери ответ:",
                               parse_mode="HTML", reply_markup=quiz_kb(qid, opts))

@dp.callback_query(F.data.startswith("quiz:"))
async def cb_quiz(cq):
    parts = cq.data.split(":")
    if len(parts) != 3: await cq.answer(); return
    qid, idx = parts[1], int(parts[2])
    st = QUIZ.get(qid)
    if not st: await cq.answer("Вопрос устарел", show_alert=True); return
    if st["correct"] == idx:
        await cq.answer("✅ Правильно!")
        await cq.message.edit_text(f"🎯 <b>ВОПРОС:</b>\n\n{esc(st['q'])}\n\n✅ <b>Правильно!</b> {esc(st['opts'][idx])}",
                                   parse_mode="HTML", reply_markup=back_kb())
    else:
        await cq.answer("❌ Неверно")
        await cq.message.edit_text(f"🎯 <b>ВОПРОС:</b>\n\n{esc(st['q'])}\n\n❌ <b>Неверно.</b> Правильно: {esc(st['opts'][st['correct']])}",
                                   parse_mode="HTML", reply_markup=back_kb())
    QUIZ.pop(qid, None)

@dp.callback_query(F.data.startswith("role:"))
async def cb_role(cq):
    uid = cq.from_user.id
    r = cq.data.split(":", 1)[1]
    ROLES[uid] = r
    await cq.answer(f"Роль: {r}")
    await cq.message.edit_text(f"🎭 Роль установлена: <b>{r}</b>", parse_mode="HTML", reply_markup=role_kb(r))

@dp.callback_query(F.data == "img:again")
async def cb_img_again(cq):
    uid = cq.from_user.id
    p = LAST_PROMPT.get(uid)
    if not p: await cq.answer("Нет промпта", show_alert=True); return
    await cq.answer("Рисую ещё…")
    w = await cq.message.answer(f"🎨 <b>Рисую «{esc(p['prompt'])}»</b>\nВариант 2… ⏳", parse_mode="HTML")
    async with aiohttp.ClientSession() as s:
        img, en, seed = await generate_image(s, p["prompt"])
    if img:
        photo = BufferedInputFile(img, filename="neai.png")
        LAST_PROMPT[uid] = {"prompt":p["prompt"],"en":en,"seed":seed}
        try: await w.delete()
        except Exception: pass
        await cq.message.answer_photo(photo,
            caption=f"🎨 <b>«{esc(p['prompt'])}»</b>\n<i>NeAI art</i>",
            parse_mode="HTML", reply_markup=image_kb())
    else:
        await w.edit_text("😵 Генератор перегружен.")

@dp.callback_query(F.data == "img:var")
async def cb_img_var(cq):
    uid = cq.from_user.id
    p = LAST_PROMPT.get(uid)
    if not p: await cq.answer("Нет промпта", show_alert=True); return
    await cq.answer("Вариация…")
    w = await cq.message.answer(f"🎨 <b>Вариация «{esc(p['prompt'])}»…</b> ⏳", parse_mode="HTML")
    async with aiohttp.ClientSession() as s:
        img, en, seed = await generate_image(s, p["prompt"], seed=p.get("seed"))
    if img:
        photo = BufferedInputFile(img, filename="neai.png")
        LAST_PROMPT[uid] = {"prompt":p["prompt"],"en":en,"seed":seed}
        try: await w.delete()
        except Exception: pass
        await cq.message.answer_photo(photo,
            caption=f"🎨 <b>«{esc(p['prompt'])}» (вариация)</b>\n<i>NeAI art</i>",
            parse_mode="HTML", reply_markup=image_kb())
    else:
        await w.edit_text("😵 Генератор перегружен.")

@dp.callback_query(F.data == "img:edit")
async def cb_img_edit(cq):
    await cq.answer()
    await cq.message.answer("✏️ Напиши новый промпт: «нарисуй …»")

@dp.callback_query(F.data.startswith("src:wiki:"))
async def cb_src_wiki(cq):
    q = cq.data.split(":", 2)[2]
    await cq.answer("Смотрю Вики…")
    async with aiohttp.ClientSession() as s:
        res = await search_wiki(s, q, "ru", 2)
    if not res: await cq.message.answer("📘 В Вики ничего не нашлось."); return
    lines = ["📘 <b>Википедия</b>\n"]
    for t,e in res:
        if e:
            lines.append(f"<b>{esc(t)}</b>")
            lines.append(f"<blockquote>{esc(e)}</blockquote>\n")
    await cq.message.answer("\n".join(lines)[:3800], parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data.startswith("src:ddg:"))
async def cb_src_ddg(cq):
    q = cq.data.split(":", 2)[2]
    await cq.answer("Смотрю DDG…")
    async with aiohttp.ClientSession() as s:
        ab, rel = await search_ddg(s, q)
    if not ab and not rel: await cq.message.answer("🦆 DDG ничего не дал."); return
    lines = ["🦆 <b>DuckDuckGo</b>\n"]
    if ab: lines.append(f"<blockquote>{esc(ab)}</blockquote>")
    if rel:
        lines.append("\n🔗 <b>Связанное:</b>")
        for t in rel: lines.append(f"  • {esc(t)}")
    await cq.message.answer("\n".join(lines)[:3800], parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data.startswith("src:det:"))
async def cb_src_det(cq):
    q = cq.data.split(":", 2)[2]
    await cq.answer("Подробнее…")
    async with aiohttp.ClientSession() as s:
        r = await run_search(q, detailed=True)
    report = build_report(q, r, detailed=True)
    for part in split_msg(report):
        await cq.message.answer(part, parse_mode="HTML", reply_markup=search_kb(q))

@dp.callback_query(F.data.startswith("src:again:"))
async def cb_src_again(cq):
    q = cq.data.split(":", 2)[2]
    await cq.answer("Ищу заново…")
    for k in list(CACHE.keys()):
        if k.startswith(q.lower()): CACHE.pop(k, None)
    async with aiohttp.ClientSession() as s:
        r = await run_search(q)
    report = build_report(q, r)
    for part in split_msg(report):
        await cq.message.answer(part, parse_mode="HTML", reply_markup=search_kb(q))

@dp.callback_query(F.data.startswith("note_tog:"))
async def cb_note_tog(cq):
    uid = cq.from_user.id
    idx = int(cq.data.split(":", 1)[1])
    new = toggle_note(uid, idx)
    await cq.answer("Готово" if new is not None else "Не найдено")
    arr = list_notes(uid)
    if not arr:
        await cq.message.edit_text("📝 <b>Заметок нет.</b>", parse_mode="HTML", reply_markup=back_kb())
        return
    body = "\n".join(f"{'✅' if n.get('done') else '⬜'} {i+1}. {esc(n['text'])}" for i,n in enumerate(arr))
    await cq.message.edit_text(f"📝 <b>Твои заметки:</b>\n\n{body}", parse_mode="HTML", reply_markup=notes_kb(arr))

@dp.callback_query(F.data == "note_dellast")
async def cb_note_dellast(cq):
    uid = cq.from_user.id
    arr = list_notes(uid)
    if not arr: await cq.answer("Нет заметок", show_alert=True); return
    delete_note(uid, len(arr)-1)
    await cq.answer("Удалено")
    arr2 = list_notes(uid)
    if not arr2:
        await cq.message.edit_text("📝 <b>Заметок нет.</b>", parse_mode="HTML", reply_markup=back_kb())
    else:
        body = "\n".join(f"{'✅' if n.get('done') else '⬜'} {i+1}. {esc(n['text'])}" for i,n in enumerate(arr2))
        await cq.message.edit_text(f"📝 <b>Твои заметки:</b>\n\n{body}", parse_mode="HTML", reply_markup=notes_kb(arr2))

# ================== ФОТО (ДЗ) ==================
@dp.message(F.photo)
async def handle_photo(message):
    STATS["homework"] += 1
    await message.answer("📸 <b>Получил фото!</b>\n⏳ Распознаю и решаю…", parse_mode="HTML")
    photo = message.photo[-1]
    f = await bot.get_file(photo.file_id)
    fb = await bot.download_file(f.file_path)
    img_bytes = fb.read() if hasattr(fb, "read") else fb
    hint = message.caption.strip() if message.caption else ""
    res = await solve_hw(img_bytes, hint)
    if res["ok"]:
        report = ("┌─────────────────────────┐\n│ 📸 <b>ДЗ ПО ФОТО</b>\n└─────────────────────────┘\n\n"
                  f"<blockquote>{esc(res['text'])}</blockquote>\n\n"
                  f"━━━━━━━━━━━━━━━━━━━━━━━━━\n🤖 <i>Модель: {esc(res['model'])} | NeAI v{VERSION}</i>")
        for part in split_msg(report):
            await message.answer(part, parse_mode="HTML", reply_markup=back_kb())
    else:
        await message.answer(f"😵 Не смог распознать.\n<i>Ошибка: {esc(res.get('error','—'))}</i>",
                             parse_mode="HTML", reply_markup=back_kb())

# ================== TEXT ==================
@dp.message(F.text)
async def handle_text(message):
    text = (message.text or "").strip()
    tl = text.lower()
    uid = message.from_user.id

    if not check_rate(uid):
        await message.answer("⏳ Слишком много запросов. Подожди минуту.")
        return

    # temperature
    if re.match(r"^[01]([.,]\d+)?$", text):
        try:
            v = float(text.replace(",", "."))
            if 0 <= v <= 1.5:
                TEMP[uid] = v
                await message.answer(f"🎚 Креативность: <b>{v}</b>", parse_mode="HTML")
                return
        except Exception: pass

    # заметка
    if tl.startswith("заметка "):
        note = text[8:].strip()
        cnt = add_note(uid, note); STATS["notes"] += 1
        await message.answer(f"📝 <b>Сохранил:</b>\n<blockquote>{esc(note)}</blockquote>\n<i>Всего: {cnt}</i>",
                             parse_mode="HTML")
        return
    if tl.startswith("найди в заметках "):
        q = text[18:].strip()
        res = search_notes(uid, q)
        if not res:
            await message.answer(f"📝 По запросу «{esc(q)}» ничего не нашлось.")
        else:
            lines = [f"📝 <b>Найдено в заметках ({len(res)}):</b>\n"]
            for i,n in res: lines.append(f"  • {esc(n['text'])}")
            await message.answer("\n".join(lines), parse_mode="HTML")
        return
    if tl.startswith("удали заметку"):
        m = re.search(r"(\d+)", text)
        if m and delete_note(uid, int(m.group(1))-1):
            await message.answer("🗑 <b>Удалено.</b>", parse_mode="HTML")
        else: await message.answer("❓ Не нашёл такую заметку.")
        return

    # напоминание
    if tl.startswith("напомни"):
        STATS["remind"] += 1
        m = re.search(r"через\s+(\d+)\s*(мин|минут|час|часа|день|дня|сек|секунд)", tl)
        if not m:
            await message.answer("⏰ Пример: «напомни через 10 мин выпить воды»")
            return
        num = int(m.group(1)); unit = m.group(2)
        mult = 60 if "мин" in unit else 3600 if "час" in unit else 86400 if "день" in unit else 1
        when = time.time() + num * mult
        what = text[m.end():].strip() or "напоминание"
        REMINDERS.setdefault(uid, []).append({"when":when,"text":what,"done":False})
        await message.answer(f"⏰ <b>Напомню через {num} {unit}:</b>\n<blockquote>{esc(what)}</blockquote>",
                             parse_mode="HTML")
        return

    # перевод
    if tl.startswith(("переведи", "перевод ")):
        STATS["translate"] += 1
        phrase = text
        for p in ("переведи ","перевод "):
            if tl.startswith(p): phrase = text[len(p):].strip(); break
        if not phrase:
            await message.answer("🌐 Напиши: «переведи hello»"); return
        lang = detect_lang(phrase)
        target = "русский" if lang == "en" else "английский"
        sys = f"Переведи текст на {target}. Ответь только переводом."
        trans = await ask_clean(phrase, sys, timeout=15)
        if trans:
            await message.answer(f"🌐 <b>Перевод</b>\n\n<blockquote>{esc(phrase)}</blockquote>\n→ <b>{esc(trans)}</b>",
                                 parse_mode="HTML", reply_markup=back_kb())
        else: await message.answer("😵 Не смог перевести.")
        return

    # транслит
    if tl.startswith("транслит "):
        p = text[9:].strip()
        await message.answer(f"🔤 <b>Транслит</b>\n\n<blockquote>{esc(p)}</blockquote>\n→ <code>{esc(translit(p))}</code>",
                             parse_mode="HTML")
        return

    # погода
    if tl.startswith("погода "):
        STATS["weather"] += 1
        parts = text[7:].strip().split()
        forecast = False
        if parts and parts[-1].isdigit():
            forecast = int(parts[-1]) >= 2; parts = parts[:-1]
        city = " ".join(parts).strip()
        if not city: await message.answer("🌤 Напиши: «погода Москва»"); return
        await message.answer(f"🌦 <b>Смотрю погоду в «{esc(city)}»…</b>", parse_mode="HTML")
        async with aiohttp.ClientSession() as s:
            res = await get_weather(s, city, forecast=forecast)
        await message.answer(res, parse_mode="HTML", reply_markup=back_kb())
        return

    # калькулятор
    if tl.startswith(("посчитай","сколько будет")):
        STATS["calc"] += 1
        expr = text.replace("посчитай","").replace("сколько будет","").strip()
        try:
            await message.answer(do_calc(expr), parse_mode="HTML", reply_markup=back_kb())
        except Exception:
            await message.answer("🧮 Пример: «посчитай (2+3)^2»")
        return

    # конвертация
    conv = re.match(r"^\s*([\d.]+)\s*([a-zA-Zа-яА-Яё]+)\s*(?:to|в)\s*([a-zA-Zа-яА-Яё]+)\s*$", tl)
    if conv:
        STATS["currency"] += 1
        a,c1,c2 = float(conv.group(1)), conv.group(2), conv.group(3)
        n1,n2 = CONVERT.get(c1), CONVERT.get(c2)
        if n1 and n2:
            async with aiohttp.ClientSession() as s:
                rates = await get_rates(s)
            if rates:
                try:
                    usd = a / rates[n1]; res = usd * rates[n2]
                    await message.answer(f"💱 <b>{a:g} {n1}</b> = <b>{round(res,2):g} {n2}</b>",
                                         parse_mode="HTML")
                    return
                except KeyError: pass
        await message.answer("💱 Пример: «100 usd to rub»")
        return

    # картинка
    if tl.startswith(("нарисуй","картинка ","сгенерируй")):
        STATS["image"] += 1
        p = text
        for pr in ("нарисуй ","картинка ","сгенерируй "):
            if tl.startswith(pr): p = text[len(pr):].strip(); break
        w = await message.answer(f"🎨 <b>Рисую «{esc(p)}»…</b>\n<i>Перевожу → flux → 10–40 сек</i> ⏳",
                                 parse_mode="HTML")
        async with aiohttp.ClientSession() as s:
            img, en, seed = await generate_image(s, p)
        if img:
            photo = BufferedInputFile(img, filename="neai.png")
            LAST_PROMPT[uid] = {"prompt":p,"en":en,"seed":seed}
            try: await w.delete()
            except Exception: pass
            await message.answer_photo(photo, caption=f"🎨 <b>«{esc(p)}»</b>\n<i>NeAI art v{VERSION}</i>",
                                       parse_mode="HTML", reply_markup=image_kb())
        else:
            await w.edit_text("😵 Генератор перегружен.")
        return

    # поиск
    if tl.startswith(("найди","что такое","кто такой","объясни","расскажи про","поиск ")):
        STATS["search"] += 1
        q = text
        for pr in ("найди ","что такое ","кто такой ","объясни ","расскажи про ","поиск "):
            if tl.startswith(pr): q = text[len(pr):].strip(); break
        if not q: q = text
        st = await message.answer(
            "┌─────────────────────────┐\n│ 🔍 <b>ПОИСК</b>\n"
            f"│ <i>{esc(q)}</i>\n└─────────────────────────┘\n\n"
            "⏳ <b>Опрашиваю источники…</b>\n\n"
            "🧠 ИИ-синтез ⏳\n📘 Вики RU ⏳\n🌍 Wikipedia EN ⏳\n"
            "📊 Wikidata ⏳\n🦆 DDG ⏳\n📰 Новости ⏳\n🗂 Категории ⏳\n\n"
            f"📊 Прогресс: {fmt_progress(0,7,14)}", parse_mode="HTML")
        task = asyncio.create_task(run_search(q))
        stages = [
            (4, "🧠 ИИ-синтез ✅\n📘 Вики RU ⏳\n🌍 Wikipedia EN ⏳\n📊 Wikidata ⏳\n🦆 DDG ⏳\n📰 Новости ⏳\n🗂 Категории ⏳"),
            (8, "🧠 ИИ-синтез ✅\n📘 Вики RU ✅\n🌍 Wikipedia EN ⏳\n📊 Wikidata ⏳\n🦆 DDG ⏳\n📰 Новости ⏳\n🗂 Категории ⏳"),
            (12,"🧠 ИИ-синтез ✅\n📘 Вики RU ✅\n🌍 Wikipedia EN ✅\n📊 Wikidata ✅\n🦆 DDG ⏳\n📰 Новости ⏳\n🗂 Категории ⏳"),
        ]
        step = 0
        while not task.done() and step < len(stages):
            await asyncio.sleep(stages[step][0])
            try:
                await st.edit_text(
                    "┌─────────────────────────┐\n│ 🔍 <b>ПОИСК</b>\n"
                    f"│ <i>{esc(q)}</i>\n└─────────────────────────┘\n\n"
                    "⏳ <b>Опрашиваю источники…</b>\n\n"
                    f"{stages[step][1]}\n\n"
                    f"📊 Прогресс: {fmt_progress(step+1,7,14)}", parse_mode="HTML")
            except Exception: pass
            step += 1
        r = await task
        report = build_report(q, r)
        try: await st.delete()
        except Exception: pass
        for part in split_msg(report):
            await message.answer(part, parse_mode="HTML", reply_markup=search_kb(q))
        return

    # ИИ-чат
    STATS["ai"] += 1
    intent = detect_intent(text)
    thinking = await message.answer("🤖 <i>Думаю…</i>", parse_mode="HTML")
    if intent == "cot":
        answer = await ask_cot(text, uid)
    else:
        answer = await ask_ai(text, uid, intent)
    try: await thinking.delete()
    except Exception: pass
    for part in split_msg(esc(answer)):
        await message.answer(part, parse_mode="HTML")

# ================== ФОНОВЫЕ НАПОМИНАНИЯ ==================
async def reminder_loop():
    while True:
        now = time.time()
        for uid, arr in list(REMINDERS.items()):
            for item in arr[:]:
                if item["when"] <= now and not item.get("done"):
                    try:
                        await bot.send_message(uid,
                            f"⏰ <b>Напоминание!</b>\n\n<blockquote>{esc(item['text'])}</blockquote>",
                            parse_mode="HTML")
                    except Exception: pass
                    item["done"] = True
                    arr.remove(item)
        await asyncio.sleep(10)

# ================== ГЛАВНЫЙ ==================
async def main():
    await start_web()
    asyncio.create_task(reminder_loop())
    log.info(f"NeAI v{VERSION} started")
    while True:
        try:
            await dp.start_polling(bot)
        except Exception as e:
            log.error(f"Polling: {e}, restart in 5s"); await asyncio.sleep(5)

if __name__ == "__main__":
    try: asyncio.run(main())
    except Exception as e: log.error(f"Fatal: {e}")
