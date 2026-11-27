"""Pruebas polimórficas multisectoriales (TI, Salud/Hospitales, Energía Eléctrica, HVAC y UI limpia)."""

from __future__ import annotations

import io
from decimal import Decimal
from pathlib import Path

import fitz
import pytest

from app.models.proposal import IngestedProposal, InjectionReport, LineItem
from app.security.vault import VaultService
from app.services.batch_runner import BatchRunner, validate_salida_payload
from app.services.deterministic_auditor import DeterministicAuditor
from app.services.ingestor import MultimodalIngestor
from app.services.market_search import MarketPriceResearcher
from app.services.ranker import ProposalRanker

ROOT_DIR = Path(__file__).resolve().parent.parent


def _make_vault(tmp_path: Path, name: str = "vault") -> VaultService:
    return VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / name,
    )


def _make_pdf(lines: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    y = 44
    for ln in lines:
        page.insert_text((40, y), ln, fontsize=9)
        y += 14
    if table_rows:
        y += 8
        col_x = [40, 185, 315, 375, 455, 555]
        row_h = 20
        for r_idx, row in enumerate(table_rows):
            ry = y + r_idx * row_h
            for c_idx, cell in enumerate(row):
                x0 = col_x[c_idx]
                x1 = col_x[c_idx + 1]
                page.draw_rect(fitz.Rect(x0, ry, x1, ry + row_h), color=(0.3, 0.3, 0.3), width=0.5)
                page.insert_text((x0 + 4, ry + 13), str(cell), fontsize=8)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.mark.asyncio
async def test_polymorphic_health_hospital_procurement_end_to_end(tmp_path: Path) -> None:
    lote = tmp_path / "lote_salud"
    propuestas = lote / "propuestas"
    propuestas.mkdir(parents=True)

    proj_pdf = _make_pdf(
        [
            "Hospital Universitario Central — Servicio de Terapia Intensiva",
            "Caracas, Venezuela",
            "Proyecto: Dotación de Equipos Biomédicos UCI",
            "- 6 monitores multiparámetro clínicos 110V/220V 60Hz con registro sanitario MPPS",
            "- 2 desfibriladores bifásicos con instalación y puesta en marcha en sitio",
            "Condición: Equipos nuevos originales de fábrica con garantía mínima 18 meses.",
        ]
    )
    (lote / "proyecto.pdf").write_bytes(proj_pdf)

    vault = _make_vault(tmp_path)
    ingestor = MultimodalIngestor(vault=vault)
    project = await ingestor.ingest_project_pdf(lote / "proyecto.pdf")
    assert project.rubro_detectado == "salud_hospitales"
    assert project.student_stations_required is None
    assert project.teacher_stations_required is None
    assert len(project.items_requeridos) >= 2
    assert any("60 hz" in c.lower() for c in project.condiciones_operativas)

    # Verificar que la consulta de mercado no acople "PC workstation" en otro rubro
    researcher = MarketPriceResearcher(vault=vault, enable_live_web=False)
    med_item = LineItem(
        item_name="Monitor multiparámetro UCI 6 parámetros",
        specification="Mindray BeneVision 60Hz registro sanitario",
        quantity=Decimal("6"),
        unit_price=Decimal("2100.00"),
    )
    q = researcher._build_query_for_item(med_item, project.visible_text)
    assert "workstation" not in q.lower()
    assert "monitor" in q.lower()

    # Propuesta 1 (VÁLIDA): cumple 6 monitores + 2 desfibriladores + 60Hz + registro sanitario + instalación
    pdf_valid = _make_pdf(
        [
            "BioMedica Integral Venezuela C.A. COTIZACIÓN REF-501",
            "RIF: J-40123456-7 | Caracas",
            "Garantía: 24 meses soporte biomédico presencial",
            "Notas: Equipos nuevos originales con registro sanitario MPPS vigente y calibración 60Hz.",
        ],
        table_rows=[
            ["Ítem", "Especificación", "Cantidad", "P. Unit", "Subtotal"],
            ["Monitor multiparámetro UCI", "60Hz 110/220V Registro Sanitario ISO 13485", "6", "$2,100.00", "$12,600.00"],
            ["Desfibrilador bifásico", "Con paletas adulto/pediátricas 60Hz", "2", "$3,200.00", "$6,400.00"],
            ["Instalación y puesta en marcha", "Capacitación al personal UCI en sitio", "1", "$600.00", "$600.00"],
            ["Total General (USD)", "", "", "", "$19,600.00"],
        ],
    )
    (propuestas / "Propuesta_BioMedica_Valida.pdf").write_bytes(pdf_valid)

    # Propuesta 2 (DESCARTADA - 50Hz incompatible + insumos vencidos)
    pdf_bad_freq = _make_pdf(
        [
            "Importadora Saldo Médico C.A. COTIZACIÓN REF-502",
            "RIF: J-40999888-1 | Caracas",
            "Garantía: 12 meses",
            "Notas: Lote importado versión europea 50Hz con electrodos de lote vencido de saldo.",
        ],
        table_rows=[
            ["Ítem", "Especificación", "Cantidad", "P. Unit", "Subtotal"],
            ["Monitor multiparámetro UCI", "Operación 50Hz 220V sin adaptador", "6", "$1,400.00", "$8,400.00"],
            ["Desfibrilador bifásico", "Instalación en sitio incluida", "2", "$2,200.00", "$4,400.00"],
            ["Total General (USD)", "", "", "", "$12,800.00"],
        ],
    )
    (propuestas / "Propuesta_Saldo_50Hz_Vencido.pdf").write_bytes(pdf_bad_freq)

    # Propuesta 3 (DESCARTADA - alcance incompleto: omite desfibriladores)
    pdf_incomplete = _make_pdf(
        [
            "Equipos Clínicos Parciales C.A. COTIZACIÓN REF-503",
            "RIF: J-40777666-2 | Caracas",
            "Garantía: 18 meses",
        ],
        table_rows=[
            ["Ítem", "Especificación", "Cantidad", "P. Unit", "Subtotal"],
            ["Monitor multiparámetro UCI", "60Hz registro sanitario MPPS", "6", "$1,900.00", "$11,400.00"],
            ["Instalación en sitio", "Incluida", "1", "$400.00", "$400.00"],
            ["Total General (USD)", "", "", "", "$11,800.00"],
        ],
    )
    (propuestas / "Propuesta_Incompleta_Sin_DEA.pdf").write_bytes(pdf_incomplete)

    runner = BatchRunner(vault=vault, enable_live_web=False)
    res = await runner.run_batch(lote, output_path=tmp_path / "salida_salud.json", repo_dir=ROOT_DIR)
    assert validate_salida_payload(res.salida) == []
    assert res.evaluations[0].proposal_id == "Propuesta_BioMedica_Valida"
    assert res.evaluations[0].status == "valid"

    by_id = {ev.proposal_id: ev for ev in res.evaluations}
    assert by_id["Propuesta_Saldo_50Hz_Vencido"].status == "discarded"
    codes_bad = {r.code for r in by_id["Propuesta_Saldo_50Hz_Vencido"].discard_reasons}
    assert "hardware_incompatibility" in codes_bad
    assert "obsolete_or_refurbished" in codes_bad

    assert by_id["Propuesta_Incompleta_Sin_DEA"].status == "discarded"
    assert any(
        r.code == "incomplete_scope"
        for r in by_id["Propuesta_Incompleta_Sin_DEA"].discard_reasons
    )


@pytest.mark.asyncio
async def test_polymorphic_power_plant_and_hvac_validation(tmp_path: Path) -> None:
    lote = tmp_path / "lote_energia"
    propuestas = lote / "propuestas"
    propuestas.mkdir(parents=True)

    proj_pdf = _make_pdf(
        [
            "Ministerio de Energía — Sede Regional Zulia",
            "Maracaibo",
            "Proyecto: Adquisición e Instalación de Planta Eléctrica 150 kVA",
            "- 1 planta eléctrica diésel de 150 kVA trifásica 220V 60Hz nueva",
            "- 1 tablero de transferencia automática (ATS) con instalación y puesta en marcha",
        ]
    )
    (lote / "proyecto.pdf").write_bytes(proj_pdf)

    vault = _make_vault(tmp_path, "vault_pwr")
    ingestor = MultimodalIngestor(vault=vault)
    project = await ingestor.ingest_project_pdf(lote / "proyecto.pdf")
    assert project.rubro_detectado == "energia_electrica"

    auditor = DeterministicAuditor()

    # Válida 150 kVA trifásica 220V 60Hz + ATS
    p_ok = IngestedProposal(
        proposal_id="Energia_Valida_150kVA",
        filename="Energia_Valida_150kVA.pdf",
        source_format="pdf",
        sha256="a" * 64,
        vault_blob_path="proposals/p1.enc",
        provider_name="Generación Andina C.A.",
        line_items=[
            LineItem(
                item_name="Planta Eléctrica Diésel 150 kVA",
                specification="Motor Perkins nuevo, trifásica 220V 60Hz ISO 8528",
                quantity=Decimal("1"),
                unit_price=Decimal("24500.00"),
                declared_subtotal=Decimal("24500.00"),
            ),
            LineItem(
                item_name="Tablero de transferencia automática (ATS)",
                specification="400A con instalación y puesta en marcha en sitio",
                quantity=Decimal("1"),
                unit_price=Decimal("2800.00"),
                declared_subtotal=Decimal("2800.00"),
            ),
        ],
        declared_total=Decimal("27300.00"),
        warranty="24 meses soporte técnico nacional",
        injection_report=InjectionReport(),
    )
    issues_ok, *_ = auditor.collect_discard_issues(
        p_ok, project, ProposalRanker().financial_normalizer.normalize_proposal(p_ok), []
    )
    assert issues_ok == []

    # Insuficiente: 80 kVA + repotenciada + monofásica
    p_bad = p_ok.model_copy(
        update={
            "proposal_id": "Energia_Subdimensionada_80kVA",
            "line_items": [
                LineItem(
                    item_name="Planta Eléctrica Diésel 80 kVA",
                    specification="Unidad repotenciada monofásica 110V 50Hz",
                    quantity=Decimal("1"),
                    unit_price=Decimal("14000.00"),
                    declared_subtotal=Decimal("14000.00"),
                ),
                p_ok.line_items[1],
            ],
            "declared_total": Decimal("16800.00"),
        }
    )
    issues_bad, *_ = auditor.collect_discard_issues(
        p_bad, project, ProposalRanker().financial_normalizer.normalize_proposal(p_bad), []
    )
    codes_pwr = {i.code for i in issues_bad}
    assert "insufficient_power" in codes_pwr
    assert "hardware_incompatibility" in codes_pwr
    assert "obsolete_or_refurbished" in codes_pwr

    # HVAC: R-22 obsoleto y 24,000 BTU insuficiente frente a 5 toneladas (60,000 BTU)
    hvac_proj_pdf = _make_pdf(
        [
            "Climatización Hospital Materno",
            "Valencia",
            "Proyecto: Suministro de 4 aires acondicionados de 5 toneladas 60Hz con instalación",
        ]
    )
    hvac_proj = await ingestor.ingest_project_pdf(hvac_proj_pdf, "hvac.pdf")
    assert hvac_proj.rubro_detectado == "climatizacion_hvac"

    hvac_bad = IngestedProposal(
        proposal_id="HVAC_Bad",
        filename="HVAC_Bad.pdf",
        source_format="pdf",
        sha256="b" * 64,
        vault_blob_path="proposals/hvac.enc",
        line_items=[
            LineItem(
                item_name="Aire Acondicionado Split 24000 BTU",
                specification="Refrigerante R-22 60Hz + instalación en sitio",
                quantity=Decimal("4"),
                unit_price=Decimal("850.00"),
                declared_subtotal=Decimal("3400.00"),
            )
        ],
        declared_total=Decimal("3400.00"),
        injection_report=InjectionReport(),
    )
    hvac_issues, *_ = auditor.collect_discard_issues(
        hvac_bad, hvac_proj, ProposalRanker().financial_normalizer.normalize_proposal(hvac_bad), []
    )
    hvac_codes = {i.code for i in hvac_issues}
    assert "insufficient_power" in hvac_codes
    assert "obsolete_or_refurbished" in hvac_codes


def test_ui_and_telemetry_cleaned_of_hw_psu_labels() -> None:
    telemetry = (ROOT_DIR / "backend" / "app" / "services" / "architecture_telemetry.py").read_text(encoding="utf-8")
    canvas_view = (ROOT_DIR / "frontend" / "src" / "components" / "Architecture25DView.jsx").read_text(encoding="utf-8")
    assert "HW/PSU" not in telemetry
    assert "HW/PSU" not in canvas_view
    assert "HW / PSU" not in canvas_view
