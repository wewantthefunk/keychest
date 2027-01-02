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
from keychest.secret import call_secret


class SecretHandler(BaseHTTPRequestHandler):
    last_payload = None
    mode = "created"

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        SecretHandler.last_payload = json.loads(self.rfile.read(length).decode("utf-8"))

        if self.path != "/secret":
            self.send_response(404)
            self.end_headers()
            return

        if SecretHandler.mode == "created":
            body = json.dumps({"status": "created", "name": "db-password"}).encode(
                "utf-8"
            )
            self.send_response(201)
        elif SecretHandler.mode == "updated":
            body = json.dumps({"status": "updated", "name": "db-password"}).encode(
                "utf-8"
            )
            self.send_response(200)
        elif SecretHandler.mode == "invalid":
            body = json.dumps(
                {
                    "detail": "secret name must be 1-128 characters of letters, numbers, '.', '_' or '-'"
                }
            ).encode("utf-8")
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


class CliSecretTests(unittest.TestCase):
    def setUp(self) -> None:
        SecretHandler.last_payload = None
        SecretHandler.mode = "created"
        self.server = HTTPServer(("127.0.0.1", 0), SecretHandler)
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

    def test_call_secret_posts_fields(self) -> None:
        status_code, payload = call_secret(
            self.api_url,
            "key-id",
            "key-secret",
            "db-password",
            "super-secret-value",
        )
        self.assertEqual(status_code, 201)
        self.assertEqual(payload["status"], "created")
        self.assertEqual(
            SecretHandler.last_payload,
            {
                "access_key_id": "key-id",
                "access_key_secret": "key-secret",
                "name": "db-password",
                "secret": "super-secret-value",
            },
        )

    def test_secret_command_created(self) -> None:
        stdout = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stdout(stdout):
                code = main(
                    [
                        "secret",
                        "key-id",
                        "key-secret",
                        "db-password",
                        "super-secret-value",
                    ]
                )
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), "created\n")

    def test_secret_command_updated(self) -> None:
        SecretHandler.mode = "updated"
        stdout = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stdout(stdout):
                code = main(
                    [
                        "secret",
                        "key-id",
                        "key-secret",
                        "db-password",
                        "super-secret-value",
                    ]
                )
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), "updated\n")

    def test_secret_command_unauthorized(self) -> None:
        SecretHandler.mode = "unauthorized"
        stderr = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stderr(stderr):
                code = main(
                    [
                        "secret",
                        "key-id",
                        "wrong-secret",
                        "db-password",
                        "super-secret-value",
                    ]
                )
        self.assertEqual(code, 1)
        self.assertEqual(stderr.getvalue(), "unauthorized\n")


if __name__ == "__main__":
    unittest.main()
