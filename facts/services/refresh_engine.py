"""Controlled backend refresh engine with caching, concurrency lock, and fallback safety."""

from __future__ import annotations

import logging
import threading
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

from facts.models import Category, ContentRefreshLog, Fact
from facts.services.providers import DEFAULT_PROVIDERS
from facts.services.seed_data import ensure_seed_data
from facts.services.validation import persist_verified_fact

logger = logging.getLogger(__name__)

_refresh_lock = threading.Lock()
_is_refreshing = False
_seed_lock = threading.Lock()


def ensure_database_seeded() -> None:
    """Thread-safe idempotent initial seed check."""
    if Category.objects.count() >= 10 and Fact.objects.filter(approval_status=Fact.ApprovalStatus.APPROVED).exists():
        return
    with _seed_lock:
        ensure_seed_data()


def assign_daily_discovery(prefer_new_live: bool = False) -> Fact | None:
    """Assign and return today's Fact of the Day, refreshing automatically when new content arrives."""
    today = timezone.localdate()
    current_pick = (
        Fact.objects.filter(
            approval_status=Fact.ApprovalStatus.APPROVED,
            is_daily_pick=True,
            daily_pick_date=today,
        )
        .select_related("category", "source")
        .first()
    )

    if current_pick and not prefer_new_live:
        return current_pick

    if prefer_new_live:
        newest_live = (
            Fact.objects.filter(
                approval_status=Fact.ApprovalStatus.APPROVED,
                is_live_fetched=True,
            )
            .exclude(daily_pick_date=today)
            .order_by("-created_at")
            .first()
        )
        if newest_live:
            Fact.objects.filter(is_daily_pick=True).update(is_daily_pick=False)
            newest_live.is_daily_pick = True
            newest_live.daily_pick_date = today
            newest_live.save(update_fields=["is_daily_pick", "daily_pick_date"])
            return newest_live
        if current_pick:
            return current_pick

    # Pick a high-obscurity verified fact that hasn't been today's pick yet
    candidate = (
        Fact.objects.filter(approval_status=Fact.ApprovalStatus.APPROVED)
        .order_by("daily_pick_date", "-obscurity_score", "view_count")
        .first()
    )
    if candidate:
        Fact.objects.filter(is_daily_pick=True).update(is_daily_pick=False)
        candidate.is_daily_pick = True
        candidate.daily_pick_date = today
        candidate.save(update_fields=["is_daily_pick", "daily_pick_date"])
    return candidate


def get_refresh_summary() -> dict[str, Any]:
    """Return latest refresh status and timestamps for UI and monitoring."""
    latest_log = ContentRefreshLog.objects.order_by("-started_at").first()
    latest_success = ContentRefreshLog.objects.filter(
        status__in=[ContentRefreshLog.Status.SUCCESS, ContentRefreshLog.Status.PARTIAL]
    ).order_by("-finished_at").first()
    latest_fact = Fact.objects.filter(approval_status=Fact.ApprovalStatus.APPROVED).order_by("-last_verified_at").first()

    last_updated_at = (
        (latest_success.finished_at if latest_success and latest_success.finished_at else None)
        or (latest_fact.last_verified_at if latest_fact else None)
    )

    return {
        "is_refreshing": _is_refreshing,
        "last_updated_at": last_updated_at.isoformat() if last_updated_at else None,
        "last_attempt_at": latest_log.started_at.isoformat() if latest_log else None,
        "last_status": latest_log.status if latest_log else "seeded",
        "last_is_live": bool(latest_log.is_live) if latest_log else False,
        "last_error": latest_log.error_message if latest_log else "",
        "total_approved_facts": Fact.objects.filter(approval_status=Fact.ApprovalStatus.APPROVED).count(),
        "pending_review_count": Fact.objects.filter(
            approval_status__in=[Fact.ApprovalStatus.PENDING_REVIEW, Fact.ApprovalStatus.FLAGGED]
        ).count(),
    }


def _cache_is_fresh(ttl_seconds: int) -> bool:
    latest = ContentRefreshLog.objects.exclude(status=ContentRefreshLog.Status.CACHED).order_by("-started_at").first()
    if not latest:
        return False
    # If previous attempt failed, allow retry after shorter 60s backoff; if succeeded, honor full TTL
    effective_ttl = 60 if latest.status == ContentRefreshLog.Status.FAILED else ttl_seconds
    return (timezone.now() - latest.started_at) < timedelta(seconds=effective_ttl)


