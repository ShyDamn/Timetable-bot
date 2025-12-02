"""
Обработчики админ-панели.

Предоставляет функциональность для управления ботом администраторами.
"""
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, FSInputFile, Message, ReplyKeyboardRemove
from filters.dispatcherFilters import IsAdmin, IsPrivate
from loguru import logger
from services.context import context
from utils.botMethods import get_logs, reload_bot

router = Router(name="admin_panel")
router.message.filter(IsPrivate, IsAdmin)


@router.message(F.text, Command("admin"))
@router.message(F.text, Command("admin_panel"))
async def start(msg: Message, language: str, username: str):
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Call admin panel")
    from keyboards.adminPanel import build_admin_keyboard
    return await msg.answer(context["ru"].admin_panel_open, reply_markup=build_admin_keyboard(language))


@router.callback_query(F.data == "bot")
async def bot(callback: CallbackQuery, language: str, username: str):
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Choose bot in admin panel")
    from keyboards.adminPanel import build_bot_commands_keyboard
    return await callback.message.edit_text(
        "Операции над ботом", reply_markup=build_bot_commands_keyboard(language)
    )


@router.callback_query(F.data == "restart_bot")
async def restart(callback: CallbackQuery, language: str, username: str):
    """Обработчик перезагрузки бота."""
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Restart bot")

    await callback.answer()
    await callback.message.answer("Бот перезагружается", reply_markup=ReplyKeyboardRemove())

    try:
        await reload_bot()
    except RuntimeError as e:
        logger.error(f"Failed to reload bot: {e}")
        await callback.message.answer(f"Ошибка перезагрузки: {e}")


@router.callback_query(F.data == "send_logs")
async def sendLogs(callback: CallbackQuery, username: str):
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Send last log to admin through bot")

    logs = get_logs()

    await callback.message.reply_document(FSInputFile(logs, logs.name))

    logs.unlink()

    return await callback.answer()


@router.callback_query(F.data == "admin_back")
async def back(callback: CallbackQuery, language: str, username: str):
    """Обработчик возврата в главное меню админ-панели."""
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Call back to admin panel")
    from keyboards.adminPanel import build_admin_keyboard
    await callback.answer()
    return await callback.message.edit_text(
        context[language].admin_panel_open, reply_markup=build_admin_keyboard(language)
    )
