"""
Модуль для форматирования дат и времени.

Предоставляет функции для работы с датами в русской локали.
"""

from datetime import date, datetime

from config import TIMEZONE

# Словарь для перевода названий дней недели
DAY_NAMES_RU = {
    "Monday": "Понедельник",
    "Tuesday": "Вторник",
    "Wednesday": "Среда",
    "Thursday": "Четверг",
    "Friday": "Пятница",
    "Saturday": "Суббота",
    "Sunday": "Воскресенье",
}


def get_current_datetime() -> datetime:
    """
    Возвращает текущую дату и время с учетом часового пояса.
    
    Returns:
        Текущая дата и время
    """
    return datetime.now(TIMEZONE)


def format_date(date_obj: date | datetime) -> str:
    """
    Форматирует дату в формат DD.MM.YYYY.
    
    Args:
        date_obj: Объект date или datetime
        
    Returns:
        Отформатированная строка даты
    """
    return date_obj.strftime("%d.%m.%Y")


def format_day_name(date_obj: date | datetime) -> str:
    """
    Возвращает название дня недели на русском языке.
    
    Args:
        date_obj: Объект date или datetime
        
    Returns:
        Название дня недели на русском
    """
    day_name_en = date_obj.strftime("%A")
    return DAY_NAMES_RU.get(day_name_en, day_name_en)

