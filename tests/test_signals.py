import json
import tempfile
import unittest
from pathlib import Path

from ghost_env.discovery import discover
from ghost_env.requirements import analyze
from ghost_env.scan import project, inputs
from ghost_env.signals import sources


class SignalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, name, text):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def scan(self):
        with project(str(self.root)) as fd:
            model = analyze(*inputs(fd))
            out = sources(fd, model, discover(fd, model))
        self.assertNotIn("PRIVATE", json.dumps(out.export()))
        return out

    def test_imports(self):
        self.write("src/helper.py", "")
        self.write("src/main.py", "from os import path\nimport helper, requests, yaml\nfrom .other import x")
        self.write("requirements.txt", "PyYAML==6.0")
        rows = self.scan().export()
        self.assertEqual([(r["name"], r["role"]) for r in rows],
                         [("requests", "unmapped"), ("yaml", "declared_candidate")])

    def test_names(self):
        self.write("app.py", """import os as o
from os import environ
a = environ['API_KEY']
b = o.getenv('DEBUG', 'PRIVATE')
c = o.environ.get("REGION")
d = env('DATABASE_URL')
e = o.getenv(dynamic)
""")
        out = self.scan()
        self.assertEqual({r["name"]: r["role"] for r in out.export()},
                         {"API_KEY":"required", "DEBUG":"optional", "REGION":"referenced", "DATABASE_URL":"required"})
        self.assertIn("dynamic_variable:app.py:7", out.issues)

    def test_ports(self):
        self.write("server.py", "app.run(port=8000)\ns.bind(('PRIVATE', 3000))\nD={'PORT':'5432'}")
        self.write("frontend/package.json", '{"scripts":{"dev":"vite --port 5173"}}')
        self.assertEqual({r["name"] for r in self.scan().export()}, {"3000","8000","5432","5173"})

    def test_libraries(self):
        self.write("app/main.py", "from ctypes import CDLL\nCDLL('libz.so.1')\nimport psycopg")
        rows = self.scan().export()
        self.assertEqual({r["name"] for r in rows if r["kind"] == "library"}, {"libz.so.1", "libpq.so.5"})

    def test_exclusions(self):
        for folder in [".git", ".venv", "venv", "node_modules", ".ghost", "secrets"]:
            self.write(folder + "/__init__.py", "import PRIVATE")
        self.write("a.py", "# import PRIVATE\nx = 'import PRIVATE'")
        (self.root/"b.py").symlink_to(self.root/"secrets/__init__.py")
        self.assertEqual(self.scan().export(), [])

    def test_local_observations(self):
        from unittest.mock import patch
        from ghost_env.observations import observe
        self.write("app.py", "import os, ctypes\nx=os.environ['NEEDED']\nctypes.CDLL('libtest.so.1')\napp.run(port=8000)")
        rows = self.scan().export()
        self.write("libtest.so.1", "PRIVATE")
        self.write("tcp", "local_address\n0: 00000000:1F40 00000000:0000 0A PRIVATE\n")
        with patch("ghost_env.observations.LIB_DIRS", (self.root,)), patch(
            "ghost_env.observations.TCP_TABLES", (self.root / "tcp",)
        ), patch.dict("os.environ", {"NEEDED":"PRIVATE"}):
            self.assertFalse(observe(rows, False, False))
            self.assertTrue(all("observed" not in r for r in rows))
            self.assertEqual(observe(rows, True, True), {"port_listening:8000"})
        self.assertNotIn("PRIVATE", json.dumps(rows))
        self.assertEqual({r["observed"] for r in rows}, {"present","file_present","listening"})

    def test_incomplete_observations(self):
        from unittest.mock import patch
        from ghost_env.observations import observe
        self.write("app.py", "import os\nx=os.environ['X']\ny=os.getenv('Y', 'PRIVATE')\napp.run(port=8888)")
        rows = self.scan().export()
        with patch("ghost_env.observations.TCP_TABLES", (self.root / "missing",)), patch.dict(
            "os.environ", {}, clear=True
        ):
            self.assertEqual(observe(rows, True, True), {"port_unknown:8888","required_variable_absent:X"})

    def test_javascript(self):
        self.write("frontend/src/app.ts", """import pg from 'pg';
const fs = require('fs');
const region = process.env.REGION ?? 'PRIVATE';
const key = import.meta.env.VITE_KEY;
app.listen(3100);
// const leak = process.env.PRIVATE;
""")
        rows = self.scan().export()
        self.assertEqual({r["name"] for r in rows}, {"pg", "PostgreSQL", "REGION", "VITE_KEY", "3100"})
