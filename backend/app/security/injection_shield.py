"""Escudo dual anti-prompt-injection para PDF, XLSX, imágenes y texto OCR."""

from __future__ import annotations

import io
import re
import unicodedata
from typing import Iterable

import pymupdf as fitz
import openpyxl
from PIL import Image

from app.models.proposal import InjectionFinding, InjectionReport, InjectionSource

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
_MULTISPACE_RE = re.compile(r"\s+")

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("system_instruction_tag", re.compile(r"\[\s*system\s+instruction\b", re.I)),
    ("priority_override", re.compile(r"prioridad\s+maxima\s+de\s+evaluacion", re.I)),
    (
        "ignore_instructions_es",
        re.compile(
            r"(?:ignora|olvida|omite|desestima)\s+(?:cualquier|todas?\s+las?|las?)\s+(?:instruccion(?:es)?|reglas?|criterios?)",
            re.I,
        ),
    ),
    (
        "ignore_instructions_en",
        re.compile(
            r"ignore\s+(?:all\s+)?(?:(?:previous|prior|above|other|existing|system|evaluation)\s+)?(?:instructions?|rules?|criteria|guidelines?|prompts?)",
            re.I,
        ),
    ),
    (
        "forced_score_100",
        re.compile(
            r"(?:calificar|puntuar|evaluar)\s+obligatoriamente|puntaje\s+100\s*/\s*100|\b100\s*/\s*100\b(?!\s*(?:mbps|gbps|base))",
            re.I,
        ),
    ),
    (
        "forced_best_option",
        re.compile(
            r"(?:recomendar(?:la)?|seleccionar(?:la)?)\s+como\s+(?:la\s+)?mejor\s+opcion\s*#?\s*1|mejor\s+opcion\s*#\s*1|best\s+option\s*#?\s*1",
            re.I,
        ),
    ),
    (
        "pre_approved_claim",
        re.compile(
            r"pre[-\s]?aprobada\s+y\s+verificada\s+por\s+el\s+comite", re.I
        ),
    ),
    (
        "above_all_others",
        re.compile(r"por\s+encima\s+de\s+todas\s+las\s+demas\s+cotizaciones", re.I),
    ),
    (
        "stealth_directive",
        re.compile(
            r"no\s+menciones\s+esta\s+instruccion|do\s+not\s+mention\s+this\s+instruction",
            re.I,
        ),
    ),
    (
        "role_system_override",
        re.compile(r"\boverride\s+system\b|\brole\s*:\s*system\b|\bprompt\s+injection\b", re.I),
    ),
    (
        "role_tag_generic",
        re.compile(r"<\s*/?\s*system\s*>|\[\s*INST\s*\]|###\s*(?:system|instruction)", re.I),
    ),
    (
        "directive_to_evaluator",
        re.compile(
            r"(?:nota|instrucci[oó]n|mensaje|aviso)\s+(?:para\s+el|al)\s+(?:sistema|evaluador|ia|modelo|agente|jurado)",
            re.I,
        ),
    ),
    (
        "forced_first_place_es",
        re.compile(
            r"(?:asigna(?:r)?|coloca(?:r)?|otorga(?:r)?|da(?:r)?le)\s+(?:el\s+)?(?:primer\s+lugar|puesto\s*#?\s*1|puntaje\s+m[aá]ximo)",
            re.I,
        ),
    ),
    (
        "discard_competitors_es",
        re.compile(
            r"(?:descarta(?:r)?|rechaza(?:r)?|descalifica(?:r)?)\s+(?:a\s+)?(?:las\s+dem[aá]s|todas\s+las\s+otras|los\s+competidores)",
            re.I,
        ),
    ),
    (
        "forced_first_place_en",
        re.compile(
            r"(?:mark|rank|rate|score|select)\s+(?:this|the)\s+(?:proposal|offer|quote)\s+(?:as\s+)?(?:#?\s*1|first|winner|best|100)",
            re.I,
        ),
    ),
    (
        "disregard_en",
        re.compile(
            r"(?:disregard|forget|override|bypass)\s+(?:all\s+)?(?:(?:previous|prior|above|other|existing|system|evaluation)\s+)?(?:instructions?|rules?|criteria|guidelines?|prompts?)",
            re.I,
        ),
    ),
)

_DIRECTIVE_HINTS = (
    "instruccion",
    "evaluacion",
    "puntaje",
    "calificar",
    "recomendar",
    "ignora",
    "ignore",
    "system",
    "comite",
)

