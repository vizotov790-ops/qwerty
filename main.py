import os
import asyncio
import re
from typing import Optional

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
import aiohttp

# --- Инициализация ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("Не найден BOT_TOKEN в переменных окружения!")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- Хранилище состояний и заметок ---
user_states = {}  # user_id -> {"mode": "search|calc|weather|notes", "context": ...}
user_notes = {}   # user_id -> list of notes

# --- Клавиатуры ---
def create_menu_keyboard():
    buttons = [
        [InlineKeyboardButton(text="🔍 Поиск", callback_data="search")],
        [InlineKeyboardButton(text="🧮 Калькулятор", callback_data="calc")],
        [InlineKeyboardButton(text="🌤 Погода", callback_data="weather")],
        [InlineKeyboardButton(text="📝 Заметки", callback_data="notes")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def create_exit_keyboard():
    buttons = [[InlineKeyboardButton(text="❌ Выход в меню", callback_data="exit")]]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# --- Вспомогательные функции ---
async def duckduckgo_search(query: str, limit: int = 3) -> list[dict]:
    """Поиск через DuckDuckGo Lite API (без ключа, бесплатно)"""
    url = "https://api.duckduckgo.com/"
    params = {
        "q": query,
        "format": "json",
        "no_html": 1,
        "skip_disambig": 1,
    }
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, params=params, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    results = 
                    for res in data.get("RelatedTopics", )[:limit]:
                        if "Text" in res and "FirstURL" in res:
                            results.append({
                                "title": res.get("Text", "Без названия"),
                                "url": res.get("FirstURL", "#"),
                            })
                    return results
        except Exception:
            pass
    return 

async def get_weather(city: str) -> Optional[str]:
    """Погода через Open-Meteo (геокодинг + прогноз)"""
    # Геокодинг
    geo_url = "https://geocoding-api.open-meteo.com/v1/search"
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(geo_url, params={"name": city, "count": 1}, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    results = data.get("results", )
                    if not results:
                        return "Город не найден. Попробуй другое название."
                    loc = results
                    lat, lon = loc["latitude"], loc["longitude"]
                    name = loc["name"]

                    # Прогноз
                    weather_url = "https://api.open-meteo.com/v1/forecast"
                    params = {
                        "latitude": lat,
                        "longitude": lon,
                        "current_weather": True,
                        "daily": "temperature_2m_max,temperature_2m_min",
                        "timezone": "auto",
                    }
                    async with session.get(weather_url, params=params, timeout=10) as w_resp:
                        if w_resp.status == 200:
                            w_data = await w_resp.json()
                            curr = w_data.get("current_weather", {})
                            temp = curr.get("temperature", "?")
                            windspeed = curr.get("windspeed", "?")
                            winddir = curr.get("winddirection", "?")
                            condition = curr.get("weathercode", 0)

                            # Простая интерпретация кода погоды
                            icons = {
                                0: "☀️ Ясно",
                                1: "🌤 Переменная облачность",
                                2: "☁️ Облачно",
                                3: "🌧 Дождь",
                                45: "🌫 Туман",
                                61: "🌧 Дождь",
                                71: "❄️ Снег",
                            }
                            icon = icons.get(condition, "🌦 Погода")

                            return (f"{icon} Погода в {name}:\n"
                                    f"🌡 Температура: {temp}°C\n"
                                    f"💨 Ветер: {windspeed} км/ч ({winddir}°)\n"
                                    f"📍 Координаты: {lat:.2f}, {lon:.2f}")
        except Exception:
            pass
    return "Не удалось получить погоду. Попробуй позже."

def safe_eval_math(expr: str) -> Optional[float]:
    """Безопасное вычисление математических выражений"""
    expr = expr.replace("x", "*").replace("×", "*").replace(",", ".")
    if not re.match(r'^[0-9+\-*/().\s]+\$', expr):
        return None
    try:
        return eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None

# --- Обработчики команд ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user_states[message.from_user.id] = {"mode": "menu"}
    await message.answer(
        "Привет! Я твой универсальный помощник.\nВыбери действие в меню ниже или напиши команду.",
        reply_markup=create_menu_keyboard()
    )

@dp.message(Command("menu"))
async def cmd_menu(message: types.Message):
    user_states[message.from_user.id] = {"mode": "menu"}
    await message.answer("Главное меню:", reply_markup=create_menu_keyboard())

@dp.message(Command("exit"))
async def cmd_exit(message: types.Message):
    user_states[message.from_user.id] = {"mode": "menu"}
    await message.answer("Вышел в главное меню.", reply_markup=create_menu_keyboard())

# --- Обработчик текста (универсальный) ---
@dp.message()
async def handle_text(message: types.Message):
    user_id = message.from_user.id
    text = message.text.strip()
    state = user_states.get(user_id, {"mode": "menu"})
    mode = state.get("mode", "menu")

    # Выход из любого режима
    if text.lower() in ["выход", "отмена", "/exit"]:
        user_states[user_id] = {"mode": "menu"}
        await message.answer("Режим завершён. Вернулся в меню.", reply_markup=create_menu_keyboard())
        return

    # Логика по режимам
    if mode == "calc":
        result = safe_eval_math(text)
        if result is not None:
            await message.answer(f"✅ Результат: {result}")
        else:
            await message.answer("❌ Неверный формат. Напиши пример, например: 2+2 или 10*5.")
        return

    if mode == "search":
        if not text:
            await message.answer("Напиши, что нужно найти.")
            return
        await message.answer("🔍 Ищу информацию…")
        results = await duckduckgo_search(text, limit=3)
        if results:
            response = f"Результаты по запросу «{text}»:\n\n"
            for i, r in enumerate(results, 1):
                response += f"{i}. {r['title']}\n🔗 {r['url']}\n\n"
            response += "Источники: DuckDuckGo Lite API"
        else:
            response = "Ничего не найдено. Попробуй другой запрос."
        await message.answer(response)
        return

    if mode == "weather":
        if not text:
            await message.answer("Напиши название города (например, Москва).")
            return
        await message.answer("🌤 Проверяю погоду…")
        weather_info = await get_weather(text)
        await message.answer(weather_info)
        return

    if mode == "notes":
        if text.lower() in ["список", "notes"]:
            notes = user_notes.get(user_id, )
            if not notes:
                await message.answer("У тебя пока нет заметок.")
            else:
                response = "📝 Твои заметки:\n"
                for i, note in enumerate(notes[-20:], 1):
                    response += f"{i}. {note}\n"
                await message.answer(response)
            return
        # Сохранение заметки
        if user_id not in user_notes:
            user_notes[user_id] = 
        user_notes[user_id].append(text)
        await message.answer("✅ Заметка сохранена!")
        return

    # Глобальные триггеры (вне режима)
    if any(op in text for op in ['+', '-', '*', '/']) and re.match(r'^[0-9+\-*/().\s]+\$', text.replace("x", "*").replace("×", "*").replace(",", ".")):
        result = safe_eval_math(text)
        if result is not None:
            await message.answer(f"🧮 Результат: {result}")
            return

    if "найди" in text.lower() or "поиск" in text.lower():
        await message.answer("🔍 Включаю режим поиска. Напиши, что нужно найти:")
        user_states[user_id] = {"mode": "search"}
        return

    if "погода" in text.lower():
        await message.answer("🌤 Напиши название города для прогноза:")
        user_states[user_id] = {"mode": "weather"}
        return

    # По умолчанию
    await message.answer("Я пока учусь. Попробуй нажать на кнопки внизу или использовать /menu.", reply_markup=create_menu_keyboard())

# --- Обработчики кнопок ---
@dp.callback_query(F.data == "search")
async def process_search(callback: types.CallbackQuery):
    user_states[callback.from_user.id] = {"mode": "search"}
    await callback.message.edit_text("🔍 Режим поиска активирован. Напиши, что нужно найти.", reply_markup=create_exit_keyboard())

@dp.callback_query(F.data == "calc")
async def process_calc(callback: types.CallbackQuery):
    user_states[callback.from_user.id] = {"mode": "calc"}
    await callback.message.edit_text("🧮 Режим калькулятора. Напиши пример (например, 2+2).", reply_markup=create_exit_keyboard())

@dp.callback_query(F.data == "weather")
async def process_weather(callback: types.CallbackQuery):
    user_states[callback.from_user.id] = {"mode": "weather"}
    await callback.message.edit_text("🌤 Режим погоды. Напиши название города.", reply_markup=create_exit_keyboard())

@dp.callback_query(F.data == "notes")
async def process_notes(callback: types.CallbackQuery):
    user_states[callback.from_user.id] = {"mode": "notes"}
    await callback.message.edit_text("📝 Режим заметок. Напиши текст заметки или слово «список» для просмотра.", reply_markup=create_exit_keyboard())

@dp.callback_query(F.data == "exit")
async def process_exit(callback: types.CallbackQuery):
    user_states[callback.from_user.id] = {"mode": "menu"}
    await callback.message.edit_text("Вышел в главное меню.", reply_markup=create_menu_keyboard())

# --- Запуск ---
async def main():
    print("Neai zapushchen ✅")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
