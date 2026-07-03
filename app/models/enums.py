import enum


class UserRole(str, enum.Enum):
    DJ = "dj"
    PATRON = "patron"


class RequestStatus(str, enum.Enum):
    PENDING = "pending"      # just submitted by a patron
    QUEUED = "queued"        # DJ accepted it into the set
    PLAYING = "playing"      # currently on the decks
    PLAYED = "played"        # finished
    REJECTED = "rejected"    # DJ declined it


# Statuses that make up the "live queue" a patron sees.
ACTIVE_STATUSES = (
    RequestStatus.PENDING,
    RequestStatus.QUEUED,
    RequestStatus.PLAYING,
)

# Legal DJ-driven status changes.
REQUEST_TRANSITIONS: dict[RequestStatus, set[RequestStatus]] = {
    RequestStatus.PENDING: {RequestStatus.QUEUED, RequestStatus.REJECTED},
    RequestStatus.QUEUED: {RequestStatus.PLAYING, RequestStatus.REJECTED},
    RequestStatus.PLAYING: {RequestStatus.PLAYED},
    RequestStatus.PLAYED: set(),
    RequestStatus.REJECTED: set(),
}
