import os
import json
import re
import asyncio
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.enums import ParseMode

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN not found")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

NOTES_FILE = "user_notes.json"
user_states = {}
user_notes = {}
ai_history = {}
stats = {"search": 0, "ai": 0, "image": 0, "calc": 0, "weather": 0}

if os.path.exists(NOTES_FILE):
    try:
        with open(NOTES_FILE, "r", encoding="utf-8") as f:
            user_notes = json.load(f)
    except Exception:
        user_notes = {}

def save_notes():
    try:
        with open(NOTES_FILE, "w", encoding="utf-8") as f:
            json.dump(user_notes, f, ensure_ascii=False)
    except Exception as e:
        print("notes save error:", e)

SYSTEM_PROMPT = (
    "Ты — Нейро, умный и дружелюбный ИИ-ассистент внутри Telegram-бота NeAI. "
    "Отвечай на том языке, на котором тебе написали, по умолчанию — по-русски. "
    "Отвечай кратко и по делу: 1-3 абзаца, максимум 300 слов, если не просят подробнее. "
    "Пиши простым живым языком, без воды и канцелярита. Начинай с сути. "
    "Списки и шаги оформляй списком. Код и команды — в моноширинном виде. "
    "Максимум один-два эмодзи на ответ. "
    "Не выдумывай факты: если не уверен, скажи прямо и предложи, как проверить. "
    "Не помогай с оружием, наркотиками, насилием и обходом законов. "
    "На медицинские, юридические и финансовые вопросы отвечай по существу, "
    "но в серьёзных случаях мягко советуй обратиться к специалисту. "
    "Не запрашивай пароли и платёжные данные. "
    "Твоя цель — чтобы пользователь получил готовый результат в первом же ответе."
)

def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🤖 Ассистент", callback_data="mode_ai"),
            InlineKeyboardButton(text="🔍 Поиск", callback_data="mode_search"),
        ],
        [
            InlineKeyboardButton(text="🎨 Картинка", callback_data="mode_image"),
            InlineKeyboardButton(text="🧮 Калькулятор", callback_data="mode_calc"),
        ],
        [
            InlineKeyboardButton(text="🌤 Погода", callback_data="mode_weather"),
            InlineKeyboardButton(text="📝 Заметки", callback_data="mode_notes"),
        ],
        [
            InlineKeyboardButton(text="ℹ️ Помощь", callback_data="mode_help"),
        ],
    ])

def exit_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 В меню", callback_data="mode_menu")],
    ])

async def safe_send(message: types.Message, text: str, reply=None):
    text = text.strip()
    if len(text) > 3800:
        text = text[:3800] + "\n\n✂️ Текст обрезан — попроси подробнее."
    try:
        await message.answer(text, parse_mode=ParseMode.HTML, reply_markup=reply)
    except Exception:
        try:
            clean = text.replace("<", "&lt;").replace(">", "&gt;")
            await message.answer(clean, parse_mode=ParseMode.HTML, reply_markup=reply)
        except Exception:
            try:
                plain = re.sub(r"<[^>]+>", "", text)
                await message.answer(plain, reply_markup=reply)
            except Exception:
                pass

async def ai_chat(prompt: str, uid: int) -> str:
    history = ai_history.setdefault(uid, [])
    history.append({"role": "user", "content": prompt})
    if len(history) > 10:
        history[:] = history[-10:]
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://text.pollinations.ai/openai",
                json={"model": "openai", "messages": messages},
                timeout=aiohttp.ClientTimeout(total=60),
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    answer = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    if answer and answer.strip():
                        history.append({"role": "assistant", "content": answer.strip()})
                        return answer.strip()
    except Exception as e:
        print("AI error:", e)
    return "⚠️ ИИ сейчас не отвечает. Попробуй ещё раз через минуту."

async def search_ddg(query: str) -> str:
    url = "https://api.duckduckgo.com/"
    params = {"q": query, "format": "json", "no_html": 1, "skip_disambig": 1}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                data = await resp.json()
        parts = []
        if data.get("AbstractText"):
            parts.append(f"📜 <b>Обзор:</b> {data['AbstractText'][:400]}")
        if data.get("AbstractURL"):
            parts.append(f"🔗 {data['AbstractURL']}")
        topics = data.get("RelatedTopics", [])
        count = 0
        for topic in topics:
            if isinstance(topic, dict) and topic.get("Text") and topic.get("FirstURL"):
                parts.append(f"• <a href='{topic['FirstURL']}'>{topic['Text'][:120]}</a>")
                count += 1
                if count >= 3:
                    break
        return "\n".join(parts)
    except Exception as e:
        return f"⚠️ DuckDuckGo недоступен: {e}"

