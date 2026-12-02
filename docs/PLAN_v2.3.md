# Plan v2.3 — Correctness hardening follow-through

Working plan for the local V2.2.x hardening work. Everything below is in the
working tree only: **nothing has been committed, pushed, tagged, released or
merged.** Resume from "Next session" at the bottom.

Last verified: 2026-12-01, local Windows + Git Bash, venv at `.venv/Scripts/python`.
Scaffold gates re-run on 2026-12-01 (Node 26.13.0 / .NET 10.0.403); see
"Scaffold gate results" below — both gates are GREEN.

## Status: all six workstreams implemented and green

### 1. Catalog-declared recommendation ranking — done
- Ranking source: `catalog/project-types.yaml` → ordered `example_bundles`,
  exposed by `core/resolver.recommendation_ranking()`.
- Sort key: `(-coverage, preferred, recommendation, profile, bundle_id)`.
  Coverage and explicit user preference still beat declared order; alphabet is
  the last tie-break only.
- Pinned by `tests/test_recommendation_ranking.py` and
  `tests/test_determinism.py`.

### 2. Phase-aware team packs — done
- `PHASE_PACK_PRIORITY` in `core/agency_specialists.py` is the single ordering
  source. Greenfield phases lead with `startup-mvp`; `production` leads with
  `incident-fix`; `maintenance` with `bug-fix`.
- `select_team_pack(..., phase=...)` accepts the state phase. The new-project
  wizard uses the initial `planning` phase (state is built after step 4 and a
  new project is always greenfield).
- Pinned by `tests/test_team_packs.py`.

### 3. Catalog-derived integration matrix — done
- Expectations (project-type indexes, expected bundle) derive from `catalog/`,
  never hard-coded.
- Adds the LOCKED ACTIVE → MATERIALIZED check for every lock entry, using
  `core.resource_paths.workspace_relpath()` (no duplicated layout map).
- Results go to `tempfile.mkdtemp()`; `integration_test_results.json` is
  gitignored.

### 4. One resource pipeline — done
- `core/resource_paths.py` is the only resource-layout mapping; the
  materializer, lock hasher and matrix import it.
- `render_portable_workspace(dest, lock, resources_root)` reads
  `resources.lock` and returns `WorkspaceMaterialization(written, missing,
  workspace_dirs)`; missing non-agent sources are fail-closed.
- Skill descriptors are found case-insensitively (`skill.md` / `SKILL.md`) and
  normalized to `skills/<id>/SKILL.md`.
- Legacy pipeline deleted from `new_project.py`: `PROJECT_TYPES`,
  `TECH_PRESETS`, `CUSTOM_STACK_OPTIONS`, `merge_requirements`,
  `copy_selective`, `merge_tech_stacks`, `select_tech_stack`,
  `select_custom_stack`, `generate_gemini_md`, `generate_context_md`,
  `_build_lock_resources`, `ALWAYS_INCLUDED`, `EXTRA_WORKFLOWS`,
  `_build_merge_req_from_selection`.
- Pinned by `tests/test_workspace_materialization.py`.

### 5. Quality gates — done
- `.github/workflows/ci.yml` job `quality-gates` runs `core.benchmarks` and
  `core.integration_test_matrix`; `scaffolds` / `scaffolds-windows` run
  `ci_validate_scaffolds.py` and `ci_security_audit.py`.

### 6. Docs — done
- Synced: `README.md`, `PROJECT_STATUS.md`, `tests/README.md`,
  `CHANGELOG.md` (2.2.0, 2.2.1, Unreleased).
- `UPGRADE_PLAN.md` moved to `docs/UPGRADE_PLAN_v2.md` (historical banner);
  `scripts/ci_consistency_check.py` points at the new path.

### Review pass (2026-11-30) — done
- `render_all` type hint corrected to `ResourceSelectionResult`.
- Unused imports removed (`portable_renderer`, `resolver`, `resource_lock`,
  `new_project`); stale/empty section comments and dead branches removed.
- `WorkspaceMaterialization.workspace_dirs` is a tracked field instead of
  path-scanning `written`.
- Resolver ranking simplified to a `sort_key(bundle)` function (same order).
- Matrix de-duplicated its failure reporting and now reports missing locked
  resources instead of a dead `_missing_locked = False`.
- `MAINTENANCE_PHASES` moved out of production code into the test that uses it.

