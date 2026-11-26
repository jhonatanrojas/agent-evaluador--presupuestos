import React, { useEffect, useState } from 'react';
import { MessageSquare, Send, ClipboardCheck } from 'lucide-react';
import { askRagChat, createReview, listReviews } from '../api';

const SUGGESTED_QUESTIONS = [
  '¿Por qué se descartaron las propuestas rechazadas?',
  '¿Qué proveedor ofrece mejor garantía y soporte?',
  'Compara el TCO real en USD y Bs. BCV',
];

export function RagAndReviewPanel({ evaluationId, comparativeTable, currentUser }) {
  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [chatLoading, setChatLoading] = useState(false);

  const [reviews, setReviews] = useState([]);
  const [selectedProposal, setSelectedProposal] = useState(
    comparativeTable?.[0]?.proposal_id || ''
  );
  const [decision, setDecision] = useState('Confirmar');
  const [notes, setNotes] = useState('');
  const [reviewMsg, setReviewMsg] = useState('');

  useEffect(() => {
    if (!evaluationId) return;
    listReviews(evaluationId)
      .then((d) => setReviews(d.reviews || []))
      .catch(() => {});
  }, [evaluationId]);

  const sendQuestion = async (qText) => {
    const q = (qText ?? question).trim();
    if (!q) return;
    setQuestion('');
    setMessages((prev) => [...prev, { role: 'user', text: q }]);
    setChatLoading(true);
    try {
      const res = await askRagChat(evaluationId, q);
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: res.answer, citations: res.citations || [] },
      ]);
    } catch (err) {
      setMessages((prev) => [...prev, { role: 'assistant', text: err.message }]);
    } finally {
      setChatLoading(false);
    }
  };

  const submitReview = async (e) => {
    e.preventDefault();
    setReviewMsg('');
    try {
      const created = await createReview(evaluationId, {
        proposal_id: selectedProposal,
        decision,
        notes,
      });
      setReviews((prev) => [created, ...prev]);
      setNotes('');
      setReviewMsg('Revisión registrada y cifrada en bitácora.');
    } catch (err) {
      setReviewMsg(err.message);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      {/* Chat RAG Documental */}
      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4 shadow-xl">
        <div className="flex items-center gap-2.5">
          <MessageSquare className="w-5 h-5 text-blue-400" />
          <h3 className="text-base font-semibold text-white">
            Consulta Documental (RAG Estricto)
          </h3>
        </div>

        <div className="flex flex-wrap gap-2">
          {SUGGESTED_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => sendQuestion(q)}
              className="text-xs px-2.5 py-1 rounded-lg bg-slate-950 hover:bg-slate-800 border border-slate-800 text-slate-300"
            >
              {q}
            </button>
          ))}
        </div>

        <div className="bg-slate-950 border border-slate-800 rounded-xl p-3.5 h-60 overflow-y-auto space-y-3 text-xs">
          {messages.length === 0 ? (
            <p className="text-slate-500">
              Formula preguntas directas sobre costos, descartes o garantías. Todas las
              respuestas se basan únicamente en los documentos evaluados.
            </p>
          ) : (
            messages.map((m, idx) => (
              <div
                key={idx}
                className={`p-3 rounded-xl ${
                  m.role === 'user'
                    ? 'bg-blue-600/20 border border-blue-500/30 text-blue-100 ml-6'
                    : 'bg-slate-900 border border-slate-800 text-slate-200 mr-6 whitespace-pre-line'
                }`}
              >
                <div>{m.text}</div>
                {m.citations?.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {m.citations.map((c, i) => (
                      <span
                        key={i}
                        className="text-[10px] px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-mono"
                      >
                        Fuente: {c.source_id}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))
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
            className="flex-1 rounded-xl bg-slate-950 border border-slate-700 px-3.5 py-2 text-sm text-white"
          />
          <button
            type="button"
            disabled={chatLoading}
            onClick={() => sendQuestion()}
            className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium inline-flex items-center gap-1.5"
          >
            <Send className="w-4 h-4" />
            Consultar
          </button>
        </div>
      </section>

      {/* Revisión Humana Auditada */}
      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4 shadow-xl">
        <div className="flex items-center gap-2.5">
          <ClipboardCheck className="w-5 h-5 text-emerald-400" />
          <h3 className="text-base font-semibold text-white">
            Revisión Humana y Notas del Comité
          </h3>
        </div>

        <form onSubmit={submitReview} className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <select
              value={selectedProposal}
              onChange={(e) => setSelectedProposal(e.target.value)}
              className="rounded-xl bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white"
            >
              {(comparativeTable || []).map((row) => (
                <option key={row.proposal_id} value={row.proposal_id}>
                  #{row.rank_position} {row.provider_name}
                </option>
              ))}
            </select>

            <select
              value={decision}
              onChange={(e) => setDecision(e.target.value)}
              className="rounded-xl bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white"
            >
              <option value="Confirmar">Confirmar Dictamen IA</option>
              <option value="Observar">Agregar Observación</option>
              <option value="Ajustar">Ajustar Decisión</option>
              <option value="Rechazar">Rechazar en Comité</option>
            </select>
          </div>

          <textarea
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Nota de revisión del comité (se cifra AES-256-GCM en bitácora)..."
            className="w-full rounded-xl bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white"
          />

          <div className="flex items-center justify-between gap-2">
            <span className="text-xs text-slate-400">
              {currentUser
                ? `Firmando como ${currentUser.username} (${currentUser.role})`
                : 'Inicia sesión como Evaluador o Aprobador para firmar revisión.'}
            </span>
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold"
            >
              Registrar Revisión
            </button>
          </div>
          {reviewMsg && <div className="text-xs text-amber-300">{reviewMsg}</div>}
        </form>

        <div className="max-h-40 overflow-y-auto space-y-2 pt-2 border-t border-slate-800">
          {reviews.map((rev) => (
            <div
              key={rev.review_id}
              className="text-xs p-2.5 rounded-xl bg-slate-950 border border-slate-800"
            >
              <div className="flex justify-between text-slate-400">
                <span>
                  <strong className="text-white">{rev.reviewer_username}</strong> ({rev.reviewer_role}) —{' '}
                  <span className="text-emerald-300">{rev.decision}</span>
                </span>
                <span className="font-mono">{rev.created_at}</span>
              </div>
              <div className="text-slate-200 mt-1">{rev.notes}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
