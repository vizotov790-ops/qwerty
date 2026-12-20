# -*- coding: utf-8 -*-
"""
NeAI v213.0 — реальные источники (Википедия, DDG, Mojeek, arXiv, GitHub и др.),
плюс бесплатный ИИ для связного ответа. Кнопки работают, оффлайн-режим есть.
"""
import os, re, json, asyncio, aiohttp, time, logging, sqlite3, urllib.parse
from collections import defaultdict
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger("neai")


class Config:
    BOT_TOKEN = os.getenv("BOT_TOKEN", "")
    VERSION = "213.0"
    DIALOG_MAX, DIALOG_KEEP = 60, 24
    RATE_BUCKET, RATE_WINDOW = 300, 60

    AI_TIMEOUT = 8.0
    VQD_TIMEOUT = 3.0
    PROV_TIMEOUT = 4.0
    REPLY_TIMEOUT = 10.0
    SEARCH_GLOBAL_TIMEOUT = 14.0
    SOURCE_TIMEOUT = 4.0
    START_TIME = time.time()


cfg = Config()
if not cfg.BOT_TOKEN:
    raise SystemExit("ОШИБКА: BOT_TOKEN не установлен")

bot = Bot(token=cfg.BOT_TOKEN)
dp = Dispatcher()
START_TIME = time.time()


# ═══════════════════════ МОДЕЛИ ═══════════════════════
MODELS = {
    "gpt4o":   {"label": "GPT-4o-mini",    "emoji": "🟢", "ddg": "gpt-4o-mini"},
    "claude":  {"label": "Claude 3 Haiku", "emoji": "🟣", "ddg": "claude-3-haiku-20240307"},
    "llama":   {"label": "Llama 3.3 70B",  "emoji": "🔵", "ddg": "llama-3.3-70b"},
    "mistral": {"label": "Mistral Small",  "emoji": "🟠", "ddg": "mistralai/Mistral-Small-24B-Instruct-2501"},
    "deepseek":{"label": "DeepSeek R1",    "emoji": "🟡", "ddg": "deepseek-r1"},
    "o3mini":  {"label": "o3-mini",        "emoji": "⚫", "ddg": "o3-mini"},
    "offline": {"label": "Оффлайн",        "emoji": "📴", "ddg": None},
}
DEFAULT_MODEL = "gpt4o"


# ═══════════════════════ БАЗА ДАННЫХ ═══════════════════════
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
        return c

    def _init(self):
        c = self._conn()
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(uid INTEGER PRIMARY KEY, model TEXT DEFAULT 'gpt4o', style TEXT DEFAULT 'normal', last_seen INTEGER);
        CREATE TABLE IF NOT EXISTS dialogs(id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, role TEXT, text TEXT, ts INTEGER);
        CREATE INDEX IF NOT EXISTS idx_dlg ON dialogs(uid, ts);
        CREATE TABLE IF NOT EXISTS summaries(uid INTEGER PRIMARY KEY, text TEXT, ts INTEGER);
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
        return dict(r[0]) if r else {"uid": uid, "model": DEFAULT_MODEL, "style": "normal"}

    async def set_model(self, uid, model):
        await self.run(
            "INSERT INTO users(uid, model, last_seen) VALUES(?,?,?) "
            "ON CONFLICT(uid) DO UPDATE SET model=?, last_seen=?",
            (uid, model, int(time.time()), model, int(time.time())))

    async def set_style(self, uid, style):
        await self.run(
            "INSERT INTO users(uid, style, last_seen) VALUES(?,?,?) "
            "ON CONFLICT(uid) DO UPDATE SET style=?, last_seen=?",
            (uid, style, int(time.time()), style, int(time.time())))

    async def add_dialog(self, uid, role, text):
        await self.run("INSERT INTO dialogs(uid, role, text, ts) VALUES(?,?,?,?)",
                       (uid, role, text[:3000], int(time.time())))

    async def get_dialog(self, uid, limit=16):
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


db = Database()


# ═══════════════════════ ЛИМИТЫ ═══════════════════════
RATE = defaultdict(list)


