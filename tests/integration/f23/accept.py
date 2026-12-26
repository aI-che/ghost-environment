"""Run only inside the disposable, offline F2.3 VM as the test user."""
import errno
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests"))
from wheel_fixture import fixture

VOLUME = Path("/mnt/f23")


def check(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def cli(project, *args, code=0):
    result = subprocess.run([ROOT / "ghost", *args, "--json"], cwd=project,
                            capture_output=True, timeout=30)
    check(result.returncode == code, (args, result))
    return json.loads(result.stdout)


def approved(project, command):
    plan = cli(project, command, "--dry-run")
    return cli(project, command, "--approve", plan["plan_id"])


def selected(project, old):
    check(cli(project, "status")["current"] == old, "selection changed")
    subprocess.run([project / old, "-IB", "-c", "import demo; assert demo.VERSION == '1.0'"],
                   cwd=project, timeout=10, check=True)
    check((project / ".venv/keep").read_text() == "user", "user files changed")


def stop_venv(proc):
    children = Path(f"/proc/{proc.pid}/task/{proc.pid}/children")
    deadline = time.monotonic() + 10
    while proc.poll() is None and time.monotonic() < deadline:
        for pid in children.read_text().split():
            child = Path("/proc", pid)
            if b"venv" in (child / "cmdline").read_bytes().split(b"\0"):
                os.kill(int(pid), signal.SIGSTOP)
                while time.monotonic() < deadline:
                    if (child / "stat").read_text().split()[2] == "T":
                        return int(pid)
                    time.sleep(0.001)
        time.sleep(0.001)
    raise RuntimeError("venv process not observed")


def fill(project):
    with (project / "pressure").open("xb") as f:
        try:
            os.posix_fallocate(f.fileno(), 0, 129 * 1024**2)
        except OSError as exc:
            check(exc.errno == errno.ENOSPC, exc)
        # A failed fallocate may roll back its reservations.
        free = os.statvfs(project)
        if free.f_bavail:
            os.posix_fallocate(f.fileno(), 0, free.f_bavail * free.f_frsize)
        try:
            os.pwrite(f.fileno(), b"x", 130 * 1024**2)
        except OSError as exc:
            check(exc.errno == errno.ENOSPC, exc)
        else:
            raise RuntimeError("expected ENOSPC")
    check(os.statvfs(project).f_bavail == 0, "volume not full")


def fault(project, mode, old):
    token = cli(project, "restore", "--dry-run")["plan_id"]
    args = ["restore", "--approve", token]
    with subprocess.Popen([ROOT / "ghost", *args, "--json"], cwd=project,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        child = stop_venv(proc)
        pidfd = os.pidfd_open(child)
        try:
            check(cli(project, *args, code=7)["error"] == "project_busy", "race")
            if mode == "disk":
                fill(project)
                check(cli(project, "restore", "--dry-run", code=7)["error"] == "project_busy",
                      "missing lock during pressure")
            else:
                proc.send_signal(mode)
            if mode == signal.SIGINT:
                check(proc.wait(timeout=10) == 7, "SIGINT")
            if mode == signal.SIGKILL:
                check(proc.wait(timeout=10) == -9, "SIGKILL")
                check(cli(project, "status", code=7)["error"] == "project_busy", "lost child lock")
        finally:
            try:
                if mode != signal.SIGINT:
                    os.kill(child, signal.SIGCONT)
                check(select.select([pidfd], [], [], 15)[0], "venv child did not exit")
            finally:
                os.close(pidfd)
        out, err = proc.communicate(timeout=20)
        if mode == "disk":
            check(proc.returncode == 7, (out, err))
            (project / "pressure").unlink()
    if mode != signal.SIGINT:
        status = cli(project, "status", code=7)
        check(status["pending"] and status["current"] == old, status)
        cli(project, "restore", "--dry-run", code=7)
        check(approved(project, "recover")["current"] == old, "recovery")
    selected(project, old)
    print("PASS", mode.name if mode != "disk" else "ENOSPC", "race + previous interpreter",
          "+ recover" if mode != signal.SIGINT else "+ automatic cleanup")


def run(project):
    (project / ".venv").mkdir()
    (project / ".venv/keep").write_text("user")
    fixture(project)
    old = approved(project, "restore")["current"]
    selected(project, old)
    state = project / ".ghost/state.json"
    stamp = state.stat().st_mtime_ns
    check(cli(project, "restore")["action"] == "noop" and state.stat().st_mtime_ns == stamp, "noop")
    print("PASS offline restore + noop")
    fixture(project, "2.0")
    for mode in (signal.SIGINT, signal.SIGKILL, "disk"):
        fault(project, mode, old)
    new = approved(project, "restore")["current"]
    check(new != old, "upgrade")
    subprocess.run([project / new, "-IB", "-c", "import demo; assert demo.VERSION == '2.0'"],
                   cwd=project, timeout=10, check=True)
    check(approved(project, "rollback")["current"] == old, "rollback")
    selected(project, old)
    print("PASS upgrade + rollback")


if __name__ == "__main__":
    check(os.getuid() != 0 and set(os.listdir("/sys/class/net")) == {"lo"}, "offline VM required")
    check(any(line.startswith("ghost-f23 /mnt/f23 tmpfs ") for line in
              Path("/proc/mounts").read_text().splitlines()), "dedicated tmpfs required")
    stats = os.statvfs(VOLUME)
    check(stats.f_blocks * stats.f_frsize == 128 * 1024**2, "unexpected volume size")
    with tempfile.TemporaryDirectory(dir=VOLUME) as temp:
        run(Path(temp))
