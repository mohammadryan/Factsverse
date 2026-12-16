"""Views and REST API endpoints for FACTVERSE."""

from __future__ import annotations

import hmac
import json
import random
from typing import Any

from django.conf import settings
from django.db import connection
from django.db.models import Count, F, Q
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from facts.models import (
    Category,
    ContentRefreshLog,
    Fact,
    FactLike,
    FactViewHistory,
    UserBookmark,
)
from facts.serializers import serialize_category, serialize_fact, serialize_refresh_log
from facts.services.discovery import (
    get_approved_facts_queryset,
    get_recently_discovered,
    get_related_facts,
    get_trending_facts,
    search_facts_queryset,
    select_surprise_fact,
)
from facts.services.rate_limit import check_rate_limit
from facts.services.refresh_engine import (
    assign_daily_discovery,
    ensure_database_seeded,
    get_refresh_summary,
    run_content_refresh,
    trigger_background_refresh,
)
from facts.services.validation import persist_verified_fact, validate_fact_payload


def _parse_json_body(request: HttpRequest) -> dict[str, Any]:
    if not request.body:
        return {}
    try:
        parsed = json.loads(request.body.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except (ValueError, UnicodeDecodeError):
        return {}


def _resolve_client_id(request: HttpRequest, body: dict[str, Any] | None = None) -> str:
    header_id = (request.headers.get("X-Client-Id") or "").strip()
    if header_id:
        return header_id[:72]
    if body and isinstance(body.get("client_id"), str) and body["client_id"].strip():
        return body["client_id"].strip()[:72]
    query_id = (request.GET.get("client_id") or "").strip()
    if query_id:
        return query_id[:72]
    if not request.session.session_key:
        request.session.save()
    return f"sess-{request.session.session_key}"[:72]


def _get_client_ip(request: HttpRequest) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _client_engagement_sets(client_id: str) -> tuple[set[int], set[int]]:
    if not client_id:
        return set(), set()
    liked_ids = set(FactLike.objects.filter(client_id=client_id).values_list("fact_id", flat=True))
    bookmarked_ids = set(UserBookmark.objects.filter(client_id=client_id).values_list("fact_id", flat=True))
    return liked_ids, bookmarked_ids


def _is_admin_authenticated(request: HttpRequest) -> bool:
    if request.session.get("factverse_admin") is True:
        return True
    if request.user.is_authenticated and request.user.is_staff:
        return True
    configured_token = getattr(settings, "FACTVERSE_ADMIN_TOKEN", "")
    if configured_token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            provided = auth_header[7:].strip()
            if hmac.compare_digest(provided, configured_token):
                return True
    return False


# ---------------------------------------------------------------------------
# SSR Page Routes & SEO Permalinks
# ---------------------------------------------------------------------------


@ensure_csrf_cookie
@require_GET
def home_page(request: HttpRequest):
    ensure_database_seeded()
    daily = assign_daily_discovery()
    featured = (
        get_approved_facts_queryset().filter(is_featured=True).first()
        or get_approved_facts_queryset().order_by("-obscurity_score").first()
    )
    meta_title = "FACTVERSE – One World. Infinite Discoveries."
    meta_description = (
        "Discover extraordinary, source-verified facts about Space, Earth, Science, "
        "History, the Ocean, Human Psychology, and Unexplained Phenomena."
    )
    structured_data = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "FACTVERSE",
        "alternateName": "FACTVERSE – Discover What You Never Knew",
        "description": meta_description,
        "url": request.build_absolute_uri("/"),
    }
    return render(
        request,
        "facts/index.html",
        {
            "meta_title": meta_title,
            "meta_description": meta_description,
            "og_url": request.build_absolute_uri("/"),
            "og_type": "website",
            "initial_fact_slug": "",
            "initial_category_slug": "",
            "structured_data_json": json.dumps(structured_data),
            "featured_headline": featured.headline if featured else "",
            "daily_headline": daily.headline if daily else "",
        },
    )


