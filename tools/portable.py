#!/usr/bin/python3 -IBS
"""Create a deterministic, local Linux archive from a committed Git revision."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reproduce import ROOT, git, rebuild


def make(revision):
    tree = git("archive", "--format=tar", revision, "src/ghost_env", "tools/distribute.py", "LICENSE")
    version, app = rebuild(tree)
    if not re.fullmatch(r"Ghost Environment [0-9]+[.][0-9]+[.][0-9]+(?:-beta[.][0-9]+)?", version):
        raise ValueError("unexpected version")
    folder = "ghost-env-" + version.split()[-1] + "-linux-x86_64"
    contents = {"ghost-env": app, "LICENSE": git("show", revision + ":LICENSE"),
                "README.md": git("show", revision + ":docs/PORTABLE.md"),
                "REVISION": (revision + "\n").encode()}
    contents["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(body).hexdigest()}  {name}\n" for name, body in sorted(contents.items())).encode()
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", mtime=0) as stream:
        with tarfile.open(fileobj=stream, mode="w|", format=tarfile.USTAR_FORMAT) as archive:
            for name, body in sorted(contents.items()):
                entry = tarfile.TarInfo(folder + "/" + name)
                entry.mode = 0o755 if name == "ghost-env" else 0o644
                entry.size = len(body)
                archive.addfile(entry, io.BytesIO(body))
    return folder + ".tar.gz", out.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="create a new archive in dist")
    args = parser.parse_args()
    revision = git("rev-parse", "--verify", "HEAD").decode().strip()
    name, payload = make(revision)
    if make(revision) != (name, payload):
        raise SystemExit("Archive bytes differ")
    dest = ROOT/"dist"/name
    if args.write:
        if dest.parent.is_symlink():
            raise SystemExit("Unexpected output directory")
        dest.parent.mkdir(mode=0o755, exist_ok=True)
        with dest.open("xb") as stream:
            stream.write(payload)
    print(json.dumps(dict(name=name, revision=revision, written=args.write, bytes=len(payload),
                          sha256=hashlib.sha256(payload).hexdigest())))
