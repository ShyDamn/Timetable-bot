"""
Обработчики для преподавателей.
"""
from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.services.user import create_user, get_user_by_id
from filters.dispatcherFilters import IsPrivate
from forms.teacher import TeacherRegister
from loguru import logger
from utils.ScheduleParser import scheduleParser
from utils.academic_calendar import get_week_type
from utils.date_formatter import format_day_name, get_current_datetime

router = Router(name="teacher_handler")
router.message.filter(IsPrivate)


async def safe_edit_message(callback: CallbackQuery, text: str, reply_markup=None):
    """Безопасное редактирование сообщения с обработкой ошибок Telegram API."""
    try:
        await callback.message.edit_text(text, reply_markup=reply_markup)
    except Exception as e:
        error_msg = str(e).lower()
        # Игнорируем ошибку "message is not modified" - это нормально
        if "message is not modified" not in error_msg:
            logger.warning(f"Error editing message: {e}")


async def safe_answer_callback(callback: CallbackQuery, text: str = None):
    """Безопасный ответ на callback с обработкой ошибок Telegram API."""
    try:
        await callback.answer(text)
    except Exception as e:
        error_msg = str(e).lower()
        # Игнорируем ошибки "query is too old" и "query id is invalid" - callback уже обработан
        if "query is too old" not in error_msg and "query id is invalid" not in error_msg:
            logger.warning(f"Error answering callback: {e}")


@router.message(F.text, Command("teacher"))
@router.callback_query(F.data == "teacher_register")
async def teacher_start(message: Message | None = None, callback: CallbackQuery | None = None, state: FSMContext = None, db = None) -> None:
    """Начало регистрации преподавателя."""
    if callback:
        user_id = callback.from_user.id
        username = callback.from_user.username or "unknown"
        msg = callback.message
        await callback.answer()
    else:
        user_id = message.from_user.id
        username = message.from_user.username or "unknown"
        msg = message
    
    logger.info(f"User {user_id} ({username}) started teacher registration")
    
    # Проверяем, не зарегистрирован ли уже как студент
    async with db.session() as session:
        user = await get_user_by_id(session, user_id)
        if user and user.role != "преподаватель":
            await msg.answer("Вы уже зарегистрированы как студент. Для регистрации преподавателем обратитесь к администратору.")
            return
    
    await state.set_state(TeacherRegister.name)
    await msg.answer("Введите ваше ФИО (как указано в расписании):")


@router.message(StateFilter(TeacherRegister.name))
async def teacher_name(message: Message, state: FSMContext, db):
    """Обработка ввода имени преподавателя."""
    user_id = message.from_user.id
    username = message.from_user.username or "unknown"
    teacher_name = message.text.strip()
    
    logger.info(f"User {user_id} ({username}) entered teacher name: {teacher_name}")
    
    # Проверяем, есть ли такой преподаватель в расписании
    teachers_schedule = scheduleParser._teachers_schedule
    if teachers_schedule is None:
        scheduleParser._build_teachers_schedule()
        teachers_schedule = scheduleParser._teachers_schedule
    
    # Ищем преподавателя (может быть с званием или без)
    found_teacher = None
    for teacher in teachers_schedule.keys():
        if teacher_name.lower() in teacher.lower() or teacher.lower() in teacher_name.lower():
            found_teacher = teacher
            break
    
    if not found_teacher:
        await message.answer(
            f"Преподаватель '{teacher_name}' не найден в расписании.\n"
            "Проверьте правильность написания ФИО и попробуйте снова.\n"
            "Введите ваше ФИО:"
        )
        return
    
    # Регистрируем пользователя как преподавателя
    try:
        async with db.session() as session:
            async with session.begin():
                # Удаляем старую запись если есть
                from database.services.user import delete_user
                await delete_user(session, user_id)
                
                # Создаем новую запись с ролью преподавателя
                from database.models.user import User, UserRole
                user = User(
                    id=user_id,
                    course="преподаватель",
                    direction="преподаватель",
                    profile="преподаватель",
                    group=found_teacher,
                    send_notifications=True,
                    role=UserRole.TEACHER.value
                )
                session.add(user)
                await session.flush()
                await session.refresh(user)
        
        await state.clear()
        logger.success(f"User {user_id} ({username}) registered as teacher: {found_teacher}")
        await message.answer(
            f"✅ Вы успешно зарегистрированы как преподаватель!\n"
            f"📝 Имя в расписании: {found_teacher}\n\n"
            "Теперь вы можете просматривать своё расписание."
        )
        
        # Показываем меню
        from handlers.main_handler import menu
        await menu(msg=message, username=username, state=state, db=db, existUser=True)
    except Exception as e:
        logger.error(f"Error registering teacher {user_id}: {e}")
        await message.answer("Произошла ошибка при регистрации. Попробуйте позже.")


