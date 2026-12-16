"""App configuration with safe application-launch startup refresh hook."""

import os
import sys
from django.apps import AppConfig


class FactsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "facts"

    def ready(self) -> None:
        from django.conf import settings

        if not getattr(settings, "FACTVERSE_ENABLE_STARTUP_REFRESH", True):
            return

        # Skip startup refresh during management commands that inspect/migrate/test the DB
        blocked_cmds = {"makemigrations", "migrate", "test", "collectstatic", "shell", "check", "createsuperuser"}
        if any(cmd in sys.argv for cmd in blocked_cmds):
            return

        # Under `manage.py runserver`, only run inside the active reloader child (or --noreload)
        is_runserver = "runserver" in sys.argv
        if is_runserver and "--noreload" not in sys.argv and os.environ.get("RUN_MAIN") != "true":
            return

        from django.db import connection
        from facts.services.refresh_engine import trigger_background_refresh

        try:
            existing_tables = set(connection.introspection.table_names())
            if "facts_fact" in existing_tables and "facts_contentrefreshlog" in existing_tables:
                trigger_background_refresh(triggered_by="startup")
        except Exception:
            # Never prevent Django startup if DB is not yet initialized
            pass