## Verified gate results (rerun before any release)
```bash
.venv/Scripts/python -m compileall -q core tests scripts new_project.py   # exit 0
.venv/Scripts/python -m unittest discover -s tests -t .                   # Ran 620 tests — OK
.venv/Scripts/python -m core.integration_test_matrix                      # 19/19 PASS
.venv/Scripts/python scripts/ci_consistency_check.py                      # PASSED
.venv/Scripts/python -m core.benchmarks                                   # 4/4 PASS
```
Catalog facts the docs assert: 16 project types (14 scaffoldable +
`other`/`not-decided`), 11 stack bundles (10 FULL, `tauri-react-sqlite`
PARTIAL), 268 agents / 18 divisions, matrix = 14 portable types + 5 runtimes
for `saas`.

## Scaffold gate results (2026-12-01)
Run on this machine, which does have Node **26.13.0** / npm 11.20.0 and .NET SDK
**10.0.403** (the earlier note that Node/.NET were unavailable was wrong; CI
still pins Node 20 / .NET 8, so CI-version behaviour is still unproven).

| Gate | Result |
|---|---|
| `python scripts/ci_validate_scaffolds.py` | **PASS** — all 10 FULL bundles (`ai-rag-python`, `dotnet-postgres`, `expo-supabase-mobile`, `fastapi-postgres`, `nestjs-postgres`, `nextjs-dotnet-postgres`, `nextjs-supabase`, `nextjs-vercel`, `react-static`, `vue-lite`) |
| `python scripts/ci_security_audit.py` | **PASS** — 0 critical / 0 high across all 7 Node bundles (moderate only: 3 in `expo-supabase-mobile`, 3 in `nestjs-postgres`) |

The six red bundles were cleared on 2026-12-01 by raising the direct
dependencies in the `core/stack_scaffold` templates (npm 11 resolves against
the live registry, so only the current release lines were clean):

| Bundle | Bumped to |
|---|---|
| `react-static` | `vite ^8.4.0`, `@vitejs/plugin-react ^6.3.0`, `postcss ^8.5.34`, `typescript ~5.9.3` |
| `nextjs-supabase`, `nextjs-vercel`, `nextjs-dotnet-postgres` (client) | `next ^16.4.6`, `react`/`react-dom ^19.3.1`, `postcss ^8.5.34` |
| `nestjs-postgres` | `@nestjs/* ^12.x`, `typescript ~6.0.3`, `@swc/cli ^0.8.2` |
| `expo-supabase-mobile` | `expo ~58.1.0`, `react-native 0.88.1`, `react 19.3.1`, navigation 7.x, screens 4.x, safe-area 5.x |

The major bumps forced template-code changes that are required, not polish:

- Next.js 15+ `cookies()` is async and `@supabase/ssr` 0.12 uses
  `getAll`/`setAll`: rewrote `src/lib/supabase/server.ts` and
  `src/lib/supabase/middleware.ts`, dropped the removed `isBrowser` helper from
  `providers.tsx`, and used `ReactNode` instead of the removed global `React`
  namespace in the three `layout.tsx` files.
- Next.js 16 removed `next lint`: the `lint` script is gone from the three Next
  templates (they ship no ESLint config).
- NestJS 12 requires TypeScript 6: the Nest tsconfig now uses
  `module`/`moduleResolution: nodenext` with an explicit `rootDir`, and the
  entity/DTO fields use definite assignment (`!`).
- Expo 58 needs `moduleResolution: bundler` for `react-native` 0.88's typed
  entry point.

Also fixed in `scripts/ci_security_audit.py`: npm 11 no longer sets
`vulnerabilities[*].title`, so findings printed `- <name>: <severity> - None`.
It now renders titles/URLs from `via`, capped at 3 per package with a
`(+N more advisory(ies))` tail. Pass/fail still comes from
`metadata.vulnerabilities`.

Side effect on the consistency gate: the new `@nestjs/config: "^12.1.1"` pin
tripped a **false positive** in the stale-version scan, which matched the
`2.1.1` substring inside `12.1.1`. `ci_consistency_check.stale_version_markers_in()`
and `tests/test_consistency_check.py` now require a standalone marker (no digit
or dot on either side); real markers (`v2.1.1`) are still caught.

Known remaining gap, not gated: `tauri-react-sqlite` (PARTIAL) still pins
`vite ^5.0.0`, so a user who scaffolds it inherits the vite advisories. It is
outside the FULL-bundle audit by design; bump it with the Tauri 2 migration.
Mini-review nit, not a bug: the matrix runs `saas`/`portable` twice (once in
the per-type sweep, once in the `RUNTIMES` sweep) — hence 19 = 14 + 5.

## Decisions already made — do not re-litigate
1. Ranking comes from `project-types.yaml` `example_bundles`; no
   `recommendation_rank` field was added to `stack-bundles.yaml` (avoids a
   second, drifting source).
