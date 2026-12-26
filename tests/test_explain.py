import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ghost_env.report import build
from wheel_fixture import fixture

CLI = Path(__file__).resolve().parents[1] / "ghost"


class ExplainTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        fixture(self.root)

    def write(self, name, text):
        p = self.root / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_text(text)

    def cli(self, *args, code=0, text=False):
        command = [CLI, *args] if text else [CLI, *args, "--json"]
        p = subprocess.run(command, cwd=self.root, env={"API_KEY": "PRIVATE_VALUE"},
                           capture_output=True, text=True, timeout=8)
        self.assertEqual(p.returncode, code, p)
        self.assertNotIn(str(self.root), p.stdout + p.stderr)
        self.assertNotIn("PRIVATE_VALUE", p.stdout + p.stderr)
        if text:
            return p.stdout
        self.assertFalse(p.stderr)
        data = json.loads(p.stdout)
        self.assertEqual(data["exit_code"], code)
        return data

    def rows(self, *args, code=0):
        report = self.cli("explain", *args, code=code)
        items = report["requirements"]
        self.assertEqual([r["id"] for r in items], sorted({r["id"] for r in items}))
        self.assertTrue(all(r["reasons"] for r in items))
        return {r["id"]: r for r in items}

    def test_compatible(self):
        manifest = self.cli("capture")["manifest"]
        plan = self.cli("restore", "--dry-run")
        rows = self.rows()
        demo = rows["package:demo"]
        self.assertEqual(demo["evidence"], manifest["dependencies"][0]["evidence"])
        self.assertEqual([demo["pin"][k] for k in ("version", "sha256")], plan["pins"]["demo"])
        self.assertEqual(demo["impact"]["python_restore"], "pinned")
        self.assertEqual(self.cli("explain"), self.cli("explain"))
        self.assertFalse((self.root / ".ghost").exists())

    def test_mixed_evidence(self):
        self.write("app.py", "import psycopg\nopen('RAN','w').close()")
        self.write("settings.py", """DATABASES = {'default': {
'ENGINE':'django.db.backends.postgresql','PASSWORD':'PRIVATE_VALUE'}}
""")
        row = self.rows()["service:PostgreSQL"]
        levels = {e["source"]:e["confidence"] for e in row["evidence"]}
        self.assertEqual(levels, {"app.py:1":"inferred", "settings.py:2":"declared"})
        self.assertIn("service_not_verified", row["uncertainties"])
        self.assertEqual(row["impact"]["python_restore"], "outside_scope")
        self.assertFalse((self.root / "RAN").exists())

    def test_node_conflicts_are_scoped(self):
        before = self.cli("restore", "--dry-run")
        self.write("frontend/package.json", '{"packageManager":"pnpm@9.1.0","engines":{"node":"22"}}')
        self.write("frontend/package-lock.json", "{}")
        self.write("frontend/.nvmrc", "20")
        self.write("backend/.nvmrc", "22")
        rows = self.rows(code=4)
        self.assertEqual(rows["runtime:frontend:node"]["conflicts"], ["node_version_conflict"])
        self.assertEqual(rows["manager:frontend:node"]["conflicts"], ["manager_conflict"])
        self.assertEqual(rows["runtime:backend:node"]["conflicts"], [])
        self.assertEqual(self.cli("explain", code=4)["targets"]["python_restore"]["blockers"], [])
        self.assertEqual(before, self.cli("restore","--dry-run"))

    def test_scope_and_redaction(self):
        self.write("app.py", """a=os.getenv('API_KEY', 'PRIVATE_VALUE')
b=os.environ['API_KEY']
""")
        self.write("package.json", '{"scripts":{"dev":"echo PRIVATE_VALUE"}}')
        rows = self.rows("--inspect-env")
        env = rows["environment:API_KEY"]
        self.assertEqual(env["observation"]["value"], "present")
        self.assertEqual({e["detail"] for e in env["evidence"]}, {"optional", "required"})
        self.assertEqual(rows["command:npm run dev"]["status"], "not_executed")
        self.assertIn("API_KEY", self.cli("explain", "--inspect-env", text=True))

    def test_inventory_is_not_an_installer(self):
        self.write(".python-version", "3.12")
        self.write(".venv/pyvenv.cfg", "version = 3.11.2\ninclude-system-site-packages = false")
        self.write(".venv/lib/python3.11/site-packages/extra.dist-info/METADATA", "Name: extra\nVersion: 2")
        rows = self.rows("--inspect-venv", code=4)
        self.assertEqual(rows["runtime:python"]["status"], "mismatch")
        self.assertEqual(rows["runtime:python"]["impact"]["python_restore"], "constraint")
        self.assertEqual(rows["package:demo"]["status"], "missing")
        self.assertEqual(rows["package:extra"]["impact"]["container"], "excluded")
        self.assertEqual(list(self.cli("restore","--dry-run")["pins"]), ["demo"])

    def test_ambiguous_inputs(self):
        self.write("requirements.txt", "demo @ https://PRIVATE_VALUE@example.invalid/wheel")
        report = self.cli("explain", code=4)
        self.assertIn("unsupported:requirements.txt:1", report["issues"])
        self.assertNotIn("package:demo", str(report["requirements"]))

    def test_conflicting_pin(self):
        self.write("requirements-dev.txt", "Demo==1.0 --hash=sha256:" + "0" * 64)
        item = self.rows(code=4)["package:demo"]
        self.assertIn("hash_conflict", item["conflicts"])
        self.assertEqual(item["impact"]["python_restore"], "blocked")
        self.assertIn("SHA-256", self.cli("explain", text=True, code=4))
        self.cli("restore", "--dry-run", code=4)

    def test_ports_and_inference(self):
        self.write("server.py", """import demo, unknownpkg
app.run(port=8000)
options={'PORT': '8000'}
""")
        rows = self.rows()
        self.assertIn("port:8000:listen", rows)
        self.assertIn("port:8000:connect", rows)
        self.assertEqual(rows["import:demo"]["related"], ["package:demo"])
        self.assertEqual(rows["import:unknownpkg"]["impact"]["python_restore"], "outside_scope")
        self.assertNotIn("package:unknownpkg", rows)

    def test_no_execution(self):
        self.write("package.json", '{"scripts":{"start":"touch RAN"}}')
        with patch("socket.socket", side_effect=AssertionError), patch(
                "subprocess.Popen", side_effect=AssertionError), patch("os.system", side_effect=AssertionError):
            build(str(self.root), "explain", False)
        self.assertFalse((self.root / "RAN").exists())

    def test_focus_keeps_global_blocker(self):
        self.write("requirements-dev.txt", "other>=1")
        data = self.cli("explain","--only","package:demo",code=4)
        self.assertEqual(len(data["requirements"]), 1)
        self.assertEqual(data["summary"]["total"], 3)
        self.assertIn("package:other", data["targets"]["python_restore"]["blockers"])
        self.cli("explain","--only","PRIVATE_VALUE",code=2)
        self.cli("restore","--only","package:demo",code=2)
