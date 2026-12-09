# AI-Coding-starter — Current Status (V2.3.1)

> Concise, factual status matrix. It records what is implemented and honest
> about its limits. Kept current with each release.

## Version

`VERSION` = `2.3.1`. Release notes: [docs/RELEASE_NOTES_v2.3.1.md](docs/RELEASE_NOTES_v2.3.1.md).

## Canonical architecture (invariants preserved)

| Invariant | Status |
|---|---|
| `.ai-coding-starter/project.yaml`, `state.yaml`, `resources.lock` authoritative | Implemented |
| `.ai-workspace/` portable human-readable activated resource layer | Implemented |
| `resources.lock` is the single source of truth for materialization | Implemented (no parallel legacy pipeline) |
| End-user project creation offline-capable (no network, no API key, no LLM) | Implemented |
| Deterministic resolver (no LLM/Codebase Memory/Agent-Reach/Orca/Codex/Claude/Gemini/OpenCode/Cursor/Antigravity) | Implemented |
| Optional integrations fail open | Implemented |
| No `--yolo` / `--dangerously-skip-permissions` / `--dangerously-bypass-approvals-and-sandbox` | Enforced (deny-list + CI scan + unit tests) |
| No global runtime configuration modified | Implemented |
| Identical resolver input → identical deterministic output | Tested |
| Ranking follows catalog-declared recommendation order, never alphabet | Tested (`tests/test_recommendation_ranking.py`) |
| Importing all 268 Agency agents ≠ activating all agents | Implemented (bounded team) |
| Incomplete scaffold support never hidden | Implemented (FULL vs PARTIAL displayed) |
| LOCKED ACTIVE → MATERIALIZED for every resource type | Tested (`tests/test_workspace_materialization.py`) |

## Resource resolution

| Component | Status |
|---|---|
| Deterministic bounded resolver (`core/resolver.py`) | Implemented + catalog-ranked |
| Resource resolver (`core/resource_resolver.py`) | Implemented + hardened |
| Resource applicability engine (`core/applicability.py`) | Implemented + hardened |
| Canonical applicability catalog (`catalog/resource-applicability.yaml`) | Implemented (25 production resources) |
| Agency specialist scoring (`core/agency_scoring.py`) | Implemented (eligibility + evidence threshold) |
| Agency enrichment catalog (`catalog/agency-enrichment.yaml`) | Implemented (10 records, all match real agent IDs) |
| Execution packs (`catalog/execution-packs.yaml`) | Implemented |
| Team packs phase-aware (`core/agency_specialists.py`) | Implemented — greenfield defaults to `startup-mvp` |
| Team pack selection honors `state.yaml` phase | Implemented |
| Eligibility filter before scoring (all resource types) | Implemented |
| `requires`/`conflicts_with` within same resolution (fixed-point) | Implemented |
| Global resources still obey dependency/conflict | Implemented |
| `stack_tags_all` with explainable diagnostics | Implemented |
| `when` vs applicability semantics documented | Implemented |
| Single resource layout module (`core/resource_paths.py`) | Implemented — shared by materializer, hasher, matrix |
| `--verify-lock` reports skipped resources explicitly | Implemented |

## Agency specialists (268 imported, bounded activation)

| Area | Status |
|---|---|
| Full Agency catalog imported (`catalog/agency-agents.yaml`, 268 agents, 18 divisions) | Implemented (M6.0, pinned) |
| Division relevance alone sufficient for activation | BLOCKED (evidence threshold) |
| Alphabetical fallback for normal projects | BLOCKED |
| Every activated specialist has explainable score breakdown | Implemented |
| Semantic golden tests (portfolio, landing-page, SaaS, e-commerce, backend-api, AI/RAG) | Implemented |
| Irrelevant candidates blocked (accounts-payable, business-strategist, AI data remediation, ATS validator) | Implemented (general model, not hand-coded exclusions) |

## Stack scaffold support

| Bundle | Support | Runnable app source? |
|---|---|---|
| `react-static` | FULL | Yes (offline templates) |
| `nextjs-supabase` | FULL | Yes |
| `expo-supabase-mobile` | FULL | Yes |
| `nextjs-dotnet-postgres` | FULL | Yes |
| `fastapi-postgres` | FULL | Yes |
| `ai-rag-python` | FULL | Yes |
| `dotnet-postgres` | FULL | Yes |
| `nestjs-postgres` | FULL | Yes |
| `nextjs-vercel` | FULL | Yes |
| `vue-lite` | FULL | Yes |
| `tauri-react-sqlite` | PARTIAL | No — metadata-only, no Rust source |

Scaffold support level is shown in the wizard preview, completion screen, and
generated project README.

## Optional integrations (implemented, fail open)

| Integration | Status | Notes |
|---|---|---|
| M9 Codebase Memory | Implemented | Optional, fail-open, project-local |
| LLM Advisor / Explanation Layer | Not implemented | Optional, never overrides constraints |
| M10 Agent-Reach | Implemented | Optional research-web provider, explicit consent |
| M11 Orca / worktree orchestration | Implemented | Optional, no unrestricted permission flags |

## Tests & CI

| Item | Status |
|---|---|
| Total unit tests | 659 (stdlib unittest + PyYAML/jsonschema, offline) |
| Test suite result | All passing (`Ran 659 tests ... OK`) |
| Integration matrix | 19/19 PASS, catalog-derived (`python -m core.integration_test_matrix`) |
| Benchmarks | 4/4 PASS (`python -m core.benchmarks`) |
| `compileall` | Passing |
| `scripts/ci_consistency_check.py` | PASS |
| CI: Ubuntu + Windows | Configured (`.github/workflows/ci.yml`) |
| CI: compileall + full suite + consistency/security checks | Configured |
| CI: benchmarks + integration matrix | Configured (`quality-gates` job) |
| CI: scaffold validation (npm/dotnet) | Configured (`scaffolds`, `scaffolds-windows`) |
| Scaffold npm retry | `npm install` retried up to 3 attempts with backoff (2s, 4s) on transient registry errors; non-transient failures and exhausted retries still fail the bundle (`tests/test_ci_validate_scaffolds_retry.py`, 11 tests) |
| CI: Node toolchain | Node 22 (Expo 58 / react-native 0.88 require >= 22.13) |
| Release v2.3.1 | Published — [GitHub Release](https://github.com/Tuandaca/AI-Coding-starter/releases/tag/v2.3.1), body from `docs/RELEASE_NOTES_v2.3.1.md`, ZIP + `.sha256` assets attached, `publish-release` green (run 48244249157) |
| Release v2.3.0 | Published — [GitHub Release](https://github.com/Tuandaca/AI-Coding-starter/releases/tag/v2.3.0), body from `docs/RELEASE_NOTES_v2.3.0.md`, `publish-release` green (run 46859253916) |
| Last CI run (`master`, `d920046`) | Run 48240460505 — success, all 5 jobs green (dead `lock_resources` block and stale docs removed; 659 tests) |
| Scaffold validation on CI | 10/10 PASS; security audit 0 high / 0 critical (moderate 3: expo, nest) |

## Local verification caveat

`scripts/ci_validate_scaffolds.py` requires Node/npm and .NET SDK. Local runs
without those toolchains fail for environment reasons; that is not evidence
that a bundle is broken. CI provisions both.
