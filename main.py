import os
import asyncio
import re
from typing import Optional, List, Dict

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from aiogram.enums import ParseMode
import aiohttp

# --- КОНФИГУРАЦИЯ И ИНИЦИАЛИЗАЦИЯ ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("❌ Критическая ошибка: Не найден BOT_TOKEN в переменных окружения!")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- ХРАНИЛИЩЕ ДАННЫХ (В ПАМЯТИ) ---
# user_id: {"mode": "menu|search|calc|weather|notes", "context": {...}}
user_states: Dict[int, dict] = {}
user_notes: Dict[int, List[str]] = {}

# --- КЛАВИАТУРЫ (КНОПКИ) ---
def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    """Главное меню: 4 крупные функциональные кнопки"""
    buttons = [
        [
            InlineKeyboardButton(text="🔍 Поиск в интернете", callback_data="mode_search"),
            InlineKeyboardButton(text="🧮 Умный калькулятор", callback_data="mode_calc")
        ],
        [
            InlineKeyboardButton(text="🌤 Прогноз погоды", callback_data="mode_weather"),
            InlineKeyboardButton(text="📝 Мои заметки", callback_data="mode_notes")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_exit_keyboard() -> InlineKeyboardMarkup:
    """Кнопка выхода из режима"""
    buttons = [[InlineKeyboardButton(text="🔙 Вернуться в меню", callback_data="mode_menu")]]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ---

async def duckduckgo_lite_search(query: str, limit: int = 3) -> List[dict]:
    """
    Поиск через DuckDuckGo Lite API.
    Возвращает список словарей: [{'title': '...', 'url': '...', 'snippet': '...'}]
    """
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
                    # DuckDuckGo Lite возвращает результаты в RelatedTopics
                    topics = data.get("RelatedTopics", )
                    for topic in topics[:limit]:
                        if "Text" in topic and "FirstURL" in topic:
                            results.append({
                                "title": topic.get("Text", "Без названия"),
                                "url": topic.get("FirstURL", "#"),
                                "snippet": topic.get("Text", "")[:150] + "..."
                            })
                    return results
        except Exception as e:
            print(f"Ошибка поиска: {e}")
    return 

async def get_openmeteo_weather(city: str) -> Optional[str]:
    """
    Погода через Open-Meteo.
    Геокодинг -> Прогноз.
    """
    geo_url = "https://geocoding-api.open-meteo.com/v1/search"
    async with aiohttp.ClientSession() as session:
        try:
            # 1. Геокодинг
            async with session.get(geo_url, params={"name": city, "count": 1}, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    results = data.get("results", )
                    if not results:
                        return "🗺 Город не найден. Попробуй написать точнее (например, 'Moscow')."
                    
                    loc = results
                    lat, lon = loc["latitude"], loc["longitude"]
                    name = loc["name"]

                    # 2. Прогноз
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

                            # Маппинг кодов погоды в эмодзи
                            icons = {
                                0: "☀️", 1: "🌤", 2: "☁️", 3: "🌥",
                                45: "🌫", 51: "🌧", 61: "🌧", 71: "❄️", 80: "🌦"
                            }
                            icon = icons.get(condition, "🌦")

                            return (
                                f"{icon} <b>Погода в {name}</b>\n\n"
                                f"🌡 <b>Температура:</b> {temp}°C\n"
                                f"💨 <b>Ветер:</b> {windspeed} км/ч ({winddir}°)\n"
                                f"📍 <b>Координаты:</b> {lat:.2f}, {lon:.2f}\n"
                                f"📊 <i>Завтра макс/мин:</i> {w_data['daily']['temperature_2m_max']}° / {w_data['daily']['temperature_2m_min']}°"
                            )
        except Exception as e:
            print(f"Ошибка погоды: {e}")
    return "⚠️ Не удалось получить данные о погоде. Попробуй позже."

def safe_calculate(expr: str) -> Optional[float]:
    """Безопасное вычисление математики"""
    # Нормализация ввода
    expr = expr.replace("x", "*").replace("×", "*").replace(",", ".")
    # Проверка на разрешенные символы
    if not re.match(r'^[0-9+\-*/().\s]+\$', expr):
        return None
    try:
        # eval в изолированной среде
        return eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None

# --- ОБРАБОТЧИКИ КОМАНД ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user_states[message.from_user.id] = {"mode": "menu"}
    await message.answer(
        "👋 <b>Привет! Я твой универсальный помощник.</b>\n\n"
        "Я умею искать информацию, считать, показывать погоду и хранить заметки.\n"
        "Выбери действие в меню ниже:",
        reply_markup=get_main_menu_keyboard(),
        parse_mode=ParseMode.HTML
    )

@dp.message(Command("menu"))
async def cmd_menu(message: types.Message):
    user_states[message.from_user.id] = {"mode": "menu"}
    await message.answer(
        "📋 <b>Главное меню</b>\nВыбери, что хочешь сделать:",
        reply_markup=get_main_menu_keyboard(),
        parse_mode=ParseMode.HTML
    )

@dp.message(Command("exit"))
async def cmd_exit(message: types.Message):
    user_states[message.from_user.id] = {"mode": "menu"}
    await message.answer("🔙 Вышел в главное меню.", reply_markup=get_main_menu_keyboard())

# --- ЛОГИКА ТЕКСТОВЫХ СООБЩЕНИЙ (УМНЫЙ ХЕНДЛЕР) ---

@dp.message()
async def handle_text(message: types.Message):
    user_id = message.from_user.id
    text = message.text.strip()
    
    # Получаем состояние пользователя
    state = user_states.get(user_id, {"mode": "menu"})
    mode = state.get("mode", "menu")

    # 1. Глобальная команда выхода из любого режима
    if text.lower() in ["выход", "отмена", "/exit", "меню"]:
        user_states[user_id] = {"mode": "menu"}
        await message.answer("🔙 Вернулся в главное меню.", reply_markup=get_main_menu_keyboard())
        return

    # 2. Логика по активным режимам
    
    # --- РЕЖИМ КАЛЬКУЛЯТОРА ---
    if mode == "calc":
        result = safe_calculate(text)
        if result is not None:
            await message.answer(
                f"🧮 <b>Результат:</b> <code>{result}</code>\n\n"
                f"Напиши ещё пример или нажми «Вернуться в меню».",
                reply_markup=get_exit_keyboard(),
                parse_mode=ParseMode.HTML
            )
        else:
            await message.answer(
                "❌ Неверный формат. Используй цифры и знаки + - * / ().\nПример: <code>2 + 2 * 5</code>",
                reply_markup=get_exit_keyboard(),
                parse_mode=ParseMode.HTML
            )
        return

    # --- РЕЖИМ ПОИСКА ---
    if mode == "search":
        if not text:
            await message.answer("Напиши, что нужно найти (например, «как приготовить пиццу»).", reply_markup=get_exit_keyboard())
            return
        
        await message.answer("🔍 Ищу информацию в интернете... ⏳")
        results = await duckduckgo_lite_search(text, limit=3)
        
        if results:
            response = f"📜 <b>Результаты по запросу «{text}»:</b>\n\n"
            for i, res in enumerate(results, 1):
                response += f"{i}. <b>{res['title']}</b>\n"
                response += f"🔗 <a href='{res['url']}'>Ссылка на источник</a>\n"
                response += f"📝 {res['snippet']}\n\n"
            response += "🏷 <i>Источник: DuckDuckGo Lite API</i>"
        else:
            response = "😕 Ничего не найдено по этому запросу. Попробуй перефразировать."
        
        await message.answer(
            response,
            reply_markup=get_exit_keyboard(),
            parse_mode=ParseMode.HTML
        )
        return

    # --- РЕЖИМ ПОГОДЫ ---
    if mode == "weather":
        if not text:
            await message.answer("Напиши название города (например, «Москва» или «London»).", reply_markup=get_exit_keyboard())
            return
        
        await message.answer("🌤 Проверяю погоду... ⏳")
        weather_text = await get_openmeteo_weather(text)
        await message.answer(
            weather_text,
            reply_markup=get_exit_keyboard(),
            parse_mode=ParseMode.HTML
        )
        return

    # --- РЕЖИМ ЗАМЕТОК ---
    if mode == "notes":
        if text.lower() in ["список", "notes", "list"]:
            notes = user_notes.get(user_id, )
            if not notes:
                response = "📝 У тебя пока нет сохраненных заметок."
            else:
                response = "📋 <b>Твои заметки:</b>\n\n"
                for i, note in enumerate(notes[-10:], 1): # Показываем последние 10
                    response += f"{i}. {note}\n"
            await message.answer(response, reply_markup=get_exit_keyboard(), parse_mode=ParseMode.HTML)
            return
        
        # Сохранение заметки
        if user_id not in user_notes:
            user_notes[user_id] = 
        user_notes[user_id].append(text)
        await message.answer(
            f"✅ Заметка сохранена!\n\nНапиши «список», чтобы увидеть все.",
            reply_markup=get_exit_keyboard()
        )
        return

    # 3. ГЛОБАЛЬНЫЕ ТРИГГЕРЫ (работают даже из меню)
    
    # Авто-калькулятор
    if any(op in text for op in ['+', '-', '*', '/']) and re.match(r'^[0-9+\-*/().\s]+\$', text.replace("x", "*").replace(",", ".")):
        res = safe_calculate(text)
        if res is not None:
            await message.answer(
                f"🧮 <b>Результат:</b> <code>{res}</code>",
                parse_mode=ParseMode.HTML
            )
            return

    # Авто-поиск
    if "найди" in text.lower() or "поиск" in text.lower() or "find" in text.lower():
        await message.answer(
            "🔍 Включаю режим поиска. Напиши конкретный запрос:",
            reply_markup=get_exit_keyboard()
        )
        user_states[user_id] = {"mode": "search"}
        return

    # Авто-погода
    if "погода" in text.lower() or "weather" in text.lower():
        await message.answer(
            "🌤 Напиши название города для прогноза:",
            reply_markup=get_exit_keyboard()
        )
        user_states[user_id] = {"mode": "weather"}
        return

    # По умолчанию
    await message.answer(
        "🤔 Я не понял команду. Используй кнопки меню или напиши:\n"
        "/menu — открыть меню\n/exit — выйти из режима",
        reply_markup=get_main_menu_keyboard()
    )

# --- ОБРАБОТЧИКИ КНОПОК (CALLBACK QUERY) ---

@dp.callback_query(F.data.startswith("mode_"))
async def process_mode_switch(callback: types.CallbackQuery):
    action = callback.data.split("_")
    user_id = callback.from_user.id
    
    # Сброс состояния
    user_states[user_id] = {"mode": "menu"}
    
    if action == "search":
        user_states[user_id] = {"mode": "search"}
        await callback.message.edit_text(
            "🔍 <b>Режим поиска активирован</b>\n\n"
            "Напиши, что нужно найти (например, «лучшие фильмы 2023»).",
            reply_markup=get_exit_keyboard(),
            parse_mode=ParseMode.HTML
        )
    elif action == "calc":
        user_states[user_id] = {"mode": "calc"}
        await callback.message.edit_text(
            "🧮 <b>Режим калькулятора</b>\n\n"
            "Напиши пример (например, <code>10 * 5 + 2</code>).",
            reply_markup=get_exit_keyboard(),
            parse_mode=ParseMode.HTML
        )
    elif action == "weather":
        user_states[user_id] = {"mode": "weather"}
        await callback.message.edit_text(
            "🌤 <b>Режим погоды</b>\n\n"
            "Напиши название города (например, «Санкт-Петербург»).",
            reply_markup=get_exit_keyboard(),
            parse_mode=ParseMode.HTML
        )
    elif action == "notes":
        user_states[user_id] = {"mode": "notes"}
        await callback.message.edit_text(
            "📝 <b>Режим заметок</b>\n\n"
            "Пиши текст, чтобы сохранить. Напиши «список», чтобы увидеть сохраненное.",
            reply_markup=get_exit_keyboard(),
            parse_mode=ParseMode.HTML
        )
    elif action == "menu":
        await callback.message.edit_text(
            "📋 <b>Главное меню</b>\nВыбери действие:",
            reply_markup=get_main_menu_keyboard(),
            parse_mode=ParseMode.HTML
        )

# --- ЗАПУСК ---

async def main():
    print("🚀 Neai запущен в мощном режиме! ✅")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

