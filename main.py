# -*- coding: utf-8 -*-
"""
NeAI v18.0 ULTRA — итоговый код
35 источников поиска · ИИ-ассистент · 8 ролей · CoT · ДЗ по фото · OCR-перевод
Живая визуализация · Премиум-оформление
"""
import os, re, ast, math, json, asyncio, operator, aiohttp, random, time
import logging, urllib.parse, base64, statistics, io
from datetime import datetime, timedelta
from collections import OrderedDict, defaultdict
from dataclasses import dataclass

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
    raise SystemExit("ОШИБКА: Не найден BOT_TOKEN!")

VERSION = "18.0 ULTRA"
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

# ═══════════════════════ СОСТОЯНИЕ ═══════════════════════
STATS: dict[str, int] = defaultdict(int)
for _k in ("ai", "search", "weather", "calc", "currency", "image", "fact",
           "notes", "homework", "translate", "quiz", "remind", "quote",
           "ocr", "export", "geo", "wiki", "dict", "compare", "digest"):
    STATS[_k] = 0

CACHE: OrderedDict = OrderedDict()
DIALOG: dict[int, list[tuple[str, str]]] = {}
DIALOG_SUMMARY: dict[int, str] = {}
ROLES: dict[int, str] = {}
TEMP: dict[int, float] = {}
LAST_PROMPT: dict[int, dict] = {}
QUIZ: dict[str, dict] = {}
QUIZ_SCORES: dict[int, dict] = defaultdict(lambda: {"ok": 0, "total": 0})
REMINDERS: dict[int, list[dict]] = defaultdict(list)
RATE_LIMIT: dict[int, list[float]] = defaultdict(list)
CIRCUIT: dict[str, float] = {}
METRICS: dict[str, int] = defaultdict(int)
NOTES_FILE = "notes.json"
_notes_lock = asyncio.Lock()

# ═══════════════════════ ОФФЛАЙН-БАЗА ═══════════════════════
OFFLINE_QA = {
    "сколько людей на земле": "🌍 Население Земли — <b>~8,1 млрд</b> (2024). Прирост ~75 млн/год.",
    "население земли": "🌍 <b>~8,1 млрд</b> (2024).",
    "сколько планет в солнечной системе": "🪐 <b>8 планет</b>: Меркурий, Венера, Земля, Марс, Юпитер, Сатурн, Уран, Нептун.",
    "кто изобрёл телефон": "📞 <b>Александр Белл</b> (1876).",
    "столица россии": "🏙 <b>Москва</b>.",
    "столица франции": "🏙 <b>Париж</b>.",
    "самая высокая гора": "🏔 <b>Эверест</b> — 8848,86 м.",
    "скорость света": "⚡ <b>299 792 458 м/с</b>.",
    "сколько дней в году": "📅 <b>365</b> (366 в високосный).",
    "что такое фотосинтез": "🌿 Растения превращают свет + воду + CO₂ в глюкозу и кислород.",
    "что такое ии": "🤖 Искусственный интеллект — способность машин решать задачи, требующие мышления.",
}

# ═══════════════════════ УТИЛИТЫ ═══════════════════════
def esc(t: str) -> str:
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def clean_text(t: str) -> str:
    t = re.sub(r"https?://\S+", "", t or "")
    t = re.sub(r"\[\d+\]|\[\w+\]", "", t)
    return re.sub(r"[ \t]+", " ", t).strip()

def _is_css_or_html(t: str) -> bool:
    if not t or len(t) < 20:
        return False
    low = t.lower()
    hard = ("var(--", "oklch(", ":root", "</div", "</span", "</script",
            "display:", "@media", "px;", "rem;", "font-family:", "background:")
    return sum(1 for m in hard if m in low) >= 2 or ("function(" in low and "const " in low)

def is_good_ru(t: str) -> bool:
    if not t or _is_css_or_html(t) or len(t) < 25:
        return False
    return sum(1 for c in t if "а" <= c.lower() <= "я") >= 5

def dedupe_sents(text: str, n: int = 4) -> str:
    seen, out = set(), []
    for s in re.split(r"(?<=[.!?])\s+", text or ""):
        k = re.sub(r"\W+", "", s.lower())[:60]
        if not k or k in seen:
            continue
        seen.add(k); out.append(s.strip())
        if len(out) >= n:
            break
    return " ".join(out)