def run_content_refresh(
    *,
    triggered_by: str = "client_launch",
    force: bool = False,
    providers=DEFAULT_PROVIDERS,
) -> dict[str, Any]:
    """
    Execute a concurrency-safe, cached knowledge refresh across authoritative providers.
    Falls back cleanly to stored database facts if external APIs are unavailable.
    """
    global _is_refreshing

    ensure_database_seeded()
    ttl_seconds = getattr(settings, "FACTVERSE_REFRESH_TTL_SECONDS", 300)

    if not force and _cache_is_fresh(ttl_seconds):
        assign_daily_discovery(prefer_new_live=False)
        summary = get_refresh_summary()
        summary["refresh_outcome"] = "cached"
        return summary

    # Prevent thundering herd: if another thread is already refreshing, return immediately
    if not _refresh_lock.acquire(blocking=False):
        summary = get_refresh_summary()
        summary["is_refreshing"] = True
        summary["refresh_outcome"] = "in_progress"
        return summary

    _is_refreshing = True
    log_entry = ContentRefreshLog.objects.create(
        provider=",".join(fn.__name__.replace("fetch_", "") for fn in providers),
        triggered_by=triggered_by,
        status=ContentRefreshLog.Status.RUNNING,
    )

    fetched_total = 0
    approved_total = 0
    pending_total = 0
    duplicates_total = 0
    errors: list[str] = []
    live_success_count = 0

    try:
        categories_by_slug = {c.slug: c for c in Category.objects.all()}
        default_category = categories_by_slug.get("general-knowledge") or Category.objects.first()

        for provider_fn in providers:
            try:
                result = provider_fn()
                if result.error:
                    errors.append(f"{result.provider}: {result.error}")
                if result.is_live:
                    live_success_count += 1

                for item in result.candidates:
                    fetched_total += 1
                    category = categories_by_slug.get(item.get("category_slug", ""), default_category)
                    if category is None:
                        continue
                    _, outcome = persist_verified_fact(
                        category=category,
                        headline=item["headline"],
                        fact_text=item["fact_text"],
                        explanation=item["explanation"],
                        source_name=item["source_name"],
                        source_url=item["source_url"],
                        image_url=item.get("image_url", ""),
                        tags=item.get("tags", []),
                        visual_theme=item.get("visual_theme", "cosmic-grid"),
                        certainty_level=item.get("certainty_level", Fact.CertaintyLevel.ESTABLISHED_FACT),
                        obscurity_score=item.get("obscurity_score", 84),
                        is_live_fetched=bool(item.get("is_live_fetched", True)),
                    )
                    if outcome == Fact.ApprovalStatus.APPROVED:
                        approved_total += 1
                    elif outcome == Fact.ApprovalStatus.PENDING_REVIEW:
                        pending_total += 1
                    elif outcome == "duplicate":
                        duplicates_total += 1
            except Exception as exc:
                logger.exception("Unexpected error in provider %s", getattr(provider_fn, "__name__", "unknown"))
                errors.append(f"{getattr(provider_fn, '__name__', 'provider')}: {exc}")

        if live_success_count == len(providers) and not errors:
            final_status = ContentRefreshLog.Status.SUCCESS
        elif live_success_count > 0 or approved_total > 0 or pending_total > 0:
            final_status = ContentRefreshLog.Status.PARTIAL
        else:
            final_status = ContentRefreshLog.Status.FAILED

        log_entry.status = final_status
        log_entry.facts_fetched = fetched_total
        log_entry.facts_approved = approved_total
        log_entry.facts_pending = pending_total
        log_entry.duplicates_skipped = duplicates_total
        log_entry.is_live = live_success_count > 0
        log_entry.error_message = " | ".join(errors)[:2000]
        log_entry.finished_at = timezone.now()
        log_entry.save()

        assign_daily_discovery(prefer_new_live=(approved_total > 0))

        summary = get_refresh_summary()
        summary["refresh_outcome"] = final_status
        summary["new_facts_added"] = approved_total
        summary["pending_facts_added"] = pending_total
        summary["duplicates_skipped"] = duplicates_total
        return summary
    finally:
        _is_refreshing = False
        _refresh_lock.release()


def trigger_background_refresh(triggered_by: str = "startup", force: bool = False) -> bool:
    """Spawn a daemon thread to refresh content asynchronously without blocking startup or requests."""
    if _is_refreshing:
        return False

    def _worker():
        try:
            close_old_connections()
            run_content_refresh(triggered_by=triggered_by, force=force)
        except Exception:
            logger.exception("Background content refresh failed.")
        finally:
            close_old_connections()

    thread = threading.Thread(target=_worker, name=f"factverse-refresh-{triggered_by}", daemon=True)
    thread.start()
    return True
