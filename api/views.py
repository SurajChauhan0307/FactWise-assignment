"""HTTP layer.

Thin adapters: every view turns the incoming request into the JSON string the
underlying service expects, delegates, and returns the service's JSON string.
Domain errors are mapped onto HTTP status codes:

* ``ValidationError`` -> 400
* ``NotFoundError``  -> 404
* ``ConflictError``  -> 409
* wrong HTTP method   -> 405
"""

import json

from django.http import HttpResponse
from django.views.decorators.http import require_http_methods

from core.exceptions import PlannerError, ValidationError
from core.service import get_board_service, get_team_service, get_user_service
from core.utils import now_iso


# --------------------------------------------------------------- plumbing

def _json_response(payload: str, status: int = 200) -> HttpResponse:
    return HttpResponse(payload, status=status, content_type="application/json")


def _error_response(error: PlannerError) -> HttpResponse:
    payload = json.dumps({"error": {"type": type(error).__name__, "message": str(error)}})
    return _json_response(payload, status=error.status)


def _body_as_dict(request) -> dict:
    raw = request.body.decode("utf-8") if request.body else ""
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError) as exc:
        raise ValidationError(f"request body is not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise ValidationError("request body must be a JSON object")
    return data


def api_view(service_getter, method_name: str, *, payload: bool = True, aliases=None, **fixed):
    """Build a Django view that delegates to ``<service>.<method_name>``.

    ``payload=False`` is used for the argument-less list APIs.
    ``fixed`` carries ids taken from the URL path (e.g. ``id=<team_id>``).
    ``aliases`` renames a path kwarg before it is forwarded, e.g. the board
    id in ``/api/boards/<id>/tasks/`` becomes ``board_id`` for ``add_task``.
    """

    def view(request, **path_ids):
        try:
            body = _body_as_dict(request) if payload else {}
            for source, target in (aliases or {}).items():
                if source in path_ids:
                    path_ids[target] = path_ids.pop(source)
            body.update(fixed, **path_ids)
            method = getattr(service_getter(), method_name)
            result = method(json.dumps(body)) if payload else method()
            return _json_response(result)
        except PlannerError as exc:
            return _error_response(exc)

    view.__name__ = f"{method_name}_view"
    return view


def dispatch(routes: dict, request, **path_ids):
    """Serve several HTTP methods from one URL pattern."""
    handler = routes.get(request.method)
    if handler is None:
        allowed = ", ".join(sorted(routes))
        payload = json.dumps(
            {
                "error": {
                    "type": "MethodNotAllowed",
                    "message": f"method {request.method} not allowed, use one of: {allowed}",
                }
            }
        )
        return _json_response(payload, status=405)
    return handler(request, **path_ids)


# ------------------------------------------------------------------ users

def user_collection(request):
    return dispatch(
        {
            "POST": api_view(get_user_service, "create_user"),
            "GET": api_view(get_user_service, "list_users", payload=False),
        },
        request,
    )


def user_detail(request, id):  # noqa: A002 - matches the URL kwarg
    return dispatch(
        {
            "GET": api_view(get_user_service, "describe_user"),
            "PUT": api_view(get_user_service, "update_user"),
        },
        request,
        id=id,
    )


user_teams = api_view(get_user_service, "get_user_teams")


# ------------------------------------------------------------------ teams

def team_collection(request):
    return dispatch(
        {
            "POST": api_view(get_team_service, "create_team"),
            "GET": api_view(get_team_service, "list_teams", payload=False),
        },
        request,
    )


def team_detail(request, id):  # noqa: A002 - matches the URL kwarg
    return dispatch(
        {
            "GET": api_view(get_team_service, "describe_team"),
            "PUT": api_view(get_team_service, "update_team"),
        },
        request,
        id=id,
    )


def team_members(request, id):  # noqa: A002 - matches the URL kwarg
    return dispatch(
        {
            "GET": api_view(get_team_service, "list_team_users"),
            "POST": api_view(get_team_service, "add_users_to_team"),
            "DELETE": api_view(get_team_service, "remove_users_from_team"),
        },
        request,
        id=id,
    )


team_boards = api_view(get_board_service, "list_boards")


# ----------------------------------------------------------------- boards

def board_collection(request):
    return dispatch({"POST": api_view(get_board_service, "create_board")}, request)


board_close = api_view(get_board_service, "close_board")
board_tasks = api_view(get_board_service, "add_task", aliases={"id": "board_id"})
board_export = api_view(get_board_service, "export_board")
task_status = api_view(get_board_service, "update_task_status")


# ------------------------------------------------------------------ root

@require_http_methods(["GET"])
def api_root(request):
    """Self describing discovery document."""
    payload = {
        "name": "Factwise Team Project Planner",
        "generated_at": now_iso(),
        "endpoints": {
            "POST /api/users/": "create_user",
            "GET /api/users/": "list_users",
            "GET /api/users/<id>/": "describe_user",
            "PUT /api/users/<id>/": "update_user",
            "GET /api/users/<id>/teams/": "get_user_teams",
            "POST /api/teams/": "create_team",
            "GET /api/teams/": "list_teams",
            "GET /api/teams/<id>/": "describe_team",
            "PUT /api/teams/<id>/": "update_team",
            "GET /api/teams/<id>/members/": "list_team_users",
            "POST /api/teams/<id>/members/": "add_users_to_team",
            "DELETE /api/teams/<id>/members/": "remove_users_from_team",
            "GET /api/teams/<id>/boards/": "list_boards",
            "POST /api/boards/": "create_board",
            "POST /api/boards/<id>/close/": "close_board",
            "POST /api/boards/<id>/tasks/": "add_task",
            "PUT /api/tasks/<id>/status/": "update_task_status",
            "POST /api/boards/<id>/export/": "export_board",
        },
    }
    return _json_response(json.dumps(payload, indent=2))
