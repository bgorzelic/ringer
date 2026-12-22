#!/usr/bin/env python3
"""The pre-run taskdir reset must never delete files Ringer did not create.

The reset is what stops a re-run from passing on an earlier run's output
(tests/test_stale_taskdir.py). But it deletes files, and the workdir is
whatever the manifest says. These tests pin the guard: Ringer clears only a
directory carrying its own marker, refuses anything else, and refuses a key
that resolves to the workdir itself.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ringer import TASKDIR_MARKER  # noqa: E402


def toml_string(value: object) -> str:
    return json.dumps(str(value))


class TaskdirResetSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "home").mkdir()
        self.workdir = self.root / "work"
        self.config = self.root / "config.toml"
        self.config.write_text(
            "\n".join([
                f"state_dir = {toml_string(self.root / 'state')}",
                "[eval]", 'backend = "jsonl"', f"jsonl_path = {toml_string(self.root / 'runs.jsonl')}",
                "[artifact]", "enabled = false",
                "[engines.mock]", f"bin = {toml_string(sys.executable)}",
                "args_template = [", f"  {toml_string(ROOT / 'engines' / 'mock_worker.py')},", '  "{spec}",', "]",
                "sandbox_args = []", "full_access_args = []", "",
            ]),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_task(self, key: str) -> subprocess.CompletedProcess[str]:
        manifest = self.root / "manifest.json"
        manifest.write_text(json.dumps({
            "run_name": "reset-safety", "workdir": str(self.workdir), "max_parallel": 1, "worktrees": False,
            "tasks": [{
                "key": key, "engine": "mock", "max_attempts": 1,
                "spec": "Write the answer.\nMOCK_FILE: answer.txt\n42\nMOCK_END",
                "check": "grep -qx 42 answer.txt",
            }],
        }), encoding="utf-8")
        env = dict(os.environ, HOME=str(self.root / "home"), RINGER_HOME=str(self.root / "rh"),
                   XDG_CONFIG_HOME=str(self.root / "xdg"))
        return subprocess.run(
            [sys.executable, "ringer.py", "run", str(manifest), "--config", str(self.config),
             "--no-dashboard", "--identity", "reset-safety"],
            cwd=ROOT, env=env, text=True, capture_output=True, check=False, timeout=60,
        )

    def test_unmarked_directory_is_refused_and_its_files_survive(self) -> None:
        precious = self.workdir / "app" / "src" / "main.py"
        precious.parent.mkdir(parents=True)
        precious.write_text("print('do not delete me')\n", encoding="utf-8")

        result = self.run_task("app")

        self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertTrue(precious.is_file(), "the reset deleted a file Ringer did not create")
        self.assertEqual("print('do not delete me')\n", precious.read_text(encoding="utf-8"))
        self.assertIn("Ringer did not create", result.stdout + result.stderr)

    def test_key_that_is_the_workdir_itself_is_refused(self) -> None:
        keep = self.workdir / "keep.txt"
        self.workdir.mkdir(parents=True)
        keep.write_text("keep\n", encoding="utf-8")

        result = self.run_task(".")

        self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertTrue(keep.is_file(), "a key of '.' cleared the whole workdir")

    def test_ringer_marks_the_taskdir_it_creates(self) -> None:
        result = self.run_task("fresh")
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertTrue((self.workdir / "fresh" / TASKDIR_MARKER).is_file())

    def test_empty_preexisting_directory_is_used(self) -> None:
        (self.workdir / "empty").mkdir(parents=True)
        result = self.run_task("empty")
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
