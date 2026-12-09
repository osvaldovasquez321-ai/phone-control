"""Tests de la API HTTP usando un `adb` falso.

Se ejecutan con:  python -m unittest discover -s tests -v
No necesitan un dispositivo ni adb real.
"""

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from phonecontrol import server

FAKE_ADB = r"""#!/bin/sh
args="$*"
case "$args" in
  devices) printf 'List of devices attached\nfake-1\tdevice\n\n' ;;
  *"exec-out screencap -p"*) printf '\211PNG\r\n\032\nfake-image' ;;
  *"shell wm size"*) printf 'Physical size: 1080x2400\nOverride size: 540x1200\n' ;;
  *"shell getprop ro.product.model"*) printf 'Fake Phone\n' ;;
  *"shell getprop ro.build.version.release"*) printf '16\n' ;;
  *"shell getprop ro.build.version.sdk"*) printf '36\n' ;;
  *"shell dumpsys battery"*) printf '  level: 88\n  status: 2\n  AC powered: true\n' ;;
  *"shell pm list packages -3"*) printf 'package:com.example.app\npackage:org.demo\n' ;;
  *"shell pm list packages -e"*) printf 'package:com.example.app\n' ;;
  *"shell input tap"*) printf 'tap ok\n' ;;
  *"shell input swipe"*) printf 'swipe ok\n' ;;
  *"shell input text"*) printf 'text:%s\n' "$args" ;;
  *"shell input keyevent"*) printf 'key ok\n' ;;
  *"shell monkey"*) printf 'launch ok\n' ;;
  *) printf 'argumentos adb inesperados: %s\n' "$args" >&2; exit 1 ;;
esac
exit 0
"""


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.adb_path = Path(cls.tmp.name) / "adb"
        cls.adb_path.write_text(FAKE_ADB)
        cls.adb_path.chmod(0o755)
        os.environ["PHONECTL_ADB"] = str(cls.adb_path)
        os.environ["PHONECTL_QUIET"] = "1"

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("PHONECTL_ADB", None)
        os.environ.pop("PHONECTL_QUIET", None)
        cls.tmp.cleanup()

    def setUp(self):
        self.httpd = server.make_server("127.0.0.1", 0, None)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def request(self, path, payload=None, headers=None, method=None):
        data = None if payload is None else json.dumps(payload).encode()
        merged = dict(headers or {})
        if payload is not None:
            merged["Content-Type"] = "application/json"
        req = urllib.request.Request(
            self.url(path), data=data, headers=merged, method=method
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as res:
                return res.status, res.read(), res.headers
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), exc.headers

    def json_of(self, path, payload=None, headers=None):
        status, body, _ = self.request(path, payload, headers)
        return status, json.loads(body)

    # ------------------------------------------------------------------ tests

    def test_status(self):
        status, data = self.json_of("/api/status")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        device = data["device"]
        self.assertEqual(device["model"], "Fake Phone")
        self.assertEqual(device["android"], "16")
        # Debe preferir el tamaño "Override" si existe.
        self.assertEqual((device["width"], device["height"]), (540, 1200))
        self.assertEqual(device["battery"]["level"], 88)
        self.assertTrue(device["battery"]["charging"])

    def test_screenshot_returns_png(self):
        status, body, headers = self.request("/api/screenshot")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "image/png")
        self.assertTrue(body.startswith(b"\x89PNG"))
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_tap(self):
        status, data = self.json_of("/api/tap", {"x": 10, "y": 20})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])

    def test_swipe(self):
        status, data = self.json_of(
            "/api/swipe", {"x1": 1, "y1": 2, "x2": 300, "y2": 400, "duration": 250}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])

    def test_swipe_requires_coordinates(self):
        status, data = self.json_of("/api/swipe", {"x1": 1})
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])

    def test_text_escapes_spaces(self):
        status, data = self.json_of("/api/text", {"text": "hola mundo"})
        self.assertEqual(status, 200)
        self.assertIn("hola%smundo", data["result"])

    def test_text_rejects_empty(self):
        status, data = self.json_of("/api/text", {"text": ""})
        self.assertEqual(status, 400)
        self.assertIn("text", data["error"])

    def test_key_valid_and_invalid(self):
        status, data = self.json_of("/api/key", {"key": "back"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])

        status, data = self.json_of("/api/key", {"key": "hackerman"})
        self.assertEqual(status, 400)
        self.assertIn("tecla desconocida", data["error"])

    def test_launch_rejects_shell_injection(self):
        status, data = self.json_of(
            "/api/launch", {"package": "com.ok; rm -rf /"}
        )
        self.assertEqual(status, 400)

    def test_launch_valid(self):
        status, data = self.json_of("/api/launch", {"package": "com.example.app"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])

    def test_apps(self):
        status, data = self.json_of("/api/apps")
        self.assertEqual(status, 200)
        self.assertEqual(data["packages"], ["com.example.app", "org.demo"])

    def test_invalid_json(self):
        req = urllib.request.Request(
            self.url("/api/tap"),
            data=b"esto no es json",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req, timeout=10)
            self.fail("debería fallar")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)

    def test_unknown_route(self):
        status, data = self.json_of("/api/nope")
        self.assertEqual(status, 404)

    def test_static_index(self):
        status, body, _ = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"Control Android", body)

    def test_path_traversal_blocked(self):
        status, _, _ = self.request("/../../etc/passwd")
        self.assertIn(status, (404, 400))

    def test_health_without_auth(self):
        status, data = self.json_of("/api/health")
        self.assertEqual(status, 200)
        self.assertFalse(data["auth"])


class AuthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.adb_path = Path(cls.tmp.name) / "adb"
        cls.adb_path.write_text(FAKE_ADB)
        cls.adb_path.chmod(0o755)
        os.environ["PHONECTL_ADB"] = str(cls.adb_path)
        os.environ["PHONECTL_QUIET"] = "1"

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("PHONECTL_ADB", None)
        os.environ.pop("PHONECTL_QUIET", None)
        cls.tmp.cleanup()

    def setUp(self):
        self.httpd = server.make_server("127.0.0.1", 0, "s3cr3t")
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def get(self, path, headers=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", headers=headers or {}
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def test_api_requires_token(self):
        status, body = self.get("/api/status")
        self.assertEqual(status, 401)
        self.assertFalse(json.loads(body)["ok"])

    def test_api_accepts_header_token(self):
        status, body = self.get("/api/status", {"X-Auth-Token": "s3cr3t"})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])

    def test_api_accepts_bearer_token(self):
        status, _ = self.get("/api/status", {"Authorization": "Bearer s3cr3t"})
        self.assertEqual(status, 200)

    def test_static_is_public(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"Control Android", body)


if __name__ == "__main__":
    unittest.main()
