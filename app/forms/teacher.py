"""
Формы для регистрации преподавателей.
"""
from aiogram.fsm.state import State, StatesGroup


class TeacherRegister(StatesGroup):
    """Состояния регистрации преподавателя."""
    name = State()

