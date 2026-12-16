"""
Django settings for factverse_project project.
"""

import importlib.util
import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(env_path: Path) -> None:
    """Load key=value pairs from .env into os.environ without overwriting existing vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, _, value = line.partition('=')
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE_DIR / '.env')


def _env_bool(name: str, default: bool = False) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in {'1', 'true', 'yes', 'on'}


def _csv_env(name: str, default: str) -> list[str]:
    raw = os.environ.get(name, default)
    return [item.strip() for item in raw.split(',') if item.strip()]


IS_VERCEL = bool(os.environ.get('VERCEL') or os.environ.get('VERCEL_ENV'))

SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'django-insecure-factverse-dev-only-change-in-production-9f8e7d6c5b4a',
)

DEBUG = _env_bool('DJANGO_DEBUG', not IS_VERCEL)

# Strict host allowlist (never uses wildcard '*')
ALLOWED_HOSTS = _csv_env(
    'DJANGO_ALLOWED_HOSTS',
    'factsverse.vercel.app,localhost,127.0.0.1,testserver',
)

for _vercel_host_var in ('VERCEL_URL', 'VERCEL_BRANCH_URL', 'VERCEL_PROJECT_PRODUCTION_URL'):
    _host = os.environ.get(_vercel_host_var, '').strip().removeprefix('https://').removeprefix('http://').split('/')[0]
    if _host and _host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_host)

CSRF_TRUSTED_ORIGINS = _csv_env(
    'DJANGO_CSRF_TRUSTED_ORIGINS',
    'https://factsverse.vercel.app,http://localhost:8000,http://127.0.0.1:8000',
)

for _vercel_host_var in ('VERCEL_URL', 'VERCEL_BRANCH_URL', 'VERCEL_PROJECT_PRODUCTION_URL'):
    _host = os.environ.get(_vercel_host_var, '').strip().removeprefix('https://').removeprefix('http://').split('/')[0]
    if _host:
        _origin = f'https://{_host}'
        if _origin not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(_origin)

# Vercel terminates TLS at its edge proxy and forwards original scheme/host headers
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True

if IS_VERCEL or not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'facts.apps.FactsConfig',
]

_HAS_WHITENOISE = importlib.util.find_spec('whitenoise') is not None

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    *(['whitenoise.middleware.WhiteNoiseMiddleware'] if _HAS_WHITENOISE else []),
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'factverse_project.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'factverse_project.wsgi.application'


def _configure_database() -> dict:
    db_url = (
        os.environ.get('DATABASE_URL', '').strip()
        or os.environ.get('POSTGRES_URL', '').strip()
    )
    if db_url.startswith(('postgres://', 'postgresql://')):
        parsed = urlparse(db_url)
        query = parse_qs(parsed.query)
        options = {}
        if 'sslmode' in query and query['sslmode']:
            options['sslmode'] = query['sslmode'][0]
        elif IS_VERCEL:
            options['sslmode'] = 'require'
        return {
            'default': {
                'ENGINE': 'django.db.backends.postgresql',
                'NAME': parsed.path.lstrip('/'),
                'USER': parsed.username or '',
                'PASSWORD': parsed.password or '',
                'HOST': parsed.hostname or 'localhost',
                'PORT': str(parsed.port or 5432),
                'CONN_MAX_AGE': 60,
                **({'OPTIONS': options} if options else {}),
            }
        }

    # Vercel's deployment filesystem (/var/task) is read-only; fall back to /tmp if no Postgres URL is set
    sqlite_path = Path('/tmp/factverse.sqlite3') if IS_VERCEL else (BASE_DIR / 'db.sqlite3')
    return {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': sqlite_path,
            'OPTIONS': {
                'timeout': 20,
            },
        }
    }


DATABASES = _configure_database()

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
if _HAS_WHITENOISE:
    WHITENOISE_USE_FINDERS = True

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# FACTVERSE Platform Settings
FACTVERSE_NASA_API_KEY = os.environ.get('NASA_API_KEY', 'DEMO_KEY')
FACTVERSE_REFRESH_TTL_SECONDS = int(os.environ.get('FACTVERSE_REFRESH_TTL_SECONDS', '300'))
FACTVERSE_RATE_LIMIT_WINDOW_SECONDS = int(os.environ.get('FACTVERSE_RATE_LIMIT_WINDOW_SECONDS', '30'))
FACTVERSE_RATE_LIMIT_MAX_REQUESTS = int(os.environ.get('FACTVERSE_RATE_LIMIT_MAX_REQUESTS', '12'))
FACTVERSE_ENABLE_STARTUP_REFRESH = _env_bool('FACTVERSE_ENABLE_STARTUP_REFRESH', not IS_VERCEL)
FACTVERSE_EXTERNAL_TIMEOUT_SECONDS = int(os.environ.get('FACTVERSE_EXTERNAL_TIMEOUT_SECONDS', '8'))

# Protected Admin Dashboard credentials (override via environment variables in production)
FACTVERSE_ADMIN_USERNAME = os.environ.get('FACTVERSE_ADMIN_USERNAME', 'admin')
FACTVERSE_ADMIN_PASSWORD = os.environ.get('FACTVERSE_ADMIN_PASSWORD', 'factverse-admin-2026')
FACTVERSE_ADMIN_TOKEN = os.environ.get('FACTVERSE_ADMIN_TOKEN', '')
