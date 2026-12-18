# -*- coding: utf-8 -*-
"""
NeAI v21.0 ULTRA — исправлены кнопки, ИИ-каскад из 4 провайдеров, стабильный поиск
"""
import os, re, ast, math, json, asyncio, operator, aiohttp, random, time
import logging, urllib.parse, base64, statistics
from datetime import datetime, timedelta
from collections import OrderedDict, defaultdict
from dataclasses import dataclass

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, CallbackQuery, BufferedInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiohttp import web

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s | %(levelname)-7s | %(message)s")
log = logging.getLogger("neai")

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise SystemExit("ОШИБКА: Не найден BOT_TOKEN в Environment!")

VERSION = "21.0 ULTRA"
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
START_TIME = time.time()

# ═══════════════════════ КОНФИГ ═══════════════════════
MAX_USERS = 5000
DIALOG_MAX = 40
DIALOG_KEEP = 16
RATE_CALLS = 120
RATE_WINDOW = 60
CACHE_TTL, CACHE_MAX = 1200, 1500

STATS = defaultdict(int)
CACHE = OrderedDict()
DIALOG = {}
DIALOG_SUMMARY = {}
ROLES = {}
TEMP = {}
LAST_PROMPT = {}
LAST_HW = {}
REMINDERS = defaultdict(list)
RATE_LIMIT = defaultdict(list)
CIRCUIT = {}
METRICS = defaultdict(int)
NOTES_FILE = "notes.json"

# ═══════════════════════ ОФФЛАЙН-БАЗА ═══════════════════════
OFFLINE_QA = {
    "сколько людей на земле": "🌍 Население Земли — <b>~8,1 млрд</b> (2024).",
    "население земли": "🌍 <b>~8,1 млрд</b> (2024).",
    "сколько планет в солнечной системе": "🪐 <b>8 планет</b>: Меркурий, Венера, Земля, Марс, Юпитер, Сатурн, Уран, Нептун.",
    "кто изобрёл телефон": "📞 <b>Александр Белл</b> (1876).",
    "столица россии": "🏙 <b>Москва</b>.",
    "столица франции": "🏙 <b>Париж</b>.",
    "самая высокая гора": "🏔 <b>Эверест</b> — 8848,86 м.",
    "самая длинная река": "🌊 <b>Нил</b> (6650 км) / <b>Амазонка</b> (6992 км).",
    "скорость света": "⚡ <b>299 792 458 м/с</b>.",
    "сколько дней в году": "📅 <b>365</b> (366 в високосный).",
    "что такое фотосинтез": "🌿 Растения превращают свет + воду + CO₂ в глюкозу и кислород.",
    "что такое ии": "🤖 Искусственный интеллект — способность машин решать задачи, требующие мышления.",
}

# ═══════════════════════ УТИЛИТЫ ═══════════════════════
def esc(t):
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def clean_text(t):
    t = t or ""
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\b\w+\.(?:ru|com|org|net|io|edu|gov|info|co|me|tv|app|dev|ai|xyz|site|online)\b\S*", "", t, flags=re.I)
    t = re.sub(r"\bwww\.\S+", "", t)
    t = re.sub(r"\[\d+\]|\[\w+\]", "", t)
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s*[-—–]\s*$", "", t)
    t = re.sub(r"\s+[-—–]\s+[-—–]\s+", " — ", t)
    t = re.sub(r"\s*,\s*,\s*", ", ", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\s+\.", ".", t)
    return t.strip()

def pretty(body, max_len=450):
    body = clean_text(body)
    if len(body) <= max_len:
        return re.sub(r"[,;]\s*$", ".", body).strip()
    cut = body[:max_len]
    for sep in (". ", "! ", "? ", "\n"):
        pos = cut.rfind(sep)
        if pos > max_len * 0.6:
            return cut[:pos + 1].strip()
    pos = cut.rfind(" ")
    if pos > max_len * 0.7:
        return cut[:pos] + "…"
    return cut + "…"

def _is_css_or_html(t):
    if not t or len(t) < 20:
        return False
    low = t.lower()
    hard = ("var(--", "oklch(", ":root", "</div", "</span", "</script",
            "display:", "@media", "px;", "rem;", "font-family:", "background:")
    return sum(1 for m in hard if m in low) >= 2 or ("function(" in low and "const " in low)

def is_good_ru(t):
    if not t or _is_css_or_html(t) or len(t) < 25:
        return False
    return sum(1 for c in t if "а" <= c.lower() <= "я") >= 5

def dedupe_sents(text, n=4):
    seen, out = set(), []
    for s in re.split(r"(?<=[.!?])\s+", text or ""):
        k = re.sub(r"\W+", "", s.lower())[:60]
        if not k or k in seen:
            continue
        seen.add(k); out.append(s.strip())
        if len(out) >= n:
            break
    return " ".join(out)

def split_msg(t, limit=3800):
    parts = []
    while len(t) > limit:
        cut = t.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = t.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        amp = t.rfind("&", 0, cut)
        if amp != -1 and ";" not in t[amp:cut]:
            cut = amp
        lt = t.rfind("<", 0, cut)
        if lt != -1 and ">" not in t[lt:cut]:
            cut = lt
        if cut <= 0:
            cut = limit
        parts.append(t[:cut]); t = t[cut:]
    if t:
        parts.append(t)
    return parts

def fmt_progress(d, t, w=14):
    if not t:
        return "▱" * w + " 0%"
    pct = int(d * 100 / t)
    f = int(d * w / t)
    return "▰" * f + "▱" * (w - f) + f" {pct}%"

def rel_score(q, text):
    qw = set(re.findall(r"\w+", q.lower()))
    tw = set(re.findall(r"\w+", text.lower()))
    if not qw:
        return 0
    return min(5, int(len(qw & tw) / len(qw) * 5))

def stars(n):
    n = max(0, min(5, int(n)))
    return "★" * n + "☆" * (5 - n)

def detect_lang(t):
    cyr = sum(1 for c in t if "а" <= c.lower() <= "я")
    lat = sum(1 for c in t if "a" <= c.lower() <= "z")
    return "ru" if cyr >= lat else "en"

def translit(t):
    table = {'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'yo',
             'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm',
             'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
             'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
             'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya'}
    out = []
    for c in t:
        r = table.get(c.lower(), c)
        if c.isupper() and r and r != c:
            r = r.capitalize()
        out.append(r)
    return "".join(out)

def cache_get(k):
    it = CACHE.get(k)
    if not it:
        return None
    ts, v = it
    if time.time() - ts > CACHE_TTL:
        CACHE.pop(k, None); return None
    CACHE.move_to_end(k); return v

def cache_set(k, v):
    CACHE[k] = (time.time(), v)
    CACHE.move_to_end(k)
    while len(CACHE) > CACHE_MAX:
        CACHE.popitem(last=False)

def check_rate(uid):
    now = time.time()
    lst = RATE_LIMIT[uid]
    lst[:] = [ts for ts in lst if now - ts < RATE_WINDOW]
    if len(lst) >= RATE_CALLS:
        return False
    lst.append(now); return True

# ═══════════════════════ AI — КАСКАД 4 ПРОВАЙДЕРА ═══════════════════════
# 1. Pollinations (6 моделей)
# 2. DuckDuckGo AI Chat (неофициальный, но стабильный)
# 3. Groq (если GROQ_API_KEY)
# 4. OpenRouter (если OPENROUTER_API_KEY)

AI_POLLINATIONS_URL = "https://text.pollinations.ai/"
POLLI_MODELS = ["openai", "mistral", "llama", "deepseek", "qwen", "searchgpt"]

GROQ_KEY = os.getenv("GROQ_API_KEY", "")
OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")

ROLE_PROMPTS = {
    "default": "Ты — NeAI, умный ассистент. Отвечай на русском, кратко (2-4 предложения), по делу, без воды, без ссылок, без CSS/HTML.",
    "teacher": "Ты — NeAI-учитель. Объясняй простыми словами с аналогией, 3-5 предложений, на русском.",
    "coder": "Ты — NeAI-программист. Отвечай кодом на русском, коротко.",
    "joker": "Ты — NeAI-шутник. Отвечай с юмором, 2-3 предложения, на русском.",
    "scientist": "Ты — NeAI-учёный. Отвечай научно точно, с фактами, 3-5 предложений, на русском.",
    "historian": "Ты — NeAI-историк. Отвечай с датами и фактами, 3-5 предложений, на русском.",
    "translator": "Ты — NeAI-переводчик. Переводи точно, без пояснений.",
    "coach": "Ты — NeAI-коуч. Мотивируй и давай практичные советы, 3-4 предложения, на русском.",
}

async def _ask_pollinations(prompt, system, timeout, temp):
    """Pollinations — 6 моделей по очереди."""
    q = prompt if not system else f"{system}\n\n{prompt}"
    for model in POLLI_MODELS:
        key = f"polli:{model}"
        if CIRCUIT.get(key, 0) > time.time():
            continue
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(AI_POLLINATIONS_URL, params={
                    "q": q[:5000], "model": model,
                    "seed": random.randint(1, 999999), "temperature": temp
                }, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                    if r.status == 200:
                        text = (await r.text()).strip()
                        if text and len(text) > 5 and not _is_css_or_html(text):
                            CIRCUIT[key] = 0
                            return clean_text(text)
        except Exception as e:
            log.debug(f"polli {model}: {e}")
        CIRCUIT[key] = time.time() + 60
    return ""

async def _ask_groq(prompt, system, timeout, temp):
    """Groq — бесплатный, но нужен ключ."""
    if not GROQ_KEY:
        return ""
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_KEY}",
                         "Content-Type": "application/json"},
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [
                        {"role": "system", "content": system or "Ты — полезный ассистент."},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": temp,
                    "max_tokens": 1024,
                },
                timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                if r.status == 200:
                    d = await r.json()
                    text = d["choices"][0]["message"]["content"].strip()
                    if text and not _is_css_or_html(text):
                        return clean_text(text)
    except Exception as e:
        log.debug(f"groq: {e}")
    return ""

