# -*- coding: utf-8 -*-
"""
NeAI v216.0 — чат с реальными источниками + генерация фото и видео через fal.ai.
"""
import os, re, json, asyncio, aiohttp, time, logging, sqlite3
from collections import defaultdict
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, BufferedInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger("neai")


class Config:
    BOT_TOKEN = os.getenv("BOT_TOKEN", "")
    VERSION = "216.0"
    DIALOG_MAX, DIALOG_KEEP = 60, 24
    RATE_BUCKET, RATE_WINDOW = 300, 60

    AI_TIMEOUT = 8.0
    VQD_TIMEOUT = 3.0
    PROV_TIMEOUT = 24.0
    REPLY_TIMEOUT = 58.0
    SEARCH_GLOBAL_TIMEOUT = 14.0
    SOURCE_TIMEOUT = 4.0
    START_TIME = time.time()
    FAL_KEY = os.getenv("FAL_KEY", "").strip()
    MEDIA_TIMEOUT = 600


cfg = Config()
if not cfg.BOT_TOKEN:
    raise SystemExit("ОШИБКА: BOT_TOKEN не установлен")

bot = Bot(token=cfg.BOT_TOKEN)
dp = Dispatcher()
START_TIME = time.time()


# ═══════════════════════ МОДЕЛИ ═══════════════════════
MODELS = {
    "auto": {"label": "Авто (Kilo → Horde → Pollinations)", "emoji": "🧠", "ddg": None},
    "kilo": {"label": "Kilo AI — бесплатные модели", "emoji": "⚡", "ddg": None},
    "horde": {"label": "AI Horde — резерв", "emoji": "🌐", "ddg": None},
    "pollinations": {"label": "Pollinations — резерв", "emoji": "🌸", "ddg": None},
    "offline": {"label": "Оффлайн", "emoji": "📴", "ddg": None},
}
DEFAULT_MODEL = "auto"
LEGACY_MODELS = {"gpt4o": "auto", "claude": "auto", "llama": "auto", "mistral": "auto", "deepseek": "auto", "o3mini": "auto"}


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
        CREATE TABLE IF NOT EXISTS users(uid INTEGER PRIMARY KEY, model TEXT DEFAULT 'auto', style TEXT DEFAULT 'normal', last_seen INTEGER);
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
        if not r:
            return {"uid": uid, "model": DEFAULT_MODEL, "style": "normal"}
        user = dict(r[0])
        if user.get("model") in LEGACY_MODELS:
            user["model"] = LEGACY_MODELS[user["model"]]
            await self.set_model(uid, user["model"])
        return user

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
                                  "User-Agent": "NeAI-Bot/216.0"}, timeout=4)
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
    results = []
    async with aiohttp.ClientSession() as s:
        tasks = [_run_src(s, t, e, fn, q) for t, e, fn, _ in SOURCES]
        for coro in asyncio.as_completed(tasks):
            try:
                res = await asyncio.wait_for(coro, timeout=cfg.SOURCE_TIMEOUT + 1)
                if res:
                    results.append(res)
            except Exception:
                pass

    results.sort(key=lambda x: x[0])
    parts, used = [], []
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