def split_msg(t: str, limit: int = 3800) -> list[str]:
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

def fmt_progress(d: int, t: int, w: int = 14) -> str:
    if not t:
        return "▱" * w + " 0%"
    pct = int(d * 100 / t)
    f = int(d * w / t)
    return "▰" * f + "▱" * (w - f) + f" {pct}%"

def rel_score(q: str, text: str) -> int:
    qw = set(re.findall(r"\w+", q.lower()))
    tw = set(re.findall(r"\w+", text.lower()))
    if not qw:
        return 0
    return min(5, int(len(qw & tw) / len(qw) * 5))

def stars(n: int) -> str:
    n = max(0, min(5, n))
    return "★" * n + "☆" * (5 - n)

def detect_lang(t: str) -> str:
    cyr = sum(1 for c in t if "а" <= c.lower() <= "я")
    lat = sum(1 for c in t if "a" <= c.lower() <= "z")
    return "ru" if cyr >= lat else "en"

def translit(t: str) -> str:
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

def cache_get(k: str):
    it = CACHE.get(k)
    if not it:
        return None
    ts, v = it
    if time.time() - ts > CACHE_TTL:
        CACHE.pop(k, None); return None
    CACHE.move_to_end(k); return v

def cache_set(k: str, v):
    CACHE[k] = (time.time(), v)
    CACHE.move_to_end(k)
    while len(CACHE) > CACHE_MAX:
        CACHE.popitem(last=False)

def prune_memory():
    now = time.time()
    for d in (DIALOG, DIALOG_SUMMARY, ROLES, TEMP, LAST_PROMPT, QUIZ_SCORES):
        while len(d) > MAX_USERS:
            d.pop(next(iter(d)))
    for uid in list(RATE_LIMIT.keys()):
        lst = RATE_LIMIT[uid]
        lst[:] = [ts for ts in lst if now - ts < RATE_WINDOW]
        if not lst:
            RATE_LIMIT.pop(uid, None)

def check_rate(uid: int) -> bool:
    now = time.time()
    lst = RATE_LIMIT[uid]
    lst[:] = [ts for ts in lst if now - ts < RATE_WINDOW]
    if len(lst) >= RATE_CALLS:
        return False
    lst.append(now); return True

# ═══════════════════════ AI-АССИСТЕНТ ═══════════════════════
AI_URL = "https://text.pollinations.ai/"
AI_MODELS = ["openai", "mistral", "llama", "deepseek", "qwen", "searchgpt"]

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

def _model_blocked(model: str) -> bool:
    return CIRCUIT.get(model, 0) > time.time()

async def ask_raw(prompt: str, model: str, system: str | None = None,
                  timeout: int = 20, temp: float = 0.7) -> str:
    q = prompt if not system else f"{system}\n\n{prompt}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(AI_URL, params={
                "q": q[:5500], "model": model,
                "seed": random.randint(1, 999999), "temperature": temp,
            }, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
                if resp.status == 200:
                    text = (await resp.text()).strip()
                    if text and len(text) > 5 and not _is_css_or_html(text):
                        return clean_text(text)
    except Exception as e:
        log.debug(f"ask_raw {model}: {e}")
    return ""

async def ask_clean(prompt: str, system: str | None = None,
                    timeout: int = 20, temp: float = 0.7) -> str:
    for model in AI_MODELS:
        if _model_blocked(model):
            continue
        text = await ask_raw(prompt, model, system, timeout, temp)
        if text and not _is_css_or_html(text):
            CIRCUIT[model] = 0
            METRICS["ai_ok"] += 1
            return text
        CIRCUIT[model] = time.time() + 30
    METRICS["ai_fail"] += 1
    return ""

def auto_temp(intent: str, uid: int) -> float:
    if uid in TEMP:
        return TEMP[uid]
    return {"cot": 0.3, "calc": 0.1, "translate": 0.2}.get(intent, 0.7)

async def summarize_memory(uid: int):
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

def offline_answer(q: str) -> str | None:
    ql = q.lower().strip()
    for k, v in OFFLINE_QA.items():
        if k in ql or ql in k:
            return v
    return None

