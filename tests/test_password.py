import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from app.password import password_strength_errors, password_strength_message


class PasswordStrengthTests(unittest.TestCase):
    def test_accepts_strong_password(self) -> None:
        self.assertEqual(password_strength_errors("AAAbbb111!!!xx"), [])
        self.assertIsNone(password_strength_message("AAAbbb111!!!xx"))

    def test_rejects_short_password(self) -> None:
        errors = password_strength_errors("AAAbbb11!!")
        self.assertIn("at least 14 characters", errors)

    def test_requires_three_of_each_class(self) -> None:
        errors = password_strength_errors("AAbbcccc111!!!")
        self.assertIn("at least 3 uppercase letters", errors)

        errors = password_strength_errors("AAABBB111!!!xx")
        self.assertIn("at least 3 lowercase letters", errors)

        errors = password_strength_errors("AAAbbbccc11!!!")
        self.assertIn("at least 3 numbers", errors)

        errors = password_strength_errors("AAAbbb1111!!xx")
        self.assertIn("at least 3 special symbols", errors)

    def test_quotes_and_backslash_are_not_special_symbols(self) -> None:
        errors = password_strength_errors("AAAbbb111'''xx")
        self.assertIn("at least 3 special symbols", errors)

        errors = password_strength_errors('AAAbbb111"""xx')
        self.assertIn("at least 3 special symbols", errors)

        errors = password_strength_errors("AAAbbb111\\\\\\xx")
        self.assertIn("at least 3 special symbols", errors)


if __name__ == "__main__":
    unittest.main()
