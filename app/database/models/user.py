"""
Модель пользователя бота.

Содержит информацию о пользователе, его группе и настройках уведомлений.
"""
from enum import Enum

from database.database import db
from sqlalchemy import BigInteger, Boolean, Column, DateTime, Enum as SQLEnum, String, UniqueConstraint
from sqlalchemy.sql import func


class UserRole(str, Enum):
    """Роли пользователей в системе."""
    BACHELOR = "бакалавр"
    SPECIALIST = "специалист"
    MASTER = "магистр"
    TEACHER = "преподаватель"
    ADMIN = "администратор"
    
    def __str__(self) -> str:
        """Возвращает строковое представление роли."""
        return self.value


class User(db.Model):
    """
    Модель пользователя бота.
    
    Хранит информацию о пользователе, его группе, настройках и роли.
    """
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("id"),)

    id = Column(BigInteger, primary_key=True, index=True)
    course = Column(String(128), nullable=False)
    direction = Column(String(128), nullable=False)
    profile = Column(String(128), nullable=False)
    group = Column(String(128), nullable=False)
    send_notifications = Column(Boolean, nullable=False, default=True)
    registration_date = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    role = Column(String(50), nullable=True, default=UserRole.BACHELOR.value)
    
    # Примечание: Методы модели лучше выносить в сервисный слой (services/user.py)
    # для разделения ответственности и упрощения тестирования
