from typing import Optional

# Импорты исключений APScheduler
try:
    from apscheduler.exceptions import (
        ConflictingIdError,
        JobLookupError,
        SchedulerError,
        SerializationError,
    )
except ImportError:
    # В некоторых версиях APScheduler исключения могут быть в другом месте
    # Используем базовые исключения Python
    class ConflictingIdError(Exception):
        """Ошибка конфликта ID задачи"""
        pass
    
    class JobLookupError(Exception):
        """Ошибка поиска задачи"""
        pass
    
    class SchedulerError(Exception):
        """Общая ошибка планировщика"""
        pass
    
    class SerializationError(Exception):
        """Ошибка сериализации"""
        pass
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.jobstores.redis import RedisJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from config import TIMEZONE
from loguru import logger
from redis.asyncio import Redis
from services.none_module import _NoneModule
from services.redis import redis


def _get_scheduler_obj(redis_instance: Redis | _NoneModule) -> AsyncIOScheduler:
    """
    Создает и настраивает объект планировщика APScheduler.
    
    Args:
        redis_instance: Экземпляр Redis или _NoneModule
        
    Returns:
        Настроенный AsyncIOScheduler
        
    Raises:
        SchedulerError: Если не удалось создать планировщик
    """
    job_defaults = {"misfire_grace_time": 3600}

    try:
    if not isinstance(redis_instance, _NoneModule):
        cfg = redis_instance.connection_pool.connection_kwargs
        jobstores = {
            "default": RedisJobStore(
                host=cfg.get("host", "localhost"),
                port=cfg.get("port", 6379),
                db=cfg.get("db", 0),
                password=cfg.get("password"),
            )
        }
    else:
        jobstores = {"default": MemoryJobStore()}

    scheduler = AsyncIOScheduler(jobstores=jobstores, job_defaults=job_defaults, timezone=TIMEZONE)

    logger.debug(f"Scheduler configured with jobstores: {jobstores}")
    return scheduler
    except Exception as e:
        logger.error(f"Failed to create scheduler: {e}")
        raise SchedulerError(f"Failed to initialize scheduler: {e}") from e


async def init_scheduler_jobs() -> None:
    """
    Инициализация задач для планировщика с полной обработкой ошибок.
    
    Raises:
        SchedulerError: Если не удалось инициализировать задачи
    """
    from datetime import date, datetime, time, timedelta

    from apscheduler.triggers.cron import CronTrigger
    from handlers.schedule_handler import next_day, next_para
    from utils import retakeParser, scheduleParser

    try:
        # Принудительно обновляем расписание при старте
        logger.info("Updating timetable on startup...")
        try:
            await scheduleParser.updateTable()
            logger.success("Timetable updated on startup")
        except Exception as e:
            logger.error(f"Не удалось обновить расписание при запуске: {e}")
            # Не прерываем инициализацию, продолжаем с существующим расписанием
        
        # Принудительно обновляем пересдачи при старте
        logger.info("Updating retakes on startup...")
        try:
            await retakeParser.update_retakes()
            logger.success("Retakes updated on startup")
        except Exception as e:
            logger.error(f"Не удалось обновить пересдачи при запуске: {e}")
            # Не прерываем инициализацию, продолжаем с существующими пересдачами

        # Добавляем задачи для уведомлений о парах
        try:
            time_set = await scheduleParser.get_time()
            if not time_set:
                logger.warning("Временные слоты не найдены в расписании, пропуск уведомлений о парах")
            else:
                for time_str in time_set:
                    try:
                        if " - " not in time_str:
                            logger.warning(f"Invalid time format: {time_str}, skipping")
                            continue
                            
            time_list = time_str.split(" - ")
                        if len(time_list) != 2:
                            logger.warning(f"Invalid time format: {time_str}, skipping")
                            continue

            hour_start, minute_start = map(int, time_list[0].split(":"))
            start = datetime.combine(date.today(), time(hour=hour_start, minute=minute_start)) - timedelta(minutes=5)
                        
                scheduler.add_job(
                    next_para,
                    trigger=CronTrigger(hour=start.hour, minute=start.minute, timezone=TIMEZONE),
                    args=[time_list[0]],
                    name=f"para-{time_list[0]}",
                    replace_existing=True,
                    timezone=TIMEZONE,
                )
                    except (ValueError, IndexError) as e:
                        logger.error(f"Ошибка парсинга времени '{time_str}': {e}, пропуск")
                        continue
                    except ConflictingIdError as e:
                        logger.warning(f"Задача para-{time_list[0]} уже существует: {e}")
                        continue
                    except SerializationError as e:
                        logger.error(f"Ошибка сериализации для задачи para-{time_list[0]}: {e}")
                        continue
            except JobLookupError as e:
                        logger.error(f"Ошибка добавления задачи para-{time_list[0]}: {e}")
                        continue
                    except Exception as e:
                        logger.error(f"Неожиданная ошибка при добавлении задачи para-{time_list[0]}: {e}")
                        continue

        except Exception as e:
            logger.error(f"Не удалось добавить задачи уведомлений о парах: {e}")

        # Добавляем задачу для следующего дня
        try:
            scheduler.add_job(
                next_day,
                trigger=CronTrigger(hour=0, timezone=TIMEZONE),
                name="next_day",
                replace_existing=True,
                timezone=TIMEZONE,
            )
        except ConflictingIdError as e:
            logger.warning(f"Задача next_day уже существует: {e}")
        except SerializationError as e:
            logger.error(f"Ошибка сериализации для задачи next_day: {e}")
        except JobLookupError as e:
            logger.error(f"Ошибка добавления задачи next_day: {e}")
        except Exception as e:
            logger.error(f"Неожиданная ошибка при добавлении задачи next_day: {e}")

        # Добавляем задачу для обновления расписания
        try:
            scheduler.add_job(
                scheduleParser.updateTable,
                "interval",
                name="Update table",
                replace_existing=True,
                seconds=600,
                timezone=TIMEZONE,
            )
        except ConflictingIdError as e:
            logger.warning(f"Задача Update table уже существует: {e}")
        except SerializationError as e:
            logger.error(f"Ошибка сериализации для задачи Update table: {e}")
        except JobLookupError as e:
            logger.error(f"Ошибка добавления задачи Update table: {e}")
        except Exception as e:
            logger.error(f"Неожиданная ошибка при добавлении задачи Update table: {e}")

        # Добавляем задачу для обновления пересдач
        try:
            scheduler.add_job(
                retakeParser.update_retakes,
                "interval",
                name="Update retakes",
                replace_existing=True,
                hours=6,  # Обновляем каждые 6 часов
                timezone=TIMEZONE,
            )
        except ConflictingIdError as e:
            logger.warning(f"Задача Update retakes уже существует: {e}")
        except SerializationError as e:
            logger.error(f"Ошибка сериализации для задачи Update retakes: {e}")
        except JobLookupError as e:
            logger.error(f"Ошибка добавления задачи Update retakes: {e}")
        except Exception as e:
            logger.error(f"Неожиданная ошибка при добавлении задачи Update retakes: {e}")

        logger.success("Задачи планировщика успешно инициализированы")
    except SchedulerError as e:
        logger.critical(f"Критическая ошибка планировщика: {e}")
        raise
    except Exception as e:
        logger.error(f"Не удалось инициализировать задачи планировщика: {e}")
        raise SchedulerError(f"Failed to initialize scheduler jobs: {e}") from e


scheduler: AsyncIOScheduler = _get_scheduler_obj(redis)
