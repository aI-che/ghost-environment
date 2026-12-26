import tempfile
import unittest
from pathlib import Path

from ghost_env.checks import parse, snapshot
from ghost_env.scan import InvalidInput, project

HEADER = 'schema_version=1\n'
CHECK = '[[health_checks]]\nid="web"\ntype="wsgi_http"\nmodule="app"\n'


class CheckSchemaTests(unittest.TestCase):
    def test_defaults(self):
        data = parse(HEADER + CHECK)["checks"][0]
        self.assertTrue(data["required"])
        self.assertEqual(data["status"], 200)
        self.assertEqual(data["path"], "/health")

    def test_invalid(self):
        for change in ['url="https://example.org"', 'command="curl"', 'timeout=0', 'timeout=true',
                       'timeout=31', 'path="//host"', 'path="/../secrets"', 'path="/?secret"',
                       'status=500', 'required="yes"', 'function="x()"', CHECK]:
            with self.subTest(change=change), self.assertRaises(InvalidInput):
                parse(HEADER + CHECK + change)

    def test_sources(self):
        for path in ["../outside.py", ".env", "/x.py", "x.sh", ".ghost/test.py", "secrets.py"]:
            with self.subTest(path=path), self.assertRaises(InvalidInput):
                parse(HEADER + f'files=["{path}"]\n' + CHECK)

    def test_unknown(self):
        for doc in [HEADER, HEADER + CHECK.replace("wsgi_http", "shell"), "schema_version=2\n" + CHECK]:
            with self.assertRaises(InvalidInput):
                parse(doc)

    def test_link(self):
        with tempfile.TemporaryDirectory() as d, project(d) as root:
            p = Path(d)
            (p/"ghost.verify.toml").write_text(HEADER + 'files=["app.py"]\n' + CHECK)
            (p/"app.py").symlink_to(p/".env")
            with self.assertRaises(InvalidInput):
                snapshot(root)

    def test_postgresql_target_is_explicit(self):
        pg = HEADER + '[[health_checks]]\nid="pg"\ntype="django_postgresql"\nsettings="config.settings"\n'
        self.assertEqual(parse(pg+'database="postgres"')["checks"][0]["port"], 5432)
        for bad in ["", 'database="x:y"', 'database="x"\nport=0', 'database="x"\nport=true',
                    'database="x"\nhost="other"', 'database="x"\npassword="do_not_report"']:
            with self.subTest(bad=bad), self.assertRaises(InvalidInput):
                parse(pg + bad)
