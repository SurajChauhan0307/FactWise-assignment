"""Django settings for the team project planner.

Deliberately minimal: the planner is a JSON-over-HTTP tool with local file
storage, so there is no ORM, no admin, no auth and no templating.
"""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Local, single process tool - no authentication is required by the spec.
SECRET_KEY = "factwise-local-team-planner"
DEBUG = True
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = ["api"]

MIDDLEWARE = []
ROOT_URLCONF = "planner.urls"
WSGI_APPLICATION = "planner.wsgi.application"

# No relational database is used; application data lives in BASE_DIR/db.
DATABASES = {}

USE_TZ = True
TIME_ZONE = "UTC"

# Application data (JSON files) and board exports live in these directories.
PLANNER_DB_DIR = BASE_DIR / "db"
PLANNER_OUT_DIR = BASE_DIR / "out"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
