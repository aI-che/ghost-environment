import json
import tempfile
import unittest
from pathlib import Path

from ghost_env.discovery import discover
from ghost_env.requirements import analyze
from ghost_env.scan import InvalidInput, inputs, project

MANAGE = """import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'shop.settings')
from django.core.management import execute_from_command_line
open('RAN', 'w').close()
"""


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, name, content):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    def scan(self):
        with project(str(self.root)) as fd:
            result = discover(fd, analyze(*inputs(fd))).export()
        self.assertNotIn("PRIVATE", json.dumps(result))
        return result

    def test_django(self):
        self.write("manage.py", MANAGE)
        self.write("shop/settings.py", """SECRET_KEY='PRIVATE'
DATABASES={'default':{'ENGINE':'django.db.backends.postgresql','PASSWORD':'PRIVATE'}}
""")
        data = self.scan()
        self.assertEqual([f["kind"] for f in data["findings"]], ["Django", "PostgreSQL"])
        self.assertEqual(data["findings"][1]["confidence"], "declared")
        self.assertEqual(data["commands"][0]["argv"], ["python", "manage.py", "runserver"])

    def test_database_hint(self):
        self.write("requirements.txt", "Django==5.2\npsycopg2-binary==2.9")
        data = self.scan()
        self.assertEqual([f["confidence"] for f in data["findings"]], ["declared", "inferred"])
        self.assertFalse(data["commands"])

    def test_dynamic(self):
        self.write("backend/manage.py", MANAGE)
        self.write("backend/shop/settings.py", "DATABASES = load('PRIVATE')")
        data = self.scan()
        self.assertEqual(data["issues"], ["dynamic_database:backend/shop/settings.py"])
        self.assertEqual(data["commands"][0]["cwd"], "backend")

    def test_negative(self):
        self.write("manage.py", "# from django.core.management import execute_from_command_line")
        self.write("settings.py", """DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3'}}
# django.db.backends.postgresql
""")
        self.assertEqual(self.scan(), {"commands": [], "issues": [], "findings": []})

    def test_link(self):
        (self.root / "manage.py").symlink_to(self.root / ".env")
        with self.assertRaises(InvalidInput):
            self.scan()

    def test_node(self):
        self.write("frontend/package.json", json.dumps({
            "engines": {"node": ">=20 <25"}, "dependencies": {"pg": "8"},
            "scripts": {"start": "PRIVATE", "dev": "PRIVATE", "postinstall": "PRIVATE"},
        }))
        self.write("frontend/.nvmrc", "v22.1.0")
        self.write("frontend/package-lock.json", "PRIVATE")
        result = self.scan()
        self.assertEqual([c["argv"] for c in result["commands"]],
                         [["npm", "run", "dev"], ["npm", "start"]])
        self.assertTrue(all(c["cwd"] == "frontend" for c in result["commands"]))
        self.assertIn(">=20 <25", [f["detail"] for f in result["findings"]])
        self.assertIn("PostgreSQL", [f["kind"] for f in result["findings"]])

    def test_manager_conflict(self):
        self.write("package.json", '{"packageManager":"pnpm@9.1.0","scripts":{"dev":"PRIVATE"}}')
        self.assertEqual(self.scan()["commands"][0]["argv"], ["pnpm", "run", "dev"])
        self.write("package-lock.json", "{}")
        data = self.scan()
        self.assertFalse(data["commands"])
        self.assertIn("manager_conflict:package.json", data["issues"])

    def test_node_conflict(self):
        self.write(".node-version", "20")
        self.write(".nvmrc", "22.1.0")
        self.assertIn("node_version_conflict:.", self.scan()["issues"])

    def test_node_redaction(self):
        self.write(".nvmrc", "PRIVATE")
        self.write("package.json", '{"engines":{"node":"PRIVATE"},"scripts":{"PRIVATE":"PRIVATE"}}')
        self.assertEqual(len(self.scan()["issues"]), 2)

    def test_duplicate_keys(self):
        self.write("package.json", '{"scripts":{},"scripts":{"start":"PRIVATE"}}')
        with self.assertRaises(InvalidInput):
            self.scan()

    def test_extras(self):
        self.write("requirements.txt", "psycopg[binary]>=3.1")
        self.assertEqual(self.scan()["findings"][0]["kind"], "PostgreSQL")

    def test_procfile(self):
        self.write("Procfile", "worker: PRIVATE\nweb: gunicorn config.wsgi:application")
        self.assertEqual(self.scan()["commands"][0]["argv"], ["gunicorn", "config.wsgi:application"])
        self.write("Procfile", "web: npm start && echo PRIVATE")
        data = self.scan()
        self.assertFalse(data["commands"])
        self.assertIn("unrecognized_web_command:Procfile:1", data["issues"])

    def test_malformed_settings(self):
        self.write("settings.py", "DATABASES = [PRIVATE")
        self.assertEqual(self.scan()["issues"], ["unparsed:settings.py"])

    def test_duplicate_web(self):
        self.write("Procfile", "web: npm start\nweb: node server.js")
        data = self.scan()
        self.assertFalse(data["commands"])
        self.assertEqual(data["issues"], ["duplicate_web_command:Procfile"])

    def test_no_nested_link(self):
        (self.root / "frontend").symlink_to(self.root)
        self.write("package.json", '{"scripts":{"start":"PRIVATE"}}')
        self.assertEqual(len(self.scan()["commands"]), 1)

    def test_python_file_limit(self):
        self.write("manage.py", "a" * 65537)
        with self.assertRaisesRegex(InvalidInput, "file_too_large"):
            self.scan()
