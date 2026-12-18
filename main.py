import os
import asyncio
import re
import json
import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from aiogram.enums import ParseMode
from typing import Optional, List, Dict

# --- КОНФИГУРАЦИЯ ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("❌ Критическая ошибка: Не найден BOT_TOKEN в переменных окружения!")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- ХРАНИЛИЩЕ ---
user_states: Dict[int, str] = {}  # state: 'search', 'calc', 'notes_add', 'notes_view'
user_notes: Dict[int, List[str]] = {}
notes_file = "user_notes.json"

# Загрузка заметок при старте
if os.path.exists(notes_file):
    try:
        with open(notes_file, "r", encoding="utf-8") as f:
            user_notes = json.load(f)
    except:
        user_notes = {}

def save_notes():
    with open(notes_file, "w", encoding="utf-8") as f:
        json.dump(user_notes, f, ensure_ascii=False, indent=2)

# --- СИСТЕМНЫЙ ПРОМПТ (ВСТРОЕННЫЙ) ---
SYSTEM_PROMPT = """
Ты — Нейро, ядро Telegram-бота NeAI. Ты умный, быстрый и полезный ИИ-ассистент.
Отвечай на том языке, на котором тебе написали. По умолчанию — русский.
Кратко и по делу: 1–3 абзаца или компактный список. Максимум 300 слов.
Без воды, канцелярита и повторов. Начинай с сути.
Списки и шаги оформляй нумерованным или маркированным списком.
Код, команды, формулы и пути — в моноширинном виде (обратные кавычки).
Один-два эмодзи на ответ максимум.
Не выдумывай факты. Если не уверен — скажи прямо.
Цель: пользователь должен получить готовый результат в первом же ответе.
"""

# --- КЛАВИАТУРЫ ---
def get_main_menu() -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="🤖 ИИ-ассистент", callback_data="ai"),
            InlineKeyboardButton(text="🔍 Поиск в сети", callback_data="search")
        ],
        [
            InlineKeyboardButton(text="🎨 Генерация картинок", callback_data="image"),
            InlineKeyboardButton(text="🧮 Калькулятор", callback_data="calc")
        ],
        [
            InlineKeyboardButton(text="🌤 Погода", callback_data="weather"),
            InlineKeyboardButton(text="📝 Мои заметки", callback_data="notes")
        ],
        [
            InlineKeyboardButton(text="ℹ️ Помощь", callback_data="help")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# --- ЗАЩИТА ОТ ОШИБОК РАЗМЕТКИ ---
async def safe_send(message: types.Message, text: str, parse_mode: str = ParseMode.MARKDOWN):
    try:
        await message.answer(text, parse_mode=parse_mode)
    except Exception:
        # Если Telegram отверг разметку — отправляем простым текстом
        await message.answer(text)

# --- ФУНКЦИИ ПОИСКА (БЕСПЛАТНЫЕ API) ---
async def search_duckduckgo(query: str) -> str:
    url = "https://api.duckduckgo.com/"
    params = {"q": query, "format": "json", "pretty": 1}
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, params=params, timeout=10) as resp:
                data = await resp.json()
                results = 
                if data.get("AbstractText"):
                    results.append(f"📜 Краткое описание: {data['AbstractText'][:300]}...")
                if data.get("RelatedTopics"):
                    for topic in data["RelatedTopics"][:3]:
                        if topic.get("Text"):
                            results.append(f"🔗 {topic['Text']}")
                if not results:
                    return "Ничего не найдено в DuckDuckGo."
                return "\n\n".join(results)
        except Exception as e:
            return f"Ошибка поиска DuckDuckGo: {str(e)}"

async def search_wikipedia(query: str) -> str:
    url = "https://en.wikipedia.org/w/api.php"
    params = {"action": "query", "list": "search", "srsearch": query, "format": "json", "srlimit": 3}
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, params=params, timeout=10) as resp:
                data = await resp.json()
                if not data.get("query", {}).get("search"):
                    return "Ничего не найдено в Wikipedia."
                results = 
                for item in data["query"]["search"]:
                    title = item["title"]
                    snippet = item.get("snippet", "")[:200]
                    link = f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
                    results.append(f"📄 [{title}]({link})\n{snippet}...")
                return "\n\n".join(results)
        except Exception as e:
            return f"Ошибка поиска Wikipedia: {str(e)}"

