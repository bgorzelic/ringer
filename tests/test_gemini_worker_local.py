"""Gemini adapter guarantees this machine depends on.

tests/test_gemini_worker_access.py (ported with the adapter) covers the
permission opt-in. These pin two more things:

* A worker can only ever bill the Antigravity subscription. If GEMINI_API_KEY
  or GOOGLE_API_KEY leaked into a worker, agy could fall back to metered API
  billing silently.
* Model names that exist on this account pass through unchanged. Google renames
  Gemini tiers often (the adapter's own table lists neon/carbon/argon; this
  account exposes helium/hydrogen), so the adapter must never rewrite an
  explicit name it does not recognise into one that does not exist here.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines import gemini_worker as worker  # noqa: E402


class GeminiWorkerLocalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home = Path(self.temp.name) / "home"
        env = patch.dict(os.environ, {
            "HOME": str(home),
            "GEMINI_API_KEY": "should-never-reach-a-worker",
            "GOOGLE_API_KEY": "should-never-reach-a-worker",
            "RINGER_GEMINI_BIN": "/bin/echo",
        })
        env.start()
        self.addCleanup(env.stop)

    def build(self, *extra):
        return worker.build_exec_args(["--cwd", self.temp.name, *extra, "-p", "do the thing"])

    def test_api_keys_never_reach_the_worker(self):
        _, env, _ = self.build("--model", "gemini-4-hydrogen-medium")
        self.assertNotIn("GEMINI_API_KEY", env)
        self.assertNotIn("GOOGLE_API_KEY", env)

    def test_this_accounts_model_names_pass_through_unchanged(self):
        for name in ("gemini-4-hydrogen-medium", "gemini-4-hydrogen-high",
                     "gemini-helium-medium", "gemini-helium-xhigh"):
            with self.subTest(model=name):
                cmd, _, _ = self.build("--model", name)
                self.assertEqual(name, cmd[cmd.index("--model") + 1])

    def test_default_access_is_accept_edits_not_a_bypass(self):
        cmd, _, _ = self.build("--model", "gemini-4-hydrogen-medium")
        self.assertNotIn("--dangerously-skip-permissions", cmd)
        self.assertEqual("accept-edits", cmd[cmd.index("--mode") + 1])


if __name__ == "__main__":
    unittest.main()
