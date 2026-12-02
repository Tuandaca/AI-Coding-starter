"""Canonical filesystem layout for portable resources.

This module is the single source of truth for:

  * which ``resources/`` subdirectory holds each canonical resource type,
  * which ``.ai-workspace/`` subdirectory materializes each resource type,
  * which filename each resource type is stored under.

The materializer, the resources.lock hasher and the integration matrix all
import these mappings, so a type can never be materialized from one directory
while being hashed from another (the drift that produced empty skill hashes and
missing ``.ai-workspace/skills`` directories).

Only bundled resources have a filesystem source; Agency agents are materialized
from lock + catalog metadata instead.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

# Canonical resource type -> directory under resources/.
RESOURCE_TYPE_DIR = {
    "agent": "agents",
    "skill": "skills",
    "shared-module": "shared",
    "workflow": "workflows",
    "script": "scripts",
    "rule": "rules",
    "template": "core",
}

# Canonical resource type -> directory under .ai-workspace/.
WORKSPACE_SUBDIR = {
    "agent": "agents",
    "skill": "skills",
    "shared-module": "shared",
    "workflow": "workflows",
    "script": "scripts",
    "rule": "rules",
}

# Resource types stored as a single file ``<id><suffix>``.
SINGLE_FILE_SUFFIX = {
    "agent": ".md",
    "workflow": ".md",
    "script": ".py",
    "rule": ".md",
}

# Normalized filename for skill descriptors inside the portable workspace.
SKILL_FILENAME = "SKILL.md"


def find_resource_source(
    resources_root: Path | str, resource_type: str, resource_id: str
) -> Optional[Path]:
    """Return the bundled source for a resource, or ``None`` when absent.

    Skill descriptors are stored as ``skill.md`` (lowercase) in this repository
    and ``SKILL.md`` upstream. Matching the filename case-insensitively is what
    keeps skills from being silently dropped on case-sensitive filesystems.
    """
    directory = RESOURCE_TYPE_DIR.get(resource_type)
    if not directory:
        return None
    base = Path(resources_root) / directory

    if resource_type == "shared-module":
        candidate = base / resource_id
        return candidate if candidate.is_dir() else None

    if resource_type == "skill":
        skill_dir = base / resource_id
        if not skill_dir.is_dir():
            return None
        for entry in sorted(skill_dir.iterdir()):
            if entry.is_file() and entry.name.lower() == SKILL_FILENAME.lower():
                return entry
        return None

    suffix = SINGLE_FILE_SUFFIX.get(resource_type)
    if not suffix:
        return None

    exact = base / f"{resource_id}{suffix}"
    if exact.is_file():
        return exact

    if base.is_dir():
        wanted = exact.name.lower()
        for entry in sorted(base.iterdir()):
            if entry.is_file() and entry.name.lower() == wanted:
                return entry
    return None


def workspace_relpath(resource_type: str, resource_id: str) -> Optional[Path]:
    """Return the path of a resource relative to ``.ai-workspace/``.

    Skill descriptors are normalized to ``skills/<id>/SKILL.md`` regardless of
    the source filename casing.
    """
    subdir = WORKSPACE_SUBDIR.get(resource_type)
    if not subdir:
        return None
    if resource_type == "shared-module":
        return Path(subdir) / resource_id
    if resource_type == "skill":
        return Path(subdir) / resource_id / SKILL_FILENAME
    suffix = SINGLE_FILE_SUFFIX.get(resource_type)
    if not suffix:
        return None
    return Path(subdir) / f"{resource_id}{suffix}"
