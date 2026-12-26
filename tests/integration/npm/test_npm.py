import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from npm_fixture import fixture

CLI = Path(__file__).resolve().parents[3] / "ghost"


@unittest.skipUnless(shutil.which("node") and "/.nvm/versions/node/" in shutil.which("node"),
                     "requires local NVM Node and npm")
class NpmTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.archive = fixture(self.root)
        (self.root / "node_modules/ghostdemo").mkdir(parents=True)
        self.marker = self.root / "node_modules/ghostdemo/index.js"
        self.marker.write_text("throw Error('user package')")
        (self.root / ".npmrc").write_text("registry=https://do_not_report.invalid\n")
        self.lock = self.root / "package-lock.json"

    def tearDown(self):
        self.assertEqual(self.marker.read_text(), "throw Error('user package')")

    def cli(self, *args, code=0, flag="--npm"):
        r = subprocess.run([CLI, *args, flag, "--json"], capture_output=True, text=True,
                           cwd=self.root, timeout=20, env=dict(os.environ, NODE_OPTIONS="--bad-option"))
        self.assertEqual(r.returncode, code, r)
        self.assertFalse(r.stderr)
        self.assertNotIn("do_not_report", r.stdout)
        self.assertNotIn(str(self.root), r.stdout)
        return json.loads(r.stdout)

    def approved(self, command="restore", code=0, flag="--npm"):
        token = self.cli(command, "--dry-run", flag=flag)["plan_id"]
        return self.cli(command, "--approve", token, code=code, flag=flag)

    def test_install_upgrade_rollback(self):
        before = self.lock.read_bytes()
        self.cli("restore", code=5)
        self.assertFalse((self.root / ".ghost-npm").exists())
        first = self.approved()
        self.assertTrue(first["ignore_scripts"])
        self.assertFalse(first["ready"])
        self.assertEqual(before, self.lock.read_bytes())
        self.assertEqual(self.cli("restore")["action"], "noop")
        fixture(self.root, "2.0.0", registry=True)
        second = self.approved()
        for result, version in [(first, "1.0.0"), (second, "2.0.0")]:
            app = self.root / result["current"]
            self.assertEqual(subprocess.check_output(
                ["node", "-p", "require('ghostdemo')"], cwd=app, text=True).strip(), version)
        self.assertEqual(self.approved("rollback")["current"], first["current"])
        self.assertIsNone(self.approved("rollback")["current"])
        self.assertFalse((self.root / ".ghost").exists())

    def test_hash_plan_and_lock(self):
        token = self.cli("restore", "--dry-run")["plan_id"]
        fixture(self.root, "2.0.0")
        self.cli("restore", "--approve", token, code=8)
        self.lock.write_text(self.lock.read_text().replace("file:vendor/", "file:../"))
        self.cli("restore", "--dry-run", code=8)
        self.archive = fixture(self.root)
        self.archive.write_bytes(b"corrupted")
        self.assertEqual(self.cli("restore", "--dry-run", code=8)["error"], "npm_integrity_mismatch")
        self.assertFalse((self.root / ".ghost-npm").exists())

    def test_bad_archives(self):
        for name in ["../escape", "binding.gyp", "native.node", "node_modules/b/index.js"]:
            with self.subTest(name=name):
                fixture(self.root, extra={name: "x"})
                self.cli("restore", "--dry-run", code=8)
        self.assertFalse((self.root / ".ghost-npm").exists())

    def test_modified(self):
        app = self.root / self.approved()["current"]
        (app / "node_modules/ghostdemo/index.js").write_text("bad")
        self.cli("status", code=8)
        self.cli("restore", code=8)

    def test_wrong_runtime(self):
        (self.root / ".nvmrc").write_text("1.0.0")
        self.assertEqual(self.cli("restore", "--dry-run", code=4)["error"], "npm_runtime_mismatch")

    def test_resolution_failure_keeps_previous(self):
        first = self.approved()
        fixture(self.root, "2.0.0", extra={"package.json": json.dumps(
            dict(name="ghostdemo", version="2.0.0", exports="./missing.js"))})
        self.approved(code=6)
        self.assertEqual(self.cli("status")["current"], first["current"])

    def test_node_smoke_and_false_success(self):
        self.approved()
        self.cli("verify", "--dry-run", code=4)
        script = self.root / "ghost.check.cjs"
        script.write_text("""module.exports = () => !process.env.NODE_OPTIONS &&
          require("ghostdemo") === "1.0.0";""")
        self.assertTrue(self.approved("verify")["ready"])
        token = self.cli("verify", "--dry-run")["plan_id"]
        script.write_text("process.exit(0)")
        self.cli("verify", "--approve", token, code=8)
        self.assertFalse(self.approved("verify", code=6)["ready"])

    def test_mixed_order_python_failure_service_and_rollback(self):
        from ghost_env import restore
        from wheel_fixture import fixture as wheel
        wheel(self.root)
        self.assertEqual(self.cli("restore", "--dry-run", flag="--mixed", code=4)["error"],
                         "restore_python_first")
        preview = restore.execute(str(self.root), "restore", True, None)
        restore.execute(str(self.root), "restore", False, preview["plan_id"])
        state = self.root / ".ghost/state.json"
        before = state.read_bytes()
        self.approved(flag="--mixed")
        (self.root / "ghost.verify.toml").write_text('''schema_version=1
files=["app.py"]
[[health_checks]]
id="python"
type="python_smoke"
module="app"
''')
        (self.root / "ghost.check.cjs").write_text('module.exports = () => require("ghostdemo") === "1.0.0"')
        app = self.root / "app.py"
        app.write_text("def check(): return False")
        failed = self.approved("verify", flag="--mixed", code=6)
        self.assertEqual(failed["check"]["state"], "skipped")
        app.write_text("import demo\ndef check(): return demo.VERSION == '1.0'")
        self.assertTrue(self.approved("verify", flag="--mixed")["ready"])
        (self.root / "settings.py").write_text(
            "DATABASES = {'default': {'ENGINE': 'django.db.backends.postgresql'}}")
        report = self.approved("verify", flag="--mixed", code=4)
        self.assertFalse(report["ready"])
        self.assertIn("PostgreSQL", report["unverified_services"])
        self.approved("rollback")
        self.assertEqual(state.read_bytes(), before)

    def test_npm_generated_lock(self):
        self.lock.unlink()
        (self.root / ".npmrc").unlink()
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["npm", "install", "--package-lock-only", "--ignore-scripts",
                            "--offline", "--no-fund", "--no-audit", "--no-update-notifier",
                            "--userconfig", tmp + "/user", "--globalconfig", tmp + "/global"],
                           cwd=self.root, check=True, timeout=20, capture_output=True,
                           env={"PATH": os.environ["PATH"], "HOME": tmp})
        self.assertEqual(json.loads(self.lock.read_bytes())["lockfileVersion"], 3)
        self.approved()

    def test_interrupted_npm_recovery(self):
        from ghost_env import state, npm_restore
        from ghost_env.scan import project, directory
        first = self.approved()
        with project(str(self.root)) as root, directory(root, npm_restore.STORE) as store:
            data = state.load(root, npm_restore.STORE)
            data["pending"] = "1" * 32
            state.commit(root, store, data, "running", npm_restore.STORE)
        self.cli("restore", "--dry-run", code=7)
        self.assertEqual(self.approved("recover")["current"], first["current"])

    def test_manifest_and_lock_disagree(self):
        lock = json.loads(self.lock.read_text())
        lock["packages"][""]["version"] = "3.0.0"
        self.lock.write_text(json.dumps(lock))
        self.cli("restore", "--dry-run", code=8)

    def test_project_lock_is_shared(self):
        from ghost_env import state
        from ghost_env.scan import project
        with project(str(self.root)) as root, state.locked(root, True):
            self.assertEqual(self.cli("restore", "--dry-run", code=7)["error"], "project_busy")

    def test_nested_scoped_and_hoisted_resolution(self):
        from npm_fixture import graph_fixture
        graph_fixture(self.root)
        first = self.approved()
        self.assertEqual(len(first["packages"]), 4)
        self.assertEqual(self.cli("restore")["action"], "noop")
        self.assertTrue(self.approved("verify")["ready"])

    def test_graph_failure_modes(self):
        from npm_fixture import graph_fixture
        graph_fixture(self.root)
        previous = self.lock.read_bytes()
        for mode in ("absent", "nearest", "orphan", "metadata", "location"):
            with self.subTest(mode=mode):
                doc = json.loads(previous)
                rows = doc["packages"]
                if mode == "absent":
                    del rows["node_modules/@local/core"]
                elif mode == "nearest":
                    del rows["node_modules/right/node_modules/@local/core"]
                elif mode == "orphan":
                    rows["node_modules/extra"] = dict(version="1.0.0", resolved="file:vendor/extra-1.0.0.tgz")
                elif mode == "metadata":
                    rows["node_modules/right"]["dependencies"]["@local/core"] = "*"
                else:
                    rows["node_modules/../other"] = {}
                self.lock.write_text(json.dumps(doc))
                self.cli("restore", "--dry-run", code=8)
        self.assertFalse((self.root / ".ghost-npm").exists())

    def test_split_component_preserves_project_modules(self):
        from npm_fixture import graph_fixture
        frontend = self.root / "frontend"
        frontend.mkdir()
        graph_fixture(frontend)
        self.assertEqual(self.cli("restore", "--dry-run", code=4)["error"], "ambiguous_npm_component")
        (self.root / "package.json").unlink()
        self.cli("restore", "--dry-run", code=4)
        self.lock.unlink()
        self.assertEqual(self.approved()["component"], "frontend")
        self.assertTrue(self.approved("verify")["ready"])
        self.assertFalse((frontend / "node_modules").exists())
        (self.root / ".nvmrc").write_text("1.0.0")
        self.cli("restore", "--dry-run", code=4)

    def test_licensed_npm_transfer(self):
        notice = (CLI.parent / "LICENSE").read_text()
        meta = dict(name="ghostdemo", version="1.0.0", license="MIT")
        fixture(self.root, extra={"LICENSE": notice, "package.json": json.dumps(meta)})

        def transfer(path, action):
            cmd = [CLI, action, "--json"]
            plan = json.loads(subprocess.check_output(cmd + ["--dry-run"], cwd=path))
            subprocess.run(cmd + ["--approve", plan["plan_id"]], cwd=path, capture_output=True, check=True)
        transfer(self.root, "bundle")
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("package.json", "package-lock.json", "ghost.bundle.zip"):
                shutil.copy(self.root / name, tmp)
            transfer(tmp, "unpack")
            self.assertEqual((Path(tmp) / "vendor" / self.archive.name).read_bytes(), self.archive.read_bytes())
