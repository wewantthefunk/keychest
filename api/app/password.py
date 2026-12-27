from __future__ import annotations


MIN_LENGTH = 14
MIN_UPPER = 3
MIN_LOWER = 3
MIN_DIGIT = 3
MIN_SPECIAL = 3
SPECIAL_CHARS = set("!@#$%^&*()-_=+,.<>?/[]{};:")


def password_strength_errors(password: str) -> list[str]:
    errors: list[str] = []

    if len(password) < MIN_LENGTH:
        errors.append(f"at least {MIN_LENGTH} characters")

    upper = sum(1 for char in password if char.isupper())
    lower = sum(1 for char in password if char.islower())
    digits = sum(1 for char in password if char.isdigit())
    special = sum(1 for char in password if char in SPECIAL_CHARS)

    if upper < MIN_UPPER:
        errors.append(f"at least {MIN_UPPER} uppercase letters")
    if lower < MIN_LOWER:
        errors.append(f"at least {MIN_LOWER} lowercase letters")
    if digits < MIN_DIGIT:
        errors.append(f"at least {MIN_DIGIT} numbers")
    if special < MIN_SPECIAL:
        errors.append(f"at least {MIN_SPECIAL} special symbols")

    return errors


def password_strength_message(password: str) -> str | None:
    errors = password_strength_errors(password)
    if not errors:
        return None
    return "password must contain " + ", ".join(errors)