def check_rate(uid):
    now = time.time()
    hits = RATE[uid]
    hits[:] = [t for t in hits if now - t < cfg.RATE_WINDOW]
    if len(hits) >= cfg.RATE_BUCKET:
        return False, int(cfg.RATE_WINDOW - (now - hits[0])) + 1
    hits.append(now)
    return True, 0


# ═══════════════════════ УТИЛИТЫ ═══════════════════════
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


def is_css_or_html(t):
    if not t or len(t) < 20:
        return False
    low = t.lower()
    m = ("var(--", "oklch(", ":root", "</div", "</span", "</script",
         "display:", "@media", "px;", "font-family:", "background:")
    return sum(1 for x in m if x in low) >= 2 or ("function(" in low and "const " in low)


def is_bad_answer(t):
    if not t or len(t) < 10:
        return True
    if is_css_or_html(t):
        return True
    low = t.lower()
    for bad in ("sorry, i can", "i'm unable", "cannot fulfill", "as an ai language model"):
        if bad in low:
            return True
    return False


def split_msg(t, limit=3800):
    parts = []
    while len(t) > limit:
        cut = t.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = t.rfind(" ", 0, limit)
        if cut < limit // 2:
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
        return f"{h} ч {m:02} мин {sec:02} с"
    if m > 0:
        return f"{m:02} мин {sec:02} с"
    return f"{sec:02} с"


# ═══════════════════════ РЕАЛЬНЫЕ ИСТОЧНИКИ ═══════════════════════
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


async def src_wikipedia(session, q, lang="ru"):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    d = await fetch_json(session, api,
                         {"action": "query", "list": "search", "srsearch": q,
                          "format": "json", "srlimit": 2}, timeout=4)
    if not d or not d.get("query", {}).get("search"):
        return None
    out = []
    for it in d["query"]["search"][:2]:
        title = it["title"]
        td = await fetch_json(session, api,
                              {"action": "query", "prop": "extracts", "exintro": 1,
                               "explaintext": 1, "titles": title, "format": "json"}, timeout=4)
        ex = ""
        if td:
            pages = td.get("query", {}).get("pages", {})
            pid = next(iter(pages), None)
            if pid:
                ex = clean_text(pages[pid].get("extract", ""))[:600]
        if ex:
            out.append(f"• {title} — {ex}")
    return "\n".join(out) if out else None


