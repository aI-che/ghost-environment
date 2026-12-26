import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ghost_env.report import build

CLI = Path(__file__).resolve().parents[1] / "ghost"


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.req = self.root / "requirements.txt"
        self.req.write_text("Demo_Lib==2\n")
        self.venv = self.root / ".venv"
        self.site = self.venv / "lib/python3.12/site-packages"

    def cmd(self, *args, code=0):
        result = subprocess.run([CLI, *args], cwd=self.root, capture_output=True,
                                text=True, timeout=5, env={"PYTHONPATH": str(self.root)})
        self.assertEqual(result.returncode, code, result)
        self.assertNotIn("F1_PRIVATE", result.stdout + result.stderr)
        self.assertNotIn(str(self.root), result.stdout + result.stderr)
        if "--json" in args:
            self.assertEqual(result.stderr, "")
            self.assertEqual(json.loads(result.stdout)["exit_code"], code)
        return result.stdout

    def create_env(self):
        self.site.mkdir(parents=True)
        (self.venv / "pyvenv.cfg").write_text(
            "home = /F1_PRIVATE\nversion = 3.12.3\ninclude-system-site-packages = false\n")
        (self.venv / "bin").mkdir()
        binary = self.venv / "bin/python"
        binary.write_text("#!/bin/sh\ntouch RAN\n")
        binary.chmod(0o755)

    def dist(self, name, version):
        directory = self.site / f"{name}-{version}.dist-info"
        directory.mkdir()
        (directory / "METADATA").write_text(
            f"Name: {name}\nVersion: {version}\n\nF1_PRIVATE\n")

    def test_deterministic_and_no_writes(self):
        def snapshot():
            return {p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                    for p in self.root.rglob("*")}
        for name in ["sitecustomize.py", "json.py", "setup.py", "usercustomize.py"]:
            (self.root / name).write_text("open('RAN','w').close()")
        (self.root / ".env").write_text("KEY=F1_PRIVATE")
        before = snapshot()
        a = self.cmd("capture", "--json", code=4)
        b = self.cmd("capture", "--dry-run", "--offline", "--json", code=4)
        self.assertEqual(a, b)
        self.cmd("doctor", code=4)
        self.cmd("diff", code=4)
        self.assertEqual(snapshot(), before)

    def test_no_network_or_process(self):
        with patch("socket.socket", side_effect=AssertionError), patch(
            "subprocess.Popen", side_effect=AssertionError
        ):
            for command in ["capture", "diff", "doctor"]:
                build(str(self.root), command, False)

    def test_capture(self):
        data = json.loads(self.cmd("capture", "--json"))
        self.assertEqual(data["lock_preview"]["completeness"], "constraints_only")
        self.assertEqual(data["manifest"]["dependencies"][0]["name"], "demo-lib")
        self.assertNotIn("observed", str(data))
        self.assertIn("requirements.txt:1", self.cmd("capture"))

    def test_conflict(self):
        (self.root / "pyproject.toml").write_text('[project]\ndependencies=["DEMO.lib>3"]')
        self.assertIn("conflict", self.cmd("capture", code=4))
        data = json.loads(self.cmd("doctor", "--json", code=4))
        self.assertIn("resolve_conflicts", data["recommendations"])

    def test_unobserved(self):
        self.venv.symlink_to(self.root)
        report = json.loads(self.cmd("doctor", "--json", code=4))
        self.assertEqual(report["packages"][0]["status"], "unobserved")
        self.cmd("diff", "--inspect-venv", "--json", code=2)

    def test_inventory(self):
        self.create_env()
        self.dist("Demo.lib", "2.0")
        self.dist("Indirect", "1")
        (self.root / ".python-version").write_text("3.12")
        data = json.loads(self.cmd("doctor", "--inspect-venv", "--json"))
        self.assertEqual(data["packages"][0]["status"], "match")
        self.assertEqual(data["undeclared"], ["indirect"])
        self.assertEqual(data["python"]["source"], ".venv/pyvenv.cfg")
        self.assertFalse((self.root / "RAN").exists())

    def test_missing_mismatch(self):
        self.create_env()
        self.dist("demo-lib", "1")
        self.req.write_text("demo-lib==2\nother\n")
        data = json.loads(self.cmd("diff", "--inspect-venv", "--json", code=4))
        self.assertEqual([r["status"] for r in data["packages"]], ["mismatch", "missing"])

    def test_incomplete_inventory(self):
        self.create_env()
        (self.site / "a.pth").write_text("import sys;open('RAN','w').close()")
        data = json.loads(self.cmd("doctor", "--inspect-venv", "--json", code=4))
        self.assertIn("additional_import_paths", data["unresolved"])
        self.assertEqual(data["packages"][0]["status"], "unresolved")
        self.assertFalse((self.root / "RAN").exists())

    def test_private_inputs(self):
        self.req.write_text("demo @ https://F1_PRIVATE@example.invalid/pkg\n--index-url F1_PRIVATE")
        self.cmd("capture", "--json", code=4)
        self.cmd("diff", code=4)
        (self.root / "pyproject.toml").write_text("[F1_PRIVATE")
        self.cmd("capture", "--json", code=2)
        self.cmd("doctor", code=2)

    def test_invalid_args(self):
        self.cmd("restore", "--json", code=2)
        self.cmd("doctor", "--dry-run", "--json", code=2)
        self.cmd("capture", "--inspect-venv", "--json", code=2)
        self.cmd("capture", "--F1_PRIVATE", code=2)

    def test_unknown_schema(self):
        (self.root / "ghost.toml").write_text("schema_version = 2")
        self.assertIn("unsupported_schema", self.cmd("diff", "--json", code=2))

    def test_oversized_list(self):
        self.req.write_text("a\n" * 5000)
        self.assertIn("too_many_requirements", self.cmd("capture", "--json", code=2))

    def test_hidden_root(self):
        (self.root / ".ssh").mkdir()
        self.cmd("capture", "--project", ".ssh", "--json", code=2)

    def test_invalid_encoding(self):
        self.req.write_bytes(b"\xff")
        self.cmd("capture", "--json", code=2)

    def test_relocatable(self):
        a = self.cmd("capture", "--json")
        other = self.root / "other"
        other.mkdir()
        (other / "requirements.txt").write_bytes(self.req.read_bytes())
        self.assertEqual(a, self.cmd("capture", "--json", "--project", "other"))

    def test_nested_metadata_link(self):
        self.create_env()
        (self.site / "fake.dist-info").symlink_to(self.root)
        self.cmd("doctor", "--inspect-venv", "--json", code=2)

    def test_mixed_discovery(self):
        before = json.loads(self.cmd("capture", "--json"))
        (self.root / "manage.py").write_text(
            "from django.core.management import execute_from_command_line\nopen('RAN','w').close()")
        (self.root / "settings.py").write_text(
            "DATABASES={'default':{'ENGINE':'django.db.backends.postgresql','PASSWORD':'F1_PRIVATE'}}")
        (self.root / "package.json").write_text(
            '{"scripts":{"dev":"touch RAN && echo F1_PRIVATE","postinstall":"touch RAN"}}')
        data = json.loads(self.cmd("capture", "--json"))
        self.assertEqual(before["manifest"], data["manifest"])
        self.assertEqual(before["lock_preview"], data["lock_preview"])
        discovery = data["discovery"]
        self.assertEqual({i["kind"] for i in discovery["findings"]},
                         {"Django", "PostgreSQL", "Node.js"})
        self.assertTrue(all(c["requires_approval"] for c in discovery["commands"]))
        self.assertEqual(len(discovery["commands"]), 2)
        for command in ["doctor", "diff"]:
            result = json.loads(self.cmd(command, "--json", code=4))
            self.assertEqual(result["discovery"], discovery)
            self.assertIn("npm run dev", self.cmd(command, code=4))
        self.assertFalse((self.root / "RAN").exists())

    def test_node_only(self):
        self.req.unlink()
        (self.root / "package.json").write_text('{"scripts":{"start":"node server.js"}}')
        self.assertIn("npm start", self.cmd("capture"))
        self.assertIn("node_runtime_not_checked", self.cmd("diff", "--json", code=4))
        (self.root / "package.json").write_text('{"F1_PRIVATE":')
        self.cmd("capture", "--json", code=2)

    def test_static_only(self):
        (self.root / "manage.py").write_text("open('RAN','w').close()")
        (self.root / "package.json").write_text('{"scripts":{"start":"touch RAN"}}')
        with patch("socket.socket", side_effect=AssertionError), patch(
            "subprocess.Popen", side_effect=AssertionError
        ), patch("os.system", side_effect=AssertionError):
            for command in ["capture", "diff", "doctor"]:
                build(str(self.root), command, False)

    def test_unchecked_services_do_not_hide_missing_package(self):
        self.create_env()
        (self.root / "package.json").write_text('{}')
        data = json.loads(self.cmd("diff", "--inspect-venv", "--json", code=4))
        self.assertEqual(data["packages"][0]["status"], "missing")
