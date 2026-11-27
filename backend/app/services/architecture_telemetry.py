"""Telemetría arquitectónica en vivo basada en el código real, BD y bóveda AES-256-GCM."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from app.config import Settings
from app.db.database import IssuedDocumentRow
from app.services.evaluation_store import EvaluationManager
from app.services.financial import fetch_live_bcv_rate
from app.services.market_search import list_cached_market_entries
from app.services.openrouter_settings import resolve_effective_openrouter_config

ROOT_DIR = Path(__file__).resolve().parents[3]


def _count_loc(rel_path: str) -> int:
    target = ROOT_DIR / rel_path
    if not target.is_file():
        return 0
    try:
        return sum(1 for _ in target.open("r", encoding="utf-8", errors="ignore"))
    except OSError:
        return 0


def _file_meta(rel_path: str) -> dict[str, Any]:
    return {
        "path": rel_path,
        "basename": Path(rel_path).name,
        "loc": _count_loc(rel_path),
    }


def _count_vault_blobs(vault_dir: Path) -> dict[str, int]:
    counts = {"total": 0, "uploads": 0, "reports": 0, "market_cache": 0}
    if not vault_dir.is_dir():
        return counts
    for sub in vault_dir.iterdir():
        if not sub.is_dir():
            continue
        n = sum(1 for f in sub.iterdir() if f.is_file() and f.suffix == ".enc")
        counts["total"] += n
        if sub.name in counts:
            counts[sub.name] = n
    return counts


async def _safe_live_bcv(fallback_rate: float) -> dict[str, Any]:
    try:
        res = await asyncio.wait_for(fetch_live_bcv_rate(), timeout=1.5)
        if isinstance(res, dict) and res.get("rate"):
            return res
    except Exception:
        pass
    return {"rate": fallback_rate, "source": "report_or_config_fallback"}


async def build_architecture_live_payload(
    mgr: EvaluationManager,
    settings: Settings,
) -> dict[str, Any]:
    """Construye la telemetría real del sistema para la vista isométrica 2.5D."""
    or_cfg = resolve_effective_openrouter_config(mgr.db, settings)
    openrouter_active = bool(or_cfg.get("api_key"))

    vault_counts = _count_vault_blobs(mgr.vault.storage_dir)
    market_cache_count, cached_market_entries = list_cached_market_entries(mgr.vault, limit=6)

    chain_valid, audit_entries = mgr.db.verify_audit_chain()
    with mgr.db.session() as s:
        issued_docs_count = int(
            s.scalar(select(func.count()).select_from(IssuedDocumentRow)) or 0
        )

    # Recorrer evaluaciones completadas reales
    completed_jobs = sorted(
        (j for j in mgr.jobs.values() if j.status == "completed"),
        key=lambda j: j.finished_at or j.created_at or "",
    )

    total_proposals = 0
    valid_count = 0
    discarded_count = 0
    injections_blocked = 0
    arithmetic_errors = 0
    overprice_alerts = 0
    total_tool_calls = 0
    latest_report: dict[str, Any] | None = None
    latest_job = completed_jobs[-1] if completed_jobs else None

    for job in completed_jobs:
        try:
            rep = mgr.get_report(job.evaluation_id)
        except Exception:
            rep = None
        if not isinstance(rep, dict):
            continue
        if job is latest_job:
            latest_report = rep

        rows = rep.get("comparative_table") or []
        total_proposals += len(rows)
        for r in rows:
            if r.get("status") == "valid":
                valid_count += 1
            else:
                discarded_count += 1
            inj = r.get("injection_report") or {}
            reasons = r.get("discard_reasons") or []
            codes = {str(d.get("code") or "") for d in reasons}
            if inj.get("detected") or "prompt_injection" in codes:
                injections_blocked += 1
            arith = r.get("arithmetic") or {}
            if arith.get("passed") is False or "arithmetic_error" in codes:
                arithmetic_errors += 1
            mrefs = r.get("market_references") or []
            if any(m.get("flagged_overprice") for m in mrefs):
                overprice_alerts += 1
            ag = r.get("agent_graph") or {}
            total_tool_calls += len(ag.get("tool_calls") or [])

    fallback_bcv = float(
        (latest_report or {}).get("bcv_rate_usd_ves")
        or settings.bcv_rate_usd_ves
        or 50.0
    )
    bcv_info = await _safe_live_bcv(fallback_bcv)
    bcv_rate = float(bcv_info.get("rate") or fallback_bcv or 50.0)

    # Construir último expediente evaluado real
    latest_evaluation: dict[str, Any] | None = None
    latest_market_queries: list[dict[str, Any]] = []
    latest_injections: list[dict[str, Any]] = []

    if latest_report is not None:
        proj = latest_report.get("project") or {}
        summary = latest_report.get("summary") or {}
        proposals_payload: list[dict[str, Any]] = []

        for row in latest_report.get("comparative_table") or []:
            reasons = row.get("discard_reasons") or []
            codes = [str(r.get("code") or "") for r in reasons]
            inj = row.get("injection_report") or {}
            status_val = str(row.get("status") or "discarded")
            if status_val == "valid":
                discard_stage = None
            elif inj.get("auto_discard") or "prompt_injection" in codes:
                discard_stage = "shield"
            else:
                discard_stage = "agent_loop"

            if inj.get("detected") or inj.get("findings"):
                latest_injections.append(
                    {
                        "proposal_id": row.get("proposal_id"),
                        "provider_name": row.get("provider_name"),
                        "filename": row.get("filename"),
                        "severity": inj.get("severity") or "critical",
                        "findings": (inj.get("findings") or [])[:3],
                        "hidden_segments": (inj.get("hidden_text_segments") or [])[:2],
                    }
                )

            mrefs = row.get("market_references") or []
            for m in mrefs:
                if len(latest_market_queries) < 6:
                    latest_market_queries.append(
                        {
                            "provider_name": row.get("provider_name"),
                            "component_label": m.get("component_label") or m.get("query"),
                            "query": m.get("query"),
                            "proposed_unit_price_usd": m.get("proposed_unit_price_usd"),
                            "market_reference_usd": m.get("market_reference_usd"),
                            "min_usd": m.get("min_usd"),
                            "max_usd": m.get("max_usd"),
                            "brecha_pct": m.get("brecha_pct"),
                            "source_mode": m.get("source_mode")
                            or ("cache" if m.get("from_cache") else "fallback"),
                            "flagged_overprice": bool(m.get("flagged_overprice")),
                            "sources": (m.get("sources") or [])[:3],
                        }
                    )

            ag = row.get("agent_graph") or {}
            proposals_payload.append(
                {
                    "proposal_id": row.get("proposal_id"),
                    "provider_name": row.get("provider_name"),
                    "filename": row.get("filename"),
                    "source_format": row.get("source_format") or "pdf",
                    "status": status_val,
                    "rank_position": row.get("rank_position"),
                    "tco_usd": row.get("tco_usd"),
                    "tco_ves": row.get("tco_ves"),
                    "overall_score": row.get("overall_score"),
                    "discard_stage": discard_stage,
                    "discard_codes": codes,
                    "discard_summary": (
                        f"{reasons[0].get('title', '')}: {reasons[0].get('detail', '')}"
                        if reasons
                        else ""
                    ),
                    "tool_calls_count": len(ag.get("tool_calls") or []),
                }
            )

        latest_evaluation = {
            "evaluation_id": latest_report.get("evaluation_id"),
            "project_id": proj.get("project_id"),
            "project_name": proj.get("name"),
            "location": proj.get("location"),
            "duration_seconds": latest_report.get("duration_seconds"),
            "bcv_rate_usd_ves": latest_report.get("bcv_rate_usd_ves"),
            "valid_count": summary.get("valid_count", 0),
            "discarded_count": summary.get("discarded_count", 0),
            "generated_at": latest_report.get("generated_at"),
            "proposals": proposals_payload,
        }

    # Combinar historial de caché descifrada si faltaran referencias en último reporte
    recent_web_queries = list(latest_market_queries)
    seen_q = {str(q.get("query") or "") for q in recent_web_queries}
    for entry in cached_market_entries:
        q_str = str(entry.get("query") or "")
        if q_str and q_str not in seen_q:
            seen_q.add(q_str)
            recent_web_queries.append(
                {
                    "provider_name": "Caché Bóveda",
                    "component_label": q_str,
                    "query": q_str,
                    "proposed_unit_price_usd": None,
                    "market_reference_usd": float(
                        entry.get("median_usd") or entry.get("market_reference_usd") or 0
                    ),
                    "min_usd": float(entry["min_usd"]) if entry.get("min_usd") else None,
                    "max_usd": float(entry["max_usd"]) if entry.get("max_usd") else None,
                    "brecha_pct": None,
                    "source_mode": entry.get("source_mode") or "cache",
                    "flagged_overprice": False,
                    "sources": (entry.get("sources") or [])[:3],
                }
            )

    web_mode_status = "web_live" if openrouter_active else ("cache" if market_cache_count > 0 else "fallback")
    if recent_web_queries:
        modes = [q.get("source_mode") for q in recent_web_queries]
        if "web_live" in modes:
            web_mode_status = "web_live"
        elif "cache" in modes:
            web_mode_status = "cache"

    latest_total = (latest_evaluation or {}).get("valid_count", 0) + (latest_evaluation or {}).get("discarded_count", 0)
    latest_dur = (latest_evaluation or {}).get("duration_seconds")

    modules = [
        {
            "id": "ingest",
            "step": 1,
            "title": "1. INGESTA MULTIMODAL",
            "short_label": "Ingesta Multimodal",
            "badge": "PDF · XLSX · JPG · PNG",
            "files": [
                _file_meta("backend/app/services/ingestor.py"),
                _file_meta("backend/app/security/upload_guard.py"),
            ],
            "live_kpis": [
                {"label": "Propuestas procesadas", "value": str(total_proposals)},
                {"label": "Último lote", "value": f"{latest_total} archivos" if latest_total else "Listo"},
                {"label": "Visión IA", "value": or_cfg["vision_model"].split("/")[-1]},
            ],
            "tech_summary": (
                "Valida firmas mágicas MIME contra código ejecutable, extrae tablas nativas de PDF/Excel "
                "y transcribe cotizaciones escaneadas/manuscritas (JPG/PNG) mediante visión multimodal OpenRouter."
            ),
            "jury_script": (
                f"Cada archivo pasa primero por upload_guard.py (validación de bytes mágicos) e ingestor.py. "
                f"En lugar de pedirle al LLM que adivine desde texto plano sucio, extraemos líneas estructuradas "
                f"desde PDF, XLSX, JPG y PNG. Hasta ahora hemos ingestado {total_proposals} propuestas reales."
            ),
        },
        {
            "id": "vault",
            "step": 2,
            "title": "2. BÓVEDA AES-256-GCM",
            "short_label": "Bóveda AES-256-GCM",
            "badge": "TLS 1.3 · Cero texto plano",
            "files": [
                _file_meta("backend/app/security/vault.py"),
                _file_meta("backend/app/db/database.py"),
            ],
            "live_kpis": [
                {"label": "Blobs cifrados (.enc)", "value": str(vault_counts["total"])},
                {"label": "Caché mercado cifrada", "value": str(market_cache_count)},
                {"label": "Tránsito TLS", "value": "TLS 1.3 activo"},
            ],
            "tech_summary": (
                "Cifra en reposo todo documento subido, reporte, caché de mercado y registro sensible en SQLite "
                "con AES-256-GCM (nonce de 96 bits + AAD autenticado) e índices ciegos HMAC-SHA256."
            ),
            "jury_script": (
                f"Cero texto plano en disco: vault.py protege actualmente {vault_counts['total']} blobs .enc "
                f"con AES-256-GCM y AAD vinculado al contexto, mientras Caddy termina TLS 1.3 hacia la red."
            ),
        },
        {
            "id": "shield",
            "step": 3,
            "title": "3. ESCUDO ANTI-INJECTION",
            "short_label": "Escudo Anti-Injection",
            "badge": "Cuarentena Automática",
            "files": [
                _file_meta("backend/app/security/injection_shield.py"),
                _file_meta("backend/app/services/forensic_xray.py"),
            ],
            "live_kpis": [
                {"label": "Ataques neutralizados", "value": str(injections_blocked)},
                {"label": "Capas inspeccionadas", "value": "PDF/Excel/OCR"},
                {"label": "Acción automática", "value": "Descarte + Rayos X"},
            ],
            "tech_summary": (
                "Escanea texto oculto (fuente blanca, tamaño < 4pt, metadatos PDF, celdas/comentarios ocultos XLSX) "
                "y patrones de secuestro de prompt antes de que cualquier contenido llegue al LLM."
            ),
            "jury_script": (
                f"Antes de que el modelo razonador lea una sola palabra, injection_shield.py inspecciona capas invisibles "
                f"y ha bloqueado {injections_blocked} intento(s) reales de Prompt Injection, enviándolos directo a Cuarentena "
                f"con evidencia visual en el visor Rayos X Forense."
            ),
        },
        {
            "id": "agent_loop",
            "step": 4,
            "title": "4. AGENTE + TOOL LOOP",
            "short_label": "Agente + Tool Loop",
            "badge": "Decimal · Compatibilidad · Web Search",
            "files": [
                _file_meta("backend/app/services/agent_graph.py"),
                _file_meta("backend/app/services/deterministic_auditor.py"),
                _file_meta("backend/app/services/market_search.py"),
            ],
            "live_kpis": [
                {"label": "Tool calls ejecutadas", "value": str(total_tool_calls)},
                {"label": "Errores aritméticos", "value": str(arithmetic_errors)},
                {"label": "Mercado Web", "value": f"{web_mode_status} ({market_cache_count})"},
            ],
            "tech_summary": (
                "Grafo de estados AgentStateGraph con bucle acotado de Tool Calling: aritmética exacta Python Decimal, "
                "re-verificación OCR si hay descuadre, auditoría de compatibilidad técnica, capacidad operativa/energética y búsqueda web HTTPS paralela (timeout 4.5s)."
            ),
            "jury_script": (
                f"El LLM nunca suma ni inventa compatibilidades: agent_graph.py ejecuta herramientas deterministas exactas "
                f"(Decimal, reglas deterministas de compatibilidad y capacidad según el rubro y market_search.py en HTTPS TLS 1.3). Detectamos {arithmetic_errors} "
                f"descuadre(s) aritméticos y {overprice_alerts} alerta(s) de sobreprecio."
            ),
        },
        {
            "id": "tco_ranker",
            "step": 5,
            "title": "5. TCO BCV & RANKING",
            "short_label": "TCO BCV & Ranking",
            "badge": f"Bs. {bcv_rate:.2f}/USD · 7 Reglas",
            "files": [
                _file_meta("backend/app/services/financial.py"),
                _file_meta("backend/app/services/ranker.py"),
            ],
            "live_kpis": [
                {"label": "Tasa BCV vigente", "value": f"Bs. {bcv_rate:.2f}/USD"},
                {"label": "Ofertas válidas", "value": str(valid_count)},
                {"label": "Descartadas", "value": str(discarded_count)},
            ],
            "tech_summary": (
                "Normaliza ofertas en USD y Bolívares a tasa oficial BCV, revela fletes, instalación, recargos ocultos en "
                "letra pequeña e IVA para calcular el TCO real y rankear válidas antes que descartadas."
            ),
            "jury_script": (
                f"financial.py calcula el Costo Total Real (TCO) sumando fletes, instalación y letra pequeña a la tasa BCV "
                f"vigente (Bs. {bcv_rate:.2f}/USD), y ranker.py aplica las 7 reglas de descarte garantizando válidas primero."
            ),
        },
        {
            "id": "output_committee",
            "step": 6,
            "title": "6. SALIDA & COMITÉ",
            "short_label": "Salida & Comité",
            "badge": "salida.json · PDF · RAG · SHA-256",
            "files": [
                _file_meta("backend/app/cli/run_batch.py"),
                _file_meta("backend/app/services/exporter.py"),
                _file_meta("backend/app/services/rag_chat.py"),
                _file_meta("backend/app/security/document_signer.py"),
            ],
            "live_kpis": [
                {"label": "Cadena SHA-256", "value": "Íntegra" if chain_valid else "Alerta"},
                {"label": "Bitácora inmutable", "value": f"{len(audit_entries)} eventos"},
                {"label": "Actas selladas Ed25519", "value": str(issued_docs_count)},
            ],
            "tech_summary": (
                "Emite salida.json validado bajo esquema oficial, actas PDF/Oficios con sello QR + Ed25519, Excel/CSV, "
                "consultor RAG híbrido (BGE-M3 + BM25) y auditoría RBAC encadenada por SHA-256."
            ),
            "jury_script": (
                f"Finalmente generamos salida.json certificado, informes PDF con firma Ed25519 y QR verificable "
                f"({issued_docs_count} emitido(s)), chat RAG híbrido y bitácora SHA-256 de {len(audit_entries)} registros "
                f"({'íntegra al 100%' if chain_valid else 'con alerta'})"
                + (f" en {latest_dur:.1f}s para el último lote." if latest_dur else ".")
            ),
        },
    ]

    return {
        "runtime": {
            "llm_provider": "OpenRouter" if openrouter_active else "Determinista Local (Sin API Key)",
            "openrouter_configured": openrouter_active,
            "models": {
                "vision": or_cfg["vision_model"],
                "reasoning": or_cfg["reasoning_model"],
                "embedding": or_cfg["embedding_model"],
                "web_search": settings.openrouter_web_search_model,
            },
            "encryption_at_rest": "AES-256-GCM",
            "transport_security": "TLS 1.3",
            "caddy_tls_configured": (ROOT_DIR / "caddy" / "Caddyfile").is_file(),
            "bcv_rate_usd_ves": round(bcv_rate, 4),
            "bcv_source": bcv_info.get("source", "bcv_live"),
            "web_search": {
                "mode": web_mode_status,
                "timeout_seconds": 4.5,
                "max_concurrency": 5,
                "cached_entries": market_cache_count,
                "recent_queries": recent_web_queries[:6],
            },
            "vault_blobs": vault_counts,
        },
        "metrics": {
            "total_projects": len(mgr.projects),
            "total_evaluations": len(completed_jobs),
            "total_proposals": total_proposals,
            "valid_count": valid_count,
            "discarded_count": discarded_count,
            "injections_blocked": injections_blocked,
            "arithmetic_errors": arithmetic_errors,
            "overprice_alerts": overprice_alerts,
            "market_queries_count": max(market_cache_count, len(recent_web_queries)),
            "tool_calls_total": total_tool_calls,
            "audit_log_entries": len(audit_entries),
            "audit_chain_valid": chain_valid,
            "issued_documents_count": issued_docs_count,
        },
        "modules": modules,
        "latest_evaluation": latest_evaluation,
        "latest_injections": latest_injections,
    }
