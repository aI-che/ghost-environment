import socket
from verify_fixture import VerifyFixture


class HttpTests(VerifyFixture):
    def setUp(self):
        try:
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
        except PermissionError:
            self.skipTest("Loopback sockets unavailable")
        super().setUp()
        self.configure('[[health_checks]]\nid="web"\ntype="wsgi_http"\nmodule="app"\ntimeout=1\n')
        self.app.write_text("""def application(env, start):
    assert env['PATH_INFO'] == '/health' and env['REQUEST_METHOD'] == 'GET'
    start('200 OK', [('Content-Type', 'text/plain')])
    return [b'do_not_report']
""")

    def test_local_request(self):
        self.assertTrue(self.approved()["ready"])

    def test_wrong_status(self):
        self.app.write_text(self.app.read_text().replace("200 OK", "302 Found"))
        self.approved(6)

    def test_timeout(self):
        self.app.write_text("import time\ntime.sleep(10)")
        self.assertEqual(self.approved(6)["checks"][0]["reason"], "timeout")

    def test_late_stream_error(self):
        self.app.write_text("""def application(env, start):
    start('200 OK', [])
    yield b'partial'
    raise RuntimeError('do_not_report')
""")
        self.approved(6)
