import os
import asyncio
import re
import time
import logging
import random
from urllib.parse import quote
from html import escape

import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.filters import Command, CommandStart
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("neai")

BOT_TOKEN = os.getenv("BOT_TOKEN", "СЮДА_ТОКЕН")

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

SYSTEM_PROMPT = (
    "Ты — Neai, дружелюбный ИИ-ассистент. Отвечай на русском языке, просто и "
    "по-человечески. Не используй markdown-таблицы и символ #. Если просят "
    "картинку — скажи, что это делается кнопкой «Картинка»."
)

SEARCH_PROMPT = (
    "Ты — поисковый ассистент Neai. Тебе дали результаты веб-поиска. "
    "Составь краткий честный ответ (3-5 предложений) только на основе этих "
    "результатов. Пиши на русском."
)

IDEAS_PROMPT = (
    "Ты — генератор идей Neai. Отвечай только нумерованным списком идей, "
    "к каждой — одно короткое пояснение. Без вступлений."
)

DZ_PROMPT = (
    "Ты — умный репетитор Neai, помогаешь школьнику с домашними заданиями. "
    "Решай задание пошагово: сначала коротко что нужно сделать, затем решение "
    "по шагам, в конце — ответ, выделенный словом «Ответ:». Объясняй просто, "
    "как для школьника, без сложных терминов. Если на фото задание — сначала "
    "перепиши его условие. Если заданий несколько — реши каждое по очереди. "
    "Пиши на русском."
)

PHOTO_PROMPT = (
    "Ты — ассистент Neai для поиска по фото. Опиши кратко, что на изображении "
    "(объект, место, текст на фото). Затем дай 3-5 полезных фактов или подсказок "
    "об этом: что это, зачем нужно, где используется, на что обратить внимание. "
    "Если на фото текст, документ или задание — перепиши его содержимое. "
    "Пиши на русском."
)

user_memory = {}
user_mode = {}
stats = {"users": set(), "messages": 0, "images": 0, "searches": 0}

IMG_SIZES = {"std": (1024, 1024), "wide": (1280, 720), "tall": (768, 1344)}


# ---------------- Оформление ----------------

def esc(s):
    return escape(str(s or ""))


def frame(title: str, emoji: str = "🧠") -> str:
    return ("╭─────────────────────╮\n"
            f"{emoji} <b>{esc(title)}</b>\n"
            "╰─────────────────────╯")


def divider() -> str:
    return "┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈"


def split_text(text: str, limit: int = 3800):
    if len(text) <= limit:
        return [text]
    parts, current = [], ""
    for word in text.split(" "):
        if len(current) + len(word) + 1 > limit:
            parts.append(current.strip())
            current = word
        else:
            current += " " + word
    if current.strip():
        parts.append(current.strip())
    return parts


def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("💬 Поболтать", callback_data="mode_chat"),
         InlineKeyboardButton("🔍 Поиск", callback_data="mode_search")],
        [InlineKeyboardButton("📸 По фото", callback_data="mode_photo"),
         InlineKeyboardButton("📚 ДЗ", callback_data="mode_dz")],
        [InlineKeyboardButton("🖼 Картинка", callback_data="mode_image"),
         InlineKeyboardButton("💡 Идеи", callback_data="mode_ideas")],
        [InlineKeyboardButton("❓ Помощь", callback_data="help"),
         InlineKeyboardButton("🧹 Сброс", callback_data="clear_mem")],
    ])


HELP_TEXT = (
    frame("Neai · Помощь", "❓") + "\n\n"
    "<b>Что я умею:</b>\n"
    "💬 <b>Поболтать</b> — отвечаю на вопросы, помню контекст\n"
    "🔍 <b>Поиск</b> — ищу в интернете и пересказываю суть + ссылки\n"
    "📸 <b>По фото</b> — распознаю, что на картинке, и рассказываю\n"
    "📚 <b>ДЗ</b> — решаю домашку пошагово (фото задания или текст)\n"
    "🖼 <b>Картинка</b> — генерирую изображение по описанию\n"
    "💡 <b>Идеи</b> — накидаю 7 идей по любой теме\n\n"
    "<b>Команды:</b>\n"
    "/start — меню · /image, /search, /dz, /stats, /help\n\n"
    "<i>Совет: в режиме ДЗ можно просто скинуть фото задания — я перепишу "
    "условие и решу. В режиме «По фото» скинь картинку — опишу и подскажу.</i>"
)


