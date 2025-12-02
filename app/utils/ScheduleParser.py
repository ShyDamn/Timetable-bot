import copy
import datetime
import re
from collections import OrderedDict
from typing import Any

import openpyxl
import requests
from config import CS_URL, TIMETABLE_PATH, TIMEZONE
from loguru import logger
from lxml import etree
from lxml.etree import ParserError

"""
Парсер расписания из Google Sheets.

Модуль загружает, парсит и предоставляет доступ к расписанию занятий.
"""


class Subject:
    """
    Class to handle information about subject
    """

    def __init__(
        self,
        name: str,
        rank: str = None,
        teacher: str = None,
        audience: str = None,
        window: bool = False,
        time: str = None,
    ) -> None:
        self._name: str = name
        self._rank: str | None = rank
        self._teacher: str | None = teacher
        self._audience: str | None = audience
        self._window: bool = window
        self._time: str | None = time

    @property
    def is_window(self) -> bool:
        return self._window

    @property
    def audience(self) -> str | None:
        return self._audience

    @audience.setter
    def audience(self, audience) -> None:
        self._audience = audience

    @property
    def time(self) -> str | None:
        return self._time

    @time.setter
    def time(self, time) -> None:
        self._time = time

    def to_text(self, format_string: str = "name rank teacher audience") -> str:
        return (
            format_string.replace("name", self._name or "")
            .replace("rank", self._rank or "")
            .replace("teacher", self._teacher or "")
            .replace("audience", self._audience or "")
        )

    def to_dict(self) -> dict:
        return {
            "name": self._name,
            "rank": self._rank,
            "teacher": self._teacher,
            "audience": self._audience,
            "window": self._window,
            "time": self._time,
        }


