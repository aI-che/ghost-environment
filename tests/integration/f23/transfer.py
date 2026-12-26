"""Build a licensed demo bundle on the host, then verify it in an offline guest."""
import json
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]


def ghost(path, *args):
    return json.loads(subprocess.check_output([ROOT / "ghost", *args, "--json"], cwd=path, timeout=30))


def approved(path, command, *options):
    plan = ghost(path, command, *options, "--dry-run")
    return ghost(path, command, *options, "--approve", plan["plan_id"])


def prepare(destination):
    sys.path.insert(0, str(ROOT / "tests"))
    from wheel_fixture import fixture
    sys.path.insert(0, str(ROOT / "tests/integration/npm"))
    from npm_fixture import fixture as node_fixture
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        fixture(work, dependency="License: MIT",
                extra={"demo-1.0.dist-info/LICENSE": (ROOT / "LICENSE").read_text()})
        node_fixture(work, extra={"LICENSE": (ROOT / "LICENSE").read_text(),
                     "package.json": json.dumps(dict(name="ghostdemo",version="1.0.0",license="MIT"))})
        result = approved(work, "bundle")
        destination.mkdir()
        for name in ("requirements.txt", "package.json", "package-lock.json", "ghost.bundle.zip"):
            shutil.copyfile(work / name, destination / name)
        print("Source artifact", result["sha256"], flush=True)


def receive(source):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for name in ("requirements.txt", "package.json", "package-lock.json", "ghost.bundle.zip"):
            shutil.copyfile(source / name, work / name)
        result = approved(work, "unpack")
        print("Target artifact", result["sha256"], flush=True)
        approved(work, "restore", "--offline")
        (work / "ghost.verify.toml").write_text(
            'schema_version=1\nfiles=["app.py"]\n[[health_checks]]\nid="test"\ntype="python_smoke"\nmodule="app"\n')
        (work / "app.py").write_text("import demo\ndef check(): return demo.VERSION == '1.0'\n")
        if not approved(work, "verify")["ready"]:
            raise RuntimeError("Transferred application not ready")
        approved(work, "restore", "--mixed", "--offline")
        (work / "ghost.check.cjs").write_text('module.exports = () => require("ghostdemo") === "1.0.0"')
        if not approved(work, "verify", "--mixed")["ready"]:
            raise RuntimeError("Mixed transfer failed")
        print("MIXED_TRANSFER_PASS")
        print("TRANSFER_PASS")


if __name__ == "__main__":
    {"prepare": prepare, "receive": receive}[sys.argv[1]](Path(sys.argv[2]))
