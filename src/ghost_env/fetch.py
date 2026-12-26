"""Opt-in downloads from two fixed HTTPS origins. Never resolve unpinned packages."""
import base64
import hashlib
import http.client
import os
import re
import ssl
import tomllib
import time

from . import npm_policy, state
from .bundle import write_new
from .npm_graph import require
from .policy import Blocked, MAX_WHEEL, blob, digest, fingerprint, pins, wheels
from .scan import directory, names, project, read

CONFIG = "ghost.fetch.toml"


def remaining(deadline):
    seconds = deadline - time.monotonic()
    require(seconds > 0, "download_time_limit")
    return min(15, seconds)


def download(url, size, deadline):
    host, path = url.removeprefix("https://").split("/", 1)
    require(host in {"files.pythonhosted.org", "registry.npmjs.org"}, "invalid_origin")
    conn = http.client.HTTPSConnection(host, timeout=remaining(deadline), context=ssl.create_default_context())
    try:
        conn.request("GET", "/" + path, headers={"Accept-Encoding": "identity"})
        response = conn.getresponse()
        require(response.status == 200 and response.getheader("Content-Length") == str(size)
                and not response.getheader("Transfer-Encoding") and not response.getheader("Content-Encoding"),
                "unexpected_download_response")
        body = bytearray()
        while len(body) < size:
            timeout = remaining(deadline)
            if conn.sock is not None:
                conn.sock.settimeout(timeout)
            chunk = response.read1(min(65536, size - len(body)))
            if not chunk:
                break
            body.extend(chunk)
        remaining(deadline)
        require(len(body) == size, "download_size_mismatch", 8)
        return bytes(body)
    except (OSError, http.client.HTTPException) as exc:
        raise Blocked("download_failed") from exc
    finally:
        conn.close()


def check(data, value):
    actual = ("sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
              if value.startswith("sha512-") else digest(data))
    require(value == actual, "artifact_integrity_mismatch", 8)


def plan(root):
    require(CONFIG in names(root), "missing_fetch_manifest")
    raw = read(root, CONFIG, 65536)
    cfg = tomllib.loads(raw)
    require(set(cfg) == {"downloads"} and isinstance(cfg["downloads"], list)
            and 0 < len(cfg["downloads"]) <= 128, "invalid_fetch_manifest")
    required, key = pins(root)
    npm, = npm_policy.snapshot(root, catalog=True)
    component = npm.get("component")
    targets = {"wheelhouse": [], "vendor": [component] if component else []}
    expected = {}
    for name, (version, sha) in required.items():
        expected[name.replace("-", "_") + "-" + version + "-py3-none-any.whl"] = ("wheelhouse", sha)
    for filename, (_, sri) in npm["files"].items():
        expected[filename] = ("vendor", sri)
    sources = {}
    for item in cfg["downloads"]:
        require(isinstance(item, dict) and set(item) == {"file", "url", "size"}
                and isinstance(item["file"], str) and item["file"] in expected
                and item["file"] not in sources and type(item["size"]) is int
                and 0 < item["size"] <= MAX_WHEEL and isinstance(item["url"], str), "invalid_download")
        file, url = item["file"], item["url"]
        if file.endswith(".whl"):
            require(re.fullmatch(r"https://files\.pythonhosted\.org/packages/[a-f0-9]{2}/[a-f0-9]{2}/[a-f0-9]{60}/"
                                 + re.escape(file), url), "invalid_python_origin")
        else:
            require(url.startswith("https://registry.npmjs.org/") and url == npm["files"][file][0],
                    "invalid_npm_origin")
        sources[file] = item
    missing, stored, total = [], {"vendor": {}, "wheelhouse": {}}, 0
    for folder, parts in targets.items():
        with directory(root, *parts) as parent:
            exists = folder in names(parent)
            with directory(parent, *([folder] if exists else [])) as fd:
                local = names(fd) if exists else set()
                for file, (target, sha) in sorted(expected.items()):
                    if target != folder:
                        continue
                    if file in local:
                        body = blob(fd, file)
                        check(body, sha)
                        stored[folder][file] = body
                        total += len(body)
                    else:
                        require(file in sources, "download_metadata_required")
                        missing.append(dict(sources[file], integrity=sha, folder=folder))
                        total += sources[file]["size"]
                    require(total <= 128 * 1024**2, "download_budget_exceeded")
    report = dict(command="fetch", schema_version=1, downloads=missing, targets=targets,
                  bytes=sum(i["size"] for i in missing), read_only=True, exit_code=0,
                  action="download" if missing else "noop")
    if missing:
        free = os.fstatvfs(root)
        require(free.f_bavail * free.f_frsize >= report["bytes"] + 1024**2, "insufficient_space")
    report["plan_id"] = fingerprint(dict(report=report, root=state.identity(root), python=key,
                                         npm=npm, config=digest(raw.encode())))
    return report, stored, required


def execute(path, command, dry_run, approval):
    with project(path) as root, state.locked(root, bool(approval)):
        report, stored, required = plan(root)
        if dry_run or not report["downloads"]:
            return report
        if not approval:
            return dict(report, exit_code=5)
        require(approval == report["plan_id"], "plan_changed_review_again", 8)
        deadline = time.monotonic() + 120
        for item in report["downloads"]:
            data = download(item["url"], item["size"], deadline)
            check(data, item["integrity"])
            stored[item["folder"]][item["file"]] = data
        wheels(root, required, stored["wheelhouse"])
        npm_policy.snapshot(root, stored["vendor"])
        require(plan(root)[0]["plan_id"] == approval, "download_inputs_changed", 8)
        for item in report["downloads"]:
            folder = item["folder"]
            with directory(root, *report["targets"][folder]) as parent:
                if folder not in names(parent):
                    os.mkdir(folder, 0o700, dir_fd=parent)
                with directory(parent, folder) as fd:
                    write_new(fd, item["file"], stored[folder][item["file"]])
        return dict(report, applied=True, read_only=False)


def describe(report):
    if "error" in report:
        return "Ghost · fetch · " + report["error"]
    lines = [f"HTTPS · {report['bytes']} bayt · {report['action']}"]
    lines.extend(f"{r['url']} · {r['size']} · {r['integrity']}" for r in report["downloads"])
    return "\n".join(lines)
