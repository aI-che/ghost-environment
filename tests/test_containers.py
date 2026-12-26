import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from wheel_fixture import fixture

CLI = Path(__file__).resolve().parents[1] / "ghost"


class ContainerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        fixture(self.root)
        self.config = self.root / "ghost.export.toml"
        self.config.write_text('schema_version=1\nentry="app.py"\nfiles=["app.py"]\nport=8080\nhealth="/health"\n')
        self.app = self.root / "app.py"
        self.app.write_text('import demo\n')
        for key in (".env", "secrets.py", "dump.sql", ".ghost", ".git", "node_modules"):
            (self.root / key).write_text("PRIVATE_VALUE")
        self.out = self.root / "ghost-container"

    def cli(self, *options, code=0):
        proc = subprocess.run([CLI, "export", *options, "--json"], capture_output=True, cwd=self.root)
        self.assertEqual(proc.returncode, code, proc.stdout)
        self.assertNotIn(b"PRIVATE_VALUE", proc.stdout + proc.stderr)
        self.assertFalse(proc.stderr)
        return json.loads(proc.stdout)

    def test_no_write_preview_and_approved_only(self):
        self.cli("dockerfile", code=5)
        plan = self.cli("dockerfile", "--dry-run")
        self.assertNotIn("compose.yaml", plan["files"])
        self.assertNotIn("COPY .", plan["files"]["Dockerfile"])
        self.assertNotIn(".env", plan["files"][".dockerignore"])
        self.assertFalse(self.out.exists())
        self.cli("dockerfile", "--approve", plan["plan_id"])
        self.assertEqual({str(p.relative_to(self.out)) for p in self.out.rglob("*") if p.is_file()},
                         set(plan["files"]) | set(plan["context"]))
        self.cli("dockerfile", "--approve", plan["plan_id"], code=4)

    def test_compose_database_requires_explicit_request_and_evidence(self):
        self.config.write_text(self.config.read_text() + "postgresql=true\n")
        self.cli("compose", "--dry-run", code=4)
        (self.root / "settings.py").write_text("DATABASES={'default':{'ENGINE':'django.db.backends.postgresql'}}")
        plan = self.cli("compose", "--dry-run")
        services = json.loads(plan["files"]["compose.yaml"])["services"]
        self.assertNotIn("ports", services["db"])
        self.assertNotEqual(services["app"]["environment"]["DB_USER"],
                            services["db"]["environment"]["POSTGRES_USER"])
        self.assertNotIn("db_admin_password", services["app"]["secrets"])
        self.assertIn("db_admin_password", services["db"]["secrets"])
        self.assertIn("init.sql", plan["context"])
        self.assertIn("db-check.sh", plan["context"])
        self.assertEqual(services["db"]["volumes"], ["db_data_v2:/var/lib/postgresql/data"])
        self.assertTrue(services["app"]["ports"][0].startswith("127.0.0.1:"))
        self.assertEqual(services["app"]["depends_on"]["db"]["condition"], "service_healthy")
        self.assertFalse(self.out.exists())

    def test_conflicts_and_unsafe_inputs(self):
        for name in ["Dockerfile", "docker-compose.yml", ".dockerignore"]:
            dest = self.root / name
            dest.write_text("PRIVATE_VALUE")
            self.cli("compose", "--dry-run", code=4)
            self.assertEqual(dest.read_text(), "PRIVATE_VALUE")
            dest.unlink()
        plan = self.cli("compose", "--dry-run")
        self.app.write_text("print('ok')")
        self.cli("compose", "--approve", plan["plan_id"], code=8)
        self.app.write_text("PASSWORD='PRIVATE_VALUE'")
        self.cli("compose", "--dry-run", code=4)
        self.app.unlink()
        self.app.symlink_to(self.root / ".env")
        self.cli("compose", "--dry-run", code=2)
        self.assertFalse(self.out.exists())

    def test_external_database(self):
        self.config.write_text(self.config.read_text() + 'postgresql="external"\n')
        self.cli("compose", "--dry-run", code=4)
        (self.root/"settings.py").write_text("DATABASES={'default':{'ENGINE':'django.db.backends.postgresql'}}")
        result = self.cli("compose", "--dry-run")
        self.assertTrue(result["external_database"])
        self.assertFalse(result["database_container"])
        self.assertNotIn("Dockerfile.db", result["files"])
        doc = json.loads(result["files"]["compose.yaml"])
        self.assertEqual(set(doc["services"]), {"app"})
        self.assertNotIn("volumes", doc)
        self.assertEqual(set(doc["secrets"]), {"db_password"})
        self.assertEqual(doc["services"]["app"]["environment"]["DB_HOST"], "${GHOST_DB_HOST:?required}")
        self.cli("dockerfile", "--dry-run", code=4)

    def test_invalid_service_graph(self):
        from ghost_env.containers import validate_services
        from ghost_env.policy import Blocked
        needs = {"depends_on":{"db":{"condition":"service_healthy"}}}
        port = {"ports":["127.0.0.1:8000:8000"]}
        for reason, services in [
            ("cycle", {"app":needs, "db":{"depends_on":{"app":{}}}}),
            ("missing_service", {"app":needs}),
            ("missing_healthcheck", {"app":needs, "db":{}}),
            ("duplicate_port", {"app":port, "frontend":port}),
        ]:
            with self.assertRaisesRegex(Blocked, reason):
                validate_services(services)
