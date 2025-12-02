import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from loguru import logger
from pytz import timezone

def loadEnv(env_file: str | None = None) -> None:
    """
    Загружает переменные окружения из .env файла.

    Args:
        env_file: Путь к .env файлу (по умолчанию из ENVFILE или .env)
    """
    if env_file is None:
        env_file = os.getenv("ENVFILE", ".env")

    if env_file.endswith(".env"):
        env_path = Path.cwd() / env_file
        if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=True)
            logger.debug(f"Loaded environment from {env_path}")
        else:
            logger.warning(f"Environment file not found: {env_path}")


def get_env_bool(env_name: str, default: bool = False) -> bool:
    env_val = os.getenv(env_name)
    if env_val is None or not isinstance(env_val, str) or not env_val.lower() in ["true", "false", "1", "0"]:
        return default

    env_val_lower = env_val.lower()
    if env_val_lower in ["1", "0"]:
        return bool(int(env_val_lower))

    return env_val_lower.lower() == "true"


def get_env_str(env_key: str, default: str = None, required: bool = False) -> str | None:
    env_val = os.getenv(env_key, default)
    if env_val is None or isinstance(env_val, str) and env_val.lower() == "none":
        if required:
            raise NameError(f'name "{env_key}" is not defined in your env file')
        return None
    return env_val


def set_up_logger(log_level: str, logs_path: Path):
    logger.remove()
    logger.add(
        sys.stdout,
        colorize=True,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level}</level>::<blue>{module}</blue>::<cyan>{function}</cyan>::<cyan>{line}</cyan> | <level>{message}</level>",
        level=log_level,
        backtrace=True,
        diagnose=True,
    )

    logger.add(
        logs_path / "file_{time:YYYY-MM-DD_HH-mm-ss}.log",
        rotation="5 MB",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level}::{module}::{function}::{line} | {message}",
        level="TRACE",
        backtrace=True,
        diagnose=True,
    )


loadEnv()

def get_project_path() -> Path:
    """Возвращает путь к корню проекта."""
    return Path.cwd()


def get_app_path() -> Path:
    """Возвращает путь к директории app."""
    return Path(__file__).parent


def get_files_path() -> Path:
    """Возвращает путь к директории с файлами."""
    return get_project_path() / get_env_str("FILES_PATH", default="files")


def get_logs_path() -> Path:
    """Возвращает путь к директории с логами."""
    return get_project_path() / "logs"


def get_keyboards_path() -> Path:
    """Возвращает путь к директории с клавиатурами."""
    return get_app_path() / get_env_str("KEYBOARDS_DIR", default="keyboards")


# SOURCES OF PROJECT
PROJECT_PATH = get_project_path()
APP_PATH = get_app_path()
TIMETABLE_FILENAME: str = get_env_str("TIMETABLE_FILENAME", default="timetable.xlsx", required=True)
CONTEXT_FILE: str = get_env_str("CONTEXT_FILE", default="context")

KEYBOARDS_DIR = get_env_str("KEYBOARDS_DIR", default="keyboards")
HANDLERS_DIR = get_env_str("HANDLERS_DIR", default="handlers")
FILES_PATH: Path = get_files_path()
TIMETABLE_PATH: Path = FILES_PATH / TIMETABLE_FILENAME
KEYBOARDS_PATH: Path = get_keyboards_path()

# LOGGER SETTINGS
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOGS_PATH = get_logs_path()
set_up_logger(LOG_LEVEL, LOGS_PATH)


# BOT SETTINGS
CS_URL = get_env_str("CS_URL", required=True)
RETAKES_URL = get_env_str("RETAKES_URL", default="https://www.cs.vsu.ru/pvtex/")
TIMEZONE = timezone(get_env_str("TIMEZONE", default="GMT"))

# TELEGRAM BOT SETTINGS
API_TOKEN = get_env_str("TELEGRAM_API_TOKEN", required=True)
SKIP_UPDATES = get_env_bool("SKIP_UPDATES", default=True)
ADMIN_CHAT_ID = get_env_str("ADMIN_CHAT_ID", required=True)


# Telegram server configuration
# Если TG_SERVER не указан, используется официальный API сервер Telegram
TG_SERVER = get_env_str("TG_SERVER")
LOCAL = get_env_bool("LOCAL", default=False)

PARSE_MODE = get_env_str("PARSE_MODE", default="html")

DATABASE = get_env_bool("DATABASE", default=True)

DATABASE_URL = get_env_str("DATABASE_URL", required=True)

REDIS_URL = get_env_str("REDIS_URL", default="redis://redis:6379/0", required=True)

ENABLE_APSCHEDULER = get_env_bool("ENABLE_APSCHEDULER", default=True)

def load_json_list(env_key: str, default: str = "[]") -> list:
    """
    Загружает JSON список из переменной окружения.
    
    Args:
        env_key: Ключ переменной окружения
        default: Значение по умолчанию (JSON строка)
        
    Returns:
        Список из JSON
    """
    env_value = get_env_str(env_key, default=default)
    if env_value is None:
        return []
    try:
        return json.loads(env_value)
    except json.JSONDecodeError as e:
        logger.error(f"Error parsing JSON for {env_key}: {e}")
        return []


ADMINS = load_json_list("ADMINS")
HANDLERS = load_json_list("HANDLERS")
KEYBOARDS = load_json_list("KEYBOARDS")
LANGUAGES = load_json_list("LANGUAGES")


# make dirs
for path in [FILES_PATH, LOGS_PATH]:
    if not isinstance(path, Path):
        path = Path(path)
    if not path.exists():
        try:
            path.mkdir(parents=True)
            logger.debug(f"Директория {path} успешно создана")
        except OSError as e:
            logger.error(f"Ошибка создания директории {path}: {e}")
