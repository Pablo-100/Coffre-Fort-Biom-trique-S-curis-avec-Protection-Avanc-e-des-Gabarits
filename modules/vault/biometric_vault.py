"""Coffre-fort biométrique AES-256 pour fichiers sensibles."""

from __future__ import annotations

import base64
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from Crypto.Cipher import AES
from Crypto.Protocol.KDF import PBKDF2
from Crypto.Random import get_random_bytes
from Crypto.Hash import SHA256


def _canonical_minutiae_payload(minutiae: list[dict] | dict | str) -> str:
    if isinstance(minutiae, str):
        try:
            parsed = json.loads(minutiae)
        except json.JSONDecodeError:
            parsed = minutiae
    else:
        parsed = minutiae

    return json.dumps(parsed, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


@dataclass(slots=True)
class VaultPackage:
    version: int
    algorithm: str
    salt: str
    nonce: str
    tag: str
    ciphertext: str
    created_at: str
    source_name: str


class BiometricFileVault:
    """Chiffre/déchiffre des fichiers avec une clé dérivée d'un template biométrique."""

    def __init__(self, secret_key: str = "biometric_system_2025", iterations: int = 200_000):
        self.secret_key = secret_key
        self.iterations = iterations

    def derive_key(self, minutiae: list[dict] | dict | str, salt: bytes) -> bytes:
        payload = _canonical_minutiae_payload(minutiae)
        passphrase = sha256(f"{payload}:{self.secret_key}".encode("utf-8")).digest()
        return PBKDF2(passphrase, salt, dkLen=32, count=self.iterations, hmac_hash_module=SHA256)

    def encrypt_bytes(
        self,
        data: bytes,
        minutiae: list[dict] | dict | str,
        source_name: str = "payload.bin",
    ) -> dict[str, Any]:
        salt = get_random_bytes(16)
        nonce = get_random_bytes(12)
        key = self.derive_key(minutiae, salt)

        cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
        ciphertext, tag = cipher.encrypt_and_digest(data)

        package = VaultPackage(
            version=1,
            algorithm="AES-256-GCM",
            salt=base64.b64encode(salt).decode("ascii"),
            nonce=base64.b64encode(nonce).decode("ascii"),
            tag=base64.b64encode(tag).decode("ascii"),
            ciphertext=base64.b64encode(ciphertext).decode("ascii"),
            created_at=datetime.utcnow().isoformat(),
            source_name=source_name,
        )

        return asdict(package)

    def decrypt_bytes(self, package: dict[str, Any], minutiae: list[dict] | dict | str) -> bytes:
        salt = base64.b64decode(package["salt"])
        nonce = base64.b64decode(package["nonce"])
        tag = base64.b64decode(package["tag"])
        ciphertext = base64.b64decode(package["ciphertext"])
        key = self.derive_key(minutiae, salt)

        cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
        return cipher.decrypt_and_verify(ciphertext, tag)

    def encrypt_file(
        self,
        input_path: str | Path,
        output_path: str | Path,
        minutiae: list[dict] | dict | str,
    ) -> Path:
        input_path = Path(input_path)
        output_path = Path(output_path)
        payload = self.encrypt_bytes(input_path.read_bytes(), minutiae, source_name=input_path.name)
        output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return output_path

    def decrypt_file(
        self,
        package_path: str | Path,
        output_path: str | Path,
        minutiae: list[dict] | dict | str,
    ) -> Path:
        package_path = Path(package_path)
        output_path = Path(output_path)
        package = json.loads(package_path.read_text(encoding="utf-8"))
        plaintext = self.decrypt_bytes(package, minutiae)
        output_path.write_bytes(plaintext)
        return output_path