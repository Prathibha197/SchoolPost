from __future__ import annotations

import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken


class TokenCipher:
    """Encrypts and decrypts stored Google OAuth tokens at rest using Fernet."""

    def __init__(self, key: str | None = None) -> None:
        if key:
            # Accept either a raw 44-char Fernet key or derive one deterministically from a passphrase
            raw = key.encode("utf-8")
            try:
                self._fernet = Fernet(raw)
            except ValueError:
                digest = hashlib.sha256(raw).digest()
                self._fernet = Fernet(base64.urlsafe_b64encode(digest))
        else:
            self._fernet = Fernet(Fernet.generate_key())

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("Unable to decrypt stored OAuth token") from exc
