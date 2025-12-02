from aiogram import F, Router
from aiogram.filters import CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.services.user import create_user
from filters.dispatcherFilters import IsPrivate
from forms.form_utils import form_step
from forms.register import Register
from loguru import logger
from utils.ScheduleParser import scheduleParser

router = Router(name="registerHandler")
router.message.filter(IsPrivate)


# Handle /start command
@router.message(F.text, CommandStart())
async def start(msg: Message, state: FSMContext, username: str, db, existUser: bool) -> None:
    user_id = msg.from_user.id
    logger.info(f"User {user_id} ({username}) called /start command")
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Called <b>/start</b> command")

    if existUser:
        logger.debug(f"User {user_id} already registered, showing menu")
        from handlers.main_handler import menu

        return await menu(msg=msg, username=username, state=state, db=db, existUser=existUser)

    # Показываем выбор роли
    logger.info(f"Starting role selection for user {user_id}")
    from forms.role_selection import RoleSelection
    await state.set_state(RoleSelection.role)

    keyboard = InlineKeyboardBuilder()
    keyboard.row(InlineKeyboardButton(text="👨‍🎓 Я студент", callback_data="role_student"))
    keyboard.row(InlineKeyboardButton(text="👨‍🏫 Я преподаватель", callback_data="role_teacher"))

    await msg.answer(
        "Добро пожаловать! Выберите вашу роль:",
        reply_markup=keyboard.as_markup(resize_keyboard=True),
    )
    logger.debug(f"Role selection started for user {user_id}")


@router.callback_query(F.data == "role_student")
async def role_student(callback: CallbackQuery, state: FSMContext, username: str, db) -> None:
    """Обработчик выбора роли студента."""
    user_id = callback.from_user.id
    logger.info(f"User {user_id} ({username}) selected student role")
    await callback.answer()

    await state.set_state(Register.course)

    try:
    tableObj = scheduleParser.getTableObj()
    await state.update_data(tableObj=tableObj, tableObjGlob=tableObj)

    keyboard = InlineKeyboardBuilder()
    for num, key in enumerate(tableObj.keys()):
        keyboard.row(InlineKeyboardButton(text=key, callback_data=f"course_{num}"))

        await callback.message.edit_text(
        "Регистрация: Выберете ваш курс",
        reply_markup=keyboard.as_markup(resize_keyboard=True),
    )
        logger.debug(f"Student registration form started for user {user_id}")
    except Exception as e:
        logger.error(f"Error starting student registration for user {user_id}: {e}")
        await callback.message.edit_text("Произошла ошибка при загрузке данных. Попробуйте позже.")


@router.callback_query(F.data == "role_teacher")
async def role_teacher(callback: CallbackQuery, state: FSMContext, username: str, db) -> None:
    """Обработчик выбора роли преподавателя."""
    user_id = callback.from_user.id
    logger.info(f"User {user_id} ({username}) selected teacher role")
    await callback.answer()
    
    # Перенаправляем на регистрацию преподавателя
    from handlers.teacher_handler import teacher_start
    await teacher_start(callback=callback, state=state, db=db)


# Handle registration steps
@router.callback_query(F.data == "back", StateFilter(Register))
async def handle_back(callback: CallbackQuery, state: FSMContext) -> None:
    await form_step(
        callback,
        state,
        Register,
        "tableObj",
        "tableObjGlob",
        ["ваш курс", "ваше направление", "ваш профиль", "вашу группу"],
        "Регистрация: Выберете ",
        "регистрации",
    )


@router.callback_query(F.data.contains("course_"), Register.course)
async def get_course(callback: CallbackQuery, state: FSMContext, username: str) -> None:
    await form_step(
        callback,
        state,
        Register,
        "tableObj",
        "tableObjGlob",
        ["ваш курс", "ваше направление", "ваш профиль", "вашу группу"],
        "Регистрация: Выберете ",
        "регистрации",
    )


@router.callback_query(F.data.contains("direction_"), Register.direction)
async def get_direction(callback: CallbackQuery, state: FSMContext, username: str) -> None:
    await form_step(
        callback,
        state,
        Register,
        "tableObj",
        "tableObjGlob",
        ["ваш курс", "ваше направление", "ваш профиль", "вашу группу"],
        "Регистрация: Выберете ",
        "регистрации",
    )


@router.callback_query(F.data.contains("profile_"), Register.profile)
async def get_profile(callback: CallbackQuery, state: FSMContext, username: str) -> None:
    await form_step(
        callback,
        state,
        Register,
        "tableObj",
        "tableObjGlob",
        ["ваш курс", "ваше направление", "ваш профиль", "вашу группу"],
        "Регистрация: Выберете ",
        "регистрации",
    )


@router.callback_query(F.data.contains("group_"), Register.group)
async def get_group(callback: CallbackQuery, state: FSMContext, username: str, db) -> None:
    user_id = callback.from_user.id
    logger.opt(colors=True).debug(f"[<y>{username}</y>]: Get group")
    logger.info(f"User {user_id} selected group, completing registration")

    try:
    state_data = await state.get_data()

    group = list(state_data["tableObj"].keys())[int(callback.data[len("group_") :])]

    async with db.session() as session:
        async with session.begin():
            result: bool = await create_user(
                session=session,
                    user_id=user_id,
                course=state_data["course"],
                direction=state_data["direction"],
                profile=state_data["profile"],
                group=group,
            )
        
    await state.clear()
        
    if result:
            logger.success(
                f"User {user_id} ({username}) successfully registered: "
                f"course={state_data['course']}, direction={state_data['direction']}, "
                f"profile={state_data['profile']}, group={group}"
            )
        await callback.answer("Вы успешно зарегистрированы!")
        from handlers.main_handler import menuCallback

        return await menuCallback(callback=callback, username=username, state=state, db=db, existUser=True)
        else:
            logger.warning(f"User {user_id} ({username}) attempted to register but already exists")
    await callback.answer("Вы уже зарегистрированы!")
    except Exception as e:
        logger.error(f"Error completing registration for user {user_id}: {e}")
        await callback.answer("Произошла ошибка при регистрации. Попробуйте позже.")
        await state.clear()