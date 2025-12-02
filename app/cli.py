"""
CLI модуль для управления ботом.

Предоставляет команды для:
- Запуска бота
- Управления миграциями БД
- Просмотра миграций
"""
import asyncio
import os
from datetime import datetime

import bot
import click
from alembic import command as alembic
from alembic.command import revision as alembic_revision
from alembic.config import Config
from alembic.util.exc import CommandError
from alembic.script import ScriptDirectory
from alembic.script.revision import ResolutionError
from config import DATABASE_URL, ENABLE_APSCHEDULER, SKIP_UPDATES
from handlers import COMMANDS
from loguru import logger
from services import init_scheduler_jobs, scheduler
from utils.botMethods import shutdown_bot


@logger.catch
def get_alembic_conf(sync: bool = False) -> Config:
    alembic_cfg = Config()
    alembic_cfg.set_main_option("script_location", "migrations")
    # Для синхронных миграций преобразуем async URL в sync
    db_url = DATABASE_URL
    if sync and "postgresql+asyncpg://" in db_url:
        db_url = db_url.replace("postgresql+asyncpg://", "postgresql+psycopg2://")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    alembic_cfg.config_file_name = os.path.join("migrations", "alembic.ini")
    if os.path.isdir("migrations") is False:
        logger.opt(colors=True).info("<light-blue>Initiating alembic...</light-blue>")
        alembic.init(alembic_cfg, "migrations", "generic" if sync else "async")
        with open("migrations/env.py", "r+") as f:
            content = f.read()
            content = content.replace(
                "target_metadata = None", "from database import db\ntarget_metadata = db.metadata"
            )
            f.seek(0)
            f.write(content)
            f.truncate()

    logger.debug(f"Alembic is configured ({'Sync' if sync else 'Async'})")
    return alembic_cfg


@logger.catch
def set_bot_properties():
    loop = bot.executor.asyncio.get_event_loop()
    _ = loop.run_until_complete(bot.bot.get_me())
    for prop, val in _:
        setattr(bot.bot, prop, val)


# CLI COMMANDS
class CliGroup(click.Group):
    def list_commands(self, ctx):
        return ["showmigrations", "makemigrations", "migrate", "run"]


@click.group(cls=CliGroup)
@click.pass_context
def cli(ctx):
    pass


@logger.catch
async def _run():
    logger.info("Подключение к Telegram...")

    me = await bot.bot.get_me()
    logger.opt(colors=True).info(f"Bot running as <light-blue>@{me.username}</light-blue>")

    # Обновляем расписание при старте в фоне (не блокируем запуск бота)
    async def update_timetable_background():
        try:
            from utils import scheduleParser, retakeParser
            logger.info("Обновление расписания при запуске...")
            await scheduleParser.updateTable()
            logger.success("Расписание обновлено при запуске")
            
            logger.info("Обновление расписания пересдач при запуске...")
            await retakeParser.update_retakes()
            logger.success("Расписание пересдач обновлено при запуске")
        except Exception as e:
            logger.error(f"Не удалось обновить расписание при запуске: {e}")
    
    # Запускаем обновление в фоне
    import asyncio
    asyncio.create_task(update_timetable_background())

    if ENABLE_APSCHEDULER is True:
        scheduler.start()
        scheduler.remove_all_jobs()
        await init_scheduler_jobs()
        logger.success("Задачи планировщика инициализированы и планировщик запущен!")

    # Добавляем команды в бота
    from aiogram.types import BotCommandScopeAllPrivateChats

    # Команды бота загружаются из handlers/__init__.py (COMMANDS)
    # Можно также добавить загрузку из .env или формирование автоматически
    await bot.bot.set_my_commands(
        commands=COMMANDS,
        scope=BotCommandScopeAllPrivateChats(),
    )

    logger.success("Запущен polling бота!")
    
    try:
        await bot.dp.start_polling(bot.bot, skip_updates=SKIP_UPDATES)
    except KeyboardInterrupt:
        logger.info("Получено прерывание с клавиатуры, завершение работы...")
        await shutdown_bot(graceful=True)
    except Exception as e:
        logger.error(f"Ошибка во время polling: {e}")
        await shutdown_bot(graceful=True)
        raise


@cli.command()
@logger.catch
def run():
    asyncio.run(_run())


@logger.catch
@cli.command()
@click.option("--verbose", default=False, is_flag=True)
def showmigrations(verbose):
    cfg = get_alembic_conf()
    history = alembic.history(cfg, verbose=verbose)
    logger.info(history)


def load_models():
    from database.models import models

    logger.opt(colors=True).info(f"Loaded <y>{len(models)}</y> models")


@cli.command()
@click.option("-m", "--message", default=None)
@click.option("-s", "--sync", default=True)
def makemigrations(message, sync):
    if message is None:
        message = datetime.now().strftime("%Y_%m_%d_%H_%M_%S")

    load_models()

    try:
        cfg = get_alembic_conf(sync)
        alembic_revision(
            config=cfg,
            message=message,
            autogenerate=True,
            sql=False,
            head="head",
            splice=False,
            branch_label=None,
            version_path=None,
            rev_id=None,
        )
        print("Alembic revision")
    except CommandError as err:
        print("Alembic Command Error")
        if str(err) == "Target database is not up to date.":
            print('Run "python bot.py migrate"')


@logger.catch
@cli.command()
@click.option("-r", "--revision", default="head")
@click.option("--upgrade/--downgrade", default=True, help="Default is upgrade")
@click.option("-s", "--sync", default=True)
def migrate(revision, upgrade, sync):
    """
    Применяет миграции базы данных.
    
    Args:
        revision: Ревизия для применения (по умолчанию "head")
        upgrade: Применить миграции (True) или откатить (False)
        sync: Использовать синхронный режим (True) или асинхронный (False)
    """
    cfg = get_alembic_conf(sync)
    try:
        if upgrade is True:
            alembic.upgrade(cfg, revision)
            logger.debug("Alembic upgrade")
        else:
            alembic.downgrade(cfg, "-1" if revision == "head" else revision)
            logger.debug("Alembic downgrade")
    except (CommandError, ResolutionError) as e:
        error_msg = str(e)
        # Если ревизия не найдена, пробуем применить миграции с "head"
        if "No such revision" in error_msg or "Can't locate revision" in error_msg:
            logger.warning(f"Ревизия не найдена: {error_msg}")
            logger.info("Попытка применить миграции с 'head'...")
            try:
                # Получаем список доступных ревизий
                script = ScriptDirectory.from_config(cfg)
                heads = script.get_revisions("head")
                if heads:
                    logger.info(f"Найдены доступные ревизии: {[h.revision for h in heads]}")
                    # Пробуем применить последнюю доступную ревизию
                    alembic.upgrade(cfg, "head")
                    logger.success("Миграции успешно применены с 'head'")
                else:
                    logger.warning("Нет доступных миграций. Возможно, база данных уже актуальна или миграции отсутствуют.")
            except Exception as e2:
                logger.error(f"Не удалось применить миграции: {e2}")
                # Не прерываем выполнение, так как это может быть нормальной ситуацией
                # (например, миграции уже применены или база данных пустая)
        else:
            # Для других ошибок просто логируем
            logger.error(f"Ошибка при применении миграций: {error_msg}")
            raise
