"""Loopback HTTP and launcher regressions. Never bind the user's fixed port."""
import http.client
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shelf_server as shelf


class ShelfTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.state = self.root / "state"
        self.state.mkdir()
        self.paper = self.root / "library" / "example" / "published"
        self.paper.mkdir(parents=True)
        (self.root / shelf.SHELF).write_bytes(b"shelf")
        for name in ("reader.html", "analysis.json", "course.pptx", "validation.json"):
            (self.paper / name).write_bytes(name.encode("ascii"))
        with socket.socket() as sock:
            sock.bind((shelf.HOST, 0))
            self.port = sock.getsockname()[1]
        self.assertNotEqual(self.port, shelf.PORT)

    def start_fixture(self):
        thread = threading.Thread(target=shelf.serve, args=(self.root, self.state, self.port), daemon=True)
        thread.start()

        def finish():
            instance = shelf.read_instance(self.state)
            if instance:
                (self.state / f"stop-{instance}").touch()
            thread.join(3)
            self.assertFalse(thread.is_alive())
        self.addCleanup(finish)
        deadline = time.monotonic() + 5
        while shelf.read_instance(self.state) is None and time.monotonic() < deadline:
            time.sleep(.025)
        self.assertEqual(shelf.probe(self.state, self.port)[0], "ours")
        return thread

    def request(self, target="/", method="GET", hosts=None):
        conn = http.client.HTTPConnection(shelf.HOST, self.port, timeout=3)
        try:
            conn.putrequest(method, target, skip_host=True)
            for h in hosts if hosts is not None else [f"{shelf.HOST}:{self.port}"]:
                conn.putheader("Host", h)
            conn.endheaders()
            resp = conn.getresponse()
            return resp.status, resp.headers, resp.read()
        finally:
            conn.close()

    def test_published_whitelist_and_headers(self):
        self.start_fixture()
        for target, body in [("/", b"shelf"), *[(f"/library/example/published/{name}", name.encode("ascii"))
                                                for name in ("reader.html", "course.pptx", "analysis.json")]]:
            with self.subTest(target=target):
                status, headers, data = self.request(target)
                self.assertEqual((status, data), (200, body))
                self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
                self.assertNotIn("Access-Control-Allow-Origin", headers)
                self.assertNotIn("Set-Cookie", headers)
                status, headers, data = self.request(target, "HEAD")
                self.assertEqual((status, int(headers["Content-Length"]), data), (200, len(body), b""))

    def test_rejects_nonpublic_paths(self):
        self.start_fixture()
        for target in ("//", "/?key=value", "/library/", "/v1/responses", "/v1/models", "/stop", "/.qa/",
                       "/library/example/paper.json", "/library/example/source.pdf",
                       "/library/example/published/", "/library/example/published/validation.json",
                       "/library/example/published/modules/01.pptx", "/library/example/published/reader.html?x=1",
                       "/library/../published/reader.html", "/library/%2e%2e/published/reader.html",
                       "/library/example%2fpublished%2freader.html", "/library/con/published/reader.html",
                       "http://example.test/"):
            with self.subTest(target=target):
                self.assertEqual(self.request(target)[0], 404)
        os.link(self.paper / "reader.html", self.root / "reader-hardlink")
        self.assertEqual(self.request("/library/example/published/reader.html")[0], 404)

    def test_host_and_methods(self):
        self.start_fixture()
        for hosts in ([], ["localhost"], [shelf.HOST], [f"example.test:{self.port}"],
                      [f"{shelf.HOST}:{self.port}", f"{shelf.HOST}:{self.port}"]):
            with self.subTest(hosts=hosts):
                self.assertEqual(self.request(hosts=hosts)[0], 403)
        for method in ("POST", "PUT", "DELETE", "OPTIONS", "TRACE", "CONNECT"):
            with self.subTest(method=method):
                self.assertEqual(self.request(method=method)[0], 405)

    def test_identifies_reuses_and_stops_own_instance(self):
        self.assertEqual(shelf.probe(self.state, self.port), ("free", None))
        thread = self.start_fixture()
        real_probe = shelf.probe
        with patch.object(shelf, "runtime_dir", return_value=self.state), \
             patch.object(shelf, "probe", side_effect=lambda state: real_probe(state, self.port)), \
             patch.object(shelf.subprocess, "Popen") as spawn, patch.object(shelf.webbrowser, "open") as browser:
            shelf.launch(False)
            spawn.assert_not_called()
            browser.assert_not_called()
        shelf.stop(self.state, self.port)
        thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertIsNone(shelf.read_instance(self.state))
        self.assertEqual(shelf.probe(self.state, self.port), ("free", None))

    def test_refuses_unrelated_listener(self):
        server = shelf.ShelfServer(self.root, self.port, "0" * 32)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        (self.state / "instance").write_text("1" * 32, encoding="ascii")
        self.assertEqual(shelf.probe(self.state, self.port), ("other", None))
        real_probe = shelf.probe
        with patch.object(shelf, "runtime_dir", return_value=self.state), \
             patch.object(shelf, "probe", side_effect=lambda state: real_probe(state, self.port)), \
             patch.object(shelf.subprocess, "Popen") as spawn, patch.object(shelf.webbrowser, "open") as browser:
            with self.assertRaises(RuntimeError):
                shelf.launch(True)
            spawn.assert_not_called()
            browser.assert_not_called()
        with self.assertRaises(RuntimeError):
            shelf.stop(self.state, self.port)
        self.assertEqual(self.request()[0], 200)
        self.assertEqual(list(self.state.glob("stop-*")), [])


if __name__ == "__main__":
    unittest.main()
