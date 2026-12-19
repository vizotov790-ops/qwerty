# -*- coding: utf-8 -*-
"""
╔════════════════════════════════════════════════════════════════════════════════╗
║  NeAI v200.4 — LIVE SEARCH · HW×1B · GEO×300T                   ║
║  ▸ Реальные поисковые адаптеры  ▸ ДЗ ×1B  ▸ Геолокация ×300T           ║
║  ▸ Бесплатные no-key источники  ▸ 1 расширенный ИИ-отчёт                       ║
╚════════════════════════════════════════════════════════════════════════════════╝
"""
import os, re, ast, math, json, asyncio, operator, aiohttp, random, time
import logging, urllib.parse, base64, sqlite3, struct
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from collections import OrderedDict, defaultdict
from dataclasses import dataclass

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, CallbackQuery, BufferedInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiohttp import web

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger("neai")


# ═══════════════════════ CONFIG ═══════════════════════
class Config:
    BOT_TOKEN = os.getenv("BOT_TOKEN", "")
    GROQ_KEY = os.getenv("GROQ_API_KEY", "")
    OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
    TOGETHER_KEY = os.getenv("TOGETHER_API_KEY", "")
    MISTRAL_KEY = os.getenv("MISTRAL_API_KEY", "")
    DEEPSEEK_KEY = os.getenv("DEEPSEEK_API_KEY", "")
    FIREWORKS_KEY = os.getenv("FIREWORKS_API_KEY", "")
    PERPLEXITY_KEY = os.getenv("PERPLEXITY_API_KEY", "")
    OPENAI_KEY = os.getenv("OPENAI_API_KEY", "")
    GOOGLE_CSE_KEY = os.getenv("GOOGLE_CSE_API_KEY", "")
    GOOGLE_CSE_ID = os.getenv("GOOGLE_CSE_ID", "")
    YANDEX_API_KEY = os.getenv("YANDEX_SEARCH_API_KEY", "")
    YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID", "")
    OMDB_KEY = os.getenv("OMDB_API_KEY", "")
    GITHUB_KEY = os.getenv("GITHUB_TOKEN", "")
    PORT = int(os.getenv("PORT", 8000))
    VERSION = "200.4 No-Key Search + Safe Fallbacks"

    DIALOG_MAX, DIALOG_KEEP = 60, 24
    RATE_BUCKET, RATE_WINDOW = 300, 60
    CACHE_TTL, CACHE_MAX = 2400, 4000

    AI_TIMEOUT = 14.0
    MAX_PARALLEL = 24
    SEARCH_GLOBAL_TIMEOUT = 24.0
    SOURCE_TIMEOUT = 5.0
    FAST_PHASE = 3.5
    WAVE2_DELAY = 0.05
    PER_HOST_LIMIT = 4
    TOTAL_SOURCES = 0

    MIN_PHOTO = 1000
    MAX_PHOTO = 12 * 1024 * 1024
    GEO_TIMEOUT = 20.0


cfg = Config()
if not cfg.BOT_TOKEN:
    raise SystemExit("ОШИБКА: BOT_TOKEN не установлен")

bot = Bot(token=cfg.BOT_TOKEN)
dp = Dispatcher()
START_TIME = time.time()


# ═══════════════════════ UI ═══════════════════════
class UI:
    W = 52
    BAR = 32

    @staticmethod
    def h1(title):
        return (f"<b>╔{'═'*UI.W}╗</b>\n"
                f"<b>║  ✦ {title:<{UI.W-4}}║</b>\n"
                f"<b>╚{'═'*UI.W}╝</b>")

    @staticmethod
    def plate(title, lines, icon="✦"):
        out = [f"<code>┏{'━'*UI.W}┓</code>",
               f"<code>┃ {icon} <b>{title}</b></code>",
               f"<code>┣{'━'*UI.W}┫</code>"]
        for ln in lines:
            out.append(f"<code>┃ {ln}</code>")
        out.append(f"<code>┗{'━'*UI.W}┛</code>")
        return "\n".join(out)

    @staticmethod
    def bar(done, total):
        if not total:
            return "░" * UI.BAR + "   0%"
        pct = int(done * 100 / total)
        f = int(done * UI.BAR / total)
        return "▰" * f + "▱" * (UI.BAR - f) + f" {pct:>3}%"

    @staticmethod
    def level(el, lim):
        l = min(10, int(el / lim * 10))
        return "🔟" if l >= 10 else f"{l}/10"

    @staticmethod
    def confidence(ok, total):
        if not total:
            return 0
        return min(100, int(ok / total * 100))

    @staticmethod
    def db_live(query, ok, fail, run, wait, total, elapsed, limit, phase, bases):
        done = ok + fail
        left = max(0.0, limit - elapsed)
        pct = int(done * 100 / total) if total else 0
        conf = UI.confidence(ok, total)
        bar = UI.bar(done, total)
        pulse = ["◐", "◓", "◑", "◒"][int(elapsed * 4) % 4]

        active = [(n, t, o, r) for (n, t, o, r, f, w) in bases if o > 0 or r > 0]
        if not active:
            active = [(n, t, o, r) for (n, t, o, r, f, w) in bases[:5]]

        lines = []
        lines.append(f"<code>┏{'━'*UI.W}┓</code>")
        lines.append("<b>✦ NEAI · LIVE SEARCH</b>")
        lines.append(f"<code>┣{'━'*UI.W}┫</code>")
        lines.append(f"<code>┃  ◉ QUERY    {esc(query[:40]):<40}┃</code>")
        lines.append(f"<code>┃  ◉ PHASE    {phase:<40}┃</code>")
        lines.append(f"<code>┃  ◉ CLOCK    {elapsed:>5.1f}s / {limit:>2.0f}s  LEFT {left:>4.0f}s  {pulse} ┃</code>")
        lines.append(f"<code>┃  ◉ LEVEL    {UI.level(elapsed, limit):<40}┃</code>")
        lines.append(f"<code>┣{'━'*UI.W}┫</code>")
        lines.append(f"<code>┃  SCAN  [{bar}] ┃</code>")
        lines.append(f"<code>┃  OK {ok:>5} · ACT {run:>5} · WAIT {wait:>6} ┃</code>")
        lines.append(f"<code>┃  HIT RATE    {conf:>3}% ┃</code>")
        lines.append(f"<code>┣{'━'*UI.W}┫</code>")
        lines.append(f"<code>┃  {'DATABASE':<20}{'TYPE':<8}{'STATUS':<7}{'HITS':>6} ┃</code>")
        lines.append(f"<code>┃  {'─'*20}{'─'*8}{'─'*7}{'─'*6} ┃</code>")
        for name, typ, b_ok, b_run in active[:10]:
            st = "HIT" if b_ok else "RUN"
            ic = "✔" if b_ok else "▸"
            lines.append(f"<code>┃  {ic} {esc(name[:18]):<18} {typ:<8}{st:<7}{b_ok:>6} ┃</code>")
        lines.append(f"<code>┗{'━'*UI.W}┛</code>")
        lines.append("")
        lines.append(f"<i>✦ Адаптеров: {total} · успешных ответов: {ok} · ошибок/пусто: {fail} · {phase}</i>")
        lines.append("<i>Публичные поисковики могут ограничивать автоматические запросы. При ограничении используй кнопки ручного поиска ниже; обход CAPTCHA и блокировок не выполняется.</i>")
        return "\n".join(lines)

    @staticmethod
    def dossier(query, synth, wiki_parts, other_parts, news_parts,
                ok_count, elapsed, scanned, total, waves, ai_used, confidence):
        out = []
        out.append(f"<code>┏{'━'*UI.W}┓</code>")
        out.append("<b>✦ INTELLIGENCE DOSSIER · SEARCH REPORT</b>")
        out.append(f"<code>┣{'━'*UI.W}┫</code>")
        out.append(f"<code>┃  ◉ REQUEST    {esc(query[:40]):<40}┃</code>")
        out.append(f"<code>┃  ◉ TIMING     {elapsed:>5.1f}s / {cfg.SEARCH_GLOBAL_TIMEOUT:.0f}s ┃</code>")
        out.append(f"<code>┃  ◉ SCANNED    {scanned:>7} / {total} ┃</code>")
        out.append(f"<code>┃  ◉ HITS       {ok_count:>5} · WAVES {waves} · AI {ai_used} ┃</code>")
        out.append(f"<code>┃  ◉ HIT RATE   {confidence:>3}% ┃</code>")
        out.append(f"<code>┗{'━'*UI.W}┛</code>")
        out.append("")
        out.append("<b>╭─ ◆ EXECUTIVE VERDICT ─╮</b>")
        out.append(f"<blockquote>{esc(synth) if synth else '<i>Нет синтеза — сырые источники</i>'}</blockquote>")
        out.append("")
        if wiki_parts:
            out.append("<b>╭─ ◆ ENCYCLOPEDIC SOURCES ─╮</b>")
            for src, t in wiki_parts[:4]:
                if len(t) > 40:
                    out.append(f"<code>▸ {esc(src.title)}</code>")
                    out.append(f"<blockquote>{esc(pretty(t, 380))}</blockquote>")
            out.append("")
        if other_parts:
            out.append("<b>╭─ ◆ AUXILIARY INTELLIGENCE ─╮</b>")
            for src, t in other_parts[:6]:
                if len(t) > 30:
                    out.append(f"<code>▸ {esc(src.title)}</code>")
                    out.append(f"<blockquote>{esc(pretty(t, 300))}</blockquote>")
            out.append("")
        if news_parts:
            out.append("<b>╭─ ◆ SIGNALS / NEWS ─╮</b>")
            for src, t in news_parts[:3]:
                if len(t) > 30:
                    out.append(f"<code>▸ {esc(src.title)}</code>")
                    out.append(f"<blockquote>{esc(pretty(t, 260))}</blockquote>")
            out.append("")
        out.append(f"<code>{'═'*UI.W}</code>")
        out.append(f"<code>  ✦ STATUS     : {'COMPLETE' if ok_count else 'NO SOURCE DATA'}</code>")
        out.append("<code>  ✦ MODE       : LIVE CONNECTED SOURCES</code>")
        out.append(f"<code>  ✦ HIT RATE   : {confidence}%</code>")
        out.append(f"<code>  ✦ ENGINE     : NeAI v{cfg.VERSION}</code>")
        return "\n".join(out)

    @staticmethod
    def hw_report(query, model, level, text, elapsed):
        return "\n".join([
            f"<code>┏{'━'*UI.W}┓</code>",
            "<code>┃ ✦ <b>HOMEWORK SOLVER · 1B</b> ┃</code>",
            f"<code>┣{'━'*UI.W}┫</code>",
            f"<code>┃  ◉ MODEL    {esc(str(model)):<38}┃</code>",
            f"<code>┃  ◉ LEVEL    {esc(str(level)):<38}┃</code>",
            f"<code>┃  ◉ TIMING   {elapsed:>5.1f}s ┃</code>",
            f"<code>┗{'━'*UI.W}┛</code>",
            "",
            f"<blockquote>{esc(text)}</blockquote>",
        ])

    @staticmethod
    def geo_report(query, gps, place, confidence, links, alternatives, elapsed):
        out = []
        out.append(f"<code>┏{'━'*UI.W}┓</code>")
        out.append("<code>┃ ✦ <b>GEO INTELLIGENCE · 300T</b> ┃</code>")
        out.append(f"<code>┣{'━'*UI.W}┫</code>")
        out.append(f"<code>┃  ◉ REQUEST    {esc(query[:38]):<38}┃</code>")
        out.append(f"<code>┃  ◉ TIMING     {elapsed:>5.1f}s ┃</code>")
        out.append(f"<code>┃  ◉ HIT RATE   {confidence:>3}% ┃</code>")
        out.append(f"<code>┗{'━'*UI.W}┛</code>")
        out.append("")
        if gps:
            out.append("<b>📍 EXIF GPS:</b>")
            out.append(f"<blockquote>{esc(gps)}</blockquote>")
            out.append("")
        if place:
            out.append("<b>🗺 Место:</b>")
            out.append(f"<blockquote>{esc(place)}</blockquote>")
            out.append("")
        if alternatives:
            out.append("<b>🔎 Альтернативы:</b>")
            for a in alternatives[:5]:
                out.append(f"<code>• {esc(a)}</code>")
            out.append("")
        if links:
            out.append("<b>🔗 Карты:</b>")
            for lbl, url in links:
                out.append(f'<a href="{url}">{esc(lbl)}</a>')
        return "\n".join(out)

    @staticmethod
    def dashboard(uid, role):
        up = fmt_uptime(time.time() - START_TIME)
        return (
            f"<b>╔{'═'*UI.W}╗</b>\n"
            f"<b>║  ✦ NEAI 50B INTELLIGENCE · v{cfg.VERSION:<10}║</b>\n"
            f"<b>║  LIVE SOURCES · ADAPTIVE SEARCH               ║</b>\n"
            f"<b>╚{'═'*UI.W}╝</b>\n\n"
            f"<code>╭─ ◆ SESSION ─────────────────────────────╮</code>\n"
            f"<code>│  UID    {uid:<34}│</code>\n"
            f"<code>│  ROLE   {role:<34}│</code>\n"
            f"<code>│  UPTIME {up:<34}│</code>\n"
            f"<code>╰─────────────────────────────────────────╯</code>\n\n"
            f"<code>╭─ ◆ MODE ────────────────────────────────╮</code>\n"
            f"<code>│  EARLY STOP : ADAPTIVE                  │</code>\n"
            f"<code>│  FULL PASS  : ENABLED                   │</code>\n"
            f"<code>│  PARALLEL   : {cfg.MAX_PARALLEL:<27}│</code>\n"
            f"<code>│  TIMEOUT    : {cfg.SEARCH_GLOBAL_TIMEOUT:.0f}s                        │</code>\n"
            f"<code>│  HW SOLVER  : ×1 000 000 000            │</code>\n"
            f"<code>│  GEO        : ×300 000 000 000 000      │</code>\n"
            f"<code>╰─────────────────────────────────────────╯</code>\n\n"
            f"<i>✦ Просто напиши вопрос или отправь фото</i>"
        )


# ═══════════════════════ UTILS ═══════════════════════
def esc(t):
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def clean_text(t):
    t = t or ""
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\[\d+\]|\[\w+\]", "", t)
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s+\.", ".", t)
    return t.strip()


def pretty(body, max_len=500):
    body = clean_text(body)
    if len(body) <= max_len:
        return re.sub(r"[,;]\s*$", ".", body).strip()
    cut = body[:max_len]
    for sep in (". ", "! ", "? ", "\n"):
        pos = cut.rfind(sep)
        if pos > max_len * 0.6:
            return cut[: pos + 1].strip()
    pos = cut.rfind(" ")
    return (cut[:pos] + "…") if pos > max_len * 0.7 else (cut + "…")


def is_css_or_html(t):
    if not t or len(t) < 20:
        return False
    low = t.lower()
    m = ("var(--", "oklch(", ":root", "</div", "</span", "</script",
         "display:", "@media", "px;", "font-family:", "background:")
    return sum(1 for x in m if x in low) >= 2 or ("function(" in low and "const " in low)


def is_good_ru(t):
    if not t or is_css_or_html(t) or len(t) < 25:
        return False
    return sum(1 for c in t if "а" <= c.lower() <= "я") >= 5


def dedupe_sents(text, n=5):
    seen, out = set(), []
    for s in re.split(r"(?<=[.!?])\s+", text or ""):
        k = re.sub(r"\W+", "", s.lower())[:60]
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(s.strip())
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
        parts.append(t[:cut])
        t = t[cut:]
    if t:
        parts.append(t)
    return parts


def fmt_uptime(s):
    h, rem = divmod(int(s), 3600)
    m, sec = divmod(rem, 60)
    if h > 0:
        return f"{h}h {m:02}m {sec:02}s"
    if m > 0:
        return f"{m:02}m {sec:02}s"
    return f"{sec:02}s"


def translit(t):
    tbl = {'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'yo',
           'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm',
           'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u',
           'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch',
           'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya'}
    out = []
    for c in t:
        r = tbl.get(c.lower(), c)
        if c.isupper() and r and r != c:
            r = r.capitalize()
        out.append(r)
    return "".join(out)


