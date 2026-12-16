"""Django admin registration for FACTVERSE models."""

from django.contrib import admin
from facts.models import Category, ContentRefreshLog, Fact, FactLike, FactViewHistory, Source, UserBookmark


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "display_order", "accent_color")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("name", "domain", "authority_tier", "is_verified_provider")
    list_filter = ("authority_tier", "is_verified_provider")


@admin.register(Fact)
class FactAdmin(admin.ModelAdmin):
    list_display = (
        "headline",
        "category",
        "approval_status",
        "certainty_level",
        "obscurity_score",
        "view_count",
        "like_count",
        "is_live_fetched",
    )
    list_filter = ("approval_status", "certainty_level", "category", "is_live_fetched")
    search_fields = ("headline", "fact_text", "explanation", "source_name")


@admin.register(ContentRefreshLog)
class ContentRefreshLogAdmin(admin.ModelAdmin):
    list_display = ("started_at", "status", "provider", "triggered_by", "facts_fetched", "facts_approved", "duplicates_skipped")
    list_filter = ("status", "triggered_by", "is_live")


admin.site.register(UserBookmark)
admin.site.register(FactLike)
admin.site.register(FactViewHistory)