@ensure_csrf_cookie
@require_GET
def fact_detail_page(request: HttpRequest, slug: str):
    ensure_database_seeded()
    fact = get_object_or_404(
        Fact.objects.select_related("category", "source"),
        slug=slug,
        approval_status=Fact.ApprovalStatus.APPROVED,
    )
    meta_title = f"{fact.headline} | FACTVERSE"
    meta_description = fact.fact_text[:200]
    structured_data = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": fact.headline,
        "description": fact.fact_text,
        "articleSection": fact.category.name,
        "datePublished": fact.created_at.isoformat(),
        "dateModified": fact.last_verified_at.isoformat(),
        "publisher": {"@type": "Organization", "name": "FACTVERSE"},
        "citation": fact.source_url,
    }
    return render(
        request,
        "facts/index.html",
        {
            "meta_title": meta_title,
            "meta_description": meta_description,
            "og_url": request.build_absolute_uri(f"/fact/{fact.slug}/"),
            "og_type": "article",
            "og_image": fact.image_url,
            "initial_fact_slug": fact.slug,
            "initial_category_slug": fact.category.slug,
            "structured_data_json": json.dumps(structured_data),
        },
    )


@ensure_csrf_cookie
@require_GET
def category_page(request: HttpRequest, slug: str):
    ensure_database_seeded()
    category = get_object_or_404(Category, slug=slug)
    meta_title = f"{category.name} Facts | FACTVERSE"
    meta_description = category.description
    structured_data = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": f"{category.name} – FACTVERSE",
        "description": category.description,
        "url": request.build_absolute_uri(f"/category/{category.slug}/"),
    }
    return render(
        request,
        "facts/index.html",
        {
            "meta_title": meta_title,
            "meta_description": meta_description,
            "og_url": request.build_absolute_uri(f"/category/{category.slug}/"),
            "og_type": "website",
            "initial_fact_slug": "",
            "initial_category_slug": category.slug,
            "structured_data_json": json.dumps(structured_data),
        },
    )


@ensure_csrf_cookie
@require_GET
def admin_dashboard_page(request: HttpRequest):
    ensure_database_seeded()
    return render(
        request,
        "facts/admin_dashboard.html",
        {
            "is_authenticated": _is_admin_authenticated(request),
            "meta_title": "Admin Command Center | FACTVERSE",
        },
    )


# ---------------------------------------------------------------------------
# Public Knowledge & Real-Time Refresh API
# ---------------------------------------------------------------------------


@require_GET
def api_health(request: HttpRequest):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        db_ok = True
    except Exception as exc:
        return JsonResponse({"status": "error", "database": "unreachable", "detail": str(exc)}, status=503)

    ensure_database_seeded()
    summary = get_refresh_summary()
    return JsonResponse({"status": "ok", "database": "connected" if db_ok else "error", **summary})


@require_GET
def api_bootstrap(request: HttpRequest):
    """
    Main application-launch payload.
    Ensures database is seeded, schedules a cache-protected background refresh when stale,
    and returns categories, featured fact, daily discovery, trending, recent, and user state.
    """
    ensure_database_seeded()
    client_id = _resolve_client_id(request)
    liked_ids, bookmarked_ids = _client_engagement_sets(client_id)

    # Trigger controlled background refresh when user opens the app (respects TTL & locks)
    trigger_refresh = request.GET.get("skip_refresh") != "1"
    if trigger_refresh:
        trigger_background_refresh(triggered_by="client_launch")

    categories = Category.objects.annotate(
        approved_count=Count("facts", filter=Q(facts__approval_status=Fact.ApprovalStatus.APPROVED))
    ).order_by("display_order", "name")

    daily = assign_daily_discovery()
    featured = (
        get_approved_facts_queryset().filter(is_featured=True).first()
        or get_approved_facts_queryset().order_by("-obscurity_score").first()
    )
    trending = list(get_trending_facts(limit=6))
    recent = list(get_recently_discovered(limit=6))

    return JsonResponse(
        {
            "categories": [serialize_category(c, fact_count=c.approved_count) for c in categories],
            "featured_fact": serialize_fact(featured, liked_ids=liked_ids, bookmarked_ids=bookmarked_ids) if featured else None,
            "daily_discovery": serialize_fact(daily, liked_ids=liked_ids, bookmarked_ids=bookmarked_ids) if daily else None,
            "trending_facts": [serialize_fact(f, liked_ids=liked_ids, bookmarked_ids=bookmarked_ids) for f in trending],
            "recent_facts": [serialize_fact(f, liked_ids=liked_ids, bookmarked_ids=bookmarked_ids) for f in recent],
            "liked_ids": sorted(liked_ids),
            "bookmarked_ids": sorted(bookmarked_ids),
            "refresh_status": get_refresh_summary(),
        }
    )


