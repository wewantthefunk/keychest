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

from keychest.account import call_account
from keychest.main import main


class AccountHandler(BaseHTTPRequestHandler):
    last_password = None
    mode = "created"

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        AccountHandler.last_password = payload.get("master_password")

        if self.path != "/account":
            self.send_response(404)
            self.end_headers()
            return

        if AccountHandler.mode == "created":
            body = json.dumps(
                {
                    "access_key_id": "test-access-key-id",
                    "access_key_secret": "test-access-key-secret",
                }
            ).encode("utf-8")
            self.send_response(201)
        elif AccountHandler.mode == "missing":
            body = json.dumps({"detail": "master key is not set up"}).encode("utf-8")
            self.send_response(400)
        else:
            body = json.dumps({"detail": "unauthorized"}).encode("utf-8")
            self.send_response(401)

        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


class CliAccountTests(unittest.TestCase):
    def setUp(self) -> None:
        AccountHandler.last_password = None
        AccountHandler.mode = "created"
        self.server = HTTPServer(("127.0.0.1", 0), AccountHandler)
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

    def test_call_account_posts_password(self) -> None:
        status_code, payload = call_account(self.api_url, "master-secret")
        self.assertEqual(status_code, 201)
        self.assertEqual(payload["access_key_id"], "test-access-key-id")
        self.assertEqual(AccountHandler.last_password, "master-secret")

    def test_account_command_prints_credentials(self) -> None:
        stdout = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stdout(stdout):
                code = main(["account", "master-secret"])
        self.assertEqual(code, 0)
        self.assertEqual(
            stdout.getvalue(),
            "access_key_id  test-access-key-id\n"
            "access_key_secret  test-access-key-secret\n",
        )
        self.assertEqual(AccountHandler.last_password, "master-secret")

    def test_account_command_unauthorized(self) -> None:
        AccountHandler.mode = "unauthorized"
        stderr = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stderr(stderr):
                code = main(["account", "wrong-secret"])
        self.assertEqual(code, 1)
        self.assertEqual(stderr.getvalue(), "unauthorized\n")

    def test_account_command_requires_setup(self) -> None:
        AccountHandler.mode = "missing"
        stderr = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stderr(stderr):
                code = main(["account", "master-secret"])
        self.assertEqual(code, 1)
        self.assertEqual(stderr.getvalue(), "master key is not set up\n")


if __name__ == "__main__":
    unittest.main()
