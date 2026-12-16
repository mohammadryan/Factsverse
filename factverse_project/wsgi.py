"""
WSGI config for factverse_project project.

Exposes the WSGI callable as ``application`` (and ``app`` for Vercel Python runtime).
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'factverse_project.settings')

application = get_wsgi_application()
app = application

# On Vercel serverless without an external DATABASE_URL, initialize the /tmp SQLite schema once per cold start
if os.environ.get('VERCEL') or os.environ.get('VERCEL_ENV'):
    try:
        from django.conf import settings
        from django.core.management import call_command
        from django.db import connection

        if settings.DATABASES['default']['ENGINE'] == 'django.db.backends.sqlite3':
            existing_tables = set(connection.introspection.table_names())
            if 'facts_fact' not in existing_tables:
                call_command('migrate', interactive=False, verbosity=0)
    except Exception:
        pass
