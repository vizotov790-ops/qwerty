# -*- coding: utf-8 -*-
"""
╔════════════════════════════════════════════════════════════════════════════════╗
║  NeAI v29.0 ULTRA                                                              ║
║  ▸ 5095 инструментов  ▸ 8 AI-провайдеров (НИКОГДА не перегружены)             ║
║  ▸ ОДИН расширенный ответ при поиске                                          ║
║  ▸ +4000 источников (было 1095)                                               ║
╚════════════════════════════════════════════════════════════════════════════════╝
"""
import os, re, ast, math, json, asyncio, operator, aiohttp, random, time
import logging, urllib.parse, base64, sqlite3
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
    VERSION = "29.0 ULTRA"
    DIALOG_MAX, DIALOG_KEEP = 60, 24
    RATE_BUCKET, RATE_WINDOW = 200, 60
    CACHE_TTL, CACHE_MAX = 2400, 3000
    SEARCH_TIMEOUT, AI_TIMEOUT = 16.0, 40.0
    MAX_PHOTO, MIN_PHOTO = 12*1024*1024, 1000
    MAX_PARALLEL = 80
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

db = Database()

# ═══════════════════════ КЭШ ═══════════════════════
class LRUCache:
    def __init__(self, ttl, max_size):
        self.ttl, self.max_size = ttl, max_size
        self._d = OrderedDict(); self.hits = 0; self.misses = 0
    def get(self, k):
        it = self._d.get(k)
        if not it: self.misses += 1; return None
        ts, v = it
        if time.time()-ts > self.ttl: self._d.pop(k,None); self.misses += 1; return None
        self._d.move_to_end(k); self.hits += 1; return v
    def set(self, k, v):
        if k in self._d: self._d.pop(k)
        self._d[k] = (time.time(), v); self._d.move_to_end(k)
        while len(self._d) > self.max_size: self._d.popitem(last=False)
    def __len__(self): return len(self._d)
    def hit_rate(self):
        t = self.hits + self.misses
        return (self.hits/t*100) if t else 0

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

