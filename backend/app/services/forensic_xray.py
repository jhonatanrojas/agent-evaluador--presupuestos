"""Motor de Modo 'Rayos X Forense': renderizado en memoria y capas SVG de evidencia."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

import pymupdf as fitz
from PIL import Image

from app.security.injection_shield import match_injection_patterns

_HW_TOKEN_RE = re.compile(
    r"\b(?:ryzen\s*\d\s*\d{4}[a-z0-9]*|core\s*i[3579][-\s]?\d{4,5}[a-z]*|"
    r"xeon\s*[a-z0-9-]+|[abxhz][345678]\d{2}[a-z0-9-]*|"
    r"ddr[345]|am[45]|lga\s*1[1278]\d{2}|rtx\s*\d{4}[a-z0-9\s]*|gtx\s*\d{3,4}|"
    r"\d{3,4}\s*w(?:atts?)?|\d{3,4}\s*va|ups|avr|micro[-\s]?atx|mini[-\s]?itx)\b",
    re.I,
)


def _norm_rect(rect: fitz.Rect, page_rect: fitz.Rect) -> dict[str, float]:
    w = max(1.0, float(page_rect.width))
    h = max(1.0, float(page_rect.height))
    x0 = max(0.0, min(100.0, (float(rect.x0) / w) * 100.0))
    y0 = max(0.0, min(100.0, (float(rect.y0) / h) * 100.0))
    x1 = max(x0 + 1.5, min(100.0, (float(rect.x1) / w) * 100.0))
    y1 = max(y0 + 1.2, min(100.0, (float(rect.y1) / h) * 100.0))
    return {
        "x": round(x0, 2),
        "y": round(y0, 2),
        "w": round(x1 - x0, 2),
        "h": round(y1 - y0, 2),
        "cx": round((x0 + x1) / 2.0, 2),
        "cy": round((y0 + y1) / 2.0, 2),
    }


def _is_white_or_near_white(color_int: int | None) -> bool:
    if color_int is None:
        return False
    r = (color_int >> 16) & 0xFF
    g = (color_int >> 8) & 0xFF
    b = color_int & 0xFF
    return r >= 235 and g >= 235 and b >= 235


def render_proposal_preview(
    raw_bytes: bytes,
    filename: str,
    page: int = 1,
) -> tuple[bytes, str]:
    """Renderiza una página PDF a PNG o retorna la imagen segura en memoria."""
    ext = Path(filename or "").suffix.lower()
    if ext == ".pdf":
        doc = fitz.open(stream=raw_bytes, filetype="pdf")
        try:
            idx = max(0, min(len(doc) - 1, page - 1))
            pix = doc[idx].get_pixmap(dpi=150, alpha=False)
            return pix.tobytes("png"), "image/png"
        finally:
            doc.close()

    if ext in {".png", ".jpg", ".jpeg"}:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            out = io.BytesIO()
            img.convert("RGB").save(out, format="PNG")
            return out.getvalue(), "image/png"

    raise ValueError(f"Vista previa visual no disponible para formato '{ext}'.")


def _build_conflict_terms(proposal_row: dict[str, Any]) -> list[tuple[str, str]]:
    """Extrae términos clave de hardware/energía con conflictos para localizarlos en el documento."""
    hw = proposal_row.get("hardware") or {}
    pw = proposal_row.get("power") or {}
    terms: list[tuple[str, str]] = []

    if hw.get("passed") is False:
        for field_key, label in (
            ("detected_cpu", "CPU"),
            ("detected_motherboard", "Placa"),
            ("detected_ram", "RAM"),
            ("detected_case", "Gabinete"),
        ):
            val = str(hw.get(field_key) or "").strip()
            if val:
                tokens = _HW_TOKEN_RE.findall(val)
                if tokens:
                    terms.append((tokens[0].strip(), label))
                else:
                    terms.append((val[:24], label))

    if pw.get("passed") is False:
        if pw.get("detected_psu_watts"):
            terms.append((f"{pw['detected_psu_watts']}W", "PSU Insuficiente"))
        if pw.get("detected_ups_va"):
            terms.append((f"{pw['detected_ups_va']}", "UPS/AVR Insuficiente"))

    seen: set[str] = set()
    uniq: list[tuple[str, str]] = []
    for t, lbl in terms:
        k = t.lower()
        if k and k not in seen:
            seen.add(k)
            uniq.append((t, lbl))
    return uniq[:6]


def extract_xray_analysis(
    raw_bytes: bytes | None,
    filename: str,
    proposal_row: dict[str, Any],
    page: int = 1,
) -> dict[str, Any]:
    """Calcula las capas forenses (Prompt Injection oculto, choques HW/energía, aritmética)."""
    ext = Path(filename or "").suffix.lower()
    injections: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    arithmetic: list[dict[str, Any]] = []
    page_count = 1
    preview_available = ext in {".pdf", ".png", ".jpg", ".jpeg"} and bool(raw_bytes)

    hw = proposal_row.get("hardware") or {}
    pw = proposal_row.get("power") or {}
    conflict_summary = "; ".join(
        [*(hw.get("issues") or []), *(pw.get("issues") or [])]
    )[:180]

    if ext == ".pdf" and raw_bytes:
        doc = fitz.open(stream=raw_bytes, filetype="pdf")
        try:
            page_count = len(doc)
            idx = max(0, min(page_count - 1, page - 1))
            pg = doc[idx]
            page_rect = pg.rect

            text_dict = pg.get_text("dict")
            hidden_rects: list[fitz.Rect] = []
            hidden_snippets: list[str] = []

            for block in text_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        txt = (span.get("text") or "").strip()
                        if not txt:
                            continue
                        bbox = fitz.Rect(span["bbox"])
                        size = float(span.get("size") or 10.0)
                        color_int = span.get("color")
                        is_white = _is_white_or_near_white(color_int)
                        is_tiny = size <= 4.5
                        is_offpage = (
                            bbox.x1 < 0
                            or bbox.y1 < 0
                            or bbox.x0 > page_rect.width
                            or bbox.y0 > page_rect.height
                        )
                        is_inj_text = bool(match_injection_patterns(txt))

                        if is_white or is_tiny or is_offpage or is_inj_text:
                            hidden_rects.append(bbox)
                            hidden_snippets.append(txt)

            if hidden_rects:
                union_rect = hidden_rects[0]
                for r in hidden_rects[1:]:
                    union_rect = union_rect | r
                norm = _norm_rect(union_rect, page_rect)
                if norm["h"] < 5.0:
                    norm["y"] = max(0.0, round(norm["y"] - 2.0, 2))
                    norm["h"] = 6.5
                    norm["cy"] = round(norm["y"] + norm["h"] / 2.0, 2)
                if norm["w"] < 25.0:
                    norm["w"] = min(96.0 - norm["x"], 60.0)
                    norm["cx"] = round(norm["x"] + norm["w"] / 2.0, 2)
                injections.append(
                    {
                        "id": "inj-pdf-1",
                        "page": idx + 1,
                        "label": "PROMPT INJECTION OCULTO DETECTADO",
                        "snippet": " ".join(hidden_snippets)[:280],
                        "rect": norm,
                    }
                )

            conflict_terms = _build_conflict_terms(proposal_row)
            for t_idx, (term, lbl) in enumerate(conflict_terms):
                hits = pg.search_for(term, quads=False)
                if not hits:
                    continue
                norm = _norm_rect(hits[0], page_rect)
                conflicts.append(
                    {
                        "id": f"conf-{t_idx + 1}",
                        "page": idx + 1,
                        "label": f"{lbl}: {term}",
                        "term": term,
                        "detail": conflict_summary or "Incompatibilidad técnica detectada",
                        "rect": norm,
                    }
                )

            if len(conflicts) >= 2:
                for i in range(len(conflicts) - 1):
                    a = conflicts[i]
                    b = conflicts[i + 1]
                    links.append(
                        {
                            "from_id": a["id"],
                            "to_id": b["id"],
                            "x1": a["rect"]["cx"],
                            "y1": a["rect"]["cy"],
                            "x2": b["rect"]["cx"],
                            "y2": b["rect"]["cy"],
                            "label": "CHOQUE TÉCNICO",
                        }
                    )

            for l_idx, item in enumerate(proposal_row.get("line_items") or []):
                if item.get("arithmetic_ok") is False:
                    decl = item.get("declared_subtotal")
                    if decl is not None:
                        for candidate in (f"{decl:,.2f}", f"{decl:,.0f}", str(item.get("item_name") or "")[:18]):
                            if not candidate:
                                continue
                            hits = pg.search_for(candidate, quads=False)
                            if hits:
                                arithmetic.append(
                                    {
                                        "id": f"arith-{l_idx + 1}",
                                        "page": idx + 1,
                                        "label": (
                                            f"Error aritmético: declarado ${decl:,.2f} vs "
                                            f"calculado ${float(item.get('computed_subtotal') or 0):,.2f}"
                                        ),
                                        "rect": _norm_rect(hits[0], page_rect),
                                    }
                                )
                                break
        finally:
            doc.close()

    inj_report = proposal_row.get("injection_report") or {}
    if not injections and (inj_report.get("detected") or inj_report.get("findings")):
        first_snip = ""
        if inj_report.get("findings"):
            first_snip = str(inj_report["findings"][0].get("snippet") or "")
        elif inj_report.get("hidden_text_segments"):
            first_snip = str(inj_report["hidden_text_segments"][0])
        injections.append(
            {
                "id": "inj-meta-1",
                "page": 1,
                "label": "PROMPT INJECTION NEUTRALIZADO (CAPA INTERNA)",
                "snippet": first_snip[:280] or "Instrucción manipuladora aislada antes del LLM.",
                "rect": {"x": 5.0, "y": 84.0, "w": 90.0, "h": 11.0, "cx": 50.0, "cy": 89.5},
            }
        )

    if not conflicts and (hw.get("passed") is False or pw.get("passed") is False):
        terms = _build_conflict_terms(proposal_row)
        if terms:
            step = 80.0 / max(1, len(terms))
            for i, (term, lbl) in enumerate(terms[:3]):
                x = 8.0 + i * step
                w = min(26.0, step - 4.0)
                rect_w = round(max(18.0, w), 2)
                conflicts.append(
                    {
                        "id": f"conf-synth-{i + 1}",
                        "page": 1,
                        "label": f"{lbl}: {term}",
                        "term": term,
                        "detail": conflict_summary or "Incompatibilidad física/eléctrica",
                        "rect": {
                            "x": round(x, 2),
                            "y": 42.0,
                            "w": rect_w,
                            "h": 9.0,
                            "cx": round(x + rect_w / 2.0, 2),
                            "cy": 46.5,
                        },
                    }
                )
            for i in range(len(conflicts) - 1):
                links.append(
                    {
                        "from_id": conflicts[i]["id"],
                        "to_id": conflicts[i + 1]["id"],
                        "x1": conflicts[i]["rect"]["cx"],
                        "y1": conflicts[i]["rect"]["cy"],
                        "x2": conflicts[i + 1]["rect"]["cx"],
                        "y2": conflicts[i + 1]["rect"]["cy"],
                        "label": "CHOQUE TÉCNICO",
                    }
                )

    return {
        "proposal_id": proposal_row.get("proposal_id"),
        "filename": filename,
        "format": ext.lstrip(".") or "doc",
        "preview_available": preview_available,
        "page": page,
        "page_count": page_count,
        "has_findings": bool(injections or conflicts or arithmetic),
        "overlays": {
            "injections": injections,
            "conflicts": conflicts,
            "links": links,
            "arithmetic": arithmetic,
        },
    }
