"""
Модуль для работы с HTTP-запросами и загрузкой файлов.

Этот модуль предоставляет функции для:
- Получения IP-адреса бота
- Асинхронной загрузки файлов через сессию бота
- Синхронной загрузки файлов через requests
"""

from pathlib import Path
from typing import Optional

from loguru import logger


@logger.catch
async def getMyIp() -> Optional[str]:
    """
    Получение IP-адреса бота через внешний сервис.
    
    Returns:
        IP-адрес бота или None в случае ошибки
        
    Raises:
        Exception: Если произошла ошибка при запросе
    """
    from bot import bot

    try:
    session = await bot.get_session()
        async with session.get("https://ipinfo.io/json", timeout=10) as r:
            r.raise_for_status()
        jdata = await r.json()
            ip = jdata.get("ip")
            logger.opt(colors=True).debug(f"Получен IP: {ip}")
            return ip
    except Exception as e:
        logger.error(f"Не удалось получить IP-адрес: {e}")
        raise


@logger.catch
async def downloadFileBot(url: str, filename: str, chunkSize: int = 65536, timeout: int = 30) -> None:
    """
    Асинхронная загрузка файла через сессию бота.
    
    Args:
        url: URL файла для загрузки
        filename: Путь для сохранения файла
        chunkSize: Размер чанка для чтения (по умолчанию 65536)
        timeout: Таймаут запроса в секундах (по умолчанию 30)
        
    Raises:
        Exception: Если произошла ошибка при загрузке
    """
    from bot import bot

    logger.opt(colors=True).debug(f"Начата загрузка файла <y>({filename})</y>")
    
    try:
        # Создаем директорию, если её нет
        file_path = Path(filename)
        file_path.parent.mkdir(parents=True, exist_ok=True)

    session = await bot.get_session()
        async with session.get(url, raise_for_status=True, timeout=timeout) as response:
            with open(filename, "wb") as file:
        while True:
            chunk = await response.content.read(chunkSize)
            if not chunk:
                break
            file.write(chunk)
            file.flush()
        logger.opt(colors=True).debug(f"<g>Файл загружен <y>({filename})</y></g>")
    except Exception as e:
        logger.error(f"Ошибка загрузки файла из {url} в {filename}: {e}")
        # Удаляем частично загруженный файл
        if Path(filename).exists():
            try:
                Path(filename).unlink()
            except Exception:
                pass
        raise


@logger.catch
def downloadFile(url: str, filename: str, chunkSize: int = 65536, timeout: int = 30) -> None:
    """
    Синхронная загрузка файла через requests.
    
    Args:
        url: URL файла для загрузки
        filename: Путь для сохранения файла
        chunkSize: Размер чанка для чтения (по умолчанию 65536)
        timeout: Таймаут запроса в секундах (по умолчанию 30)
        
    Raises:
        requests.Timeout: Если превышен таймаут
        requests.RequestException: Если произошла ошибка при запросе
        OSError: Если не удалось записать файл
    """
    import requests

    logger.opt(colors=True).debug(f"Начата загрузка файла <y>({filename})</y>")
    
    try:
        # Создаем директорию, если её нет
        file_path = Path(filename)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        
        with requests.get(url, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        with open(filename, "wb") as file:
            for chunk in response.iter_content(chunk_size=chunkSize):
                if chunk:
                    file.write(chunk)
        logger.opt(colors=True).debug(f"<g>Файл загружен <y>({filename})</y></g>")
    except requests.Timeout as e:
        logger.error(f"Таймаут при загрузке файла из {url}: {e}")
        # Удаляем частично загруженный файл
        if Path(filename).exists():
            try:
                Path(filename).unlink()
            except Exception:
                pass
        raise
    except requests.RequestException as e:
        logger.error(f"Ошибка загрузки файла из {url}: {e}")
        # Удаляем частично загруженный файл
        if Path(filename).exists():
            try:
                Path(filename).unlink()
            except Exception:
                pass
        raise
    except OSError as e:
        logger.error(f"Ошибка записи файла {filename}: {e}")
        # Удаляем частично загруженный файл
        if Path(filename).exists():
            try:
                Path(filename).unlink()
            except Exception:
                pass
        raise
