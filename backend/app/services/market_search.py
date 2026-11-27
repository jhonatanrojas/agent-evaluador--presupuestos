"""Investigación web concurrente de precios de mercado (TLS 1.3) con caché cifrada AES-256-GCM."""

from __future__ import annotations

import asyncio
import hashlib
import html
import json
import re
import ssl
import time
import unicodedata
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from statistics import median
from typing import Any
from urllib.parse import quote_plus

import httpx

from app.config import get_settings
from app.models.audit import MarketPriceReference
from app.models.proposal import IngestedProposal, LineItem
from app.security.vault import VaultError, VaultService
from app.services.financial import FinancialNormalizer, convert_amount_to_usd
from app.services.openrouter_client import OpenRouterClient, parse_json_content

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
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_CENT = Decimal("0.01")


def _strip_html(raw: str) -> str:
    return html.unescape(_TAG_RE.sub(" ", raw)).strip()


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _to_decimal_price(val: Any) -> Decimal | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        dec = Decimal(str(val).replace("$", "").replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None
    if dec < Decimal("10") or dec > Decimal("50000"):
        return None
    return _q2(dec)


def normalize_market_query(text: str) -> str:
    """Normaliza el nombre o consulta de componente para deduplicación y clave de caché."""
    raw = unicodedata.normalize("NFKD", (text or "").lower().strip())
    ascii_text = "".join(ch for ch in raw if not unicodedata.combining(ch))
    return _NON_ALNUM_RE.sub(" ", ascii_text).strip()


def _build_tls_context() -> ssl.SSLContext:
    """Crea contexto SSL/TLS moderno (negocia TLS 1.3 con soporte mínimo TLS 1.2)."""
    ctx = ssl.create_default_context()
    if hasattr(ssl, "TLSVersion"):
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


def estimate_workstation_reference_usd(spec_text: str) -> Decimal:
    """Estima un valor referencial de mercado USD para contingencia local sin red."""
    text = (spec_text or "").lower()

    # Si parece un componente individual y no una estación completa, estimar por componente
    is_workstation = any(
        k in text
        for k in (
            "workstation",
            "estacion",
            "estación",
            "pc",
            "desktop",
            "ryzen",
            "core i",
            "core ultra",
            "xeon",
        )
    )
    if not is_workstation:
        if "rtx 4000 ada" in text or "4000 ada" in text:
            return Decimal("1250.00")
        if "rtx 2000 ada" in text or "2000 ada" in text:
            return Decimal("625.00")
        if "rtx a2000" in text or "a2000" in text:
            return Decimal("490.00")
        if "4090" in text:
            return Decimal("1599.00")
        if "4080" in text:
            return Decimal("1049.00")
        if "4070 ti" in text:
            return Decimal("779.00")
        if "4070 super" in text or "5070" in text:
            return Decimal("599.00")
        if "4070" in text or "3080" in text or "7900 xt" in text:
            return Decimal("549.00")
        if "7800 xt" in text:
            return Decimal("499.00")
        if "4060 ti" in text or "7700 xt" in text or "3070" in text:
            return Decimal("399.00")
        if "4060" in text or "5060" in text:
            return Decimal("299.00")
        if "3060" in text or "7600" in text:
            return Decimal("279.00")
        if "1500va" in text:
            return Decimal("210.00")
        if "1200va" in text or "1000va" in text:
            return Decimal("170.00")
        if "ups" in text or "avr" in text:
            return Decimal("145.00")
        if "monitor" in text or "ips" in text:
            return Decimal("180.00")

    base = Decimal("260")  # placa + gabinete + fuente + nvme base + ensamblaje

    # CPU (evitando colisiones con numeración Radeon RX 7600/7700/7800/7900)
    if re.search(
        r"\b(?:14900\w*|13900\w*|7950\w*|9950\w*|9900\w*|core\s+ultra\s+9)\b",
        text,
    ):
        base += Decimal("490")
    elif re.search(
        r"(?<!rx\s)\b(?:7900(?:x|x3d)?|14700k\w*)\b",
        text,
    ):
        base += Decimal("420")
    elif re.search(
        r"(?<!rx\s)\b(?:14700\w*|13700\w*|7700x?|9700\w*|7800x3d|core\s+ultra\s+7)\b",
        text,
    ):
        base += Decimal("320")
    elif re.search(
        r"\b(?:14600\w*|13600\w*|9600\w*|core\s+ultra\s+5)\b",
        text,
    ):
        base += Decimal("250")
    elif re.search(
        r"(?<!rx\s)\b(?:7600x?|14400\w*|13400\w*)\b",
        text,
    ):
        base += Decimal("210")
    elif "xeon e5" in text:
        base += Decimal("90")
    else:
        base += Decimal("180")

    # GPU
    if "4090" in text:
        base += Decimal("1600")
    elif "4080" in text:
        base += Decimal("1050")
    elif "4070 ti" in text:
        base += Decimal("780")
    elif "4070 super" in text or "5070" in text:
        base += Decimal("600")
    elif "4070" in text or "3080" in text or "7900 xt" in text:
        base += Decimal("540")
    elif "7800 xt" in text:
        base += Decimal("500")
    elif "4060 ti" in text and "16gb" in text:
        base += Decimal("450")
    elif "4060 ti" in text or "7700 xt" in text or "3070" in text:
        base += Decimal("390")
    elif "4060" in text or "5060" in text:
        base += Decimal("300")
    elif "3060" in text or "rx 7600" in text or "7600" in text:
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
    if "proart" in text or "qhd" in text or '27"' in text:
        base += Decimal("340")
    else:
        base += Decimal("180")

    if "cyberpower" in text or "apc" in text or "ups" in text:
        base += Decimal("160")
    else:
        base += Decimal("60")

    return _q2(base)


def list_cached_market_entries(
    vault: VaultService,
    limit: int = 8,
) -> tuple[int, list[dict[str, Any]]]:
    """Cuenta y descifra de forma segura las entradas recientes de market_cache en bóveda."""
    cache_dir = vault.storage_dir / "market_cache"
    if not cache_dir.is_dir():
        return 0, []

    files = sorted(
        (p for p in cache_dir.iterdir() if p.is_file() and p.suffix == ".enc"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    total = len(files)
    entries: list[dict[str, Any]] = []
    for f in files:
        if len(entries) >= limit:
            break
        key = f.stem
        try:
            raw = vault.load_encrypted_file(
                f"market_cache/{f.name}", aad=f"market:{key}"
            )
            data = json.loads(raw.decode("utf-8"))
        except (VaultError, ValueError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("query"):
            entries.append(data)
    return total, entries


class MarketPriceResearcher:
    """Consulta referencias de precios en web (HTTPS TLS 1.3) y guarda caché cifrada AES-256-GCM."""

    def __init__(
        self,
        vault: VaultService | None = None,
        openrouter_client: OpenRouterClient | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        search_url: str = "https://html.duckduckgo.com/html/",
        web_search_model: str | None = None,
        enable_live_web: bool = True,
        timeout_seconds: float = 4.5,
        max_concurrency: int = 5,
        overprice_threshold: Decimal = Decimal("1.65"),
        cache_ttl_seconds: int = 86400,
        market_region_mode: str = "global_default",
        include_ve_portals: bool = False,
        selected_ve_portals: list[str] | None = None,
        custom_market_domains: list[str] | None = None,
        import_markup_pct: float = 0.0,
    ) -> None:
        if not search_url.startswith("https://"):
            raise ValueError("search_url debe usar HTTPS.")
        self.vault = vault
        self.openrouter_client = openrouter_client
        self._transport = transport
        self.search_url = search_url
        self.web_search_model = (
            (web_search_model or "").strip()
            or get_settings().openrouter_web_search_model
            or "perplexity/sonar"
        )
        self.enable_live_web = enable_live_web
        self.timeout_seconds = max(0.1, float(timeout_seconds))
        self._semaphore = asyncio.Semaphore(max(1, min(int(max_concurrency), 5)))
        self.overprice_threshold = overprice_threshold
        self.cache_ttl_seconds = max(60, int(cache_ttl_seconds))
        self.market_region_mode = (market_region_mode or "global_default").strip().lower()
        self.include_ve_portals = bool(include_ve_portals)
        self.selected_ve_portals = [
            str(d).strip().lower() for d in (selected_ve_portals or []) if str(d).strip()
        ]
        self.custom_market_domains = [
            str(d).strip().lower() for d in (custom_market_domains or []) if str(d).strip()
        ]
        try:
            self.import_markup_pct = round(max(0.0, min(100.0, float(import_markup_pct or 0.0))), 2)
        except (TypeError, ValueError):
            self.import_markup_pct = 0.0
        self._cache_index: dict[str, str] = {}
        self._memory_cache: dict[str, dict[str, Any]] = {}
        self._inflight: dict[str, asyncio.Future[dict[str, Any]]] = {}

    def _active_extra_domains(self) -> list[str]:
        """Retorna dominios adicionales solo cuando el usuario configuró fuentes VE/personalizadas."""
        if (
            self.market_region_mode == "global_default"
            and not self.include_ve_portals
            and not self.custom_market_domains
        ):
            return []
        domains: list[str] = []
        if self.include_ve_portals or self.market_region_mode == "venezuela_mix":
            ve_list = self.selected_ve_portals or [
                "mercadolibre.com.ve",
                "soytechno.com",
                "ivoo.com",
                "daka.com.ve",
            ]
            for d in ve_list:
                if d not in domains:
                    domains.append(d)
        for d in self.custom_market_domains:
            if d not in domains:
                domains.append(d)
        return domains[:14]

    def _cache_key(self, query: str) -> str:
        norm = normalize_market_query(query) or query.lower().strip()
        extra = self._active_extra_domains()
        if extra:
            norm = f"{norm}|domains:{','.join(extra)}"
        return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:24]

    def _is_cache_fresh(self, payload: dict[str, Any]) -> bool:
        fetched_at = str(payload.get("fetched_at") or "").strip()
        if not fetched_at:
            return True  # compatibilidad con entradas sin timestamp explícito
        try:
            dt = datetime.fromisoformat(fetched_at.replace("Z", "+00:00"))
            age = (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).total_seconds()
            return age <= self.cache_ttl_seconds
        except ValueError:
            return True

    def _read_encrypted_cache(self, query: str) -> dict[str, Any] | None:
        key = self._cache_key(query)
        mem = self._memory_cache.get(key)
        if mem is not None and self._is_cache_fresh(mem):
            return mem

        if self.vault is None:
            return None

        candidates = [f"market_cache/{key}.enc"]
        indexed = self._cache_index.get(key)
        if indexed and indexed not in candidates:
            candidates.insert(0, indexed)

        for rel_path in candidates:
            try:
                raw = self.vault.load_encrypted_file(rel_path, aad=f"market:{key}")
                parsed = json.loads(raw.decode("utf-8"))
                if isinstance(parsed, dict) and self._is_cache_fresh(parsed):
                    self._memory_cache[key] = parsed
                    self._cache_index[key] = rel_path
                    return parsed
            except (VaultError, ValueError, json.JSONDecodeError):
                continue
        return None

    def _write_encrypted_cache(
        self, query: str, payload: dict[str, Any], *, persist_to_vault: bool = True
    ) -> None:
        key = self._cache_key(query)
        self._memory_cache[key] = payload
        if self.vault is None or not persist_to_vault:
            return
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        blob = self.vault.store_named_encrypted_file(
            data=data,
            category="market_cache",
            name_id=key,
            original_filename=f"{key}.json",
            aad=f"market:{key}",
        )
        self._cache_index[key] = blob.relative_path

    async def _search_via_openrouter_web(
        self, query: str, timeout: float
    ) -> tuple[Decimal | None, Decimal | None, Decimal | None, list[dict[str, Any]]]:
        client_cfg = self.openrouter_client
        if client_cfg is None or not client_cfg.is_configured():
            return None, None, None, []

        model_name = self.web_search_model
        extra_domains = self._active_extra_domains()
        domain_hint = (
            f" Also prioritize valid listings from these reference portals when available "
            f"(ignore obvious $1 bait ads): {', '.join(extra_domains)}."
            if extra_domains
            else ""
        )
        payload: dict[str, Any] = {
            "model": model_name,
            "temperature": 0.0,
            "max_tokens": 450,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a public procurement market price researcher across all sectors "
                        "(IT hardware, healthcare/medical equipment, electrical power/generators, HVAC, "
                        "civil infrastructure, transport, agroindustry, and services). Search current "
                        "retail/commercial USD prices in the item's proper unit of measure and return ONLY valid JSON with format: "
                        '{"median_usd": number, "min_usd": number, "max_usd": number, '
                        '"sources": [{"title": str, "url": str, "price_usd": number}]}. '
                        "Include up to 3 real retail/manufacturer URLs."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Current retail market price in USD for: {query}{domain_hint}",
                },
            ],
        }
        if "sonar" not in model_name.lower() and not model_name.endswith(":online"):
            payload["plugins"] = [{"id": "web", "max_results": 3}]

        headers = {
            "Authorization": f"Bearer {client_cfg.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": client_cfg.site_url,
            "X-Title": client_cfg.app_name,
        }
        async with httpx.AsyncClient(
            timeout=timeout,
            verify=_build_tls_context(),
            follow_redirects=True,
        ) as http:
            resp = await http.post(
                f"{client_cfg.base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            if resp.status_code != 200:
                return None, None, None, []
            data = resp.json()

        choices = data.get("choices") or []
        if not choices:
            return None, None, None, []
        message = choices[0].get("message") or {}
        raw_content = str(message.get("content") or "").strip()
        if not raw_content:
            return None, None, None, []

        parsed = parse_json_content(raw_content)
        sources: list[dict[str, Any]] = []
        source_prices: list[Decimal] = []

        for s in parsed.get("sources") or []:
            if not isinstance(s, dict):
                continue
            url = str(s.get("url") or "").strip()
            if not url.startswith(("https://", "http://")):
                continue
            title = str(s.get("title") or "Fuente web").strip()[:120]
            price = _to_decimal_price(s.get("price_usd"))
            entry: dict[str, Any] = {"title": title, "url": url}
            if price is not None:
                entry["price_usd"] = float(price)
                source_prices.append(price)
            sources.append(entry)
            if len(sources) >= 3:
                break

        # Complementar URLs reales desde annotations de OpenRouter si faltaran
        if len(sources) < 3:
            seen_urls = {s["url"] for s in sources}
            for ann in message.get("annotations") or []:
                if not isinstance(ann, dict):
                    continue
                cit = ann.get("url_citation") if ann.get("type") == "url_citation" else ann
                if not isinstance(cit, dict):
                    continue
                url = str(cit.get("url") or "").strip()
                if url.startswith(("https://", "http://")) and url not in seen_urls:
                    seen_urls.add(url)
                    sources.append(
                        {
                            "title": str(cit.get("title") or "Referencia web").strip()[:120],
                            "url": url,
                        }
                    )
                if len(sources) >= 3:
                    break

        med = _to_decimal_price(parsed.get("median_usd"))
        min_p = _to_decimal_price(parsed.get("min_usd"))
        max_p = _to_decimal_price(parsed.get("max_usd"))

        if source_prices:
            if med is None:
                med = _q2(Decimal(str(median([float(p) for p in source_prices]))))
            if min_p is None:
                min_p = min(source_prices)
            if max_p is None:
                max_p = max(source_prices)
        elif med is not None:
            min_p = min_p or med
            max_p = max_p or med

        return med, min_p, max_p, sources

    async def _search_via_http_html(
        self,
        query: str,
        timeout: float,
        *,
        min_price_floor: float = 15.0,
    ) -> tuple[Decimal | None, Decimal | None, Decimal | None, list[dict[str, Any]]]:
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
        client_kwargs: dict[str, Any] = {
            "timeout": timeout,
            "follow_redirects": True,
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport
        else:
            client_kwargs["verify"] = _build_tls_context()

        async with httpx.AsyncClient(**client_kwargs) as client:
            for idx, url in enumerate(endpoints):
                try:
                    resp = await client.get(url, headers=headers)
                    if resp.status_code == 200 and _RESULT_LINK_RE.search(resp.text):
                        body = resp.text
                        break
                    if idx == 0 and self._transport is None:
                        await asyncio.sleep(0.15)
                except (httpx.TimeoutException, httpx.TransportError):
                    continue

        if not body:
            return None, None, None, []

        links = _RESULT_LINK_RE.findall(body)
        snippets = _SNIPPET_RE.findall(body)
        sources: list[dict[str, Any]] = []
        prices: list[float] = []

        for idx, (href, raw_title) in enumerate(links[:5]):
            title = _strip_html(raw_title)
            snip = ""
            if idx < len(snippets):
                snip = _strip_html(snippets[idx][0] or snippets[idx][1] or snippets[idx][2])
            matched_prices: list[float] = []
            for m in _PRICE_RE.findall(f"{title} {snip}"):
                val = float(m.replace(",", ""))
                if min_price_floor <= val <= 15000.0:
                    prices.append(val)
                    matched_prices.append(val)
            entry: dict[str, Any] = {"title": title[:120], "url": href}
            if matched_prices:
                entry["price_usd"] = round(matched_prices[0], 2)
            sources.append(entry)

        if not prices:
            return None, None, None, sources[:3]
        med = _q2(Decimal(str(round(median(prices), 2))))
        min_p = _q2(Decimal(str(round(min(prices), 2))))
        max_p = _q2(Decimal(str(round(max(prices), 2))))
        return med, min_p, max_p, sources[:3]

    async def _search_web_prices(
        self, query: str
    ) -> tuple[Decimal | None, Decimal | None, Decimal | None, list[dict[str, Any]]]:
        if not self.enable_live_web and self._transport is None:
            return None, None, None, []

        extra_domains = self._active_extra_domains()

        async with self._semaphore:
            deadline = time.monotonic() + self.timeout_seconds
            global_res: tuple[Decimal | None, Decimal | None, Decimal | None, list[dict[str, Any]]] = (
                None,
                None,
                None,
                [],
            )
            try:
                if (
                    self._transport is None
                    and self.enable_live_web
                    and self.openrouter_client is not None
                    and self.openrouter_client.is_configured()
                ):
                    rem = max(0.2, deadline - time.monotonic())
                    try:
                        med, min_p, max_p, sources = await asyncio.wait_for(
                            self._search_via_openrouter_web(query, timeout=rem),
                            timeout=rem,
                        )
                        if med is not None:
                            return med, min_p, max_p, sources
                    except Exception:
                        pass

                rem = deadline - time.monotonic()
                if rem >= 0.35 or self._transport is not None:
                    eff_timeout = max(0.2, rem) if self._transport is None else self.timeout_seconds
                    global_res = await asyncio.wait_for(
                        self._search_via_http_html(query, timeout=eff_timeout),
                        timeout=eff_timeout,
                    )

                # Sin overrides activos -> comportamiento 100 % idéntico al original
                if not extra_domains:
                    return global_res

                # Consulta complementaria acotada en portales VE/personalizados configurados
                rem_extra = deadline - time.monotonic()
                if rem_extra < 0.25 and self._transport is None:
                    return global_res

                site_filter = " OR ".join(f"site:{d}" for d in extra_domains[:4])
                portal_query = f"{query} ({site_filter})"
                portal_timeout = max(0.2, rem_extra) if self._transport is None else self.timeout_seconds
                g_med, g_min, g_max, g_sources = global_res
                bait_floor = max(
                    25.0, float(g_med) * 0.25 if g_med is not None else 25.0
                )
                try:
                    p_med, p_min, p_max, p_sources = await asyncio.wait_for(
                        self._search_via_http_html(
                            portal_query,
                            timeout=portal_timeout,
                            min_price_floor=bait_floor,
                        ),
                        timeout=portal_timeout,
                    )
                except Exception:
                    return global_res

                combined_prices: list[float] = []
                for src_list in (g_sources, p_sources):
                    for s in src_list:
                        if isinstance(s.get("price_usd"), (int, float)):
                            p_val = float(s["price_usd"])
                            if p_val >= bait_floor:
                                combined_prices.append(p_val)
                if not combined_prices:
                    if p_med is not None and float(p_med) >= bait_floor:
                        combined_prices.append(float(p_med))
                    if g_med is not None:
                        combined_prices.append(float(g_med))

                merged_sources: list[dict[str, Any]] = []
                seen_urls: set[str] = set()
                for s in [*g_sources, *p_sources]:
                    u = str(s.get("url") or "").strip()
                    if u and u not in seen_urls:
                        seen_urls.add(u)
                        merged_sources.append(s)
                    if len(merged_sources) >= 5:
                        break

                if not combined_prices:
                    return g_med, g_min, g_max, merged_sources

                eff_med = _q2(Decimal(str(round(median(combined_prices), 2))))
                eff_min = _q2(Decimal(str(round(min(combined_prices), 2))))
                eff_max = _q2(Decimal(str(round(max(combined_prices), 2))))
                return eff_med, eff_min, eff_max, merged_sources
            except (asyncio.TimeoutError, httpx.TimeoutException, httpx.TransportError, Exception):
                return global_res if global_res[0] is not None else (None, None, None, [])
        return None, None, None, []

    def _build_query_for_item(self, item: LineItem, context_text: str) -> str:
        clean_name = re.sub(r"\[[^\]]{1,20}\]|\(NUEVO\)", "", item.item_name, flags=re.I).strip()
        spec = f"{clean_name} {item.specification}".strip()
        if len(spec) < 15:
            spec = f"{clean_name} {context_text[:180]}"
        low = spec.lower()

        # Sub-componentes desglosados: consultar con su capacidad y especificación exacta
        if any(k in clean_name.lower() for k in ("memoria", "ram")) and not any(
            k in clean_name.lower() for k in ("procesador", "estaci", "workstation", "pc ")
        ):
            m_ram = re.search(r"(\d+\s*gb)\s*(?:\(?\s*(ddr[45])[^)]*)?", spec, re.I)
            cap = m_ram.group(1).upper().replace(" ", "") if m_ram else "32GB"
            ddr = m_ram.group(2).upper() if m_ram and m_ram.group(2) else "DDR5"
            ecc = " ECC RDIMM" if "rdimm" in low else (" ECC" if "ecc" in low else "")
            return f"{cap} {ddr}{ecc} server workstation RAM price USD"

        if any(k in clean_name.lower() for k in ("almacenamiento", "disco", "nvme", "ssd")) and not any(
            k in clean_name.lower() for k in ("procesador", "estaci", "workstation", "pc ")
        ):
            m_sto = re.search(r"(\d+\s*(?:tb|gb))", spec, re.I)
            cap = m_sto.group(1).upper().replace(" ", "") if m_sto else "1TB"
            return f"{cap} NVMe PCIe 4.0 SSD price USD"

        tokens: list[str] = []
        for pattern in (
            r"(?:Ryzen\s+[3579]\s+\d{4}X?|Core\s+i[3579]-\d{4,5}[KF]?|Xeon\s+(?:E5-\d{4}\s*v\d|w\d-\d{4}X?))",
            r"(?:RTX\s+(?:4000|2000)\s+Ada|RTX\s+A2000|RTX\s+\d{4}(?:\s+Ti|\s+Super)?|RX\s+\d{4})",
        ):
            m = re.search(pattern, spec, re.I)
            if m:
                tokens.append(m.group(0))
        if tokens:
            return f"{' '.join(tokens)} workstation desktop price USD"

        is_pc_item = any(
            k in low
            for k in ("workstation", "computadora", "estación estudiantes", "estación docente", "estacion estudiantes", "estacion docente")
        )
        if is_pc_item:
            return f"{clean_name} PC workstation price USD"

        # Consulta multisectorial basada en el ítem y especificación real (modelo/capacidad/unidad)
        raw_words = re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ0-9./-]+", spec)
        stop = {"para", "con", "sin", "por", "de", "del", "la", "el", "los", "las", "en", "sitio", "incluye", "nuevo"}
        clean_words = [w for w in raw_words if w.lower() not in stop][:8]
        query_core = " ".join(clean_words) or clean_name or item.item_name
        return f"{query_core} price USD"

    async def _resolve_market_entry(
        self, query: str, fallback_context: str
    ) -> tuple[dict[str, Any], bool]:
        """Resuelve la consulta usando caché cifrada AES-256-GCM o deduplicación in-flight."""
        cached = self._read_encrypted_cache(query)
        if cached is not None:
            return cached, True

        key = self._cache_key(query)
        inflight = self._inflight.get(key)
        if inflight is not None:
            payload = await asyncio.shield(inflight)
            return payload, True

        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._inflight[key] = fut
        try:
            web_med, web_min, web_max, sources = await self._search_web_prices(query)
            fetched_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
            if web_med is not None:
                ref_val = web_med
                min_val = web_min or web_med
                max_val = web_max or web_med
                source_mode = "web_live"
                persist = True
            else:
                ref_val = estimate_workstation_reference_usd(fallback_context)
                min_val = ref_val
                max_val = ref_val
                sources = []
                source_mode = "fallback"
                persist = False

            payload = {
                "query": query,
                "normalized_key": key,
                "median_usd": str(ref_val),
                "market_reference_usd": str(ref_val),
                "min_usd": str(min_val),
                "max_usd": str(max_val),
                "sources": sources,
                "fetched_at": fetched_at,
                "source_mode": source_mode,
            }
            self._write_encrypted_cache(query, payload, persist_to_vault=persist)
            if not fut.done():
                fut.set_result(payload)
            return payload, False
        except Exception as exc:
            if not fut.done():
                fut.set_exception(exc)
            raise
        finally:
            self._inflight.pop(key, None)

    def _build_reference_model(
        self,
        *,
        query: str,
        component_label: str,
        proposed_unit_price_usd: Decimal,
        payload: dict[str, Any],
        from_cache: bool,
        workstation_floor_usd: Decimal | None = None,
        allow_fallback_flag: bool = True,
    ) -> MarketPriceReference:
        raw_ref = payload.get("median_usd") or payload.get("market_reference_usd")
        ref_val = _q2(Decimal(str(raw_ref))) if raw_ref is not None else None
        min_val = (
            _q2(Decimal(str(payload["min_usd"])))
            if payload.get("min_usd") is not None
            else ref_val
        )
        max_val = (
            _q2(Decimal(str(payload["max_usd"])))
            if payload.get("max_usd") is not None
            else ref_val
        )

        if self.import_markup_pct > 0 and ref_val is not None:
            factor = Decimal("1") + (Decimal(str(self.import_markup_pct)) / Decimal("100"))
            ref_val = _q2(ref_val * factor)
            if min_val is not None:
                min_val = _q2(min_val * factor)
            if max_val is not None:
                max_val = _q2(max_val * factor)

        raw_mode = str(payload.get("source_mode") or "fallback")
        if from_cache and raw_mode == "web_live":
            effective_mode = "cache"
        elif raw_mode in ("web_live", "cache", "fallback"):
            effective_mode = raw_mode
        else:
            effective_mode = "fallback"

        ratio: Decimal | None = None
        brecha_pct: Decimal | None = None
        flagged = False
        if ref_val is not None and ref_val > Decimal("0"):
            ratio = _q2(proposed_unit_price_usd / ref_val)
            brecha_pct = _q2(((proposed_unit_price_usd - ref_val) / ref_val) * Decimal("100"))
            # En rubros ajenos a estaciones/PCs sin fuente web real, no descartar por heurística genérica
            if effective_mode == "fallback" and not allow_fallback_flag:
                flagged = False
            elif (
                workstation_floor_usd is not None
                and workstation_floor_usd > Decimal("0")
                and ref_val < workstation_floor_usd * Decimal("0.55")
            ):
                # Si la referencia web es mucho menor al piso estimado de una estación completa
                # (ej. el scraping capturó solo GPU/CPU suelto sin monitor/UPS), evita falso descarte.
                flagged = proposed_unit_price_usd >= (
                    workstation_floor_usd * self.overprice_threshold
                )
            else:
                flagged = ratio >= self.overprice_threshold

        return MarketPriceReference(
            query=query,
            component_label=component_label,
            proposed_unit_price_usd=proposed_unit_price_usd,
            market_reference_usd=ref_val,
            min_usd=min_val,
            max_usd=max_val,
            brecha_pct=brecha_pct,
            overprice_ratio=ratio,
            sources=list(payload.get("sources") or []),
            from_cache=from_cache,
            source_mode=effective_mode,  # type: ignore[arg-type]
            fetched_at=str(payload.get("fetched_at") or ""),
            flagged_overprice=flagged,
        )

    async def research_query(
        self,
        query: str,
        proposed_unit_price_usd: Decimal | None = None,
        component_label: str | None = None,
    ) -> MarketPriceReference:
        """Consulta directamente un componente/query en web real o caché cifrada."""
        clean_query = query.strip()
        payload, from_cache = await self._resolve_market_entry(clean_query, clean_query)
        proposed = (
            _q2(proposed_unit_price_usd)
            if proposed_unit_price_usd is not None
            else _q2(Decimal(str(payload.get("median_usd") or "0")))
        )
        return self._build_reference_model(
            query=clean_query,
            component_label=component_label or clean_query,
            proposed_unit_price_usd=proposed,
            payload=payload,
            from_cache=from_cache,
        )

    async def research_item(
        self,
        item: LineItem,
        context_text: str = "",
        *,
        currency: str | None = None,
        bcv_rate_usd_ves: Decimal | None = None,
    ) -> MarketPriceReference:
        """Investiga referencia de precio de mercado para una línea de equipo en USD."""
        query = self._build_query_for_item(item, context_text)
        fallback_context = f"{item.item_name} {item.specification} {context_text}"
        item_low = f"{item.item_name} {item.specification}".lower()
        is_station = any(
            k in item_low
            for k in (
                "workstation",
                "estacion",
                "estación",
                "pc",
                "desktop",
                "ryzen",
                "core i",
                "core ultra",
                "xeon",
            )
        )
        is_clinical = any(
            k in item_low
            for k in (
                "multiparámetro",
                "multiparametro",
                "fetal",
                "signos vitales",
                "desfibrilador",
                "autoclave",
                "ecógrafo",
                "ecografo",
                "uci",
                "quirófano",
                "quirofano",
                "clínic",
                "clinic",
                "hospital",
                "médic",
                "medic",
            )
        )
        is_pc_monitor = ("monitor" in item_low and not is_clinical) and any(
            k in item_low for k in ("ips", "fhd", "qhd", "ultragear", "proart", '24"', '27"', "23.8", "75hz", "144hz")
        )
        allow_fallback_flag = (not is_clinical) and (
            is_station
            or is_pc_monitor
            or any(k in item_low for k in ("rtx", "gtx", "rx ", "ups", "avr"))
        )
        workstation_floor = (
            estimate_workstation_reference_usd(fallback_context) if is_station else None
        )
        bcv_rate = FinancialNormalizer().resolve_bcv_rate(bcv_rate_usd_ves)
        effective_currency = item.currency or currency or "USD"
        unit_price_usd = convert_amount_to_usd(item.unit_price, effective_currency, bcv_rate)
        payload, from_cache = await self._resolve_market_entry(query, fallback_context)
        return self._build_reference_model(
            query=query,
            component_label=item.item_name,
            proposed_unit_price_usd=unit_price_usd,
            payload=payload,
            from_cache=from_cache,
            workstation_floor_usd=workstation_floor,
            allow_fallback_flag=allow_fallback_flag,
        )

    async def research_proposal(
        self,
        proposal: IngestedProposal,
        *,
        bcv_rate_usd_ves: Decimal | None = None,
    ) -> list[MarketPriceReference]:
        """Contrasta concurrentemente los ítems principales deduplicados por nombre/query."""
        bcv_rate = FinancialNormalizer().resolve_bcv_rate(bcv_rate_usd_ves)
        candidates = []
        for item in proposal.line_items:
            nm_low = item.item_name.lower()
            if any(
                k in nm_low
                for k in (
                    "envío",
                    "envio",
                    "flete",
                    "instalación",
                    "instalacion",
                    "opcional",
                    "subtotal",
                    "sub-total",
                    "base imponible",
                    "descuento",
                    "iva",
                    "igtf",
                )
            ):
                continue
            unit_usd = convert_amount_to_usd(
                item.unit_price, item.currency or proposal.currency or "USD", bcv_rate
            )
            if unit_usd > Decimal("100"):
                candidates.append(item)

        if not candidates:
            return []

        # Priorizar estaciones/CPUs/GPUs/monitores antes que sub-componentes accesorios (RAM/almacenamiento)
        def _cand_priority(it: LineItem) -> tuple[int, Decimal]:
            low_n = f"{it.item_name} {it.specification}".lower()
            if any(k in low_n for k in ("estaci", "workstation", "pc ", "procesador", "cpu", "rtx", "rx ")):
                grp = 0
            elif any(k in low_n for k in ("monitor", "ups")):
                grp = 1
            else:
                grp = 2
            return (grp, -it.unit_price)

        candidates.sort(key=_cand_priority)

        deduped_items: list[LineItem] = []
        seen_keys: set[str] = set()
        for item in candidates:
            q_key = self._cache_key(self._build_query_for_item(item, proposal.visible_text))
            if q_key in seen_keys:
                continue
            seen_keys.add(q_key)
            deduped_items.append(item)
            if len(deduped_items) >= 3:
                break

        return list(
            await asyncio.gather(
                *(
                    self.research_item(
                        item,
                        proposal.visible_text,
                        currency=proposal.currency,
                        bcv_rate_usd_ves=bcv_rate,
                    )
                    for item in deduped_items
                )
            )
        )
