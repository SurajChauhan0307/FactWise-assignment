"""End-to-end tests of the Django HTTP layer (JSON in / JSON out)."""

import json

import pytest
from django.test import Client

from core.service import Database, reset_services


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANNER_DB_DIR", str(tmp_path / "db"))
    monkeypatch.setenv("PLANNER_OUT_DIR", str(tmp_path / "out"))
    reset_services()
    yield Client()
    reset_services()


def post(client, path, body=None):
    return client.post(path, data=json.dumps(body or {}), content_type="application/json")


def put(client, path, body=None):
    return client.put(path, data=json.dumps(body or {}), content_type="application/json")


def delete(client, path, body=None):
    return client.delete(path, data=json.dumps(body or {}), content_type="application/json")


def body(response):
    return json.loads(response.content)


@pytest.fixture()
def world(client):
    """A tiny world: two users, one team, one board, one task."""
    alice = body(post(client, "/api/users/", {"name": "alice", "display_name": "Alice"}))
    bob = body(post(client, "/api/users/", {"name": "bob"}))
    team = body(post(client, "/api/teams/", {"name": "crew", "admin": bob["id"]}))
    post(client, f"/api/teams/{team['id']}/members/", {"users": [alice["id"]]})
    board = body(post(client, "/api/boards/", {"name": "sprint-1", "team_id": team["id"]}))
    task = body(
        post(
            client,
            f"/api/boards/{board['id']}/tasks/",
            {"title": "design", "user_id": alice["id"], "description": "sketch"},
        )
    )
    return {"alice": alice["id"], "bob": bob["id"], "team": team["id"], "board": board["id"], "task": task["id"]}


class TestHttpHappyPath:
    def test_api_root_lists_endpoints(self, client):
        response = client.get("/api/")
        assert response.status_code == 200
        assert response["Content-Type"] == "application/json"
        assert "create_user" in body(response)["endpoints"].values()

    def test_full_workflow(self, client, world, tmp_path):
        assert body(client.get("/api/users/"))[0]["name"] == "alice"
        assert body(client.get(f"/api/users/{world['alice']}/"))["name"] == "alice"
        members = [u["name"] for u in body(client.get(f"/api/teams/{world['team']}/members/"))]
        assert set(members) == {"alice", "bob"}
        assert body(client.get(f"/api/users/{world['alice']}/teams/"))[0]["name"] == "crew"
        assert body(client.get(f"/api/teams/{world['team']}/boards/"))[0]["name"] == "sprint-1"

        put(client, f"/api/tasks/{world['task']}/status/", {"status": "IN_PROGRESS"})
        put(client, f"/api/tasks/{world['task']}/status/", {"status": "COMPLETE"})
        assert post(client, f"/api/boards/{world['board']}/close/").status_code == 200
        assert body(client.get(f"/api/teams/{world['team']}/boards/")) == []

        exported = body(client.get(f"/api/boards/{world['board']}/export/"))
        assert (tmp_path / "out" / exported["out_file"]).exists()

    def test_update_user_and_team(self, client, world):
        assert put(client, f"/api/users/{world['alice']}/", {"user": {"display_name": "Al"}}).status_code == 200
        assert "Al" in client.get(f"/api/users/{world['alice']}/").content.decode()
        response = put(client, f"/api/teams/{world['team']}/", {"team": {"description": "new"}})
        assert body(response)["id"] == world["team"]
        assert "new" in client.get(f"/api/teams/{world['team']}/").content.decode()

    def test_remove_member(self, client, world):
        response = delete(client, f"/api/teams/{world['team']}/members/", {"users": [world["alice"]]})
        assert response.status_code == 200
        names = [u["name"] for u in body(client.get(f"/api/teams/{world['team']}/members/"))]
        assert "alice" not in names


class TestHttpErrors:
    def test_malformed_json_body(self, client):
        response = client.post("/api/users/", data="not-json", content_type="application/json")
        assert response.status_code == 400
        assert body(response)["error"]["type"] == "ValidationError"

    def test_conflict_maps_to_409(self, client):
        post(client, "/api/users/", {"name": "alice"})
        response = post(client, "/api/users/", {"name": "alice"})
        assert response.status_code == 409
        assert body(response)["error"]["type"] == "ConflictError"

    def test_not_found_maps_to_404(self, client):
        assert client.get("/api/users/999/").status_code == 404
        assert client.get("/api/teams/999/boards/").status_code == 404

    def test_validation_maps_to_400(self, client):
        response = post(client, "/api/users/", {"name": "a" * 65})
        assert response.status_code == 400
        assert "64" in body(response)["error"]["message"]

    def test_method_not_allowed_maps_to_405(self, client):
        assert post(client, "/api/users/999/").status_code == 405
        assert put(client, "/api/users/").status_code == 405

    def test_close_board_with_open_task(self, client, world):
        response = post(client, f"/api/boards/{world['board']}/close/")
        assert response.status_code == 400
        assert "not COMPLETE" in body(response)["error"]["message"]

    def test_empty_body_is_accepted_for_get(self, client):
        assert client.get("/api/users/").status_code == 200
        assert client.get("/api/teams/").status_code == 200


class TestHttpIsolation:
    def test_separate_databases(self, tmp_path, monkeypatch):
        monkeypatch.setenv("PLANNER_DB_DIR", str(tmp_path / "a"))
        monkeypatch.setenv("PLANNER_OUT_DIR", str(tmp_path / "a"))
        reset_services()
        first = Client()
        assert post(first, "/api/users/", {"name": "alice"}).status_code == 200

        monkeypatch.setenv("PLANNER_DB_DIR", str(tmp_path / "b"))
        monkeypatch.setenv("PLANNER_OUT_DIR", str(tmp_path / "b"))
        reset_services()
        second = Client()
        assert body(second.get("/api/users/")) == []
        reset_services()

    def test_services_can_be_built_directly(self, tmp_path):
        db = Database(db_dir=tmp_path / "db", out_dir=tmp_path / "out")
        result = json.loads(db.user_service.create_user(json.dumps({"name": "solo"})))
        assert result["id"]