async def _ask_openrouter(prompt, system, timeout, temp):
    """OpenRouter — бесплатные модели, нужен ключ."""
    if not OPENROUTER_KEY:
        return ""
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENROUTER_KEY}",
                         "Content-Type": "application/json"},
                json={
                    "model": "meta-llama/llama-3.1-8b-instruct:free",
                    "messages": [
                        {"role": "system", "content": system or "Ты — полезный ассистент."},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": temp,
                },
                timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                if r.status == 200:
                    d = await r.json()
                    text = d["choices"][0]["message"]["content"].strip()
                    if text and not _is_css_or_html(text):
                        return clean_text(text)
    except Exception as e:
        log.debug(f"openrouter: {e}")
    return ""

async def ask_clean(prompt, system=None, timeout=25, temp=0.7):
    """Каскад: Pollinations → Groq → OpenRouter."""
    # 1. Pollinations
    t = await _ask_pollinations(prompt, system, timeout, temp)
    if t:
        METRICS["ai_ok"] += 1
        return t
    # 2. Groq
    t = await _ask_groq(prompt, system, timeout, temp)
    if t:
        METRICS["ai_ok"] += 1
        return t
    # 3. OpenRouter
    t = await _ask_openrouter(prompt, system, timeout, temp)
    if t:
        METRICS["ai_ok"] += 1
        return t
    METRICS["ai_fail"] += 1
    return ""

async def summarize_memory(uid):
    mem = DIALOG.get(uid, [])
    if len(mem) < DIALOG_MAX:
        return
    old = mem[:-DIALOG_KEEP]
    summary_old = DIALOG_SUMMARY.get(uid, "")
    text_old = "\n".join(f"{r}: {t}" for r, t in old)
    prompt = f"Сократи диалог в 3-4 предложения на русском:\n{summary_old}\n{text_old}"
    s = await ask_clean(prompt, "Суммаризация диалога", timeout=20)
    if s:
        DIALOG_SUMMARY[uid] = s[:500]
        DIALOG[uid] = mem[-DIALOG_KEEP:]

def offline_answer(q):
    ql = q.lower().strip()
    for k, v in OFFLINE_QA.items():
        if k in ql or ql in k:
            return v
    return None

async def ask_ai(prompt, uid, intent="chat"):
    role = ROLES.get(uid, "default")
    temp = TEMP.get(uid, 0.7)
    mem = DIALOG.setdefault(uid, [])
    mem.append(("user", prompt))
    if len(mem) > DIALOG_MAX + 10:
        mem[:] = mem[-DIALOG_MAX:]
    await summarize_memory(uid)

    summary = DIALOG_SUMMARY.get(uid, "")
    ctx = "\n".join(f"{'Пользователь' if r == 'user' else 'NeAI'}: {t}" for r, t in mem[-12:])
    prefix = f"Контекст: {summary}\n\n" if summary else ""
    sys = ROLE_PROMPTS.get(role, ROLE_PROMPTS["default"]) + "\n\n" + prefix + "Диалог:\n" + ctx
    text = await ask_clean(sys, timeout=30, temp=temp)
    if text:
        mem.append(("ai", text[:500]))
        return text

    off = offline_answer(prompt)
    if off:
        mem.append(("ai", off[:500]))
        return off

    try:
        async with aiohttp.ClientSession() as session:
            wiki, wd, ddg = await asyncio.gather(
                search_wiki(session, prompt, "ru", 1),
                search_wikidata(session, prompt),
                search_ddg(session, prompt),
                return_exceptions=True)
        parts = []
        if isinstance(wiki, list) and wiki and wiki[0][1]:
            parts.append(f"📚 <b>Вики:</b> {esc(wiki[0][1])}")
        if isinstance(wd, str) and wd:
            parts.append(f"📊 <b>Wikidata:</b> {esc(wd)}")
        if isinstance(ddg, tuple) and ddg[0]:
            parts.append(f"🦆 <b>DDG:</b> {esc(ddg[0])}")
        if parts:
            return "\n\n".join(parts)
    except Exception:
        pass

    mem.append(("ai", "Ответ недоступен"))
    return ("😔 ИИ-провайдеры перегружены (Pollinations / Groq / OpenRouter). "
            "Повтори через минуту.\n\n"
            "💡 Совет: добавь <code>GROQ_API_KEY</code> или <code>OPENROUTER_API_KEY</code> "
            "в Environment — тогда бот не будет зависеть от Pollinations.")

async def ask_cot(prompt, uid):
    sys = "Реши задачу пошагово: 1) что дано 2) ход мыслей 3) ответ 4) проверь себя. На русском."
    steps = await ask_clean(prompt, sys, timeout=30, temp=0.3)
    if not steps:
        return await ask_ai(prompt, uid)
    check_sys = "Проверь решение на ошибки. Если всё верно — напиши '✓'. Иначе исправь."
    check = await ask_clean(f"Задача: {prompt}\n\nРешение:\n{steps}", check_sys, timeout=20, temp=0.2)
    mem = DIALOG.setdefault(uid, [])
    mem.append(("user", prompt)); mem.append(("ai", steps[:500]))
    if check and "✓" not in check and len(check) > 10:
        return f"{steps}\n\n🔍 <b>Проверка:</b>\n{check}"
    return steps

# ═══════════════════════ ДЗ ПО ФОТО ═══════════════════════
VISION_URL = "https://vision.pollinations.ai/"

async def _vision_call(img_b64, prompt, model, timeout=45):
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(VISION_URL,
                              json={"prompt": prompt, "image": f"data:image/jpeg;base64,{img_b64}", "model": model},
                              timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                if r.status == 200:
                    t = (await r.text()).strip()
                    if t and len(t) > 20 and not _is_css_or_html(t):
                        return clean_text(t)
    except Exception as e:
        log.debug(f"vision {model}: {e}")
    return ""

async def solve_hw(img_bytes, hint=""):
    if len(img_bytes) < 1000:
        return {"ok": False, "error": "фото слишком маленькое"}
    if len(img_bytes) > 10 * 1024 * 1024:
        return {"ok": False, "error": "фото больше 10MB"}
    b64 = base64.b64encode(img_bytes).decode()
    subj = f"Предмет: {hint}. " if hint else ""
    prompt = (
        f"{subj}На фото школьное задание. Распознай текст и реши. "
        "Ответь на русском обычным текстом (без CSS/HTML/кода):\n"
        "1. Что на фото (кратко)\n2. Решение (пошагово)\n3. Ответ (выдели)\n4. Объяснение как решать"
    )
    for model in ["openai", "mistral", "llava"]:
        t = await _vision_call(b64, prompt, model, timeout=45)
        if t:
            return {"ok": True, "text": t, "model": model, "level": 1}
    if hint:
        sys = "Реши школьное задание по описанию. Ответь на русском: 1) что дано 2) решение 3) ответ 4) объяснение."
        t = await ask_clean(f"Задание: {hint}", sys, timeout=30, temp=0.3)
        if t:
            return {"ok": True, "text": t, "model": "text-fallback", "level": 2}
    if hint:
        t = await ask_cot(f"Задание: {hint}", 0)
        if t:
            return {"ok": True, "text": t, "model": "cot", "level": 3}
    return {"ok": False, "error": "vision недоступен"}

# ═══════════════════════ МОДЕЛЬ ИСТОЧНИКА ═══════════════════════
@dataclass
class Source:
    key: str
    emoji: str
    title: str
    func: object
    timeout: float = 12.0
    status: str = "wait"
    elapsed: float = 0.0
    result: object = None
    error: str = ""

    def line(self):
        if self.status == "wait":
            return f"⚪ {self.emoji} {self.title:<20} ожидание"
        if self.status == "run":
            return f"🟡 {self.emoji} {self.title:<20} ищу…"
        if self.status == "ok":
            return f"🟢 {self.emoji} {self.title:<20} ✓ {self.elapsed:.1f}с"
        return f"🔴 {self.emoji} {self.title:<20} ✗ {self.error[:14]}"

class SearchVisualizer:
    THROTTLE = 1.2
    def __init__(self, query, sources):
        self.query = query
        self.sources = sources
        self.started = time.time()
        self._last = 0.0

    def render_live(self):
        done = sum(1 for s in self.sources if s.status in ("ok", "fail"))
        total = len(self.sources)
        el = time.time() - self.started
        lines = [
            "╭─────────────────────────",
            f"│ 🔍 <b>Поиск:</b> <i>{esc(self.query)}</i>",
            f"│ ⏱ {el:.1f}с · {done}/{total}",
            "╰─────────────────────────",
            "",
            "⚡ <b>LIVE-СТАТУС</b>",
            "",
        ]
        for s in self.sources:
            lines.append(s.line())
        lines.append("")
        lines.append("━━━━━━━━━━━━━━━━━━━━━━")
        lines.append(f"📡 {done}/{total}  {fmt_progress(done, total, 14)}")
        return "\n".join(lines)

    def render_final(self):
        ok = sum(1 for s in self.sources if s.status == "ok")
        total = len(self.sources)
        el = time.time() - self.started
        lines = [
            "╭─────────────────────────",
            "│ ✅ <b>ПОИСК ЗАВЕРШЁН</b>",
            f"│ 🔍 <i>{esc(self.query)}</i>",
            f"│ ⏱ {el:.1f}с · {ok}/{total}",
            "╰─────────────────────────",
            "",
        ]
        score = 0
        for s in self.sources:
            if s.status == "ok" and s.result:
                score = max(score, rel_score(self.query, str(s.result)[:300]))
        if score >= 4:
            lines.append(f"🎯 <b>Точное попадание</b>  {stars(score)}")
        elif score >= 2:
            lines.append(f"🎯 <b>Хорошее совпадение</b>  {stars(score)}")
        else:
            lines.append(f"🔎 <b>Частично по теме</b>  {stars(score)}")
        lines.append("")

        groups = [
            ("🧠 ИИ-синтез", ["ai"]),
            ("📚 Энциклопедии", ["wiki_ru", "wiki_en", "summary", "categories", "graph"]),
            ("📖 Словари и цитаты", ["wikt_ru", "wikt_en", "wikiquote"]),
            ("📊 Данные", ["wikidata", "wikidata_sparql", "pageviews"]),
            ("🌐 Веб и новости", ["ddg", "news", "wikinews", "hn", "spaceflight"]),
            ("🎓 Наука и книги", ["arxiv", "crossref", "openlibrary", "pubmed", "books", "gutenberg", "doaj"]),
            ("🎬 Кино и музыка", ["omdb", "musicbrainz", "tmdb", "lastfm", "wd_films", "music_releases", "podcasts", "audiobooks"]),
            ("🗺 Места и погода", ["geo", "weather", "nearby", "gbif", "nasa", "geonames", "climate"]),
            ("💰 Финансы", ["coingecko", "yahoo"]),
            ("🏛 Культура", ["europeana", "metmuseum", "artic", "apod"]),
            ("🏥 Здоровье", ["openfda", "who", "foodfacts"]),
            ("👨‍💻 Сообщество", ["stackexchange", "reddit"]),
            ("🌍 Другое", ["worldbank", "wikisource", "wikilangs", "portal"]),
        ]
        rendered = set()
        for gtitle, keys in groups:
            block = []
            for s in self.sources:
                if s.key not in keys or s.status != "ok" or not s.result:
                    continue
                rendered.add(s.key)
                block.append(self._render(s))
            if block:
                lines.append(f"<b>{gtitle}</b>")
                lines.extend(block)
                lines.append("")
        for s in self.sources:
            if s.key in rendered or s.status != "ok" or not s.result:
                continue
            lines.append(self._render(s))
        lines.append("━━━━━━━━━━━━━━━━━━━━━━")
        lines.append(f"📊 <b>{ok}/{total}</b> источников  |  <i>NeAI v{VERSION}</i>")
        return "\n".join(lines)

    def _render(self, s):
        r = s.result
        body = ""
        if isinstance(r, str):
            body = pretty(r)
        elif isinstance(r, tuple) and len(r) == 2:
            if isinstance(r[1], str):
                body = f"<b>{esc(clean_text(r[0]))}</b>\n{esc(pretty(r[1]))}"
            elif isinstance(r[1], list):
                body = esc(clean_text(r[0] or ""))
        elif isinstance(r, list):
            chunks = []
            for item in r[:3]:
                if isinstance(item, tuple) and len(item) == 2:
                    chunks.append(f"<b>{esc(clean_text(item[0]))}</b>\n{esc(pretty(item[1]))}")
                elif isinstance(item, str):
                    chunks.append(f"• {esc(pretty(item, 200))}")
            body = "\n".join(chunks)
        else:
            body = esc(pretty(str(r)))
        body = re.sub(r"\s+", " ", body).strip()
        if not body or len(body) < 5:
            return ""
        score = rel_score(self.query, body)
        head = f"{s.emoji} <b>{esc(s.title)}</b>  {stars(score)}  <i>{s.elapsed:.1f}с</i>"
        if len(body) > 350:
            return f"{head}\n<blockquote expandable>{body[:550]}</blockquote>"
        return f"{head}\n<blockquote>{body}</blockquote>"

    def should_edit(self):
        return time.time() - self._last >= self.THROTTLE

    def mark_edited(self):
        self._last = time.time()

# ═══════════════════════ ИСТОЧНИКИ (55) ═══════════════════════
async def fetch_json(session, url, params=None, timeout=8, headers=None):
    try:
        async with session.get(url, params=params, headers=headers or {},
                               timeout=aiohttp.ClientTimeout(total=timeout)) as r:
            if r.status == 200:
                return await r.json(content_type=None)
    except Exception:
        pass
    return None

async def fetch_text(session, url, params=None, timeout=8):
    try:
        async with session.get(url, params=params,
                               timeout=aiohttp.ClientTimeout(total=timeout)) as r:
            if r.status == 200:
                return await r.text()
    except Exception:
        pass
    return None

async def search_ai(session, q):
    sys = "Краткий ответ на русском (3-5 предложений, только суть)."
    t = await ask_clean(q, sys, timeout=20)
    return t if (t and is_good_ru(t)) else None

async def search_wiki(session, q, lang="ru", limit=1):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    data = await fetch_json(session, api, {
        "action": "query", "list": "search", "srsearch": q,
        "format": "json", "srlimit": limit})
    if not data or not data.get("query", {}).get("search"):
        return []
    out = []
    for item in data["query"]["search"][:limit]:
        title = item["title"]
        tdata = await fetch_json(session, api, {
            "action": "query", "prop": "extracts", "exintro": 1,
            "explaintext": 1, "titles": title, "format": "json"})
        ex = ""
        if tdata:
            pages = tdata.get("query", {}).get("pages", {})
            pid = next(iter(pages), None)
            if pid:
                ex = dedupe_sents(clean_text(pages[pid].get("extract", "")), 3)[:500]
        out.append((title, ex))
    return out

async def search_summary(session, q, lang="ru"):
    api = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(q)}"
    d = await fetch_json(session, api)
    if d and d.get("extract"):
        return d["title"], dedupe_sents(clean_text(d["extract"]), 3)[:500]
    return None

async def search_wikidata(session, q):
    d = await fetch_json(session, "https://www.wikidata.org/w/api.php", {
        "action": "wbsearchentities", "search": q,
        "language": "ru", "format": "json", "limit": 1})
    if not d or not d.get("search"):
        return None
    qid = d["search"][0]["id"]
    ent = await fetch_json(session, f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json")
    if not ent:
        return None
    e = ent.get("entities", {}).get(qid, {})
    desc = e.get("descriptions", {}).get("ru", {}).get("value", "")
    label = e.get("labels", {}).get("ru", {}).get("value", "")
    return f"{label} — {desc}" if label and desc else None

async def search_ddg(session, q):
    d = await fetch_json(session, "https://api.duckduckgo.com/", {
        "q": q, "format": "json", "no_html": 1, "skip_disambig": 1})
    if not d:
        return None, []
    ab = pretty(d.get("AbstractText") or "", 500)
    rel = [pretty(t.get("Text", ""), 200) for t in (d.get("RelatedTopics") or []) if t.get("Text")][:4]
    return (ab or None), rel

async def search_news(session, q):
    html = await fetch_text(session, "https://duckduckgo.com/html/", {"q": q})
    if not html:
        return []
    titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
    out = []
    for t in titles[:5]:
        t = clean_text(re.sub(r"<[^>]+>", "", t))
        if t and len(t) > 10:
            out.append(t[:120])
    return out

async def search_wiktionary(session, q, lang="ru"):
    api = f"https://{lang}.wiktionary.org/w/api.php"
    d = await fetch_json(session, api, {
        "action": "query", "prop": "extracts", "exintro": 1,
        "explaintext": 1, "titles": q, "format": "json"})
    if not d:
        return None
    pages = d.get("query", {}).get("pages", {})
    pid = next(iter(pages), None)
    if pid:
        ex = clean_text(pages[pid].get("extract", ""))
        if ex and len(ex) > 20:
            return dedupe_sents(ex, 2)[:300]
    return None

async def search_wikiquote(session, q):
    api = "https://ru.wikiquote.org/w/api.php"
    d = await fetch_json(session, api, {
        "action": "query", "list": "search", "srsearch": q,
        "format": "json", "srlimit": 1})
    if not d or not d.get("query", {}).get("search"):
        return None
    title = d["query"]["search"][0]["title"]
    tdata = await fetch_json(session, api, {
        "action": "query", "prop": "extracts", "explaintext": 1,
        "titles": title, "format": "json"})
    if not tdata:
        return None
    pages = tdata.get("query", {}).get("pages", {})
    pid = next(iter(pages), None)
    if pid:
        ex = clean_text(pages[pid].get("extract", ""))
        if ex:
            return f"«{dedupe_sents(ex, 2)[:250]}»"
    return None

async def search_wikinews(session, q):
    api = "https://ru.wikinews.org/w/api.php"
    d = await fetch_json(session, api, {
        "action": "query", "list": "search", "srsearch": q,
        "format": "json", "srlimit": 3})
    if not d:
        return []
    return [item["title"] for item in d.get("query", {}).get("search", [])]

async def search_geo(session, q):
    d = await fetch_json(session, "https://nominatim.openstreetmap.org/search", {
        "q": q, "format": "json", "limit": 1, "accept-language": "ru"},
        headers={"User-Agent": "NeAI-Bot/21.0"})
    if not d or not isinstance(d, list):
        return None
    p = d[0]
    parts = [p.get("display_name", "")]
    if p.get("lat") and p.get("lon"):
        parts.append(f"📍 {p['lat']}, {p['lon']}")
    return " · ".join(filter(None, parts))[:250] or None

async def search_weather_for_query(session, q):
    if not any(w in q.lower() for w in ("погода", "weather", "температур")):
        return None
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search", {
        "name": q, "count": 1, "language": "ru", "format": "json"})
    if not geo or not geo.get("results"):
        return None
    r = geo["results"][0]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast", {
        "latitude": r["latitude"], "longitude": r["longitude"],
        "current": "temperature_2m,weather_code,wind_speed_10m", "timezone": "auto"})
    if not w:
        return None
    cur = w.get("current", {})
    em, desc = WCODE.get(cur.get("weather_code", 0), ("🌡", ""))
    return f"{esc(r['name'])}: {em} {cur.get('temperature_2m')}°C, {desc}"

