import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from wheel_fixture import fixture

CLI = Path(__file__).resolve().parents[1] / "ghost"


class Bundle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "source"
        self.target = Path(temp.name) / "target"
        self.source.mkdir()
        self.target.mkdir()
        fixture(self.source, dependency="License: MIT", extra={
            "demo-1.0.dist-info/LICENSE": "SYNTHETIC NOTICE FOR TESTING ONLY. NOT AN ACTUAL DISTRIBUTION."})
        shutil.copy(self.source / "requirements.txt", self.target)
        (self.source / ".env").write_text("PRIVATE_DO_NOT_COPY")
        self.zip = self.source / "ghost.bundle.zip"

    def cli(self, project, *args, code=0):
        result = subprocess.run([CLI, *args, "--json"], cwd=project, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, code, result)
        self.assertFalse(result.stderr)
        self.assertNotIn(b"PRIVATE_DO_NOT_COPY", result.stdout)
        return json.loads(result.stdout)

    def approved(self, project, action, *options):
        plan = self.cli(project, action, *options, "--dry-run")
        return self.cli(project, action, *options, "--approve", plan["plan_id"])

    def test_transfer(self):
        self.cli(self.source, "bundle", code=5)
        self.assertFalse(self.zip.exists())
        self.approved(self.source, "bundle")
        self.assertNotIn(b"PRIVATE_DO_NOT_COPY", self.zip.read_bytes())
        self.cli(self.source, "bundle", "--dry-run", code=4)
        shutil.copy(self.zip, self.target)
        self.approved(self.target, "unpack")
        self.cli(self.target, "unpack", "--dry-run", code=4)
        plan = self.cli(self.target, "restore", "--offline", "--dry-run")
        result = self.cli(self.target, "restore", "--offline", "--approve", plan["plan_id"])
        subprocess.run([self.target / result["current"], "-IB", "-c",
                        "import demo; assert demo.VERSION == '1.0'"], check=True, cwd=self.target)

    def test_license_missing(self):
        fixture(self.source)
        result = self.cli(self.source, "bundle", "--dry-run", code=4)
        self.assertEqual(result["error"], "bundle_license_review_required")

    def test_changed_target(self):
        self.approved(self.source, "bundle")
        shutil.copy(self.zip, self.target)
        with (self.target / "requirements.txt").open("a") as f:
            f.write("\n")
        self.cli(self.target, "unpack", "--dry-run", code=8)
        self.assertFalse((self.target / "wheelhouse").exists())

    def test_traversal(self):
        with zipfile.ZipFile(self.zip, "w") as z:
            z.writestr("../escape", "x")
        self.cli(self.source, "unpack", "--dry-run", code=8)
        self.assertFalse((self.source.parent / "escape").exists())

    def test_resume_requires_matching_private_tree(self):
        self.approved(self.source, "bundle")
        shutil.copy(self.zip, self.target)
        args = ("unpack", "--resume", "--dry-run")
        self.cli(self.target, *args, code=4)
        store = self.target/"wheelhouse"
        store.mkdir(mode=0o700)
        other = store/"user.txt"
        other.write_text("untouched")
        self.cli(self.target, *args, code=8)
        self.assertEqual(other.read_text(), "untouched")
        other.unlink()
        store.chmod(0o755)
        self.cli(self.target, *args, code=8)
        store.chmod(0o700)
        self.approved(self.target, "unpack", "--resume")
        self.assertEqual(self.cli(self.target, *args)["remaining_bytes"], 0)
        self.cli(self.target, "bundle", "--resume", code=2)

    def test_legacy_and_verified_inventory(self):
        from ghost_env.bundle import encode
        base = self.approved(self.source, "bundle")["manifest"]
        self.assertEqual(base["bundle_version"], 2)
        name, = base["files"]
        metadata = base["files"][name]
        self.assertEqual(metadata["abi"], "py3-none-any")
        self.assertEqual(len(metadata["notices_sha256"]), 1)
        artifacts = {name: (self.source/name).read_bytes()}
        target = self.target/"ghost.bundle.zip"
        metadata["abi"] = "native"
        target.write_bytes(encode(base, artifacts))
        self.cli(self.target, "unpack", "--dry-run", code=8)
        base["bundle_version"] = 1
        del metadata["abi"], metadata["notices_sha256"]
        target.write_bytes(encode(base, artifacts))
        self.assertEqual(self.approved(self.target, "unpack")["inventory"][name]["abi"], "py3-none-any")
