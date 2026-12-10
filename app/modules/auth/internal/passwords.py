from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def dummy_verify() -> None:
    """Spend the same time as a real verify so timing does not reveal which emails exist."""
    try:
        _hasher.verify(
            "$argon2id$v=19$m=65536,t=3,p=4$0000000000000000$0000000000000000000000",
            "dummy",
        )
    except Exception:
        pass
