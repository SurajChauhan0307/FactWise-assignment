"""Domain errors raised by the planner services.

Every invalid input or state violation raises one of these. The Django HTTP
layer maps them onto HTTP status codes (see ``api/views.py``).
"""

__all__ = ["PlannerError", "ValidationError", "NotFoundError", "ConflictError"]


class PlannerError(Exception):
    """Base class for all planner errors."""

    status = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class ValidationError(PlannerError):
    """Bad/malformed input, failed constraint (length, enum, cap, ...)."""

    status = 400


class NotFoundError(PlannerError, LookupError, ValueError):
    """Referenced entity (user, team, board, task) does not exist."""

    status = 404


class ConflictError(PlannerError, ValueError):
    """Uniqueness violation (duplicate user / team / board / task name)."""

    status = 409
