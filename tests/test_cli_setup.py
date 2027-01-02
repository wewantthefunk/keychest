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
from keychest.setup import call_setup


class SetupHandler(BaseHTTPRequestHandler):
    last_password = None
    mode = "created"

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        SetupHandler.last_password = payload.get("master_password")

        if self.path != "/setup":
            self.send_response(404)
            self.end_headers()
            return

        if SetupHandler.mode == "created":
            body = json.dumps({"status": "created"}).encode("utf-8")
            self.send_response(201)
        elif SetupHandler.mode == "authorized":
            body = json.dumps({"status": "authorized"}).encode("utf-8")
            self.send_response(200)
        elif SetupHandler.mode == "weak":
            body = json.dumps(
                {"detail": "password must contain at least 14 characters"}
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


class CliSetupTests(unittest.TestCase):
    def setUp(self) -> None:
        SetupHandler.last_password = None
        SetupHandler.mode = "created"
        self.server = HTTPServer(("127.0.0.1", 0), SetupHandler)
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

    def test_call_setup_posts_password(self) -> None:
        status_code, payload = call_setup(self.api_url, "cli-secret")
        self.assertEqual(status_code, 201)
        self.assertEqual(payload, {"status": "created"})
        self.assertEqual(SetupHandler.last_password, "cli-secret")

    def test_setup_command_created(self) -> None:
        stdout = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stdout(stdout):
                code = main(["setup", "cli-secret"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), "created\n")
        self.assertEqual(SetupHandler.last_password, "cli-secret")

    def test_setup_command_authorized(self) -> None:
        SetupHandler.mode = "authorized"
        stdout = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stdout(stdout):
                code = main(["setup", "cli-secret"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), "authorized\n")

    def test_setup_command_unauthorized(self) -> None:
        SetupHandler.mode = "unauthorized"
        stderr = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stderr(stderr):
                code = main(["setup", "wrong-secret"])
        self.assertEqual(code, 1)
        self.assertEqual(stderr.getvalue(), "unauthorized\n")

    def test_setup_command_weak_password(self) -> None:
        SetupHandler.mode = "weak"
        stderr = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stderr(stderr):
                code = main(["setup", "short"])
        self.assertEqual(code, 1)
        self.assertEqual(
            stderr.getvalue(), "password must contain at least 14 characters\n"
        )

    def test_setup_command_generate(self) -> None:
        stdout = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with mock.patch(
                "keychest.main.generate_password", return_value="AAAbbb111!!!xxGEN"
            ):
                with redirect_stdout(stdout):
                    code = main(["setup", "generate"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), "created\nAAAbbb111!!!xxGEN\n")
        self.assertEqual(SetupHandler.last_password, "AAAbbb111!!!xxGEN")
        self.assertNotEqual(SetupHandler.last_password, "generate")


if __name__ == "__main__":
    unittest.main()