# ═══════════════════════ ИИ-МОЗГ ═══════════════════════
class Brain:
    KILO_BASE = "https://ai-gateway.kilo.ai/api/v1"
    HORDE_BASE = "https://oai.aihorde.net/v1"
    ANON_HORDE_KEY = "0000000000"

    def __init__(self):
        self.ok = 0
        self.fail = 0
        self._kilo_model = None
        self._kilo_models_ts = 0
        self._horde_model = None
        self._horde_models_ts = 0
        self.cooldowns = {}
        self.last_errors = {}

    async def _get_json(self, url, headers=None, timeout=8):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers or {}, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                    if r.status == 200:
                        return await r.json(content_type=None)
        except Exception as exc:
            log.info("GET %s: %s", url, exc)
        return None

    async def _kilo_free_model(self):
        if self._kilo_model and time.time() - self._kilo_models_ts < 900:
            return self._kilo_model
        data = await self._get_json(self.KILO_BASE + "/models", timeout=10)
        ids = [x.get("id", "") for x in (data or {}).get("data", []) if isinstance(x, dict)]
        free = [x for x in ids if x.endswith(":free")]
        preferred = ("kilo-auto/free", "minimax/minimax-m2.1:free", "z-ai/glm-5:free")
        chosen = next((x for p in preferred for x in free if x == p), None)
        if not chosen and free:
            chosen = free[0]
        if not chosen:
            chosen = "kilo-auto/free"
        if chosen:
            self._kilo_model = chosen
            self._kilo_models_ts = time.time()
        return chosen

    async def _horde_text_model(self):
        if self._horde_model and time.time() - self._horde_models_ts < 300:
            return self._horde_model
        data = await self._get_json(self.HORDE_BASE + "/models", timeout=8)
        names = []
        if isinstance(data, list):
            names = [x.get("name") for x in data if isinstance(x, dict) and x.get("name")]
        elif isinstance(data, dict):
            names = [x.get("name") for x in data.get("data", []) if isinstance(x, dict) and x.get("name")]
        preferred_terms = ("llama", "qwen", "mistral", "hermes", "command")
        chosen = next((n for term in preferred_terms for n in names if term in n.lower()), None)
        if chosen:
            self._horde_model = chosen
            self._horde_models_ts = time.time()
        return chosen

    @staticmethod
    def _extract_openai(data):
        try:
            content = data["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "\n".join(x.get("text", "") for x in content if isinstance(x, dict))
            return content.strip() if isinstance(content, str) else ""
        except (KeyError, IndexError, TypeError):
            return ""

    async def _openai_compatible(self, provider, base, model, messages, timeout=24, headers=None):
        now = time.time()
        until = self.cooldowns.get(provider, 0)
        if until > now:
            log.info("Skip %s: cooldown %.0fs", provider, until - now)
            return ""
        request_headers = {"Content-Type": "application/json", "User-Agent": "NeAI-Telegram/216"}
        request_headers.update(headers or {})
        payload = {"model": model, "messages": messages, "temperature": 0.6,
                   "max_tokens": 1800, "stream": False}
        try:
            timeout_cfg = aiohttp.ClientTimeout(total=timeout, connect=8, sock_read=timeout)
            async with aiohttp.ClientSession(timeout=timeout_cfg) as session:
                async with session.post(base + "/chat/completions", headers=request_headers,
                                        json=payload) as r:
                    body = await r.text()
                    if r.status == 429:
                        retry = r.headers.get("Retry-After", "")
                        try:
                            delay = max(30, min(900, int(float(retry)))) if retry else 120
                        except (TypeError, ValueError):
                            delay = 120
                        self.cooldowns[provider] = time.time() + delay
                        self.last_errors[provider] = f"лимит запросов, пауза {delay} сек."
                        log.warning("%s rate limited (429); cooldown %ss", provider, delay)
                        return ""
                    if r.status in (401, 403, 404):
                        self.cooldowns[provider] = time.time() + 600
                        self.last_errors[provider] = f"HTTP {r.status}: провайдер недоступен/модель не разрешена"
                        log.warning("%s HTTP %s: %s", provider, r.status, body[:220])
                        return ""
                    if r.status >= 500:
                        self.cooldowns[provider] = time.time() + 45
                        self.last_errors[provider] = f"серверная ошибка HTTP {r.status}"
                        log.warning("%s HTTP %s: %s", provider, r.status, body[:220])
                        return ""
                    if r.status != 200:
                        self.last_errors[provider] = f"HTTP {r.status}"
                        log.warning("%s HTTP %s: %s", provider, r.status, body[:220])
                        return ""
                    try:
                        data = json.loads(body)
                    except json.JSONDecodeError:
                        self.last_errors[provider] = "неверный формат ответа"
                        return ""
                    answer = self._extract_openai(data)
                    if answer and not is_bad_answer(answer):
                        self.cooldowns.pop(provider, None)
                        self.last_errors.pop(provider, None)
                        return answer
                    self.last_errors[provider] = "пустой/неподходящий ответ"
        except (asyncio.TimeoutError, aiohttp.ClientError) as exc:
            self.cooldowns[provider] = time.time() + 25
            self.last_errors[provider] = "тайм-аут или сетевая ошибка"
            log.warning("%s network/timeout: %s", provider, exc)
        except Exception as exc:
            self.last_errors[provider] = str(exc)[:160]
            log.exception("Unexpected %s error", provider)
        return ""

    async def _kilo(self, messages):
        model = await self._kilo_free_model()
        if not model:
            log.info("Kilo: no live :free model found")
            return ""
        return await self._openai_compatible("kilo", self.KILO_BASE, model, messages, timeout=28)

    async def _horde(self, messages):
        model = await self._horde_text_model()
        if not model:
            log.info("AI Horde: no online text workers/models")
            return ""
        headers = {"Authorization": f"Bearer {self.ANON_HORDE_KEY}", "Content-Type": "application/json"}
        return await self._openai_compatible("horde", self.HORDE_BASE, model, messages, timeout=40, headers=headers)

    async def _polli(self, messages, temp=0.6):
        if self.cooldowns.get("pollinations", 0) > time.time():
            return ""
        for url in ("https://text.pollinations.ai/openai", "https://text.pollinations.ai/"):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post(url, json={"model": "openai", "messages": messages,
                                                        "temperature": temp},
                                            timeout=aiohttp.ClientTimeout(total=22)) as r:
                        body = await r.text()
                        if r.status == 429:
                            self.cooldowns["pollinations"] = time.time() + 120
                            self.last_errors["pollinations"] = "лимит запросов (429)"
                            continue
                        if r.status >= 500:
                            self.cooldowns["pollinations"] = time.time() + 45
                            self.last_errors["pollinations"] = f"HTTP {r.status}"
                            continue
                        if r.status != 200 or not body:
                            continue
                        try:
                            data = json.loads(body)
                            answer = self._extract_openai(data) if isinstance(data, dict) else ""
                            if not answer and isinstance(data, dict):
                                answer = data.get("text", "")
                        except json.JSONDecodeError:
                            answer = body.strip()
                        if isinstance(answer, str) and answer.strip() and not is_bad_answer(answer):
                            self.cooldowns.pop("pollinations", None)
                            self.last_errors.pop("pollinations", None)
                            return answer.strip()
            except Exception as exc:
                self.cooldowns["pollinations"] = time.time() + 25
                self.last_errors["pollinations"] = "сетевая ошибка"
                log.info("Pollinations error: %s", exc)
        return ""

    async def ask(self, messages, model_key="auto", temp=0.6):
        if model_key == "offline":
            return "", "offline"
        routes = {
            "auto": [(self._kilo, "⚡ Kilo AI"), (self._horde, "🌐 AI Horde"),
                     (lambda m: self._polli(m, temp), "🌸 Pollinations")],
            "kilo": [(self._kilo, "⚡ Kilo AI"), (self._horde, "🌐 AI Horde"),
                     (lambda m: self._polli(m, temp), "🌸 Pollinations")],
            "horde": [(self._horde, "🌐 AI Horde"), (self._kilo, "⚡ Kilo AI"),
                      (lambda m: self._polli(m, temp), "🌸 Pollinations")],
            "pollinations": [(lambda m: self._polli(m, temp), "🌸 Pollinations"),
                             (self._kilo, "⚡ Kilo AI"), (self._horde, "🌐 AI Horde")],
        }
        for call, label in routes.get(model_key, routes["auto"]):
            try:
                answer = await asyncio.wait_for(call(messages), timeout=42)
            except asyncio.TimeoutError:
                answer = ""
            if answer:
                self.ok += 1
                return answer, label
        self.fail += 1
        return "", ""


brain = Brain()

# ═══════════════════════ ГЕНЕРАЦИЯ ФОТО/ВИДЕО (fal.ai) ═══════════════════════
MEDIA_PENDING = {}
FAL_BASE = "https://queue.fal.run"


async def fal_generate(endpoint, payload):
    """Submit a fal job and wait for its result using the official queue REST flow."""
    if not cfg.FAL_KEY:
        raise RuntimeError("Не настроен FAL_KEY")
    headers = {"Authorization": f"Key {cfg.FAL_KEY}", "Content-Type": "application/json"}
    timeout = aiohttp.ClientTimeout(total=45)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(f"{FAL_BASE}/{endpoint}", json=payload, headers=headers) as resp:
            raw = await resp.text()
            if resp.status >= 400:
                raise RuntimeError(f"fal вернул HTTP {resp.status}: {raw[:300]}")
            job = json.loads(raw)
        status_url = job.get("status_url")
        response_url = job.get("response_url")
        if not status_url or not response_url:
            if job.get("images") or job.get("video"):
                return job
            raise RuntimeError("fal не вернул адреса очереди генерации")
        deadline = time.time() + cfg.MEDIA_TIMEOUT
        while time.time() < deadline:
            await asyncio.sleep(3)
            async with session.get(status_url, headers={"Authorization": f"Key {cfg.FAL_KEY}"}) as resp:
                raw = await resp.text()
                if resp.status >= 400:
                    raise RuntimeError(f"Ошибка проверки задачи fal: HTTP {resp.status}")
                state = json.loads(raw)
            status = state.get("status", "")
            if status == "COMPLETED":
                async with session.get(response_url, headers={"Authorization": f"Key {cfg.FAL_KEY}"}) as resp:
                    raw = await resp.text()
                    if resp.status >= 400:
                        raise RuntimeError(f"Не удалось получить результат fal: HTTP {resp.status}")
                    return json.loads(raw)
            if status in ("FAILED", "CANCELLED"):
                raise RuntimeError("fal не смог выполнить генерацию. Попробуй изменить описание.")
        raise RuntimeError("Генерация заняла слишком много времени. Попробуй ещё раз позже.")


async def download_media(url, max_bytes):
    timeout = aiohttp.ClientTimeout(total=180)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                raise RuntimeError(f"Не удалось скачать результат (HTTP {resp.status})")
            length = int(resp.headers.get("Content-Length", "0") or 0)
            if length and length > max_bytes:
                raise RuntimeError("Файл слишком большой для отправки в Telegram")
            data = await resp.read()
            if len(data) > max_bytes:
                raise RuntimeError("Файл слишком большой для отправки в Telegram")
            return data


async def generate_image(message, prompt):
    result = await fal_generate("fal-ai/flux-pro/v1.1-ultra", {
        "prompt": prompt,
        "num_images": 1,
        "image_size": "landscape_4_3",
        "output_format": "jpeg",
    })
    images = result.get("images") or []
    if not images or not images[0].get("url"):
        raise RuntimeError("Сервис не вернул готовое изображение")
    data = await download_media(images[0]["url"], 9 * 1024 * 1024)
    await message.answer_photo(BufferedInputFile(data, filename="neai_image.jpg"),
                               caption="✨ Готово! Фото создано NeAI · FLUX 1.1 Pro Ultra")


async def generate_video(message, prompt):
    result = await fal_generate("fal-ai/kling-video/v3/pro/text-to-video", {
        "prompt": prompt,
        "duration": 5,
        "generate_audio": False,
        "aspect_ratio": "16:9",
    })
    video = result.get("video") or {}
    url = video.get("url")
    if not url:
        raise RuntimeError("Сервис не вернул готовое видео")
    data = await download_media(url, 49 * 1024 * 1024)
    await message.answer_video(BufferedInputFile(data, filename="neai_video.mp4"),
                               caption="🎬 Готово! Видео создано NeAI · Kling 3.0 Pro")


# ═══════════════════════ ПРОМПТ ═══════════════════════
SYSTEM_PROMPT = (
    "Ты — NeAI, дружелюбный и очень умный ИИ-ассистент, работающий как ChatGPT. "
    "Отвечай на языке пользователя. Будь точным, полезным и по делу. "
    "Структурируй длинные ответы: краткий вывод, затем объяснение, шаги и примеры. "
    "Не выдумывай факты. Если не знаешь — честно скажи. "
    "Если даны реальные источники — используй их как подтверждение, но не утверждай, что они покрывают всё. "
    "Если вопрос неоднозначен, задай один уточняющий вопрос. Для кода давай законченные решения и объясняй, куда их вставлять. "
    "Не обещай абсолютную точность; явно отмечай неопределённость и ограничения."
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

    dialog = await db.get_dialog(uid, limit=12)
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
    kb.button(text="🧠 NeAI — открыть чат", callback_data="chat:neai")
    kb.button(text="⚡ Другие ИИ", callback_data="chat:models")
    kb.button(text="🖼 Создать фото", callback_data="media:image")
    kb.button(text="🎬 Создать видео", callback_data="media:video")
    kb.button(text="🔄 Новый чат", callback_data="chat:new")
    kb.button(text="📜 История", callback_data="chat:history")
    kb.button(text="⚙️ Настройки", callback_data="chat:settings")
    kb.adjust(1, 2, 2, 2)
    return kb.as_markup()


def models_kb(current="auto"):
    kb = InlineKeyboardBuilder()
    for key, m in MODELS.items():
        check = "✅ " if key == current else ""
        kb.button(text=f"{check}{m['emoji']} {m['label']}", callback_data=f"model:{key}")
    kb.adjust(2)
    kb.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="chat:back"))
    return kb.as_markup()


