#!/usr/bin/python3 -IBS
"""Deterministic Ghost zipapp. No downloads, privilege changes or shell configuration."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MAIN = """import sys
if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):
    sys.exit("Use the executable directly or /usr/bin/python3 -IBS")
if sys.version_info[:2] != (3, 12) or sys.platform != "linux":
    sys.exit("This build requires Python 3.12 on Linux")
from ghost_env.cli import main
sys.exit(main())
"""


def build():
    stream = io.BytesIO()
    stream.write(b"#!/usr/bin/python3 -IBS\n")
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(zipfile.ZipInfo("__main__.py"), MAIN.encode())
        archive.writestr(zipfile.ZipInfo("LICENSE"), (ROOT / "LICENSE").read_bytes())
        for path in sorted((ROOT / "src/ghost_env").glob("*.py")):
            if path.is_symlink() or not path.is_file():
                raise ValueError("unsafe module")
            archive.writestr(zipfile.ZipInfo("ghost_env/" + path.name), path.read_bytes())
    return stream.getvalue()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "uninstall"])
    parser.add_argument("--bin-dir", type=Path, required=True)
    parser.add_argument("--name", choices=["ghost-env", "ghost"], default="ghost-env")
    parser.add_argument("--approve")
    args = parser.parse_args()
    directory = args.bin_dir.absolute()
    if os.getuid() == 0 or directory.resolve(strict=True) != directory:
        raise ValueError("Use an existing, non-symlink user directory")
    payload = build()
    name = args.name
    with_dir = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(with_dir)
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise ValueError("Use an existing user-owned private directory")
        proposal = dict(action=args.action, name=name, destination=str(directory), size=len(payload),
                        sha256=sha(payload), directory=[info.st_dev, info.st_ino])
        if args.action == "install":
            try:
                os.stat(name, dir_fd=with_dir, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise ValueError("Destination exists. No files replaced")
        else:
            existing = os.stat(name, dir_fd=with_dir, follow_symlinks=False)
            if (not stat.S_ISREG(existing.st_mode) or existing.st_nlink != 1
                    or existing.st_uid != os.getuid() or existing.st_size != len(payload)):
                raise ValueError("File not owned or changed")
            with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                   dir_fd=with_dir), "rb") as stream:
                if not os.path.samestat(existing, os.fstat(stream.fileno())) or stream.read(len(payload)+1) != payload:
                    raise ValueError("Only this exact build can be removed")
            proposal["file_inode"] = existing.st_ino
        token = sha(json.dumps(proposal, sort_keys=True).encode())
        if args.approve is None:
            print(json.dumps(dict(proposal, plan_id=token, read_only=True), sort_keys=True))
            return 0
        if token != args.approve:
            raise ValueError("Plan changed. Review again")
        if args.action == "install":
            fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600, dir_fd=with_dir)
            with os.fdopen(fd, "wb") as out:
                out.write(payload)
                out.flush()
                os.fchmod(out.fileno(), 0o755)
                os.fsync(out.fileno())
        else:
            if not os.path.samestat(existing, os.stat(name, dir_fd=with_dir, follow_symlinks=False)):
                raise ValueError("File changed")
            os.unlink(name, dir_fd=with_dir)
        os.fsync(with_dir)
        print(json.dumps(dict(proposal, applied=True), sort_keys=True))
        return 0
    finally:
        os.close(with_dir)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as exc:
        sys.exit(str(exc))
    except OSError:
        sys.exit("Destination unavailable")
