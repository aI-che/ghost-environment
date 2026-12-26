"""Static evidence, separate from the Python installation manifest."""
import ast
import os
import re
import stat
import warnings
from dataclasses import dataclass, field

from .node import node
from .requirements import Analysis
from .scan import directory, names, read


@dataclass
class Discovery:
    findings: list[dict] = field(default_factory=list)
    commands: list[dict] = field(default_factory=list)
    issues: set[str] = field(default_factory=set)

    def add(self, kind: str, source: str, detail: str, confidence="inferred"):
        item = dict(kind=kind, source=source, detail=detail, confidence=confidence)
        if item not in self.findings:
            self.findings.append(item)

    def command(self, argv: list[str], cwd: str, source: str, confidence: str):
        self.commands.append(dict(argv=argv, cwd=cwd, source=source,
                                  confidence=confidence, requires_approval=True))

    def export(self) -> dict:
        return dict(findings=self.findings, commands=self.commands, issues=sorted(self.issues))


def subdir(fd: int, entries: set[str], name: str) -> bool:
    return name in entries and stat.S_ISDIR(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode)


def parse_python(fd: int, filename: str, source: str, out: Discovery) -> ast.Module:
    text = read(fd, filename, 65536)
    try:
        # A SyntaxWarning may contain an entire line with a credential.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        out.issues.add("unparsed:" + source)
        return ast.Module(body=[], type_ignores=[])


def literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def settings_package(tree: ast.Module) -> str | None:
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "setdefault" and len(node.args) == 2
                and literal(node.args[0]) == "DJANGO_SETTINGS_MODULE"):
            module = literal(node.args[1]) or ""
            match = re.fullmatch(r"([a-zA-Z_][a-zA-Z_0-9]{0,63})\.settings", module)
            if match and match[1] not in {"node_modules", "venv", "build", "dist", "__pycache__"}:
                return match[1]
    return None


def inspect_settings(tree: ast.Module, source: str, out: Discovery):
    for stmt in tree.body:
        if not isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            continue
        targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
        if not any(isinstance(t, ast.Name) and t.id == "DATABASES" for t in targets):
            continue
        if not isinstance(stmt.value, ast.Dict):
            out.issues.add("dynamic_database:" + source)
            continue
        for config in stmt.value.values:
            if not isinstance(config, ast.Dict):
                out.issues.add("dynamic_database:" + source)
                continue
            engines = [v for k, v in zip(config.keys, config.values) if literal(k) == "ENGINE"]
            if not engines or not literal(engines[-1]):
                out.issues.add("dynamic_database:" + source)
            elif literal(engines[-1]) in {"django.db.backends.postgresql",
                                         "django.db.backends.postgresql_psycopg2",
                                         "django.contrib.gis.db.backends.postgis"}:
                out.add("PostgreSQL", f"{source}:{engines[-1].lineno}", "DATABASES.ENGINE", "declared")


def django(fd: int, entries: set[str], cwd: str, out: Discovery):
    prefix = "" if cwd == "." else cwd + "/"
    settings = None
    if "manage.py" in entries:
        source = prefix + "manage.py"
        tree = parse_python(fd, "manage.py", source, out)
        settings = settings_package(tree)
        imports = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
                   and n.module == "django.core.management"
                   and any(a.name == "execute_from_command_line" for a in n.names)]
        if imports:
            evidence = f"{source}:{imports[0].lineno}"
            out.add("Django", evidence, "django.core.management")
            out.command(["python", "manage.py", "runserver"], cwd, evidence, "inferred")
        elif settings:
            out.add("Django", source, "DJANGO_SETTINGS_MODULE")
    if "settings.py" in entries:
        source = prefix + "settings.py"
        inspect_settings(parse_python(fd, "settings.py", source, out), source, out)
    for folder in sorted({"config", settings} - {None}):
        if subdir(fd, entries, folder):
            with directory(fd, folder) as child:
                if "settings.py" in names(child):
                    source = prefix + folder + "/settings.py"
                    inspect_settings(parse_python(child, "settings.py", source, out), source, out)


def procfile(fd: int, entries: set[str], cwd: str, out: Discovery):
    """Only report fully recognized commands. No shell parsing or interpolation."""
    if "Procfile" not in entries:
        return
    prefix = "" if cwd == "." else cwd + "/"
    web_lines = read(fd, "Procfile", 16384).splitlines()
    if sum(line.partition(":")[0].strip() == "web" for line in web_lines) > 1:
        out.issues.add("duplicate_web_command:" + prefix + "Procfile")
        return
    for number, raw in enumerate(web_lines, 1):
        key, separator, value = raw.partition(":")
        if not separator or key.strip() != "web":
            continue
        source = f"{prefix}Procfile:{number}"
        command = " ".join(value.split())
        if re.fullmatch(r"python3? manage\.py runserver", command):
            out.add("Django", source, "manage.py runserver")
        elif re.fullmatch(r"(?:npm start|(?:npm|yarn|bun|pnpm) run (?:dev|start|serve)|node (?:server|app|index)\.js)", command):
            out.add("Node.js", source, "web")
        elif not re.fullmatch(r"(?:gunicorn|uvicorn) (?:app|config|project)\.(?:wsgi|asgi)(?::application)?", command):
            out.issues.add("unrecognized_web_command:" + source)
            return
        out.command(command.split(), cwd, source, "declared")
        return


def discover(root: int, model: Analysis) -> Discovery:
    out = Discovery()
    for name in ("django", "psycopg", "psycopg2", "psycopg2-binary", "asyncpg"):
        if name in model.packages:
            source = model.packages[name].evidence[0]["source"]
            if name == "django":
                out.add("Django", source, name, "declared")
            else:
                out.add("PostgreSQL", source, name)
        elif name in model.extra_hints:
            kind = "Django" if name == "django" else "PostgreSQL"
            out.add(kind, model.extra_hints[name], name)
    entries = names(root)
    django(root, entries, ".", out)
    procfile(root, entries, ".", out)
    if subdir(root, entries, "backend"):
        with directory(root, "backend") as child:
            children = names(child)
            django(child, children, "backend", out)
            node(child, children, "backend", out)
            procfile(child, children, "backend", out)
    node(root, entries, ".", out)
    if subdir(root, entries, "frontend"):
        with directory(root, "frontend") as child:
            children = names(child)
            node(child, children, "frontend", out)
            procfile(child, children, "frontend", out)
    return out
