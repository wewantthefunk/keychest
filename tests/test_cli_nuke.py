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
from keychest.nuke import call_nuke


class NukeHandler(BaseHTTPRequestHandler):
    last_payload = None
    mode = "ok"

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        NukeHandler.last_payload = json.loads(self.rfile.read(length).decode("utf-8"))

        if self.path != "/nuke":
            self.send_response(404)
            self.end_headers()
            return

        if NukeHandler.mode == "ok":
            body = json.dumps(
                {
                    "status": "nuked",
                    "access_key_id": "key-id",
                    "secrets": 1,
                }
            ).encode("utf-8")
            self.send_response(200)
        else:
            body = json.dumps({"detail": "unauthorized"}).encode("utf-8")
            self.send_response(401)

        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


class CliNukeTests(unittest.TestCase):
    def setUp(self) -> None:
        NukeHandler.last_payload = None
        NukeHandler.mode = "ok"
        self.server = HTTPServer(("127.0.0.1", 0), NukeHandler)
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

    def test_call_nuke_posts_fields(self) -> None:
        status_code, payload = call_nuke(
            self.api_url,
            "master-secret",
            "key-id",
        )
        self.assertEqual(status_code, 200)
        self.assertEqual(payload["status"], "nuked")
        self.assertEqual(
            NukeHandler.last_payload,
            {
                "master_password": "master-secret",
                "access_key_id": "key-id",
            },
        )

    def test_nuke_command_prints_result(self) -> None:
        stdout = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stdout(stdout):
                code = main(["nuke", "master-secret", "key-id"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), "nuked\nsecrets  1\n")
        self.assertEqual(
            NukeHandler.last_payload,
            {
                "master_password": "master-secret",
                "access_key_id": "key-id",
            },
        )

    def test_nuke_command_unauthorized(self) -> None:
        NukeHandler.mode = "unauthorized"
        stderr = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stderr(stderr):
                code = main(["nuke", "wrong-master", "key-id"])
        self.assertEqual(code, 1)
        self.assertEqual(stderr.getvalue(), "unauthorized\n")


if __name__ == "__main__":
    unittest.main()
