"""Automated unit and integration tests for FACTVERSE."""

from __future__ import annotations

import json
from unittest.mock import patch

from django.test import Client, TestCase, override_settings

from facts.models import Category, ContentRefreshLog, Fact, FactLike, UserBookmark
from facts.services.providers import ProviderFetchResult
from facts.services.rate_limit import reset_rate_limits
from facts.services.refresh_engine import run_content_refresh
from facts.services.seed_data import ensure_seed_data
from facts.services.validation import persist_verified_fact, validate_fact_payload


class FactverseValidationTests(TestCase):
    def setUp(self):
        ensure_seed_data()
        self.space = Category.objects.get(slug="space-and-universe")

    def test_seed_bank_creates_all_ten_categories_and_facts(self):
        self.assertEqual(Category.objects.count(), 10)
        self.assertGreaterEqual(Fact.objects.filter(approval_status=Fact.ApprovalStatus.APPROVED).count(), 50)
        self.assertTrue(Fact.objects.filter(is_featured=True).exists())
        self.assertTrue(Fact.objects.filter(is_daily_pick=True).exists())

    def test_rejects_unsupported_percentage_clickbait(self):
        result = validate_fact_payload(
            headline="Only 1% of people know this secret about black holes",
            fact_text="Black holes warp spacetime near the event horizon significantly.",
            explanation="General relativity predicts extreme gravitational time dilation near massive singularities.",
            source_url="https://science.nasa.gov/universe/black-holes/",
        )
        self.assertFalse(result.is_valid)
        self.assertEqual(result.approval_status, Fact.ApprovalStatus.REJECTED)

    def test_unlisted_domain_routes_to_pending_review_and_deduplicates(self):
        fact1, outcome1 = persist_verified_fact(
            category=self.space,
            headline="Exoplanet Wasp-76b Experiences Molten Iron Rain on Its Nightside",
            fact_text="Tidally locked exoplanet WASP-76b vaporizes iron on its blazing dayside and condenses iron rain on its cooler nightside.",
            explanation="High-resolution ESPRESSO spectrograph observations on the VLT detected neutral iron vapor disappearing across the evening terminator.",
            source_name="Independent Science Blog",
            source_url="https://example-astronomy-blog.org/wasp-76b",
        )
        self.assertIsNotNone(fact1)
        self.assertEqual(outcome1, Fact.ApprovalStatus.PENDING_REVIEW)

        # Duplicate check must block identical/near-identical re-submission
        fact2, outcome2 = persist_verified_fact(
            category=self.space,
            headline="Exoplanet Wasp-76b Experiences Molten Iron Rain on Its Nightside",
            fact_text="Tidally locked exoplanet WASP-76b vaporizes iron on its blazing dayside and condenses iron rain on its cooler nightside.",
            explanation="Spectrograph measurements confirmed gaseous iron on the hot side and condensation across the night terminator.",
            source_name="NASA",
            source_url="https://science.nasa.gov/",
        )
        self.assertIsNone(fact2)
        self.assertEqual(outcome2, "duplicate")


