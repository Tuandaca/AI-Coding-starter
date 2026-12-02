#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Team pack defaults: greenfield first, phase-aware.

A brand-new project must never default to a maintenance pack. Every project
type's first (Enter-selected) pack is the greenfield pack ``startup-mvp``;
bug-fix/refactor only lead once state.yaml reports a production/maintenance
phase.

Deterministic, offline, no writes.
"""
import io
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import new_project
from core.agency_specialists import (
    GREENFIELD_PACKS,
    TEAM_PACKS,
    get_packs_for_project_type,
)
from core.catalog_loader import load_catalog
from core.state import VALID_PHASES

CATALOG_DIR = REPO_ROOT / "catalog"

MAINTENANCE_PHASES = {"production", "maintenance"}
MAINTENANCE_PACKS = {"bug-fix", "refactor", "security-audit", "incident-fix"}


class TestTeamPackDefaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog(CATALOG_DIR)

    def test_greenfield_pack_applies_to_every_project_type(self):
        for project_type_id in self.catalog.project_types:
            with self.subTest(project_type=project_type_id):
                packs = get_packs_for_project_type(project_type_id)
                self.assertIn(GREENFIELD_PACKS[0], packs)

    def test_default_pack_is_greenfield_for_every_project_type(self):
        for project_type_id in self.catalog.project_types:
            with self.subTest(project_type=project_type_id):
                packs = get_packs_for_project_type(project_type_id, phase="planning")
                self.assertTrue(packs)
                self.assertEqual(packs[0], GREENFIELD_PACKS[0])

    def test_no_project_type_defaults_to_a_maintenance_pack(self):
        for project_type_id in self.catalog.project_types:
            for phase in VALID_PHASES - MAINTENANCE_PHASES:
                with self.subTest(project_type=project_type_id, phase=phase):
                    packs = get_packs_for_project_type(project_type_id, phase=phase)
                    self.assertNotIn(packs[0], MAINTENANCE_PACKS)

    def test_maintenance_phase_prioritizes_bug_fix(self):
        packs = get_packs_for_project_type("portfolio", phase="maintenance")
        self.assertEqual(packs[0], "bug-fix")
        # Greenfield stays available, just not default.
        self.assertIn(GREENFIELD_PACKS[0], packs)

    def test_production_phase_prioritizes_incident_fix(self):
        packs = get_packs_for_project_type("saas", phase="production")
        self.assertEqual(packs[0], "incident-fix")

    def test_unknown_phase_falls_back_to_planning(self):
        self.assertEqual(
            get_packs_for_project_type("portfolio", phase="nonsense"),
            get_packs_for_project_type("portfolio", phase="planning"),
        )

    def test_all_pack_ids_are_declared(self):
        for project_type_id in self.catalog.project_types:
            for pack_id in get_packs_for_project_type(project_type_id):
                with self.subTest(project_type=project_type_id, pack=pack_id):
                    self.assertIn(pack_id, TEAM_PACKS)


class TestSelectTeamPackWizard(unittest.TestCase):
    def setUp(self):
        self._original_stdout = sys.stdout
        sys.stdout = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="replace")
        self.catalog = load_catalog(CATALOG_DIR)

    def tearDown(self):
        sys.stdout = self._original_stdout

    def _select(self, inputs, project_type_id="portfolio", phase="planning"):
        values = iter(inputs)

        def fake_get_input(prompt, default=None):
            try:
                return next(values)
            except StopIteration:
                return default or ""

        with patch.object(new_project, "get_input", side_effect=fake_get_input):
            return new_project.select_team_pack(
                self.catalog, project_type_id, "react-static", phase=phase
            )

    def test_enter_selects_greenfield_pack(self):
        pack_id, specialist_ids = self._select([""])
        self.assertEqual(pack_id, "startup-mvp")
        self.assertTrue(specialist_ids)

    def test_explicit_selection_is_respected(self):
        packs = get_packs_for_project_type("portfolio", phase="planning")
        bug_fix_index = str(packs.index("bug-fix") + 1)
        pack_id, _ = self._select([bug_fix_index])
        self.assertEqual(pack_id, "bug-fix")

    def test_core_only_selection(self):
        pack_id, specialist_ids = self._select(["0"])
        self.assertEqual(pack_id, "core-only")
        self.assertTrue(specialist_ids)


if __name__ == "__main__":
    unittest.main(verbosity=2)
