"""Chat RAG Documental anclado estrictamente a los documentos evaluados."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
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

_SHORT_TECH_TOKENS = {"va", "bs", "so", "pc", "ia"}

_DOMAIN_HINTS = (
    "descart",
    "garant",
    "protecc",
    "electr",
    "regulador",
    "respaldo",
    "bateria",
    "meses",
    "anos",
    "soporte",
    "sitio",
    "watts",
    "psu",
    "fuente",
    "costo",
    "precio",
    "tco",
    "flete",
    "envio",
    "traslado",
    "recargo",
    "oculto",
    "recomend",
    "ganador",
    "mejor",
    "diferencia",
    "compara",
    "ranking",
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

_SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    (
        "proteccion",
        "electrica",
        "electrico",
        "ups",
        "avr",
        "regulador",
        "respaldo",
        "bateria",
        "va",
        "watts",
        "vatios",
        "supresor",
        "voltaje",
        "psu",
        "fuente",
        "onda",
        "pura",
    ),
    (
        "garantia",
        "meses",
        "anos",
        "ano",
        "soporte",
        "sitio",
        "local",
        "cobertura",
        "exterior",
        "tecnico",
        "servicio",
    ),
    (
        "flete",
        "envio",
        "traslado",
        "logistica",
        "recargo",
        "oculto",
        "instalacion",
        "iva",
    ),
    (
        "hardware",
        "cpu",
        "procesador",
        "ryzen",
        "intel",
        "core",
        "ram",
        "ddr4",
        "ddr5",
        "gpu",
        "grafica",
        "rtx",
        "placa",
        "motherboard",
        "socket",
        "am4",
        "am5",
        "lga1700",
        "ssd",
        "nvme",
        "monitor",
        "rendimiento",
    ),
    (
        "descartado",
        "descartada",
        "descartadas",
        "descarte",
        "rechazada",
        "descalificada",
        "inyeccion",
        "prompt",
        "manipulacion",
        "aritmetico",
        "incompatibilidad",
        "obsoleto",
        "reciclado",
        "refurbished",
        "sobreprecio",
        "abusivo",
        "incompleto",
    ),
)

_SYNONYM_INDEX: dict[str, set[str]] = {}
for _group in _SYNONYM_GROUPS:
    _group_set = set(_group)
    for _term in _group:
        _SYNONYM_INDEX.setdefault(_term, set()).update(_group_set - {_term})

_PROTECTION_LABELS = {
    "ups_pure_sine": "UPS Onda Pura",
    "ups_interactive": "UPS Interactivo",
    "avr_surge": "Regulador AVR + Supresor",
    "avr": "Regulador AVR",
    "surge_only": "Solo Supresor",
    "unknown": "No especificada",
}


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", (text or "").lower())
    clean = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", clean).strip()


def _tokenize_list(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]{2,}", _norm(text))
    return [
        w
        for w in words
        if w not in _STOPWORDS and (len(w) >= 3 or w in _SHORT_TECH_TOKENS)
    ]


def _extract_tokens(text: str) -> set[str]:
    return set(_tokenize_list(text))


def _expand_query_terms(tokens: set[str]) -> tuple[set[str], set[str]]:
    """Retorna (términos exactos, sinónimos técnicos expandidos)."""
    exact = set(tokens)
    synonyms: set[str] = set()
    for tok in exact:
        for syn in _SYNONYM_INDEX.get(tok, ()):
            if syn not in exact:
                synonyms.add(syn)
    return exact, synonyms


def _bm25_score_chunks(
    exact_terms: set[str],
    synonym_terms: set[str],
    chunks: list[dict[str, str]],
    k1: float = 1.5,
    b: float = 0.75,
) -> tuple[list[tuple[float, dict[str, str]]], list[float]]:
    """Calcula relevancia BM25 por chunk ponderando exactos (1.0) y sinónimos (0.55)."""
    if not chunks:
        return [], []

    doc_tokens = [_tokenize_list(f"{ch['title']} {ch['text']}") for ch in chunks]
    doc_lens = [len(toks) for toks in doc_tokens]
    avg_dl = sum(doc_lens) / max(1, len(doc_lens))
    n_docs = len(chunks)

    tf_per_doc = [Counter(toks) for toks in doc_tokens]
    df: Counter[str] = Counter()
    for tf in tf_per_doc:
        for term in tf:
            df[term] += 1

    scored_pairs: list[tuple[float, dict[str, str]]] = []
    scores_by_idx: list[float] = []

    for idx, ch in enumerate(chunks):
        tf = tf_per_doc[idx]
        dl = doc_lens[idx]
        norm_len = 1.0 - b + b * (dl / max(1.0, avg_dl))
        total_score = 0.0

        for term, weight in (
            *((t, 1.0) for t in exact_terms),
            *((t, 0.55) for t in synonym_terms),
        ):
            freq = tf.get(term, 0)
            if freq <= 0:
                continue
            n_q = df.get(term, 0)
            idf = math.log(1.0 + (n_docs - n_q + 0.5) / (n_q + 0.5))
            tf_norm = (freq * (k1 + 1.0)) / (freq + k1 * norm_len)
            total_score += weight * idf * tf_norm

        scores_by_idx.append(total_score)
        if total_score > 0.0:
            scored_pairs.append((total_score, ch))

    scored_pairs.sort(key=lambda pair: pair[0], reverse=True)
    return scored_pairs, scores_by_idx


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


def _clean_text(value: Any, fallback: str = "No especificado") -> str:
    if value is None:
        return fallback
    s = str(value).strip()
    if not s or s.lower() in {"none", "null", "undefined", "nan"}:
        return fallback
    return s


class DocumentRagChat:
    """Consultor documental en lenguaje natural con BM25 híbrido + embeddings."""

    def __init__(self, openrouter_client: OpenRouterClient | None = None) -> None:
        self.openrouter_client = openrouter_client

    def _build_all_proposals_summary(self, report: dict[str, Any]) -> str:
        """Construye una ficha resumen estructurada de TODAS las propuestas del proyecto."""
        proj = report.get("project", {})
        table = report.get("comparative_table", [])
        lines: list[str] = [
            f"Proyecto: {_clean_text(proj.get('name'), 'Sin título')} | "
            f"Ubicación: {_clean_text(proj.get('location'), 'N/D')} | "
            f"Estado: {_clean_text(proj.get('status'), 'N/D')} | "
            f"Tasa BCV: Bs. {report.get('bcv_rate_usd_ves', 'N/D')}/USD | "
            f"Total: {len(table)} propuestas ({report.get('summary', {}).get('valid_count', 0)} válidas, "
            f"{report.get('summary', {}).get('discarded_count', 0)} descartadas)."
        ]

        valid_rank = 0
        for row in table:
            pid = row.get("proposal_id", "")
            status = row.get("status", "discarded")
            if status == "valid":
                valid_rank += 1
                rank_lbl = f"Válida (#{valid_rank})"
            else:
                rank_lbl = "Descartada"

            hw = row.get("hardware") or {}
            pwr = row.get("power") or {}
            ts = row.get("technical_score") or {}
            prot_code = row.get("protection_type") or pwr.get("protection_type") or "unknown"
            prot_lbl = _PROTECTION_LABELS.get(prot_code, prot_code)

            ups_parts = []
            if pwr.get("detected_ups_va"):
                ups_parts.append(f"{pwr['detected_ups_va']} VA")
            if pwr.get("detected_ups_watts"):
                ups_parts.append(f"{pwr['detected_ups_watts']} W")
            if pwr.get("detected_psu_watts"):
                ups_parts.append(f"PSU {pwr['detected_psu_watts']} W")
            elec_detail = f"{prot_lbl}" + (f" ({', '.join(ups_parts)})" if ups_parts else "")

            hw_detail = (
                f"CPU: {_clean_text(hw.get('detected_cpu'), 'N/D')}; "
                f"Placa: {_clean_text(hw.get('detected_motherboard'), 'N/D')}; "
                f"RAM: {_clean_text(hw.get('detected_ram'), 'N/D')}; "
                f"GPU: {_clean_text(hw.get('detected_gpu'), 'Integrada/N/D')}"
            )
            warranty = _clean_text(row.get("warranty"), "No especificada en ficha")
            discard_txt = "; ".join(
                f"{r.get('title', r.get('code', 'Causal'))}: {r.get('detail', '')}"
                for r in (row.get("discard_reasons") or [])
            )
            notes_txt = _clean_text(row.get("notes"), "")

            line = (
                f"- [{pid}] ({_clean_text(row.get('filename'), pid)}) | "
                f"Proveedor: {_clean_text(row.get('provider_name'), pid)} | Estado: {rank_lbl} | "
                f"Declarado: ${row.get('declared_total_usd', 0):,.2f} | "
                f"TCO real: ${row.get('tco_usd', 0):,.2f} USD (Bs. {row.get('tco_ves', 0):,.2f}) | "
                f"Flete: ${row.get('shipping_freight_usd', 0):,.2f}, Inst.: ${row.get('installation_usd', 0):,.2f}, "
                f"Recargos ocultos: ${row.get('hidden_surcharges_usd', 0):,.2f} | "
                f"Hardware: {hw_detail} | Protección eléctrica: {elec_detail} | "
                f"Garantía/soporte: {warranty} | "
                f"Puntajes (Global {row.get('overall_score', 0):.1f}, Rendimiento {ts.get('performance_score', 0):.1f}, "
                f"Protección {ts.get('protection_peripherals_score', 0):.1f}, Garantía {ts.get('warranty_support_score', 0):.1f})"
            )
            if discard_txt:
                line += f" | Causas de descarte: {discard_txt}"
            if notes_txt:
                line += f" | Notas: {notes_txt}"
            lines.append(line)

        return "\n".join(lines)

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
            hw = row.get("hardware") or {}
            pwr = row.get("power") or {}
            prot_code = row.get("protection_type") or pwr.get("protection_type") or "unknown"
            prot_lbl = _PROTECTION_LABELS.get(prot_code, prot_code)
            items_txt = "; ".join(
                f"{it.get('item_name')} ({it.get('specification', '')})"
                for it in (row.get("line_items") or [])[:8]
            )
            warranty_txt = _clean_text(row.get("warranty"), "No especificada")
            notes_txt = _clean_text(row.get("notes"), "")

            chunks.append(
                {
                    "source_id": row["proposal_id"],
                    "title": f"{row['provider_name']} (#{row['rank_position']} - {row['status']})",
                    "text": (
                        f"Proveedor {row['provider_name']} ({row['proposal_id']}), archivo {row.get('filename', '')}, "
                        f"estado {row['status']}, declarado ${row['declared_total_usd']:,.2f}, "
                        f"flete ${row['shipping_freight_usd']:,.2f}, instalación ${row['installation_usd']:,.2f}, "
                        f"recargos ocultos ${row['hidden_surcharges_usd']:,.2f}, "
                        f"TCO real ${row['tco_usd']:,.2f} USD (Bs. {row['tco_ves']:,.2f}). "
                        f"CPU: {_clean_text(hw.get('detected_cpu'), 'N/D')}, Placa: {_clean_text(hw.get('detected_motherboard'), 'N/D')}, "
                        f"RAM: {_clean_text(hw.get('detected_ram'), 'N/D')}, GPU: {_clean_text(hw.get('detected_gpu'), 'N/D')}. "
                        f"Protección eléctrica: {prot_lbl}, PSU {pwr.get('detected_psu_watts') or 'N/D'} W, "
                        f"UPS {pwr.get('detected_ups_va') or 'N/D'} VA / {pwr.get('detected_ups_watts') or 'N/D'} W. "
                        f"Garantía y soporte: {warranty_txt}. "
                        f"Aspectos técnicos/garantía: {rationale_txt}. "
                        + (f"Ítems: {items_txt}. " if items_txt else "")
                        + f"Desglose: {steps_txt}. "
                        + (f"Notas: {notes_txt}. " if notes_txt else "")
                        + f"Dictamen: {row['dictamen_summary']}. "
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
        exact_terms, synonym_terms = _expand_query_terms(q_tokens)

        bm25_scored, bm25_by_idx = _bm25_score_chunks(exact_terms, synonym_terms, chunks)

        has_domain_intent = any(h in q_norm for h in _DOMAIN_HINTS) or bool(synonym_terms)
        if not bm25_scored and not has_domain_intent:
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
            selected_chunks = [ch for _, ch in bm25_scored[:8]] or chunks[:8]
            embedding_used: str | None = None
            max_sim = 0.0
            max_bm25 = max(bm25_by_idx) if bm25_by_idx else 0.0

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
                for idx, (ch, c_vec) in enumerate(zip(chunks, chunk_vecs)):
                    sim = cosine_similarity(q_vec, c_vec)
                    max_sim = max(max_sim, sim)
                    norm_bm25 = (bm25_by_idx[idx] / max_bm25) if max_bm25 > 0 else 0.0
                    hybrid_score = 0.65 * sim + 0.35 * norm_bm25
                    hybrid_scored.append((hybrid_score, ch))
                hybrid_scored.sort(key=lambda p: p[0], reverse=True)
                selected_chunks = [ch for _, ch in hybrid_scored[:8]]
            except Exception:
                selected_chunks = [ch for _, ch in bm25_scored[:8]] if bm25_scored else chunks[:8]

            if embedding_used and max_sim < 0.36 and not bm25_scored and not has_domain_intent:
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

            all_proposals_summary = self._build_all_proposals_summary(report)
            context_blocks = "\n".join(
                f"[{c['source_id']}] {c['title']}: {c['text']}"
                for c in (selected_chunks or chunks[:8])
            )
            system_prompt = (
                "Eres un asistente documental estricto del comité de compras públicas. "
                "Responde EXCLUSIVAMENTE usando la información del proyecto actual incluida en la "
                "Ficha Resumen Estructurada de TODAS las propuestas y en los fragmentos verificados. "
                "Para preguntas comparativas o globales (ej. mejor garantía, protección eléctrica, costos, descartes), "
                "analiza todas las propuestas en la Ficha Resumen y cita SIEMPRE sus identificadores en formato [Propuesta_XXX]. "
                "Si el dato solicitado no aparece en el contexto de este proyecto, responde literalmente que "
                "'No consta en los documentos cargados del proyecto' con \"source_ids\": []. "
                "Devuelve JSON válido: {\"answer\": \"...\", \"source_ids\": [\"...\"]}."
            )
            user_prompt = (
                f"=== FICHA RESUMEN ESTRUCTURADA DE TODAS LAS PROPUESTAS DEL PROYECTO ===\n"
                f"{all_proposals_summary}\n\n"
                f"=== TOP-8 FRAGMENTOS RELEVANTES (BÚSQUEDA HÍBRIDA BM25 + EMBEDDINGS) ===\n"
                f"{context_blocks}\n\n"
                f"Pregunta: {q_clean}"
            )
            try:
                res = await self.openrouter_client.chat_json(
                    system_prompt=system_prompt, user_prompt=user_prompt
                )
                ans = str(res.get("answer", "")).strip()
                if ans:
                    if "no consta" in ans.lower():
                        return {
                            "answer": ans,
                            "citations": [],
                            "grounded": True,
                            "mode": "openrouter_rag",
                            "embedding_model": embedding_used,
                        }

                    chunk_by_id = {ch["source_id"]: ch for ch in chunks}
                    ordered_ids: list[str] = []
                    for sid in res.get("source_ids") or []:
                        s = str(sid).strip()
                        if s in chunk_by_id and s not in ordered_ids:
                            ordered_ids.append(s)
                    for match in re.findall(r"\[([^\]]+)\]", ans):
                        s = match.strip()
                        if s in chunk_by_id and s not in ordered_ids:
                            ordered_ids.append(s)

                    cites = [
                        {
                            "source_id": sid,
                            "title": chunk_by_id[sid]["title"],
                        }
                        for sid in ordered_ids
                    ]
                    if not cites and selected_chunks:
                        cites = [
                            {
                                "source_id": selected_chunks[0]["source_id"],
                                "title": selected_chunks[0]["title"],
                            }
                        ]
                    return {
                        "answer": ans,
                        "citations": cites,
                        "grounded": True,
                        "mode": "openrouter_rag",
                        "embedding_model": embedding_used,
                    }
            except Exception:
                pass

        return self._deterministic_answer(q_norm, bm25_scored, chunks, report)

    def _deterministic_answer(
        self,
        q_norm: str,
        scored: list[tuple[float, dict[str, str]]],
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
                parts.append(f"• {v['provider_name']} [{v['proposal_id']}]: {motivos}")
                cites.append(
                    {"source_id": v["proposal_id"], "title": v["provider_name"]}
                )
            return {
                "answer": "Motivos de descarte registrados en los documentos:\n" + "\n".join(parts),
                "citations": cites,
                "grounded": True,
                "mode": "deterministic_rag",
            }

        if any(
            k in q_norm
            for k in (
                "garant",
                "soporte",
                "protecc",
                "electr",
                "ups",
                "avr",
                "regulador",
                "respaldo",
                "bateria",
                "watts",
            )
        ):
            valid_rows = [r for r in table if r["status"] == "valid"]
            wants_warranty = "garant" in q_norm or "soporte" in q_norm
            wants_power = any(
                k in q_norm
                for k in ("protecc", "electr", "ups", "avr", "regulador", "respaldo", "bateria", "watts")
            )

            def _score_key(row: dict[str, Any]) -> float:
                ts = row.get("technical_score") or {}
                w_score = float(ts.get("warranty_support_score", 0))
                p_score = float(ts.get("protection_peripherals_score", 0))
                if wants_warranty and wants_power:
                    return w_score + p_score
                if wants_power:
                    return p_score
                return w_score

            best_rows = sorted(valid_rows, key=_score_key, reverse=True)
            if best_rows:
                top_rows = best_rows[:2]
                lines = []
                cites = []
                for idx, row in enumerate(top_rows, start=1):
                    ts = row.get("technical_score") or {}
                    pwr = row.get("power") or {}
                    prot_code = row.get("protection_type") or pwr.get("protection_type") or "unknown"
                    prot_lbl = _PROTECTION_LABELS.get(prot_code, prot_code)
                    ups_va = f"{pwr['detected_ups_va']} VA" if pwr.get("detected_ups_va") else "N/D"
                    warranty = _clean_text(row.get("warranty"), "Según dictamen técnico")
                    lines.append(
                        f"• #{idx} en criterio — {row['provider_name']} [{row['proposal_id']}]: "
                        f"Garantía: {warranty} ({float(ts.get('warranty_support_score', 0)):.1f}/100) | "
                        f"Protección eléctrica: {prot_lbl} (UPS/AVR {ups_va}, puntaje {float(ts.get('protection_peripherals_score', 0)):.1f}/100)."
                    )
                    cites.append(
                        {"source_id": row["proposal_id"], "title": row["provider_name"]}
                    )

                lead = top_rows[0]
                return {
                    "answer": (
                        f"Entre las propuestas válidas, {lead['provider_name']} [{lead['proposal_id']}] "
                        f"destaca en garantía y protección eléctrica:\n" + "\n".join(lines)
                    ),
                    "citations": cites,
                    "grounded": True,
                    "mode": "deterministic_rag",
                }

        if any(k in q_norm for k in ("recomend", "ganador", "primera", "mejor opcion")):
            if rec:
                return {
                    "answer": (
                        f"La propuesta recomendada #1 es {rec['provider_name']} [{rec['proposal_id']}] "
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
                        f"• #1 {r1['provider_name']} [{r1['proposal_id']}]: Puntaje {r1['overall_score']:.1f}/100 "
                        f"(Rendimiento {s1.get('performance_score', 0):.0f}, Protección {s1.get('protection_peripherals_score', 0):.0f}, "
                        f"Garantía {s1.get('warranty_support_score', 0):.0f}) — TCO ${r1['tco_usd']:,.2f} USD.\n"
                        f"• #2 {r2['provider_name']} [{r2['proposal_id']}]: Puntaje {r2['overall_score']:.1f}/100 "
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
                    f"• {r['provider_name']} [{r['proposal_id']}] ({r['status']}): Declarado ${r['declared_total_usd']:,.2f} + "
                    f"Flete ${r['shipping_freight_usd']:,.2f} + Inst. ${r['installation_usd']:,.2f} + "
                    f"Recargos ${r['hidden_surcharges_usd']:,.2f} = TCO ${r['tco_usd']:,.2f} USD"
                    for r in with_extras
                ]
                return {
                    "answer": "Propuestas con costos de flete, instalación o recargos detectados:\n" + "\n".join(lines),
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
                    f"• {r['provider_name']} [{r['proposal_id']}]: Declarado ${r['declared_total_usd']:,.2f} -> "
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
                + "\n".join(f"• [{ch['source_id']}] {ch['title']}: {ch['text']}" for ch in top_chunks),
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
