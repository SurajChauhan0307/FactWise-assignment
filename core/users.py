"""Concrete implementation of :class:`UserBase`."""

from user_base import UserBase

from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.storage import JsonStore
from core.utils import (
    MAX_DISPLAY_NAME_CREATE,
    MAX_DISPLAY_NAME_UPDATE,
    MAX_NAME,
    dumps,
    optional_str,
    optional_timestamp,
    parse_request,
    require_str,
)

__all__ = ["UserService"]


class UserService(UserBase):
    """User management on top of the local file store."""

    def __init__(self, users: JsonStore, teams: JsonStore):
        self._users = users
        self._teams = teams

    # ------------------------------------------------------------- helpers

    def _get_user(self, user_id: str) -> dict:
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError(f"user '{user_id}' not found")
        return user

    # ---------------------------------------------------------------- api

    def create_user(self, request: str) -> str:
        data = parse_request(request, "create_user")
        name = require_str(data, "name", MAX_NAME)
        display_name = optional_str(data, "display_name", MAX_DISPLAY_NAME_CREATE) or name
        if self._users.find_unique("name", name) is not None:
            raise ConflictError(f"user name '{name}' already exists")
        user_id = self._users.insert(
            {
                "name": name,
                "display_name": display_name,
                "creation_time": optional_timestamp(data),
            }
        )
        return dumps({"id": user_id})

    def list_users(self) -> str:
        users = [
            {
                # ``id`` is added to the documented fields so clients can
                # address users that already existed before a restart.
                "id": user["id"],
                "name": user["name"],
                "display_name": user["display_name"],
                "creation_time": user["creation_time"],
            }
            for user in self._users.all()
        ]
        return dumps(users)

    def describe_user(self, request: str) -> str:
        data = parse_request(request, "describe_user")
        user = self._get_user(require_str(data, "id", MAX_NAME))
        # ``display_name`` doubles as the free text description - see README.
        return dumps(
            {
                "id": user["id"],
                "name": user["name"],
                "description": user["display_name"],
                "creation_time": user["creation_time"],
            }
        )

    def update_user(self, request: str) -> str:
        data = parse_request(request, "update_user")
        user_id = require_str(data, "id", MAX_NAME)
        user = self._get_user(user_id)
        patch = data.get("user")
        if patch is None:
            patch = {}
        if not isinstance(patch, dict):
            raise ValidationError("'user' must be an object")

        if patch.get("name") is not None:
            new_name = require_str(patch, "name", MAX_NAME)
            if new_name != user["name"]:
                raise ValidationError("user name cannot be updated")

        display_name = optional_str(patch, "display_name", MAX_DISPLAY_NAME_UPDATE)
        if display_name is not None:
            user["display_name"] = display_name

        self._users.replace(user_id, user)
        return dumps({"id": user_id})

    def get_user_teams(self, request: str) -> str:
        data = parse_request(request, "get_user_teams")
        user_id = require_str(data, "id", MAX_NAME)
        self._get_user(user_id)
        teams = [
            {
                "id": team["id"],
                "name": team["name"],
                "description": team["description"],
                "creation_time": team["creation_time"],
            }
            for team in self._teams.all()
            if user_id in team.get("members", [])
        ]
        return dumps(teams)