async def ask_ai(prompt: str, uid: int, intent: str = "chat") -> str:
    role = ROLES.get(uid, "default")
    temp = auto_temp(intent, uid)
    mem = DIALOG.setdefault(uid, [])
    mem.append(("user", prompt))
    if len(mem) > DIALOG_MAX + 10:
        mem[:] = mem[-DIALOG_MAX:]
    await summarize_memory(uid)

    summary = DIALOG_SUMMARY.get(uid, "")
    ctx = "\n".join(f"{'Пользователь' if r == 'user' else 'NeAI'}: {t}" for r, t in mem[-12:])
    prefix = f"Контекст: {summary}\n\n" if summary else ""
    sys = ROLE_PROMPTS.get(role, ROLE_PROMPTS["default"]) + "\n\n" + prefix + "Диалог:\n" + ctx
    text = await ask_clean(sys, timeout=25, temp=temp)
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
    return "😔 Все ИИ и источники недоступны. Повтори чуть позже."

async def ask_cot(prompt: str, uid: int) -> str:
    sys = "Реши задачу пошагово: 1) что дано 2) ход мыслей 3) ответ 4) проверь себя. На русском."
    steps = await ask_clean(prompt, sys, timeout=25, temp=0.3)
    if not steps:
        return await ask_ai(prompt, uid)
    check_sys = "Проверь решение на ошибки. Если всё верно — напиши '✓'. Иначе исправь."
    check = await ask_clean(f"Задача: {prompt}\n\nРешение:\n{steps}",
                            check_sys, timeout=15, temp=0.2)
    mem = DIALOG.setdefault(uid, [])
    mem.append(("user", prompt)); mem.append(("ai", steps[:500]))
    if check and "✓" not in check and len(check) > 10:
        return f"{steps}\n\n🔍 <b>Проверка:</b>\n{check}"
    return steps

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

    def line(self) -> str:
        if self.status == "wait":
            return f"⚪ {self.emoji} {self.title:<22} ожидание"
        if self.status == "run":
            return f"🟡 {self.emoji} {self.title:<22} ищу…"
        if self.status == "ok":
            return f"🟢 {self.emoji} {self.title:<22} ✓ {self.elapsed:.1f}с"
        return f"🔴 {self.emoji} {self.title:<22} ✗ {self.error[:18] or 'fail'}"

