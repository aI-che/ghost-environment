"""Validate reachable npm lock v3 locations without executing project code."""
import re

from .policy import Blocked

PART = r"[a-z0-9][a-z0-9._-]{0,63}"
NAME = rf"(?:@{PART}/)?{PART}"
NUM = r"(?:0|[1-9][0-9]{0,5})"
VERSION = rf"{NUM}\.{NUM}\.{NUM}"
SEP = "/node_modules/"


def require(ok, reason, code=4):
    if not ok:
        raise Blocked(reason, code)


def version_parts(version):
    return tuple(map(int, version.split(".")))


def matches(version, spec):
    """Stable releases only. Unsupported npm syntax never silently becomes '*'. """
    require(isinstance(spec, str) and 0 < len(spec) <= 128, "unsupported_npm_range")
    actual = version_parts(version)
    alternatives = []
    for group in spec.split("||"):
        terms = group.split()
        require(terms, "unsupported_npm_range")
        allowed = True
        for part in terms:
            if part in {"*", "x", "X"}:
                continue
            match = re.fullmatch(rf"(>=|<=|>|<|=|\^|~|v)?({NUM}(?:\.{NUM}){{0,2}})(\.[xX*])?", part)
            require(match, "unsupported_npm_range")
            op, value, wildcard = match.groups()
            nums = version_parts(value)
            require(not wildcard or (not op and len(nums) < 3), "unsupported_npm_range")
            low = nums + (0,) * (3 - len(nums))
            if op in (None, "v", "="):
                allowed &= actual[:len(nums)] == nums
            elif op in ("^", "~"):
                width = min(2, len(nums)) if op == "~" else next(
                    (i + 1 for i, n in enumerate(nums) if n), len(nums))
                allowed &= actual >= low and actual[:width] == low[:width]
            else:
                prefix = actual[:len(nums)]
                allowed &= {">=": prefix >= nums, "<=": prefix <= nums,
                            ">": prefix > nums, "<": prefix < nums}[op]
        alternatives.append(allowed)
    return any(alternatives)


def filename(name, version):
    return f"{name.replace('/', '-')}-{version}.tgz"


def location(path):
    require(path.startswith("node_modules/"), "unsafe_npm_location", 8)
    parts = path[len("node_modules/"):].split(SEP)
    require(len(parts) <= 8 and all(re.fullmatch(NAME, p) and
            p.split("/")[-1] != "node_modules" for p in parts), "unsafe_npm_location", 8)
    return parts


def graph(packages, deps):
    require(deps and 1 < len(packages) <= 257, "npm_graph_limit")
    nodes = {}
    for path, item in packages.items():
        if path == "":
            continue
        parts = location(path)
        name = parts[-1]
        require(isinstance(item, dict) and item.get("name", name) == name
                and isinstance(item.get("dependencies", {}), dict), "unsupported_npm_entry")
        ver = item.get("version")
        require(isinstance(ver, str) and re.fullmatch(VERSION, ver), "npm_exact_version_required")
        local = "file:vendor/" + filename(name, ver)
        remote = f"https://registry.npmjs.org/{name}/-/{name.split('/')[-1]}-{ver}.tgz"
        require(item.get("resolved") in (local, remote), "unsupported_npm_source")
        key = SEP.join(parts)
        nodes[key] = dict(name=name, version=ver, source=local, requires=item.get("dependencies", {}),
                          path=key, targets={})
    # A nested dependency may shadow an ancestor, but an invalid nearest version
    # must never be skipped to make a more distant candidate appear usable.
    seen = set()
    todo = [("", deps)]
    while todo:
        parent, requirements = todo.pop()
        ancestors = parent.split(SEP) if parent else []
        for name, spec in requirements.items():
            require(re.fullmatch(NAME, name) and name.split("/")[-1] != "node_modules"
                    and isinstance(spec, str), "unsupported_npm_dependency")
            for depth in range(len(ancestors), -1, -1):
                child = SEP.join([*ancestors[:depth], name])
                if child in nodes:
                    break
            else:
                raise Blocked("npm_dependency_missing", 8)
            node = nodes[child]
            if spec.startswith("file:"):
                require(not parent and spec == node["source"] ==
                        packages["node_modules/" + child]["resolved"], "unsupported_npm_source")
            else:
                require(matches(node["version"], spec), "npm_dependency_version_mismatch", 8)
            if parent:
                nodes[parent]["targets"][name] = child
            if child not in seen:
                seen.add(child)
                todo.append((child, node["requires"]))
    require(seen == nodes.keys(), "unreachable_npm_package", 8)
    return nodes
