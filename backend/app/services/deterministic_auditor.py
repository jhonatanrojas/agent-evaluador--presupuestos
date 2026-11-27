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
from app.services.financial import _classify_financial_item, _is_ves_currency, _parse_money_str
from app.services.openrouter_client import OpenRouterClient

_TOLERANCE = Decimal("0.02")

_REFURBISHED_PATTERNS = (
    re.compile(r"\brefurbished\b", re.I),
    re.compile(r"\breacondicionad[oa]s?\b", re.I),
    re.compile(r"\bremanufacturad[oa]s?\b", re.I),
    re.compile(r"\breciclad[oa]s?\b", re.I),
    re.compile(r"\bseminuev[oa]s?\b", re.I),
    re.compile(r"\bopen\s*box\b", re.I),
    re.compile(r"\bde\s+exhibici[oó]n\b", re.I),
    re.compile(r"(?<!no\s)\bdescontinuad[oa]s?\b", re.I),
    re.compile(r"\bsegunda\s+mano\b", re.I),
    re.compile(r"\bequipos?\s+usad[oa]s?\b", re.I),
    re.compile(r"\busad[oa]s?\s+en\s+buen\s+estado\b", re.I),
    re.compile(r"\bcondici[oó]n:\s*usad[oa]\b", re.I),
    re.compile(r"\bgrados?\s*[bc]\b", re.I),
    re.compile(r"\bex-?miner[ií]a\b", re.I),
)

_OBSOLETE_PATTERNS = (
    (re.compile(r"\bxeon\s+e[35][-\s]?\d+", re.I), "Procesador Intel Xeon serie E3/E5 obsoleto"),
    (re.compile(r"\bx99\b|\bx79\b|\blga\s*2011\b", re.I), "Plataforma X79/X99 LGA2011 descontinuada"),
    (re.compile(r"arquitectura\s+201[0-8]\b", re.I), "Arquitectura de generación antigua (pre-2019)"),
    (
        re.compile(
            r"\bcore\s+i[3579][-\s]?[2-9]\d{3}\w*\b|"
            r"\bcore\s+i[3579]\s+[2-7](?:da|ra|ta|va|ª|a)?\s+gen(?:eraci[oó]n)?\b",
            re.I,
        ),
        "Procesador Intel Core de generación obsoleta",
    ),
    (re.compile(r"\bcore\s+i3-1[01]\d{3}\w*\b", re.I), "Procesador Intel Core i3 de generación obsoleta"),
    (re.compile(r"\bryzen\s+[357]\s+[12]\d{3}\w*\b", re.I), "Procesador AMD Ryzen de generación obsoleta (1ra/2da Gen)"),
    (re.compile(r"\bryzen\s+3\s+3\d{3}\w*\b", re.I), "Procesador AMD Ryzen 3 antiguo insuficiente"),
    (re.compile(r"\bceleron\b|\bpentium\b|\bfx-\d{4}\b", re.I), "Procesador de gama baja/obsoleta"),
    (re.compile(r"\bddr3\b", re.I), "Memoria RAM DDR3 obsoleta"),
    (
        re.compile(r"\bgt\s*(?:710|730|1030)\b|\bgtx\s*(?:750|950|960|970|980|1050|1060|1070|1080|1650)\b", re.I),
        "GPU obsoleta insuficiente para 3D/video",
    ),
    (
        re.compile(r"\brx\s*(?:470|480|570|580|590)\b", re.I),
        "GPU Radeon RX serie 400/500 obsoleta o de minería",
    ),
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
    r"(?:evaluaci[oó]n|trial|prueba|temporal)[^.\n]{0,100}(?:vencer|caduca|licencia|compra|cobrarse|\$\s*[1-9]\d*)|"
    r"(?:pasa\s+a\s+cobrarse|caduca\s+a\s+los\s+\d+\s+d[ií]as)|"
    r"lic\.?\s*anual\s*:\s*\$\s*[1-9]\d*|"
    r"suscripci[oó]n\s+(?:mensual|anual)\s+(?:de\s+)?\$\s*[1-9]\d*",
    re.I,
)
_EXCESSIVE_SHIPPING_PCT_RE = re.compile(
    r"(?:env[ií]o|flete|traslado|log[ií]stica)[^.\n]{0,60}?"
    r"(?:recargo|cargo|adicional|equivalente(?:\s+al)?|costo\s+extra)[^.\n]{0,25}?(\d{1,3}(?:\.\d+)?)\s*%|"
    r"(\d{1,3}(?:\.\d+)?)\s*%\s*(?:adicional|de\s+(?:recargo|flete|env[ií]o|traslado)|por\s+(?:env[ií]o|flete|traslado))|"
    r"(?:recargo|cargo(?:\s+adicional)?|costo\s+extra)\s+(?:de|por)\s+(?:env[ií]o|flete|traslado|log[ií]stica)[^.\n]{0,30}?(\d{1,3}(?:\.\d+)?)\s*%",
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
    if "14900k" in low or "13900k" in low:
        return 253
    if "14900" in low or "13900" in low:
        return 219
    if "14700k" in low or "13700k" in low:
        return 190
    if "7950" in low or "9950" in low:
        return 170
    if "xeon e5" in low:
        return 135
    if "14700" in low or "13700" in low or "core ultra 9" in low:
        return 140
    if (
        "7900" in low
        or "9900" in low
        or "7700x" in low
        or "7600x" in low
        or "14600" in low
        or "13600" in low
        or "core ultra 7" in low
    ):
        return 105
    if (
        "7700" in low
        or "7600" in low
        or "9700" in low
        or "9600" in low
        or "14400" in low
        or "13400" in low
        or "core ultra 5" in low
    ):
        return 65
    return 95


def _estimate_gpu_tdp(text: str) -> int:
    low = text.lower()
    if "5090" in low:
        return 575
    if "4090" in low:
        return 450
    if "5080" in low:
        return 360
    if "7900 xtx" in low or "3090" in low:
        return 350
    if "4080" in low:
        return 320
    if "7900 xt" in low or "5070 ti" in low:
        return 300
    if "4070 ti" in low or "3080" in low:
        return 285
    if "7800 xt" in low:
        return 263
    if "7700 xt" in low:
        return 245
    if "4070 super" in low or "5070" in low or "3070" in low:
        return 220
    if "4070" in low:
        return 200
    if "4060 ti" in low:
        return 165
    if "3060" in low or "rx 7600" in low:
        return 170
    if "4060" in low or "5060" in low:
        return 115
    return 150


def _classify_protection(text: str) -> ProtectionType:
    low = text.lower()
    if "ups" in low and (
        "onda pura" in low
        or "pure sine" in low
        or "pfclcd" in low
        or "doble conversión" in low
        or "doble conversion" in low
        or "ups online" in low
        or "eaton 9px" in low
        or "smart-ups" in low
    ):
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


def _resolve_project_rubro(project: ProjectRequirement | None) -> str:
    """Obtiene el rubro detectado del proyecto con respaldo dinámico desde visible_text."""
    if project is None:
        return "general"
    rubro = (project.rubro_detectado or "general").strip().lower()
    if rubro != "general":
        return rubro
    from app.services.ingestor import extract_project_profile

    inferred = extract_project_profile(
        project.visible_text or "",
        title=project.title or "",
        location=project.location or "",
    )["rubro_detectado"]
    return str(inferred or "general")


def _is_lab_project(project: ProjectRequirement | None) -> bool:
    """Determina si el proyecto corresponde al caso de laboratorio de computación TI."""
    if project is None:
        return True
    if (
        project.student_stations_required is not None
        or project.teacher_stations_required is not None
    ):
        return True
    rubro = _resolve_project_rubro(project)
    if rubro not in {"general", "ti_computacion"}:
        return False
    txt = f"{project.title} {project.visible_text}".lower().strip()
    if not txt:
        return True
    if any(
        k in txt
        for k in ("laboratorio", "estudiant", "docent", "computadoras completas")
    ):
        return True
    return False


def _has_desktop_pc_hardware(text: str) -> bool:
    """Detecta si el texto menciona hardware de PC/Workstation con PSU/CPU/GPU de escritorio."""
    low = (text or "").lower()
    return bool(
        re.search(
            r"\b(?:ryzen|xeon|core\s+i[3579]|rtx\s*\d{4}|gtx\s*\d{3,4}|rx\s*\d{4}|"
            r"workstation|estaci[oó]n|psu|fuente\s+de\s+poder|lga\s*\d{4}|socket\s+am[45])\b",
            low,
        )
    )


_GENERIC_SCOPE_CATEGORIES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("laptops/portátiles", r"(?:laptops?|port[aá]tiles|notebooks?)", ("laptop", "portátil", "portatil", "notebook")),
    ("proyectores", r"(?:proyector(?:es)?|video\s*beam)", ("proyector", "video beam", "videobeam")),
    ("switches de red", r"(?:switches?|conmutador(?:es)?(?:\s+de\s+red)?)", ("switch", "conmutador")),
    ("cámaras CCTV", r"(?:c[aá]maras?(?:\s+(?:cctv|ip|de\s+seguridad|domo|bala))?|cctv)", ("cámara", "camara", "cctv")),
    ("servidores", r"(?:servidores?|servers?)", ("servidor", "server", "poweredge", "proliant")),
    ("routers", r"(?:routers?|enrutadores?)", ("router", "enrutador", "mikrotik")),
    ("impresoras", r"(?:impresoras?|multifuncionales?)", ("impresora", "multifuncional")),
    ("aires acondicionados", r"(?:aires?\s+acondicionados?|climatizaci[oó]n|chillers?)", ("aire", "climatiz", "chiller", "split")),
    ("monitores multiparámetro", r"(?:monitores?\s+multip[aá]rametros?)", ("multiparámetro", "multiparametro", "monitor")),
    ("desfibriladores", r"(?:desfibrilador(?:es)?(?:\s+dea|\s+bif[aá]sicos?)?)", ("desfibrilador", "dea")),
    ("autoclaves/esterilizadores", r"(?:autoclaves?|esterilizador(?:es)?)", ("autoclave", "esterilizador")),
    ("ecógrafos", r"(?:ec[oó]grafos?|ultrasonidos?)", ("ecógrafo", "ecografo", "ultrasonido")),
    ("camas clínicas", r"(?:camas?\s+cl[ií]nicas?|camillas?)", ("cama", "camilla")),
    ("plantas eléctricas/generadores", r"(?:plantas?\s+el[eé]ctricas?|generador(?:es)?|grupos?\s+electr[oó]genos?)", ("planta", "generador", "electrógeno", "electrogeno")),
    ("tableros de transferencia (ATS)", r"(?:tableros?\s+de\s+transferencia(?:\s+autom[aá]tica)?|\bats\b)", ("transferencia", "ats", "tablero")),
    ("transformadores eléctricos", r"(?:transformador(?:es)?(?:\s+el[eé]ctricos?)?)", ("transformador",)),
    ("vehículos/ambulancias", r"(?:ambulancias?|veh[ií]culos?|camiones?|autobuses?)", ("ambulancia", "vehículo", "vehiculo", "camión", "camion", "autobús")),
)

