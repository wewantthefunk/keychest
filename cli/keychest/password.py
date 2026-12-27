from __future__ import annotations

import secrets
import string


UPPER = string.ascii_uppercase
LOWER = string.ascii_lowercase
DIGITS = string.digits
SPECIAL = "!@#$%^&*()-_=+,.<>?/[]{};:"
ALPHABET = UPPER + LOWER + DIGITS + SPECIAL
GENERATED_LENGTH = 20
MIN_UPPER = 3
MIN_LOWER = 3
MIN_DIGIT = 3
MIN_SPECIAL = 3


def generate_password(length: int = GENERATED_LENGTH) -> str:
    if length < 14:
        raise ValueError("generated password length must be at least 14")

    chars = (
        [secrets.choice(UPPER) for _ in range(MIN_UPPER)]
        + [secrets.choice(LOWER) for _ in range(MIN_LOWER)]
        + [secrets.choice(DIGITS) for _ in range(MIN_DIGIT)]
        + [secrets.choice(SPECIAL) for _ in range(MIN_SPECIAL)]
    )
    chars.extend(secrets.choice(ALPHABET) for _ in range(length - len(chars)))

    for index in range(len(chars) - 1, 0, -1):
        swap_with = secrets.randbelow(index + 1)
        chars[index], chars[swap_with] = chars[swap_with], chars[index]

    return "".join(chars)
