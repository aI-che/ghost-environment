"""Data-only comparison against a user-selected baseline, never an install input."""
import json
import re
import sys

from .node import unique_keys
from .requirements import NAME, VERSION
from .scan import InvalidInput, read
from .signals import ENV_NAME, SONAME, JS_PACKAGE

LIMIT = 1024 * 1024
KEYS = {"node_import": JS_PACKAGE, "runtime_constraint": "python", "python": "runtime", "package": NAME, "requirement": NAME, "import": ENV_NAME,
        "library": SONAME, "port": r"(?:listen|connect)/[0-9]{1,5}",
        "environment": ENV_NAME, "service": "PostgreSQL|Redis|MySQL|MongoDB",
        "node": r"(?:backend/|frontend/)?(?:package\.json:engines\.node|\.node-version|\.nvmrc)"}
VALUES = {"node_import": "unmapped", "runtime_constraint": r"[0-9.,<>=*|]{1,1024}", "python": rf"(?:{VERSION}|unknown)", "package": rf"(?:{VERSION}|unknown)",
          "requirement": r"[0-9.,<>=*|]{1,1024}",
          "import": "declared_candidate|unmapped",
          "library": "(?:declared|inferred)/(?:file_present|not_found_in_search_paths|unknown|unchecked)",
          "port": "listening|not_listening|unknown|unchecked",
          "environment": "(?:required|referenced|optional)/(?:present|absent|unchecked)",
          "service": "declared|inferred", "node": "[v0-9<>=~^.*xX| -]{1,96}"}


def validate(data):
    if not (isinstance(data, dict) and set(data) == {"baseline_version", "scope", "records", "partial"}
            and type(data["baseline_version"]) is int and data["baseline_version"] == 1
            and isinstance(data["scope"], dict) and set(data["scope"]) == {"system", "env", "venv"}
            and all(type(v) is bool for v in data["scope"].values())
            and type(data["partial"]) is bool and isinstance(data["records"], dict)
            and set(data["records"]) == set(KEYS)):
        raise InvalidInput("invalid_baseline")
    for category, items in data["records"].items():
        if not isinstance(items, dict) or len(items) > 4096:
            raise InvalidInput("invalid_baseline")
        for key, value in items.items():
            if not (re.fullmatch(KEYS[category], key) and isinstance(value, str)
                    and re.fullmatch(VALUES[category], value)):
                raise InvalidInput("invalid_baseline_record")
    return data


def load(root, filename):
    if filename == "-":
        text = sys.stdin.buffer.read(LIMIT + 1)
        if len(text) > LIMIT:
            raise InvalidInput("baseline_too_large")
    elif re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}\.json", filename):
        text = read(root, filename, LIMIT)
    else:
        raise InvalidInput("use_project_json_or_stdin")
    return validate(json.loads(text, object_pairs_hook=unique_keys))


def snapshot(catalog, scope, partial):
    """Project the common records onto the original baseline v1 schema."""
    records = {key: {} for key in KEYS}
    records["python"]["runtime"] = catalog.runtime.observation.value
    if catalog.runtime.evidence:
        records["runtime_constraint"]["python"] = "|".join(
            sorted({e["constraint"] for e in catalog.runtime.evidence}))
    for item in catalog.records.values():
        name, kind, role = item.name, item.kind, item.role
        observed = item.observation.value if item.observation else "unchecked"
        if kind == "package":
            if item.observation:
                records["package"][name] = observed
            if item.declaration:
                records["requirement"][name] = "|".join(
                    sorted({e["constraint"] or "*" for e in item.evidence}))
        elif kind == "runtime" and name == "node":
            for e in item.evidence:
                if "constraint" in e:
                    records["node"][e["source"]] = e["constraint"]
        elif kind == "port":
            records[kind][role + "/" + name] = observed
        elif kind == "environment":
            records[kind][name] = role + "/" + observed
        elif kind == "library":
            records[kind][name] = item.confidence + "/" + observed
        elif kind in ("import", "node_import"):
            records[kind][name] = role
        elif kind == "service":
            records[kind][name] = item.confidence
    return validate(dict(baseline_version=1, scope=scope, partial=partial, records=records))


def compare(before, after):
    if before["scope"] != after["scope"]:
        raise InvalidInput("baseline_scope_mismatch")
    changes = []
    partial = before["partial"] or after["partial"]
    for kind in sorted(KEYS):
        old, new = before["records"][kind], after["records"][kind]
        for key in sorted(old.keys() | new.keys()):
            a, b = old.get(key), new.get(key)
            if a == b:
                continue
            state = "added" if a is None else "removed" if b is None else "changed"
            if any(v and v.split("/")[-1] == "unknown" for v in (a, b)) or (
                    partial and (a is None or b is None)):
                state = "uncertain"
            changes.append(dict(kind=kind, name=key, before=a, after=b, status=state))
    return dict(changes=changes, partial=partial, changed=bool(changes))
