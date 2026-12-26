"""Build and boot disposable F2.3 images from pinned, local release artifacts."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SHA256 = {
    "node": "89af8424dd53e560b1933f87ba650d8bf57c83ca5a04600eefb31f416aabbae7",
    "postgres": "bf1f4e1f6b755ce4da092cfb0abe4ff997d3e72083f8232b6eaa1e20b1ad792c",
    "pq": "ee4fe30c84db749cf972c086b4b2b5d223a8fedacff8d3340ad943a5ef0f985c",
    "ubuntu": "b317dffcf477e61113d24c9f0b3f9fe8aa7e3afb2f299b7807e755f20e6bf58b",
    "kernel": "7abe2cbea8e7e6db8ced62cfe9917a8f2e781b8aeb83d5d08d0cfc298e4cc014",
    "mint": "45a835b5dddaf40e84d776549e0b19b3fbd49673b6cc6434ebddbfcd217df776",
    "uv": "4b5e59bc557ff2cd70934beb59d0eaa92820702853d49f0066b50aa11a8f0c52",
}


def verified(name, path):
    path = path.resolve(strict=True)
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256[name]:
            raise SystemExit(f"Unexpected file digest for {name}")
    print(f"SHA256 OK {name} {SHA256[name]}", flush=True)
    return path


def run(*args, **kw):
    subprocess.run(args, check=True, **kw)


def extract(args, work, root):
    image = verified(args.platform, args.image)
    if args.platform == "ubuntu":
        kernel = verified("kernel", args.kernel_deb)
        root.mkdir()
        run("tar", "--no-same-owner", "--exclude=./dev", "--exclude=dev", "-xJf", image, "-C", root)
        run("dpkg-deb", "-x", kernel, work / "kernel")
        return work / "kernel/boot/vmlinuz-7.0.0-44-generic"
    for member in ("filesystem.squashfs", "vmlinuz"):
        with (work / member).open("xb") as out:
            run("7z", "x", "-so", image, f"casper/{member}", stdout=out)
    run("unsquashfs", "-no-progress", "-no-xattrs", "-processors", "4", "-d", root,
        "-excludes", work / "filesystem.squashfs", "dev")
    return work / "vmlinuz"


def populate(root, uv):
    # The host user owns the extracted files. Some distro directories have mode 000.
    for parent, dirs, files in os.walk(root):
        for name in dirs + files:
            path = Path(parent, name)
            if not path.is_symlink() and not os.access(path, os.R_OK):
                path.chmod(path.stat().st_mode | (0o500 if path.is_dir() else 0o400))
    for folder in ("dev", "sys", "proc", "tmp", "opt/ghost", "usr/local/bin"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    shutil.copyfile(uv, root / "usr/local/bin/uv")
    shutil.copy("/usr/bin/busybox", root / "busybox")
    (root / "ghost-f23-vm").touch()
    shutil.copyfile(HERE / "guest-init", root / "init")
    (root / "init").chmod(0o755)
    # Never include a local .ghost directory, .env or user virtual environment.
    for pattern in ("ghost", "src/ghost_env/*.py", "tests/*.py", "tests/integration/f23/accept.py",
                    "tools/distribute.py", "LICENSE"):
        for path in REPO.glob(pattern):
            if path.is_symlink() or not path.is_file():
                raise SystemExit("Invalid source file")
            dest = root / "opt/ghost" / path.relative_to(REPO)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(path, dest)


def boot(args, work):
    uv = verified("uv", args.uv)
    root = work / "root"
    kernel = extract(args, work, root)
    populate(root, uv)
    if args.extended:
        import sys
        sys.path.insert(0, str(HERE))
        import extended
        extended.populate(root, REPO, args.extended, verified)
        shutil.copy(HERE / "transfer.py", root / "opt/ghost/tests/integration/f23/transfer.py")
        run("/usr/bin/python3", "-IBS", HERE / "transfer.py", "prepare", root / "opt/offline")
    disk = work / "guest.raw"
    with disk.open("xb") as stream:
        stream.truncate(14 * 1024**3)
    run("mkfs.ext4", "-Fq", "-d", root, disk)
    output = subprocess.run([
        "qemu-system-x86_64", "-nodefaults", "-no-reboot", "-accel", "kvm",
        "-cpu", "host", "-smp", "2", "-m", "2048", "-nic", "none", "-display", "none",
        "-serial", "stdio", "-kernel", kernel,
        "-append", "root=/dev/vda rw init=/init console=ttyS0 panic=1 quiet",
        "-drive", f"file={disk},format=raw,if=virtio,snapshot=on",
    ], timeout=240, stdout=subprocess.PIPE, text=True, errors="replace", check=True).stdout
    print(output, end="")
    expected = "Ubuntu 24.04" if args.platform == "ubuntu" else "Linux Mint 22.3"
    if args.extended and ("MIXED_TRANSFER_PASS" not in output.splitlines() or "TRANSFER_PASS" not in output.splitlines() or "F3_PASS" not in output.splitlines() or output.splitlines().count("OK") != 2):
        raise SystemExit("Incomplete extended acceptance")
    if (f'PRETTY_NAME="{expected}' not in output or "F23_EXIT=0" not in output.splitlines()
            or "OK" not in output.splitlines() or "Ran 0 tests" in output):
        raise SystemExit("Platform acceptance failed or incomplete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("ubuntu", "mint"))
    parser.add_argument("image", type=Path)
    parser.add_argument("--kernel-deb", type=Path)
    parser.add_argument("--uv", type=Path, default=Path.home() / ".local/bin/uv")
    parser.add_argument("--extended", type=Path, help="local PostgreSQL deb and wheel cache")
    args = parser.parse_args()
    if args.platform == "ubuntu" and not args.kernel_deb:
        parser.error("Ubuntu requires --kernel-deb")
    if not os.getuid():
        parser.error("Do not run this VM builder as root")
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="ghost-guest-") as temp:
        boot(args, Path(temp))
