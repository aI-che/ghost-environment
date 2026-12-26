"""Reproducible dependency transfer. The receiving project's own pins are authoritative."""
from email.parser import BytesHeaderParser
import io
import json
import os
import re
import secrets
import stat
import sys
import tarfile
import zipfile

from . import npm_policy, state
from .npm_graph import require
from .policy import Blocked, PYTHON, blob, digest, fingerprint, pins, wheels
from .report import canonical
from .scan import FLAGS, directory, names, project

ARCHIVE = "ghost.bundle.zip"
MAX = 128 * 1024**2
LICENSES = {"MIT", "ISC", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "0BSD"}


def license_info(path, body):
    # Only called after wheel/tar validation. Metadata is a review aid, not legal clearance.
    if path.endswith(".whl"):
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            metadata, = [n for n in z.namelist() if n.lower().endswith(".dist-info/metadata")]
            headers = BytesHeaderParser().parsebytes(z.read(metadata))
            value = headers.get("License-Expression") or headers.get("License")
            texts = [digest(z.read(n)) for n in z.namelist() if ".dist-info/" in n and
                     re.fullmatch(r"LICENSE(?:\.(?:txt|md))?", n.split("/")[-1], re.I)
                     and z.getinfo(n).file_size > 32]
    else:
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as tar:
            value = json.loads(tar.extractfile("package/package.json").read()).get("license")
            texts = [digest(tar.extractfile(m).read()) for m in tar if re.fullmatch(r"package/LICENSE(?:\.(txt|md))?", m.name, re.I)
                     and m.size > 32]
    require(isinstance(value, str) and value in LICENSES and texts, "bundle_license_review_required")
    return value, sorted(texts)


def read_bundle(root):
    info = os.stat(ARCHIVE, dir_fd=root, follow_symlinks=False)
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= MAX, "unsafe_bundle", 8)
    with os.fdopen(os.open(ARCHIVE, FLAGS, dir_fd=root), "rb") as stream:
        require(os.path.samestat(info, os.fstat(stream.fileno())), "bundle_changed", 8)
        raw = stream.read(MAX+1)
    require(len(raw) <= MAX, "bundle_limit")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            files = {}
            total = 0
            for item in z.infolist():
                key = item.filename
                total += item.file_size
                require(key == item.orig_filename and key not in files and len(files) < 513
                        and not stat.S_ISLNK(item.external_attr >> 16)
                        and not item.flag_bits and item.compress_type == zipfile.ZIP_STORED
                        and item.compress_size == item.file_size <= 32 * 1024**2 and total <= MAX
                        and (key == "manifest.json" or re.fullmatch(
                            r"(wheelhouse/[a-zA-Z0-9_.-]+\.whl|vendor/[@a-zA-Z0-9_.-]+\.tgz)", key)),
                        "unsafe_bundle_entry", 8)
                files[key] = z.read(item)
            require("manifest.json" in files, "bundle_manifest_missing", 8)
            files.pop("manifest.json")
            return raw, files
    except (zipfile.BadZipFile, EOFError, NotImplementedError, RuntimeError, ValueError) as exc:
        raise Blocked("invalid_bundle", 8) from exc


def encode(manifest, artifacts):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as output:
        output.writestr(zipfile.ZipInfo("manifest.json"), canonical(manifest).encode())
        for key, data in sorted(artifacts.items()):
            output.writestr(zipfile.ZipInfo(key), data)
    require(stream.tell() <= MAX, "bundle_limit")
    return stream.getvalue()


