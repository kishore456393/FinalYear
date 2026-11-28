from pathlib import Path

_BLOCKLIST_PATH = Path(__file__).with_name("common_passwords.txt")
_WEAK_PASSWORDS = frozenset(_BLOCKLIST_PATH.read_text(encoding="utf-8").splitlines())


def is_acceptable_password(password: str) -> bool:
    return 15 <= len(password) <= 128 and password.casefold() not in _WEAK_PASSWORDS