async def get_weather(city: str) -> str:
    # Open-Meteo: бесплатный API без ключа
    url = "https://api.open-meteo.com/v1/forecast"
    params = {"name": city, "count": 1, "language": "ru", "current_weather": True}
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, params=params, timeout=10) as resp:
                data = await resp.json()
                if not data.get("results"):
                    return "Город не найден."
                res = data["results"]
                lat, lon = res["latitude"], res["longitude"]
                # Получаем погоду по координатам
                weather_url = "https://api.open-meteo.com/v1/forecast"
                weather_params = {
                    "latitude": lat, "longitude": lon,
                    "current_weather": True, "timezone": "auto"
                }
                async with session.get(weather_url, params=weather_params, timeout=10) as w_resp:
                    w_data = await w_resp.json()
                    cw = w_data.get("current_weather", {})
                    temp = cw.get("temperature", "?")
                    wind = cw.get("windspeed", "?")
                    condition = cw.get("weathercode", 0)
                    conditions = {
                        0: "☀️ Ясно", 1: "⛅ Переменная облачность", 2: "☁️ Облачно",
                        3: "🌧 Дождь", 45: "🌫 Туман", 51: "🌧 Лёгкий дождь", 61: "🌧 Дождь"
                    }
                    icon = conditions.get(condition, "🌀 Непогода")
                    return f"{icon} Погода в {res['name']}: {temp}°C, ветер {wind} км/ч."
        except Exception as e:
            return f"Ошибка погоды: {str(e)}"

# --- ОБРАБОТЧИКИ ---
@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer(
        "Привет! Я NeAI — умный бот с ИИ, поиском, погодой и заметками.\n"
        "Выберите действие:",
        reply_markup=get_main_menu()
    )

@dp.callback_query(F.data == "ai")
async def ai_mode(callback: types.CallbackQuery):
    await callback.message.answer(
        "🤖 Задайте вопрос ИИ-ассистенту. Я отвечу кратко и по делу.",
        reply_markup=get_main_menu()
    )
    user_states[callback.from_user.id] = "ai"

@dp.callback_query(F.data == "search")
async def search_mode(callback: types.CallbackQuery):
    await callback.message.answer(
        "🔍 Введите запрос для поиска (DuckDuckGo + Wikipedia):",
        reply_markup=get_main_menu()
    )
    user_states[callback.from_user.id] = "search"

@dp.callback_query(F.data == "calc")
async def calc_mode(callback: types.CallbackQuery):
    await callback.message.answer(
        "🧮 Введите математическое выражение (например, `2 + 2 * (3 - 1)`):",
        reply_markup=get_main_menu()
    )
    user_states[callback.from_user.id] = "calc"

@dp.callback_query(F.data == "weather")
async def weather_mode(callback: types.CallbackQuery):
    await callback.message.answer(
        "🌤 Введите название города для прогноза погоды:",
        reply_markup=get_main_menu()
    )
    user_states[callback.from_user.id] = "weather"

@dp.callback_query(F.data == "notes")
async def notes_menu(callback: types.CallbackQuery):
    uid = callback.from_user.id
    if uid not in user_notes:
        user_notes[uid] = 
    notes = user_notes[uid]
    if not notes:
        text = "📝 У вас пока нет заметок. Нажмите «Добавить заметку» или просто напишите текст — я сохраню его."
    else:
        text = "📋 Ваши заметки:\n" + "\n".join([f"- {n}" for n in notes[:10]])
        if len(notes) > 10:
            text += f"\n... и ещё {len(notes) - 10}"
    await callback.message.answer(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="➕ Добавить заметку", callback_data="notes_add")],
            [InlineKeyboardButton(text="🗑 Очистить все", callback_data="notes_clear")],
            [InlineKeyboardButton(text="🔙 В меню", callback_data="menu")]
        ])
    )
    user_states[uid] = "notes"

@dp.callback_query(F.data == "notes_add")
async def notes_add_mode(callback: types.CallbackQuery):
    await callback.message.answer("📝 Напишите текст заметки — я сохраню её:")
    user_states[callback.from_user.id] = "notes_add"

@dp.callback_query(F.data == "notes_clear")
async def notes_clear(callback: types.CallbackQuery):
    uid = callback.from_user.id
    user_notes[uid] = 
    save_notes()
    await callback.message.answer("🗑 Все заметки удалены.")
    await callback.message.edit_reply_markup(reply_markup=get_main_menu())