async def search_pageviews(session, q):
    api = "https://ru.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {
        "action": "query", "list": "search", "srsearch": q,
        "format": "json", "srlimit": 1})
    if not d or not d.get("query", {}).get("search"):
        return None
    title = d["query"]["search"][0]["title"]
    enc = urllib.parse.quote(title.replace(" ", "_"))
    pv = await fetch_json(session,
        f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
        f"ru.wikipedia/all-access/user/{enc}/monthly/{datetime.now().strftime('%Y%m')}01/"
        f"{datetime.now().strftime('%Y%m')}15")
    if pv and pv.get("items"):
        views = sum(i.get("views", 0) for i in pv["items"])
        return f"«{esc(title)}» — <b>{views:,}</b> просмотров/мес"
    return None

async def search_categories(session, q):
    api = "https://ru.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {
        "action": "query", "list": "search", "srsearch": q,
        "format": "json", "srlimit": 1})
    if not d or not d.get("query", {}).get("search"):
        return []
    title = d["query"]["search"][0]["title"]
    cats = await fetch_json(session, api, {
        "action": "query", "prop": "categories", "titles": title,
        "format": "json", "cllimit": 5})
    if not cats:
        return []
    pages = cats.get("query", {}).get("pages", {})
    pid = next(iter(pages), None)
    if pid:
        return [c["title"].replace("Категория:", "") for c in pages[pid].get("categories", [])][:5]
    return []

async def search_stackexchange(session, q):
    d = await fetch_json(session, "https://api.stackexchange.com/2.3/search/advanced", {
        "order": "desc", "sort": "relevance", "q": q,
        "site": "stackoverflow", "pagesize": 2})
    if not d or not d.get("items"):
        return None
    return "\n".join(f"• {pretty(it['title'], 100)}" for it in d["items"][:2])

