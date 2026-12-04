"""The optional PIN that protects changes made on the site. Only a salted hash is stored."""
import hashlib
import hmac
import os
import re

ROUNDS = 100_000


def valid_pin(pin):
    return isinstance(pin, str) and re.fullmatch(r"\d{4,8}", pin) is not None


def hash_pin(pin):
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, ROUNDS)
    return f"pbkdf2${salt.hex()}${digest.hex()}"


def check_pin(pin, stored):
    try:
        _, salt, digest = stored.split("$")
        attempt = hashlib.pbkdf2_hmac("sha256", (pin or "").encode(), bytes.fromhex(salt), ROUNDS)
        return hmac.compare_digest(attempt.hex(), digest)
    except (ValueError, AttributeError):
        return False


def self_check():
    stored = hash_pin("1234")
    assert stored.startswith("pbkdf2$") and "1234" not in stored
    assert check_pin("1234", stored) and not check_pin("4321", stored) and not check_pin("", stored)
    assert hash_pin("1234") != stored  # a new salt every time
    assert valid_pin("1234") and valid_pin("12345678")
    assert not valid_pin("123") and not valid_pin("12a4") and not valid_pin(None) and not valid_pin("123456789")
    assert not check_pin("1234", "garbage")
