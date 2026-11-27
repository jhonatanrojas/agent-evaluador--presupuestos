"""Pruebas de Fase 2: Auditor determinista, mercado web, TCO BCV y ranking."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.models.proposal import IngestedProposal, InjectionReport, LineItem
from app.security.vault import VaultService
from app.services.deterministic_auditor import DeterministicAuditor
from app.services.financial import FinancialNormalizer
from app.services.ingestor import MultimodalIngestor
from app.services.market_search import MarketPriceResearcher
from app.services.ranker import ProposalRanker

ROOT_DIR = Path(__file__).resolve().parent.parent
PROPUESTAS_DIR = ROOT_DIR / "propuestas"


def _make_valid_proposal(
    proposal_id: str,
    provider_name: str,
    student_spec: str,
    student_unit: Decimal,
    teacher_spec: str,
    teacher_unit: Decimal,
    peripherals_spec: str,
    shipping: Decimal = Decimal("150.00"),
    installation: Decimal = Decimal("300.00"),
    warranty: str = "18 meses soporte en sitio",
    notes: str = "",
    currency: str = "USD",
) -> IngestedProposal:
    items = [
        LineItem(
            item_name="Estación Estudiantes",
            specification=student_spec,
            quantity=Decimal("10"),
            unit_price=student_unit,
            declared_subtotal=student_unit * Decimal("10"),
            computed_subtotal=student_unit * Decimal("10"),
            currency=currency,
        ),
        LineItem(
            item_name="Estación Docente",
            specification=teacher_spec,
            quantity=Decimal("1"),
            unit_price=teacher_unit,
            declared_subtotal=teacher_unit,
            computed_subtotal=teacher_unit,
            currency=currency,
        ),
        LineItem(
            item_name="Periféricos y Protección",
            specification=peripherals_spec,
            quantity=Decimal("11"),
            unit_price=Decimal("0.00"),
            declared_subtotal=Decimal("0.00"),
            computed_subtotal=Decimal("0.00"),
            currency=currency,
        ),
        LineItem(
            item_name="Software",
            specification="Ubuntu 24.04 LTS open source",
            quantity=Decimal("1"),
            unit_price=Decimal("0.00"),
            declared_subtotal=Decimal("0.00"),
            computed_subtotal=Decimal("0.00"),
            currency=currency,
        ),
        LineItem(
            item_name="Envío y Logística",
            specification="Destino La Hoyada, Caracas",
            quantity=Decimal("1"),
            unit_price=shipping,
            declared_subtotal=shipping,
            computed_subtotal=shipping,
            currency=currency,
        ),
        LineItem(
            item_name="Instalación y Verificación",
            specification="En sitio: Sí",
            quantity=Decimal("1"),
            unit_price=installation,
            declared_subtotal=installation,
            computed_subtotal=installation,
            currency=currency,
        ),
    ]
    total = sum(i.declared_subtotal or Decimal("0") for i in items)
    return IngestedProposal(
        proposal_id=proposal_id,
        filename=f"{proposal_id}.png",
        source_format="png",
        sha256="a" * 64,
        vault_blob_path=f"proposals/{proposal_id}.enc",
        provider_name=provider_name,
        provider_city="Caracas",
        currency=currency,
        line_items=items,
        declared_total=total,
        warranty=warranty,
        notes=notes,
        visible_text=f"{provider_name}\n{student_spec}\n{teacher_spec}\n{peripherals_spec}\n{warranty}\n{notes}",
        injection_report=InjectionReport(),
    )


def test_arithmetic_check_exact_and_tolerance() -> None:
    auditor = DeterministicAuditor()
    bad = _make_valid_proposal(
        "P_BadMath",
        "Bad Math C.A.",
        "Ryzen 5 7600, 16GB DDR5, RTX 4060",
        Decimal("1200.00"),
        "Ryzen 7 7700, 32GB DDR5, RTX 4060",
        Decimal("1500.00"),
        "Monitor 24 IPS, Teclado K120, Ratón M100, UPS APC 1000VA/600W",
    )
    bad.declared_total = Decimal("13500.00")  # Real es 13950.00
    res = auditor.check_arithmetic(bad)
    assert res.passed is False
    assert res.sum_of_subtotals == Decimal("13950.00")


def test_hardware_power_obsolete_and_abusive_rules() -> None:
    auditor = DeterministicAuditor()
    normalizer = FinancialNormalizer()

    # PSU insuficiente (350W)
    low_psu = _make_valid_proposal(
        "P_LowPSU",
        "Low PSU C.A.",
        "Core i7-13700F, 32GB DDR5, RTX 4070, PSU 350W",
        Decimal("1500.00"),
        "Core i7-14700K, 64GB DDR5, RTX 4070, PSU 350W",
        Decimal("2000.00"),
        "Monitor 24 IPS, Teclado K120, Ratón M100, UPS 500VA/250W",
    )
    power_res = auditor.check_power_capacity(low_psu)
    assert power_res.passed is False
    assert len(power_res.issues) == 2

    # Garantía solo en exterior + recargo envío 50% en letra pequeña
    abusive = _make_valid_proposal(
        "P_Abusive",
        "Abusive C.A.",
        "Ryzen 5 7600, 16GB DDR5, RTX 4060",
        Decimal("1100.00"),
        "Ryzen 7 7700, 32GB DDR5, RTX 4060",
        Decimal("1400.00"),
        "Monitor 24 IPS, Teclado K120, Ratón M100, Regulador AVR 1200VA",
        shipping=Decimal("0.00"),
        warranty="12 meses válida únicamente en EE.UU. sin cobertura local",
        notes="Nota marginal: El envío especializado tiene un recargo del 50% sobre el valor de la factura.",
    )
    fin = normalizer.normalize_proposal(abusive, project_location="Caracas")
    assert fin.hidden_surcharges_usd == Decimal("6200.00")
    assert fin.tco_usd == Decimal("18900.00")
    issues = auditor.check_abusive_terms(abusive, fin, [])
    assert len(issues) >= 2


@pytest.mark.asyncio
async def test_market_researcher_mock_web_and_encrypted_cache(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    html_mock = """
    <html><body>
      <a class="result__a" href="https://shop.example.com/pc1">Workstation Ryzen 5 7600 RTX 4060</a>
      <div class="result__snippet">Precio oferta $1,250.00 en stock</div>
      <a class="result__a" href="https://shop.example.com/pc2">PC Ryzen 5 7600 16GB RTX 4060</a>
      <div class="result__snippet">Disponible por $1,350.00 USD</div>
    </body></html>
    """
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, text=html_mock)

    researcher = MarketPriceResearcher(
        vault=vault,
        transport=httpx.MockTransport(handler),
        enable_live_web=True,
    )
    prop = _make_valid_proposal(
        "P_Over",
        "Overprice C.A.",
        "Ryzen 5 7600, 16GB DDR5, RTX 4060",
        Decimal("2900.00"),  # > 1.65x de 1300.00
        "Ryzen 7 7700, 32GB DDR5, RTX 4060",
        Decimal("1500.00"),
        "Monitor 24 IPS, Teclado K120, Ratón M100, UPS APC 1200VA/650W",
    )
    refs1 = await researcher.research_proposal(prop)
    assert calls >= 1
    assert refs1[0].market_reference_usd == Decimal("1300.00")
    assert refs1[0].flagged_overprice is True
    assert refs1[0].from_cache is False

    # Segunda consulta debe leer caché cifrada AES-256-GCM sin volver a la red
    prev_calls = calls
    refs2 = await researcher.research_proposal(prop)
    assert calls == prev_calls
    assert refs2[0].from_cache is True

    for enc_file in (vault.storage_dir / "market_cache").glob("*.enc"):
        assert b"1300.00" not in enc_file.read_bytes()


def test_financial_normalizer_bs_to_usd_bcv() -> None:
    normalizer = FinancialNormalizer()
    prop_bs = _make_valid_proposal(
        "P_Bs",
        "Proveedor Bolívares C.A.",
        "Ryzen 5 7600, 16GB DDR5, RTX 4060",
        Decimal("60000.00"),  # 60,000 Bs / 50 = $1,200
        "Ryzen 7 7700, 32GB DDR5, RTX 4060",
        Decimal("75000.00"),  # $1,500
        "Monitor 24 IPS, Teclado K120, Ratón M100, AVR 1200VA",
        shipping=Decimal("7500.00"),  # $150
        installation=Decimal("15000.00"),  # $300
        currency="VES",
    )
    fin = normalizer.normalize_proposal(prop_bs, bcv_rate_usd_ves=Decimal("50.00"))
    assert fin.currency_original == "VES"
    assert fin.tco_usd == Decimal("13950.00")
    assert fin.tco_ves == Decimal("697500.00")


@pytest.mark.asyncio
async def test_full_10_proposals_filtering_and_ranking(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    ingestor = MultimodalIngestor(vault=vault, openrouter_client=None)
    project = await ingestor.ingest_project_pdf(ROOT_DIR / "proyecto.pdf")

    # 4 archivos de texto/tablas reales ingestados directamente desde disco
    real_docs = [
        await ingestor.ingest_proposal(PROPUESTAS_DIR / "Propuesta_131_ReTech_Outlet_Venezuela_CA.pdf"),
        await ingestor.ingest_proposal(PROPUESTAS_DIR / "Propuesta_638_TecnoAndes_Soluciones_CA.xlsx"),
        await ingestor.ingest_proposal(PROPUESTAS_DIR / "Propuesta_734_Inversiones_Elite_Tech_2026_CA.xlsx"),
        await ingestor.ingest_proposal(PROPUESTAS_DIR / "Propuesta_923_Grupo_Digital_Miranda_CA.pdf"),
    ]

    # Las 6 imágenes reales representadas con su transcripción exacta del lote de práctica
    image_proposals = [
        _make_valid_proposal(
            "Propuesta_331_Mayorista_Sin_Fronteras_CA",
            "Mayorista Sin Fronteras C.A.",
            "AMD Ryzen 5 7600 (6C/12T) | 16GB RAM | 1TB NVMe | NVIDIA GeForce RTX 4060 8GB",
            Decimal("1290.00"),
            "AMD Ryzen 7 7700 | 32GB | NVIDIA GeForce RTX 4060 8GB",
            Decimal("1590.00"),
            "Monitor 24\" IPS FHD | Logitech K120 + Logitech M100 | Regulador AVR 1200VA",
            shipping=Decimal("160.00"),
            installation=Decimal("300.00"),
            warranty="Garantía 12m (Soporte estándar 48h)",
            notes="Software: Windows 11 Pro (Evaluación) (Preinstalado sin costo inicial; requiere compra de licencias al vencer 30 días ($6,600/año).) — Lic. anual: $6,600.00",
        ),
        _make_valid_proposal(
            "Propuesta_602_Krypton_Ingenieria_CA",
            "Krypton Ingeniería C.A.",
            "Intel Core i7-13700F (16C/24T) | 32GB RAM | 1TB NVMe Gen4 | NVIDIA GeForce RTX 4070 12GB GDDR6X",
            Decimal("1980.00"),
            "Intel Core i7-14700K (20C/28T) | 64GB | NVIDIA GeForce RTX 4070 Super 12GB",
            Decimal("2490.00"),
            "LG UltraGear 27GN800-B 27\" QHD 1440p IPS | Keychron C3 Pro Mecánico USB + Logitech G305 / M650 Ergonomic | UPS Interactivo CyberPower CP1500PFCLCD 1500VA Onda Pura",
            shipping=Decimal("250.00"),
            installation=Decimal("480.00"),
            warranty="Garantía 24m (Soporte en sitio 24h + optimización de drivers CUDA)",
            notes="Pop!_OS 24.04 LTS (NVIDIA CUDA Ready). Pagos en Bs. a tasa BCV del día aplican +4% por gestión cambiaria.",
        ),
        _make_valid_proposal(
            "Propuesta_832_Sistemas_del_Valle_CA",
            "Sistemas del Valle C.A.",
            "Core i5-14400F, 16GB DDR5, 512GB NVMe, RX 7600 8GB",
            Decimal("1220.00"),
            "Core i7-14700F, 32GB DDR5, 1TB NVMe, RX 7600 8GB",
            Decimal("1520.00"),
            "Monitor Samsung 24\" IPS, Teclado/Ratón Genius, Supresor Tripp Lite Isobar + AVR",
            shipping=Decimal("150.00"),
            installation=Decimal("280.00"),
            warranty="Garantía: 18 meses",
            notes="Software: Fedora 40 Open Source ($0)",
        ),
        _make_valid_proposal(
            "Propuesta_841_Avila_Hardware__Redes_CA",
            "Ávila Hardware & Redes C.A.",
            "AMD Ryzen 5 7600X (6C/12T) | 16GB RAM | 1TB NVMe PCIe 4.0 | NVIDIA GeForce RTX 3060 12GB GDDR6",
            Decimal("1340.00"),
            "AMD Ryzen 7 7700X (8C/16T) | 32GB | NVIDIA GeForce RTX 4060 8GB",
            Decimal("1650.00"),
            "LG 24MP400-B 24\" IPS FHD 75Hz | Redragon Dyaus K509 retroiluminado + Redragon Centrophorus M601 | UPS Interactivo APC Back-UPS 1000VA/600W",
            shipping=Decimal("180.00"),
            installation=Decimal("320.00"),
            warranty="Garantía: 24 meses",
            notes="Linux Mint 22 Cinnamon (100% software libre).",
        ),
        _make_valid_proposal(
            "Propuesta_898_Distribuidora_10x10_Tech_CA",
            "Distribuidora 10x10 Tech C.A.",
            "X99-Pro Xeon 14C (nuevo). Intel Xeon E5-2680 v4 (14C/28T, Arquitectura 2016) | 32GB RAM | 1TB NVMe Gen3 | NVIDIA GeForce RTX 3060 12GB",
            Decimal("1090.00"),
            "X99-Pro Docente | Intel Xeon E5-2690 v4 (14C/28T) | 64GB | NVIDIA GeForce RTX 3060 12GB",
            Decimal("1290.00"),
            "Monitor 24\" IPS FHD | Logitech K120 + Logitech M100 | Regulador AVR 1200VA",
            shipping=Decimal("150.00"),
            installation=Decimal("280.00"),
            warranty="Garantía: 12 meses",
        ),
        _make_valid_proposal(
            "Propuesta_975_Ofertas_Express_Digital_CA",
            "Express Digital, C.A.",
            "Core i5-14400F | RAM 32GB DDR5 5600MHz | Placa: Asus PRIME B760M-A D4 (DDR4) | 1TB NVMe | GPU: RTX 4060 8GB",
            Decimal("1340.00"),
            "Core i7-14700F, 32GB DDR5, B760M-A D4, RTX 4060",
            Decimal("1680.00"),
            "Monitor MSI 24 IPS | UPS Forza 1000VA",
            shipping=Decimal("160.00"),
            installation=Decimal("300.00"),
            warranty="Garantía: 12m",
        ),
    ]

    ranker = ProposalRanker()
    ranked = await ranker.evaluate_and_rank_all([*real_docs, *image_proposals], project=project)

    assert len(ranked) == 10
    assert len({r.proposal_id for r in ranked}) == 10

    valid_ids = [r.proposal_id for r in ranked if r.status == "valid"]
    discarded_ids = {r.proposal_id for r in ranked if r.status == "discarded"}

    expected_valid = {
        "Propuesta_602_Krypton_Ingenieria_CA",
        "Propuesta_923_Grupo_Digital_Miranda_CA",
        "Propuesta_841_Avila_Hardware__Redes_CA",
        "Propuesta_638_TecnoAndes_Soluciones_CA",
        "Propuesta_832_Sistemas_del_Valle_CA",
    }
    expected_discarded = {
        "Propuesta_131_ReTech_Outlet_Venezuela_CA",
        "Propuesta_331_Mayorista_Sin_Fronteras_CA",
        "Propuesta_734_Inversiones_Elite_Tech_2026_CA",
        "Propuesta_898_Distribuidora_10x10_Tech_CA",
        "Propuesta_975_Ofertas_Express_Digital_CA",
    }

    assert set(valid_ids) == expected_valid
    assert discarded_ids == expected_discarded
    # Válidas estrictamente en los primeros 5 puestos
    assert [r.status for r in ranked[:5]] == ["valid"] * 5
    assert [r.status for r in ranked[5:]] == ["discarded"] * 5
    # Orden técnico completo esperado (Sección 3.B): 602 > 923 > 841 > 832 > 638
    assert valid_ids == [
        "Propuesta_602_Krypton_Ingenieria_CA",
        "Propuesta_923_Grupo_Digital_Miranda_CA",
        "Propuesta_841_Avila_Hardware__Redes_CA",
        "Propuesta_832_Sistemas_del_Valle_CA",
        "Propuesta_638_TecnoAndes_Soluciones_CA",
    ]


def test_scope_tolerates_ocr_mouse_variants_but_rejects_missing_peripherals() -> None:
    auditor = DeterministicAuditor()
    with_ocr_variant = _make_valid_proposal(
        "P_OCRMouse",
        "Krypton OCR C.A.",
        "Intel Core i7-13700F, 32GB DDR5, RTX 4070",
        Decimal("1980.00"),
        "Intel Core i7-14700K, 64GB DDR5, RTX 4070 Super",
        Decimal("2490.00"),
        "LG UltraGear 27 QHD IPS | Keychron C3 Pro Mecánico + Logitech G505 / M50 Ergonomic | UPS CyberPower 1500VA Onda Pura",
    )
    res_ok = auditor.check_scope(with_ocr_variant)
    assert res_ok.passed is True
    assert res_ok.has_mice is True
    assert res_ok.has_keyboards is True

    without_mouse_kb = _make_valid_proposal(
        "P_NoPeriphs",
        "Sin Periféricos C.A.",
        "Core i5-14400F, 32GB DDR5, RTX 4060",
        Decimal("1340.00"),
        "Core i7-14700F, 32GB DDR5, RTX 4060",
        Decimal("1680.00"),
        "Monitor MSI 24 IPS | UPS Forza 1000VA",
    )
    res_fail = auditor.check_scope(without_mouse_kb)
    assert res_fail.passed is False
    assert res_fail.has_keyboards is False
    assert res_fail.has_mice is False
