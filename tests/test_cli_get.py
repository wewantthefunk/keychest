import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cli"))

from keychest.main import main
from keychest.secret import call_secret_get


class GetHandler(BaseHTTPRequestHandler):
    last_payload = None
    mode = "found"

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        GetHandler.last_payload = json.loads(self.rfile.read(length).decode("utf-8"))

        if self.path != "/secret/get":
            self.send_response(404)
            self.end_headers()
            return

        if GetHandler.mode == "found":
            body = json.dumps({"secret": "super-secret-value"}).encode("utf-8")
            self.send_response(200)
        elif GetHandler.mode == "missing":
            body = json.dumps({"detail": "secret not found"}).encode("utf-8")
            self.send_response(404)
        else:
            body = json.dumps({"detail": "unauthorized"}).encode("utf-8")
            self.send_response(401)

        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


class CliGetTests(unittest.TestCase):
    def setUp(self) -> None:
        GetHandler.last_payload = None
        GetHandler.mode = "found"
        self.server = HTTPServer(("127.0.0.1", 0), GetHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address

        self.tempdir = tempfile.TemporaryDirectory()
        self.config_path = Path(self.tempdir.name) / ".env"
        self.config_path.write_text(
            f"[default]\napi_url = http://{host}:{port}\n",
            encoding="utf-8",
        )
        self.api_url = f"http://{host}:{port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tempdir.cleanup()

    def test_call_secret_get_posts_fields(self) -> None:
        status_code, payload = call_secret_get(
            self.api_url,
            "key-id",
            "key-secret",
            "db-password",
        )
        self.assertEqual(status_code, 200)
        self.assertEqual(payload, {"secret": "super-secret-value"})
        self.assertEqual(
            GetHandler.last_payload,
            {
                "access_key_id": "key-id",
                "access_key_secret": "key-secret",
                "name": "db-password",
            },
        )

    def test_get_command_prints_secret(self) -> None:
        stdout = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stdout(stdout):
                code = main(["get", "key-id", "key-secret", "db-password"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), "super-secret-value\n")

    def test_get_command_unauthorized(self) -> None:
        GetHandler.mode = "unauthorized"
        stderr = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stderr(stderr):
                code = main(["get", "key-id", "wrong-secret", "db-password"])
        self.assertEqual(code, 1)
        self.assertEqual(stderr.getvalue(), "unauthorized\n")


if __name__ == "__main__":
    unittest.main()