2. Seven legacy characterization test files were deleted because they only
   pinned the removed pipeline: `test_copy_selective`, `test_generated_files`,
   `test_merge_requirements`, `test_merge_tech_stacks`, `test_project_types`,
   `test_provenance_lock`, `test_tech_presets`.
3. `tests/test_determinism.py` expectation changed from alphabetical to
   declared catalog order — the new behaviour is the intended one.
4. `read_project_spec` / `read_state` stay imported in `new_project.py`
   because `tests/test_new_project_e2e.py` uses them as module attributes.
5. `select_team_pack`'s `phase` stays defaulted to `planning`; wiring
   `state.phase` would require reordering spec/state construction for no
   behavioural gain in the new-project flow.

## Uncommitted state (working tree, `git status`)
- Modified/deleted (28 tracked): `core/agency_specialists.py`,
  `core/integration_test_matrix.py`, `core/migration.py`,
  `core/portable_renderer.py`, `core/resolver.py`, `core/resource_lock.py`,
  `new_project.py`, `scripts/ci_consistency_check.py`, `.github/workflows/ci.yml`,
  `.gitignore`, `CHANGELOG.md`, `PROJECT_STATUS.md`, `README.md`,
  `tests/README.md`, `FINAL_HARDENING_REPORT.md` (historical banner), plus the
  seven deleted test files above and four trimmed/updated golden/wizard/
  migration tests.
- New (6, untracked): `core/resource_paths.py`, `docs/PLAN_v2.3.md`,
  `docs/UPGRADE_PLAN_v2.md`, `tests/test_recommendation_ranking.py`,
  `tests/test_team_packs.py`, `tests/test_workspace_materialization.py`.
- `UPGRADE_PLAN.md` is deleted (moved, not lost).

## Next session — ordered
1. ~~**Review the uncommitted diff**~~ **DONE 2026-12-01.** Diff reviewed file by
   file against the plan's claims; all six workstreams match. Two leftovers
   from the 2026-11-30 review pass were fixed: unused `PROFILE_RANK` import in
   `tests/test_determinism.py`, unused `tempfile` import plus a stale
   "does NOT call merge_tech_stacks" docstring line in
   `tests/test_wizard_integration_m3.py`. `read_project_spec` / `read_state`
   in `new_project.py` are genuinely used by `tests/test_new_project_e2e.py`
   (decision 4 holds). Commit split still open — see "Commit split" below.
   Nothing committed.
2. ~~**Scaffold verification**~~ **DONE 2026-12-01** — see "Scaffold gate
   results". Scaffolds 10/10 PASS and the security audit is green (0 high /
   0 critical), so nothing needs a written risk acceptance.
3. ~~**CI run on Ubuntu + Windows**~~ **DONE 2026-12-02.** Commits `2049752`
   ((a) pipeline consolidation) and `c9814fc` ((b) ranking + team packs +
   docs/CI) pushed to PR #5; run 46824477408 is **success** (6m29s) with
   `test (ubuntu-latest, 3.11)`, `test (windows-latest, 3.11)`,
   `quality-gates`, `scaffolds` and `scaffolds-windows` all green, and PR #5
   now reports `CLEAN` / `MERGEABLE`. `scaffolds` logged `node-version: 22`,
   10/10 bundles PASS and `SECURITY AUDIT PASSED` (moderate 3 for
   `expo-supabase-mobile` and `nestjs-postgres`, high/critical 0). The notes
   below are the 2026-12-01 pre-push evidence and are kept for the trail.
   - PR #5 (`fix/v2.2.1-release-remediation` → `master`) is OPEN and
     `MERGEABLE`, so a push triggers the `pull_request` run. The
     `push.branches` list does not name this branch, so a push alone (no PR)
     would not start CI.
   - Last run on this branch (45681090504, 2026-11-25): `test (windows)` ✓,
     `test (ubuntu)` ✓, `scaffolds-windows` ✓, `scaffolds` ✗ — the only failure
     was the security audit, i.e. exactly the six bundles fixed in step 2.
     `quality-gates` is absent from that run because the uncommitted `ci.yml`
     diff adds it; no run has ever executed it.
   - Nothing has run against this working tree, so the green local gates are
     not yet CI evidence.
   - The `master` nightly (`Full Scaffold Validation`) is red since
     2026-11-26, but on pre-branch templates: `ai-rag-python` died importing
     `.embedding` from `api/routes/documents.py` (this branch rewrote it to
     `...services.embedding`) and `vue-lite` on `vue-tsc: not found` (this
     branch adds `vue-tsc ^3.3.0` to devDependencies). Both are fixed here, so
     the nightly goes green on merge; this branch also replaces that
     per-bundle matrix with the single `ci_validate_scaffolds.py` job.
   - CRLF: there is no `.gitattributes` and no line-ending assertion in
     `ci_consistency_check.py`; generated files are written with
     `write_text(...)` (text mode, so CRLF on Windows) and tests read in text
     mode, so `test (windows)` covers the round-trip. That is the whole CRLF
     story — there is no byte-level gate to verify.
   - Path casing: `test (windows)` runs the full suite, including
     `test_workspace_materialization` (lowercase `skill.md` found and
     normalized to `SKILL.md`) and the golden tests, so case-insensitive
     lookup is exercised on NTFS.
   - **Node pin was wrong after the Expo bump.** `ci.yml`,
     `full-scaffold-validation.yml` and `release-validation.yml` all pinned
     `"20"`. Measured engines: expo 58.1.0 / react-native 0.88.1
     `^22.13.0 || ^24.3.0 || ^26.0.0 || >=27.0.0`, vite 8.4.0
     `^20.19.0 || >=22.12.0`, next 16.4.6 `>=20.9.0`, @nestjs/core 12.6.3
     `>= 20`. npm only warns on engines, so Node 20 would have "passed" while
     running an unsupported Expo toolchain. All three now pin `"22"`
     (setup-node resolves the latest 22.x, ≥22.13); local dev stays on Node 26.
   - Remaining CI gap: `scaffolds-windows` only validates `dotnet-postgres`,
     so no npm install/build runs on Windows.
   - Verified by run 46824477408 (above): the Ubuntu `scaffolds` job with the
     bumped templates (CI 10/10 PASS, matching the local run) and
     `quality-gates` (benchmarks + integration matrix) on CI.
