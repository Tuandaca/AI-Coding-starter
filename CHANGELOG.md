# Changelog

## [2.3.1] — Version display, dead code, doc accuracy (2026-12-09)

Release notes: [docs/RELEASE_NOTES_v2.3.1.md](docs/RELEASE_NOTES_v2.3.1.md).

### Fixed
- `new_project.py` printed a hardcoded `2.1.1` in the header and the runtime
  step. It now reads the `VERSION` file, so it prints the current version.
- README badge and TOTAL row said 631 tests; the suite runs 659.
- `core/cli_ui.py` docstring said `V2.1.1`; it now says `V2.x`.

### Removed
- Dead `lock_resources` list and the CBM / Agent-Reach / Orca append blocks in
  `new_project.py`. Nothing read them; `build_resources_lock_with_hashes()`
  builds the lock and adds those providers itself.
- Duplicate provider imports and the unused `BUNDLED_REVIEWED_DATE` constant.

### Changed
- `VERSION` bumped to 2.3.1 (`pyproject.toml` in sync); release identity tests
  follow the new tag.
- The release ZIP and its `.sha256` are attached as release assets.

## [2.3.0] — Pipeline Consolidation & Catalog-Ranked Recommendations (2026-12-02)

Release notes: [docs/RELEASE_NOTES_v2.3.0.md](docs/RELEASE_NOTES_v2.3.0.md).

### Fixed
- Bundle recommendation no longer falls back to alphabetical bundle id.
  Equal-coverage candidates follow the project type's declared
  `example_bundles` order (`core/resolver.py`, `recommendation_ranking()`).
- Team packs are phase-aware: every project type has a greenfield pack
  (`startup-mvp`) and no type defaults to `bug-fix`; maintenance phases
  surface `bug-fix`/`refactor` first.
- Portfolio, landing-page and blog-content now resolve to `react-static`;
  fullstack-application to `nextjs-supabase`; dashboard to
  `nextjs-dotnet-postgres`.
- Skills are materialized from the lowercase `skill.md` used in this
  repository (previously only `SKILL.md` was found, so skills were silently
  dropped and hashed as empty).
- `--verify-lock` now reports skipped resources (capability providers and
  Agency agents) instead of silently printing a lower verified count.
- `scripts/ci_security_audit.py` prints the advisory title, severity and range
  instead of `None`; the stale-version scan in `ci_consistency_check.py`
  matches whole version tokens, so `2.1.1` no longer matches inside a longer
  version.
- Scaffold dependencies moved to current release lines: `react-static` (Vite 8,
  TypeScript 5.9), the Next.js bundles (Next 16.4, React 19.3,
  `@supabase/ssr` 0.12), `nestjs-postgres` (Nest 12, TypeScript 6) and
  `expo-supabase-mobile` (Expo 58.1, react-native 0.88). Template code follows:
  async `cookies()` in the Supabase server client, React 19 layout types, no
  `next lint` script, `nodenext` for Nest, `bundler` for Expo.

### Changed
- `render_portable_workspace()` reads `resources.lock` directly and returns a
  fail-closed `WorkspaceMaterialization`; a locked resource with no source is
  an error, not a silent skip.
- Resource layout lives in one module (`core/resource_paths.py`) shared by the
  materializer, the lock hasher and the integration matrix.
- `AGENTS.md` lists only the `.ai-workspace/` directories that were actually
  materialized.
- `core/integration_test_matrix.py` derives expectations from the catalog and
  writes results to a temp directory (also gitignored).
- CI adds a `quality-gates` job for `core.benchmarks` and the integration
  matrix; scaffold validation was already present.
- CI pins Node 22 (Expo 58 / react-native 0.88 require `>=22.13`); the nightly
  per-bundle matrix is replaced by `scripts/ci_validate_scaffolds.py`.
- `VERSION` bumped to 2.3.0 (`pyproject.toml` in sync); release identity tests
  follow the new tag.

### Removed
- Legacy second resource pipeline: `PROJECT_TYPES`, `TECH_PRESETS`,
  `CUSTOM_STACK_OPTIONS`, `merge_requirements`, `copy_selective`,
  `merge_tech_stacks`, `select_tech_stack`, `select_custom_stack`,
  `generate_gemini_md`, `generate_context_md`, `_build_lock_resources`, and
  their characterization tests. `resources.lock` is the single source of
  truth for materialization.

## [2.2.1] — Scaffold Stabilization

### Fixed
- RAG service imports made relative where required.
- Next.js config emitted as ESM; Next.js CSS and Vue JSON/TypeScript scaffold
  fixes.
- Expo scaffold validation and FastAPI/RAG `pydantic[email]` dependency.
- `react-static` build corrected.

### Changed
- Identity normalization and release-gate remediation; CI validates generated
  scaffolds (`scripts/ci_validate_scaffolds.py`) and runs the security audit.
- `VERSION` bumped to 2.2.1.

## [2.2.0] — Full Scaffolds & Applicability

### Added
- FULL app scaffolds for the stack-bundle catalog (10 FULL, 1 PARTIAL:
  `tauri-react-sqlite` remains metadata-only).
- M9 Codebase Memory, M10 Agent-Reach and M11 Orca integrations (optional,
  fail-open).
- Generalized applicability engine (`core/applicability.py`) with a single
  eligibility evaluator for every resource type.
