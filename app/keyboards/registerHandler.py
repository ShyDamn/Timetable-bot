"""
Клавиатуры для регистрации.

Модуль предоставляет функции для создания клавиатур регистрации.
Клавиатуры предзагружаются при старте бота для оптимизации.
"""
from typing import Literal

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import ReplyKeyboardBuilder
from services import context


def build_cancel_keyboard(lang: Literal["ru", "en"] = "ru") -> ReplyKeyboardMarkup:
    """
    Создает клавиатуру с кнопкой отмены.
    
    Args:
        lang: Язык интерфейса ("ru" или "en")
        
    Returns:
        ReplyKeyboardMarkup с кнопкой отмены
    """
    builder = ReplyKeyboardBuilder()
    builder.add(KeyboardButton(text=context[lang].cancel))
    return builder.as_markup(resize_keyboard=True)


def build_type_episode_keyboard(lang: Literal["ru", "en"] = "en") -> ReplyKeyboardMarkup:
    """
    Создает клавиатуру для выбора типа эпизода.
    
    Args:
        lang: Язык интерфейса ("ru" или "en")
        
    Returns:
        ReplyKeyboardMarkup с кнопками выбора типа эпизода
    """
    builder = ReplyKeyboardBuilder()
    builder.row(
        KeyboardButton(text=context[lang].main_episode),
        KeyboardButton(text=context[lang].episode_aftershow)
    )
    return builder.as_markup(resize_keyboard=True)


# Предзагруженные клавиатуры для обратной совместимости
class ru:
    """Клавиатуры для регистрации на русском языке (предзагружены)."""
    lang: str = "ru"
    cancel: ReplyKeyboardMarkup = build_cancel_keyboard("ru")
    courses: ReplyKeyboardBuilder = ReplyKeyboardBuilder()  # Пока не используется


class en:
    """Клавиатуры для регистрации на английском языке (предзагружены)."""
    lang: str = "en"
    cancel: ReplyKeyboardMarkup = build_cancel_keyboard("en")
    typeEpisode: ReplyKeyboardMarkup = build_type_episode_keyboard("en")
