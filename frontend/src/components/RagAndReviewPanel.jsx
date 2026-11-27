import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  MessageSquare,
  Send,
  ClipboardCheck,
  Lock,
  Sparkles,
  FileSearch,
  ShieldCheck,
  Loader2,
} from 'lucide-react';
import { askRagChat, createReview, listReviews } from '../api';
import { ROLE_META, cleanText, formatDateTime } from '../utils/format';

export function RagChatView({
  evaluationId,
  discardVerdicts = [],
  onInspectProposal,
}) {
  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [chatLoading, setChatLoading] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    setMessages([]);
  }, [evaluationId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, chatLoading]);

  const suggestedQuestions = useMemo(() => {
    const firstDiscarded = discardVerdicts?.[0]?.provider_name;
    const q1 = firstDiscarded
      ? `¿Por qué fue descartada ${firstDiscarded}?`
      : '¿Alguna propuesta presentó alertas o advertencias?';
    return [
      q1,
      '¿Qué proveedor ofrece mejor garantía y protección eléctrica?',
      '¿Cuáles propuestas tenían costos ocultos de flete?',
      'Resume la diferencia técnica entre el #1 y el #2',
    ];
  }, [discardVerdicts]);

  const sendQuestion = async (qText) => {
    const q = (qText ?? question).trim();
    if (!q || chatLoading) return;
    setQuestion('');
    setMessages((prev) => [...prev, { role: 'user', text: q }]);
    setChatLoading(true);
    try {
      const res = await askRagChat(evaluationId, q);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: cleanText(res.answer, 'Sin respuesta disponible.'),
          citations: res.citations || [],
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          isError: true,
          text: err?.message || 'Error al consultar el expediente.',
          citations: [],
        },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  return (
    <section className="max-w-4xl mx-auto bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-200 dark:border-slate-800">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-indigo-50 dark:bg-indigo-500/15 border border-indigo-200 dark:border-indigo-500/30 flex items-center justify-center text-indigo-600 dark:text-indigo-400">
            <MessageSquare className="w-4 h-4" strokeWidth={1.75} />
          </div>
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Consultor Documental IA (RAG Estricto)
            </h3>
            <p className="text-xs text-emerald-800 dark:text-emerald-300 inline-flex items-center gap-1.5 font-medium">
              <ShieldCheck className="w-3.5 h-3.5" />
              Responde únicamente con evidencia verificada del expediente cifrado AES-256-GCM
            </p>
          </div>
        </div>
      </div>

      {/* 4 Preguntas Sugeridas en 1 clic */}
      <div className="space-y-2">
        <div className="text-xs font-semibold text-slate-600 dark:text-slate-400 inline-flex items-center gap-1.5">
          <Sparkles className="w-3.5 h-3.5 text-amber-500" />
          Consultas rápidas sugeridas para el comité:
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {suggestedQuestions.map((q) => (
            <button
              key={q}
              type="button"
              disabled={chatLoading}
              onClick={() => sendQuestion(q)}
              className="text-left text-xs font-medium px-3.5 py-2.5 rounded-lg bg-slate-50 hover:bg-indigo-50 text-slate-800 hover:text-indigo-900 border border-slate-200 hover:border-indigo-300 dark:bg-slate-950 dark:hover:bg-indigo-500/15 dark:border-slate-800 dark:hover:border-indigo-500/40 dark:text-slate-200 dark:hover:text-indigo-100 transition disabled:opacity-60"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {/* Historial de Chat */}
      <div className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-xl p-4 h-80 overflow-y-auto space-y-3 text-sm">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center text-slate-600 dark:text-slate-400 px-6">
            <MessageSquare className="w-8 h-8 mb-2.5 opacity-40" strokeWidth={1.5} />
            <p className="max-w-md text-sm">
              Selecciona una pregunta sugerida o escribe tu consulta sobre costos BCV, garantías, fletes ocultos o causas de descarte.
            </p>
          </div>
        ) : (
          messages.map((m, idx) => (
            <div
              key={idx}
              className={`p-3.5 rounded-xl leading-relaxed ${
                m.role === 'user'
                  ? 'bg-indigo-600 text-white ml-10 shadow-sm'
                  : m.isError
                  ? 'bg-rose-50 border border-rose-200 text-rose-900 dark:bg-rose-950/50 dark:border-rose-800 dark:text-rose-100 mr-8 shadow-sm'
                  : 'bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-900 dark:text-slate-100 mr-8 whitespace-pre-line shadow-sm'
              }`}
            >
              <div>{m.text}</div>
              {m.citations?.length > 0 && (
                <div className="mt-3 pt-2.5 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 mr-1">
                    Evidencia:
                  </span>
                  {m.citations.map((c, i) => (
                    <button
                      key={i}
                      type="button"
                      onClick={() => onInspectProposal?.(c.source_id)}
                      className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-md bg-indigo-50 hover:bg-indigo-100 text-indigo-800 border border-indigo-200 dark:bg-indigo-500/15 dark:hover:bg-indigo-500/25 dark:text-indigo-200 dark:border-indigo-500/30 font-mono font-semibold transition"
                      title={`Abrir detalle de ${cleanText(c.provider_name || c.label, c.source_id)}`}
                    >
                      <FileSearch className="w-3.5 h-3.5" />
                      <span>{cleanText(c.provider_name || c.label, cleanText(c.source_id, 'Fuente'))}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))
        )}
        {chatLoading && (
          <div
            aria-live="polite"
            className="inline-flex items-center gap-2 p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300 mr-12 text-xs font-medium shadow-sm"
          >
            <Loader2 className="w-3.5 h-3.5 animate-spin text-indigo-600 dark:text-indigo-400" />
            <span>Analizando expediente verificado...</span>
          </div>
        )}
        <div ref={endRef} />
      </div>

      <div className="flex gap-2">
        <label htmlFor="rag-question-input" className="sr-only">
          Pregunta al consultor documental
        </label>
        <input
          id="rag-question-input"
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault();
              sendQuestion();
            }
          }}
          placeholder="Ej. ¿Por qué se descartó esta propuesta o cuál ofrece mejor garantía?"
          className="flex-1 h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 text-sm text-slate-900 dark:text-white placeholder:text-slate-500 dark:placeholder:text-slate-400"
        />
        <button
          type="button"
          disabled={chatLoading || !question.trim()}
          onClick={() => sendQuestion()}
          className="h-10 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-semibold inline-flex items-center gap-2 shadow-sm transition"
        >
          {chatLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" strokeWidth={1.75} />}
          <span>{chatLoading ? 'Analizando...' : 'Consultar'}</span>
        </button>
      </div>
    </section>
  );
}

export function HumanReviewView({
  evaluationId,
  comparativeTable,
  currentUser,
  onToast,
}) {
  const [reviews, setReviews] = useState([]);
  const [selectedProposal, setSelectedProposal] = useState(
    comparativeTable?.[0]?.proposal_id || ''
  );
  const [decision, setDecision] = useState('Confirmar');
  const [notes, setNotes] = useState('');
  const [reviewMsg, setReviewMsg] = useState({ type: '', text: '' });
  const [submitting, setSubmitting] = useState(false);

  const canReview =
    currentUser?.role === 'evaluador' || currentUser?.role === 'aprobador';

  useEffect(() => {
    if (comparativeTable?.length > 0) {
      setSelectedProposal(comparativeTable[0].proposal_id);
    }
  }, [evaluationId, comparativeTable]);

  useEffect(() => {
    if (!evaluationId) return;
    listReviews(evaluationId)
      .then((d) => setReviews(d.reviews || []))
      .catch(() => {});
  }, [evaluationId]);

  const submitReview = async (e) => {
    e.preventDefault();
    setReviewMsg({ type: '', text: '' });
    if (!canReview) {
      setReviewMsg({
        type: 'warn',
        text: 'Tu rol actual no permite registrar revisiones humanas.',
      });
      return;
    }
    setSubmitting(true);
    try {
      const created = await createReview(evaluationId, {
        proposal_id: selectedProposal,
        decision,
        notes,
      });
      setReviews((prev) => [created, ...prev]);
      setNotes('');
      setReviewMsg({
        type: 'ok',
        text: 'Revisión humana cifrada (AES-256-GCM) y encadenada en bitácora SHA-256.',
      });
      onToast?.('Nota del comité registrada y sellada en SHA-256.', 'success');
    } catch (err) {
      setReviewMsg({ type: 'err', text: err.message });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4 shadow-sm">
      <div className="flex items-center gap-3">
        <div className="w-9 h-9 rounded-lg bg-emerald-50 dark:bg-emerald-500/15 border border-emerald-200 dark:border-emerald-500/30 flex items-center justify-center text-emerald-700 dark:text-emerald-300">
          <ClipboardCheck className="w-4 h-4" strokeWidth={1.75} />
        </div>
        <div>
          <h3 className="text-base font-bold text-slate-900 dark:text-white">
            Revisión Humana y Notas del Comité
          </h3>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Cada observación queda firmada por rol RBAC, cifrada AES-256-GCM y sellada en SHA-256
          </p>
        </div>
      </div>

      {!canReview && (
        <div className="flex items-center gap-2.5 rounded-lg border border-amber-200 bg-amber-50 text-amber-900 dark:bg-amber-950/40 dark:border-amber-800 dark:text-amber-100 px-3.5 py-2.5 text-xs">
          <Lock className="w-4 h-4 shrink-0" />
          <span>
            {currentUser?.role === 'auditor'
              ? 'Rol Auditor: acceso de consulta y verificación (solo lectura).'
              : 'Se requiere rol Evaluador o Comité de Adjudicación para firmar revisiones.'}
          </span>
        </div>
      )}

      <form onSubmit={submitReview} className="space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label
              htmlFor="review-proposal-select"
              className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
            >
              Propuesta Evaluada
            </label>
            <select
              id="review-proposal-select"
              value={selectedProposal}
              disabled={!canReview}
              onChange={(e) => setSelectedProposal(e.target.value)}
              className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 text-xs text-slate-900 dark:text-white disabled:opacity-60"
            >
              {(comparativeTable || []).map((row) => {
                const validIdx =
                  row.status === 'valid'
                    ? comparativeTable
                        .filter((r) => r.status === 'valid')
                        .findIndex((r) => r.proposal_id === row.proposal_id) + 1
                    : null;
                const prefix = validIdx ? `#${validIdx}` : 'Descalificada ·';
                return (
                  <option key={row.proposal_id} value={row.proposal_id}>
                    {prefix} {cleanText(row.provider_name, row.proposal_id)}
                  </option>
                );
              })}
            </select>
          </div>

          <div>
            <label
              htmlFor="review-decision-select"
              className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
            >
              Decisión del Comité
            </label>
            <select
              id="review-decision-select"
              value={decision}
              disabled={!canReview}
              onChange={(e) => setDecision(e.target.value)}
              className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 text-xs text-slate-900 dark:text-white disabled:opacity-60"
            >
              <option value="Confirmar">Confirmar Dictamen IA</option>
              <option value="Observar">Agregar Observación</option>
              <option value="Ajustar">Ajustar Decisión</option>
              <option value="Rechazar">Rechazar en Comité</option>
            </select>
          </div>
        </div>

        <div>
          <label
            htmlFor="review-notes-input"
            className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1"
          >
            Observación Técnica o Financiera
          </label>
          <textarea
            id="review-notes-input"
            rows={3}
            disabled={!canReview}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Nota técnica o financiera del comité (cifrada con AES-256-GCM en la bitácora)..."
            className="w-full rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 py-2.5 text-sm text-slate-900 dark:text-white placeholder:text-slate-500 dark:placeholder:text-slate-400 disabled:opacity-60"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs text-slate-600 dark:text-slate-400">
            Firmando como{' '}
            <strong className="text-slate-900 dark:text-white">
              {cleanText(currentUser?.full_name, currentUser?.username)}
            </strong>{' '}
            ({ROLE_META[currentUser?.role]?.fullLabel || cleanText(currentUser?.role)})
          </span>
          <button
            type="submit"
            disabled={!canReview || submitting}
            className="inline-flex items-center gap-1.5 h-10 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-200 disabled:text-slate-500 dark:disabled:bg-slate-800 dark:disabled:text-slate-400 text-white text-sm font-semibold shadow-sm transition"
          >
            {!canReview && <Lock className="w-4 h-4" />}
            <span>{submitting ? 'Guardando...' : 'Registrar Revisión'}</span>
          </button>
        </div>

        {reviewMsg.text && (
          <div
            className={`text-xs px-3.5 py-2.5 rounded-lg border font-medium ${
              reviewMsg.type === 'ok'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-900 dark:bg-emerald-950/50 dark:border-emerald-800 dark:text-emerald-100'
                : reviewMsg.type === 'warn'
                ? 'bg-amber-50 border-amber-200 text-amber-900 dark:bg-amber-950/50 dark:border-amber-800 dark:text-amber-100'
                : 'bg-rose-50 border-rose-200 text-rose-900 dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-100'
            }`}
          >
            {reviewMsg.text}
          </div>
        )}
      </form>

      <div className="max-h-64 overflow-y-auto space-y-2 pt-3 border-t border-slate-200 dark:border-slate-800">
        {reviews.length === 0 ? (
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Sin notas humanas registradas aún en este expediente.
          </p>
        ) : (
          reviews.map((rev) => (
            <div
              key={rev.review_id}
              className="text-xs p-3.5 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800"
            >
              <div className="flex flex-wrap justify-between gap-2 text-slate-600 dark:text-slate-400">
                <span>
                  <strong className="text-slate-900 dark:text-white">
                    {cleanText(rev.reviewer_username)}
                  </strong>{' '}
                  ({ROLE_META[rev.reviewer_role]?.badge || cleanText(rev.reviewer_role)}) —{' '}
                  <span className="font-bold text-emerald-800 dark:text-emerald-300">
                    {cleanText(rev.decision)}
                  </span>
                </span>
                <span className="font-mono tabular-nums">
                  {formatDateTime(rev.created_at)}
                </span>
              </div>
              <div className="text-slate-800 dark:text-slate-200 mt-1.5">
                {cleanText(rev.notes, '(Sin notas adicionales)')}
              </div>
            </div>
          ))
        )}
      </div>
    </section>
  );
}