# ---------------- ИИ через Pollinations ----------------

async def ask_ai(question: str, system: str = SYSTEM_PROMPT, retries: int = 2) -> str:
    url = "https://text.pollinations.ai/" + quote(question)
    params = {"system": system, "model": "openai"}
    for attempt in range(retries + 1):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params,
                                       timeout=aiohttp.ClientTimeout(total=90)) as resp:
                    if resp.status == 200:
                        text = (await resp.text()).strip()
                        if text:
                            return text
        except Exception as e:
            log.warning(f"AI attempt {attempt + 1} failed: {e}")
        if attempt < retries:
            await asyncio.sleep(2)
    return "⚠️ ИИ не отвечает — сервис перегружен. Попробуй через минуту."


async def ask_vision(question: str, image_url: str, system: str) -> str:
    """Распознавание фото через открытый vision-эндпоинт Pollinations (без ключа)"""
    payload = {
        "model": "openai",
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": question},
                {"type": "image_url", "image_url": {"url": image_url}},
            ],
        }],
    }
    for attempt in range(2):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "https://text.pollinations.ai/openai",
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=120),
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return data["choices"][0]["message"]["content"].strip()
                    log.warning(f"Vision status {resp.status}")
        except Exception as e:
            log.warning(f"Vision attempt {attempt + 1} failed: {e}")
        await asyncio.sleep(2)
    return "⚠️ Не получилось разобрать фото. Попробуй ещё раз или отправь текстом."


async def get_telegram_photo_url(msg: Message) -> str | None:
    photo = msg.photo[-1] if msg.photo else (msg.document if msg.document and msg.document.mime_type.startswith("image/") else None)
    if not photo:
        return None
    file = await bot.get_file(photo.file_id)
    return f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file.file_path}"


# ---------------- Поиск через DuckDuckGo Lite ----------------

BAD_DOMAINS = ("duckduckgo.com", "yandex.", "google.", "bing.com")

async def fetch_links(query: str):
    url = "https://lite.duckduckgo.com/lite/"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, data={"q": query},
                                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
                                    timeout=aiohttp.ClientTimeout(total=15)) as resp:
                html = await resp.text()
        links = re.findall(r'rel="nofollow" href="([^"]+)"[^>]*class=.result-link.>(.*?)</a>', html)
        if not links:
            links = re.findall(r'<a[^>]+href="(http[^"]+)"[^>]*>(.*?)</a>', html)
        results, seen = [], set()
        for href, title in links:
            title = re.sub(r"<[^>]+>", "", title).strip()
            if not title or not href.startswith("http") or href in seen:
                continue
            if any(d in href for d in BAD_DOMAINS):
                continue
            seen.add(href)
            results.append({"title": title, "url": href})
            if len(results) >= 6:
                break
        return results
    except Exception as e:
        log.warning(f"Search failed: {e}")
        return []


async def smart_search(query: str) -> str:
    start = time.time()
    links = await fetch_links(query)
    stats["searches"] += 1
    parts = [frame(f"Поиск · {query[:30]}", "🔍"), ""]
    if links:
        sources = "\n".join([f"- {l['title']}: {l['url']}" for l in links])
        summary = await ask_ai(
            f"Результаты поиска по запросу «{query}»:\n{sources}\n\nОтветь на запрос: {query}",
            system=SEARCH_PROMPT,
        )
        parts += ["⚡️ <b>Краткий ответ</b>", esc(summary), "", divider(), "", "🔗 <b>Ссылки:</b>", ""]
        for i, l in enumerate(links, 1):
            parts.append(f"{i}. <a href=\"{esc(l['url'])}\">{esc(l['title'][:60])}</a>")
    else:
        parts.append("😕 Ничего не нашёл. Попробуй переформулировать запрос.")
    parts += ["", divider(), f"⏱ Найдено за {time.time() - start:.1f} сек · <i>Neai Search</i>"]
    return "\n".join(parts)


# ---------------- Картинки ----------------

def image_url(prompt: str, size: str = "std", seed: int | None = None) -> str:
    w, h = IMG_SIZES.get(size, IMG_SIZES["std"])
    url = f"https://image.pollinations.ai/prompt/{quote(prompt)}?width={w}&height={h}&nologo=true"
    if seed is not None:
        url += f"&seed={seed}"
    return url


