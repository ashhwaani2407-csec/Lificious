"""Authenticated encryption helpers for field-level and backup security."""

from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ENC_PREFIX = "enc:v1:"


class CryptoService:
    """Provides AES-256-GCM encryption for local fields and passphrase backups."""

    def __init__(self, key_path: Path, env_key: str | None = None) -> None:
        self.key_path = key_path
        self._key = self._load_or_create_key(env_key)

    def _load_or_create_key(self, env_key: str | None) -> bytes:
        if env_key:
            return hashlib.sha256(env_key.encode("utf-8")).digest()
        if self.key_path.exists():
            raw = self.key_path.read_text(encoding="utf-8").strip()
            return base64.urlsafe_b64decode(raw.encode("ascii"))
        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        key = AESGCM.generate_key(bit_length=256)
        self.key_path.write_text(base64.urlsafe_b64encode(key).decode("ascii"), encoding="utf-8")
        return key

    def encrypt_text(self, plaintext: str) -> str:
        """Encrypt UTF-8 text using the local master key."""
        if plaintext.startswith(ENC_PREFIX):
            return plaintext
        nonce = os.urandom(12)
        ct = AESGCM(self._key).encrypt(nonce, plaintext.encode("utf-8"), None)
        token = base64.urlsafe_b64encode(nonce + ct).decode("ascii")
        return f"{ENC_PREFIX}{token}"

    def decrypt_text(self, token_or_plain: str) -> str:
        """Decrypt text encrypted with encrypt_text, or pass plain text through."""
        if not token_or_plain.startswith(ENC_PREFIX):
            return token_or_plain
        raw = base64.urlsafe_b64decode(token_or_plain[len(ENC_PREFIX):].encode("ascii"))
        nonce, ct = raw[:12], raw[12:]
        plain = AESGCM(self._key).decrypt(nonce, ct, None)
        return plain.decode("utf-8")

    @staticmethod
    def _derive_key(passphrase: str, salt: bytes) -> bytes:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=200_000,
        )
        return kdf.derive(passphrase.encode("utf-8"))

    @classmethod
    def encrypt_with_passphrase(cls, plaintext: str, passphrase: str) -> dict[str, str]:
        """Encrypt plaintext JSON/text into a portable PBKDF2+AESGCM envelope."""
        if len(passphrase) < 4:
            raise ValueError("Passphrase must be at least 4 characters.")
        salt = os.urandom(16)
        nonce = os.urandom(12)
        key = cls._derive_key(passphrase, salt)
        ct = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), None)
        return {
            "format": "lifeos-encrypted-backup-v1",
            "kdf": "pbkdf2-sha256-200k",
            "salt": base64.urlsafe_b64encode(salt).decode("ascii"),
            "nonce": base64.urlsafe_b64encode(nonce).decode("ascii"),
            "ciphertext": base64.urlsafe_b64encode(ct).decode("ascii"),
        }

    @classmethod
    def decrypt_with_passphrase(cls, envelope: dict[str, str], passphrase: str) -> str:
        """Decrypt a portable PBKDF2+AESGCM envelope back to plaintext."""
        if envelope.get("format") != "lifeos-encrypted-backup-v1":
            raise ValueError("Unsupported encrypted backup format.")
        salt = base64.urlsafe_b64decode(envelope["salt"].encode("ascii"))
        nonce = base64.urlsafe_b64decode(envelope["nonce"].encode("ascii"))
        ct = base64.urlsafe_b64decode(envelope["ciphertext"].encode("ascii"))
        key = cls._derive_key(passphrase, salt)
        plain = AESGCM(key).decrypt(nonce, ct, None)
        return plain.decode("utf-8")
