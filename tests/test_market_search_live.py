"""Pruebas unitarias y verificación web real HTTPS (TLS 1.3) + caché AES-256-GCM para market_search.py."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.config import get_settings
from app.security.vault import VaultService
from app.services.market_search import MarketPriceResearcher, list_cached_market_entries
from app.services.openrouter_client import OpenRouterClient


@pytest.mark.asyncio
async def test_market_search_deduplication_and_decimal_brecha(tmp_path: Path) -> None:
    """8 consultas concurrentes del mismo componente deben ejecutar 1 sola petición HTTP."""
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    html_mock = """
    <html><body>
      <a class="result__a" href="https://vendor-a.example/rtx4060">NVIDIA GeForce RTX 4060 8GB</a>
      <div class="result__snippet">Precio oferta $299.00 USD en stock</div>
      <a class="result__a" href="https://vendor-b.example/rtx4060">Gigabyte RTX 4060 8GB</a>
      <div class="result__snippet">Disponible por $319.00 USD</div>
    </body></html>
    """
    calls = 0

    async def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.05)
        return httpx.Response(200, text=html_mock)

    researcher = MarketPriceResearcher(
        vault=vault,
        transport=httpx.MockTransport(handler),
        enable_live_web=True,
        timeout_seconds=4.5,
        max_concurrency=5,
    )

    queries = [
        "NVIDIA GeForce RTX 4060 8GB",
        "nvidia geforce rtx 4060 8gb",
        "NVIDIA  GeForce   RTX 4060 8GB ",
        "NVIDIA GeForce RTX 4060 8GB",
        "nvidia-geforce-rtx-4060-8gb",
        "NVIDIA GeForce RTX 4060 8GB",
        "NVIDIA GeForce RTX 4060 8GB!",
        "NVIDIA GeForce RTX 4060 8GB",
    ]
    results = await asyncio.gather(
        *(
            researcher.research_query(q, proposed_unit_price_usd=Decimal("463.50"))
            for q in queries
        )
    )
    assert calls == 1
    assert len(results) == 8
    for res in results:
        assert res.market_reference_usd == Decimal("309.00")
        assert res.min_usd == Decimal("299.00")
        assert res.max_usd == Decimal("319.00")
        # ((463.50 - 309.00) / 309.00) * 100 = 50.00%
        assert res.brecha_pct == Decimal("50.00")
        assert res.overprice_ratio == Decimal("1.50")

    # Nueva instancia lee caché cifrada AES-256-GCM en disco sin ir a red
    researcher2 = MarketPriceResearcher(
        vault=vault,
        transport=httpx.MockTransport(handler),
        enable_live_web=True,
    )
    cached_res = await researcher2.research_query(
        "NVIDIA GeForce RTX 4060 8GB",
        proposed_unit_price_usd=Decimal("309.00"),
    )
    assert calls == 1
    assert cached_res.from_cache is True
    assert cached_res.source_mode == "cache"
    assert cached_res.brecha_pct == Decimal("0.00")


@pytest.mark.asyncio
async def test_market_search_hard_timeout_clean_fallback(tmp_path: Path) -> None:
    """Si vence el timeout duro, debe activar fallback limpio sin abortar."""
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )

    async def slow_handler(_request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1.2)
        return httpx.Response(200, text="<html></html>")

    researcher = MarketPriceResearcher(
        vault=vault,
        transport=httpx.MockTransport(slow_handler),
        enable_live_web=True,
        timeout_seconds=0.15,
        max_concurrency=5,
    )
    res = await researcher.research_query(
        "NVIDIA GeForce RTX 4060 8GB",
        proposed_unit_price_usd=Decimal("350.00"),
    )
    assert res.source_mode == "fallback"
    assert res.from_cache is False
    assert res.market_reference_usd is not None and res.market_reference_usd > Decimal("0")
    assert res.brecha_pct is not None


@pytest.mark.asyncio
async def test_market_search_live_https_and_encrypted_cache(tmp_path: Path) -> None:
    """Consulta en vivo por HTTPS (TLS 1.3) 2 componentes reales y verifica caché AES-256-GCM."""
    cfg = get_settings()
    client = OpenRouterClient.from_settings(cfg)
    if not client.is_configured():
        pytest.skip("OPENROUTER_API_KEY no configurada en el entorno para prueba web en vivo.")

    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    researcher = MarketPriceResearcher(
        vault=vault,
        openrouter_client=client,
        enable_live_web=True,
        timeout_seconds=4.5,
        max_concurrency=5,
    )

    rtx, ups = await asyncio.gather(
        researcher.research_query(
            "NVIDIA GeForce RTX 4060 8GB",
            proposed_unit_price_usd=Decimal("330.00"),
        ),
        researcher.research_query(
            "UPS 1200VA",
            proposed_unit_price_usd=Decimal("185.00"),
        ),
    )

    print("\n=== VERIFICACIÓN WEB REAL EN VIVO (HTTPS TLS 1.3) ===")
    for item in (rtx, ups):
        print(
            f"[{item.source_mode}] {item.component_label} | Ofertado: ${item.proposed_unit_price_usd} | "
            f"Ref: ${item.market_reference_usd} (min=${item.min_usd}, max=${item.max_usd}) | "
            f"Brecha: {item.brecha_pct}%"
        )
        for src in item.sources:
            print(f"   -> {src.get('title')} | {src.get('url')} | price={src.get('price_usd')}")

        assert item.source_mode == "web_live"
        assert item.market_reference_usd is not None and item.market_reference_usd > Decimal("0")
        assert item.brecha_pct is not None
        assert len(item.sources) >= 1
        assert any(str(s.get("url", "")).startswith("https://") for s in item.sources)

    # Verificar que en disco existe caché cifrada AES-256-GCM sin texto plano legible
    enc_files = list((vault.storage_dir / "market_cache").glob("*.enc"))
    assert len(enc_files) == 2
    for ef in enc_files:
        raw_disk = ef.read_bytes()
        assert raw_disk.startswith(b"VLT1")
        assert b"RTX 4060" not in raw_disk
        assert b"UPS 1200VA" not in raw_disk
        assert b"https://" not in raw_disk
        assert b"median_usd" not in raw_disk

    count, decrypted_entries = list_cached_market_entries(vault, limit=10)
    assert count == 2
    assert len(decrypted_entries) == 2

    # Verificar lectura instantánea desde caché cifrada en nueva instancia
    researcher_cached = MarketPriceResearcher(
        vault=vault,
        openrouter_client=client,
        enable_live_web=True,
    )
    rtx_cached = await researcher_cached.research_query(
        "NVIDIA GeForce RTX 4060 8GB",
        proposed_unit_price_usd=Decimal("330.00"),
    )
    assert rtx_cached.from_cache is True
    assert rtx_cached.source_mode == "cache"
    assert rtx_cached.market_reference_usd == rtx.market_reference_usd