# ═══════════════════════ ВИЗУАЛИЗАТОР ═══════════════════════
class SearchVisualizer:
    THROTTLE = 1.2

    def __init__(self, query: str, sources: list[Source]):
        self.query = query
        self.sources = sources
        self.started = time.time()
        self._last_edit = 0.0

    def render_live(self) -> str:
        done = sum(1 for s in self.sources if s.status in ("ok", "fail"))
        total = len(self.sources)
        elapsed = time.time() - self.started
        lines = [
            "╭─────────────────────────",
            f"│ 🔍 <b>Поиск:</b> <i>{esc(self.query)}</i>",
            f"│ ⏱ {elapsed:.1f}с · {done}/{total}",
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

    def render_final(self) -> str:
        ok = sum(1 for s in self.sources if s.status == "ok")
        total = len(self.sources)
        elapsed = time.time() - self.started
        lines = [
            "╭─────────────────────────",
            "│ ✅ <b>ПОИСК ЗАВЕРШЁН</b>",
            f"│ 🔍 <i>{esc(self.query)}</i>",
            f"│ ⏱ {elapsed:.1f}с · {ok}/{total}",
            "╰─────────────────────────",
            "",
        ]
        score = 0
        for s in self.sources:
            if s.status == "ok" and s.result:
                score = max(score, rel_score(self.query, str(s.result)[:300]))
        lines.append(f"📊 <b>Релевантность:</b> {stars(score)}")
        lines.append("")

        groups = [
            ("🧠 ИИ-синтез", ["ai"]),
            ("📚 Энциклопедии", ["wiki_ru", "wiki_en", "summary", "categories", "graph"]),
            ("📖 Словари и цитаты", ["wikt_ru", "wikt_en", "wikiquote"]),
            ("📊 Данные", ["wikidata", "wikidata_sparql", "pageviews"]),
            ("🌐 Веб и новости", ["ddg", "news", "wikinews", "hn"]),
            ("🎓 Наука и книги", ["arxiv", "crossref", "openlibrary", "pubmed", "books", "gutenberg"]),
            ("🎬 Кино и музыка", ["omdb", "musicbrainz", "tmdb", "lastfm"]),
            ("🗺 Места и погода", ["geo", "weather", "nearby", "gbif", "nasa"]),
            ("💰 Финансы", ["coingecko"]),
            ("🏛 Культура", ["europeana"]),
            ("👨‍💻 Сообщество", ["stackexchange", "reddit"]),
        ]

        rendered = set()
        for group_title, keys in groups:
            block = []
            for s in self.sources:
                if s.key not in keys or s.status != "ok" or not s.result:
                    continue
                rendered.add(s.key)
                block.append(self._render_source(s))
            if block:
                lines.append(f"<b>{group_title}</b>")
                lines.extend(block)
                lines.append("")

        for s in self.sources:
            if s.key in rendered or s.status != "ok" or not s.result:
                continue
            lines.append(self._render_source(s))

        lines.append("━━━━━━━━━━━━━━━━━━━━━━")
        lines.append(f"📊 <b>{ok}/{total}</b> источников  |  <i>NeAI v{VERSION}</i>")
        return "\n".join(lines)

    def _render_source(self, s: Source) -> str:
        r = s.result
        body = ""
        if isinstance(r, str):
            body = r
        elif isinstance(r, tuple) and len(r) == 2:
            if isinstance(r[1], str):
                body = f"<b>{esc(r[0])}</b>\n{esc(r[1])}"
            elif isinstance(r[1], list):
                body = esc(r[0] or "")
        elif isinstance(r, list):
            chunks = []
            for item in r[:3]:
                if isinstance(item, tuple) and len(item) == 2:
                    chunks.append(f"<b>{esc(item[0])}</b>\n{esc(item[1])}")
                elif isinstance(item, str):
                    chunks.append(f"• {esc(item)}")
            body = "\n".join(chunks)
        else:
            body = str(r)
        if not body:
            return ""
        score = rel_score(self.query, body)
        head = f"{s.emoji} <b>{esc(s.title)}</b>  {stars(score)}  <i>{s.elapsed:.1f}с</i>"
        if len(body) > 350:
            return f"{head}\n<blockquote expandable>{body[:600]}</blockquote>"
        return f"{head}\n<blockquote>{body}</blockquote>"

    def should_edit(self) -> bool:
        return time.time() - self._last_edit >= self.THROTTLE

    def mark_edited(self):
        self._last_edit = time.time()

# ═══════════════════════ ИСТОЧНИКИ (35) ═══════════════════════
async def fetch_json(session, url, params=None, timeout=8, headers=None):
    try:
        async with session.get(url, params=params, headers=headers or {},
                               timeout=aiohttp.ClientTimeout(total=timeout)) as r:
            if r.status == 200:
                return await r.json(content_type=None)
    except Exception:
        pass
    return None

# 1. ИИ
async def search_ai(session, q):
    sys = "Краткий ответ на русском (3-5 предложений, только суть)."
    t = await ask_clean(q, sys, timeout=15)
    return t if (t and is_good_ru(t)) else None

# 2-3. Википедия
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

# 4. Summary
async def search_summary(session, q, lang="ru"):
    api = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(q)}"
    d = await fetch_json(session, api)
    if d and d.get("extract"):
        return d["title"], dedupe_sents(clean_text(d["extract"]), 3)[:500]
    return None

# 5. Wikidata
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

# 6. DDG
async def search_ddg(session, q):
    d = await fetch_json(session, "https://api.duckduckgo.com/", {
        "q": q, "format": "json", "no_html": 1, "skip_disambig": 1})
    if not d:
        return None, []
    ab = dedupe_sents(clean_text(d.get("AbstractText") or ""), 2)
    rel = [clean_text(t.get("Text", "")) for t in (d.get("RelatedTopics") or []) if t.get("Text")][:4]
    return (ab or None), rel

# 7. News
async def search_news(session, q):
    try:
        async with session.get("https://duckduckgo.com/html/", params={"q": q},
                               timeout=aiohttp.ClientTimeout(total=8)) as r:
            if r.status != 200:
                return []
            html = await r.text()
            titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
            return [clean_text(re.sub(r"<[^>]+>", "", t)) for t in titles[:5]
                    if len(clean_text(re.sub(r"<[^>]+>", "", t))) > 10]
    except Exception:
        return []

