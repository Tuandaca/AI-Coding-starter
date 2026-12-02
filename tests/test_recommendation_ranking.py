#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recommendation ranking tests (catalog-declared intent).

The resolver must rank equal-coverage bundles by the project type's ORDERED
recommendation list declared in ``catalog/project-types.yaml``
(``example_bundles``), never by alphabetical bundle id.

Product intent pinned here:
  * portfolio / landing-page default to react-static (static, no backend)
  * blog-content defaults to react-static
  * fullstack-application defaults to nextjs-supabase
  * dashboard defaults to nextjs-dotnet-postgres

Deterministic, offline, no writes.
"""
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.catalog_loader import load_catalog
from core.resolver import UNLISTED_RECOMMENDATION_RANK, recommendation_ranking, resolve

CATALOG_DIR = REPO_ROOT / "catalog"


class TestRecommendationRanking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog(CATALOG_DIR)

    def _top_for_defaults(self, project_type_id: str) -> str:
        defaults = [
            str(c)
            for c in self.catalog.project_types[project_type_id].default_capabilities
        ]
        result = resolve(project_type_id, defaults, self.catalog)
        self.assertTrue(result.ok, result.rejection_reason)
        return result.recommended_bundle.bundle_id

    def test_ranking_is_the_catalog_declared_order(self):
        for project_type_id, project_type in self.catalog.project_types.items():
            with self.subTest(project_type=project_type_id):
                ranking = recommendation_ranking(project_type_id, self.catalog)
                declared = [str(b) for b in project_type.example_bundles]
                self.assertEqual(sorted(ranking, key=ranking.get), declared)

    def test_unknown_project_type_has_no_ranking(self):
        self.assertEqual(recommendation_ranking("does-not-exist", self.catalog), {})

    def test_unlisted_bundles_rank_after_listed_bundles(self):
        ranking = recommendation_ranking("portfolio", self.catalog)
        self.assertNotIn("nextjs-supabase", ranking)
        for rank in ranking.values():
            self.assertLess(rank, UNLISTED_RECOMMENDATION_RANK)

    def test_portfolio_defaults_to_react_static(self):
        self.assertEqual(self._top_for_defaults("portfolio"), "react-static")

    def test_landing_page_defaults_to_react_static(self):
        self.assertEqual(self._top_for_defaults("landing-page"), "react-static")

    def test_blog_content_defaults_to_react_static(self):
        self.assertEqual(self._top_for_defaults("blog-content"), "react-static")

    def test_fullstack_defaults_to_nextjs_supabase(self):
        self.assertEqual(self._top_for_defaults("fullstack-application"),
                         "nextjs-supabase")

    def test_dashboard_defaults_to_nextjs_dotnet_postgres(self):
        self.assertEqual(self._top_for_defaults("dashboard"),
                         "nextjs-dotnet-postgres")

    def test_zero_capability_project_type_follows_catalog_order(self):
        """All portfolio candidates tie on coverage: catalog order decides."""
        result = resolve("portfolio", [], self.catalog)
        self.assertTrue(result.ok, result.rejection_reason)
        ranked = [b.bundle_id for b in result.bundles]
        declared = [
            str(b) for b in self.catalog.project_types["portfolio"].example_bundles
        ]
        self.assertEqual(ranked, declared)

    def test_capability_coverage_still_beats_declared_order(self):
        """Declared order is a tie-break; a better-covered bundle always wins.

        SaaS lists nextjs-supabase first, but nextjs-dotnet-postgres covers
        payments AND subscriptions, so coverage must win.
        """
        result = resolve(
            "saas", ["authentication", "payments", "subscriptions"], self.catalog
        )
        self.assertTrue(result.ok, result.rejection_reason)
        top = result.recommended_bundle
        self.assertEqual(top.bundle_id, "nextjs-dotnet-postgres")
        coverage = {b.bundle_id: b.coverage for b in result.bundles}
        self.assertGreaterEqual(top.coverage, 3)
        self.assertGreater(top.coverage, coverage.get("nextjs-supabase", 0))

    def test_explicit_preference_still_wins_ties(self):
        result = resolve(
            "portfolio", [], self.catalog, preferred_bundle_id="nextjs-vercel"
        )
        self.assertTrue(result.ok, result.rejection_reason)
        self.assertEqual(result.recommended_bundle.bundle_id, "nextjs-vercel")


if __name__ == "__main__":
    unittest.main(verbosity=2)
