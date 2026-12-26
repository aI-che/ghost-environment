"""F2: a closed, offline subset of Python requirements and pure wheels."""
from contextlib import nullcontext
import hashlib
import io
import os
import re
import stat
import sys
import zipfile
import zlib
from dataclasses import dataclass
from email.parser import BytesHeaderParser

from .report import canonical
from .model import Catalog
from .requirements import analyze, normalize
from .scan import FLAGS, InvalidInput, directory, inputs, names

PYTHON = ".".join(map(str, sys.version_info[:3]))
MAX_WHEEL = 32 * 1024**2
MAX_EXPANDED = 256 * 1024**2


class Blocked(Exception):
    def __init__(self, reason: str, code: int = 4):
        self.reason, self.code = reason, code
        super().__init__(reason)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fingerprint(data: dict) -> str:
    return digest(canonical(data).encode())


@dataclass(frozen=True)
class Wheel:
    name: str
    version: str
    filename: str
    sha256: str
    size: int
    expanded: int


def pins(root: int) -> tuple[dict, str]:
    files, warnings = inputs(root)
    catalog = Catalog.from_python(analyze(files, warnings))
    for reason, _, code in catalog.restore_checks(PYTHON):
        if code == 2:
            raise InvalidInput(reason)
        raise Blocked(reason, code)
    result = {item.name: (item.pin.version, item.pin.sha256) for item in catalog.packages}
    return result, fingerprint({"files": files, "python": PYTHON, "policy": 1})


def blob(fd: int, name: str) -> bytes:
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise Blocked("unsafe_wheel", 8)
    with os.fdopen(os.open(name, FLAGS, dir_fd=fd), "rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise Blocked("changed_wheel", 8)
        data = stream.read(MAX_WHEEL + 1)
    if len(data) > MAX_WHEEL:
        raise Blocked("wheel_too_large")
    return data


def validate_archive(data: bytes, name: str, version: str) -> int:
    """No extraction here. Reject startup hooks, data relocation and native code."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            expanded = sum(item.file_size for item in members)
            if expanded > MAX_EXPANDED or len(members) > 8192:
                raise Blocked("wheel_limits")
            seen = set()
            dist = name.replace("-", "_") + "-" + version + ".dist-info"
            for item in members:
                path = item.filename
                parts = path.rstrip("/").split("/")
                if (path in seen or path != item.orig_filename or "\\" in path
                        or ":" in path or len(path) > 512 or len(parts) > 32
                        or any(p in ("", ".", "..") for p in parts)
                        or stat.S_ISLNK(item.external_attr >> 16)
                        or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                        or parts[0].lower().endswith(".data")
                        or parts[0].split(".")[0].lower() in {"sitecustomize", "usercustomize"}
                        or path.lower().endswith((".pth", ".so", ".pyd", ".pyc"))
                        or (parts[0].endswith(".dist-info") and parts[0].lower() != dist)):
                    raise Blocked("unsafe_wheel_entry", 8)
                seen.add(path)
            metadata = [p for p in seen if p.lower() == dist + "/metadata"]
            if len(metadata) != 1 or archive.getinfo(metadata[0]).file_size > 1024**2:
                raise Blocked("wheel_metadata", 8)
            headers = BytesHeaderParser().parsebytes(archive.read(metadata[0]))
            if (normalize(headers.get("Name", "")) != name or headers.get("Version") != version
                    or any("@" in dep for dep in headers.get_all("Requires-Dist", []))):
                raise Blocked("wheel_metadata", 8)
            if archive.testzip() is not None:
                raise Blocked("invalid_wheel", 8)
            return expanded
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, ValueError, zlib.error) as exc:
        raise Blocked("invalid_wheel", 8) from exc


def wheels(root: int, required: dict, provided=None) -> list[Wheel]:
    if provided is None and "wheelhouse" not in names(root):
        raise Blocked("missing_wheelhouse")
    selected = []
    total = 0
    with (directory(root, "wheelhouse") if provided is None else nullcontext()) as store:
        available = names(store) if provided is None else provided.keys()
        for name, (version, expected) in required.items():
            candidates = [n for n in available if
                          re.fullmatch(r"[a-zA-Z0-9_.]+-" + re.escape(version) + "-py3-none-any[.]whl", n)
                          and normalize(n.split("-")[0]) == name]
            if len(candidates) != 1:
                raise Blocked("missing_or_ambiguous_pure_wheel:" + name)
            filename = candidates[0]
            data = blob(store, filename) if provided is None else provided[filename]
            if digest(data) != expected:
                raise Blocked("hash_mismatch:" + name, 8)
            expanded = validate_archive(data, name, version)
            total += expanded + len(data)
            if total > MAX_EXPANDED:
                raise Blocked("wheelhouse_limits")
            selected.append(Wheel(name, version, filename, expected, len(data), expanded))
    if os.fstatvfs(root).f_bavail * os.fstatvfs(root).f_frsize < total * 3 + 64 * 1024**2:
        raise Blocked("insufficient_space")
    return selected
