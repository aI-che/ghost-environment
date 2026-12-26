"""Measure only synthetic sample trees, never auto-approve user repositories."""
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]


def snapshot(project):
    return {str(p.relative_to(project)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in project.rglob("*") if p.is_file() and
            p.relative_to(project).parts[0] not in (".ghost", ".ghost-npm")}


def measure(project):
    for folder, pattern in [("examples/restore", "requirements.txt"), ("examples/restore", "wheelhouse/*.whl"),
                            ("docs/examples/verify", "smoke.py"), ("docs/examples/verify", "ghost.verify.toml"),
                            ("examples/npm", "package*.json"), ("examples/npm", "ghost.check.cjs"),
                            ("examples/npm", "vendor/*.tgz")]:
        base = ROOT / folder
        for file in base.glob(pattern):
            dest = project / file.relative_to(base)
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(file, dest)
    for name in (".venv", "node_modules"):
        (project / name).mkdir()
        (project / name / "keep").write_text("user")
    before = snapshot(project)
    def cli(*args, expected=0):
        result = subprocess.run([ROOT / "ghost", *args, "--json"], cwd=project,
                                capture_output=True, timeout=30)
        parsed = json.loads(result.stdout)
        if result.returncode != expected:
            raise RuntimeError((args[0], result.returncode, parsed.get("error")))
        return parsed

    def approve(*args, expected=0):
        proposal = cli(*args, "--dry-run")
        if proposal.get("action") == "noop":
            return cli(*args)
        return cli(*args, "--approve", proposal["plan_id"], expected=expected)

    durations = []
    for _ in range(2):
        start = time.monotonic()
        cli("capture")
        approve("restore", "--offline")
        approve("restore", "--mixed", "--offline")
        if not approve("verify", "--mixed")["ready"]:
            raise RuntimeError("missing positive result")
        durations.append(round(time.monotonic()-start, 3))
    changes = int(before != snapshot(project))
    script = project / "ghost.check.cjs"
    script.write_text("module.exports = () => false")
    before = snapshot(project)
    negative = approve("verify", "--mixed", expected=6)
    return dict(first=durations[0], repeat=durations[1], false_ready=int(negative["ready"]),
                changed=changes + int(before != snapshot(project)))


if __name__ == "__main__":
    rows = []
    for _ in range(5):
        with tempfile.TemporaryDirectory() as temp:
            rows.append(measure(Path(temp)))
    result = dict(samples=rows, automatic_approvals={"first": 3, "repeat": 1, "negative": 1},
                  manual_corrections=0, first_median=statistics.median(r["first"] for r in rows),
                  repeat_median=statistics.median(r["repeat"] for r in rows))
    print(json.dumps(result, indent=2))
    if any(r["false_ready"] or r["changed"] for r in rows):
        raise SystemExit(1)