4. ~~**Reconcile `FINAL_HARDENING_REPORT.md`**~~ **DONE 2026-12-01.** Marked as a
   historical V2.1.1 document with a banner listing every superseded fact
   (555 → 620 tests, M9/M10/M11 now implemented, FULL/PARTIAL instead of
   FULL/METADATA-ONLY, VERSION 2.2.1) and pointing at `PROJECT_STATUS.md` and
   this plan. Body left intact for the audit trail; no facts were rewritten.
5. ~~**Release decision**~~ **DONE 2026-12-02 — released as `2.3.0`.** The
   removal of the legacy pipeline API is a breaking change, so a patch bump
   (`2.2.2`) would have been misleading. `VERSION` and `pyproject.toml` are
   `2.3.0`; release notes live in [RELEASE_NOTES_v2.3.0.md](RELEASE_NOTES_v2.3.0.md)
   and the `CHANGELOG` `[Unreleased]` section became `[2.3.0]`.
   `PROJECT_STATUS.md` and `README.md` report V2.3.0, the historical banner in
   `FINAL_HARDENING_REPORT.md` was corrected, and
   `tests/test_release_identity.py` now expects tag `v2.3.0`.
6. Only after approval: tag/release/merge.

## Commit split (as committed 2026-12-02)
**(a) Pipeline consolidation** — `core/resource_paths.py` (new),
`core/portable_renderer.py`, `core/resource_lock.py`,
`core/integration_test_matrix.py`, `core/migration.py`, `new_project.py`
(legacy deletion + lock-driven materialization), the seven deleted test files,
`tests/test_workspace_materialization.py`, `tests/test_m2_migration.py`,
`tests/test_cross_project_golden.py`, `tests/test_portfolio_golden.py`,
`tests/test_wizard_integration_m3.py`, `.gitignore`.

**(b) Ranking + team packs + docs/CI** — `core/resolver.py`,
`core/agency_specialists.py`, `tests/test_recommendation_ranking.py`,
`tests/test_team_packs.py`, `tests/test_determinism.py`,
`.github/workflows/ci.yml`, `scripts/ci_consistency_check.py`, `CHANGELOG.md`,
`PROJECT_STATUS.md`, `README.md`, `tests/README.md`,
`FINAL_HARDENING_REPORT.md` (historical banner), and the docs move
(`UPGRADE_PLAN.md` → `docs/UPGRADE_PLAN_v2.md`, plus `docs/PLAN_v2.3.md`).
Also in (b), added after this split was drafted: the dependency/toolchain
work — `core/stack_scaffold.py` (six bundle bumps + Next/Nest/Expo code),
`scripts/ci_security_audit.py` (advisory titles), `tests/test_consistency_check.py`,
`.github/workflows/full-scaffold-validation.yml` and `release-validation.yml`
(Node 22 pin).

(a) must land first: `new_project.py` and the golden tests no longer reference
the legacy symbols that (b)'s docs and tests describe as removed.