async def do_image(msg: Message, prompt: str, size: str = "std", seed: int | None = None):
    if not prompt:
        await msg.answer("Напиши описание: <i>/image кот-космонавт</i>")
        return
    wait = await msg.answer("🎨 Рисую…")
    url = image_url(prompt, size, seed)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton("🎲 Ещё вариант", callback_data=f"img_more|{size}|{prompt[:60]}")],
        [InlineKeyboardButton("🖼 Широкая", callback_data=f"img_size|wide|{prompt[:60]}"),
         InlineKeyboardButton("📱 Постер", callback_data=f"img_size|tall|{prompt[:60]}")],
    ])
    try:
        await msg.answer_photo(photo=url, caption=frame("Neai · Картинка", "🎨") +
                               f"\n\n🖌 <i>{esc(prompt[:150])}</i>", reply_markup=kb)
        stats["images"] += 1
        await wait.delete()
    except Exception:
        await wait.edit_text(f"🖼 Картинка готова: {url}")


# ---------------- По фото и ДЗ ----------------

async def analyze_photo(msg: Message, kind: str):
    wait = await msg.answer("📸 Разбираю фото…" if kind == "photo" else "📚 Решаю задание…")
    try:
        url = await get_telegram_photo_url(msg)
        if not url:
            await wait.edit_text("Пришли фото (картинку), а не файл другого типа.")
            return
        question = "Опиши изображение" if kind == "photo" else "Реши задание на фото"
        answer = await ask_vision(question, url, PHOTO_PROMPT if kind == "photo" else DZ_PROMPT)
    except Exception:
        await wait.edit_text("⚠️ Не смог скачать фото. Попробуй ещё раз.")
        return
    await wait.delete()
    head = frame("Neai · Распознавание", "📸") if kind == "photo" else frame("Neai · Домашка", "📚")
    answer = head + "\n\n" + answer
    for chunk in split_text(answer):
        await msg.answer(chunk)


async def do_dz_text(msg: Message, text: str):
    wait = await msg.answer("📚 Решаю…")
    answer = await ask_ai(f"Реши задание и объясни по шагам:\n{text}", system=DZ_PROMPT)
    await wait.delete()
    answer = frame("Neai · Домашка", "📚") + "\n\n" + answer
    for chunk in split_text(answer):
        await msg.answer(chunk)


# ---------------- Хендлеры ----------------

@dp.message(CommandStart())
async def start(msg: Message):
    uid = msg.from_user.id
    user_memory[uid] = []
    user_mode[uid] = "chat"
    stats["users"].add(uid)
    await msg.answer(
        frame("Neai · Твой ИИ-помощник") + "\n\n"
        "Привет! Я — <b>Neai</b> 🤖\n\n"
        "💬 Поболтаем о чём угодно\n"
        "🔍 Найду инфу в интернете и перескажу суть\n"
        "📸 Распознаю, что на твоём фото\n"
        "📚 Помогу с домашкой — пошагово и понятно\n"
        "🖼 Нарисую картинку по описанию\n"
        "💡 Придумаю идеи под твою задачу\n\n"
        "👇 <b>Выбери режим — или просто напиши:</b>",
        reply_markup=main_menu()
    )


@dp.message(Command("help"))
async def help_cmd(msg: Message):
    await msg.answer(HELP_TEXT, reply_markup=main_menu())


@dp.message(Command("stats"))
async def stats_cmd(msg: Message):
    await msg.answer(
        frame("Neai · Статистика", "📊") + "\n\n"
        f"👥 Пользователей: <b>{len(stats['users'])}</b>\n"
        f"💬 Сообщений: <b>{stats['messages']}</b>\n"
        f"🔍 Поисков: <b>{stats['searches']}</b>\n"
        f"🎨 Картинок: <b>{stats['images']}</b>"
    )


