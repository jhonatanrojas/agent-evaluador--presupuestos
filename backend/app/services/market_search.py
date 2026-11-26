"""Investigación web concurrente de precios de mercado con caché cifrada."""

from __future__ import annotations

import asyncio
import hashlib
import html
import re
from decimal import Decimal, ROUND_HALF_UP
from statistics import median
from typing import Any
from urllib.parse import quote_plus

import httpx

from app.models.audit import MarketPriceReference
from app.models.proposal import IngestedProposal, LineItem
from app.security.vault import VaultError, VaultService

_PRICE_RE = re.compile(
    r"\$\s*([1-9]\d{0,2}(?:,\d{3})+(?:\.\d{1,2})?|[1-9]\d{2,3}(?:\.\d{1,2})?)"
)
_RESULT_LINK_RE = re.compile(
    r'<a[^>]*class="(?:result__a|result-link)"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
    re.I | re.S,
)
_SNIPPET_RE = re.compile(
    r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>|'
    r'<div[^>]*class="result__snippet"[^>]*>(.*?)</div>|'
    r'<td[^>]*class="result-snippet"[^>]*>(.*?)</td>',
    re.I | re.S,
)
_LITE_SEARCH_URL = "https://lite.duckduckgo.com/lite/"
_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(raw: str) -> str:
    return html.unescape(_TAG_RE.sub(" ", raw)).strip()