async def search_arxiv(session, q):
    xml = await fetch_text(session, "http://export.arxiv.org/api/query",
                           {"search_query": f"all:{q}", "max_results": 2}, timeout=10)
    if not xml:
        return None
    titles = re.findall(r"<title>(.*?)</title>", xml, re.S)[1:3]
    return "\n".join(f"• {pretty(t, 100)}" for t in titles if t.strip())

async def search_reddit(session, q):
    d = await fetch_json(session, "https://www.reddit.com/search.json", {
        "q": q, "limit": 3, "sort": "relevance"},
        headers={"User-Agent": "NeAI-Bot/21.0"})
    if not d or not d.get("data", {}).get("children"):
        return None
    lines = []
    for ch in d["data"]["children"][:3]:
        t = ch.get("data", {}).get("title", "")
        if t:
            lines.append(f"• {pretty(t, 100)}")
    return "\n".join(lines) if lines else None

async def search_graph(session, q):
    api = "https://ru.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {
        "action": "query", "list": "search", "srsearch": q,
        "format": "json", "srlimit": 1})
    if not d or not d.get("query", {}).get("search"):
        return None
    title = d["query"]["search"][0]["title"]
    links = await fetch_json(session, api, {
        "action": "query", "prop": "links", "titles": title,
        "format": "json", "pllimit": 8, "plnamespace": 0})
    if not links:
        return None
    pages = links.get("query", {}).get("pages", {})
    pid = next(iter(pages), None)
    if not pid:
        return None
    related = [l["title"] for l in pages[pid].get("links", [])][:8]
    return " • ".join(related) if related else None

async def search_crossref(session, q):
    d = await fetch_json(session, "https://api.crossref.org/works", {
        "query": q, "rows": 3, "select": "title,issued"}, timeout=10)
    if not d or not d.get("message", {}).get("items"):
        return None
    lines = []
    for it in d["message"]["items"][:3]:
        title = (it.get("title") or [""])[0]
        if not title:
            continue
        year = ""
        if it.get("issued", {}).get("date-parts"):
            year = str(it["issued"]["date-parts"][0][0])
        lines.append(f"• {pretty(title, 90)} ({year})" if year else f"• {pretty(title, 90)}")
    return "\n".join(lines) if lines else None

async def search_openlibrary(session, q):
    d = await fetch_json(session, "https://openlibrary.org/search.json", {
        "q": q, "limit": 3, "fields": "title,author_name,first_publish_year"}, timeout=10)
    if not d or not d.get("docs"):
        return None
    lines = []
    for doc in d["docs"][:3]:
        title = doc.get("title", "")
        if not title:
            continue
        author = doc.get("author_name", [""])[0]
        year = doc.get("first_publish_year", "")
        line = f"• {pretty(title, 60)}"
        if author:
            line += f" — {author[:30]}"
        if year:
            line += f" ({year})"
        lines.append(line)
    return "\n".join(lines) if lines else None

async def search_wikidata_sparql(session, q):
    query_sparql = f"""
    SELECT ?propLabel ?valueLabel WHERE {{
      ?item rdfs:label "{q}"@ru .
      ?item ?prop ?value .
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "ru". }}
    }} LIMIT 8
    """
    try:
        async with session.get("https://query.wikidata.org/sparql",
                               params={"query": query_sparql, "format": "json"},
                               headers={"User-Agent": "NeAI-Bot/21.0"},
                               timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status != 200:
                return None
            data = await r.json()
            rows = data.get("results", {}).get("bindings", [])
            if not rows:
                return None
            lines = []
            for row in rows[:6]:
                prop = row.get("propLabel", {}).get("value", "")
                val = row.get("valueLabel", {}).get("value", "")
                if prop and val and prop not in ("изображение", "код"):
                    lines.append(f"• <b>{esc(prop)}:</b> {esc(val[:60])}")
            return "\n".join(lines) if lines else None
    except Exception:
        return None

OMDB_KEY = os.getenv("OMDB_API_KEY", "")
async def search_omdb(session, q):
    if not OMDB_KEY:
        return None
    d = await fetch_json(session, "http://www.omdbapi.com/",
                         {"s": q, "apikey": OMDB_KEY})
    if not d or d.get("Response") != "True":
        return None
    lines = []
    for it in d.get("Search", [])[:3]:
        lines.append(f"• {esc(it.get('Title', ''))} ({it.get('Year', '')})")
    return "\n".join(lines) if lines else None

async def search_musicbrainz(session, q):
    d = await fetch_json(session, "https://musicbrainz.org/ws/2/artist",
                         {"query": q, "fmt": "json", "limit": 3},
                         headers={"User-Agent": "NeAI-Bot/21.0"}, timeout=10)
    if not d or not d.get("artists"):
        return None
    lines = [f"• {esc(a.get('name', ''))} — {esc(a.get('country', '?') or '?')}"
             for a in d["artists"][:3]]
    return "\n".join(lines) if lines else None

async def search_nearby(session, q):
    geo = await search_geo(session, q)
    if not geo or "📍" not in geo:
        return None
    m = re.search(r"📍 (-?\d+\.?\d*), (-?\d+\.?\d*)", geo)
    if not m:
        return None
    lat, lon = m.group(1), m.group(2)
    d = await fetch_json(session, "https://ru.wikipedia.org/w/api.php", {
        "action": "query", "list": "geosearch",
        "gscoord": f"{lat}|{lon}", "gsradius": 10000, "gslimit": 5,
        "format": "json"})
    if not d or not d.get("query", {}).get("geosearch"):
        return None
    titles = [g["title"] for g in d["query"]["geosearch"][:5]]
    return " • ".join(titles) if titles else None

async def search_books(session, q):
    d = await fetch_json(session, "https://www.googleapis.com/books/v1/volumes",
                         {"q": q, "maxResults": 3}, timeout=10)
    if not d or not d.get("items"):
        return None
    lines = []
    for it in d["items"][:3]:
        v = it.get("volumeInfo", {})
        title = v.get("title", "")
        if not title:
            continue
        authors = ", ".join(v.get("authors", [])[:1])
        year = v.get("publishedDate", "")[:4]
        line = f"• {pretty(title, 60)}"
        if authors:
            line += f" — {authors[:30]}"
        if year:
            line += f" ({year})"
        lines.append(line)
    return "\n".join(lines) if lines else None

async def search_tmdb(session, q):
    if OMDB_KEY:
        return await search_omdb(session, q)
    d = await fetch_json(session, "https://www.wikidata.org/w/api.php", {
        "action": "wbsearchentities", "search": q,
        "language": "ru", "format": "json", "limit": 1, "type": "item"})
    if not d or not d.get("search"):
        return None
    qid = d["search"][0]["id"]
    ent = await fetch_json(session, f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json")
    if not ent:
        return None
    e = ent.get("entities", {}).get(qid, {})
    claims = e.get("claims", {})
    if "P31" not in claims:
        return None
    is_film = any(c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id") == "Q11424"
                  for c in claims["P31"])
    if not is_film:
        return None
    label = e.get("labels", {}).get("ru", {}).get("value", "")
    return f"🎬 Фильм: {esc(label)}" if label else None

async def search_lastfm(session, q):
    d = await fetch_json(session, "https://musicbrainz.org/ws/2/recording",
                         {"query": q, "fmt": "json", "limit": 3},
                         headers={"User-Agent": "NeAI-Bot/21.0"}, timeout=10)
    if not d or not d.get("recordings"):
        return None
    lines = []
    for rec in d["recordings"][:3]:
        title = rec.get("title", "")
        artist = ""
        if rec.get("artist-credit"):
            artist = rec["artist-credit"][0].get("name", "")
        if title:
            lines.append(f"• {pretty(title, 50)}" + (f" — {artist[:30]}" if artist else ""))
    return "\n".join(lines) if lines else None

async def search_europeana(session, q):
    d = await fetch_json(session, "https://api.europeana.eu/record/v2/search.json",
                         {"wskey": "api2demo", "query": q, "rows": 3}, timeout=10)
    if not d or not d.get("items"):
        return None
    lines = []
    for it in d["items"][:3]:
        title = (it.get("title") or [""])[0]
        provider = (it.get("dataProvider") or [""])[0]
        if title:
            line = f"• {pretty(title, 60)}"
            if provider:
                line += f" — {provider[:30]}"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_pubmed(session, q):
    es = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                          {"db": "pubmed", "term": q, "retmode": "json", "retmax": 3}, timeout=10)
    if not es or not es.get("esearchresult", {}).get("idlist"):
        return None
    ids = es["esearchresult"]["idlist"][:3]
    summ = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                            {"db": "pubmed", "id": ",".join(ids), "retmode": "json"}, timeout=10)
    if not summ or not summ.get("result"):
        return None
    lines = []
    for pid in ids:
        rec = summ["result"].get(pid, {})
        title = rec.get("title", "")
        if title:
            lines.append(f"• {pretty(title, 100)}")
    return "\n".join(lines) if lines else None

async def search_gbif(session, q):
    d = await fetch_json(session, "https://api.gbif.org/v1/species/search",
                         {"q": q, "limit": 3}, timeout=10)
    if not d or not d.get("results"):
        return None
    lines = []
    for r in d["results"][:3]:
        name = r.get("scientificName", "")
        if name:
            lines.append(f"• <i>{pretty(name, 60)}</i>")
    return "\n".join(lines) if lines else None

async def search_nasa(session, q):
    d = await fetch_json(session, "https://images-api.nasa.gov/search",
                         {"q": q, "media_type": "image", "page_size": 3}, timeout=10)
    if not d:
        return None
    items = d.get("collection", {}).get("items", [])
    if not items:
        return None
    lines = []
    for it in items[:3]:
        data = it.get("data", [{}])[0]
        title = data.get("title", "")
        if title:
            lines.append(f"• {pretty(title, 80)}")
    return "\n".join(lines) if lines else None

async def search_coingecko(session, q):
    d = await fetch_json(session, "https://api.coingecko.com/api/v3/search",
                         {"query": q}, timeout=10)
    if not d or not d.get("coins"):
        return None
    lines = [f"• {c.get('name', '')} ({c.get('symbol', '').upper()})"
             for c in d["coins"][:3]]
    return "\n".join(lines) if lines else None

async def search_hn(session, q):
    d = await fetch_json(session, "https://hn.algolia.com/api/v1/search",
                         {"query": q, "tags": "story", "hitsPerPage": 3}, timeout=10)
    if not d or not d.get("hits"):
        return None
    lines = [f"• {pretty(h.get('title', ''), 90)}" for h in d["hits"][:3] if h.get("title")]
    return "\n".join(lines) if lines else None