def settings_kb(current_model="auto", current_style="normal"):
    kb = InlineKeyboardBuilder()
    kb.button(text="🤖 Выбрать модель", callback_data="chat:models")
    kb.button(text=f"✍️ Стиль: {current_style}", callback_data="chat:style")
    kb.button(text="📴 Режим оффлайн", callback_data="chat:offline")
    kb.button(text="🧹 Очистить память", callback_data="chat:clear")
    kb.adjust(1)
    kb.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="chat:back"))
    return kb.as_markup()


def style_kb(current="normal"):
    kb = InlineKeyboardBuilder()
    for key, label in (("short", "Кратко"), ("normal", "Обычно"), ("long", "Подробно"), ("code", "Код")):
        check = "✅ " if key == current else ""
        kb.button(text=f"{check}{label}", callback_data=f"style:{key}")
    kb.adjust(2)
    kb.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="chat:settings"))
    return kb.as_markup()


# ═══════════════════════ ЧАТ ═══════════════════════
async def chat_reply(uid, user_text):
    user = await db.get_user(uid)
    model_key = user.get("model", DEFAULT_MODEL)

    if model_key == "offline":
        txt = "📴 Оффлайн-режим включён. Откройте настройки и выберите автоматический режим ИИ."
        await db.add_dialog(uid, "ai", txt[:3000])
        return txt, "📴 оффлайн"

    src_summary, used, n = "", [], 0
    low_query = user_text.lower()
    search_hints = ("кто такой", "кто такая", "что такое", "когда", "где", "сколько",
                    "последн", "сейчас", "сегодня", "погода", "курс", "новост",
                    "цена", "версия", "найди", "источник", "исследован")
    if len(user_text) >= 12 and any(h in low_query for h in search_hints):
        try:
            src_summary, used, n = await asyncio.wait_for(real_search(user_text), timeout=8.0)
        except asyncio.TimeoutError:
            src_summary, used, n = "", [], 0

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
            cooldowns = [max(0, int(v - time.time())) for v in brain.cooldowns.values() if v > time.time()]
            wait_s = min(cooldowns) if cooldowns else 30
            text = ("⚠️ Сейчас бесплатные ИИ-провайдеры перегружены или временно недоступны. "
                    f"Я уже проверил резервные подключения. Попробуй ещё раз примерно через {max(1, (wait_s + 59) // 60)} мин. "
                    "Твой вопрос не потерян — отправь его повторно, когда сервисы освободятся.")
            src = "все провайдеры временно недоступны"
    else:
        if src_summary:
            src = f"{src} + источники ({n})"

    if src != "все провайдеры временно недоступны":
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
        f"Нажми «🧠 NeAI» и напиши вопрос. Можно также создавать фото и видео кнопками ниже.",
        reply_markup=chat_kb(), parse_mode="HTML"
    )


