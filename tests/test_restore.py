import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ghost_env import installer, restore
from ghost_env.policy import Blocked
from wheel_fixture import fixture

CLI = Path(__file__).resolve().parents[1] / "ghost"


class RestoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / ".ghost"
        self.wheel = fixture(self.root)
        self.venv = self.root / ".venv"
        self.venv.mkdir()
        (self.venv / "keep").write_text("user")
        (self.root / ".env").write_text("PRIVATE_TOKEN=do_not_report")

    def tearDown(self):
        self.assertEqual((self.venv / "keep").read_text(), "user")

    def cli(self, *args, code=0):
        result = subprocess.run([CLI, *args, "--json"], cwd=self.root, text=True,
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode, code, result)
        self.assertFalse(result.stderr)
        self.assertNotIn("do_not_report", result.stdout)
        self.assertNotIn(str(self.root), result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(data["exit_code"], code)
        return data

    def run_action(self, command="restore"):
        preview = self.cli(command, "--dry-run")
        return self.cli(command, "--approve", preview["plan_id"])

    def test_no_consent(self):
        before = self.cli("restore", "--dry-run")
        self.assertEqual(before["plan_id"], self.cli("restore", code=5)["plan_id"])
        self.cli("restore", "--dry-run", "--approve", "x", code=2)
        self.cli("restore", "--approve", "x", code=8)
        self.assertFalse(self.store.exists())

    def test_recheck(self):
        token = self.cli("restore", "--dry-run")["plan_id"]
        fixture(self.root, "2.0")
        self.cli("restore", "--approve", token, code=8)
        self.assertFalse(self.store.exists())

    def test_two_versions_and_switch(self):
        a = self.run_action()["current"]
        self.assertTrue((self.root / a).exists())
        self.assertEqual(self.cli("status")["current"], a)
        state = self.store / "state.json"
        stamp = state.stat().st_mtime_ns
        self.wheel.unlink()
        self.assertEqual(self.cli("restore")["action"], "noop")
        self.assertEqual(stamp, state.stat().st_mtime_ns)
        fixture(self.root, "2.0")
        b = self.run_action()["current"]
        self.assertNotEqual(a, b)
        self.assertEqual(self.cli("rollback", code=5)["target"], a)
        self.assertEqual(self.run_action("rollback")["current"], a)
        for path, version in [(a, "1.0"), (b, "2.0")]:
            answer = subprocess.check_output(
                [self.root / path, "-IB", "-c", "import demo;print(demo.VERSION)"],
                cwd=self.root, text=True, timeout=10)
            self.assertEqual(answer.strip(), version)
        self.assertIsNone(self.run_action("rollback")["current"])
        self.assertTrue((self.root / a).exists())
        self.cli("rollback", "--dry-run", code=4)

    def test_missing_dependency(self):
        old = self.run_action()["current"]
        fixture(self.root, "2.0", dependency="Requires-Dist: absent-demo==1\n")
        token = self.cli("restore", "--dry-run")["plan_id"]
        failure = self.cli("restore", "--approve", token, code=6)
        self.assertEqual(failure["error"], "dependencies_failed")
        self.assertEqual(self.cli("status")["current"], old)
        self.assertEqual(self.cli("status")["last"], "failed")

    def test_missing_wheel(self):
        self.wheel.unlink()
        self.cli("restore", "--dry-run", code=4)
        self.assertFalse(self.store.exists())

    def test_user_changes(self):
        a = self.run_action()["current"]
        extra = (self.root / a).parent / "user"
        extra.write_text("preserve")
        self.cli("restore", code=8)
        self.assertIsNone(self.run_action("rollback")["current"])
        self.assertEqual(extra.read_text(), "preserve")

    def test_old_modified(self):
        a = self.run_action()["current"]
        fixture(self.root, "2.0")
        b = self.run_action()["current"]
        (self.root / a).write_bytes(b"changed")
        self.cli("rollback", "--dry-run", code=8)
        self.assertEqual(self.cli("status")["current"], b)

    def test_untrusted_state(self):
        self.store.symlink_to(self.venv)
        self.cli("restore", "--dry-run", code=7)
        self.assertFalse((self.venv / "state.json").exists())

    def test_disk(self):
        with patch("os.fstatvfs", return_value=SimpleNamespace(f_bavail=0, f_frsize=4096)):
            with self.assertRaisesRegex(Blocked, "insufficient_space"):
                restore.execute(str(self.root), "restore", True, None)
        self.assertFalse(self.store.exists())

    def test_timeout(self):
        with self.assertRaisesRegex(Blocked, "timeout"):
            installer.run([sys.executable, "-IBS", "-c", "import time; time.sleep(20)"],
                          self.root, "failed", timeout=0.1)

    def interrupted(self, sig):
        old = self.run_action()["current"]
        fixture(self.root, "2.0")
        token = self.cli("restore", "--dry-run")["plan_id"]
        # Pause after the durable running record, before spawning the package manager.
        child = """
import signal, sys
from ghost_env import installer, restore
def pause(*args):
    print("running", flush=True)
    signal.alarm(15)
    signal.pause()
installer.install = pause
try:
    restore.execute(sys.argv[1], 'restore', False, sys.argv[2])
except KeyboardInterrupt:
    sys.exit(7)
"""
        env = dict(PYTHONPATH=str(CLI.parent / "src"))
        with subprocess.Popen([sys.executable, "-BS", "-c", child, str(self.root), token],
                              stdout=subprocess.PIPE, text=True, env=env) as proc:
            try:
                self.assertEqual(proc.stdout.readline().strip(), "running")
                self.assertEqual(self.cli("restore", "--approve", token, code=7)["error"],
                                 "project_busy")
                proc.send_signal(sig)
                self.assertNotEqual(proc.wait(timeout=5), 0)
            finally:
                if proc.poll() is None:
                    proc.kill()
        if sig == signal.SIGKILL:
            self.assertEqual(self.cli("status", code=7)["current"], old)
            self.cli("restore", "--dry-run", code=7)
            self.assertEqual(self.run_action("recover")["current"], old)
        self.assertEqual(self.cli("status")["current"], old)

    def test_sigkill_and_recovery(self):
        self.interrupted(signal.SIGKILL)

    def test_sigint(self):
        self.interrupted(signal.SIGINT)

    def test_changed_during_install(self):
        old = self.run_action()["current"]
        fixture(self.root, "2.0")
        token = self.cli("restore", "--dry-run")["plan_id"]
        install = installer.install

        def change(*args):
            tree = install(*args)
            fixture(self.root, "3.0")
            return tree

        with patch.object(installer, "install", change):
            with self.assertRaisesRegex(Blocked, "inputs_or_state_changed"):
                restore.execute(str(self.root), "restore", False, token)
        self.assertEqual(self.cli("status")["current"], old)

    def test_terminal_approval(self):
        import pty
        for answer, expected in [(b"n\n", 5), (b"\n", 5), (b"other\n", 5), (b"y\n", 0)]:
            master, slave = pty.openpty()
            try:
                with subprocess.Popen([CLI, "restore"], cwd=self.root, stdin=slave, stdout=slave,
                                      stderr=subprocess.PIPE) as proc:
                    os.write(master, answer)
                    self.assertEqual(proc.wait(timeout=10), expected)
                    self.assertFalse(proc.stderr.read())
            finally:
                os.close(slave)
                os.close(master)
            self.assertEqual(self.store.exists(), expected == 0)

    def test_commit_failure(self):
        old = self.run_action()["current"]
        fixture(self.root, "2.0")
        token = self.cli("restore", "--dry-run")["plan_id"]
        original = os.replace

        def disk_full(src, dest, **kwargs):
            if dest == "receipt.json":
                raise OSError(28, "No space")
            return original(src, dest, **kwargs)

        with patch("os.replace", disk_full), self.assertRaises(OSError):
            restore.execute(str(self.root), "restore", False, token)
        self.assertEqual(self.cli("status")["current"], old)
