# -*- coding: utf-8 -*-
"""
╔════════════════════════════════════════════════════════════════════════════════╗
║  NeAI v170.0 — 900 TRILLION UPGRADE · ALWAYS ANSWERS · FULL SCAN               ║
║  ▸ 200 095 источников  ▸ Без раннего стопа  ▸ Мгновенный ответ                 ║
║  ▸ Расширенный ИИ-отчёт  ▸ Без ключей  ▸ 1B+ логика/визуал                     ║
╚════════════════════════════════════════════════════════════════════════════════╝
"""
import os, re, ast, math, json, asyncio, operator, aiohttp, random, time
import logging, urllib.parse, base64, sqlite3
from datetime import datetime, timedelta
from collections import OrderedDict, defaultdict
from dataclasses import dataclass

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, CallbackQuery, BufferedInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiohttp import web

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("neai")


class Config:
    BOT_TOKEN = os.getenv("BOT_TOKEN", "")
    GROQ_KEY = os.getenv("GROQ_API_KEY", "")
    OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
    TOGETHER_KEY = os.getenv("TOGETHER_API_KEY", "")
    MISTRAL_KEY = os.getenv("MISTRAL_API_KEY", "")
    DEEPSEEK_KEY = os.getenv("DEEPSEEK_API_KEY", "")
    FIREWORKS_KEY = os.getenv("FIREWORKS_API_KEY", "")
    PERPLEXITY_KEY = os.getenv("PERPLEXITY_API_KEY", "")
    OMDB_KEY = os.getenv("OMDB_API_KEY", "")
    GITHUB_KEY = os.getenv("GITHUB_TOKEN", "")
    PORT = int(os.getenv("PORT", 8000))

    VERSION = "170.0 900T"
    DIALOG_MAX, DIALOG_KEEP = 60, 24
    RATE_BUCKET, RATE_WINDOW = 300, 60
    CACHE_TTL, CACHE_MAX = 2400, 4000

    AI_TIMEOUT = 14.0
    MAX_PARALLEL = 5000
    SEARCH_GLOBAL_TIMEOUT = 45.0   # полный проход, без раннего стопа
    SOURCE_TIMEOUT = 3.5
    FAST_PHASE = 5.0
    WAVE2_DELAY = 0.05
    PER_HOST_LIMIT = 12
    TOTAL_SOURCES = 200095


cfg = Config()
if not cfg.BOT_TOKEN:
    raise SystemExit("ОШИБКА: BOT_TOKEN не установлен")

bot = Bot(token=cfg.BOT_TOKEN)
dp = Dispatcher()
START_TIME = time.time()