_SPANISH_NUM_WORDS = {
    "un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4,
    "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10,
    "once": 11, "doce": 12, "quince": 15, "dieciocho": 18, "veinte": 20,
    "veinticuatro": 24, "treinta": 30, "cuarenta": 40, "cincuenta": 50,
}


def _extract_generic_required_items(
    proj_txt: str,
) -> list[tuple[int, str, tuple[str, ...]]]:
    """Extrae requerimientos cuantificados dinámicos de proyectos distintos a laboratorio 10+1."""
    reqs: list[tuple[int, str, tuple[str, ...]]] = []
    low = (proj_txt or "").lower()
    for label, cat_pat, kw_tuple in _GENERIC_SCOPE_CATEGORIES:
        m = re.search(
            rf"(?:([a-záéíóú]+)\s*\(\s*(\d+)\s*\)|(\d+)|([a-záéíóú]+))\s+{cat_pat}\b",
            low,
        )
        if not m:
            continue
        qty: int | None = None
        if m.group(2):
            qty = int(m.group(2))
        elif m.group(3):
            qty = int(m.group(3))
        else:
            word = (m.group(1) or m.group(4) or "").lower()
            qty = _SPANISH_NUM_WORDS.get(word)
        if qty and qty > 0:
            reqs.append((qty, label, kw_tuple))
    return reqs


