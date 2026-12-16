"""External authoritative knowledge providers with retries, timeouts, and normalization."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.utils import timezone

from facts.models import Fact

USER_AGENT = "FACTVERSE-KnowledgePlatform/1.0 (+https://factverse.local; educational-discovery)"


@dataclass
class ProviderFetchResult:
    provider: str
    candidates: list[dict[str, Any]]
    is_live: bool
    error: str = ""


def fetch_json_with_retry(
    url: str,
    *,
    timeout: int | None = None,
    retries: int = 2,
    backoff_seconds: float = 0.6,
) -> Any:
    """Fetch JSON from an external HTTP/HTTPS endpoint with exponential backoff."""
    effective_timeout = timeout or getattr(settings, "FACTVERSE_EXTERNAL_TIMEOUT_SECONDS", 8)
    last_error: Exception | None = None

    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=effective_timeout) as resp:
                charset = resp.headers.get_content_charset() or "utf-8"
                payload = resp.read().decode(charset, errors="replace")
                return json.loads(payload)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(backoff_seconds * (2 ** attempt))
    raise RuntimeError(f"Failed to fetch {url}: {last_error}")


def _truncate_sentences(text: str, max_chars: int = 260) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= max_chars:
        return cleaned
    clipped = cleaned[:max_chars]
    last_period = clipped.rfind(".")
    if last_period > 80:
        return clipped[: last_period + 1]
    return clipped.rstrip() + "..."


def fetch_nasa_apod() -> ProviderFetchResult:
    """Retrieve live Astronomy Picture of the Day discovery from NASA Open API."""
    api_key = getattr(settings, "FACTVERSE_NASA_API_KEY", "DEMO_KEY") or "DEMO_KEY"
    url = f"https://api.nasa.gov/planetary/apod?api_key={api_key}"
    try:
        data = fetch_json_with_retry(url)
        title = (data.get("title") or "").strip()
        explanation = (data.get("explanation") or "").strip()
        date_str = (data.get("date") or "").strip()
        media_type = (data.get("media_type") or "").strip()
        image_url = data.get("url", "").strip() if media_type == "image" else ""

        if not title or len(explanation) < 50:
            return ProviderFetchResult("nasa_apod", [], False, "NASA APOD returned incomplete payload.")

        compact_date = date_str.replace("-", "")[2:] if len(date_str) == 10 else ""
        source_url = (
            f"https://apod.nasa.gov/apod/ap{compact_date}.html"
            if len(compact_date) == 6
            else "https://apod.nasa.gov/apod/astropix.html"
        )
        summary = _truncate_sentences(explanation, 240)
        return ProviderFetchResult(
            provider="nasa_apod",
            is_live=True,
            candidates=[
                {
                    "category_slug": "space-and-universe",
                    "headline": f"NASA Cosmic Spotlight: {title}",
                    "fact_text": summary,
                    "explanation": explanation,
                    "source_name": f"NASA APOD ({date_str or 'Latest'})",
                    "source_url": source_url,
                    "image_url": image_url,
                    "tags": ["nasa", "astronomy", "live-apod"],
                    "visual_theme": "nebula-orbit",
                    "certainty_level": Fact.CertaintyLevel.ESTABLISHED_FACT,
                    "obscurity_score": 86,
                    "is_live_fetched": True,
                }
            ],
        )
    except Exception as exc:
        return ProviderFetchResult("nasa_apod", [], False, str(exc))


def fetch_nasa_eonet() -> ProviderFetchResult:
    """Retrieve live Earth observation events from NASA EONET v3."""
    url = "https://eonet.gsfc.nasa.gov/api/v3/events?limit=2&status=open"
    try:
        data = fetch_json_with_retry(url)
        events = data.get("events") or []
        candidates: list[dict[str, Any]] = []

        for event in events[:2]:
            title = (event.get("title") or "").strip()
            event_id = (event.get("id") or "").strip()
            categories = [c.get("title", "") for c in (event.get("categories") or []) if c.get("title")]
            sources = event.get("sources") or []
            source_url = ""
            for src in sources:
                candidate_url = (src.get("url") or "").strip()
                if candidate_url.startswith("http"):
                    source_url = candidate_url
                    break
            if not source_url:
                source_url = f"https://eonet.gsfc.nasa.gov/api/v3/events/{event_id}" if event_id else "https://eonet.gsfc.nasa.gov/"

            geometries = event.get("geometry") or []
            latest_geo = geometries[-1] if geometries else {}
            geo_date = (latest_geo.get("date") or "")[:10]
            coords = latest_geo.get("coordinates") or []
            coord_note = (
                f" near coordinates ({coords[1]:.2f}°, {coords[0]:.2f}°)"
                if isinstance(coords, list) and len(coords) >= 2 and all(isinstance(v, (int, float)) for v in coords[:2])
                else ""
            )

            if not title:
                continue

            cat_label = ", ".join(categories) or "Earth Observation"
            candidates.append(
                {
                    "category_slug": "earth-and-geography",
                    "headline": f"Live Earth Observation: {title}",
                    "fact_text": f"NASA's Earth Observatory Natural Event Tracker is actively monitoring {title} ({cat_label}){coord_note}.",
                    "explanation": (
                        f"Tracked via NASA EONET ({cat_label}), this active planetary event was recorded "
                        f"{'on ' + geo_date if geo_date else 'recently'} using satellite remote sensing and agency feeds. "
                        "Live Earth observation allows geologists and climate scientists to study dynamic natural systems in real time."
                    ),
                    "source_name": "NASA EONET / Earth Observatory",
                    "source_url": source_url,
                    "image_url": "",
                    "tags": ["earth-observation", "nasa-eonet", "live-telemetry"],
                    "visual_theme": "tectonic-pulse",
                    "certainty_level": Fact.CertaintyLevel.ESTABLISHED_FACT,
                    "obscurity_score": 82,
                    "is_live_fetched": True,
                }
            )
        return ProviderFetchResult("nasa_eonet", candidates, bool(candidates))
    except Exception as exc:
        return ProviderFetchResult("nasa_eonet", [], False, str(exc))


def fetch_wikipedia_onthisday() -> ProviderFetchResult:
    """Retrieve historical/scientific milestones for today's date via Wikipedia REST API."""
    today = timezone.localdate()
    url = f"https://en.wikipedia.org/api/rest_v1/feed/onthisday/selected/{today.month:02d}/{today.day:02d}"
    try:
        data = fetch_json_with_retry(url)
        selected = data.get("selected") or []
        candidates: list[dict[str, Any]] = []

        for item in selected[:3]:
            year = item.get("year")
            text = (item.get("text") or "").strip()
            pages = item.get("pages") or []
            if not text or not pages:
                continue

            primary_page = pages[0]
            page_title = (primary_page.get("normalizedtitle") or primary_page.get("title") or "").strip()
            extract = (primary_page.get("extract") or "").strip()
            content_urls = primary_page.get("content_urls") or {}
            desktop_url = ((content_urls.get("desktop") or {}).get("page") or "").strip()
            thumb = ((primary_page.get("thumbnail") or {}).get("source") or "").strip()

            if not desktop_url or len(extract) < 40:
                continue

            lower_blob = f"{text} {extract}".lower()
            if any(k in lower_blob for k in ("invent", "patent", "discover", "telescope", "launch", "satellite")):
                category_slug = "inventions-and-discoveries"
                theme = "forge-spark"
            else:
                category_slug = "history-and-civilization"
                theme = "chrono-monolith"

            headline = f"On This Day ({year}): {page_title}" if year else f"Historical Milestone: {page_title}"
            candidates.append(
                {
                    "category_slug": category_slug,
                    "headline": headline[:210],
                    "fact_text": f"In {year}, {text}" if year else text,
                    "explanation": _truncate_sentences(extract, 520),
                    "source_name": "Wikipedia Reference Feed",
                    "source_url": desktop_url,
                    "image_url": thumb,
                    "tags": ["on-this-day", "history", f"year-{year}" if year else "archive"],
                    "visual_theme": theme,
                    "certainty_level": Fact.CertaintyLevel.HISTORICAL_INTERPRETATION,
                    "obscurity_score": 84,
                    "is_live_fetched": True,
                }
            )
        return ProviderFetchResult("wikipedia_onthisday", candidates, bool(candidates))
    except Exception as exc:
        return ProviderFetchResult("wikipedia_onthisday", [], False, str(exc))


