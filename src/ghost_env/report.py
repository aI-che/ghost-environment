"""Separate a portable preview from local, observational diagnostics."""
import hashlib
import json
import sys

from . import drift
from .analysis import attach_discovery, explain
from .model import Catalog
from .discovery import discover
from .signals import sources
from .observations import observe
from .inventory import inventory
from .requirements import analyze
from .scan import InvalidInput, inputs, project


def canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def build(path: str, command: str, inspect: bool, *, system=False, env=False, baseline=None) -> dict:
    with project(path) as root:
        files, warnings = inputs(root)
        model = analyze(files, warnings)
        catalog = Catalog.from_python(model)
        discovery = discover(root, model)
        signals = sources(root, model, discovery)
        evidence = signals.export()
        prior = drift.load(root, baseline) if baseline else None
        has_node = (any(f["kind"] == "Node.js" for f in discovery.findings)
                    or any(r["kind"] == "node_import" for r in evidence))
        if discovery.findings or discovery.commands or evidence:
            model.issues.discard("no_supported_declarations")
            catalog.issues.discard("no_supported_declarations")
        if inspect:
            try:
                runtime, installed, local_issues = inventory(root)
            except (FileNotFoundError, PermissionError):
                if prior is None and command not in {"baseline", "explain"}:
                    raise
                runtime, installed, local_issues = "unknown", {}, {"venv_inventory_unavailable"}
        else:
            runtime = ".".join(map(str, sys.version_info[:3]))
            installed, local_issues = {}, set()

    observations = observe(evidence, system, env)
    catalog.inspect_python(runtime, installed, inspect, bool(local_issues))
    if command in {"baseline", "explain"} or prior:
        attach_discovery(catalog, discovery, signals)
    if command == "explain":
        catalog.issues.update(discovery.issues | signals.issues | local_issues | observations)
        return explain(catalog)
    if command == "baseline" or prior:
        partial = bool(local_issues or signals.issues or discovery.issues or model.issues
                       or "unknown" in installed.values()
                       or any(r.get("observed") == "unknown" for r in evidence))
        reference = drift.snapshot(catalog,
                                   dict(venv=inspect, system=system, env=env), partial)
        if command == "baseline":
            if len(canonical(reference)) + 1 > drift.LIMIT:
                raise InvalidInput("baseline_too_large")
            return reference

    manifest = catalog.manifest()
    conflicts = [item.name for item in catalog.packages if item.status == "conflict"]
    python_conflict = catalog.runtime.status == "conflict"
    blocked = bool(conflicts or python_conflict or model.issues)
    preview = {
        "manifest": manifest,
        "lock_preview": {
            "schema_version": 1,
            "manifest_sha256": hashlib.sha256(canonical(manifest).encode()).hexdigest(),
            "completeness": "incomplete" if blocked else "constraints_only",
            "conflicts": conflicts,
            "python_conflict": python_conflict,
            "unresolved": sorted(model.issues),
        },
    }
    result = {"command": command, "schema_version": 1, "read_only": True}
    if evidence or signals.issues:
        result["signals"] = {"evidence": evidence, "issues": sorted(signals.issues)}
    if prior:
        result["drift"] = drift.compare(prior, reference)
    if discovery.findings or discovery.issues or discovery.commands:
        result["discovery"] = discovery.export()
    if command == "capture":
        return dict(result, **preview, exit_code=4 if blocked or discovery.issues or signals.issues else 0)

    local_issues.update(signals.issues | observations)
    if prior and result["drift"]["partial"]:
        local_issues.add("comparison_incomplete")
    if has_node:
        local_issues.add("node_runtime_not_checked")
    if any(f["kind"] == "PostgreSQL" for f in discovery.findings):
        local_issues.add("postgresql_not_checked")
    issues = sorted(model.issues | local_issues | discovery.issues)
    py_status = catalog.runtime.status
    rows = [dict(name=item.name, observed=installed.get(item.name), status=item.status,
                 evidence=item.evidence) for item in catalog.packages]
    extras = [item.name for item in catalog.records.values() if item.status == "undeclared"]
    problems = bool(issues or (prior and result["drift"]["changed"]) or py_status in {"conflict", "mismatch"} or
                    any(row["status"] != "match" for row in rows))
    result.update(
        python=dict(observed=runtime, source=".venv/pyvenv.cfg" if inspect else "cli",
                    status=py_status, evidence=model.python.evidence),
        packages=rows, inventory="venv_metadata" if inspect else "not_inspected",
        undeclared=extras, unresolved=issues, exit_code=4 if problems else 0,
    )
    if command == "doctor":
        codes = {row["status"] for row in rows} | {py_status}
        hints = []
        if "conflict" in codes:
            hints.append("resolve_conflicts")
        if "mismatch" in codes:
            hints.append("check_versions")
        if "unobserved" in codes:
            hints.append("inspect_venv")
        if "missing" in codes:
            hints.append("check_missing")
        if issues or "unresolved" in codes:
            hints.append("review_unsupported")
        if has_node:
            hints.append("check_node")
        if "postgresql_not_checked" in issues:
            hints.append("check_postgresql")
        if discovery.commands:
            hints.append("review_commands")
        if extras:
            hints.append("review_undeclared")
        result["recommendations"] = hints
    return result
