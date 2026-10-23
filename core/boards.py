"""Concrete implementation of :class:`ProjectBoardBase`."""

import os
import re
from pathlib import Path

from project_board_base import ProjectBoardBase

from core.exceptions import ConflictError, NotFoundError, ValidationError
from core.render import render_board
from core.storage import JsonStore
from core.utils import (
    MAX_DESCRIPTION,
    MAX_NAME,
    TASK_STATUSES,
    dumps,
    now_iso,
    optional_str,
    optional_timestamp,
    parse_request,
    require_str,
)

BASE_DIR = Path(__file__).resolve().parent.parent
__all__ = ["ProjectBoardService"]

_STATUSES = frozenset(TASK_STATUSES)


class ProjectBoardService(ProjectBoardBase):
    """Board + task management on top of the local file store."""

    def __init__(self, boards: JsonStore, tasks: JsonStore, teams: JsonStore, users: JsonStore, out_dir=None):
        self._boards = boards
        self._tasks = tasks
        self._teams = teams
        self._users = users
        self._out_dir = Path(out_dir or os.environ.get("PLANNER_OUT_DIR") or BASE_DIR / "out")

    # ------------------------------------------------------------- helpers

    def _get_board(self, board_id: str) -> dict:
        board = self._boards.get(board_id)
        if board is None:
            raise NotFoundError(f"board '{board_id}' not found")
        return board

    def _get_team(self, team_id: str) -> dict:
        team = self._teams.get(team_id)
        if team is None:
            raise NotFoundError(f"team '{team_id}' not found")
        return team

    def _tasks_of(self, board_id: str) -> list:
        return [t for t in self._tasks.all() if t["board_id"] == board_id]

    # ---------------------------------------------------------------- api

    def create_board(self, request: str) -> str:
        data = parse_request(request, "create_board")
        name = require_str(data, "name", MAX_NAME)
        description = optional_str(data, "description", MAX_DESCRIPTION) or ""
        team_id = require_str(data, "team_id", MAX_NAME)
        self._get_team(team_id)
        if self._boards.find_unique("team_name", (team_id, name)) is not None:
            raise ConflictError(f"board '{name}' already exists for team '{team_id}'")
        board_id = self._boards.insert(
            {
                "name": name,
                "description": description,
                "team_id": team_id,
                "status": "OPEN",
                "creation_time": optional_timestamp(data),
                "end_time": None,
            }
        )
        return dumps({"id": board_id})

    def close_board(self, request: str) -> str:
        data = parse_request(request, "close_board")
        board_id = require_str(data, "id", MAX_NAME)
        board = self._get_board(board_id)
        if board["status"] == "CLOSED":
            raise ValidationError(f"board '{board_id}' is already closed")
        incomplete = [t for t in self._tasks_of(board_id) if t["status"] != "COMPLETE"]
        if incomplete:
            raise ValidationError(
                f"cannot close board '{board_id}': {len(incomplete)} task(s) are not COMPLETE"
            )
        board["status"] = "CLOSED"
        board["end_time"] = now_iso()
        self._boards.replace(board_id, board)
        return dumps({"id": board_id})

    def add_task(self, request: str) -> str:
        data = parse_request(request, "add_task")
        # The docstring omits the board identifier; ``board_id`` is required
        # to know where the task lives (see README).
        board_id = require_str(data, "board_id", MAX_NAME)
        title = require_str(data, "title", MAX_NAME)
        description = optional_str(data, "description", MAX_DESCRIPTION) or ""
        user_id = require_str(data, "user_id", MAX_NAME)
        if self._users.get(user_id) is None:
            raise NotFoundError(f"user '{user_id}' not found")
        board = self._get_board(board_id)
        if board["status"] != "OPEN":
            raise ValidationError(f"tasks can only be added to an OPEN board (board '{board_id}' is {board['status']})")
        if self._tasks.find_unique("board_title", (board_id, title)) is not None:
            raise ConflictError(f"task '{title}' already exists on board '{board_id}'")
        task_id = self._tasks.insert(
            {
                "board_id": board_id,
                "title": title,
                "description": description,
                "user_id": user_id,
                "status": "OPEN",
                "creation_time": optional_timestamp(data),
            }
        )
        return dumps({"id": task_id})

    def update_task_status(self, request: str) -> str:
        data = parse_request(request, "update_task_status")
        task_id = require_str(data, "id", MAX_NAME)
        status = require_str(data, "status", 32).upper()
        if status not in _STATUSES:
            raise ValidationError(
                f"invalid status '{status}', expected one of {', '.join(TASK_STATUSES)}"
            )
        task = self._tasks.get(task_id)
        if task is None:
            raise NotFoundError(f"task '{task_id}' not found")
        board = self._get_board(task["board_id"])
        if board["status"] != "OPEN":
            raise ValidationError(f"tasks on a {board['status']} board cannot be updated")
        task["status"] = status
        self._tasks.replace(task_id, task)
        return dumps({"id": task_id, "status": status})

    def list_boards(self, request: str) -> str:
        data = parse_request(request, "list_boards")
        team_id = require_str(data, "id", MAX_NAME)
        self._get_team(team_id)
        boards = [
            {"id": b["id"], "name": b["name"]}
            for b in self._boards.all()
            if b["team_id"] == team_id and b["status"] == "OPEN"
        ]
        return dumps(boards)

    def export_board(self, request: str) -> str:
        data = parse_request(request, "export_board")
        board_id = require_str(data, "id", MAX_NAME)
        board = self._get_board(board_id)
        team = self._get_team(board["team_id"])
        tasks = self._tasks_of(board_id)
        users_by_id = {u["id"]: u for u in self._users.all()}
        content = render_board(board, tasks, team, users_by_id, now_iso())

        slug = re.sub(r"[^a-z0-9]+", "-", board["name"].lower()).strip("-")[:40] or "board"
        self._out_dir.mkdir(parents=True, exist_ok=True)
        file_name = f"board_{board['id']}_{slug}.txt"
        (self._out_dir / file_name).write_text(content, encoding="utf-8")
        return dumps({"out_file": file_name, "path": f"out/{file_name}"})
