"""Unit tests for the concrete service implementations (no HTTP layer)."""

import json

import pytest

from core import ConflictError, Database, NotFoundError, ValidationError


@pytest.fixture()
def db(tmp_path):
    return Database(db_dir=tmp_path / "db", out_dir=tmp_path / "out")


@pytest.fixture()
def services(db):
    return db.user_service, db.team_service, db.board_service


def call(fn, payload=None):
    if payload is None:
        return json.loads(fn())
    return json.loads(fn(json.dumps(payload)))


def create_user(users, name="alice", **extra):
    return call(users.create_user, {"name": name, **extra})["id"]


def create_team(teams, users, name="crew", admin=None, **extra):
    admin = admin or create_user(users, name=f"admin-of-{name}")
    return call(
        teams.create_team,
        {"name": name, "admin": admin, "description": "team", **extra},
    )["id"]


def create_board(boards, team_id, name="sprint-1", **extra):
    return call(boards.create_board, {"name": name, "team_id": team_id, **extra})["id"]


# ------------------------------------------------------------------- users

class TestUsers:
    def test_create_and_describe(self, services):
        users, _, _ = services
        user_id = create_user(users, "alice", display_name="Alice A")
        described = call(users.describe_user, {"id": user_id})
        assert described["name"] == "alice"
        assert described["description"] == "Alice A"
        assert described["creation_time"]

    def test_create_with_defaults(self, services):
        users, _, _ = services
        user_id = create_user(users, "bob")
        described = call(users.describe_user, {"id": user_id})
        assert described["description"] == "bob"  # display_name defaults to name

    def test_duplicate_name_rejected(self, services):
        users, _, _ = services
        create_user(users, "alice")
        with pytest.raises(ConflictError):
            create_user(users, "alice")

    def test_name_length_limit(self, services):
        users, _, _ = services
        with pytest.raises(ValidationError):
            create_user(users, "a" * 65)
        with pytest.raises(ValidationError):
            create_user(users, "alice", display_name="d" * 65)

    def test_missing_or_empty_name(self, services):
        users, _, _ = services
        with pytest.raises(ValidationError):
            users.create_user(json.dumps({"display_name": "Alice"}))
        with pytest.raises(ValidationError):
            users.create_user(json.dumps({"name": "   "}))
        with pytest.raises(ValidationError):
            users.create_user(json.dumps({"name": None}))

    def test_malformed_requests(self, services):
        users, _, _ = services
        with pytest.raises(ValidationError):
            users.create_user("not-json")
        with pytest.raises(ValidationError):
            users.create_user('["list"]')
        with pytest.raises(ValidationError):
            users.create_user("")

    def test_list_users_shape(self, services):
        users, _, _ = services
        assert call(users.list_users) == []
        create_user(users, "alice", display_name="Alice")
        listing = call(users.list_users)
        assert [u["name"] for u in listing] == ["alice"]
        assert set(listing[0]) == {"id", "name", "display_name", "creation_time"}

    def test_describe_unknown_user(self, services):
        users, _, _ = services
        with pytest.raises(NotFoundError):
            users.describe_user(json.dumps({"id": "999"}))

    def test_update_display_name(self, services):
        users, _, _ = services
        user_id = create_user(users, "alice")
        call(users.update_user, {"id": user_id, "user": {"display_name": "Alice Updated"}})
        assert call(users.describe_user, {"id": user_id})["description"] == "Alice Updated"

    def test_update_display_name_length_limit_is_128(self, services):
        users, _, _ = services
        user_id = create_user(users, "alice")
        call(users.update_user, {"id": user_id, "user": {"display_name": "d" * 128}})
        with pytest.raises(ValidationError):
            call(users.update_user, {"id": user_id, "user": {"display_name": "d" * 129}})

    def test_name_cannot_be_updated(self, services):
        users, _, _ = services
        user_id = create_user(users, "alice")
        with pytest.raises(ValidationError):
            call(users.update_user, {"id": user_id, "user": {"name": "mallory"}})
        # resubmitting the same name is a no-op, not an error
        call(users.update_user, {"id": user_id, "user": {"name": "alice"}})

    def test_get_user_teams(self, services):
        users, teams, _ = services
        alice = create_user(users, "alice")
        bob = create_user(users, "bob")
        carol = create_user(users, "carol")
        team_id = create_team(teams, users, "crew", admin=bob)
        call(teams.add_users_to_team, {"id": team_id, "users": [alice]})
        assert [t["name"] for t in call(users.get_user_teams, {"id": alice})] == ["crew"]
        # the admin is associated with the team even without an explicit membership
        assert [t["name"] for t in call(users.get_user_teams, {"id": bob})] == ["crew"]
        assert call(users.get_user_teams, {"id": carol}) == []


# ------------------------------------------------------------------- teams