class FactverseRefreshEngineTests(TestCase):
    def setUp(self):
        ensure_seed_data()
        reset_rate_limits()

    def test_refresh_engine_approves_trusted_live_facts_and_honors_cache_ttl(self):
        call_count = 0

        def fake_provider():
            nonlocal call_count
            call_count += 1
            return ProviderFetchResult(
                provider="fake_nasa",
                is_live=True,
                candidates=[
                    {
                        "category_slug": "space-and-universe",
                        "headline": "JWST Spots Complex Carbon Molecules in Early Galaxy Dust",
                        "fact_text": "The James Webb Space Telescope detected polycyclic aromatic hydrocarbons in a galaxy seen just 1.5 billion years after the Big Bang.",
                        "explanation": "Using MIRI infrared spectroscopy, astronomers identified organic carbon ring signatures far earlier in cosmic history than previously observed.",
                        "source_name": "NASA Webb Mission",
                        "source_url": "https://science.nasa.gov/mission/webb/",
                        "tags": ["jwst", "cosmology"],
                        "obscurity_score": 93,
                        "is_live_fetched": True,
                    }
                ],
            )

        summary1 = run_content_refresh(triggered_by="test", force=True, providers=(fake_provider,))
        self.assertEqual(call_count, 1)
        self.assertEqual(summary1["refresh_outcome"], ContentRefreshLog.Status.SUCCESS)
        self.assertEqual(summary1["new_facts_added"], 1)
        self.assertTrue(Fact.objects.filter(headline__icontains="JWST Spots Complex Carbon").exists())

        # Second call within TTL should return cached without invoking provider again
        summary2 = run_content_refresh(triggered_by="test", force=False, providers=(fake_provider,))
        self.assertEqual(call_count, 1)
        self.assertEqual(summary2["refresh_outcome"], "cached")

    def test_refresh_engine_falls_back_cleanly_when_external_api_fails(self):
        def failing_provider():
            return ProviderFetchResult(provider="offline_feed", candidates=[], is_live=False, error="Network unreachable")

        initial_count = Fact.objects.filter(approval_status=Fact.ApprovalStatus.APPROVED).count()
        summary = run_content_refresh(triggered_by="test", force=True, providers=(failing_provider,))
        self.assertEqual(summary["refresh_outcome"], ContentRefreshLog.Status.FAILED)
        self.assertEqual(summary["total_approved_facts"], initial_count)
        self.assertIn("Network unreachable", summary["last_error"])