# 8-9. Wiktionary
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

# 10. Wikiquote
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

# 11. Wikinews
async def search_wikinews(session, q):
    api = "https://ru.wikinews.org/w/api.php"
    d = await fetch_json(session, api, {
        "action": "query", "list": "search", "srsearch": q,
        "format": "json", "srlimit": 3})
    if not d:
        return []
    return [item["title"] for item in d.get("query", {}).get("search", [])]

# 12. Geo
async def search_geo(session, q):
    d = await fetch_json(session, "https://nominatim.openstreetmap.org/search", {
        "q": q, "format": "json", "limit": 1, "accept-language": "ru"})
    if not d or not isinstance(d, list):
        return None
    p = d[0]
    parts = [p.get("display_name", "")]
    if p.get("lat") and p.get("lon"):
        parts.append(f"📍 {p['lat']}, {p['lon']}")
    return " · ".join(filter(None, parts))[:250] or None

# 13. Weather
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

# 14. PageViews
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

# 15. Categories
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

# 16. StackExchange
async def search_stackexchange(session, q):
    d = await fetch_json(session, "https://api.stackexchange.com/2.3/search/advanced", {
        "order": "desc", "sort": "relevance", "q": q,
        "site": "stackoverflow", "pagesize": 2})
    if not d or not d.get("items"):
        return None
    return "\n".join(f"• {esc(it['title'])}" for it in d["items"][:2])

# 17. arXiv
async def search_arxiv(session, q):
    try:
        async with session.get("http://export.arxiv.org/api/query",
                               params={"search_query": f"all:{q}", "max_results": 2},
                               timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status != 200:
                return None
            xml = await r.text()
            titles = re.findall(r"<title>(.*?)</title>", xml, re.S)[1:3]
            return "\n".join(f"• {esc(clean_text(t))}" for t in titles if t.strip())
    except Exception:
        return None

# 18. Reddit
async def search_reddit(session, q):
    d = await fetch_json(session, "https://www.reddit.com/search.json", {
        "q": q, "limit": 3, "sort": "relevance"}, timeout=8)
    if not d or not d.get("data", {}).get("children"):
        return None
    lines = []
    for ch in d["data"]["children"][:3]:
        t = ch.get("data", {}).get("title", "")
        if t:
            lines.append(f"• {esc(t[:80])}")
    return "\n".join(lines) if lines else None

# 19. Graph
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
    return " • ".join(esc(r) for r in related) if related else None

# 20. Crossref
async def search_crossref(session, q):
    d = await fetch_json(session, "https://api.crossref.org/works", {
        "query": q, "rows": 3, "select": "title,author,issued,DOI"}, timeout=10)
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
        lines.append(f"• {esc(title[:80])} ({year})" if year else f"• {esc(title[:80])}")
    return "\n".join(lines) if lines else None

# 21. OpenLibrary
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
        line = f"• {esc(title[:60])}"
        if author:
            line += f" — {esc(author[:30])}"
        if year:
            line += f" ({year})"
        lines.append(line)
    return "\n".join(lines) if lines else None

# 22. Wikidata SPARQL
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
                               headers={"User-Agent": "NeAI-Bot/18.0"},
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

# 23. OMDb (опционально)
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

# 24. MusicBrainz
async def search_musicbrainz(session, q):
    d = await fetch_json(session, "https://musicbrainz.org/ws/2/artist",
                         {"query": q, "fmt": "json", "limit": 3},
                         headers={"User-Agent": "NeAI-Bot/18.0"}, timeout=10)
    if not d or not d.get("artists"):
        return None
    lines = [f"• {esc(a.get('name', ''))} — {esc(a.get('country', '?') or '?')}"
             for a in d["artists"][:3]]
    return "\n".join(lines) if lines else None

# 25. Wikipedia Nearby
async def search_nearby(session, q):
    # Используем гео-координаты из Nominatim, если есть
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
    return " • ".join(esc(t) for t in titles) if titles else None

# ═══════════════════════ НОВЫЕ 10 ИСТОЧНИКОВ v18 ═══════════════════════

# 26. Google Books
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
        line = f"• {esc(title[:60])}"
        if authors:
            line += f" — {esc(authors[:30])}"
        if year:
            line += f" ({year})"
        lines.append(line)
    return "\n".join(lines) if lines else None

# 27. TMDB (через Wikidata) — упрощённо
async def search_tmdb(session, q):
    # Используем OMDb как прокси, если ключ есть
    if OMDB_KEY:
        return await search_omdb(session, q)
    # Иначе пробуем через Wikidata
    d = await fetch_json(session, "https://www.wikidata.org/w/api.php", {
        "action": "wbsearchentities", "search": q,
        "language": "ru", "format": "json", "limit": 1,
        "type": "item"})
    if not d or not d.get("search"):
        return None
    qid = d["search"][0]["id"]
    # Проверяем, есть ли свойство фильм (P31 = Q11424)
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

# 28. Last.fm — через MusicBrainz (без ключа)
async def search_lastfm(session, q):
    d = await fetch_json(session, "https://musicbrainz.org/ws/2/recording",
                         {"query": q, "fmt": "json", "limit": 3},
                         headers={"User-Agent": "NeAI-Bot/18.0"}, timeout=10)
    if not d or not d.get("recordings"):
        return None
    lines = []
    for rec in d["recordings"][:3]:
        title = rec.get("title", "")
        artist = ""
        if rec.get("artist-credit"):
            artist = rec["artist-credit"][0].get("name", "")
        if title:
            lines.append(f"• {esc(title[:50])}" + (f" — {esc(artist[:30])}" if artist else ""))
    return "\n".join(lines) if lines else None

# 29. Europeana (музеи)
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
            line = f"• {esc(title[:60])}"
            if provider:
                line += f" — {esc(provider[:30])}"
            lines.append(line)
    return "\n".join(lines) if lines else None

# 30. PubMed (медицина)
async def search_pubmed(session, q):
    # E-utilities: esearch → esummary
    es = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                          {"db": "pubmed", "term": q, "retmode": "json", "retmax": 3},
                          timeout=10)
    if not es or not es.get("esearchresult", {}).get("idlist"):
        return None
    ids = es["esearchresult"]["idlist"][:3]
    summ = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                            {"db": "pubmed", "id": ",".join(ids), "retmode": "json"},
                            timeout=10)
    if not summ or not summ.get("result"):
        return None
    lines = []
    for pid in ids:
        rec = summ["result"].get(pid, {})
        title = rec.get("title", "")
        if title:
            lines.append(f"• {esc(title[:80])}")
    return "\n".join(lines) if lines else None

