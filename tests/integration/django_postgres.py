"""Opt-in real database test. Only run with trusted binaries and the bundled fixture."""
import argparse
import json
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "examples/django_postgres"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(bin_dir, wheels, base, mixed=False):
    project = base / "app"
    socket_dir = base / "socket"
    socket_dir.mkdir(mode=0o700)
    data = base / "data"
    env = {"PATH": "/usr/bin:/bin", "HOME": str(base), "LANG": "C.UTF-8"}
    (project / "config").mkdir(parents=True)
    for name in ("manage.py", "requirements.txt", "ghost.verify.toml", "config/__init__.py",
                 "config/settings.py", "config/urls.py", "config/wsgi.py"):
        shutil.copyfile(SAMPLE / name, project / name)
    (project / "config/endpoint.py").write_text(f"SOCKET_DIR = {str(socket_dir)!r}\n")
    (project / "wheelhouse").mkdir()
    for file in wheels.glob("*.whl"):
        if file.is_file() and not file.is_symlink():
            shutil.copyfile(file, project / "wheelhouse" / file.name)

    def ghost(command, *options, expected=0):
        result = subprocess.run([ROOT / "ghost", command, "--json", *options], cwd=project,
                                capture_output=True, timeout=150)
        report = json.loads(result.stdout)
        print(command, result.returncode, report.get("action", ""),
              [(c["id"], c["state"], c.get("reason")) for c in report.get("checks", [])],
              flush=True)
        require(result.returncode == report["exit_code"] == expected, report)
        return report

    def pg(command, *args):
        subprocess.run([bin_dir / command, "-D", data, *args], cwd=base, env=env,
                       stdout=subprocess.DEVNULL, check=True, timeout=45)

    @contextmanager
    def server():
        try:
            pg("pg_ctl", "-l", base / "postgres.log", "-w", "-t", "30", "start")
            yield
        finally:
            if (data / "postmaster.pid").exists():
                pg("pg_ctl", "-w", "-m", "fast", "-t", "30", "stop")
            require(not (data / "postmaster.pid").exists()
                    and not (socket_dir / ".s.PGSQL.5432").exists(), "cluster still active")

    start = time.monotonic()
    discovery = ghost("capture")["discovery"]
    require({"Django", "PostgreSQL"} <= {f["kind"] for f in discovery["findings"]}, discovery)
    require(any(c["argv"] == ["python", "manage.py", "runserver"] and c["requires_approval"]
                for c in discovery["commands"]), discovery)
    doctor = ghost("doctor", "--inspect-system", expected=4)
    require(any(e["name"] == "libpq.so.5" and e.get("observed") == "file_present"
                for e in doctor["signals"]["evidence"]), "libpq not detected")
    service = ghost("explain", "--only", "service:PostgreSQL")["requirements"][0]
    require(service["confidence"] == "declared" and "service_not_verified" in service["uncertainties"],
            service)
    require(not (project / ".ghost").exists(), "discovery wrote state")
    plan = ghost("restore", "--offline", "--dry-run")
    require(plan["action"] == "install" and len(plan["wheels"]) == 5, plan)
    current = ghost("restore", "--offline", "--approve", plan["plan_id"])["current"]
    repeated = ghost("restore", "--offline")
    require(repeated["action"] == "noop" and repeated["current"] == current, "restore repeated")
    journal = project / ".ghost/state.json"
    before = journal.read_bytes()
    pg("initdb", "--auth-local=peer", "--auth-host=reject", "--no-locale", "--encoding=UTF8")
    with (data / "postgresql.conf").open("a") as config:
        config.write(f"\nlisten_addresses = ''\nunix_socket_directories = '{socket_dir}'\n"
                     "unix_socket_permissions = 0700\nport = 5432\njit = off\n")

    def verify(up):
        preview = ghost("verify", "--dry-run")
        require(not preview["ready"] and [c["id"] for c in preview["checks"]]
                == ["driver", "django", "database_http"], preview)
        report = ghost("verify", "--approve", preview["plan_id"], expected=0 if up else 6)
        require(report["ready"] is up, report)
        require([c["state"] for c in report["checks"]] ==
                ["passed", "passed", "passed" if up else "failed"], report)
        if not up:
            require(report["checks"][-1]["reason"] == "unexpected_http_response", report)
        require(ghost("status")["current"] == current and journal.read_bytes() == before,
                "selected environment changed")

    if mixed:
        frontend = project / "frontend"
        shutil.copytree(ROOT / "examples/npm", frontend, ignore=shutil.ignore_patterns(
            ".ghost*", ".env*", "node_modules"))
        config = project / "ghost.verify.toml"
        pg_test = ('[[health_checks]]\nid="db"\ntype="django_postgresql"\n'
                   'settings="config.settings"\ndatabase="postgres"\n\n')
        head, marker, http = config.read_text().rpartition("[[health_checks]]")
        require(marker and "database_http" in http, "missing WSGI check")
        config.write_text(head + pg_test + marker + http)
        proposed = ghost("restore", "--mixed", "--dry-run")
        require(proposed["python"] == current and proposed["component"] == "frontend", proposed)
        ghost("restore", "--mixed", "--approve", proposed["plan_id"])
        require(ghost("restore", "--mixed")["action"] == "noop", "npm reinstalled")
        npm_state = (project / ".ghost-npm/state.json").read_bytes()

        def combined(reason=None):
            preview = ghost("verify", "--mixed", "--dry-run")
            require(preview["unverified_services"] == ["PostgreSQL"], preview)
            result = ghost("verify", "--mixed", "--approve", preview["plan_id"],
                           expected=6 if reason else 0)
            py_checks = result["python"]["checks"]
            require(result["ready"] == (reason is None), result)
            require(result["check"]["state"] == ("skipped" if reason else "passed"), result)
            if reason:
                require(py_checks[2]["reason"] == reason, result)
            else:
                require(not result["unverified_services"] and len(py_checks) == 4 and
                        all(c["state"] == "passed" for c in py_checks), result)
            require(journal.read_bytes() == before and
                    (project / ".ghost-npm/state.json").read_bytes() == npm_state, "changed selection")
            print("Mixed check", reason or "PASS", flush=True)

        with server():
            combined()
            print(f"Mixed success after {time.monotonic() - start:.2f}s", flush=True)
            for filename in ("db.js", "db-client.cjs", "db-client.mjs"):
                other = frontend / filename
                other.write_text("import pg from 'pg';\n" if filename.endswith(".mjs")
                                 else "const pg = require('pg');\n")
                plan = ghost("verify", "--mixed", "--dry-run")
                partial = ghost("verify", "--mixed", "--approve", plan["plan_id"], expected=4)
                require(not partial["ready"] and partial["python"]["ready"] and
                        partial["unverified_services"] == ["PostgreSQL"] and
                        "unverified_postgresql_origin" in partial["issues"], partial)
                print("Mixed check separate Node PostgreSQL blocked", filename, flush=True)
                other.unlink()
            original = config.read_text()
            config.write_text(original.replace('database="postgres"', 'database="other"'))
            combined("wrong_database")
            config.write_text(original)
            socket_file = socket_dir / ".s.PGSQL.5432"
            socket_file.chmod(0)
            try:
                combined("database_access_denied")
            finally:
                socket_file.chmod(0o700)
        combined("socket_missing")
        with server():
            combined()
        undo = ghost("rollback", "--npm", "--dry-run")
        ghost("rollback", "--npm", "--approve", undo["plan_id"])
        require(journal.read_bytes() == before, "npm rollback touched Python")
    else:
        with server():
            verify(True)
            print(f"First successful check after {time.monotonic() - start:.2f}s", flush=True)
        verify(False)
        with server():
            verify(True)
    rollback = ghost("rollback", "--dry-run")
    require(ghost("rollback", "--approve", rollback["plan_id"])["current"] is None, "rollback")
    require(ghost("verify", "--dry-run", expected=4)["error"] == "no_active_environment", "selection")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", type=Path, required=True)
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--mixed", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ghost-pg-", dir="/tmp") as work:
        run(args.pg_bin.resolve(), args.wheelhouse.resolve(), Path(work), args.mixed)
    print("PASS: temporary project and cluster removed")