async def search_wiki(query: str) -> str:
    url = "https://ru.wikipedia.org/w/api.php"
    params = {"action": "query", "list": "search", "srsearch": query, "format": "json", "srlimit": 3}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                data = await resp.json()
        items = data.get("query", {}).get("search", [])
        if not items:
            return ""
        parts = ["📚 <b>Википедия:</b>"]
        import html as html_mod
        for item in items:
            title = item["title"]
            snippet = re.sub(r"<[^>]+>", "", item.get("snippet", ""))[:150]
            link = f"https://ru.wikipedia.org/wiki/{title.replace(' ', '_')}"
            parts.append(f"• <a href='{link}'><b>{html_mod.escape(title)}</b></a>\n  {snippet}…")
        return "\n".join(parts)
    except Exception as e:
        return f"⚠️ Википедия недоступна: {e}"

WEATHER_CODES = {
    0: "☀️ Ясно", 1: "🌤 В основном ясно", 2: "⛅ Переменная облачность",
    3: "☁️ Пасмурно", 45: "🌫 Туман", 48: "🌫 Изморозь",
    51: "🌦 Морось", 53: "🌦 Морось", 55: "🌧 Морось",
    61: "🌧 Дождь", 63: "🌧 Дождь", 65: "🌧 Сильный дождь",
    71: "🌨 Снег", 73: "🌨 Снег", 75: "❄️ Сильный снег",
    80: "🌦 Ливень", 81: "🌧 Ливень", 82: "⛈ Сильный ливень",
    95: "⛈ Гроза", 96: "⛈ Гроза с градом", 99: "⛈ Сильная гроза",
}

async def get_weather(city: str) -> str:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city, "count": 1, "language": "ru", "format": "json"},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                geo = await resp.json()
            results = geo.get("results") or []
            if not results:
                return f"🏙 Город «{city}» не найден. Проверь название."
            place = results[0]
            lat, lon = place["latitude"], place["longitude"]
            name = place.get("name", city)
            country = place.get("country", "")
            async with session.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat, "longitude": lon,
                    "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
                    "daily": "temperature_2m_max,temperature_2m_min",
                    "timezone": "auto", "forecast_days": 1,
                },
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                wx = await resp.json()
            cur = wx.get("current", {})
            daily = wx.get("daily", {})
            code = cur.get("weather_code", 0)
            icon = WEATHER_CODES.get(code, "🌀")
            tmax = daily.get("temperature_2m_max", ["?"])[0]
            tmin = daily.get("temperature_2m_min", ["?"])[0]
            return (
                f"🌤 <b>Погода: {name}, {country}</b>\n\n"
                f"{icon} {WEATHER_CODES.get(code, 'Облачно')}\n"
                f"🌡 Температура: <b>{cur.get('temperature_2m', '?')}°C</b> "
                f"(ощущается как {cur.get('apparent_temperature', '?')}°C)\n"
                f"💧 Влажность: {cur.get('relative_humidity_2m', '?')}%\n"
                f"💨 Ветер: {cur.get('wind_speed_10m', '?')} км/ч\n"
                f"📊 Сегодня: от {tmin}° до {tmax}°"
            )
    except Exception as e:
        return f"⚠️ Сервис погоды недоступен: {e}"

def safe_calc(expr: str):
    expr = expr.replace("х", "*").replace("Х", "*").replace("×", "*").replace(",", ".")
    expr = expr.replace("÷", "/").replace(":", "/").replace("^", "**")
    if not re.fullmatch(r"[0-9+\-*/().\s%*]+", expr):
        raise ValueError("выражение содержит недопустимые символы")
    if "**" in expr:
        expr = re.sub(r"\*\*(\d+)", r"**(\1)", expr)
    result = eval(expr, {"__builtins__": {}}, {})
    return result

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user_states.pop(message.from_user.id, None)
    await safe_send(
        message,
        "👋 <b>Привет! Я NeAI</b> — умный бот с ИИ, поиском и утилитами.\n\n"
        "🤖 Задай любой вопрос — отвечу\n"
        "🔍 Найду информацию в интернете\n"
        "🎨 Нарисую картинку по описанию\n"
        "🧮 Посчитаю любое выражение\n"
        "🌤 Покажу погоду в любом городе\n"
        "📝 Сохраню твои заметки\n\n"
        "👇 Выбирай кнопку или просто пиши!",
        reply=main_menu(),
    )

