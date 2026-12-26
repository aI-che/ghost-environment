"""Offline, nested npm v3 locks. Only validated local archives reach npm."""
from contextlib import nullcontext
import base64
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import pwd
import re
import stat
import tarfile
import zlib

from . import state
from .node import LOCKS, unique_keys
from .npm_graph import VERSION, graph, matches, require
from .policy import Blocked, blob, digest
from .scan import directory, names, read

LIMIT = 32 * 1024**2
UNSUPPORTED = {"workspaces", "peerDependencies", "optionalDependencies", "bundledDependencies",
               "bundleDependencies", "overrides", "os", "cpu", "libc", "gypfile"}


def obj(text):
    value = json.loads(text, object_pairs_hook=unique_keys)
    require(isinstance(value, dict), "invalid_npm_manifest", 2)
    return value


def runtime(root):
    # Do not run PATH executables or npm shims during preview.
    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    repo = Path(os.readlink(f"/proc/self/fd/{root}"))
    base = home / ".nvm/versions/node"
    for entry in os.get_exec_path():
        path = Path(entry)
        if path.parent.parent != base or path.name != "bin":
            continue
        if not re.fullmatch("v" + VERSION, path.parent.name):
            continue
        node = path / "node"
        npm = path.parent / "lib/node_modules/npm"
        cli = npm / "bin/npm-cli.js"
        meta = npm / "package.json"
        for file in (node, cli, meta):
            require(file.resolve() == file and not file.is_relative_to(repo)
                    and file.exists(), "untrusted_node_runtime")
            info = file.stat()
            require(stat.S_ISREG(info.st_mode) and info.st_uid in (0, os.getuid())
                    and not info.st_mode & 0o022, "untrusted_node_runtime")
        version = obj(meta.read_text()).get("version")
        require(isinstance(version, str) and re.fullmatch(VERSION, version), "invalid_npm_version")
        return node, cli, dict(node=path.parent.name[1:], npm=version,
                               identity=[state.identity_from_path(f) for f in (node, cli, meta)])
    raise Blocked("trusted_nvm_runtime_missing")


def inspect_archive(data, name, version, requirements, tools):
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
            raw = gz.read(LIMIT + 1)
        require(len(raw) <= LIMIT, "npm_archive_limit")
        files = {}
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
            for member in archive:
                parts = member.name.split("/")
                require(len(parts) >= 2 and len(parts) <= 20 and parts[0] == "package"
                        and all(re.fullmatch(r"[A-Za-z0-9._-]{1,128}", s)
                                and s.lower() not in {".", "..", ".npmrc", "node_modules",
                                                      "binding.gyp", "npm-shrinkwrap.json"}
                                for s in parts[1:])
                        and member.isfile() and member.sparse is None and 0 <= member.size <= len(raw)
                        and not member.name.lower().endswith((".node", ".so", ".dll", ".dylib", ".gyp"))
                        and member.name not in files and len(files) < 2048,
                        "unsafe_npm_entry", 8)
                body = archive.extractfile(member).read()
                require(not body.startswith(b"\x7fELF"), "native_npm_package")
                files[member.name] = body
        require("package/package.json" in files, "missing_npm_metadata", 8)
        meta = obj(files["package/package.json"].decode())
        require(meta.get("name") == name and meta.get("version") == version,
                "npm_metadata_mismatch", 8)
        require(not meta.keys() & (UNSUPPORTED | {"bin"}),
                "unsupported_npm_package")
        require(meta.get("dependencies", {}) == requirements, "npm_dependency_metadata_mismatch", 8)
        engines = meta.get("engines", {})
        require(isinstance(engines, dict) and not engines.keys() - {"node", "npm"}
                and all(matches(tools[k], v) for k, v in engines.items()), "npm_runtime_mismatch")
        require(isinstance(meta.get("scripts", {}), dict), "invalid_npm_scripts")
        return {k[8:]: digest(v) for k, v in files.items()}, bool(meta.get("scripts")), len(raw)
    except (tarfile.TarError, gzip.BadGzipFile, zlib.error, EOFError, ValueError, OverflowError) as exc:
        raise Blocked("invalid_npm_archive", 8) from exc


def snapshot(root, provided=None, *, catalog=False):
    entries = names(root)
    candidates = ["."] if "package.json" in entries else []
    for folder in ("frontend", "backend"):
        if folder in entries:
            info = os.stat(folder, dir_fd=root, follow_symlinks=False)
            require(not stat.S_ISLNK(info.st_mode), "unsafe_npm_component", 8)
            if stat.S_ISDIR(info.st_mode):
                with directory(root, folder) as component:
                    if "package.json" in names(component):
                        candidates.append(folder)
    require(len(candidates) <= 1, "ambiguous_npm_component")
    if candidates and candidates[0] != ".":
        require(not entries.intersection(LOCKS), "npm_lock_conflict")
        with directory(root, candidates[0]) as component:
            details, *rest = component_snapshot(component, root, provided, catalog)
        details["component"] = candidates[0]
        return details, *rest
    return component_snapshot(root, root, provided, catalog)


