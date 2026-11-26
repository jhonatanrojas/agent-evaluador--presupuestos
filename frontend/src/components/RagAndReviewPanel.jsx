import React, { useEffect, useMemo, useState } from 'react';
import {
  MessageSquare,
  Send,
  ClipboardCheck,
  Lock,
  Sparkles,
  FileSearch,
  ShieldCheck,
} from 'lucide-react';
import { askRagChat, createReview, listReviews } from '../api';
import { cleanText, formatDateTime } from '../utils/format';

export function RagAndReviewPanel({
  evaluationId,
  comparativeTable,
  discardVerdicts = [],
  currentUser,
  onOpenLogin,
  onInspectProposal,
  ragRef,
  reviewRef,
}) {
  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [chatLoading, setChatLoading] = useState(false);

  const [reviews, setReviews] = useState([]);
  const [selectedProposal, setSelectedProposal] = useState(
    comparativeTable?.[0]?.proposal_id || ''
  );
  const [decision, setDecision] = useState('Confirmar');
  const [notes, setNotes] = useState('');
  const [reviewMsg, setReviewMsg] = useState({ type: '', text: '' });

  useEffect(() => {
    if (comparativeTable?.length > 0) {
      setSelectedProposal(comparativeTable[0].proposal_id);
    }
  }, [evaluationId, comparativeTable]);

  useEffect(() => {
    if (!evaluationId) return;
    setMessages([]);
    listReviews(evaluationId)
      .then((d) => setReviews(d.reviews || []))
      .catch(() => {});
  }, [evaluationId]);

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
        { role: 'assistant', text: err.message, citations: [] },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  const submitReview = async (e) => {
    e.preventDefault();
    setReviewMsg({ type: '', text: '' });
    if (!currentUser) {
      setReviewMsg({
        type: 'warn',
        text: 'Debes iniciar sesión como Evaluador o Comité Aprobador para firmar una revisión.',
      });
      return;
    }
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
    } catch (err) {
      setReviewMsg({ type: 'err', text: err.message });
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      {/* Chat RAG Documental */}
      <section
        ref={ragRef}
        className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 space-y-4 shadow-sm dark:shadow-xl flex flex-col"
      >
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-50 dark:bg-blue-500/15 border border-blue-200 dark:border-blue-500/30 flex items-center justify-center text-blue-600 dark:text-blue-400">
              <MessageSquare className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 dark:text-white">
                💬 Consultor IA del Expediente (RAG)
              </h3>
              <p className="text-[11px] text-emerald-700 dark:text-emerald-300 inline-flex items-center gap-1 font-medium">
                <ShieldCheck className="w-3 h-3" />
                Responde exclusivamente sobre el expediente cifrado AES-256-GCM
              </p>
            </div>
          </div>
        </div>

        {/* 4 Chips de Preguntas Rápidas */}
        <div className="space-y-1.5">
          <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 inline-flex items-center gap-1">
            <Sparkles className="w-3 h-3 text-amber-500" />
            Preguntas rápidas para el comité:
          </div>
          <div className="flex flex-wrap gap-1.5">
            {suggestedQuestions.map((q) => (
              <button
                key={q}
                type="button"
                disabled={chatLoading}
                onClick={() => sendQuestion(q)}
                className="text-left text-xs px-2.5 py-1.5 rounded-xl bg-slate-50 hover:bg-blue-50 text-slate-700 hover:text-blue-800 border border-slate-200 hover:border-blue-300 dark:bg-slate-950 dark:hover:bg-blue-600/20 dark:border-slate-800 dark:hover:border-blue-500/40 dark:text-slate-300 dark:hover:text-blue-200 transition disabled:opacity-60"
              >
                {q}
              </button>
            ))}
          </div>
        </div>

        {/* Área de chat */}
        <div className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-xl p-3.5 h-64 overflow-y-auto space-y-3 text-xs flex-1">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center text-slate-500 dark:text-slate-400 px-4">
              <MessageSquare className="w-7 h-7 mb-2 opacity-40" />
              <p>
                Haz clic en una pregunta sugerida o escribe tu consulta sobre costos BCV, garantías, fletes ocultos o causas de descarte.
              </p>
            </div>
          ) : (
            messages.map((m, idx) => (
              <div
                key={idx}
                className={`p-3 rounded-xl leading-relaxed ${
                  m.role === 'user'
                    ? 'bg-blue-600 text-white ml-8 shadow-sm'
                    : 'bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-800 dark:text-slate-200 mr-6 whitespace-pre-line shadow-sm dark:shadow-none'
                }`}
              >
                <div>{m.text}</div>
                {m.citations?.length > 0 && (
                  <div className="mt-2.5 pt-2 border-t border-slate-200/70 dark:border-slate-800 flex flex-wrap gap-1.5">
                    {m.citations.map((c, i) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() => onInspectProposal?.(c.source_id)}
                        className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-md bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-blue-300 dark:border-slate-700 font-mono transition"
                        title={`Inspeccionar documento ${c.source_id}`}
                      >
                        <FileSearch className="w-3 h-3" />
                        [{cleanText(c.source_id)}]
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
          {chatLoading && (
            <div className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400 mr-10 animate-pulse">
              Consultando documentos verificados del expediente...
            </div>
          )}
        </div>

        <div className="flex gap-2">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                sendQuestion();
              }
            }}
            placeholder="Ej. ¿Por qué se descartó esta propuesta?"
            className="flex-1 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 py-2 text-sm text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25 focus:border-blue-500"
          />
          <button
            type="button"
            disabled={chatLoading || !question.trim()}
            onClick={() => sendQuestion()}
            className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 dark:hover:bg-blue-500 disabled:opacity-50 text-white text-xs sm:text-sm font-semibold inline-flex items-center gap-1.5 shadow-sm transition"
          >
            <Send className="w-4 h-4" />
            Consultar
          </button>
        </div>
      </section>

      {/* Revisión Humana Auditada */}
      <section
        ref={reviewRef}
        className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 space-y-4 shadow-sm dark:shadow-xl flex flex-col"
      >
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-emerald-50 dark:bg-emerald-500/15 border border-emerald-200 dark:border-emerald-500/30 flex items-center justify-center text-emerald-600 dark:text-emerald-400">
            <ClipboardCheck className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Revisión Humana y Notas del Comité
            </h3>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              Cada observación queda firmada por rol RBAC y sellada en SHA-256
            </p>
          </div>
        </div>

        <form onSubmit={submitReview} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <select
              value={selectedProposal}
              onChange={(e) => setSelectedProposal(e.target.value)}
              className="rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs text-slate-900 dark:text-white focus:outline-none focus:border-blue-500"
            >
              {(comparativeTable || []).map((row) => {
                const validIdx =
                  row.status === 'valid'
                    ? comparativeTable
                        .filter((r) => r.status === 'valid')
                        .findIndex((r) => r.proposal_id === row.proposal_id) + 1
                    : null;
                const prefix = validIdx ? `#${validIdx}` : '🚫 Descalificada ·';
                return (
                  <option key={row.proposal_id} value={row.proposal_id}>
                    {prefix} {cleanText(row.provider_name, row.proposal_id)}
                  </option>
                );
              })}
            </select>

            <select
              value={decision}
              onChange={(e) => setDecision(e.target.value)}
              className="rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs text-slate-900 dark:text-white focus:outline-none focus:border-blue-500"
            >
              <option value="Confirmar">Confirmar Dictamen IA</option>
              <option value="Observar">Agregar Observación</option>
              <option value="Ajustar">Ajustar Decisión</option>
              <option value="Rechazar">Rechazar en Comité</option>
            </select>
          </div>

          <textarea
            rows={3}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Nota técnica o financiera del comité (se cifra con AES-256-GCM en la bitácora)..."
            className="w-full rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 py-2.5 text-xs text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25 focus:border-blue-500"
          />

          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs text-slate-600 dark:text-slate-400">
              {currentUser ? (
                <span>
                  Firmando como{' '}
                  <strong className="text-slate-900 dark:text-white">
                    {cleanText(currentUser.full_name, currentUser.username)}
                  </strong>{' '}
                  ({cleanText(currentUser.role)})
                </span>
              ) : (
                <button
                  type="button"
                  onClick={onOpenLogin}
                  className="inline-flex items-center gap-1 text-blue-600 dark:text-blue-400 font-semibold hover:underline"
                >
                  <Lock className="w-3 h-3" /> Iniciar sesión para firmar revisión
                </button>
              )}
            </span>
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 dark:hover:bg-emerald-500 text-white text-xs font-semibold shadow-sm transition"
            >
              Registrar Revisión
            </button>
          </div>

          {reviewMsg.text && (
            <div
              className={`text-xs px-3 py-2 rounded-xl border ${
                reviewMsg.type === 'ok'
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-800 dark:bg-emerald-500/10 dark:border-emerald-500/30 dark:text-emerald-200'
                  : reviewMsg.type === 'warn'
                  ? 'bg-amber-50 border-amber-200 text-amber-800 dark:bg-amber-500/10 dark:border-amber-500/30 dark:text-amber-200'
                  : 'bg-rose-50 border-rose-200 text-rose-800 dark:bg-rose-500/10 dark:border-rose-500/30 dark:text-rose-200'
              }`}
            >
              {reviewMsg.text}
            </div>
          )}
        </form>

        <div className="max-h-48 overflow-y-auto space-y-2 pt-3 border-t border-slate-200 dark:border-slate-800 flex-1">
          {reviews.length === 0 ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Sin notas humanas registradas aún en este expediente.
            </p>
          ) : (
            reviews.map((rev) => (
              <div
                key={rev.review_id}
                className="text-xs p-3 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800"
              >
                <div className="flex flex-wrap justify-between gap-2 text-slate-500 dark:text-slate-400">
                  <span>
                    <strong className="text-slate-900 dark:text-white">
                      {cleanText(rev.reviewer_username)}
                    </strong>{' '}
                    ({cleanText(rev.reviewer_role)}) —{' '}
                    <span className="font-bold text-emerald-700 dark:text-emerald-300">
                      {cleanText(rev.decision)}
                    </span>
                  </span>
                  <span className="font-mono text-[11px]">
                    {formatDateTime(rev.created_at)}
                  </span>
                </div>
                <div className="text-slate-800 dark:text-slate-200 mt-1">
                  {cleanText(rev.notes, '(Sin notas adicionales)')}
                </div>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
}
