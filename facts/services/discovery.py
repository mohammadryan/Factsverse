"""Discovery, Surprise Me!, trending, and relatedness algorithms for FACTVERSE."""

from __future__ import annotations

import random
from typing import Iterable

from django.db.models import F, IntegerField, ExpressionWrapper, Q

from facts.models import Fact, FactViewHistory


def get_approved_facts_queryset():
    return Fact.objects.filter(approval_status=Fact.ApprovalStatus.APPROVED).select_related("category", "source")


def select_surprise_fact(
    *,
    client_id: str = "",
    exclude_ids: Iterable[int] | None = None,
    last_category_slug: str = "",
) -> tuple[Fact | None, bool]:
    """
    Select an obscure, surprising, non-repeating fact while mixing categories.
    Returns (Fact | None, history_reset_occurred).
    """
    base_qs = get_approved_facts_queryset()
    if not base_qs.exists():
        return None, False

    excluded = {int(fid) for fid in (exclude_ids or []) if str(fid).isdigit()}
    if client_id:
        recent_db_ids = list(
            FactViewHistory.objects.filter(client_id=client_id, context="surprise")
            .order_by("-viewed_at")
            .values_list("fact_id", flat=True)[:30]
        )
        excluded.update(recent_db_ids)

    pool = base_qs.exclude(id__in=excluded) if excluded else base_qs
    reset_occurred = False

    if not pool.exists():
        # Exhausted unseen pool: reset cycle, avoiding only the single most recently excluded ID
        reset_occurred = True
        latest_id = next(iter(excluded), None)
        pool = base_qs.exclude(id=latest_id) if (latest_id and base_qs.count() > 1) else base_qs

    if last_category_slug:
        diverse_pool = pool.exclude(category__slug=last_category_slug)
        if diverse_pool.exists():
            pool = diverse_pool

    # Prioritize high obscurity and lower exposure counts, then pick randomly from top 6 candidates
    ranked = list(
        pool.order_by("surprise_count", "view_count", "-obscurity_score")[:6]
    )
    if not ranked:
        return None, reset_occurred

    # Weight toward highest obscurity inside the least-shown slice
    weights = [max(10, item.obscurity_score) for item in ranked]
    chosen = random.choices(ranked, weights=weights, k=1)[0]
    return chosen, reset_occurred


def get_trending_facts(limit: int = 6):
    """Return top-engaged approved facts."""
    return (
        get_approved_facts_queryset()
        .annotate(
            score=ExpressionWrapper(
                F("view_count") + (F("like_count") * 4) + (F("bookmark_count") * 5) + (F("share_count") * 3),
                output_field=IntegerField(),
            )
        )
        .order_by("-score", "-obscurity_score", "-created_at")[:limit]
    )


def get_recently_discovered(limit: int = 6):
    """Return newest verified/live facts."""
    return get_approved_facts_queryset().order_by("-is_live_fetched", "-created_at")[:limit]


def get_related_facts(fact: Fact, limit: int = 3):
    """Find related approved facts by category or shared tags."""
    candidates = get_approved_facts_queryset().exclude(id=fact.id)
    same_cat = list(candidates.filter(category=fact.category).order_by("-obscurity_score", "view_count")[:limit])
    if len(same_cat) >= limit:
        return same_cat

    extra_needed = limit - len(same_cat)
    existing_ids = {f.id for f in same_cat}
    extras = list(candidates.exclude(id__in=existing_ids).order_by("-obscurity_score")[:extra_needed])
    return same_cat + extras


def search_facts_queryset(
    *,
    query: str = "",
    category_slug: str = "",
    certainty_level: str = "",
    sort: str = "newest",
):
    """Filter approved facts by keyword, category, certainty, and sort mode."""
    qs = get_approved_facts_queryset()

    if category_slug and category_slug != "all":
        qs = qs.filter(category__slug=category_slug)

    if certainty_level and certainty_level != "all":
        qs = qs.filter(certainty_level=certainty_level)

    if query:
        q = query.strip()
        qs = qs.filter(
            Q(headline__icontains=q)
            | Q(fact_text__icontains=q)
            | Q(explanation__icontains=q)
            | Q(source_name__icontains=q)
            | Q(category__name__icontains=q)
            | Q(tags__icontains=q)
        )

    if sort == "trending":
        qs = qs.annotate(
            score=ExpressionWrapper(
                F("view_count") + (F("like_count") * 4) + (F("bookmark_count") * 5) + (F("share_count") * 3),
                output_field=IntegerField(),
            )
        ).order_by("-score", "-created_at")
    elif sort == "obscure":
        qs = qs.order_by("-obscurity_score", "view_count", "-created_at")
    else:
        qs = qs.order_by("-created_at")

    return qs