- Declared scaffold support level per bundle, surfaced in preview and README.
- Cross-project golden and property-based applicability tests.

### Changed
- Eligibility filter runs before scoring for bundled and Agency resources
  alike; ineligible resources never enter ranking.
- `VERSION` bumped to 2.2.0.

## [2.1.1] — Portable Workspace & Resolver Hotfix

### Fixed
- Capability-gated resources (e.g. `security-auditor`) were selected
  unconditionally for project types that did not select the matching
  capability (portfolio received an authentication security agent with no
  authentication capability). Resources now carry an explicit `when`
  activation condition (`always` / `capabilities_any` / `capabilities_all`
  / `stack_bundles` / `project_types`) and `selection_reason` describes what
  actually triggered selection.
- Phantom Agency resources in Portable projects: every locked active resource
  is now materialized under `.ai-workspace/` (agents from agency metadata
  when no bundled file exists), enforcing LOCKED ACTIVE RESOURCE →
  MATERIALIZED PORTABLE RESOURCE.
- Legacy GEMINI/V2 instruction conflicts: `copy_selective()` no longer
  generates root `GEMINI.md` and `generate_gemini_md()` no longer runs as
  the generic V2 generation step. Only the Antigravity runtime adapter may
  emit `.agent/GEMINI.md`. New Portable/Codex/OpenCode/Claude/Cursor
  projects do not contain root `GEMINI.md`.
- Stale runtime menu paths: runtime descriptions are loaded from the
  adapter catalog (`catalog/runtime-capabilities.yaml`) instead of
  hardcoded stale paths.
- Capability metadata inconsistency: all generated documentation derives
  from the same resolved canonical spec; no parallel legacy tech-stack
  object overrides canonical capability state.

### Improved
- Portable, runtime-neutral AI workspace (`.ai-workspace/` with
  `agents/`, `skills/`, `workflows/`, `rules/`, `shared/`) as the canonical
  portable resource layer, alongside machine-authoritative
  `.ai-coding-starter/`.
- Specialty-aware Agency agent scoring (execution-pack role, capability,
  project-type, stack/technology, specialty/tag, division relevance; id is
  the final tie-break) with explainable score breakdown.
- Complexity-aware team sizing (minimal/static 4-6, balanced 5-8, complex
  6-10; hard ceiling 10) derived from the stack bundle profile.
- Terminal UI colors and readability: centralized `core/cli_ui.py` with
  semantic ANSI styling, TTY/NO_COLOR/--no-color/Windows graceful fallback.
- Generated stack scaffolding: `react-static` now produces a functional
  React + TypeScript + Vite + TailwindCSS app (package.json, tsconfig.json,
  vite.config.ts, src/, public/, .gitignore, README.md).
- Runtime switching: `python new_project.py --switch-runtime <id> --project <.>`
  preserves canonical state and the portable workspace; only runtime-owned
  derived files change.

### Changed
- `VERSION` bumped to 2.1.1.
- Portfolio base resources now focus on project planning, frontend, design,
  accessibility, SEO, performance and deployment; `security-auditor`,
  `api-documenter` and `api-standards` are not auto-selected unless
  capabilities/stack require them.
- Runtime selection defaults to Portable.

### Removed
- Legacy V1 root-level `agents/`, `skills/`, `.shared/`, `workflows/`,
  `core/`, `rules/` generation from new V2 projects (replaced by the
  portable `.ai-workspace/`).

## [2.1.0] — Agency Agents Integration

### Added
- Full pinned Agency Agents catalog integration (msitarzewski/agency-agents)
- 268 agents across 18 specialist divisions
- Canonical catalog at `catalog/agency-agents.yaml` produced by maintainer-side importer `scripts/sync_agency_agents.py`
- Pinned upstream commit `b859c515d813efcfc4755d3471dd9e7686c7706d` (MIT license)
- Full provenance per agent: upstream repo, commit SHA, license, import date, SHA-256 content hash
- Resource registry (`core/resource_registry.py`) for bundled + agency-agents canonical resources
- Deterministic bounded specialist resolver (`core/resource_resolver.py`) with hard ceiling of 10 agents
- Execution packs (`catalog/execution-packs.yaml`, `core/execution_pack_registry.py`):
  - Agency-derived: startup-mvp, enterprise-feature, marketing-campaign, incident-response
  - AI-Coding-starter native: feature-development, bug-fix, refactor, code-review, security-audit, performance-investigation, ai-rag-development
- Runtime-native Agency agent rendering for Codex, OpenCode, Antigravity, Claude Code, Cursor (`core/generic-renderer.py` `render_agents()`)
- GitHub Actions CI (Ubuntu + Windows, Python 3.11)

### Fixed
- Transactional project generation: build into staging directory, atomically finalize; rollback staging on failure
- Zero-side-effect cancellation: parent directory not created before explicit user confirmation
- CWD-independent runtime adapter discovery
- Honest runtime install status: PARTIAL_SUCCESS instead of unconditional success
- Resource-root consistency: resolver and copier use same effective authority
- Cross-platform path tests CI-safe (resolved path comparison, PureWindowsPath semantics)

### Changed
- `catalog/upstream-sources.yaml`: Agency Agents reclassified from `architectural-inspiration` to `imported-catalog`
- `THIRD_PARTY_NOTICES.md`: Agency Agents imported-catalog entry with 268 agent records
- README: V2.1.0 runtime-native documentation

### Removed
- None
