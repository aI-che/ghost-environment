"""Local, opt-in observations. No subprocess, dynamic loading or network calls."""
import os
import sys
from pathlib import Path

ARCH = sys.implementation._multiarch
LIB_DIRS = tuple(Path(root) / suffix for root in ("/usr/lib", "/lib", "/usr/local/lib")
                 for suffix in (ARCH, ""))
TCP_TABLES = (Path("/proc/net/tcp"), Path("/proc/net/tcp6"))


def library(name):
    uncertain = False
    for base in LIB_DIRS:
        try:
            path = (base / name).resolve(strict=True)
            if any(path.is_relative_to(d.resolve()) for d in LIB_DIRS) and path.is_file():
                return "file_present"
            uncertain = True
        except FileNotFoundError:
            continue
        except (OSError, RuntimeError):
            uncertain = True
    return "unknown" if uncertain else "not_found_in_search_paths"


def listeners(wanted):
    found = set()
    complete = True
    for path in TCP_TABLES:
        try:
            with path.open("rb") as table:
                if b"local_address" not in table.readline(1024):
                    complete = False
                    continue
                for i, line in enumerate(table):
                    if i >= 32768:
                        complete = False
                        break
                    fields = line.split()
                    if fields[3] == b"0A":
                        port = str(int(fields[1].split(b":")[1], 16))
                        if port in wanted:
                            found.add(port)
        except (OSError, IndexError, ValueError):
            complete = False
    return {p: "listening" if p in found else ("not_listening" if complete else "unknown")
            for p in wanted}


def observe(rows, system, environment):
    issues = set()
    keys = set(os.environ) if environment else set()
    ports = {r["name"] for r in rows if r["kind"] == "port" and r["role"] == "listen"}
    states = listeners(ports) if system and ports else {}
    for row in rows:
        name = row["name"]
        kind = row["kind"]
        if kind == "environment" and environment:
            row["observed"] = "present" if name in keys else "absent"
            if name not in keys and row["role"] == "required":
                issues.add("required_variable_absent:" + name)
        elif kind == "library" and system:
            row["observed"] = library(name)
            if row["observed"] == "unknown" or (
                row["observed"] != "file_present" and row["confidence"] == "declared"
            ):
                issues.add("library_unverified:" + name)
        elif kind == "port" and row["role"] == "listen" and system:
            row["observed"] = states[name]
            if states[name] != "not_listening":
                issues.add("port_" + states[name] + ":" + name)
    return issues
