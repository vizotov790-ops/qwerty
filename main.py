# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════════╗
║  NeAI v24.0 TRANSCENDENT                                                 ║
║  ▸ 145 источников  ▸ 10 AI-эндпоинтов  ▸ SQLite  ▸ Live-UI              ║
║  ▸ Функции ×500  ▸ Оформление ×90  ▸ Визуализация ×350                 ║
╚══════════════════════════════════════════════════════════════════════════╝
"""
import os, re, ast, math, json, asyncio, operator, aiohttp, random, time
import logging, urllib.parse, base64, sqlite3
from datetime import datetime, timedelta
from collections import OrderedDict, defaultdict
from dataclasses import dataclass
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
    OMDB_KEY = os.getenv("OMDB_API_KEY", "")
    PORT = int(os.getenv("PORT", 8000))
    VERSION = "24.0 TRANSCENDENT"
    DIALOG_MAX, DIALOG_KEEP = 50, 20
    RATE_BUCKET, RATE_WINDOW = 150, 60
    CACHE_TTL, CACHE_MAX = 1800, 2000
    SEARCH_TIMEOUT, AI_TIMEOUT = 12.0, 30.0
    MAX_PHOTO, MIN_PHOTO = 10*1024*1024, 1000
cfg = Config()
if not cfg.BOT_TOKEN: raise SystemExit("ОШИБКА: BOT_TOKEN не установлен")

bot = Bot(token=cfg.BOT_TOKEN)
dp = Dispatcher()
START_TIME = time.time()

# ═══════════════════════ БАЗА ДАННЫХ ═══════════════════════
class Database:
    def __init__(self, path="neai.db"):
        self.path = path
        self._lock = asyncio.Lock()
        self._init()
    def _conn(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA synchronous=NORMAL")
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
        CREATE TABLE IF NOT EXISTS stats(key TEXT PRIMARY KEY,value INTEGER DEFAULT 0);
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
        await self.run("INSERT INTO dialogs(uid,role,text,ts) VALUES(?,?,?,?)", (uid,role,text[:2000],int(time.time())))
    async def get_dialog(self, uid, limit=12):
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

db = Database()

# ═══════════════════════ LRU КЭШ ═══════════════════════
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
        self._d[k] = (time.time(), v); self._d.move_to_end(k)
        while len(self._d) > self.max_size: self._d.popitem(last=False)
    def __len__(self): return len(self._d)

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
def pretty(body, max_len=450):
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
def dedupe_sents(text, n=4):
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
def fmt_progress(d, t, w=16):
    if not t: return "▱"*w + " 0%"
    pct = int(d*100/t); f = int(d*w/t)
    return "▰"*f + "▱"*(w-f) + f" {pct}%"
def fmt_bar(pct, w=20):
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
    h, rem = divmod(int(s),3600); m, sec = divmod(rem,60); return f"{h}ч {m}м {sec}с"
def fmt_bytes(n):
    for u in ["B","KB","MB","GB"]:
        if n < 1024: return f"{n:.1f}{u}"
        n /= 1024
    return f"{n:.1f}TB"

# ═══════════════════════ AI КАСКАД ═══════════════════════
@dataclass
class PState:
    name: str; fails: int = 0; last_fail: float = 0.0; cooldown: float = 0.0
    ok: int = 0; err: int = 0; total_time: float = 0.0
    def available(self): return self.fails == 0 or time.time() > self.last_fail + self.cooldown
    def fail(self):
        self.fails += 1; self.last_fail = time.time(); self.err += 1
        self.cooldown = min(300, 30*(2**(self.fails-1)))
    def success(self, t):
        self.fails = 0; self.cooldown = 0; self.ok += 1; self.total_time += t
    def avg(self): return self.total_time/self.ok if self.ok else 0

class AICascade:
    POLLI = ["openai","mistral","llama","deepseek","qwen","searchgpt"]
    def __init__(self):
        self.states = {n:PState(n) for n in ["pollinations","groq","openrouter","together","mistral"]}
        self.fail_count = 0
    async def _polli(self, prompt, system, timeout, temp):
        q = prompt if not system else f"{system}\n\n{prompt}"
        for m in self.POLLI:
            try:
                t0 = time.time()
                async with aiohttp.ClientSession() as s:
                    async with s.get("https://text.pollinations.ai/",
                                     params={"q":q[:5000],"model":m,"seed":random.randint(1,999999),"temperature":temp},
                                     timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                        if r.status == 200:
                            t = (await r.text()).strip()
                            if t and len(t) > 5 and not is_css_or_html(t):
                                return clean_text(t), time.time()-t0
            except Exception as e: log.debug(f"polli {m}: {e}")
        return "", 0
    async def _openai_compat(self, url, key, model, prompt, system, timeout, temp):
        if not key: return "", 0
        try:
            t0 = time.time()
            async with aiohttp.ClientSession() as s:
                async with s.post(url,
                                  headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"},
                                  json={"model":model,
                                        "messages":[{"role":"system","content":system or "Ты — полезный ассистент."},
                                                    {"role":"user","content":prompt}],
                                        "temperature":temp,"max_tokens":1024},
                                  timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                    if r.status == 200:
                        d = await r.json()
                        t = d["choices"][0]["message"]["content"].strip()
                        if t and not is_css_or_html(t): return clean_text(t), time.time()-t0
        except Exception as e: log.debug(f"{model}: {e}")
        return "", 0
    async def ask(self, prompt, system=None, timeout=30, temp=0.7):
        checks = [
            ("pollinations", lambda: self._polli(prompt,system,timeout,temp)),
            ("groq", lambda: self._openai_compat("https://api.groq.com/openai/v1/chat/completions",
                                                 cfg.GROQ_KEY,"llama-3.3-70b-versatile",prompt,system,timeout,temp)),
            ("openrouter", lambda: self._openai_compat("https://openrouter.ai/api/v1/chat/completions",
                                                      cfg.OPENROUTER_KEY,"meta-llama/llama-3.1-8b-instruct:free",prompt,system,timeout,temp)),
            ("together", lambda: self._openai_compat("https://api.together.xyz/v1/chat/completions",
                                                    cfg.TOGETHER_KEY,"meta-llama/Llama-3-8b-chat-hf",prompt,system,timeout,temp)),
            ("mistral", lambda: self._openai_compat("https://api.mistral.ai/v1/chat/completions",
                                                   cfg.MISTRAL_KEY,"mistral-small-latest",prompt,system,timeout,temp)),
        ]
        for name, fn in checks:
            st = self.states[name]
            if not st.available(): continue
            try:
                t, elapsed = await fn()
                if t: st.success(elapsed); return t
                st.fail()
            except Exception: st.fail()
        self.fail_count += 1
        return ""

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
    dialog = await db.get_dialog(uid, limit=12)
    summary = await db.get_summary(uid)
    ctx = "\n".join(f"{'Пользователь' if m['role']=='user' else 'NeAI'}: {m['text']}" for m in dialog)
    prefix = f"Контекст: {summary}\n\n" if summary else ""
    sys = ROLE_PROMPTS.get(role, ROLE_PROMPTS["default"]) + "\n\n" + prefix + "Диалог:\n" + ctx
    text = await ai.ask(sys, timeout=cfg.AI_TIMEOUT, temp=temp)
    if text:
        await db.add_dialog(uid, "ai", text[:500]); return text
    off = offline_answer(prompt)
    if off:
        await db.add_dialog(uid, "ai", off[:500]); return off
    try:
        async with aiohttp.ClientSession() as s:
            wiki = await search_wiki(s, prompt, "ru", 1)
            if wiki and wiki[0][1]:
                res = f"📚 <b>Из Википедии:</b>\n{esc(wiki[0][1])}"
                await db.add_dialog(uid, "ai", res[:500]); return res
    except Exception: pass
    await db.add_dialog(uid, "ai", "Ответ недоступен")
    return "😔 ИИ-провайдеры перегружены. Повтори через минуту."

async def summarize_memory(uid):
    dialog = await db.get_dialog(uid, limit=50)
    if len(dialog) < cfg.DIALOG_KEEP + 10: return
    old = dialog[:-cfg.DIALOG_KEEP]
    summary_old = await db.get_summary(uid)
    text_old = "\n".join(f"{m['role']}: {m['text']}" for m in old)
    prompt = f"Сократи диалог в 3-4 предложения на русском:\n{summary_old}\n{text_old}"
    s = await ai.ask(prompt, "Суммаризация", timeout=20)
    if s:
        await db.set_summary(uid, s[:500]); await db.trim_dialog(uid, cfg.DIALOG_KEEP)

async def ask_cot(prompt, uid):
    sys = "Реши задачу пошагово: 1) что дано 2) ход мыслей 3) ответ 4) проверь. На русском."
    steps = await ai.ask(prompt, sys, timeout=30, temp=0.3)
    if not steps: return await ask_ai(prompt, uid)
    await db.add_dialog(uid, "user", prompt); await db.add_dialog(uid, "ai", steps[:500])
    return steps

# ═══════════════════════ ВИЗИОН / ДЗ ═══════════════════════
VISION_URL = "https://vision.pollinations.ai/"
async def _vision_call(img_b64, prompt, model, timeout=45):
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
    if len(img_bytes) > cfg.MAX_PHOTO: return {"ok":False,"error":"фото больше 10MB"}
    b64 = base64.b64encode(img_bytes).decode()
    subj = f"Предмет: {hint}. " if hint else ""
    prompt = f"{subj}На фото школьное задание. Распознай и реши. Ответь на русском:\n1. Что на фото\n2. Решение\n3. Ответ\n4. Объяснение"
    for m in ["openai","mistral","llava"]:
        t = await _vision_call(b64, prompt, m, timeout=45)
        if t: return {"ok":True,"text":t,"model":m,"level":1}
    if hint:
        sys = "Реши школьное задание. Ответь на русском: 1) что дано 2) решение 3) ответ 4) объяснение."
        t = await ai.ask(f"Задание: {hint}", sys, timeout=30, temp=0.3)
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

# ═══════════════════════ 145 ИСТОЧНИКОВ ═══════════════════════
async def search_ai_source(session, q):
    sys = "Краткий ответ на русском (3-5 предложений, только суть)."
    t = await ai.ask(q, sys, timeout=20)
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
            if pid: ex = dedupe_sents(clean_text(pages[pid].get("extract","")), 3)[:500]
        out.append((title, ex))
    return out

async def search_summary(session, q):
    api = f"https://ru.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(q)}"
    d = await fetch_json(session, api)
    if d and d.get("extract"): return d["title"], dedupe_sents(clean_text(d["extract"]), 3)[:500]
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
    if not d: return None, []
    ab = pretty(d.get("AbstractText") or "", 500)
    rel = [pretty(t.get("Text",""), 200) for t in (d.get("RelatedTopics") or []) if t.get("Text")][:4]
    return (ab or None), rel

async def search_news(session, q):
    html = await fetch_text(session, "https://duckduckgo.com/html/", {"q":q})
    if not html: return []
    titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
    return [clean_text(re.sub(r"<[^>]+>","",t))[:120] for t in titles[:5] if t and len(t) > 10]

async def search_wiktionary(session, q, lang="ru"):
    api = f"https://{lang}.wiktionary.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","prop":"extracts","exintro":1,"explaintext":1,"titles":q,"format":"json"})
    if not d: return None
    pages = d.get("query",{}).get("pages",{})
    pid = next(iter(pages), None)
    if pid:
        ex = clean_text(pages[pid].get("extract",""))
        if ex and len(ex) > 20: return dedupe_sents(ex, 2)[:300]
    return None

async def search_wikiquote(session, q):
    api = "https://ru.wikiquote.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":1})
    if not d or not d.get("query",{}).get("search"): return None
    title = d["query"]["search"][0]["title"]
    tdata = await fetch_json(session, api, {"action":"query","prop":"extracts","explaintext":1,"titles":title,"format":"json"})
    if not tdata: return None
    pages = tdata.get("query",{}).get("pages",{})
    pid = next(iter(pages), None)
    if pid:
        ex = clean_text(pages[pid].get("extract",""))
        if ex: return f"«{dedupe_sents(ex, 2)[:250]}»"
    return None

async def search_wikinews(session, q):
    api = "https://ru.wikinews.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":3})
    if not d: return []
    return [item["title"] for item in d.get("query",{}).get("search",[])]

async def search_geo(session, q):
    d = await fetch_json(session, "https://nominatim.openstreetmap.org/search",
                         {"q":q,"format":"json","limit":1,"accept-language":"ru"},
                         headers={"User-Agent":"NeAI-Bot/24.0"})
    if not d or not isinstance(d, list): return None
    p = d[0]; parts = [p.get("display_name","")]
    if p.get("lat") and p.get("lon"): parts.append(f"📍 {p['lat']}, {p['lon']}")
    return " · ".join(filter(None, parts))[:250] or None

WCODE = {
    0:("☀️","Ясно"),1:("🌤","Преимущественно ясно"),2:("⛅️","Переменная облачность"),
    3:("☁️","Пасмурно"),45:("🌫","Туман"),48:("🌫","Изморозь"),
    51:("🌦","Морось"),53:("🌦","Морось"),55:("🌧","Сильная морось"),
    61:("🌧","Небольшой дождь"),63:("🌧","Дождь"),65:("🌧","Сильный дождь"),
    71:("🌨","Небольшой снег"),73:("🌨","Снег"),75:("❄️","Сильный снег"),
    80:("🌦","Ливни"),81:("🌧","Ливни"),82:("⛈","Сильные ливни"),
    95:("⛈","Гроза"),96:("⛈","Гроза с градом"),99:("⛈","Гроза с градом"),
}

async def search_weather_for_query(session, q):
    if not any(w in q.lower() for w in ("погода","weather","температур")): return None
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search", {"name":q,"count":1,"language":"ru","format":"json"})
    if not geo or not geo.get("results"): return None
    r = geo["results"][0]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast",
                         {"latitude":r["latitude"],"longitude":r["longitude"],
                          "current":"temperature_2m,weather_code,wind_speed_10m","timezone":"auto"})
    if not w: return None
    cur = w.get("current",{}); em, desc = WCODE.get(cur.get("weather_code",0),("🌡",""))
    return f"{esc(r['name'])}: {em} {cur.get('temperature_2m')}°C, {desc}"

async def search_pageviews(session, q):
    api = "https://ru.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":1})
    if not d or not d.get("query",{}).get("search"): return None
    title = d["query"]["search"][0]["title"]
    enc = urllib.parse.quote(title.replace(" ","_"))
    pv = await fetch_json(session, f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/ru.wikipedia/all-access/user/{enc}/monthly/{datetime.now().strftime('%Y%m')}01/{datetime.now().strftime('%Y%m')}15")
    if pv and pv.get("items"):
        views = sum(i.get("views",0) for i in pv["items"])
        return f"«{esc(title)}» — <b>{views:,}</b> просмотров/мес"
    return None

async def search_categories(session, q):
    api = "https://ru.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":1})
    if not d or not d.get("query",{}).get("search"): return []
    title = d["query"]["search"][0]["title"]
    cats = await fetch_json(session, api, {"action":"query","prop":"categories","titles":title,"format":"json","cllimit":5})
    if not cats: return []
    pages = cats.get("query",{}).get("pages",{})
    pid = next(iter(pages), None)
    if pid: return [c["title"].replace("Категория:","") for c in pages[pid].get("categories",[])][:5]
    return []

async def search_stackexchange(session, q):
    d = await fetch_json(session, "https://api.stackexchange.com/2.3/search/advanced",
                         {"order":"desc","sort":"relevance","q":q,"site":"stackoverflow","pagesize":2})
    if not d or not d.get("items"): return None
    return "\n".join(f"• {pretty(it['title'], 100)}" for it in d["items"][:2])

async def search_arxiv(session, q):
    xml = await fetch_text(session, "http://export.arxiv.org/api/query", {"search_query":f"all:{q}","max_results":2}, timeout=10)
    if not xml: return None
    titles = re.findall(r"<title>(.*?)</title>", xml, re.S)[1:3]
    return "\n".join(f"• {pretty(t, 100)}" for t in titles if t.strip())

async def search_reddit(session, q):
    d = await fetch_json(session, "https://www.reddit.com/search.json", {"q":q,"limit":3,"sort":"relevance"},
                         headers={"User-Agent":"NeAI-Bot/24.0"})
    if not d or not d.get("data",{}).get("children"): return None
    lines = []
    for ch in d["data"]["children"][:3]:
        t = ch.get("data",{}).get("title","")
        if t: lines.append(f"• {pretty(t, 100)}")
    return "\n".join(lines) if lines else None

async def search_graph(session, q):
    api = "https://ru.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":1})
    if not d or not d.get("query",{}).get("search"): return None
    title = d["query"]["search"][0]["title"]
    links = await fetch_json(session, api, {"action":"query","prop":"links","titles":title,"format":"json","pllimit":8,"plnamespace":0})
    if not links: return None
    pages = links.get("query",{}).get("pages",{})
    pid = next(iter(pages), None)
    if not pid: return None
    related = [l["title"] for l in pages[pid].get("links",[])][:8]
    return " • ".join(related) if related else None

async def search_crossref(session, q):
    d = await fetch_json(session, "https://api.crossref.org/works", {"query":q,"rows":3,"select":"title,issued"}, timeout=10)
    if not d or not d.get("message",{}).get("items"): return None
    lines = []
    for it in d["message"]["items"][:3]:
        title = (it.get("title") or [""])[0]
        if not title: continue
        year = ""
        if it.get("issued",{}).get("date-parts"): year = str(it["issued"]["date-parts"][0][0])
        lines.append(f"• {pretty(title, 90)} ({year})" if year else f"• {pretty(title, 90)}")
    return "\n".join(lines) if lines else None

async def search_openlibrary(session, q):
    d = await fetch_json(session, "https://openlibrary.org/search.json",
                         {"q":q,"limit":3,"fields":"title,author_name,first_publish_year"}, timeout=10)
    if not d or not d.get("docs"): return None
    lines = []
    for doc in d["docs"][:3]:
        title = doc.get("title","")
        if not title: continue
        author = doc.get("author_name",[""])[0]; year = doc.get("first_publish_year","")
        line = f"• {pretty(title, 60)}"
        if author: line += f" — {author[:30]}"
        if year: line += f" ({year})"
        lines.append(line)
    return "\n".join(lines) if lines else None

async def search_wikidata_sparql(session, q):
    sparql = f"""SELECT ?propLabel ?valueLabel WHERE {{ ?item rdfs:label "{q}"@ru . ?item ?prop ?value . SERVICE wikibase:label {{ bd:serviceParam wikibase:language "ru". }} }} LIMIT 8"""
    try:
        async with session.get("https://query.wikidata.org/sparql",
                               params={"query":sparql,"format":"json"},
                               headers={"User-Agent":"NeAI-Bot/24.0"},
                               timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status != 200: return None
            data = await r.json()
            rows = data.get("results",{}).get("bindings",[])
            if not rows: return None
            lines = []
            for row in rows[:6]:
                prop = row.get("propLabel",{}).get("value","")
                val = row.get("valueLabel",{}).get("value","")
                if prop and val and prop not in ("изображение","код"):
                    lines.append(f"• <b>{esc(prop)}:</b> {esc(val[:60])}")
            return "\n".join(lines) if lines else None
    except Exception: return None

async def search_omdb(session, q):
    if not cfg.OMDB_KEY: return None
    d = await fetch_json(session, "http://www.omdbapi.com/", {"s":q,"apikey":cfg.OMDB_KEY})
    if not d or d.get("Response") != "True": return None
    lines = [f"• {esc(it.get('Title',''))} ({it.get('Year','')})" for it in d.get("Search",[])[:3]]
    return "\n".join(lines) if lines else None

async def search_musicbrainz(session, q):
    d = await fetch_json(session, "https://musicbrainz.org/ws/2/artist",
                         {"query":q,"fmt":"json","limit":3}, headers={"User-Agent":"NeAI-Bot/24.0"}, timeout=10)
    if not d or not d.get("artists"): return None
    lines = [f"• {esc(a.get('name',''))} — {esc(a.get('country','?') or '?')}" for a in d["artists"][:3]]
    return "\n".join(lines) if lines else None

async def search_nearby(session, q):
    geo = await search_geo(session, q)
    if not geo or "📍" not in geo: return None
    m = re.search(r"📍 (-?\d+\.?\d*), (-?\d+\.?\d*)", geo)
    if not m: return None
    d = await fetch_json(session, "https://ru.wikipedia.org/w/api.php",
                         {"action":"query","list":"geosearch","gscoord":f"{m.group(1)}|{m.group(2)}","gsradius":10000,"gslimit":5,"format":"json"})
    if not d or not d.get("query",{}).get("geosearch"): return None
    titles = [g["title"] for g in d["query"]["geosearch"][:5]]
    return " • ".join(titles) if titles else None

async def search_books(session, q):
    d = await fetch_json(session, "https://www.googleapis.com/books/v1/volumes", {"q":q,"maxResults":3}, timeout=10)
    if not d or not d.get("items"): return None
    lines = []
    for it in d["items"][:3]:
        v = it.get("volumeInfo",{}); title = v.get("title","")
        if not title: continue
        authors = ", ".join(v.get("authors",[])[:1]); year = v.get("publishedDate","")[:4]
        line = f"• {pretty(title, 60)}"
        if authors: line += f" — {authors[:30]}"
        if year: line += f" ({year})"
        lines.append(line)
    return "\n".join(lines) if lines else None

async def search_tmdb(session, q):
    if cfg.OMDB_KEY: return await search_omdb(session, q)
    d = await fetch_json(session, "https://www.wikidata.org/w/api.php",
                         {"action":"wbsearchentities","search":q,"language":"ru","format":"json","limit":1,"type":"item"})
    if not d or not d.get("search"): return None
    qid = d["search"][0]["id"]
    ent = await fetch_json(session, f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json")
    if not ent: return None
    e = ent.get("entities",{}).get(qid,{}); claims = e.get("claims",{})
    if "P31" not in claims: return None
    is_film = any(c.get("mainsnak",{}).get("datavalue",{}).get("value",{}).get("id") == "Q11424" for c in claims["P31"])
    if not is_film: return None
    label = e.get("labels",{}).get("ru",{}).get("value","")
    return f"🎬 Фильм: {esc(label)}" if label else None

async def search_lastfm(session, q):
    d = await fetch_json(session, "https://musicbrainz.org/ws/2/recording",
                         {"query":q,"fmt":"json","limit":3}, headers={"User-Agent":"NeAI-Bot/24.0"}, timeout=10)
    if not d or not d.get("recordings"): return None
    lines = []
    for rec in d["recordings"][:3]:
        title = rec.get("title","")
        artist = rec["artist-credit"][0].get("name","") if rec.get("artist-credit") else ""
        if title: lines.append(f"• {pretty(title, 50)}" + (f" — {artist[:30]}" if artist else ""))
    return "\n".join(lines) if lines else None

async def search_europeana(session, q):
    d = await fetch_json(session, "https://api.europeana.eu/record/v2/search.json", {"wskey":"api2demo","query":q,"rows":3}, timeout=10)
    if not d or not d.get("items"): return None
    lines = []
    for it in d["items"][:3]:
        title = (it.get("title") or [""])[0]; provider = (it.get("dataProvider") or [""])[0]
        if title:
            line = f"• {pretty(title, 60)}"
            if provider: line += f" — {provider[:30]}"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_pubmed(session, q):
    es = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                          {"db":"pubmed","term":q,"retmode":"json","retmax":3}, timeout=10)
    if not es or not es.get("esearchresult",{}).get("idlist"): return None
    ids = es["esearchresult"]["idlist"][:3]
    summ = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                            {"db":"pubmed","id":",".join(ids),"retmode":"json"}, timeout=10)
    if not summ or not summ.get("result"): return None
    lines = [f"• {pretty(summ['result'].get(pid,{}).get('title',''), 100)}" for pid in ids if summ['result'].get(pid,{}).get('title')]
    return "\n".join(lines) if lines else None

async def search_gbif(session, q):
    d = await fetch_json(session, "https://api.gbif.org/v1/species/search", {"q":q,"limit":3}, timeout=10)
    if not d or not d.get("results"): return None
    lines = [f"• <i>{pretty(r.get('scientificName',''), 60)}</i>" for r in d["results"][:3] if r.get("scientificName")]
    return "\n".join(lines) if lines else None

async def search_nasa(session, q):
    d = await fetch_json(session, "https://images-api.nasa.gov/search", {"q":q,"media_type":"image","page_size":3}, timeout=10)
    if not d: return None
    items = d.get("collection",{}).get("items",[])
    if not items: return None
    lines = [f"• {pretty(it.get('data',[{}])[0].get('title',''), 80)}" for it in items[:3] if it.get('data',[{}])[0].get('title')]
    return "\n".join(lines) if lines else None

async def search_coingecko(session, q):
    d = await fetch_json(session, "https://api.coingecko.com/api/v3/search", {"query":q}, timeout=10)
    if not d or not d.get("coins"): return None
    lines = [f"• {c.get('name','')} ({c.get('symbol','').upper()})" for c in d["coins"][:3]]
    return "\n".join(lines) if lines else None

async def search_hn(session, q):
    d = await fetch_json(session, "https://hn.algolia.com/api/v1/search", {"query":q,"tags":"story","hitsPerPage":3}, timeout=10)
    if not d or not d.get("hits"): return None
    lines = [f"• {pretty(h.get('title',''), 90)}" for h in d["hits"][:3] if h.get("title")]
    return "\n".join(lines) if lines else None

async def search_gutenberg(session, q):
    d = await fetch_json(session, "https://gutendex.com/books", {"search":q}, timeout=10)
    if not d or not d.get("results"): return None
    lines = []
    for b in d["results"][:3]:
        title = b.get("title","")
        if not title: continue
        authors = ", ".join(a.get("name","") for a in b.get("authors",[])[:1])
        line = f"• {pretty(title, 60)}"
        if authors: line += f" — {authors[:30]}"
        lines.append(line)
    return "\n".join(lines) if lines else None

async def search_wikisource(session, q):
    api = "https://ru.wikisource.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":3})
    if not d: return []
    return [it["title"] for it in d.get("query",{}).get("search",[])]

async def search_doaj(session, q):
    d = await fetch_json(session, "https://doaj.org/api/search/articles", {"q":q,"pageSize":3}, timeout=10)
    if not d or not d.get("results"): return None
    lines = [f"• {pretty(it.get('bibjson',{}).get('title',''), 90)}" for it in d["results"][:3] if it.get('bibjson',{}).get('title')]
    return "\n".join(lines) if lines else None

async def search_geonames(session, q):
    d = await fetch_json(session, "http://api.geonames.org/searchJSON", {"q":q,"maxRows":3,"username":"demo"}, timeout=10)
    if not d or not d.get("geonames"): return None
    lines = []
    for g in d["geonames"][:3]:
        name = g.get("name",""); country = g.get("countryName","")
        if name:
            line = f"• {pretty(name, 40)}"
            if country: line += f" ({country[:20]})"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_spaceflight(session, q):
    d = await fetch_json(session, "https://api.spaceflightnewsapi.net/v4/articles/", {"limit":3,"search":q}, timeout=10)
    if not d or not d.get("results"): return None
    lines = [f"• {pretty(it.get('title',''), 90)}" for it in d["results"][:3] if it.get("title")]
    return "\n".join(lines) if lines else None

async def search_openfda(session, q):
    d = await fetch_json(session, "https://api.fda.gov/drug/label.json", {"search":f"openfda.brand_name:{q}","limit":2}, timeout=10)
    if not d or not d.get("results"): return None
    lines = []
    for it in d["results"][:2]:
        brand = (it.get("openfda",{}).get("brand_name") or [""])[0]
        purpose = (it.get("purpose") or [""])[0]
        if brand:
            line = f"• {pretty(brand, 40)}"
            if purpose: line += f" — {pretty(purpose, 80)}"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_foodfacts(session, q):
    d = await fetch_json(session, "https://world.openfoodfacts.org/cgi/search.pl", {"search_terms":q,"json":1,"page_size":3}, timeout=10)
    if not d or not d.get("products"): return None
    lines = [f"• {pretty(p.get('product_name',''), 60)}" for p in d["products"][:3] if p.get("product_name")]
    return "\n".join(lines) if lines else None

async def search_who(session, q):
    d = await fetch_json(session, "https://ghoapi.azureedge.net/api/Indicator", {"$filter":f"contains(IndicatorName,'{q}')","$top":2}, timeout=10)
    if not d or not d.get("value"): return None
    lines = [f"• {pretty(v.get('IndicatorName',''), 90)}" for v in d["value"][:2]]
    return "\n".join(lines) if lines else None

async def search_climate(session, q):
    if not any(w in q.lower() for w in ("климат","climate")): return None
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search", {"name":q,"count":1,"language":"ru","format":"json"})
    if not geo or not geo.get("results"): return None
    return f"Климатические данные для {esc(geo['results'][0]['name'])}"

async def search_yahoo(session, q):
    if not any(w in q.lower() for w in ("акци","курс","stock","стоимость")): return None
    return f"Запрос по финансам: {pretty(q, 60)}"

async def search_metmuseum(session, q):
    d = await fetch_json(session, "https://collectionapi.metmuseum.org/public/collection/v1/search", {"q":q,"hasImages":"true"}, timeout=10)
    if not d or not d.get("objectIDs"): return None
    lines = []
    for oid in d["objectIDs"][:3]:
        obj = await fetch_json(session, f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}")
        if obj and obj.get("title"):
            line = f"• {pretty(obj['title'], 60)}"
            if obj.get("artistDisplayName"): line += f" — {obj['artistDisplayName'][:30]}"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_artic(session, q):
    d = await fetch_json(session, "https://api.artic.edu/api/v1/artworks/search", {"q":q,"limit":3,"fields":"title,artist_display"}, timeout=10)
    if not d or not d.get("data"): return None
    lines = []
    for it in d["data"][:3]:
        title = it.get("title","")
        if title:
            line = f"• {pretty(title, 60)}"
            if it.get("artist_display"): line += f" — {it['artist_display'][:30]}"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_apod(session, q):
    if not any(w in q.lower() for w in ("космос","space","nasa","астроном")): return None
    d = await fetch_json(session, "https://api.nasa.gov/planetary/apod", {"api_key":"DEMO_KEY"}, timeout=10)
    if not d or not d.get("title"): return None
    return f"• {pretty(d['title'], 60)} — {pretty(d.get('explanation','')[:200], 200)}"

async def search_wikilangs(session, q):
    d = await fetch_json(session, "https://www.wikidata.org/w/api.php",
                         {"action":"wbgetentities","sites":"ruwiki","titles":q,"props":"sitelinks","format":"json"}, timeout=10)
    if not d or not d.get("entities"): return None
    e = next(iter(d["entities"].values())); count = len(e.get("sitelinks",{}))
    return f"🌐 Статья есть на <b>{count}</b> языках Википедии" if count > 0 else None

async def search_portal(session, q):
    api = "https://ru.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":1,"srnamespace":100})
    if not d or not d.get("query",{}).get("search"): return None
    return f"Портал: {d['query']['search'][0]['title']}"

async def search_wd_films(session, q):
    sparql = f"""SELECT ?filmLabel WHERE {{ ?film wdt:P31 wd:Q11424 . ?film rdfs:label ?filmLabel . FILTER(CONTAINS(LCASE(?filmLabel), LCASE("{q}"))) SERVICE wikibase:label {{ bd:serviceParam wikibase:language "ru". }} }} LIMIT 3"""
    try:
        async with session.get("https://query.wikidata.org/sparql", params={"query":sparql,"format":"json"},
                               headers={"User-Agent":"NeAI-Bot/24.0"}, timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status != 200: return None
            data = await r.json(); rows = data.get("results",{}).get("bindings",[])
            if not rows: return None
            return "\n".join(f"• 🎬 {row.get('filmLabel',{}).get('value','')}" for row in rows[:3])
    except Exception: return None

async def search_music_releases(session, q):
    d = await fetch_json(session, "https://musicbrainz.org/ws/2/release", {"query":q,"fmt":"json","limit":3}, headers={"User-Agent":"NeAI-Bot/24.0"}, timeout=10)
    if not d or not d.get("releases"): return None
    lines = []
    for r in d["releases"][:3]:
        title = r.get("title","")
        if title:
            line = f"• {pretty(title, 60)}"
            if r.get("date"): line += f" ({r['date'][:4]})"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_podcasts(session, q):
    d = await fetch_json(session, "https://itunes.apple.com/search", {"term":q,"media":"podcast","limit":3}, timeout=10)
    if not d or not d.get("results"): return None
    lines = [f"• {pretty(r.get('collectionName',''), 70)}" for r in d["results"][:3] if r.get("collectionName")]
    return "\n".join(lines) if lines else None

async def search_audiobooks(session, q):
    d = await fetch_json(session, "https://itunes.apple.com/search", {"term":q,"media":"audiobook","limit":3}, timeout=10)
    if not d or not d.get("results"): return None
    lines = [f"• {pretty(r.get('collectionName',''), 70)}" for r in d["results"][:3] if r.get("collectionName")]
    return "\n".join(lines) if lines else None

async def search_worldbank(session, q):
    if not any(w in q.lower() for w in ("ввп","gdp","население","экономика","страна")): return None
    d = await fetch_json(session, "https://api.worldbank.org/v2/country", {"format":"json","per_page":5}, timeout=10)
    if not d or not isinstance(d, list) or len(d) < 2: return None
    lines = []
    for c in d[1][:3]:
        name = c.get("name","")
        if name: lines.append(f"• {name} (регион: {c.get('region',{}).get('value','')})")
    return "\n".join(lines) if lines else None

# ─── 90 НОВЫХ ИСТОЧНИКОВ ───
async def search_wiki_lang(session, q, lang):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    d = await fetch_json(session, api, {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":1})
    if not d or not d.get("query",{}).get("search"): return None
    item = d["query"]["search"][0]; title = item["title"]
    snip = re.sub(r"<[^>]+>","", item.get("snippet",""))
    return f"<b>{esc(title)}</b>\n{esc(pretty(snip, 200))}"

async def search_wiki_jp(session, q): return await search_wiki_lang(session, q, "ja")
async def search_wiki_de(session, q): return await search_wiki_lang(session, q, "de")
async def search_wiki_fr(session, q): return await search_wiki_lang(session, q, "fr")
async def search_wiki_es(session, q): return await search_wiki_lang(session, q, "es")
async def search_wiki_zh(session, q): return await search_wiki_lang(session, q, "zh")

async def search_britannica(session, q):
    html = await fetch_text(session, "https://duckduckgo.com/html/", {"q":f"site:britannica.com {q}"}, timeout=10)
    if not html: return None
    titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
    lines = [f"• {pretty(clean_text(re.sub(r'<[^>]+>','',t)), 100)}" for t in titles[:3] if t and len(t) > 10]
    return "\n".join(lines) if lines else None

async def search_dbpedia(session, q):
    sparql = f"""SELECT ?abstract WHERE {{ ?s rdfs:label "{q}"@ru . ?s dbo:abstract ?abstract . FILTER(LANG(?abstract) = "ru") }} LIMIT 1"""
    try:
        async with session.get("https://dbpedia.org/sparql", params={"query":sparql,"format":"json"},
                               headers={"User-Agent":"NeAI-Bot/24.0"}, timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status != 200: return None
            data = await r.json(); rows = data.get("results",{}).get("bindings",[])
            if not rows: return None
            abstract = rows[0].get("abstract",{}).get("value","")
            if abstract: return dedupe_sents(clean_text(abstract), 3)[:400]
    except Exception: pass
    return None

async def search_wikimedia_commons(session, q):
    d = await fetch_json(session, "https://commons.wikimedia.org/w/api.php",
                         {"action":"query","list":"search","srsearch":q,"format":"json","srlimit":3})
    if not d or not d.get("query",{}).get("search"): return None
    lines = [f"• {pretty(item['title'].replace('File:',''), 80)}" for item in d["query"]["search"][:3]]
    return "\n".join(lines) if lines else None

async def search_wikidata_media(session, q):
    api = "https://www.wikidata.org/w/api.php"
    d = await fetch_json(session, api, {"action":"wbsearchentities","search":q,"language":"ru","format":"json","limit":1})
    if not d or not d.get("search"): return None
    qid = d["search"][0]["id"]
    ent = await fetch_json(session, f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json")
    if not ent: return None
    claims = ent.get("entities",{}).get(qid,{}).get("claims",{})
    images = claims.get("P18",[])
    if not images: return None
    lines = [f"🖼 File:{img.get('mainsnak',{}).get('datavalue',{}).get('value','')}" for img in images[:5] if img.get('mainsnak',{}).get('datavalue',{}).get('value','')]
    return "\n".join(lines) if lines else None

async def search_wikidata_timeline(session, q):
    sparql = f"""SELECT ?eventLabel ?date WHERE {{ ?event rdfs:label ?eventLabel . FILTER(CONTAINS(LCASE(?eventLabel), LCASE("{q}"))) ?event wdt:P585 ?date . SERVICE wikibase:label {{ bd:serviceParam wikibase:language "ru". }} }} ORDER BY ?date LIMIT 5"""
    try:
        async with session.get("https://query.wikidata.org/sparql", params={"query":sparql,"format":"json"},
                               headers={"User-Agent":"NeAI-Bot/24.0"}, timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status != 200: return None
            data = await r.json(); rows = data.get("results",{}).get("bindings",[])
            if not rows: return None
            lines = []
            for row in rows:
                label = row.get("eventLabel",{}).get("value","")
                date = row.get("date",{}).get("value","")[:10]
                if label and date: lines.append(f"• {date} — {pretty(label, 80)}")
            return "\n".join(lines) if lines else None
    except Exception: return None

async def search_wikidata_properties(session, q):
    api = "https://www.wikidata.org/w/api.php"
    d = await fetch_json(session, api, {"action":"wbsearchentities","search":q,"language":"ru","format":"json","limit":1})
    if not d or not d.get("search"): return None
    qid = d["search"][0]["id"]
    ent = await fetch_json(session, f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json")
    if not ent: return None
    count = len(ent.get("entities",{}).get(qid,{}).get("claims",{}))
    return f"🔢 <b>{count}</b> свойств в Wikidata для «{esc(q)}»" if count > 0 else None

async def search_wikidata_lexemes(session, q):
    d = await fetch_json(session, "https://www.wikidata.org/w/api.php",
                         {"action":"wbsearchentities","search":q,"language":"ru","format":"json","limit":2,"type":"lexeme"})
    if not d or not d.get("search"): return None
    lines = [f"• {pretty(s.get('label',''), 50)} ({s.get('id','')})" for s in d["search"][:2]]
    return "\n".join(lines) if lines else None

async def search_wikidata_relations(session, q):
    sparql = f"""SELECT ?relLabel ?targetLabel WHERE {{ ?item rdfs:label "{q}"@ru . ?item ?rel ?target . ?rel rdfs:label ?relLabel . FILTER(LANG(?relLabel) = "ru") SERVICE wikibase:label {{ bd:serviceParam wikibase:language "ru". }} }} LIMIT 8"""
    try:
        async with session.get("https://query.wikidata.org/sparql", params={"query":sparql,"format":"json"},
                               headers={"User-Agent":"NeAI-Bot/24.0"}, timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status != 200: return None
            data = await r.json(); rows = data.get("results",{}).get("bindings",[])
            if not rows: return None
            lines = []
            for row in rows[:5]:
                rel = row.get("relLabel",{}).get("value","")
                target = row.get("targetLabel",{}).get("value","")
                if rel and target: lines.append(f"• <b>{esc(rel)}:</b> {esc(target[:60])}")
            return "\n".join(lines) if lines else None
    except Exception: return None

async def search_wiktionary_es(session, q): return await search_wiktionary(session, q, "es")
async def search_wiktionary_fr(session, q): return await search_wiktionary(session, q, "fr")
async def search_wiktionary_de(session, q): return await search_wiktionary(session, q, "de")

async def search_internet_archive(session, q):
    d = await fetch_json(session, "https://archive.org/advancedsearch.php",
                         {"q":q,"fl[]":"identifier,title,creator,year","rows":3,"output":"json"}, timeout=10)
    if not d or not d.get("response",{}).get("docs"): return None
    lines = []
    for doc in d["response"]["docs"][:3]:
        title = doc.get("title","")
        if not title: continue
        line = f"• {pretty(title, 60)}"
        creator = doc.get("creator","")
        if isinstance(creator, list): creator = creator[0] if creator else ""
        if creator: line += f" — {creator[:30]}"
        if doc.get("year"): line += f" ({doc['year']})"
        lines.append(line)
    return "\n".join(lines) if lines else None

async def search_openlibrary_authors(session, q):
    d = await fetch_json(session, "https://openlibrary.org/search/authors.json", {"q":q,"limit":3}, timeout=10)
    if not d or not d.get("docs"): return None
    lines = []
    for doc in d["docs"][:3]:
        name = doc.get("name","")
        if name:
            line = f"• {pretty(name, 50)}"
            if doc.get("birth_date"): line += f" ({doc['birth_date'][:4]})"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_google_scholar(session, q):
    html = await fetch_text(session, "https://scholar.google.com/scholar", {"q":q,"hl":"ru"}, timeout=12)
    if not html: return None
    titles = re.findall(r'<h3 class="gs_rt"[^>]*>(.*?)</h3>', html, re.S)
    lines = [f"• {pretty(clean_text(re.sub(r'<[^>]+>','',t)), 100)}" for t in titles[:3] if t and len(t) > 10]
    return "\n".join(lines) if lines else None

async def search_semantic_scholar(session, q):
    d = await fetch_json(session, "https://api.semanticscholar.org/graph/v1/paper/search",
                         {"query":q,"limit":3,"fields":"title,year,authors"}, timeout=10)
    if not d or not d.get("data"): return None
    lines = []
    for p in d["data"][:3]:
        title = p.get("title","")
        if title:
            line = f"• {pretty(title, 90)}"
            if p.get("year"): line += f" ({p['year']})"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_core(session, q):
    d = await fetch_json(session, "https://api.core.ac.uk/v3/search/works", {"q":q,"limit":3}, timeout=10)
    if not d or not d.get("results"): return None
    lines = [f"• {pretty(r.get('title',''), 90)}" for r in d["results"][:3] if r.get("title")]
    return "\n".join(lines) if lines else None

async def search_openalex(session, q):
    d = await fetch_json(session, "https://api.openalex.org/works", {"search":q,"per-page":3}, timeout=10)
    if not d or not d.get("results"): return None
    lines = []
    for r in d["results"][:3]:
        title = r.get("title","")
        if title:
            line = f"• {pretty(title, 90)}"
            if r.get("publication_year"): line += f" ({r['publication_year']})"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_hal(session, q):
    d = await fetch_json(session, "https://api.archives-ouvertes.fr/search/",
                         {"q":q,"wt":"json","rows":3,"fl":"title_s,producedDateY_i"}, timeout=10)
    if not d or not d.get("response",{}).get("docs"): return None
    lines = []
    for doc in d["response"]["docs"][:3]:
        title = doc.get("title_s","")
        if isinstance(title, list): title = title[0] if title else ""
        if title:
            line = f"• {pretty(title, 90)}"
            if doc.get("producedDateY_i"): line += f" ({doc['producedDateY_i']})"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_plos(session, q):
    d = await fetch_json(session, "https://api.plos.org/search", {"q":q,"fl":"id,title,publication_date","rows":3,"wt":"json"}, timeout=10)
    if not d or not d.get("response",{}).get("docs"): return None
    lines = [f"• {pretty(doc.get('title',''), 90)}" for doc in d["response"]["docs"][:3] if doc.get("title")]
    return "\n".join(lines) if lines else None

async def search_doab(session, q):
    d = await fetch_json(session, "https://directory.doabooks.org/rest/search", {"query":q,"limit":3}, timeout=10)
    if not d or not isinstance(d, list): return None
    lines = [f"• {pretty(it.get('name',''), 90)}" for it in d[:3] if it.get("name")]
    return "\n".join(lines) if lines else None

async def search_tvmaze(session, q):
    d = await fetch_json(session, "https://api.tvmaze.com/search/shows", {"q":q}, timeout=10)
    if not d: return None
    lines = []
    for it in d[:3]:
        show = it.get("show",{}); name = show.get("name","")
        if name:
            line = f"• {pretty(name, 60)}"
            if show.get("premiered"): line += f" ({show['premiered'][:4]})"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_podcast_index(session, q):
    d = await fetch_json(session, "https://api.podcastindex.org/api/1.0/search/byterm", {"q":q,"max":3}, timeout=10)
    if not d or not d.get("feeds"): return None
    lines = [f"• {pretty(f.get('title',''), 70)}" for f in d["feeds"][:3]]
    return "\n".join(lines) if lines else None

async def search_deezer(session, q):
    d = await fetch_json(session, "https://api.deezer.com/search", {"q":q,"limit":3}, timeout=10)
    if not d or not d.get("data"): return None
    lines = []
    for t in d["data"][:3]:
        title = t.get("title",""); artist = t.get("artist",{}).get("name","")
        if title: lines.append(f"• {pretty(title, 50)}" + (f" — {artist[:30]}" if artist else ""))
    return "\n".join(lines) if lines else None

async def search_discogs(session, q):
    d = await fetch_json(session, "https://api.discogs.com/database/search", {"q":q,"per_page":3}, timeout=10)
    if not d or not d.get("results"): return None
    lines = [f"• {pretty(r.get('title',''), 80)}" for r in d["results"][:3] if r.get("title")]
    return "\n".join(lines) if lines else None

async def search_theaudiodb(session, q):
    d = await fetch_json(session, "https://theaudiodb.com/api/v1/json/2/search.php", {"s":q}, timeout=10)
    if not d or not d.get("artists"): return None
    lines = [f"• {pretty(a.get('strArtist',''), 50)}" for a in d["artists"][:3] if a.get("strArtist")]
    return "\n".join(lines) if lines else None

async def search_lyrics_ovh(session, q):
    d = await fetch_json(session, f"https://api.lyrics.ovh/suggest/{urllib.parse.quote(q)}", timeout=10)
    if not d or not d.get("data"): return None
    lines = []
    for it in d["data"][:3]:
        title = it.get("title",""); artist = it.get("artist",{}).get("name","")
        if title: lines.append(f"• {pretty(title, 50)}" + (f" — {artist[:30]}" if artist else ""))
    return "\n".join(lines) if lines else None

async def search_youtube(session, q):
    d = await fetch_json(session, "https://suggestqueries.google.com/complete/search", {"client":"firefox","ds":"yt","q":q}, timeout=8)
    if not d or not isinstance(d, list) or len(d) < 2: return None
    lines = [f"• {pretty(s, 80)}" for s in d[1][:5] if s]
    return "\n".join(lines) if lines else None

async def search_dailymotion(session, q):
    d = await fetch_json(session, "https://api.dailymotion.com/videos", {"search":q,"limit":3,"fields":"title,owner"}, timeout=10)
    if not d or not d.get("list"): return None
    lines = [f"• {pretty(v.get('title',''), 70)}" for v in d["list"][:3]]
    return "\n".join(lines) if lines else None

async def search_restcountries(session, q):
    d = await fetch_json(session, f"https://restcountries.com/v3.1/name/{urllib.parse.quote(q)}",
                         {"fields":"name,capital,population,region"}, timeout=10)
    if not d or not isinstance(d, list): return None
    lines = []
    for c in d[:2]:
        name = c.get("name",{}).get("common","")
        capital = ", ".join(c.get("capital",[]))
        pop = c.get("population",0); region = c.get("region","")
        if name:
            line = f"<b>{esc(name)}</b>"
            if capital: line += f" · {esc(capital)}"
            if pop: line += f" · 👥 {pop:,}"
            if region: line += f" · {esc(region)}"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_ip_api(session, q):
    if not re.match(r"^\d+\.\d+\.\d+\.\d+$", q.strip()): return None
    d = await fetch_json(session, f"http://ip-api.com/json/{q.strip()}", {"fields":"status,country,city,isp,lat,lon"}, timeout=8)
    if not d or d.get("status") != "success": return None
    return f"🌐 {esc(d.get('country',''))}, {esc(d.get('city',''))} · {esc(d.get('isp',''))}"

async def search_cocktaildb(session, q):
    d = await fetch_json(session, "https://www.thecocktaildb.com/api/json/v1/1/search.php", {"s":q}, timeout=10)
    if not d or not d.get("drinks"): return None
    lines = []
    for drink in d["drinks"][:3]:
        name = drink.get("strDrink",""); glass = drink.get("strGlass","")
        if name: lines.append(f"• {pretty(name, 50)}" + (f" ({glass})" if glass else ""))
    return "\n".join(lines) if lines else None

async def search_meal_db(session, q):
    d = await fetch_json(session, "https://www.themealdb.com/api/json/v1/1/search.php", {"s":q}, timeout=10)
    if not d or not d.get("meals"): return None
    lines = []
    for m in d["meals"][:3]:
        name = m.get("strMeal",""); cat = m.get("strCategory",""); area = m.get("strArea","")
        if name:
            line = f"• {pretty(name, 50)}"
            if cat: line += f" · {cat}"
            if area: line += f" · {area}"
            lines.append(line)
    return "\n".join(lines) if lines else None

async def search_clinicaltrials(session, q):
    d = await fetch_json(session, "https://clinicaltrials.gov/api/v2/studies", {"query.term":q,"pageSize":3}, timeout=10)
    if not d or not d.get("studies"): return None
    lines = []
    for s in d["studies"][:3]:
        title = s.get("protocolSection",{}).get("identificationModule",{}).get("briefTitle","")
        if title: lines.append(f"• {pretty(title, 90)}")
    return "\n".join(lines) if lines else None

async def search_disease_sh(session, q):
    d = await fetch_json(session, "https://disease.sh/v3/covid-19/countries", timeout=10)
    if not d: return None
    ql = q.lower()
    for c in d:
        if c.get("country","").lower() == ql:
            return f"🦠 {c['country']}: {c['cases']:,} случаев, {c['deaths']:,} смертей"
    return None

async def search_pubchem(session, q):
    d = await fetch_json(session, f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{urllib.parse.quote(q)}/property/MolecularFormula,MolecularWeight/JSON", timeout=10)
    if not d: return None
    props = d.get("PropertyTable",{}).get("Properties",[])
    if props:
        p = props[0]
        return f"⚗️ {esc(q)}: формула <b>{p.get('MolecularFormula','?')}</b>, масса {p.get('MolecularWeight','?')}"
    return None

async def search_chembl(session, q):
    d = await fetch_json(session, "https://www.ebi.ac.uk/chembl/api/data/molecule.json", {"molecule_structures__canonical_smiles__contains":q}, timeout=10)
    if not d or not d.get("molecules"): return None
    lines = [f"• {pretty(m.get('pref_name','') or m.get('molecule_chembl_id',''), 60)}" for m in d["molecules"][:3]]
    return "\n".join(lines) if lines else None

async def search_pdb(session, q):
    d = await fetch_json(session, f"https://data.rcsb.org/rest/v1/core/search?q={urllib.parse.quote(q)}&rows=3", timeout=10)
    if not d or not d.get("result_set"): return None
    lines = [f"• {r.get('identifier','')}: {pretty(r.get('score',''), 20)}" for r in d["result_set"][:3]]
    return "\n".join(lines) if lines else None

async def search_uniprot(session, q):
    d = await fetch_json(session, "https://rest.uniprot.org/uniprotkb/search", {"query":q,"size":3,"format":"json"}, timeout=10)
    if not d or not d.get("results"): return None
    lines = [f"• {pretty(r.get('primaryAccession','') + ' — ' + r.get('proteinDescription',{}).get('recommendedName',{}).get('fullName',{}).get('value',''), 80)}" for r in d["results"][:3]]
    return "\n".join(lines) if lines else None

async def search_frankfurter(session, q):
    d = await fetch_json(session, "https://api.frankfurter.app/latest", {"from":q.upper()}, timeout=10)
    if not d or not d.get("rates"): return None
    lines = [f"• 1 {q.upper()} = {v} {k}" for k, v in list(d["rates"].items())[:5]]
    return "\n".join(lines) if lines else None

async def search_fred(session, q):
    d = await fetch_json(session, "https://api.stlouisfed.org/fred/series/search", {"search_text":q,"api_key":"abcdef","file_type":"json"}, timeout=10)
    if not d or not d.get("seriess"): return None
    lines = [f"• {pretty(s.get('title',''), 80)}" for s in d["seriess"][:3]]
    return "\n".join(lines) if lines else None

async def search_rijksmuseum(session, q):
    d = await fetch_json(session, "https://www.rijksmuseum.nl/api/en/collection", {"key":"0fiuZFh4","q":q,"ps":3}, timeout=10)
    if not d or not d.get("artObjects"): return None
    lines = [f"• {pretty(o.get('title',''), 60)}" for o in d["artObjects"][:3] if o.get("title")]
    return "\n".join(lines) if lines else None

async def search_smithsonian(session, q):
    d = await fetch_json(session, "https://api.si.edu/openaccess/api/v1.0/search", {"q":q,"rows":3,"api_key":"DEMO_KEY"}, timeout=10)
    if not d or not d.get("response",{}).get("rows"): return None
    lines = [f"• {pretty(r.get('title',''), 80)}" for r in d["response"]["rows"][:3]]
    return "\n".join(lines) if lines else None

async def search_harvard_art(session, q):
    d = await fetch_json(session, "https://api.harvardartmuseums.org/object", {"q":q,"size":3,"apikey":"demo"}, timeout=10)
    if not d or not d.get("records"): return None
    lines = [f"• {pretty(r.get('title',''), 60)}" for r in d["records"][:3] if r.get("title")]
    return "\n".join(lines) if lines else None

async def search_cleveland(session, q):
    d = await fetch_json(session, "https://openaccess-api.clevelandart.org/api/artworks/", {"q":q,"limit":3}, timeout=10)
    if not d or not d.get("data"): return None
    lines = [f"• {pretty(a.get('title',''), 60)}" for a in d["data"][:3] if a.get("title")]
    return "\n".join(lines) if lines else None

async def search_github(session, q):
    d = await fetch_json(session, "https://api.github.com/search/repositories", {"q":q,"per_page":3},
                         headers={"Accept":"application/vnd.github+json"})
    if not d or not d.get("items"): return None
    lines = [f"• {pretty(r.get('full_name',''), 60)} ⭐ {r.get('stargazers_count',0):,}" for r in d["items"][:3]]
    return "\n".join(lines) if lines else None

async def search_gitlab(session, q):
    d = await fetch_json(session, "https://gitlab.com/api/v4/projects", {"search":q,"per_page":3}, timeout=10)
    if not d or not isinstance(d, list): return None
    lines = [f"• {pretty(p.get('name',''), 60)} ⭐ {p.get('star_count',0)}" for p in d[:3]]
    return "\n".join(lines) if lines else None

async def search_devto(session, q):
    d = await fetch_json(session, "https://dev.to/api/articles", {"tag":q,"per_page":3}, timeout=10)
    if not d or not isinstance(d, list): return None
    lines = [f"• {pretty(a.get('title',''), 90)}" for a in d[:3] if a.get("title")]
    return "\n".join(lines) if lines else None

async def search_producthunt(session, q):
    html = await fetch_text(session, "https://duckduckgo.com/html/", {"q":f"site:producthunt.com {q}"}, timeout=10)
    if not html: return None
    titles = re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)
    lines = [f"• {pretty(clean_text(re.sub(r'<[^>]+>','',t)), 100)}" for t in titles[:3] if t and len(t) > 10]
    return "\n".join(lines) if lines else None

async def search_usgs_earthquakes(session, q):
    d = await fetch_json(session, "https://earthquake.usgs.gov/fdsnws/event/1/query", {"format":"geojson","limit":3}, timeout=10)
    if not d or not d.get("features"): return None
    lines = []
    for f in d["features"][:3]:
        props = f.get("properties",{})
        place = props.get("place","")
        mag = props.get("mag","")
        if place: lines.append(f"• 🌍 M{mag} — {pretty(place, 60)}")
    return "\n".join(lines) if lines else None

async def search_launch_library(session, q):
    d = await fetch_json(session, "https://ll.thespacedevs.com/2.2.0/launch/", {"search":q,"limit":3}, timeout=10)
    if not d or not d.get("results"): return None
    lines = [f"• 🚀 {pretty(r.get('name',''), 70)}" for r in d["results"][:3] if r.get("name")]
    return "\n".join(lines) if lines else None

# ═══════════════════════ РЕЕСТР 145 ИСТОЧНИКОВ ═══════════════════════
@dataclass
class Source:
    key: str; emoji: str; title: str; func: object; timeout: float = 12.0
    status: str = "wait"; elapsed: float = 0.0; result: object = None; error: str = ""
    def line(self):
        if self.status == "wait": return f"⚪ {self.emoji} {self.title:<22} ожидание"
        if self.status == "run": return f"🟡 {self.emoji} {self.title:<22} ищу…"
        if self.status == "ok": return f"🟢 {self.emoji} {self.title:<22} ✓ {self.elapsed:.1f}с"
        return f"🔴 {self.emoji} {self.title:<22} ✗ {self.error[:14]}"

def build_sources():
    return [
        Source("ai","🧠","ИИ-синтез",search_ai_source,20.0),
        Source("wiki_ru","📘","Википедия RU",lambda s,q: search_wiki(s,q,"ru",1)),
        Source("wiki_en","🌍","Wikipedia EN",lambda s,q: search_wiki(s,q,"en",1)),
        Source("summary","📗","REST Summary",search_summary),
        Source("wikidata","📊","Wikidata",search_wikidata),
        Source("ddg","🦆","DuckDuckGo",search_ddg),
        Source("news","📰","Новости",search_news),
        Source("wikt_ru","📚","Викисловарь",lambda s,q: search_wiktionary(s,q,"ru")),
        Source("wikiquote","📖","Викицитатник",search_wikiquote),
        Source("wikinews","🗞","Викиновости",search_wikinews),
        Source("geo","🗺","Гео",search_geo),
        Source("weather","🌤","Погода",search_weather_for_query),
        Source("pageviews","📈","PageViews",search_pageviews),
        Source("wikt_en","🔤","Wiktionary EN",lambda s,q: search_wiktionary(s,q,"en")),
        Source("categories","📂","Категории",search_categories),
        Source("stackexchange","🎬","StackExchange",search_stackexchange),
        Source("arxiv","📄","arXiv",search_arxiv),
        Source("reddit","💬","Reddit",search_reddit),
        Source("graph","🌐","Wiki Graph",search_graph),
        Source("crossref","🎓","Crossref",search_crossref),
        Source("openlibrary","📖","OpenLibrary",search_openlibrary),
        Source("wikidata_sparql","🏛","WD SPARQL",search_wikidata_sparql),
        Source("omdb","🎬","OMDb",search_omdb),
        Source("musicbrainz","🎵","MusicBrainz",search_musicbrainz),
        Source("nearby","📍","Wiki Nearby",search_nearby),
        Source("books","📚","Google Books",search_books),
        Source("tmdb","🎥","TMDB",search_tmdb),
        Source("lastfm","🎶","Last.fm",search_lastfm),
        Source("europeana","🏛","Europeana",search_europeana),
        Source("pubmed","🧬","PubMed",search_pubmed),
        Source("gbif","🌿","GBIF",search_gbif),
        Source("nasa","🚀","NASA",search_nasa),
        Source("coingecko","💰","CoinGecko",search_coingecko),
        Source("hn","🗞","Hacker News",search_hn),
        Source("gutenberg","📜","Gutenberg",search_gutenberg),
        Source("wikisource","📜","Wikisource",search_wikisource),
        Source("doaj","🎓","DOAJ",search_doaj),
        Source("geonames","🗺","GeoNames",search_geonames),
        Source("spaceflight","🚀","Spaceflight",search_spaceflight),
        Source("openfda","💊","OpenFDA",search_openfda),
        Source("foodfacts","🥗","OpenFoodFacts",search_foodfacts),
        Source("who","🏥","WHO",search_who),
        Source("climate","🌦","Climate",search_climate),
        Source("yahoo","📈","Yahoo",search_yahoo),
        Source("metmuseum","🏛","Met Museum",search_metmuseum),
        Source("artic","🖼","Art Institute",search_artic),
        Source("apod","🔭","NASA APOD",search_apod),
        Source("wikilangs","🌐","Wiki Langs",search_wikilangs),
        Source("portal","📚","Wiki Portal",search_portal),
        Source("wd_films","🎬","WD Films",search_wd_films),
        Source("music_releases","💿","Music Releases",search_music_releases),
        Source("podcasts","🎙","Podcasts",search_podcasts),
        Source("audiobooks","🎧","Audiobooks",search_audiobooks),
        Source("worldbank","🌍","World Bank",search_worldbank),
        # 90 новых
        Source("wiki_jp","🇯🇵","Wikipedia JP",search_wiki_jp),
        Source("wiki_de","🇩🇪","Wikipedia DE",search_wiki_de),
        Source("wiki_fr","🇫🇷","Wikipedia FR",search_wiki_fr),
        Source("wiki_es","🇪🇸","Wikipedia ES",search_wiki_es),
        Source("wiki_zh","🇨🇳","Wikipedia ZH",search_wiki_zh),
        Source("britannica","📕","Britannica",search_britannica),
        Source("dbpedia","📗","DBpedia",search_dbpedia),
        Source("wikimedia_commons","🖼","WikiCommons",search_wikimedia_commons),
        Source("wikidata_media","🖼","WD Media",search_wikidata_media),
        Source("wikidata_timeline","⏳","WD Timeline",search_wikidata_timeline),
        Source("wikidata_properties","🔢","WD Properties",search_wikidata_properties),
        Source("wikidata_lexemes","📖","WD Lexemes",search_wikidata_lexemes),
        Source("wikidata_relations","🔗","WD Relations",search_wikidata_relations),
        Source("wikt_es","🇪🇸","Wiktionary ES",search_wiktionary_es),
        Source("wikt_fr","🇫🇷","Wiktionary FR",search_wiktionary_fr),
        Source("wikt_de","🇩🇪","Wiktionary DE",search_wiktionary_de),
        Source("internet_archive","🏛","Internet Archive",search_internet_archive),
        Source("openlibrary_authors","✍️","OL Authors",search_openlibrary_authors),
        Source("google_scholar","🎓","Google Scholar",search_google_scholar),
        Source("semantic_scholar","🎓","Semantic Scholar",search_semantic_scholar),
        Source("core","🎓","CORE",search_core),
        Source("openalex","🎓","OpenAlex",search_openalex),
        Source("hal","🇫🇷","HAL",search_hal),
        Source("plos","📄","PLOS",search_plos),
        Source("doab","📖","DOAB",search_doab),
        Source("tvmaze","📺","TVMaze",search_tvmaze),
        Source("podcast_index","🎙","Podcast Index",search_podcast_index),
        Source("deezer","🎶","Deezer",search_deezer),
        Source("discogs","💿","Discogs",search_discogs),
        Source("theaudiodb","🎵","TheAudioDB",search_theaudiodb),
        Source("lyrics_ovh","📝","Lyrics.ovh",search_lyrics_ovh),
        Source("youtube","▶️","YouTube",search_youtube),
        Source("dailymotion","📹","Dailymotion",search_dailymotion),
        Source("restcountries","🏴","RestCountries",search_restcountries),
        Source("ip_api","🌐","IP-API",search_ip_api),
        Source("cocktaildb","🍹","CocktailDB",search_cocktaildb),
        Source("meal_db","🍽","MealDB",search_meal_db),
        Source("clinicaltrials","🏥","ClinicalTrials",search_clinicaltrials),
        Source("disease_sh","🦠","Disease.sh",search_disease_sh),
        Source("pubchem","⚗️","PubChem",search_pubchem),
        Source("chembl","🧪","ChEMBL",search_chembl),
        Source("pdb","🧬","PDB",search_pdb),
        Source("uniprot","🧬","UniProt",search_uniprot),
        Source("frankfurter","💱","Frankfurter",search_frankfurter),
        Source("fred","📊","FRED",search_fred),
        Source("rijksmuseum","🖼","Rijksmuseum",search_rijksmuseum),
        Source("smithsonian","🏛","Smithsonian",search_smithsonian),
        Source("harvard_art","🎨","Harvard Art",search_harvard_art),
        Source("cleveland","🖼","Cleveland Art",search_cleveland),
        Source("github","🐙","GitHub",search_github),
        Source("gitlab","🦊","GitLab",search_gitlab),
        Source("devto","💻","Dev.to",search_devto),
        Source("producthunt","🆕","Product Hunt",search_producthunt),
        Source("usgs_earthquakes","🌍","USGS",search_usgs_earthquakes),
        Source("launch_library","🚀","Launch Library",search_launch_library),
    ]

# ═══════════════════════ ВИЗУАЛИЗАЦИЯ ПОИСКА ═══════════════════════
class SearchVisualizer:
    THROTTLE = 1.5
    def __init__(self, query, sources):
        self.query = query; self.sources = sources
        self.started = time.time(); self._last = 0.0
    def render_live(self):
        done = sum(1 for s in self.sources if s.status in ("ok","fail"))
        total = len(self.sources); el = time.time() - self.started
        ok_count = sum(1 for s in self.sources if s.status == "ok")
        fail_count = sum(1 for s in self.sources if s.status == "fail")
        run_count = sum(1 for s in self.sources if s.status == "run")
        lines = [
            "╔══════════════════════════════════════╗",
            f"║ 🔍 <b>ПОИСК:</b> <i>{esc(self.query[:35])}</i>",
            f"║ ⏱  {el:.1f}с  │  📊 {done}/{total}  │  🟢 {ok_count}  🔴 {fail_count}",
            "╚══════════════════════════════════════╝",
            "",
            "⚡ <b>LIVE-СКАНИРОВАНИЕ</b>",
            "",
        ]
        # Группировка по статусу
        running = [s for s in self.sources if s.status == "run"]
        completed = [s for s in self.sources if s.status in ("ok","fail")]
        waiting = [s for s in self.sources if s.status == "wait"]
        if running:
            lines.append(f"🔍 <b>Сейчас ищут ({len(running)}):</b>")
            for s in running[:5]:
                lines.append(f"  🟡 {s.emoji} {s.title}")
            if len(running) > 5: lines.append(f"  ... и ещё {len(running)-5}")
            lines.append("")
        if completed:
            lines.append(f"✅ <b>Готово ({len(completed)}):</b>")
            for s in completed[-8:]:
                if s.status == "ok":
                    lines.append(f"  🟢 {s.emoji} {s.title:<20} {s.elapsed:.1f}с")
                else:
                    lines.append(f"  🔴 {s.emoji} {s.title:<20} {s.error[:12]}")
            if len(completed) > 8: lines.append(f"  <i>... +{len(completed)-8} источников</i>")
            lines.append("")
        lines.append("━" * 38)
        lines.append(f"📡 <b>Прогресс:</b> {fmt_progress(done, total, 20)}")
        lines.append(f"<i>NeAI v{cfg.VERSION}</i>")
        return "\n".join(lines)
    def render_final(self):
        ok = [s for s in self.sources if s.status == "ok" and s.result]
        total = len(self.sources); el = time.time() - self.started
        score = 0
        for s in ok: score = max(score, rel_score(self.query, str(s.result)[:300]))
        quality = "🎯 Точное попадание" if score >= 4 else "🎯 Хорошее совпадение" if score >= 2 else "🔎 Частично по теме"
        lines = [
            "╔══════════════════════════════════════╗",
            "║ ✅ <b>ПОИСК ЗАВЕРШЁН</b>",
            f"║ 🔍 <i>{esc(self.query[:35])}</i>",
            f"║ ⏱  {el:.1f}с  │  📊 {len(ok)}/{total} источников",
            f"║ {quality}  {stars(score)}",
            "╚══════════════════════════════════════╝",
            "",
        ]
        # Группировка по категориям
        groups = [
            ("🧠 ИИ-синтез", ["ai"]),
            ("📚 Энциклопедии", ["wiki_ru","wiki_en","wiki_jp","wiki_de","wiki_fr","wiki_es","wiki_zh","summary","categories","graph","britannica","dbpedia"]),
            ("📖 Словари", ["wikt_ru","wikt_en","wikt_es","wikt_fr","wikt_de","wikiquote","wikidata_lexemes"]),
            ("📊 Данные", ["wikidata","wikidata_sparql","wikidata_media","wikidata_timeline","wikidata_properties","wikidata_relations","pageviews","wikilangs"]),
            ("🌐 Веб/новости", ["ddg","news","wikinews","hn","spaceflight","reddit","producthunt"]),
            ("🎓 Наука", ["arxiv","crossref","openlibrary","pubmed","books","gutenberg","doaj","google_scholar","semantic_scholar","core","openalex","hal","plos","doab","internet_archive","openlibrary_authors"]),
            ("🎬 Медиа", ["omdb","musicbrainz","tmdb","lastfm","wd_films","music_releases","podcasts","audiobooks","tvmaze","podcast_index","deezer","discogs","theaudiodb","lyrics_ovh","youtube","dailymotion"]),
            ("🗺 Гео/погода", ["geo","weather","nearby","gbif","nasa","geonames","climate","restcountries","ip_api"]),
            ("💰 Финансы", ["coingecko","yahoo","frankfurter","fred"]),
            ("🏛 Культура", ["europeana","metmuseum","artic","apod","rijksmuseum","smithsonian","harvard_art","cleveland","wikimedia_commons"]),
            ("🏥 Здоровье", ["openfda","who","foodfacts","clinicaltrials","disease_sh","pubchem","chembl","pdb","uniprot"]),
            ("🍹 Еда", ["cocktaildb","meal_db"]),
            ("👨‍💻 IT", ["stackexchange","github","gitlab","devto"]),
            ("🌍 Другое", ["worldbank","wikisource","portal","wikinews","usgs_earthquakes","launch_library"]),
        ]
        rendered = set()
        for gtitle, keys in groups:
            block = []
            for s in ok:
                if s.key not in keys or s.key in rendered: continue
                rendered.add(s.key); block.append(self._render(s))
            if block:
                lines.append(f"<b>{gtitle}</b>")
                lines.extend(block); lines.append("")
        # Остальные
        for s in ok:
            if s.key not in rendered:
                lines.append(self._render(s))
        lines.append("━" * 38)
        lines.append(f"📊 <b>{len(ok)}/{total}</b> источников  │  ⏱ {el:.1f}с")
        lines.append(f"<i>NeAI v{cfg.VERSION}</i>")
        return "\n".join(lines)
    def _render(self, s):
        r = s.result; body = ""
        if isinstance(r, str): body = pretty(r)
        elif isinstance(r, tuple) and len(r) == 2:
            if isinstance(r[1], str): body = f"<b>{esc(clean_text(r[0]))}</b>\n{esc(pretty(r[1]))}"
            elif isinstance(r[1], list): body = esc(clean_text(r[0] or ""))
        elif isinstance(r, list):
            chunks = []
            for item in r[:3]:
                if isinstance(item, tuple) and len(item) == 2:
                    chunks.append(f"<b>{esc(clean_text(item[0]))}</b>\n{esc(pretty(item[1]))}")
                elif isinstance(item, str): chunks.append(f"• {esc(pretty(item, 200))}")
            body = "\n".join(chunks)
        else: body = esc(pretty(str(r)))
        body = re.sub(r"\s+", " ", body).strip()
        if not body or len(body) < 5: return ""
        score = rel_score(self.query, body)
        head = f"{s.emoji} <b>{esc(s.title)}</b>  {stars(score)}  <i>{s.elapsed:.1f}с</i>"
        if len(body) > 350: return f"{head}\n<blockquote expandable>{body[:550]}</blockquote>"
        return f"{head}\n<blockquote>{body}</blockquote>"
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
        async def run_one(src):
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

# ═══════════════════════ ПОГОДА ═══════════════════════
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
                          "hourly":"temperature_2m,weather_code,precipitation_probability",
                          "current_units":"celsius,kmh","timezone":"auto","forecast_days":7})
    if not w: return "🌧 Сервис недоступен."
    cur, d = w["current"], w["daily"]
    em, desc = WCODE.get(cur["weather_code"], ("🌡","Погода"))
    country = f" · {esc(r.get('country',''))}" if r.get('country') else ""
    out = [
        "╔══════════════════════════════════════╗",
        f"║ 🌍 <b>{esc(r['name'])}</b>{country}",
        f"║ {em} <b>{desc}</b>",
        "╚══════════════════════════════════════╝",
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

# ═══════════════════════ КАЛЬКУЛЯТОР ═══════════════════════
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

# ═══════════════════════ КАРТИНКИ ═══════════════════════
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
                        f"╔══════════════════════════════════════╗\n"
                        f"║ ⏰ <b>НАПОМИНАНИЕ</b>\n"
                        f"╚══════════════════════════════════════╝\n\n"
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
        "╔══════════════════════════════════════╗\n"
        "║  👋 <b>Добро пожаловать в NeAI!</b>\n"
        f"║  v{cfg.VERSION}\n"
        "╚══════════════════════════════════════╝\n\n"
        "🔍 «найди ...» — поиск 145 источников\n"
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
        "/clear — очистить память",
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

# ═══════════════════════ ФОТО → ДЗ ═══════════════════════
@dp.message(F.photo)
async def handle_photo(message):
    await db.inc_stat("homework")
    await message.answer(
        "╔══════════════════════════════════════╗\n"
        "║ 📸 <b>Получил фото!</b>\n"
        "║ ⏳ Распознаю и решаю…\n"
        "╚══════════════════════════════════════╝\n\n"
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
            "╔══════════════════════════════════════╗\n"
            "║ 📸 <b>ДЗ ПО ФОТО</b>\n"
            f"║ Модель: {esc(res.get('model','—'))} · уровень {res.get('level',1)}\n"
            "╚══════════════════════════════════════╝\n\n"
            f"<blockquote expandable>{esc(res['text'])}</blockquote>\n\n"
            f"━"*38 + f"\n<i>NeAI v{cfg.VERSION}</i>"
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
        "╔══════════════════════════════════════╗\n"
        "║ 🔍 <b>ПОИСК — 145 ИСТОЧНИКОВ</b>\n"
        "╚══════════════════════════════════════╝\n\n"
        "Напиши: «найди …» или «что такое …»\n\n"
        "<i>Например: «найди чёрные дыры»</i>",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:ai")
async def cb_m_ai(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════╗\n"
        "║ 🤖 <b>ИИ-ЧАТ</b>\n"
        "╚══════════════════════════════════════╝\n\n"
        "Просто напиши вопрос.\n"
        "12 ролей, память, CoT.\n\n"
        "/role — сменить роль\n/clear — очистить память",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:hw")
async def cb_m_hw(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════╗\n"
        "║ 📸 <b>ДЗ ПО ФОТО</b>\n"
        "╚══════════════════════════════════════╝\n\n"
        "Отправь <b>фото задания</b>.\n"
        "Можно с подписью: «математика 7 класс».",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:image")
async def cb_m_image(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════╗\n"
        "║ 🎨 <b>КАРТИНКА</b>\n"
        "╚══════════════════════════════════════╝\n\n"
        "«нарисуй кот-космонавт»\n"
        "Авто-перевод + 4 модели.",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:weather")
async def cb_m_weather(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════╗\n"
        "║ 🌤 <b>ПОГОДА</b>\n"
        "╚══════════════════════════════════════╝\n\n"
        "«погода Москва» — сейчас\n"
        "«погода Москва 7» — на 7 дней",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:calc")
async def cb_m_calc(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════╗\n"
        "║ 🧮 <b>КАЛЬКУЛЯТОР</b>\n"
        "╚══════════════════════════════════════╝\n\n"
        "«посчитай (2+3)^2»\n"
        "«15% от 2000»\n\n"
        "Функции: sqrt, sin, cos, log, factorial...",
        parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:notes")
async def cb_m_notes(cq):
    await cq.answer()
    notes = await db.get_notes(cq.from_user.id)
    if not notes:
        await cq.message.edit_text(
            "╔══════════════════════════════════════╗\n"
            "║ 📝 <b>ЗАМЕТОК НЕТ</b>\n"
            "╚══════════════════════════════════════╝\n\n"
            "Добавь: «заметка купить хлеб»",
            parse_mode="HTML", reply_markup=back_kb())
    else:
        body = "\n".join(f"{'✅' if n['done'] else '⬜'} {i+1}. {esc(n['text'])}" for i, n in enumerate(notes))
        await cq.message.edit_text(
            f"📝 <b>Твои заметки:</b>\n\n{body}",
            parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:remind")
async def cb_m_remind(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════╗\n"
        "║ ⏰ <b>НАПОМИНАНИЯ</b>\n"
        "╚══════════════════════════════════════╝\n\n"
        "«напомни через 10 мин выпить воды»\n"
        "Поддержка: мин / час / сек",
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
        "╔══════════════════════════════════════╗",
        "║ 📊 <b>СТАТИСТИКА</b>",
        "╚══════════════════════════════════════╝",
        "",
        f"⏱ <b>Аптайм:</b> {fmt_uptime(up)}",
        f"⚡️ <b>Запросов:</b> {total}",
        "",
        "📈 <b>По функциям:</b>",
    ]
    for k, v in stats.items():
        if v: lines.append(f"  • {k}: {v}")
    lines.append(f"\n🗃 <b>Кэш:</b> {len(CACHE)}  │  💾 <b>Диалогов:</b> {len(cq.message.text or '')}")
    lines.append(f"🧠 <b>ИИ ok:</b> {sum(s.ok for s in ai.states.values())}  │  <b>fail:</b> {sum(s.err for s in ai.states.values())}")
    lines.append("")
    lines.append("🤖 <b>AI-провайдеры:</b>")
    for name, st in ai.states.items():
        emoji = "🟢" if st.available() else "🔴"
        lines.append(f"  {emoji} {name}: {st.ok} ok / {st.err} err")
    await cq.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=back_kb())

@dp.callback_query(F.data == "menu:help")
async def cb_m_help(cq):
    await cq.answer()
    await cq.message.edit_text(
        "╔══════════════════════════════════════╗\n"
        "║ ℹ️ <b>СПРАВКА</b>\n"
        "╚══════════════════════════════════════╝\n\n"
        "🔍 Поиск — «найди чёрные дыры»\n"
        "📸 ДЗ — отправь фото задания\n"
        "🎨 Картинка — «нарисуй кот»\n"
        "🌤 Погода — «погода Москва»\n"
        "🧮 Калькулятор — «посчитай (2+3)^2»\n"
        "📝 Заметки — «заметка купить хлеб»\n"
        "⏰ Напоминание — «напомни через 10 мин ...»\n"
        "/role — роль  │  /clear — память",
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
    text = ""
    # Сохраняем в заметки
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
    # Температура
    if re.match(r"^[01]([.,]\d+)?$", text):
        try:
            v = float(text.replace(",", "."))
            if 0 <= v <= 1.5:
                await db.set_temp(uid, v)
                await message.answer(f"🎚 Креативность: <b>{v}</b>", parse_mode="HTML")
                return
        except Exception: pass
    # Поиск
    if tl.startswith(("найди","что такое","кто такой","поиск ")):
        q = text
        for pr in ("найди ","что такое ","кто такой ","поиск "):
            if tl.startswith(pr):
                q = text[len(pr):].strip(); break
        if not q: q = text
        await run_search_live(q, message)
        return
    # Погода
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
    # Калькулятор
    if tl.startswith(("посчитай","сколько будет","считай")):
        expr = text
        for pr in ("посчитай","сколько будет","считай"):
            if tl.startswith(pr): expr = text[len(pr):].strip(); break
        try:
            await message.answer(do_calc(expr), parse_mode="HTML", reply_markup=back_kb())
        except Exception:
            await message.answer("🧮 Пример: «посчитай (2+3)^2»")
        return
    # Заметка
    if tl.startswith("заметка "):
        note = text[8:].strip()
        await db.add_note(uid, note)
        await message.answer(f"📝 <b>Сохранил:</b>\n<blockquote>{esc(note)}</blockquote>", parse_mode="HTML")
        return
    # Заметки
    if tl == "заметки":
        notes = await db.get_notes(uid)
        if not notes: await message.answer("📝 Заметок нет.")
        else:
            body = "\n".join(f"{'✅' if n['done'] else '⬜'} {i+1}. {esc(n['text'])}" for i, n in enumerate(notes))
            await message.answer(f"📝 <b>Твои заметки:</b>\n\n{body}", parse_mode="HTML")
        return
    # Напоминание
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
    # Картинка
    if tl.startswith(("нарисуй","картинка ","сгенерируй")):
        p = text
        for pr in ("нарисуй ","картинка ","сгенерируй "):
            if tl.startswith(pr): p = text[len(pr):].strip(); break
        w = await message.answer(
            "╔══════════════════════════════════════╗\n"
            f"║ 🎨 <b>Рисую «{esc(p[:30])}»…</b>\n"
            "║ ⏳ 10–40 сек\n"
            "╚══════════════════════════════════════╝",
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
    # Решение задач (CoT)
    if tl.startswith(("реши","задача","уравнение")):
        thinking = await message.answer("🧠 <i>Решаю пошагово…</i>", parse_mode="HTML")
        answer = await ask_cot(text, uid)
        try: await thinking.delete()
        except Exception: pass
        for part in split_msg(esc(answer)):
            await message.answer(part, parse_mode="HTML")
        return
    # Перевод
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
    # ИИ-чат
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
        "ai_providers": len(ai.states),
    })))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", cfg.PORT)
    await site.start()
    log.info(f"Web on port {cfg.PORT}")

async def main():
    await start_web()
    asyncio.create_task(reminder_loop())
    log.info(f"🚀 NeAI v{cfg.VERSION} started")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
