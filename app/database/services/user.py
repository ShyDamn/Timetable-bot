from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.user import User
from .exceptions import (
    DatabaseError,
    UserAlreadyExistsError,
    UserNotFoundError,
)


async def is_registered(session: AsyncSession, id: int) -> bool:
    return (await get_user_by_id(session, id)) is not None


async def get_user_by_id(
    session: AsyncSession,
    id: int,
) -> User | None:
    """
    Returns user by tg-id

    Args:
        session: An `AsyncSession` object
        id: A telegram ID
        
    Returns:
        `User` or `None` if not found
        
    Raises:
        DatabaseError: If database operation failed
    """
    from loguru import logger

    try:
    stmt = select(User).where(User.id == id)
    result = await session.execute(stmt)
    return result.scalars().first()
    except Exception as e:
        logger.error(f"Error getting user {id}: {e}")
        raise DatabaseError(f"Failed to get user: {e}") from e


async def create_user(session: AsyncSession, user_id: int, course: str, direction: str, profile: str, group: str) -> bool:
    """
    Creates `User` object
    
    Args:
        session: An `AsyncSession` object
        user_id: A telegram-id
        course: Course name
        direction: Direction name
        profile: Profile name
        group: Group name
        
    Returns:
        True if user was created, False otherwise
        
    Raises:
        UserAlreadyExistsError: If user already exists
        DatabaseError: If database operation failed
    """
    from loguru import logger

    try:
    existed_user = await is_registered(session, user_id)

    if existed_user:
            raise UserAlreadyExistsError(f"User with id {user_id} already exists")

    obj = User(
        id=user_id,
        course=course,
        direction=direction,
        profile=profile,
        group=group,
        send_notifications=True,
    )
    session.add(obj)
    await session.flush()
    await session.refresh(obj)

    return True
    except UserAlreadyExistsError:
        raise
    except Exception as e:
        logger.error(f"Error creating user {user_id}: {e}")
        raise DatabaseError(f"Failed to create user: {e}") from e


async def delete_user(session: AsyncSession, user_id: int) -> bool:
    """
    Deletes `User` object

    Args:
        session: An `AsyncSession` object
        user_id: User ID
        
    Returns:
        True if user was deleted, False if not found
        
    Raises:
        DatabaseError: If database operation failed
    """
    from loguru import logger

    try:
    if not (await is_registered(session, user_id)):
        return False

    stmt = delete(User).where(User.id == user_id)
    await session.execute(stmt)
    return True
    except Exception as e:
        logger.error(f"Error deleting user {user_id}: {e}")
        raise DatabaseError(f"Failed to delete user: {e}") from e


async def get_users_for_notify(session: AsyncSession) -> list[User]:
    """
    Get `User` objects for notification
    :param session: An `AsyncSession` object
    :return: `List[User]`
    """

    stmt = select(User).where(User.send_notifications)

    result = await session.execute(stmt)
    return result.scalars().all()


async def switch_notify_for_user(session: AsyncSession, user_id: int) -> bool:
    """
    Function to toggle the boolean notify parameter for `User`.

    :param session: An `AsyncSession` object
    :param user_id: User ID
    :return: `bool` indicating whether the user was found and the notify parameter was successfully toggled
    """
    from loguru import logger

    try:
        # Сначала получаем текущее значение
        user = await get_user_by_id(session, user_id)
        if user is None:
            return False
        
        # Инвертируем значение
        new_value = not user.send_notifications

    stmt = (
        update(User)
        .where(User.id == user_id)
            .values(send_notifications=new_value)
    )
        await session.execute(stmt)
    await session.commit()

    return True
    except Exception as e:
        logger.error(f"Error toggling notifications for user {user_id}: {e}")
        await session.rollback()
        return False