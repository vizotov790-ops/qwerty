# -*- coding: utf-8 -*-
"""
NeAI v209.0 — ChatGPT-стиль, режим «Оффлайн» в настройках, все модели отвечают корректно.
"""
import os, re, json, asyncio, aiohttp, time, logging, sqlite3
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
    VERSION = "209.0"
    DIALOG_MAX, DIALOG_KEEP = 60, 24
    RATE_BUCKET, RATE_WINDOW = 300, 60

    AI_TIMEOUT = 7.0
    VQD_TIMEOUT = 3.0
    PROV_TIMEOUT = 3.0
    REPLY_TIMEOUT = 8.0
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


# ═══════════════════════ ОФФЛАЙН-БАЗА ═══════════════════════
OFFLINE_QA = {
    "привет": "Привет! 👋 Я NeAI — бесплатный ИИ-ассистент. Спроси что угодно или нажми кнопки ниже.",
    "здравствуй": "Привет! 👋 Чем могу помочь?",
    "хай": "Привет! 👋 Я здесь. Что обсудим?",
    "как дела": "У меня всё отлично! Готов помогать. Как твои дела?",
    "кто ты": "Я NeAI — бесплатный ИИ-ассистент, работающий как ChatGPT. Могу отвечать на вопросы, помогать с кодом, текстами и задачами.",
    "что ты умеешь": "Я могу: отвечать на вопросы, объяснять темы, помогать с кодом, писать тексты, решать задачи, переводить. Просто спроси!",
    "спасибо": "Пожалуйста! 😊",
    "пока": "До встречи! 👋 Буду рад помочь снова.",
    "столица франции": "🏙 Столица Франции — <b>Париж</b>.",
    "столица россии": "🏙 Столица России — <b>Москва</b>.",
    "столица рф": "🏙 Столица РФ — <b>Москва</b>.",
    "сколько людей на земле": "🌍 Население Земли — около <b>8,1 млрд</b> человек.",
    "население земли": "🌍 Население Земли — около <b>8,1 млрд</b> человек.",
    "сколько планет в солнечной системе": "🪐 <b>8 планет</b>: Меркурий, Венера, Земля, Марс, Юпитер, Сатурн, Уран, Нептун.",
    "кто изобрёл телефон": "📞 <b>Александр Белл</b> (1876).",
    "самая высокая гора": "🏔 <b>Эверест</b> — 8848,86 м.",
    "скорость света": "⚡ Скорость света — <b>299 792 458 м/с</b>.",
    "сколько дней в году": "📅 <b>365</b> (366 в високосный).",
    "что такое фотосинтез": "🌿 Растения превращают свет + воду + CO₂ в глюкозу и кислород.",
    "что такое ии": "🤖 Искусственный интеллект — способность машин решать задачи, требующие мышления.",
    "что такое атом": "⚛️ Атом — наименьшая электрически нейтральная частица химического элемента, состоящая из ядра и электронов.",
    "что такое молекула": "🧪 Молекула — электрически нейтральная частица из двух или более атомов, связанных химически.",
    "формула воды": "💧 Химическая формула воды — H₂O.",
    "формула углекислого газа": "🌫 Формула углекислого газа — CO₂.",
    "самая большая страна": "🌍 Россия — крупнейшая страна мира по площади.",
    "самая маленькая страна": "🏛 Ватикан — наименьшее независимое государство по площади.",
    "кто написал войну и мир": "📚 Роман «Война и мир» написал Лев Толстой.",
    "кто написал евгения онегина": "📚 Роман в стихах «Евгений Онегин» написал Александр Пушкин.",
    "когда закончилась вторая мировая война": "🕊 Вторая мировая война завершилась в 1945 году.",
    "когда началась первая мировая война": "📜 Первая мировая война началась в 1914 году.",
    "сколько градусов в прямом угле": "📐 Прямой угол равен 90°.",
    "сумма углов треугольника": "📐 Сумма внутренних углов любого евклидова треугольника равна 180°.",
    "скорость звука": "🔊 Скорость звука в сухом воздухе при 20 °C — примерно 343 м/с.",
    "что такое алгоритм": "💻 Алгоритм — конечная последовательность понятных шагов для решения задачи.",
    "что такое интернет": "🌐 Интернет — глобальная система взаимосвязанных компьютерных сетей, обменивающихся данными по общим протоколам.",
    "что такое гравитация": "🧲 Гравитация — взаимное притяжение тел, обладающих массой и энергией.",
}


