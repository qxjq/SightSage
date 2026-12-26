from datetime import datetime, timedelta, timezone
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from secrets import token_bytes, token_urlsafe


PBKDF2_ITERATIONS = 100_000
SESSION_TTL_DAYS = 30


def hash_password(password: str) -> tuple[str, str]:
    salt = token_bytes(16)
    password_hash = pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return salt.hex(), password_hash.hex()


def verify_password(password: str, salt_hex: str, password_hash_hex: str) -> bool:
    candidate = pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        PBKDF2_ITERATIONS,
    )
    return compare_digest(candidate.hex(), password_hash_hex)


def create_session_token() -> str:
    return token_urlsafe(48)


def session_expiry(now: datetime | None = None) -> datetime:
    base = now or datetime.now(timezone.utc)
    return base + timedelta(days=SESSION_TTL_DAYS)