def component_snapshot(root, project_root, provided, catalog=False):
    entries = names(root)
    require("package.json" in entries and "package-lock.json" in entries, "npm_lock_required")
    require(not (set(LOCKS) - {"package-lock.json"}) & entries, "npm_lock_conflict")
    manifest = read(root, "package.json")
    lock = read(root, "package-lock.json", 1024**2)
    pkg, doc = obj(manifest), obj(lock)
    require(doc.get("lockfileVersion") == 3 and isinstance(doc.get("packages"), dict)
            and "dependencies" not in doc, "npm_lock_v3_required")
    packages = doc["packages"]
    primary = packages.get("")
    require(isinstance(primary, dict) and not (pkg.keys() | primary.keys()) & UNSUPPORTED,
            "unsupported_npm_project")
    for field in ("name", "version"):
        require(pkg.get(field) == primary.get(field) and
                doc.get(field, pkg.get(field)) == pkg.get(field), "npm_lock_mismatch", 8)
    require(isinstance(pkg.get("scripts", {}), dict), "invalid_npm_scripts")
    node, cli, tools = runtime(project_root)
    require(pkg.get("packageManager", "npm@" + tools["npm"]) == "npm@" + tools["npm"],
            "npm_version_mismatch")
    engines = pkg.get("engines", {})
    require(isinstance(engines, dict) and not engines.keys() - {"node", "npm"}, "unsupported_engines")
    versions = dict(engines)
    for path in (".nvmrc", ".node-version"):
        if path in entries:
            versions[path] = read(root, path, 1024).strip()
    if root != project_root:
        for path in (".nvmrc", ".node-version"):
            if path in names(project_root):
                versions["root/" + path] = read(project_root, path, 1024).strip()
    for key, value in versions.items():
        actual = tools["npm" if key == "npm" else "node"]
        if key in engines:
            require(matches(actual, value), "npm_runtime_mismatch")
            continue
        require(isinstance(value, str) and re.fullmatch(r"v?\d{1,6}(?:\.\d{1,6}){0,2}", value)
                and (actual + ".").startswith(value.lstrip("v") + "."), "npm_runtime_mismatch")
    deps = {}
    for field in ("dependencies", "devDependencies"):
        group = pkg.get(field, {})
        require(isinstance(group, dict) and group == primary.get(field, {})
                and not deps.keys() & group.keys(), "npm_lock_mismatch", 8)
        deps.update(group)
    nodes = graph(packages, deps)
    if catalog:
        files = {}
        for key, row in nodes.items():
            item = packages["node_modules/" + key]
            require(not item.keys() & (UNSUPPORTED | {"link", "bin", "inBundle"}),
                    "unsupported_npm_entry")
            sri = item.get("integrity")
            require(isinstance(sri, str) and re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", sri),
                    "npm_integrity_required")
            filename = row["source"].removeprefix("file:vendor/")
            spec = (item["resolved"], sri)
            require(files.setdefault(filename, spec) == spec, "ambiguous_npm_archive")
        return (dict(files=files, lock=digest(lock.encode()), manifest=digest(manifest.encode())),)
    archives, rows, expected = {}, [], {}
    total = 0
    require(provided is not None or "vendor" in entries, "missing_npm_vendor")
    with (directory(root, "vendor") if provided is None else nullcontext()) as store:
        available = names(store) if provided is None else provided.keys()
        for key, row in sorted(nodes.items()):
            item = packages["node_modules/" + key]
            require(not item.keys() & (UNSUPPORTED | {"link", "bin", "inBundle"}),
                    "unsupported_npm_entry")
            file = row["source"].removeprefix("file:vendor/")
            require(file in available, "missing_npm_tarball")
            data = blob(store, file) if provided is None else provided[file]
            sri = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
            require(item.get("integrity") == sri, "npm_integrity_mismatch", 8)
            files, scripts, size = inspect_archive(data, row["name"], row["version"],
                                                   row["requires"], tools)
            total += size + len(data)
            require(total <= 128 * 1024**2, "npm_archive_limit")
            archives[file] = data
            expected[key] = files
            rows.append(dict(row, integrity=sri, scripts=scripts, direct=key in deps))
    if all(row["direct"] and not row["requires"] for row in rows):
        # Keep pre-graph fingerprints and noop behavior for existing flat installs.
        rows = [{k: r[k] for k in ("name", "version", "source", "integrity", "scripts")} for r in rows]
    details = dict(runtime=tools, packages=rows, versions=versions, root_scripts=bool(pkg.get("scripts")),
                   manifest_sha256=digest(manifest.encode()), lock_sha256=digest(lock.encode()))
    return details, archives, expected, node, cli
