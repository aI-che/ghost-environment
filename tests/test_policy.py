import tempfile
import unittest
from pathlib import Path

from ghost_env.policy import Blocked, pins, wheels
from ghost_env.scan import InvalidInput, project
from wheel_fixture import fixture


class PolicyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.wheel = fixture(self.path)

    def plan(self):
        with project(str(self.path)) as root:
            required, _ = pins(root)
            return wheels(root, required)

    def test_valid(self):
        self.assertEqual(self.plan()[0].name, "demo")
        self.assertFalse((self.path / ".ghost").exists())

    def test_integrity(self):
        self.wheel.write_bytes(b"broken")
        with self.assertRaisesRegex(Blocked, "hash_mismatch"):
            self.plan()

    def test_links(self):
        self.wheel.unlink()
        self.wheel.symlink_to(self.path / "requirements.txt")
        with self.assertRaisesRegex(Blocked, "unsafe_wheel"):
            self.plan()

    def test_reject_unsafe(self):
        for name in ["../escape", "sitecustomize.py", "x.pth", "/tmp/file", "native.so", "demo.data/a"]:
            with self.subTest(name=name), self.assertRaisesRegex(Blocked, "unsafe_wheel_entry"):
                fixture(self.path, extra={name: "pass"})
                self.plan()

    def test_runtime(self):
        (self.path / ".python-version").write_text("3.10")
        with self.assertRaisesRegex(Blocked, "python_version"):
            self.plan()

    def test_pins(self):
        for spec in ["demo==1.0", "demo>=1", "-r other", "--index-url https://example.invalid"]:
            with self.subTest(spec=spec), self.assertRaises((Blocked, InvalidInput)):
                (self.path / "requirements.txt").write_text(spec)
                self.plan()
