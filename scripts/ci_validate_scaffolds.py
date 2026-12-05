#!/usr/bin/env python3
"""Canonical scaffold validator.

Single source of truth for validating every canonical FULL scaffold bundle.

Which bundles are FULL is derived from ``core.stack_scaffold.SCAFFOLD_SUPPORT``
(never a hand-maintained list).  How each bundle is validated is defined in
``VALIDATION_REGISTRY`` below.  A bundle missing from the registry fails
closed -- there is no implicit PASS path.

Usage:

    # validate every canonical FULL bundle
    python scripts/ci_validate_scaffolds.py

    # validate a single bundle
    python scripts/ci_validate_scaffolds.py --bundle nextjs-supabase
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from core.stack_scaffold import SCAFFOLD_SUPPORT, scaffold_stack, scaffold_support_for  # noqa: E402
from ci_consistency_check import line_ending_issues  # noqa: E402

# ---------------------------------------------------------------------------
# Canonical validation registry.
#
# Each entry maps a FULL bundle id to a list of validation steps.  A step is
# ``(cwd_rel, [argv, ...])`` where ``cwd_rel`` is relative to the generated
# scaffold root and ``argv`` is executed with subprocess (list form, no shell).
#
# All entries run sequentially; the bundle passes only if every step returns 0.
# A FULL bundle not present here fails closed.
# ---------------------------------------------------------------------------

ValidationStep = tuple[str, list[str]]

VALIDATION_REGISTRY: dict[str, list[ValidationStep]] = {
    "react-static": [
        (".", ["npm", "install"]),
        (".", ["npm", "run", "build"]),
    ],
    "nextjs-supabase": [
        (".", ["npm", "install"]),
        (".", ["npm", "run", "build"]),
    ],
    "vue-lite": [
        (".", ["npm", "install"]),
        (".", ["npm", "run", "build"]),
    ],
    "nextjs-vercel": [
        (".", ["npm", "install"]),
        (".", ["npm", "run", "build"]),
    ],
    "nestjs-postgres": [
        (".", ["npm", "install"]),
        (".", ["npm", "run", "build"]),
    ],
    "expo-supabase-mobile": [
        (".", ["npm", "install"]),
        (".", ["npm", "run", "typecheck"]),
    ],
    "fastapi-postgres": [
        (".", ["python", "-m", "pip", "install", "-r", "requirements.txt"]),
        (".", ["python", "-m", "compileall", "."]),
        (".", ["python", "-c", "from src.main import app"]),
    ],
    "ai-rag-python": [
        (".", ["python", "-m", "pip", "install", "-r", "requirements.txt"]),
        (".", ["python", "-m", "compileall", "."]),
        (".", ["python", "-c", "from src.main import app"]),
        (
            ".",
            [
                "python",
                "-c",
                "import src.api.routes.documents, src.api.routes.chat, "
                "src.services.embedding, src.services.vector_search, "
                "src.services.rag, src.models.document",
            ],
        ),
    ],
    "dotnet-postgres": [
        (".", ["dotnet", "restore", "App.csproj"]),
        (".", ["dotnet", "build", "App.csproj", "--no-restore"]),
    ],
    "nextjs-dotnet-postgres": [
        ("client", ["npm", "install"]),
        ("client", ["npm", "run", "build"]),
        ("server", ["dotnet", "restore", "App.csproj"]),
        ("server", ["dotnet", "build", "App.csproj", "--no-restore"]),
    ],
}

# ---------------------------------------------------------------------------
# Retry policy for transient registry/network failures.
#
# Only ``npm install`` is retried: registry CDN hiccups (a tarball 404, a
# dropped connection, a 5xx or a rate limit) are not evidence that the bundle
# is broken.  Retries are bounded and only triggered by an explicit transient
# marker -- every other failure, and any exhausted retry budget, still fails
# the bundle (fail closed).
# ---------------------------------------------------------------------------

RETRYABLE_COMMANDS: frozenset[tuple[str, ...]] = frozenset({("npm", "install")})
RETRY_ATTEMPTS = 3
RETRY_BASE_DELAY_SECONDS = 2.0

TRANSIENT_MARKERS: tuple[str, ...] = (
    "econnreset",
    "etimedout",
    "esockettimedout",
    "eai_again",
    "enotfound",
    "enetunreach",
    "econnrefused",
    "socket hang up",
    "network error",
    "network aborted",
    "429 too many requests",
    "502 bad gateway",
    "503 service unavailable",
    "504 gateway timeout",
    # Registry CDN can transiently serve 404 for a tarball that does exist.
    "404 not found",
)

# Project name used when generating scaffolds for validation.  ``ci-test``
# deliberately exercises the identifier-normalization layer (hyphens, dots,
# etc. must not leak into C# namespaces, npm names, etc.).
VALIDATION_PROJECT_NAME = "ci-test"


def full_bundles() -> list[str]:
    """Return every bundle declared FULL in canonical scaffold support data."""
    return sorted(b for b, level in SCAFFOLD_SUPPORT.items() if level == "full")


def run_step(scaffold_root: Path, cwd_rel: str, argv: list[str]) -> tuple[int, str, str]:
    """Run one validation step; return (returncode, stdout, stderr).

    The executable is resolved via :func:`shutil.which` so Windows shim
    scripts (``npm.cmd``) are found without invoking a shell.
    """
    executable = shutil.which(argv[0])
    cmd = [executable] + argv[1:] if executable else argv
    cwd = scaffold_root / cwd_rel
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def is_retryable_step(argv: list[str]) -> bool:
    """True when a step may be retried after a transient failure.

    Matches on the command prefix so extra flags keep the retry policy.
    """
    return tuple(argv[:2]) in RETRYABLE_COMMANDS


def is_transient_failure(output: str) -> bool:
    """True when step output looks like a temporary registry/network error."""
    lowered = output.lower()
    return any(marker in lowered for marker in TRANSIENT_MARKERS)


def run_step_with_retry(
    scaffold_root: Path,
    cwd_rel: str,
    argv: list[str],
    *,
    sleep=time.sleep,
) -> tuple[int, str, str]:
    """Run a step, retrying retryable ones with exponential backoff.

    The step passes only when a run returns 0.  A non-retryable step, a
    non-transient failure or an exhausted retry budget returns the failing
    result unchanged, so validation stays fail closed.
    """
    attempts = RETRY_ATTEMPTS if is_retryable_step(argv) else 1
    result = run_step(scaffold_root, cwd_rel, argv)

    for attempt in range(2, attempts + 1):
        code, out, err = result
        if code == 0 or not is_transient_failure(f"{out}\n{err}"):
            break
        delay = RETRY_BASE_DELAY_SECONDS * (2 ** (attempt - 2))
        print(
            f"  transient failure in {' '.join(argv)} ({cwd_rel}); "
            f"retry {attempt}/{attempts} in {delay:g}s",
            flush=True,
        )
        sleep(delay)
        result = run_step(scaffold_root, cwd_rel, argv)

    return result


# Byte-order marks that mean a generated file is not the UTF-8 text every
# interpreter and parser in this project expects.  UTF-16/32 text is mostly
# NUL bytes, so it is detected first and reported as an encoding defect rather
# than through the vaguer NUL-bytes message below.
NON_UTF8_BOMS = (
    b"\x00\x00\xfe\xff",  # UTF-32 BE
    b"\xff\xfe\x00\x00",  # UTF-32 LE
    b"\xfe\xff",  # UTF-16 BE
    b"\xff\xfe",  # UTF-16 LE
)

# Only files whose suffix marks them as text are inspected.  Everything else
# in a generated tree is an asset -- image, font, archive, compiled binary --
# where line-ending and BOM rules are meaningless, so it is never even read.
TEXT_SCAN_SUFFIXES = frozenset(
    {
        # source code
        ".astro", ".bash", ".bat", ".c", ".cmd", ".cpp", ".cs", ".cshtml",
        ".csproj", ".css", ".dart", ".fs", ".fsproj", ".go", ".gradle", ".gql",
        ".graphql", ".h", ".hpp", ".htm", ".html", ".java", ".js", ".json",
        ".json5", ".jsonc", ".jsx", ".kt", ".kts", ".less", ".lua", ".md",
        ".mako", ".mdx", ".mjs", ".php", ".plist", ".prisma", ".properties",
        ".props", ".ps1",
        ".py", ".pyi", ".razor", ".rb", ".resx", ".rs", ".sass", ".scss",
        ".sh", ".sln", ".sql", ".svelte", ".svg", ".swift", ".targets", ".toml",
        ".ts", ".tsx", ".txt", ".vb", ".vbproj", ".vue", ".xml", ".xaml",
        ".yaml", ".yml", ".zsh",
        # data / metadata
        ".cfg", ".conf", ".config", ".csv", ".gitattributes", ".gitignore",
        ".ini", ".lock", ".sum",
    }
)

# Text files scaffolds emit without a suffix (or as dotfiles), which the
# suffix rule above would otherwise miss.  ``.env*`` and ``Dockerfile*`` are
# matched by prefix.
TEXT_SCAN_NAMES = frozenset(
    {
        ".babelrc",
        ".dockerignore",
        ".editorconfig",
        ".eslintignore",
        ".eslintrc",
        ".gitattributes",
        ".gitignore",
        ".gitkeep",
        ".npmrc",
        ".nvmrc",
        ".prettierignore",
        ".prettierrc",
        ".python-version",
        ".tool-versions",
        ".yarnrc",
        "cargo.lock",
        "dockerfile",
        "go.mod",
        "go.sum",
        "license",
        "makefile",
        "procfile",
        "readme",
    }
)

# Vendored dependencies and build output.  The scan runs before any build step
# today, but pruning these keeps it correct -- and fast -- if it ever runs
# after one, instead of reporting generated third-party files.
SCAN_EXCLUDED_DIRS = frozenset(
    {
        ".astro",
        ".cache",
        ".git",
        ".gradle",
        ".hg",
        ".idea",
        ".mypy_cache",
        ".next",
        ".nuxt",
        ".parcel-cache",
        ".pytest_cache",
        ".ruff_cache",
        ".svelte-kit",
        ".svn",
        ".turbo",
        ".venv",
        "__pycache__",
        "bin",
        "build",
        "coverage",
        "dist",
        "env",
        "htmlcov",
        "node_modules",
        "obj",
        "out",
        "target",
        "venv",
    }
)


def iter_scaffold_text_files(root: Path):
    """Yield the generated files whose line endings / encoding are guarded.

    Directories in :data:`SCAN_EXCLUDED_DIRS` are pruned without descending
    into them, and only names recognised as text by :data:`TEXT_SCAN_SUFFIXES`
    or :data:`TEXT_SCAN_NAMES` are yielded, so assets and vendor trees are
    never read.
    """
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if d.casefold() not in SCAN_EXCLUDED_DIRS
        )
        for name in sorted(filenames):
            lowered = name.casefold()
            is_text = (
                Path(name).suffix.casefold() in TEXT_SCAN_SUFFIXES
                or lowered in TEXT_SCAN_NAMES
                or lowered.startswith(".env")
                or lowered.startswith("dockerfile")
            )
            if is_text:
                yield Path(dirpath) / name


def scan_generated_scaffold(root: Path) -> list[str]:
    """Return encoding / line-ending / BOM defects in a generated scaffold tree.

    Every file under ``root`` is read as bytes and checked with the same
    rules as :func:`ci_consistency_check.line_ending_issues`: a leading
    UTF-8 BOM, lone CR line endings, or a mix of CRLF and LF inside one
    file.

    Only text files are inspected (see :func:`iter_scaffold_text_files`):
    vendor and build-output directories are pruned, and files whose suffix
    is not a known text suffix are never read, because CRLF/LF rules do not
    apply to assets.

    For every text file the scan fails closed.  A file that cannot be read,
    that starts with a UTF-16/UTF-32 BOM, that contains NUL bytes, or that
    does not decode as UTF-8 is reported as a defect rather than skipped, so
    a generated source file in the wrong encoding can never pass validation
    silently.

    The returned list contains one ``"<relative path>: <defects>"`` entry
    per offending file.  An empty list means the generated tree is clean.
    """
    defects: list[str] = []
    for path in iter_scaffold_text_files(root):
        rel = path.relative_to(root).as_posix()
        try:
            raw = path.read_bytes()
        except OSError as exc:
            defects.append(f"{rel}: could not read file: {exc}")
            continue
        if raw.startswith(NON_UTF8_BOMS):
            defects.append(
                f"{rel}: starts with a UTF-16/UTF-32 byte-order mark; "
                "generated files must be UTF-8"
            )
            continue
        if b"\x00" in raw:
            defects.append(f"{rel}: contains NUL bytes; expected UTF-8 text")
            continue
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            defects.append(
                f"{rel}: not valid UTF-8 text ({exc.reason} at byte {exc.start})"
            )
            continue
        issues = line_ending_issues(raw)
        if issues:
            defects.append(f"{rel}: " + "; ".join(issues))
    return defects


def validate_bundle(bundle_id: str) -> tuple[bool, str]:
    """Validate one FULL bundle.  Returns (ok, message)."""
    if scaffold_support_for(bundle_id) != "full":
        return False, f"{bundle_id} is not declared FULL"
    if bundle_id not in VALIDATION_REGISTRY:
        return False, f"{bundle_id}: no validation strategy registered (fail closed)"

    scaffold_root = Path(tempfile.mkdtemp(prefix=f"validate-{bundle_id}-"))
    try:
        scaffold_stack(scaffold_root, bundle_id, VALIDATION_PROJECT_NAME)
        line_ending_defects = scan_generated_scaffold(scaffold_root)
        if line_ending_defects:
            preview = "; ".join(line_ending_defects[:5])
            if len(line_ending_defects) > 5:
                preview += f"; ... ({len(line_ending_defects)} total)"
            return False, (
                f"{bundle_id}: generated scaffold has line-ending/BOM/encoding "
                f"defects: {preview}"
            )
        for cwd_rel, argv in VALIDATION_REGISTRY[bundle_id]:
            code, out, err = run_step_with_retry(scaffold_root, cwd_rel, argv)
            if code != 0:
                tail = (err or out or "").strip()[-800:]
                return False, f"{bundle_id}: step {' '.join(argv)} failed in {cwd_rel}\\n{tail}"
        return True, f"{bundle_id}: PASS"
    except Exception as exc:  # noqa: BLE001 - report any infrastructure failure
        return False, f"{bundle_id}: validation error: {exc}"
    finally:
        shutil.rmtree(scaffold_root, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate canonical FULL scaffolds.")
    parser.add_argument("--bundle", help="Validate a single bundle id instead of all FULL bundles.")
    args = parser.parse_args(argv)

    if args.bundle:
        bundles = [args.bundle]
    else:
        bundles = full_bundles()

    failures: list[str] = []
    for bundle_id in bundles:
        ok, message = validate_bundle(bundle_id)
        print(message)
        if not ok:
            failures.append(bundle_id)

    if failures:
        print(f"\\nFAILED bundles: {failures}", file=sys.stderr)
        return 1
    print(f"\\nAll {len(bundles)} FULL scaffold bundle(s) validated successfully")
    return 0


if __name__ == "__main__":
    sys.exit(main())