@dp.callback_query(F.data == "chat:neai")
async def cb_neai(c: CallbackQuery):
    await c.answer("NeAI готов к диалогу")
    try:
        await c.message.edit_text(
            "🧠 <b>NeAI — твой ИИ-ассистент</b>\n\nНапиши сообщение в чат: я помогу с вопросами, объяснениями, текстами, идеями и программированием. Учитываю историю диалога. Если один ИИ недоступен, попробую следующий.",
            parse_mode="HTML", reply_markup=chat_kb())
    except Exception:
        await c.message.answer("🧠 NeAI готов! Напиши свой вопрос сообщением.", reply_markup=chat_kb())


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
        lines = [f"{'🧑' if m['role']=='user' else '🤖'} {esc(m['text'][:200])}" for m in dialog]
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
        text = "⚙️ <b>Настройки NeAI</b>\nВыбери нужный пункт:"
        markup = settings_kb(user.get("model", DEFAULT_MODEL), user.get("style", "normal"))
        try:
            await c.message.edit_text(text, parse_mode="HTML", reply_markup=markup)
        except Exception:
            await c.message.answer(text, parse_mode="HTML", reply_markup=markup)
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
        await c.message.edit_text("⚡ <b>Выбери ИИ-провайдера:</b>\nАвто попробует Kilo, затем AI Horde и Pollinations. Доступность бесплатных сервисов меняется.",
                                  parse_mode="HTML", reply_markup=models_kb(user.get("model", DEFAULT_MODEL)))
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
        user = await db.get_user(c.from_user.id)
        await c.message.edit_text(
            f"🤖 Выбрана модель: {m['emoji']} <b>{esc(m['label'])}</b>",
            parse_mode="HTML",
            reply_markup=models_kb(user.get("model", DEFAULT_MODEL))
        )
    except Exception as e:
        log.warning("cb_model: %s", e)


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
        user = await db.get_user(c.from_user.id)
        await c.message.edit_text(
            "✍️ Выбери стиль ответа:",
            reply_markup=style_kb(user.get("style", "normal"))
        )
    except Exception as e:
        log.warning("cb_set_style: %s", e)


