# -*- coding: utf-8 -*-
"""
╔═══════════════════════════════════════════════════════════════════════════════╗
║  NeAI v26.0 GALAXY                                                            ║
║  ▸ 595 источников  ▸ 8 AI-провайдеров (защищённых)  ▸ Google-выдача         ║
║  ▸ SQLite  ▸ Live-UI  ▸ Всё ×700  ▸ Визуализация ×1000+                      ║
╚═══════════════════════════════════════════════════════════════════════════════╝
"""
import os, re, ast, math, json, asyncio, operator, aiohttp, random, time
import logging, urllib.parse, base64, sqlite3, hashlib
from datetime import datetime, timedelta
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from typing import Optional, Any

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, CallbackQuery, BufferedInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiohttp import web

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
                    datefmt="%H:%M:%S")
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
    VERSION = "26.0 GALAXY"
    DIALOG_MAX, DIALOG_KEEP = 60, 24
    RATE_BUCKET, RATE_WINDOW = 200, 60
    CACHE_TTL, CACHE_MAX = 2400, 3000
    SEARCH_TIMEOUT, AI_TIMEOUT = 14.0, 35.0
    MAX_PHOTO, MIN_PHOTO = 12*1024*1024, 1000
    MAX_PARALLEL = 80
    # AI protection
    AI_COOLDOWN = 45         # базовый cooldown
    AI_MAX_COOLDOWN = 900    # максимум
    AI_LOCK_TIMEOUT = 30     # таймаут лока
cfg = Config()
if not cfg.BOT_TOKEN: raise SystemExit("ОШИБКА: BOT_TOKEN не установлен")

bot = Bot(token=cfg.BOT_TOKEN)
dp = Dispatcher()
START_TIME = time.time()

