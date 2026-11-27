"""Firma digital Ed25519, sello criptográfico SHA-256 y verificación de actas PDF."""

from __future__ import annotations

import base64
import hashlib
import json
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pymupdf as fitz
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.security.vault import VaultService

CARACAS_TZ = ZoneInfo("America/Caracas")
SEAL_MARKER_PREFIX = "SIAE-SEAL-V1:"
_SEAL_RE = re.compile(r"SIAE-SEAL-V1:([A-Z0-9-]+):([a-f0-9]{64}):([A-Za-z0-9_-]+)")


def _now_iso() -> str:
    return datetime.now(CARACAS_TZ).replace(microsecond=0).isoformat()


def derive_ed25519_keypair(vault: VaultService) -> tuple[Ed25519PrivateKey, str]:
    """Deriva de forma determinista una llave Ed25519 a partir de la clave maestra de bóveda."""
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"siae-ed25519-document-signer-v1",
        info=b"propuesta_servicios_ed25519",
    )
    seed = hkdf.derive(vault._key)  # noqa: SLF001 - módulo de seguridad interno
    priv = Ed25519PrivateKey.from_private_bytes(seed)
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    pub_fp = hashlib.sha256(pub_raw).hexdigest()[:16].upper()
    return priv, pub_fp


def canonical_dossier_hash(report: dict[str, Any]) -> str:
    """Calcula SHA-256 determinista del dictamen oficial + ranking (equivalente salida.json)."""
    proj = report.get("project") or {}
    rec = report.get("recommended") or {}
    table = report.get("comparative_table") or []
    canonical_obj = {
        "evaluation_id": report.get("evaluation_id"),
        "project_id": proj.get("project_id"),
        "project_name": proj.get("name"),
        "bcv_rate_usd_ves": report.get("bcv_rate_usd_ves"),
        "recommended_proposal_id": rec.get("proposal_id"),
        "recommended_tco_usd": rec.get("tco_usd"),
        "ranking": [r.get("proposal_id") for r in table],
        "totals": [
            {
                "id": r.get("proposal_id"),
                "status": r.get("status"),
                "tco_usd": r.get("tco_usd"),
            }
            for r in table
        ],
    }
    raw = json.dumps(canonical_obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_document_seal(
    vault: VaultService,
    report: dict[str, Any],
    doc_type: str = "informe_pdf",
    verify_base_url: str = "",
) -> dict[str, Any]:
    """Construye el sello Ed25519 + SHA-256 que se estampa en el PDF y su QR."""
    priv, pub_fp = derive_ed25519_keypair(vault)
    dossier_sha256 = canonical_dossier_hash(report)
    issued_at = _now_iso()
    eval_id = str(report.get("evaluation_id") or "eval")
    prefix = "OFIC" if doc_type == "oficio_pdf" else "ACTA"
    seal_hash = hashlib.sha256(
        f"{eval_id}:{doc_type}:{dossier_sha256}:{issued_at}".encode("utf-8")
    ).hexdigest()
    seal_id = f"{prefix}-{seal_hash[:10].upper()}"

    sign_msg = f"{seal_id}|{eval_id}|{doc_type}|{dossier_sha256}|{issued_at}".encode("utf-8")
    sig_bytes = priv.sign(sign_msg)
    sig_b64 = base64.urlsafe_b64encode(sig_bytes).decode("ascii").rstrip("=")

    base = verify_base_url.rstrip("/")
    qr_url = f"{base}/verificar?seal={seal_id}" if base else f"/verificar?seal={seal_id}"
    marker = f"{SEAL_MARKER_PREFIX}{seal_id}:{dossier_sha256}:{sig_b64}"

    return {
        "seal_id": seal_id,
        "evaluation_id": eval_id,
        "doc_type": doc_type,
        "dossier_sha256": dossier_sha256,
        "signature_b64": sig_b64,
        "public_key_fingerprint": pub_fp,
        "issued_at": issued_at,
        "qr_url": qr_url,
        "pdf_marker": marker,
    }


def extract_seal_marker_from_pdf(pdf_bytes: bytes) -> dict[str, str] | None:
    """Extrae el marcador de sello SIAE-SEAL-V1 desde metadatos o texto del PDF."""
    candidates: list[str] = []
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        try:
            meta = doc.metadata or {}
            for k in ("keywords", "subject", "title"):
                if meta.get(k):
                    candidates.append(str(meta[k]))
            if len(doc) > 0:
                candidates.append(doc[-1].get_text("text") or "")
        finally:
            doc.close()
    except Exception:
        pass

    candidates.append(pdf_bytes.decode("latin-1", errors="ignore"))

    for text in candidates:
        m = _SEAL_RE.search(text)
        if m:
            return {
                "seal_id": m.group(1),
                "dossier_sha256": m.group(2),
                "signature_b64": m.group(3),
            }
    return None


def verify_ed25519_signature(
    vault: VaultService,
    *,
    seal_id: str,
    evaluation_id: str,
    doc_type: str,
    dossier_sha256: str,
    issued_at: str,
    signature_b64: str,
) -> bool:
    """Verifica criptográficamente una firma Ed25519 emitida por la bóveda."""
    priv, _ = derive_ed25519_keypair(vault)
    pub = priv.public_key()
    try:
        padded = signature_b64 + "=" * (-len(signature_b64) % 4)
        sig_bytes = base64.urlsafe_b64decode(padded.encode("ascii"))
        msg = f"{seal_id}|{evaluation_id}|{doc_type}|{dossier_sha256}|{issued_at}".encode("utf-8")
        pub.verify(sig_bytes, msg)
        return True
    except (InvalidSignature, ValueError, Exception):
        return False


def verify_uploaded_pdf_against_registry(
    vault: VaultService,
    db: Any,
    pdf_bytes: bytes,
) -> dict[str, Any]:
    """Verifica si un PDF subido coincide byte-a-byte (SHA-256) y por firma Ed25519 con un acta emitida."""
    received_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    exact_record = db.get_issued_document_by_pdf_sha256(received_sha256)
    extracted = extract_seal_marker_from_pdf(pdf_bytes)

    if exact_record is not None:
        ed_ok = verify_ed25519_signature(
            vault,
            seal_id=exact_record["seal_id"],
            evaluation_id=exact_record["evaluation_id"],
            doc_type=exact_record["doc_type"],
            dossier_sha256=exact_record["dossier_sha256"],
            issued_at=exact_record["issued_at"],
            signature_b64=exact_record["signature_b64"],
        )
        return {
            "authentic": ed_ok,
            "status": "authentic" if ed_ok else "tampered",
            "message": (
                "ACTA AUTÉNTICA E INMUTABLE: El hash SHA-256 del PDF y la firma digital Ed25519 coinciden exactamente con el registro sellado."
                if ed_ok
                else "DOCUMENTO ADULTERADO: La firma Ed25519 no pudo verificarse."
            ),
            "seal_id": exact_record["seal_id"],
            "doc_type": exact_record["doc_type"],
            "evaluation_id": exact_record["evaluation_id"],
            "expected_sha256": exact_record["pdf_sha256"],
            "received_sha256": received_sha256,
            "dossier_sha256": exact_record["dossier_sha256"],
            "public_key_fingerprint": exact_record.get("public_key_fingerprint", ""),
            "ed25519_valid": ed_ok,
            "issued_at": exact_record["issued_at"],
            "issued_by": exact_record["issued_by"],
            "summary": exact_record.get("summary") or {},
        }

    if extracted:
        by_seal = db.get_issued_document_by_seal(extracted["seal_id"])
        if by_seal is not None:
            return {
                "authentic": False,
                "status": "tampered",
                "message": (
                    f"DOCUMENTO ADULTERADO: El PDF referencia el sello {by_seal['seal_id']}, "
                    "pero su contenido fue modificado respecto al hash SHA-256 original emitido por SIAE."
                ),
                "seal_id": by_seal["seal_id"],
                "doc_type": by_seal["doc_type"],
                "evaluation_id": by_seal["evaluation_id"],
                "expected_sha256": by_seal["pdf_sha256"],
                "received_sha256": received_sha256,
                "dossier_sha256": by_seal["dossier_sha256"],
                "public_key_fingerprint": by_seal.get("public_key_fingerprint", ""),
                "ed25519_valid": False,
                "issued_at": by_seal["issued_at"],
                "issued_by": by_seal["issued_by"],
                "summary": by_seal.get("summary") or {},
            }

    return {
        "authentic": False,
        "status": "tampered" if extracted else "unknown",
        "message": (
            "DOCUMENTO ADULTERADO O NO RECONOCIDO: El archivo no coincide con ningún acta oficial sellada por esta instancia SIAE."
        ),
        "seal_id": extracted["seal_id"] if extracted else "",
        "doc_type": "",
        "evaluation_id": "",
        "expected_sha256": "",
        "received_sha256": received_sha256,
        "dossier_sha256": extracted["dossier_sha256"] if extracted else "",
        "public_key_fingerprint": "",
        "ed25519_valid": False,
        "issued_at": "",
        "issued_by": "",
        "summary": {},
    }
