"""Detector determinista de colusión, empresas espejo y metadatos cruzados (Anti-Fraude)."""

from __future__ import annotations

import io
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import openpyxl
import pymupdf as fitz

from app.models.proposal import IngestedProposal

_GENERIC_AUTHORS = {
    "",
    "user",
    "usuario",
    "admin",
    "administrator",
    "openpyxl",
    "writer",
    "libreoffice",
    "microsoft",
    "unknown",
    "none",
}
_PDF_DATE_RE = re.compile(r"D:(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})")
_PHONE_RE = re.compile(
    r"(?:\+?58[\s-]?)?0?(?:412|414|416|424|426|212|241|251|261)[\s.-]?\d{3}[\s.-]?\d{4}"
)
_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")

_COVER_BID_RATIOS = (1.05, 1.10, 1.15, 1.20)
_COVER_BID_TOLERANCE = 0.0025


def _parse_pdf_date(raw: str | None) -> datetime | None:
    if not raw:
        return None
    m = _PDF_DATE_RE.search(str(raw))
    if not m:
        return None
    try:
        vals = [int(g) for g in m.groups()]
        return datetime(vals[0], vals[1], vals[2], vals[3], vals[4], vals[5], tzinfo=timezone.utc)
    except ValueError:
        return None


def _extract_file_metadata(raw_bytes: bytes, filename: str) -> dict[str, Any]:
    ext = Path(filename or "").suffix.lower()
    meta: dict[str, Any] = {
        "author": "",
        "creator": "",
        "producer": "",
        "created_at": None,
        "format": ext.lstrip("."),
    }
    if ext == ".pdf":
        try:
            doc = fitz.open(stream=raw_bytes, filetype="pdf")
            try:
                m = doc.metadata or {}
                meta["author"] = str(m.get("author") or "").strip()
                meta["creator"] = str(m.get("creator") or "").strip()
                meta["producer"] = str(m.get("producer") or "").strip()
                meta["created_at"] = _parse_pdf_date(m.get("creationDate") or m.get("modDate"))
            finally:
                doc.close()
        except Exception:
            pass
    elif ext == ".xlsx":
        try:
            wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True)
            try:
                props = wb.properties
                meta["author"] = str(getattr(props, "creator", "") or "").strip()
                meta["creator"] = str(getattr(props, "lastModifiedBy", "") or "").strip()
                created = getattr(props, "created", None) or getattr(props, "modified", None)
                if isinstance(created, datetime):
                    meta["created_at"] = (
                        created if created.tzinfo else created.replace(tzinfo=timezone.utc)
                    )
            finally:
                wb.close()
        except Exception:
            pass
    return meta


def _extract_contacts(prop: IngestedProposal) -> set[str]:
    blob = "\n".join(
        part
        for part in (prop.provider_contact, prop.notes, prop.visible_text)
        if part
    )
    found: set[str] = set()
    for ph in _PHONE_RE.findall(blob):
        digits = re.sub(r"\D", "", ph)[-10:]
        if len(digits) == 10:
            found.add(f"tel:{digits}")
    for em in _EMAIL_RE.findall(blob):
        found.add(f"email:{em.lower()}")
    return found


