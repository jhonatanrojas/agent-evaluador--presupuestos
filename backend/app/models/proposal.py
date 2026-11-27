"""Modelos de dominio tipados para ingesta multimodal y seguridad."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    """Modelo base estricto que rechaza campos inesperados (OWASP)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


InjectionSource = Literal[
    "pdf_hidden_span",
    "pdf_metadata",
    "pdf_annotation",
    "xlsx_hidden_sheet",
    "xlsx_hidden_row_col",
    "xlsx_hidden_style",
    "xlsx_comment",
    "xlsx_metadata",
    "image_metadata",
    "text_heuristic",
]


class InjectionFinding(StrictModel):
    """Hallazgo individual de manipulación o texto oculto."""

    source: InjectionSource
    location: str
    reason: str
    snippet: str
    severity: Literal["low", "medium", "high", "critical"]


class InjectionReport(StrictModel):
    """Resultado consolidado del escudo anti-prompt-injection."""

    detected: bool = False
    auto_discard: bool = False
    severity: Literal["none", "low", "medium", "high", "critical"] = "none"
    findings: list[InjectionFinding] = Field(default_factory=list)
    hidden_text_segments: list[str] = Field(default_factory=list)
    sanitized_text: str = ""


class LineItem(StrictModel):
    """Ítem cotizado dentro de una propuesta de servicios."""

    item_name: str
    specification: str = ""
    quantity: Decimal
    unit_price: Decimal
    declared_subtotal: Decimal | None = None
    computed_subtotal: Decimal | None = None
    formula: str | None = None
    currency: str = "USD"


class IngestedProposal(StrictModel):
    """Representación unificada de una propuesta tras ingesta cifrada y sanitización."""

    proposal_id: str
    filename: str
    source_format: Literal["pdf", "xlsx", "jpg", "png"]
    sha256: str
    vault_blob_path: str
    ocr_vault_path: str | None = None
    provider_name: str = ""
    provider_rif: str = ""
    provider_city: str = ""
    provider_contact: str = ""
    reference_code: str = ""
    currency: str = "USD"
    line_items: list[LineItem] = Field(default_factory=list)
    declared_total: Decimal | None = None
    warranty: str = ""
    payment_terms: str = ""
    notes: str = ""
    visible_text: str = ""
    injection_report: InjectionReport
    vision_status: Literal["not_needed", "completed", "skipped_no_api_key"] = (
        "not_needed"
    )
    metadata: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class ProjectRequirement(StrictModel):
    """Documento base del proyecto extraído y cifrado en bóveda."""

    title: str
    institution: str
    location: str
    visible_text: str
    rubro_detectado: str = "general"
    items_requeridos: list[dict[str, Any]] = Field(default_factory=list)
    condiciones_operativas: list[str] = Field(default_factory=list)
    criterios_calidad: list[str] = Field(default_factory=list)
    student_stations_required: int | None = None
    teacher_stations_required: int | None = None
    vault_blob_path: str
    sha256: str
