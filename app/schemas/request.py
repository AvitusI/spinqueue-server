from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import RequestStatus


class SongRequestCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    artist: str = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=300)


class SongRequestStatusUpdate(BaseModel):
    status: RequestStatus


class QueueItem(BaseModel):
    """A song request as it appears in the live queue."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    artist: str
    note: str | None
    status: RequestStatus
    requester_id: int
    requester_name: str
    vote_count: int
    has_voted: bool
    created_at: datetime