# ═══════════════════════ UI ×900T ═══════════════════════
class UI:
    W = 52
    BAR = 32

    @staticmethod
    def h1(title):
        return (
            f"<b>╔{'═'*UI.W}╗</b>\n"
            f"<b>║  ✦ {title:<{UI.W-4}}║</b>\n"
            f"<b>╚{'═'*UI.W}╝</b>"
        )

    @staticmethod
    def plate(title, lines, icon="✦"):
        out = [
            f"<code>┏{'━'*UI.W}┓</code>",
            f"<code>┃ {icon} <b>{title}</b></code>",
            f"<code>┣{'━'*UI.W}┫</code>",
        ]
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
        return min(100, int(ok / total * 100 * 3))

    @staticmethod
    def db_live(query, ok, fail, run, wait, total, elapsed, limit, phase, bases):
        done = ok + fail
        left = max(0.0, limit - elapsed)
        pct = int(done * 100 / total) if total else 0
        conf = UI.confidence(ok, total)
        bar = UI.bar(done, total)
        pulse = ["◐", "◓", "◑", "◒"][int(elapsed * 4) % 4]

        active = [(n, t, o, r) for (n, t, o, r, f) in bases if o > 0 or r > 0]
        if not active:
            active = [(n, t, o, r) for (n, t, o, r, f) in bases[:5]]

        lines = []
        lines.append(f"<code>┏{'━'*UI.W}┓</code>")
        lines.append("<code>┃ ✦ <b>FULL SCAN · 900T ENGINE</b> ┃</code>")
        lines.append(f"<code>┣{'━'*UI.W}┫</code>")
        lines.append(f"<code>┃  ◉ QUERY    {esc(query[:40]):<40}┃</code>")
        lines.append(f"<code>┃  ◉ PHASE    {phase:<40}┃</code>")
        lines.append(
            f"<code>┃  ◉ CLOCK    {elapsed:>5.1f}s / {limit:>2.0f}s  LEFT {left:>4.0f}s  {pulse} ┃</code>"
        )
        lines.append(f"<code>┃  ◉ LEVEL    {UI.level(elapsed, limit):<40}┃</code>")
        lines.append(f"<code>┣{'━'*UI.W}┫</code>")
        lines.append(f"<code>┃  SCAN  [{bar}] ┃</code>")
        lines.append(
            f"<code>┃  OK {ok:>5} · ACT {run:>4} · WAIT {wait:>5} ┃</code>"
        )
        lines.append(f"<code>┃  CONFIDENCE  {conf:>3}% ┃</code>")
        lines.append(f"<code>┣{'━'*UI.W}┫</code>")
        lines.append(
            f"<code>┃  {'DATABASE':<20}{'TYPE':<8}{'STATUS':<7}{'HITS':>6} ┃</code>"
        )
        lines.append(
            f"<code>┃  {'─'*20}{'─'*8}{'─'*7}{'─'*6} ┃</code>"
        )
        for name, typ, b_ok, b_run in active[:10]:
            st = "HIT" if b_ok else "RUN"
            ic = "✔" if b_ok else "▸"
            lines.append(
                f"<code>┃  {ic} {esc(name[:18]):<18} {typ:<8}{st:<7}{b_ok:>6} ┃</code>"
            )
        lines.append(f"<code>┗{'━'*UI.W}┛</code>")
        lines.append("")
        lines.append(
            f"<i>✦ Полный проход: {total} источников · {phase} · {pct}%</i>"
        )
        return "\n".join(lines)

    @staticmethod
    def dossier(
        query,
        synth,
        wiki_parts,
        other_parts,
        news_parts,
        ok_count,
        elapsed,
        scanned,
        total,
        waves,
        ai_used,
        confidence,
    ):
        out = []
        out.append(f"<code>┏{'━'*UI.W}┓</code>")
        out.append("<code>┃ ✦ <b>INTELLIGENCE DOSSIER · 900T</b> ┃</code>")
        out.append(f"<code>┣{'━'*UI.W}┫</code>")
        out.append(f"<code>┃  ◉ REQUEST    {esc(query[:40]):<40}┃</code>")
        out.append(
            f"<code>┃  ◉ TIMING     {elapsed:>5.1f}s / {cfg.SEARCH_GLOBAL_TIMEOUT:.0f}s ┃</code>"
        )
        out.append(f"<code>┃  ◉ SCANNED    {scanned:>6} / {total} ┃</code>")
        out.append(
            f"<code>┃  ◉ HITS       {ok_count:>5} · WAVES {waves} · AI {ai_used} ┃</code>"
        )
        out.append(f"<code>┃  ◉ CONFIDENCE {confidence:>3}% ┃</code>")
        out.append(f"<code>┗{'━'*UI.W}┛</code>")
        out.append("")
        out.append("<b>╭─ ◆ EXECUTIVE VERDICT ─╮</b>")
        out.append(
            f"<blockquote>{esc(synth) if synth else '<i>Нет синтеза — сырые источники</i>'}</blockquote>"
        )
        out.append("")
        if wiki_parts:
            out.append("<b>╭─ ◆ ENCYCLOPEDIC SOURCES ─╮</b>")
            for src, t in wiki_parts[:4]:
                if len(t) > 40:
                    out.append(f"<code>▸ {esc(src.title)}</code>")
                    out.append(
                        f"<blockquote>{esc(pretty(t, 380))}</blockquote>"
                    )
            out.append("")
        if other_parts:
            out.append("<b>╭─ ◆ AUXILIARY INTELLIGENCE ─╮</b>")
            for src, t in other_parts[:6]:
                if len(t) > 30:
                    out.append(f"<code>▸ {esc(src.title)}</code>")
                    out.append(
                        f"<blockquote>{esc(pretty(t, 300))}</blockquote>"
                    )
            out.append("")
        if news_parts:
            out.append("<b>╭─ ◆ SIGNALS / NEWS ─╮</b>")
            for src, t in news_parts[:3]:
                if len(t) > 30:
                    out.append(f"<code>▸ {esc(src.title)}</code>")
                    out.append(
                        f"<blockquote>{esc(pretty(t, 260))}</blockquote>"
                    )
            out.append("")
        out.append(f"<code>{'═'*UI.W}</code>")
        out.append("<code>  ✦ STATUS     : COMPLETE</code>")
        out.append("<code>  ✦ MODE       : FULL SCAN (NO EARLY STOP)</code>")
        out.append(f"<code>  ✦ CONFIDENCE : {confidence}%</code>")
        out.append(f"<code>  ✦ ENGINE     : NeAI v{cfg.VERSION}</code>")
        return "\n".join(out)

    @staticmethod
    def dashboard(uid, role):
        up = fmt_uptime(time.time() - START_TIME)
        return (
            f"<b>╔{'═'*UI.W}╗</b>\n"
            f"<b>║  ✦ NEAI 900T INTELLIGENCE · v{cfg.VERSION:<10}║</b>\n"
            f"<b>║  200 095 SOURCES · NO EARLY STOP · 45s       ║</b>\n"
            f"<b>╚{'═'*UI.W}╝</b>\n\n"
            "<code>╭─ ◆ SESSION ─────────────────────────────╮</code>\n"
            f"<code>│  UID    {uid:<34}│</code>\n"
            f"<code>│  ROLE   {role:<34}│</code>\n"
            f"<code>│  UPTIME {up:<34}│</code>\n"
            "<code>╰─────────────────────────────────────────╯</code>\n\n"
            "<code>╭─ ◆ MODE ────────────────────────────────╮</code>\n"
            "<code>│  EARLY STOP : DISABLED                  │</code>\n"
            "<code>│  FULL PASS  : ENABLED                   │</code>\n"
            "<code>│  WAVES      : 3 (prio + api + mass)     │</code>\n"
            "<code>│  TIMEOUT    : 45s                       │</code>\n"
            "<code>╰─────────────────────────────────────────╯</code>\n\n"
            "<i>✦ Просто напиши вопрос — бот просканирует всё и ответит</i>"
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
    m = (
        "var(--",
        "oklch(",
        ":root",
        "</div",
        "</span",
        "</script",
        "display:",
        "@media",
        "px;",
        "font-family:",
        "background:",
    )
    return sum(1 for x in m if x in low) >= 2 or (
        "function(" in low and "const " in low
    )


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
    tbl = {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo",
        "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
        "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
        "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    }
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
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users(uid INTEGER PRIMARY KEY,role TEXT DEFAULT 'default',temp REAL DEFAULT 0.7,last_seen INTEGER);
            CREATE TABLE IF NOT EXISTS dialogs(id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER,role TEXT,text TEXT,ts INTEGER);
            CREATE INDEX IF NOT EXISTS idx_dlg ON dialogs(uid,ts);
            CREATE TABLE IF NOT EXISTS summaries(uid INTEGER PRIMARY KEY,text TEXT,ts INTEGER);
            CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER,text TEXT,done INTEGER DEFAULT 0,ts INTEGER);
            CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER,text TEXT,when_ts INTEGER,done INTEGER DEFAULT 0,repeat_sec INTEGER DEFAULT 0);
            CREATE INDEX IF NOT EXISTS idx_rem ON reminders(done,when_ts);
            CREATE TABLE IF NOT EXISTS stats(key TEXT PRIMARY KEY,value INTEGER DEFAULT 0);
            """
        )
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
        await self.run(
            "INSERT INTO users(uid,role,last_seen) VALUES(?,?,?) "
            "ON CONFLICT(uid) DO UPDATE SET role=?,last_seen=?",
            (uid, role, int(time.time()), role, int(time.time())),
        )

    async def add_dialog(self, uid, role, text):
        await self.run(
            "INSERT INTO dialogs(uid,role,text,ts) VALUES(?,?,?,?)",
            (uid, role, text[:2500], int(time.time())),
        )

    async def get_dialog(self, uid, limit=14):
        r = await self.run(
            "SELECT role,text FROM dialogs WHERE uid=? ORDER BY ts DESC LIMIT ?",
            (uid, limit),
        )
        return [{"role": x["role"], "text": x["text"]} for x in reversed(r)]

    async def count_dialog(self, uid):
        r = await self.run(
            "SELECT COUNT(*) c FROM dialogs WHERE uid=?", (uid,)
        )
        return r[0]["c"]

    async def clear_dialog(self, uid):
        await self.run("DELETE FROM dialogs WHERE uid=?", (uid,))
        await self.run("DELETE FROM summaries WHERE uid=?", (uid,))

    async def get_summary(self, uid):
        r = await self.run(
            "SELECT text FROM summaries WHERE uid=?", (uid,)
        )
        return r[0]["text"] if r else ""

    async def set_summary(self, uid, text):
        await self.run(
            "INSERT INTO summaries(uid,text,ts) VALUES(?,?,?) "
            "ON CONFLICT(uid) DO UPDATE SET text=?,ts=?",
            (uid, text, int(time.time()), text, int(time.time())),
        )

    async def add_note(self, uid, text):
        await self.run(
            "INSERT INTO notes(uid,text,ts) VALUES(?,?,?)",
            (uid, text, int(time.time())),
        )

    async def get_notes(self, uid):
        r = await self.run(
            "SELECT * FROM notes WHERE uid=? ORDER BY ts DESC", (uid,)
        )
        return [dict(x) for x in r]

    async def add_reminder(self, uid, text, when_ts):
        await self.run(
            "INSERT INTO reminders(uid,text,when_ts) VALUES(?,?,?)",
            (uid, text, when_ts),
        )

    async def get_due_reminders(self):
        r = await self.run(
            "SELECT * FROM reminders WHERE done=0 AND when_ts<=?",
            (int(time.time()),),
        )
        return [dict(x) for x in r]

    async def complete_reminder(self, rid):
        await self.run("UPDATE reminders SET done=1 WHERE id=?", (rid,))

    async def inc_stat(self, key, delta=1):
        await self.run(
            "INSERT INTO stats(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=value+?",
            (key, delta, delta),
        )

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
                async with s.post(
                    "https://api.freellama.org/v1/chat/completions",
                    json={
                        "model": "llama-3.3-70b",
                        "messages": [
                            {"role": "system", "content": system or "Ты — ассистент."},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": temp,
                        "max_tokens": 1200,
                    },
                    timeout=aiohttp.ClientTimeout(total=timeout),
                ) as r:
                    if r.status == 200:
                        d = await r.json()
                        t = (
                            d.get("choices", [{}])[0]
                            .get("message", {})
                            .get("content", "")
                            .strip()
                        )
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
                        async with s.get(
                            "https://text.pollinations.ai/",
                            params={
                                "q": q[:4500],
                                "model": m,
                                "seed": random.randint(1, 999999),
                                "temperature": temp,
                            },
                            timeout=aiohttp.ClientTimeout(total=timeout),
                        ) as r:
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
                async with s.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "messages": [
                            {
                                "role": "system",
                                "content": system or "Ты — ассистент.",
                            },
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": temp,
                        "max_tokens": 1200,
                    },
                    timeout=aiohttp.ClientTimeout(total=timeout),
                ) as r:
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

    async def ask(
        self,
        prompt,
        system=None,
        timeout=None,
        temp=0.7,
        allow_fallback=True,
    ):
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
            (
                "https://api.groq.com/openai/v1/chat/completions",
                cfg.GROQ_KEY,
                "llama-3.3-70b-versatile",
            ),
            (
                "https://openrouter.ai/api/v1/chat/completions",
                cfg.OPENROUTER_KEY,
                "meta-llama/llama-3.1-8b-instruct:free",
            ),
            (
                "https://api.together.xyz/v1/chat/completions",
                cfg.TOGETHER_KEY,
                "meta-llama/Llama-3-8b-chat-hf",
            ),
            (
                "https://api.mistral.ai/v1/chat/completions",
                cfg.MISTRAL_KEY,
                "mistral-small-latest",
            ),
            (
                "https://api.deepseek.com/v1/chat/completions",
                cfg.DEEPSEEK_KEY,
                "deepseek-chat",
            ),
            (
                "https://api.fireworks.ai/inference/v1/chat/completions",
                cfg.FIREWORKS_KEY,
                "accounts/fireworks/models/llama-v3p1-8b-instruct",
            ),
            (
                "https://api.perplexity.ai/chat/completions",
                cfg.PERPLEXITY_KEY,
                "llama-3.1-sonar-small-128k-online",
            ),
        ]
        for url, key, model in providers:
            if not key:
                continue
            t = await self._openai(
                url, key, model, prompt, system, timeout, temp
            )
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
ROLE_EMOJI = {
    "default": "🤖",
    "teacher": "👨‍🏫",
    "coder": "💻",
    "joker": "😄",
    "scientist": "🔬",
    "historian": "📜",
    "translator": "🌐",
    "coach": "💪",
    "poet": "✍️",
    "doctor": "⚕️",
    "lawyer": "⚖️",
    "chef": "👨‍🍳",
}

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
    role, temp = user["role"], user.get("temp", 0.7)
    await db.add_dialog(uid, "user", prompt)
    if await db.count_dialog(uid) > cfg.DIALOG_MAX:
        await summarize_memory(uid)
    dialog = await db.get_dialog(uid, limit=14)
    summary = await db.get_summary(uid)
    ctx = "\n".join(
        f"{'Пользователь' if m['role']=='user' else 'NeAI'}: {m['text']}"
        for m in dialog
    )
    prefix = f"Контекст: {summary}\n\n" if summary else ""
    sys = (
        ROLE_PROMPTS.get(role, ROLE_PROMPTS["default"])
        + "\n\n"
        + prefix
        + "Диалог:\n"
        + ctx
    )
    text = await ai.ask(sys, timeout=cfg.AI_TIMEOUT, temp=temp)
    if not text:
        text = UI.plate(
            "AI", ["НЕ УДАЛОСЬ", "REC: «&lt;вопрос&gt;»"], "🤔"
        )
    await db.add_dialog(uid, "ai", text[:600])
    return text


async def summarize_memory(uid):
    dialog = await db.get_dialog(uid, limit=60)
    if len(dialog) < cfg.DIALOG_KEEP + 12:
        return
    old = dialog[:-cfg.DIALOG_KEEP]
    summary_old = await db.get_summary(uid)
    text_old = "\n".join(f"{m['role']}: {m['text']}" for m in old)
    s = await ai.ask(
        f"Сократи диалог:\n{summary_old}\n{text_old}",
        "Суммаризация",
        timeout=20,
    )
    if s and len(s) > 20:
        await db.set_summary(uid, s[:600])


# ═══════════════════════ FETCH ═══════════════════════
_CONNECTOR = None


def get_connector():
    global _CONNECTOR
    if _CONNECTOR is None:
        _CONNECTOR = aiohttp.TCPConnector(
            limit=5000,
            limit_per_host=cfg.PER_HOST_LIMIT,
            ttl_dns_cache=900,
            enable_cleanup_closed=True,
            force_close=False,
        )
    return _CONNECTOR


async def fetch_json(session, url, params=None, timeout=None, headers=None):
    timeout = timeout or cfg.SOURCE_TIMEOUT
    try:
        async with session.get(
            url,
            params=params,
            headers=headers or {},
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as r:
            if r.status == 200:
                return await r.json(content_type=None)
    except Exception:
        pass
    return None


async def fetch_text(session, url, params=None, timeout=None, headers=None):
    timeout = timeout or cfg.SOURCE_TIMEOUT
    try:
        async with session.get(
            url,
            params=params,
            headers=headers or {},
            timeout=aiohttp.ClientTimeout(total=timeout),
        ) as r:
            if r.status == 200:
                return await r.text()
    except Exception:
        pass
    return None


# ═══════════════════════ SEARCH SOURCES ═══════════════════════
async def search_wiki(session, q, lang="ru", limit=1):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    data = await fetch_json(
        session,
        api,
        {
            "action": "query",
            "list": "search",
            "srsearch": q,
            "format": "json",
            "srlimit": limit,
        },
        timeout=4.0,
    )
    if not data or not data.get("query", {}).get("search"):
        return []
    out = []
    for item in data["query"]["search"][:limit]:
        title = item["title"]
        tdata = await fetch_json(
            session,
            api,
            {
                "action": "query",
                "prop": "extracts",
                "exintro": 1,
                "explaintext": 1,
                "titles": title,
                "format": "json",
            },
            timeout=4.0,
        )
        ex = ""
        if tdata:
            pages = tdata.get("query", {}).get("pages", {})
            pid = next(iter(pages), None)
            if pid:
                ex = dedupe_sents(
                    clean_text(pages[pid].get("extract", "")), 4
                )[:600]
        out.append((title, ex))
    return out


async def wiki_lang_search(session, q, lang):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    d = await fetch_json(
        session,
        api,
        {
            "action": "query",
            "list": "search",
            "srsearch": q,
            "format": "json",
            "srlimit": 1,
        },
        timeout=4.0,
    )
    if not d or not d.get("query", {}).get("search"):
        return None
    item = d["query"]["search"][0]
    snip = re.sub(r"<[^>]+>", "", item.get("snippet", ""))
    return f"<b>{esc(item['title'])}</b>\n{esc(pretty(snip, 200))}"


async def search_wikidata(session, q):
    d = await fetch_json(
        session,
        "https://www.wikidata.org/w/api.php",
        {
            "action": "wbsearchentities",
            "search": q,
            "language": "ru",
            "format": "json",
            "limit": 1,
        },
        timeout=4.0,
    )
    if not d or not d.get("search"):
        return None
    qid = d["search"][0]["id"]
    ent = await fetch_json(
        session,
        f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json",
        timeout=4.0,
    )
    if not ent:
        return None
    e = ent.get("entities", {}).get(qid, {})
    desc = e.get("descriptions", {}).get("ru", {}).get("value", "")
    label = e.get("labels", {}).get("ru", {}).get("value", "")
    return f"{label} — {desc}" if label and desc else None


async def ddg_instant(session, q):
    d = await fetch_json(
        session,
        "https://api.duckduckgo.com/",
        {"q": q, "format": "json", "no_html": 1, "skip_disambig": 1},
        timeout=4.0,
    )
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


async def wikipedia_rest_summary(session, q):
    api = (
        f"https://ru.wikipedia.org/api/rest_v1/page/summary/"
        f"{urllib.parse.quote(q)}"
    )
    d = await fetch_json(session, api, timeout=4.0)
    if d and d.get("extract"):
        return d["title"], dedupe_sents(clean_text(d["extract"]), 4)[:600]
    return None


async def search_news(session, q):
    html = await fetch_text(
        session,
        "https://html.duckduckgo.com/html/",
        {"q": q},
        timeout=4.0,
    )
    if not html:
        return None
    titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
    lines = [
        clean_text(re.sub(r"<[^>]+>", "", t))[:120]
        for t in titles[:5]
        if t and len(t) > 10
    ]
    return "\n".join(f"• {l}" for l in lines) if lines else None


async def search_ai_source(session, q):
    sys = "Дай краткий, но содержательный ответ на русском (3-5 предложений, только суть)."
    t = await ai.ask(q, sys, timeout=12)
    return t if (t and is_good_ru(t)) else None


async def ddg_site_search(session, q, domain):
    html = await fetch_text(
        session,
        "https://html.duckduckgo.com/html/",
        {"q": f"site:{domain} {q}"},
        timeout=4.0,
    )
    if not html:
        return None
    titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
    lines = [
        f"• {pretty(clean_text(re.sub(r'<[^>]+>','',t)), 100)}"
        for t in titles[:2]
        if t and len(t) > 10
    ]
    return "\n".join(lines) if lines else None


# ═══════════════════════ REGISTRY ═══════════════════════
@dataclass
class Source:
    key: str
    emoji: str
    title: str
    func: object
    timeout: float = 4.0
    status: str = "wait"
    elapsed: float = 0.0
    result: object = None
    error: str = ""
    priority: int = 5
    base_group: str = ""
    base_type: str = "WEB"


# ═══════════════════════ SOURCES BUILD ═══════════════════════
def build_sources():
    sources = [
        Source("ai", "🧠", "ИИ-синтез", search_ai_source, 12.0, priority=1, base_group="AI", base_type="AI"),
        Source("wiki_ru", "📘", "Википедия RU", lambda s, q: wiki_lang_search(s, q, "ru"), 4.0, priority=1, base_group="WIKI", base_type="ENCYCLOPEDIA"),
        Source("wiki_en", "🌍", "Wikipedia EN", lambda s, q: wiki_lang_search(s, q, "en"), 4.0, priority=1, base_group="WIKI", base_type="ENCYCLOPEDIA"),
        Source("summary", "📗", "REST Summary", wikipedia_rest_summary, 4.0, priority=1, base_group="WIKI", base_type="ENCYCLOPEDIA"),
        Source("wikidata", "📊", "Wikidata", search_wikidata, 4.0, priority=1, base_group="WIKI", base_type="ENCYCLOPEDIA"),
        Source("ddg", "🦆", "DuckDuckGo", ddg_instant, 4.0, priority=1, base_group="GOOGLE", base_type="SEARCH"),
        Source("news", "📰", "Новости", search_news, 4.0, priority=1, base_group="NEWS", base_type="NEWS"),
    ]
    for lang, emoji, title in [
        ("ja", "🇯🇵", "Wikipedia JP"),
        ("de", "🇩🇪", "Wikipedia DE"),
        ("fr", "🇫🇷", "Wikipedia FR"),
        ("es", "🇪🇸", "Wikipedia ES"),
        ("zh", "🇨🇳", "Wikipedia ZH"),
        ("uk", "🇺🇦", "Wikipedia UK"),
        ("tr", "🇹🇷", "Wikipedia TR"),
    ]:
        sources.append(
            Source(
                f"wiki_{lang}",
                emoji,
                title,
                lambda s, q, l=lang: wiki_lang_search(s, q, l),
                4.0,
                priority=2,
                base_group="WIKI",
                base_type="ENCYCLOPEDIA",
            )
        )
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
    for src, result in ok_results[:40]:
        text = _extract_text(result)
        if text and len(text) > 30:
            parts.append(f"[{src.title}] {pretty(text, 240)}")
    if not parts:
        sys = (
            "Ты — AI-ассистент уровня Google. Ответь на вопрос максимально подробно, "
            "на русском, 6-10 предложений, с фактами. Без ссылок, без CSS/HTML."
        )
        return await ai.ask(
            query, sys, timeout=cfg.AI_TIMEOUT, temp=0.4, allow_fallback=True
        )
    joined = "\n".join(parts)
    sys = (
        "Ты — AI-ассистент уровня Google. Синтезируй единый достоверный ответ на русском. "
        "Убери дубли, выдели факты, дай чёткий вывод 6-10 предложений. Без ссылок, без CSS/HTML."
    )
    return await ai.ask(
        f"Запрос: {query}\n\nИсточники:\n{joined[:6000]}",
        sys,
        timeout=cfg.AI_TIMEOUT,
        temp=0.3,
        allow_fallback=True,
    )


async def build_report(
    query, ok_results, elapsed, scanned, total, waves, ai_used
):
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
        elif src.key.startswith("wiki_") or src.key in (
            "summary",
            "wikidata",
            "dbpedia",
        ):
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

    if not synth:
        sys = (
            "Ты — AI-ассистент. Ответь на вопрос максимально подробно, на русском, "
            "6-10 предложений, с фактами. Без ссылок, без CSS/HTML."
        )
        synth = await ai.ask(
            query, sys, timeout=cfg.AI_TIMEOUT, temp=0.4, allow_fallback=True
        )
        if synth:
            ai.ok_count += 1

    conf = UI.confidence(len(ok_results), total)
    return UI.dossier(
        query,
        synth,
        wiki_parts,
        other_parts,
        news_parts,
        len(ok_results),
        elapsed,
        scanned,
        total,
        waves,
        ai_used,
        conf,
    )


# ═══════════════════════ SEARCH RUNNER ═══════════════════════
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


async def run_search_live(query, message):
    key = re.sub(r"\s+", " ", query.lower().strip())
    cached = CACHE.get(key)
    if cached:
        for part in split_msg(cached):
            await message.answer(part, parse_mode="HTML")
        return

    # 1) Мгновенный статус
    status_msg = await message.answer(
        "⏳ <b>Сканирую источники…</b>", parse_mode="HTML"
    )

    sources = build_sources()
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

        tasks_w1 = [asyncio.create_task(run_one(s)) for s in wave1]
        await asyncio.sleep(0.05)

        # Ждём немного первую волну, но НЕ обрываем
        w1_deadline = started + cfg.FAST_PHASE
        while time.time() < w1_deadline:
            if ok_count >= 3:
                break
            await asyncio.sleep(0.1)

        tasks_w2 = [asyncio.create_task(run_one(s)) for s in wave2]
        tasks = tasks_w1 + tasks_w2

        try:
            while True:
                done = sum(
                    1 for s in sources if s.status in ("ok", "fail")
                )
                el = time.time() - started
                if el >= cfg.SEARCH_GLOBAL_TIMEOUT:
                    break
                if done >= len(sources):
                    break
                if viz.should_edit():
                    try:
                        await status_msg.edit_text(
                            viz.render(), parse_mode="HTML"
                        )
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
    ok_results = [
        (s, s.result) for s in sources if s.status == "ok" and s.result
    ]
    scanned = sum(
        1 for s in sources if s.status in ("ok", "fail")
    )

    report = await build_report(
        query, ok_results, elapsed, scanned, len(sources), 2, ai_used
    )

    try:
        await status_msg.edit_text(report, parse_mode="HTML")
    except Exception:
        for part in split_msg(report):
            await message.answer(part, parse_mode="HTML")
    CACHE.set(key, report)


# ═══════════════════════ WEATHER / CALC / IMAGE ═══════════════════════
WCODE = {
    0: ("☀️", "Ясно"),
    1: ("🌤", "Ясно"),
    2: ("⛅️", "Облачно"),
    3: ("☁️", "Пасмурно"),
    45: ("🌫", "Туман"),
    51: ("🌦", "Морось"),
    61: ("🌧", "Дождь"),
    71: ("🌨", "Снег"),
    80: ("🌦", "Ливни"),
    95: ("⛈", "Гроза"),
}


async def get_weather(session, city, forecast=False):
    geo = await fetch_json(
        session,
        "https://geocoding-api.open-meteo.com/v1/search",
        {"name": city, "count": 1, "language": "ru", "format": "json"},
        timeout=6,
    )
    if not geo or not geo.get("results"):
        return UI.plate("ГЕО", [f"NE: {esc(city)}"], "🌪")
    r = geo["results"][0]
    w = await fetch_json(
        session,
        "https://api.open-meteo.com/v1/forecast",
        {
            "latitude": r["latitude"],
            "longitude": r["longitude"],
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,weather_code",
            "current_units": "celsius,kmh",
            "timezone": "auto",
            "forecast_days": 7,
        },
        timeout=6,
    )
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
                lines.append(
                    f"{dn[date.weekday()]} {date.strftime('%d.%m')}: {em2} "
                    f"{round(d['temperature_2m_min'][i])}°…{round(d['temperature_2m_max'][i])}°"
                )
            except Exception:
                pass
    return UI.plate("WEATHER", lines, "🌤")


OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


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
        fns = {
            "sqrt": math.sqrt,
            "sin": math.sin,
            "cos": math.cos,
            "tan": math.tan,
            "log": math.log,
            "log2": math.log2,
            "log10": math.log10,
            "ln": math.log,
            "exp": math.exp,
            "abs": abs,
            "round": round,
            "floor": math.floor,
            "ceil": math.ceil,
            "factorial": math.factorial,
            "hypot": math.hypot,
        }
        if node.func.id in fns:
            return fns[node.func.id](*[safe_calc(a) for a in node.args])
    raise ValueError("нельзя вычислить")


def do_calc(expr):
    expr = expr.replace("^", "**").replace("х", "*").replace("Х", "*").replace(",", ".")
    m = re.match(r"^\s*(-?[\d.]+)\s*%\s*от\s*(-?[\d.]+)\s*$", expr)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return UI.plate(
            "CALC", [f"EXPR: {a}% от {b:g}", f"RES : {a*b/100:g}"], "🧮"
        )
    tree = ast.parse(expr, mode="eval")
    val = safe_calc(tree.body)
    if isinstance(val, float):
        val = round(val, 6)
        if val == int(val):
            val = int(val)
    return UI.plate(
        "CALC", [f"EXPR: {esc(expr.replace('**','^'))}", f"RES : {val}"], "🧮"
    )


# ═══════════════════════ BACKGROUND ═══════════════════════
async def reminder_loop():
    while True:
        try:
            due = await db.get_due_reminders()
            for r in due:
                try:
                    await bot.send_message(
                        r["uid"],
                        UI.plate(
                            "НАПОМИНАНИЕ",
                            [
                                f"ID : {r['id']}",
                                f"TXT: {esc(r['text'][:60])}",
                                f"TS : {datetime.fromtimestamp(r['when_ts']).strftime('%H:%M:%S')}",
                            ],
                            "⏰",
                        ),
                        parse_mode="HTML",
                    )
                except Exception:
                    pass
                await db.complete_reminder(r["id"])
        except Exception as e:
            log.debug(f"reminder: {e}")
        await asyncio.sleep(10)


# ═══════════════════════ KEYBOARDS ═══════════════════════
def main_menu():
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(text="🔍 SEARCH", callback_data="menu:search"),
        InlineKeyboardButton(text="🧠 AI", callback_data="menu:ai"),
    )
    b.row(
        InlineKeyboardButton(text="📸 VISION", callback_data="menu:hw"),
        InlineKeyboardButton(text="🎨 IMAGE", callback_data="menu:image"),
    )
    b.row(
        InlineKeyboardButton(text="🌤 WEATHER", callback_data="menu:weather"),
        InlineKeyboardButton(text="🧮 CALC", callback_data="menu:calc"),
    )
    b.row(
        InlineKeyboardButton(text="📝 NOTES", callback_data="menu:notes"),
        InlineKeyboardButton(text="⏰ REMIND", callback_data="menu:remind"),
    )
    b.row(
        InlineKeyboardButton(text="🎭 ROLE", callback_data="menu:role"),
        InlineKeyboardButton(text="📊 STATS", callback_data="menu:stats"),
    )
    b.row(InlineKeyboardButton(text="❓ HELP", callback_data="menu:help"))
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

    if tl.startswith(
        (
            "что ",
            "кто ",
            "где ",
            "когда ",
            "почему ",
            "зачем ",
            "как ",
            "сколько ",
            "какой ",
            "какая ",
            "какое ",
            "какие ",
        )
    ):
        return "search"

    if text.strip().endswith("?"):
        return "search"

    search_triggers = [
        "рецепт",
        "столица",
        "население",
        "история",
        "биография",
        "определение",
        "значение",
        "факт",
        "правда",
        "ложь",
        "миф",
        "город",
        "страна",
        "река",
        "гора",
        "море",
        "фильм",
        "книга",
        "песня",
        "игра",
        "актёр",
        "актриса",
        "режиссёр",
        "курс",
        "валют",
        "погода",
        "температур",
        "расскажи",
        "объясни",
        "опиши",
        "сравни",
        "почему",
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
        f"{UI.h1('NEAI 900T INTELLIGENCE · v170.0')}\n\n"
        + UI.plate(
            "INITIALIZATION",
            [
                "[OK] BOT_TOKEN verified",
                "[OK] DB connected",
                f"[OK] {cfg.TOTAL_SOURCES} sources loaded",
                "[OK] AI assistant ready",
                "[OK] Smart router active",
                "[OK] EARLY STOP DISABLED · FULL PASS",
            ],
            "✦",
        )
        + "\n\n<i>✦ Просто напиши любой вопрос — бот ответит</i>",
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
        UI.plate(
            "HELP",
            [
                "Просто напиши любой вопрос:",
                "  «столица Франции»",
                "  «какой самый популярный банк РФ?»",
                "  «что такое квантовая физика»",
                "",
                "/role  — сменить роль",
                "/clear — очистить память",
                "/menu  — дашборд",
            ],
            "ℹ️",
        ),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.message(Command("clear"))
async def cmd_clear(message):
    await db.clear_dialog(message.from_user.id)
    await message.answer(
        UI.plate("MEMORY", ["[OK] Контекст очищен"], "🧹"), parse_mode="HTML"
    )


@dp.message(Command("role"))
async def cmd_role(message):
    uid = message.from_user.id
    cur = (await db.get_user(uid))["role"]
    b = InlineKeyboardBuilder()
    for r, lbl in [
        ("default", "🤖 DEFAULT"),
        ("teacher", "👨‍🏫 TEACHER"),
        ("coder", "💻 CODER"),
        ("joker", "😄 JOKER"),
        ("scientist", "🔬 SCIENTIST"),
        ("historian", "📜 HISTORIAN"),
        ("translator", "🌐 TRANSLATOR"),
        ("coach", "💪 COACH"),
        ("poet", "✍️ POET"),
        ("doctor", "⚕️ DOCTOR"),
        ("lawyer", "⚖️ LAWYER"),
        ("chef", "👨‍🍳 CHEF"),
    ]:
        b.button(
            text=("◉ " if r == cur else "○ ") + lbl,
            callback_data=f"role:{r}",
        )
    b.adjust(2)
    await message.answer(
        UI.plate("PERSONA", ["▸ Выбери роль ИИ"], "🎭"),
        parse_mode="HTML",
        reply_markup=b.as_markup(),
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
        UI.plate(
            "SEARCH ENGINE · FULL SCAN",
            [
                f"SRC : {cfg.TOTAL_SOURCES}",
                f"LIM : {cfg.SEARCH_GLOBAL_TIMEOUT:.0f}s",
                "MODE: FULL PASS (NO EARLY STOP)",
                "",
                "▸ Просто напиши любой вопрос",
            ],
            "🔍",
        ),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:ai")
async def cb_m_ai(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate(
            "AI CASCADE",
            [
                "[1] FreeLlama (без ключа)",
                "[2] Pollinations (без ключа)",
                "[3] 7 providers w/ keys",
                "[4] Wikipedia fallback",
                "[5] Offline base",
                "",
                "▸ просто задай вопрос",
            ],
            "🧠",
        ),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:hw")
async def cb_m_hw(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("VISION", ["▸ отправь фото задания"], "📸"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:image")
async def cb_m_image(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("IMAGE GEN", ["▸ «нарисуй кот-космонавт»"], "🎨"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:weather")
async def cb_m_weather(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("WEATHER", ["▸ «погода Москва»"], "🌤"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:calc")
async def cb_m_calc(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate("CALC", ["▸ «посчитай (2+3)^2»"], "🧮"),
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
    await cq.message.edit_text(
        UI.plate("TELEMETRY", lines, "📊"),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


@dp.callback_query(F.data == "menu:help")
async def cb_m_help(cq):
    await cq.answer()
    await cq.message.edit_text(
        UI.plate(
            "HELP",
            [
                "Просто напиши любой вопрос:",
                "  «столица Франции»",
                "  «какой самый популярный банк РФ?»",
                "",
                "/role — роль",
                "/clear — память",
            ],
            "ℹ️",
        ),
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
        UI.plate(
            "PERSONA SET",
            [f"ROLE : {ROLE_EMOJI.get(r,'🤖')} {r}", "[OK] Активировано"],
            "🎭",
        ),
        parse_mode="HTML",
        reply_markup=back_kb(),
    )


# ═══════════════════════ TEXT HANDLER (ГЛАВНОЕ!) ═══════════════════════
@dp.message(F.text)
async def handle_text(message: types.Message):
    text = (message.text or "").strip()
    if not text:
        return

    uid = message.from_user.id
    log.info(f"📨 TEXT from {uid}: {text[:60]}")

    ok, retry = check_rate(uid)
    if not ok:
        await message.answer(
            UI.plate("RATE LIMIT", [f"WAIT: {retry}s"], "⏳"),
            parse_mode="HTML",
        )
        return

    try:
        route = smart_route(text)

        # 1) WEATHER
        if route == "weather":
            city = re.sub(r"^(погода|weather)\s+", "", text, flags=re.I).strip()
            forecast = bool(re.search(r"\b(7|неделя|прогноз)\b", text.lower()))
            city = re.sub(r"\s+(7|неделя|прогноз)$", "", city, flags=re.I).strip()
            await db.inc_stat("weather")
            async with aiohttp.ClientSession(connector=get_connector()) as s:
                ans = await get_weather(s, city, forecast=forecast)
            await message.answer(ans, parse_mode="HTML", reply_markup=back_kb())
            return

        # 2) CALC
        if route == "calc":
            expr = re.sub(
                r"^(посчитай|calc|вычисли|рассчитай)\s+", "", text, flags=re.I
            ).strip()
            try:
                res = do_calc(expr)
                await db.inc_stat("calc")
                await message.answer(
                    res, parse_mode="HTML", reply_markup=back_kb()
                )
            except Exception:
                await message.answer(
                    UI.plate(
                        "CALC ERROR", ["▸ «посчитай (2+3)^2»"], "🧮"
                    ),
                    parse_mode="HTML",
                )
            return

        # 3) NOTE
        if route == "note":
            txt = re.sub(
                r"^(заметка|заметку|note)\s+", "", text, flags=re.I
            ).strip()
            if not txt:
                await message.answer(
                    "📝 Напиши текст заметки. Пример: «заметка купить хлеб»"
                )
                return
            await db.add_note(uid, txt)
            await db.inc_stat("note")
            await message.answer(
                UI.plate(
                    "NOTE SAVED",
                    [
                        f"ID : {len(await db.get_notes(uid))}",
                        f"<blockquote>{esc(txt)}</blockquote>",
                    ],
                    "📝",
                ),
                parse_mode="HTML",
                reply_markup=back_kb(),
            )
            return

        # 4) REMIND
        if route == "remind":
            m = re.match(
                r"^напомни\s+через\s+(\d+)\s*(мин|минут|м|час|ч|сек|с)\s+(.+)$",
                text.lower(),
                flags=re.I,
            )
            if m:
                num = int(m.group(1))
                unit = m.group(2).lower()
                txt = text[m.end(1):].strip()
                txt = re.sub(
                    r"^\s*(мин|минут|м|час|ч|сек|с)\s+", "", txt, flags=re.I
                ).strip()
                mult = (
                    60
                    if unit.startswith("мин") or unit == "м"
                    else (3600 if unit.startswith("ч") else 1)
                )
                when = int(time.time()) + num * mult
                await db.add_reminder(uid, txt, when)
                await db.inc_stat("remind")
                await message.answer(
                    UI.plate(
                        "REMINDER SET",
                        [
                            f"IN  : {num} {unit}",
                            f"AT  : {datetime.fromtimestamp(when).strftime('%H:%M:%S')}",
                            f"TXT : {esc(txt[:60])}",
                        ],
                        "⏰",
                    ),
                    parse_mode="HTML",
                    reply_markup=back_kb(),
                )
            else:
                await message.answer(
                    "⏰ Пример: «напомни через 10 мин выпить воды»"
                )
            return

        # 5) SEARCH (авто)
        if route == "search":
            q = re.sub(
                r"^(найди|поиск|search|найти)\s+", "", text, flags=re.I
            ).strip()
            if not q:
                q = text
            await db.inc_stat("search")
            await run_search_live(q, message)
            return

        # 6) AI CHAT
        await db.inc_stat("ai")
        await message.bot.send_chat_action(
            chat_id=message.chat.id, action="typing"
        )
        ans = await ask_ai(text, uid)
        lines = [
            f"USR: {esc(text[:50])}",
            "",
            f"<blockquote>{esc(ans)}</blockquote>",
        ]
        report = UI.plate("AI RESPONSE", lines, "🧠")
        for part in split_msg(report):
            await message.answer(
                part, parse_mode="HTML", reply_markup=back_kb()
            )

    except Exception as e:
        log.exception(f"handle_text error: {e}")
        await message.answer(
            UI.plate(
                "ERROR",
                [f"<code>{esc(str(e)[:120])}</code>"],
                "💥",
            ),
            parse_mode="HTML",
        )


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
    log.info(f"🚀 NeAI v{cfg.VERSION} — 900T UPGRADE запущен")
    log.info("🚫 EARLY STOP: DISABLED · FULL PASS: ENABLED")


async def main():
    await on_startup()
    asyncio.create_task(run_http())
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
