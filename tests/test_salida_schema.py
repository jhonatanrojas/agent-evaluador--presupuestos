"""Pruebas del modo lote concurrente y validador estricto de salida.json."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.security.vault import VaultService
from app.services.batch_runner import (
    BatchRunner,
    get_git_commit_sha,
    normalize_repo_url,
    validate_salida_payload,
)

ROOT_DIR = Path(__file__).resolve().parent.parent


def _valid_sample_payload() -> dict:
    return {
        "reto": "propuesta_servicios",
        "repositorio": "grupo/usb/usb_grupo5/propuesta_servicios",
        "commit": "a" * 40,
        "inicio": "2026-11-27T16:04:12-04:00",
        "fin": "2026-11-27T16:04:29-04:00",
        "procesados": [
            {
                "archivo": "Propuesta_101_Alfa_CA.pdf",
                "hora": "2026-11-27T16:04:15-04:00",
            },
            {
                "archivo": "Propuesta_202_Beta_CA.jpg",
                "hora": "2026-11-27T16:04:19-04:00",
            },
        ],
        "ranking": ["Propuesta_202_Beta_CA", "Propuesta_101_Alfa_CA"],
    }


def test_validate_salida_accepts_valid_payload() -> None:
    payload = _valid_sample_payload()
    assert (
        validate_salida_payload(
            payload,
            expected_files=["Propuesta_101_Alfa_CA.pdf", "Propuesta_202_Beta_CA.jpg"],
        )
        == []
    )


def test_validate_salida_catches_all_schema_violations() -> None:
    bad = _valid_sample_payload()
    bad["reto"] = "otro_reto"
    bad["repositorio"] = "https://gitlab.nube.gob.ve/grupo/repo.git"
    bad["commit"] = "1234"
    bad["inicio"] = "2026-11-27T16:04:12"  # sin zona horaria
    bad["procesados"][0]["hora"] = "2026-11-27T16:05:00-04:00"  # mayor que fin
    bad["ranking"] = [
        "Propuesta_101_Alfa_CA.pdf",  # con extensión
        "Propuesta_101_Alfa_CA.pdf",  # repetida
        "Propuesta_999_Inventada",  # inventada
    ]
    bad["extra_key"] = True

    errors = validate_salida_payload(bad)
    joined = "\n".join(errors)
    assert "propuesta_servicios" in joined
    assert "repositorio" in joined
    assert "commit" in joined
    assert "zona horaria" in joined
    assert "repetidas" in joined
    assert "extensión" in joined
    assert "extra_key" in joined
    assert "omitidas" in joined


def test_normalize_repo_url_https_and_ssh() -> None:
    assert (
        normalize_repo_url(
            "https://gitlab.nube.gob.ve/grupo/usb/usb_grupo5/propuesta_servicios.git"
        )
        == "grupo/usb/usb_grupo5/propuesta_servicios"
    )
    assert (
        normalize_repo_url(
            "git@gitlab.nube.gob.ve:grupo/usb/usb_grupo5/propuesta_servicios.git"
        )
        == "grupo/usb/usb_grupo5/propuesta_servicios"
    )


@pytest.mark.asyncio
async def test_batch_runner_end_to_end_on_real_practice_dataset(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    runner = BatchRunner(vault=vault, openrouter_client=None, enable_live_web=False)
    out_file = tmp_path / "salida.json"

    result = await runner.run_batch(
        lote_dir=ROOT_DIR,
        output_path=out_file,
        repo_dir=ROOT_DIR,
    )

    assert out_file.is_file()
    data = json.loads(out_file.read_text(encoding="utf-8"))
    expected_files = [p.name for p in (ROOT_DIR / "propuestas").iterdir() if p.is_file()]

    assert validate_salida_payload(data, expected_files=expected_files) == []
    assert data["reto"] == "propuesta_servicios"
    assert data["repositorio"] == "grupo/usb/usb_grupo5/propuesta_servicios"
    assert data["commit"] == get_git_commit_sha(ROOT_DIR)
    assert data["inicio"].endswith("-04:00")
    assert data["fin"].endswith("-04:00")
    assert len(data["procesados"]) == 10
    assert len(data["ranking"]) == 10
    assert len(set(data["ranking"])) == 10

    # Verificar que el reporte detallado quedó cifrado en bóveda sin texto plano
    enc_report = (vault.storage_dir / result.report_vault_path).read_bytes()
    assert b"propuesta_servicios" not in enc_report
    decrypted = json.loads(vault.load_encrypted_file(result.report_vault_path).decode("utf-8"))
    assert len(decrypted["evaluations"]) == 10


def test_cli_run_batch_and_validate_only(tmp_path: Path) -> None:
    out_file = tmp_path / "salida.json"
    vault_dir = tmp_path / "vault_cli"
    env = {"PYTHONPATH": str(ROOT_DIR / "backend")}

    proc_run = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli.run_batch",
            "--lote",
            str(ROOT_DIR),
            "--output",
            str(out_file),
            "--vault-dir",
            str(vault_dir),
        ],
        cwd=str(ROOT_DIR),
        env={**dict(__import__("os").environ), **env},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_run.returncode == 0, proc_run.stderr
    assert out_file.is_file()

    proc_val = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli.run_batch",
            "--validate-only",
            str(out_file),
        ],
        cwd=str(ROOT_DIR),
        env={**dict(__import__("os").environ), **env},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_val.returncode == 0, proc_val.stderr
    assert "[OK]" in proc_val.stdout