def analyze_batch_collusion(
    ingested_by_id: dict[str, IngestedProposal],
    raw_files_by_id: dict[str, tuple[str, bytes]],
    comparative_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Cruza metadatos internos, contactos/RIF y escalonamiento de precios entre oferentes."""
    proposal_ids = sorted(ingested_by_id.keys())
    if len(proposal_ids) < 2:
        return {
            "risk_level": "none",
            "summary": "Se requieren al menos 2 propuestas para cruce de metadatos y colusión.",
            "nodes": [],
            "edges": [],
            "findings": [],
        }

    meta_by_id: dict[str, dict[str, Any]] = {}
    contacts_by_id: dict[str, set[str]] = {}
    totals_by_id: dict[str, float] = {}
    name_by_id: dict[str, str] = {}

    row_map = {r["proposal_id"]: r for r in (comparative_rows or [])}

    for pid in proposal_ids:
        prop = ingested_by_id[pid]
        name_by_id[pid] = (prop.provider_name or pid).strip()
        contacts_by_id[pid] = _extract_contacts(prop)
        row = row_map.get(pid)
        if row and row.get("declared_total_usd"):
            totals_by_id[pid] = float(row["declared_total_usd"])
        elif prop.declared_total:
            totals_by_id[pid] = float(prop.declared_total)
        else:
            totals_by_id[pid] = 0.0

        fname, raw_bytes = raw_files_by_id.get(pid, (prop.filename, b""))
        meta_by_id[pid] = (
            _extract_file_metadata(raw_bytes, fname)
            if raw_bytes
            else {
                "author": "",
                "creator": "",
                "producer": "",
                "created_at": None,
                "format": prop.source_format,
            }
        )

    findings: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    linked_nodes: set[str] = set()

    def _add_link(a: str, b: str, signal: str, severity: str, detail: str) -> None:
        linked_nodes.add(a)
        linked_nodes.add(b)
        edges.append(
            {
                "source": a,
                "target": b,
                "signal": signal,
                "severity": severity,
                "label": signal,
            }
        )
        findings.append(
            {
                "signal": signal,
                "severity": severity,
                "proposals": [a, b],
                "providers": [name_by_id[a], name_by_id[b]],
                "detail": detail,
            }
        )

    for i in range(len(proposal_ids)):
        for j in range(i + 1, len(proposal_ids)):
            a, b = proposal_ids[i], proposal_ids[j]
            ma, mb = meta_by_id[a], meta_by_id[b]
            pa, pb = ingested_by_id[a], ingested_by_id[b]

            auth_a = (ma.get("author") or "").strip().lower()
            auth_b = (mb.get("author") or "").strip().lower()
            if auth_a and auth_a == auth_b and auth_a not in _GENERIC_AUTHORS:
                _add_link(
                    a,
                    b,
                    "Autor interno compartido",
                    "high",
                    f"Ambos archivos comparten el autor de metadatos '{ma['author']}'.",
                )

            ta, tb = ma.get("created_at"), mb.get("created_at")
            if ta and tb:
                diff_sec = abs((ta - tb).total_seconds())
                same_tool = bool(ma.get("producer")) and ma.get("producer") == mb.get("producer")
                if diff_sec <= 90 and same_tool:
                    _add_link(
                        a,
                        b,
                        f"Creación simultánea ({int(diff_sec)}s)",
                        "medium",
                        (
                            f"Documentos generados con {int(diff_sec)}s de diferencia usando "
                            f"el mismo motor ({ma['producer']})."
                        ),
                    )

            shared_contacts = contacts_by_id[a] & contacts_by_id[b]
            if shared_contacts:
                sample = sorted(shared_contacts)[0]
                _add_link(
                    a,
                    b,
                    "Contacto compartido",
                    "high",
                    f"Dos supuestos competidores comparten dato de contacto ({sample}).",
                )

            rif_a = re.sub(r"[^A-Z0-9]", "", (pa.provider_rif or "").upper())
            rif_b = re.sub(r"[^A-Z0-9]", "", (pb.provider_rif or "").upper())
            if rif_a and rif_a == rif_b:
                _add_link(
                    a,
                    b,
                    "RIF duplicado",
                    "high",
                    f"Ambas cotizaciones declaran el mismo RIF ({pa.provider_rif}).",
                )

            tot_a, tot_b = totals_by_id[a], totals_by_id[b]
            if tot_a > 0 and tot_b > 0:
                hi, lo = (tot_a, tot_b) if tot_a >= tot_b else (tot_b, tot_a)
                ratio = hi / lo
                for target_ratio in _COVER_BID_RATIOS:
                    if abs(ratio - target_ratio) <= _COVER_BID_TOLERANCE:
                        pct = int(round((target_ratio - 1.0) * 100))
                        _add_link(
                            a,
                            b,
                            f"Escalonamiento +{pct}%",
                            "medium",
                            (
                                f"Diferencia porcentual casi exacta (+{pct}%: "
                                f"${lo:,.2f} vs ${hi:,.2f}), patrón compatible con oferta espejo."
                            ),
                        )
                        break

    nodes = [
        {
            "id": pid,
            "label": name_by_id[pid],
            "format": meta_by_id[pid].get("format", ""),
            "flagged": pid in linked_nodes,
            "author": meta_by_id[pid].get("author") or "No declarado",
            "producer": meta_by_id[pid].get("producer") or meta_by_id[pid].get("creator") or "N/D",
            "status": (row_map.get(pid) or {}).get("status", "valid"),
        }
        for pid in proposal_ids
    ]

    severities = {f["severity"] for f in findings}
    if "high" in severities:
        risk_level = "high"
    elif "medium" in severities:
        risk_level = "medium"
    elif findings:
        risk_level = "low"
    else:
        risk_level = "none"

    summary = (
        f"Se detectaron {len(findings)} vínculo(s) cruzado(s) entre {len(linked_nodes)} oferente(s)."
        if findings
        else "Sin indicios de colusión: los metadatos, contactos y estructura de precios de los oferentes son independientes."
    )

    return {
        "risk_level": risk_level,
        "summary": summary,
        "nodes": nodes,
        "edges": edges,
        "findings": findings,
    }