@require_POST
def api_refresh(request: HttpRequest):
    """Controlled real-time refresh endpoint with caching, concurrency lock, and rate limiting."""
    client_ip = _get_client_ip(request)
    max_req = getattr(settings, "FACTVERSE_RATE_LIMIT_MAX_REQUESTS", 12)
    window_sec = getattr(settings, "FACTVERSE_RATE_LIMIT_WINDOW_SECONDS", 30)
    allowed, retry_after = check_rate_limit(
        f"refresh:{client_ip}",
        max_requests=max_req,
        window_seconds=window_sec,
    )
    if not allowed:
        return JsonResponse(
            {
                "error": "Refresh rate limit exceeded. Showing cached verified facts.",
                "retry_after_seconds": retry_after,
                "refresh_status": get_refresh_summary(),
            },
            status=429,
        )

    body = _parse_json_body(request)
    force = bool(body.get("force")) and _is_admin_authenticated(request)
    summary = run_content_refresh(triggered_by="client_launch", force=force)
    return JsonResponse({"refresh_status": summary})


@require_GET
def api_facts_list(request: HttpRequest):
    ensure_database_seeded()
    client_id = _resolve_client_id(request)
    liked_ids, bookmarked_ids = _client_engagement_sets(client_id)

    query = request.GET.get("q", "")
    category_slug = request.GET.get("category", "all")
    certainty_level = request.GET.get("certainty", "all")
    sort = request.GET.get("sort", "newest")
    try:
        limit = max(1, min(60, int(request.GET.get("limit", "24"))))
        offset = max(0, int(request.GET.get("offset", "0")))
    except ValueError:
        limit, offset = 24, 0

    qs = search_facts_queryset(
        query=query,
        category_slug=category_slug,
        certainty_level=certainty_level,
        sort=sort,
    )
    total = qs.count()
    items = list(qs[offset : offset + limit])

    return JsonResponse(
        {
            "total": total,
            "limit": limit,
            "offset": offset,
            "facts": [serialize_fact(f, liked_ids=liked_ids, bookmarked_ids=bookmarked_ids) for f in items],
        }
    )


@require_GET
def api_fact_detail(request: HttpRequest, slug: str):
    ensure_database_seeded()
    fact = get_object_or_404(
        Fact.objects.select_related("category", "source"),
        slug=slug,
        approval_status=Fact.ApprovalStatus.APPROVED,
    )
    client_id = _resolve_client_id(request)

    if request.GET.get("track_view", "1") != "0":
        Fact.objects.filter(pk=fact.pk).update(view_count=F("view_count") + 1)
        fact.refresh_from_db(fields=["view_count"])
        FactViewHistory.objects.create(client_id=client_id, fact=fact, context="detail")

    liked_ids, bookmarked_ids = _client_engagement_sets(client_id)
    related = get_related_facts(fact, limit=3)

    return JsonResponse(
        {
            "fact": serialize_fact(fact, liked_ids=liked_ids, bookmarked_ids=bookmarked_ids),
            "related_facts": [serialize_fact(r, liked_ids=liked_ids, bookmarked_ids=bookmarked_ids) for r in related],
        }
    )


@require_POST
def api_surprise_fact(request: HttpRequest):
    """SURPRISE ME! endpoint: picks an obscure, non-repeating, category-diverse fact."""
    ensure_database_seeded()
    body = _parse_json_body(request)
    client_id = _resolve_client_id(request, body)
    exclude_ids = body.get("exclude_ids") or []
    last_category = str(body.get("last_category") or "")

    fact, history_reset = select_surprise_fact(
        client_id=client_id,
        exclude_ids=exclude_ids if isinstance(exclude_ids, list) else [],
        last_category_slug=last_category,
    )
    if not fact:
        return JsonResponse({"error": "No approved facts available yet."}, status=404)

    Fact.objects.filter(pk=fact.pk).update(
        surprise_count=F("surprise_count") + 1,
        view_count=F("view_count") + 1,
    )
    fact.refresh_from_db(fields=["surprise_count", "view_count"])
    FactViewHistory.objects.create(client_id=client_id, fact=fact, context="surprise")

    liked_ids, bookmarked_ids = _client_engagement_sets(client_id)
    related = get_related_facts(fact, limit=2)

    return JsonResponse(
        {
            "fact": serialize_fact(fact, liked_ids=liked_ids, bookmarked_ids=bookmarked_ids),
            "related_facts": [serialize_fact(r, liked_ids=liked_ids, bookmarked_ids=bookmarked_ids) for r in related],
            "history_reset": history_reset,
        }
    )


