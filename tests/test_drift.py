import json
import subprocess
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "ghost"


class DriftTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.write(".python-version", "3.12")
        self.env = {}

    def write(self, path, text):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def cmd(self, *args, status=0, stdin=None):
        p = subprocess.run([CLI, *args, "--json"], cwd=self.root, text=True, input=stdin,
                           env=self.env, capture_output=True, timeout=5)
        self.assertEqual(p.returncode, status, p)
        self.assertFalse(p.stderr)
        self.assertNotIn("PRIVATE", p.stdout)
        return json.loads(p.stdout)

    def test_venv_drift(self):
        self.write(".venv/pyvenv.cfg", "version = 3.12.3\ninclude-system-site-packages = false")
        def dist(name, version):
            return self.write(".venv/lib/python3.12/site-packages/" + name + ".dist-info/METADATA",
                              f"Name: {name}\nVersion: {version}\n")
        dist("a", "1")
        b = dist("b", "2")
        self.write("requirements.txt", "a>=1\nb==2")
        ref = self.cmd("baseline", "--inspect-venv")
        self.write("base.json", json.dumps(ref))
        args = ["diff","--baseline","base.json","--inspect-venv"]
        self.assertFalse(self.cmd(*args)["drift"]["changes"])
        dist("a", "2")
        b.unlink()
        b.parent.rmdir()
        dist("extra", "1")
        data = self.cmd(*args, status=4)
        self.assertEqual([(i["name"],i["status"]) for i in data["drift"]["changes"]],
                         [("a","changed"),("b","removed"),("extra","added")])
        self.assertEqual(data["packages"][1]["status"], "missing")
        self.assertEqual(data["undeclared"], ["extra"])

    def test_new_service_and_port(self):
        before = self.cmd("baseline")
        self.write("app.py","import redis\napp.run(port=8001)")
        data = self.cmd("diff","--baseline","-",stdin=json.dumps(before),status=4)
        self.assertEqual([c["kind"] for c in data["drift"]["changes"]], ["import","port","service"])

    def test_env_values(self):
        self.env = {"API_KEY":"PRIVATE"}
        self.write("main.py", "import os\nx=os.environ['API_KEY']")
        ref = self.cmd("baseline","--inspect-env")
        self.write("base.json", json.dumps(ref))
        self.env = {"API_KEY":"PRIVATE_CHANGED"}
        args = ["diff","--baseline","base.json","--inspect-env"]
        self.assertFalse(self.cmd(*args)["drift"]["changed"])
        self.env = {}
        change = self.cmd(*args,status=4)["drift"]["changes"][0]
        self.assertEqual(change["after"], "required/absent")
        self.cmd("diff","--baseline","base.json",status=2)

    def test_invalid_reference(self):
        ref = self.cmd("baseline")
        ref["records"]["environment"]["A"] = "PRIVATE"
        self.write("ref.json", json.dumps(ref))
        self.cmd("diff","--baseline","ref.json",status=2)
        self.cmd("diff","--baseline","../ref.json",status=2)
        self.cmd("restore","--inspect-system",status=2)
        self.cmd("capture","--inspect-env",status=2)

    def test_partial(self):
        ref = self.cmd("baseline")
        self.write("a.py", "if (")
        data = self.cmd("diff","--baseline","-",stdin=json.dumps(ref),status=4)
        self.assertTrue(data["drift"]["partial"])

    def test_legacy_digest(self):
        before = self.cmd("capture")
        self.write("main.py", "import requests, os\nkey = os.environ['API_KEY']")
        after = self.cmd("capture")
        self.assertEqual(after["manifest"], before["manifest"])
        self.assertEqual(after["lock_preview"], before["lock_preview"])
        self.assertTrue(after["signals"]["evidence"])

    def test_ci_drift_only(self):
        self.write("requirements.txt", "a==1")
        self.write("base.json", json.dumps(self.cmd("baseline")))
        args = ["diff","--baseline","base.json"]
        self.assertFalse(self.cmd(*args, status=4)["drift"]["changed"])
        self.assertEqual(self.cmd(*args,"--drift-only")["exit_scope"],"drift_only")
        self.write("requirements.txt", "a==2")
        self.cmd(*args,"--drift-only",status=4)
        self.cmd("diff","--drift-only",status=2)

    def test_unavailable_venv(self):
        self.write(".venv/pyvenv.cfg", "version = 3.12.3\ninclude-system-site-packages = false")
        self.write(".venv/lib/python3.12/site-packages/a.dist-info/METADATA","Name: a\nVersion: 1\n")
        ref = self.cmd("baseline", "--inspect-venv")
        self.write("base.json", json.dumps(ref))
        (self.root / ".venv").rename(self.root / ".saved-venv")
        data = self.cmd("diff","--baseline","base.json","--inspect-venv",status=4)
        self.assertIn("venv_inventory_unavailable", data["unresolved"])
        self.assertTrue(data["drift"]["partial"])
        self.assertEqual([i["status"] for i in data["drift"]["changes"]], ["uncertain", "uncertain"])
