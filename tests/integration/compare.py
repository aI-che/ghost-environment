"""Compare local demo setup with explicit commands and a preloaded Docker runtime."""
import argparse
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
NODE = Path.home()/".nvm/versions/node/v24.20.0"
UV = Path.home()/".local/bin/uv"
SCRIPT = """set -eu
cp -r "$TOOLS/sample/." .
"$TOOLS/uv" pip install --python "$TOOLS/bin/python3.12" --target local --offline --no-config --no-cache --no-python-downloads --no-index --only-binary :all: --no-deps --require-hashes --find-links wheelhouse -r requirements.txt -q
"$TOOLS/bin/node" "$TOOLS/npm/bin/npm-cli.js" ci --offline --ignore-scripts --no-bin-links --no-audit --no-fund --no-update-notifier --cache ./cache --userconfig /dev/null --globalconfig ./empty --silent
PYTHONPATH=local "$TOOLS/bin/python3.12" -BS -c 'import smoke; assert smoke.check()'
"$TOOLS/bin/node" -e 'if(require("./ghost.check.cjs")()!==true) process.exit(1)'
"""


def prepare(tools):
    (tools/"bin").mkdir()
    shutil.copy("/usr/bin/python3.12", tools/"bin")
    shutil.copy(NODE/"bin/node", tools/"bin")
    shutil.copy(UV, tools)
    shutil.copy("/lib/x86_64-linux-gnu/libexpat.so.1", tools)
    shutil.copytree(NODE/"lib/node_modules/npm", tools/"npm",
                    ignore=shutil.ignore_patterns(".npmrc", ".env*", ".git"))
    shutil.copytree("/usr/lib/python3.12", tools/"lib/python3.12",
                    ignore=shutil.ignore_patterns("__pycache__", "site-packages", "dist-packages"))
    sample = tools/"sample"
    for folder, pattern in [("examples/restore", "requirements.txt"), ("examples/restore", "wheelhouse/*.whl"),
                            ("docs/examples/verify", "smoke.py"), ("docs/examples/verify", "ghost.verify.toml"),
                            ("examples/npm", "package*.json"), ("examples/npm", "ghost.check.cjs"),
                            ("examples/npm", "vendor/*.tgz")]:
        base = ROOT / folder
        for file in base.glob(pattern):
            dest = sample / file.relative_to(base)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, dest)
    tools.chmod(0o755)


def measure(mode, tools, work, devbox=None):
    if mode == "ghost":
        shutil.copytree(tools/"sample", work, dirs_exist_ok=True)
    if mode == "devbox":
        (work/"commands.sh").write_text("export TOOLS=" + str(tools) + "\n" + SCRIPT)
        (work/"devbox.json").write_text(json.dumps({"packages": [], "shell": {
            "scripts": {"check": "/bin/sh commands.sh"}}}))
    start = time.monotonic()
    if mode == "manual":
        subprocess.run(["/bin/sh", "-c", SCRIPT], cwd=work, check=True, timeout=60,
                       env=dict(PATH="/usr/bin:/bin", HOME=str(work), TOOLS=str(tools)))
    elif mode == "devbox":
        subprocess.run([devbox, "run", "check"], cwd=work, check=True, timeout=150,
                       env=dict(PATH=os.environ["PATH"], HOME=str(work), DEVBOX_NO_ANALYTICS="1",
                                DEVBOX_NO_TELEMETRY="1", USER=os.environ.get("USER", "tester")),
                       stdout=subprocess.DEVNULL)
    elif mode == "docker":
        subprocess.run(["docker","run","--rm","--pull=never","--network=none","--read-only",
                        "--cap-drop=ALL","--security-opt=no-new-privileges","--user=65532:65532",
                        "--tmpfs=/tmp:rw,nosuid,nodev,size=256m,mode=1777","--workdir=/tmp",
                        "--mount",f"type=bind,src={tools},dst=/bench,readonly",
                        "-e","TOOLS=/bench","-e","LD_LIBRARY_PATH=/bench","-e","HOME=/tmp","--entrypoint=/bin/sh","postgres:16.16",
                        "-c",SCRIPT], check=True, timeout=60)
    else:
        approval = []
        for step in ["python","npm","verify",None]:
            r = subprocess.run([ROOT/"ghost","setup","--offline","--json",*approval],
                               cwd=work, capture_output=True, timeout=60)
            result = json.loads(r.stdout)
            if step is None:
                if r.returncode or not result["ready"]:
                    raise RuntimeError("verification failed")
            elif r.returncode != 5 or result["step"] != step:
                raise RuntimeError("unexpected setup plan")
            else:
                approval = ["--approve", result["plan_id"]]
    return round(time.monotonic()-start, 3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--docker", action="store_true")
    parser.add_argument("--devbox", type=Path, help="Local Devbox CLI or offline wrapper")
    args = parser.parse_args()
    samples = {"manual": [], "ghost": []}
    if args.docker:
        samples["docker"] = []
    if args.devbox:
        args.devbox = args.devbox.resolve(strict=True)
        samples["devbox"] = []
    with tempfile.TemporaryDirectory() as tmp:
        tools = Path(tmp)
        prepare(tools)
        for i in range(5):
            modes = list(samples)
            for mode in modes[i%len(modes):] + modes[:i%len(modes)]:
                with tempfile.TemporaryDirectory() as work:
                    samples[mode].append(measure(mode, tools, Path(work), args.devbox))
    print(json.dumps(dict(seconds=samples, median={k:statistics.median(v) for k,v in samples.items()}),indent=2))
