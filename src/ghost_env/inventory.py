"""Read only distribution headers in a conventional Linux .venv."""
import re

from .requirements import NAME, VERSION, normalize
from .scan import InvalidInput, directory, names, read


def inventory(root: int) -> tuple[str, dict[str, str], set[str]]:
    packages = {}
    issues = set()
    with directory(root, ".venv") as venv:
        cfg = read(venv, "pyvenv.cfg", 8192)
        versions = re.findall(rf"(?m)^version[ \t]*=[ \t]*({VERSION})[ \t]*$", cfg)
        if len(versions) != 1 or versions[0].count(".") != 2:
            raise InvalidInput("invalid_venv")
        version = versions[0]
        if not re.search(r"(?im)^include-system-site-packages[ \t]*=[ \t]*false[ \t]*$", cfg):
            issues.add("system_site_packages")
        with directory(venv, "lib", "python" + version.rsplit(".", 1)[0], "site-packages") as site:
            entries = names(site)
            if any(n.endswith((".egg-info", ".egg-link", ".pth")) for n in entries):
                issues.add("additional_import_paths")
            distributions = sorted(n for n in entries if n.endswith(".dist-info"))
            if len(distributions) > 1024:
                raise InvalidInput("too_many_packages")
            budget = 16 * 1024 * 1024
            for entry in distributions:
                with directory(site, entry) as dist:
                    text = read(dist, "METADATA", min(budget, 1024 * 1024))
                budget -= len(text.encode())
                headers = text.splitlines()
                fields = {}
                for line in headers:
                    if not line:
                        break
                    key, _, value = line.partition(":")
                    key = key.lower()
                    if key in {"name", "version"}:
                        if key in fields:
                            raise InvalidInput("duplicate_metadata")
                        fields[key] = value.strip()
                name = fields.get("name", "")
                if not re.fullmatch(NAME, name):
                    raise InvalidInput("invalid_metadata")
                name = normalize(name)
                if name in packages:
                    raise InvalidInput("duplicate_distribution")
                value = fields.get("version", "")
                packages[name] = value if re.fullmatch(VERSION, value) else "unknown"
    return version, packages, issues
