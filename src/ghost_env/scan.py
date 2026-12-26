"""Bounded, descriptor-relative reads on Linux. Never import target code."""
import os
import re
import stat
from contextlib import ExitStack, contextmanager
from pathlib import Path

LIMIT = 256 * 1024
FLAGS = os.O_CLOEXEC | os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK
MAX_ENTRIES = 8192


class InvalidInput(Exception):
    """Only fixed, non-sensitive diagnostics may reach the CLI."""


@contextmanager
def directory(root: int, *parts: str):
    with ExitStack() as stack:
        for part in parts:
            if part in ("", ".", "..") or "/" in part:
                raise InvalidInput("unsafe_path")
            root = os.open(part, FLAGS | os.O_DIRECTORY, dir_fd=root)
            stack.callback(os.close, root)
        yield root


@contextmanager
def project(path: str):
    target = Path(path)
    if ".." in target.parts:
        raise InvalidInput("unsafe_path")
    start = "/" if target.is_absolute() else "."
    fd = os.open(start, FLAGS | os.O_DIRECTORY)
    try:
        with directory(fd, *target.parts[int(target.is_absolute()):]) as root:
            home = os.environ.get("HOME", "")
            root_path = os.readlink(f"/proc/self/fd/{root}")
            if root_path == "/" or root_path == home.rstrip("/") or any(
                part in {".git", ".ssh", ".aws", ".gnupg", ".venv", "node_modules"}
                for part in Path(root_path).parts
            ):
                raise InvalidInput("unsafe_root")
            yield root
    finally:
        os.close(fd)


def names(fd: int) -> set[str]:
    result = set()
    with os.scandir(fd) as entries:
        for i, entry in enumerate(entries):
            if i >= MAX_ENTRIES:
                raise InvalidInput("too_many_entries")
            result.add(entry.name)
    return result


def read(fd: int, name: str, limit: int = LIMIT) -> str:
    if "/" in name or name in ("", ".", ".."):
        raise InvalidInput("unsafe_path")
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise InvalidInput("unsafe_file")
    with os.fdopen(os.open(name, FLAGS, dir_fd=fd), "rb") as stream:
        current = os.fstat(stream.fileno())
        if not os.path.samestat(info, current) or current.st_nlink != 1:
            raise InvalidInput("file_changed")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise InvalidInput("file_too_large")
    return data.decode("utf-8")


def inputs(root: int) -> tuple[dict[str, str], set[str]]:
    entries = names(root)
    allowed = {"pyproject.toml", ".python-version", "requirements.txt",
               "requirements-dev.txt", "requirements-test.txt", "ghost.toml"}
    files = {key: read(root, key) for key in sorted(allowed & entries)}
    warnings = set()
    if any(re.fullmatch(r"requirements.*\.txt", key) for key in entries - allowed):
        warnings.add("other_requirements")
    if entries & {"uv.lock", "poetry.lock", "Pipfile.lock", "ghost.lock"} or any(
        key.startswith("pylock") and key.endswith(".toml") for key in entries
    ):
        warnings.add("lock_not_verified")
    if entries & {"setup.py", "setup.cfg", "Pipfile"}:
        warnings.add("legacy_metadata")
    return files, warnings
