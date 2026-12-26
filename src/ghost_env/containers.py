"""Optional container export. Never invoke a container engine."""
import ast
import json
import os
import re
import tomllib
import warnings
from pathlib import Path

from . import checks, state
from .discovery import discover
from .policy import Blocked, PYTHON, blob, digest, fingerprint, pins, wheels
from .requirements import analyze
from .scan import InvalidInput, directory, inputs, names, project, read

OUTPUT = "ghost-container"
CONFIG = "ghost.export.toml"
EXISTING = {"dockerfile", ".dockerignore", "docker-compose.yml", "docker-compose.yaml",
            "compose.yaml", "compose.yml", OUTPUT}
SECRET = re.compile(r"(password|passwd|secret|credential|api_?key|token)", re.I)


def source_files(root, paths):
    checks.validate_files(paths)
    result = {}
    for path in sorted(paths):
        *parts, name = path.split("/")
        with directory(root, *parts) as folder:
            data = read(folder, name)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(data)
        except (ValueError, SyntaxError) as exc:
            raise InvalidInput("invalid_export_source") from exc
        for item in ast.walk(tree):
            if isinstance(item, ast.Constant) and isinstance(item.value, str):
                if re.search(r"-----BEGIN .*PRIVATE KEY-----|://[^/\s]+:[^/\s]+@", item.value):
                    raise Blocked("possible_secret_in_export_source")
            if isinstance(item, (ast.Assign, ast.AnnAssign, ast.keyword)):
                if isinstance(item, ast.keyword):
                    keys = [item.arg or ""]
                else:
                    targets = item.targets if isinstance(item, ast.Assign) else [item.target]
                    keys = [getattr(t, "id", getattr(t, "attr", "")) for t in targets]
                if any(SECRET.search(k) for k in keys) and isinstance(item.value, ast.Constant) and item.value.value:
                    raise Blocked("possible_secret_in_export_source")
            if isinstance(item, ast.Dict):
                if any(isinstance(k, ast.Constant) and SECRET.search(str(k.value))
                       and isinstance(v, ast.Constant) and v.value for k, v in zip(item.keys, item.values)):
                    raise Blocked("possible_secret_in_export_source")
        result[path] = data.encode()
    if sum(map(len, result.values())) > 2 * 1024**2:
        raise InvalidInput("export_source_limit")
    return result


DB_INIT = r"""\set ON_ERROR_STOP on
DO $init$
DECLARE
    pw text := rtrim(pg_read_file('/run/secrets/db_password'), E'\r\n');
    admin_pw text := rtrim(pg_read_file('/run/secrets/db_admin_password'), E'\r\n');
BEGIN
    IF length(pw) < 16 OR length(admin_pw) < 16 OR pw = admin_pw THEN
        RAISE EXCEPTION 'Use two distinct secrets of adequate length';
    END IF;
    EXECUTE format('CREATE ROLE app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD %L', pw);
END
$init$;
REVOKE ALL ON DATABASE app FROM PUBLIC;
GRANT CONNECT ON DATABASE app TO app;
CREATE SCHEMA app AUTHORIZATION app;
"""


DB_HEALTH = """#!/bin/sh
set -eu
PGPASSWORD="$(cat /run/secrets/db_password)"
export PGPASSWORD
psql -XAtw -h 127.0.0.1 -U app -d app -c "
SELECT 1 FROM pg_roles WHERE rolname = current_user AND current_user = 'app'
AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
AND NOT pg_has_role(current_user, 'ghost_admin', 'MEMBER')" | grep -qx 1
"""


