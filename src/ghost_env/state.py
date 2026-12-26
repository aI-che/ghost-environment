"""A project-scoped journal. One atomic record selects the active environment."""
import fcntl
import hashlib
import json
import os
import re
import secrets
import stat
from contextlib import contextmanager

from .policy import Blocked
from .report import canonical
from .scan import FLAGS, directory, names, read, InvalidInput


def identity(fd: int) -> list[int]:
    info = os.fstat(fd)
    return [info.st_dev, info.st_ino]


@contextmanager
def locked(root: int, write: bool):
    try:
        fcntl.flock(root, (fcntl.LOCK_EX if write else fcntl.LOCK_SH) | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        raise Blocked("project_busy", 7) from exc
    try:
        yield
    finally:
        fcntl.flock(root, fcntl.LOCK_UN)


def private(fd: int):
    info = os.fstat(fd)
    if info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise Blocked("untrusted_state_directory", 8)


def valid_id(value) -> bool:
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{32}", value))


def validate(state: dict, root: int):
    def valid_entry(item):
        return (isinstance(item, dict) and set(item) == {"id", "inputs", "tree"}
                and valid_id(item["id"]) and all(isinstance(item[k], str) and
                re.fullmatch("[a-f0-9]{64}", item[k]) for k in ("inputs", "tree")))

    if not (isinstance(state, dict)
            and set(state) == {"schema", "root", "history", "pending", "last"}
            and state["schema"] == 1 and state["root"] == identity(root)
            and isinstance(state["history"], list) and len(state["history"]) <= 256
            and all(valid_entry(x) for x in state["history"])
            and (state["pending"] is None or valid_id(state["pending"]))
            and state["last"] in ("running", "failed", "verified", "rolled_back", "recovered")
            and (state["pending"] is not None) == (state["last"] == "running")):
        raise Blocked("invalid_state", 7)


def load(root: int, folder=".ghost") -> dict:
    if folder not in names(root):
        return dict(schema=1, root=identity(root), history=[], pending=None, last=None)
    try:
        with directory(root, folder) as store:
            private(store)
            state = json.loads(read(store, "state.json"))
            validate(state, root)
            return state
    except (InvalidInput, OSError, ValueError, RecursionError) as exc:
        raise Blocked("unrecognized_or_damaged_state", 7) from exc


def atomic(fd: int, filename: str, data: dict):
    tmp = ".txn-" + secrets.token_hex(16)
    with os.fdopen(os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd), "w") as f:
        f.write(canonical(data) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, filename, src_dir_fd=fd, dst_dir_fd=fd)
    os.fsync(fd)


def commit(root: int, store: int, state: dict, event: str, folder=".ghost"):
    with directory(root, folder) as current:
        if identity(store) != identity(current):
            raise Blocked("state_directory_changed", 7)
    state["last"] = event
    validate(state, root)
    atomic(store, "state.json", state)


def tree_digest(fd: int) -> str:
    """Never run a managed interpreter to check its files."""
    h = hashlib.sha256()
    remaining = 512 * 1024**2
    count = 0

    def visit(parent: int, prefix: str, depth: int):
        nonlocal count, remaining
        if depth > 40:
            raise Blocked("tree_depth", 8)
        for name in sorted(names(parent)):
            count += 1
            if count > 32768:
                raise Blocked("tree_size", 8)
            path = prefix + name
            info = os.stat(name, dir_fd=parent, follow_symlinks=False)
            h.update(canonical([path, info.st_mode]).encode() + b"\0")
            if stat.S_ISDIR(info.st_mode):
                with directory(parent, name) as child:
                    visit(child, path + "/", depth + 1)
            elif stat.S_ISLNK(info.st_mode) and path == "lib64" and os.readlink(
                name, dir_fd=parent
            ) == "lib":
                continue
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                with os.fdopen(os.open(name, FLAGS, dir_fd=parent), "rb") as f:
                    checksum = hashlib.sha256()
                    while chunk := f.read(131072):
                        remaining -= len(chunk)
                        if remaining < 0:
                            raise Blocked("tree_size", 8)
                        checksum.update(chunk)
                    h.update(checksum.digest())
            else:
                raise Blocked("unsafe_environment_entry", 8)

    visit(fd, "", 0)
    return h.hexdigest()


def check_entry(root: int, entry: dict):
    try:
        with directory(root, ".ghost", entry["id"], "venv") as env:
            if tree_digest(env) != entry["tree"]:
                raise Blocked("environment_modified", 8)
    except (OSError, InvalidInput) as exc:
        raise Blocked("environment_unavailable", 8) from exc


def interpreter(history: list) -> str | None:
    if history:
        return ".ghost/" + history[-1]["id"] + "/venv/bin/python"
    return None


def identity_from_path(path) -> list[int]:
    info = path.stat()
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]