# 31. GBIF (биоразнообразие)
async def search_gbif(session, q):
    d = await fetch_json(session, "https://api.gbif.org/v1/species/search",
                         {"q": q, "limit": 3}, timeout=10)
    if not d or not d.get("results"):
        return None
    lines = []
    for r in d["results"][:3]:
        name = r.get("scientificName", "")
        if name:
            lines.append(f"• <i>{esc(name[:60])}</i>")
    return "\n".join(lines) if lines else None

# 32. NASA API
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
            lines.append(f"• {esc(title[:70])}")
    return "\n".join(lines) if lines else None

# 33. CoinGecko (криптовалюты)
async def search_coingecko(session, q):
    d = await fetch_json(session, "https://api.coingecko.com/api/v3/search",
                         {"query": q}, timeout=10)
    if not d or not d.get("coins"):
        return None
    lines = []
    for c in d["coins"][:3]:
        name = c.get("name", "")
        sym = c.get("symbol", "").upper()
        if name:
            lines.append(f"• {esc(name)} ({esc(sym)})")
    return "\n".join(lines) if lines else None

# 34. Hacker News
async def search_hn(session, q):
    d = await fetch_json(session, "https://hn.algolia.com/api/v1/search",
                         {"query": q, "tags": "story", "hitsPerPage": 3}, timeout=10)
    if not d or not d.get("hits"):
        return None
    lines = []
    for h in d["hits"][:3]:
        title = h.get("title", "")
        if title:
            lines.append(f"• {esc(title[:70])}")
    return "\n".join(lines) if lines else None

# 35. Project Gutenberg
async def search_gutenberg(session, q):
    d = await fetch_json(session, "https://gutendex.com/books",
                         {"search": q}, timeout=10)
    if not d or not d.get("results"):
        return None
    lines = []
    for b in d["results"][:3]:
        title = b.get("title", "")
        authors = ", ".join(a.get("name", "") for a in b.get("authors", [])[:1])
        if title:
            line = f"• {esc(title[:60])}"
            if authors:
                line += f" — {esc(authors[:30])}"
            lines.append(line)
    return "\n".join(lines) if lines else None

