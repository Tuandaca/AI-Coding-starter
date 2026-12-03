#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for the npm retry policy in scripts/ci_validate_scaffolds.py.

Scope: ``run_step_with_retry``, ``is_retryable_step`` and
``is_transient_failure`` only.  No npm, no network, no subprocess, no
filesystem work -- ``run_step`` is patched with canned results.

The pinned contract:

  - transient registry failures are retried with exponential backoff
  - retries are bounded; an exhausted budget still fails the bundle
  - non-transient failures and non-retryable steps are never retried
  - the final failing result is returned unchanged (fail closed)

Deterministic, offline.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
for path in (REPO_ROOT, REPO_ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import ci_validate_scaffolds as validator  # noqa: E402

NPM_INSTALL = ["npm", "install"]
NPM_BUILD = ["npm", "run", "build"]

# The exact flake seen on master run 46860625921: a registry CDN 404 for a
# tarball that does exist.
ROLLUP_TARBALL_404 = (
    "npm error code E404\n"
    "npm error 404 Not Found - GET "
    "https://registry.npmjs.org/rollup/-/rollup-4.69.3.tgz\n"
)
HARD_FAILURE = "npm error code EJSONPARSE\nnpm error Invalid package.json\n"


class RetryPolicyTestCase(unittest.TestCase):
    """Shared harness: run the helper against canned step results."""

    def run_helper(self, results, argv=NPM_INSTALL):
        """Return ``(result, delays, calls)`` for a canned sequence of results."""
        queue = list(results)
        calls = []
        delays = []

        def fake_run(_root, _cwd_rel, argv_used):
            calls.append(list(argv_used))
            if not queue:
                self.fail("helper ran more steps than the test provided")
            return queue.pop(0)

        with mock.patch.object(validator, "run_step", fake_run):
            result = validator.run_step_with_retry(
                Path("."), ".", argv, sleep=delays.append
            )
        return result, delays, calls


class TestTransientRetry(RetryPolicyTestCase):
    def test_transient_failures_retry_until_success(self):
        result, delays, calls = self.run_helper(
            [
                (1, "", ROLLUP_TARBALL_404),
                (1, "", ROLLUP_TARBALL_404),
                (0, "built ok", ""),
            ]
        )
        self.assertEqual(result[0], 0)
        self.assertEqual(result[1], "built ok")
        self.assertEqual(len(calls), 3)
        self.assertEqual(delays, [2.0, 4.0])

    def test_backoff_grows_exponentially(self):
        _, delays, _ = self.run_helper([(1, "", ROLLUP_TARBALL_404)] * 3)
        base = validator.RETRY_BASE_DELAY_SECONDS
        self.assertEqual(delays, [base, base * 2])

    def test_network_markers_are_transient(self):
        for marker in (
            "npm error code ECONNRESET",
            "npm error code ETIMEDOUT",
            "npm error code EAI_AGAIN",
            "npm error 503 Service Unavailable",
            ROLLUP_TARBALL_404,
        ):
            self.assertTrue(
                validator.is_transient_failure(marker), f"not transient: {marker}"
            )

    def test_non_transient_output_is_not_transient(self):
        for output in (HARD_FAILURE, "FAILED tests/test_app.py", ""):
            self.assertFalse(
                validator.is_transient_failure(output), f"wrongly transient: {output}"
            )


class TestFailClosed(RetryPolicyTestCase):
    def test_exhausted_retry_budget_fails(self):
        result, delays, calls = self.run_helper([(1, "", ROLLUP_TARBALL_404)] * 3)
        self.assertEqual(result[0], 1)
        self.assertEqual(len(calls), validator.RETRY_ATTEMPTS)
        self.assertEqual(len(delays), validator.RETRY_ATTEMPTS - 1)

    def test_exhausted_budget_returns_last_failing_result_unchanged(self):
        last = (1, "partial output", ROLLUP_TARBALL_404)
        result, _, calls = self.run_helper([(1, "", ROLLUP_TARBALL_404), last, last])
        self.assertEqual(len(calls), validator.RETRY_ATTEMPTS)
        self.assertEqual(result, last)

    def test_non_transient_failure_never_retries(self):
        result, delays, calls = self.run_helper([(1, "", HARD_FAILURE)])
        self.assertEqual(result[0], 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(delays, [])

    def test_non_retryable_step_never_retries(self):
        result, delays, calls = self.run_helper(
            [(1, "", ROLLUP_TARBALL_404)], argv=NPM_BUILD
        )
        self.assertEqual(result[0], 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(delays, [])


class TestRetryableSteps(RetryPolicyTestCase):
    def test_only_npm_install_is_retryable(self):
        self.assertTrue(validator.is_retryable_step(NPM_INSTALL))
        for argv in (
            NPM_BUILD,
            ["npm", "run", "typecheck"],
            ["python", "-m", "pip", "install"],
            ["dotnet", "restore"],
            ["npm"],
            [],
        ):
            self.assertFalse(validator.is_retryable_step(argv), argv)

    def test_npm_install_with_flags_is_still_retryable(self):
        self.assertTrue(
            validator.is_retryable_step(["npm", "install", "--no-audit", "--no-fund"])
        )

    def test_success_on_first_attempt_does_not_sleep(self):
        results, delays, calls = self.run_helper([(0, "installed", "")])
        self.assertEqual(results[0], 0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(delays, [])


if __name__ == "__main__":
    unittest.main()
