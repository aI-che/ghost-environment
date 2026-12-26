#!/usr/bin/python3 -IBS
"""Build from an exported Git tree in two independent temporary directories."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, timeout=30)


def rebuild(tree):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        with tarfile.open(fileobj=io.BytesIO(tree)) as tar:
            if any(not (m.isdir() or m.isfile()) for m in tar):
                raise ValueError("unexpected source entry")
            tar.extractall(folder, filter="data")
        cmd = ["/usr/bin/python3", "-IBS", "tools/distribute.py", "install", "--bin-dir", tmp]
        plan = json.loads(subprocess.check_output(cmd, cwd=folder, timeout=30))
        subprocess.run(cmd + ["--approve", plan["plan_id"]], cwd=folder, check=True,
                       stdout=subprocess.DEVNULL, timeout=30)
        app = folder/"ghost-env"
        version = subprocess.check_output([app, "--version"], cwd=folder, text=True, timeout=10).strip()
        with zipfile.ZipFile(app) as archive:
            expected = {"__main__.py", "LICENSE"} | {"ghost_env/"+p.name for p in (folder/"src/ghost_env").glob("*.py")}
            if sorted(expected) != sorted(archive.namelist()) or archive.testzip():
                raise ValueError("unexpected release contents")
            for name in expected - {"__main__.py"}:
                if archive.read(name) != (folder/("" if name == "LICENSE" else "src")/name).read_bytes():
                    raise ValueError("source mismatch")
        return version, app.read_bytes()


if __name__ == "__main__":
    rev = git("rev-parse", "--verify", "HEAD").decode().strip()
    tree = git("archive", "--format=tar", rev, "src/ghost_env", "tools/distribute.py", "LICENSE")
    version, payload = rebuild(tree)
    if rebuild(tree) != (version, payload):
        raise SystemExit("Build differs")
    path = ROOT/"dist"/version.split()[-1]/"ghost-env"
    if path.read_bytes() != payload:
        raise SystemExit("Local package differs from exported Git tree")
    print(json.dumps(dict(revision=rev, version=version, builds=2, bytes=len(payload),
                          sha256=hashlib.sha256(payload).hexdigest(), local_match=True), indent=2))
