import os
import asyncio
import re
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.enums import ParseMode
from typing import Optional, List, Dict

# ИНИЦИАЛИЗАЦИЯ
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("❌ Критическая ошибка: Не найден BOT_TOKEN в переменных окружения!")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ХРАНИЛИЩЕ ДАННЫХ
user_states: Dict[int, dict] = {}
user_notes: Dict[int, List[str]] = {}

# КЛАВИАТУРЫ
def get_main_menu_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="🤖 ИИ-ассистент", callback_data="mode_ai"),
            InlineKeyboardButton(text="🔍 Поиск в интернете", callback_data="mode_search")
        ],
        [
            InlineKeyboardButton(text="🎨 Генерация картинок", callback_data="mode_image"),
            InlineKeyboardButton(text="🧮 Калькулятор", callback_data="mode_calc")
        ],
        [
            InlineKeyboardButton(text="🌤 Погода", callback_data="mode_weather"),
            InlineKeyboardButton(text="📝 Заметки", callback_data="mode_notes")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_exit_keyboard() -> InlineKeyboardMarkup:
    buttons = [[InlineKeyboardButton(text="🔙 Вернуться в меню", callback_data="mode_menu")]]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# ИИ-АССИСТЕНТ
async def ask_ai(prompt: str) -> str:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://api.your-ai-provider.com",  # Замени на свой API
                json={"prompt": prompt},
                timeout=20
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get("response", "Не удалось получить ответ")
    except Exception as e:
        print(f"Ошибка ИИ: {e}")
    return "⚠️ Ошибка при обращении к ИИ"

# ПОИСК
async def duckduckgo_search(query: str, limit: int = 3) -> List[dict]:
    url = "https://api.duckduckgo.com/"
    params = {
        "q": query,
        "format": "json",
        "no_html": 1,
        "skip_disambig": 1
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    results = []
                    topics = data.get("RelatedTopics", [])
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
    return []

# ПОГОДА
async def get_weather(city: str) -> Optional[str]:
    geo_url = "https://geocoding-api.open-meteo.com/v1/search"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(geo_url, params={"name": city, "count": 1}, timeout=10) as resp:
                if resp.status == 200:
                    data = await resp.

