from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from app.core.deps import CurrentUser, DbSession
from app.models.enums import UserRole
from app.models.session import Session
from app.schemas.request import (
    QueueItem,
    SongRequestCreate,
    SongRequestStatusUpdate,
)
from app.services import queue_service, session_service

router = APIRouter(tags=["requests"])


class VoteResult(BaseModel):
    request_id: int
    vote_count: int


@router.post(
    "/sessions/{code}/requests",
    response_model=QueueItem,
    status_code=status.HTTP_201_CREATED,
)
async def submit_request(
    code: str,
    data: SongRequestCreate,
    db: DbSession,
    current_user: CurrentUser,
) -> QueueItem:
    """Submit a song request to a live session."""
    session = await session_service.get_by_code_or_404(db, code)
    req = await queue_service.create_request(
        db,
        session=session,
        requester_id=current_user.id,
        title=data.title,
        artist=data.artist,
        note=data.note,
    )
    return QueueItem(
        id=req.id,
        title=req.title,
        artist=req.artist,
        note=req.note,
        status=req.status,
        requester_id=req.requester_id,
        requester_name=current_user.display_name,
        vote_count=0,
        has_voted=False,
        created_at=req.created_at,
    )


@router.get("/sessions/{code}/requests", response_model=list[QueueItem])
async def get_queue(
    code: str,
    db: DbSession,
    current_user: CurrentUser,
    include_all: bool = Query(
        default=False, description="Include played/rejected requests too"
    ),
) -> list[dict]:
    """The live, vote-ranked queue for a session."""
    session = await session_service.get_by_code_or_404(db, code)
    return await queue_service.build_queue(
        db,
        session=session,
        current_user_id=current_user.id,
        include_all=include_all,
    )


@router.post("/requests/{request_id}/vote", response_model=VoteResult)
async def upvote(
    request_id: int, db: DbSession, current_user: CurrentUser
) -> VoteResult:
    req = await queue_service.get_request_or_404(db, request_id)
    total = await queue_service.add_vote(db, request=req, user_id=current_user.id)
    return VoteResult(request_id=request_id, vote_count=total)


@router.delete("/requests/{request_id}/vote", response_model=VoteResult)
async def remove_upvote(
    request_id: int, db: DbSession, current_user: CurrentUser
) -> VoteResult:
    req = await queue_service.get_request_or_404(db, request_id)
    total = await queue_service.remove_vote(db, request=req, user_id=current_user.id)
    return VoteResult(request_id=request_id, vote_count=total)


@router.patch("/requests/{request_id}", response_model=QueueItem)
async def set_request_status(
    request_id: int,
    data: SongRequestStatusUpdate,
    db: DbSession,
    current_user: CurrentUser,
) -> QueueItem:
    """DJ-only: move a request through the queue (queued → playing → played, etc.)."""
    req = await queue_service.get_request_or_404(db, request_id)
    session = await db.get(Session, req.session_id)
    if (
        current_user.role != UserRole.DJ
        or session is None
        or session.dj_id != current_user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the DJ hosting this session can update requests",
        )
    updated = await queue_service.update_status(
        db, request=req, new_status=data.status
    )
    # requester_name + counts for the response
    queue = await queue_service.build_queue(
        db, session=session, current_user_id=current_user.id, include_all=True
    )
    item = next((q for q in queue if q["id"] == updated.id), None)
    if item is None:  # pragma: no cover
        raise HTTPException(status_code=500, detail="Request vanished after update")
    return QueueItem(**item)
