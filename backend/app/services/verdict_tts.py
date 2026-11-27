"""Síntesis de voz en español natural para la lectura en sala del dictamen."""

from __future__ import annotations

import hashlib
from collections import OrderedDict
import re
from typing import Any

import httpx


class VerdictTTSError(RuntimeError):
    """Error al sintetizar audio natural del dictamen."""


_TTS_CACHE: OrderedDict[str, bytes] = OrderedDict()
_MAX_CACHE_ITEMS = 32
_TTS_URL = "https://translate.google.com/translate_tts"


def _format_money_es(value: Any) -> str:
    """Formatea un monto numérico evitando lecturas robóticas de decimales .00."""
    try:
        amount = float(value or 0.0)
    except (TypeError, ValueError):
        amount = 0.0
    rounded_int = round(amount)
    if abs(amount - rounded_int) < 0.005:
        return f"{rounded_int:,}".replace(",", " ")
    formatted = f"{amount:,.2f}".replace(",", " ").replace(".", " con ")
    return formatted


def build_verdict_script(report: dict[str, Any]) -> str:
    """Construye el guion del dictamen del comité optimizado para locución en español."""
    rec = report.get("recommended") or {}
    if not rec:
        return ""

    proj_name = str((report.get("project") or {}).get("name") or "este proceso").strip()
    provider_name = str(rec.get("provider_name") or rec.get("proposal_id") or "el proveedor seleccionado").strip()
    rec_tco_usd = float(rec.get("tco_usd") or 0.0)
    rec_tco_ves = float(rec.get("tco_ves") or 0.0)

    table = report.get("comparative_table") or []
    valid_rows = [row for row in table if row.get("status") == "valid"]
    avg_valid_tco = (
        sum(float(row.get("tco_usd") or 0.0) for row in valid_rows) / len(valid_rows)
        if valid_rows
        else rec_tco_usd
    )
    savings_pct = (
        max(0.0, ((avg_valid_tco - rec_tco_usd) / avg_valid_tco) * 100.0)
        if avg_valid_tco > 0
        else 0.0
    )
    threats_count = sum(
        max(1, len(item.get("reasons") or []))
        for item in (report.get("discard_verdicts") or [])
    )

    if savings_pct >= 0.5:
        savings_phrase = (
            f"logrando un ahorro del {savings_pct:.1f} por ciento frente al promedio de ofertas válidas"
        )
    else:
        savings_phrase = "manteniendo la mejor eficiencia técnico financiera del proceso"

    if threats_count == 1:
        threats_phrase = "neutralizó 1 hallazgo de riesgo o descarte"
    else:
        threats_phrase = f"neutralizó {threats_count} hallazgos de riesgo o descarte"

    return (
        f"Dictamen del Comité para {proj_name}. "
        f"Se recomienda adjudicar a {provider_name}, "
        f"con un costo total real de {_format_money_es(rec_tco_usd)} dólares americanos, "
        f"equivalentes a {_format_money_es(rec_tco_ves)} bolívares a tasa del Banco Central de Venezuela, "
        f"{savings_phrase}. "
        f"La auditoría determinista {threats_phrase} en el lote evaluado."
    )


def _split_tts_chunks(text: str, max_chars: int = 180) -> list[str]:
    """Divide el texto en bloques de hasta max_chars respetando pausas naturales."""
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if not cleaned:
        return []

    sentences = re.split(r"(?<=[.!?;:])\s+", cleaned)
    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        if len(sentence) <= max_chars:
            candidate = f"{current} {sentence}".strip() if current else sentence
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    chunks.append(current)
                current = sentence
            continue

        if current:
            chunks.append(current)
            current = ""

        # Dividir oraciones muy largas por comas o palabras
        parts = re.split(r"(?<=,)\s+", sentence)
        sub_buf = ""
        for part in parts:
            if len(part) <= max_chars:
                cand = f"{sub_buf} {part}".strip() if sub_buf else part
                if len(cand) <= max_chars:
                    sub_buf = cand
                else:
                    if sub_buf:
                        chunks.append(sub_buf)
                    sub_buf = part
                continue

            if sub_buf:
                chunks.append(sub_buf)
                sub_buf = ""

            for word in part.split(" "):
                if not word:
                    continue
                if len(word) > max_chars:
                    if sub_buf:
                        chunks.append(sub_buf)
                        sub_buf = ""
                    for idx in range(0, len(word), max_chars):
                        chunks.append(word[idx : idx + max_chars])
                    continue
                cand = f"{sub_buf} {word}".strip() if sub_buf else word
                if len(cand) <= max_chars:
                    sub_buf = cand
                else:
                    chunks.append(sub_buf)
                    sub_buf = word
        if sub_buf:
            chunks.append(sub_buf)

    if current:
        chunks.append(current)
    return chunks


async def synthesize_spanish_mp3(
    text: str,
    *,
    lang: str = "es-419",
    timeout_sec: float = 8.0,
    transport: httpx.AsyncBaseTransport | None = None,
) -> bytes:
    """Sintetiza locución natural en español (MP3) con caché en memoria por SHA-256."""
    chunks = _split_tts_chunks(text, max_chars=180)
    if not chunks:
        raise VerdictTTSError("No hay texto del dictamen para sintetizar.")

    cache_key = hashlib.sha256(f"{lang}:{text}".encode("utf-8")).hexdigest()
    cached = _TTS_CACHE.get(cache_key)
    if cached is not None:
        _TTS_CACHE.move_to_end(cache_key)
        return cached

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Referer": "https://translate.google.com/",
    }

    audio_parts: list[bytes] = []
    try:
        async with httpx.AsyncClient(
            timeout=timeout_sec,
            follow_redirects=True,
            transport=transport,
        ) as client:
            for chunk in chunks:
                res = await client.get(
                    _TTS_URL,
                    params={
                        "ie": "UTF-8",
                        "client": "tw-ob",
                        "tl": lang,
                        "q": chunk,
                    },
                    headers=headers,
                )
                if res.status_code != 200 or not res.content:
                    raise VerdictTTSError(
                        f"El servicio de voz respondió HTTP {res.status_code}."
                    )
                audio_parts.append(res.content)
    except VerdictTTSError:
        raise
    except Exception as exc:
        raise VerdictTTSError(
            f"No se pudo generar el audio en español: {exc}"
        ) from exc

    mp3_bytes = b"".join(audio_parts)
    _TTS_CACHE[cache_key] = mp3_bytes
    while len(_TTS_CACHE) > _MAX_CACHE_ITEMS:
        _TTS_CACHE.popitem(last=False)
    return mp3_bytes
