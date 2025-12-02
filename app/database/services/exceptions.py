"""
Исключения для работы с базой данных.

Этот модуль содержит кастомные исключения для обработки ошибок,
возникающих при работе с базой данных через SQLAlchemy.
"""

from sqlalchemy.exc import (
    DBAPIError,
    IntegrityError,
    InvalidRequestError,
    OperationalError,
    SQLAlchemyError,
)


class DatabaseError(SQLAlchemyError):
    """Базовое исключение для ошибок базы данных."""

    pass


class DatabaseConnectionError(DatabaseError, OperationalError):
    """Ошибка подключения к базе данных."""

    pass


class DatabaseIntegrityError(DatabaseError, IntegrityError):
    """Ошибка целостности данных (уникальность, внешние ключи и т.д.)."""

    pass


class DatabaseQueryError(DatabaseError, DBAPIError):
    """Ошибка выполнения запроса к базе данных."""

    pass


class DatabaseTransactionError(DatabaseError, InvalidRequestError):
    """Ошибка транзакции (откат, коммит и т.д.)."""

    pass


class UserNotFoundError(DatabaseError):
    """Пользователь не найден в базе данных."""

    pass


class UserAlreadyExistsError(DatabaseIntegrityError):
    """Пользователь уже существует в базе данных."""

    pass
