import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from wheel_fixture import fixture

CLI = Path(__file__).resolve().parents[1] / "ghost"


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def cli(self, *args, code=0):
        proc = subprocess.run([CLI, *args, "--json"], capture_output=True, cwd=self.root)
        self.assertEqual(proc.returncode, code, proc)
        return json.loads(proc.stdout)

    def install(self, version):
        fixture(self.root, version)
        token = self.cli("restore", "--dry-run")["plan_id"]
        return self.cli("restore", "--approve", token)["current"]

    def test_older_snapshot_and_stale_approval(self):
        first = self.install("1.0")
        snap = self.cli("snapshot")["snapshot_id"]
        second = self.install("2.0")
        self.assertEqual(self.cli("snapshot", "--to", snap)["differences"],
                         [{"package":"demo", "before":"1.0", "after":"2.0", "change":"changed"}])
        args = ["rollback", "--to", snap]
        old = self.cli(*args, "--dry-run")["plan_id"]
        third = self.install("3.0")
        self.cli(*args, "--approve", old, code=8)
        self.assertEqual(len(self.cli("history")["entries"]), 3)
        proposal = self.cli(*args, "--dry-run")
        self.assertEqual(proposal["removed_selections"], 2)
        self.assertEqual(self.cli(*args, "--approve", proposal["plan_id"])["current"], first)
        self.assertTrue(all((self.root / path).exists() for path in [first, second, third]))
        self.assertEqual(len(self.cli("history")["entries"]), 1)
        self.cli(*args, "--dry-run", code=4)

    def test_invalid_scope_and_changed_tree(self):
        self.assertEqual(self.cli("history", "--npm")["entries"], [])
        self.cli("history", "--approve", "x", code=2)
        self.cli("status", "--to", "x", code=2)
        self.cli("snapshot", code=4)
        first = self.install("1.0")
        snap = self.cli("snapshot")["snapshot_id"]
        self.install("2.0")
        (self.root / first).with_name("extra").touch()
        self.cli("rollback", "--to", snap, "--dry-run", code=8)
        self.cli("rollback", "--to", snap, "--npm", "--dry-run", code=4)
