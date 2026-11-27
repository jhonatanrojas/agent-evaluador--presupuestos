"""Exportador ejecutivo para Comité: PDF con firmas, Excel (.xlsx), CSV y Markdown."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

CARACAS_TZ = ZoneInfo("America/Caracas")


def _build_seal_flowables(seal_data: dict[str, Any] | None, styles: Any) -> list[Any]:
    """Construye el bloque visual del Sello Criptográfico QR + SHA-256 + Ed25519."""
    if not seal_data:
        return []
    qr_widget = QrCodeWidget(seal_data["qr_url"])
    bounds = qr_widget.getBounds()
    w = max(1.0, bounds[2] - bounds[0])
    h = max(1.0, bounds[3] - bounds[1])
    size = 86.0
    drawing = Drawing(size, size, transform=[size / w, 0, 0, size / h, 0, 0])
    drawing.add(qr_widget)

    meta_style = ParagraphStyle(
        "SiaeSealMeta",
        parent=styles["Normal"],
        fontSize=8,
        leading=11,
    )
    info_html = (
        f"<b>Sello Criptográfico SIAE:</b> {seal_data['seal_id']}<br/>"
        f"<b>Fecha Emisión:</b> {seal_data['issued_at']}<br/>"
        f"<b>SHA-256 Expediente:</b> <font name='Courier'>{seal_data['dossier_sha256'][:32]}...</font><br/>"
        f"<b>Firma Ed25519:</b> <font name='Courier'>{seal_data['signature_b64'][:32]}...</font><br/>"
        f"<b>Llave Pública:</b> {seal_data.get('public_key_fingerprint', 'N/D')} | "
        f"<b>Verificador:</b> {seal_data['qr_url']}<br/>"
        f"<font size='7' color='#475569'>{seal_data['pdf_marker']}</font>"
    )
    seal_table = Table(
        [[drawing, Paragraph(info_html, meta_style)]],
        colWidths=[98, 427],
    )
    seal_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#4F46E5")),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return [
        Spacer(1, 14),
        Paragraph("Sello Digital de Integridad (QR · SHA-256 · Ed25519)", styles["Heading3"]),
        seal_table,
    ]


def export_report_markdown(report: dict[str, Any]) -> str:
    """Genera el Informe Ejecutivo de Factibilidad Financiera en Markdown."""
    proj = report["project"]
    rec = report.get("recommended")
    table = report.get("comparative_table", [])
    verdicts = report.get("discard_verdicts", [])

    lines: list[str] = [
        f"# Informe de Factibilidad Financiera — {proj['name']}",
        "",
        f"- **Ubicación de ejecución:** {proj['location']}",
        f"- **Tasa oficial BCV aplicada:** Bs. {report['bcv_rate_usd_ves']} / USD",
        f"- **Presupuesto referencial:** {('$' + str(proj['reference_budget_usd'])) if proj.get('reference_budget_usd') else 'No especificado (orientativo)'}",
        f"- **Propuestas evaluadas:** {report['summary']['total']} ({report['summary']['valid_count']} válidas, {report['summary']['discarded_count']} descartadas)",
        "",
    ]

    if rec:
        lines.extend(
            [
                "## 1. Propuesta Recomendada #1",
                "",
                f"- **Proveedor:** {rec['provider_name']} (`{rec['proposal_id']}`)",
                f"- **RIF / Ciudad:** {rec.get('provider_rif') or 'N/D'} — {rec.get('provider_city') or 'N/D'}",
                f"- **Costo Total Real Ajustado (TCO):** **${rec['tco_usd']:,.2f} USD** (Bs. {rec['tco_ves']:,.2f})",
                f"- **Puntaje Técnico Global:** **{rec['overall_score']:.1f} / 100**",
                f"- **Fundamentación:** {rec['dictamen_summary']}",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "## 1. Propuesta Recomendada #1",
                "",
                "> Ninguna propuesta superó las 7 validaciones técnicas y financieras obligatorias.",
                "",
            ]
        )

    lines.extend(
        [
            "## 2. Tabla Comparativa (Declarado vs Costo Real Ajustado TCO)",
            "",
            "| Puesto | Proveedor | Estado | Declarado (USD) | Flete + Inst. | Recargos / Imp. | TCO Real (USD) | TCO (Bs. BCV) |",
            "|---:|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for row in table:
        extra = row["hidden_surcharges_usd"] + row["taxes_usd"]
        ship_inst = row["shipping_freight_usd"] + row["installation_usd"]
        estado = "VÁLIDA" if row["status"] == "valid" else "DESCARTADA"
        lines.append(
            f"| #{row['rank_position']} | {row['provider_name']} | {estado} | "
            f"${row['declared_total_usd']:,.2f} | ${ship_inst:,.2f} | ${extra:,.2f} | "
            f"${row['tco_usd']:,.2f} | Bs. {row['tco_ves']:,.2f} |"
        )

    lines.extend(["", "## 3. Dictamen de Descarte y Observaciones", ""])
    if not verdicts:
        lines.append("Todas las propuestas evaluadas cumplieron los criterios técnicos y financieros.")
    else:
        for v in verdicts:
            lines.append(f"### {v['provider_name']} (`{v['proposal_id']}`)")
            for issue in v["reasons"]:
                ev_txt = f" — *Evidencia:* `{issue['evidence']}`" if issue.get("evidence") else ""
                lines.append(f"- **{issue['title']}:** {issue['detail']}{ev_txt}")
            lines.append("")

    lines.extend(["", "## 4. Contraste Web de Mercado (Precios Referenciales y Fuentes)", ""])
    market_rows = [
        (row.get("provider_name") or row.get("proposal_id"), m)
        for row in table
        for m in (row.get("market_references") or [])
    ]
    if not market_rows:
        lines.append("No se registraron consultas de mercado adicionales en este expediente.")
    else:
        lines.extend(
            [
                "| Proveedor | Componente | Ofertado (USD) | Ref. Mercado (USD) | Brecha % | Modo | Fuentes Consultadas |",
                "|---|---|---:|---:|---:|---|---|",
            ]
        )
        for prov_name, m in market_rows:
            ref_val = m.get("market_reference_usd")
            prop_val = float(m.get("proposed_unit_price_usd") or 0)
            brecha_val = m.get("brecha_pct")
            if brecha_val is None and ref_val:
                brecha_val = ((prop_val - float(ref_val)) / float(ref_val)) * 100.0
            brecha_str = f"{float(brecha_val):+.1f}%" if brecha_val is not None else "N/D"
            ref_str = f"${float(ref_val):,.2f}" if ref_val is not None else "N/D"
            mode_str = m.get("source_mode") or ("cache" if m.get("from_cache") else "fallback")
            urls_str = ", ".join(
                f"[{s.get('title') or 'Fuente'}]({s['url']})"
                for s in (m.get("sources") or [])[:3]
                if s.get("url")
            ) or "Referencia local"
            lines.append(
                f"| {prov_name} | {m.get('component_label') or m.get('query')} | "
                f"${prop_val:,.2f} | {ref_str} | {brecha_str} | `{mode_str}` | {urls_str} |"
            )

    return "\n".join(lines)


def export_report_pdf(
    report: dict[str, Any],
    seal_data: dict[str, Any] | None = None,
) -> bytes:
    """Genera el Informe Ejecutivo en PDF listo para presentar y firmar."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        title="Informe de Factibilidad Financiera",
        subject=seal_data["pdf_marker"] if seal_data else "Informe Ejecutivo SIAE",
    )
    styles = getSampleStyleSheet()
    story: list[Any] = []

    proj = report["project"]
    rec = report.get("recommended")

    story.append(Paragraph("Informe Ejecutivo de Factibilidad Financiera", styles["Title"]))
    story.append(
        Paragraph(
            f"<b>Proyecto:</b> {proj['name']} | <b>Ubicación:</b> {proj['location']} | "
            f"<b>Tasa BCV:</b> Bs. {report['bcv_rate_usd_ves']}/USD | "
            f"<b>Estado:</b> {proj.get('status', 'En revisión del comité')}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 12))

    story.append(Paragraph("1. Propuesta Recomendada #1", styles["Heading2"]))
    if rec:
        story.append(
            Paragraph(
                f"<b>{rec['provider_name']}</b> ({rec['proposal_id']}) — "
                f"TCO Real: <b>${rec['tco_usd']:,.2f} USD</b> (Bs. {rec['tco_ves']:,.2f}) — "
                f"Puntaje: {rec['overall_score']:.1f}/100.<br/>{rec['dictamen_summary']}",
                styles["Normal"],
            )
        )
    else:
        story.append(
            Paragraph(
                "Ninguna propuesta superó los criterios de validación.",
                styles["Normal"],
            )
        )
    story.append(Spacer(1, 12))

    story.append(Paragraph("2. Tabla Comparativa (Declarado vs TCO Real)", styles["Heading2"]))
    table_data = [["#", "Proveedor", "Estado", "Declarado", "TCO USD", "TCO Bs."]]
    for row in report.get("comparative_table", []):
        table_data.append(
            [
                str(row["rank_position"]),
                row["provider_name"][:32],
                "VÁLIDA" if row["status"] == "valid" else "DESCARTADA",
                f"${row['declared_total_usd']:,.2f}",
                f"${row['tco_usd']:,.2f}",
                f"{row['tco_ves']:,.2f}",
            ]
        )

    pdf_table = Table(table_data, repeatRows=1)
    pdf_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F8FAFC")],
                ),
            ]
        )
    )
    story.append(pdf_table)
    story.append(Spacer(1, 12))

    verdicts = report.get("discard_verdicts", [])
    if verdicts:
        story.append(Paragraph("3. Dictamen de Descarte", styles["Heading2"]))
        for v in verdicts:
            reasons_txt = "<br/>".join(
                f"• <b>{escape(str(r['title']))}:</b> {escape(str(r['detail']))}"
                for r in v["reasons"]
            )
            story.append(
                Paragraph(
                    f"<b>{escape(str(v['provider_name']))}</b> ({escape(str(v['proposal_id']))})<br/>{reasons_txt}",
                    styles["Normal"],
                )
            )
            story.append(Spacer(1, 6))

    market_rows = [
        (row.get("provider_name") or row.get("proposal_id"), m)
        for row in report.get("comparative_table", [])
        for m in (row.get("market_references") or [])
    ]
    if market_rows:
        story.append(Spacer(1, 8))
        story.append(
            Paragraph(
                "4. Contraste Web de Mercado (Precios Referenciales y Fuentes)",
                styles["Heading2"],
            )
        )
        market_style = ParagraphStyle(
            "SiaeMarketRef",
            parent=styles["Normal"],
            fontSize=8,
            leading=11,
        )
        for prov_name, m in market_rows[:18]:
            ref_val = m.get("market_reference_usd")
            prop_val = float(m.get("proposed_unit_price_usd") or 0)
            brecha_val = m.get("brecha_pct")
            if brecha_val is None and ref_val:
                brecha_val = ((prop_val - float(ref_val)) / float(ref_val)) * 100.0
            brecha_str = f"{float(brecha_val):+.1f}%" if brecha_val is not None else "N/D"
            ref_str = f"${float(ref_val):,.2f}" if ref_val is not None else "N/D"
            mode_str = m.get("source_mode") or ("cache" if m.get("from_cache") else "fallback")
            urls_html = ", ".join(
                escape(str(s.get("url")))
                for s in (m.get("sources") or [])[:3]
                if s.get("url")
            )
            urls_line = f"<br/>Fuentes: {urls_html}" if urls_html else ""
            story.append(
                Paragraph(
                    f"• <b>{escape(str(prov_name))}</b> — {escape(str(m.get('component_label') or m.get('query')))}: "
                    f"Ofertado <b>${prop_val:,.2f}</b> vs Ref. <b>{ref_str}</b> "
                    f"(Brecha: <b>{brecha_str}</b>, Modo: {escape(str(mode_str))}){urls_line}",
                    market_style,
                )
            )
            story.append(Spacer(1, 3))

    story.append(Spacer(1, 18))
    story.append(Paragraph("5. Firmas de Revisión y Aprobación del Comité", styles["Heading2"]))
    sign_table = Table(
        [
            [
                "Evaluador Técnico-Financiero\n\n___________________________\nFirma y Fecha",
                "Presidencia / Comité Aprobador\n\n___________________________\nFirma y Fecha",
                "Auditoría / Control Interno\n\n___________________________\nFirma y Fecha",
            ]
        ],
        colWidths=[175, 175, 175],
    )
    sign_table.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ]
        )
    )
    story.append(sign_table)
    story.extend(_build_seal_flowables(seal_data, styles))

    doc.build(story)
    return buf.getvalue()


