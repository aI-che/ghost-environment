import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from ghost_env import fetch
from ghost_env.policy import Blocked
from npm_fixture import fixture
from wheel_fixture import fixture as wheel

ROOT = Path(__file__).resolve().parents[3]


class Beta(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        notice = (ROOT / "LICENSE").read_text()
        self.whl = wheel(self.root, dependency="License: MIT",
                         extra={"demo-1.0.dist-info/LICENSE": notice})
        self.front = self.root / "frontend"
        self.front.mkdir()
        self.tgz = fixture(self.front, registry=True, extra={"LICENSE": notice, "package.json":
            json.dumps(dict(name="ghostdemo", version="1.0.0", license="MIT"))})
        (self.front / "ghost.check.cjs").write_text('module.exports = () => require("ghostdemo") === "1.0.0"')
        (self.root / "app.py").write_text("import demo\ndef check(): return demo.VERSION == '1.0'")
        (self.root / "ghost.verify.toml").write_text(
            'schema_version=1\nfiles=["app.py"]\n[[health_checks]]\nid="py"\ntype="python_smoke"\nmodule="app"\n')

    def cli(self, *args, code=0):
        r = subprocess.run([ROOT/"ghost", *args, "--json"], cwd=self.root, capture_output=True, timeout=30)
        self.assertEqual(r.returncode, code, r)
        return json.loads(r.stdout)

    def approved(self, *args):
        plan = self.cli(*args, "--dry-run")
        return self.cli(*args, "--approve", plan["plan_id"])

    def setup_all(self):
        args = ["setup", "--offline"]
        plan = self.cli(*args, code=5)
        for step in ("python", "npm", "verify"):
            self.assertEqual(plan["step"], step)
            plan = self.cli(*args, "--approve", plan["plan_id"], code=0 if step == "verify" else 5)
        self.assertTrue(plan["ready"])
        self.assertEqual(self.cli(*args, "--dry-run")["step"], "verify")

    def test_bundle_mixed_setup(self):
        self.approved("bundle")
        with tempfile.TemporaryDirectory() as temp:
            other = Path(temp) / "copy"
            shutil.copytree(self.root, other, ignore=shutil.ignore_patterns("vendor", "wheelhouse"))
            self.root = other
            self.approved("unpack")
            self.setup_all()

    def test_repair(self):
        args = ["fix", "--repair"]
        plan = self.cli(*args, "--dry-run")
        self.cli(*args, "--approve", "stale", code=8)
        self.assertFalse((self.root / ".ghost").exists())
        second = self.cli(*args, "--approve", plan["plan_id"], code=5)
        result = self.cli(*args, "--approve", second["plan_id"])
        self.assertFalse(result["ready"])
        self.assertEqual(self.cli("setup", "--dry-run")["step"], "verify")

    def test_fetch(self):
        data = {p.name:p.read_bytes() for p in (self.whl, self.tgz)}
        urls = ["https://files.pythonhosted.org/packages/12/34/" + "a"*60 + "/" + self.whl.name,
                "https://registry.npmjs.org/ghostdemo/-/" + self.tgz.name]
        cfg = self.root/"ghost.fetch.toml"
        cfg.write_text("".join(f'[[downloads]]\nfile="{p.name}"\nurl="{url}"\nsize={p.stat().st_size}\n'
                               for p,url in zip((self.whl,self.tgz),urls)))
        self.whl.unlink()
        self.tgz.unlink()
        self.cli("fetch", "--offline", code=2)
        self.cli("setup", "--offline", "--download", code=2)
        self.cli("setup", "--offline", code=4)
        with patch.object(fetch, "download") as download:
            token = fetch.execute(self.root, "fetch", False, None)["plan_id"]
            with self.assertRaises(Blocked):
                fetch.execute(self.root, "fetch", False, "x")
            download.assert_not_called()
            download.return_value = b"bad"
            with self.assertRaises(Blocked):
                fetch.execute(self.root, "fetch", False, token)
            self.assertFalse(self.whl.exists())
            download.side_effect = lambda url, size, deadline: data[url.split("/")[-1]]
            fetch.execute(self.root, "fetch", False, token)
            self.assertEqual(self.cli("fetch")["action"], "noop")
            self.assertEqual(self.tgz.read_bytes(), data[self.tgz.name])
            cfg.write_text(cfg.read_text().replace("files.pythonhosted.org","example.org"))
            self.cli("fetch", "--dry-run", code=4)

    def test_export(self):
        cfg = self.root / "ghost.export.toml"
        cfg.write_text('schema_version=1\nentry="app.py"\nfiles=["app.py"]\nport=8080\nhealth="/health"\n'
                       '[node]\nentry="server.cjs"\nfiles=["server.cjs"]\nport=3000\nhealth="/health"\n')
        js = self.front / "server.cjs"
        js.write_text("const password='PRIVATE'")
        self.cli("export", "compose", "--dry-run", code=4)
        js.write_text("require('node:http').createServer((req,res)=>res.end('ok')).listen(3000)")
        plan = self.cli("export", "dockerfile", "--dry-run")
        self.assertIn("--ignore-scripts", plan["files"]["Dockerfile"])
        cfg.write_text(cfg.read_text().replace("[node]", "postgresql=true\n[node]"))
        (self.root/"settings.py").write_text("DATABASES={'default':{'ENGINE':'django.db.backends.postgresql'}}")
        result = self.approved("export", "compose")
        services = json.loads(result["files"]["compose.yaml"])["services"]
        self.assertEqual(set(services), {"db","app","frontend"})
        self.assertNotIn("ports", services["db"])
        self.assertNotIn("secrets", services["frontend"])
        self.assertIn("app", services["frontend"]["depends_on"])
        self.assertNotIn("scripts", (self.root/"ghost-container/node/package.json").read_text())

    def test_npm_snapshot(self):
        self.approved("restore", "--npm")
        previous = self.cli("snapshot", "--npm")["snapshot_id"]
        fixture(self.front, version="2.0.0")
        self.approved("restore", "--npm")
        self.assertEqual(self.cli("snapshot", "--npm", "--to", previous)["differences"],
                         [dict(package="ghostdemo", before="1.0.0", after="2.0.0", change="changed")])

    def test_risk(self):
        (self.front/".env").write_text("SECRET_VALUE")
        doc = json.loads((self.front/"package.json").read_text())
        doc["scripts"]["test"] = "sudo SECRET_VALUE"
        (self.front/"package.json").write_text(json.dumps(doc))
        report = self.cli("risk")
        self.assertNotIn("SECRET_VALUE", json.dumps(report))
        self.assertTrue({"sensitive_script_command", "private_config_excluded",
                         "verification_runs_user_code"} <= {r["code"] for r in report["risks"]})

    def test_partial_transfer_and_noop(self):
        self.approved("bundle")
        target = self.root/"target"
        target.mkdir()
        for name in ("requirements.txt", "ghost.bundle.zip"):
            shutil.copyfile(self.root/name, target/name)
        shutil.copytree(self.front, target/"frontend", ignore=shutil.ignore_patterns("vendor"))
        store = target/"wheelhouse"
        store.mkdir(mode=0o700)
        existing = store/self.whl.name
        shutil.copyfile(self.whl, existing)
        inode = existing.stat().st_ino
        self.root = target
        self.cli("unpack", "--dry-run", code=4)
        plan = self.cli("unpack", "--resume", "--dry-run")
        self.assertEqual(plan["preserved"], ["wheelhouse/" + existing.name])
        self.assertEqual(plan["pending"], ["vendor/" + self.tgz.name])
        self.assertEqual(plan["remaining_bytes"], self.tgz.stat().st_size)
        existing.write_bytes(b"changed")
        self.cli("unpack", "--resume", "--approve", plan["plan_id"], code=8)
        self.assertFalse((target/"frontend/vendor").exists())
        shutil.copyfile(self.whl, existing)
        self.approved("unpack", "--resume")
        self.assertEqual(existing.stat().st_ino, inode)
        self.assertEqual(self.cli("unpack", "--resume")["action"], "noop")

    def test_preflight_before_any_writes(self):
        check = self.front/"ghost.check.cjs"
        check.unlink()
        self.assertEqual(self.cli("setup", "--offline", code=4)["error"], "missing_ghost_check_cjs")
        check.write_text("module.exports = () => true")
        first = self.cli("setup", "--dry-run")
        check.write_text("module.exports = () => false")
        self.cli("setup", "--approve", first["plan_id"], code=8)
        check.chmod(0o666)
        self.assertIn("world_writable_input", self.cli("setup", code=4)["error"])
        check.chmod(0o600)
        self.tgz.write_bytes(b"changed")
        self.cli("setup", code=8)
        self.cli("fix", "--repair", code=8)
        self.assertFalse((self.root/".ghost").exists())
        self.assertFalse((self.root/".ghost-npm").exists())
