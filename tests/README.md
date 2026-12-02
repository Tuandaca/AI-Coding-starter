# Test Suite

Deterministic, offline `unittest` suite for AI-Coding-starter. Tests never
modify production files, never clone an external template and never touch the
network; generated files go to `tempfile` directories.

## Requirements

The suite is **not** stdlib-only. `core/` imports:

- `PyYAML` (catalog/state parsing)
- `jsonschema` (schema validation tests)

Install the project (editable) before running tests:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e .     # Windows
# .venv/bin/python -m pip install -e .       # macOS / Linux
```

Running the suite against a bare interpreter produces import errors in ~15
files; that is a missing-dependency error, not a test failure.

## Running

```bash
.venv/Scripts/python -m unittest discover -s tests -t .
```

Single file:

```bash
.venv/Scripts/python -m unittest tests.test_recommendation_ranking -v
```

No `pytest`, `ruff` or `mypy` is required.

## Behaviour pinned by dedicated tests

| Test file | What it pins |
|-----------|--------------|
| `test_recommendation_ranking.py` | Bundle ranking follows `project-types.yaml` `example_bundles`; coverage/preference still win; alphabet is never the decision |
| `test_team_packs.py` | Every project type has a greenfield pack; no type defaults to `bug-fix`; maintenance phases reorder packs |
| `test_workspace_materialization.py` | LOCKED ACTIVE → MATERIALIZED for agent, skill, workflow, rule, script, shared module; lowercase `skill.md`; fail-closed on missing sources |
| `test_determinism.py` | Identical input → identical ordered output; ties follow declared catalog order |
| `test_wizard_integration_m3.py` | Catalog → capabilities → resolver → one coherent bundle |
| `test_m2_migration.py` | Offline bundled resources, portable paths, no machine-specific paths |
| `test_portfolio_golden.py`, `test_cross_project_golden.py` | Golden project generation from `resources.lock` |
| `test_new_project_e2e.py` | End-to-end wizard, transactional rollback, zero-side-effect cancel |
| `test_analytics.py` | Analytics checkbox parsing, load/save/track |
| `test_setup_scripts.py` | Setup scripts: static inspection only |

The legacy characterization tests for `PROJECT_TYPES`, `TECH_PRESETS`,
`merge_requirements`, `copy_selective`, `merge_tech_stacks`,
`generate_gemini_md`/`generate_context_md` and `_build_lock_resources` were
removed with the code they described; `resources.lock` is now the single
materialization source.

## Fixtures

- `tests/fixtures/configs/` — config JSON fixtures (valid, missing keys, malformed, empty).
