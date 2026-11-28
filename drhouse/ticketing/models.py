"""Ticketing identities, states, and service errors."""

from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    VIEWER = "viewer"
    OPERATOR = "operator"
    SUPERVISOR = "supervisor"


class TicketStatus(StrEnum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"
    ARCHIVED = "ARCHIVED"


class TaskKind(StrEnum):
    DIAGNOSTIC = "DIAGNOSTIC"
    REPAIR = "REPAIR"


class TaskStatus(StrEnum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    DONE = "DONE"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class LinkRole(StrEnum):
    RELATED = "RELATED"
    REQUIRED_REPAIR = "REQUIRED_REPAIR"


class TicketingError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


@dataclass(frozen=True)
class Actor:
    user_id: str
    role: Role
    project_id: str

    def __post_init__(self):
        if any(not isinstance(value, str) or not value.strip()
               for value in (self.user_id, self.project_id)):
            raise TicketingError(400, "INVALID_ACTOR", "User and project are required.")
        try:
            role = Role(self.role)
        except ValueError as exc:
            raise TicketingError(403, "FORBIDDEN", "Unknown ticketing role.") from exc
        object.__setattr__(self, "role", role)
