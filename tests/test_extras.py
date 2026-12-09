"""Tests de las funciones nuevas: túnel, Telegram y push de archivos."""

import os
import tempfile
import unittest
from pathlib import Path

from phonecontrol import adb, cli
from phonecontrol.telegram import _encode, human_size, parse_command

FAKE_ADB = r"""#!/bin/sh
case "$*" in
  devices) printf 'List of devices attached\nfake-1\tdevice\n\n' ;;
  *" push "*) printf '1 file pushed.\n' ;;
  *"shell am broadcast"*) printf 'Broadcasting: Intent\n' ;;
  *) printf 'ok\n' ;;
esac
exit 0
"""


class ParseCommandTest(unittest.TestCase):
    def test_plain_text(self):
        self.assertEqual(parse_command("hola mundo"), (None, "hola mundo"))

    def test_simple_command(self):
        self.assertEqual(parse_command("/foto"), ("foto", ""))

    def test_command_with_argument(self):
        self.assertEqual(parse_command("/texto hola mundo"), ("texto", "hola mundo"))

    def test_command_with_bot_suffix(self):
        self.assertEqual(parse_command("/estado@mi_bot"), ("estado", ""))

    def test_unknown_prefix(self):
        self.assertEqual(parse_command(" /tocar 1 2 "), ("tocar", "1 2"))


class EncodeTest(unittest.TestCase):
    def test_urlencoded_without_files(self):
        body, headers = _encode({"chat_id": 1, "text": "hola"})
        self.assertEqual(
            headers["Content-Type"], "application/x-www-form-urlencoded"
        )
        self.assertIn(b"chat_id=1", body)
        self.assertIn(b"text=hola", body)

    def test_multipart_with_files(self):
        body, headers = _encode(
            {"chat_id": 5, "caption": "x"},
            {"photo": ("p.png", b"\x89PNGdata", "image/png")},
        )
        self.assertTrue(headers["Content-Type"].startswith("multipart/form-data"))
        boundary = headers["Content-Type"].split("boundary=")[1].encode()
        self.assertIn(b"--" + boundary, body)
        self.assertIn(b'name="chat_id"', body)
        self.assertIn(b'filename="p.png"', body)
        self.assertIn(b"\x89PNGdata", body)
        self.assertTrue(body.rstrip().endswith(b"--" + boundary + b"--"))

    def test_skips_none_values(self):
        body, _ = _encode({"a": 1, "b": None})
        self.assertNotIn(b"b=", body)


class HumanSizeTest(unittest.TestCase):
    def test_units(self):
        self.assertEqual(human_size(900), "900 B")
        self.assertEqual(human_size(2048), "2 KB")
        self.assertEqual(human_size(3 * 1024 * 1024), "3.0 MB")


class TunnelUrlTest(unittest.TestCase):
    def test_matches_quick_tunnel(self):
        line = '{"url":"https://brave-lion-tap.trycloudflare.com"}'
        match = cli.TUNNEL_RE.search(line)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(0), "https://brave-lion-tap.trycloudflare.com")

    def test_ignores_other_urls(self):
        self.assertIsNone(cli.TUNNEL_RE.search("https://github.com/x"))
        self.assertIsNone(
            cli.TUNNEL_RE.search("https://api.trycloudflare.com.evil.test")
        )

    def test_rate_limit_hint(self):
        lines = ["ERR quick tunnel provisioning failed with status 429"]
        self.assertIn("429", cli.tunnel_error_hint(lines))
        self.assertIsNone(cli.tunnel_error_hint(["INF ok"]))