def estimate_workstation_reference_usd(spec_text: str) -> Decimal:
    """Estima un valor referencial de mercado USD a partir de componentes clave."""
    text = (spec_text or "").lower()
    base = Decimal("260")  # placa + gabinete + fuente + nvme base + ensamblaje

    # CPU
    if "7900" in text or "14700k" in text:
        base += Decimal("420")
    elif "14700" in text or "13700" in text or "7700" in text:
        base += Decimal("320")
    elif "7600x" in text or "7600" in text or "14400" in text:
        base += Decimal("210")
    elif "xeon e5" in text:
        base += Decimal("90")
    else:
        base += Decimal("180")

    # GPU
    if "4070 super" in text:
        base += Decimal("600")
    elif "4070" in text:
        base += Decimal("540")
    elif "4060 ti" in text and "16gb" in text:
        base += Decimal("450")
    elif "4060 ti" in text:
        base += Decimal("390")
    elif "4060" in text:
        base += Decimal("300")
    elif "3060" in text or "7600" in text:
        base += Decimal("280")
    else:
        base += Decimal("220")

    # RAM
    if "64gb" in text:
        base += Decimal("170")
    elif "32gb" in text:
        base += Decimal("95")
    else:
        base += Decimal("55")

    # Almacenamiento
    if "2tb" in text:
        base += Decimal("110")
    elif "1tb" in text:
        base += Decimal("55")

    # Monitor + periféricos/UPS promedio por puesto cuando van incluidos
    if "proart" in text or "qhd" in text or "27\"" in text:
        base += Decimal("340")
    else:
        base += Decimal("180")

    if "cyberpower" in text or "apc" in text or "ups" in text:
        base += Decimal("160")
    else:
        base += Decimal("60")

    return base.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class MarketPriceResearcher:
    """Consulta referencias de precios en web (HTTPS) y guarda caché cifrada AES-256."""

    def __init__(
        self,
        vault: VaultService | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        search_url: str = "https://html.duckduckgo.com/html/",
        enable_live_web: bool = True,
        timeout_seconds: float = 8.0,
        max_concurrency: int = 4,
        overprice_threshold: Decimal = Decimal("1.65"),
    ) -> None:
        if not search_url.startswith("https://"):
            raise ValueError("search_url debe usar HTTPS.")
        self.vault = vault
        self._transport = transport
        self.search_url = search_url
        self.enable_live_web = enable_live_web
        self.timeout_seconds = timeout_seconds
        self._semaphore = asyncio.Semaphore(max(1, max_concurrency))
        self.overprice_threshold = overprice_threshold
        self._cache_index: dict[str, str] = {}

    def _cache_key(self, query: str) -> str:
        return hashlib.sha256(query.lower().strip().encode("utf-8")).hexdigest()[:24]

    def _read_encrypted_cache(self, query: str) -> dict[str, Any] | None:
        if self.vault is None:
            return None
        key = self._cache_key(query)
        rel_path = self._cache_index.get(key)
        if not rel_path:
            return None
        try:
            raw = self.vault.load_encrypted_file(rel_path, aad=f"market:{key}")
            import json

            return json.loads(raw.decode("utf-8"))
        except (VaultError, ValueError):
            return None

    def _write_encrypted_cache(self, query: str, payload: dict[str, Any]) -> None:
        if self.vault is None:
            return
        import json

        key = self._cache_key(query)
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        blob = self.vault.store_encrypted_file(
            data=data,
            category="market_cache",
            original_filename=f"{key}.json",
            aad=f"market:{key}",
        )
        self._cache_index[key] = blob.relative_path

    async def _search_web_prices(
        self, query: str
    ) -> tuple[Decimal | None, list[dict[str, str]]]:
        if not self.enable_live_web and self._transport is None:
            return None, []

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
        }
        endpoints = [f"{self.search_url}?q={quote_plus(query)}"]
        if self._transport is None:
            endpoints.append(f"{_LITE_SEARCH_URL}?q={quote_plus(query)}")

        body = ""
        async with self._semaphore:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                transport=self._transport,
                follow_redirects=True,
            ) as client:
                for idx, url in enumerate(endpoints):
                    try:
                        resp = await client.get(url, headers=headers)
                        if resp.status_code == 200 and _RESULT_LINK_RE.search(resp.text):
                            body = resp.text
                            break
                        if idx == 0 and self._transport is None:
                            await asyncio.sleep(0.25)
                    except (httpx.TimeoutException, httpx.TransportError):
                        continue

        if not body:
            return None, []

        links = _RESULT_LINK_RE.findall(body)
        snippets = _SNIPPET_RE.findall(body)
        sources: list[dict[str, str]] = []
        prices: list[float] = []

        for idx, (href, raw_title) in enumerate(links[:5]):
            title = _strip_html(raw_title)
            snip = ""
            if idx < len(snippets):
                snip = _strip_html(snippets[idx][0] or snippets[idx][1] or snippets[idx][2])
            sources.append({"title": title[:120], "url": href})
            for m in _PRICE_RE.findall(f"{title} {snip}"):
                val = float(m.replace(",", ""))
                if 150.0 <= val <= 8000.0:
                    prices.append(val)

        if not prices:
            return None, sources
        med = Decimal(str(round(median(prices), 2))).quantize(Decimal("0.01"))
        return med, sources

    def _build_query_for_item(self, item: LineItem, context_text: str) -> str:
        spec = f"{item.item_name} {item.specification}".strip()
        if len(spec) < 15:
            spec = f"{item.item_name} {context_text[:180]}"
        tokens: list[str] = []
        for pattern in (
            r"(?:Ryzen\s+[3579]\s+\d{4}X?|Core\s+i[3579]-\d{4,5}[KF]?|Xeon\s+E5-\d{4}\s*v\d)",
            r"(?:RTX\s+\d{4}(?:\s+Ti|\s+Super)?|RX\s+\d{4})",
        ):
            m = re.search(pattern, spec, re.I)
            if m:
                tokens.append(m.group(0))
        if not tokens:
            return f"{item.item_name} PC workstation price USD"
        return f"{' '.join(tokens)} workstation desktop price USD"

    async def research_item(
        self,
        item: LineItem,
        context_text: str = "",
    ) -> MarketPriceReference:
        """Investiga referencia de precio de mercado para una línea de equipo."""
        query = self._build_query_for_item(item, context_text)
        cached = self._read_encrypted_cache(query)
        if cached is not None:
            ref_val = (
                Decimal(str(cached["market_reference_usd"]))
                if cached.get("market_reference_usd") is not None
                else None
            )
            sources = cached.get("sources", [])
            from_cache = True
        else:
            web_price, sources = await self._search_web_prices(query)
            if web_price is not None:
                ref_val = web_price
            else:
                ref_val = estimate_workstation_reference_usd(
                    f"{item.item_name} {item.specification} {context_text}"
                )
            self._write_encrypted_cache(
                query,
                {
                    "market_reference_usd": str(ref_val),
                    "sources": sources,
                },
            )
            from_cache = False

        ratio: Decimal | None = None
        flagged = False
        if ref_val is not None and ref_val > Decimal("0"):
            ratio = (item.unit_price / ref_val).quantize(Decimal("0.01"))
            flagged = ratio >= self.overprice_threshold

        return MarketPriceReference(
            query=query,
            component_label=item.item_name,
            proposed_unit_price_usd=item.unit_price,
            market_reference_usd=ref_val,
            overprice_ratio=ratio,
            sources=sources,
            from_cache=from_cache,
            flagged_overprice=flagged,
        )

    async def research_proposal(
        self, proposal: IngestedProposal
    ) -> list[MarketPriceReference]:
        """Contrasta concurrentemente los ítems principales de equipos contra el mercado."""
        candidates = [
            item
            for item in proposal.line_items
            if item.unit_price > Decimal("100")
            and not any(
                k in item.item_name.lower()
                for k in ("envío", "envio", "flete", "instalación", "instalacion", "opcional")
            )
        ]
        if not candidates:
            return []
        return list(
            await asyncio.gather(
                *(self.research_item(item, proposal.visible_text) for item in candidates[:3])
            )
        )
