"""Replay the two previously obtained registry responses without making network requests."""
from pathlib import Path
import hashlib
import http.client
import io
import json
import shutil
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"src"))
from ghost_env import fetch

CACHE = ROOT/".ghost-test-cache/fetch-smoke"
PINS = {
    "wheelhouse/idna-3.10-py3-none-any.whl": "946d195a0d259cbba61165e88e65941f16e9b36ea6ddb97f00452bae8b1287d3",
    "vendor/is-sorted-1.0.5.tgz": "sha512-KZJvKDrI+Kg3ixeDaZQIt7RIwcGnm07+NSipyj1r9MtjDrLG678ETy4yO6dBJLUjejPdge9fLCGxsWkQO/3PJg==",
}


class Replay:
    def __init__(self, data):
        self.data = data

    def makefile(self, *args):
        return io.BytesIO(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(self.data) + self.data)


def main():
    with tempfile.TemporaryDirectory() as tmp, patch.object(fetch.http.client, "HTTPSConnection") as transport:
        root = Path(tmp)
        for name in ("requirements.txt", "ghost.fetch.toml", "package.json", "package-lock.json"):
            shutil.copyfile(CACHE/name, root/name)
        plan = fetch.execute(tmp, "fetch", False, None)
        transport.assert_not_called()
        responses = []
        results = []
        for row in plan["downloads"]:
            path = row["folder"] + "/" + row["file"]
            data = (CACHE/path).read_bytes()
            fetch.check(data, PINS[path])
            response = http.client.HTTPResponse(Replay(data))
            response.begin()
            responses.append(response)
            results.append(dict(path=path, size=len(data), sha256=hashlib.sha256(data).hexdigest()))
        transport.return_value.getresponse.side_effect = responses
        fetch.execute(tmp, "fetch", False, plan["plan_id"])
        for name in PINS:
            if (root/name).read_bytes() != (CACHE/name).read_bytes():
                raise RuntimeError("replay mismatch")
        if fetch.execute(tmp, "fetch", False, None)["action"] != "noop" or transport.call_count != 2:
            raise RuntimeError("unexpected retry")
        print(json.dumps(dict(transport="offline_http_replay", files=results, repeat_bytes=0), indent=2))


if __name__ == "__main__":
    main()
