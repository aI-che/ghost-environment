"""Install only staged, verified wheels in a freshly created environment."""
import os
import pwd
import signal
import stat
import subprocess
import sys
from pathlib import Path
from email.parser import BytesHeaderParser

from .policy import Blocked, Wheel, blob, digest, PYTHON
from .requirements import normalize
from .scan import directory, project
from .state import tree_digest


def uv_binary(root: int) -> Path:
    home = Path(pwd.getpwuid(os.geteuid()).pw_dir)
    repo = Path(os.readlink(f"/proc/self/fd/{root}"))
    for path in (Path("/usr/bin/uv"), Path("/usr/local/bin/uv"), home / ".local/bin/uv"):
        if not path.exists() or path.resolve().is_relative_to(repo):
            continue
        info = path.lstat()
        if (stat.S_ISREG(info.st_mode) and info.st_uid in (0, os.geteuid())
                and not info.st_mode & 0o022 and os.access(path, os.X_OK)):
            return path
    raise Blocked("trusted_uv_missing")


def run(argv: list, cwd: Path, reason: str, timeout: int = 120, *, lock_fd=None):
    env = {"PATH": "/usr/bin:/bin", "HOME": str(cwd), "TMPDIR": str(cwd),
           "UV_OFFLINE": "1", "UV_NO_CONFIG": "1", "UV_NO_CACHE": "1",
           "UV_PYTHON_DOWNLOADS": "never", "PYTHONDONTWRITEBYTECODE": "1"}
    process = subprocess.Popen(argv, env=env, cwd=cwd, start_new_session=True,
                               pass_fds=() if lock_fd is None else (lock_fd,),
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    try:
        status = process.wait(timeout=timeout)
    except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
        raise Blocked("interrupted_or_timeout", 7) from exc
    if status:
        raise Blocked(reason, 6 if reason == "dependencies_failed" else 1)


def verify(env: Path, packages: list[Wheel]) -> str:
    site = env / "lib" / ("python" + ".".join(PYTHON.split(".")[:2])) / "site-packages"
    actual = []
    for path in site.glob("*.dist-info/METADATA"):
        with path.open("rb") as f:
            header = BytesHeaderParser().parse(f)
        actual.append((normalize(header.get("Name", "")), header.get("Version", "")))
    if sorted(actual) != sorted((w.name, w.version) for w in packages):
        raise Blocked("installed_set_mismatch", 6)
    with project(str(env)) as fd:
        return tree_digest(fd)


def install(root: int, run_dir: Path, packages: list[Wheel], uv: Path) -> str:
    staged = run_dir / "wheels"
    staged.mkdir(mode=0o700)
    with directory(root, "wheelhouse") as store:
        for wheel in packages:
            data = blob(store, wheel.filename)
            if digest(data) != wheel.sha256:
                raise Blocked("wheel_changed", 8)
            with (staged / wheel.filename).open("xb") as f:
                f.write(data)
    req = run_dir / "requirements.txt"
    with req.open("x") as f:
        for wheel in packages:
            f.write(f"{wheel.name}=={wheel.version} --hash=sha256:{wheel.sha256}\n")
    env = run_dir / "venv"
    run([sys.executable, "-IBS", "-m", "venv", "--without-pip", "--copies", env],
        run_dir, "venv_failed", lock_fd=root)
    common = ["--python", env / "bin/python", "--offline", "--no-config",
              "--no-cache", "--no-python-downloads"]
    run([uv, "pip", "install", *common, "--no-index", "--only-binary", ":all:",
         "--link-mode", "copy", "--no-deps", "--require-hashes",
         "--find-links", staged, "-r", req], run_dir, "installation_failed", lock_fd=root)
    run([uv, "pip", "check", *common], run_dir, "dependencies_failed", lock_fd=root)
    return verify(env, packages)
