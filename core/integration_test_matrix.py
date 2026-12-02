"""
Integration test matrix: every catalog project type x runtime wiring.

Run with: python -m core.integration_test_matrix

Expectations are DERIVED from the catalog, never hard-coded per case:

  * the project-type list and menu indexes come from catalog/project-types.yaml
  * the expected stack bundle for a project type is the resolver's top
    recommendation for that type's declared default capabilities
    (catalog/project-types.yaml `default_capabilities`)
  * the expected portable workspace contents come from resources.lock
    (invariant: LOCKED ACTIVE -> MATERIALIZED)

This file exercises the wizard wiring end to end; the recommendation ordering
itself is pinned by tests/test_recommendation_ranking.py.

Results are written to a temporary directory, never to the repository root.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

import new_project
from core.catalog_loader import DEFAULT_CATALOG_DIR, load_catalog
from core.resource_paths import workspace_relpath
from core.resolver import resolve_top

# Project types excluded from generation: they exist to keep the wizard from
# dead-ending, not to produce a coherent stack.
NON_SCAFFOLD_TYPES = frozenset({"other", "not-decided"})

RUNTIMES = ["portable", "codex", "opencode", "claude-code", "cursor"]

RUNTIME_INDEX = {
    "portable": "1",
    "codex": "2",
    "opencode": "3",
    "antigravity": "4",
    "claude-code": "5",
    "cursor": "6",
}


def project_type_order(catalog) -> list[str]:
    """Project-type menu order, exactly as the wizard displays it."""
    return sorted(catalog.project_types)


def type_index(catalog, project_type_id: str) -> str:
    """1-based menu index of a project type in the wizard."""
    return str(project_type_order(catalog).index(project_type_id) + 1)


def expected_bundle(catalog, project_type_id: str) -> str:
    """Top recommendation for the type's declared default capabilities."""
    defaults = [
        str(c)
        for c in catalog.project_types[project_type_id].default_capabilities
    ]
    result = resolve_top(project_type_id, defaults, catalog)
    if not result.ok or result.recommended_bundle is None:
        raise RuntimeError(
            f"No recommendation for {project_type_id}: {result.rejection_reason}"
        )
    return result.recommended_bundle.bundle_id


def matrix_cases(catalog) -> list[dict[str, str]]:
    """Project types the wizard can scaffold, with catalog-derived expectations."""
    return [
        {
            "project_type": pt_id,
            "type_index": type_index(catalog, pt_id),
            "expected_bundle": expected_bundle(catalog, pt_id),
        }
        for pt_id in project_type_order(catalog)
        if pt_id not in NON_SCAFFOLD_TYPES
    ]


def run_wizard(
    project_name: str,
    project_path: Path,
    input_index: str,
    bundle_index: str = "",
    runtime: str = "1",
) -> tuple[bool, str]:
    """Run the new_project wizard with mocked inputs."""
    inputs = iter([
        project_name,
        str(project_path),
        input_index,
        "",            # capabilities (defaults)
        bundle_index,  # bundle (first)
        "1",           # team pack (first)
        runtime,       # runtime
        "y",           # confirm
    ])

    def fake_get_input(prompt, default=None):
        try:
            return next(inputs)
        except StopIteration:
            return default if default else ""

    with patch("new_project.get_input", side_effect=fake_get_input):
        old_stdout = sys.stdout
        sys.stdout = io.StringIO()
        try:
            new_project.main()
            return True, ""
        except SystemExit as e:
            return e.code == 0, ""
        except Exception as e:
            return False, str(e)
        finally:
            sys.stdout = old_stdout


def _locked_resources(project_root: Path) -> list[dict]:
    lock_path = project_root / ".ai-coding-starter" / "resources.lock"
    if not lock_path.is_file():
        return []
    data = json.loads(lock_path.read_text(encoding="utf-8"))
    resources = data.get("resources", [])
    return resources if isinstance(resources, list) else []


def _materialized_path(resource: dict) -> Path | None:
    """Materialized path relative to the project root, from the canonical layout."""
    rel = workspace_relpath(
        str(resource.get("type", "")), str(resource.get("id", ""))
    )
    return Path(".ai-workspace") / rel if rel is not None else None


def check_project_structure(project_root: Path, runtime: str) -> dict[str, Any]:
    """Verify the generated project matches canonical state and the lock."""
    checks: dict[str, Any] = {}

    # Canonical state
    checks["project.yaml"] = (project_root / ".ai-coding-starter" / "project.yaml").exists()
    checks["state.yaml"] = (project_root / ".ai-coding-starter" / "state.yaml").exists()
    checks["resources.lock"] = (project_root / ".ai-coding-starter" / "resources.lock").exists()

    # Portable workspace
    checks["ai-workspace"] = (project_root / ".ai-workspace").exists()
    checks["ai-workspace/agents"] = (project_root / ".ai-workspace" / "agents").exists()

    # Derived markdown
    checks["AGENTS.md"] = (project_root / "AGENTS.md").exists()
    checks["CONTEXT.md"] = (project_root / "CONTEXT.md").exists()
    checks["HANDOFF.md"] = (project_root / "HANDOFF.md").exists()

    # Invariant: every locked, materializable resource exists in .ai-workspace/.
    missing = [
        f"{resource.get('type')}:{resource.get('id')}"
        for resource in _locked_resources(project_root)
        if (rel := _materialized_path(resource)) is not None
        and not (project_root / rel).exists()
    ]
    checks["locked_resources_materialized"] = not missing
    if missing:
        checks["_missing_locked"] = ", ".join(missing)

    # Runtime adapters (if not portable)
    runtime_paths = {
        "codex": ".codex",
        "opencode": ".opencode",
        "antigravity": ".agent",
        "claude-code": ".claude",
        "cursor": ".cursor",
    }
    expected_path = runtime_paths.get(runtime)
    if expected_path is not None:
        checks[expected_path] = (project_root / expected_path).exists()

    return checks


