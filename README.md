# FACTVERSE – One World. Infinite Discoveries.

An interactive, full-stack knowledge discovery platform built with **Django 6**, **SQLite / PostgreSQL**, and a futuristic cosmic glassmorphic frontend. FACTVERSE delivers verified, surprising facts across 10 knowledge realms, automatically refreshes from authoritative external feeds on launch, and includes a non-repeating **Surprise Me!** engine and a protected **Admin Command Center**.

---

## Key Features

- **Futuristic Cosmic UI**: Deep midnight blue, black, electric purple, and vibrant cyan theme with glassmorphism, gradient borders, interactive cosmic starfield canvas, skeleton loaders, and responsive desktop/tablet/mobile layouts.
- **10 Interactive Categories**: Earth & Geography, Space & Universe, Human Body & Psychology, Animals & Wildlife, Science & Technology, History & Civilization, Ocean & Marine Life, Mysteries & Unexplained Phenomena, Inventions & Discoveries, and General Knowledge.
- **Controlled Real-Time Backend Sync**:
  - Automatically triggers a background refresh when the application launches or a visitor opens the app (protected by a thread lock, cache TTL, and sliding-window rate limiter).
  - Pulls verified items from authoritative APIs: **NASA APOD**, **NASA EONET**, **Wikipedia On This Day REST API**, and **OpenAlex Peer-Reviewed Index**.
  - Validates URLs, domain credibility, and duplicate fingerprints (SHA-256 + token Jaccard similarity) before publishing.
  - Falls back seamlessly to stored database facts if external APIs are offline.
- **SURPRISE ME! Discovery Engine**: Prioritizes high-obscurity, least-shown facts while avoiding repeats and diversifying categories across consecutive clicks.
- **Individual Fact Experience & SEO Permalinks**: Dedicated `/fact/<slug>/` and `/category/<slug>/` routes with Open Graph, Twitter Card, and JSON-LD structured data, plus Like, Bookmark, Share, Related Facts, and Editorial Flagging.
- **Protected Admin Dashboard (`/admin-dashboard/`)**: Manage, add, edit, approve, reject, or delete facts; inspect user flags; manage categories; monitor `ContentRefreshLog` history and API errors; and force manual refreshes.

---

## Project Structure

```text
factverse/
├── factverse_project/
│   ├── settings.py          # Environment, DB (SQLite/PostgreSQL), & refresh config
│   └── urls.py              # Root URL routing
├── facts/
│   ├── apps.py              # Startup refresh hook
│   ├── models.py            # Category, Source, Fact, UserBookmark, FactLike, FactViewHistory, ContentRefreshLog
│   ├── serializers.py       # JSON serialization helpers
│   ├── views.py             # SSR SEO pages, Public REST API, & Protected Admin API
│   ├── urls.py              # App routes
│   ├── tests.py             # Automated unit & integration tests
│   └── services/
│       ├── providers.py     # NASA APOD, NASA EONET, Wikipedia, OpenAlex clients with retries
│       ├── validation.py    # Authoritative domain check, anti-clickbait & duplicate detection
│       ├── refresh_engine.py# Lock, TTL cache, fallback, & daily pick updater
│       ├── discovery.py     # Surprise Me!, trending, search, and related fact algorithms
│       ├── rate_limit.py    # Thread-safe sliding-window rate limiter
│       └── seed_data.py     # 10 categories & 50 verified initial discoveries
├── static/
│   ├── css/factverse.css    # Futuristic design system
│   └── js/
│       ├── visuals.js       # Cosmic particle canvas, category SVG icons & artwork
│       ├── app.js           # Interactive discovery client
│       └── admin.js         # Admin Command Center client
├── templates/facts/
│   ├── index.html           # Main app + SEO metadata
│   └── admin_dashboard.html # Protected admin console
├── .env.example
└── requirements.txt
```

---

## Local Setup Instructions

1. **Navigate to the project directory**:
   ```bash
   cd factverse
   ```
2. **Verify Python & Django** (requires Python 3.12+ and Django 6.x):
   ```bash
   python -m pip install -r requirements.txt
   ```
3. **Configure environment variables** (optional for local development; copy `.env.example` to `.env`):
   ```bash
   cp .env.example .env
   ```
4. **Apply database migrations**:
   ```bash
   python manage.py migrate
   ```
5. **Run the automated test suite**:
   ```bash
   python manage.py test
   ```
6. **Start the development server**:
   ```bash
   python manage.py runserver
   ```
   Open `http://127.0.0.1:8000/` in your browser. Access the Admin Command Center at `http://127.0.0.1:8000/admin-dashboard/`.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `DJANGO_SECRET_KEY` | dev fallback | Cryptographic secret key (required in production) |
| `DJANGO_DEBUG` | `True` | Set `False` in production |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | Comma-separated allowed hostnames |
| `DATABASE_URL` | *(SQLite `db.sqlite3`)* | Optional PostgreSQL URL (`postgresql://user:pass@host:5432/factverse`) |
| `NASA_API_KEY` | `DEMO_KEY` | NASA Open API key from `https://api.nasa.gov/` |
| `FACTVERSE_REFRESH_TTL_SECONDS` | `300` | Minimum seconds between automatic external API refreshes |
| `FACTVERSE_RATE_LIMIT_WINDOW_SECONDS` | `30` | Rate-limit window for `/api/refresh/` |
| `FACTVERSE_RATE_LIMIT_MAX_REQUESTS` | `12` | Max refresh requests per IP per window |
| `FACTVERSE_ENABLE_STARTUP_REFRESH` | `True` | Trigger background sync on server boot |
| `FACTVERSE_EXTERNAL_TIMEOUT_SECONDS` | `8` | HTTP timeout for external API calls |
| `FACTVERSE_ADMIN_USERNAME` | `admin` | Admin dashboard username |
| `FACTVERSE_ADMIN_PASSWORD` | `factverse-admin-2026` | Admin dashboard password (change in production!) |
| `FACTVERSE_ADMIN_TOKEN` | *(empty)* | Optional Bearer token for programmatic admin API calls |

---

## Production Deployment Notes

1. Set `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, and secure `FACTVERSE_ADMIN_PASSWORD`.
2. Configure `DATABASE_URL` to point to managed PostgreSQL (uncomment `psycopg[binary]` in `requirements.txt`).
3. Collect static files with `python manage.py collectstatic` and serve with `gunicorn factverse_project.wsgi:application` behind Nginx/Cloudflare/Railway/Render with WhiteNoise or CDN static asset caching.