def plan(root, command, resume=False):
    entries = names(root)
    unpack = command == "unpack"
    require((ARCHIVE in entries) == unpack, "missing_bundle" if unpack else "bundle_already_exists")
    raw, supplied = read_bundle(root) if unpack else (None, {})
    artifacts, targets = {}, {}
    platform = dict(os=sys.platform, arch=sys.implementation._multiarch)
    sources = {}
    if any(n.startswith("requirements") and n.endswith(".txt") for n in entries) or "pyproject.toml" in entries:
        required, sources["python"] = pins(root)
        platform["python"] = PYTHON
        targets["wheelhouse"] = ""
        provided = {k.split("/")[1]: v for k, v in supplied.items() if k.startswith("wheelhouse/")}
        for wheel in wheels(root, required, provided if unpack else None):
            if unpack:
                body = provided[wheel.filename]
            else:
                with directory(root, "wheelhouse") as store:
                    body = blob(store, wheel.filename)
                require(digest(body) == wheel.sha256, "wheel_changed", 8)
            artifacts["wheelhouse/" + wheel.filename] = body
    node = "package.json" in entries
    for folder in ("frontend", "backend"):
        if folder in entries and stat.S_ISDIR(os.stat(folder, dir_fd=root, follow_symlinks=False).st_mode):
            with directory(root, folder) as fd:
                node |= "package.json" in names(fd)
    if node:
        provided = {k.split("/")[1]: v for k, v in supplied.items() if k.startswith("vendor/")}
        details, archives, *_ = npm_policy.snapshot(root, provided if unpack else None)
        targets["vendor"] = details.get("component", "")
        sources["npm"] = [details["manifest_sha256"], details["lock_sha256"]]
        platform.update({k: details["runtime"][k] for k in ("node", "npm")})
        for name, data in archives.items():
            artifacts["vendor/" + name] = data
    require(artifacts, "no_bundle_inputs")
    require(sum(map(len, artifacts.values())) <= MAX, "bundle_limit")
    files = {}
    for k, v in artifacts.items():
        label, notices = license_info(k, v)
        files[k] = dict(sha256=digest(v), license=label, size=len(v), notices_sha256=notices,
                        abi="py3-none-any" if k.endswith(".whl") else "javascript-only")
    manifest = dict(bundle_version=2, platform=platform, inputs=sources, targets=targets, files=files)
    encoded = encode(manifest, artifacts)
    # Reconstruct the complete legacy record locally. Never trust the incoming manifest.
    if unpack and encoded != raw:
        legacy = {k: {key: row[key] for key in ("sha256", "license", "size")} for k, row in files.items()}
        manifest = dict(manifest, bundle_version=1, files=legacy)
        encoded = encode(manifest, artifacts)
    preserved, directories = [], {}
    if unpack:
        require(encoded == raw, "bundle_target_or_integrity_mismatch", 8)
        for folder, base in targets.items():
            with directory(root, *([base] if base else [])) as parent:
                if folder not in names(parent):
                    continue
                require(resume, "bundle_destination_exists")
                with directory(parent, folder) as out:
                    state.private(out)
                    directories[folder] = state.identity(out)
                    for filename in sorted(names(out)):
                        key = folder + "/" + filename
                        require(key in artifacts and blob(out, filename) == artifacts[key],
                                "bundle_resume_conflict", 8)
                        preserved.append(key)
    if resume:
        require(unpack and directories, "no_partial_bundle")
    pending = sorted(artifacts.keys() - set(preserved))
    needed = sum(len(artifacts[k]) for k in pending) if resume else len(encoded)
    free = os.fstatvfs(root)
    require(free.f_bavail * free.f_frsize > needed + 1024**2, "insufficient_space")
    report = dict(command=command, schema_version=1, manifest=manifest, size=len(encoded),
                  archive=ARCHIVE, sha256=digest(encoded), read_only=True, offline=True, exit_code=0)
    report["inventory"] = files
    if resume:
        report.update(resume=True, preserved=preserved, pending=pending, remaining_bytes=needed,
                      directories=directories, action="resume" if pending else "noop")
    report["plan_id"] = fingerprint(dict(root=state.identity(root), report=report))
    return report, artifacts, encoded


def write_new(fd, name, data):
    flags = os.O_WRONLY | os.O_EXCL | os.O_CREAT | os.O_NOFOLLOW
    staging = ".ghost-write-" + secrets.token_hex(16)
    handle = os.open(staging, flags, 0o600, dir_fd=fd)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        # Hard link creation is exclusive and never exposes incomplete bytes.
        os.link(staging, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
    finally:
        os.unlink(staging, dir_fd=fd)
    os.fsync(fd)


def execute(path, command, dry_run, approval, *, resume=False):
    with project(path) as root, state.locked(root, bool(approval)):
        report, files, raw = plan(root, command, resume)
        if dry_run or report.get("action") == "noop":
            return report
        if not approval:
            return dict(report, exit_code=5)
        require(approval == report["plan_id"], "plan_changed_review_again", 8)
        if command == "bundle":
            write_new(root, ARCHIVE, raw)
        else:
            for folder, base in report["manifest"]["targets"].items():
                with directory(root, *([base] if base else [])) as parent:
                    previous = report.get("directories", {}).get(folder)
                    if previous is None:
                        os.mkdir(folder, 0o700, dir_fd=parent)
                    with directory(parent, folder) as out:
                        if previous is not None:
                            state.private(out)
                            require(state.identity(out) == previous, "bundle_destination_changed", 8)
                        for key, value in files.items():
                            prefix, name = key.split("/")
                            if prefix == folder and key not in report.get("preserved", ()):
                                write_new(out, name, value)
        return dict(report, read_only=False, applied=True)


def describe(report):
    if "error" in report:
        return "Ghost · " + report["command"] + " · " + report["error"]
    lines = ["Ghost · " + report["command"] + " · " + ARCHIVE,
             f"{report['size']} bayt · SHA-256 {report['sha256']}"]
    for name, item in report["inventory"].items():
        lines.append(f"{name} · {item['license']} · {item['abi']} · {item['size']} bayt")
    if report.get("resume"):
        lines.append(f"Korunan {len(report['preserved'])} dosya · kalan {report['remaining_bytes']} bayt")
        if not report["pending"]:
            return "\n".join(lines + ["Aktarım zaten tamamlandı."])
        lines.extend("Eklenecek · " + k for k in report["pending"])
    if report["read_only"]:
        lines.append("Kaynak ve lisansları inceleyin. Onay için --approve " + report["plan_id"])
    else:
        lines.append("Kaydedildi. Kurulum ve uygulama doğrulaması ayrıca yapılır.")
    return "\n".join(lines)