class TestTeams:
    def test_create_and_describe(self, services):
        users, teams, _ = services
        admin = create_user(users, "alice")
        team_id = create_team(teams, users, "crew", admin=admin, description="Team crew")
        described = call(teams.describe_team, {"id": team_id})
        assert described["name"] == "crew"
        assert described["admin"] == admin
        assert described["description"] == "Team crew"
        assert described["creation_time"]

    def test_admin_must_exist(self, services):
        users, teams, _ = services
        with pytest.raises(NotFoundError):
            teams.create_team(json.dumps({"name": "crew", "admin": "999"}))

    def test_duplicate_name_rejected(self, services):
        users, teams, _ = services
        create_team(teams, users, "crew")
        with pytest.raises(ConflictError):
            create_team(teams, users, "crew")

    def test_description_length_limit(self, services):
        users, teams, _ = services
        with pytest.raises(ValidationError):
            create_team(teams, users, "crew", description="d" * 129)

    def test_update_team(self, services):
        users, teams, _ = services
        admin = create_user(users, "alice")
        new_admin = create_user(users, "bob")
        team_id = create_team(teams, users, "crew", admin=admin)
        call(
            teams.update_team,
            {"id": team_id, "team": {"name": "renamed", "admin": new_admin, "description": "x"}},
        )
        described = call(teams.describe_team, {"id": team_id})
        assert described["name"] == "renamed"
        assert described["admin"] == new_admin
        assert described["description"] == "x"
        # the new admin automatically becomes a member
        assert new_admin in [u["id"] for u in call(teams.list_team_users, {"id": team_id})]

    def test_update_team_name_uniqueness(self, services):
        users, teams, _ = services
        create_team(teams, users, "alpha")
        beta = create_team(teams, users, "beta")
        with pytest.raises(ConflictError):
            call(teams.update_team, {"id": beta, "team": {"name": "alpha"}})
        # keeping its own name is fine
        call(teams.update_team, {"id": beta, "team": {"name": "beta"}})

    def test_add_users_and_cap(self, services):
        users, teams, _ = services
        team_id = create_team(teams, users, "crew")  # admin already counts as 1 member
        extra = [create_user(users, f"u{i}") for i in range(49)]
        call(teams.add_users_to_team, {"id": team_id, "users": extra})
        assert len(call(teams.list_team_users, {"id": team_id})) == 50
        one_more = create_user(users, "u50")
        with pytest.raises(ValidationError):
            call(teams.add_users_to_team, {"id": team_id, "users": [one_more]})

    def test_add_users_is_all_or_nothing(self, services):
        users, teams, _ = services
        team_id = create_team(teams, users, "crew")
        known = create_user(users, "alice")
        before = call(teams.list_team_users, {"id": team_id})
        with pytest.raises(NotFoundError):
            call(teams.add_users_to_team, {"id": team_id, "users": [known, "999"]})
        assert call(teams.list_team_users, {"id": team_id}) == before

    def test_add_users_idempotent(self, services):
        users, teams, _ = services
        admin = create_user(users, "alice")
        team_id = create_team(teams, users, "crew", admin=admin)
        call(teams.add_users_to_team, {"id": team_id, "users": [admin, admin]})
        assert len(call(teams.list_team_users, {"id": team_id})) == 1

    def test_remove_users(self, services):
        users, teams, _ = services
        admin = create_user(users, "alice")
        team_id = create_team(teams, users, "crew", admin=admin)
        bob = create_user(users, "bob")
        call(teams.add_users_to_team, {"id": team_id, "users": [bob]})
        call(teams.remove_users_from_team, {"id": team_id, "users": [bob]})
        assert [u["name"] for u in call(teams.list_team_users, {"id": team_id})] == ["alice"]
        with pytest.raises(NotFoundError):
            call(teams.remove_users_from_team, {"id": team_id, "users": [bob]})

    def test_admin_cannot_be_removed(self, services):
        users, teams, _ = services
        admin = create_user(users, "alice")
        team_id = create_team(teams, users, "crew", admin=admin)
        with pytest.raises(ValidationError):
            call(teams.remove_users_from_team, {"id": team_id, "users": [admin]})

    def test_list_and_describe_unknown_team(self, services):
        users, teams, _ = services
        assert call(teams.list_teams) == []
        with pytest.raises(NotFoundError):
            teams.describe_team(json.dumps({"id": "999"}))


# ------------------------------------------------------------------ boards