@dp.callback_query(F.data == "menu")
async def back_to_menu(callback: types.CallbackQuery):
    await callback.message.edit_text("Главное меню:", reply_markup=get_main_menu())

@dp.callback_query(F.data == "image")
async def image_mode(callback: types.CallbackQuery):
    await callback.message.answer(
        "🎨 Введите описание картинки для генерации (например, «кот-космонавт в стиле акварели»).\n"
        "⚠️ Сейчас используется заглушка — в реальном проекте здесь будет вызов Stable Diffusion API.",
        reply_markup=get_main_menu()
    )
    user_states[callback.from_user.id] = "image"

@dp.callback_query(F.data == "help")
async def help_info(callback: types.CallbackQuery):
    text = (
        "ℹ️ **Помощь по NeAI**\n\n"
        "🤖 ИИ-ассистент — отвечает на вопросы.\n"
        "🔍 Поиск — DuckDuckGo + Wikipedia.\n"
        "🧮 Калькулятор — вычисляет выражения.\n"
        "🌤 Погода — прогноз через Open-Meteo.\n"
        "📝 Заметки — хранение личных записей.\n"
        "🎨 Картинки — генерация по описанию.\n\n"
        "Просто выберите пункт в меню или напишите текст — бот поймёт контекст."
    )
    await callback.message.answer(text, parse_mode=ParseMode.MARKDOWN)
    await callback.message.edit_reply_markup(reply_markup=get_main_menu())

# --- ОБРАБОТКА ТЕКСТОВЫХ СООБЩЕНИЙ (КОНТЕКСТ) ---
@dp.message()
async def handle_message(message: types.Message):
    uid = message.from_user.id
    text = message.text or ""
    state = user_states.get(uid, "ai")

    # Сброс состояния после действия
    def reset_state():
        user_states.pop(uid, None)

    if state == "search":
        await message.answer("🔍 Ищу в сети...")
        res1 = await search_duckduckgo(text)
        res2 = await search_wikipedia(text)
        result = f"🔍 **Результаты поиска по запросу:** `{text}`\n\n{res1}\n\n{res2}"
        await safe_send(message, result, ParseMode.MARKDOWN)
        reset_state()
        return

    if state == "calc":
        try:
            # Безопасное вычисление
            clean = re.sub(r"[^0-9+\-*/().\s]", "", text)
            if not clean:
                await message.answer("❌ Некорректное выражение.")
                return
            result = eval(clean)
            await message.answer(f"🧮 Результат: `{result}`")
        except Exception as e:
            await message.answer(f"❌ Ошибка вычисления: {str(e)}")
        reset_state()
        return

    if state == "weather":
        await message.answer("🌤 Проверяю погоду...")
        result = await get_weather(text)
        await safe_send(message, result, ParseMode.MARKDOWN)
        reset_state()
        return

    if state == "notes_add":
        if uid not in user_notes:
            user_notes[uid] = 
        user_notes[uid].append(text)
        save_notes()
        await message.answer(f"✅ Заметка сохранена:\n`{text}`")
        reset_state()
        return

    if state == "image":
        await message.answer(
            "🎨 Генерация картинки...\n"
            "⚠️ Сейчас это заглушка. В реальном проекте здесь будет запрос к Stable Diffusion API.\n"
            "Пример промпта для генерации: «кот-космонавт, акварель, яркие цвета, 4k»."
        )
        reset_state()
        return

    # По умолчанию — ИИ-ассистент (заглушка без внешнего API)
    if state == "ai":
        # Здесь можно подключить OpenAI/Gemini/Claude через API
        # Пока — локальный умный ответ на основе правил
        response = (
            f"🤖 Я получил ваш запрос: `{text}`\n\n"
            "Я — локальный ИИ-ассистент NeAI. Сейчас я работаю без внешнего API, "
            "но умею искать в сети, считать, показывать погоду и хранить заметки.\n\n"
            "Выберите действие в меню или уточните задачу — помогу чем смогу!"
        )
        await safe_send(message, response, ParseMode.MARKDOWN)
        return

    # Если состояние неизвестно — считаем как AI
    response = (
        f"🤖 Я получил ваш запрос: `{text}`\n\n"
        "Выберите действие в меню или просто задайте вопрос — я помогу!"
    )
    await safe_send(message, response, ParseMode.MARKDOWN)

# --- ЗАПУСК ---
async def main():
    print("🚀 NeAI запущен и готов к работе!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
