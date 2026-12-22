"""Per-task check_timeout_s: parsed strictly, and actually used by the verifier.

The second half is the point. A setting can parse cleanly and still never reach
the code that enforces it; the only proof it takes effect is a check that must
time out at a short per-task limit and would have completed under the old
hard-coded 60s.
"""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ringer  # noqa: E402
from ringer import CHECK_TIMEOUT_S, TaskSpec, Verifier  # noqa: E402


def task(**extra):
    obj = {"key": "t", "spec": "do the thing", "check": "true"}
    obj.update(extra)
    return TaskSpec.from_obj(obj)


class CheckTimeoutParsingTests(unittest.TestCase):
    def test_default_is_the_module_constant(self):
        self.assertEqual(CHECK_TIMEOUT_S, task().check_timeout_s)

    def test_explicit_value_is_kept(self):
        self.assertEqual(300, task(check_timeout_s=300).check_timeout_s)

    def test_rejects_non_positive_and_non_integer_values(self):
        # bool is an int subclass in Python; a manifest `true` must not mean 1 second.
        for bad in (0, -5, "90", 1.5, True, None):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                task(check_timeout_s=bad)


class CheckTimeoutEnforcementTests(unittest.TestCase):
    def run_check(self, command, timeout_s):
        with tempfile.TemporaryDirectory() as tmp:
            return asyncio.run(Verifier._run_check(command, Path(tmp), timeout_s))

    def test_short_per_task_limit_kills_a_slow_check(self):
        # Completes in 3s, so under the old fixed 60s it would pass. A per-task
        # limit of 1s must kill it -- this is the case that proves the field is wired.
        _, timed_out, output = self.run_check("sleep 3", 1)
        self.assertTrue(timed_out)
        self.assertIn("check timed out after 1s", output)

    def test_generous_per_task_limit_lets_a_check_finish(self):
        returncode, timed_out, _ = self.run_check("sleep 1; exit 0", 5)
        self.assertFalse(timed_out)
        self.assertEqual(0, returncode)

    def test_omitted_limit_falls_back_to_the_default(self):
        returncode, timed_out, _ = self.run_check("exit 0", None)
        self.assertFalse(timed_out)
        self.assertEqual(0, returncode)


if __name__ == "__main__":
    unittest.main()
