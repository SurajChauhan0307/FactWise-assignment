from django.urls import path

from api import views

# Note: single-entity routes use ``<str:id>`` so the path keyword argument
# lines up with the ``"id"`` field the service layer expects in its JSON
# request - the views can then forward path parameters untouched.
urlpatterns = [
    path("", views.api_root),
    # users
    path("users/", views.user_collection),
    path("users/<str:id>/", views.user_detail),
    path("users/<str:id>/teams/", views.user_teams),
    # teams
    path("teams/", views.team_collection),
    path("teams/<str:id>/", views.team_detail),
    path("teams/<str:id>/members/", views.team_members),
    path("teams/<str:id>/boards/", views.team_boards),
    # boards and tasks
    path("boards/", views.board_collection),
    path("boards/<str:id>/close/", views.board_close),
    path("boards/<str:id>/tasks/", views.board_tasks),
    path("boards/<str:id>/export/", views.board_export),
    path("tasks/<str:id>/status/", views.task_status),
]
