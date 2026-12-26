"""F1 accepts only numeric release clauses. Unsupported syntax stays unresolved."""
import re
import tomllib
from dataclasses import dataclass, field

from .scan import InvalidInput

NAME = r"[a-zA-Z0-9](?:[a-zA-Z0-9._-]{0,126}[a-zA-Z0-9])?"
VERSION = r"[0-9]{1,8}(?:\.[0-9]{1,8}){0,3}"
CLAUSE = re.compile(rf"(==|>=|<=|>|<)\s*({VERSION})")
HASH = re.compile(r"\s+--hash=sha256:([A-Fa-f0-9]{64})(?=\s|$)")
Release = tuple[int, ...]


def normalize(name: str) -> str:
    return re.sub(r"[._-]+", "-", name).lower()


def release(text: str) -> Release:
    parts = tuple(map(int, text.split(".")))
    return parts + (0,) * (4 - len(parts))


@dataclass
class Requirement:
    evidence: list[dict] = field(default_factory=list)
    lower: tuple[Release, bool] | None = None
    upper: tuple[Release, bool] | None = None

    def add(self, spec: str, source: str, scope: str, hashes=()) -> bool:
        if len(spec) > 512:
            return False
        clauses = []
        if spec:
            for item in spec.split(","):
                match = CLAUSE.fullmatch(item.strip())
                if not match:
                    return False
                clauses.append(match.groups())
        for op, version in clauses:
            value = release(version)
            if op in ("==", ">", ">="):
                bound = (value, op == ">")
                self.lower = max(self.lower or bound, bound)
            if op in ("==", "<", "<="):
                bound = (value, op != "<")
                self.upper = min(self.upper or bound, bound)
        self.evidence.append(dict(source=source, scope=scope, confidence="declared",
                                  constraint=",".join(op + v for op, v in clauses),
                                  sha256=sorted(set(hashes))))
        return True

    def status(self, observed: str | None) -> str:
        if self.lower and self.upper and self.lower >= self.upper:
            return "conflict"
        if observed is None:
            return "unobserved"
        if not re.fullmatch(VERSION, observed):
            return "unresolved"
        value = release(observed)
        if ((self.lower and (value, False) < self.lower) or
                (self.upper and (value, True) > self.upper)):
            return "mismatch"
        return "match"


@dataclass
class Analysis:
    python: Requirement = field(default_factory=Requirement)
    packages: dict[str, Requirement] = field(default_factory=dict)
    issues: set[str] = field(default_factory=set)
    count: int = 0
    extra_hints: dict[str, str] = field(default_factory=dict)

    def dependency(self, item: str, source: str, scope: str, *, pip=False):
        self.count += 1
        if self.count > 4096:
            raise InvalidInput("too_many_requirements")
        if not isinstance(item, str) or len(item) > 4096:
            self.issues.add("unsupported:" + source)
            return
        text = item.strip()
        hashes = []
        if pip:
            hashes = HASH.findall(text)
            if hashes:
                start = HASH.search(text).start()
                if HASH.sub("", text[start:]).strip():
                    self.issues.add("unsupported:" + source)
                    return
                text = text[:start].strip()
        # Recognize the package only. Extras still block automatic resolution.
        extra = re.fullmatch(rf"({NAME})\[[a-zA-Z0-9._, -]{{1,128}}\]([0-9.,<>=!~ ]*)", text)
        if extra:
            self.extra_hints.setdefault(normalize(extra[1]), source)
        match = re.fullmatch(rf"({NAME})(.*)", text)
        if match:
            name = normalize(match[1])
            req = self.packages.get(name, Requirement())
            if req.add(match[2].strip(), source, scope, hashes):
                self.packages[name] = req
                return
        self.issues.add("unsupported:" + source)

    def load_project(self, data: dict):
        table = data.get("project", {})
        if not isinstance(table, dict):
            raise InvalidInput("invalid_project")
        if "requires-python" in table:
            value = table["requires-python"]
            if not isinstance(value, str) or not value.strip() or not self.python.add(
                value.strip(), "pyproject.toml:project.requires-python", "runtime"
            ):
                self.issues.add("unsupported:pyproject.toml:project.requires-python")
        deps = table.get("dependencies", [])
        if not isinstance(deps, list):
            raise InvalidInput("invalid_dependencies")
        for i, item in enumerate(deps):
            self.dependency(item, f"pyproject.toml:project.dependencies[{i}]", "runtime")
        if set_checked(table.get("dynamic", [])) & {"dependencies", "requires-python"}:
            self.issues.add("dynamic_metadata")
        if table.get("optional-dependencies") or data.get("dependency-groups"):
            self.issues.add("optional_groups")
        if isinstance(data.get("tool"), dict) and "poetry" in data["tool"]:
            self.issues.add("legacy_metadata")


def set_checked(items) -> set[str]:
    if not isinstance(items, list) or any(not isinstance(i, str) for i in items):
        raise InvalidInput("invalid_dynamic")
    return set(items)


def analyze(files: dict[str, str], warnings: set[str]) -> Analysis:
    result = Analysis(issues=warnings.copy())
    for name, text in sorted(files.items()):
        if name == "ghost.toml":
            config = tomllib.loads(text)
            version = config.get("schema_version")
            if type(version) is not int or version != 1:
                raise InvalidInput("unsupported_schema")
            if config.keys() - {"schema_version"}:
                result.issues.add("ghost_fields_not_supported")
        elif name == "pyproject.toml":
            result.load_project(tomllib.loads(text))
        elif name == ".python-version":
            value = text.strip()
            if re.fullmatch(r"[0-9]{1,8}\.[0-9]{1,8}", value):
                major, minor = map(int, value.split("."))
                spec = f">={value},<{major}.{minor+1}"
            elif re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,8}){2}", value):
                spec = "==" + value
            else:
                spec = ""
            if not spec or not result.python.add(spec, name, "runtime"):
                result.issues.add("unsupported:.python-version")
        else:
            scope = {"requirements-dev.txt": "dev", "requirements-test.txt": "test"}.get(name, "runtime")
            continuation = False
            for i, raw in enumerate(text.splitlines(), 1):
                line = re.split(r"(?<=\s)#", raw, maxsplit=1)[0].strip()
                skip = continuation
                continuation = line.endswith("\\")
                if len(result.issues) > 4096:
                    raise InvalidInput("too_many_requirements")
                if skip or continuation:
                    result.issues.add(f"unsupported:{name}:{i}")
                elif line and not line.startswith("#"):
                    result.dependency(line, f"{name}:{i}", scope, pip=True)
    if sum(len(req.evidence) for req in result.packages.values()) + len(result.issues) > 4096:
        raise InvalidInput("too_many_requirements")
    if not result.packages and not result.python.evidence:
        result.issues.add("no_supported_declarations")
    return result
