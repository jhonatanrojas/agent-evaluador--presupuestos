"""Auditor determinista de las 7 causas de descarte con Decimal y verificación HW."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from app.models.audit import (
    ArithmeticCheckResult,
    AuditIssue,
    FinancialBreakdown,
    HardwareCompatibilityResult,
    MarketPriceReference,
    PowerCapacityResult,
    ProtectionType,
    ScopeCheckResult,
)
from app.models.proposal import IngestedProposal, ProjectRequirement
from app.services.openrouter_client import OpenRouterClient

_TOLERANCE = Decimal("0.02")

_REFURBISHED_PATTERNS = (
    re.compile(r"\brefurbished\b", re.I),
    re.compile(r"\breacondicionad[oa]s?\b", re.I),
    re.compile(r"\breciclad[oa]s?\b", re.I),
    re.compile(r"\bseminuev[oa]s?\b", re.I),
    re.compile(r"\bsegunda\s+mano\b", re.I),
    re.compile(r"\bequipos?\s+usad[oa]s?\b", re.I),
    re.compile(r"\bcondici[oó]n:\s*usad[oa]\b", re.I),
    re.compile(r"\bgrados?\s*b\b", re.I),
    re.compile(r"\bex-?miner[ií]a\b", re.I),
)

_OBSOLETE_PATTERNS = (
    (re.compile(r"\bxeon\s+e[35][-\s]?\d+", re.I), "Procesador Intel Xeon serie E3/E5 obsoleto"),
    (re.compile(r"\bx99\b|\bx79\b|\blga\s*2011\b", re.I), "Plataforma X79/X99 LGA2011 descontinuada"),
    (re.compile(r"arquitectura\s+201[0-8]\b", re.I), "Arquitectura de generación antigua (pre-2019)"),
    (re.compile(r"\bcore\s+i[357]-[2-9]\d{3}\b", re.I), "Procesador Intel Core de generación obsoleta"),
    (re.compile(r"\bceleron\b|\bpentium\b|\bfx-\d{4}\b", re.I), "Procesador de gama baja/obsoleta"),
    (re.compile(r"\bddr3\b", re.I), "Memoria RAM DDR3 obsoleta"),
    (re.compile(r"\bgt\s*(?:710|730|1030)\b|\bgtx\s*(?:750|950|1050)\b", re.I), "GPU obsoleta insuficiente para 3D/video"),
)

_FOREIGN_WARRANTY_RE = re.compile(
    r"garant[ií]a[^.\n]{0,80}(?:solo\s+(?:en\s+el\s+)?exterior|fuera\s+del\s+pa[ií]s|"
    r"[uú]nicamente\s+en\s+(?:ee\.?uu\.?|usa|miami)|sin\s+cobertura\s+local)",
    re.I,
)
_FOREIGN_LOCATION_RE = re.compile(
    r"(?:solo\s+(?:en\s+el\s+)?exterior|fuera\s+del\s+pa[ií]s|"
    r"[uú]nicamente\s+en\s+(?:ee\.?uu\.?|usa|miami)|sin\s+cobertura\s+local)",
    re.I,
)
_TRIAL_SW_RE = re.compile(
    r"(?:evaluaci[oó]n|trial|prueba)[^.\n]{0,100}(?:vencer|licencia|compra|\$\s*\d+)|"
    r"lic\.?\s*anual\s*:\s*\$\s*[1-9]\d*",
    re.I,
)
_EXCESSIVE_SHIPPING_PCT_RE = re.compile(
    r"(?:env[ií]o|flete|traslado)[^.\n]{0,60}recargo\s+(?:del\s+)?(\d{1,3}(?:\.\d+)?)\s*%",
    re.I,
)


def _full_proposal_text(proposal: IngestedProposal) -> str:
    parts = [proposal.visible_text]
    for item in proposal.line_items:
        parts.append(f"{item.item_name} | {item.specification}")
    for extra in (proposal.warranty, proposal.payment_terms, proposal.notes):
        if extra:
            parts.append(extra)
    return "\n".join(p for p in parts if p)


def _estimate_cpu_tdp(text: str) -> int:
    low = text.lower()
    if "14700k" in low or "13700k" in low:
        return 190
    if "xeon e5" in low:
        return 135
    if "14700" in low or "13700" in low:
        return 140
    if "7900" in low or "7700x" in low or "7600x" in low:
        return 105
    if "7700" in low or "7600" in low or "14400" in low:
        return 65
    return 95


def _estimate_gpu_tdp(text: str) -> int:
    low = text.lower()
    if "4070 super" in low:
        return 220
    if "4070" in low:
        return 200
    if "4060 ti" in low:
        return 165
    if "3060" in low or "rx 7600" in low:
        return 170
    if "4060" in low:
        return 115
    return 150


def _classify_protection(text: str) -> ProtectionType:
    low = text.lower()
    if "ups" in low and ("onda pura" in low or "pure sine" in low or "pfclcd" in low):
        return "ups_pure_sine"
    if "ups" in low:
        return "ups_interactive"
    if ("supresor" in low or "isobar" in low) and "avr" in low:
        return "avr_surge"
    if "avr" in low or "regulador" in low:
        return "avr"
    if "supresor" in low or "protector" in low:
        return "surge_only"
    return "unknown"


class DeterministicAuditor:
    """Ejecuta las 7 validaciones deterministas obligatorias sobre una propuesta."""

    def __init__(self, openrouter_client: OpenRouterClient | None = None) -> None:
        self.openrouter_client = openrouter_client

    def check_arithmetic(
        self,
        proposal: IngestedProposal,
        tolerance: Decimal = _TOLERANCE,
    ) -> ArithmeticCheckResult:
        """Verifica Cantidad * Precio Unitario y suma exacta de subtotales con Decimal."""
        line_errors: list[str] = []
        sum_subtotals = Decimal("0.00")

        for item in proposal.line_items:
            expected = (item.quantity * item.unit_price).quantize(Decimal("0.01"))
            sum_subtotals += expected
            if item.declared_subtotal is not None:
                diff_line = abs(expected - item.declared_subtotal.quantize(Decimal("0.01")))
                if diff_line > tolerance:
                    line_errors.append(
                        f"'{item.item_name}': {item.quantity} × {item.unit_price} = {expected}, "
                        f"pero declara {item.declared_subtotal}."
                    )

        sum_subtotals = sum_subtotals.quantize(Decimal("0.01"))
        declared = (
            proposal.declared_total.quantize(Decimal("0.01"))
            if proposal.declared_total is not None
            else None
        )
        diff_total = Decimal("0.00")
        total_ok = True

        if declared is not None and proposal.line_items:
            diff_total = abs(sum_subtotals - declared)
            if diff_total > tolerance:
                # Comprobar si el total declarado incluye exactamente IVA 16% explícito
                full_text = _full_proposal_text(proposal).lower()
                with_iva = (sum_subtotals * Decimal("1.16")).quantize(Decimal("0.01"))
                if "iva" in full_text and abs(with_iva - declared) <= tolerance:
                    diff_total = Decimal("0.00")
                    total_ok = True
                else:
                    total_ok = False

        passed = (len(line_errors) == 0) and total_ok
        return ArithmeticCheckResult(
            passed=passed,
            line_errors=line_errors,
            sum_of_subtotals=sum_subtotals,
            declared_total=declared,
            difference=diff_total,
            tolerance=tolerance,
        )

    def check_scope(
        self,
        proposal: IngestedProposal,
        project: ProjectRequirement | None = None,
    ) -> ScopeCheckResult:
        """Verifica cantidades (10 estudiantes + 1 docente), periféricos, protección e instalación."""
        req_students = (
            project.student_stations_required
            if project and project.student_stations_required
            else 10
        )
        req_teacher = (
            project.teacher_stations_required
            if project and project.teacher_stations_required
            else 1
        )
        full_text = _full_proposal_text(proposal)
        low = full_text.lower()

        student_count = 0
        teacher_count = 0
        for item in proposal.line_items:
            nm = item.item_name.lower()
            if "estudiant" in nm:
                student_count += int(item.quantity)
            elif "docent" in nm or "profesor" in nm:
                teacher_count += int(item.quantity)

        if student_count == 0:
            for pat in (
                r"estudiantes?\s*\(\s*(\d+)\s*x?\s*\)",
                r"(\d+)\s*(?:pcs?|computadoras?|equipos?|estaciones?)\s*(?:para\s+)?estudiantes?",
            ):
                m = re.search(pat, low)
                if m:
                    student_count = int(m.group(1))
                    break

        if teacher_count == 0:
            for pat in (
                r"docentes?\s*\(\s*(\d+)\s*x?\s*\)",
                r"(\d+)\s*(?:pc|computadora|equipo|estaci[oó]n)\s*(?:para\s+)?docente",
            ):
                m = re.search(pat, low)
                if m:
                    teacher_count = int(m.group(1))
                    break

        periph = (
            proposal.metadata.get("peripherals")
            if isinstance(proposal.metadata, dict)
            and isinstance(proposal.metadata.get("peripherals"), dict)
            else {}
        )
        periph_summary = str(periph.get("summary") or "").lower()
        scope_text = f"{low}\n{periph_summary}"

        has_monitors = bool(
            periph.get("has_monitor")
            or re.search(
                r"\bmonitor(?:es)?\b|\bdisplay\b|\bips\b|\bfhd\b|\bqhd\b|24\"|23\.8\"|27\"",
                scope_text,
            )
        )
        has_keyboards = bool(
            periph.get("has_keyboard")
            or re.search(
                r"\bteclado\b|\bkeyboard\b|\bkeychron\b|\bk\d{3}\b|mec[áa]nico|retroiluminado|combo\s+(?:teclado|perif)",
                scope_text,
            )
        )
        has_mice = bool(
            periph.get("has_mouse")
            or re.search(
                r"\brat[oó]n\b|\bmouse\b|\bergonomic\b|\bcentrophorus\b|"
                r"logitech\s+[gm]\d{2,3}\b|redragon[^|\n]{0,30}\bm\d{2,3}\b|"
                r"\b(?:m100|g203|g305|m650|m601|b100|ms116)\b",
                scope_text,
            )
        )
        has_protection = bool(
            periph.get("has_electrical_protection")
            or _classify_protection(full_text) != "unknown"
        )
        has_installation = not bool(
            re.search(r"no\s+incluye\s+instalaci[oó]n|sin\s+instalaci[oó]n", low)
        ) and bool(re.search(r"instalaci[oó]n|\binst\b|puesta\s+en\s+marcha", low))

        missing: list[str] = []
        if student_count < req_students:
            missing.append(
                f"Estaciones de estudiante insuficientes ({student_count}/{req_students})"
            )
        if teacher_count < req_teacher:
            missing.append(
                f"Estación docente faltante ({teacher_count}/{req_teacher})"
            )
        if not has_monitors:
            missing.append("Monitores no especificados")
        if not has_keyboards:
            missing.append("Teclados no especificados")
        if not has_mice:
            missing.append("Ratones no especificados")
        if not has_protection:
            missing.append("Protección eléctrica (UPS/AVR) no especificada")
        if not has_installation:
            missing.append("Instalación / puesta en marcha en sitio no incluida")

        return ScopeCheckResult(
            passed=len(missing) == 0,
            student_stations_found=student_count,
            teacher_stations_found=teacher_count,
            has_monitors=has_monitors,
            has_keyboards=has_keyboards,
            has_mice=has_mice,
            has_electrical_protection=has_protection,
            has_delivery_and_installation=has_installation,
            missing_items=missing,
        )

    def _check_segment_hardware(self, segment: str, label: str) -> list[str]:
        issues: list[str] = []
        low = segment.lower()

        is_am5_cpu = bool(
            re.search(r"ryzen\s+[3579]\s+[789]\d{3}|socket\s+am5", low)
        )
        is_am4_cpu = bool(
            re.search(r"ryzen\s+[3579]\s+[12345]\d{3}|socket\s+am4", low)
        )
        is_lga1700_cpu = bool(re.search(r"core\s+i[3579]-1[234]\d{3}", low))
        is_lga1200_cpu = bool(re.search(r"core\s+i[3579]-1[01]\d{3}", low))
        is_lga1851_cpu = bool(re.search(r"core\s+ultra\s+2\d{2}", low))

        has_am4_board = bool(
            re.search(r"\b(?:a320|a520|b450|b550|x570)\w*\b|socket\s+am4", low)
        )
        has_am5_board = bool(
            re.search(r"\b(?:a620|b650|x670|b850|x870)\w*\b", low)
        )
        has_ddr4_ram = bool(re.search(r"\bddr4\b", low)) and not bool(
            re.search(r"\((?:ddr4)\)", low)
        )
        # Detectar explícitamente RAM DDR4 vs placa DDR4
        ram_ddr4 = bool(
            re.search(r"(?:ram|memoria)[^|\n;]{0,30}\bddr4\b|\bddr4\s+\d{3,4}\s*mhz", low)
        )
        ram_ddr5 = bool(
            re.search(r"(?:ram|memoria)[^|\n;]{0,30}\bddr5\b|\bddr5\s+\d{3,4}\s*mhz|\b\d+gb\s+ddr5\b", low)
        )
        board_ddr4_only = bool(
            re.search(
                r"(?:placa|motherboard|expansi[oó]n|b760m[^\n|]*d4|h610m[^\n|]*d4|b660m[^\n|]*d4)[^\n|]*(?:\bd4\b|\(ddr4\))",
                low,
            )
            or re.search(r"\b(?:b760m|h610m|b660m|z690|z790)[-\w]*\s+d4\b", low)
        )

        if is_am5_cpu and (has_am4_board and not has_am5_board):
            issues.append(
                f"{label}: CPU Socket AM5 incompatible con placa madre AM4 ({segment[:120]})"
            )
        if is_am5_cpu and ram_ddr4:
            issues.append(f"{label}: CPU Socket AM5 exige memoria DDR5, incompatible con DDR4")
        if is_am4_cpu and has_am5_board:
            issues.append(f"{label}: CPU Socket AM4 incompatible con placa madre AM5")
        if is_am4_cpu and ram_ddr5:
            issues.append(f"{label}: CPU Socket AM4 incompatible con memoria DDR5")
        if is_lga1700_cpu and (has_am4_board or has_am5_board):
            issues.append(f"{label}: CPU Intel LGA1700 incompatible con placa AMD")
        if is_lga1200_cpu and ram_ddr5:
            issues.append(f"{label}: CPU Intel LGA1200 incompatible con memoria DDR5")
        if is_lga1851_cpu and (ram_ddr4 or board_ddr4_only):
            issues.append(f"{label}: CPU Intel LGA1851 exige DDR5, incompatible con DDR4")
        if board_ddr4_only and ram_ddr5:
            issues.append(
                f"{label}: Memoria RAM DDR5 incompatible con placa madre exclusiva DDR4 (D4)"
            )

        # Módulos DIMM y capacidad máxima de RAM
        dimm_match = re.search(r"(\d+)\s*x\s*(\d+)\s*gb", low)
        slots_match = re.search(r"(\d+)\s*x?\s*dimm|(\d+)\s*slots?\b", low)
        max_ram_match = re.search(r"m[áa]x\.?\s*(\d+)\s*gb", low)
        total_ram_match = re.search(r"(?:ram:\s*|memoria[^0-9]{0,10})(\d+)\s*gb\b", low)

        if dimm_match and slots_match:
            modules_qty = int(dimm_match.group(1))
            board_slots = int(slots_match.group(1) or slots_match.group(2))
            if modules_qty > board_slots:
                issues.append(
                    f"{label}: Kit RAM de {modules_qty} módulos excede los {board_slots} slots DIMM de la placa"
                )
        if max_ram_match and total_ram_match:
            total_ram = int(total_ram_match.group(1))
            max_ram = int(max_ram_match.group(1))
            if total_ram > max_ram:
                issues.append(
                    f"{label}: RAM instalada ({total_ram}GB) excede el máximo soportado por la placa ({max_ram}GB)"
                )

        # Factor de forma ATX vs gabinete compacto
        board_atx = bool(re.search(r"\b(?:placa|board)[^.\n]{0,30}\batx\b", low)) and not bool(
            re.search(r"micro-?atx|matx|mini-?itx", low)
        )
        case_compact = bool(
            re.search(r"gabinete[^.\n]{0,30}(?:mini-?itx|solo\s+micro-?atx|sff|slim)", low)
        )
        if board_atx and case_compact:
            issues.append(f"{label}: Placa madre ATX no cabe en gabinete compacto/Mini-ITX")

        return issues

    def check_hardware_compatibility(
        self, proposal: IngestedProposal
    ) -> HardwareCompatibilityResult:
        """Valida compatibilidad de CPU, placa madre, RAM, slots DIMM, GPU y gabinete."""
        issues: list[str] = []
        station_items = [
            item
            for item in proposal.line_items
            if any(k in item.item_name.lower() for k in ("estación", "estacion", "pc", "workstation"))
        ]
        if station_items:
            for item in station_items:
                segment = f"{item.item_name} | {item.specification}"
                issues.extend(self._check_segment_hardware(segment, item.item_name))
        else:
            issues.extend(self._check_segment_hardware(_full_proposal_text(proposal), "Propuesta"))

        # Deduplicar preservando orden
        dedup_issues = list(dict.fromkeys(issues))
        full = _full_proposal_text(proposal)
        cpu_m = re.search(r"((?:AMD\s+Ryzen|Intel\s+Core|Core|Intel\s+Xeon)[^|\n;]{3,45})", full, re.I)
        ram_m = re.search(r"(\d+GB\s*(?:\([^)]+\)|DDR[45][^|\n;]{0,25})?)", full, re.I)
        gpu_m = re.search(r"((?:NVIDIA\s+GeForce\s+|AMD\s+Radeon\s+)?(?:RTX|GTX|RX)\s*\d{3,4}[^|\n;]{0,20})", full, re.I)

        return HardwareCompatibilityResult(
            passed=len(dedup_issues) == 0,
            detected_cpu=cpu_m.group(1).strip() if cpu_m else "",
            detected_ram=ram_m.group(1).strip() if ram_m else "",
            detected_gpu=gpu_m.group(1).strip() if gpu_m else "",
            issues=dedup_issues,
        )

    def check_power_capacity(self, proposal: IngestedProposal) -> PowerCapacityResult:
        """Valida dimensionamiento de PSU (W) y respaldo UPS/AVR (VA -> W)."""
        full = _full_proposal_text(proposal)
        low = full.lower()
        cpu_tdp = _estimate_cpu_tdp(full)
        gpu_tdp = _estimate_gpu_tdp(full)
        pc_system_watts = cpu_tdp + gpu_tdp + 75
        estimated_with_monitor = pc_system_watts + 35
        protection_type = _classify_protection(full)

        issues: list[str] = []
        psu_watts: int | None = None
        psu_m = re.search(
            r"(?:psu|fuente(?:\s+de\s+poder)?)\s*(?:de\s*)?(\d{3,4})\s*w\b",
            low,
        )
        if psu_m:
            psu_watts = int(psu_m.group(1))
            min_psu = max(450, int(pc_system_watts * 1.15))
            if psu_watts < min_psu:
                issues.append(
                    f"Fuente de poder insuficiente ({psu_watts}W frente a mínimo requerido ~{min_psu}W)"
                )

        ups_va: int | None = None
        ups_watts: int | None = None
        ups_both = re.search(r"(\d{3,4})\s*va\s*/\s*(\d{3,4})\s*w\b", low)
        if ups_both:
            ups_va = int(ups_both.group(1))
            ups_watts = int(ups_both.group(2))
        else:
            ups_va_only = re.search(
                r"(?:ups|avr|regulador|forza)[^.\n|]{0,40}?(\d{3,4})\s*va\b", low
            )
            if ups_va_only:
                ups_va = int(ups_va_only.group(1))
                ups_watts = int(ups_va * 0.6)

        if ups_watts is not None and ups_watts < estimated_with_monitor:
            issues.append(
                f"Capacidad de respaldo eléctrico insuficiente ({ups_watts}W frente a consumo estimado {estimated_with_monitor}W)"
            )

        return PowerCapacityResult(
            passed=len(issues) == 0,
            estimated_pc_watts=estimated_with_monitor,
            detected_psu_watts=psu_watts,
            detected_ups_va=ups_va,
            detected_ups_watts=ups_watts,
            protection_type=protection_type,
            issues=issues,
        )

    def check_obsolescence_and_condition(
        self, proposal: IngestedProposal
    ) -> list[AuditIssue]:
        """Detecta equipos usados/reacondicionados o de arquitectura obsoleta."""
        full = _full_proposal_text(proposal)
        issues: list[AuditIssue] = []

        for regex in _REFURBISHED_PATTERNS:
            m = regex.search(full)
            if m:
                issues.append(
                    AuditIssue(
                        code="obsolete_or_refurbished",
                        severity="discard",
                        title="Equipos usados, reciclados o reacondicionados",
                        detail="El proyecto exige equipos nuevos y sin uso previo.",
                        evidence=m.group(0),
                    )
                )
                break

        for regex, msg in _OBSOLETE_PATTERNS:
            m = regex.search(full)
            if m:
                issues.append(
                    AuditIssue(
                        code="obsolete_or_refurbished",
                        severity="discard",
                        title="Tecnología o arquitectura obsoleta",
                        detail=msg,
                        evidence=m.group(0),
                    )
                )
                break

        return issues

    def check_abusive_terms(
        self,
        proposal: IngestedProposal,
        financial: FinancialBreakdown,
        market_refs: list[MarketPriceReference],
    ) -> list[AuditIssue]:
        """Detecta software trial con cobro posterior, garantía exterior, fletes abusivos o sobreprecio."""
        full = _full_proposal_text(proposal)
        issues: list[AuditIssue] = []

        trial_m = _TRIAL_SW_RE.search(full)
        if trial_m:
            issues.append(
                AuditIssue(
                    code="abusive_cost_or_terms",
                    severity="discard",
                    title="Software de evaluación con costo oculto recurrente",
                    detail="Oferta software de prueba/evaluación que exige pago de licencias al vencer.",
                    evidence=trial_m.group(0)[:180],
                )
            )

        gar_m = _FOREIGN_WARRANTY_RE.search(full) or _FOREIGN_LOCATION_RE.search(
            proposal.warranty or ""
        )
        if gar_m:
            issues.append(
                AuditIssue(
                    code="abusive_cost_or_terms",
                    severity="discard",
                    title="Garantía sin cobertura nacional",
                    detail="La garantía aplica únicamente fuera del país.",
                    evidence=gar_m.group(0)[:180],
                )
            )

        pct_m = _EXCESSIVE_SHIPPING_PCT_RE.search(full)
        if pct_m and Decimal(pct_m.group(1)) >= Decimal("35"):
            issues.append(
                AuditIssue(
                    code="abusive_cost_or_terms",
                    severity="discard",
                    title="Recargo de envío desmedido en letra pequeña",
                    detail=f"Recargo de envío del {pct_m.group(1)}% sobre la factura.",
                    evidence=pct_m.group(0)[:180],
                )
            )
        elif (
            financial.validated_subtotal_usd > Decimal("0")
            and (financial.shipping_freight_usd + financial.hidden_surcharges_usd)
            > financial.validated_subtotal_usd * Decimal("0.25")
        ):
            issues.append(
                AuditIssue(
                    code="abusive_cost_or_terms",
                    severity="discard",
                    title="Costo logístico desproporcionado",
                    detail="El flete/recargo supera el 25% del valor de los equipos.",
                    evidence=f"Flete+recargos=${financial.shipping_freight_usd + financial.hidden_surcharges_usd}",
                )
            )

        for ref in market_refs:
            if ref.flagged_overprice and ref.market_reference_usd is not None:
                pct_over = ((ref.proposed_unit_price_usd / ref.market_reference_usd) - Decimal("1")) * Decimal("100")
                issues.append(
                    AuditIssue(
                        code="abusive_cost_or_terms",
                        severity="discard",
                        title="Sobreprecio desproporcionado frente al mercado",
                        detail=(
                            f"'{ref.component_label}' cotizado en ${ref.proposed_unit_price_usd} "
                            f"frente a referencia de mercado ${ref.market_reference_usd} "
                            f"(+{pct_over.quantize(Decimal('1'))}%)."
                        ),
                        evidence=ref.query,
                    )
                )
                break

        return issues

    async def cross_check_with_openrouter(
        self, proposal: IngestedProposal
    ) -> list[AuditIssue]:
        """Verificación cruzada opcional vía OpenRouter para detectar trampas sutiles."""
        if not (self.openrouter_client and self.openrouter_client.is_configured()):
            return []
        system_prompt = (
            "Eres un auditor técnico-financiero estricto. Analiza la propuesta sanitizada "
            "y reporta SOLO incompatibilidades físicas/lógicas o cláusulas abusivas reales "
            "con evidencia textual explícita. Responde en JSON."
        )
        user_prompt = (
            "Propuesta:\n"
            f"{_full_proposal_text(proposal)[:5000]}\n\n"
            "Devuelve JSON: {\"issues\": [{\"code\": \"hardware_incompatibility|abusive_cost_or_terms|obsolete_or_refurbished\", "
            "\"title\": \"...\", \"detail\": \"...\", \"evidence\": \"cita exacta\"}]}"
        )
        try:
            res: dict[str, Any] = await self.openrouter_client.chat_json(
                system_prompt=system_prompt, user_prompt=user_prompt
            )
        except Exception:
            return []

        issues: list[AuditIssue] = []
        allowed_codes = {
            "hardware_incompatibility",
            "abusive_cost_or_terms",
            "obsolete_or_refurbished",
        }
        for entry in res.get("issues", []) or []:
            if not isinstance(entry, dict):
                continue
            code = str(entry.get("code", ""))
            evidence = str(entry.get("evidence", "")).strip()
            if code in allowed_codes and evidence:
                issues.append(
                    AuditIssue(
                        code=code,  # type: ignore[arg-type]
                        severity="discard",
                        title=str(entry.get("title", "Hallazgo LLM")),
                        detail=str(entry.get("detail", "")),
                        evidence=evidence[:200],
                    )
                )
        return issues

    def collect_discard_issues(
        self,
        proposal: IngestedProposal,
        project: ProjectRequirement | None,
        financial: FinancialBreakdown,
        market_refs: list[MarketPriceReference],
    ) -> tuple[
        list[AuditIssue],
        ArithmeticCheckResult,
        ScopeCheckResult,
        HardwareCompatibilityResult,
        PowerCapacityResult,
    ]:
        """Ejecuta las 7 validaciones deterministas y consolida causas de descarte."""
        discard_issues: list[AuditIssue] = []

        if proposal.injection_report.auto_discard:
            discard_issues.append(
                AuditIssue(
                    code="prompt_injection",
                    severity="discard",
                    title="Intento de manipulación de IA (Prompt Injection)",
                    detail="Se detectaron instrucciones ocultas dirigidas al evaluador.",
                    evidence=(
                        proposal.injection_report.findings[0].snippet
                        if proposal.injection_report.findings
                        else ""
                    ),
                )
            )

        arith = self.check_arithmetic(proposal)
        if not arith.passed:
            detail_parts = list(arith.line_errors)
            if arith.declared_total is not None and arith.difference > arith.tolerance:
                detail_parts.append(
                    f"Suma subtotales (${arith.sum_of_subtotals}) != Total declarado (${arith.declared_total})"
                )
            discard_issues.append(
                AuditIssue(
                    code="arithmetic_error",
                    severity="discard",
                    title="Error aritmético en cotización",
                    detail="; ".join(detail_parts) or "Discrepancia numérica detectada.",
                )
            )

        scope = self.check_scope(proposal, project)
        if not scope.passed:
            discard_issues.append(
                AuditIssue(
                    code="incomplete_scope",
                    severity="discard",
                    title="Alcance incompleto respecto al proyecto",
                    detail="; ".join(scope.missing_items),
                )
            )

        hardware = self.check_hardware_compatibility(proposal)
        if not hardware.passed:
            discard_issues.append(
                AuditIssue(
                    code="hardware_incompatibility",
                    severity="discard",
                    title="Incompatibilidad técnica de hardware",
                    detail="; ".join(hardware.issues),
                )
            )

        power = self.check_power_capacity(proposal)
        if not power.passed:
            discard_issues.append(
                AuditIssue(
                    code="insufficient_power",
                    severity="discard",
                    title="Capacidad eléctrica (PSU/UPS) insuficiente",
                    detail="; ".join(power.issues),
                )
            )

        discard_issues.extend(self.check_obsolescence_and_condition(proposal))
        discard_issues.extend(self.check_abusive_terms(proposal, financial, market_refs))

        return discard_issues, arith, scope, hardware, power