def compose(port, health, database):
    app = {"build": {"context": ".", "network": "none"}, "init": True,
           "ports": [f"127.0.0.1:{port}:{port}"], "cap_drop": ["ALL"],
           "security_opt": ["no-new-privileges:true"]}
    services = {"app": app}
    doc = {"services": services}
    if health:
        code = ("import http.client,sys; c=http.client.HTTPConnection('127.0.0.1',"
                f"{port},timeout=2); c.request('GET',{health!r}); "
                "sys.exit(0 if 200 <= c.getresponse().status < 300 else 1)")
        app["healthcheck"] = {"test": ["CMD", "python", "-c", code], "interval": "10s",
                              "timeout": "4s", "retries": 5}
    if database:
        app["depends_on"] = {"db": {"condition": "service_healthy"}}
        app["environment"] = {"DB_HOST": "db", "DB_PORT": "5432", "DB_NAME": "app",
                              "DB_USER": "app", "DB_PASSWORD_FILE": "/run/secrets/db_password"}
        app["secrets"] = ["db_password"]
        services["db"] = {
            "build": {"context": ".", "dockerfile": "Dockerfile.db", "network": "none"},
            "environment": {"POSTGRES_USER": "ghost_admin", "POSTGRES_DB": "app",
            "POSTGRES_PASSWORD_FILE": "/run/secrets/db_admin_password"},
            "secrets": ["db_password", "db_admin_password"],
            "healthcheck": {"test": ["CMD", "/usr/local/bin/ghost-db-check"],
                            "interval": "5s", "timeout": "3s", "retries": 12},
            "volumes": ["db_data_v2:/var/lib/postgresql/data"]}
        doc["volumes"] = {"db_data_v2": {}}
        doc["secrets"] = {"db_password": {"environment": "GHOST_DB_PASSWORD"},
                          "db_admin_password": {"environment": "GHOST_DB_ADMIN_PASSWORD"}}
    return json.dumps(doc, indent=2) + "\n"


def node_stage(root, cfg, app_port, context):
    from .npm_policy import snapshot
    from .npm_restore import local_manifests
    if not isinstance(cfg, dict) or set(cfg) != {"entry", "files", "port", "health"}:
        raise InvalidInput("invalid_node_export")
    entry, files, port, health = (cfg[k] for k in ("entry", "files", "port", "health"))
    if (not isinstance(files, list) or not 1 <= len(files) <= 32
            or not all(checks.identifier(f, r"[a-zA-Z_][a-zA-Z0-9_-]{0,63}[.](?:cjs|mjs)") for f in files)
            or len(set(files)) != len(files) or entry not in files or type(port) is not int
            or not 1024 <= port <= 65535 or port == app_port
            or not checks.identifier(health, r"/[a-zA-Z0-9_/-]{0,127}") or "//" in health):
        raise InvalidInput("invalid_node_export")
    details, archives, *_ = snapshot(root)
    component = details.get("component")
    with directory(root, *([component] if component else [])) as src:
        for name in files:
            text = read(src, name, 65536)
            if (SECRET.search(name) or re.search(r"(?i)-----BEGIN .*PRIVATE KEY-----|://[^/\s]+:[^/\s]+@|"
                    r"""(?:password|secret|token|api_?key)['"]?\s*[:=]\s*['"\x60]""", text)):
                raise Blocked("possible_secret_in_export_source")
            context["node/src/" + name] = text.encode()
    manifest, lock = local_manifests(details)
    for name, obj in (("package.json", manifest), ("package-lock.json", lock)):
        context["node/" + name] = json.dumps(obj, sort_keys=True).encode()
    context.update({"node/vendor/" + k: v for k, v in archives.items()})
    lines = [f"FROM node:{details['runtime']['node']}-bookworm-slim AS frontend",
             "WORKDIR /srv", "COPY node/package*.json ./", "COPY node/vendor/ ./vendor/",
             "RUN npm ci --offline --ignore-scripts --no-bin-links --no-audit --no-fund --no-update-notifier",
             "COPY --chown=node:node node/src/ ./", "USER node", f"EXPOSE {port}",
             "CMD " + json.dumps(["node", entry])]
    code = (f"fetch('http://127.0.0.1:{port}{health}',{{redirect:'error'}})"
            ".then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))")
    service = dict(build=dict(context=".", target="frontend", network="none"), init=True,
                   ports=[f"127.0.0.1:{port}:{port}"], cap_drop=["ALL"],
                   security_opt=["no-new-privileges:true"],
                   environment={"API_URL": f"http://app:{app_port}", "PORT": str(port)},
                   depends_on={"app": {"condition": "service_healthy"}},
                   healthcheck=dict(test=["CMD", "node", "-e", code], interval="10s", timeout="4s", retries=5))
    return lines, service


