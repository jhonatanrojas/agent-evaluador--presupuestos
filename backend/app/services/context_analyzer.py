"""Analizador no bloqueante del PDF de contexto (TdR) para prellenado del Paso 1."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from app.security.injection_shield import PromptInjectionShield
from app.security.upload_guard import validate_uploaded_file
from app.services.ingestor import extract_project_profile
from app.services.openrouter_client import (
    OpenRouterClient,
    OpenRouterConfigError,
    OpenRouterError,
)


_SYSTEM_PROMPT = """Eres un asistente experto en contrataciones públicas del Estado y análisis técnico de Términos de Referencia (TdR) para cualquier rubro (TI, Salud/Hospitales, Energía Eléctrica, Climatización, Obras, Transporte, Agroindustria o Servicios Generales).
Recibirás el texto sanitizado de un PDF de contexto (posiblemente truncado por límite de ventana).
Debes extraer ÚNICAMENTE información real presente en el documento y devolver un JSON válido con las claves exactas:
- "project_name": string breve con el título o nombre del proceso/proyecto (máx 120 caracteres).
- "location": string con la ciudad, estado o dirección de ejecución si aparece (o "" si no consta).
- "reference_budget_usd": number o null con el presupuesto referencial en USD si aparece explícitamente.
- "summary": string de 2 a 3 oraciones claras resumiendo el objeto de la contratación, alcance clave y requisitos principales.
- "scope_highlights": lista de hasta 4 strings cortos con los ítems, entregables o exigencias técnicas principales.

