"""Small helpers shared by all services: JSON parsing, field validation,
length limits and timestamp handling."""

import json
from datetime import datetime, timezone

from core.exceptions import ValidationError

MAX_NAME = 64
MAX_DISPLAY_NAME_CREATE = 64
MAX_DISPLAY_NAME_UPDATE = 128
MAX_DESCRIPTION = 128
MAX_TIMESTAMP = 64
MAX_TEAM_MEMBERS = 50

BOARD_STATUSES = ("OPEN", "CLOSED")
TASK_STATUSES = ("OPEN", "IN_PROGRESS", "COMPLETE")

__all__ = [
    "MAX_NAME",
    "MAX_DISPLAY_NAME_CREATE",
    "MAX_DISPLAY_NAME_UPDATE",
    "MAX_DESCRIPTION",
    "MAX_TIMESTAMP",
    "MAX_TEAM_MEMBERS",
    "BOARD_STATUSES",
    "TASK_STATUSES",
    "dumps",
    "parse_request",
    "require_str",
    "optional_str",
    "optional_timestamp",
    "require_list_of_ids",
    "now_iso",
]


def dumps(obj) -> str:
    """Serialise a response payload to a JSON string."""
    return json.dumps(obj, separators=(",", ":"))


def now_iso() -> str:
    """Current UTC time, ISO-8601 with second precision, e.g. ``2026-10-23T09:15:00Z``."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_request(request, context: str = "request") -> dict:
    """Parse the JSON-string request payload every public API receives."""
    if not isinstance(request, str):
        raise ValidationError(f"{context} must be a JSON string")
    try:
        data = json.loads(request)
    except (json.JSONDecodeError, ValueError) as exc:
        raise ValidationError(f"{context} is not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise ValidationError(f"{context} must be a JSON object")
    return data


def require_str(data: dict, key: str, max_len: int) -> str:
    """Required, non-empty, at most ``max_len`` characters (whitespace trimmed)."""
    if key not in data or data[key] is None:
        raise ValidationError(f"'{key}' is required")
    value = data[key]
    if not isinstance(value, str):
        raise ValidationError(f"'{key}' must be a string")
    value = value.strip()
    if not value:
        raise ValidationError(f"'{key}' must not be empty")
    if len(value) > max_len:
        raise ValidationError(f"'{key}' must be at most {max_len} characters")
    return value


def optional_str(data: dict, key: str, max_len: int):
    """Optional variant of :func:`require_str`; ``None`` when absent."""
    if key not in data or data[key] is None:
        return None
    return require_str(data, key, max_len)


def optional_timestamp(data: dict, key: str = "creation_time") -> str:
    """Client supplied timestamp if present, otherwise the current UTC time."""
    value = optional_str(data, key, MAX_TIMESTAMP)
    return value or now_iso()


def require_list_of_ids(data: dict, key: str) -> list:
    """Required list of non-empty id strings."""
    if key not in data or data[key] is None:
        raise ValidationError(f"'{key}' is required")
    value = data[key]
    if not isinstance(value, list):
        raise ValidationError(f"'{key}' must be a list of ids")
    cleaned = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValidationError(f"'{key}' must contain only non-empty strings")
        cleaned.append(item.strip())
    return cleaned
