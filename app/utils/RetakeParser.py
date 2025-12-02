"""
Парсер расписания пересдач из Google Sheets.

Модуль загружает, парсит и предоставляет доступ к расписанию пересдач.
"""
import datetime
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
from config import FILES_PATH, RETAKES_URL, TIMEZONE
from loguru import logger
from lxml import etree
from lxml.etree import ParserError


@dataclass
class Retake:
    """Класс для представления пересдачи."""
    date: datetime.datetime
    subject: str
    teacher: str | None
    group: str | None
    course: int | None
    direction: str | None
    audience: str | None
    commission: list[str] | None
    time: str | None
    retake_type: str  # "current_session" или "commission"
    
    def is_future(self) -> bool:
        """Проверяет, является ли пересдача будущей."""
        now = datetime.datetime.now(TIMEZONE)
        return self.date > now


class RetakeParser:
    """
    Класс для парсинга расписания пересдач.
    """
    
    def __init__(self):
        self._current_session_retakes: list[Retake] = []
        self._commission_bachelor_retakes: list[Retake] = []
        self._commission_master_retakes: list[Retake] = []
        self._retake_tables_html: dict[str, str] = {}  # Тип таблицы -> HTML содержимое
        
    async def update_retakes(self) -> None:
        """
        Обновляет данные о пересдачах.
        """
        logger.info("Начато обновление расписания пересдач")
        try:
            self._download_retake_tables()
            self._parse_all_tables()
            logger.info("Расписание пересдач успешно обновлено")
        except Exception as e:
            logger.error(f"Ошибка обновления расписания пересдач: {e}")
            raise
    
    def _download_retake_tables(self) -> None:
        """
        Скачивает HTML таблицы пересдач с Google Sheets.
        """
        try:
            parser = etree.HTMLParser()
            response = requests.get(RETAKES_URL, timeout=10)
            response.raise_for_status()
            dom = etree.HTML(response.content, parser)
            
            # Ищем все ссылки на Google Sheets в блоке post-tags
            post_tags = dom.xpath('//div[@class="post-tags"]')
            if not post_tags:
                raise ValueError("Не найден блок post-tags на странице")
            
            # Ищем все ссылки в post-tags
            links = post_tags[0].xpath('.//a/@href')
            google_sheets_links = []
            
            for link in links:
                # Проверяем, что это ссылка на Google Sheets (может быть pubhtml или обычная ссылка)
                if 'docs.google.com' in link and 'spreadsheets' in link:
                    # Если это обычная ссылка, конвертируем в pubhtml
                    if '/d/' in link and 'pubhtml' not in link:
                        # Извлекаем ID таблицы
                        id_match = re.search(r'/d/([a-zA-Z0-9-_]+)', link)
                        if id_match:
                            table_id = id_match.group(1)
                            # Создаем pubhtml ссылку
                            link = f"https://docs.google.com/spreadsheets/d/e/{table_id}/pubhtml"
                    google_sheets_links.append(link)
            
            # Если не нашли в post-tags, ищем по всей странице
            if not google_sheets_links:
                all_links = dom.xpath('//a/@href')
                for link in all_links:
                    if 'docs.google.com' in link and 'spreadsheets' in link:
                        if '/d/' in link and 'pubhtml' not in link:
                            id_match = re.search(r'/d/([a-zA-Z0-9-_]+)', link)
                            if id_match:
                                table_id = id_match.group(1)
                                link = f"https://docs.google.com/spreadsheets/d/e/{table_id}/pubhtml"
                        google_sheets_links.append(link)
            
            if not google_sheets_links:
                raise ValueError("Не найдены ссылки на Google Sheets")
            
            logger.debug(f"Найдено {len(google_sheets_links)} ссылок на таблицы пересдач")
            
            # Скачиваем каждую таблицу
            for i, link in enumerate(google_sheets_links):
                try:
                    # Определяем тип таблицы по тексту рядом со ссылкой
                    table_type = None
                    
                    # Пытаемся найти элемент ссылки
                    try:
                        link_elements = post_tags[0].xpath(f'.//a[@href="{link}"]')
                        if not link_elements:
                            # Пробуем найти по частичному совпадению
                            link_elements = post_tags[0].xpath(f'.//a[contains(@href, "{link.split("/")[-1]}")]')
                        
                        if link_elements:
                            link_element = link_elements[0]
                            link_text = etree.tostring(link_element, method='text', encoding='unicode').lower()
                            parent_text = ""
                            if link_element.getparent() is not None:
                                parent_text = etree.tostring(link_element.getparent(), method='text', encoding='unicode').lower()
                            
                            # Определяем тип таблицы
                            if 'магистр' in link_text or 'магистр' in parent_text:
                                table_type = "commission_masters"
                            elif 'бакалавр' in link_text or 'специалист' in link_text or 'бакалавр' in parent_text or 'специалист' in parent_text:
                                table_type = "commission_bachelors"
                            elif 'осенн' in link_text or 'весенн' in link_text or 'сесси' in link_text:
                                table_type = "current_session"
                    except Exception:
                        pass
                    
                    # Если не определили тип, определяем по URL или порядку
                    if not table_type:
                        # Проверяем URL на наличие gid (это пересдачи с комиссией)
                        if 'gid=' in link:
                            # Проверяем, есть ли упоминание магистров в URL или тексте страницы
                            page_text_lower = response.text.lower()
                            if 'магистр' in page_text_lower and link in response.text:
                                table_type = "commission_masters"
                            else:
                                table_type = "commission_bachelors"
                        else:
                            # По умолчанию считаем текущей сессией
                            table_type = "current_session"
                    
                    # Если тип уже существует, добавляем суффикс
                    original_type = table_type
                    counter = 1
                    while table_type in self._retake_tables_html:
                        table_type = f"{original_type}_{counter}"
                        counter += 1
                    
                    # Конвертируем pubhtml ссылку в CSV экспорт
                    csv_link = link
                    if '/pubhtml' in link:
                        # Извлекаем ID таблицы и gid из pubhtml ссылки
                        # Формат: https://docs.google.com/spreadsheets/d/e/{ID}/pubhtml?gid={GID}
                        id_match = re.search(r'/d/e/([a-zA-Z0-9-_]+)', link)
                        gid_match = re.search(r'[?&]gid=([0-9]+)', link)
                        
                        if id_match:
                            table_id = id_match.group(1)
                            gid = gid_match.group(1) if gid_match else '0'
                            
                            # Для опубликованных таблиц (pubhtml) используем формат /pub?output=csv
                            # Это правильный формат для экспорта опубликованных Google Sheets
                            csv_formats = [
                                # Правильный формат для опубликованных таблиц с gid
                                f"https://docs.google.com/spreadsheets/d/e/{table_id}/pub?output=csv&gid={gid}",
                                # Формат без gid (первый лист)
                                f"https://docs.google.com/spreadsheets/d/e/{table_id}/pub?output=csv",
                                # Альтернативный формат с single=true
                                f"https://docs.google.com/spreadsheets/d/e/{table_id}/pub?single=true&output=csv&gid={gid}",
                            ]
                            
                            csv_link = None
                            csv_data = None
                            
                            for fmt in csv_formats:
                                try:
                                    test_response = requests.get(fmt, timeout=10, allow_redirects=True)
                                    if test_response.status_code == 200:
                                        # Явно устанавливаем кодировку UTF-8
                                        test_response.encoding = 'utf-8'
                                        content = test_response.text
                                        # Проверяем, что получили CSV данные (содержит запятые или табуляции)
                                        if content and (',' in content or '\t' in content) and len(content) > 10:
                                            csv_link = fmt
                                            csv_data = content
                                            logger.debug(f"Найден рабочий формат CSV: {fmt}")
                                            break
                                except Exception as test_e:
                                    logger.debug(f"Формат {fmt} не работает: {test_e}")
                                    continue
                            
                            if csv_data:
                                # Убеждаемся, что это строка с правильной кодировкой
                                if isinstance(csv_data, bytes):
                                    try:
                                        csv_data = csv_data.decode('utf-8')
                                    except UnicodeDecodeError:
                                        try:
                                            csv_data = csv_data.decode('utf-8-sig')
                                        except UnicodeDecodeError:
                                            csv_data = csv_data.decode('cp1251', errors='ignore')
                                # Проверяем, что текст содержит кириллицу (если нет - возможно проблема с кодировкой)
                                if not any(ord(c) > 127 for c in csv_data[:1000]):
                                    logger.warning(f"Возможная проблема с кодировкой CSV для {table_type}")
                                self._retake_tables_html[table_type] = csv_data
                                logger.debug(f"Скачана таблица типа {table_type} (CSV, размер: {len(csv_data)} байт)")
                                continue
                            else:
                                logger.warning(f"Не удалось получить CSV для {table_id}, все форматы не работают")
                                raise ValueError(f"Не удалось экспортировать таблицу {table_id} в CSV")
                    
                    # Если это не pubhtml ссылка, обрабатываем как обычную ссылку
                    if '/pubhtml' not in link:
                        # Для обычных ссылок пробуем экспорт
                        csv_link = link.replace('/edit#gid=', '/export?format=csv&gid=').replace('/edit', '/export?format=csv')
                        csv_response = requests.get(csv_link, timeout=30, allow_redirects=True)
                        csv_response.raise_for_status()
                        self._retake_tables_html[table_type] = csv_response.text
                        logger.debug(f"Скачана таблица типа {table_type} (CSV, размер: {len(csv_response.text)} байт)")
                    
                except Exception as e:
                    logger.warning(f"Ошибка скачивания таблицы {link}: {e}")
                    import traceback
                    logger.debug(traceback.format_exc())
                    continue
            
            if not self._retake_tables_html:
                raise ValueError("Не удалось скачать ни одной таблицы пересдач")
                
        except (requests.RequestException, ParserError, ValueError) as e:
            logger.error(f"Ошибка загрузки расписания пересдач: {e}")
            raise
    
    def _parse_all_tables(self) -> None:
        """
        Парсит все скачанные таблицы.
        """
        self._current_session_retakes.clear()
        self._commission_bachelor_retakes.clear()
        self._commission_master_retakes.clear()
        
        if "current_session" in self._retake_tables_html:
            self._parse_current_session(self._retake_tables_html["current_session"])
        
        if "commission_bachelors" in self._retake_tables_html:
            self._parse_commission(self._retake_tables_html["commission_bachelors"], "bachelor")
        
        if "commission_masters" in self._retake_tables_html:
            self._parse_commission(self._retake_tables_html["commission_masters"], "master")
    
    def _parse_current_session(self, csv_data: str) -> None:
        """
        Парсит таблицу текущей сессии из CSV.
        
        Структура: Курс, Группа, Направление, затем столбцы с датами.
        """
        try:
            import csv
            from io import StringIO
            
            # Определяем разделитель (CSV использует запятую, TSV - табуляцию)
            delimiter = ',' if csv_data.count(',') > csv_data.count('\t') else '\t'
            csv_reader = csv.reader(StringIO(csv_data), delimiter=delimiter)
            rows = list(csv_reader)
            
            if len(rows) < 2:
                logger.warning("CSV таблица текущей сессии слишком короткая")
                return
            
            # Логируем первые несколько строк для отладки
            logger.debug(f"Первые 3 строки CSV текущей сессии:")
            for i, row in enumerate(rows[:3]):
                logger.debug(f"  Строка {i}: {row[:5]}...")  # Первые 5 ячеек
            
            # Парсим заголовки - ищем строку с датами
            # Обычно это вторая строка (индекс 1), но может быть и первая
            date_headers = []
            header_row_idx = None
            
            # Ищем строку с заголовками (содержит "Курс", "Группа", "Направление" или даты)
            for idx, row in enumerate(rows[:10]):  # Проверяем первые 10 строк
                if len(row) >= 3:
                    row_text = ' '.join([cell.lower() for cell in row[:3] if cell])
                    # Проверяем, содержит ли строка заголовки
                    if 'курс' in row_text or 'группа' in row_text or 'направление' in row_text:
                        header_row_idx = idx
                        logger.debug(f"Найдена строка заголовков на индексе {idx}: {row[:3]}")
                        break
                    # Или проверяем, есть ли даты в строке (начиная с 4-й колонки)
                    for cell in row[3:]:
                        if cell and isinstance(cell, str):
                            # Проверяем различные форматы дат
                            if re.search(r'\d{1,2}\s+(октября|ноября|декабря|января|февраля|марта|апреля|мая|июня|июля|августа|сентября)', cell, re.IGNORECASE):
                                header_row_idx = idx
                                logger.debug(f"Найдена строка с датами на индексе {idx}")
                                break
                            # Также проверяем формат DD.MM.YYYY
                            if re.search(r'\d{1,2}\.\d{1,2}\.\d{4}', cell):
                                header_row_idx = idx
                                logger.debug(f"Найдена строка с датами (DD.MM.YYYY) на индексе {idx}")
                                break
                    if header_row_idx is not None:
                        break
            
            if header_row_idx is None:
                # Если не нашли, используем вторую строку по умолчанию
                header_row_idx = 1 if len(rows) > 1 else 0
                logger.warning(f"Не найдена строка заголовков, используем индекс {header_row_idx}")
            
            header_row = rows[header_row_idx] if header_row_idx < len(rows) else []
            logger.debug(f"Используем строку {header_row_idx} как заголовок, колонок: {len(header_row)}")
            
            # Пропускаем первые 3 столбца (Курс, Группа, Направление) и ищем даты
            for i, cell_text in enumerate(header_row[3:], start=3):
                if not cell_text:
                    continue
                
                cell_text = str(cell_text).strip()
                if not cell_text:
                    continue
                
                # Убираем переносы строк и лишние пробелы, нормализуем пробелы
                cell_text = re.sub(r'\s+', ' ', cell_text)
                cell_text = cell_text.replace('\n', ' ').replace('\r', ' ')
                
                # Пытаемся извлечь дату из текста (различные форматы)
                # Формат 1: "3 сентября 2025 г. среда" или "3 сентября 2025" или "3 сентября 2025 г."
                # Регулярка должна учитывать возможное "г." после года и день недели после
                # Используем более гибкую регулярку, которая ищет дату в начале строки
                date_match = re.search(r'^(\d{1,2})\s+(октября|ноября|декабря|января|февраля|марта|апреля|мая|июня|июля|августа|сентября)\s+(\d{4})(?:\s*г\.?)?', cell_text, re.IGNORECASE)
                if not date_match:
                    # Пробуем без якоря в начале, если дата не в начале
                    date_match = re.search(r'(\d{1,2})\s+(октября|ноября|декабря|января|февраля|марта|апреля|мая|июня|июля|августа|сентября)\s+(\d{4})(?:\s*г\.?)?', cell_text, re.IGNORECASE)
                if date_match:
                    day = int(date_match.group(1))
                    month_name = date_match.group(2).lower()
                    year = int(date_match.group(3))
                    month_map = {
                        'января': 1, 'февраля': 2, 'марта': 3, 'апреля': 4,
                        'мая': 5, 'июня': 6, 'июля': 7, 'августа': 8,
                        'сентября': 9, 'октября': 10, 'ноября': 11, 'декабря': 12
                    }
                    month = month_map.get(month_name)
                    if month is None:
                        logger.debug(f"Пропущена ячейка с неизвестным месяцем: {cell_text}")
                        continue
                    try:
                        retake_date = datetime.datetime(year, month, day, tzinfo=TIMEZONE)
                        date_headers.append((i, retake_date))
                        logger.debug(f"Найдена дата в колонке {i}: {retake_date.strftime('%d.%m.%Y')} из '{cell_text[:50]}'")
                    except ValueError as ve:
                        logger.warning(f"Ошибка создания даты из '{cell_text}': {ve}")
                        continue
                else:
                    # Формат 2: "DD.MM.YYYY"
                    date_match = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', cell_text)
                    if date_match:
                        day = int(date_match.group(1))
                        month = int(date_match.group(2))
                        year = int(date_match.group(3))
                        if month < 1 or month > 12:
                            logger.debug(f"Пропущена ячейка с некорректным месяцем: {cell_text}")
                            continue
                        try:
                            retake_date = datetime.datetime(year, month, day, tzinfo=TIMEZONE)
                            date_headers.append((i, retake_date))
                            logger.debug(f"Найдена дата в колонке {i}: {retake_date.strftime('%d.%m.%Y')} из '{cell_text[:50]}'")
                        except ValueError as ve:
                            logger.warning(f"Ошибка создания даты из '{cell_text}': {ve}")
                            continue
                    else:
                        logger.debug(f"Не удалось распарсить дату из ячейки {i}: '{cell_text[:50]}'")
            
            logger.debug(f"Найдено {len(date_headers)} колонок с датами")
            
            # Парсим данные (начиная со строки после заголовков)
            data_start_idx = header_row_idx + 1
            logger.debug(f"Начинаем парсинг данных со строки {data_start_idx}, всего строк: {len(rows)}")
            
            parsed_count = 0
            for row_idx, row in enumerate(rows[data_start_idx:], start=data_start_idx):
                if len(row) < 4:
                    continue
                
                course_text = str(row[0]).strip() if len(row) > 0 and row[0] else ""
                group_text = str(row[1]).strip() if len(row) > 1 and row[1] else ""
                direction_text = str(row[2]).strip() if len(row) > 2 and row[2] else ""
                
                if not course_text or not group_text:
                    continue
                
                try:
                    course = int(course_text)
                except ValueError:
                    # Пропускаем строки, где курс не число
                    continue
                
                # Парсим пересдачи для каждой даты
                for col_idx, retake_date in date_headers:
                    if col_idx < len(row):
                        cell_text = str(row[col_idx]).strip() if row[col_idx] else ""
                        if cell_text and cell_text.lower() not in ['', '-', '—', 'нет', 'н/д']:
                            # Парсим информацию о пересдаче
                            retake_info = self._parse_retake_info(cell_text)
                            if retake_info:
                                retake = Retake(
                                    date=retake_date,
                                    subject=retake_info.get('subject', ''),
                                    teacher=retake_info.get('teacher'),
                                    group=group_text,
                                    course=course,
                                    direction=direction_text,
                                    audience=retake_info.get('audience'),
                                    commission=None,
                                    time=retake_info.get('time'),
                                    retake_type="current_session"
                                )
                                self._current_session_retakes.append(retake)
                                parsed_count += 1
                                if parsed_count <= 5:  # Логируем первые 5 для отладки
                                    logger.debug(f"Распарсена пересдача: {group_text}, {retake_date.strftime('%d.%m.%Y')}, {retake_info.get('subject', '')}")
            
            logger.debug(f"Всего обработано строк данных: {row_idx - data_start_idx + 1 if 'row_idx' in locals() else 0}")
            
            logger.debug(f"Распарсено {len(self._current_session_retakes)} пересдач текущей сессии")
            
        except Exception as e:
            logger.error(f"Ошибка парсинга таблицы текущей сессии: {e}")
            import traceback
            logger.error(traceback.format_exc())
    
    def _parse_commission(self, csv_data: str, student_type: str) -> None:
        """
        Парсит таблицу пересдач с комиссией из CSV.
        
        Структура: Курс, Дисциплина, Состав комиссии, Дата/время/место.
        """
        try:
            import csv
            from io import StringIO
            
            # Определяем разделитель (CSV использует запятую, TSV - табуляцию)
            delimiter = ',' if csv_data.count(',') > csv_data.count('\t') else '\t'
            csv_reader = csv.reader(StringIO(csv_data), delimiter=delimiter)
            rows = list(csv_reader)
            
            if len(rows) < 4:
                logger.warning(f"CSV таблица пересдач с комиссией ({student_type}) слишком короткая")
                return
            
            # Ищем строку с заголовками
            header_row_idx = None
            for i, row in enumerate(rows[:10]):  # Проверяем первые 10 строк
                if len(row) >= 4:
                    row_text = ' '.join([cell.lower() for cell in row])
                    # Ищем строку с заголовками (может быть "Курс", "Дисциплина", "Состав комиссии" и т.д.)
                    if ('курс' in row_text and 'дисциплина' in row_text) or \
                       ('курс' in row_text and 'комисси' in row_text) or \
                       (row[0].lower().strip() == 'курс' and row[1].lower().strip() == 'дисциплина'):
                        header_row_idx = i
                        break
            
            if header_row_idx is None:
                # Если не нашли, пробуем использовать первую строку с данными
                logger.warning(f"Не найдена строка заголовков в таблице пересдач с комиссией ({student_type}), используем первую строку")
                header_row_idx = 0
            
            current_direction = None
            current_course = None
            
            # Парсим данные (начиная со строки после заголовков)
            for row in rows[header_row_idx + 1:]:
                if len(row) < 4:
                    continue
                
                # Проверяем, является ли строка заголовком направления
                first_cell_text = row[0].strip() if len(row) > 0 else ""
                if 'направление' in first_cell_text.lower() or 'специальность' in first_cell_text.lower():
                    # Это заголовок направления
                    direction_text = ' '.join([cell.strip() for cell in row if cell.strip()])
                    current_direction = direction_text
                    continue
                
                # Проверяем, является ли строка заголовком кафедры
                if 'кафедра' in first_cell_text.lower():
                    current_direction = None
                    continue
                
                # Парсим данные пересдачи
                course_text = row[0].strip() if len(row) > 0 else ""
                subject_text = row[1].strip() if len(row) > 1 else ""
                commission_text = row[2].strip() if len(row) > 2 else ""
                date_time_place_text = row[3].strip() if len(row) > 3 else ""
                
                if not course_text or not subject_text or not date_time_place_text:
                    continue
                
                try:
                    course = int(course_text)
                    current_course = course
                except ValueError:
                    # Если не число, используем предыдущий курс
                    if current_course is None:
                        continue
                    course = current_course
                
                # Парсим дату, время и место
                date_info = self._parse_date_time_place(date_time_place_text)
                if not date_info:
                    continue
                
                # Парсим комиссию
                commission = [c.strip() for c in commission_text.split(',')] if commission_text else None
                
                retake = Retake(
                    date=date_info['date'],
                    subject=subject_text,
                    teacher=None,  # В пересдачах с комиссией нет отдельного преподавателя
                    group=None,  # Группа не указана в таблице с комиссией
                    course=course,
                    direction=current_direction,
                    audience=date_info.get('audience'),
                    commission=commission,
                    time=date_info.get('time'),
                    retake_type="commission"
                )
                
                if student_type == "bachelor":
                    self._commission_bachelor_retakes.append(retake)
                else:
                    self._commission_master_retakes.append(retake)
            
            logger.debug(f"Распарсено {len(self._commission_bachelor_retakes if student_type == 'bachelor' else self._commission_master_retakes)} пересдач с комиссией ({student_type})")
            
        except Exception as e:
            logger.error(f"Ошибка парсинга таблицы пересдач с комиссией ({student_type}): {e}")
            import traceback
            logger.error(traceback.format_exc())
    
    def _parse_retake_info(self, text: str) -> dict[str, Any] | None:
        """
        Парсит информацию о пересдаче из текста ячейки.
        
        Формат: "Предмет, преподаватель, время, аудитория"
        """
        if not text:
            return None
        
        result = {}
        
        # Парсим время (формат: HH:MM или HH-MM)
        time_match = re.search(r'(\d{1,2}[:-]\d{2})', text)
        if time_match:
            result['time'] = time_match.group(1).replace('-', ':')
        
        # Парсим аудиторию (обычно в конце, после запятой или пробела)
        audience_match = re.search(r'ауд\.?\s*([А-Яа-я0-9]+)', text, re.IGNORECASE)
        if not audience_match:
            audience_match = re.search(r'(\d+[А-Яа-я]?)', text)
        if audience_match:
            result['audience'] = audience_match.group(1)
        
        # Парсим преподавателя (формат: "преп. Фамилия И.О." или "ст.преп. Фамилия И.О.")
        teacher_match = re.search(r'(преп\.|ст\.преп\.|доц\.|асс\.|проф\.)\s*([А-Яа-я]+\s+[А-Я]\.[А-Я]\.)', text)
        if teacher_match:
            result['teacher'] = teacher_match.group(0)
        
        # Предмет - всё остальное до запятой или до преподавателя
        subject_text = text
        if result.get('teacher'):
            subject_text = subject_text.split(result['teacher'])[0].strip()
        if result.get('time'):
            subject_text = subject_text.replace(result['time'], '').strip()
        if result.get('audience'):
            subject_text = subject_text.replace(f"ауд. {result['audience']}", '').replace(f"ауд.{result['audience']}", '').strip()
        
        # Убираем лишние запятые и пробелы
        subject_text = re.sub(r',+', ',', subject_text).strip(', ')
        result['subject'] = subject_text if subject_text else "Пересдача"
        
        return result
    
    def _parse_date_time_place(self, text: str) -> dict[str, Any] | None:
        """
        Парсит дату, время и место из текста.
        
        Форматы:
        - "27 октября, Понедельник, 15:10, ауд. 387"
        - "24.10.2025 18:00 ауд. 479"
        - "пятница 24.10 15:10, ауд. 303п"
        """
        if not text:
            return None
        
        result = {}
        
        # Парсим дату (различные форматы)
        date = None
        
        # Формат 1: "DD.MM.YYYY"
        date_match = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{4})', text)
        if date_match:
            day = int(date_match.group(1))
            month = int(date_match.group(2))
            year = int(date_match.group(3))
            if month < 1 or month > 12:
                logger.warning(f"Некорректный месяц: {month} в тексте '{text}'")
                return None
            try:
                date = datetime.datetime(year, month, day, tzinfo=TIMEZONE)
            except ValueError as ve:
                logger.warning(f"Ошибка создания даты {day}.{month}.{year}: {ve}")
                return None
        else:
            # Формат 2: "DD месяц YYYY" или "DD месяц, день недели, время, ауд. XXX"
            # Пример: "21 октября, вторник, 17.00, ауд. 505п" или "21 октября 2025"
            date_match = re.search(r'(\d{1,2})\s+(октября|ноября|декабря|января|февраля|марта|апреля|мая|июня|июля|августа|сентября)(?:\s+(\d{4}))?', text, re.IGNORECASE)
            if date_match:
                day = int(date_match.group(1))
                month_name = date_match.group(2).lower()
                year_str = date_match.group(3)
                if year_str:
                    year = int(year_str)
                else:
                    # Если год не указан, используем текущий год
                    year = datetime.datetime.now(TIMEZONE).year
                
                month_map = {
                    'января': 1, 'февраля': 2, 'марта': 3, 'апреля': 4,
                    'мая': 5, 'июня': 6, 'июля': 7, 'августа': 8,
                    'сентября': 9, 'октября': 10, 'ноября': 11, 'декабря': 12
                }
                month = month_map.get(month_name)
                if month is None:
                    logger.warning(f"Неизвестный месяц: {month_name} в тексте '{text}'")
                    return None
                try:
                    date = datetime.datetime(year, month, day, tzinfo=TIMEZONE)
                except ValueError as ve:
                    logger.warning(f"Ошибка создания даты {day}.{month}.{year} из '{text}': {ve}")
                    return None
            else:
                # Формат 3: "DD.MM" или "DD.MM.YY" или "DD.MM.YYYY" (предполагаем текущий год если год не указан)
                date_match = re.search(r'(\d{1,2})\.(\d{1,2})(?:\.(\d{2,4}))?', text)
                if date_match:
                    day = int(date_match.group(1))
                    month = int(date_match.group(2))
                    if date_match.group(3):
                        year_str = date_match.group(3)
                        if len(year_str) == 2:
                            year = 2000 + int(year_str)
                        else:
                            year = int(year_str)
                    else:
                        year = datetime.datetime.now(TIMEZONE).year
                    
                    if month < 1 or month > 12:
                        logger.warning(f"Некорректный месяц: {month} в тексте '{text}'")
                        return None
                    try:
                        date = datetime.datetime(year, month, day, tzinfo=TIMEZONE)
                    except ValueError as ve:
                        logger.warning(f"Ошибка создания даты {day}.{month}.{year} из '{text}': {ve}")
                        return None
        
        if not date:
            return None
        
        result['date'] = date
        
        # Парсим время
        time_match = re.search(r'(\d{1,2}[:-]\d{2})', text)
        if time_match:
            result['time'] = time_match.group(1).replace('-', ':')
            # Если время найдено, обновляем дату с временем
            time_parts = result['time'].split(':')
            if len(time_parts) == 2:
                try:
                    hour = int(time_parts[0])
                    minute = int(time_parts[1])
                    result['date'] = date.replace(hour=hour, minute=minute)
                except ValueError:
                    pass
        
        # Парсим аудиторию
        audience_match = re.search(r'ауд\.?\s*([А-Яа-я0-9]+)', text, re.IGNORECASE)
        if not audience_match:
            audience_match = re.search(r'а\.?\s*([А-Яа-я0-9]+)', text, re.IGNORECASE)
        if audience_match:
            result['audience'] = audience_match.group(1)
        
        return result
    
    def get_retakes_for_group(self, group: str, course: int | None = None, direction: str | None = None) -> list[Retake]:
        """
        Возвращает пересдачи для указанной группы.
        
        Args:
            group: Номер группы
            course: Курс (опционально)
            direction: Направление (опционально)
            
        Returns:
            Список пересдач, отсортированный по дате
        """
        retakes = []
        now = datetime.datetime.now(TIMEZONE)
        
        # Ищем в текущей сессии
        for retake in self._current_session_retakes:
            if retake.group == group and retake.is_future():
                if course is None or retake.course == course:
                    if direction is None or (retake.direction and direction.lower() in retake.direction.lower()):
                        retakes.append(retake)
        
        # Ищем в пересдачах с комиссией (бакалавры)
        for retake in self._commission_bachelor_retakes:
            if retake.is_future():
                if course is None or retake.course == course:
                    if direction is None or (retake.direction and direction.lower() in retake.direction.lower()):
                        retakes.append(retake)
        
        # Сортируем по дате
        retakes.sort(key=lambda x: x.date)
        return retakes
    
    def get_retakes_for_teacher(self, teacher_name: str) -> list[Retake]:
        """
        Возвращает пересдачи для указанного преподавателя.
        
        Args:
            teacher_name: Имя преподавателя (может быть частичным)
            
        Returns:
            Список пересдач, отсортированный по дате
        """
        retakes = []
        teacher_name_lower = teacher_name.lower()
        
        # Ищем в текущей сессии
        for retake in self._current_session_retakes:
            if retake.teacher and teacher_name_lower in retake.teacher.lower():
                if retake.is_future():
                    retakes.append(retake)
        
        # Ищем в пересдачах с комиссией (по составу комиссии)
        for retake in self._commission_bachelor_retakes + self._commission_master_retakes:
            if retake.commission:
                for member in retake.commission:
                    if teacher_name_lower in member.lower():
                        if retake.is_future():
                            retakes.append(retake)
                        break
        
        # Сортируем по дате
        retakes.sort(key=lambda x: x.date)
        return retakes


# Создаем глобальный экземпляр парсера
retakeParser = RetakeParser()

