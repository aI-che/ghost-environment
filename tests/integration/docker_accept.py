"""Opt-in three-service integration. Only synthetic input and new random resources."""
import http.client
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
APP = """from http.server import BaseHTTPRequestHandler, HTTPServer
import socket, os, demo
from pathlib import Path

class Check(BaseHTTPRequestHandler):
    def do_GET(self):
        assert not Path('/run/secrets/db_admin_password').exists()
        assert Path(os.environ['DB_PASSWORD_FILE']).read_bytes()
        assert os.environ['DB_USER'] == 'app'
        with socket.create_connection((os.environ['DB_HOST'], 5432), 2):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(demo.VERSION.encode())
HTTPServer(('0.0.0.0', PORT_NUMBER), Check).serve_forever()
"""
NODE = """const http = require('node:http');
const demo = require('ghostdemo');
http.createServer(async (req, res) => {
  try {
    const r = await fetch(process.env.API_URL + '/health');
    const version = await r.text();
    res.statusCode = r.ok && version === '1.0' && demo === '1.0.0' ? 200 : 503;
    res.end(version + '/' + demo);
  } catch { res.writeHead(503).end(); }
}).listen(Number(process.env.PORT), '0.0.0.0');
"""


def external_check(root, project, env):
    """Use the same disposable DB as another project's external service."""
    other = root/"external"
    other.mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    for name in ("settings.py", "requirements.txt"):
        shutil.copyfile(root/name, other/name)
    shutil.copytree(root/"wheelhouse", other/"wheelhouse")
    (other/"app.py").write_text(APP.replace("PORT_NUMBER", str(port)))
    (other/"ghost.export.toml").write_text(
        f'schema_version=1\nentry="app.py"\nfiles=["app.py"]\nport={port}\nhealth="/health"\n'
        'postgresql="external"\n')
    cli = [ROOT/"ghost", "export", "compose", "--json"]
    plan = json.loads(subprocess.check_output(cli + ["--dry-run"], cwd=other))
    subprocess.run(cli + ["--approve", plan["plan_id"]], cwd=other, check=True, stdout=subprocess.DEVNULL)
    external = other/"ghost-container"
    doc = json.loads((external/"compose.yaml").read_text())
    if set(doc["services"]) != {"app"} or "volumes" in doc:
        raise RuntimeError("Unexpected external resources")
    # A test-only override joins the already running temporary network.
    (external/"network.yaml").write_text(json.dumps({"networks": {"default": {
        "external": True, "name": project + "_default"}}}))
    env = dict(env, GHOST_DB_HOST="db", GHOST_DB_PORT="5432", GHOST_DB_USER="app", GHOST_DB_NAME="app")
    del env["GHOST_DB_ADMIN_PASSWORD"]
    def compose(*args):
        return subprocess.check_output(["docker", "compose", "-p", project + "ext", "--env-file",
                    "/dev/null", "-f", "compose.yaml", "-f", "network.yaml", *args],
                    cwd=external, env=env, text=True, timeout=180).strip()
    compose("config", "--quiet")
    try:
        compose("build", "--pull=false")
        compose("up", "-d", "--pull", "never", "--no-build", "--wait", "--wait-timeout", "60")
        if compose("ps", "--services") != "app":
            raise RuntimeError("Expected exactly one app")
        print("EXTERNAL_DB_PASS", flush=True)
    finally:
        compose("down", "--rmi", "local", "--timeout", "3")


def acceptance(root):
    with socket.socket() as a, socket.socket() as b:
        a.bind(("127.0.0.1", 0))
        b.bind(("127.0.0.1", 0))
        app, frontend = a.getsockname()[1], b.getsockname()[1]
    shutil.copyfile(ROOT/"examples/restore/requirements.txt", root/"requirements.txt")
    shutil.copytree(ROOT/"examples/restore/wheelhouse", root/"wheelhouse")
    ui = root/"frontend"
    ui.mkdir()
    for name in ("package.json", "package-lock.json"):
        shutil.copyfile(ROOT/"examples/npm"/name, ui/name)
    shutil.copytree(ROOT/"examples/npm/vendor", ui/"vendor")
    (ui/"server.cjs").write_text(NODE)
    (root/"app.py").write_text(APP.replace("PORT_NUMBER", str(app)))
    (root/"settings.py").write_text("DATABASES={'default':{'ENGINE':'django.db.backends.postgresql'}}")
    (root/"ghost.export.toml").write_text(
        f'schema_version=1\nentry="app.py"\nfiles=["app.py"]\nport={app}\nhealth="/health"\n'
        f'postgresql=true\n[node]\nentry="server.cjs"\nfiles=["server.cjs"]\nport={frontend}\nhealth="/health"\n')
    cli = [ROOT/"ghost", "export", "compose", "--json"]
    plan = json.loads(subprocess.check_output(cli + ["--dry-run"], cwd=root))
    subprocess.run(cli + ["--approve", plan["plan_id"]], cwd=root, check=True, stdout=subprocess.DEVNULL)
    project = "ghosttest" + secrets.token_hex(6)
    env = dict(PATH=os.environ["PATH"], HOME=os.environ["HOME"],
               GHOST_DB_ADMIN_PASSWORD=secrets.token_hex(24), GHOST_DB_PASSWORD=secrets.token_hex(24))
    def compose(*args):
        return subprocess.check_output(["docker","compose","-p",project,"--env-file","/dev/null",*args],
                                       cwd=root/"ghost-container", env=env, text=True, timeout=180).strip()
    compose("config","--quiet")
    try:
        compose("build", "--pull=false")
        print("BUILD_PASS", flush=True)
        compose("up","-d","--pull","never","--no-build","--wait","--wait-timeout","90")
        print("HEALTH_PASS", flush=True)
        sql = ("select current_user,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls "
               "from pg_roles where rolname=current_user")
        result = compose("exec","-T","db","sh","-ec",
                         'export PGPASSWORD="$(cat /run/secrets/db_password)"; '
                         'exec psql -h 127.0.0.1 -U app -d app -Atc "$1"', "check", sql)
        if result != "app|f|f|f|f|f":
            raise RuntimeError("Unexpected database privileges")
        print("ROLE_PASS", result)
        for port, expected in ((app, b"1.0"), (frontend, b"1.0/1.0.0")):
            conn = http.client.HTTPConnection("127.0.0.1",port,timeout=5)
            conn.request("GET","/health")
            response = conn.getresponse()
            if response.status != 200 or response.read() != expected:
                raise RuntimeError("Unexpected response")
            conn.close()
        print("HTTP_PASS", flush=True)
        db_id = compose("ps", "-q", "db")
        external_check(root, project, env)
        if not db_id or compose("ps", "-q", "db") != db_id:
            raise RuntimeError("Original DB changed")
        print("DB_PRESERVED_PASS", flush=True)
    except Exception:
        print(compose("ps","-a","--format","{{.Service}} {{.Status}}"))
        raise
    finally:
        compose("down","--volumes","--rmi","local","--timeout","3")
        print("CLEANUP_PASS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        acceptance(Path(temp))