class NgrokUrlTest(unittest.TestCase):
    def test_matches_started_tunnel_line(self):
        line = (
            't=2026-12-09 lvl=info msg="started tunnel" '
            "name=command_line addr=http://127.0.0.1:8765 "
            "url=https://ab12-cd34.ngrok-free.app"
        )
        match = cli.NGROK_RE.search(line)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(0), "https://ab12-cd34.ngrok-free.app")

    def test_matches_legacy_domain(self):
        match = cli.NGROK_RE.search("url=https://algo.ngrok.io")
        self.assertIsNotNone(match)
        self.assertEqual(match.group(0), "https://algo.ngrok.io")

    def test_ignores_lookalike_domains(self):
        self.assertIsNone(
            cli.NGROK_RE.search("https://x.ngrok-free.app.evil.test")
        )
        self.assertIsNone(cli.NGROK_RE.search("https://github.com/x"))

    def test_missing_authtoken_hint(self):
        hint = cli.tunnel_error_hint(
            ["ERROR: ERR_NGROK_4018 authtoken missing"], "ngrok"
        )
        self.assertIn("authtoken", hint)
        self.assertIn("dashboard.ngrok.com", hint)

    def test_single_agent_hint(self):
        hint = cli.tunnel_error_hint(["ERROR: ERR_NGROK_108"], "ngrok")
        self.assertIn("un solo agente", hint)

    def test_ngrok_has_no_cloudflare_hint(self):
        self.assertIsNone(cli.tunnel_error_hint(["status 429"], "ngrok"))


class AdbPushTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        fake = Path(self.tmp.name) / "adb"
        fake.write_text(FAKE_ADB)
        fake.chmod(0o755)
        self.previous = os.environ.get("PHONECTL_ADB")
        os.environ["PHONECTL_ADB"] = str(fake)

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("PHONECTL_ADB", None)
        else:
            os.environ["PHONECTL_ADB"] = self.previous
        self.tmp.cleanup()

    def test_push(self):
        self.assertIn("pushed", adb.push("/tmp/a.jpg", "/sdcard/Download/a.jpg"))

    def test_scan_file(self):
        self.assertIn("Broadcasting", adb.scan_file("/sdcard/Download/a.jpg"))

    def test_launch_rejects_injection(self):
        with self.assertRaises(adb.AdbError):
            adb.launch("com.ok; reboot")


class CliParserTest(unittest.TestCase):
    def test_tunnel_defaults(self):
        args = cli.build_parser().parse_args(["tunnel"])
        self.assertEqual(args.port, 8765)
        self.assertEqual(args.provider, "cloudflare")
        self.assertIs(args.func, cli.cmd_tunnel)

    def test_tunnel_ngrok_provider(self):
        args = cli.build_parser().parse_args(
            ["tunnel", "--provider", "ngrok", "--ngrok-token", "abc"]
        )
        self.assertEqual(args.provider, "ngrok")
        self.assertEqual(args.ngrok_token, "abc")

    def test_bot_allow_multiple(self):
        args = cli.build_parser().parse_args(["bot", "--allow", "1", "--allow", "2"])
        self.assertEqual(args.allow, [1, 2])
        self.assertIs(args.func, cli.cmd_bot)

    def test_up_flags(self):
        args = cli.build_parser().parse_args(
            ["up", "--no-tunnel", "--allow", "42"]
        )
        self.assertTrue(args.no_tunnel)
        self.assertFalse(args.no_bot)
        self.assertEqual(args.allow, [42])
        self.assertIs(args.func, cli.cmd_up)


class ConfigTest(unittest.TestCase):
    def test_reads_pairs_and_quotes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.env"
            path.write_text(
                "# comentario\n"
                "port=8765\n"
                "panel_token='secreto'\n"
                "\n"
                'telegram_allow="1,2"\n'
                "sin_igual\n"
            )
            config = cli.load_config(path)
        self.assertEqual(config["port"], "8765")
        self.assertEqual(config["panel_token"], "secreto")
        self.assertEqual(config["telegram_allow"], "1,2")
        self.assertNotIn("sin_igual", config)

    def test_missing_file_is_empty(self):
        self.assertEqual(cli.load_config(Path("/no/existe/env")), {})


if __name__ == "__main__":
    unittest.main()
