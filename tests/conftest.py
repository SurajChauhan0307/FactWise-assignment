"""Shared pytest setup: configure Django once for the whole session."""

import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "planner.settings")

import django  # noqa: E402

django.setup()
