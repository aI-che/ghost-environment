"""Local npm fixture with no registry dependency."""
import base64
import hashlib
import io
import json
import tarfile


def fixture(project, version="1.0.0", extra=None, registry=False):
    vendor = project / "vendor"
    vendor.mkdir(exist_ok=True)
    file = vendor / f"ghostdemo-{version}.tgz"
    hook = {"postinstall": "exit 31"}
    package = dict(name="ghostdemo", version=version, scripts=hook)
    files = {"package.json": json.dumps(package), "index.js": f"module.exports = '{version}';\n"}
    files.update(extra or {})
    with tarfile.open(file, "w:gz") as tf:
        for name, text in files.items():
            info = tarfile.TarInfo("package/" + name)
            raw = text.encode()
            info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))
    source = "file:vendor/" + file.name
    if registry:
        source = "https://registry.npmjs.org/ghostdemo/-/" + file.name
    manifest = dict(name="sample", version="1.0.0", scripts=hook,
                    dependencies={"ghostdemo": version if registry else source})
    sri = "sha512-" + base64.b64encode(hashlib.sha512(file.read_bytes()).digest()).decode()
    row = dict(version=version, resolved=source, integrity=sri, hasInstallScript=True)
    lock = dict(lockfileVersion=3, requires=True, packages={"": manifest, "node_modules/ghostdemo": row})
    (project / "package.json").write_text(json.dumps(manifest))
    (project / "package-lock.json").write_text(json.dumps(lock))
    return file


def graph_fixture(root):
    """Two consumers, scoped nested dependency and a hoisted version."""
    vendor = root / "vendor"
    vendor.mkdir(exist_ok=True)
    manifest = dict(name="graph", version="1.0.0", dependencies={"left": "^1.0.0", "right": "1.0.0"})
    records = {"": manifest}
    for path, version, deps, code in [
        ("left", "1.0.0", {"@local/core": "~1.2.0"}, "require('@local/core')"),
        ("right", "1.0.0", {"@local/core": "^2.0.0"}, "require('@local/core')"),
        ("@local/core", "1.2.3", {}, "1"),
        ("right/node_modules/@local/core", "2.0.1", {}, "2"),
    ]:
        name = path.split("/node_modules/")[-1]
        archive = vendor / f"{name.replace('/', '-')}-{version}.tgz"
        meta = dict(name=name, version=version, dependencies=deps, engines={"node": ">=18"})
        with tarfile.open(archive, "w:gz") as tf:
            for key, body in [("index.js", "module.exports = " + code), ("package.json", json.dumps(meta))]:
                entry = tarfile.TarInfo("package/" + key)
                entry.size = len(body.encode())
                tf.addfile(entry, io.BytesIO(body.encode()))
        sri = base64.b64encode(hashlib.sha512(archive.read_bytes()).digest()).decode()
        url = f"https://registry.npmjs.org/{name}/-/{name.split('/')[-1]}-{version}.tgz"
        records["node_modules/" + path] = dict(version=version, dependencies=deps,
                                               resolved=url, integrity="sha512-" + sri)
    (root / "package.json").write_text(json.dumps(manifest))
    (root / "package-lock.json").write_text(json.dumps(dict(lockfileVersion=3, packages=records)))
    (root / "ghost.check.cjs").write_text(
        "module.exports = () => require('left') === 1 && require('right') === 2")
