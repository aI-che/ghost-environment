import unittest

from ghost_env.requirements import analyze
from ghost_env.scan import InvalidInput


class AnalysisTests(unittest.TestCase):
    def parse(self, text):
        return analyze({"requirements.txt": text}, set())

    def test_numeric_bounds(self):
        for spec, version, status in [
            ("==1.0", "1", "match"), (">=2,<3", "2", "match"),
            (">=2,<3", "3", "mismatch"), (">2,<=2", "3", "conflict"),
            ("==2,==3", None, "conflict"), ("<=2,>=2", "2", "match"),
            (">2", "2.0", "mismatch"), ("", "1.0a1", "unresolved"),
        ]:
            with self.subTest(spec=spec):
                self.assertEqual(self.parse("a" + spec).packages["a"].status(version), status)

    def test_sources(self):
        a = analyze({"requirements-dev.txt": "foo.bar==2",
                     "pyproject.toml": '[project]\ndependencies=["Foo_bar>=3"]'}, set())
        self.assertEqual(a.packages["foo-bar"].status(None), "conflict")
        self.assertEqual([e["scope"] for e in a.packages["foo-bar"].evidence], ["runtime", "dev"])

    def test_runtime(self):
        a = analyze({".python-version": "3.12"}, set())
        self.assertEqual(a.python.status("3.12.99"), "match")
        self.assertEqual(a.python.status("3.13.0"), "mismatch")

    def test_hash(self):
        h = "f" * 64
        a = self.parse("Demo==1 --hash=sha256:" + h + " # ok")
        self.assertEqual(a.packages["demo"].evidence[0]["sha256"], [h])

    def test_unsupported(self):
        for line in ["-r secrets.txt", "a[b]", "a;python_version<'3'", "a @ https://x",
                     "a~=1.2", "a!=2", "a==1rc2", "a==1 --hash=bad", "-e ."]:
            with self.subTest(line=line):
                a = self.parse(line)
                self.assertFalse(a.packages)
                self.assertIn("unsupported:requirements.txt:1", a.issues)

    def test_schema(self):
        for v in ["true", "2", "'1'"]:
            with self.assertRaisesRegex(InvalidInput, "unsupported_schema"):
                analyze({"ghost.toml": "schema_version=" + v}, set())