class TestBoards:
    @pytest.fixture()
    def ctx(self, services):
        users, teams, boards = services
        admin = create_user(users, "alice")
        team_id = create_team(teams, users, "crew", admin=admin)
        return users, teams, boards, admin, team_id

    def test_create_and_list_boards(self, ctx):
        users, teams, boards, _, team_id = ctx
        board_id = create_board(boards, team_id, "sprint-1")
        listing = call(boards.list_boards, {"id": team_id})
        assert listing == [{"id": board_id, "name": "sprint-1"}]

    def test_board_name_unique_per_team(self, ctx):
        users, teams, boards, _, team_id = ctx
        create_board(boards, team_id, "sprint-1")
        with pytest.raises(ConflictError):
            create_board(boards, team_id, "sprint-1")
        other_team = create_team(teams, users, "other")
        # the same board name in a different team is allowed
        create_board(boards, other_team, "sprint-1")

    def test_unknown_team_rejected(self, ctx):
        users, teams, boards, _, _ = ctx
        with pytest.raises(NotFoundError):
            boards.create_board(json.dumps({"name": "b", "team_id": "999"}))

    def test_name_and_description_limits(self, ctx):
        users, teams, boards, _, team_id = ctx
        with pytest.raises(ValidationError):
            create_board(boards, team_id, "n" * 65)
        with pytest.raises(ValidationError):
            create_board(boards, team_id, "ok", description="d" * 129)

    def test_add_task_lifecycle(self, ctx):
        users, teams, boards, admin, team_id = ctx
        board_id = create_board(boards, team_id)
        task = call(
            boards.add_task,
            {"board_id": board_id, "title": "design", "user_id": admin, "description": "sketch"},
        )["id"]
        call(boards.update_task_status, {"id": task, "status": "IN_PROGRESS"})
        call(boards.update_task_status, {"id": task, "status": "COMPLETE"})
        call(boards.close_board, {"id": board_id})
        assert call(boards.list_boards, {"id": team_id}) == []  # closed boards drop out

    def test_task_title_unique_per_board(self, ctx):
        users, teams, boards, admin, team_id = ctx
        board_id = create_board(boards, team_id)
        payload = {"board_id": board_id, "title": "design", "user_id": admin}
        call(boards.add_task, payload)
        with pytest.raises(ConflictError):
            call(boards.add_task, payload)

    def test_add_task_validation(self, ctx):
        users, teams, boards, admin, team_id = ctx
        board_id = create_board(boards, team_id)
        with pytest.raises(ValidationError):  # board_id is mandatory
            call(boards.add_task, {"title": "t", "user_id": admin})
        with pytest.raises(NotFoundError):  # unknown assignee
            call(boards.add_task, {"board_id": board_id, "title": "t", "user_id": "999"})
        with pytest.raises(NotFoundError):  # unknown board
            call(boards.add_task, {"board_id": "999", "title": "t", "user_id": admin})

    def test_invalid_task_status(self, ctx):
        users, teams, boards, admin, team_id = ctx
        board_id = create_board(boards, team_id)
        task = call(
            boards.add_task, {"board_id": board_id, "title": "t", "user_id": admin}
        )["id"]
        with pytest.raises(ValidationError):
            call(boards.update_task_status, {"id": task, "status": "DONE"})

    def test_close_board_requires_complete_tasks(self, ctx):
        users, teams, boards, admin, team_id = ctx
        board_id = create_board(boards, team_id)
        task = call(
            boards.add_task, {"board_id": board_id, "title": "t", "user_id": admin}
        )["id"]
        with pytest.raises(ValidationError):
            boards.close_board(json.dumps({"id": board_id}))
        call(boards.update_task_status, {"id": task, "status": "COMPLETE"})
        call(boards.close_board, {"id": board_id})
        with pytest.raises(ValidationError):  # already closed
            boards.close_board(json.dumps({"id": board_id}))

    def test_no_updates_on_closed_board(self, ctx):
        users, teams, boards, admin, team_id = ctx
        board_id = create_board(boards, team_id)
        task = call(
            boards.add_task, {"board_id": board_id, "title": "t", "user_id": admin}
        )["id"]
        call(boards.update_task_status, {"id": task, "status": "COMPLETE"})
        call(boards.close_board, {"id": board_id})
        with pytest.raises(ValidationError):
            call(boards.update_task_status, {"id": task, "status": "OPEN"})
        with pytest.raises(ValidationError):
            call(
                boards.add_task,
                {"board_id": board_id, "title": "t2", "user_id": admin},
            )

    def test_export_board(self, ctx, tmp_path):
        users, teams, boards, admin, team_id = ctx
        board_id = create_board(boards, team_id, "Sprint 1!")
        call(
            boards.add_task,
            {"board_id": board_id, "title": "design", "user_id": admin, "description": "sketch"},
        )
        result = call(boards.export_board, {"id": board_id})
        exported = tmp_path / "out" / result["out_file"]
        assert exported.exists()
        content = exported.read_text(encoding="utf-8")
        assert "Sprint 1!" in content
        assert "design" in content
        assert "alice" in content
        with pytest.raises(NotFoundError):
            boards.export_board(json.dumps({"id": "999"}))

    def test_persistence_across_instances(self, tmp_path):
        first = Database(db_dir=tmp_path / "db", out_dir=tmp_path / "out")
        user_id = create_user(first.user_service, "alice")
        team_id = create_team(first.team_service, first.user_service, "crew", admin=user_id)

        second = Database(db_dir=tmp_path / "db", out_dir=tmp_path / "out")
        assert [t["name"] for t in call(second.team_service.list_teams)] == ["crew"]
        assert call(second.user_service.describe_user, {"id": user_id})["name"] == "alice"