class ScheduleParser:
    """
    Class to parse the timetable spreadsheet and convert it into a dictionary of objects.
    """

    _time: set[str] = set()
    _table: list[list[str]] = None
    _tableObj: OrderedDict[Any] = None
    _freeAudiences: OrderedDict[Any] = None
    _audiences: set[str] = set()
    _temp_audiences: list[str] = list()
    _previous_tableObj: OrderedDict[Any] = None  # Для отслеживания изменений
    _week_cache: dict[str, str] = {}  # Кэш для расписания на неделю
    _teachers_schedule: OrderedDict[str, OrderedDict[str, Any]] = None  # Расписание для преподавателей

    def __init__(self):
        self._toObject(self._parse(self._downloadTable()))
        self._makeFreeAudiences()
        self._build_teachers_schedule()  # Создаем расписание для преподавателей
        self._previous_tableObj = copy.deepcopy(self._tableObj)
        self._week_cache.clear()  # Очищаем кэш при обновлении расписания

    async def updateTable(self) -> None:
        """
        Update the timetable by downloading and parsing the latest data.
        Отслеживает изменения и отправляет уведомления пользователям.
        """
        logger.info("Начато обновление расписания")
        
        # Сохраняем старое расписание для сравнения
        old_tableObj = copy.deepcopy(self._tableObj) if self._tableObj else None
        
        self._time: set[str] = set()
        self._table: list[list[str]] = None
        self._tableObj: OrderedDict[Any] = None
        self._freeAudiences: OrderedDict[Any] = None
        self._audiences: set[str] = set()
        self._temp_audiences: list[str] = list()
        self._week_cache.clear()  # Очищаем кэш перед обновлением
        self._toObject(self._parse(self._downloadTable()))
        self._makeFreeAudiences()
        self._build_teachers_schedule()  # Обновляем расписание для преподавателей
        
        # Сравниваем старое и новое расписание и отправляем уведомления
        if old_tableObj is not None:
            await self._notify_schedule_changes(old_tableObj, self._tableObj)
        
        self._previous_tableObj = copy.deepcopy(self._tableObj)
        logger.info("Расписание успешно обновлено")

    async def get_time(self) -> set[str]:
        return self._time
    
    # Properties для доступа к данным
    @property
    def time(self) -> set[str]:
        """Возвращает множество всех временных интервалов."""
        return self._time
    
    @property
    def table(self) -> list[list[str]]:
        """Возвращает сырую таблицу расписания."""
        return self._table
    
    @property
    def tableObj(self) -> OrderedDict[Any]:
        """Возвращает объект расписания."""
        return self._tableObj
    
    @property
    def freeAudiences(self) -> OrderedDict[Any]:
        """Возвращает словарь свободных аудиторий."""
        if self._freeAudiences is None or len(self._freeAudiences) == 0:
            self._makeFreeAudiences()
        return self._freeAudiences
    
    @property
    def audiences(self) -> set[str]:
        """Возвращает множество всех аудиторий."""
        return self._audiences

    @staticmethod
    def time_in_range(timerange: str, x: datetime.time) -> bool:
        """Return true if x is in the timerange"""
        if " - " not in timerange:
            logger.warning(f"Неверный формат времени: {timerange}, ожидается 'HH:MM - HH:MM'")
            return False
        
        try:
            start, end = timerange.split(" - ")
            start = list(map(int, start.split(":")))
            start = datetime.time(hour=start[0], minute=start[1], tzinfo=TIMEZONE)
            end = list(map(int, end.split(":")))
            end = datetime.time(hour=end[0], minute=end[1], tzinfo=TIMEZONE)
            if start <= end:
                return start <= x <= end
            return start <= x or x <= end
        except (ValueError, IndexError) as e:
            logger.warning(f"Ошибка парсинга времени '{timerange}': {e}")
            return False

    @staticmethod
    def time_from_times(timerange: str, times: set[str]) -> set[str]:
        answer = []
        # Парсим timerange
        if " - " not in timerange:
            logger.warning(f"Неверный формат времени: {timerange}, ожидается 'HH:MM - HH:MM'")
            return answer
        
        start, end = timerange.split(" - ")
        start = list(map(int, start.split(":")))
        start = datetime.time(hour=start[0], minute=start[1], tzinfo=TIMEZONE)
        end = list(map(int, end.split(":")))
        end = datetime.time(hour=end[0], minute=end[1], tzinfo=TIMEZONE)
        
        for time in times:
            # Проверяем формат времени
            if " - " not in time:
                logger.debug(f"Пропуск неверного формата времени: {time}, ожидается 'HH:MM - HH:MM'")
                continue
            
            try:
                time_start, time_end = time.split(" - ")
                time_start = list(map(int, time_start.split(":")))
                time_start = datetime.time(hour=time_start[0], minute=time_start[1], tzinfo=TIMEZONE)
                time_end = list(map(int, time_end.split(":")))
                time_end = datetime.time(hour=time_end[0], minute=time_end[1], tzinfo=TIMEZONE)
                if start <= time_start <= end and start <= time_end <= end:
                    answer.append(time)
            except (ValueError, IndexError) as e:
                logger.warning(f"Ошибка парсинга времени '{time}': {e}")
                continue

        return answer

    @staticmethod
    def _parse_time_for_sort(time_str: str) -> tuple[int, int]:
        """
        Парсит строку времени для сортировки.
        
        Args:
            time_str: Строка времени в формате "HH:MM - HH:MM"
            
        Returns:
            Кортеж (часы, минуты) начала времени для сортировки
        """
        try:
            if " - " in time_str:
                start_time = time_str.split(" - ")[0]
                hours, minutes = map(int, start_time.split(":"))
                return (hours, minutes)
        except (ValueError, IndexError):
            pass
        return (0, 0)

    @staticmethod
    def _trim_schedule(schedule: OrderedDict[str, Any]) -> OrderedDict[str, Any]:
        """Remove leading and trailing windows from the schedule."""
        # Remove leading windows
        while schedule and next(iter(schedule.values())).is_window:
            schedule.popitem(last=False)
        # Remove trailing windows
        while schedule and next(reversed(schedule.values())).is_window:
            schedule.popitem(last=True)
        return schedule

    def _downloadTable(self) -> str:
        try:
            parser = etree.HTMLParser()
            response = requests.get(CS_URL, timeout=10)
            response.raise_for_status()
            dom = etree.HTML(response.content, parser)

            # Ищем параграф с выравниванием по центру, содержащий ссылку на расписание
            # Ищем ссылку в блоке post-tags или в параграфах с выравниванием по центру
            google_sheets_link = None
            idTable = None
            
            # Сначала ищем в блоке post-tags
            post_tags = dom.xpath('//div[@class="post-tags"]')
            if post_tags:
                # Ищем параграф с выравниванием по центру внутри post-tags
                center_paragraphs = post_tags[0].xpath('.//p[@style and contains(@style, "text-align: center")]')
                for p in center_paragraphs:
                    # Ищем ссылку внутри параграфа
                    links = p.xpath('.//a/@href')
                    for link in links:
                        if '/d/' in link and 'docs.google.com' in link and 'spreadsheets' in link:
                            # Проверяем, содержит ли текст рядом с ссылкой нужные ключевые слова
                            p_text = etree.tostring(p, method='text', encoding='unicode').lower()
                            if 'бакалавров' in p_text or 'специалистов' in p_text or 'магистров' in p_text:
                                google_sheets_link = link
                                break
                    if google_sheets_link:
                        break
                
                # Если не нашли в центрированных параграфах, ищем все ссылки в post-tags
                if not google_sheets_link:
                    links = post_tags[0].xpath('.//a/@href')
                    for link in links:
                        if '/d/' in link and 'docs.google.com' in link and 'spreadsheets' in link:
                            # Проверяем, содержит ли ссылка нужный ID (приоритетная ссылка)
                            if '1Y0tAOfFyzyY--TDRlu8gypDLXlvhkQ1JG0Wx7dXlI98' in link:
                                google_sheets_link = link
                                break
                            elif not google_sheets_link:  # Сохраняем как запасной вариант
                                google_sheets_link = link
            
            # Если не нашли в post-tags, ищем по всей странице
            if not google_sheets_link:
                # Ищем ссылку с конкретным ID (приоритет)
                all_links = dom.xpath('//a/@href')
                for link in all_links:
                    if '1Y0tAOfFyzyY--TDRlu8gypDLXlvhkQ1JG0Wx7dXlI98' in link and 'docs.google.com' in link:
                        google_sheets_link = link
                        break
                
                # Если не нашли по ID, ищем любую ссылку на spreadsheets
                if not google_sheets_link:
                    for link in all_links:
                        if '/d/' in link and 'docs.google.com' in link and 'spreadsheets' in link:
                            google_sheets_link = link
                            break
            
            # Извлекаем ID таблицы
            if google_sheets_link:
                idTable_match = re.search(r'/d/([a-zA-Z0-9-_]+)', google_sheets_link)
                if idTable_match:
                    idTable = idTable_match.group(1)
                    logger.debug(f"Found Google Sheets table ID: {idTable}")
                else:
                    raise ValueError(f"Could not extract table ID from link: {google_sheets_link}")
            else:
                # Пробуем найти через регулярное выражение в тексте страницы
                page_text = response.text
                # Сначала ищем нужный ID
                idTable_match = re.search(r'docs\.google\.com/spreadsheets/d/(1Y0tAOfFyzyY--TDRlu8gypDLXlvhkQ1JG0Wx7dXlI98)', page_text)
                if not idTable_match:
                    # Если не нашли нужный, ищем любую
                    idTable_match = re.search(r'docs\.google\.com/spreadsheets/d/([a-zA-Z0-9-_]+)', page_text)
                
                if idTable_match:
                    idTable = idTable_match.group(1)
                    logger.debug(f"Найден ID таблицы Google Sheets в тексте страницы: {idTable}")
                else:
                    raise ValueError("Could not find Google Sheets link on the page")
            
            from utils.HTTPMethods import downloadFile

            downloadFile(
                f"https://docs.google.com/spreadsheets/d/{idTable}/export?format=xlsx&id={idTable}", TIMETABLE_PATH, timeout=30
            )
            logger.opt(colors=True).debug("<g>Updated table</g>")
            return TIMETABLE_PATH
        except (requests.RequestException, ParserError, ValueError) as e:
            logger.error(f"Ошибка загрузки расписания: {e}")
            # Если файл уже существует, используем его
            if TIMETABLE_PATH.exists():
                logger.warning(f"Используется существующий файл расписания: {TIMETABLE_PATH}")
                return TIMETABLE_PATH
            raise

    def _parse(self, filename: str) -> list[list[str]]:
        try:
            workbook = openpyxl.load_workbook(filename)
            sheet = workbook.active
        except FileNotFoundError as e:
            logger.error(f"Файл не найден: {e}")

        maxRows = sheet.max_row
        maxCols = sheet.max_column

        table_list = [[""] * maxCols for _ in range(maxRows)]

        for row in sheet.iter_rows():
            for cell in row:
                value = str(cell.value)
                r = cell.row - 1
                c = cell.column - 1
                table_list[r][c] = value

        for r in sheet.merged_cells.ranges:
            cl, rl, cr, rr = r.bounds
            value = str(r.start_cell.value)
            for c in range(cl - 1, cr):
                for row in range(rl - 1, rr):
                    table_list[row][c] = value

        self._table = [row for row in table_list if row and any(cell not in ["None", ""] for cell in row)]

        return self._table

    def _toObject(self, table: list[list[str]]) -> OrderedDict[Any]:
        objects = OrderedDict()
        for i in range(2, len(table[0])):
            course, group, direction, profile = (table[j][i].strip() for j in range(4))
            timetable = OrderedDict({"Числитель": OrderedDict(), "Знаменатель": OrderedDict()})
            numerator = True
            previous_subject: dict[Subject] = dict()
            for d in range(4, len(table)):
                day = table[d][0].strip() if table[d][0] else ""
                time = table[d][1].strip() if table[d][1] and str(table[d][1]) != "None" else ""
                subject = table[d][i].strip() if table[d][i] else ""
                
                # Пропускаем строки без дня или времени
                if not day or not time or time == "None":
                    continue
                
                # Нормализуем формат времени
                time = time.replace(" - ", "-").replace("-", " - ")
                
                # Валидация формата времени перед добавлением
                if " - " in time and len(time.split(" - ")) == 2:
                    self._time.add(time)
                else:
                    # Пропускаем строки с некорректным форматом времени (не логируем, это нормально для пустых строк)
                    continue
                    
                # Пытаемся распарсить с званием и опциональным (id=...)
                # Формат: "Название (id=123) звание Преподаватель аудитория" или "Название звание Преподаватель аудитория"
                # Аудитория может быть в скобках "(ДО)" или начинаться с цифры "123"
                if regular := re.findall(r"(.*?)\s+(?:\(id=\d+\)\s+)?(преп\.|ст\.преп\.|доц\.|асс\.|проф\.)\s+(.*?)\s+(?:\(([^)]+)\)|(\d+.*?))$", subject):
                    name, rank, teacher, audience_brackets, audience_digits = regular[0]
                    # Используем аудиторию из скобок, если она есть, иначе из цифр
                    audience = audience_brackets if audience_brackets else audience_digits
                    # Очищаем название от возможного (id=...)
                    name = re.sub(r'\s*\(id=\d+\)\s*', ' ', name).strip()
                    subject_object = Subject(name=name, rank=rank, teacher=teacher, audience=audience)
                    self._audiences.add(audience)
                elif regular := re.findall(r"(.*?) (.*?) (\d+\S)$", subject):
                    name, teacher, audience = regular[0]
                    subject_object = Subject(name=name, teacher=teacher, audience=audience)
                    self._audiences.add(audience)
                else:
                    subject_object = Subject(name="Окно" if subject == "None" else subject, window=subject == "None")

                subject_object.time = time
                key = "Числитель" if numerator else "Знаменатель"
                if day not in timetable[key]:
                    timetable[key][day] = OrderedDict()
                if time not in timetable[key][day]:
                    timetable[key][day][time] = subject_object
                    if (
                        key in previous_subject
                        and previous_subject[key]
                        and day in previous_subject[key]
                        and previous_subject[key][day]
                        and previous_subject[key][day].to_text() == subject_object.to_text()
                    ):
                        time1, time2 = previous_subject[key][day].time, subject_object.time
                        # Проверяем формат времени перед объединением
                        if " - " not in time1 or " - " not in time2:
                            logger.debug(f"Невозможно объединить время: '{time1}' и '{time2}' - неверный формат")
                            continue
                        new_time = time1.split(" - ")[0] + " - " + time2.split(" - ")[1]
                        if time1 in timetable[key][day]:
                            timetable[key][day].pop(time1)
                        if time2 in timetable[key][day]:
                            timetable[key][day].pop(time2)

                        if new_time not in timetable[key][day]:
                            subject_object.time = new_time
                            timetable[key][day][new_time] = subject_object
                if key not in previous_subject:
                    previous_subject[key] = dict()
                if day not in previous_subject[key]:
                    previous_subject[key][day] = dict()
                previous_subject[key][day] = subject_object
                numerator = not numerator

            if course not in objects:
                objects[course] = OrderedDict()
            if direction not in objects[course]:
                objects[course][direction] = OrderedDict()
            if profile not in objects[course][direction]:
                objects[course][direction][profile] = OrderedDict()
            if group in objects[course][direction][profile]:
                objects[course][direction][profile][re.sub(r"(\d+)", lambda x: f"{x.group()}.1", group)] = objects[
                    course
                ][direction][profile].pop(group)
                objects[course][direction][profile][re.sub(r"(\d+)", lambda x: f"{x.group()}.2", group)] = timetable
            else:
                objects[course][direction][profile][group] = timetable

        self._tableObj = objects
        return objects

    def _toText(self, object) -> str:
        return ""

    async def _notify_schedule_changes(
        self, old_tableObj: OrderedDict[Any], new_tableObj: OrderedDict[Any]
    ) -> None:
        """
        Сравнивает старое и новое расписание и отправляет уведомления об изменениях.
        
        Args:
            old_tableObj: Старое расписание
            new_tableObj: Новое расписание
        """
        from database import db
        from database.services.user import get_users_for_notify

        try:
            changes_found = False
            notifications = []

            # Проходим по всем группам и сравниваем расписание
            for course, directions in new_tableObj.items():
                if course not in old_tableObj:
                    continue
                    
                for direction, profiles in directions.items():
                    if direction not in old_tableObj[course]:
                        continue
                        
                    for profile, groups in profiles.items():
                        if profile not in old_tableObj[course][direction]:
                            continue
                            
                        for group, numerators in groups.items():
                            if group not in old_tableObj[course][direction][profile]:
                                continue
                                
                            for numerator, days in numerators.items():
                                if numerator not in old_tableObj[course][direction][profile][group]:
                                    continue
                                    
                                for day, times in days.items():
                                    if day not in old_tableObj[course][direction][profile][group][numerator]:
                                        continue
                                        
                                    for time, subject in times.items():
                                        old_subject = None
                                        if time in old_tableObj[course][direction][profile][group][numerator][day]:
                                            old_subject = old_tableObj[course][direction][profile][group][numerator][day][time]
                                        
                                        # Проверяем, изменился ли предмет
                                        old_str = str(old_subject) if old_subject else "Окно"
                                        new_str = str(subject) if subject else "Окно"
                                        
                                        # Убираем HTML-теги для сравнения
                                        import re
                                        old_clean = re.sub(r'<[^>]+>', '', old_str)
                                        new_clean = re.sub(r'<[^>]+>', '', new_str)
                                        
                                        if old_subject is None or old_clean != new_clean:
                                            changes_found = True
                                            # Убираем HTML-теги из текста для уведомлений
                                            old_text = old_clean
                                            new_text = new_clean
                                            
                                            notifications.append({
                                                "course": course,
                                                "direction": direction,
                                                "profile": profile,
                                                "group": group,
                                                "numerator": numerator,
                                                "day": day,
                                                "time": time,
                                                "old_subject": old_text,
                                                "new_subject": new_text,
                                            })

            # Отправляем уведомления пользователям
            if changes_found and notifications:
                try:
                    async with db.session() as session:
                        async with session.begin():
                            users = await get_users_for_notify(session)
                            
                            from bot import bot
                            
                            for user in users:
                                # Фильтруем уведомления для конкретного пользователя
                                user_notifications = [
                                    n for n in notifications
                                    if (n["course"] == user.course and
                                        n["direction"] == user.direction and
                                        n["profile"] == user.profile and
                                        n["group"] == user.group)
                                ]
                                
                                if user_notifications:
                                    message = "📢 Изменения в расписании:\n\n"
                                    for notif in user_notifications[:5]:  # Ограничиваем количество
                                        message += f"📅 {notif['day']} ({notif['numerator']})\n"
                                        message += f"⏰ {notif['time']}\n"
                                        message += f"Было: {notif['old_subject']}\n"
                                        message += f"Стало: {notif['new_subject']}\n\n"
                                    
                                    if len(user_notifications) > 5:
                                        message += f"... и ещё {len(user_notifications) - 5} изменений"
                                    
                                    try:
                                        await bot.send_message(user.id, message, parse_mode=None)
                                        logger.debug(f"Отправлено уведомление об изменении расписания пользователю {user.id}")
                                    except Exception as e:
                                        logger.error(f"Не удалось отправить уведомление пользователю {user.id}: {e}")
                                        
                except Exception as e:
                    logger.error(f"Ошибка отправки уведомлений об изменении расписания: {e}")
                    
        except Exception as e:
            logger.error(f"Ошибка сравнения расписаний: {e}")

    def getScheduleForTime(
        self,
        course: str,
        direction: str,
        profile: str,
        group: str,
        numerator: str,
        day: str,
        time: str,
    ) -> str | None:
        tempObj: OrderedDict[any] = copy.deepcopy(self._tableObj)

        # Проверка на Воскресенье
        if day == "Воскресенье":
            return None

        # Проходим по ключам, чтобы добраться до расписания
        for key in (course, direction, profile, group, numerator, day):
            if key in tempObj:
                tempObj = tempObj[key]
            else:
                return None

        # Удаление лишних значений "None" в начале и в конце расписания
        while tempObj and tempObj[next(iter(tempObj))].is_window:
            tempObj.pop(next(iter(tempObj)))
        while tempObj and tempObj[next(reversed(tempObj))].is_window:
            tempObj.pop(next(reversed(tempObj)))

        for time_tmp in tempObj.keys():
            if time == time_tmp.split(" - ")[0]:
                time = time_tmp

        # Получаем расписание на указанное время
        subject = tempObj.get(time, "Пары нет")
        if subject == "Пары нет":
            return None

        # Формирование результата
        subject = subject.to_text()

        return f"{day}, ({numerator})\n\n{time} => {subject}"

    def getScheduleForDay(
        self,
        course: str,
        direction: str,
        profile: str,
        group: str,
        numerator: str,
        day: str,
    ) -> str:
        tempObj: OrderedDict[Any] = copy.deepcopy(self._tableObj)
        daySchedule: str = f"{day} ({numerator})\n"

        for key in (course, direction, profile, group, numerator, day):
            if key in tempObj:
                tempObj = tempObj[key]
            else:
                if day == "Воскресенье":
                    return daySchedule + "\nВыходной!"
                return ""

        # Проверка на выходной
        if all(subject.is_window for subject in tempObj.values()) or day == "Воскресенье":
            return daySchedule + "\nВыходной!"

        # Удаление лишних значений "None" в начале и в конце расписания
        tempObj = self._trim_schedule(tempObj)

        # Правильная сортировка предметов по времени
        # Преобразуем OrderedDict в список кортежей, сортируем и создаем новый OrderedDict
        sorted_items = sorted(tempObj.items(), key=lambda x: self._parse_time_for_sort(x[0]))
        tempObj = OrderedDict(sorted_items)

        # Формирование расписания
        from utils.date_formatter import format_day_name, get_current_datetime

        datetime_now = get_current_datetime()
        time_now = datetime_now.time()
        day_now = format_day_name(datetime_now)
        for time, subject in tempObj.items():
            now = self.time_in_range(time, time_now) if day_now == day else False
            daySchedule += f"{'<b><i><U>' if now else ''}{time} {'(Сейчас)' if now else ''} => {subject.to_text()}{'</U></i></b>' if now else ''}\n\n"

        return daySchedule[:-2]

    def getScheduleForWeek(
        self, course: str, direction: str, profile: str, group: str, numerator: str, start_date: datetime.date
    ) -> str:
        """
        Оптимизированное получение расписания на неделю.
        Получает все дни за раз, избегая повторных deepcopy.
        
        Args:
            course: Курс
            direction: Направление
            profile: Профиль
            group: Группа
            numerator: Числитель или Знаменатель
            start_date: Дата начала недели
            
        Returns:
            Расписание на неделю в виде строки
        """
        from datetime import timedelta

        # Проверяем кэш
        cache_key = f"{course}:{direction}:{profile}:{group}:{numerator}:{start_date}"
        if cache_key in self._week_cache:
            return self._week_cache[cache_key]

        # Получаем объект расписания один раз
        tempObj = self._tableObj
        if tempObj is None:
            return ""

        # Проверяем существование пути
        for key in (course, direction, profile, group, numerator):
            if key not in tempObj:
                return ""
            tempObj = tempObj[key]

        # Формируем расписание для всех дней недели
        week_schedule = []
        days_of_week = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница"]
        
        # Обрабатываем рабочие дни
        for day_name in days_of_week:
            if day_name in tempObj:
                day_schedule = self.getScheduleForDay(course, direction, profile, group, numerator, day_name)
                week_schedule.append(day_schedule)
        
        # Обрабатываем выходные дни (Суббота и Воскресенье) с объединением
        saturday_schedule = None
        sunday_schedule = None
        
        # Проверяем наличие субботы и воскресенья в расписании
        tempObj_check = self._tableObj
        for key in (course, direction, profile, group, numerator):
            if key not in tempObj_check:
                break
            tempObj_check = tempObj_check[key]
        else:
            if "Суббота" in tempObj_check:
                saturday_schedule = self.getScheduleForDay(course, direction, profile, group, numerator, "Суббота")
            if "Воскресенье" in tempObj_check:
                sunday_schedule = self.getScheduleForDay(course, direction, profile, group, numerator, "Воскресенье")
        
        # Объединяем выходные, если они одинаковые
        if saturday_schedule and sunday_schedule:
            # Убираем заголовки дней для сравнения содержимого
            sat_content = saturday_schedule.split("\n", 1)[1] if "\n" in saturday_schedule else saturday_schedule
            sun_content = sunday_schedule.split("\n", 1)[1] if "\n" in sunday_schedule else sunday_schedule
            
            # Сравниваем содержимое (без учета заголовков)
            if sat_content.strip() == sun_content.strip() and sat_content.strip():
                # Объединяем в один день
                week_schedule.append(f"Выходные ({numerator})\n{sat_content}")
            else:
                # Разные расписания - добавляем оба
                week_schedule.append(saturday_schedule)
                week_schedule.append(sunday_schedule)
        elif saturday_schedule:
            week_schedule.append(saturday_schedule)
        elif sunday_schedule:
            week_schedule.append(sunday_schedule)

        result = "\n\n".join(week_schedule)

        # Кэшируем результат (ограничиваем размер кэша)
        if len(self._week_cache) > 100:
            # Удаляем старые записи
            oldest_key = next(iter(self._week_cache))
            del self._week_cache[oldest_key]
        self._week_cache[cache_key] = result

        return result

    def getTableObj(self) -> dict[Any]:
        if self._tableObj is None:
            self._toObject(self._parse(self._downloadTable()))

        return self.subjects_to_dict(copy.deepcopy(self._tableObj))

    @staticmethod
    def subjects_to_dict(tableObj: dict[str, Any]) -> dict[str, Any]:
        for course, directions in tableObj.items():
            for direction, profiles in directions.items():
                for profile, groups in profiles.items():
                    for group, numerators in groups.items():
                        for numerator, days in numerators.items():
                            for day, times in days.items():
                                for time, subject in times.items():
                                    tableObj[course][direction][profile][group][numerator][day][
                                        time
                                    ] = subject.to_dict()
        return tableObj

    def getFreeAudiencesObj(self) -> OrderedDict[Any]:
        if self._freeAudiences is None or len(self._freeAudiences) == 0:
            self._makeFreeAudiences()
        return self._freeAudiences

    def getFreeAudiences(self, day: str, time: str, numerator: str) -> str:
        """
        Получает список свободных аудиторий для указанного дня, времени и типа недели.
        
        Args:
            day: День недели
            time: Время
            numerator: Тип недели ("Числитель" или "Знаменатель")
            
        Returns:
            Строка со списком свободных аудиторий
        """
        if self._freeAudiences is None or len(self._freeAudiences) == 0:
            self._makeFreeAudiences()
        return "Вот список свободных аудиторий: " + ", ".join(self._freeAudiences[day][time][numerator])
    
    def getScheduleForUser(self, user, day: str | None = None, week_type: str | None = None) -> str:
        """
        Получает расписание для пользователя.
        
        Args:
            user: Объект User из БД
            day: День недели (опционально, по умолчанию сегодня)
            week_type: Тип недели "Числитель" или "Знаменатель" (опционально, определяется автоматически)
            
        Returns:
            Строка с расписанием
        """
        from datetime import date
        from utils.academic_calendar import get_week_type
        from utils.date_formatter import format_day_name, get_current_datetime
        
        if day is None:
            current_day = get_current_datetime()
            day = format_day_name(current_day)
        
        if week_type is None:
            current_day = get_current_datetime()
            week_type = get_week_type(current_day)
        
        return self.getScheduleForDay(
            user.course,
            user.direction,
            user.profile,
            user.group,
            week_type,
            day,
        )

    def _filter_audiences(self):
        pass

    def _makeFreeAudiences(self):
        tempObj: OrderedDict[Any] = copy.deepcopy(self._tableObj)

        freeAudiences: OrderedDict[Any] = OrderedDict()

        # Фильтр фкновских аудиторий: приоритет аудиториям ФКН (начинаются с "1", "2", "3", "4", "5", "6", "7", "8", "9")
        # ФКН аудитории обычно находятся в корпусах 1-9
        fkn_audiences = {aud for aud in self._audiences if aud and len(aud) > 0 and aud[0].isdigit() and aud[0] in "123456789"}

        for course, directions in tempObj.items():
            for direction, profiles in directions.items():
                for profile, groups in profiles.items():
                    for group, numerators in groups.items():
                        for numerator, days in numerators.items():
                            for day, times in days.items():
                                for timerange, subject in times.items():
                                    # Пропускаем некорректные timerange
                                    if not timerange or timerange == "None" or " - " not in str(timerange):
                                        continue
                                    for time in self.time_from_times(timerange, self._time):
                                        if day in freeAudiences:
                                            if time in freeAudiences[day]:
                                                if numerator in freeAudiences[day][time]:
                                                    audience = "-1"
                                                    if isinstance(subject, Subject):
                                                        audience = subject.audience
                                                        if audience in freeAudiences[day][time][numerator]:
                                                            freeAudiences[day][time][numerator].remove(audience)
                                                        continue
                                                    else:
                                                        regular = re.findall(
                                                            r"(.*?) (преп\.|ст\.преп\.|доц\.|асс\.|проф\.) (.*?) (\d+.*?)$",
                                                            subject,
                                                        )
                                                        if len(regular) > 0:
                                                            _, rank, teacher, audience = regular[0]
                                                            if audience in freeAudiences[day][time][numerator]:
                                                                freeAudiences[day][time][numerator].remove(audience)
                                                            continue
                                                        regular = re.findall(r"(.*?) (.*?) (\d+\S)$", subject)
                                                        if len(regular) > 0:
                                                            _, teacher, audience = regular[0]
                                                            if audience in freeAudiences[day][time][numerator]:
                                                                freeAudiences[day][time][numerator].remove(audience)
                                                            continue
                                                else:
                                                    # Применяем фильтр: сначала ФКН аудитории, затем остальные
                                                    all_audiences = list(copy.copy(self._audiences))
                                                    fkn_sorted = [aud for aud in all_audiences if aud in fkn_audiences]
                                                    other_sorted = [aud for aud in all_audiences if aud not in fkn_audiences]
                                                    freeAudiences[day][time][numerator] = fkn_sorted + other_sorted
                                            else:
                                                freeAudiences[day][time] = OrderedDict()
                                        else:
                                            freeAudiences[day] = OrderedDict()
        self._freeAudiences = freeAudiences
        return freeAudiences

    def _build_teachers_schedule(self) -> None:
        """
        Создает расписание для преподавателей при парсинге общего расписания.
        Структура: {teacher_name: {day: {time: {subject, audience, group, ...}}}}
        """
        if self._tableObj is None:
            return
        
        teachers_schedule: OrderedDict[str, OrderedDict[str, Any]] = OrderedDict()
        
        for course, directions in self._tableObj.items():
            for direction, profiles in directions.items():
                for profile, groups in profiles.items():
                    for group, numerators in groups.items():
                        for numerator, days in numerators.items():
                            for day, times in days.items():
                                for time, subject in times.items():
                                    if isinstance(subject, Subject) and subject._teacher:
                                        # Нормализуем имя преподавателя (убираем лишние пробелы)
                                        rank = subject._rank.strip() if subject._rank else ""
                                        teacher = subject._teacher.strip() if subject._teacher else ""
                                        teacher_name = f"{rank} {teacher}".strip() if rank else teacher
                                        
                                        if teacher_name not in teachers_schedule:
                                            teachers_schedule[teacher_name] = OrderedDict()
                                        
                                        # Нормализуем день недели (приводим к стандартному формату)
                                        day_normalized = day.strip()
                                        
                                        if day_normalized not in teachers_schedule[teacher_name]:
                                            teachers_schedule[teacher_name][day_normalized] = OrderedDict()
                                        
                                        if time not in teachers_schedule[teacher_name][day_normalized]:
                                            teachers_schedule[teacher_name][day_normalized][time] = []
                                        
                                        teachers_schedule[teacher_name][day_normalized][time].append({
                                            "subject": subject._name,
                                            "audience": subject.audience,
                                            "group": group,
                                            "course": course,
                                            "direction": direction,
                                            "profile": profile,
                                            "numerator": numerator,
                                        })
        
        self._teachers_schedule = teachers_schedule

    def get_teacher_schedule(self, teacher_name: str, day: str | None = None, week_type: str | None = None) -> str:
        """
        Получает расписание для преподавателя.
        
        Args:
            teacher_name: Имя преподавателя (можно с званием или без)
            day: День недели (опционально)
            week_type: Тип недели "Числитель" или "Знаменатель" (опционально, по умолчанию текущая неделя)
            
        Returns:
            Строка с расписанием преподавателя
        """
        if self._teachers_schedule is None:
            self._build_teachers_schedule()
        
        # Нормализуем имя преподавателя для поиска
        teacher_name_normalized = teacher_name.strip()
        
        # Пробуем найти точное совпадение
        if self._teachers_schedule is None or teacher_name_normalized not in self._teachers_schedule:
            # Пробуем найти частичное совпадение (на случай различий в пробелах)
            found_key = None
            for key in (self._teachers_schedule.keys() if self._teachers_schedule else []):
                if key.strip() == teacher_name_normalized or teacher_name_normalized in key or key in teacher_name_normalized:
                    found_key = key
                    break
            
            if found_key:
                teacher_name_normalized = found_key
            else:
                return f"Преподаватель '{teacher_name}' не найден в расписании"
        
        # Если тип недели не указан, определяем текущий
        if week_type is None:
            from utils.academic_calendar import get_week_type
            from utils.date_formatter import get_current_datetime
            current_datetime = get_current_datetime()
            week_type = get_week_type(current_datetime)
        
        teacher_schedule = self._teachers_schedule[teacher_name_normalized]
        
        # Порядок дней недели для сортировки
        day_order = {
            "Понедельник": 0,
            "Вторник": 1,
            "Среда": 2,
            "Четверг": 3,
            "Пятница": 4,
            "Суббота": 5,
            "Воскресенье": 6
        }
        
        # Определяем дни для отображения
        if day:
            days_to_show = [day] if day in teacher_schedule else []
        else:
            # Сортируем дни по порядку недели
            days_to_show = sorted(
                teacher_schedule.keys(),
                key=lambda d: day_order.get(d, 999)
            )
        
        # Если выбран конкретный день и его нет в расписании
        if day and day not in teacher_schedule:
            return f"Расписание преподавателя: {teacher_name}\n\n{day} ({week_type})\n\nЗанятий в этот день нет."
        
        result = f"Расписание преподавателя: {teacher_name}\n({week_type})\n\n"
        
        has_any_lessons = False
        
        for day_name in days_to_show:
            if day_name not in teacher_schedule:
                continue
            
            day_lessons = teacher_schedule[day_name]
            if not day_lessons:
                continue
            
            day_has_lessons = False
            
            result += f"{day_name}\n"
            
            # Группируем занятия по времени
            for time in sorted(day_lessons.keys(), key=lambda x: self._parse_time_for_sort(x)):
                lessons = day_lessons[time]
                
                # Фильтруем по типу недели - ВАЖНО: показываем только указанный тип недели
                filtered_lessons = [
                    lesson for lesson in lessons
                    if lesson["numerator"] == week_type
                ]
                
                if not filtered_lessons:
                    continue
                
                day_has_lessons = True
                has_any_lessons = True
                
                # Группируем занятия по предмету, аудитории и курсу
                # Это важно, так как один преподаватель может вести один предмет для разных курсов
                grouped = {}
                for lesson in filtered_lessons:
                    # Нормализуем названия для правильной группировки (убираем лишние пробелы)
                    subject_normalized = lesson['subject'].strip() if lesson['subject'] else ""
                    audience_normalized = lesson['audience'].strip() if lesson['audience'] else ""
                    course_normalized = lesson['course'].strip() if lesson['course'] else ""
                    
                    # Используем курс как часть ключа группировки
                    key = (subject_normalized, audience_normalized, course_normalized)
                    if key not in grouped:
                        grouped[key] = {
                            'groups': [],
                            'course': course_normalized,
                            'subject': subject_normalized,
                            'audience': audience_normalized
                        }
                    # Обрабатываем группы: разбиваем на отдельные, если есть разделители
                    group_str = lesson['group']
                    
                    # Убираем слово "группа" и "курс" из строки группы для чистоты
                    group_clean = re.sub(r'\s*(группа|курс)\s*', '', group_str, flags=re.IGNORECASE).strip()
                    
                    # Разбиваем по различным разделителям: " и ", ", ", ","
                    if ' и ' in group_clean:
                        parts = [g.strip() for g in group_clean.split(' и ')]
                    elif ', ' in group_clean:
                        parts = [g.strip() for g in group_clean.split(', ')]
                    elif ',' in group_clean:
                        parts = [g.strip() for g in group_clean.split(',')]
                    else:
                        parts = [group_clean]
                    
                    # Добавляем все части как отдельные группы
                    grouped[key]['groups'].extend([p for p in parts if p])
                
                # Формируем строки для каждого времени
                for (subject, audience, course), data in grouped.items():
                    # Используем нормализованные значения из data
                    subject = data.get('subject', subject)
                    audience = data.get('audience', audience)
                    course = data.get('course', course)
                    # Объединяем группы, убираем дубликаты
                    unique_groups = list(set(data['groups']))
                    
                    # Улучшенная сортировка групп: сначала по первому числу, потом по второму
                    def sort_key(group_str):
                        # Извлекаем числа из группы (например, "8.1" -> (8, 1))
                        numbers = re.findall(r'\d+', group_str)
                        if len(numbers) >= 2:
                            return (int(numbers[0]), int(numbers[1]))
                        elif len(numbers) == 1:
                            return (int(numbers[0]), 0)
                        else:
                            return (999, 0)
                    
                    unique_groups = sorted(unique_groups, key=sort_key)
                    
                    # Форматируем группы: убираем слово "группа" если есть, затем добавляем правильно
                    formatted_groups = []
                    for group in unique_groups:
                        # Убираем слово "группа" если оно есть
                        group_clean = re.sub(r'\s*группа\s*', '', group, flags=re.IGNORECASE).strip()
                        # Добавляем "группа" в правильном формате
                        formatted_groups.append(f"{group_clean} группа")
                    
                    groups_str = ", ".join(formatted_groups)
                    
                    # Форматируем курс: убираем слово "курс" если оно уже есть
                    course_clean = re.sub(r'\s*курс\s*', '', str(course), flags=re.IGNORECASE).strip() if course else ""
                    course_str = f"{course_clean} курс" if course_clean else ""
                    
                    # Формируем строку с курсом
                    if course_str:
                        result += f"{time} - {subject} ({groups_str}) - {audience} - {course_str}\n"
                    else:
                        result += f"{time} - {subject} ({groups_str}) - {audience}\n"
            
            if not day_has_lessons:
                result += "\nЗанятий в этот день нет.\n"
            
            result += "\n"
        
        if not has_any_lessons:
            return f"Расписание преподавателя: {teacher_name}\n({week_type})\n\nЗанятий нет."
        
        return result

    def serialize(self, filepath: str, format: str = "json") -> None:
        """
        Сериализует объект расписания в файл.
        
        Args:
            filepath: Путь к файлу для сохранения
            format: Формат сериализации ("json" или "pickle")
        """
        import json
        import pickle
        
        data = {
            "tableObj": self.subjects_to_dict(copy.deepcopy(self._tableObj)) if self._tableObj else None,
            "freeAudiences": dict(self._freeAudiences) if self._freeAudiences else None,
            "audiences": list(self._audiences),
            "time": list(self._time),
        }
        
        if format == "json":
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        elif format == "pickle":
            with open(filepath, "wb") as f:
                pickle.dump(data, f)
        else:
            raise ValueError(f"Unsupported format: {format}. Use 'json' or 'pickle'")
        
        logger.info(f"Расписание сериализовано в {filepath} в формате {format}")

    @classmethod
    def deserialize(cls, filepath: str, format: str = "json") -> "ScheduleParser":
        """
        Десериализует объект расписания из файла.
        
        Args:
            filepath: Путь к файлу для загрузки
            format: Формат сериализации ("json" или "pickle")
            
        Returns:
            Экземпляр ScheduleParser с загруженными данными
        """
        import json
        import pickle
        
        instance = cls.__new__(cls)
        
        if format == "json":
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
        elif format == "pickle":
            with open(filepath, "rb") as f:
                data = pickle.load(f)
        else:
            raise ValueError(f"Unsupported format: {format}. Use 'json' or 'pickle'")
        
        # Восстанавливаем данные (упрощенная версия, полное восстановление требует переработки)
        instance._time = set(data.get("time", []))
        instance._audiences = set(data.get("audiences", []))
        instance._tableObj = data.get("tableObj")
        instance._freeAudiences = data.get("freeAudiences")
        instance._week_cache = {}
        instance._previous_tableObj = None
        instance._teachers_schedule = None
        
        logger.info(f"Расписание десериализовано из {filepath} в формате {format}")
        
        return instance


scheduleParser = ScheduleParser()
if __name__ == "__main__":
    table = scheduleParser.getScheduleForDay(
        "1 курс",
        'Направление "Прикладная информатика"',
        'профиль "Прикладная информатика в экономике"',
        "13 группа",
        "Числитель",
        "Пятница",
    )

    print(table)
    print(scheduleParser.getFreeAudiences("Среда", "9:45 - 11:20", "Числитель"))
    print(
        scheduleParser.getScheduleForTime(
            "2 курс",
            'Направление "Прикладная информатика"',
            'профиль "Прикладная информатика в экономике"',
            "13.1 группа",
            "Числитель",
            "Понедельник",
            "8:00 - 9:35",
        )
    )