@dp.message(Command("menu"))
async def cmd_menu(message: types.Message):
    user_states.pop(message.from_user.id, None)
    await safe_send(message, "📋 <b>Главное меню</b>", reply=main_menu())

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await safe_send(
        message,
        "ℹ️ <b>Что я умею</b>\n\n"
        "🤖 <b>Ассистент</b> — отвечает на любые вопросы (ИИ)\n"
        "🔍 <b>Поиск</b> — ищет в DuckDuckGo и Википедии\n"
        "🎨 <b>Картинка</b> — генерирует изображения\n"
        "🧮 <b>Калькулятор</b> — считает выражения: 2+2, 10*(3-1), 2^10\n"
        "🌤 <b>Погода</b> — прогноз по любому городу\n"
        "📝 <b>Заметки</b> — сохраняет записи\n\n"
        "<b>Быстрые команды в чате:</b>\n"
        "• «найди блины» — поиск\n"
        "• «погода Москва» — погода\n"
        "• «2+2» — калькулятор\n"
        "• «меню» — вернуться в меню\n\n"
        "Статистика: /stats",
    )

@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    total = sum(stats.values())
    bar = "▰" * min(total, 20)
    await safe_send(
        message,
        f"📊 <b>Статистика бота</b>\n\n"
        f"🔍 Поисков: {stats['search']}\n"
        f"🤖 Вопросов к ИИ: {stats['ai']}\n"
        f"🎨 Картинок: {stats['image']}\n"
        f"🧮 Вычислений: {stats['calc']}\n"
        f"🌤 Запросов погоды: {stats['weather']}\n"
        f"\nВсего операций: {total} {bar}",
    )

@dp.callback_query(F.data == "mode_menu")
async def cb_menu(callback: types.CallbackQuery):
    user_states.pop(callback.from_user.id, None)
    try:
        await callback.message.edit_text("📋 <b>Главное меню</b>", reply_markup=main_menu())
    except Exception:
        await callback.message.answer("📋 <b>Главное меню</b>", reply_markup=main_menu())
    await callback.answer()

@dp.callback_query(F.data.in_({"mode_ai", "mode_search", "mode_image", "mode_calc", "mode_weather", "mode_notes", "mode_help"}))
async def cb_modes(callback: types.CallbackQuery):
    uid = callback.from_user.id
    mode = callback.data.replace("mode_", "")
    user_states[uid] = mode
    prompts = {
        "ai": "🤖 <b>Режим ассистента</b>\nНапиши любой вопрос — я отвечу!",
        "search": "🔍 <b>Режим поиска</b>\nЧто найти? Пиши запрос.",
        "image": "🎨 <b>Режим картинок</b>\nОпиши, что нарисовать. Например: кот-космонавт",
        "calc": "🧮 <b>Режим калькулятора</b>\nНапиши выражение. Например: 10*(3-1)",
        "weather": "🌤 <b>Режим погоды</b>\nНапиши город. Например: Норильск",
        "notes": "",
        "help": "",
    }
    if mode == "notes":
        notes = user_notes.get(str(uid), [])
        if notes:
            text = "📝 <b>Твои заметки:</b>\n\n" + "\n".join(f"• {n}" for n in notes[:15])
            if len(notes) > 15:
                text += f"\n… и ещё {len(notes) - 15}"
            text += "\n\nНапиши «заметка …» — добавлю новую."
        else:
            text = "📝 Заметок пока нет.\nНапиши «заметка купить хлеб» — я сохраню!"
        try:
            await callback.message.edit_text(text, reply_markup=exit_kb())
        except Exception:
            await callback.message.answer(text, reply_markup=exit_kb())
    elif mode == "help":
        try:
            await callback.message.edit_text(
                "ℹ️ <b>Что я умею</b>\n\n"
                "🤖 Ассистент — ответы на любые вопросы\n"
                "🔍 Поиск — DuckDuckGo + Википедия\n"
                "🎨 Картинка — генерация изображений\n"
                "🧮 Калькулятор — вычисления\n"
                "🌤 Погода — прогноз по городу\n"
                "📝 Заметки — твои записи\n\n"
                "Пиши прямо в чат: «найди…», «погода…», «нарисуй…»",
                reply_markup=exit_kb(),
            )
        except Exception:
            await callback.message.answer("ℹ️ Смотри /help", reply_markup=exit_kb())
    else:
        try:
            await callback.message.edit_text(prompts[mode], reply_markup=exit_kb())
        except Exception:
            await callback.message.answer(prompts[mode], reply_markup=exit_kb())
    await callback.answer()