# ═══════════════════════ ИСПОЛНЕНИЕ ПОИСКА ═══════════════════════
async def run_search_live(query: str, message: types.Message, detailed: bool = False):
    key = re.sub(r"\s+", " ", query.lower().strip()) + f"|{int(detailed)}"
    cached = cache_get(key)
    if cached:
        await message.answer(cached, parse_mode="HTML")
        return

    sources = [
        Source("ai", "🧠", "ИИ-синтез", search_ai, 15.0),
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
    ]

    viz = SearchVisualizer(query, sources)
    status_msg = await message.answer(viz.render_live(), parse_mode="HTML")

    async with aiohttp.ClientSession() as session:
        async def run_one(src: Source):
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
                src.status = "fail"; src.error = str(e)[:30]; src.elapsed = time.time() - t0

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
WIND = ["штиль", "тихий", "лёгкий", "слабый", "умеренный",
        "свежий", "сильный", "крепкий", "очень крепкий", "шторм"]

def uv_level(uv: float) -> str:
    if uv < 3: return "🟢 низкий"
    if uv < 6: return "🟡 умеренный"
    if uv < 8: return "🟠 высокий"
    if uv < 11: return "🔴 очень высокий"
    return "🟣 экстремальный"

def recommend_clothes(t: float, wind: float, precip: float) -> str:
    if t <= -10: base = "тёплый пуховик, шапка, перчатки"
    elif t <= 0: base = "зимняя куртка, шапка, шарф"
    elif t <= 10: base = "демисезонная куртка, свитер"
    elif t <= 20: base = "лёгкая куртка или кофта"
    else: base = "футболка, лёгкая одежда"
    if wind > 12: base += ", ветровка"
    if precip > 50: base += ", зонт"
    return base

async def get_weather(session, city: str, forecast: bool = False) -> str:
    key = f"w:{city.lower()}|{int(forecast)}"
    c = cache_get(key)
    if c: return c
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
    wi = min(int(cur["wind_speed_10m"] // 6), 9)
    country = f" · {esc(r.get('country', ''))}" if r.get('country') else ""
    out = [
        f"🌍 <b>{esc(r['name'])}</b>{country}",
        "",
        f"{emoji} <b>{desc}</b>",
        f"🌡 <b>{round(cur['temperature_2m'])}°C</b>  <i>(ощущается {round(cur['apparent_temperature'])}°C)</i>",
        f"💧 Влажность: {cur['relative_humidity_2m']}%",
        f"💨 Ветер: {WIND[wi]} ({round(cur['wind_speed_10m'])} км/ч)",
        f"☔️ Осадки: {cur.get('precipitation_probability', 0)}%",
        f"☀️ UV: {cur.get('uv_index', 0)} ({uv_level(cur.get('uv_index', 0))})",
        f"🧭 Давление: {round(cur.get('surface_pressure', 0))} гПа",
    ]
    try:
        sr = d['sunrise'][0][11:16]; ss = d['sunset'][0][11:16]
        out.append(f"🌅 Восход: {sr}  🌇 Закат: {ss}")
    except Exception:
        pass
    out.append("")
    out.append(f"👕 <b>Одежда:</b> {recommend_clothes(cur['temperature_2m'], cur['wind_speed_10m'], cur.get('precipitation_probability', 0))}")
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
               "ceil": math.ceil, "factorial": math.factorial, "hypot": math.hypot,
               "comb": math.comb, "perm": math.perm, "gcd": math.gcd, "lcm": math.lcm,
               "degrees": math.degrees, "radians": math.radians, "isqrt": math.isqrt,
               "mean": statistics.mean, "median": statistics.median,
               "mode": statistics.mode, "prod": math.prod}
        if node.func.id in fns:
            return fns[node.func.id](*[safe_calc(a) for a in node.args])
    raise ValueError("нельзя вычислить")

def do_calc(expr: str) -> str:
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
def pick_size(prompt: str) -> tuple[int, int]:
    low = prompt.lower()
    if any(w in low for w in ("портрет",
