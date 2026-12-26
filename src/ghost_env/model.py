"""Shared requirement records. Only declared Python inputs can yield an F2 pin."""
from dataclasses import asdict, dataclass, field
import re

from .requirements import VERSION, Analysis, Requirement


@dataclass(frozen=True)
class Pin:
    version: str | None = None
    sha256: str | None = None
    issue: str | None = None


def resolve_pin(req: Requirement) -> Pin:
    """Mirror the F2 grammar without consulting inventory or import hints."""
    exact = set()
    for e in req.evidence:
        if e["source"].startswith("pyproject.toml:"):
            continue
        match = re.fullmatch(f"==({VERSION})", e["constraint"])
        if not match or len(e["sha256"]) != 1:
            return Pin(issue="pin_required")
        exact.add((match[1], e["sha256"][0].lower()))
    if not exact:
        return Pin(issue="pin_missing")
    if len(exact) > 1:
        return Pin(issue="hash_conflict" if len({v for v, _ in exact}) == 1 else "pin_conflict")
    version, sha = exact.pop()
    if req.status(version) != "match":
        return Pin(issue="pin_conflict")
    return Pin(version, sha)


@dataclass(frozen=True)
class Observation:
    source: str
    value: str


@dataclass
class Record:
    kind: str
    name: str
    component: str = "."
    role: str = ""
    evidence: list[dict] = field(default_factory=list)
    observation: Observation | None = None
    status: str = "unobserved"
    pin: Pin | None = None
    related: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)
    # Only used by the Python projection, never derived from reported observations.
    declaration: Requirement | None = field(default=None, repr=False)

    @property
    def key(self):
        return ":".join(part for part in (self.kind, self.component if self.component != "." else "",
                                           self.name, self.role if self.kind == "port" else "") if part)

    def support(self, source, detail, confidence="inferred", scope="runtime"):
        item = dict(source=source, detail=detail, confidence=confidence, scope=scope)
        if item not in self.evidence:
            self.evidence.append(item)

    @property
    def confidence(self):
        levels = {e["confidence"] for e in self.evidence}
        return "declared" if "declared" in levels else "inferred" if levels else "observed_only"

    def export(self):
        return dict(id=self.key, kind=self.kind, name=self.name, component=self.component,
                    role=self.role, scopes=sorted({e["scope"] for e in self.evidence}),
                    confidence=self.confidence, evidence=self.evidence,
                    observation=asdict(self.observation) if self.observation else None,
                    constraints=sorted({e["constraint"] for e in self.evidence if e.get("constraint")}),
                    pin=asdict(self.pin) if self.pin else None, status=self.status,
                    related=sorted(self.related), conflicts=sorted(set(self.conflicts)), uncertainties=sorted(set(self.uncertainties)))


@dataclass
class Catalog:
    records: dict[str, Record] = field(default_factory=dict)
    issues: set[str] = field(default_factory=set)
    python_issues: set[str] = field(default_factory=set)

    def get(self, kind, name, component=".", role="") -> Record:
        item = Record(kind, name, component, role)
        return self.records.setdefault(item.key, item)

    @classmethod
    def from_python(cls, model: Analysis):
        result = cls(issues=set(model.issues), python_issues=set(model.issues))
        result.declare("runtime", "python", model.python)
        for name, req in sorted(model.packages.items()):
            result.declare("package", name, req)
        return result

    def declare(self, kind, name, req):
        item = self.get(kind, name)
        item.declaration = req
        item.evidence = list(req.evidence)
        item.status = req.status(None) if req.evidence else "unspecified"
        if item.status == "conflict":
            item.conflicts.append("incompatible_constraints")
        if kind == "package":
            item.pin = resolve_pin(req)
            if item.pin.issue in {"pin_conflict", "hash_conflict"}:
                item.conflicts.append(item.pin.issue)
            elif item.pin.issue:
                item.uncertainties.append(item.pin.issue)

    @property
    def runtime(self):
        return self.records["runtime:python"]

    @property
    def packages(self):
        return [item for item in self.records.values()
                if item.kind == "package" and item.declaration is not None]

    def restore_checks(self, version):
        """Ordered F2 blockers as (reason, record, exit code), before any I/O."""
        if self.python_issues or not self.packages:
            yield "unsupported_or_empty_requirements", None, 4
        if self.runtime.declaration.status(version) != "match":
            yield "python_version_mismatch", self.runtime.key, 4
        for item in self.packages:
            if item.pin.issue == "pin_required":
                yield "exact_version_and_one_sha256_required:" + item.name, item.key, 2
            elif item.pin.issue:
                yield "missing_or_conflicting_pin:" + item.name, item.key, 4
        if len(self.packages) > 256:
            yield "too_many_pins", None, 4

    def manifest(self):
        return dict(schema_version=1, ecosystem="python", python=self.runtime.evidence,
                    dependencies=[dict(name=r.name, evidence=r.evidence) for r in self.packages])

    def inspect_python(self, runtime, installed, inspect, incomplete):
        py = self.runtime
        py.observation = Observation(".venv/pyvenv.cfg" if inspect else "cli", runtime)
        if py.evidence:
            py.status = py.declaration.status(runtime)
        else:
            py.uncertainties.append("runtime_unspecified")
        for item in self.packages:
            value = installed.get(item.name)
            item.status = item.declaration.status(value)
            if inspect and item.status == "unobserved":
                item.status = "unresolved" if incomplete else "missing"
            if value is not None:
                item.observation = Observation(".venv:METADATA", value)
            if item.status in {"unresolved", "unobserved"}:
                item.uncertainties.append(item.status)
        for name, value in sorted(installed.items()):
            if "package:" + name not in self.records:
                extra = self.get("package", name)
                extra.status = "undeclared"
                extra.observation = Observation(".venv:METADATA", value)
                extra.uncertainties.append("possibly_transitive")