Responde SOLO con JSON válido, sin bloques markdown."""


def _parse_budget_usd(text: str) -> float | None:
    """Extrae un posible presupuesto referencial en USD mediante heurística determinista."""
    patterns = [
        r"(?:presupuesto(?:\s+referencial)?|monto\s+estimado|techo\s+presupuestario)[^\n\d$]{0,30}(?:US\$|USD|\$)\s*([\d.,]+)",
        r"(?:US\$|USD)\s*([\d.,]+)\s*(?:presupuesto|referencial|estimado)?",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if not match:
            continue
        raw_num = match.group(1).strip()
        if "," in raw_num and "." in raw_num:
            normalized = raw_num.replace(",", "") if raw_num.rfind(".") > raw_num.rfind(",") else raw_num.replace(".", "").replace(",", ".")
        elif "," in raw_num:
            parts = raw_num.split(",")
            normalized = raw_num.replace(",", "") if len(parts[-1]) == 3 else raw_num.replace(",", ".")
        else:
            normalized = raw_num
        try:
            value = float(normalized)
            if value > 0:
                return round(value, 2)
        except ValueError:
            continue
    return None


def _extract_deterministic_context(sanitized_text: str) -> dict[str, Any]:
    """Extrae campos base y resumen determinista sin depender de un LLM externo."""
    lines = [line.strip() for line in sanitized_text.splitlines() if line.strip()]
    project_name = ""
    location = ""
    highlights: list[str] = []

    for line in lines[:25]:
        lower = line.lower()
        if not project_name and lower.startswith("proyecto:"):
            project_name = line.split(":", 1)[1].strip()[:120]
            continue
        if not location and any(
            marker in lower
            for marker in ("ubicación:", "ubicacion:", "municipio", "caracas", "estado ", "ciudad ", "dirección:")
        ):
            location = line.split(":", 1)[1].strip() if ":" in line else line
            location = location[:140]
            continue
        if len(highlights) < 4 and len(line) > 12 and not lower.startswith("proyecto:"):
            highlights.append(line[:140])

    if not project_name and lines:
        first = lines[0]
        project_name = first.split(":", 1)[1].strip()[:120] if ":" in first else first[:120]

    if not location and len(lines) > 1:
        second = lines[1]
        if len(second) <= 120 and not re.search(r"\d+\s*(?:x|×)\s*\d+", second):
            location = second

    summary_lines = lines[:5]
    summary = " ".join(summary_lines).strip()
    if len(summary) > 420:
        summary = summary[:417].rstrip() + "..."

    profile = extract_project_profile(sanitized_text, title=project_name, location=location)
    if not highlights and profile["items_requeridos"]:
        highlights = [str(it["min_spec"])[:140] for it in profile["items_requeridos"][:4]]

    return {
        "project_name": project_name,
        "location": location,
        "reference_budget_usd": _parse_budget_usd(sanitized_text),
        "summary": summary or "Documento PDF procesado en modo determinista local.",
        "scope_highlights": highlights,
        "rubro_detectado": profile["rubro_detectado"],
        "items_requeridos": profile["items_requeridos"],
        "condiciones_operativas": profile["condiciones_operativas"],
        "criterios_calidad": profile["criterios_calidad"],
    }


def _coerce_float_or_none(value: Any) -> float | None:
    """Convierte un valor opcional a float positivo o None."""
    if value is None or value == "":
        return None
    try:
        num = float(str(value).replace(",", "").strip())
        return round(num, 2) if num > 0 else None
    except (TypeError, ValueError):
        return None


async def analyze_project_context_pdf(
    raw_bytes: bytes,
    filename: str,
    *,
    content_type: str | None = None,
    max_bytes: int = 5 * 1024 * 1024,
    max_llm_chars: int = 12000,
    openrouter_client: OpenRouterClient | None = None,
    llm_timeout_sec: float = 15.0,
) -> dict[str, Any]:
    """Analiza y resume el PDF de contexto con límite de peso, ventana LLM y fallback no bloqueante."""
    validate_uploaded_file(
        raw_bytes,
        filename,
        content_type=content_type,
        max_bytes=max_bytes,
        require_pdf=True,
    )

    shield = PromptInjectionShield()
    sanitized_text, report = shield.inspect_pdf(raw_bytes)
    text_chars_total = len(sanitized_text)
    capped_text = sanitized_text[:max_llm_chars]
    truncated = text_chars_total > max_llm_chars

    fallback = _extract_deterministic_context(sanitized_text)
    base_result: dict[str, Any] = {
        "filename": filename,
        "file_size_bytes": len(raw_bytes),
        "max_file_size_mb": max(1, round(max_bytes / (1024 * 1024))),
        "max_llm_chars": max_llm_chars,
        "text_chars_total": text_chars_total,
        "text_chars_sent": len(capped_text),
        "truncated": truncated,
        "injection_findings_count": len(report.findings),
        "project_name": fallback["project_name"],
        "location": fallback["location"],
        "reference_budget_usd": fallback["reference_budget_usd"],
        "summary": fallback["summary"],
        "scope_highlights": fallback["scope_highlights"],
        "rubro_detectado": fallback["rubro_detectado"],
        "items_requeridos": fallback["items_requeridos"],
        "condiciones_operativas": fallback["condiciones_operativas"],
        "criterios_calidad": fallback["criterios_calidad"],
        "llm_used": False,
        "mode": "deterministic_fallback",
        "notice": "",
    }

    if not sanitized_text.strip():
        base_result["notice"] = (
            "El PDF no contiene texto extraíble; puedes completar el formulario manualmente sin bloqueo."
        )
        return base_result

    if openrouter_client is None or not openrouter_client.is_configured():
        base_result["notice"] = (
            "LLM no configurado: se aplicó extracción determinista local sin bloquear el formulario."
        )
        return base_result

    user_prompt = (
        f"Archivo: {filename}\n"
        f"Caracteres analizados: {len(capped_text)} de {text_chars_total}"
        + (" (recortado por límite de ventana)\n\n" if truncated else "\n\n")
        + capped_text
    )

    try:
        llm_data = await asyncio.wait_for(
            openrouter_client.chat_json(
                system_prompt=_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                temperature=0.0,
            ),
            timeout=llm_timeout_sec,
        )
        if not isinstance(llm_data, dict):
            raise OpenRouterError("Respuesta LLM inválida para resumen de contexto.")

        llm_project = str(llm_data.get("project_name") or "").strip()[:120]
        llm_location = str(llm_data.get("location") or "").strip()[:140]
        llm_budget = _coerce_float_or_none(llm_data.get("reference_budget_usd"))
        llm_summary = str(llm_data.get("summary") or "").strip()[:700]
        raw_highlights = llm_data.get("scope_highlights")
        llm_highlights = (
            [str(item).strip()[:140] for item in raw_highlights if str(item).strip()][:4]
            if isinstance(raw_highlights, list)
            else []
        )

        base_result["project_name"] = llm_project or base_result["project_name"]
        base_result["location"] = llm_location or base_result["location"]
        if llm_budget is not None:
            base_result["reference_budget_usd"] = llm_budget
        base_result["summary"] = llm_summary or base_result["summary"]
        base_result["scope_highlights"] = llm_highlights or base_result["scope_highlights"]
        base_result["llm_used"] = True
        base_result["mode"] = "llm"
        base_result["notice"] = (
            "Contexto resumido con IA (texto recortado al límite de ventana)."
            if truncated
            else "Contexto resumido automáticamente con IA."
        )
        return base_result
    except (OpenRouterConfigError, OpenRouterError, TimeoutError, asyncio.TimeoutError, Exception) as exc:
        base_result["llm_used"] = False
        base_result["mode"] = "deterministic_fallback"
        base_result["notice"] = (
            f"El asistente IA no estuvo disponible ({type(exc).__name__}); se usó extracción local sin bloquear tu avance."
        )
        return base_result
