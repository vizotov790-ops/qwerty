import os
import asyncio
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
import aiohttp

# Инициализация
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("Не найден BOT_TOKEN в переменных окружения!")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Глобальные состояния (упрощенно)
user_states = {}

# Вспомогательные функции
def create_menu_keyboard():
    buttons = [
        [InlineKeyboardButton(text="🔍 Поиск", callback_data="search")],
        [InlineKeyboardButton(text="🧮 Калькулятор", callback_data="calc")],
        [InlineKeyboardButton(text="🌤 Погода", callback_data="weather")],
        [InlineKeyboardButton(text="📝 Заметки", callback_data="notes")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "Привет! Я твой универсальный помощник.\nВыбери действие в меню ниже или напиши команду.",
        reply_markup=create_menu_keyboard()
    )

@dp.message(Command("menu"))
async def cmd_menu(message: types.Message):
    await message.answer("Главное меню:", reply_markup=create_menu_keyboard())

@dp.message()
async def handle_text(message: types.Message):
    text = message.text.lower()
    
    # Логика калькулятора (приоритет)
    if any(op in text for op in ['+', '-', '*', '/']) and all(c.isdigit() or c in '+-*/(). ' for c in text.replace(' ', '')):
        try:
            # Безопасное вычисление
            result = eval(text, {"__builtins__": {}}, {})
            await message.answer(f"Результат: {result}")
            return
        except:
            pass

    # Логика поиска (упрощенная заглушка)
    if "найти" in text or "поиск" in text:
        await message.answer("Выполняю поиск... (Здесь будет логика DuckDuckGo)")
        return

    # Ответ по умолчанию
    await message.answer("Я пока учусь. Попробуй нажать на кнопки внизу или использовать /menu.")

@dp.callback_query(F.data == "search")
async def process_search(callback: types.CallbackQuery):
    await callback.message.edit_text("Режим поиска активирован. Напиши, что нужно найти.")
    user_states[callback.from_user.id] = "search_mode"

@dp.callback_query(F.data == "calc")
async def process_calc(callback: types.CallbackQuery):
    await callback.message.edit_text("Режим калькулятора. Напиши пример (например, 2+2).")
    user_states[callback.from_user.id] = "calc_mode"

@dp.callback_query(F.data == "weather")
async def process_weather(callback: types.CallbackQuery):
    await callback.message.edit_text("Запрос погоды... (Здесь будет логика Open-Meteo)")

@dp.callback_query(F.data == "notes")
async def process_notes(callback: types.CallbackQuery):
    await callback.message.edit_text("Режим заметок. Напиши текст заметки.")

async def main():
    print("Neai zapushchen ✅")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

