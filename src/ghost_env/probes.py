"""One approved check per process group. Temporary staging is not a sandbox."""
import json
import os
import select
import signal
import socket
import subprocess
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path

from .postgres import CHECK as POSTGRES_CHECK

NODE_WORKER = """
const write = require("node:fs").writeSync;
const check = require("./ghost.check.cjs");
if (typeof check !== "function" || check() !== true) process.exit(1);
write(Number(process.argv[1]), "pass");
"""

WORKER = POSTGRES_CHECK + """
import importlib, json, os, sys

spec = json.loads(sys.argv[1])
kind = spec['type']
if kind == 'wsgi_http':
    import socket
    from wsgiref.simple_server import WSGIServer, WSGIRequestHandler

def report_exception(kind, value, traceback):
    if issubclass(kind, ModuleNotFoundError):
        os.write(int(sys.argv[2]), b"missing")
    elif issubclass(kind, SyntaxError):
        os.write(int(sys.argv[2]), b"syntax")
    elif issubclass(kind, AttributeError):
        os.write(int(sys.argv[2]), b"attribute")

sys.excepthook = report_exception
sys.path.insert(0, os.getcwd())
if kind in ('django_check', 'django_postgresql'):
    os.environ['DJANGO_SETTINGS_MODULE'] = spec['settings']
    import django
    django.setup()
    if kind == 'django_check':
        from django.core.management import call_command
        call_command('check')
    else:
        error = postgres_probe()
        if error:
            os.write(int(sys.argv[2]), error)
            sys.exit(1)
else:
    module = importlib.import_module(spec['module'])
    if kind == 'python_smoke':
        if getattr(module, spec['function'])() is not True:
            os.write(int(sys.argv[2]), b"false")
            sys.exit(1)
    elif kind == 'wsgi_http':
        with socket.socket(fileno=int(sys.argv[3])) as conn:
            address = conn.getsockname()
            with WSGIServer(address, WSGIRequestHandler, bind_and_activate=False) as server:
                server.server_name, server.server_port = address
                server.setup_environ()
                app = getattr(module, spec['function'])
                completed = False

                def tracked(environ, start):
                    global completed
                    result = app(environ, start)
                    try:
                        for chunk in result:
                            yield chunk
                    finally:
                        if hasattr(result, 'close'):
                            result.close()
                    completed = True

                server.set_app(tracked)
                WSGIRequestHandler(conn, conn.getpeername(), server)
                if not completed:
                    sys.exit(1)
    elif kind != 'python_import':
        sys.exit(1)
os.write(int(sys.argv[2]), b'pass')
"""


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def local_pair(stack, deadline):
    # Only pass the connected server endpoint. No listening port during app execution.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        client = stack.enter_context(socket.socket())
        client.settimeout(remaining(deadline))
        client.connect(listener.getsockname())
        listener.settimeout(remaining(deadline))
        conn, peer = listener.accept()
        stack.enter_context(conn)
        if peer != client.getsockname():
            raise ConnectionError
        return client, conn


def http_check(client, spec, deadline):
    client.settimeout(remaining(deadline))
    client.sendall(f"GET {spec['path']} HTTP/1.0\r\nHost: localhost\r\n\r\n".encode())
    response = bytearray()
    while len(response) <= 65536:
        client.settimeout(remaining(deadline))
        block = client.recv(4096)
        if not block:
            break
        response.extend(block)
    else:
        return False
    headers, sep, body = response.partition(b"\r\n\r\n")
    lines = headers.split(b"\r\n")
    if not sep or lines[0].split()[:2] != [b"HTTP/1.0", str(spec["status"]).encode()]:
        return False
    for line in lines[1:]:
        key, _, value = line.partition(b":")
        if key.lower() == b"content-length" and value.strip() != str(len(body)).encode():
            return False
    return True


def process(python, spec, cwd, deadline):
    with ExitStack() as stack:
        reader, writer = os.pipe2(os.O_NONBLOCK)
        stack.callback(os.close, reader)
        with os.fdopen(writer, "wb"):
            fds = [writer]
            if spec["type"] == "wsgi_http":
                client, conn = local_pair(stack, deadline)
                fds.append(conn.fileno())
            argv = [python, "-IB", "-c", WORKER, json.dumps(spec)]
            if spec["type"] == "node_smoke":
                argv = [python, "--no-addons", "--no-global-search-paths", "-e", NODE_WORKER]
            proc = subprocess.Popen(
                [*argv, *map(str, fds)],
                cwd=cwd, env={"HOME": cwd, "TMPDIR": cwd, "PATH": "/usr/bin:/bin"},
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                pass_fds=fds, start_new_session=True)
        try:
            if spec["type"] == "wsgi_http":
                conn.close()
                if not http_check(client, spec, deadline):
                    return "failed", "unexpected_http_response"
            # Leave the leader unreaped until group cleanup to prevent PID reuse.
            pidfd = os.pidfd_open(proc.pid)
            stack.callback(os.close, pidfd)
            if not select.select([pidfd], [], [], remaining(deadline))[0]:
                raise TimeoutError
            status = os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOWAIT)
            result = os.read(reader, 16)
            if status.si_code != os.CLD_EXITED or status.si_status or result != b"pass":
                errors = {b"false": "smoke_did_not_return_true", b"missing": "module_not_found",
                          b"syntax": "syntax_error", b"attribute": "attribute_error",
                          b"engine": "postgresql_engine_mismatch", b"database": "wrong_database",
                          b"denied": "database_access_denied", b"target": "unsupported_database_target",
                          b"socket_type": "not_a_database_socket", b"unavailable": "socket_missing",
                          b"connection": "database_connection_failed"}
                return "failed", errors.get(result, "check_failed")
            return "passed", None
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()


def run(python, spec, sources):
    if spec["type"] == "env_present":
        if spec["name"] in set(os.environ):
            return "passed", None
        return "failed", "missing_variable"
    deadline = time.monotonic() + spec["timeout"]
    try:
        with tempfile.TemporaryDirectory(prefix="ghost-check-", dir="/tmp") as cwd:
            for name, data in sources.items():
                path = Path(cwd, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            return process(python, spec, cwd, deadline)
    except (subprocess.TimeoutExpired, TimeoutError):
        return "failed", "timeout"
    except PermissionError:
        return "blocked", "permission_denied"
    except ConnectionError:
        return "failed", "connection_failed"
    except OSError:
        return "blocked", "probe_unavailable"