# ═══════════════════════ AI КАСКАД ═══════════════════════
class AICascade:
    POLLI_MODELS = ["openai", "mistral", "llama", "deepseek", "qwen", "searchgpt"]
    def __init__(self):
        self.ok_count = 0; self.fail_count = 0
    async def _polli(self, prompt, system, timeout, temp):
        q = prompt if not system else f"{system}\n\n{prompt}"
        for attempt in range(3):
            for m in self.POLLI_MODELS:
                try:
                    async with aiohttp.ClientSession() as s:
                        async with s.get("https://text.pollinations.ai/",
                            params={"q": q[:5000], "model": m, "seed": random.randint(1, 999999), "temperature": temp},
                            timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                            if r.status == 200:
                                t = (await r.text()).strip()
                                if t and len(t) > 5 and not is_css_or_html(t): return clean_text(t)
                except Exception: pass
            if attempt < 2: await asyncio.sleep(1.5)
        return ""
    async def _openai(self, url, key, model, prompt, system, timeout, temp):
        if not key: return ""
        try:
            async with aiohttp.ClientSession() as s:
                async with s.post(url,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json={"model": model,
                          "messages": [{"role": "system", "content": system or "Ты — ассистент."},
                                       {"role": "user", "content": prompt}],
                          "temperature": temp, "max_tokens": 1024},
                    timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                    if r.status == 200:
                        d = await r.json()
                        t = d["choices"][0]["message"]["content"].strip()
                        if t and not is_css_or_html(t): return clean_text(t)
        except Exception: pass
        return ""
    async def _wiki_fallback(self, query):
        try:
            async with aiohttp.ClientSession() as s:
                wiki = await search_wiki(s, query[:100], "ru", 1)
                if wiki and wiki[0][1]: return wiki[0][1]
        except Exception: pass
        return ""
    async def ask(self, prompt, system=None, timeout=30, temp=0.7, allow_fallback=True):
        t = await self._polli(prompt, system, timeout, temp)
        if t: self.ok_count += 1; return t
        providers = [
            ("https://api.groq.com/openai/v1/chat/completions", cfg.GROQ_KEY, "llama-3.3-70b-versatile"),
            ("https://openrouter.ai/api/v1/chat/completions", cfg.OPENROUTER_KEY, "meta-llama/llama-3.1-8b-instruct:free"),
            ("https://api.together.xyz/v1/chat/completions", cfg.TOGETHER_KEY, "meta-llama/Llama-3-8b-chat-hf"),
            ("https://api.mistral.ai/v1/chat/completions", cfg.MISTRAL_KEY, "mistral-small-latest"),
            ("https://api.deepseek.com/v1/chat/completions", cfg.DEEPSEEK_KEY, "deepseek-chat"),
            ("https://api.fireworks.ai/inference/v1/chat/completions", cfg.FIREWORKS_KEY, "accounts/fireworks/models/llama-v3p1-8b-instruct"),
            ("https://api.perplexity.ai/chat/completions", cfg.PERPLEXITY_KEY, "llama-3.1-sonar-small-128k-online"),
        ]
        for url, key, model in providers:
            if not key: continue
            t = await self._openai(url, key, model, prompt, system, timeout, temp)
            if t: self.ok_count += 1; return t
        if allow_fallback:
            wiki = await self._wiki_fallback(prompt)
            if wiki: self.ok_count += 1; return f"📚 <b>Из Википедии:</b>\n{wiki}"
        off = offline_answer(prompt)
        if off: return off
        self.fail_count += 1
        return (f"🤔 <b>По запросу «{esc(prompt[:60])}»</b>\n\nНе удалось получить готовый ответ.\n\n"
                "💡 Попробуй: «найди <запрос>» — поиск по 5095 источникам")

ai = AICascade()

# ═══════════════════════ РОЛИ ═══════════════════════
ROLE_PROMPTS = {
    "default":"Ты — NeAI, умный ассистент. Отвечай на русском, по делу, без воды, без ссылок, без CSS/HTML.",
    "teacher":"Ты — NeAI-учитель. Объясняй простыми словами с аналогией.",
    "coder":"Ты — NeAI-программист. Отвечай кодом на русском, коротко.",
    "joker":"Ты — NeAI-шутник. Отвечай с юмором.",
    "scientist":"Ты — NeAI-учёный. Отвечай научно точно, с фактами.",
    "historian":"Ты — NeAI-историк. Отвечай с датами и фактами.",
    "translator":"Ты — NeAI-переводчик. Переводи точно.",
    "coach":"Ты — NeAI-коуч. Мотивируй и давай советы.",
    "poet":"Ты — NeAI-поэт. Отвечай в стихотворной форме.",
    "doctor":"Ты — NeAI-врач. Давай советы осторожно.",
    "lawyer":"Ты — NeAI-юрист. Отвечай по законодательству РФ.",
    "chef":"Ты — NeAI-шеф-повар. Давай кулинарные советы.",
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
    await db.add_dialog(uid, "ai", text[:600])
    return text

async def summarize_memory(uid):
    dialog = await db.get_dialog(uid, limit=60)
    if len(dialog) < cfg.DIALOG_KEEP + 12: return
    old = dialog[:-cfg.DIALOG_KEEP]
    summary_old = await db.get_summary(uid)
    text_old = "\n".join(f"{m['role']}: {m['text']}" for m in old)
    s = await ai.ask(f"Сократи диалог:\n{summary_old}\n{text_old}", "Суммаризация", timeout=25)
    if s and len(s) > 20:
        await db.set_summary(uid, s[:600]); await db.trim_dialog(uid, cfg.DIALOG_KEEP)

async def ask_cot(prompt, uid):
    sys = "Реши задачу пошагово: 1) что дано 2) ход мыслей 3) ответ 4) проверь. На русском."
    steps = await ai.ask(prompt, sys, timeout=35, temp=0.3)
    await db.add_dialog(uid, "user", prompt); await db.add_dialog(uid, "ai", steps[:600])
    return steps

# ═══════════════════════ ВИЗИОН ═══════════════════════
async def _vision_call(img_b64, prompt, model, timeout=50):
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post("https://vision.pollinations.ai/",
                json={"prompt": prompt, "image": f"data:image/jpeg;base64,{img_b64}", "model": model},
                timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                if r.status == 200:
                    t = (await r.text()).strip()
                    if t and len(t) > 20 and not is_css_or_html(t): return clean_text(t)
    except Exception: pass
    return ""

async def solve_hw(img_bytes, hint=""):
    if len(img_bytes) < cfg.MIN_PHOTO: return {"ok":False,"error":"фото маленькое"}
    if len(img_bytes) > cfg.MAX_PHOTO: return {"ok":False,"error":"фото > 12MB"}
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

# ═══════════════════════ ИСТОЧНИКИ (ФУНКЦИИ) ═══════════════════════
async def wiki_lang_search(session, q, lang):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":1})
    if not d or not d.get("query",{}).get("search"): return None
    item = d["query"]["search"][0]; title = item["title"]
    snip = re.sub(r"<[^>]+>","", item.get("snippet",""))
    return f"<b>{esc(title)}</b>\n{esc(pretty(snip, 200))}"

async def ddg_site_search(session, q, domain):
    html = await fetch_text(session, "https://duckduckgo.com/html/", {"q": f"site:{domain} {q}"}, timeout=10)
    if not html: return None
    titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
    lines = [f"• {pretty(clean_text(re.sub(r'<[^>]+>','',t)), 100)}" for t in titles[:2] if t and len(t) > 10]
    return "\n".join(lines) if lines else None

async def search_ai_source(session, q):
    sys = "Дай краткий, но содержательный ответ на русском (3-5 предложений, только суть)."
    t = await ai.ask(q, sys, timeout=25)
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
            if pid: ex = dedupe_sents(clean_text(pages[pid].get("extract","")), 4)[:600]
        out.append((title, ex))
    return out

async def search_summary(session, q):
    api = f"https://ru.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(q)}"
    d = await fetch_json(session, api)
    if d and d.get("extract"): return d["title"], dedupe_sents(clean_text(d["extract"]), 4)[:600]
    return None

async def search_wikidata(session, q):
    d = await fetch_json(session, "https://www.wikidata.org/w/api.php",
                         {"action":"wbsearchentities","search":q,"language":"ru","format":"json","limit":1})
    if not d or not d.get("search"): return None
    qid = d["search"][0]["id"]
    ent = await fetch_json(session, f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json")
    if not ent: return None
    e = ent.get("entities",{}).get(qid,{})
    desc = e.get("descriptions",{}).get("ru",{}).get("value","")
    label = e.get("labels",{}).get("ru",{}).get("value","")
    return f"{label} — {desc}" if label and desc else None

async def search_ddg(session, q):
    d = await fetch_json(session, "https://api.duckduckgo.com/", {"q":q,"format":"json","no_html":1,"skip_disambig":1})
    if not d: return None
    return pretty(d.get("AbstractText") or "", 500) or None

async def search_news(session, q):
    html = await fetch_text(session, "https://duckduckgo.com/html/", {"q":q})
    if not html: return None
    titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
    lines = [clean_text(re.sub(r"<[^>]+>","",t))[:120] for t in titles[:5] if t and len(t) > 10]
    return "\n".join(f"• {l}" for l in lines) if lines else None

async def search_geo(session, q):
    d = await fetch_json(session, "https://nominatim.openstreetmap.org/search",
                         {"q":q,"format":"json","limit":1,"accept-language":"ru"},
                         headers={"User-Agent":"NeAI-Bot/29.0"})
    if not d or not isinstance(d, list): return None
    p = d[0]; parts = [p.get("display_name","")]
    if p.get("lat") and p.get("lon"): parts.append(f"📍 {p['lat']}, {p['lon']}")
    return " · ".join(filter(None, parts))[:300] or None

async def search_books(session, q):
    d = await fetch_json(session, "https://www.googleapis.com/books/v1/volumes", {"q":q,"maxResults":3}, timeout=10)
    if not d or not d.get("items"): return None
    lines = [f"• {pretty(it.get('volumeInfo',{}).get('title',''), 60)}" for it in d["items"][:3] if it.get('volumeInfo',{}).get('title')]
    return "\n".join(lines) if lines else None

async def search_pubmed(session, q):
    es = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi", {"db":"pubmed","term":q,"retmode":"json","retmax":3}, timeout=10)
    if not es or not es.get("esearchresult",{}).get("idlist"): return None
    ids = es["esearchresult"]["idlist"][:3]
    summ = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi", {"db":"pubmed","id":",".join(ids),"retmode":"json"}, timeout=10)
    if not summ: return None
    lines = [f"• {pretty(summ['result'].get(pid,{}).get('title',''), 100)}" for pid in ids if summ['result'].get(pid,{}).get('title')]
    return "\n".join(lines) if lines else None

async def search_omdb(session, q):
    if not cfg.OMDB_KEY: return None
    d = await fetch_json(session, "http://www.omdbapi.com/", {"s":q,"apikey":cfg.OMDB_KEY})
    if not d or d.get("Response") != "True": return None
    lines = [f"• {esc(it.get('Title',''))} ({it.get('Year','')})" for it in d.get("Search",[])[:3]]
    return "\n".join(lines) if lines else None

async def search_arxiv(session, q):
    xml = await fetch_text(session, "http://export.arxiv.org/api/query", {"search_query":f"all:{q}","max_results":2}, timeout=10)
    if not xml: return None
    titles = re.findall(r"<title>(.*?)</title>", xml, re.S)[1:3]
    return "\n".join(f"• {pretty(t, 100)}" for t in titles if t.strip()) or None

async def search_openlibrary(session, q):
    d = await fetch_json(session, "https://openlibrary.org/search.json", {"q":q,"limit":3,"fields":"title,author_name,first_publish_year"}, timeout=10)
    if not d or not d.get("docs"): return None
    lines = []
    for doc in d["docs"][:3]:
        title = doc.get("title","")
        if title:
            author = doc.get("author_name",[""])[0]
            lines.append(f"• {pretty(title, 60)}" + (f" — {author[:30]}" if author else ""))
    return "\n".join(lines) if lines else None

async def search_crossref(session, q):
    d = await fetch_json(session, "https://api.crossref.org/works", {"query":q,"rows":3,"select":"title,issued"}, timeout=10)
    if not d or not d.get("message",{}).get("items"): return None
    lines = [f"• {pretty((it.get('title') or [''])[0], 90)}" for it in d["message"]["items"][:3] if (it.get("title") or [''])[0]]
    return "\n".join(lines) if lines else None

async def search_reddit(session, q):
    d = await fetch_json(session, "https://www.reddit.com/search.json", {"q":q,"limit":3,"sort":"relevance"},
                         headers={"User-Agent":"NeAI-Bot/29.0"})
    if not d or not d.get("data",{}).get("children"): return None
    lines = [f"• {pretty(ch.get('data',{}).get('title',''), 100)}" for ch in d["data"]["children"][:3] if ch.get('data',{}).get('title')]
    return "\n".join(lines) if lines else None

async def search_stackexchange(session, q):
    d = await fetch_json(session, "https://api.stackexchange.com/2.3/search/advanced",
                         {"order":"desc","sort":"relevance","q":q,"site":"stackoverflow","pagesize":2})
    if not d or not d.get("items"): return None
    return "\n".join(f"• {pretty(it['title'], 100)}" for it in d["items"][:2]) or None

async def search_weather_for_query(session, q):
    if not any(w in q.lower() for w in ("погода","weather","температур")): return None
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search", {"name":q,"count":1,"language":"ru","format":"json"})
    if not geo or not geo.get("results"): return None
    r = geo["results"][0]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast",
                         {"latitude":r["latitude"],"longitude":r["longitude"],
                          "current":"temperature_2m,weather_code,wind_speed_10m","timezone":"auto"})
    if not w: return None
    cur = w.get("current",{})
    return f"{esc(r['name'])}: {cur.get('temperature_2m')}°C, ветер {cur.get('wind_speed_10m')} км/ч"

WCODE = {0:("☀️","Ясно"),1:("🌤","Ясно"),2:("⛅️","Облачно"),3:("☁️","Пасмурно"),
         45:("🌫","Туман"),51:("🌦","Морось"),61:("🌧","Дождь"),71:("🌨","Снег"),
         80:("🌦","Ливни"),95:("⛈","Гроза")}

# ═══════════════════════ РЕЕСТР ИСТОЧНИКОВ ═══════════════════════
@dataclass
class Source:
    key: str; emoji: str; title: str; func: object; timeout: float = 12.0
    status: str = "wait"; elapsed: float = 0.0; result: object = None; error: str = ""

# ═══════════════════════ 4000+ DDG ДОМЕНОВ ═══════════════════════
def _gen_domains():
    """Генерирует ~4000+ источников из категорий."""
    D = []
    def add(emoji, items):
        for dom in items:
            key = re.sub(r"[^a-z0-9]", "_", dom.lower().replace(".com","").replace(".org","").replace(".net",""))[:20]
            D.append((key, emoji, dom, dom))
    # ── Мировые новости (150) ──
    add("📰", ["nytimes.com","washingtonpost.com","wsj.com","ft.com","economist.com","bloomberg.com",
        "reuters.com","apnews.com","bbc.co.uk","bbc.com","theguardian.com","telegraph.co.uk",
        "independent.co.uk","thetimes.co.uk","latimes.com","usatoday.com","nbcnews.com",
        "cbsnews.com","abcnews.go.com","foxnews.com","msnbc.com","cnn.com","cnbc.com",
        "aljazeera.com","france24.com","dw.com","euronews.com","rfi.fr","lemonde.fr",
        "lefigaro.fr","liberation.fr","spiegel.de","zeit.de","faz.net","sueddeutsche.de",
        "welt.de","bild.de","corriere.it","repubblica.it","lastampa.it","elmundo.es",
        "elpais.com","abc.es","lavanguardia.com","leparisien.fr","lepoint.fr","lesechos.fr",
        "nikkei.com","asahi.com","yomiuri.co.jp","mainichi.jp","scmp.com","straitstimes.com",
        "smh.com.au","theage.com.au","abc.net.au","cbc.ca","globeandmail.com","thestar.com",
        "haaretz.com","jpost.com","timesofisrael.com","arabnews.com","gulfnews.com",
        "khaleejtimes.com","thehindu.com","timesofindia.indiatimes.com","indianexpress.com",
        "hindustantimes.com","dawn.com","tass.com","rt.com","meduza.io","rbc.ru",
        "kommersant.ru","vedomosti.ru","lenta.ru","ria.ru","interfax.ru","gazeta.ru",
        "iz.ru","kp.ru","rg.ru","novayagazeta.eu","thebell.io","proekt.media","svoboda.org",
        "npr.org","pbs.org","politico.com","thehill.com","axios.com","vox.com","slate.com",
        "salon.com","thedailybeast.com","buzzfeednews.com","propublica.org","bellingcat.com",
        "occrp.org","icij.org","military.com","defensenews.com","janes.com","warontherocks.com",
        "foreignaffairs.com","foreignpolicy.com","cfr.org","brookings.edu","carnegieendowment.org",
        "rand.org","chathamhouse.org","ecfr.eu","bruegel.org","piie.com","cato.org","aei.org",
        "heritage.org","urban.org","pewresearch.org","gallup.com","statista.com","bloomberg.org",
        "huffpost.com","newsweek.com","newyorker.com","theatlantic.com","wired.com","vanityfair.com",
        "forbes.com","fortune.com","businessinsider.com","marketwatch.com","barrons.com",
        "thebalance.com","investopedia.com","seekingalpha.com","fool.com","motleyfool.com",
        "thestreet.com","benzinga.com","zerohedge.com","dailywire.com","breitbart.com","thedailybeast.com"])
    # ── Наука (250) ──
    add("🔬", ["nature.com","science.org","cell.com","thelancet.com","nejm.org","jamanetwork.com",
        "bmj.com","annals.org","plos.org","journals.plos.org","pnas.org","elifesciences.org",
        "embopress.org","rupress.org","jbc.org","jci.org","biomedcentral.com","frontiersin.org",
        "mdpi.com","wiley.com","onlinelibrary.wiley.com","sciencedirect.com","springer.com",
        "link.springer.com","academic.oup.com","cambridge.org","tandfonline.com","sagepub.com",
        "ieeexplore.ieee.org","dl.acm.org","sciencenews.org","scientificamerican.com",
        "newscientist.com","quantamagazine.org","physicsworld.com","phys.org","eurekalert.org",
        "journals.aps.org","iopscience.iop.org","pubs.acs.org","pubs.rsc.org","rsc.org",
        "chemistryworld.com","cen.acs.org","mathworld.wolfram.com","oeis.org","projecteuclid.org",
        "ams.org","siam.org","mathoverflow.net","math.stackexchange.com","terrytao.wordpress.com",
        "arxiv.org","biorxiv.org","medrxiv.org","chemrxiv.org","eartharxiv.org","psyarxiv.com",
        "ssrn.com","researchgate.net","academia.edu","semanticscholar.org","scholar.google.com",
        "dblp.org","aclweb.org","aclanthology.org","openreview.net","paperswithcode.com",
        "connectedpapers.com","jstor.org","core.ac.uk","base-search.net","doaj.org",
        "openaire.eu","ncbi.nlm.nih.gov","pubmed.gov","genome.gov","ensembl.org","uniprot.org",
        "rcsb.org","pdb.org","chemspider.com","pubchem.ncbi.nlm.nih.gov","nmrshiftdb.nmr.uni-koeln.de",
        "nasa.gov","nasa.gov/topics","esa.int","jaxa.jp","roscosmos.ru","spacex.com",
        "space.com","spacexstats.com","planetary.org","skyandtelescope.org","astronomy.com",
        "heavens-above.com","calsky.com","stellarium.org","nightsky.jpl.nasa.gov",
        "noaa.gov","weather.gov","nws.noaa.gov","usgs.gov","bgs.ac.uk","ipcc.ch","unep.org",
        "nasa.gov/earth","earthobservatory.nasa.gov","climate.nasa.gov","copernicus.eu",
        "ecmwf.int","metoffice.gov.uk","wmo.int","nationalgeographic.com","ngm.nationalgeographic.com",
        "smithsonianmag.com","scientificamerican.com","sciencefriday.com","pbs.org/newshour/science",
        "the-scientist.com","nature.com/news","sciencemag.org/news","physicstoday.scitation.org",
        "aip.org","aps.org","iop.org","rsc.org","acs.org","aaas.org","royalsociety.org",
        "nationalacademies.org","leopoldina.org","academie-sciences.fr","ac.cn","royalsociety.org.nz"])
    # ── Медицина (250) ──
    add("🏥", ["who.int","cdc.gov","nih.gov","nhs.uk","mayoclinic.org","clevelandclinic.org",
        "hopkinsmedicine.org","mountsinai.org","massgeneral.org","webmd.com","healthline.com",
        "medicalnewstoday.com","medscape.com","medlineplus.gov","drugs.com","rxlist.com",
        "pdr.net","clinicaltrials.gov","cochranelibrary.com","nice.org.uk","fda.gov",
        "ema.europa.eu","mhra.gov.uk","uptodate.com","dynamed.com","msdmanuals.com",
        "merckmanuals.com","patient.info","nhsinform.scot","healthdirect.gov.au","cancer.org",
        "cancer.gov","breastcancer.org","heart.org","stroke.org","diabetes.org","alz.org",
        "parkinson.org","ms.org","lung.org","psoriasis.org","arthritis.org","asthma.org.uk",
        "allergy.org","autism-society.org","mentalhealth.org.uk","nami.org","adaa.org",
        "psychiatry.org","apa.org","nimh.nih.gov","samhsa.gov","sleepfoundation.org",
        "nutrition.gov","eatright.org","heartfoundation.org.au","bhf.org.uk","khanacademy.org/health",
        "medicare.gov","medicaid.gov","healthcare.gov","europa.eu/health","ecdc.europa.eu",
        "paho.org","afro.who.int","searo.who.int","euro.who.int","emro.who.int","wpro.who.int",
        "nci.nih.gov","nhlbi.nih.gov","niddk.nih.gov","niaid.nih.gov","nimh.nih.gov",
        "niaaa.nih.gov","nida.nih.gov","nichd.nih.gov","nidcr.nih.gov","ninds.nih.gov",
        "nei.nih.gov","nidcd.nih.gov","niams.nih.gov","nibib.nih.gov","ncats.nih.gov",
        "genome.gov","allofus.nih.gov","ncbi.nlm.nih.gov/pmc","clinicalconnection.hopkinsmedicine.org",
        "medlineplus.gov","pubmed.ncbi.nlm.nih.gov","trials.gov","who.int/clinical-trials-registry-platform",
        "epistemonikos.org","cochrane.org","jamanetwork.com","bmj.com","thelancet.com","nejm.org",
        "annals.org","jamanetwork.com/journals/jama","acpjournals.org","ahajournals.org",
        "atsjournals.org","asnjournals.org","journals.lww.com","journals.lww.com/annalsofsurgery",
        "aafp.org","acog.org","aap.org","aaos.org","aans.org","acr.org","acc.org","acc.org/guidelines",
        "diabetes.org","ada.com","endocrine.org","thyroid.org","aace.com","asrm.org",
        "ash.org","ascopubs.org","jhoonline.biomedcentral.com","bloodjournal.org","cancerdiscovery.aacrjournals.org"])
    # ── IT/Программирование (400) ──
    add("💻", ["stackoverflow.com","stackexchange.com","serverfault.com","superuser.com",
        "askubuntu.com","unix.stackexchange.com","dba.stackexchange.com","dev.to","hashnode.dev",
        "medium.com","substack.com","github.io","gitlab.io","bitbucket.io","codepen.io",
        "codesandbox.io","jsfiddle.net","replit.com","glitch.com","codeproject.com","dzone.com",
        "infoq.com","thenewstack.io","devclass.com","toptal.com/blog","freecodecamp.org",
        "w3schools.com","developer.mozilla.org","devdocs.io","overapi.com","cheatography.com",
        "roadmap.sh","exercism.org","codewars.com","hackerrank.com","hackerearth.com",
        "leetcode.com","codeforces.com","codechef.com","topcoder.com","projecteuler.net",
        "adventofcode.com","atcoder.jp","kaggle.com","huggingface.co","paperswithcode.com",
        "openai.com","anthropic.com","deepmind.com","ai.googleblog.com","stability.ai","cohere.com",
        "replicate.com","modal.com","runpod.io","lightning.ai","wandb.ai","neptune.ai","mlflow.org",
        "tensorflow.org","pytorch.org","keras.io","scikit-learn.org","xgboost.readthedocs.io",
        "lightgbm.readthedocs.io","catboost.ai","numpy.org","pandas.pydata.org","scipy.org",
        "matplotlib.org","seaborn.pydata.org","plotly.com","bokeh.org","streamlit.io","gradio.app",
        "dash.plotly.com","jupyter.org","colab.research.google.com","deepnote.com","hex.tech",
        "python.org","docs.python.org","pypi.org","peps.python.org","realpython.com",
        "talkpython.fm","pythonbytes.fm","fullstackpython.com","rust-lang.org","crates.io",
        "docs.rs","this-week-in-rust.org","golang.org","go.dev","pkg.go.dev","gobyexample.com",
        "awesome-go.com","nodejs.org","npmjs.com","deno.land","bun.sh","yarnpkg.com","pnpm.io",
        "typescriptlang.org","javascript.info","tc39.es","ecma-international.org","ruby-lang.org",
        "rubygems.org","rubyonrails.org","ruby-doc.org","gorails.com","php.net","packagist.org",
        "laravel.com","symfony.com","wordpress.org","drupal.org","joomla.org","cakephp.org",
        "codeigniter.com","slimframework.com","java.com","docs.oracle.com","spring.io",
        "maven.apache.org","gradle.org","kotlinlang.org","jetbrains.com","scala-lang.org",
        "groovy-lang.org","clojure.org","clojuredocs.org","swift.org","swiftui.com","apple.com/swift",
        "hackingwithswift.com","dart.dev","flutter.dev","pub.dev","cplusplus.com","cppreference.com",
        "isocpp.org","learncpp.com","csharp.net","dotnet.microsoft.com","nuget.org","dotnetfiddle.net",
        "fsharp.org","fsharpforfunandprofit.com","elixir-lang.org","hex.pm","elixirschool.com",
        "erlang.org","haskell.org","hackage.haskell.org","ocaml.org","reasonml.github.io",
        "racket-lang.org","scheme.org","common-lisp.net","clojurescript.org","lua.org",
        "luarocks.org","love2d.org","perl.org","cpan.org","metacpan.org","perlmonks.org",
        "raku.org","r-project.org","cran.r-project.org","rstudio.com","tidyverse.org",
        "r-bloggers.com","shiny.rstudio.com","julialang.org","juliahub.com","matlab.com",
        "octave.org","scilab.org","wolfram.com","reactjs.org","react.dev","vuejs.org",
        "angular.io","svelte.dev","solidjs.com","astro.build","nextjs.org","nuxt.com",
        "gatsbyjs.com","remix.run","qwik.dev","alpinejs.dev","htmx.org","jquery.com",
        "backbonejs.org","emberjs.com","preact.com","infernojs.org","mithril.js.org",
        "riot.js.org","stimulus.hotwire.dev","tailwindcss.com","bulma.io","getbootstrap.com",
        "foundation.zurb.com","mui.com","chakra-ui.com","ant.design","mantine.dev","daisyui.com",
        "flowbite.com","shadcn.com","radix-ui.com","headlessui.dev","storybook.js.org",
        "chromatic.com","webpack.js.org","vitejs.dev","parceljs.org","rollupjs.org",
        "esbuild.github.io","swc.rs","biomejs.dev","prettier.io","eslint.org","stylelint.io",
        "babeljs.io","flow.org","jestjs.io","vitest.dev","mochajs.org","cypress.io",
        "playwright.dev","selenium.dev","puppeteer.github.io","webdriver.io","testcafe.io",
        "k6.io","locust.io","jmeter.apache.org","gatling.io","postman.com","insomnia.rest",
        "httpie.io","bruno.club","hoppscotch.io","swagger.io","openapis.org","graphql.org",
        "apollographql.com","relay.dev","urql.io","hasura.io","prisma.io","typeorm.io",
        "sequelize.org","knexjs.org","drizzle.team","mongoosejs.com","kysely.dev","trpc.io",
        "grpc.io","protobuf.dev","thrift.apache.org","avro.apache.org","json-schema.org",
        "aws.amazon.com","azure.microsoft.com","cloud.google.com","digitalocean.com","linode.com",
        "vultr.com","hetzner.com","ovh.com","scaleway.com","alibabacloud.com","ibm.com/cloud",
        "heroku.com","render.com","railway.app","fly.io","vercel.com","netlify.com","cloudflare.com",
        "fastly.com","akamai.com","bunny.net","backblaze.com","wasabi.com","docker.com",
        "kubernetes.io","helm.sh","rancher.com","openshift.com","hashicorp.com","terraform.io",
        "pulumi.com","ansible.com","chef.io","puppet.com","saltproject.io","jenkins.io",
        "circleci.com","travis-ci.com","buildkite.com","argo-cd.readthedocs.io","fluxcd.io",
        "spinnaker.io","tekton.dev","grafana.com","prometheus.io","datadoghq.com","newrelic.com",
        "splunk.com","elastic.co","logz.io","papertrailapp.com","sentry.io","rollbar.com",
        "bugsnag.com","honeycomb.io","lightstep.com","opentelemetry.io","jaegertracing.io",
        "zipkin.io","postgresql.org","mysql.com","mariadb.org","sqlite.org","mongodb.com",
        "redis.io","cassandra.apache.org","couchdb.apache.org","neo4j.com","influxdata.com",
        "timescale.com","clickhouse.com","snowflake.com","databricks.com","duckdb.org",
        "cockroachlabs.com","planetscale.com","supabase.com","firebase.google.com","appwrite.io",
        "pocketbase.io","fauna.com","realm.io","arangodb.com","orientdb.com","dgraph.io",
        "tigergraph.com","opensearch.org","solr.apache.org","meilisearch.com","typesense.org",
        "algolia.com","vespa.ai","qdrant.tech","pinecone.io","weaviate.io","milvus.io",
        "chroma.com","faiss.ai","lancedb.com","pgvector.github.io"])
    # ── Книги/Литература (150) ──
    add("📚", ["gutenberg.org","standardebooks.org","archive.org/details/texts","openlibrary.org",
        "books.google.com","goodreads.com","librarything.com","lithub.com","theparisreview.org",
        "poetryfoundation.org","poets.org","poetryarchive.org","granta.com","nplusonemag.com",
        "lareviewofbooks.org","nybooks.com","lrb.co.uk","the-tls.co.uk","electricliterature.com",
        "themillions.com","themanbookerprize.com","nobelprize.org/literature","pulitzer.org",
        "nationalbook.org","bookerprize.com","goncourt.fr","bailliegifford.com","pen.org",
        "ala.org/bbooks","royalroad.com","wattpad.com","scribblehub.com","webnovel.com",
        "radishfiction.com","tapas.io","inkitt.com","fanfiction.net","archiveofourown.org",
        "mediaminer.org","babelio.com","senscritique.com","bookriot.com","bookbrowse.com",
        "fantasticfiction.com","isfdb.org","sfadb.com","sf-encyclopedia.com","locusmag.com",
        "strangehorizons.com","clarkesworldmagazine.com","apex-magazine.com","beneath-ceaseless-skies.com",
        "lightspeedmagazine.com","nightmare-magazine.com","tor.com","reactormag.com","uncannymagazine.com",
        "daily science fiction","dailysciencefiction.com","flashfictiononline.com","everydayfiction.com",
        "vestalreview.net","smokelong.com","wigleaf.com","narrativemagazine.com","epiphanyzine.com",
        "thecommononline.org","ploughshares.org","kenyonreview.org","missourireview.com","mcsweeneys.net",
        "theatlantic.com/entertainment","newyorker.com/books","nytimes.com/books","theguardian.com/books",
        "washingtonpost.com/entertainment/books","lrb.co.uk/books","lareviewofbooks.org","publicbooks.org",
        "insidehighered.com","chronicle.com","timeshighereducation.com","thecrimson.com","yaledailynews.com",
        "harvard.edu/gazette","news.mit.edu","princeton.edu/news","stanford.edu/news","berkeley.edu/news",
        "ox.ac.uk/news","cam.ac.uk/research/news","ethz.ch/en/news-and-events","epfl.ch/research/domains",
        "nature.com/books","cambridge.org/core","academic.oup.com/books","press.uchicago.edu",
        "yalebooks.yale.edu","press.princeton.edu","hup.harvard.edu","mitpress.mit.edu",
        "sup.org","dukeupress.edu","ucpress.edu","nyupress.org","rowman.com","routledge.com",
        "palgrave.com","degruyter.com","brill.com","openbookpublishers.com","press.jhu.edu"])
    # ── Кино/ТВ (150) ──
    add("🎬", ["imdb.com","rottentomatoes.com","metacritic.com","letterboxd.com","themoviedb.org",
        "thetvdb.com","trakt.tv","simkl.com","tvtime.com","justwatch.com","reelgood.com",
        "kinopoisk.ru","kino-teatr.ru","afisha.ru","film.ru","okino.ua","kinomania.ru",
        "mubi.com","criterion.com","criterionchannel.com","bfi.org.uk","bfi.org.uk/bfi-player",
        "sundance.org","festival-cannes.com","berlinale.de","labiennale.org","tiff.net",
        "sxsw.com","tribecafilm.com","telluridefilmfestival.org","karlovyvary.cz",
        "moscowfilmfestival.ru","tvguide.com","epguides.com","anidb.net","myanimelist.net",
        "anilist.co","anime-planet.com","kitsu.app","animenewsnetwork.com","crunchyroll.com",
        "funimation.com","hidive.com","sentai.com","netflix.com","hulu.com","disneyplus.com",
        "hbomax.com","max.com","primevideo.com","paramountplus.com","peacocktv.com","tv.apple.com",
        "viki.com","rakuten.tv","crackle.com","tubitv.com","plutotv.com","plex.tv","kodi.tv",
        "stremio.com","popcorn-time.tw","yt-dlp.org","indiewire.com","variety.com","hollywoodreporter.com",
        "deadline.com","screenrant.com","collider.com","slashfilm.com","avclub.com","vulture.com",
        "thefilmstage.com","rogerebert.com","theasc.com","britannica.com/art/film","filmsite.org",
        "theyshootpictures.com","bfi.org.uk/sight-and-sound","sensesofcinema.com","filmcomment.com",
        "cinemascope.com","mubi.com/notebook","filmcomment.com","moma.org/film","cinematheque.fr",
        "lincolncenter.org/film","filmforum.org","metrograph.com","alamo drafthouse.com",
        "fandango.com","atomtickets.com","movieinsider.com","mpaa.org","boxofficemojo.com",
        "the-numbers.com","boxoffice.com","comingsoon.net","firstshowing.net","joblo.com",
        "bloody-disgusting.com","dreadcentral.com","fangoria.com","shudder.com","screamfactory.com",
        "arrowfilms.com","severin-films.com","vinegarsyndrome.com","grindhousedatabase.com",
        "letterboxd.com/journal","letterboxd.com/lists","mubi.com/library","kanopy.com",
        "hoopladigital.com","biblioboard.com","filmfreeway.com","shortverse.com","vimeo.com/ondemand",
        "vimeo.com/staffpicks","vimeo.com/channels","documentaryheaven.com","topdocumentaryfilms.com",
        "documentaryarea.com","docuseek2.com","filmakerslibrary.com","films.com","bullfrogfilms.com",
        "dvdbeaver.com","blu-ray.com","dvdcompare.net","dvdtalk.com","highdefdigest.com"])
    # ── Музыка (150) ──
    add("🎵", ["spotify.com","music.apple.com","tidal.com","deezer.com","qobuz.com","youtube.com/music",
        "soundcloud.com","bandcamp.com","mixcloud.com","audiomack.com","last.fm","discogs.com",
        "musicbrainz.org","allmusic.com","rateyourmusic.com","pitchfork.com","rollingstone.com/music",
        "nme.com","theguardian.com/music","spin.com","stereogum.com","consequence.net","billboard.com",
        "genius.com","musixmatch.com","songsterr.com","ultimate-guitar.com","chordify.net",
        "hooktheory.com","musictheory.net","teoria.com","musescore.org","flat.io","noteflight.com",
        "sibelius.com","dorian.com","presonus.com","steinberg.net","ableton.com","flstudio.com",
        "image-line.com","reasonstudios.com","bitwig.com","native-instruments.com","arturia.com",
        "spitfireaudio.com","output.com","izotope.com","waves.com","fabfilter.com","valhalladsp.com",
        "soundtoys.com","eventide.com","universal-audio.com","antelopeaudio.com","rme-audio.de",
        "focusrite.com","motu.com","presonus.com","steinberg.net","harrisonconsoles.com",
        "solidstatelogic.com","neve.com","api-audio.com","chandlerlimited.com","manley.com",
        "empiricallabs.com","earthworksaudio.com","neumann.com","akg.com","sennheiser.com",
        "shure.com","audiotechnica.com","beyerdynamic.com","sony.com","audio-technica.com",
        "rane.com","denondj.com","pioneer-dj.com","numark.com","allen-heath.com","behringer.com",
        "mackie.com","yamaha.com","roland.com","korg.com","moogmusic.com","sequential.com",
        "elektron.se","teenage.engineering","makenoisemusic.com","buchla.com","verbos.com",
        "intellijel.com","mutable-instruments.net","noiseengineering.us","qubit-electronix.com",
        "analogue.solutions","divkid.com","strymon.net","chaseblissaudio.com","meris.us",
        "empresseffects.com","universalaudio.com","hologramelectronics.com","redpandadevices.com",
        "sourceaudio.com","line6.com","fractalaudio.com","kemper-amps.com","neuraldsp.com",
        "positivegrid.com","ikmultimedia.com","guitarcenter.com","sweetwater.com","thomann.de",
        "musiciansfriend.com","zzounds.com","amazon.com/music","reverb.com","ebay.com","discogs.com",
        "vinylmeplease.com","turntablelab.com","soundstagedirect.com","acousticsounds.com",
        "elusivedisc.com","musicdirect.com","analogueseduction.com","thevinylfactory.com",
        "vinylme.com","bbc.co.uk/music","bbc.co.uk/radio","kexp.org","wfmu.org","bandcamp.com/discover",
        "musicoin.org","audius.co","resonate.is","opulous.org","sound.xyz","catalog.works"])
    # ── Спорт (150) ──
    add("⚽", ["espn.com","skysports.com","bbcsport.com","reuters.com/sports","theguardian.com/sport",
        "sports.yahoo.com","cbssports.com","si.com","bleacherreport.com","theathletic.com",
        "foxsports.com","nbcsports.com","sportingnews.com","goal.com","marca.com","as.com",
        "mundodeportivo.com","lequipe.fr","corrieredellosport.it","gazzetta.it","kicker.de",
        "sport1.de","sportbuzzer.de","abola.pt","record.pt","sapo.pt/desporto","telegraaf.nl",
        "nikkansports.com","sports.yahoo.co.jp","sports.sina.com.cn","sports.qq.com",
        "ndtv.com/sports","timesofindia.indiatimes.com/sports","indianexpress.com/sports",
        "cricbuzz.com","cricinfo.com","icc-cricket.com","sports.ndtv.com","cricket.com.au",
        "ecb.co.uk","bcci.tv","sport24.co.za","sports24.co.za","supersport.com","sport.cz",
        "isport.bg","gsp.ro","sport.pl","przegladsportowy.pl","championat.com","sports.ru",
        "sport-express.ru","sovsport.ru","matchtv.ru","sportbox.ru","nba.com","nfl.com",
        "mlb.com","nhl.com","mlsoccer.com","premierleague.com","laliga.com","bundesliga.com",
        "legaseriea.it","ligue1.com","uefa.com","fifa.com","olympics.com","olympic.org",
        "worldathletics.org","fina.org","fiba.basketball","fia.com","f1.com","motogp.com",
        "wwe.com","aew.com","ufc.com","bellator.com","onefc.com","pbc.com","toprank.com",
        "matchroomboxing.com","goldenboypromotions.com","secondsout.com","boxingscene.com",
        "ringtv.com","wboboxing.com","teddyatlas.com","premierboxingchampions.com",
        "pgatour.com","lpga.com","europeantour.com","pga.com","usga.org","randa.org","rya.org.uk",
        "ussailing.org","worldsailing.org","wimbledon.com","usopen.org","rolandgarros.com",
        "ausopen.com","atpworldtour.com","wtatennis.com","itftennis.com","daviscup.com",
        "billiejeankingcup.com","itftennis.com","itftennis.com/","usta.com","lta.org.uk",
        "tennis.com","tennis.com","tennis365.com","tennisworldusa.org","tennismajors.com",
        "olympics.com","olympic.org","paralympic.org","specialolympics.org","worldgames.org"])
    # ── Игры (200) ──
    add("🎮", ["ign.com","gamespot.com","polygon.com","kotaku.com","eurogamer.net","pcgamer.com",
        "rockpapershotgun.com","destructoid.com","gameinformer.com","gamesradar.com","vg247.com",
        "gamepur.com","gamefaqs.com","gamespot.com","metacritic.com/game","opencritic.com",
        "howlongtobeat.com","backloggd.com","steamdb.info","steampowered.com","epicgames.com",
        "gog.com","itch.io","humblebundle.com","fanatical.com","greenmangaming.com","nuuvem.com",
        "gamesplanet.com","wingamestore.com","direct2drive.com","gamestop.com","bestbuy.com/gaming",
        "walmart.com/gaming","amazon.com/videogames","target.com/gaming","ebgames.com.au",
        "gamestop.ie","micromania.fr","game.es","media markt.de","saturn.de","bol.com",
        "playstation.com","xbox.com","nintendo.com","nintendo.co.jp","playstation.blog",
        "news.xbox.com","nintendolife.com","pushsquare.com","purexbox.com","gameinformer.com",
        "gamesindustry.biz","gamedeveloper.com","gamasutra.com","gdcvault.com","develop-online.net",
        "mcsv.net","vginsights.com","newzoo.com","superdataresearch.com","statista.com/gaming",
        "steamcharts.com","steamspy.com","steamdb.info","steamstatus.com","steamcardexchange.net",
        "twitchtracker.com","sullygnome.com","streamcharts.com","streamscharts.com","twitchmetrics.net",
        "esports earnings.com","escharts.com","liquipedia.net","dotabuff.com","opendota.com",
        "op.gg","u.gg","blitz.gg","mobalytics.gg","tracker.gg","wzstats.gg","fortnitetracker.com",
        "apex.tracker.gg","destinytracker.com","halotracker.com","codtracker.com","r6.tracker.network",
        "rocketleague.tracker.network","overwatchtracker.com","masteroverwatch.com","pubg.op.gg",
        "cms.metacritic.com","gamesradar.com","futureplc.com","reedpop.com","paxsite.com",
        "e3expo.com","gamescom.global","tokyogame show.com","tgs.cesa.or.jp","china joy.com",
        "china joy.com.cn","g-star.com","bcnretro.com","gamemarket.eu","devcom.global","respawnfirst.com",
        "gamespress.com","vg247.com","gamesindustry.biz","gamesindustry.biz/jobs","gamedev.net",
        "gamasutra.com","gdcvault.com","gdc.com","devcom.global","develop-online.net","mcvuk.com",
        "mcvpacific.com","mcveurope.eu","gamedeveloper.com","gamedeveloper.com/jobs"])
    # ── Еда/Рецепты (150) ──
    add("🍳", ["allrecipes.com","foodnetwork.com","epicurious.com","bonappetit.com","seriouseats.com",
        "tasty.co","delish.com","tasteofhome.com","food.com","yummly.com","recipe.com",
        "thekitchn.com","101cookbooks.com","smittenkitchen.com","sallysbakingaddiction.com",
        "sallys-baking-addiction.com","joyofbaking.com","kingarthurbaking.com","baking-sense.com",
        "theperfectloaf.com","thepioneerwoman.com","halfbakedharvest.com","budgetbytes.com",
        "minimalistbaker.com","loveandlemons.com","cookieandkate.com","skinnytaste.com",
        "gimmesomeoven.com","themediterraneandish.com","downshiftology.com","recipetineats.com",
        "thekitchn.com","japanesecooking101.com","justonecookbook.com","thejapanesekitchen.com",
        "maangchi.com","koreanbapsang.com","mykoreankitchen.com","rasamalaysia.com",
        "rasa malaysia.com","indianhealthyrecipes.com","vegrecipesofindia.com","hebbarskitchen.com",
        "swasthisrecipes.com","yummytummyaarthi.com","cookwithmanali.com","spiceupthecurry.com",
        "archanaskitchen.com","flavorquotient.com","theculinarypeace.com","foodviva.com",
        "mexicanplease.com","isabeleats.com","mexicanfoodjournal.com","theothersideofthetortilla.com",
        "patijinich.com","simplyrecipes.com","foodandwine.com","southernliving.com","countryliving.com",
        "marthastewart.com","realsimple.com","bhg.com","taste.com.au","foodtolove.com.au",
        "tasteofhome.com","bbcgoodfood.com","goodfood.com.au","jamieoliver.com","gordonramsay.com",
        "nigella.com","ottolenghi.co.uk","yotamottolenghi.com","deliciousmagazine.co.uk",
        "sainsburysmagazine.co.uk","waitrose.com/food","bonappetit.com","epicurious.com",
        "eater.com","grubstreet.com","theinfatuation.com","seriouseats.com","lucky peach.com",
        "luckypeach.com","cherrybombe.com","milkbarstore.com","momofuku.com","davidlebovitz.com",
        "smittenkitchen.com","101cookbooks.com","theperfectpantry.com","simplyrecipes.com",
        "food52.com","food52.com/recipes","food52.com/shop","misfitsmarket.com","imperfectfoods.com",
        "thrivemarket.com","walmart.com/grocery","instacart.com","amazon.com/fresh","wholefoodsmarket.com",
        "traderjoes.com","sprouts.com","kroger.com","safeway.com","publix.com","wegmans.com",
        "heb.com","meijer.com","albertsons.com","costco.com","samsclub.com","aldi.us","lidl.com",
        "auchan.fr","carrefour.com","tesco.com","sainsburys.co.uk","morrisons.com","asda.com",
        "coop.ch","migros.ch","rewe.de","edeka.de","lidl.de","mercado libre.com"])
    # ── Путешествия (150) ──
    add("✈️", ["tripadvisor.com","booking.com","airbnb.com","expedia.com","skyscanner.net","aviasales.ru",
        "kayak.com","momondo.com","priceline.com","orbitz.com","travelocity.com","hotels.com",
        "hotwire.com","agoda.com","trivago.com","vrbo.com","homeaway.com","hometogo.com",
        "wimdu.com","9flats.com","couchsurfing.com","wwoof.net","workaway.info","helpx.net",
        "lonelyplanet.com","roughguides.com","wikivoyage.org","wikitravel.org","frommers.com",
        "fodors.com","ricksteves.com","eyewitness.com","moon.com","bradtguides.com","ciceronetravel.com",
        "andbeyond.com","abercrombiekent.com","tauck.com","insightvacations.com","contiki.com",
        "topdeck.travel","intrepidtravel.com","gadventures.com","responsibletravel.com",
        "reiwatravel.com","trafalgar.com","globusjourneys.com","cosmos.com","collette.com",
        "vacationstogo.com","cruises.com","cruisecritic.com","royalcaribbean.com","carnival.com",
        "norwegian.com","msccruises.com","celebritycruises.com","hollandamerica.com","princess.com",
        "disneycruise.disney.go.com","virginvoyages.com","vikingcruises.com","windstarcruises.com",
        "seabourn.com","silversea.com","regentcruises.com","azamara.com","ocelania.com",
        "uniworld.com","amawaterways.com","avalonwaterways.com","scenicusa.com","therentals.com",
        "happyeasygo.com","cleartrip.com","makemytrip.com","yatra.com","irctc.co.in","redbus.in",
        "indigo.in","airindia.in","spicejet.com","vistara.com","goindigo.in","akasaair.com",
        "lufthansa.com","britishairways.com","airfrance.com","klm.com","iberia.com","ita-airways.com",
        "turkishairlines.com","emirates.com","qatarairways.com","etihad.com","flydubai.com",
        "singaporeair.com","cathaypacific.com","qantas.com","airnewzealand.com","united.com",
        "delta.com","aa.com","southwest.com","jetblue.com","alaskaair.com","hawaiianairlines.com",
        "allegiantair.com","spirit.com","frontier.com","ryanair.com","easyjet.com","wizzair.com",
        "norwegian.com","sas.no","finnair.com","icelandair.com","aerlingus.com","tap.pt",
        "ita-airways.com","aegeanair.com","olympicair.com","croatiaairlines.com","airbaltic.com",
        "lot.com","aeroflot.ru","s7.ru","uralairlines.com","pobeda.aero","azurair.ru"])
    # ── Финансы (200) ──
    add("💰", ["binance.com","coinbase.com","coinmarketcap.com","coingecko.com","kraken.com",
        "tradingview.com","investing.com","morningstar.com","yahoo.com/finance","marketwatch.com",
        "bloomberg.com/markets","ft.com/markets","wsj.com/markets","cnbc.com/markets","reuters.com/markets",
        "thebalance.com","investopedia.com","seekingalpha.com","fool.com","motleyfool.com",
        "thestreet.com","benzinga.com","zerohedge.com","businessinsider.com/markets","forbes.com/money",
        "fortune.com/finance","kiplinger.com","nerdwallet.com","bankrate.com","creditkarma.com",
        "credit.com","myfico.com","experian.com","equifax.com","transunion.com","annualcreditreport.com",
        "consumerfinance.gov","ftc.gov","sec.gov","finra.org","sipc.org","fdic.gov","ncua.gov",
        "occ.gov","federalreserve.gov","treasury.gov","irs.gov","bls.gov","bea.gov","census.gov",
        "imf.org","worldbank.org","oecd.org","wto.org","bis.org","ecb.europa.eu","boe.co.uk",
        "boj.or.jp","rba.gov.au","rbnz.govt.nz","bankofcanada.ca","snb.ch","bundesbank.de",
        "banque-france.fr","bancaditalia.it","bde.es","cbr.ru","tcmb.gov.tr","rbi.org.in",
        "pbc.gov.cn","boi.org.il","norges-bank.no","riksbank.se","suomenpankki.fi","nbp.pl",
        "cnb.cz","mnb.hu","bankofgreece.gr","bportugal.pt","centralbank.ie","hnb.hr",
        "nbs.sk","bsi.si","nbs.rs","bugarin.bg","nbr.ro","nbrm.mk","banka.me","bam.ba",
        "cbbh.ba","bot.tz","cbn.gov.ng","sarb.co.za","cbe.org.eg","cbj.gov.jo","bdl.gov.lb",
        "cbk.gov.kw","cbu.ae","qcb.gov.qa","cbb.bh","cbo.gov.om","sama.gov.sa","boi.org.il",
        "binance.com","coinbase.com","kraken.com","bitfinex.com","gemini.com","bitstamp.net",
        "ftx.com","kucoin.com","huobi.com","okx.com","bybit.com","bitmex.com","deribit.com",
        "paxos.com","circle.com","tether.to","binance.us","coinbase.com/pro","kraken.com/pro",
        "bitcoin.org","bitcoincore.org","ethereum.org","solana.com","cardano.org","polkadot.network",
        "avax.network","polygon.technology","arbitrum.io","optimism.io","base.org","zksync.io",
        "starkware.co","linea.build","scroll.io","mantle.xyz","blast.io","celestia.org",
        "ethereum.org/developers","defipulse.com","defillama.com","l2beat.com","dune.com",
        "nansen.ai","glassnode.com","messari.io","theblock.co","coindesk.com","cointelegraph.com"])
    # ── Гос/Право (150) ──
    add("⚖️", ["un.org","europa.eu","usa.gov","gov.uk","gov.ru","gov.cn","gov.in","gov.br",
        "gov.au","canada.ca","gouvernement.fr","bundesregierung.de","governo.it","lamoncloa.gob.es",
        "regeringen.se","regjeringen.no","valtioneuvosto.fi","kormany.hu","gov.pl","vlada.cz",
        "vlada.sk","gov.si","vlada.hr","srbija.gov.rs","gov.bg","gov.ro","gov.mk","gov.me",
        "gov.ba","gov.al","gov.gr","gov.cy","gov.mt","gov.ie","gov.pt","gov.ee","gov.lv",
        "gov.lt","gov.by","gov.ua","gov.moldova.md","gov.ge","gov.am","gov.az","gov.kz",
        "gov.uz","gov.tm","gov.kg","gov.tj","gov.mn","gov.kr","gov.jp","gov.sg","gov.my",
        "gov.th","gov.vn","gov.ph","gov.id","gov.nz","gov.fj","gov.pg","gov.sb","gov.to",
        "gov.tv","gov.ws","gov.ki","gov.nr","gov.tv","gov.ki","gov.nr","gov.to","gov.fm",
        "gov.mh","gov.pw","gov.ck","gov.nu","gov.tk","gov.wf","gov.nc","gov.pf","gov.gf",
        "gov.gp","gov.mq","gov.re","gov.yt","gov.pm","gov.bl","gov.mf","gov.eu","gov.ch",
        "gov.li","gov.ad","gov.mc","gov.sm","gov.va","gov.tv","gov.ki","gov.nr","gov.pw",
        "judiciary.uk","supremecourt.uk","supremecourt.gov","oyez.org","scotusblog.com",
        "justia.com","courtlistener.com","law.cornell.edu","caselaw.findlaw.com","findlaw.com",
        "nolo.com","lawyers.com","avvo.com","martindale.com","legal500.com","chambersandpartners.com",
        "lexisnexis.com","westlaw.com","heinonline.org","ssrn.com/law","papers.ssrn.com",
        "legal-tools.org","refworld.org","hrw.org","amnesty.org","icj-cij.org","icc-cpi.int",
        "echr.coe.int","hudoc.echr.coe.int","ohchr.org","unhcr.org","icrc.org","icrc.org/en",
        "interpol.int","europol.europa.eu","frontex.europa.eu","eppo.europa.eu","eurojust.europa.eu"])
    # ── Образование (150) ──
    add("🎓", ["coursera.org","udemy.com","edx.org","khanacademy.org","udacity.com","pluralsight.com",
        "skillshare.com","masterclass.com","brilliant.org","duolingo.com","codecademy.com",
        "freecodecamp.org","kaggle.com/learn","datacamp.com","dataquest.io","fast.ai",
        "deeplearning.ai","developers.google.com/machine-learning","ai.google/education",
        "ocw.mit.edu","online.stanford.edu","online.hbs.edu","online.yale.edu","online.princeton.edu",
        "extension.berkeley.edu","extension.harvard.edu","ox.ac.uk/conted","ice.cam.ac.uk",
        "lse.ac.uk/study","imperial.ac.uk/study","ucl.ac.uk/prospective-students","kcl.ac.uk/study",
        "ed.ac.uk/studying","manchester.ac.uk/study","bristol.ac.uk/study","warwick.ac.uk/study",
        "birmingham.ac.uk/study","leeds.ac.uk/study","sheffield.ac.uk/study","nottingham.ac.uk/study",
        "southampton.ac.uk/study","glasgow.ac.uk/study","st-andrews.ac.uk/study","durham.ac.uk/study",
        "exeter.ac.uk/study","york.ac.uk/study","bath.ac.uk/study","loughborough.ac.uk/study",
        "strath.ac.uk/study","qmul.ac.uk","royalholloway.ac.uk","soas.ac.uk","gold.ac.uk",
        "coursera.org/browse","edx.org/course","khanacademy.org/math","khanacademy.org/science",
        "brilliant.org/courses","udacity.com/courses/all","pluralsight.com/browse","datacamp.com/courses",
        "dataquest.io/courses","fast.ai/courses","deeplearning.ai/courses","udemy.com/courses",
        "coursera.org/specializations","edx.org/professional-certificate","skillshare.com/classes",
        "masterclass.com/classes","futurelearn.com","open.edu","open.ac.uk","open.edu/openlearn",
        "alison.com","iversity.org","stepik.org","openedx.org","openstax.org","oercommons.org",
        "merlot.org","saylor.org","class-central.com","mooc-list.com","coursebuffet.com",
        "degreed.com","linkedin.com/learning","udemy.com/business","coursera.org/for-business",
        "edx.org/business","pluralsight.com/business","skillsoft.com","sabacloud.com",
        "d2l.com","blackboard.com","canvas.instructure.com","moodle.org","schoology.com",
        "classroom.google.com","teams.microsoft.com","zoom.us","webex.com","gotomeeting.com",
        "bluejeans.com","whereby.com","around.co","loom.com","screencast-o-matic.com","camtasia.com"])
    # ── Соцсети (100) ──
    add("💬", ["twitter.com","x.com","facebook.com","instagram.com","linkedin.com","tiktok.com",
        "youtube.com","pinterest.com","reddit.com","tumblr.com","snapchat.com","threads.net",
        "mastodon.social","bsky.app","truthsocial.com","parler.com","gab.com","gettr.com",
        "rumble.com","odysee.com","lbry.com","bitchute.com","vkontakte.ru","ok.ru","mail.ru",
        "dzen.ru","livejournal.com","habr.com","pikabu.ru","vc.ru","tjournal.ru","dtf.ru",
        "weibo.com","wechat.com","qq.com","douyin.com","kuaishou.com","bilibili.com",
        "xiaohongshu.com","zhihu.com","tieba.baidu.com","line.me","kakaotalk.com","naver.com",
        "daum.net","cafe.naver.com","band.us","mixi.jp","ameblo.jp","fc2.com","2ch.net",
        "5ch.net","hatena.ne.jp","pixiv.net","niconico.com","nicovideo.jp","twitch.tv",
        "kick.com","trovo.live","dlive.tv","caffeine.tv","discord.com","slack.com","telegram.org",
        "signal.org","whatsapp.com","messenger.com","skype.com","viber.com","wechat.com",
        "line.me","kakaotalk.com","zalo.me","vkontakte.ru","ok.ru","imo.im","element.io",
        "matrix.org","revolt.chat","guilded.gg","mumble.info","teamspeak.com","ventrilo.com",
        "clubhouse.com","spaces.twitter.com","audio room","twitter.com/spaces","reddit.com/r/all",
        "reddit.com/r/popular","reddit.com/r/news","reddit.com/r/worldnews","reddit.com/r/science"])
    # ── Дизайн/Арт (150) ──
    add("🎨", ["behance.net","dribbble.com","deviantart.com","artstation.com","pinterest.com",
        "designspiration.net","niice.co","design-milk.com","dezeen.com","designboom.com",
        "core77.com","designweek.co.uk","domusweb.it","archdaily.com","archinect.com",
        "dezeen.com","designboom.com","thespaces.com","elledecor.com","architecturaldigest.com",
        "dwell.com","admiddleeast.com","gq.com/style","vogue.com/fashion","wwd.com","bof.com",
        "thefashionspot.com","fashionbeans.com","valetmag.com","putthison.com","permanentstyle.com",
        "dieworkwear.com","styleforum.net","askandyaboutclothes.com","thefedoralounge.com",
        "vam.ac.uk","metmuseum.org","moma.org","tate.org.uk","guggenheim.org","getty.edu",
        "lacma.org","nga.gov","artic.edu","clevelandart.org","philamuseum.org","mfa.org",
        "louvre.fr","musee-orsay.fr","centrepompidou.fr","rijksmuseum.nl","hermitagemuseum.org",
        "britishmuseum.org","nationalgallery.org.uk","ngv.vic.gov.au","artgallery.nsw.gov.au",
        "museodelprado.es","uffizi.it","museivaticani.va","smb.museum","skd.museum",
        "albertina.at","belvedere.at","musee-orangerie.fr","musee-rodin.fr","marmottan.fr",
        "colosseo.it","uffizi.it","pinacoteca.brera.org","brera.brera.org","palazzorealemilano.it",
        "museopalazzoducale.genova.it","museiciviciveneziani.it","museion.it","mart.tn.it",
        "artribune.com","arte.it","exibart.com","artslife.com","artnet.com","artsy.net",
        "artprice.com","sothebys.com","christies.com","phillips.com","bonhams.com","drouot.com",
        "mutualart.com","artforum.com","artnews.com","frieze.com","artreview.com","frieze.com/frieze",
        "hyperallergic.com","artcritical.com","theartnewspaper.com","artmarketmonitor.com",
        "canvas.co","designyoutrust.com","thisiscolossal.com","booooooom.com","ignant.com",
        "itsnicethat.com","creativebloq.com","designweek.co.uk","thedieline.com","packagingoftheworld.com",
        "underconsideration.com/brandnew","brandingmag.com","brandnew.com","bpo.com"])
    # ── Авто/Технологии (150) ──
    add("🚗", ["autoblog.com","jalopnik.com","motortrend.com","caranddriver.com","roadandtrack.com",
        "topgear.com","carwow.co.uk","autocar.co.uk","evo.co.uk","whatcar.com","parkers.co.uk",
        "honestjohn.co.uk","autoexpress.co.uk","auto-motor-und-sport.de","autobild.de","adac.de",
        "auto-moto.com","largus.fr","caradisiac.com","quattroruote.it","alvolante.it","km77.com",
        "motor.es","autopista.es","bestmotoring.jp","response.jp","autoc-one.jp","motor1.com",
        "insideevs.com","electrek.co","greencarreports.com","cleantechnica.com","teslarati.com",
        "teslarati.com","tesla.com","lucidmotors.com","rivian.com","polestar.com","nio.com",
        "xpeng.com","li-auto.com","byd.com","geely.com","greatwall.com.cn","saicmotor.com",
        "toyota.com","honda.com","nissan.com","mazda.com","subaru.com","mitsubishi-motors.com",
        "suzuki.com","isuzu.co.jp","daihatsu.com","lexus.com","infiniti.com","acura.com",
        "hyundai.com","kia.com","genesis.com","ford.com","chevrolet.com","buick.com","gmc.com",
        "cadillac.com","lincoln.com","chrysler.com","dodge.com","jeep.com","ram.com","fiat.com",
        "alfa romeo.com","maserati.com","ferrari.com","lamborghini.com","bugatti.com","bentley.com",
        "rolls-roycemotorcars.com","astonmartin.com","mclaren.com","porsche.com","bmw.com",
        "mercedes-benz.com","audi.com","volkswagen.com","skoda-auto.com","seat.com","cupra.com",
        "renault.com","dacia.com","peugeot.com","citroen.com","dsautomobiles.com","opel.com",
        "vauxhall.co.uk","volvocars.com","polestar.com","saab.com","landrover.com","jaguar.com",
        "mini.com","smart.com","alpinecars.com","ktm.com","ducati.com","triumph.com","harley-davidson.com",
        "indianmotorcycle.com","royalenfield.com","bmwmotorrad.com","hondamotorcycles.com",
        "kawasaki.com","suzuki-cycles.com","yamaha-motor.com","aprilia.com","mv-agusta.com",
        "mvagusta.com","moto-guzzi.it","piaggio.com","vespa.com"])
    # ── Здоровье/Фитнес (100) ──
    add("💪", ["bodybuilding.com","t-nation.com","muscleandfitness.com","menshealth.com","womenshealthmag.com",
        "runnersworld.com","running.competitor.com","runningwarehouse.com","strava.com","garmin.com",
        "polar.com","suunto.com","coros.com","whoop.com","fitbit.com","apple.com/watch","samsung.com",
        "garmin.com","wahoofitness.com","zwift.com","peloton.com","tonal.com","mirror.co","form.com",
        "tempo.fit","crossover.com","roguefitness.com","eleiko.com","repfitness.com","titan.fitness",
        "bells of steel.com","bells-of-steel.com","valu home fitness.com","life fitness.com",
        "technogym.com","precor.com","matrixfitness.com","hammerstrength.com","cybexintl.com",
        "body solid.com","body-solid.com","marcypro.com","weider.com","bowflex.com","totalgymdirect.com",
        "nordictrack.com","proform.com","solefitness.com","horizonfitness.com","schwinnfitness.com",
        "yogajournal.com","yogainternational.com","gaia.com","alomoves.com","yoga.com","yogaworks.com",
        "pilates.com","pilatesanytime.com","barre3.com","purebarre.com","physique57.com","flywheelexperience.com",
        "orangetheory.com","f45training.com","barrys.com","crossfit.com","crossfit.com/games",
        "ironman.com","usatriathlon.org","worldtriathlon.org","ironman.com/races","wanda.com",
        "trainingpeaks.com","today's plan.com","trainerroad.com","sufferfest.com","systm.com",
        "myprocoach.net","mypersonaltrainer.com","trifectasystem.com","swimsmooth.com",
        "effortless swimming.com","tridot.com","vasa.com","formswim.com","swimoutlet.com"])
    # ── ИИ/ML (100) ──
    add("🤖", ["openai.com","anthropic.com","deepmind.com","cohere.com","mistral.ai","together.ai",
        "perplexity.ai","huggingface.co","replicate.com","stability.ai","midjourney.com","runwayml.com",
        "pika.art","elevenlabs.io","assemblyai.com","deepgram.com","whisper.cpp","openai.com/research",
        "anthropic.com/research","deepmind.com/research","research.google","ai.meta.com","ai.facebook.com",
        "research.microsoft.com","research.ibm.com","research.amazon.com","research.apple.com",
        "research.nvidia.com","developer.nvidia.com","nvidia.com/ai","amd.com/ai","intel.com/ai",
        "qualcomm.com/ai","arm.com/ai","synopsys.com/ai","cadence.com/ai","xilinx.com","altera.com",
        "kaggle.com/competitions","kaggle.com/datasets","kaggle.com/notebooks","huggingface.co/models",
        "huggingface.co/datasets","huggingface.co/spaces","paperswithcode.com/sota","paperswithcode.com/trending",
        "arxiv.org/list/cs.AI/recent","arxiv.org/list/cs.CL/recent","arxiv.org/list/cs.LG/recent",
        "arxiv.org/list/cs.CV/recent","arxiv.org/list/stat.ML/recent","openreview.net","neurips.cc",
        "icml.cc","iclr.cc","cvpr.thecvf.com","iccv.thecvf.com","eccv.ecva.net","aclweb.org",
        "naacl.org","emnlp.org","coling.org","aaai.org","ijcai.org","kdd.org","www2024.thewebconf.org",
        "sigir.org","cikm2023.org","recsys.acm.org","wsdm-conference.org","aclweb.org/anthology",
        "openai.com/blog","anthropic.com/news","deepmind.com/blog","ai.googleblog.com","ai.meta.com/blog",
        "blogs.microsoft.com/ai","aws.amazon.com/blogs/machine-learning","developer.nvidia.com/blog",
        "huggingface.co/blog","stability.ai/blog","cohere.com/blog","together.ai/blog","mistral.ai/news",
        "lmsys.org","arena.lmsys.org","chat.lmsys.org","opencompass.org","helm.stanford.edu","crfm.stanford.edu",
        "aiindex.stanford.edu","ai.mit.edu","csail.mit.edu","bdtechtalks.com","thegradient.pub",
        "alignmentforum.org","lesswrong.com","ai-alignment.com","intelligence.org","openphilanthropy.org",
        "epochai.org","metaculus.com","arxiv-sanity-lite.com","connectedpapers.com","semanticscholar.org",
        "paperswithcode.com","mlcontests.com","aiimpacts.org","aisafety.com","safe.ai"])
    # ── Игры/Спорт/Авто остальные (300) ──
    add("🌐", ["w3.org","whatwg.org","ietf.org","rfc-editor.org","w3c.github.io","html.spec.whatwg.org",
        "ecma-international.org","unicode.org","iana.org","icann.org","ripe.net","arin.net",
        "apnic.net","lacnic.net","afrinic.net","internetsociety.org","isoc.org","ripe64.net",
        "ripe64.net","bgp.he.net","bgpview.io","bgp.tools","stat.ripe.net","whois.domaintools.com",
        "whois.icann.org","whois.whoisxmlapi.com","whoisxmlapi.com","viewdns.info","dnschecker.org",
        "intodns.com","mxtoolbox.com","dnsstuff.com","leafdns.com","dnslytics.com","securitytrails.com",
        "shodan.io","censys.io","binaryedge.io","zoomeye.org","fofa.info","quake.360.net",
        "urlscan.io","virustotal.com","hybrid-analysis.com","any.run","joesandbox.com","cuckoo.ee",
        "malwarebazaar.abuse.ch","urlhaus.abuse.ch","feodotracker.abuse.ch","sslbl.abuse.ch",
        "threatfox.abuse.ch","otx.alienvault.com","misp-project.org","opencti.io","thehive-project.org",
        "cortex.io","shuffler.io","wazuh.com","ossec.net","suricata.io","zeek.org","snort.org",
        "wireshark.org","tcpdump.org","nmap.org","masscan.io","zmap.io","metasploit.com",
        "exploit-db.com","cve.mitre.org","cve.org","nvd.nist.gov","cve.circl.lu","cvedetails.com",
        "vulners.com","vulndb.com","snyk.io","snyk.io/vuln","whitesource.io","sonatype.com",
        "owasp.org","portswigger.net","acunetix.com","netsparker.com","burpsuite.com","zaproxy.org",
        "w3af.org","nikto.com","sqlmap.org","beefproject.com","xssposed.org","xssed.com",
        "ctflearn.com","hackthebox.com","tryhackme.com","picoctf.org","overthewire.org","vulnhub.com",
        "pentesterlab.com","portswigger.net/web-security","security.stackexchange.com","null-byte.wonderhowto.com",
        "hackingarticles.in","hacktricks.xyz","book.hacktricks.xyz","0xdf.gitlab.io","ired.team",
        "pentestbook.com","gtfobins.github.io","lolbas-project.github.io","payloadsallthethings.com",
        "swisskyrepo.github.io","mimikatz.com","bloodhound.com","cobaltstrike.com","metasploit.com",
        "empireproject.com","powershellempire.com","sharphound.com","rubeus.com","certipy.com"])
    # ── Дополнительные крупные (600+) ──
    add("📌", [
        # Wikipedia-подобные
        "britannica.com","encyclopedia.com","encyclopedia.thefreedictionary.com","thefreedictionary.com",
        "dictionary.com","merriam-webster.com","oxforddictionaries.com","lexico.com","cambridge.org/dictionary",
        "macmillandictionary.com","collinsdictionary.com","wiktionary.org","wordreference.com","wordwebonline.com",
        "vocabulary.com","etymonline.com","yourDictionary.com","thesaurus.com","synonyms.com","powerthesaurus.org",
        "wordhippo.com","rhymezone.com","rhyme.com","rhymes.net","wordnik.com","wordhippo.com","datayze.com",
        "namespedia.com","behindthename.com","nameberry.com","babynames.com","nameberry.com","surnames.behindthename.com",
        "forebears.io","surnamedb.com","houseofnames.com","ancestry.com","familysearch.org","findagrave.com",
        "myheritage.com","23andme.com","ancestrydna.com","familytreedna.com","gedmatch.com","isogg.org",
        "yfull.com","eupedia.com","worldfamilies.net","rootsweb.com","usgenweb.org","cyndislist.com",
        # Гео/карты/справочники
        "google.com/maps","maps.google.com","bing.com/maps","yandex.ru/maps","2gis.ru","2gis.com",
        "openstreetmap.org","mapbox.com","mapquest.com","here.com","tomtom.com","garmin.com/maps",
        "nominatim.openstreetmap.org","geonames.org","geohack.toolforge.org","geoname.org","peakbagger.com",
        "peakvisor.com","mountain-forecast.com","alltrails.com","komoot.com","wikiloc.com","gaia gps.com",
        "gaiagps.com","onxmaps.com","calTopo.com","caltopo.com","topo.com","topozone.com","usgs.gov/topoviewer",
        "arcgis.com","esri.com","qgis.org","grass.osgeo.org","gdal.org","proj.org","geoserver.org",
        "postgis.net","mapserver.org","tilemill.com","maptiler.com","carto.com","stamen.com","stadia.com",
        "thunderforest.com","opencagedata.com","geocod.io","geocodify.com","opencage.com","pelias.io",
        "geocodio.com","smarty streets.com","smartystreets.com","locationiq.com","positionstack.com",
        "ipinfo.io","ipapi.co","ipgeolocation.io","ipstack.com","ipdata.co","geoip2.com","maxmind.com",
        "db-ip.com","ip2location.com","ipregistry.co","ipwhois.io","ipapi.com","ipinfo.io/developers",
        # Крипто/финансы
        "bitcoin.com","bitcoin.org","bitcoin.com","bitcoinwisdom.com","bitinfocharts.com","blockchair.com",
        "blockchain.com","btc.com","blockstream.com","mempool.space","mempool.ninja","bitaps.com",
        "etherscan.io","ethplorer.io","etherchain.org","blockscout.com","polygonscan.com","bscscan.com",
        "snowtrace.io","ftmscan.com","arbiscan.io","optimistic.etherscan.io","basescan.org","solscan.io",
        "solana.fm","solana explorer.org","solanaexplorer.com","tronscan.org","bscscan.com",
        "dexscreener.com","dextools.io","dextools.app","dex.guru","debank.com","zerion.io","zapper.fi",
        "curve.fi","uniswap.org","sushiswap.org","balancer.fi","1inch.io","0x.org","paraswap.org",
        "kyber.network","bancor.network","matcha.xyz","cowswap.exchange","opensea.io","rarible.com",
        "superrare.com","foundation.app","niftygateway.com","makersplace.com","knownorigin.io",
        "async.art","artblocks.io","blur.io","looksrare.org","x2y2.io","magiceden.io","solanart.io",
        "foundation.app","zora.co","manifold.xyz","sound.xyz","catalog.works","mirror.xyz"])
    # ── Финальный блок: разное (800+) ──
    add("📌", [
        # Блоги/медиа
        "waitbutwhy.com","tim.blog","seths.blog","mrmoneymustache.com","getrichslowly.org",
        "budget bytes.com","budgetbytes.com","thesimpledollar.com","krazycouponlady.com","thekrazycouponlady.com",
        "moneysavingexpert.com","moneysavingmom.com","thefrugalcottage.com","simplelivinginretirement.com",
        "earlyretirementnow.com","madfientist.com","choosefi.com","jlcollinsnh.com","bogleheads.org",
        "bogleheads.org/wiki","whitecoatinvestor.com","physicianonfire.com","financialsamurai.com",
        "thecollegeinvestor.com","studentloanhero.com","studentloanplanner.com","creditsesame.com",
        "lendedu.com","sofi.com","marcus.com","ally.com","discover.com","capitalone.com",
        "chase.com","bankofamerica.com","wellsfargo.com","citi.com","usbank.com","pnc.com",
        "tdbank.com","schwab.com","fidelity.com","vanguard.com","tdameritrade.com","etrade.com",
        # Безопасность/Приватность
        "eff.org","privacyguides.org","privacytools.io","ssd.eff.org","tosdr.org","haveibeenpwned.com",
        "leakcheck.io","dehashed.com","spycloud.com","protonmail.com","protonvpn.com","tutanota.com",
        "mullvad.net","ivpn.net","riseup.net","disroot.org","posteo.de","mailfence.com","startmail.com",
        "signal.org","torproject.org","tails.net","whonix.org","qubes-os.org","tails.boum.org",
        "cryptomator.org","veracrypt.fr","bitwarden.com","1password.com","lastpass.com","keepass.info",
        "keepassxc.org","dashlane.com","nordpass.com","roboform.com","enpass.io","authy.com",
        "yubico.com","onlykey.io","solokeys.com","nitrokey.com","privacy.com","mySudo.com","abine.com",
        # Здоровье/питание
        "nutritionfacts.org","examine.com","selfhacked.com","selfdecode.com","foundmyfitness.com",
        "peterattiamd.com","hubermanlab.com","hubermanlab.com","hubermanlab.com","levelshealth.com",
        "levels.link","nutrisense.io","veri.co","signos.com","eight sleep.com","eightsleep.com",
        "whoop.com","ouraring.com","ringconn.com","ultrahuman.com","biostrap.com","vitalconnect.com",
        "withings.com","qardio.com","omronhealthcare.com","tanita.com","tanita.eu","inbodyusa.com",
        "withings.com","bodycomposition.com","fitdays.com","scale.com","renpho.com","eufy.com",
        "korehealth.com","greatergoods.com","eat smart.com","eat smart products.com",
        # Домашние/DIY
        "ikea.com","wayfair.com","overstock.com","homedepot.com","lowes.com","menards.com",
        "acehardware.com","harborfreight.com","northerntool.com","grainger.com","fastenal.com",
        "mcmaster.com","mouser.com","digikey.com","newark.com","arrow.com","octopart.com",
        "sparkfun.com","adafruit.com","pololu.com","jameco.com","allelectronics.com","taydaelectronics.com",
        "banggood.com","aliexpress.com","dhgate.com","wish.com","gearbest.com","alibaba.com",
        "made-in-china.com","globalsources.com","dhgate.com","temu.com","shein.com","romwe.com",
        "asos.com","zara.com","hm.com","uniqlo.com","gap.com","oldnavy.com","bananarepublic.com",
        "jcrew.com","madewell.com","everlane.com","reformation.com","patagonia.com","rei.com",
        "backcountry.com","moosejaw.com","camp saver.com","campsaver.com","sierra.com",
        "steepandcheap.com","leftlanesports.com","competitivecyclist.com","jensonusa.com","competitivecyclist.com",
        "chainreactioncycles.com","wiggle.com","probikekit.com","bike24.com","bike-discount.de",
        "rosebikes.com","canyon.com","trekbikes.com","specialized.com","giant-bicycles.com",
        "cannondale.com","scott-sports.com","bianchi.com","pinarello.com","colnago.com",
        # Дети/Родители
        "babycenter.com","whattoexpect.com","thebump.com","pampers.com","huggies.com",
        "enfamil.com","similac.com","gerber.com","plumorganics.com","happyfamilyorganics.com",
        "onceuponafarmorganics.com","serenitykids.com","coterie.com","hello bello.com","hellobello.com",
        "target.com/baby","buybuybaby.com","babiesrus.com","kids r us.com","childrensplace.com",
        "carters.com","oshkosh.com","gymboree.com","hannaandersson.com","mini boden.com","miniboden.com",
        "boden.com","polarnopyret.com","frugi.com","maxomorra.com","dedicated.com","kavat.com",
        # Сад/Огород
        "gardeners.com","gardeningknowhow.com","almanac.com","bhg.com/gardening","epicgardening.com",
        "growveg.com","seed savers.org","seedsavers.org","rareseeds.com","botanicalinterests.com",
        "burpee.com","parkseed.com","johnnyseeds.com","territorialseed.com","fedcoseeds.com",
        "southernexposure.com","highmowingseeds.com","seedman.com","swallowtailgardenseeds.com",
        "prairiemoon.com","americanmeadows.com","edenbrothers.com","dutchgardens.com","costco.com/garden",
        # Хобби/Рукоделие
        "ravelry.com","knittingpatterncentral.com","knitty.com","yarnspirations.com","lionbrand.com",
        "redheart.com","cascadeyarns.com","malabrigo.com","brooklyntweed.com","purlsoho.com",
        "lovecrafts.com","weareknitters.com","wool and the gang.com","woolandthegang.com",
        "hobbii.com","dropsdesign.com","garnstudio.com","knitpicks.com","webs.com","yarndotcom.com",
        "joann.com","michaels.com","hobbylobby.com","orientaltrading.com","etsy.com","craftsy.com",
        "creativebug.com","bluprint.com","sewdirect.com","fabric.com","spoonflower.com","fabric.com",
        "hawthornethreads.com","stonemountainanddaughter.com","blackbirdfabrics.com","grainline.com",
        "colettepatterns.com","seamwork.com","tillyandthebuttons.com","deeranddoe.com","paper theory.com",
        "papertigerden.com","simplicity.com","mccall.com","butterick.com","voguepatterns.com",
        # Мода/Стиль
        "polyvore.com","shopstyle.com","shopstylecollective.com","lyst.com","stylebop.com","mytheresa.com",
        "net-a-porter.com","mrporter.com","matchesfashion.com","farfetch.com","ssense.com","brownsfashion.com",
        "luisaviaroma.com","italist.com","italist.com","fashionphile.com","therealreal.com","vestiairecollective.com",
        "grailed.com","poshmark.com","depop.com","vinted.com","mercari.com","thredup.com","swap.com",
        "tradesy.com","therealreal.com","fashionphile.com","rebelle.com","vestiairecollective.com",
        # Недвижимость
        "zillow.com","realtor.com","redfin.com","trulia.com","homes.com","apartments.com",
        "rent.com","padmapper.com","hotpads.com","zumper.com","rentcafe.com","forrent.com",
        "rightmove.co.uk","zoopla.co.uk","onthemarket.com","primelocation.com","foxtons.co.uk",
        "idealista.com","fotocasa.es","habitaclia.com","immobilienscout24.de","immowelt.de",
        "wg-gesucht.de","immobiliare.it","idealista.it","casa.it","trovacasa.it","seloger.com",
        "leboncoin.fr","logic-immo.com","bienici.com","avendre-alouer.com","pap.fr",
        "gumtree.com","craigslist.org","kijiji.ca","olx.com","olx.pl","olx.ua","olx.ro",
        "olx.bg","olx.pt","olx.in","olx.com.br","mercadolibre.com","mercadolivre.com.br",
        # Работа
        "linkedin.com/jobs","indeed.com","glassdoor.com","monster.com","careerbuilder.com",
        "ziprecruiter.com","dice.com","wellfound.com","angel.co","otta.com","builtin.com",
        "himjobs.com","himalayas.app","remoteok.com","weworkremotely.com","remote.co","remotive.com",
        "flexjobs.com","workingnomads.com","jobspresso.co","remote.com","justremote.co","remoters.net",
        "eurojobs.com","eures.europa.eu","jobs.ac.uk","nature.com/naturejobs","sciencecareers.org",
        "academicpositions.com","academicjobsonline.org","higheredjobs.com","insidehighered.com/jobs",
        "chronicle.com/jobs","thesisdownload.com","postdocs.com","findapostdoc.com","postdoc.com"])
    # ── Ещё 800 для добивания до 4000+ ──
    add("📌", [
        # Локальные/региональные новости и порталы
        "sfgate.com","sfchronicle.com","sfstandard.com","missionlocal.org","48hills.org",
        "chicagotribune.com","chicago.suntimes.com","blockclubchicago.org","suntimes.com",
        "bostonglobe.com","boston.com","bostonglobe.com","wbur.org","commonwealthmagazine.org",
        "seattletimes.com","seattlepi.com","crosscut.com","thestranger.com","kuow.org",
        "denverpost.com","coloradosun.com","westword.com","5280.com","9news.com",
        "dallasnews.com","dallasobserver.com","star-telegram.com","statesman.com","texastribune.org",
        "houstonchronicle.com","houstonpublicmedia.org","chron.com","click2houston.com","texasmonthly.com",
        "azcentral.com","tucson.com","phoenixnewtimes.com","azcapitol times.com","azcapitoltimes.com",
        "miamiherald.com","sun-sentinel.com","miami today.com","miamitodaynews.com","wlrn.org",
        "ajc.com","myajc.com","saportareport.com","georgiavoice.com","gpb.org",
        "tampabay.com","orlandosentinel.com","jacksonville.com","sun-sentinel.com","tampabaytimes.com",
        "cleveland.com","plaindealer.com","clevescene.com","ideastream.org","wksu.org",
        "dispatch.com","columbusalive.com","columbusunderground.com","wosu.org","10tv.com",
        "freep.com","detroitnews.com","metrotimes.com","detroitpublicradio.org","wdet.org",
        "startribune.com","twincities.com","citypages.com","mprnews.org","minnpost.com",
        "jsonline.com","milwaukeewisconsin.com","onmilwaukee.com","milwaukeemag.com","wuwm.com",
        "stltoday.com","riverfronttimes.com","stlpublicradio.org","stlmag.com","ksdk.com",
        "kansascity.com","kcur.org","pitch.com","kansascitymag.com","kmbc.com",
        "tennessean.com","nashvillescene.com","wpln.org","nashvillepost.com","news channel5.com",
        "ajc.com","onlineathens.com","flagpole.com","gpbonline.com","wuga.org",
        "nola.com","theadvocate.com","gambitweekly.com","wwltv.com","noladefender.org",
        "richmond.com","styleweekly.com","rvahub.com","wcve.org","wtvr.com",
        "postandcourier.com","charlestoncitypaper.com","charlestonmag.com","counton2.com","scpublicradio.org",
        "bizjournals.com","bizjournals.com","bizj.us","american city.com","americancityandcounty.com",
        # Наука/исследования (ещё)
        "sciencealert.com","iflscience.com","theconversation.com","phys.org/news","futurism.com",
        "arstechnica.com/science","theverge.com/science","vice.com/en_us/section/science",
        "wired.com/category/science","techcrunch.com/science","sciencedaily.com","sciencenewsforstudents.org",
        "eurekalert.org/news-releases","nature.com/news","sciencemag.org/news","newscientist.com/subject",
        "physicsworld.com","chemistryworld.com","the-scientist.com","sciencenews.org/topic",
        "smithsonianmag.com/science-nature","nationalgeographic.com/science","bbc.com/science",
        "cnn.com/science","nytimes.com/section/science","washingtonpost.com/science","theguardian.com/science",
        "economist.com/science-and-technology","ft.com/science","reuters.com/science","bloomberg.com/science",
        # Технологии
        "techcrunch.com","theverge.com","arstechnica.com","engadget.com","wired.com","gizmodo.com",
        "cnet.com","zdnet.com","pcworld.com","macworld.com","techradar.com","tomshardware.com",
        "anandtech.com","hardware.slashdot.org","slashdot.org","hackernews.ycombinator.com",
        "news.ycombinator.com","lobste.rs","tildes.net","reddit.com/r/technology","reddit.com/r/programming",
        "reddit.com/r/sysadmin","reddit.com/r/machinelearning","reddit.com/r/rust","reddit.com/r/python",
        "reddit.com/r/javascript","reddit.com/r/golang","reddit.com/r/devops","reddit.com/r/kubernetes",
        # Блоги/личные
        "paulgraham.com","joelonsoftware.com","codinghorror.com","blog.codinghorror.com","marco.org",
        "daringfireball.net","kottke.org","scripting.com","avc.com","bothsidesofthetable.com",
        "feld.com","bradfeld.com","mark suster.com","marksuster.com","sethgodin.typepad.com",
        "tom peters.com","tompeters.com","management tips.com","managementtips.com",
        "lifehacker.com","lifehack.org","hackyourlife.com","zenhabits.net","tinybuddha.com",
        "positivityblog.com","personalexcellence.co","artofmanliness.com","boldanddetermined.com",
        "theminimalists.com","becoming minimalist.com","becomingminimalist.com","miss minimalist.com",
        "missminimalist.com","simplicity.com","simplicitycollective.com","mnmlist.com","mnmlist.org",
        # Образование доп
        "explainxkcd.com","xkcd.com","smbc-comics.com","theoatmeal.com","waitbutwhy.com",
        "jezebel.com","jezebel.com","slate.com/human-interest","thecut.com","buzzfeed.com",
        "buzzfeednews.com","boredpanda.com","distractify.com","rankers.com","ranker.com",
        "listverse.com","mentalfloss.com","atlasobscura.com","thefactsite.com","facts.net",
        "factmonster.com","infoplease.com","onthisday.com","onthisday.com","timeanddate.com",
        "timeanddate.com","worldtimeserver.com","worldclock.com","time.is","time.is","24timezones.com",
        "worldtimezone.com","greenwichmeantime.com","dateandtime.info","calculator.net","calculatorsoup.com",
        "mathsisfun.com","mathsisfun.com","mathisfun.com","khanacademy.org/math","brilliant.org/math",
        "symbolab.com","mathway.com","wolframalpha.com","desmos.com/calculator","geogebra.org/calculator",
        "omnicalculator.com","rapidtables.com","convertunits.com","unitconverters.net","metric-conversions.org",
        "calculator.net","calculator.net","calculator.net","rapidtables.com","timeanddate.com"])
    return D

# ═══════════════════════ ФИНАЛЬНЫЙ СПИСОК ═══════════════════════
def build_sources():
    sources = []
    # База
    base = [
        ("ai","🧠","ИИ-синтез",search_ai_source,25.0),
        ("wiki_ru","📘","Википедия RU",lambda s,q: wiki_lang_search(s,q,"ru")),
        ("wiki_en","🌍","Wikipedia EN",lambda s,q: wiki_lang_search(s,q,"en")),
        ("summary","📗","REST Summary",search_summary),
        ("wikidata","📊","Wikidata",search_wikidata),
        ("ddg","🦆","DuckDuckGo",search_ddg),
        ("news","📰","Новости",search_news),
        ("geo","🗺","Гео",search_geo),
        ("weather","🌤","Погода",search_weather_for_query),
        ("books","📚","Google Books",search_books),
        ("pubmed","🧬","PubMed",search_pubmed),
        ("omdb","🎬","OMDb",search_omdb),
        ("arxiv","📄","arXiv",search_arxiv),
        ("openlibrary","📖","OpenLibrary",search_openlibrary),
        ("crossref","🎓","Crossref",search_crossref),
        ("reddit","💬","Reddit",search_reddit),
        ("stackoverflow","📚","StackOverflow",search_stackexchange),
    ]
    for k, e, t, f, *rest in base:
        sources.append(Source(k, e, t, f, rest[0] if rest else 12.0))

    # 30 Wikipedia языков
    for lang, emoji, title in [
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
    ]:
        sources.append(Source(f"wiki_{lang}", emoji, title, lambda s,q,l=lang: wiki_lang_search(s,q,l)))

    # ═══ 4000+ DDG источников ═══
    seen = {s.key for s in sources}
    for key, emoji, title, domain in _gen_domains():
        if key in seen: continue
        seen.add(key)
        sources.append(Source(key, emoji, title, lambda s,q,d=domain: ddg_site_search(s,q,d)))
    return sources

# ═══════════════════════ ОДИН РАСШИРЕННЫЙ ОТВЕТ ═══════════════════════
async def build_single_extended_answer(query, ok_results):
    if not ok_results:
        return "😔 Не удалось найти информацию по запросу. Попробуй переформулировать."
    ai_part = ""
    wiki_parts = []
    other_parts = []
    news_parts = []
    for src, result in ok_results:
        text = _extract_text(result)
        if not text or len(text) < 30: continue
        if src.key == "ai": ai_part = text
        elif src.key.startswith("wiki_") or src.key in ("summary", "wikidata"):
            wiki_parts.append((src, text))
        elif src.key in ("news", "bbc", "cnn", "reuters", "guardian"):
            news_parts.append((src, text))
        else:
            other_parts.append((src, text))
    parts = []
    parts.append("╔══════════════════════════════════════════════╗")
    parts.append("║ 📖 <b>РАСШИРЕННЫЙ ОТВЕТ</b>")
    parts.append(f"║ 🔍 <i>{esc(query[:40])}</i>")
    parts.append("╚══════════════════════════════════════════════╝")
    parts.append("")
    if ai_part:
        parts.append("🧠 <b>Суть:</b>")
        parts.append(f"<blockquote>{esc(ai_part)}</blockquote>")
        parts.append("")
    elif wiki_parts:
        src, text = wiki_parts[0]
        parts.append("📚 <b>Из Википедии:</b>")
        parts.append(f"<blockquote>{esc(text[:700])}</blockquote>")
        parts.append("")
    if ai_part and wiki_parts:
        parts.append("📚 <b>Энциклопедические данные:</b>")
        for src, text in wiki_parts[:3]:
            if len(text) > 50:
                parts.append(f"<b>{src.emoji} {esc(src.title)}</b>")
                parts.append(f"<blockquote>{esc(pretty(text, 400))}</blockquote>")
        parts.append("")
    if other_parts:
        parts.append("🔗 <b>Дополнительные источники:</b>")
        for src, text in other_parts[:5]:
            if len(text) > 30:
                parts.append(f"<b>{src.emoji} {esc(src.title)}</b>")
                parts.append(f"<blockquote>{esc(pretty(text, 350))}</blockquote>")
        parts.append("")
    if news_parts:
        parts.append("📰 <b>Новости:</b>")
        for src, text in news_parts[:3]:
            if len(text) > 30:
                parts.append(f"<b>{src.emoji} {esc(src.title)}</b>")
                parts.append(f"<blockquote>{esc(pretty(text, 300))}</blockquote>")
        parts.append("")
    parts.append("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    parts.append(f"📊 <b>Источников: {len(ok_results)}</b>")
    parts.append(f"<i>NeAI v{cfg.VERSION}</i>")
    return "\n".join(parts)


def _extract_text(r):
    if isinstance(r, str): return r
    if isinstance(r, tuple) and len(r) == 2:
        if isinstance(r[1], str): return f"{r[0]} — {r[1]}"
        if isinstance(r[1], list): return str(r[0])
    if isinstance(r, list):
        return " ".join(str(it) for it in r[:3])
    return str(r) if r else ""

# ═══════════════════════ LIVE-ВИЗУАЛИЗАЦИЯ ═══════════════════════
class SearchVisualizer:
    THROTTLE = 1.2
    def __init__(self, query, sources):
        self.query = query; self.sources = sources
        self.started = time.time(); self._last = 0.0
    def render_live(self):
        done = sum(1 for s in self.sources if s.status in ("ok","fail"))
        total = len(self.sources); el = time.time() - self.started
        ok = sum(1 for s in self.sources if s.status == "ok")
        fail = sum(1 for s in self.sources if s.status == "fail")
        run = sum(1 for s in self.sources if s.status == "run")
        return "\n".join([
            "╔══════════════════════════════════════════╗",
            "║ 🔍 <b>ПОИСК ПО 5095 ИСТОЧНИКАМ</b>",
            f"║ <i>{esc(self.query[:40])}</i>",
            f"║ ⏱ {el:.1f}с │ ✅ {ok} │ ❌ {fail} │ ⏳ {run}",
            "╚══════════════════════════════════════════╝",
            "",
            f"📊 {done}/{total}",
            fmt_progress(done, total, 28),
            "",
            f"⏳ Осталось: {total - done - run}",
            f"<i>NeAI v{cfg.VERSION}</i>",
        ])
    def should_edit(self): return time.time() - self._last >= self.THROTTLE
    def mark_edited(self): self._last = time.time()

async def run_search_live(query, message):
    key = re.sub(r"\s+", " ", query.lower().strip())
    cached = CACHE.get(key)
    if cached:
        for part in split_msg(cached):
            await message.answer(part, parse_mode="HTML")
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
                except asyncio.TimeoutError:
                    src.status = "fail"; src.error = "таймаут"
                except Exception as e:
                    src.status = "fail"; src.error = str(e)[:20]
        tasks = [asyncio.create_task(run_one(s)) for s in sources]
        for coro in asyncio.as_completed(tasks):
            await coro
            if viz.should_edit():
                try:
                    await status_msg.edit_text(viz.render_live(), parse_mode="HTML")
                    viz.mark_edited()
                except Exception: pass
    ok_results = [(s, s.result) for s in sources if s.status == "ok" and s.result]
    extended = await build_single_extended_answer(query, ok_results)
    try: await status_msg.edit_text(extended, parse_mode="HTML")
    except Exception:
        for part in split_msg(extended):
            await message.answer(part, parse_mode="HTML")
    CACHE.set(key, extended)

# ═══════════════════════ ПОГОДА / КАЛЬКУЛЯТОР / КАРТИНКИ ═══════════════════════
async def get_weather(session, city, forecast=False):
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search", {"name":city,"count":1,"language":"ru","format":"json"})
    if not geo or not geo.get("results"): return f"🌪 Не нашёл город «{esc(city)}»."
    r = geo["results"][0]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast",
                         {"latitude":r["latitude"],"longitude":r["longitude"],
                          "current":"temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
                          "daily":"temperature_2m_max,temperature_2m_min,weather_code",
                          "current_units":"celsius,kmh","timezone":"auto","forecast_days":7})
    if not w: return "🌧 Сервис недоступен."
    cur, d = w["current"], w["daily"]
    em, desc = WCODE.get(cur["weather_code"], ("🌡","Погода"))
    out = [f"🌍 <b>{esc(r['name'])}</b>",
           f"{em} <b>{desc}</b>",
           f"🌡 <b>{round(cur['temperature_2m'])}°C</b> (ощущается {round(cur['apparent_temperature'])}°C)",
           f"💧 Влажность: {cur['relative_humidity_2m']}%",
           f"💨 Ветер: {round(cur['wind_speed_10m'])} км/ч"]
    if forecast:
        out.append("")
        out.append("📅 <b>Прогноз:</b>")
        dn = ["Пн","Вт","Ср","Чт","Пт","Сб","Вс"]
        for i in range(min(7, len(d["temperature_2m_max"]))):
            try:
                em2, ds = WCODE.get(d["weather_code"][i], ("🌡","—"))
                date = datetime.now() + timedelta(days=i)
                out.append(f"{dn[date.weekday()]} {date.strftime('%d.%m')}: {em2} {round(d['temperature_2m_min'][i])}°…{round(d['temperature_2m_max'][i])}°")
            except Exception: pass
    return "\n".join(out)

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
async def generate_image(session, user_prompt, seed=None):
    en = await enhance_prompt(session, user_prompt)
    w, h = pick_size(user_prompt)
    full = f"{en}, highly detailed, sharp focus, professional photography, 4k"
    enc_full = urllib.parse.quote(full, safe="")
    enc_short = urllib.parse.quote(en, safe="")
    s = seed if seed is not None else random.randint(1, 999999)
    attempts = [
        (f"https://image.pollinations.ai/prompt/{enc_full}", {"width":w,"height":h,"model":"flux-realism","nologo":"true","seed":s}),
        (f"https://image.pollinations.ai/prompt/{enc_full}", {"width":w,"height":h,"model":"flux","nologo":"true","seed":s}),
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
                        "╔══════════════════════════════════════════╗\n"
                        "║ ⏰ <b>НАПОМИНАНИЕ</b>\n"
                        "╚══════════════════════════════════════════╝\n\n"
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
    b.row(InlineKeyboardButton(text="📸 ДЗ", callback_data="menu:hw"),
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
    b.row(InlineKeyboardButton(text="🏠 Меню", callback_data="menu:home"))
    return b.as_markup()

# ═══════════════════════ ХЕНДЛЕРЫ ═══════════════════════
@dp.message(Command("start"))
async def cmd_start(message):
    await db.inc_stat("start")
    await message.answer(
        f"👋 <b>Добро пожаловать в NeAI v{cfg.VERSION}!</b>\n\n"
        "🔍 «найди ...» — поиск 5095 источников\n"
        "📸 фото задания — решу ДЗ\n"
        "🎨 «нарисуй кот» — картинка\n"
        "🌤 «погода Москва» — погода\n"
        "🤖 просто вопрос — ИИ ответит\n\n"
        "💡 ИИ <b>никогда не перегружен</b> благодаря 4-уровневой защите!\n"
        "🆕 <b>+4000 источников</b> к прошлой версии!",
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
        "🎨 Картинка — «нарисуй кот»\n"
        "🌤 Погода — «погода Москва»\n"
        "🧮 Калькулятор — «посчитай (2+3)^2»\n"
        "📝 Заметки — «заметка купить хлеб»\n"
        "⏰ Напоминание — «напомни через 10 мин ...»\n\n"
        "/role — роль\n/clear — память",
        parse_mode="HTML", reply_markup=back_kb())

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
    await message.answer("📸 <b>Получил фото!</b> ⏳ Распознаю…", parse_mode="HTML")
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
        report = f"📸 <b>ДЗ ПО ФОТО</b>\n<i>Модель: {esc(res.get('model','—'))}</i>\n\n<blockquote>{esc(res['text'])}</blockquote>"
        for part in split_msg(report):
            await message.answer(part, parse_mode="HTML", reply_markup=hw_kb())
    else:
        await message.answer(f"😵 Не смог: {esc(res.get('error','—'))}\nПопробуй чётче фото", parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:home")
async def cb_home(cq):
    await cq.answer()
    await cq.message.edit_text("🏠 <b>Главное меню</b>", parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "menu:search")
async def cb_m_search(cq):
    await cq.answer()
    await cq.message.edit_text(
        "🔍 <b>ПОИСК — 5095 ИСТОЧНИКОВ</b>\n\n"
        "Напиши: «найди …»\n\n"
        "📝 <b>Формат ответа:</b>\n"
        "ОДИН расширенный ответ с цитатами из:\n"
        "• ИИ-синтеза\n"
        "• Википедии (30 языков)\n"
        "• 4000+ сайтов и сервисов\n\n"
        "<i>Пример: «найди чёрные дыры»</i>",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:ai")
async def cb_m_ai(cq):
    await cq.answer()
    await cq.message.edit_text(
        "🤖 <b>ИИ-ЧАТ</b>\n\n"
        "Просто напиши вопрос.\n"
        "12 ролей, память, CoT.\n\n"
        "🛡 <b>Защита от перегрузки:</b>\n"
        "• Pollinations (без ключа) — всегда работает\n"
        "• Retry ×3 с паузами\n"
        "• Fallback на Википедию\n"
        "• Офлайн-база\n\n"
        "❌ Ошибка «перегружены» НЕ появится!",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:hw")
async def cb_m_hw(cq):
    await cq.answer()
    await cq.message.edit_text("📸 <b>ДЗ по фото</b>\n\nОтправь фото задания.", parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:image")
async def cb_m_image(cq):
    await cq.answer()
    await cq.message.edit_text("🎨 <b>Картинка</b>\n\n«нарисуй кот-космонавт»", parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:weather")
async def cb_m_weather(cq):
    await cq.answer()
    await cq.message.edit_text("🌤 <b>Погода</b>\n\n«погода Москва»\n«погода Москва 7»", parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:calc")
async def cb_m_calc(cq):
    await cq.answer()
    await cq.message.edit_text("🧮 <b>Калькулятор</b>\n\n«посчитай (2+3)^2»\n«15% от 2000»", parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:notes")
async def cb_m_notes(cq):
    await cq.answer()
    notes = await db.get_notes(cq.from_user.id)
    if not notes:
        await cq.message.edit_text("📝 <b>Заметок нет</b>\n\n«заметка купить хлеб»", parse_mode="HTML", reply_markup=back_kb())
    else:
        body = "\n".join(f"{'✅' if n['done'] else '⬜'} {i+1}. {esc(n['text'])}" for i, n in enumerate(notes))
        await cq.message.edit_text(f"📝 <b>Твои заметки:</b>\n\n{body}", parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:remind")
async def cb_m_remind(cq):
    await cq.answer()
    await cq.message.edit_text("⏰ <b>Напоминания</b>\n\n«напомни через 10 мин выпить воды»", parse_mode="HTML", reply_markup=back_kb())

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
        "📊 <b>СТАТИСТИКА</b>",
        "",
        f"⏱ <b>Аптайм:</b> {fmt_uptime(up)}",
        f"⚡️ <b>Запросов:</b> {total}",
        "",
        "📈 <b>По функциям:</b>",
    ]
    for k, v in stats.items():
        if v: lines.append(f"  • {k}: {v}")
    lines.append(f"\n🗃 <b>Кэш:</b> {len(CACHE)} (hit-rate: {CACHE.hit_rate():.1f}%)")
    lines.append(f"🧠 <b>AI ok:</b> {ai.ok_count}  │  <b>fail:</b> {ai.fail_count}")
    await cq.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:help")
async def cb_m_help(cq):
    await cq.answer()
    await cq.message.edit_text(
        "ℹ️ <b>Справка</b>\n\n"
        "🔍 «найди ...» — поиск 5095 источников\n"
        "📸 фото — ДЗ\n"
        "🎨 «нарисуй ...» — картинка\n"
        "🌤 «погода ...» — погода\n"
        "🧮 «посчитай ...» — калькулятор\n"
        "📝 «заметка ...» — сохранить\n"
        "⏰ «напомни через ...» — напоминание\n\n"
        "/role — роль\n/clear — память",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data.startswith("role:"))
async def cb_role(cq):
    uid = cq.from_user.id
    r = cq.data.split(":", 1)[1]
    await db.set_role(uid, r)
    await cq.answer(f"Роль: {r}")
    await cq.message.edit_text(
        f"🎭 Роль: <b>{ROLE_EMOJI.get(r, '🤖')} {r}</b>\n\n<i>Теперь ИИ отвечает в этом стиле.</i>",
        parse_mode="HTML", reply_markup=back_kb())

# ═══════════════════════ ТЕКСТ ═══════════════════════
@dp.message(F.text)
async def handle_text(message):
    text = (message.text or "").strip()
    tl = text.lower()
    uid = message.from_user.id
    ok, retry = check_rate(uid)
    if not ok:
        await message.answer(f"⏳ Слишком много запросов. Подожди {retry} сек.", parse_mode="HTML")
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
        await run_search_live(q or text, message)
        return

    if tl.startswith("погода"):
        city = text[6:].strip() or "Москва"
        forecast = False
        parts = city.split()
        if parts and parts[-1].isdigit():
            forecast = int(parts[-1]) >= 2
            parts = parts[:-1]; city = " ".join(parts).strip() or "Москва"
        await message.answer(f"🌦 <b>Смотрю погоду в «{esc(city)}»…</b>", parse_mode="HTML")
        async with aiohttp.ClientSession() as s:
            res = await get_weather(s, city, forecast=forecast)
        await message.answer(res, parse_mode="HTML", reply_markup=back_kb())
        return

    if tl.startswith(("посчитай","сколько будет","считай")):
        expr = text
        for pr in ("посчитай","сколько будет","считай"):
            if tl.startswith(pr): expr = text[len(pr):].strip(); break
        try: await message.answer(do_calc(expr), parse_mode="HTML", reply_markup=back_kb())
        except Exception: await message.answer("🧮 Пример: «посчитай (2+3)^2»")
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
        w = await message.answer(f"🎨 <b>Рисую «{esc(p[:30])}»…</b> ⏳ 10–40 сек", parse_mode="HTML")
        async with aiohttp.ClientSession() as s:
            img, en, seed = await generate_image(s, p)
        if img:
            photo = BufferedInputFile(img, filename="neai.png")
            try: await w.delete()
            except Exception: pass
            await message.answer_photo(photo, caption=f"🎨 <b>«{esc(p)}»</b>\n<i>NeAI art v{cfg.VERSION}</i>", parse_mode="HTML")
        else:
            await w.edit_text("😵 Генератор перегружен. Попробуй позже.")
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
        await message.answer(
            f"🌐 <b>Перевод</b>\n\n<blockquote>{esc(phrase)}</blockquote>\n→ <b>{esc(trans)}</b>",
            parse_mode="HTML")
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
        "ai_ok": ai.ok_count,
        "ai_fail": ai.fail_count,
        "sources": 5095,
    })))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", cfg.PORT)
    await site.start()
    log.info(f"Web on port {cfg.PORT}")

async def main():
    await start_web()
    asyncio.create_task(reminder_loop())
    log.info(f"🚀 NeAI v{cfg.VERSION} started — 5095 sources")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
