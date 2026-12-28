import os
from cryptography.fernet import Fernet

_secret_key = (os.getenv("API_DRFT_SECRET") or "").strip()
if not _secret_key:
    raise ValueError("API_DRFT_SECRET not set in environment")

_cipher_suite = Fernet(_secret_key.encode())


def encrypt_credential(plain_text: str | None) -> str | None:
    if not plain_text:
        return None
    return _cipher_suite.encrypt(plain_text.encode()).decode()


def decrypt_credential(encrypted_blob: str) -> str | None:
    if not encrypted_blob:
        return None
    try:
        return _cipher_suite.decrypt(encrypted_blob.encode()).decode()
    except Exception:
        return None