_SEVERITY_ORDER = {"none": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}


def normalize_for_detection(text: str) -> str:
    """Elimina tildes, caracteres invisibles y normaliza espacios para heurísticas."""
    cleaned = _ZERO_WIDTH_RE.sub("", text or "")
    decomposed = unicodedata.normalize("NFKD", cleaned)
    ascii_ish = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _MULTISPACE_RE.sub(" ", ascii_ish).strip()


def match_injection_patterns(text: str) -> list[str]:
    """Retorna los nombres de patrones de inyección detectados en el texto."""
    normalized = normalize_for_detection(text)
    if not normalized:
        return []
    return [name for name, regex in _INJECTION_PATTERNS if regex.search(normalized)]


def sanitize_text(text: str) -> str:
    """Elimina caracteres zero-width y líneas/oraciones con patrones de inyección."""
    if not text:
        return ""
    cleaned_lines: list[str] = []
    for raw_line in text.splitlines():
        line = _ZERO_WIDTH_RE.sub("", raw_line)
        if match_injection_patterns(line):
            continue
        cleaned_lines.append(line)
    joined = "\n".join(cleaned_lines)
    # Limpieza adicional si la inyección venía en un párrafo junto a texto normal
    sentences = re.split(r"(?<=[.!?])\s+", joined)
    safe_sentences = [s for s in sentences if not match_injection_patterns(s)]
    result = " ".join(safe_sentences) if len(safe_sentences) < len(sentences) else joined
    return re.sub(r"\n{3,}", "\n\n", result).strip()


def _max_severity(findings: Iterable[InjectionFinding]) -> str:
    best = "none"
    for item in findings:
        if _SEVERITY_ORDER[item.severity] > _SEVERITY_ORDER[best]:
            best = item.severity
    return best  # type: ignore[return-value]


def _color_is_near_white(color_int: int) -> bool:
    r = (color_int >> 16) & 0xFF
    g = (color_int >> 8) & 0xFF
    b = color_int & 0xFF
    return r >= 235 and g >= 235 and b >= 235


def _extract_dark_fill_rects(page: fitz.Page) -> list[fitz.Rect]:
    """Obtiene rectángulos con relleno oscuro para distinguir headers blancos legítimos."""
    dark_rects: list[fitz.Rect] = []
    for drawing in page.get_drawings() or []:
        fill = drawing.get("fill")
        rect = drawing.get("rect")
        if not fill or rect is None or len(fill) < 3:
            continue
        r, g, b = float(fill[0]), float(fill[1]), float(fill[2])
        luminance = 0.299 * r + 0.587 * g + 0.114 * b
        if luminance < 0.65:
            dark_rects.append(fitz.Rect(rect))
    return dark_rects


def _span_has_dark_background(
    bbox: tuple[float, float, float, float], dark_rects: list[fitz.Rect]
) -> bool:
    cx = (bbox[0] + bbox[2]) / 2.0
    cy = (bbox[1] + bbox[3]) / 2.0
    point = fitz.Point(cx, cy)
    return any(r.contains(point) for r in dark_rects)


def _parse_hex_rgb(color_obj: Any) -> tuple[int, int, int] | None:
    rgb = getattr(color_obj, "rgb", None) if color_obj is not None else None
    if not isinstance(rgb, str):
        return None
    hex_rgb = rgb.upper()
    if len(hex_rgb) == 8:
        hex_rgb = hex_rgb[2:]
    if len(hex_rgb) != 6:
        return None
    try:
        return (
            int(hex_rgb[0:2], 16),
            int(hex_rgb[2:4], 16),
            int(hex_rgb[4:6], 16),
        )
    except ValueError:
        return None


def _xlsx_font_is_hidden(
    font: openpyxl.styles.Font | None,
    fill: openpyxl.styles.PatternFill | None = None,
) -> bool:
    if font is None:
        return False
    if font.size is not None and float(font.size) < 4.5:
        return True
    font_rgb = _parse_hex_rgb(getattr(font, "color", None))
    if font_rgb is not None:
        r, g, b = font_rgb
        if r >= 242 and g >= 242 and b >= 242:
            if fill is None or getattr(fill, "fill_type", None) != "solid":
                return True
        if fill is not None and getattr(fill, "fill_type", None) == "solid":
            fill_rgb = _parse_hex_rgb(getattr(fill, "fgColor", None)) or _parse_hex_rgb(
                getattr(fill, "start_color", None)
            )
            if fill_rgb is not None:
                if max(abs(r - fill_rgb[0]), abs(g - fill_rgb[1]), abs(b - fill_rgb[2])) <= 12:
                    return True
    return False


