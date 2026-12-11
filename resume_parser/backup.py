from __future__ import annotations
"""Passphrase-encrypted account data backups (scrypt + Fernet)."""
import base64
import json
import os

MAGIC = b"RPAE1"

def _fernet(passphrase: str, salt: bytes) -> Fernet:
    try:
        from cryptography.fernet import Fernet
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    except ImportError as exc:
        raise ImportError("Install the project requirements to enable encrypted backups.") from exc
    if len(passphrase) < 12:
        raise ValueError("Use a backup passphrase with at least 12 characters.")
    kdf = Scrypt(salt=salt, length=32, n=2**15, r=8, p=1)
    return Fernet(base64.urlsafe_b64encode(kdf.derive(passphrase.encode("utf-8"))))

def encrypt_backup(payload: dict, passphrase: str) -> bytes:
    salt = os.urandom(16)
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return MAGIC + salt + _fernet(passphrase, salt).encrypt(body)

def decrypt_backup(blob: bytes, passphrase: str) -> dict:
    try:
        from cryptography.fernet import InvalidToken
    except ImportError as exc:
        raise ImportError("Install the project requirements to enable encrypted backups.") from exc
    if not blob.startswith(MAGIC) or len(blob) < len(MAGIC) + 17:
        raise ValueError("This is not a Resume Parser encrypted backup.")
    salt = blob[len(MAGIC):len(MAGIC)+16]
    try:
        data = _fernet(passphrase, salt).decrypt(blob[len(MAGIC)+16:])
        payload = json.loads(data)
    except (InvalidToken, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("The passphrase is incorrect or the backup is damaged.") from exc
    if not isinstance(payload, dict) or payload.get("format") != "resume-parser-account-export-v1":
        raise ValueError("The backup contents are not supported.")
    return payload

