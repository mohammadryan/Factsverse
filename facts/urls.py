"""URL routing for FACTVERSE pages and REST API."""

from django.urls import path
from facts import views

urlpatterns = [
    # SSR Pages & Permalinks
    path("", views.home_page, name="home"),
    path("fact/<slug:slug>/", views.fact_detail_page, name="fact_detail_page"),
    path("category/<slug:slug>/", views.category_page, name="category_page"),
    path("admin-dashboard/", views.admin_dashboard_page, name="admin_dashboard_page"),

    # Public API
    path("api/health/", views.api_health, name="api_health"),
    path("api/bootstrap/", views.api_bootstrap, name="api_bootstrap"),
    path("api/refresh/", views.api_refresh, name="api_refresh"),
    path("api/facts/", views.api_facts_list, name="api_facts_list"),
    path("api/facts/surprise/", views.api_surprise_fact, name="api_surprise_fact"),
    path("api/facts/<slug:slug>/", views.api_fact_detail, name="api_fact_detail"),
    path("api/facts/<slug:slug>/like/", views.api_toggle_like, name="api_toggle_like"),
    path("api/facts/<slug:slug>/bookmark/", views.api_toggle_bookmark, name="api_toggle_bookmark"),
    path("api/facts/<slug:slug>/share/", views.api_record_share, name="api_record_share"),
    path("api/facts/<slug:slug>/flag/", views.api_flag_fact, name="api_flag_fact"),
    path("api/categories/", views.api_categories_list, name="api_categories_list"),
    path("api/categories/random/", views.api_random_category, name="api_random_category"),
    path("api/bookmarks/", views.api_bookmarks_list, name="api_bookmarks_list"),

    # Protected Admin API
    path("api/admin/login/", views.api_admin_login, name="api_admin_login"),
    path("api/admin/logout/", views.api_admin_logout, name="api_admin_logout"),
    path("api/admin/overview/", views.api_admin_overview, name="api_admin_overview"),
    path("api/admin/facts/", views.api_admin_create_fact, name="api_admin_create_fact"),
    path("api/admin/facts/<int:fact_id>/", views.api_admin_fact_detail, name="api_admin_fact_detail"),
    path("api/admin/categories/<int:category_id>/", views.api_admin_category_detail, name="api_admin_category_detail"),
    path("api/admin/refresh/", views.api_admin_refresh, name="api_admin_refresh"),
]
