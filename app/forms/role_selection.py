"""
Формы для выбора роли при регистрации.
"""
from aiogram.fsm.state import State, StatesGroup


class RoleSelection(StatesGroup):
    """Состояния выбора роли пользователя."""
    role = State()

