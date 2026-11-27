"""Bóveda de cifrado autenticado AES-256-GCM en reposo."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import Settings, get_settings

MAGIC_HEADER = b"VLT1"
NONCE_SIZE = 12
KEY_SIZE = 32
_PLACEHOLDER_PREFIXES = ("reemplazar", "changeme", "placeholder", "example")
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class VaultError(Exception):
    """Error base de la bóveda criptográfica."""


class VaultKeyError(VaultError):
    """Clave maestra faltante, inválida o insegura."""


class VaultDecryptionError(VaultError):
    """Fallo de integridad, autenticación o formato al descifrar."""


@dataclass(frozen=True)
class StoredVaultBlob:
    """Metadatos de un artefacto cifrado almacenado en la bóveda."""

    blob_id: str
    category: str
    relative_path: str
    original_filename: str
    sha256_plaintext: str
    size_bytes: int


def sanitize_filename(filename: str) -> str:
    """Normaliza un nombre de archivo evitando path traversal y caracteres inseguros."""
    base = Path(filename or "archivo.bin").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned or "archivo.bin"


def _sanitize_category(category: str) -> str:
    cleaned = _SAFE_NAME_RE.sub("_", (category or "general").strip()).strip("._")
    if not cleaned or cleaned in {".", ".."}:
        raise VaultError("Categoría de almacenamiento inválida.")
    return cleaned


def _decode_master_key(master_key: str | bytes) -> bytes:
    """Valida y convierte la clave maestra a exactamente 32 bytes (256 bits)."""
    if isinstance(master_key, bytes):
        if len(master_key) != KEY_SIZE:
            raise VaultKeyError(
                f"La clave maestra en bytes debe medir {KEY_SIZE} bytes."
            )
        return master_key

    if not isinstance(master_key, str):
        raise VaultKeyError("La clave maestra debe ser str o bytes.")

    raw = master_key.strip()
    if not raw or any(raw.lower().startswith(p) for p in _PLACEHOLDER_PREFIXES):
        raise VaultKeyError(
            "VAULT_MASTER_KEY no configurada o contiene valor de ejemplo."
        )

    if len(raw) == KEY_SIZE * 2:
        try:
            decoded = bytes.fromhex(raw)
            if len(decoded) == KEY_SIZE:
                return decoded
        except ValueError:
            pass

    for b64_decoder in (base64.urlsafe_b64decode, base64.b64decode):
        try:
            padded = raw + "=" * (-len(raw) % 4)
            decoded = b64_decoder(padded)
            if len(decoded) == KEY_SIZE:
                return decoded
        except (binascii.Error, ValueError):
            continue

    raise VaultKeyError(
        "VAULT_MASTER_KEY inválida: proporcione 64 caracteres hex o base64 de 32 bytes."
    )


class VaultService:
    """Servicio de cifrado en reposo AES-256-GCM para documentos, OCR, BD y auditoría."""

    def __init__(
        self,
        master_key: str | bytes,
        storage_dir: str | Path = "./storage/vault",
    ) -> None:
        self._key = _decode_master_key(master_key)
        self._aesgcm = AESGCM(self._key)
        self.storage_dir = Path(storage_dir).resolve()
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.storage_dir, 0o700)
        except OSError:
            pass

    @staticmethod
    def generate_master_key_hex() -> str:
        """Genera una clave aleatoria criptográficamente segura de 256 bits en hex."""
        return os.urandom(KEY_SIZE).hex()

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> VaultService:
        """Instancia la bóveda a partir de Settings."""
        cfg = settings or get_settings()
        return cls(master_key=cfg.vault_master_key, storage_dir=cfg.vault_storage_dir)

    def encrypt_bytes(self, plaintext: bytes, aad: bytes | None = None) -> bytes:
        """Cifra bytes con AES-256-GCM y nonce aleatorio de 96 bits."""
        if not isinstance(plaintext, (bytes, bytearray)):
            raise TypeError("plaintext debe ser bytes.")
        nonce = os.urandom(NONCE_SIZE)
        ciphertext = self._aesgcm.encrypt(nonce, bytes(plaintext), aad)
        return MAGIC_HEADER + nonce + ciphertext

    def decrypt_bytes(self, payload: bytes, aad: bytes | None = None) -> bytes:
        """Descifra bytes autenticados verificando cabecera, nonce y tag GCM."""
        min_len = len(MAGIC_HEADER) + NONCE_SIZE + 16
        if not isinstance(payload, (bytes, bytearray)) or len(payload) < min_len:
            raise VaultDecryptionError("Payload cifrado corrupto o incompleto.")
        if payload[: len(MAGIC_HEADER)] != MAGIC_HEADER:
            raise VaultDecryptionError("Cabecera de bóveda inválida.")
        nonce_start = len(MAGIC_HEADER)
        nonce = bytes(payload[nonce_start : nonce_start + NONCE_SIZE])
        ciphertext = bytes(payload[nonce_start + NONCE_SIZE :])
        try:
            return self._aesgcm.decrypt(nonce, ciphertext, aad)
        except InvalidTag as exc:
            raise VaultDecryptionError(
                "Fallo de autenticación GCM al descifrar contenido."
            ) from exc

    def encrypt_text(self, plaintext: str, aad: str | None = None) -> str:
        """Cifra una cadena UTF-8 retornando un token base64."""
        aad_bytes = aad.encode("utf-8") if aad is not None else None
        encrypted = self.encrypt_bytes(plaintext.encode("utf-8"), aad=aad_bytes)
        return base64.urlsafe_b64encode(encrypted).decode("ascii")

    def decrypt_text(self, token: str, aad: str | None = None) -> str:
        """Descifra un token base64 a texto UTF-8."""
        try:
            raw = base64.urlsafe_b64decode(token.encode("ascii"))
        except (binascii.Error, ValueError, UnicodeEncodeError) as exc:
            raise VaultDecryptionError("Token base64 inválido.") from exc
        aad_bytes = aad.encode("utf-8") if aad is not None else None
        plaintext = self.decrypt_bytes(raw, aad=aad_bytes)
        try:
            return plaintext.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise VaultDecryptionError("Contenido descifrado no es UTF-8 válido.") from exc

    def encrypt_json(self, payload: Any, aad: str | None = None) -> str:
        """Serializa un objeto JSON de forma determinista y lo cifra."""
        serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        return self.encrypt_text(serialized, aad=aad)

    def blind_index(self, namespace: str, value: str) -> str:
        """Calcula un índice ciego determinista HMAC-SHA256 con la clave maestra."""
        msg = f"{namespace}:{value}".encode("utf-8")
        return hmac.new(self._key, msg, hashlib.sha256).hexdigest()

    def decrypt_json(self, token: str, aad: str | None = None) -> Any:
        """Descifra y deserializa un objeto JSON."""
        text = self.decrypt_text(token, aad=aad)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise VaultDecryptionError("Contenido descifrado no es JSON válido.") from exc

    def _resolve_blob_path(self, relative_path: str) -> Path:
        candidate = (self.storage_dir / relative_path).resolve()
        try:
            candidate.relative_to(self.storage_dir)
        except ValueError as exc:
            raise VaultError("Intento de acceso fuera de storage_dir bloqueado.") from exc
        return candidate

    def store_encrypted_file(
        self,
        data: bytes,
        category: str,
        original_filename: str,
        aad: str | None = None,
    ) -> StoredVaultBlob:
        """Guarda un archivo únicamente en formato cifrado (.enc) dentro de la bóveda."""
        safe_category = _sanitize_category(category)
        safe_filename = sanitize_filename(original_filename)
        blob_id = uuid.uuid4().hex
        rel_path = f"{safe_category}/{blob_id}.enc"
        dest_path = self._resolve_blob_path(rel_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(dest_path.parent, 0o700)
        except OSError:
            pass

        effective_aad = (aad or f"{safe_category}:{blob_id}").encode("utf-8")
        encrypted_blob = self.encrypt_bytes(data, aad=effective_aad)
        dest_path.write_bytes(encrypted_blob)
        try:
            os.chmod(dest_path, 0o600)
        except OSError:
            pass

        return StoredVaultBlob(
            blob_id=blob_id,
            category=safe_category,
            relative_path=rel_path,
            original_filename=safe_filename,
            sha256_plaintext=hashlib.sha256(data).hexdigest(),
            size_bytes=len(data),
        )

    def store_named_encrypted_file(
        self,
        data: bytes,
        category: str,
        name_id: str,
        original_filename: str,
        aad: str | None = None,
    ) -> StoredVaultBlob:
        """Guarda un archivo cifrado (.enc) con identificador determinista y escritura atómica."""
        safe_category = _sanitize_category(category)
        safe_name_id = _SAFE_NAME_RE.sub("_", (name_id or "").strip()).strip("._")
        if not safe_name_id or safe_name_id in {".", ".."}:
            raise VaultError("Identificador de blob determinista inválido.")
        safe_filename = sanitize_filename(original_filename)
        rel_path = f"{safe_category}/{safe_name_id}.enc"
        dest_path = self._resolve_blob_path(rel_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(dest_path.parent, 0o700)
        except OSError:
            pass

        effective_aad = (aad or f"{safe_category}:{safe_name_id}").encode("utf-8")
        encrypted_blob = self.encrypt_bytes(data, aad=effective_aad)
        tmp_path = dest_path.with_suffix(".enc.tmp")
        tmp_path.write_bytes(encrypted_blob)
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        tmp_path.replace(dest_path)

        return StoredVaultBlob(
            blob_id=safe_name_id,
            category=safe_category,
            relative_path=rel_path,
            original_filename=safe_filename,
            sha256_plaintext=hashlib.sha256(data).hexdigest(),
            size_bytes=len(data),
        )

    def load_encrypted_file(
        self, relative_path: str, aad: str | None = None
    ) -> bytes:
        """Lee y descifra un artefacto almacenado en la bóveda."""
        blob_path = self._resolve_blob_path(relative_path)
        if not blob_path.is_file():
            raise VaultError(f"Artefacto cifrado no encontrado: {relative_path}")

        parts = Path(relative_path).parts
        if aad is None and len(parts) == 2:
            category = parts[0]
            blob_id = Path(parts[1]).stem
            effective_aad = f"{category}:{blob_id}".encode("utf-8")
        elif aad is not None:
            effective_aad = aad.encode("utf-8")
        else:
            effective_aad = None

        return self.decrypt_bytes(blob_path.read_bytes(), aad=effective_aad)

    def delete_encrypted_file(self, relative_path: str) -> None:
        """Elimina de forma segura un blob cifrado de la bóveda."""
        blob_path = self._resolve_blob_path(relative_path)
        if blob_path.is_file():
            blob_path.unlink()
