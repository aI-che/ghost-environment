import tempfile
import unittest
from pathlib import Path

from ghost_env.policy import Blocked
from ghost_env.scan import project, directory
from ghost_env.state import load, locked, commit, tree_digest


class StateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.store = self.path / ".ghost"

    def test_busy(self):
        with project(str(self.path)) as root, project(str(self.path)) as other:
            with locked(root, True), self.assertRaisesRegex(Blocked, "busy"):
                with locked(other, True):
                    self.fail()
            with locked(other, True):
                self.assertEqual(load(other)["history"], [])

    def test_atomic(self):
        with project(str(self.path)) as root:
            data = load(root)
            self.store.mkdir(mode=0o700)
            with directory(root, ".ghost") as store:
                data["pending"] = "a" * 32
                commit(root, store, data, "running")
                self.assertEqual(load(root), data)
                data["pending"] = "../../other"
                with self.assertRaises(Blocked):
                    commit(root, store, data, "running")
                self.assertEqual(load(root)["pending"], "a" * 32)

    def test_unowned(self):
        self.store.mkdir(mode=0o700)
        with project(str(self.path)) as root, self.assertRaises(Blocked):
            load(root)
        self.assertFalse(list(self.store.iterdir()))

    def test_tree(self):
        with project(str(self.path)) as fd:
            p = self.path / "entry"
            p.write_text("old")
            previous = tree_digest(fd)
            p.write_text("new")
            self.assertNotEqual(tree_digest(fd), previous)
            self.store.symlink_to(self.path)
            with self.assertRaises(Blocked):
                tree_digest(fd)
