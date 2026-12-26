import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from ghost_env import diagnostics

CLI = Path(__file__).resolve().parents[1] / "ghost"


class Reports(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_secret_inputs_and_lifecycle(self):
        for file in (".env", ".npmrc"):
            (self.root / file).write_text("TOP_PRIVATE")
        (self.root / "package.json").write_text(json.dumps({
            "scripts": {"postinstall": "echo TOP_PRIVATE"},
            "dependencies": {"demo": "https://TOP_PRIVATE.example/a"}}))
        result = diagnostics.report(self.root, "risk")
        self.assertEqual(result["exit_code"], 4)
        codes = {r["code"] for r in result["risks"]}
        self.assertTrue({"npm_config_excluded", "private_config_excluded", "external_source",
                         "lifecycle_scripts_disabled", "npm_lock_required"} <= codes)
        self.assertNotIn("TOP_PRIVATE", json.dumps(result))

    def test_dry_run_only(self):
        (self.root / "requirements.txt").write_text("demo==1.0")
        for flag, code in [([], 2), (["--dry-run"], 4), (["--approve", "x"], 2)]:
            r = subprocess.run([CLI, "fix", "--json", *flag], cwd=self.root, capture_output=True)
            self.assertEqual(r.returncode, code)
            if code == 4:
                report = json.loads(r.stdout)
                self.assertIn("exact_version_and_one_sha256_required:demo", r.stdout.decode())
                self.assertTrue(all(not a["automatic"] for a in report["actions"]))
        self.assertEqual(list(self.root.iterdir()), [self.root / "requirements.txt"])

    def test_service_candidates(self):
        (self.root / "app.py").write_text("import psycopg")
        with patch("ghost_env.observations.listeners") as listeners:
            diagnostics.report(self.root, "services")
            listeners.assert_not_called()
            listeners.return_value = {"5432": "not_listening", "6379": "listening"}
            r = diagnostics.report(self.root, "services", system=True)
        self.assertEqual([s["name"] for s in r["services"]], ["PostgreSQL", "Redis"])
        self.assertEqual(r["services"][1]["evidence"], "undeclared_port_candidate")
        self.assertEqual(r["services"][1]["identity"], "unverified")
        self.assertFalse(r["ready"])

    def test_dpkg_only_known_candidates(self):
        p = self.root / "status"
        p.write_text("Package: libpq5\nStatus: install ok installed\n\nPackage: TOP_PRIVATE\n")
        with patch("ghost_env.diagnostics.DPKG", p):
            self.assertEqual(diagnostics.installed({"libpq5", "zlib1g"}),
                             {"libpq5": "installed", "zlib1g": "not_listed"})