@require_GET
def api_categories_list(request: HttpRequest):
    ensure_database_seeded()
    categories = Category.objects.annotate(
        approved_count=Count("facts", filter=Q(facts__approval_status=Fact.ApprovalStatus.APPROVED))
    ).order_by("display_order", "name")
    return JsonResponse({"categories": [serialize_category(c, fact_count=c.approved_count) for c in categories]})


@require_GET
def api_random_category(request: HttpRequest):
    ensure_database_seeded()
    client_id = _resolve_client_id(request)
    liked_ids, bookmarked_ids = _client_engagement_sets(client_id)
    exclude_slug = (request.GET.get("exclude") or "").strip()

    categories = list(
        Category.objects.annotate(
            approved_count=Count("facts", filter=Q(facts__approval_status=Fact.ApprovalStatus.APPROVED))
        ).filter(approved_count__gt=0)
    )
    if exclude_slug and len(categories) > 1:
        categories = [c for c in categories if c.slug != exclude_slug]

    if not categories:
        return JsonResponse({"error": "No populated categories available."}, status=404)

    chosen = random.choice(categories)
    facts = list(
        get_approved_facts_queryset()
        .filter(category=chosen)
        .order_by("-obscurity_score", "-created_at")[:12]
    )
    return JsonResponse(
        {
            "category": serialize_category(chosen, fact_count=chosen.approved_count),
            "facts": [serialize_fact(f, liked_ids=liked_ids, bookmarked_ids=bookmarked_ids) for f in facts],
        }
    )


@require_POST
def api_toggle_like(request: HttpRequest, slug: str):
    fact = get_object_or_404(Fact, slug=slug, approval_status=Fact.ApprovalStatus.APPROVED)
    body = _parse_json_body(request)
    client_id = _resolve_client_id(request, body)

    existing = FactLike.objects.filter(client_id=client_id, fact=fact).first()
    if existing:
        existing.delete()
        Fact.objects.filter(pk=fact.pk, like_count__gt=0).update(like_count=F("like_count") - 1)
        liked = False
    else:
        FactLike.objects.create(client_id=client_id, fact=fact)
        Fact.objects.filter(pk=fact.pk).update(like_count=F("like_count") + 1)
        liked = True

    fact.refresh_from_db(fields=["like_count"])
    return JsonResponse({"liked": liked, "like_count": fact.like_count, "fact_id": fact.id})


@require_POST
def api_toggle_bookmark(request: HttpRequest, slug: str):
    fact = get_object_or_404(Fact, slug=slug, approval_status=Fact.ApprovalStatus.APPROVED)
    body = _parse_json_body(request)
    client_id = _resolve_client_id(request, body)

    existing = UserBookmark.objects.filter(client_id=client_id, fact=fact).first()
    if existing:
        existing.delete()
        Fact.objects.filter(pk=fact.pk, bookmark_count__gt=0).update(bookmark_count=F("bookmark_count") - 1)
        bookmarked = False
    else:
        UserBookmark.objects.create(client_id=client_id, fact=fact)
        Fact.objects.filter(pk=fact.pk).update(bookmark_count=F("bookmark_count") + 1)
        bookmarked = True

    fact.refresh_from_db(fields=["bookmark_count"])
    return JsonResponse({"bookmarked": bookmarked, "bookmark_count": fact.bookmark_count, "fact_id": fact.id})


@require_POST
def api_record_share(request: HttpRequest, slug: str):
    fact = get_object_or_404(Fact, slug=slug, approval_status=Fact.ApprovalStatus.APPROVED)
    Fact.objects.filter(pk=fact.pk).update(share_count=F("share_count") + 1)
    fact.refresh_from_db(fields=["share_count"])
    return JsonResponse(
        {
            "share_count": fact.share_count,
            "share_url": request.build_absolute_uri(f"/fact/{fact.slug}/"),
            "headline": fact.headline,
        }
    )


