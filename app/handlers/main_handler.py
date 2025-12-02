"""
Обработчики главного меню бота.
"""
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from filters.dispatcherFilters import IsPrivate
from keyboards.main_menu import build_main_menu_keyboard
from loguru import logger

router = Router(name="mainHandler")
router.message.filter(IsPrivate)


async def _show_menu(
    msg: Message | None,
    callback: CallbackQuery | None,
    username: str,
    state: FSMContext,
    db,
    existUser: bool,
) -> None:
    """
    Показывает главное меню пользователю.
    
    Args:
        msg: Сообщение (если вызвано через команду)
        callback: CallbackQuery (если вызвано через callback)
        username: Имя пользователя
        state: FSMContext
        db: Объект базы данных
        existUser: Существует ли пользователь
    """
    # Определяем источник вызова
    if callback is not None:
        message = callback.message
        is_callback = True
    elif msg is not None:
        message = msg
        is_callback = False
    else:
        logger.error("Both msg and callback are None")
        return

    # Проверяем регистрацию
    if not existUser:
        from handlers.register_handler import start

        if is_callback:
            await callback.answer("Вы не зарегистрированы")
        return await start(msg=message, state=state, username=username, db=db, existUser=existUser)

    # Проверяем роль пользователя
    is_teacher = False
    try:
        from database.services.user import get_user_by_id
        async with db.session() as session:
            user = await get_user_by_id(session, message.from_user.id)
            if user:
                # Проверяем роль - может быть строка "преподаватель" или значение из enum
                role_value = user.role
                if role_value == "преподаватель":
                    is_teacher = True
                    logger.debug(f"User {message.from_user.id} is a teacher (role: {role_value})")
                else:
                    logger.debug(f"User {message.from_user.id} is not a teacher (role: {role_value})")
    except Exception as e:
        logger.error(f"Error checking user role for user {message.from_user.id}: {e}")
        import traceback
        logger.error(traceback.format_exc())

    # Получаем клавиатуру из keyboards
    keyboard = build_main_menu_keyboard(is_teacher=is_teacher).as_markup()

    if is_callback:
        await callback.message.edit_text("Меню", reply_markup=keyboard)
    else:
        await message.answer("Меню", reply_markup=keyboard)




async def menu(msg: Message, username: str, state: FSMContext, db, existUser: bool) -> None:
    """Обработчик команды /menu (обертка для _show_menu)."""
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Called <b>menu</b> function")
    await _show_menu(msg=msg, callback=None, username=username, state=state, db=db, existUser=existUser)


@router.callback_query(F.data == "menu")
async def menuCallback(callback: CallbackQuery, username: str, state: FSMContext, db, existUser: bool) -> None:
    """Обработчик callback для меню."""
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Called <b>menu</b> callback")
    await _show_menu(msg=None, callback=callback, username=username, state=state, db=db, existUser=existUser)
