import secrets
import string

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.session import Session

# Unambiguous alphabet (no 0/O, 1/I) for codes patrons type in by hand.
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _random_code(length: int = 6) -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(length))


async def generate_unique_code(db: AsyncSession) -> str:
    for _ in range(10):
        code = _random_code()
        exists = await db.execute(
            select(Session.id).where(Session.join_code == code)
        )
        if exists.scalar_one_or_none() is None:
            return code
    raise HTTPException(  # pragma: no cover — astronomically unlikely
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Could not allocate a unique session code",
    )


async def create_session(
    db: AsyncSession, *, dj_id: int, name: str, venue_name: str
) -> Session:
    session = Session(
        name=name,
        venue_name=venue_name,
        dj_id=dj_id,
        join_code=await generate_unique_code(db),
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


async def get_by_code(db: AsyncSession, code: str) -> Session | None:
    result = await db.execute(
        select(Session).where(Session.join_code == code.upper())
    )
    return result.scalar_one_or_none()


async def get_by_code_or_404(db: AsyncSession, code: str) -> Session:
    session = await get_by_code(db, code)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Session not found"
        )
    return session
