"""Encryption at rest for vault notes and database content.

A random Fernet key is generated on first use and stored next to the vault.
On Windows the key file is wrapped with DPAPI (user-scoped), so only the same
OS user account can unwrap it; on other platforms it is a 0600 file.

Encrypted payloads are prefixed with a magic marker so decrypt() can pass
plaintext through untouched — a vault can hold a mix of encrypted and plain
notes (e.g. after toggling `encrypt_at_rest`).
"""

import os
import sys
from pathlib import Path

from cryptography.fernet import Fernet

MAGIC = b"VLYENC1\n"
_DPAPI_MAGIC = b"DPAPI1\n"


def _protect_key(key: bytes) -> bytes:
    if sys.platform == "win32":
        import win32crypt

        return _DPAPI_MAGIC + win32crypt.CryptProtectData(
            key, "voicely vault key", None, None, None, 0
        )
    return key


def _unprotect_key(blob: bytes) -> bytes:
    if blob.startswith(_DPAPI_MAGIC):
        import win32crypt

        return win32crypt.CryptUnprotectData(
            blob[len(_DPAPI_MAGIC):], None, None, None, 0
        )[1]
    return blob


def _load_or_create_key(key_path: Path) -> bytes:
    if key_path.exists():
        return _unprotect_key(key_path.read_bytes())
    key = Fernet.generate_key()
    key_path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(key_path, flags, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(_protect_key(key))
    return key


class VaultCrypto:
    """Encrypts/decrypts byte payloads with a per-vault key.

    With `enabled=False`, encrypt() is a no-op but decrypt() still passes
    plaintext through and raises on encrypted data (the key would be needed).
    """

    def __init__(self, key_path: str | Path, enabled: bool = True):
        self.key_path = Path(key_path)
        self.enabled = enabled
        self._fernet: Fernet | None = None

    def _ensure_fernet(self) -> Fernet:
        if self._fernet is None:
            self._fernet = Fernet(_load_or_create_key(self.key_path))
        return self._fernet

    def encrypt(self, data: bytes) -> bytes:
        if not self.enabled:
            return data
        return MAGIC + self._ensure_fernet().encrypt(data)

    def decrypt(self, data: bytes) -> bytes:
        if data.startswith(MAGIC):
            return self._ensure_fernet().decrypt(data[len(MAGIC):])
        return data
