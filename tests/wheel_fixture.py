"""Small local wheels. No package downloads, builds or external tools."""
from pathlib import Path
import base64
import hashlib
import zipfile


def fixture(project: Path, version="1.0", *, dependency="", extra=None):
    store = project / "wheelhouse"
    store.mkdir(exist_ok=True)
    wheel = store / f"demo-{version}-py3-none-any.whl"
    dist = f"demo-{version}.dist-info/"
    files = {"demo.py": f"VERSION = '{version}'\n",
             dist + "METADATA": f"Metadata-Version: 2.1\nName: demo\nVersion: {version}\n{dependency}\n",
             dist + "WHEEL": "Wheel-Version: 1.0\nGenerator: F2\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
    files.update(extra or {})
    record = ""
    for key, value in files.items():
        h = base64.urlsafe_b64encode(hashlib.sha256(value.encode()).digest()).decode().rstrip("=")
        record += f"{key},sha256={h},{len(value.encode())}\n"
    files[dist + "RECORD"] = record + dist + "RECORD,,\n"
    with zipfile.ZipFile(wheel, "w") as z:
        for key, value in files.items():
            z.writestr(zipfile.ZipInfo(key), value)
    sha = hashlib.sha256(wheel.read_bytes()).hexdigest()
    (project / "requirements.txt").write_text(f"demo=={version} --hash=sha256:{sha}\n")
    return wheel
