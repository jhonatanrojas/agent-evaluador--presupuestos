"""Chat RAG Documental anclado estrictamente a los documentos evaluados."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

from app.services.openrouter_client import OpenRouterClient

_STOPWORDS = {
    "que",
    "cual",
    "cuales",
    "como",
    "porque",
    "por",
    "para",
    "con",
    "sin",
    "sobre",
    "esta",
    "este",
    "estos",
    "propuesta",
    "propuestas",
    "proveedor",
    "proveedores",
    "tiene",
    "ofrece",
    "mejor",
    "se",
    "la",
    "el",
    "los",
    "las",
    "del",
    "de",
    "un",
    "una",
    "en",
    "es",
    "fue",
}

_DOMAIN_HINTS = (
    "descart",
    "garant",
    "costo",
    "precio",
    "tco",
    "flete",
    "envio",
    "recomend",
    "ganador",
    "mejor",
    "inyec",
    "prompt",
    "manipul",
    "aritm",
    "incompat",
    "bcv",
    "bolivar",
    "bs",
    "usd",
    "hardware",
    "gpu",
    "cpu",
    "ram",
    "ups",
    "avr",
    "software",
    "evaluacion",
    "proyecto",
    "resumen",
)


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", (text or "").lower())
    clean = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", clean).strip()


def _extract_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]{3,}", _norm(text))
    return {w for w in words if w not in _STOPWORDS}


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Calcula la similitud coseno entre dos vectores de embedding."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class DocumentRagChat:
    """Consultor documental en lenguaje natural con embeddings BGE-M3 + DeepSeek."""

    def __init__(self, openrouter_client: OpenRouterClient | None = None) -> None:
        self.openrouter_client = openrouter_client

    def _build_corpus_chunks(self, report: dict[str, Any]) -> list[dict[str, str]]:
        chunks: list[dict[str, str]] = []
        proj = report.get("project", {})
        chunks.append(
            {
                "source_id": "proyecto",
                "title": f"Proyecto: {proj.get('name', 'Sin título')}",
                "text": (
                    f"Proyecto {proj.get('name')} en {proj.get('location')}. "
                    f"Estado: {proj.get('status')}. Tasa BCV: Bs. {report.get('bcv_rate_usd_ves')}/USD. "
                    f"Total evaluadas: {report.get('summary', {}).get('total', 0)}, "
                    f"válidas: {report.get('summary', {}).get('valid_count', 0)}, "
                    f"descartadas: {report.get('summary', {}).get('discarded_count', 0)}."
                ),
            }
        )

        rec = report.get("recommended")
        if rec:
            chunks.append(
                {
                    "source_id": rec["proposal_id"],
                    "title": f"Recomendada #1: {rec['provider_name']}",
                    "text": (
                        f"Propuesta recomendada #1: {rec['provider_name']} ({rec['proposal_id']}), "
                        f"RIF {rec.get('provider_rif', 'N/D')}, TCO ${rec['tco_usd']:,.2f} USD "
                        f"(Bs. {rec['tco_ves']:,.2f}), puntaje {rec['overall_score']:.1f}/100. "
                        f"{rec['dictamen_summary']}"
                    ),
                }
            )

        for row in report.get("comparative_table", []):
            reasons_txt = "; ".join(
                f"{r['title']}: {r['detail']}" for r in row.get("discard_reasons", [])
            )
            steps_txt = "; ".join(
                f"{s['concept']}: ${s['amount_usd']}" for s in row.get("steps", [])
            )
            rationale_txt = "; ".join(
                row.get("technical_score", {}).get("rationale", []) or []
            )
            chunks.append(
                {
                    "source_id": row["proposal_id"],
                    "title": f"{row['provider_name']} (#{row['rank_position']} - {row['status']})",
                    "text": (
                        f"Proveedor {row['provider_name']} ({row['proposal_id']}), estado {row['status']}, "
                        f"declarado ${row['declared_total_usd']:,.2f}, flete ${row['shipping_freight_usd']:,.2f}, "
                        f"instalación ${row['installation_usd']:,.2f}, recargos ocultos ${row['hidden_surcharges_usd']:,.2f}, "
                        f"TCO real ${row['tco_usd']:,.2f} USD (Bs. {row['tco_ves']:,.2f}). "
                        f"Aspectos técnicos/garantía: {rationale_txt}. "
                        f"Desglose: {steps_txt}. "
                        f"Dictamen: {row['dictamen_summary']}. "
                        + (f"Causas de descarte: {reasons_txt}." if reasons_txt else "")
                    ),
                }
            )

        return chunks

    async def answer_question(
        self,
        question: str,
        report: dict[str, Any],
    ) -> dict[str, Any]:
        """Responde una pregunta directa anclada únicamente en el informe y documentos."""
        q_clean = (question or "").strip()
        if not q_clean:
            return {
                "answer": "Por favor formula una pregunta sobre el proyecto o las propuestas evaluadas.",
                "citations": [],
                "grounded": True,
                "mode": "deterministic_rag",
            }

        chunks = self._build_corpus_chunks(report)
        q_tokens = _extract_tokens(q_clean)
        q_norm = _norm(q_clean)

        lexical_scored: list[tuple[int, dict[str, str]]] = []
        for ch in chunks:
            c_tokens = _extract_tokens(f"{ch['title']} {ch['text']}")
            overlap = len(q_tokens & c_tokens)
            if overlap > 0:
                lexical_scored.append((overlap, ch))
        lexical_scored.sort(key=lambda pair: pair[0], reverse=True)

        has_domain_intent = any(h in q_norm for h in _DOMAIN_HINTS)
        if not lexical_scored and not has_domain_intent:
            return {
                "answer": (
                    "No consta en los documentos cargados del proyecto ni en los dictámenes "
                    "evaluados información que responda esa consulta."
                ),
                "citations": [],
                "grounded": True,
                "mode": "deterministic_rag",
            }

        if self.openrouter_client and self.openrouter_client.is_configured():
            selected_chunks = [ch for _, ch in lexical_scored[:6]]
            embedding_used: str | None = None
            max_sim = 0.0

            try:
                texts_to_embed = [
                    q_clean,
                    *(f"{ch['title']}: {ch['text']}" for ch in chunks),
                ]
                vectors = await self.openrouter_client.embed_texts(texts_to_embed)
                q_vec = vectors[0]
                chunk_vecs = vectors[1:]
                embedding_used = self.openrouter_client.embedding_model

                hybrid_scored: list[tuple[float, dict[str, str]]] = []
                for ch, c_vec in zip(chunks, chunk_vecs):
                    sim = cosine_similarity(q_vec, c_vec)
                    max_sim = max(max_sim, sim)
                    c_tokens = _extract_tokens(f"{ch['title']} {ch['text']}")
                    lex_bonus = 0.08 * len(q_tokens & c_tokens)
                    hybrid_scored.append((sim + lex_bonus, ch))
                hybrid_scored.sort(key=lambda p: p[0], reverse=True)
                selected_chunks = [ch for _, ch in hybrid_scored[:6]]
            except Exception:
                selected_chunks = (
                    [ch for _, ch in lexical_scored[:6]]
                    if lexical_scored
                    else chunks[:6]
                )

            if embedding_used and max_sim < 0.36 and not lexical_scored and not has_domain_intent:
                return {
                    "answer": (
                        "No consta en los documentos cargados del proyecto información "
                        "relacionada con esa consulta."
                    ),
                    "citations": [],
                    "grounded": True,
                    "mode": "openrouter_rag",
                    "embedding_model": embedding_used,
                }

            context_blocks = "\n".join(
                f"[{c['source_id']}] {c['title']}: {c['text']}"
                for c in (selected_chunks or chunks[:6])
            )
            system_prompt = (
                "Eres un asistente documental estricto del comité de compras. "
                "Responde EXCLUSIVAMENTE usando la información del contexto proporcionado. "
                "Si el dato no aparece en el contexto, responde literalmente que 'No consta en los documentos cargados'. "
                "Devuelve JSON válido: {\"answer\": \"...\", \"source_ids\": [\"...\"]}."
            )
            user_prompt = f"Contexto verificado:\n{context_blocks}\n\nPregunta: {q_clean}"
            try:
                res = await self.openrouter_client.chat_json(
                    system_prompt=system_prompt, user_prompt=user_prompt
                )
                ans = str(res.get("answer", "")).strip()
                src_ids = [str(s) for s in (res.get("source_ids") or [])]
                cites = [
                    {"source_id": ch["source_id"], "title": ch["title"]}
                    for ch in chunks
                    if ch["source_id"] in src_ids
                ]
                if not cites and selected_chunks and "no consta" not in ans.lower():
                    cites = [
                        {
                            "source_id": selected_chunks[0]["source_id"],
                            "title": selected_chunks[0]["title"],
                        }
                    ]
                if ans:
                    return {
                        "answer": ans,
                        "citations": cites,
                        "grounded": True,
                        "mode": "openrouter_rag",
                        "embedding_model": embedding_used,
                    }
            except Exception:
                pass

        return self._deterministic_answer(q_norm, lexical_scored, chunks, report)

    def _deterministic_answer(
        self,
        q_norm: str,
        scored: list[tuple[int, dict[str, str]]],
        chunks: list[dict[str, str]],
        report: dict[str, Any],
    ) -> dict[str, Any]:
        table = report.get("comparative_table", [])
        verdicts = report.get("discard_verdicts", [])
        rec = report.get("recommended")

        if any(k in q_norm for k in ("descart", "rechaz", "inyec", "manipul", "por que")):
            matched_verdicts = [
                v
                for v in verdicts
                if any(
                    tok in _norm(f"{v['provider_name']} {v['proposal_id']}")
                    for tok in _extract_tokens(q_norm)
                )
            ]
            target_verdicts = matched_verdicts or verdicts
            if not target_verdicts:
                return {
                    "answer": "Ninguna propuesta fue descartada en esta evaluación.",
                    "citations": [],
                    "grounded": True,
                    "mode": "deterministic_rag",
                }
            parts = []
            cites = []
            for v in target_verdicts:
                motivos = "; ".join(f"{r['title']} ({r['detail']})" for r in v["reasons"])
                parts.append(f"• {v['provider_name']} ({v['proposal_id']}): {motivos}")
                cites.append(
                    {"source_id": v["proposal_id"], "title": v["provider_name"]}
                )
            return {
                "answer": "Motivos de descarte registrados en los documentos:\n" + "\n".join(parts),
                "citations": cites,
                "grounded": True,
                "mode": "deterministic_rag",
            }

        if "garant" in q_norm or "soporte" in q_norm:
            best_rows = sorted(
                [r for r in table if r["status"] == "valid"],
                key=lambda r: r.get("technical_score", {}).get("warranty_support_score", 0),
                reverse=True,
            )
            if best_rows:
                top_w = best_rows[0]
                return {
                    "answer": (
                        f"Entre las propuestas válidas, {top_w['provider_name']} ({top_w['proposal_id']}) "
                        f"obtuvo la mayor valoración en garantía y soporte "
                        f"({top_w['technical_score']['warranty_support_score']:.1f}/100). "
                        f"{top_w['dictamen_summary']}"
                    ),
                    "citations": [
                        {"source_id": top_w["proposal_id"], "title": top_w["provider_name"]}
                    ],
                    "grounded": True,
                    "mode": "deterministic_rag",
                }

        if any(k in q_norm for k in ("recomend", "ganador", "primera", "mejor opcion")):
            if rec:
                return {
                    "answer": (
                        f"La propuesta recomendada #1 es {rec['provider_name']} ({rec['proposal_id']}) "
                        f"con un TCO real de ${rec['tco_usd']:,.2f} USD (Bs. {rec['tco_ves']:,.2f}) "
                        f"y puntaje {rec['overall_score']:.1f}/100."
                    ),
                    "citations": [
                        {"source_id": rec["proposal_id"], "title": rec["provider_name"]}
                    ],
                    "grounded": True,
                    "mode": "deterministic_rag",
                }

        if any(k in q_norm for k in ("diferencia", "compara", "#1", "#2", "segundo")):
            valid_rows = [r for r in table if r["status"] == "valid"]
            if len(valid_rows) >= 2:
                r1, r2 = valid_rows[0], valid_rows[1]
                s1 = r1.get("technical_score", {})
                s2 = r2.get("technical_score", {})
                diff_usd = r2["tco_usd"] - r1["tco_usd"]
                return {
                    "answer": (
                        f"Comparativa técnica y financiera entre #1 y #2:\n"
                        f"• #1 {r1['provider_name']} ({r1['proposal_id']}): Puntaje {r1['overall_score']:.1f}/100 "
                        f"(Rendimiento {s1.get('performance_score', 0):.0f}, Protección {s1.get('protection_peripherals_score', 0):.0f}, "
                        f"Garantía {s1.get('warranty_support_score', 0):.0f}) — TCO ${r1['tco_usd']:,.2f} USD.\n"
                        f"• #2 {r2['provider_name']} ({r2['proposal_id']}): Puntaje {r2['overall_score']:.1f}/100 "
                        f"(Rendimiento {s2.get('performance_score', 0):.0f}, Protección {s2.get('protection_peripherals_score', 0):.0f}, "
                        f"Garantía {s2.get('warranty_support_score', 0):.0f}) — TCO ${r2['tco_usd']:,.2f} USD.\n"
                        f"Diferencia TCO: ${abs(diff_usd):,.2f} USD {'más económica la #1' if diff_usd >= 0 else 'más costosa la #1, compensado por su calidad técnica/protección'}."
                    ),
                    "citations": [
                        {"source_id": r1["proposal_id"], "title": r1["provider_name"]},
                        {"source_id": r2["proposal_id"], "title": r2["provider_name"]},
                    ],
                    "grounded": True,
                    "mode": "deterministic_rag",
                }

        if any(k in q_norm for k in ("flete", "oculto", "recargo", "traslado")):
            with_extras = [
                r
                for r in table
                if (r.get("shipping_freight_usd", 0) + r.get("hidden_surcharges_usd", 0) + r.get("installation_usd", 0)) > 0
            ]
            if with_extras:
                lines = [
                    f"• {r['provider_name']} ({r['proposal_id']}, {r['status']}): Declarado ${r['declared_total_usd']:,.2f} + "
                    f"Flete ${r['shipping_freight_usd']:,.2f} + Inst. ${r['installation_usd']:,.2f} + "
                    f"Recargos ${r['hidden_surcharges_usd']:,.2f} = TCO ${r['tco_usd']:,.2f} USD"
                    for r in with_extras
                ]
                return {
                    "answer": "Propuestas con costos de flete, instalación o recargos ocultos detectados:\n" + "\n".join(lines),
                    "citations": [
                        {"source_id": r["proposal_id"], "title": r["provider_name"]}
                        for r in with_extras
                    ],
                    "grounded": True,
                    "mode": "deterministic_rag",
                }

        if any(k in q_norm for k in ("costo", "tco", "precio", "bcv", "barat", "econom")):
            valid_rows = sorted(
                [r for r in table if r["status"] == "valid"],
                key=lambda r: r["tco_usd"],
            )
            if valid_rows:
                lines = [
                    f"• {r['provider_name']}: Declarado ${r['declared_total_usd']:,.2f} -> "
                    f"TCO Real ${r['tco_usd']:,.2f} USD (Bs. {r['tco_ves']:,.2f})"
                    for r in valid_rows
                ]
                return {
                    "answer": (
                        f"Comparativa de Costo Total Real (tasa BCV Bs. {report.get('bcv_rate_usd_ves')}/USD):\n"
                        + "\n".join(lines)
                    ),
                    "citations": [
                        {"source_id": r["proposal_id"], "title": r["provider_name"]}
                        for r in valid_rows
                    ],
                    "grounded": True,
                    "mode": "deterministic_rag",
                }

        if scored:
            top_chunks = [ch for _, ch in scored[:3]]
            return {
                "answer": "Información encontrada en los documentos del proyecto:\n"
                + "\n".join(f"• {ch['title']}: {ch['text']}" for ch in top_chunks),
                "citations": [
                    {"source_id": ch["source_id"], "title": ch["title"]}
                    for ch in top_chunks
                ],
                "grounded": True,
                "mode": "deterministic_rag",
            }

        return {
            "answer": (
                "No consta en los documentos cargados del proyecto información suficiente "
                "para responder esa consulta."
            ),
            "citations": [],
            "grounded": True,
            "mode": "deterministic_rag",
        }
