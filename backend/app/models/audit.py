"""Modelos estrictos de auditoría, normalización financiera y ranking."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from app.models.proposal import StrictModel

DiscardReasonCode = Literal[
    "incomplete_scope",
    "hardware_incompatibility",
    "insufficient_power",
    "obsolete_or_refurbished",
    "abusive_cost_or_terms",
    "arithmetic_error",
    "prompt_injection",
]

ProtectionType = Literal[
    "ups_pure_sine",
    "ups_interactive",
    "avr_surge",
    "avr",
    "surge_only",
    "unknown",
]


class AuditIssue(StrictModel):
    """Hallazgo individual de auditoría (descarte o advertencia)."""

    code: DiscardReasonCode
    severity: Literal["warning", "discard"]
    title: str
    detail: str
    evidence: str = ""


class ArithmeticCheckResult(StrictModel):
    """Resultado de la verificación aritmética exacta con Decimal."""

    passed: bool
    line_errors: list[str] = Field(default_factory=list)
    sum_of_subtotals: Decimal = Decimal("0.00")
    declared_total: Decimal | None = None
    difference: Decimal = Decimal("0.00")
    tolerance: Decimal = Decimal("0.02")


class ScopeCheckResult(StrictModel):
    """Resultado del cumplimiento de alcance contra el documento del proyecto."""

    passed: bool
    student_stations_found: int = 0
    teacher_stations_found: int = 0
    has_monitors: bool = False
    has_keyboards: bool = False
    has_mice: bool = False
    has_electrical_protection: bool = False
    has_delivery_and_installation: bool = False
    missing_items: list[str] = Field(default_factory=list)


class HardwareCompatibilityResult(StrictModel):
    """Resultado de compatibilidad física y lógica de componentes."""

    passed: bool
    detected_cpu: str = ""
    detected_motherboard: str = ""
    detected_ram: str = ""
    detected_gpu: str = ""
    detected_case: str = ""
    issues: list[str] = Field(default_factory=list)


class PowerCapacityResult(StrictModel):
    """Resultado de dimensionamiento eléctrico PSU y UPS/AVR."""

    passed: bool
    estimated_pc_watts: int = 0
    detected_psu_watts: int | None = None
    detected_ups_va: int | None = None
    detected_ups_watts: int | None = None
    protection_type: ProtectionType = "unknown"
    issues: list[str] = Field(default_factory=list)


class MarketPriceReference(StrictModel):
    """Referencia de precio de mercado investigada en web / caché cifrada."""

    query: str
    component_label: str
    proposed_unit_price_usd: Decimal
    market_reference_usd: Decimal | None = None
    min_usd: Decimal | None = None
    max_usd: Decimal | None = None
    brecha_pct: Decimal | None = None
    overprice_ratio: Decimal | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    from_cache: bool = False
    source_mode: Literal["web_live", "cache", "fallback"] = "fallback"
    fetched_at: str = ""
    flagged_overprice: bool = False


class FinancialBreakdown(StrictModel):
    """Desglose financiero paso a paso y normalización USD/Bs BCV."""

    currency_original: str = "USD"
    bcv_rate_usd_ves: Decimal
    declared_total_usd: Decimal
    validated_subtotal_usd: Decimal
    shipping_freight_usd: Decimal = Decimal("0.00")
    installation_usd: Decimal = Decimal("0.00")
    hidden_surcharges_usd: Decimal = Decimal("0.00")
    optional_services_usd: Decimal = Decimal("0.00")
    taxes_usd: Decimal = Decimal("0.00")
    tco_usd: Decimal
    tco_ves: Decimal
    steps: list[dict[str, str]] = Field(default_factory=list)
    payment_surcharge_notes: list[str] = Field(default_factory=list)


class TechnicalScoreBreakdown(StrictModel):
    """Ponderación técnica y de valor para el ordenamiento de válidas."""

    performance_score: float = 0.0
    protection_peripherals_score: float = 0.0
    warranty_support_score: float = 0.0
    tco_efficiency_score: float = 0.0
    overall_score: float = 0.0
    rationale: list[str] = Field(default_factory=list)


class ProposalEvaluation(StrictModel):
    """Dictamen completo de evaluación para una propuesta."""

    proposal_id: str
    filename: str
    provider_name: str
    provider_rif: str = ""
    provider_city: str = ""
    status: Literal["valid", "discarded"]
    rank_position: int | None = None
    discard_reasons: list[AuditIssue] = Field(default_factory=list)
    warnings: list[AuditIssue] = Field(default_factory=list)
    arithmetic: ArithmeticCheckResult
    scope: ScopeCheckResult
    hardware: HardwareCompatibilityResult
    power: PowerCapacityResult
    market_references: list[MarketPriceReference] = Field(default_factory=list)
    financial: FinancialBreakdown
    technical_score: TechnicalScoreBreakdown
    dictamen_summary: str