@dp.callback_query(F.data == "chat:offline")
async def cb_offline(c: CallbackQuery):
    try:
        await c.answer()
    except Exception:
        pass
    try:
        user = await db.get_user(c.from_user.id)
        cur = user.get("model", DEFAULT_MODEL)
        new = "auto" if cur == "offline" else "offline"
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
        "• 🖼 Создать фото и 🎬 Создать видео — генерация через fal.ai (нужен FAL_KEY и оплачиваемые кредиты).\n"
        "• Кнопки: 🔄 Новый чат · 📜 История · ⚙️ Настройки.\n"
        "• В настройках: модель, стиль, оффлайн-режим.",
        parse_mode="HTML", reply_markup=chat_kb()
    )


@dp.callback_query(F.data.in_({"media:image", "media:video"}))
async def cb_media_mode(c: CallbackQuery):
    mode = "image" if c.data == "media:image" else "video"
    MEDIA_PENDING[c.from_user.id] = mode
    await c.answer()
    if not cfg.FAL_KEY:
        await c.message.answer(
            "🔑 Для генерации фото и видео нужен один API-ключ fal.ai.\n"
            "Открой fal.ai/dashboard/keys, создай ключ и добавь его в Render → Environment "
            "как переменную FAL_KEY. Ключ никому не отправляй и не вставляй в код.\n\n"
            "После добавления ключа нажми эту кнопку ещё раз.",
            reply_markup=chat_kb())
        MEDIA_PENDING.pop(c.from_user.id, None)
        return
    kind = "фото" if mode == "image" else "видео"
    kb = InlineKeyboardBuilder()
    kb.button(text="Отмена", callback_data="media:cancel")
    await c.message.answer(f"✍️ Опиши, какое {kind} создать. Напиши одним сообщением подробное описание.",
                           reply_markup=kb.as_markup())


