#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Interactive Project Creator for VibeCoding
Creates new projects from the canonical catalog (project type -> capabilities ->
stack bundle) and materializes the portable AI workspace (.ai-workspace/).

Usage:
    python new_project.py           # Create new project
    python new_project.py --stats   # View analytics dashboard

Or via Antigravity chat:
    /new
    new project
"""

import os
import sys
import shutil
import importlib
from pathlib import Path

# ============================================
# CONFIGURATION
# ============================================

import json

# M3: catalog + resolver integration (the authoritative selection flow in main()).
from core.catalog_loader import load_catalog, DEFAULT_CATALOG_DIR
from core.resolver import resolve_top, NOT_DECIDED
from core.resource_resolver import resolve_resources

# M4: portable canonical state + derived Markdown (separate layer; the M3
# resolver stays pure and never writes files).
from core.resource_lock import build_resources_lock_with_hashes  # noqa: E402
from core.spec import (
    build_project_spec,
    read_project_spec,
    write_project_spec,
)  # noqa: E402
from core.state import (
    build_initial_state,
    read_state,
    read_resources_lock,
    write_resources_lock,
    write_state,
)  # noqa: E402
from core.portable_renderer import render_all, render_portable_workspace  # noqa: E402
from core.stack_scaffold import scaffold_stack, write_gitignore, write_project_readme  # noqa: E402
from core.agency_specialists import get_all_specialists, get_pack, get_packs_for_project_type
from core.cbm_integration import maybe_initialize_cbm, get_cbm_provider_info  # noqa: E402
from core.agent_reach_integration import maybe_initialize_agent_reach, get_agent_reach_provider_info  # noqa: E402
from core.orca_integration import maybe_initialize_orca, get_orca_provider_info  # noqa: E402
from core import cli_ui  # noqa: E402

# generic-renderer.py has a hyphen in its file name, so use importlib.
_generic_renderer_mod = importlib.import_module("core.generic-renderer")  # noqa: E402
GenericRenderer = _generic_renderer_mod.GenericRenderer  # noqa: E402

CONFIG_FILE = Path(__file__).parent / "config.json"
# Bundled resources are the DEFAULT source
BUNDLED_RESOURCE_ROOT = Path(__file__).parent / "resources"

# MASTER_TEMPLATE_PATH is now OPTIONAL compatibility fallback
if CONFIG_FILE.exists():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            _config = json.load(f)
        # External template is optional - only used as fallback if bundled resources unavailable
        _external = _config.get("MASTER_TEMPLATE_PATH")
        MASTER_TEMPLATE_PATH = Path(_external) if _external else None
        DEFAULT_PROJECT_PATH = Path(_config.get("DEFAULT_PROJECT_PATH", str(Path.home() / "Projects")))
    except Exception:
        MASTER_TEMPLATE_PATH = None
        DEFAULT_PROJECT_PATH = Path.home() / "Projects"
else:
    MASTER_TEMPLATE_PATH = None
    DEFAULT_PROJECT_PATH = Path.home() / "Projects"

# Determine effective resource root (bundled canonical, external as optional fallback)
def get_resource_root() -> Path:
    """Get the effective resource root. Bundled is canonical; external is optional fallback."""
    # Bundled resources are the default source (works offline by default)
    if BUNDLED_RESOURCE_ROOT.exists():
        return BUNDLED_RESOURCE_ROOT
    # External template only as fallback when bundled resources unavailable
    if MASTER_TEMPLATE_PATH and MASTER_TEMPLATE_PATH.exists():
        return MASTER_TEMPLATE_PATH
    return BUNDLED_RESOURCE_ROOT

STARTER_PATH = Path(__file__).parent

# ============================================
# AUTO-DISCOVERY
# ============================================

def get_cmd_output(args):
    """Run command and return output string."""
    try:
        output = subprocess.check_output(list(args), stderr=subprocess.STDOUT)
        return output.decode('utf-8').strip()
    except Exception:
        return None

def get_git_user():
    """Get Git user name and email."""
    name = get_cmd_output(["git", "config", "user.name"])
    email = get_cmd_output(["git", "config", "user.email"])
    return {"name": name or "Unknown User", "email": email or "unknown@example.com"}

def check_tools():
    """Check installed tools and versions."""
    tools = {}

    # Checkers map: name -> specific command flag
    checkers = {
        "node": ["node", "-v"],
        "python": ["python", "--version"],
        "git": ["git", "--version"],
        "gh": ["gh", "--version"],
        "npm": ["npm", "-v"],
        "pnpm": ["pnpm", "-v"],
        "yarn": ["yarn", "-v"],
        "bun": ["bun", "-v"],
        "docker": ["docker", "-v"]
    }

    print("\n  🕵️‍♂️  Auto-Discovery System:")

    for tool, cmd in checkers.items():
        ver = get_cmd_output(cmd)
        if ver:
            # Clean version string
            ver = ver.split('\n')[0]  # First line only
            # Remove "v" prefix if mostly numbers
            if ver.startswith('v') and ver[1].isdigit():
                ver = ver[1:]

            tools[tool] = ver
            print(f"    ✅ {tool.ljust(10)} : {ver}")
        else:
            print(f"    ❌ {tool.ljust(10)} : Not found")

    return tools

def detect_os_info():
    """Detect OS and Shell info."""
    import platform
    info = {
        "os": f"{platform.system()} {platform.release()}",
        "shell": os.environ.get("SHELL") or os.environ.get("COMSPEC") or "Unknown"
    }
    return info

# ============================================
# UTILITY FUNCTIONS
# ============================================

import subprocess  # Ensure subprocess is available

def clear_screen():
    """Clear terminal screen."""
    os.system('cls' if os.name == 'nt' else 'clear')


def print_header():
    """Print the wizard header using the centralized CLI UI."""
    clear_screen()
    print(cli_ui.title("AI Coding Starter", "2.1.1", width=66))
    print()


def print_success(msg):
    """Print success message."""
    print(cli_ui.success(msg))


def print_error(msg):
    """Print error message."""
    print(cli_ui.error(msg))


def print_info(msg):
    """Print info message."""
    print(cli_ui.info(msg))

def get_input(prompt, default=None):
    """Get user input with optional default."""
    if default:
        user_input = input(f"  {prompt} [{default}]: ").strip()
        return user_input if user_input else default
    return input(f"  {prompt}: ").strip()


# Reviewed date applied to bundled resource provenance in the resources lock.
BUNDLED_REVIEWED_DATE = "2026-11-06"


def format_size(bytes_count):
    """Format bytes to human readable size."""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_count < 1024:
            return f"{bytes_count:.1f} {unit}"
        bytes_count /= 1024
    return f"{bytes_count:.1f} TB"

# ============================================
# M3: CATALOG-BASED WIZARD FLOW
# ============================================
# New authoritative selection flow:
#   project type -> capabilities -> resolver -> ONE coherent stack bundle
# This is the only selection flow; the legacy preset/multi-type pipeline was
# removed once resources.lock became the single materialization source.

TECH_DISPLAY_NAMES = {
    "nextjs": "Next.js",
    "react": "React",
    "react-native": "React Native",
    "vue": "Vue",
    "aspnet-core": "ASP.NET Core",
    "fastapi": "FastAPI",
    "nestjs": "NestJS",
    "tauri": "Tauri",
    "postgresql": "PostgreSQL",
    "sqlite": "SQLite",
    "supabase-client": "Supabase Client",
    "supabase-auth": "Supabase Auth",
    "aspnet-identity": "ASP.NET Identity",
    "ef-core": "EF Core",
    "sqlalchemy": "SQLAlchemy",
    "prisma": "Prisma",
    "redis": "Redis",
    "celery": "Celery",
    "rabbitmq": "RabbitMQ",
    "pgvector": "pgvector",
    "vercel": "Vercel",
    "railway": "Railway",
    "aws": "AWS",
    "netlify": "Netlify",
    "tailwindcss": "TailwindCSS",
    "css": "CSS",
    "pytest": "Pytest",
    "xunit": "xUnit",
    "none": "None",
}


def display_id(value: str) -> str:
    """Human-readable display name for a technology ID (UI only, not identity)."""
    return TECH_DISPLAY_NAMES.get(value, value.replace("-", " ").title())


def load_starter_catalog():
    """Load the M3 catalog offline and deterministically."""
    return load_catalog(DEFAULT_CATALOG_DIR)


def select_project_type(catalog):
    """Step 1: choose a project type from the catalog."""
    types = sorted(catalog.project_types.values(), key=lambda pt: str(pt.id))
    print()
    print(cli_ui.section("BƯỚC 1: LOẠI DỰ ÁN (Project Type)"))
    for i, pt in enumerate(types, 1):
        marker = "  (chưa quyết định)" if str(pt.id) == NOT_DECIDED else ""
        print(cli_ui.option(str(i), pt.name + marker, pt.description))
    print()
    while True:
        selection = get_input("Chọn loại dự án (hoặc Enter để chọn 'Not Decided')", "")
        if not selection:
            return NOT_DECIDED
        try:
            idx = int(selection.strip()) - 1
            if 0 <= idx < len(types):
                return str(types[idx].id)
        except ValueError:
            pass
        print_error("Lựa chọn không hợp lệ!")


def select_capabilities(catalog, project_type_id):
    """Step 2: choose relevant capabilities for the project type.

    Progressive disclosure: only capabilities relevant to the selected project
    type are shown, defaults are preselected, and skipping is allowed.
    """
    pt = catalog.project_types[project_type_id]
    relevant = sorted({
        str(c) for c in (
            list(pt.default_capabilities) + list(pt.recommended_capabilities)
        )
    })
    defaults = {str(c) for c in pt.default_capabilities}
    print()
    print(cli_ui.section("BƯỚC 2: KHẢ NĂNG (Capabilities)"))
    print(cli_ui.metadata("Loại dự án", pt.name))
    print("  Mặc định đã được chọn (bổ sung hoặc bỏ chọn bằng số):")
    for i, cap_id in enumerate(relevant, 1):
        cap = catalog.capabilities[cap_id]
        marked = "✅" if cap_id in defaults else "⭕"
        print(f"    [{cli_ui.dim(str(i))}] {marked} {cli_ui.bright_cyan(cap.name)} — {cli_ui.dim(cap.description)}")
    selection = get_input(
        "Chọn năng lực bổ sung (số, cách nhau bởi dấu phẩy; -số để bỏ chọn) "
        "hoặc Enter để dùng mặc định: ",
        "",
    )
    if not selection:
        return sorted(defaults)
    chosen = set(defaults)
    try:
        for raw in selection.split(","):
            token = raw.strip()
            if not token:
                continue
            remove = token.startswith("-")
            if remove:
                token = token[1:].strip()
            idx = int(token) - 1
            if not 0 <= idx < len(relevant):
                raise ValueError(token)
            cap_id = relevant[idx]
            if remove:
                chosen.discard(cap_id)
            else:
                chosen.add(cap_id)
        return sorted(chosen)
    except ValueError:
        print_error("Lựa chọn không hợp lệ, dùng mặc định.")
        return sorted(defaults)


def resolve_stacks(catalog, project_type_id, cap_ids):
    """Step 3: resolve compatible, ranked stack bundles (offline, deterministic)."""
    return resolve_top(project_type_id, cap_ids, catalog, limit=5)


def select_bundle(result, catalog):
    """Step 4: choose ONE bundle from the ranked recommendations."""
    print()
    print(cli_ui.section("BƯỚC 3: STACK BUNDLE (chọn MỘT bundle duy nhất)"))
    if not result.ok:
        print_error(result.rejection_reason or "Không thể giải quyết stack.")
        return None
    for i, rec in enumerate(result.bundles, 1):
        mark = " (recommended)" if i == 1 else ""
        print(cli_ui.option(str(i), rec.name + f" ({rec.profile})" + mark, rec.description))
        if rec.matched_capabilities:
            print(cli_ui.metadata("  Khả năng khớp", ", ".join(rec.matched_capabilities)))
        if rec.missing_capabilities:
            print(cli_ui.metadata("  Chưa có", ", ".join(rec.missing_capabilities)))
    print()
    while True:
        selection = get_input(
            "Chọn một bundle (số) hoặc Enter để chọn bundle đầu tiên: ", ""
        )
        if not selection:
            return result.bundles[0].bundle_id if result.bundles else None
        try:
            idx = int(selection.strip()) - 1
            if 0 <= idx < len(result.bundles):
                return result.bundles[idx].bundle_id
        except ValueError:
            pass
        print_error("Lựa chọn không hợp lệ!")


def select_team_pack(
    catalog, project_type_id: str, bundle_id: str, phase: str = "planning"
) -> tuple[str, list[str]]:
    """Step 4: Select team pack and specialist agents for the project.

    Args:
        phase: Workflow phase from state.yaml. New projects are ``planning``
            (greenfield), so the first/default pack is the greenfield pack.
            Maintenance phases surface bug-fix/refactor packs first.

    Returns:
        Tuple of (selected_pack_id, list_of_specialist_ids)
    """
    specialists = get_all_specialists()
    recommended_packs = get_packs_for_project_type(project_type_id, phase=phase)

    print()
    print(cli_ui.section("BƯỚC 4: TEAM PACK (chọn chuyên gia cho dự án)"))

    if not recommended_packs:
        print_info("Không có team pack nào được khuyến nghị cho loại dự án này.")
        print_info("Sẽ chỉ sử dụng core team mặc định.")
        core_specialists = [s.id for s in specialists if s.activation == "always"]
        return "default", core_specialists

    print("Team pack được khuyến nghị cho dự án này:")
    for i, pack_id in enumerate(recommended_packs, 1):
        pack = get_pack(pack_id)
        if not pack:
            continue
        core_count = len(pack["core"])
        specialist_count = len(pack["specialists"])
        print(cli_ui.option(str(i), pack["name"], f"{pack['description']} (core: {core_count}, specialists: {specialist_count})"))

    print()
    print("  0. Chỉ core team (không chuyên gia bổ sung)")
    print()

    while True:
        selection = get_input(f"Chọn team pack (0-{len(recommended_packs)}) hoặc Enter để chọn pack đầu tiên: ", "1")
        if not selection:
            selection = "1"
        try:
            idx = int(selection.strip())
            if idx == 0:
                core_specialists = [s.id for s in specialists if s.activation == "always"]
                return "core-only", core_specialists
            elif 1 <= idx <= len(recommended_packs):
                selected_pack_id = recommended_packs[idx - 1]
                pack = get_pack(selected_pack_id)
                if pack:
                    all_specialist_ids = pack["core"] + pack["specialists"]
                    # Verify they exist in our filtered catalog
                    valid_ids = [sid for sid in all_specialist_ids if any(s.id == sid for s in specialists)]
                    return selected_pack_id, valid_ids
                return selected_pack_id, []
        except ValueError:
            pass
        print_error("Lựa chọn không hợp lệ!")


def bundle_to_tech_stack(bundle, project_type_name=None):
    """Convert a StackBundle into the legacy tech_stack dict shape."""
    techs = bundle.technologies

    def show(role: str) -> str:
        val = str(techs.get(role, "none"))
        return "None" if val == "none" else display_id(val)

    stack = {
        "type": "bundle",
        "bundle_id": str(bundle.id),
        "bundle_name": bundle.name,
        "frontend": show("frontend"),
        "backend": show("backend"),
        "database": show("database"),
        "orm": show("orm") if "orm" in techs else "None",
        "cache": show("cache") if "cache" in techs else "None",
        "hosting": show("hosting") if "hosting" in techs else "None",
        "styling": show("styling") if "styling" in techs else "None",
        "extras": [str(c) for c in bundle.capabilities],
    }
    if project_type_name is not None:
        stack["project_type"] = project_type_name
    return stack


# ============================================
# MAIN WIZARD
# ============================================

def main():
    """Main wizard flow for AI-Coding-starter V2.

    Flow:
      1. Detect environment (Python, resources, etc.)
      2. Collect project identity (name, path)
      3. Select project type -> capabilities -> resolver -> ONE bundle
      4. Resolve resources using declarative adapter model
      5. Select runtime adapter (portable/codex/opencode/antigravity/claude-code/cursor)
      6. Build canonical state IN MEMORY (spec, state, lock)
      7. Show preview of what will be created
      8. Get explicit user confirmation
      9. AFTER confirmation: write canonical state, copy resources,
         render Markdown, install runtime adapter
    """

    print_header()

    # Step 1: Resolve resource root (bundled is default, external is optional)
    resource_root = get_resource_root()

    if resource_root is BUNDLED_RESOURCE_ROOT:
        print_success(f"Using bundled resources: {resource_root}")
    elif MASTER_TEMPLATE_PATH is not None:
        print_success(f"Using external template (compatibility override): {resource_root}")
    else:
        print_error("No resource root available. Bundled resources are missing.")
        print()
        print_info("Ensure the 'resources/' directory exists in the starter repository.")
        print()
        sys.exit(1)

    print_header()

    # Step 0: Auto-Discovery
    env_info = {
        "git_user": get_git_user(),
        "tools": check_tools(),
        "os_info": detect_os_info()
    }
    print(f"    System: {env_info['os_info']['os']} | Shell: {env_info['os_info']['shell']}")
    _gu = env_info['git_user']
    _name = _gu['name']
    _email = _gu['email']
    print(f"    Git User: {_name} <{_email}>\n")

    # Step 1: Get project name
    project_name = get_input("Ten du an", "my-project")

    # Validate project name
    project_name = project_name.replace(" ", "-").lower()

    # Step 2: Get project path
    project_path = get_input("Duong dan du an", str(DEFAULT_PROJECT_PATH))
    project_path = Path(project_path)

    full_project_path = project_path / project_name

    # Check if already exists - reject if non-empty directory.
    # NOTE: we deliberately do NOT create project_path here (CF-1):
    # nothing is written to disk before explicit user confirmation.
    if full_project_path.exists() and any(full_project_path.iterdir()):
        print_error(f"Thu muc '{full_project_path}' da ton tai va khong trong!")
        print_info("Vui long chon ten du an khac hoac thu muc khac.")
        sys.exit(0)

    # Step 3 (M3): Project type -> capabilities -> resolver -> ONE bundle.
    catalog = load_starter_catalog()
    project_type_id = select_project_type(catalog)
    selected_cap_ids = select_capabilities(catalog, project_type_id)
    resolution = resolve_stacks(catalog, project_type_id, selected_cap_ids)
    bundle_id = select_bundle(resolution, catalog)
    if bundle_id is None:
        print_info("Da huy.")
        sys.exit(0)
    bundle = catalog.stack_bundles[bundle_id]
    project_type_display = catalog.project_types[project_type_id].name
    tech_stack = bundle_to_tech_stack(bundle, project_type_display)

    # Step 4 (NEW): Select team pack and specialist agents
    team_pack_id, specialist_ids = select_team_pack(catalog, project_type_id, bundle_id)

    # Step 3b (M7): Resolve resources using declarative adapter model.
    # CF-5: the same effective resource root (bundled or external fallback)
    # is used by both the resolver and the copier so authority is consistent.
    resource_selection = resolve_resources(
        project_type_id,
        selected_cap_ids,
        bundle_id,
        catalog_dir=DEFAULT_CATALOG_DIR,
        resources_root=resource_root,
    )
    if not resource_selection.ok:
        for err in resource_selection.errors:
            print_error(err)
        sys.exit(1)

    # Step 4 (M4): Build canonical state IN MEMORY (no writes yet)
    spec = build_project_spec(
        project_name,
        project_type_id=project_type_id,
        capabilities=selected_cap_ids,
        stack_bundle_id=bundle_id,
        team_pack_id=team_pack_id,
        specialist_ids=specialist_ids,
        description="",
    )
    state = build_initial_state(
        str(spec.id),
        phase="planning",
        focus="",
        canonical_branch=None,
    )

    # M9: Check CBM availability for optional provider entry in resources.lock
    from core.cbm_integration import get_cbm_provider_info
    cbm_provider_info = get_cbm_provider_info()

    lock_resources = [
        {
            "id": r.id,
            "type": r.type,
            "version": r.version,
            "provenance": {
                "source": r.provenance_source,
                "commit_sha": r.provenance_commit_sha,
                "license": r.provenance_license,
                "reviewed_date": BUNDLED_REVIEWED_DATE,
                "transformation": "none",
            },
            "selection_reason": r.selection_reason,
        }
        for r in resource_selection.resources
    ]

    # Add CBM as optional capability provider if available
    if cbm_provider_info:
        lock_resources.append({
            "id": "codebase-memory",
            "type": "capability-provider",
            "version": "1.0.0",
            "provenance": {
                "source": "codebase-memory-mcp",
                "commit_sha": "612eee2518ef84cc573e491fdee5fa5c90264cb5",
                "license": "MIT",
                "reviewed_date": "2026-11-24",
                "transformation": "none",
            },
            "selection_reason": "capability:code-intelligence (optional provider)",
            "runtime_representations": cbm_provider_info,
        })

    # M10: Check Agent-Reach availability for optional provider entry in resources.lock
    agent_reach_provider_info = get_agent_reach_provider_info()

    # Add Agent-Reach as optional capability provider if available
    if agent_reach_provider_info:
        lock_resources.append({
            "id": "agent-reach",
            "type": "capability-provider",
            "version": "1.0.0",
            "provenance": {
                "source": "agent-reach",
                "commit_sha": "main",
                "license": "MIT",
                "reviewed_date": "2026-11-24",
                "transformation": "none",
            },
            "selection_reason": "capability:research-web (optional provider)",
            "runtime_representations": agent_reach_provider_info,
        })

    # M11: Check Orca availability for optional provider entry in resources.lock
    orca_provider_info = get_orca_provider_info()

    # Add Orca as optional capability provider if available
    if orca_provider_info:
        lock_resources.append({
            "id": "orca",
            "type": "capability-provider",
            "version": "1.0.0",
            "provenance": {
                "source": "orca",
                "commit_sha": "main",
                "license": "MIT",
                "reviewed_date": "2026-11-24",
                "transformation": "none",
            },
            "selection_reason": "capability:orchestration (optional provider)",
            "runtime_representations": orca_provider_info,
        })

    lock = build_resources_lock_with_hashes(
        bundle_id,
        resource_selection,
        resource_root,
        requested_bundle_id=bundle_id,
    )

    # Step 5: Runtime selection
    runtime_id = select_runtime()

    # Step 6: Preview (show what will be created)
    print_preview(
        project_name, project_type_id, selected_cap_ids,
        bundle_id, tech_stack, resource_selection, runtime_id,
        full_project_path
    )

    # Step 7: Confirm
    confirm = get_input("\nTao du an? (y/n)", "y")
    if confirm.lower() != 'y':
        print_info("Da huy.")
        sys.exit(0)

    # Step 8: WRITE EVERYTHING (after confirmation only)
    # Transactional strategy (CF-2): build into a staging directory, then
    # atomically finalize into the target. On any failure, staging is removed
    # and the target / user files are never touched.

    # Create parent directory now that the user has confirmed (CF-1: nothing
    # is created before confirmation).
    project_path.mkdir(parents=True, exist_ok=True)

    staging = project_path / f".staging-{project_name}-{os.getpid()}"
    staging.mkdir(parents=True, exist_ok=True)
    staging_proj = staging / project_name

    runtime_ok = True
    runtime_errors: list[str] = []
    total_bytes = 0

    try:
        # Create project folder inside staging
        staging_proj.mkdir(parents=True, exist_ok=True)

        # Write canonical state files
        write_project_spec(staging_proj, spec)
        write_state(staging_proj, state)
        write_resources_lock(staging_proj, lock)

        # Materialize the portable AI workspace (.ai-workspace/) with the
        # actual contents of every active portable resource. This replaces the
        # legacy root-level agents/skills/.shared/workflows/scripts/core/rules
        # selective copy; V2 projects no longer emit the legacy V1 layout.
        # The lock is the single source of truth for what gets materialized;
        # a locked resource with no source is a hard error (fail-closed).
        materialization = render_portable_workspace(
            staging_proj, lock, resource_root
        )
        if not materialization.ok:
            raise RuntimeError(
                "Locked resources could not be materialized: "
                + ", ".join(materialization.missing)
            )
        total_bytes = sum(p.stat().st_size for p in materialization.written)

        # Render derived Markdown (AGENTS.md, CONTEXT.md, DECISIONS.md,
        # HANDOFF.md) from canonical state. No root GEMINI.md here; only the
        # Antigravity runtime adapter may emit .agent/GEMINI.md.
        render_all(
            staging_proj,
            spec,
            state,
            resources=resource_selection,
            workspace_dirs=materialization.workspace_dirs,
        )

        # Scaffold the resolved stack (e.g. react-static -> React + Vite +
        # TypeScript + TailwindCSS). Local templates only; no network.
        scaffold_stack(staging_proj, bundle_id, project_name)

        # Stack-aware .gitignore. Canonical state (.ai-coding-starter/) and
        # the portable workspace (.ai-workspace/) are never ignored.
        write_gitignore(staging_proj, bundle_id)

        # Project README (owned by the generated project, not the starter).
        write_project_readme(
            staging_proj, project_name, project_type_id,
            selected_cap_ids, bundle_id, runtime_id,
        )

        # Install runtime adapter (into staging)
        if runtime_id != "portable":
            renderer = GenericRenderer(
                staging_proj, adapters_dir=str(STARTER_PATH / "runtime-adapters")
            )
            render_result = renderer.install(runtime_id)
            if not render_result.ok:
                runtime_ok = False
                runtime_errors = list(render_result.errors)
                for err in render_result.errors:
                    print_error(err)
            else:
                print_success(f"Runtime adapter '{runtime_id}' installed")

            # Render selected agents for the chosen runtime (M6.6).
            agents_data = []
            for r in resource_selection.resources:
                if r.type == "agent":
                    agents_data.append({
                        "id": r.id,
                        "name": r.name,
                        "description": r.description,
                        "division": r.division,
                        "body": r.description,
                    })
            if agents_data:
                agent_render_result = renderer.render_agents(runtime_id, agents_data)
                if not agent_render_result.ok:
                    runtime_ok = False
                    runtime_errors.extend(agent_render_result.errors)
                    for err in agent_render_result.errors:
                        print_error(err)
                else:
                    print_success(
                        f"Rendered {len(agents_data)} agent(s) for {runtime_id}"
                    )

    except Exception as exc:
        # Rollback: remove staging, never touch the target or user files.
        shutil.rmtree(staging, ignore_errors=True)
        print_error(f"Loi tao du an: {exc}")
        print_info("Da hoan tat bo dau; khong file nao duoc ghi vao muc tieu.")
        sys.exit(1)

    # Commit staging into target (atomic rename where possible; copy fallback).
    try:
        if full_project_path.exists():
            # Target exists (must be empty per pre-confirmation check); merge.
            _merge_dir_contents(staging_proj, full_project_path)
        else:
            os.replace(staging_proj, full_project_path)
    except OSError:
        # Cross-device rename fallback: copy then remove staging.
        try:
            if full_project_path.exists():
                _merge_dir_contents(staging_proj, full_project_path)
            else:
                shutil.copytree(staging_proj, full_project_path)
        except OSError:
            shutil.rmtree(staging, ignore_errors=True)
            raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    # Step 9: Show completion with honest status (CF-4).
    print()
    print(cli_ui.title("Hoan Tat", width=66))
    if runtime_id != "portable" and not runtime_ok:
        print(cli_ui.warning("HOAN TAT (PHAN LOI CAI DAT RUNTIME)"))
    else:
        print(cli_ui.success("HOAN TAT!"))
    print(cli_ui.metadata("Du an", str(full_project_path)))
    print(cli_ui.metadata("Kich thuoc", format_size(total_bytes)))
    from core.stack_scaffold import scaffold_support_for
    support = scaffold_support_for(bundle_id)
    support_label = ("Day du (nguon ung dung da duoc tao)" if support == "full"
                     else "Chi metadata (khong tao nguon ung dung)")
    print(cli_ui.metadata("Ho tro scaffold", support_label))
    print()

    # M9: Optional Codebase Memory integration (fail-open)
    cbm_result = maybe_initialize_cbm(full_project_path, interactive=False)
    if cbm_result.get("initialized"):
        print(cli_ui.success(f"Codebase Memory: {cbm_result.get('message', 'initialized')}"))
        # Add CBM provider info to resources.lock for future reference
        # (This is optional and non-blocking)
    elif cbm_result.get("message"):
        print(cli_ui.info(f"Codebase Memory: {cbm_result['message']}"))
    print()

    # M10: Optional Agent-Reach integration (fail-open)
    agent_reach_result = maybe_initialize_agent_reach(full_project_path, interactive=False)
    if agent_reach_result.get("initialized"):
        print(cli_ui.success(f"Agent-Reach: {agent_reach_result.get('message', 'available')}"))
    elif agent_reach_result.get("message"):
        print(cli_ui.info(f"Agent-Reach: {agent_reach_result['message']}"))
    print()

    # M11: Optional Orca integration (fail-open)
    orca_result = maybe_initialize_orca(full_project_path, interactive=False)
    if orca_result.get("initialized"):
        print(cli_ui.success(f"Orca: {orca_result.get('message', 'available')}"))
    elif orca_result.get("message"):
        print(cli_ui.info(f"Orca: {orca_result['message']}"))
    print()

    # Note: Runtime adapter rendering is handled above via GenericRenderer
    # for the selected runtime only. apply_all_adapters() is NOT called here
    # to preserve portable-mode neutrality and selected-runtime isolation.
    print()

    if runtime_id != "portable" and not runtime_ok:
        print(cli_ui.metadata("Trang thai", "PARTIAL_SUCCESS"))
        print(cli_ui.info("Trang thai can duoc cap nhat va chay lai de cai dat runtime adapter."))
        if runtime_errors:
            print(cli_ui.metadata("Loi cai dat runtime", "; ".join(runtime_errors)))
        print(cli_ui.section("Buoc tiep theo:"))
        print(cli_ui.bullet(f"Mo thu muc '{full_project_path}' trong {runtime_id}"))
        print(cli_ui.bullet("Xem .ai-coding-starter/project.yaml"))
        print(cli_ui.bullet("Bat dau VibeCoding!"))
        print(cli_ui.bullet("Cai dat runtime adapter sau (chay lai new_project.py va chon runtime)."))
    else:
        full_size = 10 * 1024 * 1024
        savings = max(0, 100 - (total_bytes / full_size * 100))
        print(cli_ui.metadata("Tiet kiem", f"~{savings:.0f}% so voi full template"))
        print(cli_ui.section("Buoc tiep theo:"))
        print(cli_ui.bullet(f"Mo thu muc '{full_project_path}' trong {runtime_id}"))
        print(cli_ui.bullet("Xem .ai-coding-starter/project.yaml"))
        print(cli_ui.bullet("Bat dau VibeCoding!"))
        print(cli_ui.bullet("Xem dashboard: python new_project.py --stats"))
    print()


def _merge_dir_contents(src: Path, dst: Path) -> None:
    """Copy all contents of ``src`` into existing directory ``dst``."""
    src = Path(src)
    dst = Path(dst)
    for item in src.iterdir():
        target = dst / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)


def load_runtime_metadata() -> dict:
    """Load runtime display metadata from the canonical adapter catalog.

    Falls back to an empty dict if the catalog is unavailable, so the menu
    still works offline.
    """
    path = DEFAULT_CATALOG_DIR / "runtime-capabilities.yaml"
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return {str(r.get("id")): r for r in data.get("runtimes", []) if isinstance(r, dict)}
    except (OSError, ValueError):
        return {}


def select_runtime():
    """Select runtime adapter for the project.

    Portable is the default (§27). Descriptions are loaded from the adapter
    catalog rather than hardcoded stale paths (§26).

    Returns:
        Runtime ID string or "portable" for portable-only.
    """
    meta = load_runtime_metadata()
    order = ["portable", "codex", "opencode", "antigravity", "claude-code", "cursor"]

    runtimes = []
    for rid in order:
        if rid == "portable":
            name = "Portable"
            desc = ("Canonical state + portable AI workspace (.ai-workspace/) + "
                    "root AGENTS.md. Recommended if you may switch between AI "
                    "coding environments.")
        else:
            m = meta.get(rid, {})
            name = str(m.get("name", rid))
            desc = str(m.get("description", ""))
            paths = m.get("project_paths", [])
            if paths:
                desc = f"{desc} Project paths: {', '.join(paths)}"
        runtimes.append((rid, name, desc))

    print()
    print(cli_ui.title("AI Coding Starter", "2.1.1", width=66))
    print(cli_ui.section("SELECT RUNTIME ADAPTER"))
    print("  Select how project instructions will be represented:")
    print()
    for i, (rid, name, desc) in enumerate(runtimes, 1):
        mark = " (recommended)" if rid == "portable" else ""
        print(cli_ui.option(str(i), name + mark, desc))
    print()

    while True:
        selection = get_input(f"Select runtime (1-{len(runtimes)})", "1")
        try:
            idx = int(selection.strip()) - 1
            if 0 <= idx < len(runtimes):
                return runtimes[idx][0]
            print_error(f"Invalid selection! Choose 1-{len(runtimes)}")
        except ValueError:
            print_error("Invalid selection! Please enter a number.")


def print_preview(project_name, project_type_id, selected_cap_ids,
                  bundle_id, tech_stack, resource_selection, runtime_id,
                  project_root):
    """Show preview of what will be generated, with selection reasons."""
    print()
    print(cli_ui.title("Preview", width=66))
    print(cli_ui.metadata("Project", project_name))
    print(cli_ui.metadata("Location", str(project_root)))
    print(cli_ui.metadata("Type", project_type_id))
    caps = ", ".join(selected_cap_ids) if selected_cap_ids else "(none)"
    print(cli_ui.metadata("Capabilities", caps))
    from core.stack_scaffold import scaffold_support_for
    support = scaffold_support_for(bundle_id)
    support_label = "full" if support == "full" else "metadata-only (no app source scaffolded)"
    print(cli_ui.metadata("Stack", f"{tech_stack.get('bundle_name', bundle_id)} ({bundle_id}) [{support_label}]"))
    print(cli_ui.metadata("Runtime", runtime_id))
    print()

    agents = resource_selection.agents
    print(cli_ui.section(f"Agents selected: {len(agents)}"))
    for r in agents:
        score_part = f"  {cli_ui.dim('score')}={cli_ui.bright_white(str(r.score))}" if r.score else ""
        reason = cli_ui.dim(r.selection_reason)
        print(f"  {cli_ui.bright_cyan(r.id)}{score_part}")
        print(f"        {reason}")
    print()

    non_agents = [r for r in resource_selection.resources if r.type != "agent"]
    if non_agents:
        print(cli_ui.section("Other portable resources"))
        for r in non_agents:
            print(f"  {cli_ui.cyan(r.type)}:{cli_ui.white(r.id)}  {cli_ui.dim(r.selection_reason)}")
        print()

    print(cli_ui.metadata("Portable workspace", ".ai-workspace/"))
    print(cli_ui.metadata("Canonical state", ".ai-coding-starter/"))
    print()


def _runtime_agents_from_workspace(project_root: Path) -> list[dict]:
    """Build agent render data from the portable .ai-workspace.

    Reads ``.ai-workspace/agents/{id}.md`` for every locked agent so the
    runtime adapter can render real agent contents during a runtime switch.
    """
    state_dir = project_root / ".ai-coding-starter"
    lock_path = state_dir / "resources.lock"
    agents: list[dict] = []
    try:
        lock = read_resources_lock(lock_path)
    except Exception:
        return agents
    workspace_agents = project_root / ".ai-workspace" / "agents"
    for res in lock.resources:
        if res.type != "agent":
            continue
        agent_file = workspace_agents / f"{res.id}.md"
        name = res.id
        description = ""
        body = ""
        if agent_file.is_file():
            text = agent_file.read_text(encoding="utf-8")
            if text.startswith("---\n"):
                end = text.find("\n---", 4)
                if end != -1:
                    front = text[4:end]
                    body = text[end + 4:].lstrip("\n")
                    for line in front.splitlines():
                        if line.startswith("name:"):
                            name = line.split(":", 1)[1].strip() or res.id
                        elif line.startswith("description:"):
                            description = line.split(":", 1)[1].strip()
                else:
                    body = text
            else:
                body = text
        agents.append({
            "id": res.id,
            "name": name,
            "description": description,
            "division": "",
            "body": body or description,
        })
    return agents


def switch_runtime(project_path: str | Path, runtime_id: str) -> bool:
    """Switch an existing generated project to a different runtime.

    Preserves canonical state (``.ai-coding-starter/``) and the portable
    workspace (``.ai-workspace/``); only runtime-owned derived files change.
    """
    project_path = Path(project_path)
    state_dir = project_path / ".ai-coding-starter"
    if not state_dir.is_dir():
        cli_ui.error(f"No AI-Coding-starter project at {project_path}")
        return False

    # Snapshot canonical state + portable workspace before switching.
    before = _snapshot_canonical(project_path)

    renderer = GenericRenderer(
        project_path, adapters_dir=str(STARTER_PATH / "runtime-adapters")
    )

    # Determine the previous runtime(s) from the ownership manifest.
    manifest = renderer._read_manifest()
    runtimes = manifest.get("runtimes", {}) if isinstance(manifest, dict) else {}
    previous_runtimes: list[str] = []
    if isinstance(runtimes, dict):
        for rid in runtimes:
            if rid != runtime_id and rid != "portable":
                previous_runtimes.append(rid)

    for previous in previous_runtimes:
        res = renderer.uninstall(previous)
        for err in res.errors:
            cli_ui.warning(f"uninstall {previous}: {err}")
        if res.ok:
            cli_ui.success(f"Previous runtime '{previous}' removed")

    if runtime_id != "portable":
        install_result = renderer.install(runtime_id)
        if not install_result.ok:
            for err in install_result.errors:
                cli_ui.error(err)
            cli_ui.error(f"Failed to install runtime '{runtime_id}'")
            return False
        cli_ui.success(f"Runtime adapter '{runtime_id}' installed")

        # Render selected agents into the target runtime (derived, reversible).
        agents_data = _runtime_agents_from_workspace(project_path)
        if agents_data:
            agent_result = renderer.render_agents(runtime_id, agents_data)
            if not agent_result.ok:
                for err in agent_result.errors:
                    cli_ui.warning(f"agent render: {err}")
            else:
                cli_ui.success(
                    f"Rendered {len(agents_data)} agent(s) for {runtime_id}"
                )
    else:
        cli_ui.success("Switched to Portable (no runtime-specific files)")

    # Verify canonical state and portable workspace are byte-identical.
    after = _snapshot_canonical(project_path)
    if before != after:
        cli_ui.error("Canonical state changed during switch — this is a bug")
        return False
    cli_ui.success("Canonical state and portable workspace preserved")
    return True


def _snapshot_canonical(project_root: Path) -> dict:
    """Snapshot canonical state files and portable workspace contents."""
    snap: dict[str, bytes] = {}
    state_dir = project_root / ".ai-coding-starter"
    for fname in ("project.yaml", "state.yaml", "resources.lock"):
        p = state_dir / fname
        if p.is_file():
            snap[p.as_posix()] = p.read_bytes()
    workspace = project_root / ".ai-workspace"
    if workspace.is_dir():
        for p in sorted(workspace.rglob("*")):
            if p.is_file():
                snap[p.relative_to(project_root).as_posix()] = p.read_bytes()
    return snap


def _parse_cli_args(argv: list[str]) -> dict:
    """Parse top-level CLI flags: --stats, --switch-runtime, --project, --no-color, --deploy-agents, --list-agents."""
    result = {
        "stats": False,
        "switch_runtime": None,
        "project": None,
        "no_color": False,
        "deploy_agents": False,
        "list_agents": False,
        "agent_task": None,
        "sync_upstream": False,
        "check_updates": False,
        "verify_lock": False,
        "init_upstream": False,
        "validate_schema": False,
    }
    i = 1
    while i < len(argv):
        arg = argv[i]
        if arg == "--stats":
            result["stats"] = True
        elif arg == "--no-color":
            result["no_color"] = True
        elif arg == "--switch-runtime":
            i += 1
            if i < len(argv):
                result["switch_runtime"] = argv[i]
        elif arg == "--project":
            i += 1
            if i < len(argv):
                result["project"] = argv[i]
        elif arg == "--deploy-agents":
            result["deploy_agents"] = True
        elif arg == "--list-agents":
            result["list_agents"] = True
        elif arg == "--agent-task":
            i += 1
            if i < len(argv):
                result["agent_task"] = argv[i]
        elif arg == "--sync-upstream":
            result["sync_upstream"] = True
        elif arg == "--check-updates":
            result["check_updates"] = True
        elif arg == "--verify-lock":
            result["verify_lock"] = True
        elif arg == "--init-upstream":
            result["init_upstream"] = True
        elif arg == "--validate-schema":
            result["validate_schema"] = True
        i += 1
    return result


if __name__ == "__main__":
    args = _parse_cli_args(sys.argv)
    if args["no_color"]:
        cli_ui.set_color_enabled(False)

    if args["stats"]:
        try:
            from analytics import print_dashboard
            print_dashboard()
        except ImportError:
            print("\n  ❌ analytics.py not found. Please check installation.")
            sys.exit(1)
        sys.exit(0)

    if args["switch_runtime"]:
        if not args["project"]:
            cli_ui.error("--switch-runtime requires --project <path>")
            sys.exit(2)
        ok = switch_runtime(args["project"], args["switch_runtime"])
        sys.exit(0 if ok else 1)

    if args["list_agents"]:
        if not args["project"]:
            cli_ui.error("--list-agents requires --project <path>")
            sys.exit(2)
        from core.agent_manager_bridge import create_bridge
        bridge = create_bridge(args["project"])
        info = bridge.list_specialists()
        print(f"\nProject: {bridge.spec.name} ({bridge.spec.id})")
        print(f"Type: {bridge.spec.project_type}")
        print(f"Team Pack: {bridge.spec.team_pack}")
        print(f"\nCore Team ({len(info['core_team'])}):")
        for a in info['core_team']:
            print(f"  - {a['id']} ({a['division']}) [{a['activation']}]: {a['description']}")
        print(f"\nSpecialists ({len(info['specialists'])}):")
        for a in info['specialists']:
            print(f"  - {a['id']} ({a['division']}) [{a['activation']}]: {a['description']}")
        print(f"\nAvailable Packs: {', '.join(info['available_packs'])}")
        sys.exit(0)

    if args["deploy_agents"]:
        if not args["project"]:
            cli_ui.error("--deploy-agents requires --project <path>")
            sys.exit(2)
        from core.agent_manager_bridge import create_bridge
        bridge = create_bridge(args["project"])
        if not bridge.check_agent_manager_available():
            cli_ui.error("Agent Manager (origin CLI) not available. Install from https://origin.cursor.com")
            sys.exit(1)
        task = args["agent_task"] or "Execute team pack mission"
        deployment = bridge.deploy_team_pack(task)
        print(f"\nDeployed team pack '{deployment.team_pack}' for project '{deployment.project_id}'")
        print(f"Core agents: {len(deployment.core_agents)}")
        print(f"Specialist agents: {len(deployment.specialist_agents)}")
        if deployment.errors:
            print(f"Errors: {deployment.errors}")
        sys.exit(0)

    if args["sync_upstream"]:
        if not args["project"]:
            cli_ui.error("--sync-upstream requires --project <path>")
            sys.exit(2)
        from core.resource_lock import cmd_sync
        sys.exit(cmd_sync(args["project"]))

    if args["check_updates"]:
        if not args["project"]:
            cli_ui.error("--check-updates requires --project <path>")
            sys.exit(2)
        from core.resource_lock import cmd_check_updates
        sys.exit(cmd_check_updates(args["project"]))

    if args["verify_lock"]:
        if not args["project"]:
            cli_ui.error("--verify-lock requires --project <path>")
            sys.exit(2)
        from core.resource_lock import cmd_verify_lock
        sys.exit(cmd_verify_lock(args["project"]))

    if args["init_upstream"]:
        if not args["project"]:
            cli_ui.error("--init-upstream requires --project <path>")
            sys.exit(2)
        from core.resource_lock import cmd_init_upstream
        sys.exit(cmd_init_upstream(args["project"]))

    if args["validate_schema"]:
        if not args["project"]:
            cli_ui.error("--validate-schema requires --project <path>")
            sys.exit(2)
        from core.schema_validator import cmd_validate_schema
        sys.exit(cmd_validate_schema(args["project"]))

    try:
        main()
    except KeyboardInterrupt:
        print("\n\n  👋 Đã hủy.")
        sys.exit(0)
    except Exception as e:
        print(f"\n\n  ❌ Lỗi: {e}")
        sys.exit(1)
