"""
Модуль для управления жизненным циклом бота и работы с логами.
"""

import os
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from config import LOGS_PATH
from loguru import logger


def is_running_in_docker() -> bool:
    """
    Проверяет, запущен ли бот в Docker контейнере.
    
    Returns:
        True если запущен в Docker, False иначе
    """
    # Проверяем наличие файла .dockerenv или переменной окружения
    return Path("/.dockerenv").exists() or os.environ.get("DOCKER_CONTAINER") == "true"


async def shutdown_bot(graceful: bool = True) -> None:
    """
    Корректное выключение бота.
    
    Args:
        graceful: Если True, выполняет graceful shutdown (завершает текущие задачи)
    """
    from bot import bot, dp
    from services import scheduler

    logger.info("Инициируется завершение работы бота...")

    try:
        # Останавливаем scheduler
        if scheduler.running:
            scheduler.shutdown(wait=True)
            logger.info("Планировщик остановлен")

        # Останавливаем polling
        if dp and dp._polling:
            await dp.stop_polling()
            logger.info("Polling остановлен")

        # Закрываем сессию бота
        if bot.session:
            await bot.session.close()
            logger.info("Сессия бота закрыта")

        logger.success("Завершение работы бота завершено")
    except Exception as e:
        logger.error(f"Ошибка при завершении работы бота: {e}")
    finally:
        if not graceful:
            exit(0)


async def reload_bot() -> None:
    """
    Перезагрузка бота (только в Docker).
    
    Raises:
        RuntimeError: Если бот запущен не в Docker
    """
    if not is_running_in_docker():
        raise RuntimeError(
            "Bot reload is only available in Docker container. "
            "Please restart the container manually or use shutdown_bot() instead."
        )

    logger.info("Перезагрузка бота...")
    # В Docker можно использовать сигнал для перезапуска или просто exit
    # Docker Compose автоматически перезапустит контейнер при exit
    await shutdown_bot(graceful=False)


def delete_logs(older_than_days: int = 30) -> None:
    """
    Удаляет логи, старше указанного количества дней.
    
    Args:
        older_than_days: Количество дней, после которых логи удаляются (по умолчанию 30)
    """
    if not LOGS_PATH.exists():
        logger.warning(f"Logs directory does not exist: {LOGS_PATH}")
        return

    cutoff_date = datetime.now() - timedelta(days=older_than_days)
    deleted_count = 0
    total_size_freed = 0

    try:
        for log_file in LOGS_PATH.glob("*.log"):
            try:
                # Получаем время модификации файла
                file_mtime = datetime.fromtimestamp(log_file.stat().st_mtime)
                
                if file_mtime < cutoff_date:
                    file_size = log_file.stat().st_size
                    log_file.unlink()
                    deleted_count += 1
                    total_size_freed += file_size
                    logger.debug(f"Deleted old log file: {log_file.name} (age: {(datetime.now() - file_mtime).days} days)")
            except Exception as e:
                logger.error(f"Error deleting log file {log_file.name}: {e}")

        if deleted_count > 0:
            logger.success(
                f"Deleted {deleted_count} log file(s) older than {older_than_days} days "
                f"(freed {total_size_freed / 1024 / 1024:.2f} MB)"
            )
        else:
            logger.debug(f"No log files older than {older_than_days} days found")
    except Exception as e:
        logger.error(f"Error during log cleanup: {e}")


def get_logs() -> Path:
    logger.info("Получение логов")
    zip_path = LOGS_PATH / "logs.zip"
    with zipfile.ZipFile(zip_path, mode="w") as archive:
        for file_name in sorted(LOGS_PATH.glob("*.log")):
            archive.write(file_name, f"logs/{file_name.name}")
    logger.info("Логи возвращены")
    return zip_path