async def src_wikidata(session, q):
    d = await fetch_json(session, "https://www.wikidata.org/w/api.php",
                         {"action": "wbsearchentities", "search": q, "language": "ru",
                          "format": "json", "limit": 1}, timeout=4)
    if not d or not d.get("search"):
        return None
    qid = d["search"][0]["id"]
    ent = await fetch_json(session, f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json", timeout=4)
    if not ent:
        return None
    e = ent.get("entities", {}).get(qid, {})
    desc = e.get("descriptions", {}).get("ru", {}).get("value", "")
    label = e.get("labels", {}).get("ru", {}).get("value", "")
    return f"• {label} — {desc}" if label and desc else None


async def src_ddg_instant(session, q):
    d = await fetch_json(session, "https://api.duckduckgo.com/",
                         {"q": q, "format": "json", "no_html": 1, "skip_disambig": 1}, timeout=4)
    if not d:
        return None
    parts = []
    if d.get("Answer"):
        parts.append(f"📌 {clean_text(d['Answer'])[:300]}")
    if d.get("AbstractText"):
        parts.append(f"📚 {clean_text(d['AbstractText'])[:500]}")
    if d.get("Definition"):
        parts.append(f"📖 {clean_text(d['Definition'])[:300]}")
    for rt in d.get("RelatedTopics", [])[:2]:
        if isinstance(rt, dict) and rt.get("Text"):
            parts.append(f"• {clean_text(rt['Text'])[:200]}")
    return "\n".join(parts) if parts else None


async def src_ddg_html(session, q):
    html = await fetch_text(session, "https://html.duckduckgo.com/html/", {"q": q}, timeout=4,
                            headers={"User-Agent": "Mozilla/5.0"})
    if not html:
        return None
    out = []
    for t in re.findall(r'result__a[^>]*>(.*?)</a>', html, re.S)[:3]:
        c = clean_text(re.sub(r"<[^>]+>", "", t))
        if c and len(c) > 10:
            out.append(f"• {c}")
    return "\n".join(out) if out else None


async def src_mojeek(session, q):
    html = await fetch_text(session, "https://www.mojeek.com/search", {"q": q}, timeout=4,
                            headers={"User-Agent": "Mozilla/5.0"})
    if not html:
        return None
    out = []
    for b in re.findall(r'<p class="s">(.*?)</p>', html, re.S)[:3]:
        c = clean_text(re.sub(r'<[^>]+>', '', b))
        if c and len(c) > 10:
            out.append(f"• {c}")
    return "\n".join(out) if out else None


async def src_arxiv(session, q):
    xml = await fetch_text(session, "http://export.arxiv.org/api/query",
                           {"search_query": f"all:{q}", "max_results": 2}, timeout=4)
    if not xml:
        return None
    ts = re.findall(r"<title>(.*?)</title>", xml, re.S)[1:3]
    out = [f"• {t.strip()[:120]}" for t in ts if t.strip()]
    return "\n".join(out) if out else None


async def src_pubmed(session, q):
    es = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                          {"db": "pubmed", "term": q, "retmode": "json", "retmax": 2}, timeout=4)
    if not es or not es.get("esearchresult", {}).get("idlist"):
        return None
    ids = es["esearchresult"]["idlist"][:2]
    sm = await fetch_json(session, "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi",
                          {"db": "pubmed", "id": ",".join(ids), "retmode": "json"}, timeout=4)
    if not sm:
        return None
    out = []
    for pid in ids:
        title = sm.get("result", {}).get(pid, {}).get("title")
        if title:
            out.append(f"• {title[:120]}")
    return "\n".join(out) if out else None


async def src_github(session, q):
    d = await fetch_json(session, "https://api.github.com/search/repositories",
                         {"q": q, "sort": "stars", "per_page": 2},
                         headers={"Accept": "application/vnd.github+json",
                                  "User-Agent": "NeAI-Bot/213.0"}, timeout=4)
    if not d or not d.get("items"):
        return None
    out = []
    for r in d["items"][:2]:
        if r.get("full_name"):
            out.append(f"• {r['full_name']} ⭐{r['stargazers_count']} — {clean_text(r.get('description',''))[:100]}")
    return "\n".join(out) if out else None


async def src_stackoverflow(session, q):
    d = await fetch_json(session, "https://api.stackexchange.com/2.3/search/advanced",
                         {"order": "desc", "sort": "relevance", "q": q,
                          "site": "stackoverflow", "pagesize": 2}, timeout=4)
    if not d or not d.get("items"):
        return None
    out = [f"• {it['title'][:120]}" for it in d["items"][:2] if it.get("title")]
    return "\n".join(out) if out else None


async def src_books(session, q):
    d = await fetch_json(session, "https://www.googleapis.com/books/v1/volumes",
                         {"q": q, "maxResults": 2}, timeout=4)
    if not d or not d.get("items"):
        return None
    out = []
    for it in d["items"][:2]:
        t = it.get("volumeInfo", {}).get("title")
        if t:
            out.append(f"• {t[:100]}")
    return "\n".join(out) if out else None


async def src_openlibrary(session, q):
    d = await fetch_json(session, "https://openlibrary.org/search.json",
                         {"q": q, "limit": 2, "fields": "title,author_name"}, timeout=4)
    if not d or not d.get("docs"):
        return None
    out = []
    for doc in d["docs"][:2]:
        t = doc.get("title")
        if t:
            a = doc.get("author_name", [""])[0]
            out.append(f"• {t[:100]}" + (f" — {a[:30]}" if a else ""))
    return "\n".join(out) if out else None


