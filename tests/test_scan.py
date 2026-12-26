import os
import tempfile
import unittest
from pathlib import Path

from ghost_env.scan import InvalidInput, LIMIT, inputs, project


class ScannerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "p"
        self.root.mkdir()
        self.req = self.root / "requirements.txt"

    def scan(self):
        with project(str(self.root)) as fd:
            return inputs(fd)

    def test_allowlist(self):
        for key in [".env", ".env.example", "setup.py", ".npmrc", "secrets.txt"]:
            (self.root / key).write_bytes(b"\xff")
        self.req.write_text("demo==1")
        self.assertEqual(self.scan(), ({"requirements.txt": "demo==1"}, {"legacy_metadata"}))

    def test_link(self):
        self.req.symlink_to(self.base / "missing")
        with self.assertRaisesRegex(InvalidInput, "unsafe_file"):
            self.scan()

    def test_hardlink(self):
        other = self.base / "secret"
        other.write_text("private")
        os.link(other, self.req)
        with self.assertRaises(InvalidInput):
            self.scan()

    def test_fifo(self):
        os.mkfifo(self.req)
        with self.assertRaises(InvalidInput):
            self.scan()

    def test_limits(self):
        self.req.write_bytes(b"a" * (LIMIT + 1))
        with self.assertRaisesRegex(InvalidInput, "file_too_large"):
            self.scan()

    def test_unsafe_paths(self):
        alias = self.base / "alias"
        alias.symlink_to(self.root)
        for path in [alias, self.root / "..", Path("/")]:
            with self.subTest(path=path), self.assertRaises((InvalidInput, OSError)):
                with project(str(path)):
                    self.fail()
