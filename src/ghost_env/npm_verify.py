"""Explicit Node smoke test, optionally after independent Python checks."""
from . import npm_restore, probes, state, verification
from .discovery import discover
from .npm_policy import require
from .policy import digest, fingerprint, blob
from .requirements import analyze
from .scan import directory, inputs, names, project, read
from .signals import JS_SUFFIXES, sources

CHECK = "ghost.check.cjs"


def plan(root, mixed):
    data = state.load(root, npm_restore.STORE)
    require(not data["pending"] and data["history"], "restore_npm_first")
    active = data["history"][-1]
    npm_restore.check_entry(root, active)
    details, _, expected, node, _ = npm_restore.inputs(root, mixed)
    require(fingerprint(details) == active["inputs"], "npm_restore_inputs_changed", 8)
    component = details.get("component", ".")
    with directory(root, *([component] if component != "." else [])) as source:
        require(CHECK in names(source), "missing_ghost_check_cjs")
        files = {CHECK: read(source, CHECK, 65536).encode()}
    # Stage a copy of the selected modules. Never inherit the project's node_modules.
    for name, hashes in expected.items():
        for filename, sha in hashes.items():
            *parts, leaf = filename.split("/")
            with directory(root, npm_restore.STORE, active["id"], "app", "node_modules",
                           *name.split("/"), *parts) as parent:
                raw = blob(parent, leaf)
            require(digest(raw) == sha, "npm_environment_modified", 8)
            files[f"node_modules/{name}/{filename}"] = raw
    py = verification.plan(root) if mixed else None
    model = analyze(*inputs(root))
    discovery = discover(root, model)
    signals = sources(root, model, discovery)
    services = sorted({item["name"] for item in signals.export() if item["kind"] == "service"})
    # A Django default connection cannot attest a separate Node database.
    key = ("service", "PostgreSQL", "")
    separate_pg = key in signals.truncated or any(
        source.partition(":")[0].endswith(("package.json", *JS_SUFFIXES))
        for source, _, _ in signals.origins.get(key, ()))
    report = dict(schema_version=1, command="verify", scope="mixed" if mixed else "node",
                  current=npm_restore.current(data["history"]), ready=False, read_only=True,
                  sandboxed=False, network="unrestricted_user_code", exit_code=0,
                  component=component, node=details["runtime"]["node"], packages=sorted(expected),
                  python=py[0] if py else None, unverified_services=services,
                  issues=sorted(discovery.issues | signals.issues),
                  script_sha256=digest(files[CHECK]), worker_sha256=digest(probes.NODE_WORKER.encode()),
                  check=dict(type="node_smoke", file=CHECK, timeout=5, state="planned"))
    if separate_pg:
        report["issues"].append("unverified_postgresql_origin")
    report["plan_id"] = fingerprint(dict(plan=report, journal=data))
    return report, files, node, py


def execute(path, command, dry_run, approval, *, mixed=False):
    with project(path) as root, state.locked(root, bool(approval)):
        report, files, node, py = plan(root, mixed)
        if dry_run:
            return report
        if not approval:
            return dict(report, exit_code=5)
        require(approval == report["plan_id"], "plan_changed_review_again", 8)
        report["read_only"] = False
        check = report["check"]
        if py:
            python = verification.run_checks(root, *py, py[0]["plan_id"])
            if not python["ready"]:
                check.update(state="skipped", reason="python_not_verified")
                return dict(report, exit_code=python["exit_code"])
            require(plan(root, mixed)[0]["plan_id"] == approval, "verification_inputs_changed", 8)
            if "unverified_postgresql_origin" not in report["issues"] and any(
                    c["type"] == "django_postgresql" and c["required"] and c["state"] == "passed"
                    for c in python["checks"]):
                report["unverified_services"] = [s for s in report["unverified_services"]
                                                 if s != "PostgreSQL"]
        status, reason = probes.run(node, check, files)
        check.update(state=status, reason=reason)
        require(plan(root, mixed)[0]["plan_id"] == approval, "verification_inputs_changed", 8)
        if status != "passed":
            report["exit_code"] = 6 if status == "failed" else 4
        elif report["unverified_services"] or report["issues"]:
            report.update(exit_code=4, reason="incomplete_service_or_discovery_checks")
        else:
            report["ready"] = True
        return report


def describe(report):
    if "error" in report:
        return "Ghost · Node doğrulaması · " + report["error"]
    lines = ["Ghost · verify · " + report["scope"]]
    if report["python"]:
        lines.extend(verification.describe(report["python"]).splitlines()[:-1])
    lines.extend(["Node " + report["node"] + " · " + report["current"],
                  report["component"] + "/ghost.check.cjs · geçici kopya · 5 sn · " + report["check"]["state"],
                  "Paketler · " + ", ".join(report["packages"]),
                  "Kod kullanıcı yetkileriyle çalışır. Ağ ve dosya erişimi engellenmez."])
    if report["unverified_services"]:
        lines.append("Doğrulanmamış servisler · " + ", ".join(report["unverified_services"]))
    if report["read_only"]:
        flag = "--mixed" if report["python"] else "--npm"
        lines.append("İnceledikten sonra " + flag + " --approve " + report["plan_id"])
    else:
        lines.append("Tanımlı kontroller geçti." if report["ready"] else "Uygulama doğrulanamadı.")
    return "\n".join(lines)
