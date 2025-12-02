from datetime import datetime, timedelta

from aiogram import F, Router
from aiogram.types import CallbackQuery
from config import TIMEZONE
from database.models.user import User
from database.services.user import get_users_for_notify
from filters.dispatcherFilters import IsPrivate
from loguru import logger
from utils.ScheduleParser import scheduleParser
from utils.academic_calendar import get_week_type
from utils.date_formatter import format_day_name, format_date, get_current_datetime

router = Router(name="schedule_handler")
router.message.filter(IsPrivate)


async def next_para(time: str) -> None:
    from bot import bot
    from database import db

    logger.debug("Начало отправок сообщений")

    async with db.session() as session:
        async with session.begin():
            users: list[User] = await get_users_for_notify(session)

            # Группируем уведомления по пользователям для выходных дней
            notifications_by_user: dict[int, list[str]] = {}

            for user in users:
                selected_day: datetime = get_current_datetime()
                current_week: str = get_week_type(selected_day)
                day_name = format_day_name(selected_day)
                
                # Проверяем, выходной ли день
                is_weekend = day_name in ["Суббота", "Воскресенье"]

                subject: str | None = scheduleParser.getScheduleForTime(
                    user.course,
                    user.direction,
                    user.profile,
                    user.group,
                    current_week,
                    day_name,
                    time,
                )
                if subject is None:
                    logger.debug(
                        f"Сообщение не отправлено за 5 минут до начала пары - у пользователя {user.id} нет пары"
                    )
                    continue
                
                # Если выходной, группируем уведомления
                if is_weekend:
                    if user.id not in notifications_by_user:
                        notifications_by_user[user.id] = []
                    notifications_by_user[user.id].append(f"{time}: {subject}")
                else:
                    # В будние дни отправляем сразу
                await bot.send_message(user.id, subject)
                logger.debug(f"Отправлено сообщение пользователю {user.id} за 5 минут до начала пары")
            
            # Отправляем сгруппированные уведомления для выходных
            for user_id, notifications in notifications_by_user.items():
                if notifications:
                    message = f"📅 Расписание на {day_name} ({current_week}):\n\n"
                    message += "\n".join(notifications)
                    await bot.send_message(user_id, message)
                    logger.debug(f"Отправлено сгруппированное расписание пользователю {user_id} на {day_name}")
    logger.debug("Все сообщения отправлены")


async def next_day() -> None:
    """
    Отправляет расписание на следующий день всем пользователям с включенными уведомлениями.
    """
    from bot import bot
    from database import db

    logger.debug("Начало отправок сообщений")

    async with db.session() as session:
        async with session.begin():
            users: list[User] = await get_users_for_notify(session)

            for user in users:
                selected_day: datetime = get_current_datetime() + timedelta(hours=2)
                current_week: str = get_week_type(selected_day)
                day_name = format_day_name(selected_day)

                subject = scheduleParser.getScheduleForDay(
                    user.course,
                    user.direction,
                    user.profile,
                    user.group,
                    current_week,
                    day_name,
                )
                await bot.send_message(user.id, subject)
                logger.debug(f"Отправлено сообщение пользователю {user.id} на следующий день")
    logger.debug("Все сообщения отправлены")


@router.callback_query(F.data == "timetable_today")
async def timetable_today(callback: CallbackQuery, username: str, existingUser: User | None) -> None:
    """Обработчик для получения расписания на сегодня."""
    await _handle_timetable_request(callback, username, existingUser, "today")


@router.callback_query(F.data == "timetable_nextday")
async def timetable_nextday(callback: CallbackQuery, username: str, existingUser: User | None) -> None:
    """Обработчик для получения расписания на завтра."""
    await _handle_timetable_request(callback, username, existingUser, "nextday")


@router.callback_query(F.data == "timetable_current_week")
async def timetable_current_week(callback: CallbackQuery, username: str, existingUser: User | None) -> None:
    """Обработчик для получения расписания на текущую неделю."""
    await _handle_timetable_request(callback, username, existingUser, "current_week")


@router.callback_query(F.data == "timetable_next_week")
async def timetable_next_week(callback: CallbackQuery, username: str, existingUser: User | None) -> None:
    """Обработчик для получения расписания на следующую неделю."""
    await _handle_timetable_request(callback, username, existingUser, "next_week")


async def _handle_timetable_request(
    callback: CallbackQuery,
    username: str,
    existingUser: User | None,
    request_type: str,
) -> None:
    """
    Обрабатывает запрос на получение расписания.
    
    Args:
        callback: CallbackQuery от пользователя
        username: Имя пользователя
        existingUser: Объект пользователя или None
        request_type: Тип запроса ("today", "nextday", "current_week", "next_week")
    """
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Called <b>timetable</b> callback ({request_type})")

    if existingUser is None:
        return await callback.answer("Вы не зарегистрированы!")

    selected_day: datetime = get_current_datetime()
    current_week: str = get_week_type(selected_day)

    try:
        if request_type == "today":
            # Расписание на сегодня
            day_name = format_day_name(selected_day)
            schedule_text = scheduleParser.getScheduleForDay(
                    existingUser.course,
                    existingUser.direction,
                    existingUser.profile,
                    existingUser.group,
                    current_week,
                day_name,
                )
            message_text = f"Расписание на {day_name} ({current_week}):\n\n{schedule_text}"

        elif request_type == "nextday":
            # Расписание на завтра
            selected_day += timedelta(days=1)
            current_week = get_week_type(selected_day)
            day_name = format_day_name(selected_day)
            schedule_text = scheduleParser.getScheduleForDay(
                    existingUser.course,
                    existingUser.direction,
                    existingUser.profile,
                    existingUser.group,
                current_week,
                day_name,
                )
            message_text = f"Расписание на {day_name} ({current_week}):\n\n{schedule_text}"

        elif request_type == "current_week":
            # Расписание на текущую неделю
            start_of_week = selected_day - timedelta(days=selected_day.weekday())
            end_of_week = start_of_week + timedelta(days=6)
            week_schedule = scheduleParser.getScheduleForWeek(
            existingUser.course,
            existingUser.direction,
            existingUser.profile,
            existingUser.group,
            current_week,
                start_of_week.date(),
            )
            message_text = (
                f"Расписание на текущую неделю ({current_week}) "
                f"с {format_date(start_of_week)} по {format_date(end_of_week)}:\n\n{week_schedule}"
            )

        elif request_type == "next_week":
            # Расписание на следующую неделю
            start_of_week = selected_day - timedelta(days=selected_day.weekday()) + timedelta(weeks=1)
            end_of_week = start_of_week + timedelta(days=6)
            next_week_type = "Знаменатель" if current_week == "Числитель" else "Числитель"
            week_schedule = scheduleParser.getScheduleForWeek(
                existingUser.course,
                existingUser.direction,
                existingUser.profile,
                existingUser.group,
                next_week_type,
                start_of_week.date(),
        )
            message_text = (
                f"Расписание на следующую неделю ({next_week_type}) "
                f"с {format_date(start_of_week)} по {format_date(end_of_week)}:\n\n{week_schedule}"
    )
        else:
            logger.error(f"Unknown request_type: {request_type}")
            await callback.answer("Произошла ошибка")
            return

        await callback.message.answer(text=message_text.strip())
    await callback.answer("Ваше расписание")

    except Exception as e:
        logger.error(f"Error getting schedule for user {existingUser.id}: {e}")
        await callback.answer("Произошла ошибка при получении расписания")