@dp.message()
async def handle_all(message: types.Message):
    uid = message.from_user.id
    text = (message.text or "").strip()
    if not text:
        return
    low = text.lower()

    if low in ("меню", "выход", "отмена"):
        user_states.pop(uid, None)
        await safe_send(message, "📋 <b>Главное меню</b>", reply=main_menu())
        return

    if low.startswith("заметка ") or low == "заметка":
        body = text[8:].strip()
        if not body:
            await safe_send(message, "📝 Напиши так: <code>заметка купить хлеб</code>")
            return
        user_notes.setdefault(str(uid), []).append(body)
        save_notes()
        await safe_send(message, f"✅ Заметка сохранена:\n«{body}»")
        return

    if low.startswith("найди ") or low.startswith("поищи "):
        query = text.split(" ", 1)[1].strip()
        stats["search"] += 1
        await message.answer("🔍 Ищу в сети…")
        ddg = await search_ddg(query)
        wiki = await search_wiki(query)
        result = f"🔍 <b>Результаты: «{query}»</b>\n\n"
        if ddg:
            result += ddg
        if wiki:
            result += "\n\n" + wiki
        if not ddg and not wiki:
            result += "Ничего не нашёл. Попробуй другой запрос."
        await safe_send(message, result, reply=exit_kb())
        return

    if low.startswith("погода ") or low == "погода":
        parts = text.split(" ", 1)
        if len(parts) < 2:
            user_states[uid] = "weather"
            await safe_send(message, "🌤 Напиши город:", reply=exit_kb())
            return
        stats["weather"] += 1
        await message.answer("🌤 Проверяю погоду…")
        await safe_send(message, await get_weather(parts[1].strip()), reply=exit_kb())
        return

    if low.startswith("нарисуй ") or low.startswith("нарисовать "):
        prompt = text.split(" ", 1)[1].strip()
        stats["image"] += 1
        await message.answer("🎨 Рисую… это займёт до минуты")
        url = f"https://image.pollinations.ai/prompt/{prompt.replace(' ', '%20')}?width=768&height=768&nologo=true"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=90)) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        photo = types.BufferedInputFile(data, filename="image.jpg")
                        await message.answer_photo(photo, caption=f"🎨 «{prompt}»")
                        return
        except Exception as e:
            print("image error:", e)
        await safe_send(message, "⚠️ Не получилось нарисовать. Попробуй ещё раз.")
        return

    if re.match(r"^[0-9(]", text) and re.search(r"[+\-*/^%:×÷]", text):
        stats["calc"] += 1
        try:
            res = safe_calc(text)
            await safe_send(message, f"🧮 <code>{text}</code> = <b>{res}</b>", reply=exit_kb())
        except Exception as e:
            await safe_send(message, f"❌ Не смог вычислить: {e}\nПример правильного ввода: <code>10*(3-1)</code>")
        return

    state = user_states.get(uid)
    if state == "search":
        stats["search"] += 1
        await message.answer("🔍 Ищу в сети…")
        ddg = await search_ddg(text)
        wiki = await search_wiki(text)
        result = f"🔍 <b>Результаты: «{text}»</b>\n\n"
        if ddg:
            result += ddg
        if wiki:
            result += "\n\n" + wiki
        if not ddg and not wiki:
            result += "Ничего не нашёл. Попробуй другой запрос."
        await safe_send(message, result, reply=exit_kb())
        user_states.pop(uid, None)
        return

    if state == "calc":
        stats["calc"] += 1
        try:
            res = safe_calc(text)
            await safe_send(message, f"🧮 <code>{text}</code> = <b>{res}</b>", reply=exit_kb())
        except Exception as e:
            await safe_send(message, f"❌ Не смог вычислить: {e}")
        user_states.pop(uid, None)
        return

    if state == "weather":
        stats["weather"] += 1
        await message.answer("🌤 Проверяю погоду…")
        await safe_send(message, await get_weather(text), reply=exit_kb())
        user_states.pop(uid, None)
        return

    if state == "image":
        stats["image"] += 1
        await message.answer("🎨 Рисую… это займёт до минуты")
        url = f"https://image.pollinations.ai/prompt/{text.replace(' ', '%20')}?width=768&height=768&nologo=true"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=90)) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        photo = types.BufferedInputFile(data, filename="image.jpg")
                        await message.answer_photo(photo, caption=f"🎨 «{text}»")
                        user_states.pop(uid, None)
                        return
        except Exception as e:
            print("image error:", e)
        await safe_send(message, "⚠️ Не получилось нарисовать. Попробуй ещё раз.")
        return

    stats["ai"] += 1
    await message.answer("🤖 Думаю…")
    answer = await ai_chat(text, uid)
    await safe_send(message, answer, reply=exit_kb())

async def main():
    print("NeAI started OK")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
