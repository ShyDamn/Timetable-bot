from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from filters.dispatcherFilters import IsPrivate
from loguru import logger

router = Router(name="settings_handler")
router.message.filter(IsPrivate)


@router.callback_query(F.data == "settings")
async def settings(callback: CallbackQuery, username: str, existUser: bool, db) -> None:
    """Обработчик настроек пользователя."""
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Called <b>settings</b> callback")

    if not existUser:
        return await callback.answer("Вы не зарегистрированы!")

    # Получаем текущее состояние уведомлений и роль пользователя
    is_teacher = False
    try:
        async with db.session() as session:
            from database.services.user import get_user_by_id
            user = await get_user_by_id(session, callback.from_user.id)
            notify_status = "включены" if user and user.send_notifications else "выключены"
            if user and user.role == "преподаватель":
                is_teacher = True
    except Exception:
        notify_status = "неизвестно"

    keyboard = InlineKeyboardBuilder()
    keyboard.row(InlineKeyboardButton(text="Обратная связь", callback_data="feedback"))
    keyboard.row(InlineKeyboardButton(text="Удалить аккаунт", callback_data="delete_user"))
    keyboard.row(InlineKeyboardButton(text=f"Уведомления о парах ({notify_status})", callback_data="notify_user"))
    
    # Если преподаватель - возвращаем на его меню, иначе на общее меню
    back_callback = "teacher_schedule" if is_teacher else "menu"
    keyboard.row(InlineKeyboardButton(text="Назад", callback_data=back_callback))
    
    await callback.message.edit_text("Настройки", reply_markup=keyboard.as_markup())
    return await callback.answer()
