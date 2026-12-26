import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from ghost_env import restore
from wheel_fixture import fixture

CLI = Path(__file__).resolve().parents[1] / "ghost"
SMOKE = '[[health_checks]]\nid="start"\ntype="python_smoke"\nmodule="app"\n'
IMPORT = '[[health_checks]]\nid="package"\ntype="python_import"\nmodule="demo"\n'


class VerifyFixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        fixture(self.root)
        plan = restore.execute(tmp.name, "restore", True, None)
        restore.execute(tmp.name, "restore", False, plan["plan_id"])
        self.journal = self.root / ".ghost/state.json"
        self.before = self.journal.read_bytes()
        self.app = self.root / "app.py"
        self.app.write_text("def check(): return True\n")
        self.config = self.root / "ghost.verify.toml"
        self.configure(SMOKE)

    def tearDown(self):
        self.assertEqual(self.before, self.journal.read_bytes())
        restore.execute(str(self.root), "status", False, None)

    def configure(self, checks):
        self.config.write_text('schema_version=1\nfiles=["app.py"]\n' + checks)

    def cli(self, *args, code=0):
        result = subprocess.run([CLI, "verify", "--json", *args], cwd=self.root,
                                text=True, capture_output=True, timeout=12)
        self.assertEqual(result.returncode, code, result)
        self.assertFalse(result.stderr)
        self.assertNotIn("do_not_report", result.stdout)
        self.assertNotIn(str(self.root), result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(data["exit_code"], code)
        if code:
            self.assertFalse(data.get("ready"))
        return data

    def approved(self, code=0):
        return self.cli("--approve", self.cli("--dry-run")["plan_id"], code=code)