@dp.callback_query(F.data.in_({"mode_chat", "mode_search", "mode_image", "mode_ideas", "mode_photo", "mode_dz", "help", "clear_mem"}))
async def buttons(cb: CallbackQuery):
    uid = cb.from_user.id
    if cb.data == "help":
        await cb.message.edit_text(HELP_TEXT, reply_markup=main_menu())
    elif cb.data == "clear_mem":
        user_memory[uid] = []
        await cb.answer("🧹 Память очищена!", show_alert=True)
        return
    else:
        modes = {
            "mode_chat": "💬 Режим чата. Просто пиши — я отвечу.",
            "mode_search": "🔍 Режим поиска. Напиши запрос обычными словами.",
            "mode_photo": "📸 Режим «по фото». Пришли картинку — распознаю и расскажу.",
            "mode_dz": "📚 Режим ДЗ. Пришли фото задания или напиши условие текстом — решу по шагам.",
            "mode_image": "🖼 Режим картинок. Опиши, что нарисовать.",
            "mode_ideas": "💡 Режим идей. Напиши тему — накидаю вариантов.",
        }
        user_mode[uid] = cb.data.replace("mode_", "")
        await cb.message.edit_text(frame("Neai") + "\n\n" + modes[cb.data], reply_markup=main_menu())
    await cb.answer()


@dp.callback_query(F.data.startswith("img_more"))
async def image_more(cb: CallbackQuery):
    _, size, prompt = cb.data.split("|", 2)
    await do_image(cb.message, prompt, size, seed=random.randint(1, 999999))
    await cb.answer()


@dp.callback_query(F.data.startswith("img_size"))
async def image_size(cb: CallbackQuery):
    _, size, prompt = cb.data.split("|", 2)
    await do_image(cb.message, prompt, size)
    await cb.answer()


@dp.message(Command("image"))
async def image_cmd(msg: Message):
    await do_image(msg, msg.text.replace("/image", "").strip())


@dp.message(Command("search"))
async def search_cmd(msg: Message):
    await do_search_cmd(msg, msg.text.replace("/search", "").strip())


@dp.message(Command("dz"))
async def dz_cmd(msg: Message):
    user_mode[msg.from_user.id] = "dz"
    task = msg.text.replace("/dz", "").strip()
    if task:
        await do_dz_text(msg, task)
    else:
        await msg.answer(frame("Neai · Домашка", "📚") +
                         "\n\nСкинь <b>фото задания</b> или напиши условие текстом — решу по шагам.")


async def do_search_cmd(msg: Message, query: str):
    if not query:
        await msg.answer("Напиши, что искать: <i>/search погода Норильск</i>")
        return
    wait = await msg.answer("🔎 Ищу в интернете…")
    answer = await smart_search(query)
    await wait.delete()
    for chunk in split_text(answer):
        await msg.answer(chunk)


@dp.message(F.photo)
async def photo_handler(msg: Message):
    uid = msg.from_user.id
    mode = user_mode.get(uid, "chat")
    kind = "photo" if mode in ("photo", "chat", "search", "image", "ideas") else "dz"
    await analyze_photo(msg, kind)


@dp.message(F.text)
async def chat(msg: Message):
    uid = msg.from_user.id
    mode = user_mode.get(uid, "chat")
    text = msg.text
    stats["messages"] += 1

    if mode == "image":
        await do_image(msg, text)
        return
    if mode == "search":
        wait = await msg.answer("🔎 Ищу в интернете…")
        answer = await smart_search(text)
        await wait.delete()
        for chunk in split_text(answer):
            await msg.answer(chunk)
        return
    if mode == "dz":
        await do_dz_text(msg, text)
        return
    if mode == "ideas":
        text = f"Придумай 7 креативных идей по теме: {text}"

    thinking = await msg.answer("🤔 Думаю…")

    mem = user_memory.setdefault(uid, [])
    context = "\n".join([f"Пользователь: {q}\nNeai: {a}" for q, a in mem[-6:]])
    full_question = (f"Контекст беседы:\n{context}\n\n" if context else "") + text

    system = IDEAS_PROMPT if mode == "ideas" else SYSTEM_PROMPT
    answer = await ask_ai(full_question, system=system)

    mem.append((text[:200], answer[:200]))
    await thinking.delete()
    for chunk in split_text(answer):
        await msg.answer(chunk)


# ---------------- Мини-веб-сервер (чтобы Render видел порт) ----------------

async def run_web():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="Neai is running ✅"))
    port = int(os.getenv("PORT", 8000))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info(f"Веб-сервер слушает порт {port}")
    while True:
        await asyncio.sleep(3600)


# ---------------- Запуск ----------------

async def main():
    log.info("Neai запущен ✅")
    await asyncio.gather(
        run_web(),
        dp.start_polling(bot),
    )


if __name__ == "__main__":
    asyncio.run(main())
