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

from keychest.backup import call_backup
from keychest.main import main


class BackupHandler(BaseHTTPRequestHandler):
    last_payload = None
    mode = "ok"

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        BackupHandler.last_payload = json.loads(self.rfile.read(length).decode("utf-8"))

        if self.path != "/backup":
            self.send_response(404)
            self.end_headers()
            return

        if BackupHandler.mode == "ok":
            body = json.dumps(
                {
                    "status": "backed_up",
                    "access_key_id": "key-id",
                    "count": 1,
                    "names": ["secret-name"],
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


class CliBackupTests(unittest.TestCase):
    def setUp(self) -> None:
        BackupHandler.last_payload = None
        BackupHandler.mode = "ok"
        self.server = HTTPServer(("127.0.0.1", 0), BackupHandler)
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

    def test_call_backup_posts_fields(self) -> None:
        status_code, payload = call_backup(
            self.api_url,
            "master-secret",
            "key-id",
            "key-secret",
        )
        self.assertEqual(status_code, 200)
        self.assertEqual(payload["status"], "backed_up")
        self.assertEqual(
            BackupHandler.last_payload,
            {
                "master_password": "master-secret",
                "access_key_id": "key-id",
                "access_key_secret": "key-secret",
            },
        )

    def test_backup_command_prints_result(self) -> None:
        stdout = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stdout(stdout):
                code = main(["backup", "master-secret", "key-id", "key-secret"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), "backed_up\ncount  1\nsecret-name\n")

    def test_backup_command_unauthorized(self) -> None:
        BackupHandler.mode = "unauthorized"
        stderr = io.StringIO()
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CONFIG": str(self.config_path)}, clear=False
        ):
            with redirect_stderr(stderr):
                code = main(["backup", "wrong-master", "key-id", "key-secret"])
        self.assertEqual(code, 1)
        self.assertEqual(stderr.getvalue(), "unauthorized\n")


if __name__ == "__main__":
    unittest.main()
