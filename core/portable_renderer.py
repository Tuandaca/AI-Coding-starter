"""
Derived Markdown renderer + portable AI workspace materialization for M4.

The portable AI workspace (``.ai-workspace/``) holds the human-readable
resources actually activated for the project. It is the portable,
runtime-neutral source of truth from which runtime adapters derive their
vendor-specific representations.

Direction is strictly one-way:

    canonical state + resource selection  ->  .ai-workspace/ + derived Markdown

Markdown and the portable workspace are never parsed back into canonical
state, and canonical state always wins on conflict.

No runtime-specific instructions (Codex/OpenCode/Antigravity/Claude/Cursor)
are emitted here; runtime adaptation belongs to the adapter layer.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from core.domain.contracts.project_state import ProjectSpec
from core.resource_paths import find_resource_source, workspace_relpath
from core.resource_resolver import ResourceSelection, ResourceSelectionResult
from core.state import LockedResource, ProjectState, ResourcesLock

DEFAULT_AGENCY_CATALOG = (
    Path(__file__).resolve().parent.parent / "catalog" / "agency-agents.yaml"
)


def _bullet_list(items, prefix="- ") -> str:
    if not items:
        return "None"
    return "\n".join(f"{prefix}{item}" for item in items)


def render_agents_md(
    spec: ProjectSpec,
    active_agents: Optional[list[ResourceSelection]] = None,
    active_skills: Optional[list[ResourceSelection]] = None,
    workspace_dirs: Optional[list[str]] = None,
) -> str:
    """Portable AGENTS.md derived from project.yaml (+ active resources).

    ``workspace_dirs`` restricts the listed ``.ai-workspace/`` directories to
    the ones actually materialized, so AGENTS.md never promises a directory
    that does not exist.
    """
    lines = [
        "# AGENTS.md",
        "",
        "> Portable, runtime-neutral project instructions derived from canonical state.",
        "> Canonical state: ``.ai-coding-starter/project.yaml``.",
        "> Markdown is derived; it never overrides canonical state.",
        "",
        f"## Project: {spec.name}",
        "",
        f"- **Project ID**: {spec.id}",
        f"- **Name**: {spec.name}",
        f"- **Description**: {spec.description or '(not set)'}",
        f"- **Created**: {spec.created_at}",
        f"- **Updated**: {spec.updated_at}",
    ]
    if spec.project_type:
        lines.append(f"- **Project Type**: {spec.project_type}")
    if spec.capabilities:
        lines.append(f"- **Capabilities**: {', '.join(str(c) for c in spec.capabilities)}")
    else:
        lines.append("- **Capabilities**: None")
    if spec.stack_bundle:
        lines.append(f"- **Stack Bundle**: {spec.stack_bundle}")
    else:
        lines.append("- **Stack Bundle**: None")
    if spec.team_pack:
        lines.append(f"- **Team Pack**: {spec.team_pack}")
    if spec.specialists:
        lines.append(f"- **Specialists**: {', '.join(str(s) for s in spec.specialists)}")
    workspace_descriptions = {
        "agents": "active agents",
        "skills": "active skills",
        "workflows": "active workflows",
        "rules": "active rules",
        "shared": "shared modules",
        "scripts": "active scripts",
    }
    listed_dirs = (
        [d for d in workspace_descriptions if d in workspace_dirs]
        if workspace_dirs is not None
        else list(workspace_descriptions)
    )
    lines += [
        "",
        "## Portable AI Workspace",
        "",
        "- Activated portable resources live under ``.ai-workspace/``:",
    ]
    for dirname in listed_dirs:
        lines.append(
            f"  - ``.ai-workspace/{dirname}/``"
            f"   {workspace_descriptions[dirname]}"
        )
    lines += [
        "- Runtime adapters derive vendor-specific files from this workspace.",
        "",
    ]
    if active_agents:
        lines += [
            "## Active Agents",
            "",
            _bullet_list(
                [
                    f"**{r.id}** — {r.description or r.name}"
                    f" (score {r.score})" if r.score else f"**{r.id}** — {r.description or r.name}"
                    for r in active_agents
                ]
            ),
            "",
        ]
    if active_skills:
        lines += [
            "## Active Skills",
            "",
            _bullet_list([f"**{r.id}**" for r in active_skills]),
            "",
        ]
    lines += [
        "## Authority",
        "",
        "- ``.ai-coding-starter/project.yaml`` is the machine-authoritative project config.",
        "- ``.ai-coding-starter/state.yaml`` is the machine-authoritative workflow/session state.",
        "- ``.ai-coding-starter/resources.lock`` is the machine-readable resource/stack lock.",
        "- This file (AGENTS.md) is a derived, readable projection; it cannot override canonical state.",
        "",
    ]
    return "\n".join(lines) + "\n"


def render_context_md(spec: ProjectSpec, state: ProjectState) -> str:
    """Portable CONTEXT.md derived from project.yaml + state.yaml."""
    lines = [
        "# 📋 PROJECT CONTEXT",
        "",
        f"> Project: {spec.name} ({spec.id})",
        "> Derived from canonical state (project.yaml + state.yaml).",
        "> Not an independent machine-authoritative state store.",
        "",
        "## Project Identity",
        "",
        f"- **ID**: {spec.id}",
        f"- **Name**: {spec.name}",
        f"- **Description**: {spec.description or '(not set)'}",
        f"- **Project Type**: {spec.project_type or '(not set)'}",
        f"- **Capabilities**: {', '.join(str(c) for c in spec.capabilities) if spec.capabilities else 'None'}",
        f"- **Stack Bundle**: {spec.stack_bundle or '(not set)'}",
        f"- **Team Pack**: {spec.team_pack or '(not set)'}",
        f"- **Specialists**: {', '.join(str(s) for s in spec.specialists) if spec.specialists else 'None'}",
        f"- **Created**: {spec.created_at}",
        f"- **Updated**: {spec.updated_at}",
        "",
        "## Workflow State",
        "",
        f"- **Phase**: {state.phase}",
        f"- **Focus**: {state.focus or '(not set)'}",
        f"- **Decisions Pointer**: {state.decisions_pointer}",
        f"- **Handoff Pointer**: {state.handoff_pointer}",
        f"- **Canonical Branch**: {state.canonical_branch or 'not initialized / unavailable'}",
        f"- **Active Worktrees**: {len(state.active_worktrees)}",
        "",
        "## Active Tasks",
        "",
        _bullet_list(
            [f"**{t.id}** — {t.title} [{t.status}]" for t in state.active_tasks],
        ),
        "",
        "## Completed Tasks",
        "",
        _bullet_list(
            [f"**{t.id}** — {t.title} ({t.completed_at})" for t in state.completed_tasks],
        ),
        "",
    ]
    return "\n".join(lines) + "\n"


def render_decisions_md() -> str:
    """Append-only architecture decision history (initial content)."""
    return (
        "# Architecture Decisions\n"
        "\n"
        "No decisions recorded yet.\n"
        "\n"
        "This file is append-only. It must not duplicate project configuration "
        "as independent state; canonical configuration lives in "
        "``.ai-coding-starter/project.yaml``.\n"
    )


def render_handoff_md(
    spec: ProjectSpec,
    state: ProjectState,
    *,
    last_session_summary: Optional[str] = None,
    last_session_next_steps: Optional[list[str]] = None,
) -> str:
    """Portable HANDOFF.md: concise continuation interface."""
    next_steps = list(last_session_next_steps or [])
    if not next_steps:
        next_steps = ["Open this project in your coding runtime", "Read .ai-coding-starter/project.yaml", "Continue from state.yaml phase"]
    lines = [
        "# Handoff",
        "",
        f"> Continuation interface for {spec.name} ({spec.id}).",
        "> Regeneratable from canonical state plus append-only human context.",
        "",
        "## Project",
        f"- **Name**: {spec.name}",
        f"- **ID**: {spec.id}",
        f"- **Project Type**: {spec.project_type or 'not set'}",
        f"- **Selected Stack**: {spec.stack_bundle or 'not set'}",
        f"- **Team Pack**: {spec.team_pack or 'not set'}",
        f"- **Specialists**: {', '.join(str(s) for s in spec.specialists) if spec.specialists else 'None'}",
        f"- **Capabilities**: {', '.join(str(c) for c in spec.capabilities) if spec.capabilities else 'None'}",
        "",
        "## Current Phase",
        f"- **Phase**: {state.phase}",
        f"- **Focus**: {state.focus or 'not set'}",
        "",
        "## Canonical Branch",
        f"- {state.canonical_branch or 'not initialized / unavailable'}",
        "",
        "## Active Worktrees",
        f"- {len(state.active_worktrees)} worktree(s)",
        "",
        "## Last Session",
        f"- **Summary**: {last_session_summary or 'None / Not recorded'}",
        "",
        "## Next Steps",
        "",
        _bullet_list(next_steps),
        "",
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Portable AI workspace materialization
# ---------------------------------------------------------------------------

def _copy_file(src: Path, dst: Path) -> int:
    """Copy a single file, creating parent dirs. Returns bytes copied."""
    if not src.is_file():
        return 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return src.stat().st_size


def _copy_tree(src: Path, dst: Path) -> int:
    """Copy a directory tree. Returns bytes copied."""
    if not src.is_dir():
        return 0
    total = 0
    for f in sorted(src.rglob("*")):
        if f.is_file():
            rel = f.relative_to(src)
            out = dst / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, out)
            total += f.stat().st_size
    return total


@dataclass(frozen=True)
class WorkspaceMaterialization:
    """Outcome of materializing a resources.lock into ``.ai-workspace/``.

    ``missing`` is fail-closed: a locked materializable resource whose source
    cannot be found (and which is not a generatable agent) is reported instead
    of being silently dropped. ``workspace_dirs`` lists the
    ``.ai-workspace/`` subdirectories that actually received a file.
    """

    written: list[Path] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    workspace_dirs: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.missing


def _load_agency_metadata(catalog_path: Optional[Path | str]) -> dict[str, dict]:
    """Load Agency agent metadata keyed by id (name/description/division)."""
    path = Path(catalog_path) if catalog_path else DEFAULT_AGENCY_CATALOG
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    agents = data.get("agents") if isinstance(data, dict) else None
    if not isinstance(agents, list):
        return {}
    return {
        str(agent.get("id")): agent
        for agent in agents
        if isinstance(agent, dict) and agent.get("id")
    }


def render_portable_workspace(
    dest_dir: Path | str,
    lock: ResourcesLock,
    resources_root: Path | str,
    agency_catalog: Optional[Path | str] = None,
) -> WorkspaceMaterialization:
    """Materialize ``resources.lock`` into ``.ai-workspace/``.

    The lock is the single source of truth: no separate resource selection is
    consulted, so what is locked is exactly what is materialized (invariant:
    LOCKED ACTIVE -> MATERIALIZED for every resource type with a filesystem
    representation).

    Bundled resources are copied from ``resources_root``; Agency agents have no
    bundled source and are generated from lock + ``catalog/agency-agents.yaml``
    metadata. Anything else that cannot be materialized is reported in
    ``missing`` rather than skipped silently.
    """
    dest = Path(dest_dir)
    workspace = dest / ".ai-workspace"
    resources_root = Path(resources_root)
    agency_meta = _load_agency_metadata(agency_catalog)
    written: list[Path] = []
    missing: list[str] = []
    dirs: set[str] = set()

    for res in lock.resources:
        rel = workspace_relpath(res.type, res.id)
        if rel is None:
            # No filesystem representation for this type (e.g.
            # capability-provider); nothing to materialize.
            continue

        dst = workspace / rel
        src = find_resource_source(resources_root, res.type, res.id)
        if src is not None:
            copied = _copy_tree(src, dst) if src.is_dir() else _copy_file(src, dst)
            if copied > 0:
                written.append(dst)
                dirs.add(rel.parts[0])
            else:
                missing.append(f"{res.type}:{res.id}")
            continue

        if res.type == "agent":
            # Agency agents have no bundled source file; materialize them from
            # lock + catalog metadata so AGENTS.md never promises an agent the
            # workspace does not contain.
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(
                _generate_agent_md(res, agency_meta.get(res.id)), encoding="utf-8"
            )
            written.append(dst)
            dirs.add(rel.parts[0])
            continue

        missing.append(f"{res.type}:{res.id}")

    return WorkspaceMaterialization(
        written=written, missing=missing, workspace_dirs=sorted(dirs)
    )


def _generate_agent_md(
    res: LockedResource, meta: Optional[dict] = None
) -> str:
    """Generate a portable agent markdown from lock + catalog metadata."""
    meta = meta or {}
    name = str(meta.get("name") or res.id)
    description = str(meta.get("description") or "")
    division = str(meta.get("division") or "")
    lines = [
        "---",
        f"name: {res.id}",
        f"description: {description or res.id}",
    ]
    if division:
        lines.append(f"division: {division}")
    lines += [
        "---",
        "",
        f"# {name}",
        "",
        "> Portable agent activated for the project.",
        f"> Type: agent | ID: {res.id}",
    ]
    if res.selection_reason:
        lines += ["", f"Selection reason: {res.selection_reason}", ""]
    if description:
        lines += ["", description, ""]
    return "\n".join(lines) + "\n"


def render_all(
    dest_dir: Path | str,
    spec: ProjectSpec,
    state: ProjectState,
    *,
    last_session_summary: Optional[str] = None,
    last_session_next_steps: Optional[list[str]] = None,
    resources: Optional[ResourceSelectionResult] = None,
    workspace_dirs: Optional[list[str]] = None,
) -> list[Path]:
    """Render all derived Markdown files into ``dest_dir`` (project root).

    Derived files live at the project root, while canonical state lives in
    ``.ai-coding-starter/``. When ``resources`` is provided, AGENTS.md lists
    the active agents and skills. ``workspace_dirs`` limits the advertised
    ``.ai-workspace/`` directories to the ones actually materialized.
    """
    dest = Path(dest_dir)
    active_agents = resources.agents if resources else None
    active_skills = [r for r in resources.resources if r.type == "skill"] if resources else None
    files = {
        "AGENTS.md": render_agents_md(
            spec,
            active_agents=active_agents,
            active_skills=active_skills,
            workspace_dirs=workspace_dirs,
        ),
        "CONTEXT.md": render_context_md(spec, state),
        "DECISIONS.md": render_decisions_md(),
        "HANDOFF.md": render_handoff_md(
            spec, state,
            last_session_summary=last_session_summary,
            last_session_next_steps=last_session_next_steps,
        ),
    }
    written: list[Path] = []
    for name, content in files.items():
        path = dest / name
        path.write_text(content, encoding="utf-8")
        written.append(path)
    return written
