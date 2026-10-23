"""Composition root: builds the stores/services and exposes lazy singletons.

The HTTP layer (``api.views``) talks to these singletons; tests may build an
isolated :class:`Database` on a temporary directory instead.
"""

import os
import threading
from pathlib import Path

from core.boards import ProjectBoardService
from core.storage import JsonStore
from core.teams import TeamService
from core.users import UserService

BASE_DIR = Path(__file__).resolve().parent.parent
__all__ = [
    "Database",
    "get_database",
    "get_user_service",
    "get_team_service",
    "get_board_service",
    "reset_services",
]


class Database:
    """All collections + services backed by one directory of JSON files."""

    def __init__(self, db_dir=None, out_dir=None):
        db_dir = Path(db_dir or os.environ.get("PLANNER_DB_DIR") or BASE_DIR / "db")
        db_dir.mkdir(parents=True, exist_ok=True)
        self.users = JsonStore(
            db_dir / "users.json",
            unique_keys=(("name", lambda r: r.get("name")),),
        )
        self.teams = JsonStore(
            db_dir / "teams.json",
            unique_keys=(("name", lambda r: r.get("name")),),
        )
        self.boards = JsonStore(
            db_dir / "boards.json",
            unique_keys=(("team_name", lambda r: (r.get("team_id"), r.get("name"))),),
        )
        self.tasks = JsonStore(
            db_dir / "tasks.json",
            unique_keys=(("board_title", lambda r: (r.get("board_id"), r.get("title"))),),
        )
        self.user_service = UserService(self.users, self.teams)
        self.team_service = TeamService(self.teams, self.users)
        self.board_service = ProjectBoardService(
            self.boards, self.tasks, self.teams, self.users, out_dir=out_dir
        )


_state = {}
_lock = threading.Lock()


def get_database() -> Database:
    db = _state.get("database")
    if db is None:
        with _lock:
            db = _state.setdefault("database", Database())
    return db


def get_user_service() -> UserService:
    return get_database().user_service


def get_team_service() -> TeamService:
    return get_database().team_service


def get_board_service() -> ProjectBoardService:
    return get_database().board_service


def reset_services():
    """Drop the cached singletons (used by tests / management commands)."""
    with _lock:
        _state.clear()
