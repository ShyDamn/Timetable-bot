"""
Клавиатуры для админ-панели.

Модуль предоставляет функции для создания клавиатур админ-панели.
Клавиатуры предзагружаются при старте бота для оптимизации.
"""
from typing import Literal

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from services import context


def build_admin_keyboard(lang: Literal["ru", "en"] = "ru") -> InlineKeyboardMarkup:
    """
    Создает клавиатуру для админ-панели.
    
    Args:
        lang: Язык интерфейса ("ru" или "en")
        
    Returns:
        InlineKeyboardMarkup для админ-панели
    """
    builder = InlineKeyboardBuilder()
    for item in context[lang].admin_panel_main:
        builder.add(InlineKeyboardButton(text=item[0], callback_data=item[1]))
    return builder.as_markup()


def build_bot_commands_keyboard(lang: Literal["ru", "en"] = "ru") -> InlineKeyboardMarkup:
    """
    Создает клавиатуру с командами бота для админ-панели.
    
    Args:
        lang: Язык интерфейса ("ru" или "en")
        
    Returns:
        InlineKeyboardMarkup с командами бота
    """
    builder = InlineKeyboardBuilder()
    for item in context[lang].bot_commands:
        if lang == "en":
            builder.add(InlineKeyboardButton(text=item[0], callback_data=item[1]))
        else:
            builder.row(InlineKeyboardButton(text=item[0], callback_data=item[1]))
    
    if lang == "en":
        builder.adjust(4)
    
    builder.row(InlineKeyboardButton(text=context[lang].back, callback_data="admin_back"))
    return builder.as_markup()


# Предзагруженные клавиатуры для обратной совместимости
class ru:
    """Клавиатуры для русского языка (предзагружены)."""
    lang: str = "ru"
    main: InlineKeyboardMarkup = build_admin_keyboard("ru")
    bot_commands: InlineKeyboardMarkup = build_bot_commands_keyboard("ru")


class en:
    """Клавиатуры для английского языка (предзагружены)."""
    lang: str = "en"
    main: InlineKeyboardMarkup = build_admin_keyboard("en")
    bot_commands: InlineKeyboardMarkup = build_bot_commands_keyboard("en")