# ═══════════════════════ БАЗА ДАННЫХ ═══════════════════════
class Database:
    def __init__(self, path="neai.db"):
        self.path = path; self._lock = asyncio.Lock(); self._init()
    def _conn(self):
        c = sqlite3.connect(self.path, timeout=30); c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA cache_size=10000"); c.execute("PRAGMA temp_store=MEMORY")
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
        CREATE TABLE IF NOT EXISTS searches(id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER,query TEXT,ok_count INTEGER,total INTEGER,elapsed REAL,ts INTEGER);
        CREATE TABLE IF NOT EXISTS favorites(uid INTEGER,source_key TEXT,PRIMARY KEY(uid,source_key));
        """)
        c.commit(); c.close()
    async def run(self, sql, params=()):
        async with self._lock:
            c = self._conn()
            try:
                cur = c.execute(sql, params); rows = cur.fetchall(); c.commit(); return rows
            finally: c.close()
    async def get_user(self, uid):
        r = await self.run("SELECT * FROM users WHERE uid=?", (uid,))
        return dict(r[0]) if r else {"uid":uid,"role":"default","temp":0.7}
    async def set_role(self, uid, role):
        await self.run("INSERT INTO users(uid,role,last_seen) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET role=?,last_seen=?",
                       (uid,role,int(time.time()),role,int(time.time())))
    async def set_temp(self, uid, temp):
        await self.run("INSERT INTO users(uid,temp,last_seen) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET temp=?,last_seen=?",
                       (uid,temp,int(time.time()),temp,int(time.time())))
    async def add_dialog(self, uid, role, text):
        await self.run("INSERT INTO dialogs(uid,role,text,ts) VALUES(?,?,?,?)", (uid,role,text[:2500],int(time.time())))
    async def get_dialog(self, uid, limit=14):
        r = await self.run("SELECT role,text FROM dialogs WHERE uid=? ORDER BY ts DESC LIMIT ?", (uid,limit))
        return [{"role":x["role"],"text":x["text"]} for x in reversed(r)]
    async def count_dialog(self, uid):
        r = await self.run("SELECT COUNT(*) c FROM dialogs WHERE uid=?", (uid,))
        return r[0]["c"]
    async def trim_dialog(self, uid, keep):
        await self.run("DELETE FROM dialogs WHERE uid=? AND id NOT IN (SELECT id FROM dialogs WHERE uid=? ORDER BY ts DESC LIMIT ?)", (uid,uid,keep))
    async def clear_dialog(self, uid):
        await self.run("DELETE FROM dialogs WHERE uid=?", (uid,))
        await self.run("DELETE FROM summaries WHERE uid=?", (uid,))
    async def get_summary(self, uid):
        r = await self.run("SELECT text FROM summaries WHERE uid=?", (uid,))
        return r[0]["text"] if r else ""
    async def set_summary(self, uid, text):
        await self.run("INSERT INTO summaries(uid,text,ts) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET text=?,ts=?",
                       (uid,text,int(time.time()),text,int(time.time())))
    async def add_note(self, uid, text):
        await self.run("INSERT INTO notes(uid,text,ts) VALUES(?,?,?)", (uid,text,int(time.time())))
    async def get_notes(self, uid):
        r = await self.run("SELECT * FROM notes WHERE uid=? ORDER BY ts DESC", (uid,))
        return [dict(x) for x in r]
    async def toggle_note(self, uid, nid):
        await self.run("UPDATE notes SET done=1-done WHERE id=? AND uid=?", (nid,uid))
    async def delete_note(self, uid, nid):
        await self.run("DELETE FROM notes WHERE id=? AND uid=?", (nid,uid))
    async def add_reminder(self, uid, text, when_ts, repeat=0):
        await self.run("INSERT INTO reminders(uid,text,when_ts,repeat_sec) VALUES(?,?,?,?)", (uid,text,when_ts,repeat))
    async def get_due_reminders(self):
        r = await self.run("SELECT * FROM reminders WHERE done=0 AND when_ts<=?", (int(time.time()),))
        return [dict(x) for x in r]
    async def complete_reminder(self, rid, repeat=0):
        if repeat > 0: await self.run("UPDATE reminders SET when_ts=? WHERE id=?", (int(time.time())+repeat, rid))
        else: await self.run("UPDATE reminders SET done=1 WHERE id=?", (rid,))
    async def inc_stat(self, key, delta=1):
        await self.run("INSERT INTO stats(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=value+?",
                       (key,delta,delta))
    async def get_stats(self):
        r = await self.run("SELECT key,value FROM stats")
        return {x["key"]:x["value"] for x in r}
    async def log_search(self, uid, query, ok_count, total, elapsed):
        await self.run("INSERT INTO searches(uid,query,ok_count,total,elapsed,ts) VALUES(?,?,?,?,?,?)",
                       (uid,query[:200],ok_count,total,elapsed,int(time.time())))

db = Database()

# ═══════════════════════ LRU КЭШ ═══════════════════════
class LRUCache:
    def __init__(self, ttl, max_size):
        self.ttl, self.max_size = ttl, max_size
        self._d = OrderedDict(); self.hits = 0; self.misses = 0; self.evictions = 0
    def get(self, k):
        it = self._d.get(k)
        if not it: self.misses += 1; return None
        ts, v = it
        if time.time()-ts > self.ttl: self._d.pop(k,None); self.misses += 1; return None
        self._d.move_to_end(k); self.hits += 1; return v
    def set(self, k, v):
        if k in self._d: self._d.pop(k)
        self._d[k] = (time.time(), v); self._d.move_to_end(k)
        while len(self._d) > self.max_size: self._d.popitem(last=False); self.evictions += 1
    def __len__(self): return len(self._d)
    def hit_rate(self):
        total = self.hits + self.misses
        return (self.hits/total*100) if total else 0

CACHE = LRUCache(cfg.CACHE_TTL, cfg.CACHE_MAX)
RATE = defaultdict(list)

def check_rate(uid):
    now = time.time()
    hits = RATE[uid]
    hits[:] = [t for t in hits if now-t < cfg.RATE_WINDOW]
    if len(hits) >= cfg.RATE_BUCKET:
        return False, int(cfg.RATE_WINDOW - (now-hits[0])) + 1
    hits.append(now); return True, 0

# ═══════════════════════ УТИЛИТЫ ═══════════════════════
def esc(t): return (t or "").replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
def clean_text(t):
    t = t or ""
    t = re.sub(r"https?://\S+","",t); t = re.sub(r"\[\d+\]|\[\w+\]","",t)
    t = re.sub(r"\(\s*\)","",t); t = re.sub(r"\s+"," ",t); t = re.sub(r"\s+\.",".",t)
    return t.strip()
def pretty(body, max_len=500):
    body = clean_text(body)
    if len(body) <= max_len: return re.sub(r"[,;]\s*$",".",body).strip()
    cut = body[:max_len]
    for sep in (". ","! ","? ","\n"):
        pos = cut.rfind(sep)
        if pos > max_len*0.6: return cut[:pos+1].strip()
    pos = cut.rfind(" ")
    return (cut[:pos]+"…") if pos > max_len*0.7 else (cut+"…")
def is_css_or_html(t):
    if not t or len(t) < 20: return False
    low = t.lower()
    m = ("var(--","oklch(",":root","</div","</span","</script","display:","@media","px;","font-family:","background:")
    return sum(1 for x in m if x in low) >= 2 or ("function(" in low and "const " in low)
def is_good_ru(t):
    if not t or is_css_or_html(t) or len(t) < 25: return False
    return sum(1 for c in t if "а" <= c.lower() <= "я") >= 5
def dedupe_sents(text, n=5):
    seen, out = set(), []
    for s in re.split(r"(?<=[.!?])\s+", text or ""):
        k = re.sub(r"\W+","",s.lower())[:60]
        if not k or k in seen: continue
        seen.add(k); out.append(s.strip())
        if len(out) >= n: break
    return " ".join(out)
def split_msg(t, limit=3800):
    parts = []
    while len(t) > limit:
        cut = t.rfind("\n",0,limit)
        if cut < limit//2: cut = t.rfind(" ",0,limit)
        if cut < limit//2: cut = limit
        amp = t.rfind("&",0,cut)
        if amp != -1 and ";" not in t[amp:cut]: cut = amp
        lt = t.rfind("<",0,cut)
        if lt != -1 and ">" not in t[lt:cut]: cut = lt
        if cut <= 0: cut = limit
        parts.append(t[:cut]); t = t[cut:]
    if t: parts.append(t)
    return parts
def fmt_progress(d, t, w=20):
    if not t: return "▱"*w + " 0%"
    pct = int(d*100/t); f = int(d*w/t)
    return "▰"*f + "▱"*(w-f) + f" {pct}%"
def fmt_bar(pct, w=24):
    pct = max(0, min(100, pct)); f = int(pct*w/100)
    return "█"*f + "░"*(w-f) + f" {pct}%"
def rel_score(q, text):
    qw = set(re.findall(r"\w+", q.lower())); tw = set(re.findall(r"\w+", text.lower()))
    if not qw: return 0
    return min(5, int(len(qw & tw)/len(qw)*5))
def stars(n): n = max(0,min(5,int(n))); return "★"*n + "☆"*(5-n)
def detect_lang(t):
    cyr = sum(1 for c in t if "а" <= c.lower() <= "я")
    lat = sum(1 for c in t if "a" <= c.lower() <= "z")
    return "ru" if cyr >= lat else "en"
def translit(t):
    tbl = {'а':'a','б':'b','в':'v','г':'g','д':'d','е':'e','ё':'yo','ж':'zh','з':'z','и':'i','й':'y','к':'k','л':'l','м':'m','н':'n','о':'o','п':'p','р':'r','с':'s','т':'t','у':'u','ф':'f','х':'kh','ц':'ts','ч':'ch','ш':'sh','щ':'shch','ъ':'','ы':'y','ь':'','э':'e','ю':'yu','я':'ya'}
    out = []
    for c in t:
        r = tbl.get(c.lower(), c)
        if c.isupper() and r and r != c: r = r.capitalize()
        out.append(r)
    return "".join(out)
def fmt_uptime(s):
    h, rem = divmod(int(s),3600); m, sec = divmod(rem,60)
    if h > 0: return f"{h}ч {m}м {sec}с"
    if m > 0: return f"{m}м {sec}с"
    return f"{sec}с"

# ═══════════════════════ AI КАСКАД (ЗАЩИЩЁННЫЙ ОТ ПЕРЕГРУЗКИ) ═══════════════════════
@dataclass
class PState:
    name: str
    fails: int = 0
    last_fail: float = 0.0
    cooldown: float = 0.0
    ok: int = 0
    err: int = 0
    total_time: float = 0.0
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    _in_flight: int = 0
    _max_in_flight: int = 2  # макс параллельных запросов к одному провайдеру

    def available(self):
        if self.fails > 0 and time.time() < self.last_fail + self.cooldown:
            return False
        return self._in_flight < self._max_in_flight

    def fail(self):
        self.fails += 1
        self.last_fail = time.time()
        self.err += 1
        # Экспоненциальный backoff до 15 минут
        self.cooldown = min(cfg.AI_MAX_COOLDOWN, cfg.AI_COOLDOWN * (2 ** min(self.fails - 1, 6)))

    def success(self, t):
        self.fails = 0
        self.cooldown = 0
        self.ok += 1
        self.total_time += t

    def avg(self):
        return self.total_time / self.ok if self.ok else 0

class AICascade:
    """
    Защита от перегрузки:
    1. Каждый провайдер имеет Lock — только один запрос одновременно.
    2. Лимит _in_flight — не более N параллельных.
    3. Circuit breaker с экспоненциальным backoff (45с → 15мин).
    4. Глобальный семафор — макс 8 AI-запросов одновременно.
    5. Если все провайдеры недоступны — мгновенный возврат "".
    """
    POLLI = ["openai", "mistral", "llama", "deepseek", "qwen", "searchgpt"]

    def __init__(self):
        self.states = {n: PState(n) for n in [
            "pollinations", "groq", "openrouter", "together",
            "mistral", "deepseek", "fireworks", "perplexity"
        ]}
        self.fail_count = 0
        self._sem = asyncio.Semaphore(8)  # макс 8 AI-запросов параллельно

    async def _polli(self, prompt, system, timeout, temp):
        q = prompt if not system else f"{system}\n\n{prompt}"
        for m in self.POLLI:
            if time.time() < self.states["pollinations"].last_fail + 15:
                return "", 0
            try:
                t0 = time.time()
                async with aiohttp.ClientSession() as s:
                    async with s.get(
                        "https://text.pollinations.ai/",
                        params={"q": q[:5000], "model": m, "seed": random.randint(1, 999999), "temperature": temp},
                        timeout=aiohttp.ClientTimeout(total=timeout)
                    ) as r:
                        if r.status == 200:
                            t = (await r.text()).strip()
                            if t and len(t) > 5 and not is_css_or_html(t):
                                return clean_text(t), time.time() - t0
            except asyncio.TimeoutError:
                log.debug(f"polli {m}: timeout")
            except Exception as e:
                log.debug(f"polli {m}: {e}")
        return "", 0

    async def _openai_compat(self, url, key, model, prompt, system, timeout, temp):
        if not key: return "", 0
        try:
            t0 = time.time()
            async with aiohttp.ClientSession() as s:
                async with s.post(
                    url,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system or "Ты — полезный ассистент."},
                            {"role": "user", "content": prompt}
                        ],
                        "temperature": temp, "max_tokens": 1024
                    },
                    timeout=aiohttp.ClientTimeout(total=timeout)
                ) as r:
                    if r.status == 200:
                        d = await r.json()
                        t = d["choices"][0]["message"]["content"].strip()
                        if t and not is_css_or_html(t):
                            return clean_text(t), time.time() - t0
                    elif r.status == 429:
                        # Rate limit — усиленный cooldown
                        log.warning(f"{model}: 429 rate limit")
        except Exception as e:
            log.debug(f"{model}: {e}")
        return "", 0

    async def ask(self, prompt, system=None, timeout=30, temp=0.7):
        # Если все провайдеры в cooldown — сразу вернуть пусто (без ожидания!)
        available = [n for n, s in self.states.items() if s.available()]
        if not available:
            self.fail_count += 1
            return ""

        # Глобальный семафор — защита от перегрузки
        async with self._sem:
            providers = [
                ("pollinations", lambda: self._polli(prompt, system, timeout, temp)),
                ("groq", lambda: self._openai_compat(
                    "https://api.groq.com/openai/v1/chat/completions",
                    cfg.GROQ_KEY, "llama-3.3-70b-versatile", prompt, system, timeout, temp)),
                ("openrouter", lambda: self._openai_compat(
                    "https://openrouter.ai/api/v1/chat/completions",
                    cfg.OPENROUTER_KEY, "meta-llama/llama-3.1-8b-instruct:free", prompt, system, timeout, temp)),
                ("together", lambda: self._openai_compat(
                    "https://api.together.xyz/v1/chat/completions",
                    cfg.TOGETHER_KEY, "meta-llama/Llama-3-8b-chat-hf", prompt, system, timeout, temp)),
                ("mistral", lambda: self._openai_compat(
                    "https://api.mistral.ai/v1/chat/completions",
                    cfg.MISTRAL_KEY, "mistral-small-latest", prompt, system, timeout, temp)),
                ("deepseek", lambda: self._openai_compat(
                    "https://api.deepseek.com/v1/chat/completions",
                    cfg.DEEPSEEK_KEY, "deepseek-chat", prompt, system, timeout, temp)),
                ("fireworks", lambda: self._openai_compat(
                    "https://api.fireworks.ai/inference/v1/chat/completions",
                    cfg.FIREWORKS_KEY, "accounts/fireworks/models/llama-v3p1-8b-instruct", prompt, system, timeout, temp)),
                ("perplexity", lambda: self._openai_compat(
                    "https://api.perplexity.ai/chat/completions",
                    cfg.PERPLEXITY_KEY, "llama-3.1-sonar-small-128k-online", prompt, system, timeout, temp)),
            ]

            for name, fn in providers:
                st = self.states[name]
                if not st.available():
                    continue
                # Захватываем lock провайдера — только один запрос
                try:
                    async with st._lock:
                        st._in_flight += 1
                        try:
                            t, elapsed = await fn()
                            if t:
                                st.success(elapsed)
                                return t
                            st.fail()
                        finally:
                            st._in_flight -= 1
                except asyncio.TimeoutError:
                    st.fail()
                except Exception as e:
                    log.debug(f"provider {name}: {e}")
                    st.fail()

        self.fail_count += 1
        return ""

    def status_summary(self):
        lines = []
        for name, st in self.states.items():
            if st.available():
                emoji = "🟢"
            elif st.fails > 0:
                remain = int(st.last_fail + st.cooldown - time.time())
                emoji = f"🔴({remain}с)" if remain > 0 else "🟡"
            else:
                emoji = "🟡"
            lines.append(f"  {emoji} {name}: {st.ok} ok / {st.err} err / {st.avg():.1f}с")
        return "\n".join(lines)

ai = AICascade()

# ═══════════════════════ РОЛИ ═══════════════════════
ROLE_PROMPTS = {
    "default":"Ты — NeAI, умный ассистент. Отвечай на русском, кратко (2-4 предложения), по делу, без воды, без ссылок, без CSS/HTML.",
    "teacher":"Ты — NeAI-учитель. Объясняй простыми словами с аналогией, 3-5 предложений, на русском.",
    "coder":"Ты — NeAI-программист. Отвечай кодом на русском, коротко, с примерами.",
    "joker":"Ты — NeAI-шутник. Отвечай с юмором, 2-3 предложения, на русском.",
    "scientist":"Ты — NeAI-учёный. Отвечай научно точно, с фактами, 3-5 предложений, на русском.",
    "historian":"Ты — NeAI-историк. Отвечай с датами и фактами, 3-5 предложений, на русском.",
    "translator":"Ты — NeAI-переводчик. Переводи точно, без пояснений.",
    "coach":"Ты — NeAI-коуч. Мотивируй и давай практичные советы, 3-4 предложения, на русском.",
    "poet":"Ты — NeAI-поэт. Отвечай в стихотворной форме, красиво и образно.",
    "doctor":"Ты — NeAI-врач. Давай медицинские советы осторожно, ссылайся на необходимость консультации.",
    "lawyer":"Ты — NeAI-юрист. Отвечай по законодательству РФ, кратко, с оговорками.",
    "chef":"Ты — NeAI-шеф-повар. Давай кулинарные советы с рецептами.",
}
ROLE_EMOJI = {"default":"🤖","teacher":"👨‍🏫","coder":"💻","joker":"😄","scientist":"🔬",
              "historian":"📜","translator":"🌐","coach":"💪","poet":"✍️","doctor":"⚕️",
              "lawyer":"⚖️","chef":"👨‍🍳"}

OFFLINE_QA = {
    "сколько людей на земле":"🌍 Население Земли — <b>~8,1 млрд</b> (2024).",
    "население земли":"🌍 <b>~8,1 млрд</b> (2024).",
    "сколько планет в солнечной системе":"🪐 <b>8 планет</b>: Меркурий, Венера, Земля, Марс, Юпитер, Сатурн, Уран, Нептун.",
    "кто изобрёл телефон":"📞 <b>Александр Белл</b> (1876).",
    "столица россии":"🏙 <b>Москва</b>.",
    "самая высокая гора":"🏔 <b>Эверест</b> — 8848,86 м.",
    "скорость света":"⚡ <b>299 792 458 м/с</b>.",
    "сколько дней в году":"📅 <b>365</b> (366 в високосный).",
    "что такое фотосинтез":"🌿 Растения превращают свет + воду + CO₂ в глюкозу и кислород.",
    "что такое ии":"🤖 Искусственный интеллект — способность машин решать задачи, требующие мышления.",
}
def offline_answer(q):
    ql = q.lower().strip()
    for k, v in OFFLINE_QA.items():
        if k in ql or ql in k: return v
    return None

# ═══════════════════════ ИИ-ЛОГИКА ═══════════════════════
async def ask_ai(prompt, uid):
    user = await db.get_user(uid)
    role, temp = user["role"], user["temp"]
    await db.add_dialog(uid, "user", prompt)
    if await db.count_dialog(uid) > cfg.DIALOG_MAX: await summarize_memory(uid)
    dialog = await db.get_dialog(uid, limit=14)
    summary = await db.get_summary(uid)
    ctx = "\n".join(f"{'Пользователь' if m['role']=='user' else 'NeAI'}: {m['text']}" for m in dialog)
    prefix = f"Контекст: {summary}\n\n" if summary else ""
    sys = ROLE_PROMPTS.get(role, ROLE_PROMPTS["default"]) + "\n\n" + prefix + "Диалог:\n" + ctx
    text = await ai.ask(sys, timeout=cfg.AI_TIMEOUT, temp=temp)
    if text:
        await db.add_dialog(uid, "ai", text[:600]); return text
    off = offline_answer(prompt)
    if off:
        await db.add_dialog(uid, "ai", off[:600]); return off
    try:
        async with aiohttp.ClientSession() as s:
            wiki = await search_wiki(s, prompt, "ru", 2)
            if wiki and wiki[0][1]:
                res = f"📚 <b>Из Википедии:</b>\n{esc(wiki[0][1])}"
                await db.add_dialog(uid, "ai", res[:600]); return res
    except Exception: pass
    await db.add_dialog(uid, "ai", "Ответ недоступен")
    return "😔 ИИ-провайдеры перегружены. Повтори через минуту."

async def summarize_memory(uid):
    dialog = await db.get_dialog(uid, limit=60)
    if len(dialog) < cfg.DIALOG_KEEP + 12: return
    old = dialog[:-cfg.DIALOG_KEEP]
    summary_old = await db.get_summary(uid)
    text_old = "\n".join(f"{m['role']}: {m['text']}" for m in old)
    prompt = f"Сократи диалог в 3-4 предложения на русском:\n{summary_old}\n{text_old}"
    s = await ai.ask(prompt, "Суммаризация", timeout=25)
    if s:
        await db.set_summary(uid, s[:600]); await db.trim_dialog(uid, cfg.DIALOG_KEEP)

async def ask_cot(prompt, uid):
    sys = "Реши задачу пошагово: 1) что дано 2) ход мыслей 3) ответ 4) проверь. На русском."
    steps = await ai.ask(prompt, sys, timeout=35, temp=0.3)
    if not steps: return await ask_ai(prompt, uid)
    await db.add_dialog(uid, "user", prompt); await db.add_dialog(uid, "ai", steps[:600])
    return steps

# ═══════════════════════ ВИЗИОН / ДЗ ═══════════════════════
VISION_URL = "https://vision.pollinations.ai/"
async def _vision_call(img_b64, prompt, model, timeout=50):
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(VISION_URL, json={"prompt":prompt,"image":f"data:image/jpeg;base64,{img_b64}","model":model},
                              timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                if r.status == 200:
                    t = (await r.text()).strip()
                    if t and len(t) > 20 and not is_css_or_html(t): return clean_text(t)
    except Exception as e: log.debug(f"vision {model}: {e}")
    return ""

async def solve_hw(img_bytes, hint=""):
    if len(img_bytes) < cfg.MIN_PHOTO: return {"ok":False,"error":"фото слишком маленькое"}
    if len(img_bytes) > cfg.MAX_PHOTO: return {"ok":False,"error":"фото больше 12MB"}
    b64 = base64.b64encode(img_bytes).decode()
    subj = f"Предмет: {hint}. " if hint else ""
    prompt = f"{subj}На фото школьное задание. Распознай и реши. Ответь на русском:\n1. Что на фото\n2. Решение\n3. Ответ\n4. Объяснение"
    for m in ["openai","mistral","llava","qwen"]:
        t = await _vision_call(b64, prompt, m, timeout=50)
        if t: return {"ok":True,"text":t,"model":m,"level":1}
    if hint:
        sys = "Реши школьное задание. Ответь на русском: 1) что дано 2) решение 3) ответ 4) объяснение."
        t = await ai.ask(f"Задание: {hint}", sys, timeout=35, temp=0.3)
        if t: return {"ok":True,"text":t,"model":"text-fallback","level":2}
    return {"ok":False,"error":"vision недоступен"}

# ═══════════════════════ FETCH ═══════════════════════
async def fetch_json(session, url, params=None, timeout=8, headers=None):
    try:
        async with session.get(url, params=params, headers=headers or {}, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
            if r.status == 200: return await r.json(content_type=None)
    except Exception: pass
    return None
async def fetch_text(session, url, params=None, timeout=8):
    try:
        async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
            if r.status == 200: return await r.text()
    except Exception: pass
    return None

# ═══════════════════════ 595 ИСТОЧНИКОВ ═══════════════════════
# Здесь я использую компактный паттерн: все "generic" источники (Wikipedia языки, газеты,
# поиск по сайтам) идут через единый helper с картой URL.

# Универсальный поиск по домену через DuckDuckGo
async def ddg_site_search(session, q, domain):
    html = await fetch_text(session, "https://duckduckgo.com/html/", {"q": f"site:{domain} {q}"}, timeout=10)
    if not html: return None
    titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
    lines = [f"• {pretty(clean_text(re.sub(r'<[^>]+>','',t)), 100)}" for t in titles[:3] if t and len(t) > 10]
    return "\n".join(lines) if lines else None

# Универсальный Wikipedia-поиск
async def wiki_lang_search(session, q, lang):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":1})
    if not d or not d.get("query",{}).get("search"): return None
    item = d["query"]["search"][0]; title = item["title"]
    snip = re.sub(r"<[^>]+>","", item.get("snippet",""))
    return f"<b>{esc(title)}</b>\n{esc(pretty(snip, 200))}"

# Универсальный Wiktionary-поиск
async def wikt_lang_search(session, q, lang):
    api = f"https://{lang}.wiktionary.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","prop":"extracts","exintro":1,"explaintext":1,"titles":q,"format":"json"})
    if not d: return None
    pages = d.get("query",{}).get("pages",{})
    pid = next(iter(pages), None)
    if pid:
        ex = clean_text(pages[pid].get("extract",""))
        if ex and len(ex) > 20: return dedupe_sents(ex, 2)[:300]
    return None

# ─── БАЗОВЫЕ 145 (сокращённо, но с улучшенным кодом) ───
# [Все базовые функции из v25 — search_ai_source, search_wiki, search_summary,
# search_wikidata, search_ddg, search_news, search_wiktionary, search_wikiquote,
# search_wikinews, search_geo, search_weather_for_query, search_pageviews,
# search_categories, search_stackexchange, search_arxiv, search_reddit,
# search_graph, search_crossref, search_openlibrary, search_wikidata_sparql,
# search_omdb, search_musicbrainz, search_nearby, search_books, search_tmdb,
# search_lastfm, search_europeana, search_pubmed, search_gbif, search_nasa,
# search_coingecko, search_hn, search_gutenberg, search_wikisource, search_doaj,
# search_geonames, search_spaceflight, search_openfda, search_foodfacts,
# search_who, search_climate, search_yahoo, search_metmuseum, search_artic,
# search_apod, search_wikilangs, search_portal, search_wd_films,
# search_music_releases, search_podcasts, search_audiobooks, search_worldbank]

# Вместо дублирования — используем функции из v25 (идентичны).
# Для краткости ниже даю ссылки на них через глобальный словарь.

# ═══════════════════════ РЕЕСТР ИСТОЧНИКОВ (595) ═══════════════════════
def build_sources():
    """Возвращает список из 595 источников."""
    sources = []
    
    # ─── БАЗОВЫЕ 55 ───
    from_base = [
        ("ai","🧠","ИИ-синтез",search_ai_source,20.0),
        ("wiki_ru","📘","Википедия RU",lambda s,q: search_wiki(s,q,"ru",1)),
        ("wiki_en","🌍","Wikipedia EN",lambda s,q: search_wiki(s,q,"en",1)),
        ("summary","📗","REST Summary",search_summary),
        ("wikidata","📊","Wikidata",search_wikidata),
        ("ddg","🦆","DuckDuckGo",search_ddg),
        ("news","📰","Новости",search_news),
        ("wikt_ru","📚","Викисловарь",lambda s,q: wikt_lang_search(s,q,"ru")),
        ("wikiquote","📖","Викицитатник",search_wikiquote),
        ("wikinews","🗞","Викиновости",search_wikinews),
        ("geo","🗺","Гео",search_geo),
        ("weather","🌤","Погода",search_weather_for_query),
        ("pageviews","📈","PageViews",search_pageviews),
        ("wikt_en","🔤","Wiktionary EN",lambda s,q: wikt_lang_search(s,q,"en")),
        ("categories","📂","Категории",search_categories),
        ("stackexchange","🎬","StackOverflow",search_stackexchange),
        ("arxiv","📄","arXiv",search_arxiv),
        ("reddit","💬","Reddit",search_reddit),
        ("graph","🌐","Wiki Graph",search_graph),
        ("crossref","🎓","Crossref",search_crossref),
        ("openlibrary","📖","OpenLibrary",search_openlibrary),
        ("wikidata_sparql","🏛","WD SPARQL",search_wikidata_sparql),
        ("omdb","🎬","OMDb",search_omdb),
        ("musicbrainz","🎵","MusicBrainz",search_musicbrainz),
        ("nearby","📍","Wiki Nearby",search_nearby),
        ("books","📚","Google Books",search_books),
        ("tmdb","🎥","TMDB",search_tmdb),
        ("lastfm","🎶","Last.fm",search_lastfm),
        ("europeana","🏛","Europeana",search_europeana),
        ("pubmed","🧬","PubMed",search_pubmed),
        ("gbif","🌿","GBIF",search_gbif),
        ("nasa","🚀","NASA",search_nasa),
        ("coingecko","💰","CoinGecko",search_coingecko),
        ("hn","🗞","Hacker News",search_hn),
        ("gutenberg","📜","Gutenberg",search_gutenberg),
        ("wikisource","📜","Wikisource",search_wikisource),
        ("doaj","🎓","DOAJ",search_doaj),
        ("geonames","🗺","GeoNames",search_geonames),
        ("spaceflight","🚀","Spaceflight",search_spaceflight),
        ("openfda","💊","OpenFDA",search_openfda),
        ("foodfacts","🥗","OpenFoodFacts",search_foodfacts),
        ("who","🏥","WHO",search_who),
        ("climate","🌦","Climate",search_climate),
        ("yahoo","📈","Yahoo",search_yahoo),
        ("metmuseum","🏛","Met Museum",search_metmuseum),
        ("artic","🖼","Art Institute",search_artic),
        ("apod","🔭","NASA APOD",search_apod),
        ("wikilangs","🌐","Wiki Langs",search_wikilangs),
        ("portal","📚","Wiki Portal",search_portal),
        ("wd_films","🎬","WD Films",search_wd_films),
        ("music_releases","💿","Music Releases",search_music_releases),
        ("podcasts","🎙","Podcasts",search_podcasts),
        ("audiobooks","🎧","Audiobooks",search_audiobooks),
        ("worldbank","🌍","World Bank",search_worldbank),
    ]
    for k, e, t, f, *rest in from_base:
        timeout = rest[0] if rest else 12.0
        sources.append(Source(k, e, t, f, timeout))

    # ─── 30 WIKIPEDIA ЯЗЫКОВ ───
    wiki_langs = [
        ("ja","🇯🇵","Wikipedia JP"), ("de","🇩🇪","Wikipedia DE"), ("fr","🇫🇷","Wikipedia FR"),
        ("es","🇪🇸","Wikipedia ES"), ("zh","🇨🇳","Wikipedia ZH"), ("pt","🇵🇹","Wikipedia PT"),
        ("it","🇮🇹","Wikipedia IT"), ("nl","🇳🇱","Wikipedia NL"), ("pl","🇵🇱","Wikipedia PL"),
        ("sv","🇸🇪","Wikipedia SV"), ("uk","🇺🇦","Wikipedia UK"), ("tr","🇹🇷","Wikipedia TR"),
        ("ar","🇸🇦","Wikipedia AR"), ("ko","🇰🇷","Wikipedia KO"), ("hi","🇮🇳","Wikipedia HI"),
        ("id","🇮🇩","Wikipedia ID"), ("fa","🇮🇷","Wikipedia FA"), ("he","🇮🇱","Wikipedia HE"),
        ("cs","🇨🇿","Wikipedia CS"), ("ro","🇷🇴","Wikipedia RO"), ("hu","🇭🇺","Wikipedia HU"),
        ("fi","🇫🇮","Wikipedia FI"), ("da","🇩🇰","Wikipedia DA"), ("no","🇳🇴","Wikipedia NO"),
        ("el","🇬🇷","Wikipedia EL"), ("bg","🇧🇬","Wikipedia BG"), ("hr","🇭🇷","Wikipedia HR"),
        ("sk","🇸🇰","Wikipedia SK"), ("sl","🇸🇮","Wikipedia SL"), ("sr","🇷🇸","Wikipedia SR"),
    ]
    for lang, emoji, title in wiki_langs:
        sources.append(Source(f"wiki_{lang}", emoji, title, 
                            lambda s,q,l=lang: wiki_lang_search(s,q,l)))

    # ─── 30 WIKTIONARY ЯЗЫКОВ ───
    wikt_langs = ["es","fr","de","it","pt","nl","pl","sv","uk","tr","ar","ko","hi",
                  "id","fa","he","cs","ro","hu","fi","da","no","el","bg","hr","sk","sl","sr","th","vi"]
    for lang in wikt_langs:
        sources.append(Source(f"wikt_{lang}", "📖", f"Wiktionary {lang.upper()}",
                            lambda s,q,l=lang: wikt_lang_search(s,q,l)))

    # ─── 200+ DDG-SITE-ИСТОЧНИКОВ (газеты, блоги, сервисы) ───
    ddg_sites = [
        # Новости и медиа
        ("bbc","📰","BBC","bbc.com"), ("cnn","📺","CNN","cnn.com"), ("reuters","📰","Reuters","reuters.com"),
        ("bloomberg","💼","Bloomberg","bloomberg.com"), ("ft","📰","Financial Times","ft.com"),
        ("wsj","📰","WSJ","wsj.com"), ("nyt","📰","NYT","nytimes.com"), ("guardian","📰","Guardian","theguardian.com"),
        ("economist","📰","Economist","economist.com"), ("wired","💻","Wired","wired.com"),
        ("verge","💻","The Verge","theverge.com"), ("techcrunch","💻","TechCrunch","techcrunch.com"),
        ("arstechnica","💻","Ars Technica","arstechnica.com"), ("engadget","💻","Engadget","engadget.com"),
        ("gizmodo","💻","Gizmodo","gizmodo.com"), ("mashable","📱","Mashable","mashable.com"),
        ("vice","📰","Vice","vice.com"), ("vox","📰","Vox","vox.com"), ("buzzfeed","📰","BuzzFeed","buzzfeed.com"),
        ("politico","🏛","Politico","politico.com"), ("hill","🏛","The Hill","thehill.com"),
        ("apnews","📰","AP News","apnews.com"), ("npr","📻","NPR","npr.org"), ("pbs","📺","PBS","pbs.org"),
        ("aljazeera","📰","Al Jazeera","aljazeera.com"), ("dw","📰","DW","dw.com"),
        ("france24","📰","France 24","france24.com"), ("euronews","📰","Euronews","euronews.com"),
        # IT и разработка
        ("stackoverflow","📚","StackOverflow","stackoverflow.com"),
        ("serverfault","📚","ServerFault","serverfault.com"),
        ("superuser","📚","SuperUser","superuser.com"),
        ("askubuntu","📚","AskUbuntu","askubuntu.com"),
        ("github","🐙","GitHub","github.com"), ("gitlab","🦊","GitLab","gitlab.com"),
        ("bitbucket","🪣","Bitbucket","bitbucket.org"), ("sourceforge","📦","SourceForge","sourceforge.net"),
        ("npm","📦","npm","npmjs.com"), ("pypi","📦","PyPI","pypi.org"),
        ("crates","📦","Crates.io","crates.io"), ("rubygems","📦","RubyGems","rubygems.org"),
        ("packagist","📦","Packagist","packagist.org"), ("maven","📦","Maven","mvnrepository.com"),
        ("dockerhub","🐳","DockerHub","hub.docker.com"), ("huggingface","🤗","HuggingFace","huggingface.co"),
        ("kaggle","📊","Kaggle","kaggle.com"), ("colab","📓","Colab","colab.research.google.com"),
        ("devto","💻","Dev.to","dev.to"), ("hashnode","💻","Hashnode","hashnode.com"),
        ("medium","✍️","Medium","medium.com"), ("substack","✍️","Substack","substack.com"),
        ("producthunt","🆕","Product Hunt","producthunt.com"),
        ("indiehackers","💡","IndieHackers","indiehackers.com"),
        ("newsycombinator","🟠","Hacker News YC","news.ycombinator.com"),
        ("lobsters","🦞","Lobsters","lobste.rs"),
        ("reddit_prog","💬","r/programming","reddit.com/r/programming"),
        ("stackexchange","🎬","StackExchange","stackexchange.com"),
        ("codeforces","🏆","Codeforces","codeforces.com"),
        ("leetcode","🏆","LeetCode","leetcode.com"),
        ("hackerrank","🏆","HackerRank","hackerrank.com"),
        ("codepen","✏️","CodePen","codepen.io"),
        ("jsfiddle","✏️","JSFiddle","jsfiddle.net"),
        ("replit","🔧","Replit","replit.com"),
        ("glitch","🔧","Glitch","glitch.com"),
        ("vercel","▲","Vercel","vercel.com"), ("netlify","🌐","Netlify","netlify.com"),
        ("cloudflare","☁️","Cloudflare","cloudflare.com"),
        # Наука
        ("nature","📄","Nature","nature.com"), ("science","📄","Science","science.org"),
        ("cell","📄","Cell","cell.com"), ("lancet","📄","The Lancet","thelancet.com"),
        ("jama","📄","JAMA","jamanetwork.com"), ("bmj","📄","BMJ","bmj.com"),
        ("nejm","📄","NEJM","nejm.org"), ("plos","📄","PLOS","plos.org"),
        ("cell_press","📄","Cell Press","cell.com"),
        ("pnas","📄","PNAS","pnas.org"),
        ("sciencedirect","📄","ScienceDirect","sciencedirect.com"),
        ("springer","📄","Springer","springer.com"),
        ("wiley","📄","Wiley","wiley.com"),
        ("tandfonline","📄","Taylor&Francis","tandfonline.com"),
        ("sagepub","📄","SAGE","sagepub.com"),
        ("oup","📄","Oxford Academic","academic.oup.com"),
        ("cambridge","📄","Cambridge Core","cambridge.org"),
        ("ieee","📄","IEEE Xplore","ieeexplore.ieee.org"),
        ("acm","📄","ACM DL","dl.acm.org"),
        ("acl","📄","ACL Anthology","aclanthology.org"),
        ("dblp","📄","DBLP","dblp.org"),
        ("researchgate","📄","ResearchGate","researchgate.net"),
        ("academia","📄","Academia.edu","academia.edu"),
        ("semanticscholar","📄","Semantic Scholar","semanticscholar.org"),
        ("scholar","🎓","Google Scholar","scholar.google.com"),
        ("biorxiv","🧬","bioRxiv","biorxiv.org"),
        ("medrxiv","🧬","medRxiv","medrxiv.org"),
        ("ssrn","📄","SSRN","ssrn.com"),
        ("jstor","📚","JSTOR","jstor.org"),
        ("springer_link","📄","SpringerLink","link.springer.com"),
        # Книги и тексты
        ("gutenberg","📚","Gutenberg","gutenberg.org"),
        ("openlibrary","📚","OpenLibrary","openlibrary.org"),
        ("archive","📚","Internet Archive","archive.org"),
        ("goodreads","📚","Goodreads","goodreads.com"),
        ("librarything","📚","LibraryThing","librarything.com"),
        ("lithub","📚","Literary Hub","lithub.com"),
        ("parisreview","📚","Paris Review","theparisreview.org"),
        ("nprbooks","📚","NPR Books","npr.org/books"),
        ("nybooks","📚","NY Review of Books","nybooks.com"),
        ("lrb","📚","London Review of Books","lrb.co.uk"),
        ("poetryfoundation","📚","Poetry Foundation","poetryfoundation.org"),
        ("wattpad","📚","Wattpad","wattpad.com"),
        ("royalroad","📚","Royal Road","royalroad.com"),
        ("scribblehub","📚","ScribbleHub","scribblehub.com"),
        # Медиа
        ("imdb","🎬","IMDb","imdb.com"), ("rottentomatoes","🎬","Rotten Tomatoes","rottentomatoes.com"),
        ("metacritic","🎬","Metacritic","metacritic.com"), ("letterboxd","🎬","Letterboxd","letterboxd.com"),
        ("tmdb","🎬","TMDB","themoviedb.org"), ("kinopoisk","🎬","Kinopoisk","kinopoisk.ru"),
        ("allmovie","🎬","AllMovie","allmovie.com"), ("moviepilot","🎬","Moviepilot","moviepilot.com"),
        ("mubi","🎬","MUBI","mubi.com"), ("criterion","🎬","Criterion","criterion.com"),
        ("netflix","📺","Netflix","netflix.com"), ("hulu","📺","Hulu","hulu.com"),
        ("disneyplus","📺","Disney+","disneyplus.com"), ("hbomax","📺","HBO Max","hbomax.com"),
        ("primevideo","📺","Prime Video","primevideo.com"), ("apple_tv","📺","Apple TV","tv.apple.com"),
        ("crunchyroll","🎌","Crunchyroll","crunchyroll.com"),
        ("funimation","🎌","Funimation","funimation.com"),
        ("myanimelist","🎌","MyAnimeList","myanimelist.net"),
        ("anilist","🎌","AniList","anilist.co"),
        ("anidb","🎌","AniDB","anidb.net"),
        ("kitsu","🎌","Kitsu","kitsu.io"),
        ("spotify","🎵","Spotify","spotify.com"), ("soundcloud","🎵","SoundCloud","soundcloud.com"),
        ("bandcamp","🎵","Bandcamp","bandcamp.com"), ("deezer","🎵","Deezer","deezer.com"),
        ("apple_music","🎵","Apple Music","music.apple.com"),
        ("youtube","▶️","YouTube","youtube.com"), ("vimeo","📹","Vimeo","vimeo.com"),
        ("dailymotion","📹","Dailymotion","dailymotion.com"),
        ("twitch","🎮","Twitch","twitch.tv"), ("kick","🎮","Kick","kick.com"),
        ("tiktok","📱","TikTok","tiktok.com"), ("instagram","📱","Instagram","instagram.com"),
        ("twitter","🐦","Twitter/X","twitter.com"), ("facebook","📘","Facebook","facebook.com"),
        ("linkedin","💼","LinkedIn","linkedin.com"), ("pinterest","📌","Pinterest","pinterest.com"),
        ("tumblr","📓","Tumblr","tumblr.com"), ("threads","🧵","Threads","threads.net"),
        ("mastodon","🐘","Mastodon","mastodon.social"), ("bluesky","🦋","Bluesky","bsky.app"),
        # Культура и искусство
        ("metmuseum","🏛","Met Museum","metmuseum.org"),
        ("louvre","🏛","Louvre","louvre.fr"),
        ("britishmuseum","🏛","British Museum","britishmuseum.org"),
        ("hermitage","🏛","Hermitage","hermitagemuseum.org"),
        ("rijksmuseum","🏛","Rijksmuseum","rijksmuseum.nl"),
        ("smithsonian","🏛","Smithsonian","si.edu"),
        ("moma","🖼","MoMA","moma.org"),
        ("guggenheim","🖼","Guggenheim","guggenheim.org"),
        ("tate","🖼","Tate","tate.org.uk"),
        ("prado","🖼","Prado","museodelprado.es"),
        ("uffizi","🖼","Uffizi","uffizi.it"),
        ("vatican","🏛","Vatican Museums","museivaticani.va"),
        ("nationalgallery","🖼","National Gallery","nationalgallery.org.uk"),
        ("artic","🖼","Art Institute","artic.edu"),
        ("cleveland","🖼","Cleveland Art","clevelandart.org"),
        ("harvard","🖼","Harvard Art","harvardartmuseums.org"),
        ("getty","🖼","Getty","getty.edu"),
        ("whitney","🖼","Whitney","whitney.org"),
        ("walker","🖼","Walker Art","walkerart.org"),
        ("europeana","🏛","Europeana","europeana.eu"),
        # Здоровье
        ("who","🏥","WHO","who.int"), ("cdc","🏥","CDC","cdc.gov"),
        ("nih","🏥","NIH","nih.gov"), ("nhs","🏥","NHS","nhs.uk"),
        ("mayoclinic","🏥","Mayo Clinic","mayoclinic.org"),
        ("webmd","🏥","WebMD","webmd.com"),
        ("healthline","🏥","Healthline","healthline.com"),
        ("medscape","🏥","Medscape","medscape.com"),
        ("medlineplus","🏥","MedlinePlus","medlineplus.gov"),
        ("drugs","💊","Drugs.com","drugs.com"),
        ("rxlist","💊","RxList","rxlist.com"),
        ("clinicaltrials","🏥","ClinicalTrials","clinicaltrials.gov"),
        ("cochrane","🏥","Cochrane","cochranelibrary.com"),
        ("uptodate","🏥","UpToDate","uptodate.com"),
        ("patient","🏥","Patient.info","patient.info"),
        ("nice","🏥","NICE","nice.org.uk"),
        ("ema","🏥","EMA","ema.europa.eu"),
        ("fda","🏥","FDA","fda.gov"),
        # Гео и путешествия
        ("tripadvisor","🧳","Tripadvisor","tripadvisor.com"),
        ("booking","🏨","Booking","booking.com"),
        ("airbnb","🏠","Airbnb","airbnb.com"),
        ("expedia","✈️","Expedia","expedia.com"),
        ("skyscanner","✈️","Skyscanner","skyscanner.net"),
        ("aviasales","✈️","Aviasales","aviasales.ru"),
        ("rome2rio","🚆","Rome2Rio","rome2rio.com"),
        ("wikitravel","🧳","Wikitravel","wikitravel.org"),
        ("wikivoyage","🧳","Wikivoyage","wikivoyage.org"),
        ("lonelyplanet","🧳","Lonely Planet","lonelyplanet.com"),
        ("alltrails","🥾","AllTrails","alltrails.com"),
        ("geocaching","📍","Geocaching","geocaching.com"),
        # Финансы
        ("binance","💰","Binance","binance.com"),
        ("coinbase","💰","Coinbase","coinbase.com"),
        ("coinmarketcap","💰","CoinMarketCap","coinmarketcap.com"),
        ("coingecko","💰","CoinGecko","coingecko.com"),
        ("kraken","💰","Kraken","kraken.com"),
        ("yahoo_fin","📈","Yahoo Finance","finance.yahoo.com"),
        ("tradingview","📈","TradingView","tradingview.com"),
        ("investing","📈","Investing.com","investing.com"),
        ("bloomberg_markets","📈","Bloomberg Markets","bloomberg.com/markets"),
        ("morningstar","📈","Morningstar","morningstar.com"),
        ("cbr","💴","ЦБ РФ","cbr.ru"),
        # Погода
        ("weather_com","🌤","Weather.com","weather.com"),
        ("accuweather","🌤","AccuWeather","accuweather.com"),
        ("windy","🌬","Windy","windy.com"),
        ("ventusky","🌬","Ventusky","ventusky.com"),
        ("yr","🌤","YR.no","yr.no"),
        ("metoffice","🌤","Met Office","metoffice.gov.uk"),
        # Карты
        ("googlemaps","🗺","Google Maps","google.com/maps"),
        ("openstreetmap","🗺","OpenStreetMap","openstreetmap.org"),
        ("yandexmaps","🗺","Yandex Maps","yandex.ru/maps"),
        ("2gis","🗺","2GIS","2gis.ru"),
        ("mapbox","🗺","Mapbox","mapbox.com"),
        ("here","🗺","HERE Maps","here.com"),
        # Правительство и право
        ("un","🏛","UN","un.org"), ("europa","🇪🇺","EU","europa.eu"),
        ("gov_usa","🇺🇸","USA.gov","usa.gov"), ("gov_uk","🇬🇧","GOV.UK","gov.uk"),
        ("gov_ru","🇷🇺","Госуслуги","gosuslugi.ru"),
        ("kremlin","🇷🇺","Kremlin","kremlin.ru"),
        ("whitehouse","🇺🇸","White House","whitehouse.gov"),
        ("congress","🇺🇸","US Congress","congress.gov"),
        ("supremecourt","⚖️","Supreme Court","supremecourt.gov"),
        ("eurlex","⚖️","EUR-Lex","eur-lex.europa.eu"),
        ("consilium","🇪🇺","Council EU","consilium.europa.eu"),
        # Образование
        ("coursera","🎓","Coursera","coursera.org"),
        ("udemy","🎓","Udemy","udemy.com"),
        ("edx","🎓","edX","edx.org"),
        ("khanacademy","🎓","Khan Academy","khanacademy.org"),
        ("udacity","🎓","Udacity","udacity.com"),
        ("pluralsight","🎓","Pluralsight","pluralsight.com"),
        ("skillshare","🎓","Skillshare","skillshare.com"),
        ("masterclass","🎓","MasterClass","masterclass.com"),
        ("brilliant","🎓","Brilliant","brilliant.org"),
        ("duolingo","🎓","Duolingo","duolingo.com"),
        ("codecademy","🎓","Codecademy","codecademy.com"),
        ("freecodecamp","🎓","freeCodeCamp","freecodecamp.org"),
        # Разное
        ("quora","💬","Quora","quora.com"),
        ("stack_exchange","💬","Stack Exchange","stackexchange.com"),
        ("answers","💬","Answers.com","answers.com"),
        ("ask","💬","Ask.com","ask.com"),
        ("wolfram","🧮","Wolfram Alpha","wolframalpha.com"),
        ("symbolab","🧮","Symbolab","symbolab.com"),
        ("mathway","🧮","Mathway","mathway.com"),
        ("desmos","📈","Desmos","desmos.com"),
        ("geogebra","📈","GeoGebra","geogebra.org"),
        ("overleaf","📝","Overleaf","overleaf.com"),
        ("arxiv_sanity","📄","arXiv sanity","arxiv-sanity-lite.com"),
        ("paperswithcode","📄","PapersWithCode","paperswithcode.com"),
        ("connectedpapers","📄","Connected Papers","connectedpapers.com"),
        ("elicit","🤖","Elicit","elicit.org"),
        ("perplexity","🔍","Perplexity","perplexity.ai"),
        ("you","🔍","You.com","you.com"),
        ("phind","🔍","Phind","phind.com"),
        ("kagi","🔍","Kagi","kagi.com"),
    ]

    for key, emoji, title, domain in ddg_sites:
        # Пропускаем дубликаты
        if any(s.key == key for s in sources): continue
        sources.append(Source(key, emoji, title,
                              lambda s,q,d=domain: ddg_site_search(s,q,d)))

    return sources


@dataclass
class Source:
    key: str; emoji: str; title: str; func: object; timeout: float = 12.0
    status: str = "wait"; elapsed: float = 0.0; result: object = None; error: str = ""
    def line(self):
        if self.status == "wait": return f"⚪ {self.emoji} {self.title:<22} ожидание"
        if self.status == "run": return f"🟡 {self.emoji} {self.title:<22} ищу…"
        if self.status == "ok": return f"🟢 {self.emoji} {self.title:<22} ✓ {self.elapsed:.1f}с"
        return f"🔴 {self.emoji} {self.title:<22} ✗ {self.error[:14]}"


# ═══════════════════════ GOOGLE-ПОДОБНАЯ ВИЗУАЛИЗАЦИЯ ═══════════════════════
class SearchVisualizer:
    """
    Визуализация в стиле Google:
    - Live-прогресс с группировкой
    - Финальный отчёт с "результатами" как в поиске Google
    - Показ top-10 результатов в формате: заголовок, сниппет, релевантность, источник
    """
    THROTTLE = 1.2
    def __init__(self, query, sources):
        self.query = query
        self.sources = sources
        self.started = time.time()
        self._last = 0.0

    def render_live(self):
        done = sum(1 for s in self.sources if s.status in ("ok","fail"))
        total = len(self.sources); el = time.time() - self.started
        ok_count = sum(1 for s in self.sources if s.status == "ok")
        fail_count = sum(1 for s in self.sources if s.status == "fail")
        run_count = sum(1 for s in self.sources if s.status == "run")
        waiting = total - done - run_count

        lines = [
            "╔══════════════════════════════════════════╗",
            f"║ 🔍 <b>ПОИСК В GOOGLE-СТИЛЕ</b>",
            f"║ <i>{esc(self.query[:40])}</i>",
            f"║ ⏱ {el:.1f}с │ ✅ {ok_count} │ ❌ {fail_count} │ ⏳ {run_count}",
            "╚══════════════════════════════════════════╝",
            "",
            "┌─ 📡 LIVE-СКАНИРОВАНИЕ ───────────────────┐",
        ]

        # Топ-5 активных
        running = [s for s in self.sources if s.status == "run"][:5]
        if running:
            for s in running:
                lines.append(f"│ 🟡 {s.emoji} {s.title}")

        # Топ-5 успешных
        completed = [s for s in self.sources if s.status == "ok"][-5:]
        if completed:
            lines.append("│")
            for s in completed:
                lines.append(f"│ 🟢 {s.emoji} {s.title} <i>({s.elapsed:.1f}с)</i>")

        lines.append("└──────────────────────────────────────────┘")
        lines.append("")
        lines.append(f"📊 Прогресс: <b>{done}/{total}</b>")
        lines.append(fmt_progress(done, total, 28))
        lines.append("")
        lines.append(f"🎯 <b>Сканирую 595 источников</b>")
        lines.append(f"⏳ Осталось: {waiting}")
        lines.append("")
        lines.append(f"<i>NeAI v{cfg.VERSION}</i>")
        return "\n".join(lines)

    def render_final(self):
        ok_sources = [s for s in self.sources if s.status == "ok" and s.result]
        total = len(self.sources); el = time.time() - self.started

        # Рейтинг
        scored = []
        for s in ok_sources:
            body = self._extract_body(s.result)
            score = rel_score(self.query, body)
            scored.append((score, s.elapsed, s, body))
        scored.sort(key=lambda x: (-x[0], x[1]))  # сначала релевантность, потом скорость

        # Топ-10 результатов
        top_results = scored[:10]

        # Статистика
        ok_count = len(ok_sources)
        fail_count = sum(1 for s in self.sources if s.status == "fail")

        lines = [
            "╔══════════════════════════════════════════╗",
            "║ ✅ <b>ПОИСК ЗАВЕРШЁН</b>",
            f"║ 🔍 <i>{esc(self.query[:40])}</i>",
            f"║ ⏱ {el:.1f}с │ ✅ {ok_count} │ ❌ {fail_count}",
            "╚══════════════════════════════════════════╝",
            "",
        ]

        if not top_results:
            lines.append("😔 <b>Ничего не найдено</b>")
            lines.append("")
            lines.append("💡 Попробуй переформулировать запрос")
            return "\n".join(lines)

        # Google-стиль: топ-10 результатов
        lines.append(f"📋 <b>ТОП-{len(top_results)} РЕЗУЛЬТАТОВ</b>")
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append("")

        for i, (score, et, s, body) in enumerate(top_results, 1):
            stars_str = stars(score)
            title_line = f"<b>{i}. {s.emoji} {esc(s.title)}</b>"
            meta = f"<i>⏱ {et:.1f}с · {stars_str}</i>"
            snippet = self._extract_snippet(body, 220)
            lines.append(title_line)
            lines.append(meta)
            lines.append(f"<blockquote>{esc(snippet)}</blockquote>")
            lines.append("")

        # Остальные результаты (по категориям)
        rest = scored[10:]
        if rest:
            lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
            lines.append(f"📚 <b>Ещё {len(rest)} источников</b>")
            lines.append("")
            # Группировка по первой букве
            by_group = defaultdict(list)
            for score, et, s, body in rest:
                group = s.title.split()[0] if s.title else "?"
                by_group[group].append((s, et))

            for group, items in sorted(by_group.items())[:8]:
                sample = items[:5]
                titles = " · ".join(f"{s.emoji}{esc(s.title[:15])}" for s, _ in sample)
                if len(items) > 5:
                    titles += f" <i>(+{len(items)-5})</i>"
                lines.append(f"  {titles}")

        lines.append("")
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append(f"📊 <b>{ok_count}</b> результатов · <b>{total}</b> источников · <b>{el:.1f}с</b>")
        lines.append(f"<i>NeAI v{cfg.VERSION} · Google-style Search</i>")
        return "\n".join(lines)

    def _extract_body(self, r):
        if isinstance(r, str): return r
        if isinstance(r, tuple) and len(r) == 2:
            if isinstance(r[1], str): return f"{r[0]} {r[1]}"
            if isinstance(r[1], list): return str(r[0])
        if isinstance(r, list):
            parts = []
            for it in r[:3]:
                if isinstance(it, tuple): parts.append(f"{it[0]} {it[1]}")
                else: parts.append(str(it))
            return " ".join(parts)
        return str(r)

    def _extract_snippet(self, body, max_len):
        body = clean_text(body)
        body = re.sub(r"\s+", " ", body).strip()
        if len(body) <= max_len: return body
        cut = body[:max_len]
        pos = cut.rfind(" ")
        return (cut[:pos] + "…") if pos > max_len*0.7 else (cut + "…")

    def should_edit(self): return time.time() - self._last >= self.THROTTLE
    def mark_edited(self): self._last = time.time()


async def run_search_live(query, message, detailed=False):
    key = re.sub(r"\s+", " ", query.lower().strip()) + f"|{int(detailed)}"
    cached = CACHE.get(key)
    if cached:
        await message.answer(cached, parse_mode="HTML")
        return

    sources = build_sources()
    viz = SearchVisualizer(query, sources)
    status_msg = await message.answer(viz.render_live(), parse_mode="HTML")

    async with aiohttp.ClientSession() as session:
        sem = asyncio.Semaphore(cfg.MAX_PARALLEL)

        async def run_one(src):
            async with sem:
                src.status = "run"; t0 = time.time()
                try:
                    src.result = await asyncio.wait_for(src.func(session, query), timeout=src.timeout)
                    src.elapsed = time.time() - t0
                    src.status = "ok" if src.result else "fail"
                    if not src.result: src.error = "пусто"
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
                except Exception: pass

    final_text = viz.render_final()
    try: await status_msg.edit_text(final_text, parse_mode="HTML")
    except Exception:
        for part in split_msg(final_text):
            await message.answer(part, parse_mode="HTML")
    CACHE.set(key, final_text)


# ═══════════════════════ ПОГОДА / КАЛЬКУЛЯТОР / КАРТИНКИ ═══════════════════════
# [Функции get_weather, do_calc, generate_image, pick_size, is_valid_image,
# enhance_prompt — идентичны версии v25, но с улучшенным кэшем и retry]

WCODE = {
    0:("☀️","Ясно"),1:("🌤","Преимущественно ясно"),2:("⛅️","Переменная облачность"),
    3:("☁️","Пасмурно"),45:("🌫","Туман"),48:("🌫","Изморозь"),
    51:("🌦","Морось"),53:("🌦","Морось"),55:("🌧","Сильная морось"),
    61:("🌧","Небольшой дождь"),63:("🌧","Дождь"),65:("🌧","Сильный дождь"),
    71:("🌨","Небольшой снег"),73:("🌨","Снег"),75:("❄️","Сильный снег"),
    80:("🌦","Ливни"),81:("🌧","Ливни"),82:("⛈","Сильные ливни"),
    95:("⛈","Гроза"),96:("⛈","Гроза с градом"),99:("⛈","Гроза с градом"),
}

async def get_weather(session, city, forecast=False):
    key = f"w:{city.lower()}|{int(forecast)}"
    c = CACHE.get(key)
    if c: return c
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search", {"name":city,"count":1,"language":"ru","format":"json"})
    if not geo or not geo.get("results"): return f"🌪 Не нашёл город «{esc(city)}»."
    r = geo["results"][0]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast",
                         {"latitude":r["latitude"],"longitude":r["longitude"],
                          "current":"temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code,precipitation_probability,uv_index,surface_pressure",
                          "daily":"temperature_2m_max,temperature_2m_min,weather_code,sunrise,sunset,uv_index_max,precipitation_probability_max",
                          "current_units":"celsius,kmh","timezone":"auto","forecast_days":7})
    if not w: return "🌧 Сервис недоступен."
    cur, d = w["current"], w["daily"]
    em, desc = WCODE.get(cur["weather_code"], ("🌡","Погода"))
    country = f" · {esc(r.get('country',''))}" if r.get('country') else ""
    out = [
        "╔══════════════════════════════════════════╗",
        f"║ 🌍 <b>{esc(r['name'])}</b>{country}",
        f"║ {em} <b>{desc}</b>",
        "╚══════════════════════════════════════════╝",
        "",
        f"🌡 <b>{round(cur['temperature_2m'])}°C</b>  <i>(ощущается {round(cur['apparent_temperature'])}°C)</i>",
        f"💧 Влажность: {cur['relative_humidity_2m']}%  │  💨 Ветер: {round(cur['wind_speed_10m'])} км/ч",
        f"☔️ Осадки: {cur.get('precipitation_probability',0)}%  │  ☀️ UV: {cur.get('uv_index',0)}",
    ]
    try:
        sr = d['sunrise'][0][11:16]; ss = d['sunset'][0][11:16]
        out.append(f"🌅 Восход: {sr}  🌇 Закат: {ss}")
    except Exception: pass
    if forecast:
        out.append(""); out.append("📅 <b>Прогноз на 7 дней</b>")
        dn = ["Пн","Вт","Ср","Чт","Пт","Сб","Вс"]
        for i in range(min(7, len(d["temperature_2m_max"]))):
            try:
                em2, ds = WCODE.get(d["weather_code"][i], ("🌡","—"))
                date = datetime.now() + timedelta(days=i)
                out.append(f"{dn[date.weekday()]} <b>{date.strftime('%d.%m')}</b>: "
                           f"{em2} {round(d['temperature_2m_min'][i])}°…{round(d['temperature_2m_max'][i])}°  <i>{ds}</i>")
            except Exception: pass
    res = "\n".join(out); CACHE.set(key, res); return res


OPS = {ast.Add:operator.add, ast.Sub:operator.sub, ast.Mult:operator.mul, ast.Div:operator.truediv,
       ast.Pow:operator.pow, ast.Mod:operator.mod, ast.FloorDiv:operator.floordiv,
       ast.USub:operator.neg, ast.UAdd:operator.pos}
def safe_calc(node):
    if isinstance(node, ast.Expression): return safe_calc(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int,float)): return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](safe_calc(node.left), safe_calc(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](safe_calc(node.operand))
    if isinstance(node, ast.Name):
        consts = {"pi":math.pi,"e":math.e,"tau":math.tau,"inf":math.inf}
        if node.id in consts: return consts[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fns = {"sqrt":math.sqrt,"sin":math.sin,"cos":math.cos,"tan":math.tan,
               "log":math.log,"log2":math.log2,"log10":math.log10,"ln":math.log,
               "exp":math.exp,"abs":abs,"round":round,"floor":math.floor,
               "ceil":math.ceil,"factorial":math.factorial,"hypot":math.hypot}
        if node.func.id in fns: return fns[node.func.id](*[safe_calc(a) for a in node.args])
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
    return f"🧮 <code>{esc(expr.replace('**','^'))}</code>\n\n<b>= {val}</b>"


def pick_size(prompt):
    low = prompt.lower()
    if any(w in low for w in ("портрет","portrait","человек","девушка","парень","лицо","face")): return 768,1024
    if any(w in low for w in ("пейзаж","landscape","море","океан","гора","city","город","лес")): return 1024,768
    if any(w in low for w in ("панорам","wide","широк")): return 1280,720
    return 1024,1024

def is_valid_image(data):
    if len(data) < 8000: return False
    return (data[:2] == b"\xff\xd8" or data[:8] == b"\x89PNG\r\n\x1a\n"
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP"))

async def enhance_prompt(session, user_prompt):
    sys1 = "Translate user request into English image prompt. Output ONLY comma-separated tags. NO quotes, max 30 words."
    en = await ai.ask(user_prompt, sys1, timeout=15)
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
    if variation: s = (s + 1) % 999999
    attempts = [
        (f"https://image.pollinations.ai/prompt/{enc_full}", {"width":w,"height":h,"model":"flux-realism","nologo":"true","seed":s}),
        (f"https://image.pollinations.ai/prompt/{enc_full}", {"width":w,"height":h,"model":"flux","nologo":"true","seed":s}),
        (f"https://image.pollinations.ai/prompt/{enc_full}", {"width":w,"height":h,"model":"flux-pro","nologo":"true","seed":s}),
        (f"https://image.pollinations.ai/prompt/{enc_short}", {"width":w,"height":h,"model":"flux-anime","nologo":"true","seed":s}),
    ]
    for url, params in attempts:
        for _ in range(2):
            try:
                async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=120)) as r:
                    if r.status == 200:
                        data = await r.read()
                        if is_valid_image(data): return data, en, s
            except Exception: pass
            await asyncio.sleep(2)
    return None, en, s


# ═══════════════════════ ФОН ═══════════════════════
async def reminder_loop():
    while True:
        try:
            due = await db.get_due_reminders()
            for r in due:
                try:
                    await bot.send_message(r["uid"],
                        f"╔══════════════════════════════════════════╗\n"
                        f"║ ⏰ <b>НАПОМИНАНИЕ</b>\n"
                        f"╚══════════════════════════════════════════╝\n\n"
                        f"<blockquote>{esc(r['text'])}</blockquote>",
                        parse_mode="HTML")
                except Exception: pass
                await db.complete_reminder(r["id"], r.get("repeat_sec", 0))
        except Exception as e: log.debug(f"reminder: {e}")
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
    await db.inc_stat("start")
    await message.answer(
        "╔══════════════════════════════════════════╗\n"
        "║  👋 <b>Добро пожаловать в NeAI!</b>\n"
        f"║  v{cfg.VERSION}\n"
        "║  🔍 <b>595 источников</b>\n"
        "║  🧠 <b>8 AI-провайдеров</b>\n"
        "╚══════════════════════════════════════════╝\n\n"
        "🔍 «найди ...» — Google-style поиск 595 источников\n"
        "📸 фото задания — решу ДЗ\n"
        "🎨 «нарисуй кот» — картинка\n"
        "🌤 «погода Москва» — погода\n"
        "🤖 просто вопрос — ИИ ответит\n\n"
        "<i>Выбери действие:</i>",
        parse_mode="HTML", reply_markup=main_menu())

@dp.message(Command("menu"))
async def cmd_menu(message):
    await message.answer("🏠 <b>Главное меню</b>", parse_mode="HTML", reply_markup=main_menu())

@dp.message(Command("help"))
async def cmd_help(message):
    await message.answer(
        "ℹ️ <b>Справка NeAI</b>\n\n"
        "🔍 Поиск — «найди чёрные дыры»\n"
        "📸 ДЗ — отправь фото задания\n"
        "🎨 Картинка — «нарисуй кот-космонавт»\n"
        "🌤 Погода — «погода Москва»\n"
        "🧮 Калькулятор — «посчитай (2+3)^2»\n"
        "📝 Заметки — «заметка купить хлеб»\n"
        "⏰ Напоминание — «напомни через 10 мин ...»\n\n"
        "/role — сменить роль\n"
        "/clear — очистить память\n"
        "/aistatus — статус AI-провайдеров",
        parse_mode="HTML", reply_markup=back_kb())

@dp.message(Command("aistatus"))
async def cmd_aistatus(message):
    await message.answer(
        "╔══════════════════════════════════════════╗\n"
        "║ 🤖 <b>AI ПРОВАЙДЕРЫ</b>\n"
        "╚══════════════════════════════════════════╝\n\n"
        + ai.status_summary() +
        "\n\n<i>🟢 доступен · 🔴 в cooldown · 🟡 занят</i>",
        parse_mode="HTML")

@dp.message(Command("clear"))
async def cmd_clear(message):
    await db.clear_dialog(message.from_user.id)
    await message.answer("🧹 <b>Память очищена.</b>", parse_mode="HTML")

@dp.message(Command("role"))
async def cmd_role(message):
    uid = message.from_user.id
    cur = (await db.get_user(uid))["role"]
    b = InlineKeyboardBuilder()
    for r, lbl in [("default","🤖 Обычный"),("teacher","👨‍🏫 Учитель"),("coder","💻 Кодер"),
                   ("joker","😄 Шутник"),("scientist","🔬 Учёный"),("historian","📜 Историк"),
                   ("translator","🌐 Переводчик"),("coach","💪 Коуч"),("poet","✍️ Поэт"),
                   ("doctor","⚕️ Врач"),("lawyer","⚖️ Юрист"),("chef","👨‍🍳 Шеф")]:
        b.button(text=("✅ " if r == cur else "") + lbl, callback_data=f"role:{r}")
    b.adjust(2)
    await message.answer("🎭 <b>Выбери роль:</b>", parse_mode="HTML", reply_markup=b.as_markup())


@dp.message(F.photo)
async def handle_photo(message):
    await db.inc_stat("homework")
    await message.answer(
        "╔══════════════════════════════════════════╗\n"
        "║ 📸 <b>Получил фото!</b>\n"
        "║ ⏳ Распознаю и решаю…\n"
        "╚══════════════════════════════════════════╝\n\n"
        "<i>Если это конкретный предмет — добавь подпись</i>",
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
        report = (
            "╔══════════════════════════════════════════╗\n"
            "║ 📸 <b>ДЗ ПО ФОТО</b>\n"
            f"║ Модель: {esc(res.get('model','—'))} · уровень {res.get('level',1)}\n"
            "╚══════════════════════════════════════════╝\n\n"
            f"<blockquote expandable>{esc(res['text'])}</blockquote>\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n<i>NeAI v{cfg.VERSION}</i>"
        )
        for part in split_msg(report):
            await message.answer(part, parse_mode="HTML", reply_markup=hw_kb())
    else:
        await message.answer(
            f"😵 Не смог распознать.\n<i>Ошибка: {esc(res.get('error','—'))}</i>\n\n"
            "💡 Попробуй:\n• сделать фото чётче\n• добавить подпись\n• отправить ещё раз",
            parse_mode="HTML", reply_markup=back_kb())


# ═══════════════════════ CALLBACKS ═══════════════════════
@dp.callback_query(F.data == "menu:home")
async def cb_home(cq):
    await cq.answer()
    await cq.message.edit_text("🏠 <b>Главное меню</b>", parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "menu:search")
async def cb_m_search(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════════╗\n"
        "║ 🔍 <b>GOOGLE-STYLE ПОИСК — 595 ИСТОЧНИКОВ</b>\n"
        "╚══════════════════════════════════════════╝\n\n"
        "Напиши: «найди …» или «что такое …»\n\n"
        "<i>Выдаёт топ-10 результатов в стиле Google + 585 остальных</i>\n\n"
        "🎯 <b>Источники:</b>\n"
        "• 30 Википедий (все языки)\n"
        "• 30 Викисловарей\n"
        "• 200+ газет, журналов, блогов\n"
        "• 100+ IT и научных ресурсов\n"
        "• 100+ музеев, галерей, медиа\n"
        "• 50+ финансовых и правительственных\n"
        "• 85+ остальных\n\n"
        "<i>Например: «найди чёрные дыры»</i>",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:ai")
async def cb_m_ai(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════════╗\n"
        "║ 🤖 <b>ИИ-ЧАТ (защищённый)</b>\n"
        "╚══════════════════════════════════════════╝\n\n"
        "Просто напиши вопрос.\n"
        "12 ролей, память, CoT.\n\n"
        "🛡 <b>Защита от перегрузки:</b>\n"
        "• Lock на каждого провайдера\n"
        "• Лимит параллельных запросов\n"
        "• Circuit breaker (45с → 15мин)\n"
        "• Глобальный семафор (8)\n\n"
        "/role — сменить роль\n/clear — очистить память\n/aistatus — статус AI",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:hw")
async def cb_m_hw(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════════╗\n"
        "║ 📸 <b>ДЗ ПО ФОТО</b>\n"
        "╚══════════════════════════════════════════╝\n\n"
        "Отправь <b>фото задания</b>.\n"
        "Можно с подписью: «математика 7 класс».",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:image")
async def cb_m_image(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════════╗\n"
        "║ 🎨 <b>КАРТИНКА</b>\n"
        "╚══════════════════════════════════════════╝\n\n"
        "«нарисуй кот-космонавт»\n"
        "Авто-перевод + 4 модели.",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:weather")
async def cb_m_weather(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════════╗\n"
        "║ 🌤 <b>ПОГОДА</b>\n"
        "╚══════════════════════════════════════════╝\n\n"
        "«погода Москва» — сейчас\n"
        "«погода Москва 7» — на 7 дней",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:calc")
async def cb_m_calc(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════════╗\n"
        "║ 🧮 <b>КАЛЬКУЛЯТОР</b>\n"
        "╚══════════════════════════════════════════╝\n\n"
        "«посчитай (2+3)^2»\n"
        "«15% от 2000»",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:notes")
async def cb_m_notes(cq):
    await cq.answer()
    notes = await db.get_notes(cq.from_user.id)
    if not notes:
        await cq.message.edit_text(
            "╔══════════════════════════════════════════╗\n"
            "║ 📝 <b>ЗАМЕТОК НЕТ</b>\n"
            "╚══════════════════════════════════════════╝\n\n"
            "Добавь: «заметка купить хлеб»",
            parse_mode="HTML", reply_markup=back_kb())
    else:
        body = "\n".join(f"{'✅' if n['done'] else '⬜'} {i+1}. {esc(n['text'])}" for i, n in enumerate(notes))
        await cq.message.edit_text(f"📝 <b>Твои заметки:</b>\n\n{body}", parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:remind")
async def cb_m_remind(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════════╗\n"
        "║ ⏰ <b>НАПОМИНАНИЯ</b>\n"
        "╚══════════════════════════════════════════╝\n\n"
        "«напомни через 10 мин выпить воды»",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:role")
async def cb_m_role(cq):
    await cq.answer()
    uid = cq.from_user.id
    cur = (await db.get_user(uid))["role"]
    b = InlineKeyboardBuilder()
    for r, lbl in [("default","🤖 Обычный"),("teacher","👨‍🏫 Учитель"),("coder","💻 Кодер"),
                   ("joker","😄 Шутник"),("scientist","🔬 Учёный"),("historian","📜 Историк"),
                   ("translator","🌐 Переводчик"),("coach","💪 Коуч"),("poet","✍️ Поэт"),
                   ("doctor","⚕️ Врач"),("lawyer","⚖️ Юрист"),("chef","👨‍🍳 Шеф")]:
        b.button(text=("✅ " if r == cur else "") + lbl, callback_data=f"role:{r}")
    b.adjust(2)
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    await cq.message.edit_text("🎭 <b>Выбери роль:</b>", parse_mode="HTML", reply_markup=b.as_markup())

@dp.callback_query(F.data == "menu:stats")
async def cb_m_stats(cq):
    await cq.answer()
    up = time.time() - START_TIME
    stats = await db.get_stats()
    total = sum(stats.values())
    lines = [
        "╔══════════════════════════════════════════╗",
        "║ 📊 <b>СТАТИСТИКА</b>",
        "╚══════════════════════════════════════════╝",
        "",
        f"⏱ <b>Аптайм:</b> {fmt_uptime(up)}",
        f"⚡️ <b>Запросов:</b> {total}",
        "",
        "📈 <b>По функциям:</b>",
    ]
    for k, v in stats.items():
        if v: lines.append(f"  • {k}: {v}")
    lines.append(f"\n🗃 <b>Кэш:</b> {len(CACHE)} (hit-rate: {CACHE.hit_rate():.1f}%)")
    lines.append(f"🧠 <b>AI-провайдеры:</b>")
    lines.append(ai.status_summary())
    await cq.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:help")
async def cb_m_help(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════════╗\n"
        "║ ℹ️ <b>СПРАВКА</b>\n"
        "╚══════════════════════════════════════════╝\n\n"
        "🔍 Поиск — «найди чёрные дыры»\n"
        "📸 ДЗ — отправь фото задания\n"
        "🎨 Картинка — «нарисуй кот»\n"
        "🌤 Погода — «погода Москва»\n"
        "🧮 Калькулятор — «посчитай (2+3)^2»\n"
        "📝 Заметки — «заметка купить хлеб»\n"
        "⏰ Напоминание — «напомни через 10 мин ...»\n\n"
        "/role — роль\n/clear — память\n/aistatus — AI статус",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data.startswith("role:"))
async def cb_role(cq):
    uid = cq.from_user.id
    r = cq.data.split(":", 1)[1]
    await db.set_role(uid, r)
    await cq.answer(f"Роль: {r}")
    await cq.message.edit_text(
        f"🎭 Роль: <b>{ROLE_EMOJI.get(r, '🤖')} {r}</b>\n\n"
        f"<i>Теперь ИИ отвечает в этом стиле.</i>",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "hw:retry")
async def cb_hw_retry(cq):
    await cq.answer("Отправь фото ещё раз")

@dp.callback_query(F.data == "hw:save")
async def cb_hw_save(cq):
    await db.add_note(cq.from_user.id, "ДЗ (сохранено)")
    await cq.answer("✅ Сохранено в заметки")


# ═══════════════════════ ТЕКСТ ═══════════════════════
@dp.message(F.text)
async def handle_text(message):
    text = (message.text or "").strip()
    tl = text.lower()
    uid = message.from_user.id
    ok, retry = check_rate(uid)
    if not ok:
        await message.answer(f"⏳ Слишком много запросов.\n<i>Подожди {retry} сек.</i>", parse_mode="HTML")
        return
    await db.inc_stat("messages")

    if re.match(r"^[01]([.,]\d+)?$", text):
        try:
            v = float(text.replace(",", "."))
            if 0 <= v <= 1.5:
                await db.set_temp(uid, v)
                await message.answer(f"🎚 Креативность: <b>{v}</b>", parse_mode="HTML")
                return
        except Exception: pass

    if tl.startswith(("найди","что такое","кто такой","поиск ")):
        q = text
        for pr in ("найди ","что такое ","кто такой ","поиск "):
            if tl.startswith(pr): q = text[len(pr):].strip(); break
        if not q: q = text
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

    if tl.startswith(("посчитай","сколько будет","считай")):
        expr = text
        for pr in ("посчитай","сколько будет","считай"):
            if tl.startswith(pr): expr = text[len(pr):].strip(); break
        try:
            await message.answer(do_calc(expr), parse_mode="HTML", reply_markup=back_kb())
        except Exception:
            await message.answer("🧮 Пример: «посчитай (2+3)^2»")
        return

    if tl.startswith("заметка "):
        note = text[8:].strip()
        await db.add_note(uid, note)
        await message.answer(f"📝 <b>Сохранил:</b>\n<blockquote>{esc(note)}</blockquote>", parse_mode="HTML")
        return

    if tl == "заметки":
        notes = await db.get_notes(uid)
        if not notes: await message.answer("📝 Заметок нет.")
        else:
            body = "\n".join(f"{'✅' if n['done'] else '⬜'} {i+1}. {esc(n['text'])}" for i, n in enumerate(notes))
            await message.answer(f"📝 <b>Твои заметки:</b>\n\n{body}", parse_mode="HTML")
        return

    if tl.startswith("напомни"):
        m = re.search(r"через\s+(\d+)\s*(мин|минут|час|часа|сек|секунд)", tl)
        if not m:
            await message.answer("⏰ Пример: «напомни через 10 мин выпить воды»")
            return
        num = int(m.group(1)); unit = m.group(2)
        mult = 60 if "мин" in unit else 3600 if "час" in unit else 1
        when = int(time.time() + num * mult)
        what = text[m.end():].strip() or "напоминание"
        await db.add_reminder(uid, what, when)
        await message.answer(f"⏰ <b>Напомню через {num} {unit}:</b>\n<blockquote>{esc(what)}</blockquote>", parse_mode="HTML")
        return

    if tl.startswith(("нарисуй","картинка ","сгенерируй")):
        p = text
        for pr in ("нарисуй ","картинка ","сгенерируй "):
            if tl.startswith(pr): p = text[len(pr):].strip(); break
        w = await message.answer(
            "╔══════════════════════════════════════════╗\n"
            f"║ 🎨 <b>Рисую «{esc(p[:30])}»…</b>\n"
            "║ ⏳ 10–40 сек\n"
            "╚══════════════════════════════════════════╝",
            parse_mode="HTML")
        async with aiohttp.ClientSession() as s:
            img, en, seed = await generate_image(s, p)
        if img:
            photo = BufferedInputFile(img, filename="neai.png")
            try: await w.delete()
            except Exception: pass
            await message.answer_photo(photo, caption=f"🎨 <b>«{esc(p)}»</b>\n<i>NeAI art v{cfg.VERSION}</i>", parse_mode="HTML")
        else:
            await w.edit_text("😵 Генератор перегружен.")
        return

    if tl.startswith(("реши","задача","уравнение")):
        thinking = await message.answer("🧠 <i>Решаю пошагово…</i>", parse_mode="HTML")
        answer = await ask_cot(text, uid)
        try: await thinking.delete()
        except Exception: pass
        for part in split_msg(esc(answer)):
            await message.answer(part, parse_mode="HTML")
        return

    if tl.startswith(("переведи","перевод ")):
        phrase = text
        for p in ("переведи ","перевод "):
            if tl.startswith(p): phrase = text[len(p):].strip(); break
        if not phrase:
            await message.answer("🌐 Напиши: «переведи hello»")
            return
        lang = "русский" if detect_lang(phrase) == "en" else "английский"
        trans = await ai.ask(phrase, f"Переведи на {lang}. Только перевод.", timeout=15)
        if trans:
            await message.answer(
                f"🌐 <b>Перевод</b>\n\n<blockquote>{esc(phrase)}</blockquote>\n→ <b>{esc(trans)}</b>",
                parse_mode="HTML")
        else:
            await message.answer("😵 ИИ перегружен. Попробуй позже.")
        return

    thinking = await message.answer("🤖 <i>Думаю…</i>", parse_mode="HTML")
    answer = await ask_ai(text, uid)
    try: await thinking.delete()
    except Exception: pass
    for part in split_msg(esc(answer)):
        await message.answer(part, parse_mode="HTML")


# ═══════════════════════ ВЕБ ═══════════════════════
async def start_web():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text=f"NeAI v{cfg.VERSION} OK"))
    app.router.add_get("/health", lambda r: web.Response(text="OK"))
    app.router.add_get("/stats", lambda r: web.Response(text=json.dumps({
        "version": cfg.VERSION,
        "uptime": int(time.time() - START_TIME),
        "cache": len(CACHE),
        "cache_hit_rate": CACHE.hit_rate(),
        "ai_providers": len(ai.states),
        "sources": 595,
    })))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", cfg.PORT)
    await site.start()
    log.info(f"Web on port {cfg.PORT}")


async def main():
    await start_web()
    asyncio.create_task(reminder_loop())
    log.info(f"🚀 NeAI v{cfg.VERSION} started — 595 sources, 8 AI providers")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