def offline_answer(q):
    ql = q.lower().strip()
    if ql in OFFLINE_QA:
        return OFFLINE_QA[ql]
    for k, v in OFFLINE_QA.items():
        if k in ql or ql in k:
            return v
    # простые правила: математика, перевод и т.п.
    m = re.match(r"^\s*(\d+)\s*([\+\-\*/])\s*(\d+)\s*=?\s*$", ql)
    if m:
        a, op, b = int(m.group(1)), m.group(2), int(m.group(3))
        try:
            if op == "+": res = a + b
            elif op == "-": res = a - b
            elif op == "*": res = a * b
            else: res = a / b if b else "деление на 0"
            return f"🧮 {a} {op} {b} = <b>{res}</b>"
        except Exception:
            pass
    return None


# ═══════════════════════ ИИ-МОЗГ ═══════════════════════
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
        except Exception as e:
            log.warning("DDG vqd: %s", e)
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
        except asyncio.TimeoutError:
            log.warning("DDG chat timeout")
        except Exception as e:
            log.warning("DDG chat exception: %s", e)
        return ""

    async def _polli(self, messages, temp):
        for m in ("openai", "openai-fast", "mistral", "llama"):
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

    async def _freellama(self, messages, temp):
        try:
            async with aiohttp.ClientSession() as s:
                async with s.post("https://api.freellama.org/v1/chat/completions",
                                  json={"model": "llama-3.3-70b", "messages": messages,
                                        "temperature": temp, "max_tokens": 1500},
                                  timeout=aiohttp.ClientTimeout(total=cfg.PROV_TIMEOUT)) as r:
                    if r.status == 200:
                        d = await r.json()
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
        t = await self._freellama(messages, temp)
        if t:
            self.ok += 1
            return t, "🦙 Freellama"
        self.fail += 1
        return "", ""


brain = Brain()


# ═══════════════════════ ПРОМПТ ═══════════════════════
SYSTEM_PROMPT = (
    "Ты — NeAI, дружелюбный и очень умный ИИ-ассистент, работающий как ChatGPT. "
    "Отвечай на языке пользователя. Будь точным, полезным и по делу. "
    "Структурируй длинные ответы: краткий вывод, затем объяснение, шаги и примеры. "
    "Не выдумывай факты. Если не знаешь — честно скажи. "
    "Не добавляй длинных вступлений — сразу к сути. "
    "Если просят код — давай рабочий, цельный, с комментариями. "
    "Соблюдай правила безопасности и не давай вредных советов."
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

    # 1) Оффлайн-режим — всегда мгновенно
    if model_key == "offline":
        off = offline_answer(user_text)
        if not off:
            off = ("📴 Оффлайн-режим: на этот вопрос нет готового ответа в локальной базе.\n"
                   "Переключите модель в «Настройках» на 🟢 GPT-4o-mini, чтобы получить полноценный ответ.")
        await db.add_dialog(uid, "ai", off[:3000])
        return off, "📴 оффлайн"

    # 2) Быстрый оффлайн-ответ (привет, столицы и т.п.) — без сети
    off = offline_answer(user_text)
    if off:
        await db.add_dialog(uid, "ai", off[:3000])
        return off, "⚡ оффлайн"

    # 3) ИИ-мозг с жёстким таймаутом
    messages = await build_messages(uid, user_text)
    src = ""
    try:
        text, src = await asyncio.wait_for(
            brain.ask(messages, model_key=model_key, temp=0.7),
            timeout=cfg.REPLY_TIMEOUT
        )
    except asyncio.TimeoutError:
        text = ""
        src = ""

    if not text:
        text = ("⚠️ Бесплатные модели сейчас не ответили за 7 секунд.\n"
                "Попробуйте ещё раз, выберите другую модель или включите 📴 оффлайн-режим в «Настройках».")
        src = "ошибка"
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
        f"Напиши вопрос — NeAI ответит. В «Настройках» можно выбрать модель, стиль и оффлайн-режим.",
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
        "<b>NeAI</b> — как ChatGPT, бесплатный.\n\n"
        "• Просто напиши вопрос.\n"
        "• Кнопки: 🔄 Новый чат · 📜 История · ⚙️ Настройки.\n"
        "• В настройках: модель, стиль, оффлайн-режим.\n"
        "• Если ИИ не успел за 7 секунд — честно скажет об этом.",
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
    log.info("NeAI v%s запущен (таймаут %s с)", cfg.VERSION, cfg.AI_TIMEOUT)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
