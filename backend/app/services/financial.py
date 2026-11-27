"""Normalizador financiero multimoneda (USD/Bs. BCV) y cálculo de TCO."""

from __future__ import annotations

import re
import time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.models.audit import FinancialBreakdown
from app.models.proposal import IngestedProposal

DEFAULT_BCV_RATE_USD_VES = Decimal("50.00")
_TWO_DEC = Decimal("0.01")
_BCV_CACHE: dict[str, Any] = {"ts": 0.0, "payload": None}
_BCV_TTL_SECONDS = 1800.0
_BCV_API_URL = "https://ve.dolarapi.com/v1/dolares/oficial"


async def fetch_live_bcv_rate(
    settings: Settings | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Consulta la tasa oficial BCV vigente vía HTTPS con caché y fallback seguro."""
    now_ts = time.time()
    cached = _BCV_CACHE.get("payload")
    if (
        transport is None
        and cached is not None
        and (now_ts - float(_BCV_CACHE.get("ts", 0.0))) < _BCV_TTL_SECONDS
    ):
        return cached

    cfg = settings or get_settings()
    fallback_rate = (
        Decimal(str(cfg.bcv_rate_usd_ves))
        if cfg.bcv_rate_usd_ves > 0
        else DEFAULT_BCV_RATE_USD_VES
    )

    try:
        async with httpx.AsyncClient(timeout=4.0, transport=transport) as client:
            resp = await client.get(_BCV_API_URL)
            if resp.status_code == 200:
                data = resp.json()
                raw_val = data.get("promedio")
                if raw_val is not None:
                    rate_dec = Decimal(str(raw_val)).quantize(
                        _TWO_DEC, rounding=ROUND_HALF_UP
                    )
                    if rate_dec > Decimal("0"):
                        payload = {
                            "rate": float(rate_dec),
                            "source": "bcv_live",
                            "updated_at": str(data.get("fechaActualizacion") or ""),
                        }
                        if transport is None:
                            _BCV_CACHE["ts"] = now_ts
                            _BCV_CACHE["payload"] = payload
                        return payload
    except (httpx.HTTPError, ValueError, InvalidOperation):
        pass

    return {
        "rate": float(_q2(fallback_rate)),
        "source": "config_fallback",
        "updated_at": "",
    }

DEFAULT_EUR_TO_USD = Decimal("1.08")

_SHIPPING_PCT_RE = re.compile(
    r"(?:env[ií]o|flete|traslado|log[ií]stica)[^.\n]{0,60}?"
    r"(?:recargo|cargo|adicional|equivalente(?:\s+al)?|costo\s+extra)[^.\n]{0,25}?(\d{1,3}(?:\.\d+)?)\s*%|"
    r"(\d{1,3}(?:\.\d+)?)\s*%\s*(?:adicional|de\s+(?:recargo|flete|env[ií]o|traslado)|por\s+(?:env[ií]o|flete|traslado))"
    r"(?:\s*(?:por|sobre|de)\s+(?:env[ií]o|flete|traslado|factura))?|"
    r"(?:recargo|cargo(?:\s+adicional)?|costo\s+extra)\s+(?:de|por)\s+(?:env[ií]o|flete|traslado|log[ií]stica)[^.\n]{0,30}?(\d{1,3}(?:\.\d+)?)\s*%",
    re.I,
)
_NO_SHIPPING_RE = re.compile(
    r"no\s+incluye\s+(?:flete|env[ií]o|traslado(?:\s+regional|\s+interurbano)?)|"
    r"(?:env[ií]o|flete|traslado)[^.\n]{0,45}(?:por\s+(?:tu\s+|su\s+)?cuenta|a\s+cargo\s+del\s+cliente|aparte|adicional(?:es)?|no\s+incluido)",
    re.I,
)
_EXPLICIT_SHIPPING_AMOUNT_RE = re.compile(
    r"(?:flete|env[ií]o|traslado)[^.\n]{0,45}?(US\$|USD|\$|Bs\.?|VES|€|EUR)?\s*([\d.,]+)",
    re.I,
)
_EXPLICIT_INSTALL_AMOUNT_RE = re.compile(
    r"(?:instalaci[oó]n(?:\s+en\s+sitio)?|puesta\s+en\s+marcha|montaje)[^.\n]{0,45}?(US\$|USD|\$|Bs\.?|VES|€|EUR)\s*([\d.,]+)",
    re.I,
)
_UNINCLUDED_IVA_RE = re.compile(
    r"(?:no\s+incluye\s+iva|m[aá]s\s+iva|\+\s*iva(?:\s*\(16%\))?)",
    re.I,
)
_BS_SURCHARGE_RE = re.compile(
    r"pagos?\s+en\s+bs\.?[^.\n;]*bcv[^.\n;]*",
    re.I,
)


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)


def _is_ves_currency(currency: str) -> bool:
    c = (currency or "USD").strip().upper()
    return c in {"VES", "BS", "BS.", "BOLIVARES", "BOLÍVARES"}


def _is_eur_currency(currency: str) -> bool:
    c = (currency or "USD").strip().upper()
    return c in {"EUR", "EURO", "EUROS", "€"}


def convert_amount_to_usd(
    amount: Decimal, currency: str, bcv_rate: Decimal
) -> Decimal:
    """Convierte un monto desde VES/EUR/USD a USD exacto con Decimal."""
    if _is_ves_currency(currency):
        eff_rate = bcv_rate if bcv_rate > Decimal("0") else DEFAULT_BCV_RATE_USD_VES
        return _q2(amount / eff_rate)
    if _is_eur_currency(currency):
        return _q2(amount * DEFAULT_EUR_TO_USD)
    return _q2(amount)


def _parse_currency_symbol(raw_cur: str | None, default_currency: str) -> str:
    cur = (raw_cur or "").strip().upper()
    if not cur:
        return default_currency
    if cur in {"$", "US$", "USD"}:
        return "USD"
    if "BS" in cur or cur == "VES":
        return "VES"
    if cur in {"€", "EUR"}:
        return "EUR"
    return default_currency


def _parse_money_str(raw_num: str) -> Decimal | None:
    token = (raw_num or "").strip().rstrip(".,")
    if not token:
        return None
    if "," in token and "." in token:
        token = (
            token.replace(".", "").replace(",", ".")
            if token.rfind(",") > token.rfind(".")
            else token.replace(",", "")
        )
    elif "," in token:
        parts = token.split(",")
        token = (
            token.replace(",", ".")
            if len(parts[-1]) == 2 and len(parts[0]) <= 3
            else token.replace(",", "")
        )
    try:
        return Decimal(token)
    except InvalidOperation:
        return None


def _classify_financial_item(item_name: str) -> str:
    low = (item_name or "").strip().lower()
    if re.match(r"^(?:sub[-\s]?total|base\s+imponible)\b", low):
        return "subtotal"
    if re.match(r"^(?:descuento|rebaja)\b", low) or "descuento comercial" in low:
        return "discount"
    if re.match(r"^(?:iva|i\.v\.a\.?|igtf|i\.g\.t\.f\.?|impuesto)\b", low):
        return "tax"
    if re.match(r"^(?:total(?:\s+general|\s+a\s+pagar|\s+neto|\s+final)?|gran\s+total|monto\s+total)\b", low):
        return "total"
    return "item"


class FinancialNormalizer:
    """Normaliza monedas a tasa oficial BCV y calcula el Costo Total Real (TCO)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def resolve_bcv_rate(self, override_rate: Decimal | None = None) -> Decimal:
        """Retorna la tasa USD/VES vigente en Decimal."""
        if override_rate is not None and override_rate > Decimal("0"):
            return override_rate
        if self.settings.bcv_rate_usd_ves > 0:
            return Decimal(str(self.settings.bcv_rate_usd_ves))
        return DEFAULT_BCV_RATE_USD_VES

    def _to_usd(self, amount: Decimal, currency: str, bcv_rate: Decimal) -> Decimal:
        return convert_amount_to_usd(amount, currency, bcv_rate)

    def normalize_proposal(
        self,
        proposal: IngestedProposal,
        project_location: str = "Caracas",
        bcv_rate_usd_ves: Decimal | None = None,
    ) -> FinancialBreakdown:
        """Construye el desglose paso a paso del Costo Total Real (TCO)."""
        bcv_rate = self.resolve_bcv_rate(bcv_rate_usd_ves)
        orig_currency = (proposal.currency or "USD").upper()

        equipment_usd = Decimal("0.00")
        shipping_usd = Decimal("0.00")
        installation_usd = Decimal("0.00")
        optional_usd = Decimal("0.00")
        explicit_tax_usd = Decimal("0.00")
        explicit_tax_rows = False
        discounts_usd = Decimal("0.00")

        for item in proposal.line_items:
            row_kind = _classify_financial_item(item.item_name)
            if row_kind in {"subtotal", "total"}:
                continue
            line_sub = (
                item.declared_subtotal
                if item.declared_subtotal is not None
                else (item.quantity * item.unit_price)
            )
            line_usd = self._to_usd(line_sub, item.currency or orig_currency, bcv_rate)
            if row_kind == "discount":
                discounts_usd += abs(line_usd)
                continue
            if row_kind == "tax":
                explicit_tax_usd += max(Decimal("0.00"), line_usd)
                explicit_tax_rows = True
                continue
            name_low = item.item_name.lower()
            if any(k in name_low for k in ("envío", "envio", "flete", "logística", "logistica")):
                shipping_usd += line_usd
            elif any(k in name_low for k in ("instalación", "instalacion", "puesta en marcha")):
                installation_usd += line_usd
            elif "opcional" in name_low or "capacitación" in name_low or "capacitacion" in name_low:
                optional_usd += line_usd
            else:
                equipment_usd += line_usd

        if discounts_usd > Decimal("0.00"):
            equipment_usd = max(Decimal("0.00"), equipment_usd - discounts_usd)

        declared_raw = proposal.declared_total or Decimal("0.00")
        declared_total_usd = self._to_usd(declared_raw, orig_currency, bcv_rate)

        if not proposal.line_items and declared_total_usd > Decimal("0.00"):
            equipment_usd = declared_total_usd

        # Revisión de letra pequeña y notas marginales
        full_notes = "\n".join(
            part
            for part in (proposal.notes, proposal.payment_terms, proposal.visible_text)
            if part
        )
        hidden_surcharges_usd = Decimal("0.00")
        steps: list[dict[str, str]] = [
            {
                "concept": "Equipos, periféricos y software",
                "amount_usd": f"{_q2(equipment_usd):.2f}",
                "note": f"Moneda original: {orig_currency}",
            }
        ]

        if shipping_usd > Decimal("0.00"):
            steps.append(
                {
                    "concept": "Envío y logística declarado",
                    "amount_usd": f"{_q2(shipping_usd):.2f}",
                    "note": "Incluido en ítems de la propuesta",
                }
            )
        if installation_usd > Decimal("0.00"):
            steps.append(
                {
                    "concept": "Instalación y verificación en sitio",
                    "amount_usd": f"{_q2(installation_usd):.2f}",
                    "note": "Incluido en ítems de la propuesta",
                }
            )
        if optional_usd > Decimal("0.00"):
            steps.append(
                {
                    "concept": "Servicios opcionales cotizados",
                    "amount_usd": f"{_q2(optional_usd):.2f}",
                    "note": "Ej. capacitación u opciones adicionales incluidas en total",
                }
            )

        base_for_surcharge = equipment_usd if equipment_usd > Decimal("0") else declared_total_usd

        pct_match = _SHIPPING_PCT_RE.search(full_notes)
        if pct_match and base_for_surcharge > Decimal("0"):
            pct = Decimal(pct_match.group(1) or pct_match.group(2) or pct_match.group(3))
            surcharge = _q2(base_for_surcharge * (pct / Decimal("100")))
            hidden_surcharges_usd += surcharge
            steps.append(
                {
                    "concept": f"Recargo oculto por envío especializado ({pct}%)",
                    "amount_usd": f"{surcharge:.2f}",
                    "note": "Detectado en notas marginales / letra pequeña",
                }
            )
        elif _NO_SHIPPING_RE.search(full_notes) and shipping_usd == Decimal("0.00"):
            amt_m = _EXPLICIT_SHIPPING_AMOUNT_RE.search(full_notes)
            parsed_amt = _parse_money_str(amt_m.group(2)) if amt_m else None
            if amt_m and parsed_amt is not None and parsed_amt > Decimal("0"):
                ship_cur = _parse_currency_symbol(amt_m.group(1), orig_currency)
                extra_ship = self._to_usd(parsed_amt, ship_cur, bcv_rate)
            elif (
                proposal.provider_city
                and project_location
                and proposal.provider_city.lower() not in project_location.lower()
            ):
                extra_ship = Decimal("450.00")
            else:
                extra_ship = Decimal("180.00")
            hidden_surcharges_usd += extra_ship
            steps.append(
                {
                    "concept": "Traslado/flete excluido en letra pequeña",
                    "amount_usd": f"{extra_ship:.2f}",
                    "note": f"Proveedor ({proposal.provider_city or 'origen externo'}) -> {project_location}",
                }
            )

        if installation_usd == Decimal("0.00"):
            inst_m = _EXPLICIT_INSTALL_AMOUNT_RE.search(full_notes)
            parsed_inst = _parse_money_str(inst_m.group(2)) if inst_m else None
            if inst_m and parsed_inst is not None and parsed_inst > Decimal("0"):
                inst_cur = _parse_currency_symbol(inst_m.group(1), orig_currency)
                extra_inst = self._to_usd(parsed_inst, inst_cur, bcv_rate)
                installation_usd += extra_inst
                steps.append(
                    {
                        "concept": "Instalación adicional detectada en notas",
                        "amount_usd": f"{extra_inst:.2f}",
                        "note": "Sumada al Costo Total Real (TCO)",
                    }
                )

        taxes_usd = explicit_tax_usd
        tax_base = equipment_usd + shipping_usd + installation_usd + optional_usd
        iva_already_in_total = (
            declared_total_usd > Decimal("0")
            and tax_base > Decimal("0")
            and abs(_q2(tax_base * Decimal("1.16")) - declared_total_usd) <= Decimal("2.00")
        )
        if (
            not explicit_tax_rows
            and not iva_already_in_total
            and _UNINCLUDED_IVA_RE.search(full_notes)
            and base_for_surcharge > Decimal("0")
        ):
            taxes_usd = _q2(tax_base * Decimal("0.16"))
            steps.append(
                {
                    "concept": "IVA estimado (16% no incluido en total)",
                    "amount_usd": f"{taxes_usd:.2f}",
                    "note": "Cláusula de impuesto adicional detectada",
                }
            )
        elif taxes_usd > Decimal("0.00"):
            steps.append(
                {
                    "concept": "Impuestos declarados en factura (IVA / IGTF)",
                    "amount_usd": f"{_q2(taxes_usd):.2f}",
                    "note": "Incluidos en ítems fiscales de la propuesta",
                }
            )

        payment_surcharge_notes = [
            m.group(0).strip() for m in _BS_SURCHARGE_RE.finditer(full_notes)
        ]

        tco_usd = _q2(
            equipment_usd
            + shipping_usd
            + installation_usd
            + optional_usd
            + hidden_surcharges_usd
            + taxes_usd
        )
        tco_ves = _q2(tco_usd * bcv_rate)

        steps.append(
            {
                "concept": "Costo Total Real Ajustado (TCO)",
                "amount_usd": f"{tco_usd:.2f}",
                "note": f"Equivalente Bs. {tco_ves:,.2f} a tasa BCV {bcv_rate:.2f}",
            }
        )

        return FinancialBreakdown(
            currency_original=orig_currency,
            bcv_rate_usd_ves=_q2(bcv_rate),
            declared_total_usd=declared_total_usd,
            validated_subtotal_usd=_q2(equipment_usd),
            shipping_freight_usd=_q2(shipping_usd),
            installation_usd=_q2(installation_usd),
            hidden_surcharges_usd=_q2(hidden_surcharges_usd),
            optional_services_usd=_q2(optional_usd),
            taxes_usd=_q2(taxes_usd),
            tco_usd=tco_usd,
            tco_ves=tco_ves,
            steps=steps,
            payment_surcharge_notes=payment_surcharge_notes,
        )
