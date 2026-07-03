from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.realtime import manager
from app.models.enums import ACTIVE_STATUSES, REQUEST_TRANSITIONS, RequestStatus
from app.models.request import SongRequest
from app.models.session import Session
from app.models.user import User
from app.models.vote import Vote


async def build_queue(
    db: AsyncSession,
    *,
    session: Session,
    current_user_id: int | None = None,
    include_all: bool = False,
) -> list[dict]:
    """Return the ranked queue as JSON-ready dicts (votes desc, then oldest first)."""
    vote_count = (
        select(func.count(Vote.id))
        .where(Vote.request_id == SongRequest.id)
        .correlate(SongRequest)
        .scalar_subquery()
        .label("vote_count")
    )

    stmt = (
        select(SongRequest, User.display_name, vote_count)
        .join(User, User.id == SongRequest.requester_id)
        .where(SongRequest.session_id == session.id)
    )
    if not include_all:
        stmt = stmt.where(SongRequest.status.in_(ACTIVE_STATUSES))
    stmt = stmt.order_by(vote_count.desc(), SongRequest.created_at.asc())

    rows = (await db.execute(stmt)).all()

    voted_ids: set[int] = set()
    if current_user_id is not None and rows:
        request_ids = [req.id for req, _, _ in rows]
        result = await db.execute(
            select(Vote.request_id).where(
                Vote.user_id == current_user_id,
                Vote.request_id.in_(request_ids),
            )
        )
        voted_ids = set(result.scalars().all())

    return [
        {
            "id": req.id,
            "title": req.title,
            "artist": req.artist,
            "note": req.note,
            "status": req.status.value,
            "requester_id": req.requester_id,
            "requester_name": display_name,
            "vote_count": count,
            "has_voted": req.id in voted_ids,
            "created_at": req.created_at.isoformat(),
        }
        for req, display_name, count in rows
    ]


async def broadcast_queue(db: AsyncSession, session: Session) -> None:
    """Push the current (user-agnostic) queue to all WebSocket watchers."""
    queue = await build_queue(db, session=session, current_user_id=None)
    await manager.broadcast(
        session.join_code,
        {"type": "queue_update", "session_code": session.join_code, "queue": queue},
    )


async def create_request(
    db: AsyncSession,
    *,
    session: Session,
    requester_id: int,
    title: str,
    artist: str,
    note: str | None,
) -> SongRequest:
    if not session.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This session is closed and no longer taking requests",
        )
    req = SongRequest(
        session_id=session.id,
        requester_id=requester_id,
        title=title,
        artist=artist,
        note=note,
    )
    db.add(req)
    await db.commit()
    await db.refresh(req)
    await broadcast_queue(db, session)
    return req


async def get_request_or_404(db: AsyncSession, request_id: int) -> SongRequest:
    req = await db.get(SongRequest, request_id)
    if req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Song request not found"
        )
    return req


async def add_vote(
    db: AsyncSession, *, request: SongRequest, user_id: int
) -> int:
    """Register an upvote. Returns the new vote total. 409 if already voted."""
    db.add(Vote(request_id=request.id, user_id=user_id))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already voted for this song",
        )
    session = await db.get(Session, request.session_id)
    if session is not None:
        await broadcast_queue(db, session)
    return await _vote_total(db, request.id)


async def remove_vote(
    db: AsyncSession, *, request: SongRequest, user_id: int
) -> int:
    result = await db.execute(
        select(Vote).where(
            Vote.request_id == request.id, Vote.user_id == user_id
        )
    )
    vote = result.scalar_one_or_none()
    if vote is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You have not voted for this song",
        )
    await db.delete(vote)
    await db.commit()
    session = await db.get(Session, request.session_id)
    if session is not None:
        await broadcast_queue(db, session)
    return await _vote_total(db, request.id)


async def update_status(
    db: AsyncSession, *, request: SongRequest, new_status: RequestStatus
) -> SongRequest:
    allowed = REQUEST_TRANSITIONS[request.status]
    if new_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Illegal transition {request.status.value} -> {new_status.value}. "
                f"Allowed: {sorted(s.value for s in allowed) or 'none (terminal)'}"
            ),
        )
    request.status = new_status
    await db.commit()
    await db.refresh(request)
    session = await db.get(Session, request.session_id)
    if session is not None:
        await broadcast_queue(db, session)
    return request


async def _vote_total(db: AsyncSession, request_id: int) -> int:
    result = await db.execute(
        select(func.count(Vote.id)).where(Vote.request_id == request_id)
    )
    return int(result.scalar_one())
