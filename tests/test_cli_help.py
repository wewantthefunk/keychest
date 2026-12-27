import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cli"))

from keychest.main import main


class CliHelpTests(unittest.TestCase):
    def _run(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_help_options_print_main_help(self) -> None:
        outputs = []
        for option in ("--help", "help", "--h", "-h"):
            code, stdout, stderr = self._run([option])
            self.assertEqual(code, 0, option)
            self.assertEqual(stderr, "", option)
            self.assertIn("usage: keychest", stdout)
            self.assertIn("Keychest CLI", stdout)
            outputs.append(stdout)

        self.assertEqual(len(set(outputs)), 1)

    def test_help_lists_help_aliases(self) -> None:
        code, stdout, _stderr = self._run(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("-h, --h, --help", stdout)
        self.assertIn("help", stdout)

    def test_command_help_options_print_command_help(self) -> None:
        commands = (
            "version",
            "setup",
            "account",
            "secret",
            "get",
            "backup",
            "backup-get",
            "nuke",
            "backup-nuke",
            "help",
        )
        for command in commands:
            outputs = []
            for option in ("-h", "--h", "help", "--help"):
                code, stdout, stderr = self._run([command, option])
                self.assertEqual(code, 0, f"{command} {option}")
                self.assertEqual(stderr, "", f"{command} {option}")
                self.assertIn(f"usage: keychest {command}", stdout)
                self.assertIn("help options: -h, --h, --help, help", stdout)
                outputs.append(stdout)
            self.assertEqual(len(set(outputs)), 1, command)

    def test_profile_before_command_help_token(self) -> None:
        code, stdout, stderr = self._run(["--profile", "default", "setup", "help"])
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertIn("usage: keychest setup", stdout)

    def test_help_command_can_describe_a_topic(self) -> None:
        code, stdout, stderr = self._run(["help", "nuke"])
        self.assertEqual(code, 0)
        self.assertEqual(stderr, "")
        self.assertIn("usage: keychest nuke", stdout)


if __name__ == "__main__":
    unittest.main()
