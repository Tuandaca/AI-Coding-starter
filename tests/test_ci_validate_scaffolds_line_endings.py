#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for the line-ending/BOM guard on generated scaffold output.

Scope: ``scan_generated_scaffold`` and the wiring in ``validate_bundle``
that fails a bundle before any build step runs when a generated file
carries a UTF-8 BOM, lone CR line endings, or mixed CRLF/LF line
endings -- and when the file cannot be read or is not UTF-8 text at all.
Only known text files are read: assets with an unrecognised suffix are
never opened, and vendor/build directories (``node_modules``, ``obj``,
``bin``) are pruned.  No npm, no network, no subprocess, no real
scaffolding -- ``scaffold_stack`` is patched to drop canned files into the
temp root.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
for path in (REPO_ROOT, REPO_ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import ci_validate_scaffolds as validator  # noqa: E402


class ScanGeneratedScaffoldTests(unittest.TestCase):
    def test_clean_tree_returns_no_defects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.py").write_bytes(b"x = 1\ny = 2\n")
            (root / "App.cs").write_bytes(b"using System;\r\nclass A {}\r\n")
            self.assertEqual(validator.scan_generated_scaffold(root), [])

    def test_bom_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.py").write_bytes(b"\xef\xbb\xbfx = 1\n")
            defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 1)
            self.assertIn("main.py", defects[0])
            self.assertIn("UTF-8 BOM at start of file", defects[0])

    def test_mixed_crlf_lf_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Program.cs").write_bytes(b"using System;\r\nclass A {}\n")
            defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 1)
            self.assertIn("Program.cs", defects[0])
            self.assertIn("mixed line endings", defects[0])

    def test_lone_cr_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "x.txt").write_bytes(b"a\rb\rc\n")
            defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 1)
            self.assertIn("lone CR", defects[0])

    def test_binary_assets_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x80\x81")
            self.assertEqual(validator.scan_generated_scaffold(root), [])

    def test_non_utf8_text_file_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # cp1252 'e-acute': valid in no strict UTF-8 reader.
            (root / "Program.cs").write_bytes(
                b"using System;\r\n// caf" + bytes([0xE9]) + b"\r\n"
            )
            defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 1)
            self.assertIn("Program.cs", defects[0])
            self.assertIn("not valid UTF-8", defects[0])

    def test_utf16_encoded_file_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.py").write_bytes("x = 1\n".encode("utf-16"))
            defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 1)
            self.assertIn("main.py", defects[0])
            self.assertIn("UTF-16/UTF-32", defects[0])

    def test_unreadable_file_is_reported_not_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "locked.py").write_bytes(b"x = 1\n")
            real_read_bytes = Path.read_bytes

            def fake_read_bytes(self, *args, **kwargs):
                if self.name == "locked.py":
                    raise OSError("permission denied")
                return real_read_bytes(self, *args, **kwargs)

            with mock.patch.object(Path, "read_bytes", fake_read_bytes):
                defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 1)
            self.assertIn("locked.py", defects[0])
            self.assertIn("could not read file", defects[0])

    def test_extensionless_unknown_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "asset-blob").write_bytes(bytes([0, 1, 2, 255, 0]))
            self.assertEqual(validator.scan_generated_scaffold(root), [])

    def test_binary_assets_are_never_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x80\x81")
            real_read_bytes = Path.read_bytes
            read_names = []

            def tracking_read_bytes(self, *args, **kwargs):
                read_names.append(self.name)
                return real_read_bytes(self, *args, **kwargs)

            with mock.patch.object(Path, "read_bytes", tracking_read_bytes):
                defects = validator.scan_generated_scaffold(root)
            self.assertEqual(defects, [])
            self.assertNotIn("logo.png", read_names)

    def test_vendor_and_build_directories_are_pruned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for vendor in ("node_modules/pkg", "obj/Debug", "bin/Release"):
                target = root / vendor
                target.mkdir(parents=True)
                (target / "generated.py").write_bytes(b"x = 1\r\ny = 2\n")
            (root / "src").mkdir()
            (root / "src" / "main.py").write_bytes(b"a = 1\r\nb = 2\n")
            defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 1, defects)
            self.assertIn("src/main.py", defects[0])

    def test_text_files_without_a_suffix_are_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Dockerfile").write_bytes(b"\xef\xbb\xbfFROM alpine\n")
            (root / "Dockerfile.server").write_bytes(b"FROM a\r\nRUN b\n")
            (root / ".env.local").write_bytes(b"A=1\r\nB=2\n")
            defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 3, defects)
            self.assertTrue(any("Dockerfile" in d for d in defects), defects)
            self.assertTrue(any("Dockerfile.server" in d for d in defects), defects)
            self.assertTrue(any(".env.local" in d for d in defects), defects)

    def test_gitkeep_placeholder_is_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".gitkeep").write_bytes(b"")
            nested = root / "Migrations"
            nested.mkdir()
            (nested / ".gitkeep").write_bytes(b"\xef\xbb\xbf")
            defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 1, defects)
            self.assertIn("Migrations/.gitkeep", defects[0])

    def test_nul_bytes_in_text_file_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.py").write_bytes(b"x = 1\n\x00\n")
            defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 1, defects)
            self.assertIn("NUL bytes", defects[0])

    def test_binary_suffix_is_skipped_without_nul_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "font.woff2").write_bytes(bytes([0x80, 0x81, 0x0A]))
            self.assertEqual(validator.scan_generated_scaffold(root), [])

    def test_nested_files_are_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "src" / "api"
            nested.mkdir(parents=True)
            (nested / "routes.py").write_bytes(b"from .x import y\r\nz = 1\n")
            defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 1)
            self.assertIn("src/api/routes.py", defects[0])

    def test_multiple_defective_files_all_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_bytes(b"\xef\xbb\xbfx = 1\n")
            (root / "b.py").write_bytes(b"y = 2\r\nz = 3\n")
            defects = validator.scan_generated_scaffold(root)
            self.assertEqual(len(defects), 2)


class ValidateBundleLineEndingGateTests(unittest.TestCase):
    """validate_bundle must fail closed before running any build step."""

    def setUp(self):
        self._orig_registry = dict(validator.VALIDATION_REGISTRY)
        # Empty step list: no subprocess, no toolchain required.
        validator.VALIDATION_REGISTRY["react-static"] = []

    def tearDown(self):
        validator.VALIDATION_REGISTRY.clear()
        validator.VALIDATION_REGISTRY.update(self._orig_registry)

    def _patch_scaffold(self, writer):
        def fake_scaffold(root, bundle_id, project_name):
            writer(root)

        return mock.patch.object(validator, "scaffold_stack", side_effect=fake_scaffold)

    def test_defective_generated_file_fails_bundle(self):
        def writer(root):
            (root / "main.py").write_bytes(b"\xef\xbb\xbfx = 1\n")

        with self._patch_scaffold(writer):
            ok, message = validator.validate_bundle("react-static")
        self.assertFalse(ok)
        self.assertIn("line-ending/BOM/encoding defects", message)
        self.assertIn("main.py", message)
        self.assertIn("UTF-8 BOM", message)

    def test_clean_generated_tree_runs_validation_steps(self):
        def writer(root):
            (root / "main.py").write_bytes(b"x = 1\n")

        with self._patch_scaffold(writer):
            ok, message = validator.validate_bundle("react-static")
        self.assertTrue(ok, message)
        self.assertIn("PASS", message)

    def test_non_full_bundle_still_fails_closed(self):
        ok, message = validator.validate_bundle("tauri-react-sqlite")
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
