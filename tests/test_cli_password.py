import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cli"))
sys.path.insert(0, str(ROOT / "api"))

from app.password import password_strength_errors
from keychest.password import SPECIAL, generate_password


class GeneratePasswordTests(unittest.TestCase):
    def test_generated_password_meets_strength_rules(self) -> None:
        password = generate_password()
        self.assertGreaterEqual(len(password), 14)
        self.assertEqual(password_strength_errors(password), [])
        self.assertTrue(all(char.isalnum() or char in SPECIAL for char in password))
        self.assertFalse(any(char in "'\"\\" for char in password))

    def test_generated_passwords_are_not_constant(self) -> None:
        passwords = {generate_password() for _ in range(8)}
        self.assertGreater(len(passwords), 1)
        for password in passwords:
            self.assertFalse(any(char in "'\"\\" for char in password))


if __name__ == "__main__":
    unittest.main()
