"""Read-only service evidence, install risks and ordered remediation proposals."""
import json
import os
import stat
import re
from pathlib import Path

from . import observations
from .node import unique_keys
from .policy import Blocked, pins, wheels
from .report import build
from .scan import InvalidInput, directory, names, project, read

PORTS = {"PostgreSQL": "5432", "Redis": "6379", "MySQL": "3306", "MongoDB": "27017"}
LIB_PACKAGES = {"libpq.so.5": "libpq5", "libz.so.1": "zlib1g", "libssl.so.3": "libssl3t64",
                "libffi.so.8": "libffi8", "libsqlite3.so.0": "libsqlite3-0"}
DPKG = Path("/var/lib/dpkg/status")
HOOKS = {"preinstall", "install", "postinstall", "prepare", "prepublish", "preprepare", "postprepare"}


def installed(wanted):
    """Read only the installed state of known package candidates, never execute dpkg."""
    result = {}
    if not wanted:
        return result
    try:
        with DPKG.open("rb") as stream:
            data = stream.read(16 * 1024**2 + 1)
        if len(data) > 16 * 1024**2:
            return result
        for paragraph in data.split(b"\n\n"):
            lines = paragraph.splitlines()
            if not lines or not lines[0].startswith(b"Package: "):
                continue
            name = lines[0][9:].decode("ascii", "ignore")
            if name in wanted and b"Status: install ok installed" in lines:
                result[name] = "installed"
        for name in wanted:
            result.setdefault(name, "not_listed")
    except OSError:
        pass
    return result


def services(records, inspect):
    hints = {r["name"]: r["confidence"] for r in records if r["kind"] == "service"}
    ports = {r["name"] for r in records if r["kind"] == "port"}
    states = observations.listeners(ports | set(PORTS.values())) if inspect else {}
    result = []
    for name, default in PORTS.items():
        state = states.get(default, "unchecked")
        if name in hints or state == "listening":
            result.append(dict(name=name, evidence=hints.get(name, "undeclared_port_candidate"),
                               default_port=int(default), local_listener=state, identity="unverified"))
    libraries = [r for r in records if r["kind"] == "library"]
    candidates = {LIB_PACKAGES[r["name"]] for r in libraries if r["name"] in LIB_PACKAGES}
    packages = installed(candidates) if inspect else {}
    libs = []
    for row in libraries:
        name = row["name"]
        candidate = LIB_PACKAGES.get(name)
        libs.append(dict(name=name, file=observations.library(name) if inspect else "unchecked",
                         package_hint=candidate, package_state=packages.get(candidate, "unknown")
                         if inspect else "unchecked", abi="unverified"))
    return dict(services=result, libraries=libs,
                ports=[dict(port=int(p), local_listener=states.get(p, "unchecked"))
                       for p in sorted(ports, key=int)],
                incomplete=any(v == "unknown" for v in states.values()))


def risks(root, *, artifacts=True):
    from .npm_policy import snapshot

    entries = names(root)
    flags = []
    def flag(code, level, target):
        flags.append(dict(code=code, level=level, target=target))

    if "ghost.fetch.toml" in entries:
        flag("download_requires_separate_approval", "review", "project")
    if "ghost.export.toml" in entries:
        flag("container_context_review", "review", "project")
    def inspect_paths(parent, files, targets, prefix=""):
        for target in targets:
            if target not in files:
                continue
            mode = os.stat(target, dir_fd=parent, follow_symlinks=False).st_mode
            if stat.S_ISLNK(mode):
                flag("indirect_input", "block", prefix + target)
            elif mode & stat.S_IWOTH:
                flag("world_writable_input", "block", prefix + target)

    node_paths = ("vendor", "package.json", "package-lock.json", "ghost.check.cjs")
    inspect_paths(root, entries, ("wheelhouse", ".ghost", ".ghost-npm", "ghost.verify.toml",
                  "ghost.fetch.toml", "ghost.export.toml", "requirements.txt", "requirements-dev.txt",
                  "requirements-test.txt", "pyproject.toml", *node_paths))
    if entries & {"setup.py", "setup.cfg"}:
        flag("legacy_build_code", "block", "python")
    if any(n == ".env" or n.startswith(".env.") and n != ".env.example" for n in entries):
        flag("private_config_excluded", "review", "project")
    if artifacts and (any(n.startswith("requirements") and n.endswith(".txt") for n in entries) or "pyproject.toml" in entries):
        try:
            required, _ = pins(root)
            wheels(root, required)
        except Blocked as exc:
            flag(exc.reason, "block", "python")
        except InvalidInput as exc:
            flag(str(exc), "block", "python")
        except (OSError, ValueError):
            flag("python_inputs_unreadable", "block", "python")
    has_node = False
    for parts in ((), ("frontend",), ("backend",)):
        if parts and parts[0] not in entries:
            continue
        try:
            with directory(root, *parts) as component:
                files = names(component)
                if parts and "package.json" in files:
                    inspect_paths(component, files, node_paths, parts[0] + "/")
                if parts and "ghost.check.cjs" in files:
                    flag("verification_runs_user_code", "review", "npm")
                if parts and any(f == ".env" or f.startswith(".env.") and f != ".env.example" for f in files):
                    flag("private_config_excluded", "review", "npm")
                if ".npmrc" in files:
                    flag("npm_config_excluded", "review", "npm")
                if "package.json" not in files:
                    continue
                has_node = True
                pkg = json.loads(read(component, "package.json"), object_pairs_hook=unique_keys)
                if not isinstance(pkg, dict):
                    raise InvalidInput("invalid_manifest")
                scripts = pkg.get("scripts", {})
                if isinstance(scripts, dict) and any(isinstance(cmd, str) and re.search(
                        r"\b(sudo|doas|curl|wget|chmod|chown|eval)\b", cmd) for cmd in scripts.values()):
                    flag("sensitive_script_command", "review", "npm")
                if isinstance(scripts, dict) and HOOKS.intersection(scripts):
                    flag("lifecycle_scripts_disabled", "review", "npm")
                for key in ("dependencies", "devDependencies"):
                    group = pkg.get(key, {})
                    if isinstance(group, dict) and any(isinstance(v, str) and
                            re.search(r"://|^(?:git|github|ssh|https?|npm):", v) for v in group.values()):
                        flag("external_source", "block", "npm")
        except (OSError, InvalidInput, ValueError):
            flag("npm_inputs_unreadable", "block", "npm")
    if artifacts and has_node:
        try:
            npm = snapshot(root)[0]
            if any(p["scripts"] for p in npm["packages"]):
                flag("package_scripts_disabled", "review", "npm")
        except Blocked as exc:
            flag(exc.reason.split(":")[0], "block", "npm")
        except (OSError, InvalidInput, ValueError):
            flag("npm_inputs_unreadable", "block", "npm")
    if entries & {"ghost.verify.toml", "ghost.check.cjs"}:
        flag("verification_runs_user_code", "review", "verify")
    return flags


