"""Fernet-based encryption for API credentials at rest."""
import os
from cryptography.fernet import Fernet

_key = os.environ.get("ENCRYPTION_KEY")
if not _key:
    raise RuntimeError("ENCRYPTION_KEY missing in environment")

_fernet = Fernet(_key.encode())


def encrypt(plain: str) -> str:
    return _fernet.encrypt(plain.encode()).decode()


def decrypt(cipher: str) -> str:
    return _fernet.decrypt(cipher.encode()).decode()