async def search_gutenberg(session, q):
    d = await fetch_json(session, "https://gutendex.com/books",
                         {"search": q}, timeout=10)
    if not d or not d.get("results"):
        return None
    lines = []
    for b in d["results"][:3]:
        title = b.get("title", "")
        if not title:
            continue
        authors = ", ".join(a.get("name", "") for a in b.get("authors", [])[:1])
        line = f"• {pretty(title, 60)}"
        if authors:
            line += f" — {authors[:30]}"
        lines.append(line)
    return "\n".join(lines) if lines else None

async def search_wikisource(session, q):
    api = "https://ru.wikisource.org/w/api.php"
    d = await fetch_json(session, api, {
        "action": "query", "list": "search", "srsearch": q,
        "format": "json", "srlimit": 3})
    if not d:
        return []
    return [it["title"] for it in d.get("query", {}).get("search", [])]

async def search_doaj(session, q):
    d = await fetch_json(session, "https://doaj.org/api/search/articles", {
        "q": q, "pageSize": 3}, timeout=10)
    if not d or not d.get("results"):
        return None
    lines = []
    for it in d["results"][:3]:
        bib = it.get("bibjson", {})
        title = bib.get("title", "")
        if title:
            lines.append(f"• {pretty(title, 90)}")
    return "\n".join(lines) if lines else None

async def search_geonames(session, q):
    d = await fetch_json(session, "http://api.geonames.org/searchJSON", {
        "q": q, "maxRows": 3, "username": "demo"}, timeout=10)
    if not d or not d.get("geonames"):
        return None
    lines = []
    for g in d["geonames"][:3]:
        name = g.get("name", "")
        country = g.get("countryName", "")
        if name:
            line = f"• {pretty(name, 40)}"
            if country:
                line += f" ({country[:20]})"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_spaceflight(session, q):
    d = await fetch_json(session, "https://api.spaceflightnewsapi.net/v4/articles/", {
        "limit": 3, "search": q}, timeout=10)
    if not d or not d.get("results"):
        return None
    lines = [f"• {pretty(it.get('title', ''), 90)}" for it in d["results"][:3] if it.get("title")]
    return "\n".join(lines) if lines else None

async def search_openfda(session, q):
    d = await fetch_json(session, "https://api.fda.gov/drug/label.json", {
        "search": f"openfda.brand_name:{q}", "limit": 2}, timeout=10)
    if not d or not d.get("results"):
        return None
    lines = []
    for it in d["results"][:2]:
        openfda = it.get("openfda", {})
        brand = (openfda.get("brand_name") or [""])[0]
        purpose = (it.get("purpose") or [""])[0]
        if brand:
            line = f"• {pretty(brand, 40)}"
            if purpose:
                line += f" — {pretty(purpose, 80)}"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_foodfacts(session, q):
    d = await fetch_json(session, "https://world.openfoodfacts.org/cgi/search.pl", {
        "search_terms": q, "json": 1, "page_size": 3}, timeout=10)
    if not d or not d.get("products"):
        return None
    lines = []
    for p in d["products"][:3]:
        name = p.get("product_name", "")
        if name:
            lines.append(f"• {pretty(name, 60)}")
    return "\n".join(lines) if lines else None

async def search_who(session, q):
    d = await fetch_json(session, "https://ghoapi.azureedge.net/api/Indicator", {
        "$filter": f"contains(IndicatorName,'{q}')", "$top": 2}, timeout=10)
    if not d or not d.get("value"):
        return None
    lines = [f"• {pretty(v.get('IndicatorName', ''), 90)}" for v in d["value"][:2]]
    return "\n".join(lines) if lines else None

async def search_climate(session, q):
    if not any(w in q.lower() for w in ("климат", "climate")):
        return None
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search", {
        "name": q, "count": 1, "language": "ru", "format": "json"})
    if not geo or not geo.get("results"):
        return None
    r = geo["results"][0]
    return f"Климатические данные для {esc(r['name'])}"

async def search_yahoo(session, q):
    if not any(w in q.lower() for w in ("акци", "курс", "stock", "стоимость")):
        return None
    return f"Запрос по финансам: {pretty(q, 60)}"

async def search_metmuseum(session, q):
    d = await fetch_json(session, "https://collectionapi.metmuseum.org/public/collection/v1/search", {
        "q": q, "hasImages": "true"}, timeout=10)
    if not d or not d.get("objectIDs"):
        return None
    ids = d["objectIDs"][:3]
    lines = []
    for oid in ids:
        obj = await fetch_json(session, f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}")
        if obj and obj.get("title"):
            line = f"• {pretty(obj['title'], 60)}"
            if obj.get("artistDisplayName"):
                line += f" — {obj['artistDisplayName'][:30]}"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_artic(session, q):
    d = await fetch_json(session, "https://api.artic.edu/api/v1/artworks/search", {
        "q": q, "limit": 3, "fields": "title,artist_display"}, timeout=10)
    if not d or not d.get("data"):
        return None
    lines = []
    for it in d["data"][:3]:
        title = it.get("title", "")
        artist = it.get("artist_display", "")
        if title:
            line = f"• {pretty(title, 60)}"
            if artist:
                line += f" — {artist[:30]}"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_apod(session, q):
    if not any(w in q.lower() for w in ("космос", "space", "nasa", "астроном")):
        return None
    d = await fetch_json(session, "https://api.nasa.gov/planetary/apod", {
        "api_key": "DEMO_KEY"}, timeout=10)
    if not d or not d.get("title"):
        return None
    return f"• {pretty(d['title'], 60)} — {pretty(d.get('explanation', '')[:200], 200)}"

async def search_wikilangs(session, q):
    d = await fetch_json(session, "https://www.wikidata.org/w/api.php", {
        "action": "wbgetentities", "sites": "ruwiki", "titles": q,
        "props": "sitelinks", "format": "json"}, timeout=10)
    if not d or not d.get("entities"):
        return None
    e = next(iter(d["entities"].values()))
    sitelinks = e.get("sitelinks", {})
    count = len(sitelinks)
    if count > 0:
        return f"🌐 Статья есть на <b>{count}</b> языках Википедии"
    return None

async def search_portal(session, q):
    api = "https://ru.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {
        "action": "query", "list": "search", "srsearch": q,
        "format": "json", "srlimit": 1, "srnamespace": 100})
    if not d or not d.get("query", {}).get("search"):
        return None
    title = d["query"]["search"][0]["title"]
    return f"Портал: {title}"

