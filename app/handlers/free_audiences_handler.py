from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from filters.dispatcherFilters import IsPrivate
from forms.form_utils import form_step
from forms.free_audiences import FreeAudiences
from loguru import logger
from utils.ScheduleParser import scheduleParser

router = Router(name="free_audiences_handler")
router.message.filter(IsPrivate)


@router.callback_query(F.data == "free_audiences")
async def free_audiences(callback: CallbackQuery, state: FSMContext):
    """Обработчик начала поиска свободных аудиторий."""
    await state.set_state(FreeAudiences.day)

    free_audiences = scheduleParser.getFreeAudiencesObj()
    await state.update_data(free_audiences=free_audiences, free_audiences_glob=free_audiences)

    keyboard = InlineKeyboardBuilder()
    for num, key in enumerate(free_audiences.keys()):
        keyboard.row(InlineKeyboardButton(text=key, callback_data=f"day_{num}"))
    
    # Добавляем кнопку отмены
    keyboard.row(InlineKeyboardButton(text="Отмена", callback_data="cancel_free_audiences"))

    await callback.message.answer(
        "Поиск свободной аудитории: Выберете день",
        reply_markup=keyboard.as_markup(resize_keyboard=True),
    )

    await callback.answer()


@router.callback_query(F.data == "cancel_free_audiences", StateFilter(FreeAudiences))
async def cancel_free_audiences(callback: CallbackQuery, state: FSMContext, username: str) -> None:
    """Обработчик отмены поиска свободных аудиторий."""
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Cancel free audiences search")
    await state.clear()
    await callback.message.edit_text("Поиск свободной аудитории отменен")
    await callback.answer("Поиск отменен")


@router.callback_query(F.data == "back", StateFilter(FreeAudiences))
async def handle_back(callback: CallbackQuery, state: FSMContext, username: str) -> None:
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Go to back state")
    await form_step(
        callback,
        state,
        FreeAudiences,
        "free_audiences",
        "free_audiences_glob",
        ["день", "нужное время", "числитель/знаменатель"],
        "Поиск свободной аудитории: Выберете ",
        "поиска свободной аудитории",
    )


@router.callback_query(F.data.contains("day_"), FreeAudiences.day)
async def get_day(callback: CallbackQuery, state: FSMContext, username: str) -> None:
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Get day")
    await form_step(
        callback,
        state,
        FreeAudiences,
        "free_audiences",
        "free_audiences_glob",
        ["день", "нужное время", "числитель/знаменатель"],
        "Поиск свободной аудитории: Выберете ",
        "поиска свободной аудитории",
    )


@router.callback_query(F.data.contains("time_"), FreeAudiences.time)
async def get_time(callback: CallbackQuery, state: FSMContext, username: str) -> None:
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Get time")
    await form_step(
        callback,
        state,
        FreeAudiences,
        "free_audiences",
        "free_audiences_glob",
        ["день", "нужное время", "числитель/знаменатель"],
        "Поиск свободной аудитории: Выберете ",
        "поиска свободной аудитории",
    )


@router.callback_query(F.data.contains("numerator_"), FreeAudiences.numerator)
async def get_numerator(callback: CallbackQuery, state: FSMContext, username: str) -> None:
    """Обработчик выбора типа недели для поиска свободных аудиторий."""
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Get numerator")

    try:
    state_data = await state.get_data()

    await state.clear()
    numerator = list(state_data["free_audiences"].keys())[int(callback.data[len("numerator_") :])]
        free_audiences = scheduleParser.getFreeAudiences(state_data["day"], state_data["time"], numerator)
        await callback.message.edit_text(free_audiences)
    await callback.answer("Готово!")
    except (KeyError, ValueError, IndexError) as e:
        logger.error(f"Error getting free audiences: {e}")
        await callback.answer("Произошла ошибка при поиске аудиторий")
        await state.clear()
