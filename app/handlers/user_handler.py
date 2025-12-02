from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from database.services.user import delete_user, switch_notify_for_user
from filters.dispatcherFilters import IsPrivate
from handlers.register_handler import start
from loguru import logger

router = Router(name="user_handler")
router.message.filter(IsPrivate)


@router.callback_query(F.data == "delete_user")
async def deleteUser(callback: CallbackQuery, username: str, state: FSMContext, db) -> None:
    """Обработчик удаления аккаунта пользователя."""
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Called <b>delete_user</b> callback")
    user_id = callback.from_user.id
    
    try:
    async with db.session() as session:
        async with session.begin():
            if await delete_user(session, user_id):
                    logger.info(f"User {user_id} ({username}) deleted their account")
                await callback.answer("Вы успешно удалили свой аккаунт")
            else:
                    logger.warning(f"User {user_id} ({username}) tried to delete non-existent account")
                await callback.answer("Вы не зарегистрированы!")
                    return

    await callback.message.delete()
    return await start(msg=callback.message, state=state, username=username, db=db, existUser=False)
    except Exception as e:
        logger.error(f"Error deleting user {user_id}: {e}")
        await callback.answer("Произошла ошибка при удалении аккаунта")


@router.callback_query(F.data == "notify_user")
async def notify_user(callback: CallbackQuery, username: str, db) -> None:
    """Обработчик переключения уведомлений пользователя."""
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Called <b>notify_user</b> callback")
    user_id = callback.from_user.id

    try:
    async with db.session() as session:
            from database.services.user import get_user_by_id
            user = await get_user_by_id(session, user_id)
            
            if user is None:
                await callback.answer("Вы не зарегистрированы!")
                return
            
            # switch_notify_for_user делает commit внутри, поэтому не используем begin()
            result = await switch_notify_for_user(session=session, user_id=user_id)
            
            if result:
                # Получаем обновленного пользователя
                user = await get_user_by_id(session, user_id)
                status = "включены" if user.send_notifications else "выключены"
                logger.info(f"User {user_id} ({username}) toggled notifications: {status}")
                await callback.answer(f"Уведомления {status}")
            else:
                await callback.answer("Произошла ошибка при изменении настроек")
    except Exception as e:
        logger.error(f"Error toggling notifications for user {user_id}: {e}")
        await callback.answer("Произошла ошибка при изменении настроек уведомлений")
