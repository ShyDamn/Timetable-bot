from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove
from config import ADMIN_CHAT_ID
from filters.dispatcherFilters import IsPrivate
from forms.feedback import Feedback
from loguru import logger

router = Router(name="feedback_handler")
router.message.filter(IsPrivate)


async def feedback(message: Message, state: FSMContext):
    logger.info(f"User {message.from_user.id} ({message.from_user.username}) started feedback")
    await message.answer("Введите сообщение для обратной связи")
    await state.set_state(Feedback.message)


@router.message(F.text, Command("feedback"))
async def feedback_command(message: Message, state: FSMContext):
    await feedback(message, state)


@router.callback_query(F.data == "feedback")
async def feedback_callback(callback: CallbackQuery, state: FSMContext):
    await callback.answer("Введите сообщение для обратной связи")
    await feedback(callback.message, state)


@router.message(StateFilter(Feedback.message))
async def feedback_message(message: Message, state: FSMContext, bot):
    user_id = message.from_user.id
    username = message.from_user.username or "unknown"
    logger.info(f"User {user_id} ({username}) sent feedback message")
    
    try:
        # Преобразуем ADMIN_CHAT_ID в int если это строка
        try:
            admin_chat_id = int(ADMIN_CHAT_ID) if isinstance(ADMIN_CHAT_ID, str) else ADMIN_CHAT_ID
        except (ValueError, TypeError):
            logger.error(f"Invalid ADMIN_CHAT_ID format: {ADMIN_CHAT_ID}. Should be a numeric chat ID.")
            await message.answer("Ошибка конфигурации: неправильный ADMIN_CHAT_ID. Обратитесь к администратору.")
            return
        
        # Формируем сообщение для администратора
        feedback_text = (
            f"📩 Обратная связь от пользователя\n\n"
            f"👤 Пользователь: @{username} (ID: {user_id})\n"
            f"💬 Сообщение:\n{message.text}"
        )
        
        await bot.send_message(chat_id=admin_chat_id, text=feedback_text, parse_mode=None)
        logger.success(f"Feedback message from user {user_id} sent to admin chat {admin_chat_id}")
    except Exception as e:
        logger.error(f"Failed to send feedback message from user {user_id}: {e}")
        logger.error(f"ADMIN_CHAT_ID value: {ADMIN_CHAT_ID}, type: {type(ADMIN_CHAT_ID)}")
        await message.answer(
            "Произошла ошибка при отправке обратной связи. "
            "Убедитесь, что ADMIN_CHAT_ID настроен правильно в .env файле. "
            "Для получения вашего chat_id используйте @userinfobot или @getidsbot"
        )
        return
    
    await message.answer("Спасибо за обратную связь!")
    await state.clear()
    logger.debug(f"Feedback process completed for user {user_id}")


@router.callback_query(F.data == "cancel", StateFilter(Feedback))
async def cancel(callback: CallbackQuery, state: FSMContext, username: str) -> None:
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Cancel feedback")
    await callback.message.edit_text(
        "Отправка сообщения отменена",
        reply_markup=ReplyKeyboardRemove(remove_keyboard=True),
    )
    await state.clear()