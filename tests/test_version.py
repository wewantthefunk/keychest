import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cli"))

from keychest.http import USER_AGENT
from keychest.main import main
from keychest.version import fetch_api_version, read_cli_version


class VersionHandler(BaseHTTPRequestHandler):
    last_user_agent = None

    def do_GET(self) -> None:  # noqa: N802
        VersionHandler.last_user_agent = self.headers.get("User-Agent")
        if self.path != "/version":
            self.send_response(404)
            self.end_headers()
            return
        body = json.dumps({"version": "9.9.9"}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


class VersionTests(unittest.TestCase):
    def test_read_cli_version(self) -> None:
        version_file = ROOT / "cli" / "VERSION"
        with mock.patch.dict(
            os.environ, {"KEYCHEST_CLI_VERSION_FILE": str(version_file)}
        ):
            self.assertEqual(read_cli_version(), "0.1.0")

    def test_fetch_api_version(self) -> None:
        server = HTTPServer(("127.0.0.1", 0), VersionHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            host, port = server.server_address
            version = fetch_api_version(f"http://{host}:{port}")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
        self.assertEqual(version, "9.9.9")
        self.assertEqual(VersionHandler.last_user_agent, USER_AGENT)
        self.assertFalse(VersionHandler.last_user_agent.startswith("Python-urllib"))

    def test_version_command(self) -> None:
        server = HTTPServer(("127.0.0.1", 0), VersionHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        host, port = server.server_address

        tempdir = tempfile.TemporaryDirectory()
        config_path = Path(tempdir.name) / ".env"
        config_path.write_text(
            f"[default]\napi_url = http://{host}:{port}\n",
            encoding="utf-8",
        )

        env = {
            "KEYCHEST_CONFIG": str(config_path),
            "KEYCHEST_CLI_VERSION_FILE": str(ROOT / "cli" / "VERSION"),
        }
        stdout = io.StringIO()
        try:
            with mock.patch.dict(os.environ, env, clear=False):
                with redirect_stdout(stdout):
                    code = main(["version"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
            tempdir.cleanup()

        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), "cli  0.1.0\napi  9.9.9\n")


if __name__ == "__main__":
    unittest.main()