def report(path, command, system=False, env=False):
    base = dict(command=command, schema_version=1, read_only=True, ready=False, exit_code=0)
    if command in {"risk", "fix"}:
        with project(path) as root:
            flags = risks(root)
        base.update(risks=flags, privileged_actions=False, lifecycle_scripts=False)
        if any(f["level"] == "block" for f in flags):
            base["exit_code"] = 4
        if command == "risk":
            return base
    model = build(path, "explain", False, system=system, env=env)
    records = model["requirements"]
    data = services(records, system)
    base.update(data)
    if data["services"] or data["incomplete"] or any(
            r["file"] != "file_present" for r in data["libraries"]):
        base["exit_code"] = 4
    if command == "services":
        return base
    actions = []
    def add(step, reason):
        if not any(a["step"] == step and a["reason"] == reason for a in actions):
            actions.append(dict(step=step, reason=reason, automatic=False))
    for risk in flags:
        if risk["level"] == "block":
            add("review_" + risk["target"], risk["code"])
    for row in records:
        if row["conflicts"]:
            add("resolve_conflict", row["id"])
        if row["kind"] == "environment" and row["role"] == "required":
            if row["status"] != "present":
                add("check_variable_name", row["name"])
        if row["kind"] == "port" and row["role"] == "listen" and row["status"] == "listening":
            add("review_port_owner", row["name"])
    for lib in data["libraries"]:
        if lib["file"] != "file_present":
            add("check_system_library", lib["name"])
    for service in data["services"]:
        add("confirm_service_target", service["name"])
    for issue in model["issues"]:
        add("review_evidence", issue)
    if any(r["kind"] == "package" for r in records):
        add("preview_python_restore", "python")
    if any(r["kind"] == "runtime" and r["name"] == "node" for r in records):
        add("preview_npm_restore", "node")
    add("preview_verification", "application")
    base.update(actions=actions, dry_run=True)
    if model["exit_code"] or any(a["step"].startswith(("check_", "review_", "resolve_")) for a in actions):
        base["exit_code"] = 4
    return base


def render(data):
    lines = ["Ghost · " + data["command"] + " · salt okunur"]
    for item in data.get("risks", []):
        lines.append(" · ".join((item["level"], item["target"], item["code"])))
    for item in data.get("services", []):
        lines.append(f"{item['name']} · {item['evidence']} · varsayılan port {item['default_port']}"
                     f" · {item['local_listener']} · kimlik doğrulanmadı")
    for item in data.get("libraries", []):
        lines.append(f"{item['name']} · {item['file']} · {item['package_hint'] or '—'} · {item['package_state']}")
    for item in data.get("ports", []):
        lines.append(f"Yerel TCP {item['port']} · {item['local_listener']}")
    for i, item in enumerate(data.get("actions", []), 1):
        lines.append(f"{i}. {item['step']} · {item['reason']}")
    if data.get("incomplete"):
        lines.append("Yerel gözlem eksik kaldı.")
    lines.append("Değişiklik yapılmadı. Uygulama sağlığı doğrulanmadı.")
    return "\n".join(lines)