def fetch_openalex_discoveries() -> ProviderFetchResult:
    """Retrieve recent open-access scientific publications via OpenAlex."""
    url = (
        "https://api.openalex.org/works?"
        "filter=is_oa:true,has_abstract:true&sort=cited_by_count:desc&per-page=2"
        "&search=bioluminescence+OR+exoplanet+OR+deep-sea+OR+quantum"
    )
    try:
        data = fetch_json_with_retry(url)
        results = data.get("results") or []
        candidates: list[dict[str, Any]] = []

        for work in results[:2]:
            title = (work.get("title") or "").strip()
            doi = (work.get("doi") or "").strip()
            openalex_id = (work.get("id") or "").strip()
            pub_year = work.get("publication_year")
            inv_index = work.get("abstract_inverted_index") or {}

            if not title or not inv_index:
                continue

            # Reconstruct abstract cleanly from inverted index
            positions: list[tuple[int, str]] = []
            for token, idxs in inv_index.items():
                for idx in idxs:
                    positions.append((idx, token))
            positions.sort(key=lambda pair: pair[0])
            abstract = " ".join(tok for _, tok in positions).strip()
            if len(abstract) < 60:
                continue

            source_url = doi if doi.startswith("https://") else openalex_id
            if not source_url.startswith("http"):
                continue

            lower_title = f"{title} {abstract}".lower()
            if any(k in lower_title for k in ("ocean", "marine", "sea", "coral")):
                cat_slug, theme = "ocean-and-marine-life", "abyssal-current"
            elif any(k in lower_title for k in ("planet", "star", "galaxy", "cosmic")):
                cat_slug, theme = "space-and-universe", "nebula-orbit"
            else:
                cat_slug, theme = "science-and-technology", "quantum-lattice"

            candidates.append(
                {
                    "category_slug": cat_slug,
                    "headline": _truncate_sentences(f"Peer-Reviewed Research: {title}", 190),
                    "fact_text": _truncate_sentences(abstract, 240),
                    "explanation": _truncate_sentences(abstract, 550),
                    "source_name": f"OpenAlex Peer-Reviewed Index ({pub_year or 'Research'})",
                    "source_url": source_url,
                    "image_url": "",
                    "tags": ["peer-reviewed", "research", "openalex"],
                    "visual_theme": theme,
                    "certainty_level": Fact.CertaintyLevel.ESTABLISHED_FACT,
                    "obscurity_score": 89,
                    "is_live_fetched": True,
                }
            )
        return ProviderFetchResult("openalex", candidates, bool(candidates))
    except Exception as exc:
        return ProviderFetchResult("openalex", [], False, str(exc))


DEFAULT_PROVIDERS = (
    fetch_nasa_apod,
    fetch_nasa_eonet,
    fetch_wikipedia_onthisday,
    fetch_openalex_discoveries,
)
