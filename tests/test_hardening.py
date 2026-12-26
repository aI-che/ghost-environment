import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from ghost_env import bundle, fetch
from ghost_env.policy import Blocked
from ghost_env.scan import project


class Hardening(unittest.TestCase):
    def test_exclusive_publication(self):
        with tempfile.TemporaryDirectory() as temp, project(temp) as root:
            output = Path(temp)/"artifact"
            with patch.object(os, "fsync", side_effect=OSError("no space")):
                with self.assertRaises(OSError):
                    bundle.write_new(root, output.name, b"incomplete")
            self.assertEqual(list(Path(temp).iterdir()), [])
            bundle.write_new(root, output.name, b"complete")
            with self.assertRaises(FileExistsError):
                bundle.write_new(root, output.name, b"changed")
            self.assertEqual(output.read_bytes(), b"complete")
            self.assertEqual(list(Path(temp).iterdir()), [output])

    @patch.object(fetch.http.client, "HTTPSConnection")
    def test_network_budget_and_size(self, connection):
        url = "https://registry.npmjs.org/demo/-/demo-1.0.0.tgz"
        with self.assertRaisesRegex(Blocked, "download_time_limit"):
            fetch.download(url, 5, time.monotonic()-1)
        connection.assert_not_called()
        response = connection.return_value.getresponse.return_value
        response.status = 302
        deadline = time.monotonic()+60
        with self.assertRaisesRegex(Blocked, "unexpected_download_response"):
            fetch.download(url, 5, deadline)
        response.status = 200
        response.getheader.side_effect = {"Content-Length": "5"}.get
        response.read1.side_effect = [b"123", b""]
        with self.assertRaisesRegex(Blocked, "download_size_mismatch"):
            fetch.download(url, 5, deadline)
        response.read1.side_effect = [b"123", b"45"]
        self.assertEqual(fetch.download(url, 5, deadline), b"12345")
        with patch.object(fetch.time, "monotonic", side_effect=[deadline-1, deadline-1, deadline+1]):
            response.read1.side_effect = [b"123"]
            with self.assertRaisesRegex(Blocked, "download_time_limit"):
                fetch.download(url, 5, deadline)
