"""Pruebas unitarias de la bóveda AES-256-GCM."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.security.vault import VaultDecryptionError, VaultError, VaultKeyError, VaultService


def test_encrypt_decrypt_bytes_text_and_json(tmp_path: Path) -> None:
    key_hex = VaultService.generate_master_key_hex()
    vault = VaultService(master_key=key_hex, storage_dir=tmp_path / "vault")

    raw = b"Contenido confidencial de prueba 123"
    enc1 = vault.encrypt_bytes(raw, aad=b"doc:1")
    enc2 = vault.encrypt_bytes(raw, aad=b"doc:1")
    assert enc1 != enc2  # Nonce aleatorio en cada cifrado
    assert vault.decrypt_bytes(enc1, aad=b"doc:1") == raw

    token = vault.encrypt_text("Propuesta confidencial Bs. 1.000", aad="row:1")
    assert "Propuesta" not in token
    assert vault.decrypt_text(token, aad="row:1") == "Propuesta confidencial Bs. 1.000"

    json_token = vault.encrypt_json({"rif": "J-12345678-9", "total": 1500}, aad="j:1")
    assert vault.decrypt_json(json_token, aad="j:1") == {
        "rif": "J-12345678-9",
        "total": 1500,
    }


def test_tampering_or_wrong_aad_raises_decryption_error(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    enc = bytearray(vault.encrypt_bytes(b"dato-integro", aad=b"ok"))

    with pytest.raises(VaultDecryptionError):
        vault.decrypt_bytes(bytes(enc), aad=b"wrong")

    enc[-1] ^= 0xFF
    with pytest.raises(VaultDecryptionError):
        vault.decrypt_bytes(bytes(enc), aad=b"ok")


def test_invalid_or_placeholder_master_key_rejected(tmp_path: Path) -> None:
    for bad_key in ("", "reemplazar-clave-hex-64-caracteres-32-bytes", "1234", b"short"):
        with pytest.raises(VaultKeyError):
            VaultService(master_key=bad_key, storage_dir=tmp_path / "vault")


def test_store_encrypted_file_has_no_plaintext_on_disk(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    secret_payload = b"COTIZACION_SECRETA_EMPRESA_ALFA_J501122334_TOTAL_99999"
    blob = vault.store_encrypted_file(
        secret_payload, category="proposals", original_filename="../../etc/passwd.pdf"
    )
    assert blob.original_filename == "passwd.pdf"
    assert blob.relative_path.startswith("proposals/")
    assert blob.relative_path.endswith(".enc")

    on_disk = (vault.storage_dir / blob.relative_path).read_bytes()
    assert b"COTIZACION_SECRETA" not in on_disk
    assert vault.load_encrypted_file(blob.relative_path) == secret_payload

    with pytest.raises(VaultError):
        vault.load_encrypted_file("../escape.enc")
