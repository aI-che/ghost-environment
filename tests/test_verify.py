import os
from unittest.mock import patch

from ghost_env import verification
from verify_fixture import IMPORT, SMOKE, VerifyFixture


class VerifyTests(VerifyFixture):
    def test_preview_consent_and_stale_inputs(self):
        marker = self.root / "marker"
        self.app.write_text(f"open('{marker}', 'w').close()")
        plan = self.cli("--dry-run")
        self.assertFalse(plan["ready"])
        self.assertEqual(plan["plan_id"], self.cli(code=5)["plan_id"])
        self.cli("--offline", code=2)
        self.cli("--dry-run", "--approve", "x", code=2)
        self.cli("--approve", "x", code=8)
        self.assertFalse(marker.exists())
        self.app.write_text("def check(): return True")
        self.cli("--approve", plan["plan_id"], code=8)
        new = self.cli("--dry-run")
        self.configure(IMPORT)
        self.cli("--approve", new["plan_id"], code=8)
        (self.root / "requirements.txt").write_text((self.root / "requirements.txt").read_text() + "\n")
        self.cli("--dry-run", code=8)

    @patch.dict(os.environ, GHOST_SECRET="do_not_report")
    def test_success_clean_environment(self):
        (self.root / ".env").write_text("do_not_report")
        self.configure('[[health_checks]]\nid="key"\ntype="env_present"\nname="GHOST_SECRET"\n' + IMPORT + SMOKE)
        self.app.write_text("""import demo, os
def check():
    print("do_not_report")
    return (demo.VERSION == "1.0" and "GHOST_SECRET" not in os.environ
            and os.listdir() == ["app.py"] and os.environ["HOME"] == os.getcwd())
""")
        self.assertTrue(self.approved()["ready"])

    def test_partial_checks(self):
        for specs in [IMPORT, SMOKE + "required=false\n", SMOKE + IMPORT + "enabled=false\n",
                      SMOKE + IMPORT.replace("demo", "no_such_module") + "required=false\n"]:
            with self.subTest(specs=specs):
                self.configure(specs)
                self.approved(4)

    def test_fail_closed(self):
        self.configure(SMOKE + IMPORT)
        for source in ["raise SystemExit(0)", "def check(): return 1",
                       'raise RuntimeError("do_not_report")']:
            self.app.write_text(source)
            report = self.approved(6)
            self.assertEqual([c["state"] for c in report["checks"]], ["failed", "skipped"])

    def test_timeout_removes_staging(self):
        marker = self.root / "marker"
        self.app.write_text(f"""import time, os
open('{marker}', 'w').write(os.getcwd())
time.sleep(30)
""")
        self.configure(SMOKE + "timeout=1\n")
        self.assertEqual(self.approved(6)["checks"][0]["reason"], "timeout")
        self.assertFalse(os.path.exists(marker.read_text()))

    def test_interrupted(self):
        token = self.cli("--dry-run")["plan_id"]
        with patch("ghost_env.probes.run", side_effect=KeyboardInterrupt):
            report = verification.execute(str(self.root), "verify", False, token)
        self.assertEqual(report["exit_code"], 7)
        self.assertFalse(report["ready"])

    def test_modified_during_execution(self):
        self.app.write_text(f"""def check():
    open('{self.app}', 'w').close()
    return True
""")
        self.assertEqual(self.approved(8)["error"], "verification_inputs_changed")

    def test_missing_django(self):
        self.configure('[[health_checks]]\nid="django"\ntype="django_check"\nsettings="app"\n')
        self.assertEqual(self.approved(6)["checks"][0]["reason"], "module_not_found")

    def test_sigint_terminates_worker(self):
        import signal
        import subprocess
        import time
        from verify_fixture import CLI

        marker = self.root / "pid"
        self.app.write_text(f"""import os, time
open('{marker}', 'w').write(str(os.getpid()))
time.sleep(20)
""")
        token = self.cli("--dry-run")["plan_id"]
        with subprocess.Popen([CLI, "verify", "--approve", token, "--json"], cwd=self.root,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            for _ in range(200):
                if marker.exists() and marker.stat().st_size:
                    break
                time.sleep(0.02)
            proc.send_signal(signal.SIGINT)
            out, err = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, 7, (out, err))
            pid = int(marker.read_text())
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    def test_denied_socket(self):
        self.configure('[[health_checks]]\nid="web"\ntype="wsgi_http"\nmodule="app"\n')
        token = self.cli("--dry-run")["plan_id"]
        with patch("ghost_env.probes.socket.socket", side_effect=PermissionError):
            report = verification.execute(str(self.root), "verify", False, token)
        self.assertEqual(report["checks"][0]["state"], "blocked")
        self.assertEqual(report["exit_code"], 4)
        self.assertFalse(report["ready"])
