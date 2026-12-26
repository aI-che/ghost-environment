"""Recognize Node metadata without loading scripts, lock contents or npm settings."""
import json
import re
from typing import TYPE_CHECKING

from .scan import InvalidInput, read

if TYPE_CHECKING:
    from .discovery import Discovery

LOCKS = {"package-lock.json": "npm", "npm-shrinkwrap.json": "npm",
         "pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn", "bun.lock": "bun",
         "bun.lockb": "bun"}
PIN = r"v?[0-9]{1,6}(?:\.[0-9]{1,6}){0,2}"


def unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise InvalidInput("duplicate_package_field")
        obj[key] = value
    return obj


def node(fd: int, entries: set[str], cwd: str, out: "Discovery"):
    prefix = "" if cwd == "." else cwd + "/"
    source = prefix + "package.json"
    managers = set()
    pins = []
    for filename in (".node-version", ".nvmrc"):
        if filename in entries:
            version = read(fd, filename, 1024).strip()
            if re.fullmatch(PIN, version):
                pins.append(tuple(map(int, version.lstrip("v").split("."))))
                out.add("Node.js", prefix + filename, version, "declared")
            else:
                out.add("Node.js", prefix + filename, "version_unknown")
                out.issues.add("unsupported_version:" + prefix + filename)
    for filename, manager in LOCKS.items():
        if filename in entries:
            managers.add(manager)
            out.add("Node.js", prefix + filename, manager + " lock")
    package = {}
    if "package.json" in entries:
        package = json.loads(read(fd, "package.json"), object_pairs_hook=unique_keys)
        if not isinstance(package, dict):
            raise InvalidInput("invalid_package_json")
        out.add("Node.js", source, "package.json")
        engines = package.get("engines", {})
        if not isinstance(engines, dict):
            raise InvalidInput("invalid_engines")
        if "node" in engines:
            spec = engines["node"]
            if isinstance(spec, str) and re.fullmatch(r"[v0-9<>=~^.*xX| -]{1,96}", spec) and re.search("[0-9*]", spec):
                out.add("Node.js", source + ":engines.node", spec, "declared")
                if re.fullmatch(PIN, spec):
                    pins.append(tuple(map(int, spec.lstrip("v").split("."))))
            else:
                out.issues.add("unsupported_version:" + source)
        if "packageManager" in package:
            value = package["packageManager"]
            match = isinstance(value, str) and re.fullmatch(
                r"(npm|pnpm|yarn|bun)@([0-9]{1,6}(?:\.[0-9]{1,6}){2})(?:\+sha[0-9]+\.[0-9a-f]+)?", value)
            if match:
                managers.add(match[1])
                out.add("Node.js", source + ":packageManager", match[1] + "@" + match[2], "declared")
            else:
                out.issues.add("unsupported_manager:" + source)
        if "workspaces" in package:
            out.issues.add("workspaces_not_scanned:" + source)
        for section in ("dependencies", "devDependencies"):
            deps = package.get(section, {})
            if not isinstance(deps, dict):
                raise InvalidInput("invalid_node_dependencies")
            for driver in ("pg", "postgres"):
                if driver in deps:
                    out.add("PostgreSQL", source + ":" + section + "." + driver, driver)
    if len(managers) > 1:
        out.issues.add("manager_conflict:" + prefix + "package.json")
    if any(a[:min(len(a), len(b))] != b[:min(len(a), len(b))] for a in pins for b in pins):
        out.issues.add("node_version_conflict:" + cwd)

    scripts = package.get("scripts", {})
    if not isinstance(scripts, dict):
        raise InvalidInput("invalid_scripts")
    if len(managers) > 1 or "unsupported_manager:" + source in out.issues:
        return
    manager = next(iter(managers), "npm")
    for key in ("dev", "start", "serve", "preview", "start:dev"):
        if key not in scripts:
            continue
        if not isinstance(scripts[key], str) or not scripts[key].strip():
            out.issues.add("invalid_script:" + source + ":scripts." + key)
            continue
        port = re.fullmatch(
            r"(?:vite(?: preview)?|next (?:dev|start)|nuxt dev) (?:--port[= ]|-p )([0-9]{1,5})",
            scripts[key].strip())
        if port:
            out.add("port", source + ":scripts." + key, port[1], "declared")
        # A script body can contain arbitrary code or credentials. Never export it.
        argv = [manager, "start"] if (manager, key) == ("npm", "start") else [manager, "run", key]
        out.command(argv, cwd, source + ":scripts." + key,
                    "declared" if managers else "inferred")
