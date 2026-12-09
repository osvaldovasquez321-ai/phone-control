"""Tests del backend sin ADB (app de accesibilidad)."""

import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from phonecontrol import adb, backend, localapi

TOKEN = "token-de-prueba"
PNG = b"\x89PNG\r\n\x1a\nfake"


class FakeApp(BaseHTTPRequestHandler):
    calls = []

    def log_message(self, *args):
        pass

    def _json(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        if self.headers.get("X-Auth-Token") != TOKEN:
            self._json(401, {"ok": False, "error": "token inválido"})
            return
        FakeApp.calls.append((parsed.path, params))
        if parsed.path == "/health":
            self._json(200, {"ok": True})
        elif parsed.path == "/status":
            self._json(
                200,
                {
                    "model": "Test Phone",
                    "android": "16",
                    "width": 1080,
                    "height": 2400,
                    "battery": {"level": 50, "charging": False},
                },
            )
        elif parsed.path == "/screenshot":
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(PNG)))
            self.end_headers()
            self.wfile.write(PNG)
        elif parsed.path == "/apps":
            self._json(200, ["com.ejemplo.uno", "com.ejemplo.dos"])
        else:
            self._json(200, {"ok": True})


class LocalApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeApp)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.saved = {
            key: os.environ.get(key)
            for key in (
                "PHONECTL_BACKEND",
                "PHONECTL_ACCESS_PORT",
                "PHONECTL_ACCESS_TOKEN",
                "PHONECTL_ADB",
            )
        }
        os.environ.pop("PHONECTL_ADB", None)
        os.environ["PHONECTL_BACKEND"] = "accessibility"
        os.environ["PHONECTL_ACCESS_PORT"] = str(cls.port)
        os.environ["PHONECTL_ACCESS_TOKEN"] = TOKEN

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        for key, value in cls.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def setUp(self):
        FakeApp.calls.clear()
        os.environ["PHONECTL_ACCESS_PORT"] = str(self.port)
        os.environ["PHONECTL_ACCESS_TOKEN"] = TOKEN

    def test_mode(self):
        self.assertEqual(backend.mode(), "accessibility")

    def test_connected(self):
        rows = backend.connected()
        self.assertEqual(rows[0]["state"], "device")

    def test_status(self):
        data = backend.status()
        self.assertEqual(data["model"], "Test Phone")
        self.assertEqual(data["battery"]["level"], 50)

    def test_screenshot(self):
        self.assertEqual(backend.screenshot(), PNG)

    def test_apps(self):
        self.assertEqual(backend.apps(), ["com.ejemplo.uno", "com.ejemplo.dos"])

    def test_tap_and_swipe(self):
        backend.tap(100, 200)
        backend.swipe(1, 2, 3, 4, 250)
        self.assertEqual(FakeApp.calls[0], ("/tap", {"x": "100", "y": "200"}))
        self.assertEqual(
            FakeApp.calls[1],
            ("/swipe", {"x1": "1", "y1": "2", "x2": "3", "y2": "4", "ms": "250"}),
        )

    def test_unicode_text(self):
        backend.input_text("ñandú ✓")
        self.assertEqual(FakeApp.calls[0][1]["value"], "ñandú ✓")

    def test_key_and_launch(self):
        backend.key("back")
        backend.launch("com.ejemplo.uno")
        self.assertEqual(FakeApp.calls[0], ("/key", {"name": "back"}))
        self.assertEqual(
            FakeApp.calls[1], ("/launch", {"package": "com.ejemplo.uno"})
        )

    def test_bad_token(self):
        os.environ["PHONECTL_ACCESS_TOKEN"] = "otro"
        with self.assertRaises(adb.AdbError) as caught:
            localapi.status()
        self.assertEqual(caught.exception.code, 401)

    def test_missing_token(self):
        os.environ["PHONECTL_ACCESS_TOKEN"] = ""
        with self.assertRaises(adb.AdbError) as caught:
            localapi.status()
        self.assertIn("access_token", str(caught.exception))

    def test_app_down(self):
        os.environ["PHONECTL_ACCESS_PORT"] = "9"
        with self.assertRaises(adb.AdbError) as caught:
            localapi.status()
        self.assertEqual(caught.exception.code, 503)


if __name__ == "__main__":
    unittest.main()
