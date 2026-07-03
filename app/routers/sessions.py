from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.core.deps import CurrentUser, DbSession, require_roles
from app.models.enums import UserRole
from app.models.session import Session
from app.models.user import User
from app.schemas.session import SessionCreate, SessionRead, SessionUpdate
from app.services import session_service

router = APIRouter(prefix="/sessions", tags=["sessions"])

DjOnly = Annotated[User, Depends(require_roles(UserRole.DJ))]


@router.post("", response_model=SessionRead, status_code=status.HTTP_201_CREATED)
async def create_session(
    data: SessionCreate, db: DbSession, dj: DjOnly
) -> Session:
    """DJ opens a new session and gets a short join code to share with the room."""
    return await session_service.create_session(
        db, dj_id=dj.id, name=data.name, venue_name=data.venue_name
    )


@router.get("", response_model=list[SessionRead])
async def list_my_sessions(db: DbSession, dj: DjOnly) -> list[Session]:
    result = await db.execute(
        select(Session)
        .where(Session.dj_id == dj.id)
        .order_by(Session.created_at.desc())
    )
    return list(result.scalars().all())


@router.get("/{code}", response_model=SessionRead)
async def get_session(
    code: str, db: DbSession, _user: CurrentUser
) -> Session:
    """Look up a session by its join code (patrons use this after entering a code)."""
    return await session_service.get_by_code_or_404(db, code)


@router.patch("/{code}", response_model=SessionRead)
async def update_session(
    code: str, data: SessionUpdate, db: DbSession, dj: DjOnly
) -> Session:
    """DJ opens or closes their session."""
    session = await session_service.get_by_code_or_404(db, code)
    if session.dj_id != dj.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only manage your own sessions",
        )
    session.is_active = data.is_active
    session.ended_at = None if data.is_active else datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(session)
    return session