@router.callback_query(F.data == "teacher_schedule")
async def teacher_schedule_callback(callback: CallbackQuery, db):
    """Показывает расписание преподавателя."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "unknown"
    
    logger.info(f"User {user_id} ({username}) requested teacher schedule")
    
    try:
        async with db.session() as session:
            user = await get_user_by_id(session, user_id)
            
            if not user:
                await callback.answer("Вы не зарегистрированы!")
                return
            
            # Проверяем роль - может быть строка или None
            role_value = user.role if user.role else ""
            if role_value != "преподаватель":
                await callback.answer("Вы не зарегистрированы как преподаватель!")
                return
            
            teacher_name = user.group  # В поле group хранится имя преподавателя
            
            # Определяем текущий тип недели
            datetime_now = get_current_datetime()
            week_type = get_week_type(datetime_now)
            
            # Получаем расписание для текущей недели
            schedule_text = scheduleParser.get_teacher_schedule(teacher_name, week_type=week_type)
            
            # Создаем клавиатуру для выбора дня
            keyboard = InlineKeyboardBuilder()
            
            days = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"]
            for day in days:
                keyboard.row(InlineKeyboardButton(
                    text=day,
                    callback_data=f"teacher_day_{day}"
                ))
            # Кнопка для переключения на следующую неделю
            other_week_type = "Знаменатель" if week_type == "Числитель" else "Числитель"
            keyboard.row(InlineKeyboardButton(
                text=f"На следующую неделю ({other_week_type})",
                callback_data=f"teacher_week_{other_week_type}"
            ))
            
            await safe_edit_message(callback, schedule_text, keyboard.as_markup())
            await safe_answer_callback(callback)
    except Exception as e:
        logger.error(f"Error showing teacher schedule for user {user_id}: {e}")
        await safe_answer_callback(callback, "Произошла ошибка при загрузке расписания")


@router.callback_query(F.data.startswith("teacher_day_") & ~F.data.contains("_Числитель") & ~F.data.contains("_Знаменатель"))
async def teacher_day_schedule(callback: CallbackQuery, db):
    """Показывает расписание преподавателя на конкретный день."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "unknown"
    day = callback.data.replace("teacher_day_", "")
    
    logger.info(f"User {user_id} ({username}) requested teacher schedule for {day}")
    
    try:
        async with db.session() as session:
            user = await get_user_by_id(session, user_id)
            
            if not user:
                await callback.answer("Вы не зарегистрированы!")
                return
            
            # Проверяем роль - может быть строка или None
            role_value = user.role if user.role else ""
            if role_value != "преподаватель":
                await callback.answer("Вы не зарегистрированы как преподаватель!")
                return
            
            teacher_name = user.group
            
            # Определяем текущий тип недели
            datetime_now = get_current_datetime()
            week_type = get_week_type(datetime_now)
            
            # Получаем расписание для конкретного дня
            schedule_text = scheduleParser.get_teacher_schedule(teacher_name, day=day, week_type=week_type)
            
            keyboard = InlineKeyboardBuilder()
            # Кнопка для переключения на следующую неделю
            other_week_type = "Знаменатель" if week_type == "Числитель" else "Числитель"
            keyboard.row(InlineKeyboardButton(
                text=f"На следующую неделю ({other_week_type})",
                callback_data=f"teacher_day_{day}_{other_week_type}"
            ))
            keyboard.row(InlineKeyboardButton(text="Назад", callback_data="teacher_schedule"))
            
            await safe_edit_message(callback, schedule_text, keyboard.as_markup())
            await safe_answer_callback(callback)
    except Exception as e:
        logger.error(f"Error showing teacher day schedule for user {user_id}: {e}")
        await safe_answer_callback(callback, "Произошла ошибка при загрузке расписания")