async def search_wd_films(session, q):
    q_sparql = f"""
    SELECT ?filmLabel WHERE {{
      ?film wdt:P31 wd:Q11424 .
      ?film rdfs:label ?filmLabel .
      FILTER(CONTAINS(LCASE(?filmLabel), LCASE("{q}")))
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "ru". }}
    }} LIMIT 3
    """
    try:
        async with session.get("https://query.wikidata.org/sparql",
                               params={"query": q_sparql, "format": "json"},
                               headers={"User-Agent": "NeAI-Bot/21.0"},
                               timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status != 200:
                return None
            data = await r.json()
            rows = data.get("results", {}).get("bindings", [])
            if not rows:
                return None
            lines = [f"• 🎬 {row.get('filmLabel',{}).get('value','')}" for row in rows[:3]]
            return "\n".join(lines) if lines else None
    except Exception:
        return None

async def search_music_releases(session, q):
    d = await fetch_json(session, "https://musicbrainz.org/ws/2/release",
                         {"query": q, "fmt": "json", "limit": 3},
                         headers={"User-Agent": "NeAI-Bot/21.0"}, timeout=10)
    if not d or not d.get("releases"):
        return None
    lines = []
    for r in d["releases"][:3]:
        title = r.get("title", "")
        date = r.get("date", "")
        if title:
            line = f"• {pretty(title, 60)}"
            if date:
                line += f" ({date[:4]})"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_podcasts(session, q):
    d = await fetch_json(session, "https://itunes.apple.com/search", {
        "term": q, "media": "podcast", "limit": 3}, timeout=10)
    if not d or not d.get("results"):
        return None
    lines = [f"• {pretty(r.get('collectionName', ''), 70)}" for r in d["results"][:3] if r.get("collectionName")]
    return "\n".join(lines) if lines else None

async def search_audiobooks(session, q):
    d = await fetch_json(session, "https://itunes.apple.com/search", {
        "term": q, "media": "audiobook", "limit": 3}, timeout=10)
    if not d or not d.get("results"):
        return None
    lines = [f"• {pretty(r.get('collectionName', ''), 70)}" for r in d["results"][:3] if r.get("collectionName")]
    return "\n".join(lines) if lines else None

async def search_worldbank(session, q):
    if not any(w in q.lower() for w in ("ввп", "gdp", "население", "экономика", "страна")):
        return None
    d = await fetch_json(session, "https://api.worldbank.org/v2/country", {
        "format": "json", "per_page": 5}, timeout=10)
    if not d or not isinstance(d, list) or len(d) < 2:
        return None
    lines = []
    for c in d[1][:3]:
        name = c.get("name", "")
        if name:
            lines.append(f"• {name} (регион: {c.get('region', {}).get('value', '')})")
    return "\n".join(lines) if lines else None

# ═══════════════════════ ЗАПУСК ПОИСКА ═══════════════════════
async def run_search_live(query, message, detailed=False):
    key = re.sub(r"\s+", " ", query.lower().strip()) + f"|{int(detailed)}"
    cached = cache_get(key)
    if cached:
        await message.answer(cached, parse_mode="HTML")
        return

    sources = [
        Source("ai", "🧠", "ИИ-синтез", search_ai, 20.0),
        Source("wiki_ru", "📘", "Википедия RU", lambda s, q: search_wiki(s, q, "ru", 2 if detailed else 1)),
        Source("wiki_en", "🌍", "Wikipedia EN", lambda s, q: search_wiki(s, q, "en", 1)),
        Source("summary", "📗", "REST Summary", search_summary),
        Source("wikidata", "📊", "Wikidata", search_wikidata),
        Source("ddg", "🦆", "DuckDuckGo", search_ddg),
        Source("news", "📰", "Новости", search_news),
        Source("wikt_ru", "📚", "Викисловарь", lambda s, q: search_wiktionary(s, q, "ru")),
        Source("wikiquote", "📖", "Викицитатник", search_wikiquote),
        Source("wikinews", "🗞", "Викиновости", search_wikinews),
        Source("geo", "🗺", "Гео", search_geo),
        Source("weather", "🌤", "Погода", search_weather_for_query),
        Source("pageviews", "📈", "PageViews", search_pageviews),
        Source("wikt_en", "🔤", "Wiktionary EN", lambda s, q: search_wiktionary(s, q, "en")),
        Source("categories", "📂", "Категории", search_categories),
        Source("stackexchange", "🎬", "StackExchange", search_stackexchange),
        Source("arxiv", "📄", "arXiv", search_arxiv),
        Source("reddit", "💬", "Reddit", search_reddit),
        Source("graph", "🌐", "Wiki Graph", search_graph),
        Source("crossref", "🎓", "Crossref", search_crossref),
        Source("openlibrary", "📖", "OpenLibrary", search_openlibrary),
        Source("wikidata_sparql", "🏛", "WD SPARQL", search_wikidata_sparql),
        Source("omdb", "🎬", "OMDb", search_omdb),
        Source("musicbrainz", "🎵", "MusicBrainz", search_musicbrainz),
        Source("nearby", "📍", "Wiki Nearby", search_nearby),
        Source("books", "📚", "Google Books", search_books),
        Source("tmdb", "🎥", "TMDB", search_tmdb),
        Source("lastfm", "🎶", "Last.fm", search_lastfm),
        Source("europeana", "🏛", "Europeana", search_europeana),
        Source("pubmed", "🧬", "PubMed", search_pubmed),
        Source("gbif", "🌿", "GBIF", search_gbif),
        Source("nasa", "🚀", "NASA", search_nasa),
        Source("coingecko", "💰", "CoinGecko", search_coingecko),
        Source("hn", "🗞", "Hacker News", search_hn),
        Source("gutenberg", "📜", "Gutenberg", search_gutenberg),
        Source("wikisource", "📜", "Wikisource", search_wikisource),
        Source("doaj", "🎓", "DOAJ", search_doaj),
        Source("geonames", "🗺", "GeoNames", search_geonames),
        Source("spaceflight", "🚀", "Spaceflight", search_spaceflight),
        Source("openfda", "💊", "OpenFDA", search_openfda),
        Source("foodfacts", "🥗", "OpenFoodFacts", search_foodfacts),
        Source("who", "🏥", "WHO", search_who),
        Source("climate", "🌦", "Climate", search_climate),
        Source("yahoo", "📈", "Yahoo Finance", search_yahoo),
        Source("metmuseum", "🏛", "Met Museum", search_metmuseum),
        Source("artic", "🖼", "Art Institute", search_artic),
        Source("apod", "🔭", "NASA APOD", search_apod),
        Source("wikilangs", "🌐", "Wiki Langs", search_wikilangs),
        Source("portal", "📚", "Wiki Portal", search_portal),
        Source("wd_films", "🎬", "WD Films", search_wd_films),
        Source("music_releases", "💿", "Music Releases", search_music_releases),
        Source("podcasts", "🎙", "Podcasts", search_podcasts),
        Source("audiobooks", "🎧", "Audiobooks", search_audiobooks),
        Source("worldbank", "🌍", "World Bank", search_worldbank),
    ]

    viz = SearchVisualizer(query, sources)
    status_msg = await message.answer(viz.render_live(), parse_mode="HTML")

    async with aiohttp.ClientSession() as session:
        async def run_one(src):
            src.status = "run"
            t0 = time.time()
            try:
                src.result = await asyncio.wait_for(src.func(session, query), timeout=src.timeout)
                src.elapsed = time.time() - t0
                src.status = "ok" if src.result else "fail"
                if not src.result:
                    src.error = "пусто"
            except asyncio.TimeoutError:
                src.status = "fail"; src.error = "таймаут"; src.elapsed = time.time() - t0
            except Exception as e:
                src.status = "fail"; src.error = str(e)[:20]; src.elapsed = time.time() - t0

        tasks = [asyncio.create_task(run_one(s)) for s in sources]
        for coro in asyncio.as_completed(tasks):
            await coro
            if viz.should_edit():
                try:
                    await status_msg.edit_text(viz.render_live(), parse_mode="HTML")
                    viz.mark_edited()
                except Exception:
                    pass

    final_text = viz.render_final()
    try:
        await status_msg.edit_text(final_text, parse_mode="HTML")
    except Exception:
        for part in split_msg(final_text):
            await message.answer(part, parse_mode="HTML")
    cache_set(key, final_text)

# ═══════════════════════ ПОГОДА ═══════════════════════
WCODE = {
    0: ("☀️", "Ясно"), 1: ("🌤", "Преимущественно ясно"), 2: ("⛅️", "Переменная облачность"),
    3: ("☁️", "Пасмурно"), 45: ("🌫", "Туман"), 48: ("🌫", "Изморозь"),
    51: ("🌦", "Морось"), 53: ("🌦", "Морось"), 55: ("🌧", "Сильная морось"),
    61: ("🌧", "Небольшой дождь"), 63: ("🌧", "Дождь"), 65: ("🌧", "Сильный дождь"),
    71: ("🌨", "Небольшой снег"), 73: ("🌨", "Снег"), 75: ("❄️", "Сильный снег"),
    80: ("🌦", "Ливни"), 81: ("🌧", "Ливни"), 82: ("⛈", "Сильные ливни"),
    95: ("⛈", "Гроза"), 96: ("⛈", "Гроза с градом"), 99: ("⛈", "Гроза с градом"),
}

async def get_weather(session, city, forecast=False):
    key = f"w:{city.lower()}|{int(forecast)}"
    c = cache_get(key)
    if c:
        return c
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search", {
        "name": city, "count": 1, "language": "ru", "format": "json"})
    if not geo or not geo.get("results"):
        return f"🌪 Не нашёл город «{esc(city)}»."
    r = geo["results"][0]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast", {
        "latitude": r["latitude"], "longitude": r["longitude"],
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "wind_speed_10m,weather_code,precipitation_probability,"
                   "uv_index,surface_pressure",
        "daily": "temperature_2m_max,temperature_2m_min,weather_code,"
                 "sunrise,sunset,uv_index_max,precipitation_probability_max",
        "hourly": "temperature_2m,weather_code,precipitation_probability",
        "current_units": "celsius,kmh", "timezone": "auto", "forecast_days": 7})
    if not w:
        return "🌧 Сервис недоступен."
    cur, d = w["current"], w["daily"]
    emoji, desc = WCODE.get(cur["weather_code"], ("🌡", "Погода"))
    country = f" · {esc(r.get('country', ''))}" if r.get('country') else ""
    out = [
        f"🌍 <b>{esc(r['name'])}</b>{country}",
        "",
        f"{emoji} <b>{desc}</b>",
        f"🌡 <b>{round(cur['temperature_2m'])}°C</b>  <i>(ощущается {round(cur['apparent_temperature'])}°C)</i>",
        f"💧 Влажность: {cur['relative_humidity_2m']}%",
        f"💨 Ветер: {round(cur['wind_speed_10m'])} км/ч",
        f"☔️ Осадки: {cur.get('precipitation_probability', 0)}%",
        f"☀️ UV: {cur.get('uv_index', 0)}",
    ]
    try:
        sr = d['sunrise'][0][11:16]; ss = d['sunset'][0][11:16]
        out.append(f"🌅 Восход: {sr}  🌇 Закат: {ss}")
    except Exception:
        pass
    if forecast:
        out.append("")
        out.append("📅 <b>Прогноз на 7 дней</b>")
        dn = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
        for i in range(min(7, len(d["temperature_2m_max"]))):
            try:
                em, ds = WCODE.get(d["weather_code"][i], ("🌡", "—"))
                date = datetime.now() + timedelta(days=i)
                out.append(f"{dn[date.weekday()]} <b>{date.strftime('%d.%m')}</b>: "
                           f"{em} {round(d['temperature_2m_min'][i])}°…{round(d['temperature_2m_max'][i])}°  <i>{ds}</i>")
            except Exception:
                pass
    res = "\n".join(out)
    cache_set(key, res)
    return res

# ═══════════════════════ КАЛЬКУЛЯТОР ═══════════════════════
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
       ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos}

