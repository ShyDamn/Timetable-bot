"""
Клавиатура главного меню бота.
"""
from aiogram.types import InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder


def build_main_menu_keyboard(is_teacher: bool = False) -> InlineKeyboardBuilder:
    """
    Создает клавиатуру главного меню.
    
    Args:
        is_teacher: Является ли пользователь преподавателем
    
    Returns:
        InlineKeyboardBuilder с кнопками меню
    """
    keyboard = InlineKeyboardBuilder()
    
    if is_teacher:
        keyboard.row(InlineKeyboardButton(text="Моё расписание", callback_data="teacher_schedule"))
    else:
        keyboard.row(InlineKeyboardButton(text="На сегодня", callback_data="timetable_today"))
        keyboard.row(InlineKeyboardButton(text="На завтра", callback_data="timetable_nextday"))
        keyboard.row(InlineKeyboardButton(text="На текущую неделю", callback_data="timetable_current_week"))
        keyboard.row(InlineKeyboardButton(text="На следующую неделю", callback_data="timetable_next_week"))
    
    keyboard.row(InlineKeyboardButton(text="Найти свободную аудиторию", callback_data="free_audiences"))
    keyboard.row(InlineKeyboardButton(text="Пересдачи", callback_data="retakes"))
    keyboard.row(InlineKeyboardButton(text="Настройки", callback_data="settings"))
    
    return keyboard


# Предзагруженная клавиатура для обратной совместимости
main_menu = build_main_menu_keyboard().as_markup()