class FactverseApiAndFrontendTests(TestCase):
    def setUp(self):
        ensure_seed_data()
        reset_rate_limits()
        self.client = Client()
        self.headers = {"HTTP_X_CLIENT_ID": "test-client-abc"}

    def test_ssr_pages_and_seo_meta(self):
        home_resp = self.client.get("/")
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, "The World Is More Interesting Than You Think.")
        self.assertContains(home_resp, "FACTVERSE – One World. Infinite Discoveries.")

        sample_fact = Fact.objects.filter(approval_status=Fact.ApprovalStatus.APPROVED).first()
        fact_resp = self.client.get(f"/fact/{sample_fact.slug}/")
        self.assertEqual(fact_resp.status_code, 200)
        self.assertContains(fact_resp, sample_fact.headline)

        cat_resp = self.client.get("/category/space-and-universe/")
        self.assertEqual(cat_resp.status_code, 200)
        self.assertContains(cat_resp, "Space &amp; Universe")

    def test_bootstrap_and_search_and_random_category(self):
        boot = self.client.get("/api/bootstrap/?skip_refresh=1", **self.headers)
        self.assertEqual(boot.status_code, 200)
        payload = boot.json()
        self.assertEqual(len(payload["categories"]), 10)
        self.assertIsNotNone(payload["featured_fact"])
        self.assertIsNotNone(payload["daily_discovery"])

        search = self.client.get("/api/facts/?q=neutron&category=space-and-universe")
        self.assertEqual(search.status_code, 200)
        self.assertGreaterEqual(search.json()["total"], 1)

        rand_cat = self.client.get("/api/categories/random/")
        self.assertEqual(rand_cat.status_code, 200)
        self.assertIn("category", rand_cat.json())
        self.assertGreaterEqual(len(rand_cat.json()["facts"]), 1)

    def test_surprise_me_avoids_immediate_repeats_and_mixes_categories(self):
        seen_ids = []
        last_cat = ""
        for _ in range(5):
            resp = self.client.post(
                "/api/facts/surprise/",
                data=json.dumps({
                    "client_id": "surprise-tester",
                    "exclude_ids": seen_ids,
                    "last_category": last_cat,
                }),
                content_type="application/json",
            )
            self.assertEqual(resp.status_code, 200)
            fact = resp.json()["fact"]
            self.assertNotIn(fact["id"], seen_ids)
            if last_cat:
                self.assertNotEqual(fact["category"]["slug"], last_cat)
            seen_ids.append(fact["id"])
            last_cat = fact["category"]["slug"]

    def test_like_bookmark_share_and_flag_persistence(self):
        fact = Fact.objects.filter(approval_status=Fact.ApprovalStatus.APPROVED).first()

        like_resp = self.client.post(f"/api/facts/{fact.slug}/like/", data="{}", content_type="application/json", **self.headers)
        self.assertEqual(like_resp.status_code, 200)
        self.assertTrue(like_resp.json()["liked"])
        self.assertEqual(FactLike.objects.filter(fact=fact).count(), 1)

        bm_resp = self.client.post(f"/api/facts/{fact.slug}/bookmark/", data="{}", content_type="application/json", **self.headers)
        self.assertEqual(bm_resp.status_code, 200)
        self.assertTrue(bm_resp.json()["bookmarked"])
        self.assertEqual(UserBookmark.objects.filter(fact=fact).count(), 1)

        bm_list = self.client.get("/api/bookmarks/", **self.headers)
        self.assertEqual(len(bm_list.json()["facts"]), 1)

        share_resp = self.client.post(f"/api/facts/{fact.slug}/share/", data="{}", content_type="application/json", **self.headers)
        self.assertEqual(share_resp.status_code, 200)
        self.assertEqual(share_resp.json()["share_count"], 1)

        flag_resp = self.client.post(
            f"/api/facts/{fact.slug}/flag/",
            data=json.dumps({"reason": "Check citation year"}),
            content_type="application/json",
            **self.headers,
        )
        self.assertEqual(flag_resp.status_code, 200)
        fact.refresh_from_db()
        self.assertEqual(fact.flag_count, 1)

    @override_settings(FACTVERSE_RATE_LIMIT_MAX_REQUESTS=2, FACTVERSE_RATE_LIMIT_WINDOW_SECONDS=60)
    @patch("facts.views.run_content_refresh", return_value={"refresh_outcome": "cached"})
    def test_refresh_endpoint_rate_limiting(self, _mock_refresh):
        r1 = self.client.post("/api/refresh/", data="{}", content_type="application/json")
        r2 = self.client.post("/api/refresh/", data="{}", content_type="application/json")
        r3 = self.client.post("/api/refresh/", data="{}", content_type="application/json")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r3.status_code, 429)

    def test_protected_admin_workflow(self):
        unauth = self.client.get("/api/admin/overview/")
        self.assertEqual(unauth.status_code, 401)

        bad_login = self.client.post(
            "/api/admin/login/",
            data=json.dumps({"username": "admin", "password": "wrong"}),
            content_type="application/json",
        )
        self.assertEqual(bad_login.status_code, 401)

        good_login = self.client.post(
            "/api/admin/login/",
            data=json.dumps({"username": "admin", "password": "factverse-admin-2026"}),
            content_type="application/json",
        )
        self.assertEqual(good_login.status_code, 200)

        overview = self.client.get("/api/admin/overview/")
        self.assertEqual(overview.status_code, 200)
        self.assertIn("refresh_logs", overview.json())

        create_resp = self.client.post(
            "/api/admin/facts/",
            data=json.dumps({
                "category_slug": "ocean-and-marine-life",
                "headline": "Hydrothermal Vent Shrimp See Faint Thermal Glow Humans Cannot Detect",
                "fact_text": "Rimicaris exoculata shrimp living near deep Atlantic hydrothermal vents possess dorsal organs tuned to dim thermal radiation.",
                "explanation": "In pitch-black waters 3,600 meters deep, superheated 350°C mineral vents emit faint blackbody infrared/near-visible glow that guides vent shrimp toward nutrients without burning them.",
                "source_name": "Woods Hole Oceanographic Institution",
                "source_url": "https://www.whoi.edu/",
                "certainty_level": "established_fact",
                "obscurity_score": 95,
            }),
            content_type="application/json",
        )
        self.assertEqual(create_resp.status_code, 201)
        created_id = create_resp.json()["fact"]["id"]

        patch_resp = self.client.patch(
            f"/api/admin/facts/{created_id}/",
            data=json.dumps({"approval_status": "rejected"}),
            content_type="application/json",
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.assertEqual(patch_resp.json()["fact"]["approval_status"], "rejected")

        del_resp = self.client.delete(f"/api/admin/facts/{created_id}/")
        self.assertEqual(del_resp.status_code, 200)
