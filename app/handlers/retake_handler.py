"""
Обработчик для отображения расписания пересдач.
"""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from database import db
from database.services.user import get_user_by_id
from filters.dispatcherFilters import IsPrivate
from loguru import logger
from utils.RetakeParser import retakeParser
from utils.date_formatter import format_date

router = Router(name="retake_handler")
router.message.filter(IsPrivate)


@router.callback_query(F.data == "retakes")
async def show_retakes(callback: CallbackQuery, username: str, state: FSMContext) -> None:
    """
    Показывает расписание пересдач для пользователя.
    """
    try:
        user_id = callback.from_user.id
        async with db.session() as session:
            user = await get_user_by_id(session, user_id)
            
            if not user:
                await callback.answer("Вы не зарегистрированы")
                return
            
            # Проверяем роль пользователя
            is_teacher = user.role == "преподаватель"
            
            if is_teacher:
                # Для преподавателя ищем пересдачи по имени
                # У преподавателей имя хранится в поле group
                teacher_name = user.group if user.group else None
                if not teacher_name:
                    await callback.answer("Не указано имя преподавателя")
                    return
                
                retakes = retakeParser.get_retakes_for_teacher(teacher_name)
                message_text = f"📋 Расписание пересдач для преподавателя {teacher_name}\n\n"
            else:
                # Для студента ищем пересдачи по группе
                retakes = retakeParser.get_retakes_for_group(
                    user.group,
                    course=user.course,
                    direction=user.direction
                )
                message_text = f"📋 Расписание пересдач для группы {user.group}\n\n"
            
            if not retakes:
                message_text += "✅ Пересдач не найдено или все пересдачи уже прошли."
            else:
                # Группируем пересдачи по дате
                retakes_by_date = {}
                for retake in retakes:
                    date_key = retake.date.strftime("%Y-%m-%d")
                    if date_key not in retakes_by_date:
                        retakes_by_date[date_key] = []
                    retakes_by_date[date_key].append(retake)
                
                # Формируем сообщение
                for date_key in sorted(retakes_by_date.keys()):
                    date_retakes = retakes_by_date[date_key]
                    retake_date = date_retakes[0].date
                    message_text += f"\n📅 {format_date(retake_date)}\n"
                    
                    for retake in date_retakes:
                        message_text += f"\n"
                        if retake.subject:
                            message_text += f"📚 {retake.subject}\n"
                        if retake.time:
                            message_text += f"⏰ {retake.time}\n"
                        if retake.audience:
                            message_text += f"🏛 Аудитория: {retake.audience}\n"
                        if retake.teacher:
                            message_text += f"👤 Преподаватель: {retake.teacher}\n"
                        if retake.commission:
                            message_text += f"👥 Комиссия: {', '.join(retake.commission)}\n"
                        if retake.direction:
                            message_text += f"🎓 Направление: {retake.direction}\n"
                        if retake.course:
                            message_text += f"📖 Курс: {retake.course}\n"
                        message_text += "\n"
            
            await callback.message.edit_text(message_text)
            await callback.answer()
            
    except Exception as e:
        logger.error(f"Ошибка при отображении пересдач для пользователя {callback.from_user.id}: {e}")
        import traceback
        logger.error(traceback.format_exc())
        await callback.answer("Произошла ошибка при загрузке расписания пересдач")


@router.message(F.text, F.text.in_(["Пересдачи", "/retakes"]))
async def retakes_command(msg: Message, username: str, state: FSMContext) -> None:
    """
    Обработчик команды /retakes или текста "Пересдачи".
    """
    try:
        user_id = msg.from_user.id
        async with db.session() as session:
            user = await get_user_by_id(session, user_id)
            
            if not user:
                await msg.answer("Вы не зарегистрированы")
                return
            
            # Проверяем роль пользователя
            is_teacher = user.role == "преподаватель"
            
            if is_teacher:
                # Для преподавателя ищем пересдачи по имени
                # У преподавателей имя хранится в поле group
                teacher_name = user.group if user.group else None
                if not teacher_name:
                    await msg.answer("Не указано имя преподавателя")
                    return
                
                retakes = retakeParser.get_retakes_for_teacher(teacher_name)
                message_text = f"📋 Расписание пересдач для преподавателя {teacher_name}\n\n"
            else:
                # Для студента ищем пересдачи по группе
                retakes = retakeParser.get_retakes_for_group(
                    user.group,
                    course=user.course,
                    direction=user.direction
                )
                message_text = f"📋 Расписание пересдач для группы {user.group}\n\n"
            
            if not retakes:
                message_text += "✅ Пересдач не найдено или все пересдачи уже прошли."
            else:
                # Группируем пересдачи по дате
                retakes_by_date = {}
                for retake in retakes:
                    date_key = retake.date.strftime("%Y-%m-%d")
                    if date_key not in retakes_by_date:
                        retakes_by_date[date_key] = []
                    retakes_by_date[date_key].append(retake)
                
                # Формируем сообщение
                for date_key in sorted(retakes_by_date.keys()):
                    date_retakes = retakes_by_date[date_key]
                    retake_date = date_retakes[0].date
                    message_text += f"\n📅 {format_date(retake_date)}\n"
                    
                    for retake in date_retakes:
                        message_text += f"\n"
                        if retake.subject:
                            message_text += f"📚 {retake.subject}\n"
                        if retake.time:
                            message_text += f"⏰ {retake.time}\n"
                        if retake.audience:
                            message_text += f"🏛 Аудитория: {retake.audience}\n"
                        if retake.teacher:
                            message_text += f"👤 Преподаватель: {retake.teacher}\n"
                        if retake.commission:
                            message_text += f"👥 Комиссия: {', '.join(retake.commission)}\n"
                        if retake.direction:
                            message_text += f"🎓 Направление: {retake.direction}\n"
                        if retake.course:
                            message_text += f"📖 Курс: {retake.course}\n"
                        message_text += "\n"
            
            await msg.answer(message_text)
            
    except Exception as e:
        logger.error(f"Ошибка при отображении пересдач для пользователя {msg.from_user.id}: {e}")
        import traceback
        logger.error(traceback.format_exc())
        await msg.answer("Произошла ошибка при загрузке расписания пересдач")