def run_integration_test(
    project_type: str,
    input_index: str,
    expected_bundle_id: str,
    runtime: str,
    runtime_index: str,
) -> dict[str, Any]:
    """Run a single integration test."""
    project_name = f"test-{project_type}-{runtime}"
    temp_dir = Path(tempfile.mkdtemp(prefix=f"integration_{project_type}_{runtime}_"))

    start = time.perf_counter()
    success, error = run_wizard(project_name, temp_dir, input_index, "", runtime_index)
    duration = time.perf_counter() - start

    result: dict[str, Any] = {
        "project_type": project_type,
        "runtime": runtime,
        "success": success,
        "error": error,
        "duration_sec": duration,
        "checks": {},
    }

    if success:
        project_root = temp_dir / project_name
        if project_root.exists():
            result["checks"] = check_project_structure(project_root, runtime)

            spec_path = project_root / ".ai-coding-starter" / "project.yaml"
            if spec_path.exists():
                try:
                    spec = json.loads(spec_path.read_text(encoding="utf-8"))
                    actual_bundle = spec.get("project", {}).get("stack_bundle", "")
                    bundle_match = actual_bundle == expected_bundle_id
                    result["checks"]["expected_bundle"] = bundle_match
                    if not bundle_match:
                        result["error"] = (
                            f"Bundle mismatch: expected {expected_bundle_id}, "
                            f"got {actual_bundle}"
                        )
                except (OSError, ValueError) as e:
                    result["checks"]["expected_bundle"] = False
                    result["error"] = f"Failed to read project.yaml: {e}"
            result["checks"]["all_passed"] = all(
                value for key, value in result["checks"].items()
                if not key.startswith("_")
            )
        else:
            result["success"] = False
            result["error"] = "Project directory not created"

    return result


def _passed(result: dict[str, Any]) -> bool:
    return bool(result["success"] and result["checks"].get("all_passed", False))


def _report_failure(result: dict[str, Any], indent: str = "  ") -> None:
    """Print why a case failed, including any missing locked resource."""
    if not result["success"]:
        print(f"{indent}Error: {result['error']}")
        return
    failed = [
        key for key, value in result["checks"].items()
        if not value and not key.startswith("_")
    ]
    print(f"{indent}Failed checks: {failed}")
    if result["checks"].get("_missing_locked"):
        print(f"{indent}Missing locked resources: {result['checks']['_missing_locked']}")


def run_matrix():
    """Run full integration test matrix."""
    catalog = load_catalog(DEFAULT_CATALOG_DIR)
    cases = matrix_cases(catalog)

    print("=" * 80)
    print("Integration Test Matrix: Project Types x Runtimes (catalog-derived)")
    print("=" * 80)
    print()

    results: list[dict[str, Any]] = []

    # Every scaffoldable project type with the portable runtime.
    for case in cases:
        project_type = case["project_type"]
        print(f"Testing {project_type} (portable)...")
        result = run_integration_test(
            project_type,
            case["type_index"],
            case["expected_bundle"],
            "portable",
            RUNTIME_INDEX["portable"],
        )
        results.append(result)
        status = "PASS" if _passed(result) else "FAIL"
        print(f"  {status} ({result['duration_sec']:.1f}s) -> {case['expected_bundle']}")
        if not _passed(result):
            _report_failure(result, "    ")

    # One representative project type across every runtime.
    saas_case = next((c for c in cases if c["project_type"] == "saas"), None)
    if saas_case is None:
        print("\nWARNING: project type 'saas' not in catalog; runtime coverage skipped.")
    else:
        print("\nTesting saas with all runtimes...")
        for runtime in RUNTIMES:
            print(f"  Testing saas ({runtime})...")
            result = run_integration_test(
                "saas",
                saas_case["type_index"],
                saas_case["expected_bundle"],
                runtime,
                RUNTIME_INDEX[runtime],
            )
            results.append(result)
            status = "PASS" if _passed(result) else "FAIL"
            print(f"    {status} ({result['duration_sec']:.1f}s)")
            if not _passed(result):
                _report_failure(result, "      ")

    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)

    passed = sum(1 for r in results if _passed(r))
    total = len(results)
    print(f"Total: {total}, Passed: {passed}, Failed: {total - passed}")
    print()

    print(f"{'Project Type':<22} {'Runtime':<12} {'Status':<6} {'Time':>8} {'Details'}")
    print("-" * 80)
    for r in results:
        status = "PASS" if _passed(r) else "FAIL"
        details = ""
        if not r["success"]:
            details = f"Error: {r['error'][:50]}"
        elif not r["checks"].get("all_passed", False):
            failed = [k for k, v in r["checks"].items()
                      if not v and not k.startswith("_")]
            details = f"Failed: {', '.join(failed[:3])}"
        print(f"{r['project_type']:<22} {r['runtime']:<12} {status:<6} "
              f"{r['duration_sec']:>7.1f}s  {details}")

    output_dir = Path(tempfile.mkdtemp(prefix="integration_matrix_results_"))
    output_path = output_dir / "integration_test_results.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "timestamp": time.time(),
                "catalog_dir": str(DEFAULT_CATALOG_DIR),
                "total": total,
                "passed": passed,
                "cases": cases,
                "results": results,
            },
            f,
            indent=2,
        )
    print(f"\nResults saved to {output_path}")

    return passed == total


if __name__ == "__main__":
    success = run_matrix()
    sys.exit(0 if success else 1)