@router.callback_query(F.data.startswith("teacher_week_"))
async def teacher_week_type_schedule(callback: CallbackQuery, db):
    """Показывает расписание преподавателя для указанного типа недели."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "unknown"
    week_type = callback.data.replace("teacher_week_", "")
    
    logger.info(f"User {user_id} ({username}) requested teacher schedule for {week_type}")
    
    try:
        async with db.session() as session:
            user = await get_user_by_id(session, user_id)
            
            if not user:
                await callback.answer("Вы не зарегистрированы!")
                return
            
            role_value = user.role if user.role else ""
            if role_value != "преподаватель":
                await callback.answer("Вы не зарегистрированы как преподаватель!")
                return
            
            teacher_name = user.group
            schedule_text = scheduleParser.get_teacher_schedule(teacher_name, week_type=week_type)
            
            keyboard = InlineKeyboardBuilder()
            days = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"]
            for day in days:
                keyboard.row(InlineKeyboardButton(
                    text=day,
                    callback_data=f"teacher_day_{day}"
                ))
            # Кнопка для переключения на следующую неделю
            other_week_type = "Знаменатель" if week_type == "Числитель" else "Числитель"
            keyboard.row(InlineKeyboardButton(
                text=f"На следующую неделю ({other_week_type})",
                callback_data=f"teacher_week_{other_week_type}"
            ))
            
            await safe_edit_message(callback, schedule_text, keyboard.as_markup())
            await safe_answer_callback(callback)
    except Exception as e:
        logger.error(f"Error showing teacher week type schedule for user {user_id}: {e}")
        await safe_answer_callback(callback, "Произошла ошибка при загрузке расписания")


@router.callback_query(F.data.startswith("teacher_day_") & (F.data.contains("_Числитель") | F.data.contains("_Знаменатель")))
async def teacher_day_week_type_schedule(callback: CallbackQuery, db):
    """Показывает расписание преподавателя на конкретный день для указанного типа недели."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "unknown"
    data = callback.data.replace("teacher_day_", "")
    
    # Парсим день и тип недели
    if "_Числитель" in data:
        day = data.replace("_Числитель", "")
        week_type = "Числитель"
    elif "_Знаменатель" in data:
        day = data.replace("_Знаменатель", "")
        week_type = "Знаменатель"
    else:
        await callback.answer("Ошибка в данных")
        return
    
    logger.info(f"User {user_id} ({username}) requested teacher schedule for {day} ({week_type})")
    
    try:
        async with db.session() as session:
            user = await get_user_by_id(session, user_id)
            
            if not user:
                await callback.answer("Вы не зарегистрированы!")
                return
            
            role_value = user.role if user.role else ""
            if role_value != "преподаватель":
                await callback.answer("Вы не зарегистрированы как преподаватель!")
                return
            
            teacher_name = user.group
            schedule_text = scheduleParser.get_teacher_schedule(teacher_name, day=day, week_type=week_type)
            
            keyboard = InlineKeyboardBuilder()
            # Кнопка для переключения на следующую неделю
            other_week_type = "Знаменатель" if week_type == "Числитель" else "Числитель"
            keyboard.row(InlineKeyboardButton(
                text=f"На следующую неделю ({other_week_type})",
                callback_data=f"teacher_day_{day}_{other_week_type}"
            ))
            keyboard.row(InlineKeyboardButton(text="Назад", callback_data="teacher_schedule"))
            
            await safe_edit_message(callback, schedule_text, keyboard.as_markup())
            await safe_answer_callback(callback)
    except Exception as e:
        logger.error(f"Error showing teacher day week type schedule for user {user_id}: {e}")
        await safe_answer_callback(callback, "Произошла ошибка при загрузке расписания")