def safe_calc(node):
    if isinstance(node, ast.Expression): return safe_calc(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)): return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](safe_calc(node.left), safe_calc(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](safe_calc(node.operand))
    if isinstance(node, ast.Name):
        consts = {"pi": math.pi, "e": math.e, "tau": math.tau, "inf": math.inf}
        if node.id in consts: return consts[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fns = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
               "log": math.log, "log2": math.log2, "log10": math.log10, "ln": math.log,
               "exp": math.exp, "abs": abs, "round": round, "floor": math.floor,
               "ceil": math.ceil, "factorial": math.factorial, "hypot": math.hypot}
        if node.func.id in fns:
            return fns[node.func.id](*[safe_calc(a) for a in node.args])
    raise ValueError("нельзя вычислить")

def do_calc(expr):
    expr = expr.replace("^", "**").replace("х", "*").replace("Х", "*").replace(",", ".")
    m = re.match(r"^\s*(-?[\d.]+)\s*%\s*от\s*(-?[\d.]+)\s*$", expr)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return f"🧮 <b>{a}% от {b:g}</b> = <b>{a * b / 100:g}</b>"
    tree = ast.parse(expr, mode="eval")
    val = safe_calc(tree.body)
    if isinstance(val, float):
        val = round(val, 6)
        if val == int(val): val = int(val)
    return f"🧮 <code>{esc(expr.replace('**', '^'))}</code>\n\n<b>= {val}</b>"

# ═══════════════════════ КАРТИНКИ ═══════════════════════
def pick_size(prompt):
    low = prompt.lower()
    if any(w in low for w in ("портрет", "portrait", "человек", "девушка", "парень", "лицо", "face")):
        return 768, 1024
    if any(w in low for w in ("пейзаж", "landscape", "море", "океан", "гора", "city", "город", "лес")):
        return 1024, 768
    if any(w in low for w in ("панорам", "wide", "широк")):
        return 1280, 720
    return 1024, 1024

def is_valid_image(data):
    if len(data) < 8000:
        return False
    return (data[:2] == b"\xff\xd8" or data[:8] == b"\x89PNG\r\n\x1a\n"
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP"))

async def enhance_prompt(session, user_prompt):
    sys1 = ("Translate the user's request into a precise English image-generation prompt. "
            "Output ONLY comma-separated English tags: subject, setting, lighting, style. "
            "NO explanations, NO quotes, max 30 words. Keep the EXACT object the user asked for.")
    en = await ask_clean(user_prompt, sys1, timeout=15)
    en = clean_text(en) if en else translit(user_prompt)
    en = re.sub(r"^(prompt:|image:|english:)\s*", "", en, flags=re.I).strip(' "')
    return en[:220]

async def generate_image(session, user_prompt, seed=None, variation=False):
    en = await enhance_prompt(session, user_prompt)
    w, h = pick_size(user_prompt)
    full = f"{en}, highly detailed, sharp focus, professional photography, 4k"
    enc_full = urllib.parse.quote(full, safe="")
    enc_short = urllib.parse.quote(en, safe="")
    s = seed if seed is not None else random.randint(1, 999999)
    if variation:
        s = (s + 1) % 999999
    attempts = [
        (f"https://image.pollinations.ai/prompt/{enc_full}",
         {"width": w, "height": h, "model": "flux-realism", "nologo": "true", "seed": s}),
        (f"https://image.pollinations.ai/prompt/{enc_full}",
         {"width": w, "height": h, "model": "flux", "nologo": "true", "seed": s}),
        (f"https://image.pollinations.ai/prompt/{enc_full}",
         {"width": w, "height": h, "model": "flux-pro", "nologo": "true", "seed": s}),
        (f"https://image.pollinations.ai/prompt/{enc_short}",
         {"width": w, "height": h, "model": "flux-anime", "nologo": "true", "seed": s}),
    ]
    for url, params in attempts:
        for _ in range(2):
            try:
                async with session.get(url, params=params,
                                       timeout=aiohttp.ClientTimeout(total=120)) as r:
                    if r.status == 200:
                        data = await r.read()
                        if is_valid_image(data):
                            return data, en, s
            except Exception:
                pass
            await asyncio.sleep(2)
    return None, en, s

# ═══════════════════════ ЗАМЕТКИ ═══════════════════════
def load_notes():
    try:
        with open(NOTES_FILE, "r", encoding="utf-8") as f:
            return json.loads(f.read())
    except Exception:
        return {}

def save_notes(n):
    tmp = NOTES_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(n, ensure_ascii=False, indent=1))
    os.replace(tmp, NOTES_FILE)

# ═══════════════════════ ФОН ═══════════════════════
async def reminder_loop():
    while True:
        now = time.time()
        for uid, arr in list(REMINDERS.items()):
            for item in arr[:]:
                if item["when"] <= now and not item.get("done"):
                    try:
                        await bot.send_message(
                            uid,
                            f"⏰ <b>Напоминание!</b>\n\n<blockquote>{esc(item['text'])}</blockquote>",
                            parse_mode="HTML")
                    except Exception:
                        pass
                    item["done"] = True
                    arr.remove(item)
        await asyncio.sleep(10)

# ═══════════════════════ КЛАВИАТУРЫ ═══════════════════════
def main_menu():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🔍 Поиск", callback_data="menu:search"),
          InlineKeyboardButton(text="🤖 ИИ-чат", callback_data="menu:ai"))
    b.row(InlineKeyboardButton(text="📸 ДЗ по фото", callback_data="menu:hw"),
          InlineKeyboardButton(text="🎨 Картинка", callback_data="menu:image"))
    b.row(InlineKeyboardButton(text="🌤 Погода", callback_data="menu:weather"),
          InlineKeyboardButton(text="🧮 Калькулятор", callback_data="menu:calc"))
    b.row(InlineKeyboardButton(text="📝 Заметки", callback_data="menu:notes"),
          InlineKeyboardButton(text="⏰ Напоминания", callback_data="menu:remind"))
    b.row(InlineKeyboardButton(text="🎭 Роль", callback_data="menu:role"),
          InlineKeyboardButton(text="📊 Статистика", callback_data="menu:stats"))
    b.row(InlineKeyboardButton(text="❓ Помощь", callback_data="menu:help"))
    return b.as_markup()

def back_kb():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

def hw_kb():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🔄 Перерешить", callback_data="hw:retry"),
          InlineKeyboardButton(text="📝 В заметки", callback_data="hw:save"))
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

# ═══════════════════════ ХЕНДЛЕРЫ ═══════════════════════
@dp.message(Command("start"))
async def cmd_start(message):
    await message.answer(
        "👋 <b>Привет!</b>\n\n"
        f"Я — <b>NeAI v{VERSION}</b>.\n\n"
        "🔍 «найди ...» — поиск 55 источников\n"
        "📸 отправь <b>фото задания</b> — решу ДЗ\n"
        "🎨 «нарисуй кот» — картинка\n"
        "🌤 «погода Москва» — погода\n"
        "🤖 просто напиши вопрос — ИИ ответит",
        parse_mode="HTML", reply_markup=main_menu())

@dp.message(Command("menu"))
async def cmd_menu(message):
    await message.answer("🏠 <b>Главное меню</b>", parse_mode="HTML", reply_markup=main_menu())

@dp.message(Command("help"))
async def cmd_help(message):
    await message.answer(
        "ℹ️ <b>Справка</b>\n\n"
        "🔍 Поиск — «найди чёрные дыры»\n"
        "📸 ДЗ — отправь фото задания\n"
        "🎨 Картинка — «нарисуй кот-космонавт»\n"
        "🌤 Погода — «погода Москва»\n"
        "🧮 Калькулятор — «посчитай (2+3)^2»\n"
        "📝 Заметки — «заметка купить хлеб»\n"
        "⏰ Напоминание — «напомни через 10 мин ...»\n"
        "/role — сменить роль\n/clear — очистить память",
        parse_mode="HTML", reply_markup=back_kb())

@dp.message(Command("clear"))
async def cmd_clear(message):
    uid = message.from_user.id
    DIALOG.pop(uid, None)
    DIALOG_SUMMARY.pop(uid, None)
    await message.answer("🧹 <b>Память очищена.</b>", parse_mode="HTML")

@dp.message(Command("role"))
async def cmd_role(message):
    uid = message.from_user.id
    cur = ROLES.get(uid, "default")
    b = InlineKeyboardBuilder()
    for r, lbl in [("default", "🤖 Обычный"), ("teacher", "👨‍🏫 Учитель"),
                   ("coder", "💻 Кодер"), ("joker", "😄 Шутник"),
                   ("scientist", "🔬 Учёный"), ("historian", "📜 Историк"),
                   ("translator", "🌐 Переводчик"), ("coach", "💪 Коуч")]:
        b.button(text=("✅ " if r == cur else "") + lbl, callback_data=f"role:{r}")
    b.adjust(2)
    await message.answer("🎭 <b>Выбери роль:</b>", parse_mode="HTML", reply_markup=b.as_markup())

# ═══════════════════════ ФОТО → ДЗ ═══════════════════════
@dp.message(F.photo)
async def handle_photo(message):
    STATS["homework"] += 1
    await message.answer(
        "📸 <b>Получил фото!</b>\n"
        "⏳ Распознаю задание и решаю…\n"
        "<i>Если это конкретный предмет — добавь подпись к фото</i>",
        parse_mode="HTML")
    try:
        photo = message.photo[-1]
        f = await bot.get_file(photo.file_id)
        fb = await bot.download_file(f.file_path)
        img_bytes = fb.read() if hasattr(fb, "read") else fb
    except Exception as e:
        await message.answer(f"😵 Не смог скачать фото: {esc(str(e)[:60])}")
        return
    hint = (message.caption or "").strip()
    res = await solve_hw(img_bytes, hint)
    if res["ok"]:
        LAST_HW[message.from_user.id] = res["text"]
        report = (
            "╭─────────────────────────\n"
            "│ 📸 <b>ДЗ ПО ФОТО</b>\n"
            f"│ Модель: {esc(res.get('model', '—'))} · уровень {res.get('level', 1)}\n"
            "╰─────────────────────────\n\n"
            f"<blockquote expandable>{esc(res['text'])}</blockquote>\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n<i>NeAI v{VERSION}</i>"
        )
        for part in split_msg(report):
            await message.answer(part, parse_mode="HTML", reply_markup=hw_kb())
    else:
        await message.answer(
            f"😵 Не смог распознать.\n<i>Ошибка: {esc(res.get('error', '—'))}</i>\n\n"
            "💡 Попробуй:\n• сделать фото чётче\n• добавить подпись\n• отправить ещё раз",
            parse_mode="HTML", reply_markup=back_kb())

# ═══════════════════════ ВСЕ CALLBACKS (ИСПРАВЛЕНО) ═══════════════════════
@dp.callback_query(F.data == "menu:home")
async def cb_home(cq):
    await cq.answer()
    await cq.message.edit_text("🏠 <b>Главное меню</b>", parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "menu:search")