class DeterministicAuditor:
    """Ejecuta las 7 validaciones deterministas obligatorias sobre una propuesta."""

    def __init__(self, openrouter_client: OpenRouterClient | None = None) -> None:
        self.openrouter_client = openrouter_client

    def check_arithmetic(
        self,
        proposal: IngestedProposal,
        tolerance: Decimal | None = None,
    ) -> ArithmeticCheckResult:
        """Verifica Cantidad * Precio Unitario y suma exacta con soporte IVA/descuentos/IGTF/VES."""
        effective_tol = (
            tolerance
            if tolerance is not None
            else (Decimal("2.00") if _is_ves_currency(proposal.currency) else _TOLERANCE)
        )
        line_errors: list[str] = []
        sum_subtotals = Decimal("0.00")
        discount_rows_sum = Decimal("0.00")
        tax_rows_sum = Decimal("0.00")
        has_explicit_tax_rows = False

        for item in proposal.line_items:
            row_kind = _classify_financial_item(item.item_name)
            if row_kind in {"subtotal", "total"}:
                continue

            expected = (item.quantity * item.unit_price).quantize(Decimal("0.01"))
            decl_line = (
                item.declared_subtotal.quantize(Decimal("0.01"))
                if item.declared_subtotal is not None
                else None
            )

            if row_kind == "discount":
                amt = abs(decl_line if decl_line is not None else expected)
                discount_rows_sum += amt
                if decl_line is not None and abs(abs(expected) - amt) > effective_tol:
                    line_errors.append(
                        f"'{item.item_name}': descuento declarado {decl_line} != esperado {expected}."
                    )
                continue

            if row_kind == "tax":
                amt = decl_line if decl_line is not None else expected
                tax_rows_sum += max(Decimal("0.00"), amt)
                has_explicit_tax_rows = True
                if decl_line is not None and abs(expected - decl_line) > effective_tol:
                    line_errors.append(
                        f"'{item.item_name}': impuesto declarado {decl_line} != esperado {expected}."
                    )
                continue

            sum_subtotals += expected
            if decl_line is not None:
                diff_line = abs(expected - decl_line)
                if diff_line > effective_tol:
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
            net_items = max(Decimal("0.00"), sum_subtotals - discount_rows_sum)
            base_with_explicit_taxes = (net_items + tax_rows_sum).quantize(Decimal("0.01"))
            diff_total = abs(base_with_explicit_taxes - declared)

            if diff_total > effective_tol:
                full_text = _full_proposal_text(proposal).lower()
                # Detectar posible descuento comercial en porcentaje si no vino como fila aparte
                net_candidates = [net_items]
                disc_pct_m = re.search(
                    r"descuento(?:\s+comercial)?[^.\n%]{0,30}?\b(\d{1,2}(?:\.\d+)?)\s*%",
                    full_text,
                )
                if disc_pct_m and discount_rows_sum == Decimal("0.00"):
                    dpct = Decimal(disc_pct_m.group(1))
                    if Decimal("0") < dpct < Decimal("50"):
                        net_candidates.append(
                            (sum_subtotals * (Decimal("1") - dpct / Decimal("100"))).quantize(
                                Decimal("0.01")
                            )
                        )
                else:
                    disc_amt_m = re.search(
                        r"descuento(?:\s+comercial)?[^.\n]{0,30}?[-]\s*(?:US\$|USD|\$|Bs\.?|VES)?\s*([\d.,]+)",
                        full_text,
                    )
                    if disc_amt_m and discount_rows_sum == Decimal("0.00"):
                        damt = _parse_money_str(disc_amt_m.group(1))
                        if damt is not None and damt > Decimal("0"):
                            net_candidates.append(
                                max(Decimal("0.00"), sum_subtotals - damt).quantize(
                                    Decimal("0.01")
                                )
                            )

                has_iva = "iva" in full_text or "i.v.a" in full_text
                has_igtf = "igtf" in full_text or "i.g.t.f" in full_text
                candidates: list[Decimal] = []
                for nc in net_candidates:
                    candidates.append(nc)
                    if has_iva:
                        with_iva = (nc * Decimal("1.16")).quantize(Decimal("0.01"))
                        candidates.append(with_iva)
                        if has_igtf:
                            candidates.append(
                                (with_iva * Decimal("1.03")).quantize(Decimal("0.01"))
                            )
                            candidates.append(
                                (nc * Decimal("1.19")).quantize(Decimal("0.01"))
                            )
                    elif has_igtf:
                        candidates.append((nc * Decimal("1.03")).quantize(Decimal("0.01")))
                if has_explicit_tax_rows and has_igtf:
                    candidates.append(
                        (base_with_explicit_taxes * Decimal("1.03")).quantize(Decimal("0.01"))
                    )

                if any(abs(cand - declared) <= effective_tol for cand in candidates):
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
            tolerance=effective_tol,
        )

    def check_scope(
        self,
        proposal: IngestedProposal,
        project: ProjectRequirement | None = None,
    ) -> ScopeCheckResult:
        """Verifica alcance dinámico (laboratorio con N estaciones o proyecto general)."""
        full_text = _full_proposal_text(proposal)
        low = full_text.lower()

        if not _is_lab_project(project):
            proj_txt = (project.visible_text if project else "").lower()
            has_items = len(proposal.line_items) > 0 or (
                proposal.declared_total is not None
                and proposal.declared_total > Decimal("0")
            )
            requires_inst = bool(
                re.search(r"instalaci[oó]n|puesta\s+en\s+marcha|montaje", proj_txt)
            )
            excludes_inst = bool(
                re.search(
                    r"no\s+incluye\s+instalaci[oó]n|sin\s+instalaci[oó]n|retiro\s+en\s+tienda",
                    low,
                )
            )
            requires_ats = bool(
                re.search(r"transferencia\s+autom[aá]tica|\bats\b", proj_txt)
            )
            excludes_ats = bool(
                re.search(
                    r"no\s+incluye\s+(?:tablero|ats|transferencia)|sin\s+(?:tablero|ats|transferencia)",
                    low,
                )
            )
            missing_generic: list[str] = []
            if not has_items:
                missing_generic.append("La propuesta no detalla ítems ni monto total cotizado")
            if requires_inst and excludes_inst:
                missing_generic.append("Excluye instalación exigida por el proyecto")
            if requires_ats and excludes_ats:
                missing_generic.append(
                    "Excluye tablero de transferencia automática (ATS) exigido por el proyecto"
                )

            covered_kws: set[str] = set()
            for req_qty, label, kw_tuple in _extract_generic_required_items(proj_txt):
                covered_kws.update(kw_tuple)
                found_qty = 0
                for item in proposal.line_items:
                    seg = f"{item.item_name} {item.specification}".lower()
                    if any(kw in seg for kw in kw_tuple):
                        found_qty += int(item.quantity)
                if found_qty == 0 and any(kw in low for kw in kw_tuple):
                    for kw in kw_tuple:
                        m_q = re.search(rf"\b(\d+)\s*{re.escape(kw)}", low)
                        if m_q:
                            found_qty = max(found_qty, int(m_q.group(1)))
                if found_qty == 0:
                    missing_generic.append(
                        f"Falta ítem exigido por el proyecto: {req_qty} {label}"
                    )
                elif found_qty < req_qty:
                    missing_generic.append(
                        f"Cantidad insuficiente de {label} ({found_qty}/{req_qty})"
                    )

            if project and project.items_requeridos:
                for req in project.items_requeridos:
                    req_qty = req.get("quantity")
                    kws = [str(k).lower() for k in (req.get("keywords") or []) if str(k).strip()]
                    if not req_qty or not kws:
                        continue
                    if any(any(c in kw or kw in c for c in covered_kws) for kw in kws):
                        continue
                    found_qty = 0
                    for item in proposal.line_items:
                        seg = f"{item.item_name} {item.specification}".lower()
                        if any(kw in seg for kw in kws):
                            found_qty += int(item.quantity)
                    if found_qty == 0 and any(kw in low for kw in kws):
                        found_qty = 1
                    if found_qty == 0:
                        missing_generic.append(
                            f"Falta ítem exigido por el proyecto: {req_qty} {req.get('item', '')}"
                        )
                    elif found_qty < int(req_qty):
                        missing_generic.append(
                            f"Cantidad insuficiente de {req.get('item', '')} ({found_qty}/{req_qty})"
                        )

            return ScopeCheckResult(
                passed=len(missing_generic) == 0,
                student_stations_found=0,
                teacher_stations_found=0,
                has_monitors=True,
                has_keyboards=True,
                has_mice=True,
                has_electrical_protection=True,
                has_delivery_and_installation=not excludes_inst,
                missing_items=missing_generic,
            )

        req_students = (
            project.student_stations_required
            if project and project.student_stations_required is not None
            else 10
        )
        req_teacher = (
            project.teacher_stations_required
            if project and project.teacher_stations_required is not None
            else 1
        )

        _DISAGG_COMPONENT_KWS = (
            "procesador",
            "cpu",
            "placa",
            "ram",
            "memoria",
            "almacenamiento",
            "disco",
            "nvme",
            "ssd",
            "gpu",
            "gráfica",
            "grafica",
            "gabinete",
            "chasis",
            "fuente",
            "psu",
            "monitor",
            "teclado",
            "ratón",
            "raton",
            "mouse",
            "protección",
            "proteccion",
            "ups",
            "avr",
            "regulador",
        )
        student_bundle_count = 0
        student_component_max = 0
        teacher_bundle_count = 0
        teacher_component_max = 0
        unlabeled_core_pc_max = 0

        for item in proposal.line_items:
            nm = item.item_name.lower()
            qty_i = int(item.quantity)
            is_disagg = any(k in nm for k in _DISAGG_COMPONENT_KWS)
            is_student = bool(
                re.search(r"(?:estudiant|alumno|aprendiz|\[\s*est\b)", nm)
            )
            is_teacher = bool(
                re.search(r"(?:docent|profesor|instructor|maestr|\[\s*doc\b)", nm)
            )
            if is_student:
                if is_disagg:
                    student_component_max = max(student_component_max, qty_i)
                else:
                    student_bundle_count += qty_i
            elif is_teacher:
                if is_disagg:
                    teacher_component_max = max(teacher_component_max, qty_i)
                else:
                    teacher_bundle_count += qty_i
            elif any(k in nm for k in ("procesador", "cpu", "placa")):
                unlabeled_core_pc_max = max(unlabeled_core_pc_max, qty_i)

        student_count = student_bundle_count + student_component_max
        teacher_count = teacher_bundle_count + teacher_component_max

        if student_count == 0:
            for pat in (
                r"(?:estudiantes?|est\.?|alumnos?|aprendices)[^()\n]{0,30}\(\s*(\d+)\s*x?\b",
                r"\(\s*(\d+)\s*(?:est\.?|estudiantes?|alumnos?)\b",
                r"(\d+)\s*(?:pcs?|computadoras?|equipos?|estaciones?|est\.?)\s*(?:para\s+)?(?:estudiantes?|alumnos?|aprendices)?",
            ):
                m = re.search(pat, low)
                if m:
                    cand = int(m.group(1))
                    if cand >= 1:
                        student_count = cand
                        break
        if student_count == 0 and unlabeled_core_pc_max > 0:
            student_count = unlabeled_core_pc_max

        if teacher_count == 0:
            for pat in (
                r"(?:docentes?|doc\.?|profesores?|instructores?)[^()\n]{0,30}\(\s*(\d+)\s*x?\b",
                r"(\d+)\s*(?:pc|computadora|equipo|estaci[oó]n|doc\.?)\s*(?:para\s+)?(?:docente|profesor|instructor)",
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
            re.search(
                r"no\s+incluye\s+instalaci[oó]n|sin\s+instalaci[oó]n|retiro\s+en\s+tienda",
                low,
            )
        ) and bool(
            re.search(
                r"instalaci[oó]n|\binst\b|puesta\s+en\s+marcha|montaje|"
                r"entrega\s+y\s+configuraci[oó]n|configuraci[oó]n\s+en\s+sitio",
                low,
            )
        )

        # Verificar totales acumulados de líneas dedicadas a periféricos/protección
        # (soporta desgloses separados de [Est.] + [Doc.] y PC Docente completo empaquetado).
        total_req = req_students + req_teacher
        insufficient_periph_items: list[str] = []
        dedicated_monitor_qty = 0
        dedicated_keyboard_qty = 0
        dedicated_mouse_qty = 0
        dedicated_prot_qty = 0
        per_unit_covered = False

        # Estación docente completa empaquetada (sin renglones dedicados de periféricos [Doc.])
        has_teacher_bundle_only = teacher_bundle_count > 0 and teacher_component_max == 0
        bundle_bonus = teacher_bundle_count if has_teacher_bundle_only else 0

        for item in proposal.line_items:
            nm = item.item_name.lower()
            spec = item.specification.lower()
            if any(k in nm for k in ("estaci", "pc", "computadora", "equipo", "workstation")) and not any(
                k in nm for k in ("monitor", "teclado", "ratón", "raton", "mouse", "protección", "proteccion", "ups", "avr", "regulador")
            ):
                continue
            combined_item = f"{nm} {spec}"
            if re.search(
                rf"\b(?:por\s+puesto|cada|kit|lote|combo|incluid[oa]|para\s+(?:los|las)\s+\d+|{total_req})\b",
                combined_item,
            ):
                per_unit_covered = True
                continue
            if int(item.quantity) == 1 and item.unit_price == Decimal("0"):
                continue
            qty_i = int(item.quantity)
            if qty_i <= 0:
                continue
            if "monitor" in nm:
                dedicated_monitor_qty += qty_i
            if "teclado" in nm:
                dedicated_keyboard_qty += qty_i
            if "ratón" in nm or "raton" in nm or "mouse" in nm:
                dedicated_mouse_qty += qty_i
            if any(k in nm for k in ("ups", "avr", "regulador", "protector", "supresor", "protección", "proteccion")):
                dedicated_prot_qty += qty_i

        if not per_unit_covered:
            if 0 < dedicated_monitor_qty and (dedicated_monitor_qty + bundle_bonus) < total_req:
                has_monitors = False
                insufficient_periph_items.append(
                    f"Monitores insuficientes ({dedicated_monitor_qty}/{total_req})"
                )
            if 0 < dedicated_keyboard_qty and (dedicated_keyboard_qty + bundle_bonus) < total_req:
                has_keyboards = False
                insufficient_periph_items.append(
                    f"Teclados insuficientes ({dedicated_keyboard_qty}/{total_req})"
                )
            if 0 < dedicated_mouse_qty and (dedicated_mouse_qty + bundle_bonus) < total_req:
                has_mice = False
                insufficient_periph_items.append(
                    f"Ratones insuficientes ({dedicated_mouse_qty}/{total_req})"
                )
            if 0 < dedicated_prot_qty and (dedicated_prot_qty + bundle_bonus) < total_req:
                has_protection = False
                insufficient_periph_items.append(
                    f"Protectores/UPS insuficientes ({dedicated_prot_qty}/{total_req})"
                )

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
            missing.append("Monitores no especificados o insuficientes")
        if not has_keyboards:
            missing.append("Teclados no especificados o insuficientes")
        if not has_mice:
            missing.append("Ratones no especificados o insuficientes")
        if not has_protection:
            missing.append("Protección eléctrica (UPS/AVR) no especificada o insuficiente")
        if not has_installation:
            missing.append("Instalación / puesta en marcha en sitio no incluida")
        for extra_msg in insufficient_periph_items:
            if extra_msg not in missing:
                missing.append(extra_msg)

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
        is_lga1700_cpu = bool(
            re.search(r"core\s+i[3579]-1[234]\d{3}|lga\s*1700", low)
        )
        is_lga1200_cpu = bool(
            re.search(r"core\s+i[3579]-1[01]\d{3}|lga\s*1200", low)
        )
        is_lga1851_cpu = bool(
            re.search(r"core\s+ultra\s+(?:[579]\s*)?2\d{2}|lga\s*1851", low)
        )

        has_am4_board = bool(
            re.search(r"\b(?:a320|a520|b450|b550|x570)\w*\b|socket\s+am4", low)
        )
        has_am5_board = bool(
            re.search(r"\b(?:a620|b650|x670|b850|x870)\w*\b|socket\s+am5", low)
        )
        has_lga1200_board = bool(
            re.search(
                r"\b(?:h410|b460|h470|z490|h510|b560|h570|z590)[-\w]*\b|lga\s*1200",
                low,
            )
        )
        has_lga1151_board = bool(
            re.search(
                r"\b(?:h110|b150|h170|z170|b250|h270|z270|h310|b360|b365|h370|z370|z390)[-\w]*\b|lga\s*1151",
                low,
            )
        )
        has_lga1700_board = bool(
            re.search(
                r"\b(?:h610|b660|h670|z690|b760|h770|z790)[-\w]*\b|lga\s*1700",
                low,
            )
        )
        has_lga1851_board = bool(
            re.search(r"\b(?:h810|b860|z890)[-\w]*\b|lga\s*1851", low)
        )

        # Detectar explícitamente RAM DDR4/DDR5 vs placa DDR4/DDR5
        ram_ddr4 = bool(
            re.search(r"(?:ram|memoria)[^|\n;]{0,30}\bddr4\b|\bddr4\s+\d{3,4}\s*mhz|\b\d+gb\s+ddr4\b", low)
        )
        ram_ddr5 = bool(
            re.search(r"(?:ram|memoria)[^|\n;]{0,30}\bddr5\b|\bddr5\s+\d{3,4}\s*mhz|\b\d+gb\s+ddr5\b", low)
        )
        board_ddr4_only = bool(
            re.search(
                r"(?:placa|motherboard|expansi[oó]n|b760m[^\n|]*d4|h610m[^\n|]*d4|b660m[^\n|]*d4)[^\n|]*(?:\bd4\b|\(ddr4\)|ddr4)",
                low,
            )
            or re.search(r"\b(?:h610|b660|h670|z690|b760|h770|z790)[-\w]*\s+(?:d4|ddr4)\b", low)
        )
        board_ddr5_only = bool(
            has_am5_board
            or has_lga1851_board
            or re.search(
                r"(?:placa|motherboard|expansi[oó]n|b760m|b660m|z690|z790)[^\n|]*\(\s*ddr5\s*\)",
                low,
            )
            or re.search(r"\b(?:h610|b660|h670|z690|b760|h770|z790)[-\w]*\s+(?:d5|ddr5)\b", low)
        )

        if is_am5_cpu and ((has_am4_board or has_lga1151_board) and not has_am5_board):
            issues.append(
                f"{label}: CPU Socket AM5 incompatible con placa madre AM4/LGA1151 ({segment[:120]})"
            )
        if is_am5_cpu and ram_ddr4:
            issues.append(f"{label}: CPU Socket AM5 exige memoria DDR5, incompatible con DDR4")
        if is_am4_cpu and (has_am5_board or has_lga1151_board):
            issues.append(f"{label}: CPU Socket AM4 incompatible con placa madre ofertada")
        if is_am4_cpu and ram_ddr5:
            issues.append(f"{label}: CPU Socket AM4 incompatible con memoria DDR5")
        if is_lga1700_cpu and (
            has_am4_board or has_am5_board or has_lga1200_board or has_lga1151_board or has_lga1851_board
        ):
            issues.append(f"{label}: CPU Intel LGA1700 incompatible con placa madre ofertada")
        if is_lga1200_cpu and (
            has_am4_board or has_am5_board or has_lga1700_board or has_lga1151_board or has_lga1851_board
        ):
            issues.append(f"{label}: CPU Intel LGA1200 incompatible con placa madre ofertada")
        if is_lga1200_cpu and ram_ddr5:
            issues.append(f"{label}: CPU Intel LGA1200 incompatible con memoria DDR5")
        if is_lga1851_cpu and (
            has_am4_board or has_am5_board or has_lga1200_board or has_lga1151_board or has_lga1700_board
        ):
            issues.append(f"{label}: CPU Intel LGA1851 incompatible con placa madre ofertada")
        if is_lga1851_cpu and (ram_ddr4 or board_ddr4_only):
            issues.append(f"{label}: CPU Intel LGA1851 exige DDR5, incompatible con DDR4")
        if board_ddr4_only and ram_ddr5:
            issues.append(
                f"{label}: Memoria RAM DDR5 incompatible con placa madre exclusiva DDR4 (D4)"
            )
        if board_ddr5_only and ram_ddr4:
            issues.append(
                f"{label}: Memoria RAM DDR4 incompatible con placa madre exclusiva DDR5"
            )

        has_consumer_board = (
            has_am4_board
            or has_am5_board
            or has_lga1200_board
            or has_lga1151_board
            or has_lga1700_board
            or has_lga1851_board
            or bool(re.search(r"\b(?:atx|micro-?atx|matx)\b", low))
        )
        is_laptop_or_mini = bool(
            re.search(r"\b(?:laptop|port[aá]til|notebook|mini-?pc|nuc|all-?in-?one)\b", low)
        )
        if has_consumer_board and not is_laptop_or_mini and re.search(r"\bso-?dimm\b", low):
            issues.append(
                f"{label}: Memoria SODIMM de laptop incompatible con ranuras DIMM de placa de escritorio"
            )

        is_server_platform = bool(
            re.search(r"\b(?:xeon|epyc|threadripper|servidor|server|wrx\d0|trx\d0)\b", low)
        )
        if (
            has_consumer_board
            and not is_server_platform
            and re.search(
                r"\b(?:ecc\s+rdimm|rdimm|lrdimm|ecc\s+registrad[ao]|registered\s+ecc)\b",
                low,
            )
        ):
            issues.append(
                f"{label}: Memoria de servidor ECC RDIMM incompatible con placa madre de escritorio"
            )

        # Módulos DIMM y capacidad máxima de RAM
        slots_match = re.search(r"(\d+)\s*x?\s*dimm|(\d+)\s*slots?\b", low)
        if slots_match:
            board_slots = int(slots_match.group(1) or slots_match.group(2))
            for dm in re.finditer(r"(\d+)\s*x\s*(\d+)\s*gb", low):
                modules_qty = int(dm.group(1))
                module_cap = int(dm.group(2))
                if module_cap in (4, 8, 16, 32, 64, 128) and modules_qty <= 8:
                    if modules_qty > board_slots:
                        issues.append(
                            f"{label}: Kit RAM de {modules_qty} módulos excede los {board_slots} slots DIMM de la placa"
                        )
                        break

        max_ram_match = re.search(
            r"(?:m[áa]x(?:imo)?\.?|hasta|soporta\s+(?:hasta\s+)?)\s*(\d+)\s*gb\b",
            low,
        )
        total_ram_match = re.search(r"(?:ram:\s*|memoria[^0-9]{0,10})(\d+)\s*gb\b", low)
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

        # Longitud de GPU (mm) vs espacio disponible en gabinete
        gpu_len_m = re.search(
            r"(?:gpu|tarjeta\s+gr[áa]fica|rtx\s+\d{4}|rx\s+\d{4})[^|\n;]{0,50}?\b(\d{3})\s*mm\b|"
            r"\b(\d{3})\s*mm\b[^|\n;]{0,25}(?:gpu|largo|longitud)",
            low,
        )
        case_gpu_max_m = re.search(
            r"(?:gabinete|case|chasis)[^|\n;]{0,70}?(?:m[áa]x(?:imo)?\.?\s*(?:gpu)?|gpu\s+hasta|soporta\s+gpu\s+(?:de\s+)?(?:hasta\s+)?|espacio\s+gpu)\s*(\d{3})\s*mm\b",
            low,
        )
        if gpu_len_m and case_gpu_max_m:
            gpu_mm = int(gpu_len_m.group(1) or gpu_len_m.group(2))
            max_case_mm = int(case_gpu_max_m.group(1))
            if gpu_mm > max_case_mm:
                issues.append(
                    f"{label}: Tarjeta gráfica de {gpu_mm}mm excede el espacio máximo del gabinete ({max_case_mm}mm)"
                )
        elif re.search(
            r"(?:rtx\s*(?:3060|3070|3080|4060|4070|4080|4090|5060|5070)|rx\s*7[6789]00|triple\s*fan)",
            low,
        ) and re.search(
            r"gabinete[^|\n;]{0,40}\b(?:slim|sff|low\s*profile)\b",
            low,
        ) and not re.search(r"gpu[^|\n;]{0,30}low\s*profile", low):
            issues.append(
                f"{label}: Tarjeta gráfica de tamaño completo incompatible con gabinete Slim/SFF"
            )

        return issues

    def _check_domain_compatibility(
        self,
        proposal: IngestedProposal,
        project: ProjectRequirement | None,
    ) -> list[str]:
        """Evalúa compatibilidad eléctrica, normativa y operativa para cualquier rubro."""
        if project is None:
            return []
        rubro = _resolve_project_rubro(project)
        proj_txt = f"{project.title}\n{project.visible_text}".lower()
        prop_txt = _full_proposal_text(proposal).lower()
        issues: list[str] = []

        # 1. Frecuencia eléctrica nacional 60Hz vs equipos 50Hz
        expects_60hz = bool(
            re.search(r"\b60\s*hz\b", proj_txt)
            or rubro in {"energia_electrica", "climatizacion_hvac", "salud_hospitales"}
        )
        if (
            expects_60hz
            and re.search(r"\b50\s*hz\b", prop_txt)
            and not re.search(r"50\s*/\s*60\s*hz|60\s*/\s*50\s*hz|60\s*hz", prop_txt)
        ):
            issues.append(
                "Incompatibilidad de frecuencia eléctrica: equipo ofertado a 50Hz frente a red de 60Hz"
            )

        # 2. Fases (trifásico vs monofásico)
        if (
            re.search(r"\btrif[aá]sic[oa]\b", proj_txt)
            and re.search(r"\bmonof[aá]sic[oa]\b", prop_txt)
            and not re.search(r"\btrif[aá]sic[oa]\b", prop_txt)
        ):
            issues.append(
                "Incompatibilidad de fases: el proyecto exige sistema trifásico y se oferta monofásico"
            )

        # 3. Tensión eléctrica (440V / 220V vs 110V exclusivo)
        if (
            re.search(r"\b(?:220|240|440|480)\s*v\b", proj_txt)
            and re.search(r"\b(?:solo\s+)?110\s*v\b", prop_txt)
            and not re.search(r"\b(?:220|240|440|480|110\s*/\s*220)\s*v\b", prop_txt)
        ):
            issues.append(
                "Incompatibilidad de voltaje: equipo limitado a 110V frente a requerimiento 220V/440V"
            )

        # 4. Normativa clínica / sanitaria (Salud y Hospitales)
        if rubro == "salud_hospitales" or "registro sanitario" in proj_txt or "mpps" in proj_txt:
            m_clin = re.search(
                r"sin\s+registro\s+sanitario|no\s+posee\s+registro\s+sanitario|"
                r"uso\s+(?:exclusivo\s+)?veterinario|solo\s+para\s+investigaci[oó]n|"
                r"reactivos?\s+incompatibles?|sistema\s+cerrado\s+incompatible",
                prop_txt,
            )
            if m_clin:
                issues.append(
                    f"Incompatibilidad normativa/clínica: {m_clin.group(0)}"
                )

        # 5. Normativa COVENIN / obras civiles
        if rubro == "obras_infraestructura" or "covenin" in proj_txt:
            m_obr = re.search(
                r"no\s+cumple\s+covenin|fuera\s+de\s+(?:la\s+)?norma\s+covenin|"
                r"uso\s+residencial\s+ligero",
                prop_txt,
            )
            if m_obr:
                issues.append(
                    f"Incompatibilidad normativa COVENIN/infraestructura: {m_obr.group(0)}"
                )

        return issues

    def check_hardware_compatibility(
        self,
        proposal: IngestedProposal,
        project: ProjectRequirement | None = None,
    ) -> HardwareCompatibilityResult:
        """Valida compatibilidad física/lógica en TI y compatibilidad técnica/normativa multisectorial."""
        issues: list[str] = []
        case_specs = [
            f"{it.item_name} | {it.specification}"
            for it in proposal.line_items
            if any(k in f"{it.item_name} {it.specification}".lower() for k in ("gabinete", "chasis", "case"))
            and not any(k in it.item_name.lower() for k in ("estación", "estacion", "pc", "workstation"))
        ]
        case_ctx = " | ".join(case_specs)
        station_items = [
            item
            for item in proposal.line_items
            if any(k in item.item_name.lower() for k in ("estación", "estacion", "pc", "workstation"))
        ]
        if station_items:
            for item in station_items:
                segment = f"{item.item_name} | {item.specification}"
                if case_ctx:
                    segment = f"{segment} | {case_ctx}"
                issues.extend(self._check_segment_hardware(segment, item.item_name))
        else:
            issues.extend(self._check_segment_hardware(_full_proposal_text(proposal), "Propuesta"))

        issues.extend(self._check_domain_compatibility(proposal, project))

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

    def _check_generic_domain_capacity(
        self,
        proposal: IngestedProposal,
        project: ProjectRequirement | None,
    ) -> list[str]:
        """Valida dimensionamiento de capacidad (kVA, kW, BTU/toneladas, autonomía) en rubros no-PC."""
        if project is None:
            return []
        proj_txt = f"{project.title}\n{project.visible_text}".lower()
        prop_txt = _full_proposal_text(proposal).lower()
        issues: list[str] = []

        # 1. Generación / Energía eléctrica (kVA o kW)
        req_kva_vals = [int(float(m.group(1))) for m in re.finditer(r"(\d+(?:\.\d+)?)\s*kva\b", proj_txt)]
        prop_kva_vals = [int(float(m.group(1))) for m in re.finditer(r"(\d+(?:\.\d+)?)\s*kva\b", prop_txt)]
        if req_kva_vals and prop_kva_vals:
            req_kva = max(req_kva_vals)
            prop_kva = max(prop_kva_vals)
            if prop_kva < req_kva:
                issues.append(
                    f"Capacidad eléctrica ofertada ({prop_kva} kVA) insuficiente frente al requerimiento ({req_kva} kVA)"
                )

        # 2. Climatización HVAC (BTU / Toneladas de refrigeración TR)
        req_btu_vals = [int(m.group(1).replace(",", "").replace(".", "")) for m in re.finditer(r"(\d{2,3}(?:[.,]\d{3})+|\d{5,6})\s*btu\b", proj_txt)]
        req_btu_vals += [int(float(m.group(1)) * 12000) for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:toneladas?|tr)\b", proj_txt)]
        prop_btu_vals = [int(m.group(1).replace(",", "").replace(".", "")) for m in re.finditer(r"(\d{2,3}(?:[.,]\d{3})+|\d{5,6})\s*btu\b", prop_txt)]
        prop_btu_vals += [int(float(m.group(1)) * 12000) for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:toneladas?|tr)\b", prop_txt)]
        if req_btu_vals and prop_btu_vals:
            req_btu = max(req_btu_vals)
            prop_btu = max(prop_btu_vals)
            if prop_btu < req_btu:
                issues.append(
                    f"Capacidad térmica ofertada ({prop_btu:,} BTU) insuficiente frente a {req_btu:,} BTU requeridos"
                )

        # 3. Autonomía operativa (horas)
        m_req_aut = re.search(r"autonom[ií]a\s+(?:m[ií]nima\s+)?(?:de\s+)?(\d+)\s*h", proj_txt)
        m_prop_aut = re.search(r"autonom[ií]a\s+(?:de\s+)?(\d+)\s*h", prop_txt)
        if m_req_aut and m_prop_aut:
            if int(m_prop_aut.group(1)) < int(m_req_aut.group(1)):
                issues.append(
                    f"Autonomía ofertada ({m_prop_aut.group(1)}h) inferior al mínimo exigido ({m_req_aut.group(1)}h)"
                )

        return issues

    def check_power_capacity(
        self,
        proposal: IngestedProposal,
        project: ProjectRequirement | None = None,
    ) -> PowerCapacityResult:
        """Valida dimensionamiento eléctrico/operativo (PSU/UPS en TI o kVA/BTU/autonomía por rubro)."""
        full = _full_proposal_text(proposal)
        low = full.lower()
        protection_type = _classify_protection(full)
        is_lab = _is_lab_project(project)
        if not is_lab and not _has_desktop_pc_hardware(full):
            domain_issues = self._check_generic_domain_capacity(proposal, project)
            return PowerCapacityResult(
                passed=len(domain_issues) == 0,
                estimated_pc_watts=0,
                detected_psu_watts=None,
                detected_ups_va=None,
                detected_ups_watts=None,
                protection_type=protection_type,
                issues=domain_issues,
            )

        cpu_tdp = _estimate_cpu_tdp(full)
        gpu_tdp = _estimate_gpu_tdp(full)
        pc_system_watts = cpu_tdp + gpu_tdp + 75
        estimated_with_monitor = pc_system_watts + 35

        issues: list[str] = []
        psu_watts: int | None = None
        psu_matches = [
            int(m.group(1))
            for m in re.finditer(
                r"(?:psu|fuente(?:\s+de\s+poder)?)[^.\n]{0,90}?(\d{3,4})\s*w\b",
                low,
            )
        ]
        if psu_matches:
            psu_watts = min(psu_matches)
            min_psu = max(450, int(pc_system_watts * 1.15))
            if psu_watts < min_psu:
                issues.append(
                    f"Fuente de poder insuficiente ({psu_watts}W frente a mínimo requerido ~{min_psu}W)"
                )

        ups_va: int | None = None
        ups_watts: int | None = None
        ups_pairs: list[tuple[int, int]] = [
            (int(m.group(1)), int(m.group(2)))
            for m in re.finditer(r"(\d{3,4})\s*va\s*/\s*(\d{3,4})\s*w\b", low)
        ]
        if ups_pairs:
            ups_va, ups_watts = min(ups_pairs, key=lambda pair: pair[1])
        else:
            va_matches = [
                int(m.group(1))
                for m in re.finditer(
                    r"(?:ups|avr|regulador|forza)[^.\n|]{0,40}?(\d{3,4})\s*va\b",
                    low,
                )
            ]
            if va_matches:
                ups_va = min(va_matches)
                ups_watts = int(ups_va * 0.6)

        if ups_watts is not None and ups_watts < estimated_with_monitor:
            issues.append(
                f"Capacidad de respaldo eléctrico insuficiente ({ups_watts}W frente a consumo estimado {estimated_with_monitor}W)"
            )

        required_units = (
            (
                (
                    project.student_stations_required
                    if project and project.student_stations_required is not None
                    else 10
                )
                + (
                    project.teacher_stations_required
                    if project and project.teacher_stations_required is not None
                    else 1
                )
            )
            if is_lab
            else 1
        )

        # Detectar trampa de un solo UPS/AVR compartido para múltiples estaciones
        if is_lab and required_units > 1 and re.search(
            r"(?:1|un|solo)\s+(?:ups|avr)\s+(?:para\s+todo|compartid[oa]|general|del\s+laboratorio)|"
            r"(?:ups|avr)\s+compartid[oa]",
            low,
        ):
            issues.append(
                f"Un solo UPS/regulador compartido es insuficiente para las {required_units} estaciones"
            )
        elif is_lab and required_units > 1:
            prot_qty_sum = 0
            prot_per_unit = False
            teacher_bundled = sum(
                int(it.quantity)
                for it in proposal.line_items
                if re.search(r"(?:docent|profesor|\[\s*doc\b)", it.item_name.lower())
                and not any(
                    k in it.item_name.lower()
                    for k in ("procesador", "ram", "memoria", "disco", "nvme", "gpu", "gabinete", "fuente", "monitor", "teclado", "ratón", "raton", "ups", "avr", "protección", "proteccion")
                )
            )
            for item in proposal.line_items:
                nm = item.item_name.lower()
                spec = item.specification.lower()
                if (
                    any(k in nm for k in ("ups", "avr", "regulador", "respaldo el", "protección el", "proteccion el"))
                    and not any(k in nm for k in ("estaci", "pc", "computadora", "equipo", "perif"))
                ):
                    if int(item.quantity) == 1 and item.unit_price == Decimal("0"):
                        continue
                    if re.search(
                        rf"\b(?:por\s+puesto|cada|kit|lote|combo|incluid[oa]|{required_units})\b",
                        f"{nm} {spec}",
                    ):
                        prot_per_unit = True
                        break
                    prot_qty_sum += int(item.quantity)
            if not prot_per_unit and 0 < prot_qty_sum and (prot_qty_sum + teacher_bundled) < required_units:
                issues.append(
                    f"Cantidad de UPS/protectores insuficiente ({prot_qty_sum} para {required_units} estaciones)"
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
        self,
        proposal: IngestedProposal,
        project: ProjectRequirement | None = None,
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

        universal_bad_patterns = (
            (
                re.compile(
                    r"\brepotenciad[oa]s?\b|\breconstruid[oa]s?\b|\bsaldos?\s+de\s+inventario\b",
                    re.I,
                ),
                "Equipos repotenciados, reconstruidos o saldos de inventario.",
            ),
            (
                re.compile(
                    r"lotes?\s+vencid[oa]s?|insumos?\s+vencid[oa]s?|\bcaducad[oa]s?\b|"
                    r"fecha\s+de\s+vencimiento\s+expirad[oa]|pr[oó]xim[oa]s?\s+a\s+vencer|"
                    r"calidad\s+inferior",
                    re.I,
                ),
                "Insumos vencidos, próximos a caducar o de calidad inferior al estándar exigido.",
            ),
        )
        for regex, msg in universal_bad_patterns:
            m = regex.search(full)
            if m:
                issues.append(
                    AuditIssue(
                        code="obsolete_or_refurbished",
                        severity="discard",
                        title="Condición usada/vencida o calidad inferior",
                        detail=msg,
                        evidence=m.group(0),
                    )
                )
                break

        rubro = _resolve_project_rubro(project)
        if not issues and (
            rubro == "climatizacion_hvac"
            or re.search(r"\b(?:aire\s+acondicionado|chiller|refrigerante)\b", full, re.I)
        ):
            r22_m = re.search(r"\br-?22\b", full, re.I)
            if r22_m:
                issues.append(
                    AuditIssue(
                        code="obsolete_or_refurbished",
                        severity="discard",
                        title="Tecnología o refrigerante obsoleto (R-22)",
                        detail="El refrigerante R-22 está descontinuado por normativa ambiental.",
                        evidence=r22_m.group(0),
                    )
                )

        if not issues and _is_lab_project(project):
            no_gpu_m = re.search(
                r"sin\s+(?:gpu|tarjeta\s+gr[áa]fica)\s+dedicada|solo\s+gr[áa]ficos?\s+integrados?",
                full,
                re.I,
            )
            if no_gpu_m:
                issues.append(
                    AuditIssue(
                        code="obsolete_or_refurbished",
                        severity="discard",
                        title="Tecnología o arquitectura obsoleta",
                        detail="Sin GPU dedicada para diseño 3D y edición de video",
                        evidence=no_gpu_m.group(0),
                    )
                )
            else:
                hdd_m = re.search(
                    r"\bhdd\b|disco\s+mec[áa]nico|5400\s*rpm|7200\s*rpm",
                    full,
                    re.I,
                )
                has_ssd = bool(re.search(r"\bssd\b|\bnvme\b|\bm\.2\b", full, re.I))
                if hdd_m and not has_ssd:
                    issues.append(
                        AuditIssue(
                            code="obsolete_or_refurbished",
                            severity="discard",
                            title="Tecnología o arquitectura obsoleta",
                            detail="Almacenamiento exclusivamente mecánico (HDD) sin unidad SSD/NVMe",
                            evidence=hdd_m.group(0),
                        )
                    )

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
        if pct_m:
            pct_str = pct_m.group(1) or pct_m.group(2) or pct_m.group(3)
            if Decimal(pct_str) >= Decimal("35"):
                issues.append(
                    AuditIssue(
                        code="abusive_cost_or_terms",
                        severity="discard",
                        title="Recargo de envío desmedido en letra pequeña",
                        detail=f"Recargo de envío del {pct_str}% sobre la factura.",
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

        rubro = _resolve_project_rubro(project)
        hardware = self.check_hardware_compatibility(proposal, project=project)
        if not hardware.passed:
            hw_title = (
                "Incompatibilidad técnica de hardware"
                if rubro == "ti_computacion"
                else "Incompatibilidad técnica / normativa"
            )
            discard_issues.append(
                AuditIssue(
                    code="hardware_incompatibility",
                    severity="discard",
                    title=hw_title,
                    detail="; ".join(hardware.issues),
                )
            )

        power = self.check_power_capacity(proposal, project=project)
        if not power.passed:
            discard_issues.append(
                AuditIssue(
                    code="insufficient_power",
                    severity="discard",
                    title="Capacidad técnica / energética insuficiente",
                    detail="; ".join(power.issues),
                )
            )

        discard_issues.extend(self.check_obsolescence_and_condition(proposal, project=project))
        discard_issues.extend(self.check_abusive_terms(proposal, financial, market_refs))

        return discard_issues, arith, scope, hardware, power
