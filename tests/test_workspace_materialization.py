#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Invariant: LOCKED ACTIVE -> MATERIALIZED, for every resource type.

``render_portable_workspace`` consumes ``resources.lock`` directly (no parallel
selection object). These tests pin that behaviour for agents, skills,
workflows, rules, scripts and shared modules, including the lowercase
``skill.md`` descriptor layout used by this repository.

Deterministic, offline, writes only inside a temp directory.
"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.portable_renderer import render_portable_workspace  # noqa: E402
from core.resource_lock import compute_resource_hash  # noqa: E402
from core.resource_paths import find_resource_source, workspace_relpath  # noqa: E402
from core.state import build_resources_lock  # noqa: E402

RESOURCES = REPO_ROOT / "resources"
CATALOG_AGENCY = REPO_ROOT / "catalog" / "agency-agents.yaml"

# One real bundled resource of each type.
BUNDLED = [
    ("agent", "frontend-specialist"),
    ("skill", "ai-engineer"),
    ("workflow", "create"),
    ("script", "checklist"),
    ("rule", "lint"),
    ("shared-module", "design-system"),
]

# Agency agent: catalog metadata only, no bundled file.
AGENCY_AGENT = ("agent", "academic-anthropologist")


def _lock(entries):
    return build_resources_lock(
        "react-static",
        resources=[
            {
                "id": rid,
                "type": rtype,
                "version": "1.0.0",
                "provenance": {
                    "source": "bundled",
                    "commit_sha": "8b61d297dc07772a000b85fc93138c8aefd21c45",
                    "license": "MIT",
                },
                "selection_reason": "test",
            }
            for rtype, rid in entries
        ],
    )


class TestWorkspaceMaterialization(unittest.TestCase):
    def setUp(self):
        self.dest = Path(tempfile.mkdtemp(prefix="workspace_invariant_"))
        self.addCleanup(shutil.rmtree, self.dest, ignore_errors=True)

    def test_every_locked_resource_type_is_materialized(self):
        result = render_portable_workspace(
            self.dest, _lock(BUNDLED + [AGENCY_AGENT]), RESOURCES
        )
        self.assertEqual(result.missing, [])
        self.assertTrue(result.ok)

        for rtype, rid in BUNDLED:
            rel = workspace_relpath(rtype, rid)
            self.assertIsNotNone(rel, rtype)
            target = self.dest / ".ai-workspace" / rel
            self.assertTrue(target.exists(), f"{rtype}:{rid} -> {rel}")

        skill_file = self.dest / ".ai-workspace/skills/ai-engineer/SKILL.md"
        self.assertTrue(skill_file.is_file())
        self.assertGreater(skill_file.stat().st_size, 0)

    def test_agency_agent_is_generated_from_catalog_metadata(self):
        result = render_portable_workspace(
            self.dest, _lock([AGENCY_AGENT]), RESOURCES, agency_catalog=CATALOG_AGENCY
        )
        self.assertEqual(result.missing, [])
        agent_file = self.dest / ".ai-workspace/agents/academic-anthropologist.md"
        self.assertTrue(agent_file.is_file())
        text = agent_file.read_text(encoding="utf-8")
        self.assertIn("Anthropologist", text)
        self.assertIn("division: academic", text)

    def test_workspace_dirs_reflect_only_what_was_written(self):
        result = render_portable_workspace(
            self.dest, _lock(BUNDLED), RESOURCES
        )
        self.assertEqual(
            result.workspace_dirs,
            ["agents", "rules", "scripts", "shared", "skills", "workflows"],
        )

    def test_missing_source_is_fail_closed(self):
        lock = _lock([("skill", "does-not-exist")])
        result = render_portable_workspace(self.dest, lock, RESOURCES)
        self.assertFalse(result.ok)
        self.assertEqual(result.missing, ["skill:does-not-exist"])

    def test_capability_provider_has_no_filesystem_representation(self):
        lock = build_resources_lock(
            "react-static",
            resources=[{
                "id": "codebase-memory",
                "type": "capability-provider",
                "version": "1.0.0",
                "provenance": {
                    "source": "codebase-memory-mcp",
                    "commit_sha": "main",
                    "license": "MIT",
                },
                "selection_reason": "capability:code-intelligence",
            }],
        )
        result = render_portable_workspace(self.dest, lock, RESOURCES)
        self.assertTrue(result.ok)
        self.assertEqual(result.written, [])

    def test_lock_hashing_resolves_lowercase_skill_md(self):
        source = find_resource_source(RESOURCES, "skill", "ai-engineer")
        self.assertIsNotNone(source)
        self.assertEqual(source.name.lower(), "skill.md")
        content_hash, size = compute_resource_hash(RESOURCES, "skill", "ai-engineer")
        self.assertTrue(content_hash)
        self.assertGreater(size, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
