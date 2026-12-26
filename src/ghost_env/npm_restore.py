"""Opt-in npm lifecycle, sharing the F2 lock and journal implementation."""
import json
import os
import secrets
import tempfile
from pathlib import Path

from . import installer, state
from .npm_policy import require, snapshot
from .policy import Blocked, digest, fingerprint, pins
from .scan import directory, project

STORE = ".ghost-npm"
RESOLVE = """
const path = require('node:path');
const { createRequire } = require('node:module');
const checks = JSON.parse(require('node:fs').readFileSync(process.argv[1]));
for (const [owner, name, target] of checks) {
  const base = path.resolve('node_modules', target) + path.sep;
  const loader = createRequire(path.resolve(owner, 'package.json'));
  if (!loader.resolve(name).startsWith(base)) process.exit(1);
}
"""


def current(history):
    if history:
        return f"{STORE}/{history[-1]['id']}/app"
    return None


def check_entry(root, item):
    with directory(root, STORE, item["id"], "app") as fd:
        require(state.tree_digest(fd) == item["tree"], "npm_environment_modified", 8)


def inputs(root, mixed):
    details, *rest = snapshot(root)
    if mixed:
        python = state.load(root)
        require(not python["pending"] and python["history"], "restore_python_first")
        active = python["history"][-1]
        state.check_entry(root, active)
        require(pins(root)[1] == active["inputs"], "restore_python_first")
        details["python"] = state.interpreter(python["history"])
    return details, *rest


def plan(root, command, data, mixed=False):
    history = data["history"]
    report = dict(schema_version=1, command=command, scope="npm_dependencies", ready=False,
                  current=current(history), last=data["last"], pending=data["pending"],
                  offline=True, ignore_scripts=True, read_only=True, exit_code=0)
    if command == "status":
        if history:
            check_entry(root, history[-1])
        return dict(report, action="status", exit_code=7 if data["pending"] else 0)
    if command == "recover":
        require(data["pending"], "nothing_to_recover")
        report.update(action="retain_interrupted")
    elif data["pending"]:
        raise Blocked("interrupted_run_use_recover", 7)
    elif command == "rollback":
        require(history, "nothing_to_rollback")
        if len(history) > 1:
            check_entry(root, history[-2])
        report.update(action="switch_back", target=current(history[:-1]))
    else:
        details = inputs(root, mixed)[0]
        report.update(details, inputs=fingerprint(details), action="install")
        if history:
            check_entry(root, history[-1])
            if history[-1]["inputs"] == report["inputs"]:
                return dict(report, action="noop")
        require(len(history) < 256, "history_limit")
    report["plan_id"] = fingerprint({"plan": report, "journal": data})
    return report


def local_manifests(details):
    deps = {row["name"]: row["source"] for row in details["packages"]
            if row.get("direct", True)}
    manifest = dict(name="ghost-stage", version="1.0.0", dependencies=deps)
    packages = {"": manifest}
    for row in details["packages"]:
        key = "node_modules/" + row.get("path", row["name"])
        packages[key] = dict(version=row["version"], resolved=row["source"],
                             integrity=row["integrity"], dependencies=row.get("requires", {}))
    lock = dict(lockfileVersion=3, requires=True, packages=packages)
    return manifest, lock


def install(root, app, token, mixed):
    details, archives, expected, node, cli = inputs(root, mixed)
    require(fingerprint(details) == token, "npm_inputs_changed", 8)
    installer.run([node, "-e", "if(process.versions.node !== process.argv[1]) process.exit(1)",
                   details["runtime"]["node"]], app, "node_version_mismatch", lock_fd=root)
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="ghost-ci-") as tmp:
        cwd = Path(tmp)
        (cwd / "vendor").mkdir()
        for name, data in archives.items():
            (cwd / "vendor" / name).write_bytes(data)
        # Do not pass project configuration, original script bodies or remote URLs to npm.
        manifest, lock = local_manifests(details)
        (cwd / "package.json").write_text(json.dumps(manifest))
        (cwd / "package-lock.json").write_text(json.dumps(lock))
        installer.run([node, cli, "ci", "--offline", "--ignore-scripts", "--no-bin-links",
                       "--no-audit", "--no-fund", "--no-update-notifier", "--cache", cwd / "cache",
                       "--userconfig", cwd / "empty-user", "--globalconfig", cwd / "empty-global"],
                      cwd, "npm_install_failed", lock_fd=root)
        modules = cwd / "node_modules"
        require(modules.is_dir() and not modules.is_symlink(), "npm_link", 8)
        hashes = {f"{key}/{path}": sha for key, files in expected.items() for path, sha in files.items()}
        seen = set()
        for file in modules.rglob("*"):
            require(not file.is_symlink(), "npm_link", 8)
            if file.is_dir() or file == modules / ".package-lock.json":
                continue
            relative = str(file.relative_to(modules))
            require(file.is_file() and relative in hashes, "unexpected_npm_file", 8)
            body = file.read_bytes()
            require(digest(body) == hashes[relative], "installed_npm_file_changed", 8)
            dest = app / "node_modules" / relative
            dest.parent.mkdir(exist_ok=True, parents=True)
            with dest.open("xb") as f:
                f.write(body)
            seen.add(relative)
        require(seen == hashes.keys(), "npm_installed_set_mismatch", 6)
        (app / "package.json").write_text('{"private":true,"type":"commonjs"}')
        checks = [(".", name, name) for name in manifest["dependencies"]]
        for row in details["packages"]:
            for name, target in row.get("targets", {}).items():
                checks.append(("node_modules/" + row["path"], name, target))
        verification = cwd / "resolve.json"
        verification.write_text(json.dumps(checks))
        installer.run([node, "--no-addons", "--no-global-search-paths", "-e", RESOLVE,
                       verification], app, "dependencies_failed", lock_fd=root)


