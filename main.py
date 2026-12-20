# -*- coding: utf-8 -*-
"""
NeAI v207.0 — как ChatGPT: выбор моделей по кнопкам, память, история, настройки.
Бесплатно, без ключей (DuckDuckGo AI Chat + Pollinations + Freellama).
"""
import os, re, json, asyncio, aiohttp, random, time, logging, base64, sqlite3
from collections import defaultdict
from dataclasses import dataclass

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import CallbackQuery, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger("neai")


# ═══════════════════════ НАСТРОЙКИ ═══════════════════════
class Config:
    BOT_TOKEN = os.getenv("BOT_TOKEN", "")
    VERSION = "207.0"

    DIALOG_MAX, DIALOG_KEEP = 60, 24
    RATE_BUCKET, RATE_WINDOW = 300, 60

    AI_TIMEOUT = 30.0
    START_TIME = time.time()


cfg = Config()
if not cfg.BOT_TOKEN:
    raise SystemExit("ОШИБКА: BOT_TOKEN не установлен")

bot = Bot(token=cfg.BOT_TOKEN)
dp = Dispatcher()
START_TIME = time.time()


# ═══════════════════════ МОДЕЛИ (бесплатные, через DDG AI Chat) ═══════════════════════
MODELS = {
    "gpt4o": {
        "label": "GPT-4o-mini",
        "emoji": "🟢",
        "ddg": "gpt-4o-mini",
        "desc": "быстрая и умная (OpenAI)",
    },
    "claude": {
        "label": "Claude 3 Haiku",
        "emoji": "🟣",
        "ddg": "claude-3-haiku-20240307",
        "desc": "аккуратные ответы (Anthropic)",
    },
    "llama": {
        "label": "Llama 3.3 70B",
        "emoji": "🔵",
        "ddg": "llama-3.3-70b",
        "desc": "открытая модель (Meta)",
    },
    "mistral": {
        "label": "Mistral Small",
        "emoji": "🟠",
        "ddg": "mistralai/Mistral-Small-24B-Instruct-2501",
        "desc": "быстрая (Mistral AI)",
    },
    "deepseek": {
        "label": "DeepSeek R1",
        "emoji": "🟡",
        "ddg": "deepseek-r1",
        "desc": "сильна в логике (DeepSeek)",
    },
    "o3mini": {
        "label": "o3-mini",
        "emoji": "⚫",
        "ddg": "o3-mini",
        "desc": "быстрая reasoning-модель (OpenAI)",
    },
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
        if r:
            return dict(r[0])
        return {"uid": uid, "model": DEFAULT_MODEL, "style": "normal"}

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


# ═══════════════════════ ИИ-МОЗГ (DDG AI Chat + резервы) ═══════════════════════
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
                timeout=aiohttp.ClientTimeout(total=8),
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
                payload = {"model": model, "messages": messages}
                out = []
                async with s.post("https://duckduckgo.com/duckchat/v1/chat",
                                  headers=headers, json=payload,
                                  timeout=aiohttp.ClientTimeout(total=cfg.AI_TIMEOUT)) as r:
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
                if text and not is_css_or_html(text):
                    return clean_text(text)
        except Exception:
            pass
        return ""

    async def ask(self, messages, model_key="gpt4o", temp=0.7):
        model = MODELS.get(model_key, MODELS[DEFAULT_MODEL])
        t = await self._ddg_chat(messages, model["ddg"])
        if t:
            self.ok += 1
            return t
        # fallback: если выбранная модель не ответила — пробуем GPT-4o-mini
        if model_key != "gpt4o":
            t = await self._ddg_chat(messages, MODELS["gpt4o"]["ddg"])
            if t:
                self.ok += 1
                return t
        self.fail += 1
        return ""


brain = Brain()


# ═══════════════════════ СИСТЕМНЫЙ ПРОМПТ ═══════════════════════
SYSTEM_PROMPT = (
    "Ты — NeAI, дружелюбный и очень умный ИИ-ассистент, работающий как ChatGPT. "
    "Отвечай на языке пользователя. Будь точным, полезным и по делу. "
    "Структурируй длинные ответы: краткий вывод, затем объяснение, шаги и примеры. "
    "Используй Markdown, списки и блоки кода там, где это уместно. "
    "Не выдумывай факты, источники и цитаты. Если не знаешь — честно скажи. "
    "Не добавляй длинных вступлений — сразу к сути. "
    "Если пользователь просит код — давай рабочий, цельный, с комментариями."
)


async def build_messages(uid, user_text):
    await db.add_dialog(uid, "user", user_text)
    if await db.count_dialog(uid) > cfg.DIALOG_MAX:
        await summarize_memory(uid)
    dialog = await db.get_dialog(uid, limit=16)
    summary = await db.get_summary(uid)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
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
    s = await brain.ask(msgs, model_key="gpt4o", temp=0.3)
    if s and len(s) > 20:
        await db.set_summary(uid, s[:800])
        await db.trim_dialog(uid, cfg.DIALOG_KEEP)


# ═══════════════════════ КНОПКИ ═══════════════════════
def chat_kb(model_key: str = "gpt4o"):
    kb = InlineKeyboardBuilder()
    kb.button(text="🔄 Новый чат", callback_data="chat:new")
    kb.button(text="📜 История", callback_data="chat:history")
    kb.button(text="⚙️ Настройки", callback_data="chat:settings")
    kb.adjust(3)
    return kb.as_markup()


def models_kb(current: str = "gpt4o"):
    kb = InlineKeyboardBuilder()
    for key, m in MODELS.items():
        check = "✅ " if key == current else ""
        kb.button(text=f"{check}{m['emoji']} {m['label']}", callback_data=f"model:{key}")
    kb.adjust(2)
    kb.row(text="⬅️ Назад", callback_data="chat:back")
    return kb.as_markup()


def settings_kb(current_model: str = "gpt4o", current_style: str = "normal"):
    kb = InlineKeyboardBuilder()
    kb.button(text="🤖 Выбрать модель", callback_data="chat:models")
    kb.button(text="✍️ Стиль ответа", callback_data="chat:style")
    kb.button(text="🧹 Очистить память", callback_data="chat:clear")
    kb.adjust(1)
    kb.row(text="⬅️ Назад", callback_data="chat:back")
    return kb.as_markup()


def style_kb(current: str = "normal"):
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
    messages = await build_messages(uid, user_text)
    text = await brain.ask(messages, model_key=model_key, temp=0.7)
    if not text:
        text = "⚠️ Не удалось получить ответ. Бесплатные модели сейчас перегружены — попробуйте ещё раз через 10–20 секунд или смените модель в «Настройках»."
    await db.add_dialog(uid, "ai", text[:3000])
    return text


# ═══════════════════════ ОБРАБОТЧИКИ ═══════════════════════
@dp.message(Command("start"))
async def cmd_start(m: types.Message):
    user = await db.get_user(m.from_user.id)
    mk = MODELS.get(user.get("model", DEFAULT_MODEL), MODELS[DEFAULT_MODEL])
    up = fmt_uptime(time.time() - START_TIME)
    await m.answer(
        f"<b>✦ NeAI v{cfg.VERSION}</b>\n"
        f"<code>аптайм: {up}</code>\n"
        f"<code>модель: {mk['emoji']} {mk['label']}</code>\n\n"
        f"Напиши вопрос — NeAI ответит. Кнопки ниже — новый чат, история, настройки.",
        reply_markup=chat_kb(), parse_mode="HTML"
    )


@dp.callback_query(F.data == "chat:new")
async def cb_new_chat(c: CallbackQuery):
    await db.clear_dialog(c.from_user.id)
    await c.message.edit_reply_markup(reply_markup=chat_kb())
    await c.message.answer("🆕 Новый чат. Память очищена.")
    await c.answer("Новый чат")


@dp.callback_query(F.data == "chat:history")
async def cb_history(c: CallbackQuery):
    dialog = await db.get_dialog(c.from_user.id, limit=10)
    if not dialog:
        await c.message.answer("📜 История пуста.")
    else:
        lines = []
        for m in dialog:
            role = "🧑" if m["role"] == "user" else "🤖"
            lines.append(f"{role} {m['text'][:200]}")
        await c.message.answer("📜 Последние сообщения:\n\n" + "\n\n".join(lines),
                               parse_mode="HTML", disable_web_page_preview=True)
    await c.answer()


@dp.callback_query(F.data == "chat:settings")
async def cb_settings(c: CallbackQuery):
    user = await db.get_user(c.from_user.id)
    await c.message.edit_reply_markup(
        reply_markup=settings_kb(user.get("model", DEFAULT_MODEL), user.get("style", "normal"))
    )
    await c.answer("Настройки")


@dp.callback_query(F.data == "chat:models")
async def cb_models(c: CallbackQuery):
    user = await db.get_user(c.from_user.id)
    await c.message.edit_reply_markup(reply_markup=models_kb(user.get("model", DEFAULT_MODEL)))
    await c.answer()


@dp.callback_query(F.data.startswith("model:"))
async def cb_model(c: CallbackQuery):
    key = c.data.split(":", 1)[1]
    if key not in MODELS:
        return await c.answer()
    await db.set_model(c.from_user.id, key)
    m = MODELS[key]
    await c.message.edit_reply_markup(reply_markup=models_kb(key))
    await c.answer(f"Модель: {m['emoji']} {m['label']}")


@dp.callback_query(F.data == "chat:style")
async def cb_style(c: CallbackQuery):
    user = await db.get_user(c.from_user.id)
    await c.message.edit_reply_markup(reply_markup=style_kb(user.get("style", "normal")))
    await c.answer()


@dp.callback_query(F.data.startswith("style:"))
async def cb_set_style(c: CallbackQuery):
    key = c.data.split(":", 1)[1]
    if key not in ("short", "normal", "long", "code"):
        return await c.answer()
    await db.set_style(c.from_user.id, key)
    await c.message.edit_reply_markup(reply_markup=style_kb(key))
    await c.answer("Стиль обновлён")


@dp.callback_query(F.data == "chat:clear")
async def cb_clear(c: CallbackQuery):
    await db.clear_dialog(c.from_user.id)
    await c.message.answer("🧹 Память диалога очищена.")
    await c.answer()


@dp.callback_query(F.data == "chat:back")
async def cb_back(c: CallbackQuery):
    await c.message.edit_reply_markup(reply_markup=chat_kb())
    await c.answer()


@dp.message(Command("clear"))
async def cmd_clear(m: types.Message):
    await db.clear_dialog(m.from_user.id)
    await m.answer("🧹 Память диалога очищена.")


@dp.message(Command("help"))
async def cmd_help(m: types.Message):
    await m.answer(
        "<b>NeAI</b> — как ChatGPT, бесплатный.\n\n"
        "• Просто напиши вопрос — получишь ответ.\n"
        "• Кнопки под сообщением: 🔄 Новый чат · 📜 История · ⚙️ Настройки.\n"
        "• В настройках можно выбрать модель (GPT-4o-mini, Claude, Llama, Mistral, DeepSeek, o3-mini) и стиль ответа.\n"
        "• <code>/clear</code> — очистить память.",
        parse_mode="HTML", reply_markup=chat_kb()
    )


@dp.message(F.text & ~F.text.startswith("/"))
async def on_text(m: types.Message):
    uid = m.from_user.id
    ok, wait = check_rate(uid)
    if not ok:
        return await m.answer(f"⏳ Слишком много запросов. Повторите через {wait} с.")

    q = m.text.strip()
    await bot.send_chat_action(uid, "typing")
    placeholder = await m.answer("…", reply_markup=chat_kb())
    text = await chat_reply(uid, q)

    chunks = split_msg(text, 3800)
    first = chunks[0]
    try:
        await placeholder.edit_text(first, parse_mode="HTML", disable_web_page_preview=True)
    except Exception:
        await m.answer(first, parse_mode="HTML", disable_web_page_preview=True)
    for ch in chunks[1:]:
        await m.answer(ch, parse_mode="HTML", disable_web_page_preview=True)


# ═══════════════════════ ЗАПУСК ═══════════════════════
async def main():
    log.info("NeAI запущен: как ChatGPT, с выбором моделей по кнопкам")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