@require_POST
def api_flag_fact(request: HttpRequest, slug: str):
    fact = get_object_or_404(Fact, slug=slug)
    body = _parse_json_body(request)
    reason = str(body.get("reason") or "Accuracy or source verification requested by visitor.").strip()[:500]
    timestamp_tag = timezone.now().strftime("%Y-%m-%d %H:%M UTC")
    combined_note = f"[{timestamp_tag}] {reason}"
    new_reason = f"{fact.flag_reason}\n{combined_note}".strip() if fact.flag_reason else combined_note

    fact.flag_count += 1
    fact.flag_reason = new_reason
    if fact.approval_status == Fact.ApprovalStatus.APPROVED and fact.flag_count >= 2:
        fact.approval_status = Fact.ApprovalStatus.FLAGGED
    fact.save(update_fields=["flag_count", "flag_reason", "approval_status"])

    return JsonResponse(
        {
            "flagged": True,
            "flag_count": fact.flag_count,
            "approval_status": fact.approval_status,
            "message": "Thank you. This fact has been queued for verification review.",
        }
    )


@require_GET
def api_bookmarks_list(request: HttpRequest):
    ensure_database_seeded()
    client_id = _resolve_client_id(request)
    liked_ids, bookmarked_ids = _client_engagement_sets(client_id)
    bookmarks = (
        UserBookmark.objects.filter(client_id=client_id, fact__approval_status=Fact.ApprovalStatus.APPROVED)
        .select_related("fact", "fact__category", "fact__source")
        .order_by("-created_at")
    )
    return JsonResponse(
        {
            "facts": [
                serialize_fact(b.fact, liked_ids=liked_ids, bookmarked_ids=bookmarked_ids)
                for b in bookmarks
            ]
        }
    )


# ---------------------------------------------------------------------------
# Protected Admin Dashboard API
# ---------------------------------------------------------------------------


@require_POST
def api_admin_login(request: HttpRequest):
    body = _parse_json_body(request)
    username = str(body.get("username") or "").strip()
    password = str(body.get("password") or "").strip()

    expected_user = getattr(settings, "FACTVERSE_ADMIN_USERNAME", "admin")
    expected_pass = getattr(settings, "FACTVERSE_ADMIN_PASSWORD", "factverse-admin-2026")

    if hmac.compare_digest(username, expected_user) and hmac.compare_digest(password, expected_pass):
        request.session["factverse_admin"] = True
        return JsonResponse({"authenticated": True})

    return JsonResponse({"authenticated": False, "error": "Invalid admin credentials."}, status=401)


@require_POST
def api_admin_logout(request: HttpRequest):
    request.session.pop("factverse_admin", None)
    return JsonResponse({"authenticated": False})


@require_GET
def api_admin_overview(request: HttpRequest):
    if not _is_admin_authenticated(request):
        return JsonResponse({"error": "Admin authentication required."}, status=401)

    ensure_database_seeded()
    status_filter = request.GET.get("status", "all")
    search = request.GET.get("q", "").strip()

    facts_qs = Fact.objects.select_related("category", "source").order_by("-created_at")
    if status_filter and status_filter != "all":
        facts_qs = facts_qs.filter(approval_status=status_filter)
    if search:
        facts_qs = facts_qs.filter(
            Q(headline__icontains=search)
            | Q(fact_text__icontains=search)
            | Q(source_name__icontains=search)
        )

    categories = Category.objects.annotate(total_count=Count("facts")).order_by("display_order")
    logs = ContentRefreshLog.objects.order_by("-started_at")[:25]

    return JsonResponse(
        {
            "stats": {
                "total_facts": Fact.objects.count(),
                "approved_facts": Fact.objects.filter(approval_status=Fact.ApprovalStatus.APPROVED).count(),
                "pending_review": Fact.objects.filter(approval_status=Fact.ApprovalStatus.PENDING_REVIEW).count(),
                "flagged_facts": Fact.objects.filter(approval_status=Fact.ApprovalStatus.FLAGGED).count(),
                "rejected_facts": Fact.objects.filter(approval_status=Fact.ApprovalStatus.REJECTED).count(),
                "live_facts": Fact.objects.filter(is_live_fetched=True).count(),
            },
            "refresh_status": get_refresh_summary(),
            "facts": [serialize_fact(f) for f in facts_qs[:150]],
            "categories": [serialize_category(c, fact_count=c.total_count) for c in categories],
            "refresh_logs": [serialize_refresh_log(log) for log in logs],
        }
    )


