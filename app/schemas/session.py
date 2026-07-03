from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SessionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    venue_name: str = Field(min_length=1, max_length=160)


class SessionUpdate(BaseModel):
    is_active: bool


class SessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    venue_name: str
    join_code: str
    is_active: bool
    dj_id: int
    created_at: datetime
    ended_at: datetime | None