async def src_weather(session, q):
    if not any(w in q.lower() for w in ("погода", "weather", "температур")):
        return None
    geo = await fetch_json(session, "https://geocoding-api.open-meteo.com/v1/search",
                           {"name": q, "count": 1, "language": "ru", "format": "json"}, timeout=4)
    if not geo or not geo.get("results"):
        return None
    r = geo["results"][0]
    w = await fetch_json(session, "https://api.open-meteo.com/v1/forecast",
                         {"latitude": r["latitude"], "longitude": r["longitude"],
                          "current": "temperature_2m,weather_code,wind_speed_10m",
                          "timezone": "auto"}, timeout=4)
    if not w:
        return None
    cur = w.get("current", {})
    return f"• {r['name']}: {cur.get('temperature_2m')}°C, ветер {cur.get('wind_speed_10m')} км/ч"


async def src_currency(session, q):
    if not any(w in q.lower() for w in ("курс", "валют", "доллар", "евро", "рубль", "exchange")):
        return None
    d = await fetch_json(session, "https://api.frankfurter.app/latest", {"from": "USD"}, timeout=4)
    if not d or not d.get("rates"):
        return None
    parts = [f"{k}: {v}" for k, v in list(d["rates"].items())[:5]]
    return "• Курсы (USD): " + ", ".join(parts)


SOURCES = [
    ("Википедия", "📚", src_wikipedia, 1),
    ("Wikidata", "🧬", src_wikidata, 3),
    ("DuckDuckGo Instant", "🦆", src_ddg_instant, 2),
    ("DuckDuckGo HTML", "🦆", src_ddg_html, 3),
    ("Mojeek", "🔎", src_mojeek, 4),
    ("arXiv", "📄", src_arxiv, 5),
    ("PubMed", "🩺", src_pubmed, 5),
    ("GitHub", "🐙", src_github, 4),
    ("StackOverflow", "💻", src_stackoverflow, 4),
    ("Google Books", "📗", src_books, 5),
    ("OpenLibrary", "📘", src_openlibrary, 5),
    ("Погода", "🌤", src_weather, 4),
    ("Курсы валют", "💱", src_currency, 4),
]


# ═══════════════════════ ПОИСК ПО РЕАЛЬНЫМ ИСТОЧНИКАМ ═══════════════════════
async def real_search(q):
    """Возвращает (текст_сводки, список_источников, число_успешных)."""
    results = []
    async with aiohttp.ClientSession() as s:
        tasks = []
        for title, emoji, fn, _ in SOURCES:
            tasks.append(_run_src(s, title, emoji, fn, q))
        for coro in asyncio.as_completed(tasks):
            try:
                res = await asyncio.wait_for(coro, timeout=cfg.SOURCE_TIMEOUT + 1)
                if res:
                    results.append(res)
            except Exception:
                pass

    results.sort(key=lambda x: x[0])  # по приоритету
    parts = []
    used = []
    for prio, title, emoji, txt in results:
        parts.append(f"<b>{emoji} {title}</b>\n{esc(txt[:600])}")
        used.append(f"{emoji} {title}")
    summary = "\n\n".join(parts) if parts else ""
    return summary, used, len(parts)


async def _run_src(session, title, emoji, fn, q):
    try:
        txt = await fn(session, q)
        if txt and len(txt) > 10:
            prio = next((p for t, _, f, p in SOURCES if f is fn), 99)
            return (prio, title, emoji, txt)
    except Exception:
        pass
    return None


