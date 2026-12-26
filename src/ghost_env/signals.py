"""Bounded source analysis. Hints never become install requests."""
import ast
import os
import re
import stat
import sys
from dataclasses import dataclass, field

from .discovery import parse_python, literal
from .requirements import normalize
from .scan import directory, names, read, InvalidInput

ENV_NAME = r"[A-Za-z_][A-Za-z_0-9]{0,95}"
SONAME = r"lib[a-zA-Z0-9_+.-]{1,64}\.so(?:\.[0-9]{1,6}){0,4}"
JS_SUFFIXES = (".js", ".ts", ".jsx", ".tsx", ".cjs", ".mjs")
FOLDERS = {"src", "app", "backend", "frontend", "config", "server", "api", "lib", "settings"}
IGNORE = {"venv", "env", "node_modules", "build", "dist", "vendor", "secrets",
          "credentials", "migrations", "__pycache__", "test", "tests", "site-packages"}
SERVICES = {"psycopg": "PostgreSQL", "psycopg2": "PostgreSQL", "asyncpg": "PostgreSQL",
            "redis": "Redis", "pymysql": "MySQL", "pymongo": "MongoDB"}
ALIASES = {"yaml": "pyyaml", "PIL": "pillow", "sklearn": "scikit-learn",
           "dotenv": "python-dotenv", "cv2": "opencv-python"}


@dataclass
class Evidence:
    rows: dict = field(default_factory=dict)
    issues: set = field(default_factory=set)
    # Preserve per-source strength before the legacy view collapses evidence.
    origins: dict = field(default_factory=dict)
    truncated: set = field(default_factory=set)

    def add(self, kind, name, source, level="inferred", role=""):
        origin_key = (kind, name, role if kind == "port" else "")
        origins = self.origins.setdefault(origin_key, [])
        origin = (source, level, role)
        if origin not in origins:
            if len(origins) < 8:
                origins.append(origin)
            else:
                self.truncated.add(origin_key)
        if kind == "environment":
            priority = ("optional", "referenced", "required")
            for other in priority:
                if (kind, name, other) in self.rows:
                    previous = self.rows.pop((kind, name, other))
                    role = max((role, other), key=priority.index)
                    previous["role"] = role
                    self.rows[kind, name, role] = previous
                    break
        key = kind, name, role
        if len(self.rows) >= 1024 and key not in self.rows:
            raise InvalidInput("too_many_signals")
        row = self.rows.setdefault(key, dict(kind=kind, name=name, role=role,
                                             confidence=level, sources=[]))
        if level == "declared":
            row["confidence"] = level
        if len(row["sources"]) < 8 and source not in row["sources"]:
            row["sources"].append(source)

    def port(self, value, source, role):
        if type(value) in (str, int) and re.fullmatch("[0-9]{1,5}", str(value)):
            if 0 < int(value) <= 65535:
                self.add("port", str(int(value)), source, "declared", role)
            else:
                self.issues.add("invalid_port:" + source)

    def export(self):
        return [self.rows[k] for k in sorted(self.rows)]


def dotted(node):
    parts = []
    while isinstance(node, ast.Attribute) and len(parts) < 5:
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return ".".join([node.id, *reversed(parts)])
    return ""


def constant(node):
    return node.value if isinstance(node, ast.Constant) else None


def python_signals(tree, path, local, declared, out):
    aliases = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for item in n.names:
                if item.asname and item.name in {"os", "ctypes"}:
                    aliases[item.asname] = item.name
        elif isinstance(n, ast.ImportFrom) and not n.level and n.module in {"os", "ctypes"}:
            for item in n.names:
                aliases[item.asname or item.name] = n.module + "." + item.name

    def resolve(node):
        first, sep, rest = dotted(node).partition(".")
        return aliases.get(first, first) + sep + rest

    for n in ast.walk(tree):
        if not isinstance(n, ast.stmt | ast.expr):
            continue
        source = f"{path}:{n.lineno}"
        modules = []
        if isinstance(n, ast.Import):
            modules = [item.name for item in n.names]
        elif isinstance(n, ast.ImportFrom) and not n.level and n.module:
            modules = [n.module]
        for module in modules:
            name = module.split(".")[0]
            if name in sys.stdlib_module_names or name in local or not re.fullmatch(ENV_NAME, name):
                continue
            package = ALIASES.get(name, normalize(name))
            role = "declared_candidate" if package in declared else "unmapped"
            out.add("import", name, source, role=role)
            if name in SERVICES:
                out.add("service", SERVICES[name], source)
            if name in {"psycopg", "psycopg2"}:
                out.add("library", "libpq.so.5", source)

        key = None
        role = "required"
        if (isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load)
                and resolve(n.value) == "os.environ"):
            key = n.slice
        elif isinstance(n, ast.Call):
            fn = resolve(n.func)
            if fn in {"os.getenv", "os.environ.get", "env", "config", "env.str", "env.int", "env.bool"}:
                if n.args:
                    key = n.args[0]
                    role = "optional" if len(n.args) > 1 or any(
                        kw.arg == "default" for kw in n.keywords
                    ) else ("referenced" if fn.startswith("os.") else "required")
            if fn in {"ctypes.CDLL", "ctypes.PyDLL", "ctypes.cdll.LoadLibrary"} and n.args:
                lib = literal(n.args[0])
                if lib and re.fullmatch(SONAME, lib):
                    out.add("library", lib, source, "declared")
            if fn.endswith((".run", ".listen", ".run_app")) or fn == "run":
                for kw in n.keywords:
                    if kw.arg == "port":
                        out.port(constant(kw.value), source, "listen")
                if fn.endswith(".listen") and n.args:
                    out.port(constant(n.args[0]), source, "listen")
            if fn.endswith(".bind") and n.args and isinstance(n.args[0], ast.Tuple) and len(n.args[0].elts) == 2:
                out.port(constant(n.args[0].elts[1]), source, "listen")
        elif isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PORT" for t in n.targets):
            out.port(constant(n.value), source, "listen")
        elif isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values):
                if literal(k) == "PORT":
                    out.port(constant(v), f"{path}:{v.lineno}", "connect")
        if key is not None:
            var = literal(key)
            if var and re.fullmatch(ENV_NAME, var):
                out.add("environment", var, source, role=role)
            else:
                out.issues.add("dynamic_variable:" + source)


