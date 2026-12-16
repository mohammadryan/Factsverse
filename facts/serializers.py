"""Serialization helpers for FACTVERSE API responses."""

from __future__ import annotations

from typing import Any

from facts.models import Category, ContentRefreshLog, Fact


def serialize_category(cat: Category, fact_count: int | None = None) -> dict[str, Any]:
    return {
        "id": cat.id,
        "name": cat.name,
        "slug": cat.slug,
        "description": cat.description,
        "icon_name": cat.icon_name,
        "accent_color": cat.accent_color,
        "secondary_color": cat.secondary_color,
        "display_order": cat.display_order,
        "fact_count": (
            fact_count
            if fact_count is not None
            else cat.facts.filter(approval_status=Fact.ApprovalStatus.APPROVED).count()
        ),
    }


def serialize_fact(
    fact: Fact,
    *,
    liked_ids: set[int] | None = None,
    bookmarked_ids: set[int] | None = None,
) -> dict[str, Any]:
    liked_set = liked_ids or set()
    bookmarked_set = bookmarked_ids or set()
    return {
        "id": fact.id,
        "slug": fact.slug,
        "headline": fact.headline,
        "fact_text": fact.fact_text,
        "explanation": fact.explanation,
        "category": {
            "id": fact.category.id,
            "name": fact.category.name,
            "slug": fact.category.slug,
            "icon_name": fact.category.icon_name,
            "accent_color": fact.category.accent_color,
            "secondary_color": fact.category.secondary_color,
        },
        "source_name": fact.source_name,
        "source_url": fact.source_url,
        "source_domain": fact.source.domain if fact.source else "",
        "authority_tier": fact.source.authority_tier if fact.source else "",
        "secondary_sources": fact.secondary_sources or [],
        "tags": fact.tags or [],
        "image_url": fact.image_url or "",
        "visual_theme": fact.visual_theme,
        "certainty_level": fact.certainty_level,
        "certainty_label": fact.get_certainty_level_display(),
        "approval_status": fact.approval_status,
        "approval_label": fact.get_approval_status_display(),
        "obscurity_score": fact.obscurity_score,
        "is_featured": fact.is_featured,
        "is_daily_pick": fact.is_daily_pick,
        "daily_pick_date": fact.daily_pick_date.isoformat() if fact.daily_pick_date else None,
        "is_live_fetched": fact.is_live_fetched,
        "view_count": fact.view_count,
        "like_count": fact.like_count,
        "bookmark_count": fact.bookmark_count,
        "share_count": fact.share_count,
        "surprise_count": fact.surprise_count,
        "engagement_score": fact.engagement_score,
        "flag_count": fact.flag_count,
        "flag_reason": fact.flag_reason,
        "is_liked": fact.id in liked_set,
        "is_bookmarked": fact.id in bookmarked_set,
        "permalink": f"/fact/{fact.slug}/",
        "created_at": fact.created_at.isoformat(),
        "last_verified_at": fact.last_verified_at.isoformat(),
    }


def serialize_refresh_log(log: ContentRefreshLog) -> dict[str, Any]:
    return {
        "id": log.id,
        "started_at": log.started_at.isoformat(),
        "finished_at": log.finished_at.isoformat() if log.finished_at else None,
        "status": log.status,
        "status_label": log.get_status_display(),
        "provider": log.provider,
        "triggered_by": log.triggered_by,
        "facts_fetched": log.facts_fetched,
        "facts_approved": log.facts_approved,
        "facts_pending": log.facts_pending,
        "duplicates_skipped": log.duplicates_skipped,
        "is_live": log.is_live,
        "error_message": log.error_message,
    }
