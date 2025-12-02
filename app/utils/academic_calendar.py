"""
Модуль для работы с академическим календарем.

Определяет начало учебного года и вычисляет тип недели (числитель/знаменатель).
"""

from datetime import date, datetime
from typing import Literal

from config import TIMEZONE


def get_academic_year_start(current_date: date | datetime | None = None) -> date:
    """
    Определяет дату начала учебного года.
    
    Учебный год начинается 1 сентября. Если текущая дата до 1 сентября,
    то начало учебного года - 1 сентября прошлого года.
    
    Args:
        current_date: Текущая дата (по умолчанию сегодня)
        
    Returns:
        Дата начала учебного года
    """
    if current_date is None:
        current_date = datetime.now(TIMEZONE).date()
    elif isinstance(current_date, datetime):
        current_date = current_date.date()
    
    year = current_date.year
    # Если дата до 1 сентября, начало учебного года - прошлый год
    if current_date < date(year, 9, 1):
        year -= 1
    
    return date(year, 9, 1)


def get_week_number_from_academic_start(current_date: date | datetime | None = None) -> int:
    """
    Вычисляет номер недели от начала учебного года.
    
    Args:
        current_date: Текущая дата (по умолчанию сегодня)
        
    Returns:
        Номер недели от начала учебного года (начинается с 1)
    """
    from datetime import timedelta
    
    if current_date is None:
        current_date = datetime.now(TIMEZONE).date()
    elif isinstance(current_date, datetime):
        current_date = current_date.date()
    
    academic_start = get_academic_year_start(current_date)
    
    # Вычисляем номер недели (неделя начинается с понедельника)
    # Находим понедельник начала учебного года
    academic_start_weekday = academic_start.weekday()  # 0 = понедельник, 6 = воскресенье
    if academic_start_weekday == 6:  # Если 1 сентября - воскресенье
        academic_start_monday = academic_start
    else:
        # Находим понедельник недели, в которую попадает 1 сентября
        academic_start_monday = academic_start - timedelta(days=academic_start_weekday)
    
    # Вычисляем разницу от понедельника начала учебного года
    days_from_monday = (current_date - academic_start_monday).days
    
    # Номер недели (начинается с 1)
    week_number = (days_from_monday // 7) + 1
    
    return week_number


def get_week_type(current_date: date | datetime | None = None) -> Literal["Числитель", "Знаменатель"]:
    """
    Определяет тип недели (числитель или знаменатель) на основе академического календаря.
    
    Первая неделя учебного года - числитель.
    Нечетные недели - числитель, четные - знаменатель.
    
    Args:
        current_date: Текущая дата (по умолчанию сегодня)
        
    Returns:
        "Числитель" или "Знаменатель"
    """
    week_number = get_week_number_from_academic_start(current_date)
    
    # Нечетные недели = числитель, четные = знаменатель
    return "Числитель" if week_number % 2 == 1 else "Знаменатель"


def get_week_type_for_date(target_date: date | datetime) -> Literal["Числитель", "Знаменатель"]:
    """
    Определяет тип недели для конкретной даты.
    
    Args:
        target_date: Дата, для которой нужно определить тип недели
        
    Returns:
        "Числитель" или "Знаменатель"
    """
    return get_week_type(target_date)