def export_adjudication_oficio_pdf(
    report: dict[str, Any],
    seal_data: dict[str, Any] | None = None,
    actor_name: str = "Comité de Adjudicación",
) -> bytes:
    """Genera el Oficio Oficial de Adjudicación institucional listo para firmar."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        title="Oficio Oficial de Adjudicación — SIAE",
        subject=seal_data["pdf_marker"] if seal_data else "Oficio de Adjudicación SIAE",
    )
    styles = getSampleStyleSheet()
    story: list[Any] = []

    proj = report.get("project") or {}
    rec = report.get("recommended")
    summary = report.get("summary") or {}
    verdicts = report.get("discard_verdicts") or []
    eval_id = str(report.get("evaluation_id") or "SIAE").upper()
    today_str = datetime.now(CARACAS_TZ).strftime("%d/%m/%Y")
    oficio_num = seal_data["seal_id"] if seal_data else f"SIAE-OFIC-{eval_id[:8]}"

    header_style = ParagraphStyle(
        "OficioHeader", parent=styles["Normal"], fontSize=9, leading=13, textColor=colors.HexColor("#334155")
    )
    body_style = ParagraphStyle(
        "OficioBody", parent=styles["Normal"], fontSize=10, leading=15, spaceAfter=8
    )

    story.append(Paragraph("SISTEMA INTELIGENTE DE AUDITORÍA Y EVALUACIÓN DE PROPUESTAS (SIAE)", header_style))
    story.append(Paragraph(f"<b>OFICIO N.° {oficio_num}</b> | Caracas, {today_str}", header_style))
    story.append(Spacer(1, 10))
    story.append(Paragraph("OFICIO OFICIAL DE ADJUDICACIÓN", styles["Title"]))
    story.append(Spacer(1, 8))

    story.append(
        Paragraph(
            f"<b>Proceso:</b> {proj.get('name', 'Evaluación de Propuestas')}<br/>"
            f"<b>Ubicación de Ejecución:</b> {proj.get('location', 'Caracas')}<br/>"
            f"<b>Tasa Oficial BCV Aplicada:</b> Bs. {float(report.get('bcv_rate_usd_ves') or 50):.2f} / USD<br/>"
            f"<b>Expediente:</b> {report.get('evaluation_id', '')} | <b>Estado:</b> {proj.get('status', 'En revisión del comité')}",
            body_style,
        )
    )
    story.append(Spacer(1, 6))

    story.append(Paragraph("CONSIDERANDO", styles["Heading2"]))
    story.append(
        Paragraph(
            f"Que mediante procedimiento de evaluación multimodal auditada se analizaron <b>{summary.get('total', 0)}</b> "
            f"propuestas recibidas en bóveda cifrada AES-256-GCM, resultando <b>{summary.get('valid_count', 0)}</b> "
            f"ofertas técnicamente válidas y <b>{summary.get('discarded_count', 0)}</b> propuestas descalificadas "
            f"conforme a las 7 validaciones deterministas de alcance, aritmética exacta, compatibilidad física/eléctrica, "
            f"precios de mercado y escudo anti-manipulación IA.",
            body_style,
        )
    )
    if verdicts:
        discard_names = ", ".join(str(v.get("provider_name") or v.get("proposal_id")) for v in verdicts[:6])
        story.append(
            Paragraph(
                f"Que quedaron formalmente desestimadas y documentadas en el expediente de auditoría las ofertas de: "
                f"<i>{discard_names}</i>.",
                body_style,
            )
        )

    story.append(Paragraph("RESUELVE", styles["Heading2"]))
    if rec:
        story.append(
            Paragraph(
                f"<b>PRIMERO:</b> Adjudicar el presente proceso de contratación a la empresa "
                f"<b>{rec['provider_name']}</b> (ID: {rec['proposal_id']}, RIF: {rec.get('provider_rif') or 'N/D'}), "
                f"por obtener el primer lugar técnico-financiero con un puntaje global de "
                f"<b>{float(rec.get('overall_score') or 0):.1f}/100</b> y un Costo Total Real Ajustado (TCO) de "
                f"<b>${float(rec['tco_usd']):,.2f} USD</b>, equivalentes a <b>Bs. {float(rec['tco_ves']):,.2f}</b> "
                f"a la tasa oficial del BCV.",
                body_style,
            )
        )
        story.append(
            Paragraph(
                f"<b>SEGUNDO:</b> Sustentar la presente resolución en el dictamen auditado: "
                f"<i>{rec.get('dictamen_summary', '')}</i>.",
                body_style,
            )
        )
    else:
        story.append(
            Paragraph(
                "<b>PRIMERO:</b> Declarar desierto el proceso por no existir ofertas válidas que superen las validaciones obligatorias.",
                body_style,
            )
        )

    story.append(
        Paragraph(
            f"<b>TERCERO:</b> Remítase copia certificada a la Unidad de Auditoría Interna y archívese bajo cadena inmutable SHA-256. "
            f"Emitido por: <b>{actor_name}</b>.",
            body_style,
        )
    )
    story.append(Spacer(1, 16))

    sign_table = Table(
        [
            [
                "Presidencia del Comité\n\n___________________________\nFirma y Sello",
                "Consultoría Jurídica\n\n___________________________\nFirma y Sello",
                "Auditoría Interna\n\n___________________________\nFirma y Sello",
            ]
        ],
        colWidths=[175, 175, 175],
    )
    sign_table.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ]
        )
    )
    story.append(sign_table)
    story.extend(_build_seal_flowables(seal_data, styles))

    doc.build(story)
    return buf.getvalue()


def export_report_xlsx(report: dict[str, Any]) -> bytes:
    """Genera libro Excel (.xlsx) con 3 hojas para revisión del comité."""
    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    # Hoja 1: Resumen Ejecutivo
    ws_res = wb.active
    ws_res.title = "Resumen Ejecutivo"
    proj = report["project"]
    rec = report.get("recommended")
    summary_rows = [
        ("Campo", "Valor"),
        ("Proyecto", proj["name"]),
        ("Ubicación", proj["location"]),
        ("Estado", proj.get("status", "En revisión del comité")),
        ("Tasa Oficial BCV (Bs./USD)", report["bcv_rate_usd_ves"]),
        ("Propuestas Evaluadas", report["summary"]["total"]),
        ("Válidas", report["summary"]["valid_count"]),
        ("Descartadas", report["summary"]["discarded_count"]),
        (
            "Propuesta Recomendada #1",
            rec["provider_name"] if rec else "Ninguna válida",
        ),
        ("TCO Recomendada (USD)", rec["tco_usd"] if rec else 0),
        ("TCO Recomendada (Bs.)", rec["tco_ves"] if rec else 0),
    ]
    for r_idx, (k, v) in enumerate(summary_rows, start=1):
        ws_res.cell(row=r_idx, column=1, value=k)
        ws_res.cell(row=r_idx, column=2, value=v)
        if r_idx == 1:
            for col in (1, 2):
                ws_res.cell(row=1, column=col).fill = header_fill
                ws_res.cell(row=1, column=col).font = header_font
    ws_res.column_dimensions["A"].width = 32
    ws_res.column_dimensions["B"].width = 48

    # Hoja 2: Tabla Comparativa TCO
    ws_cmp = wb.create_sheet("Tabla Comparativa TCO")
    headers = [
        "Puesto",
        "ID Propuesta",
        "Proveedor",
        "RIF",
        "Ciudad",
        "Estado",
        "Moneda Orig.",
        "Declarado (USD)",
        "Equipos (USD)",
        "Flete (USD)",
        "Instalación (USD)",
        "Recargos Ocultos (USD)",
        "Impuestos (USD)",
        "TCO Real (USD)",
        "TCO Real (Bs.)",
        "Puntaje Global",
    ]
    ws_cmp.append(headers)
    for col in range(1, len(headers) + 1):
        cell = ws_cmp.cell(row=1, column=col)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for row in report.get("comparative_table", []):
        ws_cmp.append(
            [
                row["rank_position"],
                row["proposal_id"],
                row["provider_name"],
                row.get("provider_rif", ""),
                row.get("provider_city", ""),
                "VÁLIDA" if row["status"] == "valid" else "DESCARTADA",
                row.get("currency_original", "USD"),
                row["declared_total_usd"],
                row["validated_subtotal_usd"],
                row["shipping_freight_usd"],
                row["installation_usd"],
                row["hidden_surcharges_usd"],
                row["taxes_usd"],
                row["tco_usd"],
                row["tco_ves"],
                row["overall_score"] if row["status"] == "valid" else 0,
            ]
        )
    for col_letter in ("B", "C"):
        ws_cmp.column_dimensions[col_letter].width = 34

    # Hoja 3: Dictamen de Descarte
    ws_disc = wb.create_sheet("Dictamen de Descarte")
    ws_disc.append(["Puesto", "ID Propuesta", "Proveedor", "Causa", "Detalle", "Evidencia"])
    for col in range(1, 7):
        cell = ws_disc.cell(row=1, column=col)
        cell.fill = header_fill
        cell.font = header_font
    for v in report.get("discard_verdicts", []):
        for r in v["reasons"]:
            ws_disc.append(
                [
                    v["rank_position"],
                    v["proposal_id"],
                    v["provider_name"],
                    r["title"],
                    r["detail"],
                    r.get("evidence", ""),
                ]
            )
    ws_disc.column_dimensions["B"].width = 34
    ws_disc.column_dimensions["C"].width = 28
    ws_disc.column_dimensions["D"].width = 32
    ws_disc.column_dimensions["E"].width = 52

    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def export_report_csv(report: dict[str, Any]) -> bytes:
    """Genera tabla comparativa en CSV UTF-8 con BOM."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "puesto",
            "proposal_id",
            "proveedor",
            "rif",
            "ciudad",
            "estado",
            "declarado_usd",
            "flete_usd",
            "instalacion_usd",
            "recargos_ocultos_usd",
            "impuestos_usd",
            "tco_usd",
            "tco_ves",
            "puntaje_global",
            "dictamen",
        ]
    )
    for row in report.get("comparative_table", []):
        writer.writerow(
            [
                row["rank_position"],
                row["proposal_id"],
                row["provider_name"],
                row.get("provider_rif", ""),
                row.get("provider_city", ""),
                row["status"],
                f"{row['declared_total_usd']:.2f}",
                f"{row['shipping_freight_usd']:.2f}",
                f"{row['installation_usd']:.2f}",
                f"{row['hidden_surcharges_usd']:.2f}",
                f"{row['taxes_usd']:.2f}",
                f"{row['tco_usd']:.2f}",
                f"{row['tco_ves']:.2f}",
                f"{row['overall_score']:.2f}",
                row["dictamen_summary"],
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")
