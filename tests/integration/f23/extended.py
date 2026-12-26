"""Add fixed Node and PostgreSQL test prerequisites to a disposable guest."""
from pathlib import Path
import shutil
import subprocess


def populate(root, repo, cache, verified):
    node = Path.home() / ".nvm/versions/node/v24.20.0"
    dest = root / "home/tester/.nvm/versions/node/v24.20.0"
    (dest / "bin").mkdir(parents=True)
    shutil.copy(verified("node", node / "bin/node"), dest / "bin/node")
    npm = node / "lib/node_modules/npm"
    if any(p.is_symlink() for p in npm.rglob("*")):
        raise SystemExit("Unexpected npm symlink")
    shutil.copytree(npm, dest / "lib/node_modules/npm",
                    ignore=shutil.ignore_patterns(".npmrc", ".env*", ".git"))
    (dest / "bin/npm").symlink_to("../lib/node_modules/npm/bin/npm-cli.js")
    pg = verified("postgres", cache / "pg.deb")
    subprocess.run(["dpkg-deb", "-x", pg, root / "opt/pg"], check=True)
    lib = Path("usr/lib/x86_64-linux-gnu/libpq.so.5")
    if not (root / lib).is_symlink() and not (root / lib).exists():
        shutil.copy(verified("pq", Path("/") / lib), root / lib)
    (root / "opt/wheels").mkdir()
    for line in (repo / "examples/django_postgres/requirements.txt").read_text().splitlines():
        pkg, version = line.split()[0].split("==")
        wheel = cache / "wheels" / f"{pkg.replace('-', '_')}-{version}-py3-none-any.whl"
        if not wheel.is_file() or wheel.is_symlink():
            raise SystemExit("Missing local wheel")
        shutil.copy(wheel, root / "opt/wheels")
    for pattern in ("tests/integration/npm/*.py", "tests/integration/django_postgres.py",
                    "examples/npm/package*.json", "examples/npm/ghost.check.cjs", "examples/npm/vendor/*.tgz",
                    "examples/django_postgres/config/*.py", "examples/django_postgres/manage.py",
                    "examples/django_postgres/requirements.txt", "examples/django_postgres/ghost.verify.toml"):
        for source in repo.glob(pattern):
            if not source.is_file() or source.is_symlink():
                raise SystemExit("Invalid sample")
            target = root / "opt/ghost" / source.relative_to(repo)
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy(source, target)
    (root / "ghost-extended").touch()
