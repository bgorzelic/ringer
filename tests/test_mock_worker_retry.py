"""The mock worker must behave the same on a retry as on a first attempt."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "engines" / "mock_worker.py"

SPEC = "You are the deterministic mock worker.\nMOCK_FILE: out.txt\nhello\nMOCK_END"
# What ringer.py sends on attempt 2: the spec, then the previous attempt's log tail,
# which quotes the earlier command with shell quoting around MOCK_END.
RETRY = (
    SPEC
    + "\n\nPrevious attempt failed: [ringer.py] command: python3 mock_worker.py "
    + "'\"'\"'You are the deterministic mock worker.\nMOCK_FILE: out.txt\nhello\nMOCK_END'\"'\"' < /dev/null\n"
    + "FAIL: simulated flake. Fix it."
)


def run(spec: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(WORKER), spec], cwd=cwd, capture_output=True, text=True)


class MockWorkerRetryTests(unittest.TestCase):
    def test_retry_spec_writes_the_task_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run(RETRY, Path(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((Path(tmp) / "out.txt").read_text(), "hello\n")
            self.assertIn("wrote 1 file(s): out.txt", result.stdout)

    def test_first_attempt_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            result = run(SPEC, Path(tmp))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((Path(tmp) / "out.txt").read_text(), "hello\n")

    def test_fail_directive_still_fails_on_retry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            spec = SPEC + "\nMOCK_FAIL"
            retry = spec + "\n\nPrevious attempt failed: mock-worker: simulated failure. Fix it."
            self.assertEqual(run(retry, Path(tmp)).returncode, 1)

    def test_log_text_after_marker_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            retry = SPEC + "\n\nPrevious attempt failed: MOCK_FAIL appeared in a log. Fix it."
            self.assertEqual(run(retry, Path(tmp)).returncode, 0)


if __name__ == "__main__":
    unittest.main()
