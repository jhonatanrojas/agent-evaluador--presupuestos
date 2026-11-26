"""Exportador ejecutivo para Comité: PDF con firmas, Excel (.xlsx), CSV y Markdown."""

from __future__ import annotations

import csv
import io
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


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

    return "\n".join(lines)


def export_report_pdf(report: dict[str, Any]) -> bytes:
    """Genera el Informe Ejecutivo en PDF listo para presentar y firmar."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter, title="Informe de Factibilidad Financiera"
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
                f"• <b>{r['title']}:</b> {r['detail']}" for r in v["reasons"]
            )
            story.append(
                Paragraph(
                    f"<b>{v['provider_name']}</b> ({v['proposal_id']})<br/>{reasons_txt}",
                    styles["Normal"],
                )
            )
            story.append(Spacer(1, 6))

    story.append(Spacer(1, 18))
    story.append(Paragraph("4. Firmas de Revisión y Aprobación del Comité", styles["Heading2"]))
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