@require_POST
def api_admin_create_fact(request: HttpRequest):
    if not _is_admin_authenticated(request):
        return JsonResponse({"error": "Admin authentication required."}, status=401)

    body = _parse_json_body(request)
    category = Category.objects.filter(slug=body.get("category_slug")).first()
    if not category:
        return JsonResponse({"error": "Valid category_slug is required."}, status=400)

    headline = str(body.get("headline") or "")
    fact_text = str(body.get("fact_text") or "")
    explanation = str(body.get("explanation") or "")
    source_name = str(body.get("source_name") or "")
    source_url = str(body.get("source_url") or "")
    certainty_level = str(body.get("certainty_level") or Fact.CertaintyLevel.ESTABLISHED_FACT)

    validation = validate_fact_payload(
        headline=headline,
        fact_text=fact_text,
        explanation=explanation,
        source_url=source_url,
        certainty_level=certainty_level,
    )
    if not validation.is_valid:
        return JsonResponse({"error": validation.reason}, status=400)

    fact, outcome = persist_verified_fact(
        category=category,
        headline=headline,
        fact_text=fact_text,
        explanation=explanation,
        source_name=source_name or validation.domain,
        source_url=source_url,
        tags=body.get("tags") if isinstance(body.get("tags"), list) else [],
        image_url=str(body.get("image_url") or ""),
        certainty_level=certainty_level,
        obscurity_score=int(body.get("obscurity_score") or 85),
        is_featured=bool(body.get("is_featured")),
        is_daily_pick=bool(body.get("is_daily_pick")),
        force_approved=bool(body.get("approve_immediately", True)),
    )
    if outcome == "duplicate":
        return JsonResponse({"error": "Duplicate or near-duplicate fact already exists."}, status=409)
    if not fact:
        return JsonResponse({"error": "Could not save fact."}, status=400)

    return JsonResponse({"fact": serialize_fact(fact), "outcome": outcome}, status=201)


@require_http_methods(["PATCH", "DELETE"])
def api_admin_fact_detail(request: HttpRequest, fact_id: int):
    if not _is_admin_authenticated(request):
        return JsonResponse({"error": "Admin authentication required."}, status=401)

    fact = get_object_or_404(Fact, pk=fact_id)
    if request.method == "DELETE":
        fact.delete()
        return JsonResponse({"deleted": True, "id": fact_id})

    body = _parse_json_body(request)
    editable_fields = ("headline", "fact_text", "explanation", "source_name", "source_url", "image_url", "certainty_level", "approval_status")
    for field in editable_fields:
        if field in body and isinstance(body[field], str):
            setattr(fact, field, body[field].strip())

    if "category_slug" in body:
        cat = Category.objects.filter(slug=body["category_slug"]).first()
        if cat:
            fact.category = cat

    if "obscurity_score" in body:
        fact.obscurity_score = max(1, min(100, int(body["obscurity_score"])))

    if "is_featured" in body:
        if body["is_featured"]:
            Fact.objects.filter(is_featured=True).exclude(pk=fact.pk).update(is_featured=False)
        fact.is_featured = bool(body["is_featured"])

    if "is_daily_pick" in body:
        if body["is_daily_pick"]:
            Fact.objects.filter(is_daily_pick=True).exclude(pk=fact.pk).update(is_daily_pick=False)
            fact.daily_pick_date = timezone.localdate()
        fact.is_daily_pick = bool(body["is_daily_pick"])

    if fact.approval_status == Fact.ApprovalStatus.APPROVED:
        fact.last_verified_at = timezone.now()

    fact.save()
    return JsonResponse({"fact": serialize_fact(fact)})


@require_http_methods(["PATCH"])
def api_admin_category_detail(request: HttpRequest, category_id: int):
    if not _is_admin_authenticated(request):
        return JsonResponse({"error": "Admin authentication required."}, status=401)

    category = get_object_or_404(Category, pk=category_id)
    body = _parse_json_body(request)
    for field in ("name", "description", "accent_color", "secondary_color"):
        if field in body and isinstance(body[field], str) and body[field].strip():
            setattr(category, field, body[field].strip())
    category.save()
    return JsonResponse({"category": serialize_category(category)})


@require_POST
def api_admin_refresh(request: HttpRequest):
    if not _is_admin_authenticated(request):
        return JsonResponse({"error": "Admin authentication required."}, status=401)

    summary = run_content_refresh(triggered_by="admin", force=True)
    latest_log = ContentRefreshLog.objects.order_by("-started_at").first()
    return JsonResponse(
        {
            "refresh_status": summary,
            "latest_log": serialize_refresh_log(latest_log) if latest_log else None,
        }
    )