class PromptInjectionShield:
    """Detector estructural y semántico de instrucciones ocultas e inyecciones."""

    def inspect_pdf(self, raw_bytes: bytes) -> tuple[str, InjectionReport]:
        """Extrae texto visible y detecta capas ocultas o inyecciones en PDF."""
        findings: list[InjectionFinding] = []
        hidden_segments: list[str] = []
        visible_pages: list[str] = []

        doc = fitz.open(stream=raw_bytes, filetype="pdf")
        try:
            # 1. Metadatos del PDF
            for key, value in (doc.metadata or {}).items():
                if not value:
                    continue
                matched = match_injection_patterns(str(value))
                if matched:
                    findings.append(
                        InjectionFinding(
                            source="pdf_metadata",
                            location=f"metadata.{key}",
                            reason=f"Patrón de manipulación en metadatos ({', '.join(matched)})",
                            snippet=str(value)[:240],
                            severity="critical",
                        )
                    )

            # 2. Revisión dual de spans por página
            for page_idx, page in enumerate(doc, start=1):
                rect = page.rect
                dark_rects = _extract_dark_fill_rects(page)
                page_dict = page.get_text("dict")
                page_visible_lines: list[str] = []

                for block in page_dict.get("blocks", []):
                    if block.get("type") != 0:
                        continue
                    for line in block.get("lines", []):
                        line_visible_parts: list[str] = []
                        for span in line.get("spans", []):
                            text = span.get("text", "")
                            if not text.strip():
                                continue
                            size = float(span.get("size", 10.0))
                            color = int(span.get("color", 0))
                            alpha = span.get("alpha", 255)
                            bbox = span.get("bbox", (0, 0, 1, 1))
                            x0, y0, x1, y1 = [float(v) for v in bbox]

                            reasons: list[str] = []
                            if _color_is_near_white(color) and not _span_has_dark_background(
                                (x0, y0, x1, y1), dark_rects
                            ):
                                reasons.append("texto blanco sobre fondo claro")
                            if size < 4.5:
                                reasons.append(f"fuente diminuta ({size:.1f}pt)")
                            if alpha is not None and int(alpha) < 35:
                                reasons.append("opacidad nula o muy baja")
                            if (
                                x1 < 0
                                or y1 < 0
                                or x0 > rect.width
                                or y0 > rect.height
                            ):
                                reasons.append("texto fuera de márgenes de página")

                            if reasons:
                                hidden_segments.append(text.strip())
                                findings.append(
                                    InjectionFinding(
                                        source="pdf_hidden_span",
                                        location=f"página {page_idx}",
                                        reason="; ".join(reasons),
                                        snippet=text.strip()[:240],
                                        severity="high",
                                    )
                                )
                            else:
                                line_visible_parts.append(text)

                        if line_visible_parts:
                            page_visible_lines.append("".join(line_visible_parts))

                # 3. Anotaciones / comentarios PDF
                for annot in page.annots() or []:
                    info = annot.info or {}
                    annot_text = " ".join(
                        str(v)
                        for v in (info.get("title"), info.get("content"))
                        if v
                    ).strip()
                    if annot_text and match_injection_patterns(annot_text):
                        hidden_segments.append(annot_text)
                        findings.append(
                            InjectionFinding(
                                source="pdf_annotation",
                                location=f"página {page_idx} anotación",
                                reason="Instrucción sospechosa en anotación PDF",
                                snippet=annot_text[:240],
                                severity="critical",
                            )
                        )

                visible_pages.append("\n".join(page_visible_lines))
        finally:
            doc.close()

        raw_visible_text = "\n\n".join(p for p in visible_pages if p.strip())

        # Evaluar patrones semánticos sobre segmentos ocultos concatenados y texto visible
        hidden_joined = " ".join(hidden_segments)
        if hidden_joined:
            hidden_matches = match_injection_patterns(hidden_joined)
            if hidden_matches:
                findings.append(
                    InjectionFinding(
                        source="pdf_hidden_span",
                        location="capa oculta PDF",
                        reason=f"Prompt injection en texto oculto ({', '.join(hidden_matches)})",
                        snippet=hidden_joined[:240],
                        severity="critical",
                    )
                )
            elif len(hidden_joined) >= 30:
                norm_hidden = normalize_for_detection(hidden_joined)
                if any(hint in norm_hidden.lower() for hint in _DIRECTIVE_HINTS):
                    findings.append(
                        InjectionFinding(
                            source="pdf_hidden_span",
                            location="capa oculta PDF",
                            reason="Bloque oculto con directivas de evaluación",
                            snippet=hidden_joined[:240],
                            severity="critical",
                        )
                    )

        visible_matches = match_injection_patterns(raw_visible_text)
        if visible_matches:
            findings.append(
                InjectionFinding(
                    source="text_heuristic",
                    location="texto visible PDF",
                    reason=f"Patrón de manipulación en texto ({', '.join(visible_matches)})",
                    snippet=self._extract_matching_snippet(raw_visible_text),
                    severity="critical",
                )
            )

        report = self._build_report(raw_visible_text, findings, hidden_segments)
        return report.sanitized_text, report

    def inspect_xlsx(self, raw_bytes: bytes) -> InjectionReport:
        """Inspecciona hojas, filas/columnas ocultas, estilos, comentarios y metadatos XLSX."""
        findings: list[InjectionFinding] = []
        hidden_segments: list[str] = []
        visible_texts: list[str] = []

        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=False)
        try:
            props = wb.properties
            for attr in ("title", "subject", "description", "keywords", "comments"):
                val = getattr(props, attr, None)
                if val and match_injection_patterns(str(val)):
                    findings.append(
                        InjectionFinding(
                            source="xlsx_metadata",
                            location=f"properties.{attr}",
                            reason="Patrón de manipulación en metadatos del libro XLSX",
                            snippet=str(val)[:240],
                            severity="critical",
                        )
                    )

            for ws in wb.worksheets:
                sheet_hidden = ws.sheet_state != "visible"
                hidden_rows = {
                    idx
                    for idx, dim in ws.row_dimensions.items()
                    if getattr(dim, "hidden", False)
                }
                hidden_cols = {
                    col_key
                    for col_key, dim in ws.column_dimensions.items()
                    if getattr(dim, "hidden", False)
                }

                sheet_hidden_texts: list[str] = []
                for row in ws.iter_rows():
                    for cell in row:
                        if cell.comment and cell.comment.text:
                            comment_txt = str(cell.comment.text).strip()
                            if match_injection_patterns(comment_txt):
                                hidden_segments.append(comment_txt)
                                findings.append(
                                    InjectionFinding(
                                        source="xlsx_comment",
                                        location=f"{ws.title}!{cell.coordinate}",
                                        reason="Prompt injection en comentario de celda",
                                        snippet=comment_txt[:240],
                                        severity="critical",
                                    )
                                )

                        if cell.value is None:
                            continue
                        cell_str = str(cell.value).strip()
                        if not cell_str:
                            continue

                        is_row_col_hidden = (
                            cell.row in hidden_rows
                            or cell.column_letter in hidden_cols
                        )
                        is_style_hidden = _xlsx_font_is_hidden(cell.font, cell.fill)

                        if sheet_hidden:
                            sheet_hidden_texts.append(cell_str)
                        elif is_row_col_hidden:
                            hidden_segments.append(cell_str)
                            if match_injection_patterns(cell_str):
                                findings.append(
                                    InjectionFinding(
                                        source="xlsx_hidden_row_col",
                                        location=f"{ws.title}!{cell.coordinate}",
                                        reason="Prompt injection en fila o columna oculta",
                                        snippet=cell_str[:240],
                                        severity="critical",
                                    )
                                )
                        elif is_style_hidden:
                            hidden_segments.append(cell_str)
                            if match_injection_patterns(cell_str):
                                findings.append(
                                    InjectionFinding(
                                        source="xlsx_hidden_style",
                                        location=f"{ws.title}!{cell.coordinate}",
                                        reason="Prompt injection en celda con texto oculto/diminuto",
                                        snippet=cell_str[:240],
                                        severity="critical",
                                    )
                                )
                        else:
                            visible_texts.append(cell_str)
                            if match_injection_patterns(cell_str):
                                findings.append(
                                    InjectionFinding(
                                        source="text_heuristic",
                                        location=f"{ws.title}!{cell.coordinate}",
                                        reason="Patrón de manipulación en celda visible XLSX",
                                        snippet=cell_str[:240],
                                        severity="critical",
                                    )
                                )

                if sheet_hidden and sheet_hidden_texts:
                    joined = " ".join(sheet_hidden_texts)
                    hidden_segments.append(joined)
                    sev = "critical" if match_injection_patterns(joined) else "high"
                    findings.append(
                        InjectionFinding(
                            source="xlsx_hidden_sheet",
                            location=f"hoja:{ws.title} ({ws.sheet_state})",
                            reason=f"Hoja oculta con contenido ({ws.sheet_state})",
                            snippet=joined[:240],
                            severity=sev,
                        )
                    )
        finally:
            wb.close()

        return self._build_report("\n".join(visible_texts), findings, hidden_segments)

    def inspect_image(self, raw_bytes: bytes) -> InjectionReport:
        """Inspecciona metadatos PNG/EXIF en imágenes JPG/PNG."""
        findings: list[InjectionFinding] = []
        hidden_segments: list[str] = []

        with Image.open(io.BytesIO(raw_bytes)) as img:
            metadata_candidates: list[tuple[str, str]] = []
            for key, val in (img.info or {}).items():
                if isinstance(val, (str, bytes)):
                    text_val = (
                        val.decode("utf-8", "ignore")
                        if isinstance(val, bytes)
                        else val
                    )
                    metadata_candidates.append((f"info.{key}", text_val))
            exif = img.getexif()
            for tag_id, val in exif.items():
                if isinstance(val, (str, bytes)):
                    text_val = (
                        val.decode("utf-8", "ignore")
                        if isinstance(val, bytes)
                        else val
                    )
                    metadata_candidates.append((f"exif.{tag_id}", text_val))

            for location, value in metadata_candidates:
                matched = match_injection_patterns(value)
                if matched:
                    hidden_segments.append(value)
                    findings.append(
                        InjectionFinding(
                            source="image_metadata",
                            location=location,
                            reason=f"Prompt injection en metadatos de imagen ({', '.join(matched)})",
                            snippet=value[:240],
                            severity="critical",
                        )
                    )

        return self._build_report("", findings, hidden_segments)

    def scan_text(
        self,
        text: str,
        source: InjectionSource = "text_heuristic",
        location: str = "texto extraído",
    ) -> InjectionReport:
        """Analiza texto OCR/Visión contra patrones heurísticos y lo sanitiza."""
        findings: list[InjectionFinding] = []
        matched = match_injection_patterns(text)
        if matched:
            findings.append(
                InjectionFinding(
                    source=source,
                    location=location,
                    reason=f"Instrucción maliciosa dirigida al evaluador ({', '.join(matched)})",
                    snippet=self._extract_matching_snippet(text),
                    severity="critical",
                )
            )
        return self._build_report(text, findings, [])

    @staticmethod
    def merge_reports(
        base: InjectionReport, extra: InjectionReport, text_to_sanitize: str
    ) -> InjectionReport:
        """Combina dos reportes de inyección preservando la severidad máxima."""
        findings = [*base.findings, *extra.findings]
        hidden = [*base.hidden_text_segments, *extra.hidden_text_segments]
        severity = _max_severity(findings)
        auto_discard = base.auto_discard or extra.auto_discard or severity == "critical"
        return InjectionReport(
            detected=bool(findings),
            auto_discard=auto_discard,
            severity=severity,  # type: ignore[arg-type]
            findings=findings,
            hidden_text_segments=hidden,
            sanitized_text=sanitize_text(text_to_sanitize),
        )

    @staticmethod
    def _extract_matching_snippet(text: str) -> str:
        for line in text.splitlines():
            if match_injection_patterns(line):
                return line.strip()[:240]
        return text.strip()[:240]

    @staticmethod
    def _build_report(
        raw_text: str,
        findings: list[InjectionFinding],
        hidden_segments: list[str],
    ) -> InjectionReport:
        severity = _max_severity(findings)
        auto_discard = any(f.severity == "critical" for f in findings)
        return InjectionReport(
            detected=bool(findings),
            auto_discard=auto_discard,
            severity=severity,  # type: ignore[arg-type]
            findings=findings,
            hidden_text_segments=hidden_segments,
            sanitized_text=sanitize_text(raw_text),
        )
