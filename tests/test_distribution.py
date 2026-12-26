import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from wheel_fixture import fixture

SCRIPT = Path(__file__).resolve().parents[1] / "tools/distribute.py"


class Distribution(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "ghost-env"

    def cli(self, action, *args, code=0):
        r = subprocess.run(["/usr/bin/python3", "-IBS", SCRIPT, action, "--bin-dir", self.root, *args],
                           capture_output=True, timeout=10)
        self.assertEqual(r.returncode, code, r)
        if code == 0:
            return json.loads(r.stdout)

    def approved(self, action):
        plan = self.cli(action)
        return self.cli(action, "--approve", plan["plan_id"])

    def test_reproducibility_install_restore_remove(self):
        (self.root / "ghost").write_text("unrelated command")
        sha = self.cli("install")["sha256"]
        self.assertFalse(self.file.exists())
        self.cli("install", "--approve", "x", code=1)
        self.assertEqual(self.approved("install")["sha256"], sha)
        fixture(self.root)
        cmd = [self.file, "restore", "--json", "--offline"]
        plan = json.loads(subprocess.check_output(cmd + ["--dry-run"], cwd=self.root))
        result = json.loads(subprocess.check_output(cmd + ["--approve", plan["plan_id"]], cwd=self.root))
        self.approved("uninstall")
        self.assertTrue((self.root / result["current"]).is_file())
        self.assertFalse(self.file.exists())
        self.assertEqual((self.root / "ghost").read_text(), "unrelated command")

    def test_preserve_unknown_file(self):
        self.file.write_text("user")
        self.cli("install", code=1)
        self.cli("uninstall", code=1)
        self.assertEqual(self.file.read_text(), "user")

    def test_refuse_group_writable_destination(self):
        self.root.chmod(0o770)
        self.cli("install", code=1)
        self.assertFalse(self.file.exists())