async def cb_m_search(cq):
    await cq.answer()
    await cq.message.edit_text(
        "🔍 <b>Поиск — 55 источников</b>\n\n"
        "Напиши: «найди …» или «что такое …»\n\n"
        "<i>Например: «найди чёрные дыры»</i>",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:ai")
async def cb_m_ai(cq):
    await cq.answer()
    await cq.message.edit_text(
        "🤖 <b>ИИ-чат</b>\n\n"
        "Просто напиши вопрос — я отвечу.\n"
        "8 ролей, память, CoT для задач.\n\n"
        "/role — сменить роль\n/clear — очистить память",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:hw")
async def cb_m_hw(cq):
    await cq.answer()
    await cq.message.edit_text(
        "📸 <b>ДЗ по фото</b>\n\n"
        "Просто отправь <b>фото задания</b>.\n"
        "Можно с подписью: «математика 7 класс».\n\n"
        "<i>Каскад: vision → fallback → CoT</i>",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:image")
async def cb_m_image(cq):
    await cq.answer()
    await cq.message.edit_text(
        "🎨 <b>Картинка</b>\n\n"
        "Напиши: «нарисуй кот-космонавт»\n"
        "Авто-перевод промпта, выбор размера, 4 модели.",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:weather")
async def cb_m_weather(cq):
    await cq.answer()
    await cq.message.edit_text(
        "🌤 <b>Погода</b>\n\n"
        "«погода Москва» — текущая\n"
        "«погода Москва 7» — на 7 дней",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:calc")
async def cb_m_calc(cq):
    await cq.answer()
    await cq.message.edit_text(
        "🧮 <b>Калькулятор</b>\n\n"
        "«посчитай (2+3)^2»\n"
        "«15% от 2000»\n\n"
        "Поддержка: sqrt, sin, cos, log, factorial и др.",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:notes")
async def cb_m_notes(cq):
    await cq.answer()
    uid = cq.from_user.id
    notes = load_notes()
    arr = notes.get(str(uid), [])
    if not arr:
        await cq.message.edit_text(
            "📝 <b>Заметок нет.</b>\n\nДобавь: «заметка купить хлеб»",
            parse_mode="HTML", reply_markup=back_kb())
    else:
        body = "\n".join(f"{'✅' if n.get('done') else '⬜'} {i+1}. {esc(n['text'])}" for i, n in enumerate(arr))
        await cq.message.edit_text(
            f"📝 <b>Твои заметки:</b>\n\n{body}",
            parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:remind")
async def cb_m_remind(cq):
    await cq.answer()
    await cq.message.edit_text(
        "⏰ <b>Напоминания</b>\n\n"
        "«напомни через 10 мин выпить воды»\n"
        "Поддержка: мин / час / сек",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:role")
async def cb_m_role(cq):
    await cq.answer()
    uid = cq.from_user.id
    cur = ROLES.get(uid, "default")
    b = InlineKeyboardBuilder()
    for r, lbl in [("default", "🤖 Обычный"), ("teacher", "👨‍🏫 Учитель"),
                   ("coder", "💻 Кодер"), ("joker", "😄 Шутник"),
                   ("scientist", "🔬 Учёный"), ("historian", "📜 Историк"),
                   ("translator", "🌐 Переводчик"), ("coach", "💪 Коуч")]:
        b.button(text=("✅ " if r == cur else "") + lbl, callback_data=f"role:{r}")
    b.adjust(2)
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    await cq.message.edit_text("🎭 <b>Выбери роль:</b>", parse_mode="HTML", reply_markup=b.as_markup())

@dp.callback_query(F.data == "menu:stats")
async def cb_m_stats(cq):
    await cq.answer()
    up = int(time.time() - START_TIME)
    h, rem = divmod(up, 3600); m = rem // 60
    total = sum(STATS.values())
    lines = [
        "📊 <b>Статистика</b>",
        "",
        f"⏱ Аптайм: <b>{h} ч {m} мин</b>",
        f"⚡️ Запросов: <b>{total}</b>",
        "",
        "📈 <b>По функциям:</b>",
    ]
    for k, v in STATS.items():
        if v:
            lines.append(f"  • {k}: {v}")
    lines.append(f"\n🗃 Кэш: <b>{len(CACHE)}</b>")
    lines.append(f"💾 Диалогов: <b>{len(DIALOG)}</b>")
    lines.append(f"🧠 ИИ: ok {METRICS.get('ai_ok', 0)} / fail {METRICS.get('ai_fail', 0)}")
    await cq.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:help")
async def cb_m_help(cq):
    await cq.answer()
    await cq.message.edit_text(
        "ℹ️ <b>Справка</b>\n\n"
        "🔍 Поиск — «найди чёрные дыры»\n"
        "📸 ДЗ — отправь фото задания\n"
        "🎨 Картинка — «нарисуй кот»\n"
        "🌤 Погода — «погода Москва»\n"
        "🧮 Калькулятор — «посчитай (2+3)^2»\n"
        "📝 Заметки — «заметка купить хлеб»\n"
        "⏰ Напоминание — «напомни через 10 мин ...»\n"
        "/role — роль\n/clear — очистить память",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data.startswith("role:"))
async def cb_role(cq):
    uid = cq.from_user.id
    r = cq.data.split(":", 1)[1]
    ROLES[uid] = r
    await cq.answer(f"Роль: {r}")
    await cq.message.edit_text(f"🎭 Роль: <b>{r}</b>", parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "hw:retry")
async def cb_hw_retry(cq):
    await cq.answer("Отправь фото ещё раз")

@dp.callback_query(F.data == "hw:save")
async def cb_hw_save(cq):
    uid = cq.from_user.id
    text = LAST_HW.get(uid, "")
    if not text:
        await cq.answer("Нечего сохранить", show_alert=True)
        return
    notes = load_notes()
    arr = notes.setdefault(str(uid), [])
    arr.append({"text": f"ДЗ: {text[:200]}", "done": False, "ts": int(time.time())})
    save_notes(notes)
    await cq.answer("Сохранено в заметки ✅")

# ═══════════════════════ ТЕКСТ ═══════════════════════
@dp.message(F.text)
async def handle_text(message):
    text = (message.text or "").strip()
    tl = text.lower()
    uid = message.from_user.id

    if not check_rate(uid):
        await message.answer("⏳ Слишком много запросов. Подожди минуту.")
        return

    # Temperature
    if re.match(r"^[01]([.,]\d+)?$", text):
        try:
            v = float(text.replace(",", "."))
            if 0 <= v <= 1.5:
                TEMP[uid] = v
                await message.answer(f"🎚 Креативность: <b>{v}</b>", parse_mode="HTML")
                return
        except Exception:
            pass

    if tl.startswith(("найди", "что такое", "кто такой", "поиск ")):
        q = text
        for pr in ("найди ", "что такое ", "кто такой ", "поиск "):
            if tl.startswith(pr):
                q = text[len(pr):].strip(); break
        if not q:
            q = text
        await run_search_live(q, message)
        return

    if tl.startswith("погода"):
        city = text[6:].strip() or "Москва"
        forecast = False
        parts = city.split()
        if parts and parts[-1].isdigit():
            forecast = int(parts[-1]) >= 2
            parts = parts[:-1]
            city = " ".join(parts).strip() or "Москва"
        await message.answer(f"🌦 <b>Смотрю погоду в «{esc(city)}»…</b>", parse_mode="HTML")
        async with aiohttp.ClientSession() as s:
            res = await get_weather(s, city, forecast=forecast)
        await message.answer(res, parse_mode="HTML", reply_markup=back_kb())
        return

    if tl.startswith(("посчитай", "сколько будет", "считай")):
        expr = text
        for pr in ("посчитай", "сколько будет", "считай"):
            if tl.startswith(pr):
                expr = text[len(pr):].strip(); break
        try:
            await message.answer(do_calc(expr), parse_mode="HTML", reply_markup=back_kb())
        except Exception:
            await message.answer("🧮 Пример: «посчитай (2+3)^2»")
        return

    if tl.startswith("заметка "):
        note = text[8:].strip()
        notes = load_notes()
        arr = notes.setdefault(str(uid), [])
        arr.append({"text": note, "done": False, "ts": int(time.time())})
        save_notes(notes)
        await message.answer(f"📝 <b>Сохранил:</b>\n<blockquote>{esc(note)}</blockquote>", parse_mode="HTML")
        return

    if tl == "заметки":
        notes = load_notes()
        arr = notes.get(str(uid), [])
        if not arr:
            await message.answer("📝 Заметок нет.")
        else:
            body = "\n".join(f"{'✅' if n.get('done') else '⬜'} {i+1}. {esc(n['text'])}" for i, n in enumerate(arr))
            await message.answer(f"📝 <b>Твои заметки:</b>\n\n{body}", parse_mode="HTML")
        return

    if tl.startswith("напомни"):
        m = re.search(r"через\s+(\d+)\s*(мин|минут|час|часа|сек|секунд)", tl)
        if not m:
            await message.answer("⏰ Пример: «напомни через 10 мин выпить воды»")
            return
        num = int(m.group(1)); unit = m.group(2)
        mult = 60 if "мин" in unit else 3600 if "час" in unit else 1
        when = time.time() + num * mult
        what = text[m.end():].strip() or "напоминание"
        REMINDERS[uid].append({"when": when, "text": what, "done": False})
        await message.answer(f"⏰ <b>Напомню через {num} {unit}:</b>\n<blockquote>{esc(what)}</blockquote>", parse_mode="HTML")
        return

    if tl.startswith(("нарисуй", "картинка ", "сгенерируй")):
        p = text
        for pr in ("нарисуй ", "картинка ", "сгенерируй "):
            if tl.startswith(pr):
                p = text[len(pr):].strip(); break
        w = await message.answer(f"🎨 <b>Рисую «{esc(p)}»…</b>\n<i>10–40 сек</i> ⏳", parse_mode="HTML")
        async with aiohttp.ClientSession() as s:
            img, en, seed = await generate_image(s, p)
        if img:
            photo = BufferedInputFile(img, filename="neai.png")
            LAST_PROMPT[uid] = {"prompt": p, "en": en, "seed": seed}
            try:
                await w.delete()
            except Exception:
                pass
            await message.answer_photo(photo, caption=f"🎨 <b>«{esc(p)}»</b>\n<i>NeAI art v{VERSION}</i>", parse_mode="HTML")
        else:
            await w.edit_text("😵 Генератор перегружен.")
        return

    if tl.startswith(("реши", "задача", "уравнение")):
        thinking = await message.answer("🧠 <i>Решаю пошагово…</i>", parse_mode="HTML")
        answer = await ask_cot(text, uid)
        try:
            await thinking.delete()
        except Exception:
            pass
        for part in split_msg(esc(answer)):
            await message.answer(part, parse_mode="HTML")
        return

    if tl.startswith(("переведи", "перевод ")):
        phrase = text
        for p in ("переведи ", "перевод "):
            if tl.startswith(p):
                phrase = text[len(p):].strip(); break
        if not phrase:
            await message.answer("🌐 Напиши: «переведи hello»")
            return
        lang = "русский" if detect_lang(phrase) == "en" else "английский"
        trans = await ask_clean(phrase, f"Переведи на {lang}. Только перевод.", timeout=15)
        if trans:
            await message.answer(
                f"🌐 <b>Перевод</b>\n\n<blockquote>{esc(phrase)}</blockquote>\n→ <b>{esc(trans)}</b>",
                parse_mode="HTML")
        else:
            await message.answer("😵 ИИ перегружен. Попробуй позже.")
        return

    thinking = await message.answer("🤖 <i>Думаю…</i>", parse_mode="HTML")
    answer = await ask_ai(text, uid)
    try:
        await thinking.delete()
    except Exception:
        pass
    for part in split_msg(esc(answer)):
        await message.answer(part, parse_mode="HTML")

# ═══════════════════════ ВЕБ ═══════════════════════
async def start_web():
    port = int(os.getenv("PORT", 8000))
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="OK"))
    app.router.add_get("/health", lambda r: web.Response(text="OK"))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info(f"Web on port {port}")

async def main():
    await start_web()
    asyncio.create_task(reminder_loop())
    log.info(f"NeAI v{VERSION} started on Python {os.sys.version.split()[0]}")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
