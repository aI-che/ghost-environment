"""A closed vocabulary of independently approved Python application checks."""
import re
import tomllib

from .policy import Blocked, digest
from .scan import InvalidInput, directory, names, read

CONFIG = "ghost.verify.toml"
IDENT = r"[a-zA-Z_][a-zA-Z_0-9]{0,63}"
MODULE = rf"{IDENT}(?:\.{IDENT}){{0,5}}"
APPLICATION = {"python_smoke", "wsgi_http"}
FIELDS = {
    "env_present": {"name"},
    "python_import": {"module"},
    "python_smoke": {"module", "function"},
    "django_check": {"settings"},
    "django_postgresql": {"settings", "database", "port"},
    "wsgi_http": {"module", "function", "path", "status"},
}


def identifier(value, pattern=IDENT):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def validate_files(files):
    if not isinstance(files, list) or len(files) > 128:
        raise InvalidInput("invalid_verification_files")
    for path in files:
        if not identifier(path, rf"(?:{IDENT}/){{0,5}}{IDENT}\.py") or any(
            p.lower() in {"venv", "node_modules", "__pycache__", "credentials", "secrets",
                          "secrets.py", "credentials.py", "sitecustomize.py", "usercustomize.py"}
            for p in path.split("/")
        ):
            raise InvalidInput("unsafe_verification_file")
    if len(set(files)) != len(files):
        raise InvalidInput("duplicate_verification_file")


def parse(text: str) -> dict:
    doc = tomllib.loads(text)
    version = doc.get("schema_version")
    if type(version) is not int or version != 1:
        raise InvalidInput("unsupported_verification_schema")
    if doc.keys() - {"schema_version", "files", "health_checks"}:
        raise InvalidInput("unsupported_verification_field")
    files = doc.get("files", [])
    validate_files(files)
    checks = doc.get("health_checks")
    if not isinstance(checks, list) or not 1 <= len(checks) <= 16:
        raise InvalidInput("invalid_health_checks")
    ids = set()
    for item in checks:
        if not isinstance(item, dict):
            raise InvalidInput("invalid_check")
        kind = item.get("type")
        if not isinstance(kind, str) or kind not in FIELDS:
            raise InvalidInput("unknown_check_type")
        key = item.get("id")
        if not identifier(key, r"[A-Za-z][A-Za-z0-9_-]{0,47}") or key in ids:
            raise InvalidInput("invalid_check_id")
        ids.add(key)
        if item.keys() - FIELDS[kind] - {"id", "type", "required", "enabled", "timeout"}:
            raise InvalidInput("unsupported_check_field")
        for flag in ("required", "enabled"):
            if type(item.setdefault(flag, True)) is not bool:
                raise InvalidInput("invalid_check_flag")
        timeout = item.setdefault("timeout", 5)
        if type(timeout) is not int or not 1 <= timeout <= 30:
            raise InvalidInput("invalid_check_timeout")
        if kind == "django_postgresql":
            if type(item.setdefault("port", 5432)) is not int or not 1 <= item["port"] <= 65535:
                raise InvalidInput("invalid_postgresql_port")
        if kind == "wsgi_http":
            item.setdefault("function", "application")
            item.setdefault("path", "/health")
            item.setdefault("status", 200)
            if not identifier(item["path"], r"/[a-zA-Z0-9_/-]{0,127}") or "//" in item["path"]:
                raise InvalidInput("invalid_health_path")
            if type(item["status"]) is not int or not 200 <= item["status"] < 300:
                raise InvalidInput("invalid_health_status")
        if kind == "python_smoke":
            item.setdefault("function", "check")
        for field in FIELDS[kind] - {"path", "status", "port"}:
            pattern = MODULE if field in {"module", "settings"} else IDENT
            if not identifier(item.get(field), pattern):
                raise InvalidInput("invalid_check_target")
    if sum(c["timeout"] for c in checks if c["enabled"]) > 120:
        raise InvalidInput("verification_time_budget")
    return {"files": sorted(files), "checks": checks}


def snapshot(root: int):
    if CONFIG not in names(root):
        raise Blocked("missing_ghost_verify_toml")
    config = read(root, CONFIG, 32768)
    doc = parse(config)
    sources = {}
    total = 0
    for path in doc["files"]:
        *parts, name = path.split("/")
        with directory(root, *parts) as fd:
            data = read(fd, name).encode()
        total += len(data)
        if total > 2 * 1024**2:
            raise InvalidInput("verification_source_limit")
        sources[path] = data
    inputs = dict(config_sha256=digest(config.encode()),
                  files={k: digest(v) for k, v in sources.items()})
    return doc["checks"], sources, inputs