@dp.callback_query(F.data == "media:cancel")
async def cb_media_cancel(c: CallbackQuery):
    MEDIA_PENDING.pop(c.from_user.id, None)
    await c.answer("Отменено")
    await c.message.answer("Главное меню:", reply_markup=chat_kb())


@dp.message(F.text & ~F.text.startswith("/"))
async def on_text(m: types.Message):
    uid = m.from_user.id
    media_mode = MEDIA_PENDING.pop(uid, None)
    if media_mode:
        prompt = (m.text or "").strip()
        if len(prompt) < 4:
            await m.answer("Опиши задачу чуть подробнее (хотя бы несколько слов).")
            MEDIA_PENDING[uid] = media_mode
            return
        if len(prompt) > 1800:
            await m.answer("Описание слишком длинное. Сократи его до 1800 символов.")
            MEDIA_PENDING[uid] = media_mode
            return
        status = await m.answer("⏳ Генерирую фото…" if media_mode == "image" else
                                "⏳ Создаю видео. Это может занять несколько минут…")
        try:
            if media_mode == "image":
                await generate_image(m, prompt)
            else:
                await generate_video(m, prompt)
            await status.delete()
        except Exception as exc:
            log.warning("Media generation (%s) failed: %s", media_mode, exc)
            try:
                await status.edit_text("Не получилось создать медиа: " + str(exc)[:700] +
                                       "\nПроверь FAL_KEY и баланс fal.ai, затем попробуй ещё раз.",
                                       reply_markup=chat_kb())
            except Exception:
                await m.answer("Не получилось создать медиа. Проверь FAL_KEY и баланс fal.ai.",
                                reply_markup=chat_kb())
        return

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
    log.info("NeAI v%s запущен (чат + генерация фото/видео)", cfg.VERSION)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
