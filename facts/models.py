"""Database models for FACTVERSE."""

import hashlib
import re
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


def normalize_fact_fingerprint(headline: str, fact_text: str) -> str:
    """Create a deterministic SHA-256 fingerprint for duplicate detection."""
    combined = f"{headline} {fact_text}".lower().strip()
    normalized = re.sub(r"[^a-z0-9\s]", "", combined)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=110, unique=True)
    description = models.TextField()
    icon_name = models.CharField(max_length=50, default="sparkles")
    accent_color = models.CharField(max_length=20, default="#22d3ee")
    secondary_color = models.CharField(max_length=20, default="#8b5cf6")
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name_plural = "Categories"

    def __str__(self) -> str:
        return self.name


class Source(models.Model):
    class AuthorityTier(models.TextChoices):
        TIER_1_PRIMARY = "tier_1_primary", "Primary Scientific / Space / Gov Agency"
        TIER_2_ENCYCLOPEDIC = "tier_2_encyclopedic", "Peer-Reviewed / University / Reference"
        TIER_3_CURATED = "tier_3_curated", "Verified Museum / Publication"

    name = models.CharField(max_length=140, unique=True)
    slug = models.SlugField(max_length=150, unique=True)
    domain = models.CharField(max_length=150, db_index=True)
    base_url = models.URLField(max_length=300)
    authority_tier = models.CharField(
        max_length=30,
        choices=AuthorityTier.choices,
        default=AuthorityTier.TIER_2_ENCYCLOPEDIC,
    )
    description = models.TextField(blank=True)
    is_verified_provider = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["authority_tier", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.domain})"


class Fact(models.Model):
    class CertaintyLevel(models.TextChoices):
        ESTABLISHED_FACT = "established_fact", "Established Scientific Fact"
        SCIENTIFIC_THEORY = "scientific_theory", "Scientific Theory / Hypothesis"
        HISTORICAL_INTERPRETATION = "historical_interpretation", "Historical Record & Interpretation"
        UNEXPLAINED_PHENOMENON = "unexplained_phenomenon", "Unexplained Phenomenon"

    class ApprovalStatus(models.TextChoices):
        APPROVED = "approved", "Approved"
        PENDING_REVIEW = "pending_review", "Pending Review"
        FLAGGED = "flagged", "Flagged for Review"
        REJECTED = "rejected", "Rejected"

    slug = models.SlugField(max_length=180, unique=True)
    headline = models.CharField(max_length=220)
    fact_text = models.TextField()
    explanation = models.TextField()
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="facts")
    source = models.ForeignKey(
        Source,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="facts",
    )
    source_name = models.CharField(max_length=160)
    source_url = models.URLField(max_length=500)
    secondary_sources = models.JSONField(default=list, blank=True)
    tags = models.JSONField(default=list, blank=True)
    image_url = models.CharField(max_length=600, blank=True)
    visual_theme = models.CharField(max_length=60, default="cosmic-grid")

    certainty_level = models.CharField(
        max_length=36,
        choices=CertaintyLevel.choices,
        default=CertaintyLevel.ESTABLISHED_FACT,
    )
    approval_status = models.CharField(
        max_length=24,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.APPROVED,
        db_index=True,
    )
    obscurity_score = models.PositiveSmallIntegerField(default=75)
    is_featured = models.BooleanField(default=False, db_index=True)
    is_daily_pick = models.BooleanField(default=False, db_index=True)
    daily_pick_date = models.DateField(null=True, blank=True, db_index=True)
    is_live_fetched = models.BooleanField(default=False)

    view_count = models.PositiveIntegerField(default=0)
    like_count = models.PositiveIntegerField(default=0)
    bookmark_count = models.PositiveIntegerField(default=0)
    share_count = models.PositiveIntegerField(default=0)
    surprise_count = models.PositiveIntegerField(default=0)

    flag_count = models.PositiveIntegerField(default=0)
    flag_reason = models.TextField(blank=True)

    content_hash = models.CharField(max_length=64, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_verified_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["approval_status", "category"]),
            models.Index(fields=["approval_status", "-obscurity_score", "view_count"]),
        ]

    def save(self, *args, **kwargs):
        if not self.content_hash:
            self.content_hash = normalize_fact_fingerprint(self.headline, self.fact_text)
        if not self.slug:
            base = slugify(self.headline)[:140] or "discovery"
            candidate = base
            counter = 1
            while Fact.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                candidate = f"{base}-{counter}"
                counter += 1
            self.slug = candidate
        super().save(*args, **kwargs)

    @property
    def engagement_score(self) -> int:
        return self.view_count + (self.like_count * 4) + (self.bookmark_count * 5) + (self.share_count * 3)

    def __str__(self) -> str:
        return self.headline


class UserBookmark(models.Model):
    client_id = models.CharField(max_length=80, db_index=True)
    fact = models.ForeignKey(Fact, on_delete=models.CASCADE, related_name="bookmarks")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["client_id", "fact"], name="unique_client_bookmark")
        ]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.client_id[:8]} -> {self.fact.slug}"


class FactLike(models.Model):
    client_id = models.CharField(max_length=80, db_index=True)
    fact = models.ForeignKey(Fact, on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["client_id", "fact"], name="unique_client_like")
        ]
        ordering = ["-created_at"]


class FactViewHistory(models.Model):
    client_id = models.CharField(max_length=80, db_index=True)
    fact = models.ForeignKey(Fact, on_delete=models.CASCADE, related_name="view_history")
    context = models.CharField(max_length=32, default="explore")
    viewed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-viewed_at"]


class ContentRefreshLog(models.Model):
    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        SUCCESS = "success", "Success"
        PARTIAL = "partial", "Partial Success"
        CACHED = "cached", "Served from Cache"
        FAILED = "failed", "Failed (Fallback Active)"

    started_at = models.DateTimeField(default=timezone.now, db_index=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RUNNING)
    provider = models.CharField(max_length=80, default="all")
    triggered_by = models.CharField(max_length=40, default="client_launch")
    facts_fetched = models.PositiveIntegerField(default=0)
    facts_approved = models.PositiveIntegerField(default=0)
    facts_pending = models.PositiveIntegerField(default=0)
    duplicates_skipped = models.PositiveIntegerField(default=0)
    is_live = models.BooleanField(default=False)
    error_message = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"[{self.status}] {self.provider} @ {self.started_at:%Y-%m-%d %H:%M}"