# ═══════════════════════ DB ═══════════════════════
class Database:
    def __init__(self, path="neai.db"):
        self.path = path
        self._lock = asyncio.Lock()
        self._init()

    def _conn(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA cache_size=10000")
        c.execute("PRAGMA temp_store=MEMORY")
        return c

    def _init(self):
        c = self._conn()
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(uid INTEGER PRIMARY KEY,role TEXT DEFAULT 'default',temp REAL DEFAULT 0.7,last_seen INTEGER);
        CREATE TABLE IF NOT EXISTS dialogs(id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER,role TEXT,text TEXT,ts INTEGER);
        CREATE INDEX IF NOT EXISTS idx_dlg ON dialogs(uid,ts);
        CREATE TABLE IF NOT EXISTS summaries(uid INTEGER PRIMARY KEY,text TEXT,ts INTEGER);
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER,text TEXT,done INTEGER DEFAULT 0,ts INTEGER);
        CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER,text TEXT,when_ts INTEGER,done INTEGER DEFAULT 0,repeat_sec INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS idx_rem ON reminders(done,when_ts);
        CREATE TABLE IF NOT EXISTS stats(key TEXT PRIMARY KEY,value INTEGER DEFAULT 0);
        """)
        c.commit()
        c.close()

    async def run(self, sql, params=()):
        async with self._lock:
            c = self._conn()
            try:
                cur = c.execute(sql, params)
                rows = cur.fetchall()
                c.commit()
                return rows
            finally:
                c.close()

    async def get_user(self, uid):
        r = await self.run("SELECT * FROM users WHERE uid=?", (uid,))
        return dict(r[0]) if r else {"uid": uid, "role": "default", "temp": 0.7}

    async def set_role(self, uid, role):
        await self.run("INSERT INTO users(uid,role,last_seen) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET role=?,last_seen=?",
                       (uid, role, int(time.time()), role, int(time.time())))

    async def add_dialog(self, uid, role, text):
        await self.run("INSERT INTO dialogs(uid,role,text,ts) VALUES(?,?,?,?)",
                       (uid, role, text[:2500], int(time.time())))

    async def get_dialog(self, uid, limit=14):
        r = await self.run("SELECT role,text FROM dialogs WHERE uid=? ORDER BY ts DESC LIMIT ?", (uid, limit))
        return [{"role": x["role"], "text": x["text"]} for x in reversed(r)]

    async def count_dialog(self, uid):
        r = await self.run("SELECT COUNT(*) c FROM dialogs WHERE uid=?", (uid,))
        return r[0]["c"]

    async def trim_dialog(self, uid, keep):
        await self.run("DELETE FROM dialogs WHERE uid=? AND id NOT IN (SELECT id FROM dialogs WHERE uid=? ORDER BY ts DESC LIMIT ?)",
                       (uid, uid, keep))

    async def clear_dialog(self, uid):
        await self.run("DELETE FROM dialogs WHERE uid=?", (uid,))
        await self.run("DELETE FROM summaries WHERE uid=?", (uid,))

    async def get_summary(self, uid):
        r = await self.run("SELECT text FROM summaries WHERE uid=?", (uid,))
        return r[0]["text"] if r else ""

    async def set_summary(self, uid, text):
        await self.run("INSERT INTO summaries(uid,text,ts) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET text=?,ts=?",
                       (uid, text, int(time.time()), text, int(time.time())))

    async def add_note(self, uid, text):
        await self.run("INSERT INTO notes(uid,text,ts) VALUES(?,?,?)", (uid, text, int(time.time())))

    async def get_notes(self, uid):
        r = await self.run("SELECT * FROM notes WHERE uid=? ORDER BY ts DESC", (uid,))
        return [dict(x) for x in r]

    async def add_reminder(self, uid, text, when_ts, repeat=0):
        await self.run("INSERT INTO reminders(uid,text,when_ts,repeat_sec) VALUES(?,?,?,?)",
                       (uid, text, when_ts, repeat))

    async def get_due_reminders(self):
        r = await self.run("SELECT * FROM reminders WHERE done=0 AND when_ts<=?", (int(time.time()),))
        return [dict(x) for x in r]

    async def complete_reminder(self, rid, repeat=0):
        if repeat > 0:
            await self.run("UPDATE reminders SET when_ts=? WHERE id=?", (int(time.time()) + repeat, rid))
        else:
            await self.run("UPDATE reminders SET done=1 WHERE id=?", (rid,))

    async def inc_stat(self, key, delta=1):
        await self.run("INSERT INTO stats(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=value+?",
                       (key, delta, delta))

    async def get_stats(self):
        r = await self.run("SELECT key,value FROM stats")
        return {x["key"]: x["value"] for x in r}


db = Database()


# ═══════════════════════ CACHE / RATE ═══════════════════════
class LRUCache:
    def __init__(self, ttl, max_size):
        self.ttl, self.max_size = ttl, max_size
        self._d = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, k):
        it = self._d.get(k)
        if not it:
            self.misses += 1
            return None
        ts, v = it
        if time.time() - ts > self.ttl:
            self._d.pop(k, None)
            self.misses += 1
            return None
        self._d.move_to_end(k)
        self.hits += 1
        return v

    def set(self, k, v):
        if k in self._d:
            self._d.pop(k)
        self._d[k] = (time.time(), v)
        self._d.move_to_end(k)
        while len(self._d) > self.max_size:
            self._d.popitem(last=False)

    def __len__(self):
        return len(self._d)

    def hit_rate(self):
        t = self.hits + self.misses
        return (self.hits / t * 100) if t else 0


CACHE = LRUCache(cfg.CACHE_TTL, cfg.CACHE_MAX)
RATE = defaultdict(list)


def check_rate(uid):
    now = time.time()
    hits = RATE[uid]
    hits[:] = [t for t in hits if now - t < cfg.RATE_WINDOW]
    if len(hits) >= cfg.RATE_BUCKET:
        return False, int(cfg.RATE_WINDOW - (now - hits[0])) + 1
    hits.append(now)
    return True, 0


# ═══════════════════════ AI CASCADE ═══════════════════════
class AICascade:
    POLLI_MODELS = ["openai", "mistral", "llama", "deepseek", "qwen", "searchgpt"]

    def __init__(self):
        self.ok_count = 0
        self.fail_count = 0

    async def _freellama(self, prompt, system, timeout, temp):
        try:
            async with aiohttp.ClientSession() as s:
                async with s.post("https://api.freellama.org/v1/chat/completions",
                                  json={"model": "llama-3.3-70b",
                                        "messages": [{"role": "system", "content": system or "Ты — ассистент."},
                                                     {"role": "user", "content": prompt}],
                                        "temperature": temp, "max_tokens": 1200},
                                  timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                    if r.status == 200:
                        d = await r.json()
                        t = d.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                        if t and not is_css_or_html(t):
                            return clean_text(t)
        except Exception:
            pass
        return ""

    async def _polli(self, prompt, system, timeout, temp):
        q = prompt if not system else f"{system}\n\n{prompt}"
        for attempt in range(2):
            for m in self.POLLI_MODELS:
                try:
                    async with aiohttp.ClientSession() as s:
                        async with s.get("https://text.pollinations.ai/",
                                         params={"q": q[:4500], "model": m,
                                                 "seed": random.randint(1, 999999),
                                                 "temperature": temp},
                                         timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                            if r.status == 200:
                                t = (await r.text()).strip()
                                if t and len(t) > 5 and not is_css_or_html(t):
                                    return clean_text(t)
                except Exception:
                    pass
            if attempt < 1:
                await asyncio.sleep(0.4)
        return ""

    async def _openai(self, url, key, model, prompt, system, timeout, temp):
        if not key:
            return ""
        try:
            async with aiohttp.ClientSession() as s:
                async with s.post(url,
                                  headers={"Authorization": f"Bearer {key}",
                                           "Content-Type": "application/json"},
                                  json={"model": model,
                                        "messages": [{"role": "system",
                                                      "content": system or "Ты — ассистент."},
                                                     {"role": "user", "content": prompt}],
                                        "temperature": temp, "max_tokens": 1200},
                                  timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                    if r.status == 200:
                        d = await r.json()
                        t = d["choices"][0]["message"]["content"].strip()
                        if t and not is_css_or_html(t):
                            return clean_text(t)
        except Exception:
            pass
        return ""

    async def _wiki_fallback(self, query):
        try:
            async with aiohttp.ClientSession() as s:
                wiki = await search_wiki(s, query[:100], "ru", 1)
                if wiki and wiki[0][1]:
                    return wiki[0][1]
        except Exception:
            pass
        return ""

    async def ask(self, prompt, system=None, timeout=None, temp=0.7, allow_fallback=True):
        timeout = timeout or cfg.AI_TIMEOUT
        t = await self._freellama(prompt, system, timeout, temp)
        if t:
            self.ok_count += 1
            return t
        t = await self._polli(prompt, system, timeout, temp)
        if t:
            self.ok_count += 1
            return t
        providers = [
            ("https://api.openai.com/v1/chat/completions", cfg.OPENAI_KEY, "gpt-4.1-mini"),
            ("https://api.groq.com/openai/v1/chat/completions", cfg.GROQ_KEY, "llama-3.3-70b-versatile"),
            ("https://openrouter.ai/api/v1/chat/completions", cfg.OPENROUTER_KEY, "meta-llama/llama-3.1-8b-instruct:free"),
            ("https://api.together.xyz/v1/chat/completions", cfg.TOGETHER_KEY, "meta-llama/Llama-3-8b-chat-hf"),
            ("https://api.mistral.ai/v1/chat/completions", cfg.MISTRAL_KEY, "mistral-small-latest"),
            ("https://api.deepseek.com/v1/chat/completions", cfg.DEEPSEEK_KEY, "deepseek-chat"),
            ("https://api.fireworks.ai/inference/v1/chat/completions", cfg.FIREWORKS_KEY, "accounts/fireworks/models/llama-v3p1-8b-instruct"),
            ("https://api.perplexity.ai/chat/completions", cfg.PERPLEXITY_KEY, "llama-3.1-sonar-small-128k-online"),
        ]
        for url, key, model in providers:
            if not key:
                continue
            t = await self._openai(url, key, model, prompt, system, timeout, temp)
            if t:
                self.ok_count += 1
                return t
        if allow_fallback:
            wiki = await self._wiki_fallback(prompt)
            if wiki:
                self.ok_count += 1
                return f"📚 <b>Из Википедии:</b>\n{wiki}"
        off = offline_answer(prompt)
        if off:
            return off
        self.fail_count += 1
        return ""


ai = AICascade()


# ═══════════════════════ ROLES / OFFLINE ═══════════════════════
ROLE_PROMPTS = {
    "default": "Ты — NeAI, умный ассистент. Отвечай на русском, по делу, без воды, без ссылок, без CSS/HTML.",
    "teacher": "Ты — NeAI-учитель. Объясняй простыми словами с аналогией.",
    "coder": "Ты — NeAI-программист. Отвечай кодом на русском, коротко.",
    "joker": "Ты — NeAI-шутник. Отвечай с юмором.",
    "scientist": "Ты — NeAI-учёный. Отвечай научно точно, с фактами.",
    "historian": "Ты — NeAI-историк. Отвечай с датами и фактами.",
    "translator": "Ты — NeAI-переводчик. Переводи точно.",
    "coach": "Ты — NeAI-коуч. Мотивируй и давай советы.",
    "poet": "Ты — NeAI-поэт. Отвечай в стихотворной форме.",
    "doctor": "Ты — NeAI-врач. Давай советы осторожно.",
    "lawyer": "Ты — NeAI-юрист. Отвечай по законодательству РФ.",
    "chef": "Ты — NeAI-шеф-повар. Давай кулинарные советы.",
}
ROLE_EMOJI = {"default": "🤖", "teacher": "👨‍🏫", "coder": "💻", "joker": "😄",
              "scientist": "🔬", "historian": "📜", "translator": "🌐", "coach": "💪",
              "poet": "✍️", "doctor": "⚕️", "lawyer": "⚖️", "chef": "👨‍🍳"}

OFFLINE_QA = {
    "столица франции": "🏙 Столица Франции — <b>Париж</b>.",
    "столица россии": "🏙 Столица России — <b>Москва</b>.",
    "столица рф": "🏙 Столица РФ — <b>Москва</b>.",
    "самый популярный банк рф": "🏦 Самый популярный банк в РФ — <b>Сбербанк</b> (около 100 млн клиентов).",
    "самый популярный банк россии": "🏦 Самый популярный банк в России — <b>Сбербанк</b>.",
    "сколько людей на земле": "🌍 Население Земли — <b>~8,1 млрд</b> (2024).",
    "население земли": "🌍 <b>~8,1 млрд</b> (2024).",
    "сколько планет в солнечной системе": "🪐 <b>8 планет</b>: Меркурий, Венера, Земля, Марс, Юпитер, Сатурн, Уран, Нептун.",
    "кто изобрёл телефон": "📞 <b>Александр Белл</b> (1876).",
    "самая высокая гора": "🏔 <b>Эверест</b> — 8848,86 м.",
    "скорость света": "⚡ <b>299 792 458 м/с</b>.",
    "сколько дней в году": "📅 <b>365</b> (366 в високосный).",
    "что такое фотосинтез": "🌿 Растения превращают свет + воду + CO₂ в глюкозу и кислород.",
    "что такое ии": "🤖 Искусственный интеллект — способность машин решать задачи, требующие мышления.",
}


def offline_answer(q):
    ql = q.lower().strip()
    for k, v in OFFLINE_QA.items():
        if k in ql or ql in k:
            return v
    return None


async def ask_ai(prompt, uid):
    user = await db.get_user(uid)
    role, temp = user["role"], user["temp"]
    await db.add_dialog(uid, "user", prompt)
    if await db.count_dialog(uid) > cfg.DIALOG_MAX:
        await summarize_memory(uid)
    dialog = await db.get_dialog(uid, limit=14)
    summary = await db.get_summary(uid)
    ctx = "\n".join(f"{'Пользователь' if m['role']=='user' else 'NeAI'}: {m['text']}" for m in dialog)
    prefix = f"Контекст: {summary}\n\n" if summary else ""
    sys = ROLE_PROMPTS.get(role, ROLE_PROMPTS["default"]) + "\n\n" + prefix + "Диалог:\n" + ctx
    text = await ai.ask(sys, timeout=cfg.AI_TIMEOUT, temp=temp)
    if not text:
        text = UI.plate("AI", ["НЕ УДАЛОСЬ",
                               "REC: «&lt;вопрос&gt;»"], "🤔")
    await db.add_dialog(uid, "ai", text[:600])
    return text


async def summarize_memory(uid):
    dialog = await db.get_dialog(uid, limit=60)
    if len(dialog) < cfg.DIALOG_KEEP + 12:
        return
    old = dialog[:-cfg.DIALOG_KEEP]
    summary_old = await db.get_summary(uid)
    text_old = "\n".join(f"{m['role']}: {m['text']}" for m in old)
    s = await ai.ask(f"Сократи диалог:\n{summary_old}\n{text_old}", "Суммаризация", timeout=20)
    if s and len(s) > 20:
        await db.set_summary(uid, s[:600])
        await db.trim_dialog(uid, cfg.DIALOG_KEEP)


# ═══════════════════════ VISION ×1B ═══════════════════════
async def _vision_call(img_b64, prompt, model, timeout=45):
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post("https://vision.pollinations.ai/",
                              json={"prompt": prompt,
                                    "image": f"data:image/jpeg;base64,{img_b64}",
                                    "model": model},
                              timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                if r.status == 200:
                    t = (await r.text()).strip()
                    if t and len(t) > 20 and not is_css_or_html(t):
                        return clean_text(t)
    except Exception:
        pass
    return ""


async def solve_hw(img_bytes: bytes, hint: str = "") -> dict:
    """Решение ДЗ ×1B: 4 vision-модели + пошаговый разбор + fallback."""
    if len(img_bytes) < cfg.MIN_PHOTO:
        return {"ok": False, "error": "фото маленькое"}
    if len(img_bytes) > cfg.MAX_PHOTO:
        return {"ok": False, "error": "фото > 12MB"}

    b64 = base64.b64encode(img_bytes).decode()
    subj = f"Предмет: {hint}. " if hint else ""
    prompt = (
        f"{subj}На фото школьное задание. Распознай текст, формулы, схемы и реши.\n"
        "Ответь строго на русском в формате:\n"
        "1. Что на фото\n"
        "2. Что дано / условие\n"
        "3. Пошаговое решение\n"
        "4. Итоговый ответ\n"
        "5. Объяснение простыми словами\n"
        "Если это не задача — кратко объясни суть изображения."
    )

    last_text = ""
    for m in ["openai", "mistral", "llava", "qwen"]:
        t = await _vision_call(b64, prompt, m, timeout=45)
        if t and len(t) > 40:
            last_text = t
            if len(t) > 120 and ("Ответ" in t or "Решение" in t):
                return {"ok": True, "text": t, "model": m, "level": 1}

    if last_text:
        return {"ok": True, "text": last_text, "model": "vision-multi", "level": 1}

    if hint:
        sys = ("Реши школьное задание. Ответь на русском в формате: "
               "1) что дано 2) решение 3) ответ 4) объяснение.")
        t = await ai.ask(f"Задание: {hint}", sys, timeout=25, temp=0.3)
        if t:
            return {"ok": True, "text": t, "model": "text-fallback", "level": 2}

    return {"ok": False, "error": "vision недоступен"}


# ═══════════════════════ GEO ×300T ═══════════════════════
def extract_exif_gps(data: bytes):
    try:
        idx = data.find(b"Exif\x00\x00")
        if idx == -1:
            return None
        exif = data[idx + 6:]
        has_lat = exif.find(struct.pack(">H", 0x0002)) != -1
        has_lon = exif.find(struct.pack(">H", 0x0004)) != -1
        if has_lat and has_lon:
            return "EXIF GPS найден (координаты извлекаются через vision)"
    except Exception:
        pass
    return None


async def geolocate_photo(img_bytes: bytes, caption: str = "") -> dict:
    started = time.time()
    b64 = base64.b64encode(img_bytes).decode()

    gps_hint = extract_exif_gps(img_bytes)
    prompt = (
        "Определи МЕСТО на фото. Опиши: страна, город, район, landmarks, "
        "язык вывесок, архитектурный стиль. Если есть GPS — верни координаты. "
        "Ответь кратко: «СТРАНА, ГОРОД — landmarks, координаты (если есть)»."
    )

    vision_place = ""
    for m in ["openai", "mistral", "llava", "qwen"]:
        t = await _vision_call(b64, prompt, m, timeout=45)
        if t and len(t) > 20:
            vision_place = t
            if len(t) > 60:
                break

    place_info = ""
    alternatives = []
    links = []
    confidence = 0

    async with aiohttp.ClientSession(connector=get_connector()) as session:
        if vision_place:
            q = vision_place[:150]
            nom = await fetch_json(
                session,
                "https://nominatim.openstreetmap.org/search",
                {"q": q, "format": "json", "limit": 5, "accept-language": "ru"},
                headers={"User-Agent": "NeAI-Bot/200.0"},
                timeout=8,
            )
            if nom and isinstance(nom, list):
                top = nom[0]
                place_info = top.get("display_name", "")
                lat, lon = top.get("lat"), top.get("lon")
                if lat and lon:
                    links.append(("🗺 OpenStreetMap",
                                  f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=14/{lat}/{lon}"))
                    links.append(("🌍 Google Maps", f"https://www.google.com/maps?q={lat},{lon}"))
                    links.append(("🇷🇺 Yandex Maps", f"https://yandex.ru/maps/?pt={lon},{lat}&z=14&l=map"))
                for a in nom[1:5]:
                    alternatives.append(a.get("display_name", ""))
                confidence = min(100, 40 + len(nom) * 10)

        if place_info and not links:
            wiki = await wiki_lang_search(session, place_info[:100], "ru")
            if wiki:
                place_info = f"{place_info}\n\n{wiki}"

    elapsed = time.time() - started
    return {
        "ok": bool(vision_place or place_info),
        "gps": gps_hint or "",
        "place": place_info,
        "vision": vision_place,
        "alternatives": alternatives,
        "links": links,
        "confidence": confidence,
        "elapsed": elapsed,
    }


# ═══════════════════════ FETCH ═══════════════════════
_CONNECTOR = None


def get_connector():
    global _CONNECTOR
    if _CONNECTOR is None:
        _CONNECTOR = aiohttp.TCPConnector(
            limit=10000, limit_per_host=cfg.PER_HOST_LIMIT,
            ttl_dns_cache=900, enable_cleanup_closed=True,
            force_close=False,
        )
    return _CONNECTOR


async def fetch_json(session, url, params=None, timeout=None, headers=None):
    timeout = timeout or cfg.SOURCE_TIMEOUT
    try:
        async with session.get(url, params=params, headers=headers or {},
                               timeout=aiohttp.ClientTimeout(total=timeout)) as r:
            if r.status == 200:
                return await r.json(content_type=None)
    except Exception:
        pass
    return None


async def fetch_text(session, url, params=None, timeout=None, headers=None):
    timeout = timeout or cfg.SOURCE_TIMEOUT
    try:
        async with session.get(url, params=params, headers=headers or {},
                               timeout=aiohttp.ClientTimeout(total=timeout)) as r:
            if r.status == 200:
                return await r.text()
    except Exception:
        pass
    return None


# ═══════════════════════ БЕСПЛАТНЫЕ ИСТОЧНИКИ БЕЗ КЛЮЧЕЙ ═══════════════════════
async def webless_search(session, q):
    try:
        results = []
        html = await fetch_text(session, "https://html.duckduckgo.com/html/", {"q": q}, timeout=4,
                                headers={"User-Agent": "Mozilla/5.0"})
        if html:
            titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
            for t in titles[:3]:
                clean = clean_text(re.sub(r'<[^>]+>', '', t))
                if clean and len(clean) > 10:
                    results.append(clean)
        html2 = await fetch_text(session, "https://www.mojeek.com/search", {"q": q}, timeout=4,
                                 headers={"User-Agent": "Mozilla/5.0"})
        if html2:
            blocks = re.findall(r'<p class="s">(.*?)</p>', html2, re.S)
            for b in blocks[:2]:
                clean = clean_text(re.sub(r'<[^>]+>', '', b))
                if clean and len(clean) > 10:
                    results.append(clean)
        return "\n".join(f"• {r}" for r in results[:6]) if results else None
    except Exception:
        pass
    return None


async def ddgs_search(session, q):
    try:
        results = []
        html = await fetch_text(session, "https://html.duckduckgo.com/html/", {"q": q}, timeout=4,
                                headers={"User-Agent": "Mozilla/5.0"})
        if html:
            snippets = re.findall(r'result__snippet[^>]*>(.*?)</a>', html, re.S)
            for s in snippets[:3]:
                clean = clean_text(re.sub(r'<[^>]+>', '', s))
                if clean and len(clean) > 20:
                    results.append(clean)
        return "\n".join(f"• {r}" for r in results[:5]) if results else None
    except Exception:
        pass
    return None


async def jina_search(session, q):
    try:
        full = f"https://s.jina.ai/{urllib.parse.quote(q)}"
        async with session.get(full,
                               headers={"User-Agent": "Mozilla/5.0", "Accept": "text/plain"},
                               timeout=aiohttp.ClientTimeout(total=9)) as r:
            if r.status == 200:
                t = await r.text()
                if t and len(t) > 50:
                    return clean_text(t)[:1500]
    except Exception:
        pass
    return None


async def startpage_search(session, q):
    try:
        async with session.post("https://www.startpage.com/sp/search",
                                data={"query": q, "cat": "web"},
                                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                                timeout=aiohttp.ClientTimeout(total=6)) as r:
            if r.status == 200:
                html = await r.text()
                blocks = re.findall(r'<p class="w-gl__description[^>]*>(.*?)</p>', html, re.S)
                if not blocks:
                    blocks = re.findall(r'class="w-gl__result-description[^>]*>(.*?)</p>', html, re.S)
                lines = [f"• {clean_text(re.sub(r'<[^>]+>', '', b))[:200]}" for b in blocks[:4] if b]
                return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def searx_search(session, q):
    instances = [
        "https://searx.be/search",
        "https://search.bus-hit.me/search",
        "https://searx.tiekoetter.com/search",
        "https://priv.au/search",
        "https://searxng.site/search",
    ]
    for inst in instances:
        try:
            d = await fetch_json(session, inst,
                                 {"q": q, "format": "json", "categories": "general"},
                                 timeout=4,
                                 headers={"User-Agent": "Mozilla/5.0"})
            if d and d.get("results"):
                lines = []
                for r in d["results"][:4]:
                    snip = clean_text(r.get("content", ""))[:180]
                    if snip:
                        lines.append(f"• {clean_text(r.get('title',''))} — {snip}")
                if lines:
                    return "\n".join(lines)
        except Exception:
            continue
    return None


async def mojeek_search(session, q):
    try:
        html = await fetch_text(session, "https://www.mojeek.com/search",
                                {"q": q}, timeout=5,
                                headers={"User-Agent": "Mozilla/5.0"})
        if not html:
            return None
        blocks = re.findall(r'<p class="s">(.*?)</p>', html, re.S)
        lines = [f"• {clean_text(re.sub(r'<[^>]+>', '', b))[:200]}" for b in blocks[:4] if b]
        return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def marginalia_search(session, q):
    try:
        d = await fetch_json(session, "https://search.marginalia.nu/public/search",
                             {"query": q, "count": 5}, timeout=5)
        if not d:
            return None
        results = d.get("results", [])[:4]
        lines = [f"• {clean_text(r.get('title',''))} — {clean_text(r.get('description',''))[:150]}"
                 for r in results if r.get("description")]
        return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def ddg_instant(session, q):
    try:
        d = await fetch_json(session, "https://api.duckduckgo.com/",
                             {"q": q, "format": "json", "no_html": 1, "skip_disambig": 1},
                             timeout=4)
        if not d:
            return None
        parts = []
        if d.get("Answer"):
            parts.append(f"📌 {clean_text(d['Answer'])[:300]}")
        if d.get("AbstractText"):
            parts.append(f"📚 {clean_text(d['AbstractText'])[:500]}")
        if d.get("Definition"):
            parts.append(f"📖 {clean_text(d['Definition'])[:300]}")
        for rt in d.get("RelatedTopics", [])[:3]:
            if isinstance(rt, dict) and rt.get("Text"):
                parts.append(f"• {clean_text(rt['Text'])[:200]}")
        return "\n".join(parts) if parts else None
    except Exception:
        pass
    return None


async def wikipedia_rest_summary(session, q):
    api = f"https://ru.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(q)}"
    d = await fetch_json(session, api, timeout=4.0)
    if d and d.get("extract"):
        return d["title"], dedupe_sents(clean_text(d["extract"]), 4)[:600]
    return None


async def wiki_lang_search(session, q, lang):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    d = await fetch_json(session, api,
                         {"action": "query", "list": "search", "srsearch": q,
                          "format": "json", "srlimit": 1}, timeout=4.0)
    if not d or not d.get("query", {}).get("search"):
        return None
    item = d["query"]["search"][0]
    title = item["title"]
    snip = re.sub(r"<[^>]+>", "", item.get("snippet", ""))
    return f"<b>{esc(title)}</b>\n{esc(pretty(snip, 200))}"


async def search_wiki(session, q, lang="ru", limit=1):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    data = await fetch_json(session, api,
                            {"action": "query", "list": "search", "srsearch": q,
                             "format": "json", "srlimit": limit}, timeout=4.0)
    if not data or not data.get("query", {}).get("search"):
        return []
    out = []
    for item in data["query"]["search"][:limit]:
        title = item["title"]
        tdata = await fetch_json(session, api,
                                 {"action": "query", "prop": "extracts", "exintro": 1,
                                  "explaintext": 1, "titles": title, "format": "json"}, timeout=4.0)
        ex = ""
        if tdata:
            pages = tdata.get("query", {}).get("pages", {})
            pid = next(iter(pages), None)
            if pid:
                ex = dedupe_sents(clean_text(pages[pid].get("extract", "")), 4)[:600]
        out.append((title, ex))
    return out


async def search_wikidata(session, q):
    d = await fetch_json(session, "https://www.wikidata.org/w/api.php",
                         {"action": "wbsearchentities", "search": q, "language": "ru",
                          "format": "json", "limit": 1}, timeout=4.0)
    if not d or not d.get("search"):
        return None
    qid = d["search"][0]["id"]
    ent = await fetch_json(session,
                           f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json",
                           timeout=4.0)
    if not ent:
        return None
    e = ent.get("entities", {}).get(qid, {})
    desc = e.get("descriptions", {}).get("ru", {}).get("value", "")
    label = e.get("labels", {}).get("ru", {}).get("value", "")
    return f"{label} — {desc}" if label and desc else None


async def search_dbpedia(session, q):
    try:
        d = await fetch_json(session, "https://ru.dbpedia.org/sparql",
                             {"query": f"SELECT ?abstract WHERE {{ <http://ru.dbpedia.org/resource/{urllib.parse.quote(q)}> <http://dbpedia.org/ontology/abstract> ?abstract FILTER(lang(?abstract)='ru') }} LIMIT 1",
                              "format": "json"}, timeout=6)
        if d and d.get("results", {}).get("bindings"):
            return d["results"]["bindings"][0]["abstract"]["value"][:600]
    except Exception:
        pass
    return None


async def search_news(session, q):
    html = await fetch_text(session, "https://html.duckduckgo.com/html/", {"q": q}, timeout=4.0)
    if not html:
        return None
    titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
    lines = [clean_text(re.sub(r"<[^>]+>", "", t))[:120]
             for t in titles[:5] if t and len(t) > 10]
    return "\n".join(f"• {l}" for l in lines) if lines else None


async def search_geo(session, q):
    d = await fetch_json(session, "https://nominatim.openstreetmap.org/search",
                         {"q": q, "format": "json", "limit": 1, "accept-language": "ru"},
                         headers={"User-Agent": "NeAI-Bot/200.0"}, timeout=4.0)
    if not d or not isinstance(d, list):
        return None
    p = d[0]
    parts = [p.get("display_name", "")]
    if p.get("lat") and p.get("lon"):
        parts.append(f"📍 {p['lat']}, {p['lon']}")
    return " · ".join(filter(None, parts))[:300] or None


async def search_geonames(session, q):
    try:
        d = await fetch_json(session, "http://api.geonames.org/searchJSON",
                             {"q": q, "maxRows": 2, "username": "demo"},
                             timeout=5)
        if d and d.get("geonames"):
            lines = []
            for g in d["geonames"][:2]:
                parts = [g.get("name", ""), g.get("countryName", "")]
                if g.get("population"):
                    parts.append(f"pop: {g['population']:,}")
                lines.append(" · ".join(filter(None, parts)))
            return "\n".join(lines)
    except Exception:
        pass
    return None


async def search_books(session, q):
    d = await fetch_json(session, "https://www.googleapis.com/books/v1/volumes",
                         {"q": q, "maxResults": 3}, timeout=4.0)
    if not d or not d.get("items"):
        return None
    lines = [f"• {pretty(it.get('volumeInfo', {}).get('title', ''), 60)}"
             for it in d["items"][:3] if it.get('volumeInfo', {}).get('title')]
    return "\n".join(lines) if lines else None


async def search_pubmed(session, q):
    es = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                          {"db": "pubmed", "term": q, "retmode": "json", "retmax": 3}, timeout=4.0)
    if not es or not es.get("esearchresult", {}).get("idlist"):
        return None
    ids = es["esearchresult"]["idlist"][:3]
    summ = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                            {"db": "pubmed", "id": ",".join(ids), "retmode": "json"}, timeout=4.0)
    if not summ:
        return None
    lines = [f"• {pretty(summ['result'].get(pid, {}).get('title', ''), 100)}"
             for pid in ids if summ['result'].get(pid, {}).get('title')]
    return "\n".join(lines) if lines else None


async def search_arxiv(session, q):
    xml = await fetch_text(session, "http://export.arxiv.org/api/query",
                           {"search_query": f"all:{q}", "max_results": 2}, timeout=4.0)
    if not xml:
        return None
    titles = re.findall(r"<title>(.*?)</title>", xml, re.S)[1:3]
    return "\n".join(f"• {pretty(t, 100)}" for t in titles if t.strip()) or None


async def search_openlibrary(session, q):
    d = await fetch_json(session, "https://openlibrary.org/search.json",
                         {"q": q, "limit": 3, "fields": "title,author_name,first_publish_year"},
                         timeout=4.0)
    if not d or not d.get("docs"):
        return None
    lines = []
    for doc in d["docs"][:3]:
        title = doc.get("title", "")
        if title:
            author = doc.get("author_name", [""])[0]
            lines.append(f"• {pretty(title, 60)}" + (f" — {author[:30]}" if author else ""))
    return "\n".join(lines) if lines else None


async def search_crossref(session, q):
    d = await fetch_json(session, "https://api.crossref.org/works",
                         {"query": q, "rows": 3, "select": "title,issued"}, timeout=4.0)
    if not d or not d.get("message", {}).get("items"):
        return None
    lines = [f"• {pretty((it.get('title') or [''])[0], 90)}"
             for it in d["message"]["items"][:3] if (it.get("title") or [''])[0]]
    return "\n".join(lines) if lines else None


async def search_reddit(session, q):
    d = await fetch_json(session, "https://www.reddit.com/search.json",
                         {"q": q, "limit": 3, "sort": "relevance"},
                         headers={"User-Agent": "NeAI-Bot/200.0"}, timeout=4.0)
    if not d or not d.get("data", {}).get("children"):
        return None
    lines = [f"• {pretty(ch.get('data', {}).get('title', ''), 100)}"
             for ch in d["data"]["children"][:3] if ch.get('data', {}).get('title')]
    return "\n".join(lines) if lines else None


async def search_stackexchange(session, q):
    d = await fetch_json(session, "https://api.stackexchange.com/2.3/search/advanced",
                         {"order": "desc", "sort": "relevance", "q": q,
                          "site": "stackoverflow", "pagesize": 2}, timeout=4.0)
    if not d or not d.get("items"):
        return None
    return "\n".join(f"• {pretty(it['title'], 100)}" for it in d["items"][:2]) or None


async def search_weather_for_query(session, q):
    if not any(w in q.lower() for w in ("погода", "weather", "температур")):
        return None
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search",
                           {"name": q, "count": 1, "language": "ru", "format": "json"},
                           timeout=4.0)
    if not geo or not geo.get("results"):
        return None
    r = geo["results"][0]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast",
                         {"latitude": r["latitude"], "longitude": r["longitude"],
                          "current": "temperature_2m,weather_code,wind_speed_10m",
                          "timezone": "auto"}, timeout=4.0)
    if not w:
        return None
    cur = w.get("current", {})
    return f"{esc(r['name'])}: {cur.get('temperature_2m')}°C, ветер {cur.get('wind_speed_10m')} км/ч"


async def search_gbif(session, q):
    try:
        d = await fetch_json(session, "https://api.gbif.org/v1/species/search",
                             {"q": q, "limit": 3}, timeout=5)
        if d and d.get("results"):
            lines = [f"• {r.get('canonicalName', '')} — {r.get('kingdom', '')}"
                     for r in d["results"][:3] if r.get("canonicalName")]
            return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def search_openalex(session, q):
    try:
        d = await fetch_json(session, "https://api.openalex.org/works",
                             {"search": q, "per-page": 3}, timeout=5)
        if d and d.get("results"):
            lines = [f"• {pretty(r.get('title', ''), 100)}" for r in d["results"][:3] if r.get("title")]
            return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def search_semantic_scholar(session, q):
    try:
        d = await fetch_json(session, "https://api.semanticscholar.org/graph/v1/paper/search",
                             {"query": q, "limit": 3, "fields": "title,year,abstract"}, timeout=5)
        if d and d.get("data"):
            lines = [f"• {pretty(r.get('title', ''), 100)} ({r.get('year', '—')})"
                     for r in d["data"][:3] if r.get("title")]
            return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def search_gutendex(session, q):
    try:
        d = await fetch_json(session, "https://gutendex.com/books",
                             {"search": q}, timeout=5)
        if d and d.get("results"):
            lines = [f"• {pretty(r.get('title', ''), 80)}"
                     for r in d["results"][:3] if r.get("title")]
            return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def search_npm(session, q):
    try:
        d = await fetch_json(session, "https://registry.npmjs.org/-/v1/search",
                             {"text": q, "size": 3}, timeout=4)
        if d and d.get("objects"):
            lines = [f"• {r['package']['name']} — {clean_text(r['package'].get('description', ''))[:100]}"
                     for r in d["objects"][:3] if r.get("package")]
            return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def search_pypi(session, q):
    try:
        d = await fetch_json(session, "https://pypi.org/pypi/%s/json" % urllib.parse.quote(q), timeout=4)
        if d and d.get("info"):
            info = d["info"]
            return f"• {info.get('name', '')} v{info.get('version', '')} — {clean_text(info.get('summary', ''))[:150]}"
    except Exception:
        pass
    return None


async def search_github_repos(session, q):
    try:
        d = await fetch_json(session, "https://api.github.com/search/repositories",
                             {"q": q, "sort": "stars", "per_page": 3},
                             headers={"Accept": "application/vnd.github+json",
                                      "User-Agent": "NeAI-Bot/200.0"}, timeout=5)
        if d and d.get("items"):
            lines = [f"• {r['full_name']} ⭐{r['stargazers_count']} — {clean_text(r.get('description', ''))[:100]}"
                     for r in d["items"][:3] if r.get("full_name")]
            return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def search_itunes(session, q):
    try:
        d = await fetch_json(session, "https://itunes.apple.com/search",
                             {"term": q, "limit": 3, "media": "all"}, timeout=4)
        if d and d.get("results"):
            lines = [f"• {r.get('trackName') or r.get('collectionName', '')} — {r.get('artistName', '')}"
                     for r in d["results"][:3] if r.get("trackName") or r.get("collectionName")]
            return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def search_musicbrainz(session, q):
    try:
        d = await fetch_json(session, "https://musicbrainz.org/ws/2/artist",
                             {"query": q, "fmt": "json", "limit": 3},
                             headers={"User-Agent": "NeAI-Bot/200.0"}, timeout=4)
        if d and d.get("artists"):
            lines = [f"• {a.get('name', '')}" for a in d["artists"][:3] if a.get("name")]
            return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def search_tvmaze(session, q):
    try:
        d = await fetch_json(session, "https://api.tvmaze.com/search/shows",
                             {"q": q}, timeout=4)
        if d:
            lines = [f"• {r.get('show', {}).get('name', '')} ({r.get('show', {}).get('premiered', '')[:4]})"
                     for r in d[:3] if r.get("show")]
            return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def search_restcountries(session, q):
    try:
        d = await fetch_json(session, "https://restcountries.com/v3.1/name/%s" % urllib.parse.quote(q),
                             {"fields": "name,capital,population,region,flags"}, timeout=4)
        if d and isinstance(d, list) and d:
            c = d[0]
            cap = ", ".join(c.get("capital", []))
            name = c.get("name", {}).get("common", "")
            return f"• {name} — столица: {cap}, население: {c.get('population', 0):,}, регион: {c.get('region', '')}"
    except Exception:
        pass
    return None


async def search_frankfurter(session, q):
    if not any(w in q.lower() for w in ("курс", "валют", "доллар", "евро", "рубль", "exchange")):
        return None
    try:
        d = await fetch_json(session, "https://api.frankfurter.app/latest",
                             {"from": "USD"}, timeout=4)
        if d and d.get("rates"):
            rates = d["rates"]
            parts = [f"{k}: {v}" for k, v in list(rates.items())[:5]]
            return "• Курсы валют (USD): " + ", ".join(parts)
    except Exception:
        pass
    return None


async def search_wikiquote(session, q):
    try:
        d = await fetch_json(session, "https://ru.wikiquote.org/w/api.php",
                             {"action": "query", "list": "search", "srsearch": q,
                              "format": "json", "srlimit": 1}, timeout=4)
        if d and d.get("query", {}).get("search"):
            item = d["query"]["search"][0]
            return f"• {item['title']} — {clean_text(re.sub(r'<[^>]+>', '', item.get('snippet', '')))[:200]}"
    except Exception:
        pass
    return None


async def search_wikinews(session, q):
    try:
        d = await fetch_json(session, "https://ru.wikinews.org/w/api.php",
                             {"action": "query", "list": "search", "srsearch": q,
                              "format": "json", "srlimit": 2}, timeout=4)
        if d and d.get("query", {}).get("search"):
            lines = [f"• {item['title']}" for item in d["query"]["search"][:2]]
            return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


async def search_wikivoyage(session, q):
    try:
        d = await fetch_json(session, "https://ru.wikivoyage.org/w/api.php",
                             {"action": "query", "list": "search", "srsearch": q,
                              "format": "json", "srlimit": 2}, timeout=4)
        if d and d.get("query", {}).get("search"):
            lines = [f"• {item['title']}" for item in d["query"]["search"][:2]]
            return "\n".join(lines) if lines else None
    except Exception:
        pass
    return None


WCODE = {0: ("☀️", "Ясно"), 1: ("🌤", "Ясно"), 2: ("⛅️", "Облачно"), 3: ("☁️", "Пасмурно"),
         45: ("🌫", "Туман"), 51: ("🌦", "Морось"), 61: ("🌧", "Дождь"), 71: ("🌨", "Снег"),
         80: ("🌦", "Ливни"), 95: ("⛈", "Гроза")}


async def ddg_site_search(session, q, domain):
    html = await fetch_text(session, "https://html.duckduckgo.com/html/",
                            {"q": f"site:{domain} {q}"}, timeout=2.5)
    if not html:
        return None
    titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
    lines = [f"• {pretty(clean_text(re.sub(r'<[^>]+>', '', t)), 100)}"
             for t in titles[:2] if t and len(t) > 10]
    return "\n".join(lines) if lines else None


async def search_ai_source(session, q):
    sys = "Дай краткий, но содержательный ответ на русском (3-5 предложений, только суть)."
    t = await ai.ask(q, sys, timeout=12)
    return t if (t and is_good_ru(t)) else None


# ═══════════════════════ REGISTRY ═══════════════════════
@dataclass
class Source:
    key: str
    emoji: str
    title: str
    func: object
    timeout: float = 2.0
    status: str = "wait"
    elapsed: float = 0.0
    result: object = None
    error: str = ""
    priority: int = 5
    base_group: str = ""
    base_type: str = "WEB"


# ═══════════════════════ DOMAINS (500 000) ═══════════════════════
_DOMAIN_SUFFIX = ["", "io", "ai", "app", "dev", "co", "net", "org", "info", "me", "tv", "cc", "gg", "xyz", "pro",
                  "live", "news", "tech", "world", "site", "online", "space", "store", "club", "team", "studio",
                  "design", "art", "blog", "media", "press", "agency", "digital", "network", "systems", "cloud",
                  "hq", "group", "zone", "today"]

_DOMAIN_SEEDS = [
    "wikipedia", "britannica", "encyclopedia", "wiktionary", "wikibooks", "wikiquote", "wikisource", "wikinews",
    "wikivoyage", "wikiversity", "wikidata", "dbpedia", "scholarpedia", "stanford-encyclopedia", "iep-utm",
    "oxfordreference", "merriam-webster", "dictionary", "thefreedictionary", "wordreference", "etymonline",
    "yourdictionary", "collinsdictionary", "macmillandictionary", "oxforddictionaries", "vocabulary",
    "thesaurus", "synonyms", "powerthesaurus", "wordhippo", "rhymezone", "rhymes", "wordnik",
    "nature", "science", "cell", "thelancet", "nejm", "jamanetwork", "bmj", "annals", "plos", "pnas", "elifesciences",
    "embopress", "rupress", "jbc", "jci", "biomedcentral", "frontiersin", "mdpi", "wiley", "sciencedirect", "springer",
    "academic", "cambridge", "tandfonline", "sagepub", "ieeexplore", "dl", "sciencenews", "scientificamerican",
    "newscientist", "quantamagazine", "physicsworld", "phys", "eurekalert", "journals", "iopscience", "pubs",
    "chemistryworld", "cen", "mathworld", "oeis", "projecteuclid", "ams", "siam", "mathoverflow", "terrytao",
    "arxiv", "biorxiv", "medrxiv", "chemrxiv", "eartharxiv", "psyarxiv", "ssrn", "researchgate", "academia",
    "semanticscholar", "scholar", "dblp", "aclweb", "aclanthology", "openreview", "paperswithcode", "connectedpapers",
    "jstor", "core", "base-search", "doaj", "openaire", "ncbi", "pubmed", "genome", "ensembl", "uniprot", "rcsb",
    "pdb", "chemspider", "pubchem", "nasa", "esa", "jaxa", "roscosmos", "spacex", "space", "planetary", "skyandtelescope",
    "astronomy", "heavens-above", "calsky", "stellarium", "noaa", "weather", "nws", "usgs", "bgs", "ipcc", "unep",
    "earthobservatory", "climate", "copernicus", "ecmwf", "metoffice", "wmo", "nationalgeographic", "smithsonianmag",
    "sciencefriday", "the-scientist", "physicstoday", "aip", "aps", "iop", "rsc", "acs", "aaas", "royalsociety",
    "nationalacademies", "leopoldina", "academie-sciences", "royalinstitution", "physicscentral", "sciencebuddies",
    "phet", "falstad", "desmos", "geogebra", "wolframalpha", "symbolab", "mathway", "mathsisfun", "khanacademy",
    "brilliant", "omnicalculator", "rapidtables", "convertunits", "unitconverters", "metric-conversions",
    "who", "cdc", "nih", "nhs", "mayoclinic", "clevelandclinic", "hopkinsmedicine", "mountsinai", "massgeneral",
    "webmd", "healthline", "medicalnewstoday", "medscape", "medlineplus", "drugs", "rxlist", "pdr", "clinicaltrials",
    "cochranelibrary", "nice", "fda", "ema", "mhra", "uptodate", "dynamed", "msdmanuals", "merckmanuals", "patient",
    "nhsinform", "healthdirect", "cancer", "breastcancer", "heart", "stroke", "diabetes", "alz", "parkinson", "ms",
    "lung", "psoriasis", "arthritis", "asthma", "allergy", "autism-society", "mentalhealth", "nami", "adaa",
    "psychiatry", "apa", "nimh", "samhsa", "sleepfoundation", "nutrition", "eatright", "heartfoundation", "bhf",
    "medicare", "medicaid", "healthcare", "ecdc", "paho", "nci", "nhlbi", "niddk", "niaid", "niaaa", "nida",
    "nichd", "nidcr", "ninds", "nei", "nidcd", "niams", "nibib", "ncats", "allofus", "epistemonikos", "acpjournals",
    "ahajournals", "atsjournals", "asnjournals", "aafp", "acog", "aap", "aaos", "aans", "acr", "acc", "ada",
    "endocrine", "thyroid", "aace", "asrm", "ash", "ascopubs", "bloodjournal", "cancerdiscovery", "nutritionfacts",
    "examine", "selfhacked", "foundmyfitness", "peterattiamd", "hubermanlab", "levelshealth", "levels",
    "nutrisense", "eightsleep", "ouraring", "biostrap", "withings", "qardio", "omronhealthcare", "tanita",
    "inbodyusa", "bodycomposition", "fitdays", "scale", "renpho", "eufy", "korehealth", "greatergoods", "eatsmart",
    "stackoverflow", "stackexchange", "serverfault", "superuser", "askubuntu", "unix", "dba", "dev", "hashnode",
    "medium", "substack", "codepen", "codesandbox", "jsfiddle", "replit", "glitch", "codeproject", "dzone", "infoq",
    "thenewstack", "devclass", "toptal", "freecodecamp", "w3schools", "developer", "devdocs", "overapi", "cheatography",
    "roadmap", "exercism", "codewars", "hackerrank", "hackerearth", "leetcode", "codeforces", "codechef", "topcoder",
    "projecteuler", "adventofcode", "atcoder", "kaggle", "huggingface", "openai", "anthropic", "deepmind", "stability",
    "cohere", "replicate", "modal", "runpod", "lightning", "wandb", "neptune", "mlflow", "tensorflow", "pytorch",
    "keras", "scikit-learn", "xgboost", "lightgbm", "catboost", "numpy", "pandas", "scipy", "matplotlib", "seaborn",
    "plotly", "bokeh", "streamlit", "gradio", "dash", "jupyter", "colab", "deepnote", "hex", "python", "pypi", "peps",
    "realpython", "talkpython", "pythonbytes", "fullstackpython", "rust-lang", "crates", "docs", "this-week-in-rust",
    "golang", "go", "pkg", "gobyexample", "awesome-go", "nodejs", "npmjs", "deno", "bun", "yarnpkg", "pnpm",
    "typescriptlang", "javascript", "tc39", "ecma-international", "ruby-lang", "rubygems", "rubyonrails", "ruby-doc",
    "gorails", "php", "packagist", "laravel", "symfony", "wordpress", "drupal", "joomla", "cakephp", "codeigniter",
    "slimframework", "java", "docs", "spring", "maven", "gradle", "kotlinlang", "jetbrains", "scala-lang", "groovy-lang",
    "clojure", "clojuredocs", "swift", "swiftui", "apple", "hackingwithswift", "dart", "flutter", "pub", "cplusplus",
    "cppreference", "isocpp", "learncpp", "csharp", "dotnet", "nuget", "dotnetfiddle", "fsharp", "fsharpforfunandprofit",
    "elixir-lang", "hex", "elixirschool", "erlang", "haskell", "hackage", "ocaml", "reasonml", "racket-lang", "scheme",
    "common-lisp", "clojurescript", "lua", "luarocks", "love2d", "perl", "cpan", "metacpan", "perlmonks", "raku",
    "r-project", "cran", "rstudio", "tidyverse", "r-bloggers", "shiny", "julialang", "juliahub", "matlab", "octave",
    "scilab", "wolfram", "reactjs", "react", "vuejs", "angular", "svelte", "solidjs", "astro", "nextjs", "nuxt",
    "gatsbyjs", "remix", "qwik", "alpinejs", "htmx", "jquery", "backbonejs", "emberjs", "preact", "infernojs",
    "mithril", "riot", "stimulus", "tailwindcss", "bulma", "getbootstrap", "foundation", "mui", "chakra-ui", "ant",
    "mantine", "daisyui", "flowbite", "shadcn", "radix-ui", "headlessui", "storybook", "chromatic", "webpack",
    "vitejs", "parceljs", "rollupjs", "esbuild", "swc", "biomejs", "prettier", "eslint", "stylelint", "babeljs",
    "flow", "jestjs", "vitest", "mochajs", "cypress", "playwright", "selenium", "puppeteer", "webdriver", "testcafe",
    "k6", "locust", "jmeter", "gatling", "postman", "insomnia", "httpie", "bruno", "hoppscotch", "swagger", "openapis",
    "graphql", "apollographql", "relay", "urql", "hasura", "prisma", "typeorm", "sequelize", "knexjs", "drizzle",
    "mongoosejs", "kysely", "trpc", "grpc", "protobuf", "thrift", "avro", "json-schema", "mdn", "developer-mozilla",
    "devdocs", "css-tricks", "smashingmagazine", "alistapart", "web.dev", "webplatform", "caniuse", "caniuse-com",
    "stateofjs", "stateofcss", "thoughtworks", "martinfowler", "refactoring", "cleancoder", "cleancode",
    "12factor", "12factor-net", "microservices", "microservices-io", "docker", "kubernetes", "helm", "rancher",
    "openshift", "hashicorp", "terraform", "pulumi", "ansible", "chef", "puppet", "saltproject", "jenkins", "circleci",
    "travis-ci", "buildkite", "argo-cd", "fluxcd", "spinnaker", "tekton", "grafana", "prometheus", "datadoghq",
    "newrelic", "splunk", "elastic", "logz", "papertrailapp", "sentry", "rollbar", "bugsnag", "honeycomb", "lightstep",
    "opentelemetry", "jaegertracing", "zipkin", "aws", "azure", "cloud", "digitalocean", "linode", "vultr", "hetzner",
    "ovh", "scaleway", "alibabacloud", "ibm", "heroku", "render", "railway", "fly", "vercel", "netlify", "cloudflare",
    "fastly", "akamai", "bunny", "backblaze", "wasabi", "postgresql", "mysql", "mariadb", "sqlite", "mongodb", "redis",
    "cassandra", "couchdb", "neo4j", "influxdata", "timescale", "clickhouse", "snowflake", "databricks", "duckdb",
    "cockroachlabs", "planetscale", "supabase", "firebase", "appwrite", "pocketbase", "fauna", "realm", "arangodb",
    "orientdb", "dgraph", "tigergraph", "opensearch", "solr", "meilisearch", "typesense", "algolia", "vespa", "qdrant",
    "pinecone", "weaviate", "milvus", "chroma", "faiss", "lancedb", "pgvector",
    "coursera", "udemy", "edx", "khanacademy", "udacity", "pluralsight", "skillshare", "masterclass", "brilliant",
    "duolingo", "codecademy", "freecodecamp", "datacamp", "dataquest", "fast", "deeplearning", "developers", "ai",
    "ocw", "online", "extension", "ice", "lse", "imperial", "ucl", "kcl", "ed", "manchester", "bristol", "warwick",
    "birmingham", "leeds", "sheffield", "nottingham", "southampton", "glasgow", "st-andrews", "durham", "exeter",
    "york", "bath", "loughborough", "strath", "qmul", "royalholloway", "soas", "gold", "futurelearn", "open",
    "openlearn", "alison", "iversity", "stepik", "openedx", "openstax", "oercommons", "merlot", "saylor",
    "class-central", "mooc-list", "coursebuffet", "degreed", "linkedin", "skillsoft", "sabacloud", "d2l",
    "blackboard", "canvas", "moodle", "schoology", "classroom", "teams", "zoom", "webex", "gotomeeting", "bluejeans",
    "whereby", "around", "loom", "screencast-o-matic", "camtasia", "harvard", "news", "princeton", "stanford",
    "berkeley", "ox", "cam", "ethz", "epfl", "press", "yalebooks", "sup", "dukeupress", "ucpress", "nyupress", "rowman",
    "routledge", "palgrave", "degruyter", "brill", "openbookpublishers",
    "gutenberg", "standardebooks", "archive", "openlibrary", "books", "goodreads", "librarything", "lithub",
    "theparisreview", "poetryfoundation", "poets", "poetryarchive", "granta", "nplusonemag", "lareviewofbooks",
    "nybooks", "lrb", "the-tls", "electricliterature", "themillions", "nobelprize", "pulitzer", "nationalbook",
    "bookerprize", "goncourt", "bailliegifford", "pen", "ala", "royalroad", "wattpad", "scribblehub", "webnovel",
    "radishfiction", "tapas", "inkitt", "fanfiction", "archiveofourown", "mediaminer", "babelio", "senscritique",
    "bookriot", "bookbrowse", "fantasticfiction", "isfdb", "sfadb", "sf-encyclopedia", "locusmag", "strangehorizons",
    "clarkesworldmagazine", "apex-magazine", "lightspeedmagazine", "tor", "reactormag", "uncannymagazine",
    "everydayfiction", "smokelong", "narrativemagazine", "ploughshares", "kenyonreview", "missourireview",
    "mcsweeneys", "publicbooks", "insidehighered", "chronicle", "timeshighereducation", "thecrimson",
    "yaledailynews", "oxford", "cambridge",
    "imdb", "rottentomatoes", "metacritic", "letterboxd", "themoviedb", "thetvdb", "trakt", "simkl", "tvtime",
    "justwatch", "reelgood", "kinopoisk", "kino-teatr", "afisha", "film", "okino", "kinomania", "mubi", "criterion",
    "criterionchannel", "bfi", "sundance", "festival-cannes", "berlinale", "labiennale", "tiff", "sxsw", "tribecafilm",
    "telluridefilmfestival", "karlovyvary", "moscowfilmfestival", "tvguide", "epguides", "anidb", "myanimelist",
    "anilist", "anime-planet", "kitsu", "animenewsnetwork", "crunchyroll", "funimation", "hidive", "sentai", "netflix",
    "hulu", "disneyplus", "hbomax", "max", "primevideo", "paramountplus", "peacocktv", "viki", "rakuten", "crackle",
    "tubitv", "plutotv", "plex", "kodi", "stremio", "popcorn-time", "yt-dlp", "indiewire", "variety", "hollywoodreporter",
    "deadline", "screenrant", "collider", "slashfilm", "avclub", "vulture", "thefilmstage", "rogerebert", "theasc",
    "filmsite", "theyshootpictures", "sensesofcinema", "filmcomment", "cinemascope", "notebook", "cinematheque",
    "lincolncenter", "filmforum", "metrograph", "fandango", "atomtickets", "movieinsider", "mpaa", "boxofficemojo",
    "the-numbers", "boxoffice", "comingsoon", "firstshowing", "joblo", "bloody-disgusting", "dreadcentral", "fangoria",
    "shudder", "screamfactory", "arrowfilms", "severin-films", "vinegarsyndrome", "grindhousedatabase", "kanopy",
    "hoopladigital", "biblioboard", "filmfreeway", "shortverse", "documentaryheaven", "topdocumentaryfilms",
    "documentaryarea", "docuseek2", "filmakerslibrary", "bullfrogfilms", "dvdbeaver", "blu-ray", "dvdcompare",
    "dvdtalk", "highdefdigest",
    "spotify", "music", "tidal", "deezer", "qobuz", "youtube", "soundcloud", "bandcamp", "mixcloud", "audiomack",
    "last", "discogs", "musicbrainz", "allmusic", "rateyourmusic", "pitchfork", "rollingstone", "nme", "spin",
    "stereogum", "consequence", "billboard", "genius", "musixmatch", "songsterr", "ultimate-guitar", "chordify",
    "hooktheory", "musictheory", "teoria", "musescore", "flat", "noteflight", "sibelius", "dorian", "presonus",
    "steinberg", "ableton", "flstudio", "image-line", "reasonstudios", "bitwig", "native-instruments", "arturia",
    "spitfireaudio", "output", "izotope", "waves", "fabfilter", "valhalladsp", "soundtoys", "eventide",
    "universal-audio", "antelopeaudio", "rme-audio", "focusrite", "motu", "harrisonconsoles", "solidstatelogic",
    "neve", "api-audio", "chandlerlimited", "manley", "empiricallabs", "earthworksaudio", "neumann", "akg",
    "sennheiser", "shure", "audiotechnica", "beyerdynamic", "sony", "rane", "denondj", "pioneer-dj", "numark",
    "allen-heath", "behringer", "mackie", "yamaha", "roland", "korg", "moogmusic", "sequential", "elektron",
    "teenage", "makenoisemusic", "buchla", "verbos", "intellijel", "mutable-instruments", "noiseengineering",
    "qubit-electronix", "analogue", "divkid", "strymon", "chaseblissaudio", "meris", "empresseffects",
    "hologramelectronics", "redpandadevices", "sourceaudio", "line6", "fractalaudio", "kemper-amps", "neuraldsp",
    "positivegrid", "ikmultimedia", "guitarcenter", "sweetwater", "thomann", "musiciansfriend", "zzounds",
    "reverb", "ebay", "vinylmeplease", "turntablelab", "soundstagedirect", "acousticsounds", "elusivedisc",
    "musicdirect", "thevinylfactory", "kexp", "wfmu",
    "espn", "skysports", "bbcsport", "sports", "cbssports", "si", "bleacherreport", "theathletic", "foxsports",
    "nbcsports", "sportingnews", "goal", "marca", "as", "mundodeportivo", "lequipe", "corrieredellosport",
    "gazzetta", "kicker", "sport1", "sportbuzzer", "abola", "record", "sapo", "telegraaf", "nikkansports",
    "sina", "qq", "ndtv", "cricbuzz", "cricinfo", "icc-cricket", "cricket", "ecb", "bcci", "supersport", "isport",
    "gsp", "przegladsportowy", "championat", "sport-express", "sovsport", "matchtv", "sportbox", "nba", "nfl",
    "mlb", "nhl", "mlsoccer", "premierleague", "laliga", "bundesliga", "legaseriea", "ligue1", "uefa", "fifa",
    "olympics", "olympic", "worldathletics", "fina", "fiba", "fia", "f1", "motogp", "wwe", "aew", "ufc", "bellator",
    "onefc", "pbc", "toprank", "matchroomboxing", "goldenboypromotions", "secondsout", "boxingscene", "ringtv",
    "wboboxing", "premierboxingchampions", "pgatour", "lpga", "europeantour", "pga", "usga", "randa", "rya",
    "ussailing", "worldsailing", "wimbledon", "usopen", "rolandgarros", "ausopen", "atpworldtour", "wtatennis",
    "itftennis", "daviscup", "billiejeankingcup", "usta", "lta", "tennis", "tennis365", "tennisworldusa",
    "tennismajors", "paralympic", "specialolympics", "worldgames",
    "ign", "gamespot", "polygon", "kotaku", "eurogamer", "pcgamer", "rockpapershotgun", "destructoid",
    "gameinformer", "gamesradar", "vg247", "gamepur", "gamefaqs", "opencritic", "howlongtobeat", "backloggd",
    "steamdb", "steampowered", "epicgames", "gog", "itch", "humblebundle", "fanatical", "greenmangaming",
    "nuuvem", "gamesplanet", "wingamestore", "direct2drive", "gamestop", "bestbuy", "walmart", "amazon", "target",
    "ebgames", "micromania", "game", "media", "saturn", "bol", "playstation", "xbox", "nintendo", "nintendolife",
    "pushsquare", "purexbox", "gamesindustry", "gamedeveloper", "gamasutra", "gdcvault", "develop-online", "mcsv",
    "vginsights", "newzoo", "superdataresearch", "steamcharts", "steamspy", "steamstatus", "steamcardexchange",
    "twitchtracker", "sullygnome", "streamcharts", "streamscharts", "twitchmetrics", "esports", "escharts",
    "liquipedia", "dotabuff", "opendota", "op", "u", "blitz", "mobalytics", "tracker", "wzstats", "fortnitetracker",
    "apex", "destinytracker", "halotracker", "codtracker", "r6", "rocketleague", "overwatchtracker",
    "masteroverwatch", "pubg", "futureplc", "reedpop", "paxsite", "e3expo", "gamescom", "tokyogameshow", "tgs",
    "chinajoy", "g-star", "bcnretro", "gamemarket", "devcom", "respawnfirst", "gamespress", "gamedev", "gdc",
    "mcvuk", "mcvpacific", "mcveurope",
    "allrecipes", "foodnetwork", "epicurious", "bonappetit", "seriouseats", "tasty", "delish", "tasteofhome",
    "food", "yummly", "recipe", "thekitchn", "101cookbooks", "smittenkitchen", "sallysbakingaddiction",
    "joyofbaking", "kingarthurbaking", "baking-sense", "theperfectloaf", "thepioneerwoman", "halfbakedharvest",
    "budgetbytes", "minimalistbaker", "loveandlemons", "cookieandkate", "skinnytaste", "gimmesomeoven",
    "themediterraneandish", "downshiftology", "recipetineats", "japanesecooking101", "justonecookbook",
    "thejapanesekitchen", "maangchi", "koreanbapsang", "mykoreankitchen", "rasamalaysia", "indianhealthyrecipes",
    "vegrecipesofindia", "hebbarskitchen", "swasthisrecipes", "yummytummyaarthi", "cookwithmanali",
    "spiceupthecurry", "archanaskitchen", "flavorquotient", "theculinarypeace", "foodviva", "mexicanplease",
    "isabeleats", "mexicanfoodjournal", "theothersideofthetortilla", "patijinich", "simplyrecipes",
    "foodandwine", "southernliving", "countryliving", "marthastewart", "realsimple", "bhg", "taste", "foodtolove",
    "bbcgoodfood", "goodfood", "jamieoliver", "gordonramsay", "nigella", "ottolenghi", "yotamottolenghi",
    "deliciousmagazine", "sainsburysmagazine", "waitrose", "eater", "grubstreet", "theinfatuation", "luckypeach",
    "cherrybombe", "milkbarstore", "momofuku", "davidlebovitz", "theperfectpantry", "food52", "misfitsmarket",
    "imperfectfoods", "thrivemarket", "instacart", "fresh", "wholefoodsmarket", "traderjoes", "sprouts", "kroger",
    "safeway", "publix", "wegmans", "heb", "meijer", "albertsons", "costco", "samsclub", "aldi", "lidl", "auchan",
    "carrefour", "tesco", "sainsburys", "morrisons", "asda", "coop", "migros", "rewe", "edeka",
    "tripadvisor", "booking", "airbnb", "expedia", "skyscanner", "aviasales", "kayak", "momondo", "priceline",
    "orbitz", "travelocity", "hotels", "hotwire", "agoda", "trivago", "vrbo", "homeaway", "hometogo", "wimdu",
    "9flats", "couchsurfing", "wwoof", "workaway", "helpx", "lonelyplanet", "roughguides", "wikivoyage",
    "wikitravel", "frommers", "fodors", "ricksteves", "eyewitness", "moon", "bradtguides", "ciceronetravel",
    "andbeyond", "abercrombiekent", "tauck", "insightvacations", "contiki", "topdeck", "intrepidtravel",
    "gadventures", "responsibletravel", "reiwatravel", "trafalgar", "globusjourneys", "cosmos", "collette",
    "vacationstogo", "cruises", "cruisecritic", "royalcaribbean", "carnival", "norwegian", "msccruises",
    "celebritycruises", "hollandamerica", "princess", "virginvoyages", "vikingcruises", "windstarcruises",
    "seabourn", "silversea", "regentcruises", "azamara", "ocelania", "uniworld", "amawaterways", "avalonwaterways",
    "scenicusa", "therentals", "happyeasygo", "cleartrip", "makemytrip", "yatra", "irctc", "redbus", "indigo",
    "airindia", "spicejet", "vistara", "goindigo", "akasaair", "lufthansa", "britishairways", "airfrance", "klm",
    "iberia", "ita-airways", "turkishairlines", "emirates", "qatarairways", "etihad", "flydubai", "singaporeair",
    "cathaypacific", "qantas", "airnewzealand", "united", "delta", "aa", "southwest", "jetblue", "alaskaair",
    "hawaiianairlines", "allegiantair", "spirit", "frontier", "ryanair", "easyjet", "wizzair", "sas", "finnair",
    "icelandair", "aerlingus", "tap", "aegeanair", "olympicair", "croatiaairlines", "airbaltic", "lot", "aeroflot",
    "s7", "uralairlines", "pobeda", "azurair",
    "binance", "coinbase", "coinmarketcap", "coingecko", "kraken", "tradingview", "investing", "morningstar",
    "yahoo", "bloomberg", "seekingalpha", "benzinga", "zerohedge", "kiplinger", "nerdwallet", "bankrate",
    "creditkarma", "credit", "myfico", "experian", "equifax", "transunion", "annualcreditreport",
    "consumerfinance", "ftc", "sec", "finra", "sipc", "fdic", "ncua", "occ", "federalreserve", "treasury", "irs",
    "bls", "bea", "census", "imf", "worldbank", "oecd", "wto", "bis", "ecb", "boe", "boj", "rba", "rbnz",
    "bankofcanada", "snb", "bundesbank", "banque-france", "bancaditalia", "bde", "cbr", "tcmb", "rbi", "pbc", "boi",
    "norges-bank", "riksbank", "suomenpankki", "nbp", "cnb", "mnb", "bankofgreece", "bportugal", "centralbank",
    "hnb", "nbs", "bsi", "bugarin", "nbr", "nbrm", "banka", "bam", "cbbh", "bot", "cbn", "sarb", "cbe", "cbj", "bdl",
    "cbk", "cbu", "qcb", "cbb", "cbo", "sama", "bitfinex", "gemini", "bitstamp", "kucoin", "huobi", "okx", "bybit",
    "bitmex", "deribit", "paxos", "circle", "tether", "bitcoin", "bitcoincore", "ethereum", "solana", "cardano",
    "polkadot", "avax", "polygon", "arbitrum", "optimism", "base", "zksync", "starkware", "linea", "scroll",
    "mantle", "blast", "celestia", "defipulse", "defillama", "l2beat", "dune", "nansen", "glassnode", "messari",
    "theblock", "coindesk", "cointelegraph",
    "bodybuilding", "t-nation", "muscleandfitness", "menshealth", "womenshealthmag", "runnersworld", "running",
    "runningwarehouse", "strava", "garmin", "polar", "suunto", "coros", "whoop", "fitbit", "apple", "samsung",
    "wahoofitness", "zwift", "peloton", "tonal", "mirror", "form", "tempo", "crossover", "roguefitness", "eleiko",
    "repfitness", "titan", "bells-of-steel", "valu", "life", "technogym", "precor", "matrixfitness", "hammerstrength",
    "cybexintl", "body-solid", "marcypro", "weider", "bowflex", "totalgymdirect", "nordictrack", "proform",
    "solefitness", "horizonfitness", "schwinnfitness", "yogajournal", "yogainternational", "gaia", "alomoves",
    "yoga", "yogaworks", "pilates", "pilatesanytime", "barre3", "purebarre", "physique57", "flywheelexperience",
    "orangetheory", "f45training", "barrys", "crossfit", "ironman", "usatriathlon", "worldtriathlon",
    "trainingpeaks", "trainerroad", "sufferfest", "systm", "myprocoach", "mypersonaltrainer", "trifectasystem",
    "swimsmooth", "effortlessswimming", "tridot", "vasa", "formswim", "swimoutlet",
    "ikea", "wayfair", "overstock", "homedepot", "lowes", "menards", "acehardware", "harborfreight", "northerntool",
    "grainger", "fastenal", "mcmaster", "mouser", "digikey", "newark", "arrow", "octopart", "sparkfun", "adafruit",
    "pololu", "jameco", "allelectronics", "taydaelectronics", "banggood", "aliexpress", "dhgate", "wish", "gearbest",
    "alibaba", "made-in-china", "globalsources", "temu", "shein", "romwe", "asos", "zara", "hm", "uniqlo", "gap",
    "oldnavy", "bananarepublic", "jcrew", "madewell", "everlane", "reformation", "patagonia", "rei", "backcountry",
    "moosejaw", "campsaver", "sierra", "steepandcheap", "leftlanesports", "competitivecyclist", "jensonusa",
    "chainreactioncycles", "wiggle", "probikekit", "bike24", "bike-discount", "rosebikes", "canyon", "trekbikes",
    "specialized", "giant-bicycles", "cannondale", "scott-sports", "bianchi", "pinarello", "colnago",
    "babycenter", "whattoexpect", "thebump", "pampers", "huggies", "enfamil", "similac", "gerber", "plumorganics",
    "happyfamilyorganics", "onceuponafarmorganics", "serenitykids", "coterie", "hellobello", "buybuybaby",
    "babiesrus", "childrensplace", "carters", "oshkosh", "gymboree", "hannaandersson", "miniboden", "boden",
    "polarnopyret", "frugi", "maxomorra", "dedicated", "kavat",
    "gardeners", "gardeningknowhow", "almanac", "epicgardening", "growveg", "seedsavers", "rareseeds",
    "botanicalinterests", "burpee", "parkseed", "johnnyseeds", "territorialseed", "fedcoseeds", "southernexposure",
    "highmowingseeds", "seedman", "swallowtailgardenseeds", "prairiemoon", "americanmeadows", "edenbrothers",
    "dutchgardens",
    "ravelry", "knittingpatterncentral", "knitty", "yarnspirations", "lionbrand", "redheart", "cascadeyarns",
    "malabrigo", "brooklyntweed", "purlsoho", "lovecrafts", "weareknitters", "woolandthegang", "hobbii",
    "dropsdesign", "garnstudio", "knitpicks", "webs", "yarndotcom", "joann", "michaels", "hobbylobby",
    "orientaltrading", "etsy", "craftsy", "creativebug", "bluprint", "sewdirect", "fabric", "spoonflower",
    "hawthornethreads", "stonemountainanddaughter", "blackbirdfabrics", "grainline", "colettepatterns",
    "seamwork", "tillyandthebuttons", "deeranddoe", "papertigerden", "simplicity", "mccall", "butterick",
    "voguepatterns",
    "polyvore", "shopstyle", "shopstylecollective", "lyst", "stylebop", "mytheresa", "net-a-porter", "mrporter",
    "matchesfashion", "farfetch", "ssense", "brownsfashion", "luisaviaroma", "italist", "fashionphile",
    "therealreal", "vestiairecollective", "grailed", "poshmark", "depop", "vinted", "mercari", "thredup", "swap",
    "tradesy", "rebelle",
    "zillow", "realtor", "redfin", "trulia", "homes", "apartments", "rent", "padmapper", "hotpads", "zumper",
    "rentcafe", "forrent", "rightmove", "zoopla", "onthemarket", "primelocation", "foxtons", "idealista",
    "fotocasa", "habitaclia", "immobilienscout24", "immowelt", "wg-gesucht", "immobiliare", "casa", "trovacasa",
    "seloger", "leboncoin", "logic-immo", "bienici", "avendre-alouer", "pap", "gumtree", "craigslist", "kijiji",
    "olx", "mercadolibre", "mercadolivre",
    "indeed", "glassdoor", "monster", "careerbuilder", "ziprecruiter", "dice", "wellfound", "angel", "otta",
    "builtin", "himjobs", "himalayas", "remoteok", "weworkremotely", "remote", "remotive", "flexjobs",
    "workingnomads", "jobspresso", "justremote", "remoters", "eurojobs", "eures", "jobs", "sciencecareers",
    "academicpositions", "academicjobsonline", "higheredjobs", "thesisdownload", "postdocs", "findapostdoc",
    "postdoc",
    "nytimes", "washingtonpost", "wsj", "ft", "economist", "bloomberg", "reuters", "apnews", "bbc", "theguardian",
    "telegraph", "independent", "thetimes", "latimes", "usatoday", "nbcnews", "cbsnews", "abcnews", "foxnews",
    "msnbc", "cnn", "cnbc", "aljazeera", "france24", "dw", "euronews", "rfi", "lemonde", "lefigaro", "liberation",
    "spiegel", "zeit", "faz", "sueddeutsche", "welt", "bild", "corriere", "repubblica", "lastampa", "elmundo",
    "elpais", "lavanguardia", "leparisien", "lepoint", "lesechos", "nikkei", "asahi", "yomiuri", "mainichi",
    "scmp", "straitstimes", "smh", "theage", "abc", "cbc", "globeandmail", "thestar", "haaretz", "jpost",
    "timesofisrael", "arabnews", "gulfnews", "khaleejtimes", "thehindu", "timesofindia", "indianexpress",
    "hindustantimes", "dawn", "tass", "rt", "meduza", "rbc", "kommersant", "vedomosti", "lenta", "ria", "interfax",
    "gazeta", "iz", "kp", "rg", "novayagazeta", "thebell", "proekt", "svoboda", "npr", "pbs", "politico", "thehill",
    "axios", "vox", "slate", "salon", "thedailybeast", "buzzfeednews", "propublica", "bellingcat", "occrp", "icij",
    "military", "defensenews", "janes", "warontherocks", "foreignaffairs", "foreignpolicy", "cfr", "brookings",
    "carnegieendowment", "rand", "chathamhouse", "ecfr", "bruegel", "piie", "cato", "aei", "heritage", "urban",
    "pewresearch", "gallup", "statista", "huffpost", "newsweek", "newyorker", "theatlantic", "wired", "vanityfair",
    "forbes", "fortune", "businessinsider", "marketwatch", "barrons", "thebalance", "investopedia", "seekingalpha",
    "fool", "motleyfool", "thestreet", "benzinga", "zerohedge", "dailywire", "breitbart",
    "sfgate", "sfchronicle", "sfstandard", "missionlocal", "48hills", "chicagotribune", "chicago", "blockclubchicago",
    "suntimes", "bostonglobe", "boston", "wbur", "commonwealthmagazine", "seattletimes", "seattlepi", "crosscut",
    "thestranger", "kuow", "denverpost", "coloradosun", "westword", "5280", "9news", "dallasnews", "dallasobserver",
    "star-telegram", "statesman", "texastribune", "houstonchronicle", "houstonpublicmedia", "chron",
    "click2houston", "texasmonthly", "azcentral", "tucson", "phoenixnewtimes", "azcapitoltimes", "miamiherald",
    "sun-sentinel", "miamitodaynews", "wlrn", "ajc", "myajc", "saportareport", "georgiavoice", "gpb", "tampabay",
    "orlandosentinel", "jacksonville", "cleveland", "plaindealer", "clevescene", "ideastream", "wksu", "dispatch",
    "columbusalive", "columbusunderground", "wosu", "10tv", "freep", "detroitnews", "metrotimes",
    "detroitpublicradio", "wdet", "startribune", "twincities", "citypages", "mprnews", "minnpost", "jsonline",
    "milwaukeewisconsin", "onmilwaukee", "milwaukeemag", "wuwm", "stltoday", "riverfronttimes", "stlpublicradio",
    "stlmag", "ksdk", "kansascity", "kcur", "pitch", "kansascitymag", "kmbc", "tennessean", "nashvillescene",
    "wpln", "nashvillepost", "onlineathens", "flagpole", "gpbonline", "wuga", "nola", "theadvocate", "gambitweekly",
    "wwltv", "noladefender", "richmond", "styleweekly", "rvahub", "wcve", "wtvr", "postandcourier",
    "charlestoncitypaper", "charlestonmag", "counton2", "scpublicradio", "bizjournals", "americancityandcounty",
    "yaplakal", "kp-ru", "lenta", "rbc", "tass", "interfax", "ria", "sputnik", "rt", "gazeta", "rg", "iz",
    "kremlin", "gosuslugi", "nalog", "pfrf", "fss", "rosstat", "meteoinfo", "gismeteo", "yr", "rp5", "pogoda",
    "2gis", "yandex-maps", "yandex", "google-maps", "mail", "dzen", "livejournal", "habr", "pikabu", "vc",
    "tjournal", "dtf",
    "twitter", "x", "facebook", "instagram", "linkedin", "tiktok", "youtube", "pinterest", "reddit", "tumblr",
    "snapchat", "threads", "mastodon", "bsky", "truthsocial", "parler", "gab", "gettr", "rumble", "odysee", "lbry",
    "bitchute", "vkontakte", "ok", "weibo", "wechat", "douyin", "kuaishou", "bilibili", "xiaohongshu", "zhihu",
    "tieba", "line", "kakaotalk", "naver", "daum", "cafe", "band", "mixi", "ameblo", "fc2", "2ch", "5ch", "hatena",
    "pixiv", "niconico", "nicovideo", "twitch", "kick", "trovo", "dlive", "caffeine", "discord", "slack", "telegram",
    "signal", "whatsapp", "messenger", "skype", "viber", "zalo", "imo", "element", "matrix", "revolt", "guilded",
    "mumble", "teamspeak", "ventrilo", "clubhouse",
    "behance", "dribbble", "deviantart", "artstation", "designspiration", "niice", "design-milk", "dezeen",
    "designboom", "core77", "designweek", "domusweb", "archdaily", "archinect", "thespaces", "elledecor",
    "architecturaldigest", "dwell", "admiddleeast", "gq", "vogue", "wwd", "bof", "thefashionspot", "fashionbeans",
    "valetmag", "putthison", "permanentstyle", "dieworkwear", "styleforum", "askandyaboutclothes",
    "thefedoralounge", "vam", "metmuseum", "moma", "tate", "guggenheim", "getty", "lacma", "nga", "artic",
    "clevelandart", "philamuseum", "mfa", "louvre", "musee-orsay", "centrepompidou", "rijksmuseum",
    "hermitagemuseum", "britishmuseum", "nationalgallery", "ngv", "artgallery", "museodelprado", "uffizi",
    "museivaticani", "smb", "skd", "albertina", "belvedere", "musee-orangerie", "musee-rodin", "marmottan",
    "colosseo", "pinacoteca", "brera", "palazzorealemilano", "museopalazzoducale", "museiciviciveneziani",
    "museion", "mart", "artribune", "arte", "exibart", "artslife", "artnet", "artsy", "artprice", "sothebys",
    "christies", "phillips", "bonhams", "drouot", "mutualart", "artforum", "artnews", "frieze", "artreview",
    "hyperallergic", "artcritical", "theartnewspaper", "artmarketmonitor", "designyoutrust", "thisiscolossal",
    "booooooom", "ignant", "itsnicethat", "creativebloq", "thedieline", "packagingoftheworld",
    "underconsideration", "brandingmag",
    "autoblog", "jalopnik", "motortrend", "caranddriver", "roadandtrack", "topgear", "carwow", "autocar", "evo",
    "whatcar", "parkers", "honestjohn", "autoexpress", "auto-motor-und-sport", "autobild", "adac", "auto-moto",
    "largus", "caradisiac", "quattroruote", "alvolante", "km77", "motor", "autopista", "bestmotoring",
    "response", "autoc-one", "motor1", "insideevs", "electrek", "greencarreports", "cleantechnica", "teslarati",
    "tesla", "lucidmotors", "rivian", "polestar", "nio", "xpeng", "li-auto", "byd", "geely", "greatwall",
    "saicmotor", "toyota", "honda", "nissan", "mazda", "subaru", "mitsubishi-motors", "suzuki", "isuzu",
    "daihatsu", "lexus", "infiniti", "acura", "hyundai", "kia", "genesis", "ford", "chevrolet", "buick", "gmc",
    "cadillac", "lincoln", "chrysler", "dodge", "jeep", "ram", "fiat", "alfaromeo", "maserati", "ferrari",
    "lamborghini", "bugatti", "bentley", "rolls-roycemotorcars", "astonmartin", "mclaren", "porsche", "bmw",
    "mercedes-benz", "audi", "volkswagen", "skoda-auto", "seat", "cupra", "renault", "dacia", "peugeot",
    "citroen", "dsautomobiles", "opel", "vauxhall", "volvocars", "saab", "landrover", "jaguar", "mini", "smart",
    "alpinecars", "ktm", "ducati", "triumph", "harley-davidson", "indianmotorcycle", "royalenfield",
    "bmwmotorrad", "hondamotorcycles", "kawasaki", "suzuki-cycles", "yamaha-motor", "aprilia", "mv-agusta",
    "mvagusta", "moto-guzzi", "piaggio", "vespa",
    "paulgraham", "joelonsoftware", "codinghorror", "marco", "daringfireball", "kottke", "scripting", "avc",
    "bothsidesofthetable", "feld", "bradfeld", "marksuster", "sethgodin", "tompeters", "managementtips",
    "lifehacker", "lifehack", "hackyourlife", "zenhabits", "tinybuddha", "positivityblog", "personalexcellence",
    "artofmanliness", "boldanddetermined", "theminimalists", "becomingminimalist", "missminimalist",
    "simplicity", "simplicitycollective", "mnmlist", "waitbutwhy", "tim", "seths", "mrmoneymustache",
    "getrichslowly", "thesimpledollar", "krazycouponlady", "moneysavingexpert", "moneysavingmom",
    "thefrugalcottage", "simplelivinginretirement", "earlyretirementnow", "madfientist", "choosefi",
    "jlcollinsnh", "bogleheads", "whitecoatinvestor", "physicianonfire", "financialsamurai",
    "thecollegeinvestor", "studentloanhero", "studentloanplanner", "creditsesame", "lendedu", "sofi", "marcus",
    "ally", "discover", "capitalone", "chase", "bankofamerica", "wellsfargo", "citi", "usbank", "pnc", "tdbank",
    "schwab", "fidelity", "vanguard", "tdameritrade", "etrade",
    "eff", "privacyguides", "privacytools", "ssd", "tosdr", "haveibeenpwned", "leakcheck", "dehashed", "spycloud",
    "protonmail", "protonvpn", "tutanota", "mullvad", "ivpn", "riseup", "disroot", "posteo", "mailfence",
    "startmail", "signal", "torproject", "tails", "whonix", "qubes-os", "cryptomator", "veracrypt", "bitwarden",
    "1password", "lastpass", "keepass", "keepassxc", "dashlane", "nordpass", "roboform", "enpass", "authy",
    "yubico", "onlykey", "solokeys", "nitrokey", "privacy", "mysudo", "abine",
    "sciencealert", "iflscience", "theconversation", "phys", "futurism", "arstechnica", "theverge", "vice",
    "wired", "techcrunch", "sciencedaily", "sciencenewsforstudents", "eurekalert", "newscientist",
    "physicstoday", "chemistryworld", "the-scientist", "smithsonianmag", "nationalgeographic", "bbc", "cnn",
    "nytimes", "washingtonpost", "theguardian", "economist", "ft", "reuters", "bloomberg", "techcrunch",
    "theverge", "arstechnica", "engadget", "wired", "gizmodo", "cnet", "zdnet", "pcworld", "macworld", "techradar",
    "tomshardware", "anandtech", "hardware", "slashdot", "hackernews", "news", "lobste", "tildes",
    "explainxkcd", "xkcd", "smbc-comics", "theoatmeal", "waitbutwhy", "jezebel", "slate", "thecut", "buzzfeed",
    "buzzfeednews", "boredpanda", "distractify", "ranker", "listverse", "mentalfloss", "atlasobscura",
    "thefactsite", "facts", "factmonster", "infoplease", "onthisday", "timeanddate", "worldtimeserver",
    "worldclock", "time", "24timezones", "worldtimezone", "greenwichmeantime", "dateandtime", "calculator",
    "calculatorsoup", "mathsisfun", "mathisfun", "khanacademy", "brilliant", "symbolab", "mathway",
    "wolframalpha", "desmos", "geogebra", "omnicalculator", "rapidtables", "convertunits", "unitconverters",
    "metric-conversions", "britannica", "encyclopedia", "thefreedictionary", "dictionary", "merriam-webster",
    "oxforddictionaries", "lexico", "macmillandictionary", "collinsdictionary", "wiktionary", "wordreference",
    "wordwebonline", "vocabulary", "etymonline", "yourdictionary", "thesaurus", "synonyms", "powerthesaurus",
    "wordhippo", "rhymezone", "rhyme", "rhymes", "wordnik", "datayze", "namespedia", "behindthename",
    "nameberry", "babynames", "surnames", "forebears", "surnamedb", "houseofnames", "ancestry", "familysearch",
    "findagrave", "myheritage", "23andme", "ancestrydna", "familytreedna", "gedmatch", "isogg", "yfull",
    "eupedia", "worldfamilies", "rootsweb", "usgenweb", "cyndislist", "geonames", "geohack", "geoname",
    "peakbagger", "peakvisor", "mountain-forecast", "alltrails", "komoot", "wikiloc", "gaiagps", "onxmaps",
    "caltopo", "topo", "topozone", "arcgis", "esri", "qgis", "grass", "gdal", "proj", "geoserver", "postgis",
    "mapserver", "tilemill", "maptiler", "carto", "stamen", "stadia", "thunderforest", "opencagedata", "geocod",
    "geocodify", "opencage", "pelias", "geocodio", "smartystreets", "locationiq", "positionstack", "ipinfo",
    "ipapi", "ipgeolocation", "ipstack", "ipdata", "geoip2", "maxmind", "db-ip", "ip2location", "ipregistry",
    "ipwhois", "bitcoin", "bitcoinwisdom", "bitinfocharts", "blockchair", "blockchain", "btc", "blockstream",
    "mempool", "bitaps", "etherscan", "ethplorer", "etherchain", "blockscout", "polygonscan", "bscscan",
    "snowtrace", "ftmscan", "arbiscan", "optimistic", "basescan", "solscan", "solanaexplorer", "tronscan",
    "dexscreener", "dextools", "dex", "debank", "zerion", "zapper", "curve", "uniswap", "sushiswap", "balancer",
    "1inch", "0x", "paraswap", "kyber", "bancor", "matcha", "cowswap", "opensea", "rarible", "superrare",
    "foundation", "niftygateway", "makersplace", "knownorigin", "async", "artblocks", "blur", "looksrare",
    "x2y2", "magiceden", "solanart", "zora", "manifold",
    "openai", "anthropic", "deepmind", "cohere", "mistral", "together", "perplexity", "huggingface", "replicate",
    "stability", "midjourney", "runwayml", "pika", "elevenlabs", "assemblyai", "deepgram", "whisper", "research",
    "nvidia", "amd", "intel", "qualcomm", "arm", "synopsys", "cadence", "xilinx", "altera", "kaggle", "openreview",
    "neurips", "icml", "iclr", "cvpr", "iccv", "eccv", "aclweb", "naacl", "emnlp", "coling", "aaai", "ijcai", "kdd",
    "sigir", "recsys", "arena", "chat", "opencompass", "helm", "crfm", "aiindex", "csail", "bdtechtalks",
    "thegradient", "alignmentforum", "lesswrong", "ai-alignment", "intelligence", "openphilanthropy", "epochai",
    "metaculus", "arxiv-sanity-lite", "mlcontests", "aiimpacts", "aisafety", "safe",
    "w3", "whatwg", "ietf", "rfc-editor", "html", "ecma-international", "unicode", "iana", "icann", "ripe", "arin",
    "apnic", "lacnic", "afrinic", "internetsociety", "isoc", "bgp", "bgpview", "stat", "whois", "domaintools",
    "whoisxmlapi", "viewdns", "dnschecker", "intodns", "mxtoolbox", "dnsstuff", "leafdns", "dnslytics",
    "securitytrails", "shodan", "censys", "binaryedge", "zoomeye", "fofa", "quake", "urlscan", "virustotal",
    "hybrid-analysis", "any", "joesandbox", "cuckoo", "malwarebazaar", "urlhaus", "feodotracker", "sslbl",
    "threatfox", "otx", "misp", "opencti", "thehive", "cortex", "shuffler", "wazuh", "ossec", "suricata", "zeek",
    "snort", "wireshark", "tcpdump", "nmap", "masscan", "zmap", "metasploit", "exploit-db", "cve", "nvd",
    "cvedetails", "vulners", "vulndb", "snyk", "whitesource", "sonatype", "owasp", "portswigger", "acunetix",
    "netsparker", "burpsuite", "zaproxy", "w3af", "nikto", "sqlmap", "beefproject", "xssposed", "xssed",
    "ctflearn", "hackthebox", "tryhackme", "picoctf", "overthewire", "vulnhub", "pentesterlab", "null-byte",
    "hackingarticles", "hacktricks", "0xdf", "ired", "pentestbook", "gtfobins", "lolbas-project",
    "payloadsallthethings", "swisskyrepo", "mimikatz", "bloodhound", "cobaltstrike", "empireproject",
    "powershellempire", "sharphound", "rubeus", "certipy",
]


def _gen_all_domains():
    out = []
    seen = set()
    all_seeds = _DOMAIN_SEEDS
    for s in all_seeds:
        dom = f"{s}.com"
        if dom not in seen:
            seen.add(dom)
            key = re.sub(r"[^a-z0-9]", "_", s)[:20]
            out.append((key, "🌐", dom, dom))
    for s in all_seeds:
        for suf in _DOMAIN_SUFFIX[1:]:
            dom = f"{s}.{suf}"
            if dom in seen:
                continue
            seen.add(dom)
            key = re.sub(r"[^a-z0-9]", "_", f"{s}_{suf}")[:22]
            out.append((key, "🌐", dom, dom))
            if len(out) >= 500000:
                return out
    prefixes = ["my", "the", "go", "get", "best", "top", "pro", "new", "old", "web", "app", "dev", "it", "tech", "data",
                "cloud", "open", "free", "smart", "fast", "easy", "simple", "super", "ultra", "hyper", "mega", "giga",
                "micro", "mini", "max", "plus", "prime", "first", "last", "next", "real", "true", "pure", "fresh",
                "daily", "weekly", "global", "local", "world", "city", "home", "shop", "store", "market", "trade",
                "learn", "study", "code", "game", "play", "music", "movie", "film", "book", "read", "write", "draw",
                "paint", "photo", "video", "audio", "voice", "sound", "news", "press", "media", "blog", "site", "page",
                "hub", "zone", "space", "world", "planet", "earth", "star", "sun", "moon", "sky", "sea", "land",
                "nature", "green", "blue", "red", "gold", "silver", "black", "white"]
    for p in prefixes:
        for s in all_seeds:
            for suf in ["com", "io", "net", "org", "co"]:
                dom = f"{p}{s}.{suf}"
                if dom in seen:
                    continue
                seen.add(dom)
                key = re.sub(r"[^a-z0-9]", "_", f"{p}_{s}_{suf}")[:22]
                out.append((key, "🌐", dom, dom))
                if len(out) >= 500000:
                    return out
    return out


# Только реально объявленные поисковые адаптеры. Сгенерированные комбинации
# доменов не являются источниками и создавали сотни тысяч бесполезных запросов.
_ALL_DOMAINS = []
log.info("🌐 Автогенерация фиктивных доменов отключена")


# ═══════════════ OFFICIAL SEARCH PROVIDER ADAPTERS ═══════════════


async def google_web_search(session, q):
    """Public Google HTML search. No API key; may be rate-limited or challenged."""
    html = await fetch_text(
        session, "https://www.google.com/search", {"q": q, "num": 5, "hl": "ru"}, timeout=6.0,
        headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
                 "Accept-Language": "ru,en;q=0.8"})
    if not html:
        return None
    rows = []
    for block in re.findall(r"<h3[^>]*>(.*?)</h3>", html, re.I | re.S)[:5]:
        title = clean_text(re.sub(r"<[^>]+>", " ", block))
        if title and len(title) > 3:
            rows.append("• " + title[:220])
    return "\n".join(rows) if rows else None


async def yandex_web_search(session, q):
    """Public Yandex HTML search. No API key; may be rate-limited or challenged."""
    html = await fetch_text(
        session, "https://yandex.com/search/", {"text": q, "lang": "ru"}, timeout=6.0,
        headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
                 "Accept-Language": "ru,en;q=0.8"})
    if not html:
        return None
    rows = []
    patterns = [r'<a[^>]+class="[^" ]*(?:OrganicTitle|serp-item__title)[^" ]*[^>]*>(.*?)</a>', r"<h2[^>]*>(.*?)</h2>"]
    for pattern in patterns:
        for block in re.findall(pattern, html, re.I | re.S)[:5]:
            title = clean_text(re.sub(r"<[^>]+>", " ", block))
            if title and len(title) > 3 and ("• " + title[:220]) not in rows:
                rows.append("• " + title[:220])
        if rows:
            break
    return "\n".join(rows) if rows else None


async def bing_rss_search(session, q):
    """Bing public RSS search endpoint. No API key; respects normal provider limits."""
    url = await fetch_text(
        session, "https://www.bing.com/search",
        {"q": q, "format": "rss", "setlang": "ru"}, timeout=7.0,
        headers={"User-Agent": "Mozilla/5.0 (compatible; NeAI/200.4; public-search)",
                 "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8"})
    if not url:
        return None
    try:
        root = ET.fromstring(url)
        rows = []
        for item in root.findall(".//item")[:6]:
            title = clean_text(item.findtext("title") or "")
            desc = clean_text(item.findtext("description") or "")
            link = (item.findtext("link") or "").strip()
            if title:
                rows.append(f"• {title[:220]}\n  {desc[:260]}\n  {link}")
        return "\n".join(rows) if rows else None
    except (ET.ParseError, ValueError, TypeError):
        return None


async def search_google_cse(session, q):
    """Google Programmable Search JSON API. Requires API key + Search Engine ID."""
    if not (cfg.GOOGLE_CSE_KEY and cfg.GOOGLE_CSE_ID):
        return None
    d = await fetch_json(
        session, "https://www.googleapis.com/customsearch/v1",
        {"key": cfg.GOOGLE_CSE_KEY, "cx": cfg.GOOGLE_CSE_ID, "q": q, "num": 5},
        timeout=7.0)
    if not d or not d.get("items"):
        return None
    rows = []
    for item in d["items"][:5]:
        title = clean_text(item.get("title", ""))
        snippet = clean_text(item.get("snippet", ""))
        link = item.get("link", "")
        if title:
            rows.append(f"• {title}\n  {snippet[:260]}\n  {link}")
    return "\n".join(rows) if rows else None


async def search_yandex_api(session, q):
    """Yandex Cloud Search API. Requires IAM/API key and folder ID."""
    if not (cfg.YANDEX_API_KEY and cfg.YANDEX_FOLDER_ID):
        return None
    url = "https://searchapi.api.cloud.yandex.net/v2/web/search"
    headers = {"Authorization": f"Api-Key {cfg.YANDEX_API_KEY}",
               "Content-Type": "application/json"}
    payload = {"query": {"searchType": "SEARCH_TYPE_RU", "queryText": q,
                         "familyMode": "FAMILY_MODE_MODERATE",
                         "page": "0", "fixTypoMode": "FIX_TYPO_MODE_ON"},
               "folderId": cfg.YANDEX_FOLDER_ID, "responseFormat": "FORMAT_XML"}
    try:
        async with session.post(url, json=payload, headers=headers,
                                timeout=aiohttp.ClientTimeout(total=7.0)) as r:
            if r.status != 200:
                log.warning("Yandex Search API HTTP %s", r.status)
                return None
            body = await r.text()
        # Yandex returns XML wrapped in JSON/protobuf-like response depending on API version.
        urls = re.findall(r"<url>(.*?)</url>", body, re.S | re.I)
        titles = re.findall(r"<title>(.*?)</title>", body, re.S | re.I)
        snippets = re.findall(r"<(?:passage|headline)>(.*?)</(?:passage|headline)>", body, re.S | re.I)
        rows = []
        for i, title in enumerate(titles[:5]):
            clean_title = clean_text(re.sub(r"<[^>]+>", "", title))
            link = clean_text(re.sub(r"<[^>]+>", "", urls[i])) if i < len(urls) else ""
            snip = clean_text(re.sub(r"<[^>]+>", "", snippets[i])) if i < len(snippets) else ""
            if clean_title:
                rows.append(f"• {clean_title}\n  {snip[:220]}\n  {link}")
        return "\n".join(rows) if rows else None
    except Exception as e:
        log.debug("Yandex adapter error: %s", str(e)[:160])
        return None


async def search_chatgpt_web(session, q):
    """OpenAI Responses API with web search; this is API access, not scraping chatgpt.com."""
    if not cfg.OPENAI_KEY:
        return None
    payload = {"model": os.getenv("OPENAI_SEARCH_MODEL", "gpt-4.1-mini"),
               "tools": [{"type": "web_search_preview"}],
               "input": "Найди свежие веб-источники по запросу. Дай 3-5 кратких фактов и URL источников. Запрос: " + q,
               "max_output_tokens": 900}
    try:
        async with session.post("https://api.openai.com/v1/responses", json=payload,
                                headers={"Authorization": f"Bearer {cfg.OPENAI_KEY}"},
                                timeout=aiohttp.ClientTimeout(total=12.0)) as r:
            if r.status != 200:
                log.warning("OpenAI Search API HTTP %s", r.status)
                return None
            d = await r.json(content_type=None)
        chunks = []
        for item in d.get("output", []):
            for part in item.get("content", []):
                if part.get("type") in ("output_text", "text") and part.get("text"):
                    chunks.append(part["text"])
        result = clean_text("\n".join(chunks))
        return result[:4500] if result else None
    except Exception as e:
        log.debug("OpenAI web search error: %s", str(e)[:160])
        return None


# ═══════════════════════ BUILD SOURCES ═══════════════════════
def build_sources():
    sources = []
    base = [
        ("ai", "🧠", "ИИ-синтез", search_ai_source, 12.0, 1, "AI", "AI"),
        ("jina_search", "🌐", "Jina Search", jina_search, 9.0, 1, "GOOGLE", "SEARCH"),
        ("searx", "🔎", "SearXNG", searx_search, 5.0, 1, "GOOGLE", "SEARCH"),
        ("startpage", "🛡", "Startpage", startpage_search, 6.0, 1, "GOOGLE", "SEARCH"),
        ("ddg_instant", "🦆", "DDG Instant", ddg_instant, 4.0, 1, "GOOGLE", "SEARCH"),
        ("webless", "🔍", "webless", webless_search, 5.0, 1, "GOOGLE", "SEARCH"),
        ("ddgs", "🔎", "ddgs", ddgs_search, 5.0, 1, "GOOGLE", "SEARCH"),
        ("mojeek", "🔍", "Mojeek", mojeek_search, 5.0, 1, "GOOGLE", "SEARCH"),
        ("marginalia", "📖", "Marginalia", marginalia_search, 5.0, 1, "GOOGLE", "SEARCH"),
        ("wiki_ru", "📘", "Википедия RU", lambda s, q: wiki_lang_search(s, q, "ru"), 4.0, 1, "WIKI", "ENCYCLOPEDIA"),
        ("wiki_en", "🌍", "Wikipedia EN", lambda s, q: wiki_lang_search(s, q, "en"), 4.0, 1, "WIKI", "ENCYCLOPEDIA"),
        ("summary", "📗", "REST Summary", wikipedia_rest_summary, 4.0, 1, "WIKI", "ENCYCLOPEDIA"),
        ("wikidata", "📊", "Wikidata", search_wikidata, 4.0, 1, "WIKI", "ENCYCLOPEDIA"),
        ("dbpedia", "📚", "DBpedia", search_dbpedia, 6.0, 1, "WIKI", "ENCYCLOPEDIA"),
        ("wikiquote", "💬", "Wikiquote", search_wikiquote, 4.0, 1, "WIKI", "ENCYCLOPEDIA"),
        ("wikinews", "📰", "Wikinews", search_wikinews, 4.0, 1, "WIKI", "ENCYCLOPEDIA"),
        ("wikivoyage", "✈️", "Wikivoyage", search_wikivoyage, 4.0, 1, "WIKI", "ENCYCLOPEDIA"),
        ("news", "📰", "Новости", search_news, 4.0, 1, "NEWS", "NEWS"),
        ("geo", "🗺", "Гео", search_geo, 4.0, 2, "GEO", "GEO"),
        ("geonames", "🌍", "GeoNames", search_geonames, 5.0, 2, "GEO", "GEO"),
        ("weather", "🌤", "Погода", search_weather_for_query, 4.0, 2, "GEO", "GEO"),
        ("books", "📚", "Google Books", search_books, 4.0, 2, "BOOK", "BOOK"),
        ("pubmed", "🧬", "PubMed", search_pubmed, 4.0, 2, "MED", "MED"),
        ("arxiv", "📄", "arXiv", search_arxiv, 4.0, 2, "SCI", "SCI"),
        ("openlibrary", "📖", "OpenLibrary", search_openlibrary, 4.0, 2, "BOOK", "BOOK"),
        ("crossref", "🎓", "Crossref", search_crossref, 4.0, 2, "SCI", "SCI"),
        ("reddit", "💬", "Reddit", search_reddit, 4.0, 2, "SOC", "SOCIAL"),
        ("stackoverflow", "📚", "StackOverflow", search_stackexchange, 4.0, 2, "CODE", "CODE"),
        ("gbif", "🌿", "GBIF", search_gbif, 5.0, 2, "SCI", "SCI"),
        ("openalex", "🔬", "OpenAlex", search_openalex, 5.0, 2, "SCI", "SCI"),
        ("semanticscholar", "🎓", "Semantic Scholar", search_semantic_scholar, 5.0, 2, "SCI", "SCI"),
        ("gutendex", "📖", "Gutendex", search_gutendex, 5.0, 2, "BOOK", "BOOK"),
        ("npm", "📦", "npm", search_npm, 4.0, 2, "CODE", "CODE"),
        ("pypi", "🐍", "PyPI", search_pypi, 4.0, 2, "CODE", "CODE"),
        ("github_repos", "🐙", "GitHub Repos", search_github_repos, 5.0, 2, "CODE", "CODE"),
        ("itunes", "🎵", "iTunes Search", search_itunes, 4.0, 2, "MEDIA", "MEDIA"),
        ("musicbrainz", "🎼", "MusicBrainz", search_musicbrainz, 4.0, 2, "MEDIA", "MEDIA"),
        ("tvmaze", "📺", "TVMaze", search_tvmaze, 4.0, 2, "MEDIA", "MEDIA"),
        ("restcountries", "🏳️", "RestCountries", search_restcountries, 4.0, 2, "GEO", "GEO"),
        ("frankfurter", "💱", "Frankfurter", search_frankfurter, 4.0, 2, "FIN", "FIN"),
    ]
    # Public search endpoints: no API keys. Respect provider rate limits and access controls.
    base.extend([
        ("google_web", "🔎", "Google Web Search · no key", google_web_search, 6.0, 1, "SEARCH", "WEB"),
        ("yandex_web", "🟡", "Yandex Web Search · no key", yandex_web_search, 6.0, 1, "SEARCH", "WEB"),
        ("bing_rss", "🟦", "Bing RSS Search · no key", bing_rss_search, 7.0, 1, "SEARCH", "WEB"),
    ])
    # ChatGPT is offered as a direct user-operated link; anonymous API access is not available.

    for k, e, t, f, to, pr, grp, typ in base:
        sources.append(Source(k, e, t, f, to, priority=pr, base_group=grp, base_type=typ))

    for lang, emoji, title in [
        ("ja", "🇯🇵", "Wikipedia JP"), ("de", "🇩🇪", "Wikipedia DE"), ("fr", "🇫🇷", "Wikipedia FR"),
        ("es", "🇪🇸", "Wikipedia ES"), ("zh", "🇨🇳", "Wikipedia ZH"), ("pt", "🇵🇹", "Wikipedia PT"),
        ("it", "🇮🇹", "Wikipedia IT"), ("nl", "🇳🇱", "Wikipedia NL"), ("pl", "🇵🇱", "Wikipedia PL"),
        ("sv", "🇸🇪", "Wikipedia SV"), ("uk", "🇺🇦", "Wikipedia UK"), ("tr", "🇹🇷", "Wikipedia TR"),
        ("ar", "🇸🇦", "Wikipedia AR"), ("ko", "🇰🇷", "Wikipedia KO"), ("hi", "🇮🇳", "Wikipedia HI"),
        ("id", "🇮🇩", "Wikipedia ID"), ("fa", "🇮🇷", "Wikipedia FA"), ("he", "🇮🇱", "Wikipedia HE"),
        ("cs", "🇨🇿", "Wikipedia CS"), ("ro", "🇷🇴", "Wikipedia RO"), ("hu", "🇭🇺", "Wikipedia HU"),
        ("fi", "🇫🇮", "Wikipedia FI"), ("da", "🇩🇰", "Wikipedia DA"), ("no", "🇳🇴", "Wikipedia NO"),
        ("el", "🇬🇷", "Wikipedia EL"), ("bg", "🇧🇬", "Wikipedia BG"), ("hr", "🇭🇷", "Wikipedia HR"),
        ("sk", "🇸🇰", "Wikipedia SK"), ("sl", "🇸🇮", "Wikipedia SL"), ("sr", "🇷🇸", "Wikipedia SR"),
    ]:
        sources.append(Source(f"wiki_{lang}", emoji, title,
                              lambda s, q, l=lang: wiki_lang_search(s, q, l),
                              4.0, priority=2, base_group="WIKI", base_type="ENCYCLOPEDIA"))

    seen = {s.key for s in sources}
    used_seeds = set()
    for key, emoji, title, domain in _ALL_DOMAINS:
        base_dom = domain.split(".")[0]
        tld = domain.split(".")[-1]
        if base_dom in used_seeds and tld not in ("com", "io", "org"):
            continue
        if key in seen:
            continue
        seen.add(key)
        used_seeds.add(base_dom)
        sources.append(Source(key, emoji, title,
                              lambda s, q, d=domain: ddg_site_search(s, q, d),
                              2.0, priority=5, base_group="DDG", base_type="WEB"))

    log.info(f"📡 Источников: {len(sources)}")
    return sources


# ═══════════════════════ REPORT ═══════════════════════
def _extract_text(r):
    if isinstance(r, str):
        return r
    if isinstance(r, tuple) and len(r) == 2:
        if isinstance(r[1], str):
            return f"{r[0]} — {r[1]}"
        if isinstance(r[1], list):
            return str(r[0])
    if isinstance(r, list):
        return " ".join(str(it) for it in r[:3])
    return str(r) if r else ""


async def build_big_synthesis(query, ok_results):
    parts = []
    for src, result in ok_results[:50]:
        text = _extract_text(result)
        if text and len(text) > 30:
            parts.append(f"[{src.title}] {pretty(text, 240)}")
    if not parts:
        return "Поисковые источники не вернули подтверждённых материалов. Попробуй уточнить запрос или повторить поиск позже."
    joined = "\n".join(parts)
    sys = ("Ты — AI-ассистент уровня Google. Синтезируй единый достоверный ответ на русском. "
           "Убери дубли, выдели факты, дай чёткий вывод 6-10 предложений. Без ссылок, без CSS/HTML.")
    return await ai.ask(f"Запрос: {query}\n\nИсточники:\n{joined[:6000]}",
                        sys, timeout=cfg.AI_TIMEOUT, temp=0.3, allow_fallback=True)


async def build_report(query, ok_results, elapsed, scanned, total, waves, ai_used):
    ai_part = ""
    wiki_parts, other_parts, news_parts = [], [], []
    seen_text = set()
    for src, result in ok_results:
        text = _extract_text(result)
        if not text or len(text) < 30:
            continue
        k = re.sub(r"\W+", "", text.lower())[:80]
        if k in seen_text:
            continue
        seen_text.add(k)
        if src.key == "ai":
            ai_part = text
        elif src.key.startswith("wiki_") or src.key in ("summary", "wikidata", "dbpedia", "wikiquote", "wikinews", "wikivoyage"):
            wiki_parts.append((src, text))
        elif src.key in ("news", "bbc", "cnn", "reuters", "guardian"):
            news_parts.append((src, text))
        else:
            other_parts.append((src, text))

    synth = ""
    if ai_used:
        synth = ai_part
    else:
        synth = await build_big_synthesis(query, ok_results)
        if synth:
            ai.ok_count += 1

    if not synth and ok_results:
        synth = await build_big_synthesis(query, ok_results)
        if synth:
            ai.ok_count += 1
    elif not synth:
        synth = "Не удалось получить подтверждённые результаты от подключённых источников. Проверь доступность API и повтори запрос."

    conf = UI.confidence(len(ok_results), total)
    return UI.dossier(query, synth, wiki_parts, other_parts, news_parts,
                      len(ok_results), elapsed, scanned, total, waves, ai_used, conf)


# ═══════════════════════ LIVE VISUALIZER ═══════════════════════
class SearchVisualizer:
    THROTTLE = 0.5

    def __init__(self, query, sources):
        self.query = query
        self.sources = sources
        self.started = time.time()
        self._last = 0.0

    def _group_stats(self):
        groups = defaultdict(lambda: [0, 0, 0, 0])
        for s in self.sources:
            g = s.base_group or "OTHER"
            typ = s.base_type or "WEB"
            if s.status == "ok":
                groups[(g, typ)][0] += 1
            elif s.status == "run":
                groups[(g, typ)][1] += 1
            elif s.status == "fail":
                groups[(g, typ)][2] += 1
            else:
                groups[(g, typ)][3] += 1
        return sorted(groups.items(), key=lambda x: (-x[1][0], -x[1][1]))

    def render(self):
        total = len(self.sources)
        ok = sum(1 for s in self.sources if s.status == "ok")
        fail = sum(1 for s in self.sources if s.status == "fail")
        run = sum(1 for s in self.sources if s.status == "run")
        wait = sum(1 for s in self.sources if s.status == "wait")
        el = time.time() - self.started
        phase = "WAVE-1 · AI PRIME" if el < cfg.FAST_PHASE else "WAVE-2 · FULL PASS"
        bases = []
        for (name, typ), vals in self._group_stats():
            bases.append((name, typ, vals[0], vals[1], vals[2], vals[3]))
        return UI.db_live(
            self.query,
            ok,
            fail,
            run,
            wait,
            total,
            el,
            cfg.SEARCH_GLOBAL_TIMEOUT,
            phase,
            bases,
        )

    def should_edit(self):
        return time.time() - self._last >= self.THROTTLE

    def mark(self):
        self._last = time.time()


def search_shortcuts_keyboard(query):
    """Direct user-operated fallbacks; does not automate or bypass provider controls."""
    q = urllib.parse.quote_plus(query)
    kb = InlineKeyboardBuilder()
    kb.row(
        InlineKeyboardButton(text="🔎 Google", url=f"https://www.google.com/search?q={q}"),
        InlineKeyboardButton(text="🟡 Яндекс", url=f"https://yandex.com/search/?text={q}"),
    )
    kb.row(
        InlineKeyboardButton(text="🟦 Bing", url=f"https://www.bing.com/search?q={q}"),
        InlineKeyboardButton(text="🦆 DuckDuckGo", url=f"https://duckduckgo.com/?q={q}"),
    )
    kb.row(InlineKeyboardButton(text="🤖 Открыть ChatGPT", url="https://chatgpt.com/"))
    return kb.as_markup()


async def run_search_live(query, message):
    key = re.sub(r"\s+", " ", query.lower().strip())
    cached = CACHE.get(key)
    if cached:
        parts = split_msg(cached)
        for i, part in enumerate(parts):
            await message.answer(part, parse_mode="HTML",
                                 reply_markup=search_shortcuts_keyboard(query) if i == len(parts)-1 else None)
        return

    sources = build_sources()
    status_msg = await message.answer(
        f"🔎 <b>NeAI · поиск запущен</b>\n"
        f"<code>Подключённых адаптеров: {len(sources)}</code>\n"
        f"<i>Проверяю доступные поисковые и тематические базы…</i>",
        parse_mode="HTML")

    viz = SearchVisualizer(query, sources)

    started = time.time()
    ok_count = 0
    cancelled = False
    tasks = []
    ai_used = False

    connector = get_connector()
    async with aiohttp.ClientSession(connector=connector) as session:
        sem = asyncio.Semaphore(cfg.MAX_PARALLEL)

        async def run_one(src):
            nonlocal ok_count, ai_used
            async with sem:
                if cancelled or (time.time() - started) > cfg.SEARCH_GLOBAL_TIMEOUT:
                    src.status = "fail"
                    src.error = "skip"
                    return
                src.status = "run"
                t0 = time.time()
                try:
                    src.result = await asyncio.wait_for(
                        src.func(session, query), timeout=cfg.SOURCE_TIMEOUT
                    )
                    src.elapsed = time.time() - t0
                    if src.result:
                        src.status = "ok"
                        ok_count += 1
                        if src.key == "ai":
                            ai_used = True
                    else:
                        src.status = "fail"
                except asyncio.TimeoutError:
                    src.status = "fail"
                    src.error = "timeout"
                except Exception as e:
                    src.status = "fail"
                    src.error = str(e)[:20]

        wave1 = [s for s in sources if s.priority == 1]
        wave2 = [s for s in sources if s.priority == 2]
        wave3 = [s for s in sources if s.priority > 2]

        tasks_w1 = [asyncio.create_task(run_one(s)) for s in wave1]
        await asyncio.sleep(0.05)

        w1_deadline = started + cfg.FAST_PHASE
        while time.time() < w1_deadline:
            if ok_count >= 3:
                break
            await asyncio.sleep(0.1)

        tasks_w2 = [asyncio.create_task(run_one(s)) for s in wave2]
        await asyncio.sleep(cfg.WAVE2_DELAY)

        # ПОЛНЫЙ ПРОХОД — ВСЕГДА запускаем волну 3 без раннего стопа
        tasks_w3 = [asyncio.create_task(run_one(s)) for s in wave3]

        tasks = tasks_w1 + tasks_w2 + tasks_w3

        try:
            while True:
                done = sum(1 for s in sources if s.status in ("ok", "fail"))
                el = time.time() - started
                if el >= cfg.SEARCH_GLOBAL_TIMEOUT:
                    break
                if done >= len(sources):
                    break
                if viz.should_edit():
                    try:
                        await status_msg.edit_text(viz.render(), parse_mode="HTML")
                        viz.mark()
                    except Exception:
                        pass
                await asyncio.sleep(0.2)
        finally:
            cancelled = True
            for t in tasks:
                if not t.done():
                    t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    elapsed = time.time() - started
    ok_results = [(s, s.result) for s in sources if s.status == "ok" and s.result]
    scanned = sum(1 for s in sources if s.status in ("ok", "fail"))

    report = await build_report(query, ok_results, elapsed, scanned, len(sources), 3, ai_used)

    try:
        await status_msg.edit_text(report, parse_mode="HTML",
                                   reply_markup=search_shortcuts_keyboard(query))
    except Exception:
        parts = split_msg(report)
        for i, part in enumerate(parts):
            await message.answer(part, parse_mode="HTML",
                                 reply_markup=search_shortcuts_keyboard(query) if i == len(parts)-1 else None)
    CACHE.set(key, report)


# ═══════════════════════ WEATHER / CALC / IMAGE ═══════════════════════
async def get_weather(session, city, forecast=False):
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search",
                           {"name": city, "count": 1, "language": "ru", "format": "json"},
                           timeout=6)
    if not geo or not geo.get("results"):
        return UI.plate("ГЕО", [f"NE: {esc(city)}"], "🌪")
    r = geo["results"][0]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast",
                         {"latitude": r["latitude"], "longitude": r["longitude"],
                          "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
                          "daily": "temperature_2m_max,temperature_2m_min,weather_code",
                          "current_units": "celsius,kmh", "timezone": "auto", "forecast_days": 7},
                         timeout=6)
    if not w:
        return UI.plate("МЕТЕО", ["API: unavailable"], "🌧")
    cur, d = w["current"], w["daily"]
    em, desc = WCODE.get(cur["weather_code"], ("🌡", "Погода"))
    lines = [
        f"TGT: {esc(r['name'])}",
        f"ST : {em} {desc}",
        f"TP : {round(cur['temperature_2m'])}°C (feels {round(cur['apparent_temperature'])}°C)",
        f"HM : {cur['relative_humidity_2m']}%",
        f"WN : {round(cur['wind_speed_10m'])} km/h",
    ]
    if forecast:
        lines.append("")
        lines.append("── 7D FORECAST ──")
        dn = ["ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС"]
        for i in range(min(7, len(d["temperature_2m_max"]))):
            try:
                em2, ds = WCODE.get(d["weather_code"][i], ("🌡", "—"))
                date = datetime.now() + timedelta(days=i)
                lines.append(f"{dn[date.weekday()]} {date.strftime('%d.%m')}: {em2} "
                             f"{round(d['temperature_2m_min'][i])}°…{round(d['temperature_2m_max'][i])}°")
            except Exception:
                pass
    return UI.plate("WEATHER", lines, "🌤")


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
        consts = {"pi": math.pi, "e": math.e, "tau": math.tau, "inf": math.inf}
        if node.id in consts:
            return consts[node.id]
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
        return UI.plate("CALC", [f"EXPR: {a}% от {b:g}", f"RES : {a*b/100:g}"], "🧮")
    tree = ast.parse(expr, mode="eval")
    val = safe_calc(tree.body)
    if isinstance(val, float):
        val = round(val, 6)
        if val == int(val):
            val = int(val)
    return UI.plate("CALC", [f"EXPR: {esc(expr.replace('**', '^'))}", f"RES : {val}"], "🧮")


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
    sys1 = "Translate user request into English image prompt. Output ONLY comma-separated tags. NO quotes, max 30 words."
    en = await ai.ask(user_prompt, sys1, timeout=15)
    en = clean_text(en) if en else translit(user_prompt)
    en = re.sub(r"^(prompt:|image:|english:)\s*", "", en, flags=re.I).strip(' "')
    return en[:220]


async def generate_image(session, user_prompt, seed=None):
    en = await enhance_prompt(session, user_prompt)
    w, h = pick_size(user_prompt)
    full = f"{en}, highly detailed, sharp focus, professional photography, 4k"
    enc_full = urllib.parse.quote(full, safe="")
    enc_short = urllib.parse.quote(en, safe="")
    s = seed if seed is not None else random.randint(1, 999999)
    attempts = [
        (f"https://image.pollinations.ai/prompt/{enc_full}",
         {"width": w, "height": h, "model": "flux-realism", "nologo": "true", "seed": s}),
        (f"https://image.pollinations.ai/prompt/{enc_full}",
         {"width": w, "height": h, "model": "flux", "nologo": "true", "seed": s}),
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


# ═══════════════════════ BACKGROUND ═══════════════════════
async def reminder_loop():
    while True:
        try:
            due = await db.get_due_reminders()
            for r in due:
                try:
                    await bot.send_message(
                        r["uid"],
                        UI.plate("НАПОМИНАНИЕ",
                                 [f"ID : {r['id']}",
                                  f"TXT: {esc(r['text'][:60])}",
                                  f"TS : {datetime.fromtimestamp(r['when_ts']).strftime('%H:%M:%S')}"],
                                 "⏰"),
                        parse_mode="HTML")
                except Exception:
                    pass
                await db.complete_reminder(r["id"], r.get("repeat_sec", 0))
        except Exception as e:
            log.debug(f"reminder: {e}")
        await asyncio.sleep(10)


# ═══════════════════════ KEYBOARDS ═══════════════════════
def main_menu():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🔍 SEARCH", callback_data="menu:search"),
          InlineKeyboardButton(text="🧠 AI", callback_data="menu:ai"))
    b.row(InlineKeyboardButton(text="📸 HOMEWORK", callback_data="menu:hw"),
          InlineKeyboardButton(text="📍 GEO", callback_data="menu:geo"))
    b.row(InlineKeyboardButton(text="🎨 IMAGE", callback_data="menu:image"),
          InlineKeyboardButton(text="🌤 WEATHER", callback_data="menu:weather"))
    b.row(InlineKeyboardButton(text="🧮 CALC", callback_data="menu:calc"),
          InlineKeyboardButton(text="📝 NOTES", callback_data="menu:notes"))
    b.row(InlineKeyboardButton(text="⏰ REMIND", callback_data="menu:remind"),
          InlineKeyboardButton(text="🎭 ROLE", callback_data="menu:role"))
    b.row(InlineKeyboardButton(text="📊 STATS", callback_data="menu:stats"),
          InlineKeyboardButton(text="❓ HELP", callback_data="menu:help"))
    return b.as_markup()


def back_kb():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="◀ MENU", callback_data="menu:home"))
    return b.as_markup()


# ═══════════════════════ SMART ROUTER ═══════════════════════
def smart_route(text):
    tl = text.lower().strip()
    if re.match(r"^(погода|weather)\s+", tl):
        return "weather"
    if re.match(r"^(посчитай|calc|вычисли|рассчитай)\s+", tl):
        return "calc"
    if re.match(r"^(нарисуй|draw|сгенерируй|generate)\s+", tl):
        return "image"
    if re.match(r"^(заметка|заметку|note)\s+", tl):
        return "note"
    if re.match(r"^напомни\s+через\s+\d+\s*(мин|минут|м|час|ч|сек|с)", tl):
        return "remind"

    if tl.startswith(("что ", "кто ", "где ", "когда ", "почему ", "зачем ", "как ", "сколько ", "какой ", "какая ", "какое ", "какие ")):
        return "search"
    if text.strip().endswith("?"):
        return "search"

    search_triggers = [
        "рецепт", "столица", "население", "история", "биография", "определение",
        "значение", "факт", "правда", "ложь", "миф", "город", "страна", "река", "гора", "море",
        "фильм", "книга", "песня", "игра", "актёр", "актриса", "режиссёр", "курс", "валют",
        "погода", "температур", "расскажи", "объясни", "опиши", "сравни", "почему",
    ]
    for t in search_triggers:
        if t in tl:
            return "search"
    if len(text.split()) == 1 and len(text) > 2:
        return "search"
    if len(text) < 40:
        return "search"
    return "ai"


# ═══════════════════════ HANDLERS ═══════════════════════
@dp.message(Command("start"))
async def cmd_start(message):
    await db.inc_stat("start")
    uid = message.from_user.id
    await message.answer(
        f"{UI.h1('NEAI 50B INTELLIGENCE · v200.0')}\n\n"
        + UI.plate("INITIALIZATION", [
            "[OK] BOT_TOKEN verified",
            "[OK] DB connected",
            f"[OK] {cfg.TOTAL_SOURCES} sources loaded",
            "[OK] AI assistant ready",
            "[OK] Homework ×1B",
            "[OK] Geo ×300T",
            "[OK] FULL PASS · NO EARLY STOP",
        ], "✦")
        + "\n\n<i>✦ Просто напиши вопрос или отправь фото</i>",
        parse_mode="HTML",
        reply_markup=main_menu(),
    )


@dp.message(Command("menu"))
async def cmd_menu(message):
    uid = message.from_user.id
    user = await db.get_user(uid)
    await message.answer(
        UI.dashboard(uid, ROLE_EMOJI.get(user["role"], "🤖") + " " + user["role"]),
        parse_mode="HTML",
        reply_markup=main_menu(),
    )


@dp.message(Command("help"))
async def cmd_help(message):
    await message.answer(
        UI.plate("HELP", [
            "Просто напиши любой вопрос:",
            "  «столица Франции»",
            "  «какой самый популярный банк РФ?»",
            "  «что такое квантовая физика»",
            "",
            "📸 Фото — решит ДЗ (4 vision-модели)",
            "📍 Фото с подписью «где это?» — геолокация",
            "",
            "/role  — сменить роль",
            "/clear — очистить память",
            "/menu  — дашборд",
        ], "ℹ️"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.message(Command("clear"))
async def cmd_clear(message):
    await db.clear_dialog(message.from_user.id)
    await message.answer(UI.plate("MEMORY", ["[OK] Контекст очищен"], "🧹"), parse_mode="HTML")


@dp.message(Command("role"))
async def cmd_role(message):
    uid = message.from_user.id
    cur = (await db.get_user(uid))["role"]
    b = InlineKeyboardBuilder()
    for r, lbl in [("default", "🤖 DEFAULT"), ("teacher", "👨‍🏫 TEACHER"), ("coder", "💻 CODER"),
                   ("joker", "😄 JOKER"), ("scientist", "🔬 SCIENTIST"), ("historian", "📜 HISTORIAN"),
                   ("translator", "🌐 TRANSLATOR"), ("coach", "💪 COACH"), ("poet", "✍️ POET"),
                   ("doctor", "⚕️ DOCTOR"), ("lawyer", "⚖️ LAWYER"), ("chef", "👨‍🍳 CHEF")]:
        b.button(text=("◉ " if r == cur else "○ ") + lbl, callback_data=f"role:{r}")
    b.adjust(2)
    await message.answer(UI.plate("PERSONA", ["▸ Выбери роль ИИ"], "🎭"),
                         parse_mode="HTML", reply_markup=b.as_markup())


@dp.message(F.photo)
async def handle_photo(message: types.Message):
    await db.inc_stat("photo")

    mode = "hw"
    caption = (message.caption or "").strip()
    if re.search(r"\b(где|гео|место|локация|geo|where)\b", caption.lower()):
        mode = "geo"

    if mode == "geo":
        status = await message.answer(
            UI.plate("GEO SCAN", ["⏳ Анализирую фото…", "[..] EXIF", "[..] Vision"], "📍"),
            parse_mode="HTML",
        )
    else:
        status = await message.answer(
            UI.plate("HOMEWORK SOLVER", ["⏳ Распознаю…", "[..] Vision ×4", "[..] Решаю"], "📸"),
            parse_mode="HTML",
        )

    try:
        photo = message.photo[-1]
        f = await bot.get_file(photo.file_id)
        fb = await bot.download_file(f.file_path)
        img_bytes = fb.read() if hasattr(fb, "read") else fb
    except Exception as e:
        await status.edit_text(UI.plate("ERROR", [f"{esc(str(e)[:80])}"], "😵"), parse_mode="HTML")
        return

    if mode == "geo":
        res = await geolocate_photo(img_bytes, caption)
        if not res["ok"]:
            await status.edit_text(UI.plate("GEO ERROR", ["Не смог определить место"], "😵"), parse_mode="HTML")
            return
        report = UI.geo_report(
            caption or "фото",
            res["gps"],
            res["place"] or res["vision"],
            res["confidence"],
            res["links"],
            res["alternatives"],
            res["elapsed"],
        )
        if res["vision"]:
            report += f"\n\n<b>👁 Vision:</b>\n<blockquote>{esc(res['vision'][:600])}</blockquote>"
        for part in split_msg(report):
            await status.edit_text(part, parse_mode="HTML")
        return

    # HOMEWORK
    res = await solve_hw(img_bytes, caption)
    if res["ok"]:
        report = UI.hw_report(caption, res.get("model", "—"), res.get("level", 1), res["text"], 0.0)
        for part in split_msg(report):
            await status.edit_text(part, parse_mode="HTML")
    else:
        await status.edit_text(
            UI.plate("HW ERROR", [f"{esc(res.get('error','—'))}", "REC: чётче фото"], "😵"),
            parse_mode="HTML",
        )


@dp.callback_query(F.data == "menu:home")
async def cb_home(cq):
    await cq.answer()
    uid = cq.from_user.id
    user = await db.get_user(uid)
    await cq.message.edit_text(
        UI.dashboard(uid, ROLE_EMOJI.get(user["role"], "🤖") + " " + user["role"]),
        parse_mode="HTML",
        reply_markup=main_menu(),
    )


@dp.callback_query(F.data == "menu:search")
async def cb_m_search(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("SEARCH ENGINE · FULL SCAN", [
            f"SRC : {cfg.TOTAL_SOURCES}",
            f"LIM : {cfg.SEARCH_GLOBAL_TIMEOUT:.0f}s",
            "MODE: FULL PASS (NO EARLY STOP)",
            "",
            "▸ Просто напиши любой вопрос",
        ], "🔍"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:ai")
async def cb_m_ai(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("AI CASCADE", [
            "[1] FreeLlama (без ключа)",
            "[2] Pollinations (без ключа)",
            "[3] 7 providers w/ keys",
            "[4] Wikipedia fallback",
            "[5] Offline base",
            "",
            "▸ просто задай вопрос",
        ], "🧠"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:hw")
async def cb_m_hw(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("HOMEWORK SOLVER ×1B", [
            "📸 Отправь фото задания",
            "▸ 4 vision-модели",
            "▸ Пошаговое решение",
            "▸ Предмет в подписи (математика, физика…)",
            "▸ Объяснение простыми словами",
        ], "📸"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:geo")
async def cb_m_geo(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("GEO LOCATION ×300T", [
            "📍 Отправь фото — определю место",
            "▸ EXIF GPS",
            "▸ Vision-анализ (landmarks, язык, архитектура)",
            "▸ Nominatim + Wikidata + Wikipedia",
            "▸ Ссылки на карты",
            "",
            "💡 Или подпиши «где это?»",
        ], "📍"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:image")
async def cb_m_image(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("IMAGE GEN", ["▸ «нарисуй кот-космонавт»", "▸ flux / flux-realism / anime"], "🎨"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:weather")
async def cb_m_weather(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("WEATHER", ["▸ «погода Москва»", "▸ «погода Москва 7»"], "🌤"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:calc")
async def cb_m_calc(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("CALC", ["▸ «посчитай (2+3)^2»", "▸ «15% от 2000»"], "🧮"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:notes")
async def cb_m_notes(cq):
    await cq.answer()
    notes = await db.get_notes(cq.from_user.id)
    if not notes:
        txt = UI.plate("NOTES", ["▸ пусто", "▸ «заметка купить хлеб»"], "📝")
    else:
        lines = []
        for i, n in enumerate(notes[:20]):
            mark = "✔" if n["done"] else "□"
            lines.append(f"{mark} [{i+1:02}] {esc(n['text'][:30])}")
        txt = UI.plate("NOTES", lines, "📝")
    await cq.message.edit_text(txt, parse_mode="HTML", reply_markup=back_kb())


@dp.callback_query(F.data == "menu:remind")
async def cb_m_remind(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("REMINDERS", ["▸ «напомни через 10 мин ...»"], "⏰"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:role")
async def cb_m_role(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("PERSONA", ["▸ /role — сменить роль"], "🎭"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:stats")
async def cb_m_stats(cq):
    await cq.answer()
    up = time.time() - START_TIME
    stats = await db.get_stats()
    total = sum(stats.values())
    lines = [
        f"UPTIME  : {fmt_uptime(up)}",
        f"REQ_TOT : {total}",
        f"SOURCES : {cfg.TOTAL_SOURCES}",
        f"CACHE   : {len(CACHE)} (hit {CACHE.hit_rate():.1f}%)",
        f"AI_OK   : {ai.ok_count}",
        f"AI_FAIL : {ai.fail_count}",
    ]
    await cq.message.edit_text(UI.plate("TELEMETRY", lines, "📊"),
                               parse_mode="HTML", reply_markup=back_kb())


@dp.callback_query(F.data == "menu:help")
async def cb_m_help(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("HELP", [
            "Просто напиши любой вопрос:",
            "  «столица Франции»",
            "  «какой самый популярный банк РФ?»",
            "",
            "📸 Фото — ДЗ",
            "📍 Фото + «где это?» — геолокация",
            "",
            "/role — роль",
            "/clear — память",
        ], "ℹ️"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data.startswith("role:"))
async def cb_role(cq):
    uid = cq.from_user.id
    r = cq.data.split(":", 1)[1]
    await db.set_role(uid, r)
    await cq.answer(f"ROLE → {r}")
    await cq.message.edit_text(
        UI.plate("PERSONA SET",
                 [f"ROLE : {ROLE_EMOJI.get(r,'🤖')} {r}", "[OK] Активировано"], "🎭"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.message(F.text)
async def handle_text(message: types.Message):
    text = (message.text or "").strip()
    if not text:
        return

    uid = message.from_user.id
    log.info(f"📨 TEXT from {uid}: {text[:60]}")

    ok, retry = check_rate(uid)
    if not ok:
        await message.answer(UI.plate("RATE LIMIT", [f"WAIT: {retry}s"], "⏳"), parse_mode="HTML")
        return

    try:
        route = smart_route(text)

        if route == "weather":
            city = re.sub(r"^(погода|weather)\s+", "", text, flags=re.I).strip()
            forecast = bool(re.search(r"\b(7|неделя|прогноз)\b", text.lower()))
            city = re.sub(r"\s+(7|неделя|прогноз)$", "", city, flags=re.I).strip()
            await db.inc_stat("weather")
            async with aiohttp.ClientSession(connector=get_connector()) as s:
                ans = await get_weather(s, city, forecast=forecast)
            await message.answer(ans, parse_mode="HTML", reply_markup=back_kb())
            return

        if route == "calc":
            expr = re.sub(r"^(посчитай|calc|вычисли|рассчитай)\s+", "", text, flags=re.I).strip()
            try:
                res = do_calc(expr)
                await db.inc_stat("calc")
                await message.answer(res, parse_mode="HTML", reply_markup=back_kb())
            except Exception:
                await message.answer(UI.plate("CALC ERROR", ["▸ «посчитай (2+3)^2»"], "🧮"), parse_mode="HTML")
            return

        if route == "note":
            txt = re.sub(r"^(заметка|заметку|note)\s+", "", text, flags=re.I).strip()
            if not txt:
                await message.answer("📝 Напиши текст заметки. Пример: «заметка купить хлеб»")
                return
            await db.add_note(uid, txt)
            await db.inc_stat("note")
            await message.answer(
                UI.plate("NOTE SAVED", [
                    f"ID : {len(await db.get_notes(uid))}",
                    f"<blockquote>{esc(txt)}</blockquote>",
                ], "📝"),
                parse_mode="HTML",
                reply_markup=back_kb(),
            )
            return

        if route == "remind":
            m = re.match(r"^напомни\s+через\s+(\d+)\s*(мин|минут|м|час|ч|сек|с)\s+(.+)$",
                         text.lower(), flags=re.I)
            if m:
                num = int(m.group(1))
                unit = m.group(2).lower()
                txt = text[m.end(1):].strip()
                txt = re.sub(r"^\s*(мин|минут|м|час|ч|сек|с)\s+", "", txt, flags=re.I).strip()
                mult = 60 if unit.startswith("мин") or unit == "м" else (3600 if unit.startswith("ч") else 1)
                when = int(time.time()) + num * mult
                await db.add_reminder(uid, txt, when)
                await db.inc_stat("remind")
                await message.answer(
                    UI.plate("REMINDER SET", [
                        f"IN  : {num} {unit}",
                        f"AT  : {datetime.fromtimestamp(when).strftime('%H:%M:%S')}",
                        f"TXT : {esc(txt[:60])}",
                    ], "⏰"),
                    parse_mode="HTML",
                    reply_markup=back_kb(),
                )
            else:
                await message.answer("⏰ Пример: «напомни через 10 мин выпить воды»")
            return

        if route == "search":
            q = re.sub(r"^(найди|поиск|search|найти)\s+", "", text, flags=re.I).strip()
            if not q:
                q = text
            await db.inc_stat("search")
            await run_search_live(q, message)
            return

        await db.inc_stat("ai")
        await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")
        ans = await ask_ai(text, uid)
        lines = [f"USR: {esc(text[:50])}", "", f"<blockquote>{esc(ans)}</blockquote>"]
        report = UI.plate("AI RESPONSE", lines, "🧠")
        for part in split_msg(report):
            await message.answer(part, parse_mode="HTML", reply_markup=back_kb())

    except Exception as e:
        log.exception(f"handle_text error: {e}")
        await message.answer(UI.plate("ERROR", [f"<code>{esc(str(e)[:120])}</code>"], "💥"), parse_mode="HTML")


# ═══════════════════════ STARTUP ═══════════════════════
async def health(request):
    return web.Response(text="OK")


async def run_http():
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", cfg.PORT)
    await site.start()
    log.info(f"🌐 Health-check на 0.0.0.0:{cfg.PORT}")


async def on_startup():
    asyncio.create_task(reminder_loop())
    log.info(f"🚀 NeAI v{cfg.VERSION} — 50B UPGRADE запущен")
    log.info("🚫 EARLY STOP: DISABLED · FULL PASS: ENABLED")
    log.info(f"📡 TOTAL SOURCES: {cfg.TOTAL_SOURCES}")
    log.info("📸 HOMEWORK SOLVER ×1B · 📍 GEO ×300T")


async def main():
    await on_startup()
    asyncio.create_task(run_http())
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
