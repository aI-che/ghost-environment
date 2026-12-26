"""Compare validated installed metadata, never importing an environment."""
from email.parser import BytesHeaderParser
import json

from . import npm_restore, state
from .npm_graph import require
from .policy import PYTHON, blob
from .requirements import normalize
from .scan import directory, names, read


def inventory(root, entry, npm):
    check = npm_restore.check_entry if npm else state.check_entry
    check(root, entry)
    result = {}

    def modules(fd, prefix="", scope=""):
        for name in sorted(names(fd)):
            with directory(fd, name) as child:
                if name.startswith("@") and not scope:
                    modules(child, prefix, name + "/")
                    continue
                path = prefix + scope + name
                data = json.loads(read(child, "package.json", 1024**2))
                require(data["name"] == scope + name, "invalid_installed_package", 8)
                result[path] = data["version"]
                if "node_modules" in names(child):
                    with directory(child, "node_modules") as nested:
                        modules(nested, path + "/node_modules/")

    if npm:
        with directory(root, npm_restore.STORE, entry["id"], "app", "node_modules") as fd:
            modules(fd)
    else:
        runtime = "python" + ".".join(PYTHON.split(".")[:2])
        with directory(root, ".ghost", entry["id"], "venv", "lib", runtime, "site-packages") as fd:
            for name in sorted(names(fd)):
                if name.endswith(".dist-info"):
                    with directory(fd, name) as dist:
                        info = BytesHeaderParser().parsebytes(blob(dist, "METADATA"))
                    result[normalize(info["Name"])] = info["Version"]
    check(root, entry)
    return result


def compare(root, entries, target, npm):
    matches = [e for e in entries if e["id"] == target]
    require(len(matches) == 1, "unknown_snapshot")
    old = inventory(root, matches[0], npm)
    current = inventory(root, entries[-1], npm)
    return [dict(package=name, before=old.get(name), after=current.get(name),
                 change="added" if name not in old else "removed" if name not in current else "changed")
            for name in sorted(old.keys() | current.keys()) if old.get(name) != current.get(name)]
