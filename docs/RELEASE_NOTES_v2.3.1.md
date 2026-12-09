# Release notes — v2.3.1

**Patch release: version display, dead code, doc accuracy** · 2026-12-09

V2.3.1 is a patch. It changes no behavior of project generation. It fixes the
version shown by the wizard, removes dead code, and corrects stale numbers in
the docs. It also adds the release ZIP as a downloadable asset, so "Option A:
Download Release ZIP" in the README works.

## Fixed

- **Wizard shows the real version.** `new_project.py` printed the hardcoded
  string `2.1.1` in the header and the runtime step. It now reads the `VERSION`
  file, so it prints `2.3.1`.
- **README test count.** The badge and the TOTAL row said 631 tests. The suite
  runs 659 tests.
- **`core/cli_ui.py` docstring.** It said `V2.1.1`; it now says `V2.x`.

## Removed

- Dead code in `new_project.py`: the `lock_resources` list (about 65 lines) and
  the CBM / Agent-Reach / Orca append blocks. Nothing read that list; the lock
  is built by `build_resources_lock_with_hashes()`, which adds the optional
  providers itself.
- Duplicate imports of `get_cbm_provider_info`, `get_agent_reach_provider_info`
  and `get_orca_provider_info`, and the then-unused `BUNDLED_REVIEWED_DATE`
  constant.

## Added

- `AI-Coding-Starter-v2.3.1.zip` and its `.sha256` file are attached to this
  release. The ZIP is built from the release tag by
  `scripts/build_release.py`; it holds 152 runtime files and no `tests/`,
  `__pycache__` or `.pyc` content.

## Upgrading

No action is needed. Generated projects, `resources.lock` and the resolver are
unchanged.

## Verification

- Local: `compileall` clean, 86 related tests `OK` (wizard e2e, wizard
  integration, portfolio and cross-project golden, workspace materialization,
  resources lock, consistency, release identity),
  `scripts/ci_consistency_check.py` PASSED.
- CI: run 48240460505 on `master` (`d920046`) — `test (ubuntu-latest, 3.11)`,
  `test (windows-latest, 3.11)`, `quality-gates`, `scaffolds`,
  `scaffolds-windows` all green.

## Known gaps

- `tauri-react-sqlite` remains PARTIAL (metadata only, no Rust source).
- `scaffolds-windows` validates `dotnet-postgres` plus `react-static` only.
