"""CLI oficial de modo lote para evaluar propuestas y generar salida.json."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from decimal import Decimal
from pathlib import Path

from app.config import get_settings
from app.security.vault import VaultKeyError, VaultService
from app.services.batch_runner import BatchRunner, BatchValidationError, validate_salida_payload
from app.services.openrouter_client import OpenRouterClient


def _build_vault(vault_dir: str | None) -> VaultService:
    settings = get_settings()
    storage_dir = vault_dir or settings.vault_storage_dir or "./storage/vault_batch"
    try:
        return VaultService(master_key=settings.vault_master_key, storage_dir=storage_dir)
    except VaultKeyError:
        ephemeral_key = VaultService.generate_master_key_hex()
        return VaultService(master_key=ephemeral_key, storage_dir=storage_dir)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.run_batch",
        description="Ejecuta evaluación en lote concurrente y genera/valida salida.json.",
    )
    parser.add_argument(
        "--lote",
        type=Path,
        default=Path("."),
        help="Carpeta del lote con proyecto.pdf y propuestas/ (por defecto '.').",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("salida.json"),
        help="Ruta del archivo salida.json a generar.",
    )
    parser.add_argument(
        "--validate-only",
        type=Path,
        default=None,
        help="Valida un archivo salida.json existente sin correr evaluación.",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=8,
        help="Máximo de propuestas procesadas en paralelo (default: 8).",
    )
    parser.add_argument(
        "--live-web",
        action="store_true",
        help="Habilita consultas web reales de precios de mercado.",
    )
    parser.add_argument(
        "--llm-crosscheck",
        action="store_true",
        help="Habilita verificación cruzada adicional con OpenRouter.",
    )
    parser.add_argument(
        "--llm-rerank",
        action="store_true",
        help="Habilita re-ranking semántico con OpenRouter únicamente sobre las propuestas válidas.",
    )
    parser.add_argument(
        "--bcv-rate",
        type=str,
        default=None,
        help="Tasa oficial BCV USD->VES en formato decimal.",
    )
    parser.add_argument(
        "--repositorio",
        type=str,
        default=None,
        help="Sobrescribe manualmente el campo repositorio.",
    )
    parser.add_argument(
        "--vault-dir",
        type=str,
        default=None,
        help="Directorio para almacenamiento cifrado AES-256-GCM.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.validate_only is not None:
        target = args.validate_only
        if not target.is_file():
            print(f"[ERROR] No existe el archivo: {target}", file=sys.stderr)
            return 1
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"[ERROR] JSON inválido en {target}: {exc}", file=sys.stderr)
            return 1
        errors = validate_salida_payload(payload)
        if errors:
            for err in errors:
                print(f"[INVALIDO] {err}", file=sys.stderr)
            return 1
        print(
            f"[OK] {target} es válido: {len(payload['procesados'])} procesados, "
            f"{len(payload['ranking'])} en ranking."
        )
        return 0

    vault = _build_vault(args.vault_dir)
    or_client = OpenRouterClient.from_settings()
    active_client = or_client if or_client.is_configured() else None
    bcv_rate = Decimal(args.bcv_rate) if args.bcv_rate else None

    runner = BatchRunner(
        vault=vault,
        openrouter_client=active_client,
        enable_live_web=args.live_web,
        use_llm_crosscheck=args.llm_crosscheck,
        use_llm_rerank=args.llm_rerank,
        max_concurrency=args.concurrency,
        bcv_rate_usd_ves=bcv_rate,
    )

    try:
        result = asyncio.run(
            runner.run_batch(
                lote_dir=args.lote,
                output_path=args.output,
                repositorio_override=args.repositorio,
            )
        )
    except (FileNotFoundError, BatchValidationError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    valid_count = sum(1 for e in result.evaluations if e.status == "valid")
    discarded_count = len(result.evaluations) - valid_count
    print(
        f"[OK] Generado {args.output} en {result.duration_seconds:.3f}s | "
        f"Válidas: {valid_count} | Descartadas: {discarded_count} | "
        f"Top #1: {result.salida['ranking'][0]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