def sources(root, model, discovery):
    out = Evidence()
    local = set()
    files = []
    visited = 0
    probes = 0

    def walk(fd, parts):
        nonlocal visited, probes
        visited += 1
        if visited > 64:
            raise InvalidInput("source_directory_limit")
        entries = names(fd)
        for entry in sorted(entries):
            if entry.lower() in IGNORE or entry in {"setup.py", "sitecustomize.py", "usercustomize.py", "secrets.py", "credentials.py"}:
                continue
            if not (re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,63}(?:\.py)?", entry) or
                    entry.endswith(JS_SUFFIXES) and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]{0,63}", entry.rsplit(".", 1)[0])):
                continue
            probes += 1
            if probes > 4096:
                raise InvalidInput("source_probe_limit")
            info = os.stat(entry, dir_fd=fd, follow_symlinks=False)
            if "." in entry and stat.S_ISREG(info.st_mode):
                if len(files) >= 128:
                    raise InvalidInput("source_file_limit")
                if info.st_size > 65536:
                    out.issues.add("oversized_source:" + "/".join((*parts, entry)))
                    continue
                files.append((*parts, entry))
                if entry.endswith(".py") and (not parts or parts[-1] in {"src", "backend"}):
                    local.add(entry[:-3])
            elif stat.S_ISDIR(info.st_mode) and len(parts) < 4:
                with directory(fd, entry) as child:
                    if entry not in FOLDERS:
                        try:
                            os.stat("__init__.py", dir_fd=child, follow_symlinks=False)
                        except FileNotFoundError:
                            continue
                    local.add(entry)
                    walk(child, (*parts, entry))

    walk(root, ())
    for *parts, filename in files:
        path = "/".join((*parts, filename))
        with directory(root, *parts) as parent:
            if not filename.endswith(".py"):
                javascript(read(parent, filename, 65536), path, out)
                continue
            tree = parse_python(parent, filename, path, out)
        python_signals(tree, path, local, model.packages, out)
    for item in discovery.findings:
        if item["kind"] == "PostgreSQL":
            out.add("service", "PostgreSQL", item["source"], item["confidence"])
            if item["detail"] in {"psycopg", "psycopg2"}:
                out.add("library", "libpq.so.5", item["source"])
        elif item["kind"] == "port":
            out.port(item["detail"], item["source"], "listen")
    return out

# Complete single-line forms only. Never display JS source or values.
JS_PACKAGE = r"(?:@[a-z0-9._-]{1,64}/)?[a-z0-9][a-z0-9._-]{0,63}"
JS_IMPORT = re.compile(
    r"""(?:import\s+(?:[\w{},* $]+\s+from\s+)?|(?:const|let|var)\s+[\w{}, $]+\s*=\s*require\(\s*)"""
    rf"""['"]({JS_PACKAGE})['"]\s*\)?\s*;?""")
JS_ENV = re.compile(r"(?:const|let|var)\s+[\w$]+\s*=\s*(?:process\.env|import\.meta\.env)\.("
                    + ENV_NAME + r")\s*(?:(\?\?|\|\|)\s*.+?)?;?")
JS_CORE = set("fs path os http https url crypto net tls stream util events assert buffer child_process "
              "process zlib readline module cluster dns worker_threads timers querystring console".split())


def javascript(text, path, out):
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if line.startswith("//"):
            continue
        if "`" in line or "/*" in line or line.endswith(chr(92)):
            out.issues.add("partial_javascript:" + path)
            break
        if len(line) > 2048:
            out.issues.add("partial_javascript:" + path)
            continue
        source = f"{path}:{i}"
        match = JS_IMPORT.fullmatch(line)
        if match and match[1] not in JS_CORE:
            out.add("node_import", match[1], source, role="unmapped")
            service = {"pg": "PostgreSQL", "postgres": "PostgreSQL", "ioredis": "Redis",
                       "redis": "Redis", "mongodb": "MongoDB", "mysql2": "MySQL"}.get(match[1])
            if service:
                out.add("service", service, source)
        variable = JS_ENV.fullmatch(line)
        if variable:
            out.add("environment", variable[1], source, role="optional" if variable[2] else "referenced")
        port = re.match(r"(?:app|server)\.listen\(\s*([0-9]{1,5})\s*[,)]", line)
        if port:
            out.port(port[1], source, "listen")