def apply(root, data, proposal):
    if data["last"] is None:
        os.mkdir(STORE, 0o700, dir_fd=root)
        os.fsync(root)
    with directory(root, STORE) as store:
        state.private(store)
        if proposal["action"] == "switch_back":
            data["history"].pop()
            state.commit(root, store, data, "rolled_back", STORE)
        elif proposal["action"] == "retain_interrupted":
            data["pending"] = None
            state.commit(root, store, data, "recovered", STORE)
        else:
            run = secrets.token_hex(16)
            data["pending"] = run
            state.commit(root, store, data, "running", STORE)
            try:
                os.mkdir(run, 0o700, dir_fd=store)
                with directory(store, run) as run_fd:
                    os.mkdir("app", 0o700, dir_fd=run_fd)
                    with directory(run_fd, "app") as fd:
                        app = Path(os.readlink(f"/proc/self/fd/{fd}"))
                        install(root, app, proposal["inputs"], "python" in proposal)
                        require(state.load(root, STORE) == data and
                                fingerprint(inputs(root, "python" in proposal)[0]) == proposal["inputs"],
                                "npm_inputs_changed", 8)
                        entry = dict(id=run, inputs=proposal["inputs"], tree=state.tree_digest(fd))
                        check_entry(root, entry)
                        state.atomic(run_fd, "receipt.json", dict(entry, plan=proposal))
                        os.fsync(store)
            except (Exception, KeyboardInterrupt):
                data["pending"] = None
                state.commit(root, store, data, "failed", STORE)
                raise
            data["pending"] = None
            data["history"].append(entry)
            state.commit(root, store, data, "verified", STORE)
    return dict(proposal, read_only=False, applied=True, current=current(data["history"]),
                pending=None, last=data["last"])


def execute(path, command, dry_run, approval, *, mixed=False):
    with project(path) as root, state.locked(root, bool(approval)):
        data = state.load(root, STORE)
        proposal = plan(root, command, data, mixed)
        if dry_run or proposal["action"] in {"status", "noop"}:
            return proposal
        if not approval:
            return dict(proposal, exit_code=5)
        require(approval == proposal["plan_id"], "plan_changed_review_again", 8)
        require(state.load(root, STORE) == data, "journal_changed", 7)
        return apply(root, data, proposal)


def describe(report):
    lines = ["Ghost · npm · " + report["command"] + " · çevrimdışı · betikler kapalı"]
    if "error" in report:
        return "\n".join(lines + ["İşlem tamamlanmadı · " + report["error"]])
    lines.append("Etkin uygulama dizini · " + (report["current"] or "seçilmedi"))
    if "component" in report:
        lines.append("npm kökü · " + report["component"])
    if "python" in report:
        lines.append("Önkoşul · Python " + report["python"])
    if "runtime" in report:
        lines.append("Node " + report["runtime"]["node"] + " · npm " + report["runtime"]["npm"])
    for row in report.get("packages", []):
        lines.append(f"{row.get('path', row['name'])}@{row['version']} · {row['source']} · {row['integrity']}")
    if report["pending"]:
        lines.append("Yarım işlem var. recover --npm --dry-run ile inceleyin.")
    if "target" in report:
        lines.append("Geri dönüş · " + (report["target"] or "seçimi kaldır"))
    if report["action"] == "noop":
        lines.append("Ortam doğrulandı. Yeniden kurulmadı.")
    if report["read_only"] and "plan_id" in report:
        flag = "--mixed" if "python" in report else "--npm"
        lines.append("Yalnız güvendiğiniz paketleri onaylayın. " + flag + " --approve " + report["plan_id"])
    lines.append("Paket çözümleme kontrolü uygulama sağlığını doğrulamaz.")
    return "\n".join(lines)