def validate_services(services):
    visiting, done, ports = set(), set(), set()

    def visit(name):
        if name in done:
            return
        if name in visiting:
            raise Blocked("compose_dependency_cycle")
        if name not in services:
            raise Blocked("compose_missing_service")
        visiting.add(name)
        service = services[name]
        for binding in service.get("ports", ()):
            host_port = binding.rsplit(":", 1)[0]
            if host_port in ports:
                raise Blocked("compose_duplicate_port")
            ports.add(host_port)
        for child, rule in service.get("depends_on", {}).items():
            visit(child)
            if rule.get("condition") == "service_healthy" and not services[child].get("healthcheck", {}).get("test"):
                raise Blocked("compose_missing_healthcheck")
        visiting.remove(name)
        done.add(name)

    for name in services:
        visit(name)


def plan(root, kind):
    entries = names(root)
    if any(n.lower() in EXISTING or n.lower().startswith("dockerfile.") for n in entries):
        raise Blocked("existing_container_files")
    if CONFIG not in entries:
        raise Blocked("missing_ghost_export_toml")
    raw = read(root, CONFIG, 32768)
    cfg = tomllib.loads(raw)
    if (type(cfg.get("schema_version")) is not int or cfg["schema_version"] != 1 or
            cfg.keys() - {"schema_version", "files", "entry", "port", "health", "postgresql", "node"}):
        raise InvalidInput("invalid_export_config")
    source = source_files(root, cfg.get("files"))
    port, entry = cfg.get("port"), cfg.get("entry")
    health, db = cfg.get("health"), cfg.get("postgresql", False)
    external = db == "external"
    if external:
        db = False
    if (type(port) is not int or not 1024 <= port <= 65535 or type(db) is not bool
            or not isinstance(entry, str) or entry not in source or "/" in entry
            or (health is not None and (not checks.identifier(health, r"/[a-zA-Z0-9_/-]{0,127}") or "//" in health))):
        raise InvalidInput("invalid_export_target")
    discovery = discover(root, analyze(*inputs(root)))
    postgres = any(f["kind"] == "PostgreSQL" for f in discovery.findings)
    if (db or external) and (kind != "compose" or not postgres):
        raise Blocked("postgresql_requires_compose_and_evidence")
    required, inputs_hash = pins(root)
    artifacts = wheels(root, required)
    context = {"src/" + p: b for p, b in source.items()}
    with directory(root, "wheelhouse") as store:
        for wheel in artifacts:
            data = blob(store, wheel.filename)
            if digest(data) != wheel.sha256:
                raise Blocked("wheel_changed", 8)
            context["wheelhouse/" + wheel.filename] = data
    context["requirements.txt"] = "".join(
        f"{n}=={ver} --hash=sha256:{sha}\n" for n, (ver, sha) in sorted(required.items())).encode()
    command = ["python", entry]
    if entry == "manage.py":
        if not any(c["argv"] == ["python", "manage.py", "runserver"] and c["cwd"] == "."
                   for c in discovery.commands):
            raise Blocked("django_command_unconfirmed")
        command += ["runserver", f"0.0.0.0:{port}", "--noreload"]
    tag = ".".join(PYTHON.split(".")[:2])
    dockerfile = [
        f"FROM python:{tag}-slim", "WORKDIR /app",
        "ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1",
        'COPY ["requirements.txt", "/tmp/requirements.txt"]',
        *["COPY " + json.dumps(["wheelhouse/" + w.filename, "/tmp/wheels/"]) for w in artifacts],
        "RUN python -m pip install --no-cache-dir --no-index --only-binary=:all: "
        "--require-hashes --find-links=/tmp/wheels -r /tmp/requirements.txt && python -m pip check",
        *["COPY --chown=65532:65532 " + json.dumps(["src/" + path, "/app/" + path]) for path in source],
        "USER 65532:65532", f"EXPOSE {port}", "CMD " + json.dumps(command)]
    frontend = None
    if "node" in cfg:
        if not health:
            raise Blocked("mixed_export_requires_app_health")
        lines, frontend = node_stage(root, cfg["node"], port, context)
        dockerfile[0] += " AS app"
        dockerfile += lines
    if db:
        context["init.sql"] = DB_INIT.encode()
        context["db-check.sh"] = DB_HEALTH.encode()
    allowed = set(context)
    files = {"Dockerfile": "\n".join(dockerfile) + "\n",
             ".dockerignore": "**\n" + "".join(f"!{p}\n" for p in sorted(allowed))}
    if db:
        files["Dockerfile.db"] = ("FROM postgres:16\n"
                                  "COPY --chmod=0555 db-check.sh /usr/local/bin/ghost-db-check\n"
                                  "COPY --chmod=0444 init.sql /docker-entrypoint-initdb.d/10-ghost.sql\n")
    if kind == "compose":
        doc = json.loads(compose(port, health, db))
        if external:
            app = doc["services"]["app"]
            app["environment"] = {k: "${GHOST_" + k + ":?required}" for k in
                                  ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER")}
            app["environment"]["DB_PASSWORD_FILE"] = "/run/secrets/db_password"
            app["secrets"] = ["db_password"]
            doc["secrets"] = {"db_password": {"environment": "GHOST_DB_PASSWORD"}}
        if frontend:
            doc["services"]["app"]["build"]["target"] = "app"
            doc["services"]["frontend"] = frontend
        validate_services(doc["services"])
        files["compose.yaml"] = json.dumps(doc, indent=2) + "\n"
    report = dict(command="export", schema_version=1, format=kind, output=OUTPUT, read_only=True,
                  files=files, ready=False, exit_code=0, postgres_evidence=postgres,
                  external_database=external, database_container=db, app_health=health, source_sha256=digest(raw.encode()),
                  inputs=inputs_hash, context={k: digest(v) for k, v in context.items()})
    report["plan_id"] = fingerprint(dict(root=state.identity(root), report=report))
    return report, context


def execute(path, kind, dry_run, approval):
    with project(path) as root, state.locked(root, bool(approval)):
        report, context = plan(root, kind)
        if dry_run:
            return report
        if not approval:
            return dict(report, exit_code=5)
        if approval != report["plan_id"]:
            raise Blocked("plan_changed_review_again", 8)
        # Exclusive creation never replaces an existing file or directory.
        os.mkdir(OUTPUT, 0o700, dir_fd=root)
        with directory(root, OUTPUT) as dest:
            contents = {**context, **{p: t.encode() for p, t in report["files"].items()}}
            made = set()
            for path, data in contents.items():
                *parts, name = path.split("/")
                for index, part in enumerate(parts):
                    key = tuple(parts[:index+1])
                    if key not in made:
                        with directory(dest, *parts[:index]) as parent:
                            os.mkdir(part, 0o700, dir_fd=parent)
                        made.add(key)
                with directory(dest, *parts) as parent:
                    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW
                    with os.fdopen(os.open(name, flags, 0o600, dir_fd=parent), "wb") as stream:
                        stream.write(data)
        return dict(report, read_only=False, applied=True)


def describe(report):
    if "error" in report:
        return "Ghost · export · " + report["error"]
    lines = ["Ghost · " + report["format"] + " · " + OUTPUT]
    for name, text in report["files"].items():
        lines.extend([name, text.rstrip()])
    lines.extend(report["context"])
    if report["external_database"]:
        lines.append("Harici PostgreSQL seçildi. Erişim ve TLS ayarları uygulamada doğrulanmalıdır.")
    if report["database_container"]:
        lines.append("Yeni db_data_v2 birimi kullanılır. Eski db_data taşınmaz. İki ayrı sır gerekir.")
    lines.append("Kaynakları sırlar ve dağıtım hakları açısından inceleyin. Docker çalıştırılmadı.")
    if report["read_only"]:
        lines.append("Yeni dizine yazmak için --approve " + report["plan_id"])
    return "\n".join(lines)
