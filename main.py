# -*- coding: utf-8 -*-
"""
╔════════════════════════════════════════════════════════════════════════════════╗
║  NeAI v201.0 — GROK-PRIMARY · LIVE SEARCH · HW SOLVER                          ║
║  ▸ Grok (xAI) основной  ▸ Реальные поисковые адаптеры  ▸ ДЗ по фото            ║
║  ▸ Меню: NeAI / Grok / 🔍 Поиск                                                ║
╚════════════════════════════════════════════════════════════════════════════════╝
"""
import os, re, asyncio, aiohttp, random, time, logging, urllib.parse, base64, sqlite3
from collections import OrderedDict, defaultdict
from dataclasses import dataclass

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger("neai")


# ═══════════════════════ CONFIG ═══════════════════════
class Config:
    BOT_TOKEN = os.getenv("BOT_TOKEN", "")
    GROK_KEY = os.getenv("GROK_API_KEY", "")          # xAI Grok — основной
    GROK_MODEL = os.getenv("GROK_MODEL", "grok-3")
    GROQ_KEY = os.getenv("GROQ_API_KEY", "")
    OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
    TOGETHER_KEY = os.getenv("TOGETHER_API_KEY", "")
    MISTRAL_KEY = os.getenv("MISTRAL_API_KEY", "")
    DEEPSEEK_KEY = os.getenv("DEEPSEEK_API_KEY", "")
    FIREWORKS_KEY = os.getenv("FIREWORKS_API_KEY", "")
    PERPLEXITY_KEY = os.getenv("PERPLEXITY_API_KEY", "")
    OPENAI_KEY = os.getenv("OPENAI_API_KEY", "")
    VERSION = "201.0 Grok-Primary"

    DIALOG_MAX, DIALOG_KEEP = 60, 24
    RATE_BUCKET, RATE_WINDOW = 300, 60
    CACHE_TTL, CACHE_MAX = 2400, 4000

    AI_TIMEOUT = 20.0
    SEARCH_GLOBAL_TIMEOUT = 24.0
    SOURCE_TIMEOUT = 5.0
    PER_HOST_LIMIT = 4
    TOTAL_SOURCES = 0

    MIN_PHOTO = 1000
    MAX_PHOTO = 12 * 1024 * 1024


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
        lines.append(f"<i>✦ Адаптеров: {total} · успешных: {ok} · ошибок/пусто: {fail} · {phase}</i>")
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
            "<code>┃ ✦ <b>HOMEWORK SOLVER</b> ┃</code>",
            f"<code>┣{'━'*UI.W}┫</code>",
            f"<code>┃  ◉ MODEL    {esc(str(model)):<38}┃</code>",
            f"<code>┃  ◉ LEVEL    {esc(str(level)):<38}┃</code>",
            f"<code>┃  ◉ TIMING   {elapsed:>5.1f}s ┃</code>",
            f"<code>┗{'━'*UI.W}┛</code>",
            "",
            f"<blockquote>{esc(text)}</blockquote>",
        ])

    @staticmethod
    def dashboard(uid, role, mode):
        up = fmt_uptime(time.time() - START_TIME)
        mlabel = "Grok (xAI)" if mode == "grok" else "NeAI"
        return (
            f"<b>╔{'═'*UI.W}╗</b>\n"
            f"<b>║  ✦ NEAI INTELLIGENCE · v{cfg.VERSION:<18}║</b>\n"
            f"<b>║  GROK-PRIMARY · LIVE SOURCES                  ║</b>\n"
            f"<b>╚{'═'*UI.W}╝</b>\n\n"
            f"<code>╭─ ◆ SESSION ─────────────────────────────╮</code>\n"
            f"<code>│  UID    {uid:<34}│</code>\n"
            f"<code>│  ROLE   {role:<34}│</code>\n"
            f"<code>│  MODE   {mlabel:<34}│</code>\n"
            f"<code>│  UPTIME {up:<34}│</code>\n"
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
        CREATE TABLE IF NOT EXISTS users(uid INTEGER PRIMARY KEY, role TEXT DEFAULT 'default', temp REAL DEFAULT 0.7, last_seen INTEGER, mode TEXT DEFAULT 'grok');
        CREATE TABLE IF NOT EXISTS dialogs(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, role TEXT, text TEXT, ts INTEGER);
        CREATE INDEX IF NOT EXISTS idx_dlg ON dialogs(uid, ts);
        CREATE TABLE IF NOT EXISTS summaries(uid INTEGER PRIMARY KEY, text TEXT, ts INTEGER);
        CREATE TABLE IF NOT EXISTS stats(key TEXT PRIMARY KEY, value INTEGER DEFAULT 0);
        """)
        cols = {row[1] for row in c.execute("PRAGMA table_info(users)").fetchall()}
        if "mode" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN mode TEXT DEFAULT 'grok'")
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
        if r:
            return dict(r[0])
        return {"uid": uid, "role": "default", "temp": 0.7, "mode": "grok"}

    async def set_mode(self, uid, mode):
        await self.run(
            "INSERT INTO users(uid, mode, last_seen) VALUES(?,?,?) "
            "ON CONFLICT(uid) DO UPDATE SET mode=?, last_seen=?",
            (uid, mode, int(time.time()), mode, int(time.time())))

    async def set_role(self, uid, role):
        await self.run(
            "INSERT INTO users(uid, role, last_seen) VALUES(?,?,?) "
            "ON CONFLICT(uid) DO UPDATE SET role=?, last_seen=?",
            (uid, role, int(time.time()), role, int(time.time())))

    async def add_dialog(self, uid, role, text):
        await self.run("INSERT INTO dialogs(uid, role, text, ts) VALUES(?,?,?,?)",
                       (uid, role, text[:2500], int(time.time())))

    async def get_dialog(self, uid, limit=14):
        r = await self.run("SELECT role, text FROM dialogs WHERE uid=? ORDER BY ts DESC LIMIT ?", (uid, limit))
        return [{"role": x["role"], "text": x["text"]} for x in reversed(r)]

    async def count_dialog(self, uid):
        r = await self.run("SELECT COUNT(*) c FROM dialogs WHERE uid=?", (uid,))
        return r[0]["c"]

    async def trim_dialog(self, uid, keep):
        await self.run(
            "DELETE FROM dialogs WHERE uid=? AND id NOT IN "
            "(SELECT id FROM dialogs WHERE uid=? ORDER BY ts DESC LIMIT ?)",
            (uid, uid, keep))

    async def clear_dialog(self, uid):
        await self.run("DELETE FROM dialogs WHERE uid=?", (uid,))
        await self.run("DELETE FROM summaries WHERE uid=?", (uid,))

    async def get_summary(self, uid):
        r = await self.run("SELECT text FROM summaries WHERE uid=?", (uid,))
        return r[0]["text"] if r else ""

    async def set_summary(self, uid, text):
        await self.run(
            "INSERT INTO summaries(uid, text, ts) VALUES(?,?,?) "
            "ON CONFLICT(uid) DO UPDATE SET text=?, ts=?",
            (uid, text, int(time.time()), text, int(time.time())))

    async def inc_stat(self, key, delta=1):
        await self.run(
            "INSERT INTO stats(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=value+?",
            (key, delta, delta))

    async def get_stats(self):
        r = await self.run("SELECT key, value FROM stats")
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
    POLLI_MODELS = ["openai", "mistral", "llama", "deepseek"]

    def __init__(self):
        self.ok_count = 0
        self.fail_count = 0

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
                                        "temperature": temp, "max_tokens": 2400},
                                  timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                    if r.status == 200:
                        d = await r.json()
                        t = d["choices"][0]["message"]["content"].strip()
                        if t and not is_css_or_html(t):
                            return clean_text(t)
        except Exception:
            pass
        return ""

    async def _freellama(self, prompt, system, timeout, temp):
        try:
            async with aiohttp.ClientSession() as s:
                async with s.post("https://api.freellama.org/v1/chat/completions",
                                  json={"model": "llama-3.3-70b",
                                        "messages": [{"role": "system", "content": system or "Ты — ассистент."},
                                                     {"role": "user", "content": prompt}],
                                        "temperature": temp, "max_tokens": 2400},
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

    async def ask(self, prompt, system=None, timeout=None, temp=0.7,
                  allow_fallback=True, prefer_grok=True):
        timeout = timeout or cfg.AI_TIMEOUT

        # 1) GROK (xAI) — основной
        if prefer_grok and cfg.GROK_KEY:
            t = await self._openai("https://api.x.ai/v1/chat/completions",
                                   cfg.GROK_KEY, cfg.GROK_MODEL, prompt, system, timeout, temp)
            if t:
                self.ok_count += 1
                return t

        # 2) платные/личные ключи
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

        # 3) бесплатные фолбэки
        t = await self._freellama(prompt, system, timeout, temp)
        if t:
            self.ok_count += 1
            return t
        t = await self._polli(prompt, system, timeout, temp)
        if t:
            self.ok_count += 1
            return t

        # 4) Википедия
        if allow_fallback:
            wiki = await self._wiki_fallback(prompt)
            if wiki:
                self.ok_count += 1
                return f"📚 <b>Из Википедии:</b>\n{wiki}"

        # 5) оффлайн-ответы
        off = offline_answer(prompt)
        if off:
            return off

        self.fail_count += 1
        return ""


ai = AICascade()


# ═══════════════════════ ROLES / OFFLINE ═══════════════════════
ROLE_PROMPTS = {
    "default": "Ты — NeAI, умный универсальный ассистент. Отвечай на языке пользователя, по делу, без воды, без ссылок, без CSS/HTML.",
}

OFFLINE_QA = {
    "столица франции": "🏙 Столица Франции — <b>Париж</b>.",
    "столица россии": "🏙 Столица России — <b>Москва</b>.",
    "столица рф": "🏙 Столица РФ — <b>Москва</b>.",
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


SYSTEM_STYLE = (
    "Ты — сильный универсальный ИИ-помощник NeAI. Твоя задача — максимально точно и полезно "
    "решать запрос пользователя. Отвечай на языке пользователя. Сначала пойми намерение и контекст; "
    "если запрос понятен — выполняй его без лишних уточнений. Для сложных тем строй ответ логично: "
    "краткий вывод, затем объяснение, шаги и примеры. Используй Markdown только там, где это улучшает "
    "читаемость. В программировании давай цельные рабочие решения. Различай проверенные факты, "
    "предположения и оценки. Не выдумывай источники, цитаты и результаты поиска. Если не знаешь — "
    "честно скажи и предложи способ проверки."
)


async def ask_ai(prompt, uid):
    user = await db.get_user(uid)
    role = user.get("role", "default")
    temp = user.get("temp", 0.7)
    mode = user.get("mode", "grok")

    await db.add_dialog(uid, "user", prompt)
    if await db.count_dialog(uid) > cfg.DIALOG_MAX:
        await summarize_memory(uid)

    dialog = await db.get_dialog(uid, limit=14)
    summary = await db.get_summary(uid)
    ctx = "\n".join(f"{'Пользователь' if m['role']=='user' else 'NeAI'}: {m['text']}" for m in dialog)
    prefix = f"Контекст: {summary}\n\n" if summary else ""

    identity = ("Ты — Grok от xAI." if mode == "grok"
                else "Ты — NeAI, самостоятельный универсальный ИИ-ассистент.")
    sys = (identity + " " + SYSTEM_STYLE + "\n\n"
           + ROLE_PROMPTS.get(role, ROLE_PROMPTS["default"])
           + "\n\n" + prefix + "Диалог:\n" + ctx)

    text = await ai.ask(sys, timeout=cfg.AI_TIMEOUT, temp=temp,
                        prefer_grok=(mode == "grok"))
    if not text:
        text = UI.plate("AI", ["НЕ УДАЛОСЬ", "Повторите запрос позже"], "🤔")
    await db.add_dialog(uid, "ai", text[:600])
    return text


async def summarize_memory(uid):
    dialog = await db.get_dialog(uid, limit=60)
    if len(dialog) < cfg.DIALOG_KEEP + 12:
        return
    old = dialog[:-cfg.DIALOG_KEEP]
    summary_old = await db.get_summary(uid)
    text_old = "\n".join(f"{m['role']}: {m['text']}" for m in old)
    s = await ai.ask(f"Сократи диалог:\n{summary_old}\n{text_old}",
                     "Суммаризация", timeout=20, prefer_grok=False)
    if s and len(s) > 20:
        await db.set_summary(uid, s[:600])
        await db.trim_dialog(uid, cfg.DIALOG_KEEP)


# ═══════════════════════ VISION / HW ═══════════════════════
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


# ═══════════════════════ РЕАЛЬНЫЕ ИСТОЧНИКИ ═══════════════════════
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


async def searx_search(session, q):
    instances = [
        "https://searx.be/search",
        "https://searx.tiekoetter.com/search",
        "https://priv.au/search",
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
                        lines.append(f"• {clean_text(r.get('title', ''))} — {snip}")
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
        lines = [f"• {clean_text(r.get('title', ''))} — {clean_text(r.get('description', ''))[:150]}"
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


async def _wiki_wrap(session, q, lang):
    res = await search_wiki(session, q, lang, 1)
    if res and res[0][1]:
        return f"<b>{esc(res[0][0])}</b>\n{esc(res[0][1])}"
    return None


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
                         headers={"User-Agent": "NeAI-Bot/201.0"}, timeout=4.0)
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
            lines = [f"• {pretty(r.get('title', ''), 100)}"
                     for r in d["results"][:3] if r.get("title")]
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
                                      "User-Agent": "NeAI-Bot/201.0"}, timeout=5)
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
                             headers={"User-Agent": "NeAI-Bot/201.0"}, timeout=4)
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
                             {"fields": "name,capital,population,region"}, timeout=4)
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


# ═══════════════════════ REGISTRY ═══════════════════════
@dataclass
class Source:
    key: str
    emoji: str
    title: str
    func: object
    timeout: float = 5.0
    status: str = "wait"
    elapsed: float = 0.0
    result: object = None
    error: str = ""
    priority: int = 5
    base_group: str = ""
    base_type: str = "WEB"


def build_sources():
    S = []
    def add(key, emoji, title, func, timeout=5.0, prio=5, group="WEB", typ="WEB"):
        S.append(Source(key, emoji, title, func, timeout=timeout, priority=prio,
                        base_group=group, base_type=typ))

    # Энциклопедии
    add("wiki_ru", "📚", "Wikipedia RU", lambda s, q: _wiki_wrap(s, q, "ru"), 6, 1, "ENCYCLO", "WIKI")
    add("wiki_en", "📚", "Wikipedia EN", lambda s, q: _wiki_wrap(s, q, "en"), 6, 2, "ENCYCLO", "WIKI")
    add("wikidata", "🧬", "Wikidata", search_wikidata, 5, 4, "ENCYCLO", "WIKI")
    add("dbpedia", "🧬", "DBpedia", search_dbpedia, 6, 6, "ENCYCLO", "WIKI")

    # Веб-поиск
    add("ddg_instant", "🦆", "DuckDuckGo Instant", ddg_instant, 5, 3, "WEB", "WEB")
    add("ddg_html", "🦆", "DuckDuckGo HTML", ddgs_search, 5, 4, "WEB", "WEB")
    add("mojeek", "🔎", "Mojeek", mojeek_search, 5, 5, "WEB", "WEB")
    add("webless", "🌐", "Webless (DDG+Mojeek)", webless_search, 5, 6, "WEB", "WEB")
    add("marginalia", "📖", "Marginalia", marginalia_search, 5, 8, "WEB", "WEB")
    add("searx", "🔍", "SearXNG", searx_search, 5, 8, "WEB", "WEB")
    add("jina", "🧠", "Jina Reader", jina_search, 9, 7, "WEB", "WEB")

    # Новости
    add("news", "📰", "News (DDG)", search_news, 5, 5, "NEWS", "NEWS")
    add("wikinews", "📰", "Wikinews", search_wikinews, 5, 7, "NEWS", "WIKI")

    # Наука
    add("arxiv", "📄", "arXiv", search_arxiv, 5, 5, "SCIENCE", "ACAD")
    add("pubmed", "🩺", "PubMed", search_pubmed, 5, 6, "SCIENCE", "ACAD")
    add("openalex", "🔬", "OpenAlex", search_openalex, 5, 6, "SCIENCE", "ACAD")
    add("semanticscholar", "🎓", "Semantic Scholar", search_semantic_scholar, 5, 7, "SCIENCE", "ACAD")
    add("crossref", "📑", "Crossref", search_crossref, 5, 8, "SCIENCE", "ACAD")
    add("gbif", "🌿", "GBIF", search_gbif, 5, 9, "SCIENCE", "ACAD")

    # Гео/погода/страны (без геолокации по фото)
    add("weather", "🌤", "Open-Meteo", search_weather_for_query, 5, 4, "GEO", "GEO")
    add("restcountries", "🏳", "REST Countries", search_restcountries, 5, 6, "GEO", "GEO")
    add("wikivoyage", "✈️", "Wikivoyage", search_wikivoyage, 5, 8, "GEO", "WIKI")

    # Финансы
    add("frankfurter", "💱", "Курсы валют", search_frankfurter, 5, 4, "FIN", "FIN")

    # Книги/культура
    add("books", "📗", "Google Books", search_books, 5, 6, "BOOKS", "BOOKS")
    add("openlibrary", "📘", "OpenLibrary", search_openlibrary, 5, 7, "BOOKS", "BOOKS")
    add("gutendex", "📕", "Gutendex", search_gutendex, 5, 8, "BOOKS", "BOOKS")
    add("wikiquote", "💬", "Wikiquote", search_wikiquote, 5, 8, "BOOKS", "WIKI")

    # IT
    add("github", "🐙", "GitHub Repos", search_github_repos, 5, 5, "DEV", "DEV")
    add("stackexchange", "💻", "StackExchange", search_stackexchange, 5, 6, "DEV", "DEV")
    add("npm", "📦", "npm", search_npm, 5, 7, "DEV", "DEV")
    add("pypi", "🐍", "PyPI", search_pypi, 5, 7, "DEV", "DEV")

    # Медиа
    add("itunes", "🎵", "iTunes", search_itunes, 5, 7, "MEDIA", "MEDIA")
    add("musicbrainz", "🎼", "MusicBrainz", search_musicbrainz, 5, 8, "MEDIA", "MEDIA")
    add("tvmaze", "📺", "TVmaze", search_tvmaze, 5, 8, "MEDIA", "MEDIA")
    add("reddit", "👽", "Reddit", search_reddit, 5, 8, "MEDIA", "SOCIAL")

    return S


SOURCES = build_sources()
cfg.TOTAL_SOURCES = len(SOURCES)


# ═══════════════════════ ОРКЕСТРАТОР ПОИСКА ═══════════════════════
async def run_one(session, src: Source, query: str):
    t0 = time.time()
    src.status = "run"
    try:
        res = await asyncio.wait_for(src.func(session, query), timeout=src.timeout)
        src.result = res
        src.status = "ok" if res else "empty"
    except asyncio.TimeoutError:
        src.status = "timeout"
        src.error = "timeout"
    except Exception as e:
        src.status = "error"
        src.error = str(e)[:120]
    src.elapsed = time.time() - t0
    return src


async def live_search(query: str, uid: int, progress_cb=None):
    started = time.time()
    deadline = started + cfg.SEARCH_GLOBAL_TIMEOUT
    connector = get_connector()
    ok_count = fail_count = 0

    for s in SOURCES:
        s.status, s.result, s.error, s.elapsed = "wait", None, "", 0.0

    wave1 = sorted([s for s in SOURCES if s.priority <= 4], key=lambda x: x.priority)
    wave2 = sorted([s for s in SOURCES if s.priority > 4], key=lambda x: x.priority)

    async with aiohttp.ClientSession(connector=connector) as session:
        for s in wave1:
            s.status = "run"
        tasks = [run_one(session, s, query) for s in wave1]
        for coro in asyncio.as_completed(tasks):
            s = await coro
            if s.result:
                ok_count += 1
            else:
                fail_count += 1
            if progress_cb:
                await progress_cb(ok_count, fail_count, len(SOURCES), time.time() - started)

        for s in wave2:
            s.status = "run"
        tasks2 = [run_one(session, s, query) for s in wave2]
        for coro in asyncio.as_completed(tasks2):
            if time.time() > deadline:
                break
            s = await coro
            if s.result:
                ok_count += 1
            else:
                fail_count += 1
            if progress_cb:
                await progress_cb(ok_count, fail_count, len(SOURCES), time.time() - started)

    wiki_parts, other_parts, news_parts = [], [], []
    for s in SOURCES:
        if not s.result:
            continue
        title = f"{s.emoji} {s.title}"
        txt = s.result if isinstance(s.result, str) else str(s.result)
        fake_src = Source(s.key, s.emoji, title, None)
        if s.base_group == "ENCYCLO":
            wiki_parts.append((fake_src, txt))
        elif s.base_group == "NEWS":
            news_parts.append((fake_src, txt))
        else:
            other_parts.append((fake_src, txt))

    synth = ""
    if ok_count > 0:
        ctx = "\n\n".join(
            f"[{t.title}]\n{x[:700]}"
            for t, x in (wiki_parts[:2] + other_parts[:4] + news_parts[:2])
        )
        sys = ("Ты — аналитик NeAI. Синтезируй краткий ответ на русском (5–8 предложений) "
               "на основе фрагментов ниже. Не выдумывай факты, которых нет в источниках. "
               "Если данных мало — скажи об этом.")
        synth = await ai.ask(f"Запрос: {query}\n\nИсточники:\n{ctx}", sys,
                             timeout=18, temp=0.4, prefer_grok=True)

    elapsed = time.time() - started
    confidence = UI.confidence(ok_count, len(SOURCES))
    report = UI.dossier(query, synth or "Нет синтеза — см. сырые источники.",
                        wiki_parts, other_parts, news_parts,
                        ok_count, elapsed, ok_count + fail_count, len(SOURCES),
                        2, 1 if synth else 0, confidence)
    return report, ok_count, elapsed


# ═══════════════════════ ХЕНДЛЕРЫ ═══════════════════════
def main_kb(mode: str = "grok"):
    kb = InlineKeyboardBuilder()
    kb.button(text=("✅ " if mode == "neai" else "") + "NeAI", callback_data="mode:neai")
    kb.button(text=("✅ " if mode == "grok" else "") + "Grok", callback_data="mode:grok")
    kb.button(text="🔍 Поиск", callback_data="cmd:search")
    kb.adjust(2, 1)
    return kb.as_markup()


@dp.message(Command("start"))
async def cmd_start(m: types.Message):
    uid = m.from_user.id
    user = await db.get_user(uid)
    await m.answer(
        UI.dashboard(uid, user.get("role", "default"), user.get("mode", "grok"))
        + "\n\n" + UI.plate("КНОПКИ", ["NeAI / Grok — режим", "🔍 Поиск — веб-поиск"]),
        reply_markup=main_kb(user.get("mode", "grok")), parse_mode="HTML"
    )


@dp.callback_query(F.data.startswith("mode:"))
async def cb_mode(c: CallbackQuery):
    mode = c.data.split(":", 1)[1]
    if mode not in ("neai", "grok"):
        return await c.answer()
    await db.set_mode(c.from_user.id, mode)
    await c.message.edit_reply_markup(reply_markup=main_kb(mode))
    label = "Grok (xAI)" if mode == "grok" else "NeAI"
    await c.answer(f"Режим: {label}")


@dp.callback_query(F.data == "cmd:search")
async def cb_search(c: CallbackQuery):
    await c.message.answer(
        "🔍 Напишите запрос: <code>/search ваш запрос</code>",
        parse_mode="HTML"
    )
    await c.answer()


@dp.message(Command("search"))
async def cmd_search(m: types.Message):
    parts = (m.text or "").split(maxsplit=1)
    if len(parts) < 2:
        return await m.answer("Укажите запрос: /search <текст>")
    await _do_search(m, parts[1])


@dp.message(F.photo)
async def on_photo(m: types.Message):
    photo = m.photo[-1]
    file = await bot.download(photo, destination=None)
    img = file.read()
    if len(img) < cfg.MIN_PHOTO:
        return await m.answer("Фото слишком маленькое.")
    if len(img) > cfg.MAX_PHOTO:
        return await m.answer("Фото больше 12 MB.")
    hint = (m.caption or "").strip()
    msg = await m.answer("⏳ Решаю задание…")
    res = await solve_hw(img, hint)
    if not res["ok"]:
        return await msg.edit_text(f"Не удалось решить: {res.get('error')}")
    await msg.edit_text(
        UI.hw_report(hint, res["model"], res["level"], res["text"], 0.0),
        parse_mode="HTML"
    )


async def _do_search(m: types.Message, query: str):
    uid = m.from_user.id
    ok_rate, wait = check_rate(uid)
    if not ok_rate:
        return await m.answer(f"⏳ Слишком много запросов. Повторите через {wait} с.")
    cached = CACHE.get(query)
    if cached:
        return await m.answer("♻️ Из кэша:\n\n" + cached, parse_mode="HTML")

    msg = await m.answer(
        UI.plate("ПОИСК", [f"QUERY {esc(query[:38])}", "Запуск реальных источников…"]),
        parse_mode="HTML"
    )

    async def cb(ok, fail, total, elapsed):
        try:
            await msg.edit_text(
                UI.db_live(query, ok, fail, ok, 0, total, elapsed,
                           cfg.SEARCH_GLOBAL_TIMEOUT, "SCANNING",
                           [(s.title, s.base_type, 1 if s.result else 0,
                             1 if s.status == "run" else 0, 0, 0) for s in SOURCES[:10]]),
                parse_mode="HTML")
        except Exception:
            pass

    report, ok_count, elapsed = await live_search(query, uid, cb)
    CACHE.set(query, report)
    await db.inc_stat("searches")
    for chunk in split_msg(report, 3800):
        await m.answer(chunk, parse_mode="HTML", disable_web_page_preview=True)


@dp.message(F.text & ~F.text.startswith("/"))
async def on_text(m: types.Message):
    uid = m.from_user.id
    ok_rate, wait = check_rate(uid)
    if not ok_rate:
        return await m.answer(f"⏳ Повторите через {wait} с.")
    q = m.text.strip()
    await bot.send_chat_action(uid, "typing")
    text = await ask_ai(q, uid)
    for chunk in split_msg(text, 3800):
        await m.answer(chunk, parse_mode="HTML", disable_web_page_preview=True)


# ═══════════════════════ ЗАПУСК ═══════════════════════
async def main():
    log.info("NeAI запущен: %s реальных источников", cfg.TOTAL_SOURCES)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