# ═══════════════════════ ИИ-МОЗГ (для связного ответа) ═══════════════════════
class Brain:
    def __init__(self):
        self._vqd = None
        self._vqd_ts = 0
        self.ok = 0
        self.fail = 0

    async def _ddg_vqd(self, session):
        if self._vqd and time.time() - self._vqd_ts < 1800:
            return self._vqd
        try:
            async with session.get(
                "https://duckduckgo.com/duckchat/v1/status",
                headers={"x-vqd-accept": "1",
                         "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                       "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"},
                timeout=aiohttp.ClientTimeout(total=cfg.VQD_TIMEOUT),
            ) as r:
                vqd = r.headers.get("x-vqd-4") or r.headers.get("X-Vqd-4")
                if vqd:
                    self._vqd = vqd
                    self._vqd_ts = time.time()
                    return vqd
        except Exception:
            pass
        return None

    async def _ddg_chat(self, messages, model):
        try:
            async with aiohttp.ClientSession() as s:
                vqd = await self._ddg_vqd(s)
                if not vqd:
                    return ""
                headers = {
                    "x-vqd-4": vqd,
                    "Content-Type": "application/json",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                    "Accept": "text/event-stream",
                    "Referer": "https://duckduckgo.com/",
                }
                out = []
                async with s.post("https://duckduckgo.com/duckchat/v1/chat",
                                  headers=headers,
                                  json={"model": model, "messages": messages},
                                  timeout=aiohttp.ClientTimeout(total=cfg.PROV_TIMEOUT)) as r:
                    if r.status != 200:
                        self._vqd = None
                        return ""
                    async for raw in r.content:
                        line = raw.decode("utf-8", "ignore").strip()
                        if not line or line.startswith(":"):
                            continue
                        if line.startswith("data:"):
                            data = line[5:].strip()
                            if data == "[DONE]":
                                break
                            try:
                                j = json.loads(data)
                                msg = j.get("message", "")
                                if msg:
                                    out.append(msg)
                            except Exception:
                                pass
                text = "".join(out).strip()
                if text and not is_bad_answer(text):
                    return clean_text(text)
        except Exception:
            pass
        return ""

    async def _polli(self, messages, temp):
        for m in ("openai", "openai-fast", "mistral"):
            try:
                async with aiohttp.ClientSession() as s:
                    async with s.post("https://text.pollinations.ai/openai",
                                      json={"model": m, "messages": messages, "temperature": temp},
                                      timeout=aiohttp.ClientTimeout(total=cfg.PROV_TIMEOUT)) as r:
                        if r.status == 200:
                            d = await r.json(content_type=None)
                            t = d.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                            if t and not is_bad_answer(t):
                                return clean_text(t)
            except Exception:
                pass
        return ""

    async def ask(self, messages, model_key="gpt4o", temp=0.7):
        model = MODELS.get(model_key, MODELS[DEFAULT_MODEL])
        if model["ddg"] is None:
            return "", "offline"
        t = await self._ddg_chat(messages, model["ddg"])
        if t:
            self.ok += 1
            return t, f"{model['emoji']} {model['label']}"
        if model_key != DEFAULT_MODEL:
            t = await self._ddg_chat(messages, MODELS[DEFAULT_MODEL]["ddg"])
            if t:
                self.ok += 1
                return t, f"{MODELS[DEFAULT_MODEL]['emoji']} {MODELS[DEFAULT_MODEL]['label']}"
        t = await self._polli(messages, temp)
        if t:
            self.ok += 1
            return t, "🌐 Pollinations"
        self.fail += 1
        return "", ""


brain = Brain()


# ═══════════════════════ ПРОМПТ ═══════════════════════
SYSTEM_PROMPT = (
    "Ты — NeAI, дружелюбный и очень умный ИИ-ассистент, работающий как ChatGPT. "
    "Отвечай на языке пользователя. Будь точным, полезным и по делу. "
    "Структурируй длинные ответы: краткий вывод, затем объяснение, шаги и примеры. "
    "Не выдумывай факты. Если не знаешь — честно скажи. "
    "Если даны реальные источники — опирайся только на них."
)

STYLES = {
    "short":  "Отвечай очень кратко, 1–3 предложения.",
    "normal": "",
    "long":   "Отвечай подробно, с примерами и пояснениями.",
    "code":   "Отвечай преимущественно кодом, с краткими комментариями.",
}


async def build_messages(uid, user_text):
    await db.add_dialog(uid, "user", user_text)
    if await db.count_dialog(uid) > cfg.DIALOG_MAX:
        await summarize_memory(uid)

    user = await db.get_user(uid)
    style = STYLES.get(user.get("style", "normal"), "")

    dialog = await db.get_dialog(uid, limit=16)
    summary = await db.get_summary(uid)

    messages = [{"role": "system", "content": SYSTEM_PROMPT + (" " + style if style else "")}]
    if summary:
        messages.append({"role": "system", "content": f"Контекст прошлого диалога:\n{summary}"})
    for m in dialog:
        role = "assistant" if m["role"] == "ai" else "user"
        messages.append({"role": role, "content": m["text"]})
    return messages


async def summarize_memory(uid):
    dialog = await db.get_dialog(uid, limit=60)
    if len(dialog) < cfg.DIALOG_KEEP + 12:
        return
    old = dialog[:-cfg.DIALOG_KEEP]
    summary_old = await db.get_summary(uid)
    text_old = "\n".join(f"{m['role']}: {m['text']}" for m in old)
    msgs = [
        {"role": "system", "content": "Сократи диалог в 3–5 предложениях, сохрани суть."},
        {"role": "user", "content": f"Старое: {summary_old}\n\nДиалог:\n{text_old[:4000]}"},
    ]
    s, _ = await brain.ask(msgs, model_key=DEFAULT_MODEL, temp=0.3)
    if s and len(s) > 20:
        await db.set_summary(uid, s[:800])
        await db.trim_dialog(uid, cfg.DIALOG_KEEP)


# ═══════════════════════ КНОПКИ ═══════════════════════
def chat_kb():
    kb = InlineKeyboardBuilder()
    kb.button(text="🔄 Новый чат", callback_data="chat:new")
    kb.button(text="📜 История", callback_data="chat:history")
    kb.button(text="⚙️ Настройки", callback_data="chat:settings")
    kb.adjust(3)
    return kb.as_markup()


def models_kb(current="gpt4o"):
    kb = InlineKeyboardBuilder()
    for key, m in MODELS.items():
        check = "✅ " if key == current else ""
        kb.button(text=f"{check}{m['emoji']} {m['label']}", callback_data=f"model:{key}")
    kb.adjust(2)
    kb.row(text="⬅️ Назад", callback_data="chat:back")
    return kb.as_markup()


def settings_kb(current_model="gpt4o", current_style="normal"):
    kb = InlineKeyboardBuilder()
    kb.button(text="🤖 Выбрать модель", callback_data="chat:models")
    kb.button(text=f"✍️ Стиль: {current_style}", callback_data="chat:style")
    kb.button(text="📴 Режим оффлайн", callback_data="chat:offline")
    kb.button(text="🧹 Очистить память", callback_data="chat:clear")
    kb.adjust(1)
    kb.row(text="⬅️ Назад", callback_data="chat:back")
    return kb.as_markup()


def style_kb(current="normal"):
    kb = InlineKeyboardBuilder()
    for key, label in (("short", "Кратко"), ("normal", "Обычно"), ("long", "Подробно"), ("code", "Код")):
        check = "✅ " if key == current else ""
        kb.button(text=f"{check}{label}", callback_data=f"style:{key}")
    kb.adjust(2)
    kb.row(text="⬅️ Назад", callback_data="chat:settings")
    return kb.as_markup()


# ═══════════════════════ ЧАТ ═══════════════════════
async def chat_reply(uid, user_text):
    user = await db.get_user(uid)
    model_key = user.get("model", DEFAULT_MODEL)

    if model_key == "offline":
        txt = "📴 Оффлайн-режим. Переключите модель в «Настройках» на 🟢 GPT-4o-mini."
        await db.add_dialog(uid, "ai", txt[:3000])
        return txt, "📴 оффлайн"

    # 1) реальный поиск (если запрос похож на вопрос-факт)
    src_summary, used, n = await real_search(user_text)

    # 2) ИИ-синтез на основе реальных источников
    messages = await build_messages(uid, user_text)
    if src_summary:
        messages.insert(1, {"role": "system",
                            "content": f"Реальные источники (опирайся только на них):\n{src_summary[:3000]}"})

    text, src = "", ""
    try:
        text, src = await asyncio.wait_for(
            brain.ask(messages, model_key=model_key, temp=0.5),
            timeout=cfg.REPLY_TIMEOUT
        )
    except asyncio.TimeoutError:
        text, src = "", ""

    if not text:
        if src_summary:
            text = src_summary
            src = f"реальные источники ({n})"
        else:
            text = "⚠️ Не удалось получить ответ. Попробуйте переформулировать."
            src = "ошибка"
    else:
        if src_summary:
            src = f"{src} + источники ({n})"

    await db.add_dialog(uid, "ai", text[:3000])
    return text, src


def format_answer(query, text, src):
    lines = [
        "<b>✦ NeAI</b>",
        f"<code>запрос: {esc(query[:60])}</code>",
        f"<code>источник: {esc(src) if src else '—'}</code>",
        "",
        esc(text),
    ]
    return "\n".join(lines)


# ═══════════════════════ ОБРАБОТЧИКИ ═══════════════════════
@dp.message(Command("start"))
async def cmd_start(m: types.Message):
    user = await db.get_user(m.from_user.id)
    mk = MODELS.get(user.get("model", DEFAULT_MODEL), MODELS[DEFAULT_MODEL])
    up = fmt_uptime(time.time() - START_TIME)
    await m.answer(
        f"<b>✦ NeAI v{cfg.VERSION}</b>\n"
        f"<code>аптайм: {up}</code>\n"
        f"<code>режим: {mk['emoji']} {mk['label']}</code>\n\n"
        f"Напиши вопрос — NeAI ищет по реальным источникам и отвечает.",
        reply_markup=chat_kb(), parse_mode="HTML"
    )


@dp.callback_query(F.data == "chat:new")
async def cb_new_chat(c: CallbackQuery):
    try:
        await c.answer()
    except Exception:
        pass
    try:
        await db.clear_dialog(c.from_user.id)
        await c.message.answer("🆕 Новый чат. Память очищена.", reply_markup=chat_kb())
    except Exception:
        pass


@dp.callback_query(F.data == "chat:history")
async def cb_history(c: CallbackQuery):
    try:
        await c.answer()
    except Exception:
        pass
    try:
        dialog = await db.get_dialog(c.from_user.id, limit=10)
        if not dialog:
            await c.message.answer("📜 История пуста.", reply_markup=chat_kb())
            return
        lines = [f"{'🧑' if m['role']=='user' else '🤖'} {m['text'][:200]}" for m in dialog]
        await c.message.answer("📜 Последние сообщения:\n\n" + "\n\n".join(lines),
                               parse_mode="HTML", disable_web_page_preview=True,
                               reply_markup=chat_kb())
    except Exception:
        pass


@dp.callback_query(F.data == "chat:settings")
async def cb_settings(c: CallbackQuery):
    try:
        await c.answer()
    except Exception:
        pass
    try:
        user = await db.get_user(c.from_user.id)
        await c.message.answer(
            "⚙️ Настройки NeAI",
            reply_markup=settings_kb(user.get("model", DEFAULT_MODEL), user.get("style", "normal"))
        )
    except Exception as e:
        log.warning("cb_settings: %s", e)


@dp.callback_query(F.data == "chat:models")
async def cb_models(c: CallbackQuery):
    try:
        await c.answer()
    except Exception:
        pass
    try:
        user = await db.get_user(c.from_user.id)
        await c.message.answer("🤖 Выбери модель:",
                               reply_markup=models_kb(user.get("model", DEFAULT_MODEL)))
    except Exception:
        pass


@dp.callback_query(F.data.startswith("model:"))
async def cb_model(c: CallbackQuery):
    key = c.data.split(":", 1)[1]
    if key not in MODELS:
        try:
            await c.answer("Неизвестная модель")
        except Exception:
            pass
        return
    try:
        await db.set_model(c.from_user.id, key)
        m = MODELS[key]
        await c.answer(f"Модель: {m['label']}")
    except Exception:
        pass


@dp.callback_query(F.data == "chat:style")
async def cb_style(c: CallbackQuery):
    try:
        await c.answer()
    except Exception:
        pass
    try:
        user = await db.get_user(c.from_user.id)
        await c.message.answer("✍️ Стиль ответа:",
                               reply_markup=style_kb(user.get("style", "normal")))
    except Exception:
        pass


@dp.callback_query(F.data.startswith("style:"))
async def cb_set_style(c: CallbackQuery):
    key = c.data.split(":", 1)[1]
    if key not in ("short", "normal", "long", "code"):
        try:
            await c.answer()
        except Exception:
            pass
        return
    try:
        await db.set_style(c.from_user.id, key)
        await c.answer(f"Стиль: {key}")
    except Exception:
        pass


@dp.callback_query(F.data == "chat:offline")
async def cb_offline(c: CallbackQuery):
    try:
        await c.answer()
    except Exception:
        pass
    try:
        user = await db.get_user(c.from_user.id)
        cur = user.get("model", DEFAULT_MODEL)
        new = "gpt4o" if cur == "offline" else "offline"
        await db.set_model(c.from_user.id, new)
        mk = MODELS[new]
        await c.message.answer(f"📴 Режим переключён: {mk['emoji']} {mk['label']}",
                               reply_markup=chat_kb())
    except Exception as e:
        log.warning("cb_offline: %s", e)


@dp.callback_query(F.data == "chat:clear")
async def cb_clear(c: CallbackQuery):
    try:
        await c.answer()
    except Exception:
        pass
    try:
        await db.clear_dialog(c.from_user.id)
        await c.message.answer("🧹 Память очищена.", reply_markup=chat_kb())
    except Exception:
        pass


@dp.callback_query(F.data == "chat:back")
async def cb_back(c: CallbackQuery):
    try:
        await c.answer()
    except Exception:
        pass
    try:
        await c.message.answer("Главное меню.", reply_markup=chat_kb())
    except Exception:
        pass


@dp.message(Command("clear"))
async def cmd_clear(m: types.Message):
    try:
        await db.clear_dialog(m.from_user.id)
        await m.answer("🧹 Память очищена.", reply_markup=chat_kb())
    except Exception:
        pass


@dp.message(Command("help"))
async def cmd_help(m: types.Message):
    await m.answer(
        "<b>NeAI</b> — как ChatGPT, с реальными источниками.\n\n"
        "• Просто напиши вопрос — NeAI поищет и ответит.\n"
        "• Кнопки: 🔄 Новый чат · 📜 История · ⚙️ Настройки.\n"
        "• В настройках: модель, стиль, оффлайн-режим.",
        parse_mode="HTML", reply_markup=chat_kb()
    )


@dp.message(F.text & ~F.text.startswith("/"))
async def on_text(m: types.Message):
    uid = m.from_user.id
    ok, wait = check_rate(uid)
    if not ok:
        return await m.answer(f"⏳ Слишком много запросов. Повторите через {wait} с.")

    q = m.text.strip()
    try:
        await bot.send_chat_action(uid, "typing")
    except Exception:
        pass

    placeholder = None
    try:
        placeholder = await m.answer("…", reply_markup=chat_kb())
    except Exception:
        pass

    text, src = await chat_reply(uid, q)
    answer = format_answer(q, text, src)

    chunks = split_msg(answer, 3800)
    first = chunks[0]
    sent = False
    if placeholder:
        try:
            await placeholder.edit_text(first, parse_mode="HTML", disable_web_page_preview=True)
            sent = True
        except Exception:
            sent = False
    if not sent:
        try:
            await m.answer(first, parse_mode="HTML", disable_web_page_preview=True)
        except Exception:
            pass
    for ch in chunks[1:]:
        try:
            await m.answer(ch, parse_mode="HTML", disable_web_page_preview=True)
        except Exception:
            pass


# ═══════════════════════ ЗАПУСК ═══════════════════════
async def main():
    log.info("NeAI v%s запущен (реальные источники + бесплатный ИИ)", cfg.VERSION)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
