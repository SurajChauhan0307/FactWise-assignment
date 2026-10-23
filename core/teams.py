"""Concrete implementation of :class:`TeamBase`."""

from team_base import TeamBase

from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.storage import JsonStore
from core.utils import (
    MAX_DESCRIPTION,
    MAX_NAME,
    MAX_TEAM_MEMBERS,
    dumps,
    optional_str,
    optional_timestamp,
    parse_request,
    require_list_of_ids,
    require_str,
)

__all__ = ["TeamService"]


class TeamService(TeamBase):
    """Team management on top of the local file store."""

    def __init__(self, teams: JsonStore, users: JsonStore):
        self._teams = teams
        self._users = users

    # ------------------------------------------------------------- helpers

    def _get_team(self, team_id: str) -> dict:
        team = self._teams.get(team_id)
        if team is None:
            raise NotFoundError(f"team '{team_id}' not found")
        return team

    def _require_user(self, user_id: str) -> str:
        if self._users.get(user_id) is None:
            raise NotFoundError(f"user '{user_id}' not found")
        return user_id

    @staticmethod
    def _team_view(team: dict) -> dict:
        return {
            "id": team["id"],
            "name": team["name"],
            "description": team["description"],
            "creation_time": team["creation_time"],
            "admin": team["admin"],
        }

    # ---------------------------------------------------------------- api

    def create_team(self, request: str) -> str:
        data = parse_request(request, "create_team")
        name = require_str(data, "name", MAX_NAME)
        description = optional_str(data, "description", MAX_DESCRIPTION) or ""
        admin = require_str(data, "admin", MAX_NAME)
        self._require_user(admin)
        if self._teams.find_unique("name", name) is not None:
            raise ConflictError(f"team name '{name}' already exists")
        team_id = self._teams.insert(
            {
                "name": name,
                "description": description,
                "admin": admin,
                "members": [admin],
                "creation_time": optional_timestamp(data),
            }
        )
        return dumps({"id": team_id})

    def list_teams(self) -> str:
        return dumps([self._team_view(team) for team in self._teams.all()])

    def describe_team(self, request: str) -> str:
        data = parse_request(request, "describe_team")
        return dumps(self._team_view(self._get_team(require_str(data, "id", MAX_NAME))))

    def update_team(self, request: str) -> str:
        data = parse_request(request, "update_team")
        team_id = require_str(data, "id", MAX_NAME)
        team = self._get_team(team_id)
        patch = data.get("team")
        if patch is None:
            patch = {}
        if not isinstance(patch, dict):
            raise ValidationError("'team' must be an object")

        if patch.get("name") is not None:
            new_name = require_str(patch, "name", MAX_NAME)
            owner = self._teams.id_for_unique("name", new_name)
            if owner is not None and owner != team_id:
                raise ConflictError(f"team name '{new_name}' already exists")
            team["name"] = new_name

        description = optional_str(patch, "description", MAX_DESCRIPTION)
        if description is not None:
            team["description"] = description

        if patch.get("admin") is not None:
            new_admin = self._require_user(require_str(patch, "admin", MAX_NAME))
            team["admin"] = new_admin
            if new_admin not in team["members"]:
                team["members"].append(new_admin)

        self._teams.replace(team_id, team)
        return dumps({"id": team_id})

    def add_users_to_team(self, request: str) -> str:
        data = parse_request(request, "add_users_to_team")
        team_id = require_str(data, "id", MAX_NAME)
        team = self._get_team(team_id)
        requested = require_list_of_ids(data, "users")

        # Validate everything before mutating anything (all-or-nothing).
        for user_id in requested:
            self._require_user(user_id)

        new_members = [u for u in dict.fromkeys(requested) if u not in team["members"]]
        if len(team["members"]) + len(new_members) > MAX_TEAM_MEMBERS:
            raise ValidationError(
                f"a team can have at most {MAX_TEAM_MEMBERS} members"
            )
        team["members"].extend(new_members)
        self._teams.replace(team_id, team)
        return dumps({"id": team_id})

    def remove_users_from_team(self, request: str) -> str:
        data = parse_request(request, "remove_users_from_team")
        team_id = require_str(data, "id", MAX_NAME)
        team = self._get_team(team_id)
        requested = require_list_of_ids(data, "users")

        for user_id in requested:
            self._require_user(user_id)
            if user_id not in team["members"]:
                raise NotFoundError(f"user '{user_id}' is not a member of team '{team_id}'")
            if user_id == team["admin"]:
                raise ValidationError("the team admin cannot be removed from the team")

        team["members"] = [u for u in team["members"] if u not in set(requested)]
        self._teams.replace(team_id, team)
        return dumps({"id": team_id})

    def list_team_users(self, request: str) -> str:
        data = parse_request(request, "list_team_users")
        team = self._get_team(require_str(data, "id", MAX_NAME))
        members = []
        for user_id in team["members"]:
            user = self._users.get(user_id)
            if user is None:
                continue
            members.append(
                {
                    "id": user_id,
                    "name": user["name"],
                    "display_name": user["display_name"],
                }
            )
        return dumps(members)
