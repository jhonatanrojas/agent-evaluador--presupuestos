import React, { useMemo, useRef, useState } from 'react';
import {
  Award,
  Download,
  FileText,
  FileSpreadsheet,
  FileJson,
  XCircle,
  CheckCircle2,
  ShieldAlert,
  Search,
  Clock,
  Layers,
  AlertOctagon,
  TrendingDown,
  MessageSquare,
  ClipboardCheck,
  ShieldCheck,
  Zap,
  Check,
  ArrowRight,
  Lock,
} from 'lucide-react';
import {
  getCsvDownloadUrl,
  getMarkdownDownloadUrl,
  getPdfDownloadUrl,
  getSalidaJsonDownloadUrl,
  getXlsxDownloadUrl,
  updateProjectStatus,
} from '../api';
import {
  DISCARD_CAUSE_META,
  MULTIMODAL_BADGE,
  PROTECTION_META,
  cleanText,
  computeAccountingBreakdown,
  formatMoney,
  formatUsd,
  formatVes,
  getExt,
} from '../utils/format';
import { ProposalEvidenceDrawer } from './ProposalEvidenceDrawer';
import { RagAndReviewPanel } from './RagAndReviewPanel';

const PROCESS_FLOW = [
  'En recepción',
  'En evaluación',
  'En revisión del comité',
  'Adjudicado',
  'Cerrado',
];

function ScoreBar({ label, value }) {
  const pct = Math.min(100, Math.max(0, Number(value || 0)));
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs">
        <span className="text-slate-600 dark:text-slate-400">{label}</span>
        <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">
          {pct.toFixed(1)}
        </span>
      </div>
      <div className="h-2 rounded-full bg-slate-200 dark:bg-slate-950 overflow-hidden">
        <div
          className="h-full bg-gradient-to-r from-blue-600 to-emerald-500 rounded-full"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

export function FeasibilityReport({
  report,
  currentUser,
  onOpenLogin,
  onStatusUpdated,
}) {
  const [filter, setFilter] = useState('all');
  const [currencyMode, setCurrencyMode] = useState('dual');
  const [selectedProposal, setSelectedProposal] = useState(null);
  const [localProjectStatus, setLocalProjectStatus] = useState(null);
  const [statusFeedback, setStatusFeedback] = useState({ type: '', text: '' });
  const [statusLoading, setStatusLoading] = useState(false);

  const ragRef = useRef(null);
  const reviewRef = useRef(null);

  const comparativeTable = report?.comparative_table || [];
  const discardVerdicts = report?.discard_verdicts || [];

  const validRankById = useMemo(() => {
    const map = {};
    let idx = 1;
    for (const row of comparativeTable) {
      if (row.status === 'valid') {
        map[row.proposal_id] = idx;
        idx += 1;
      }
    }
    return map;
  }, [comparativeTable]);

  const { threatsCount, injectionCount, arithCount, hwPowerCount, auditDuration } =
    useMemo(() => {
      let inj = 0;
      let arith = 0;
      let hw = 0;
      let totalIssues = 0;

      for (const row of comparativeTable) {
        const reasons = row.discard_reasons || [];
        totalIssues += reasons.length;
        for (const r of reasons) {
          if (r.code === 'prompt_injection') inj += 1;
          else if (r.code === 'arithmetic_error') arith += 1;
          else if (
            r.code === 'hardware_incompatibility' ||
            r.code === 'insufficient_power'
          ) {
            hw += 1;
          }
        }
      }

      let dur = report?.duration_seconds;
      if (dur == null && report?.started_at && report?.finished_at) {
        const ms =
          new Date(report.finished_at).getTime() - new Date(report.started_at).getTime();
        if (Number.isFinite(ms) && ms >= 0) dur = ms / 1000;
      }

      return {
        threatsCount: totalIssues,
        injectionCount: inj,
        arithCount: arith,
        hwPowerCount: hw,
        auditDuration: typeof dur === 'number' ? dur : null,
      };
    }, [comparativeTable, report]);

  if (!report) return null;

  const { evaluation_id, project, summary, recommended } = report;
  const currentStatus = localProjectStatus || project.status;
  const bcvRate = Number(report.bcv_rate_usd_ves || 50);

  const filteredRows = comparativeTable.filter((row) => {
    if (filter === 'valid') return row.status === 'valid';
    if (filter === 'discarded') return row.status === 'discarded';
    return true;
  });

  const handleTransition = async (nextStatus) => {
    setStatusFeedback({ type: '', text: '' });
    if (!currentUser) {
      setStatusFeedback({
        type: 'warn',
        text: 'Inicia sesión como Evaluador o Comité Aprobador para cambiar la etapa del proceso.',
      });
      return;
    }
    setStatusLoading(true);
    try {
      const updated = await updateProjectStatus(project.project_id, {
        status: nextStatus,
        adjudicated_proposal_id:
          nextStatus === 'Adjudicado' ? recommended?.proposal_id || null : null,
      });
      setLocalProjectStatus(updated.status);
      setStatusFeedback({
        type: 'ok',
        text: `Proceso actualizado a "${updated.status}" en bitácora SHA-256.`,
      });
      onStatusUpdated?.(updated);
    } catch (err) {
      setStatusFeedback({ type: 'err', text: err.message });
    } finally {
      setStatusLoading(false);
    }
  };

  const openProposalById = (proposalId) => {
    const found = comparativeTable.find((r) => r.proposal_id === proposalId);
    if (found) setSelectedProposal(found);
  };

  const recommendedRow = recommended
    ? comparativeTable.find((r) => r.proposal_id === recommended.proposal_id) || recommended
    : null;

  const currentFlowIndex = Math.max(0, PROCESS_FLOW.indexOf(currentStatus));

  return (
    <div className="space-y-6">
      {/* Encabezado Ejecutivo + Moneda + Exportaciones */}
      <div className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 sm:p-6 space-y-4 shadow-sm dark:shadow-xl">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] uppercase tracking-wider text-blue-700 dark:text-blue-400 font-bold">
                Informe Ejecutivo de Factibilidad Financiera
              </span>
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-blue-50 text-blue-700 border border-blue-200 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-500/30">
                {currentStatus}
              </span>
            </div>
            <h2 className="text-xl sm:text-2xl font-extrabold text-slate-900 dark:text-white tracking-tight">
              {cleanText(project.name, 'Evaluación de Propuestas')}
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {cleanText(project.location, 'Ubicación institucional')} · Tasa oficial BCV:{' '}
              <strong className="font-mono text-slate-800 dark:text-slate-200">
                Bs. {bcvRate.toFixed(2)}/USD
              </strong>{' '}
              · ID: <span className="font-mono">{evaluation_id}</span>
            </p>
          </div>

          <div className="flex flex-col items-start sm:items-end gap-2.5">
            {/* Selector Global de Moneda */}
            <div
              role="group"
              aria-label="Moneda del reporte"
              className="inline-flex items-center rounded-xl bg-slate-100 dark:bg-slate-950 p-1 border border-slate-200 dark:border-slate-800 text-xs"
            >
              {[
                { id: 'usd', label: 'USD $' },
                { id: 'ves', label: 'Bolívares Bs.' },
                { id: 'dual', label: 'Dual USD + Bs.' },
              ].map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setCurrencyMode(m.id)}
                  className={`px-3 py-1.5 rounded-lg font-semibold transition ${
                    currencyMode === m.id
                      ? 'bg-blue-600 text-white shadow-sm'
                      : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>

            {/* Exportación Comité */}
            <div className="flex flex-wrap items-center gap-2">
              <a
                href={getPdfDownloadUrl(evaluation_id)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 dark:hover:bg-emerald-500 text-white text-xs font-semibold shadow-sm transition"
              >
                <Download className="w-3.5 h-3.5" />
                Informe Ejecutivo PDF
              </a>
              <a
                href={getXlsxDownloadUrl(evaluation_id)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 dark:hover:bg-blue-500 text-white text-xs font-semibold shadow-sm transition"
              >
                <FileSpreadsheet className="w-3.5 h-3.5" />
                Tabla Excel (.xlsx)
              </a>
              <a
                href={getCsvDownloadUrl(evaluation_id)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 border border-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-100 dark:border-slate-700 text-xs font-semibold transition"
              >
                CSV
              </a>
              <a
                href={getSalidaJsonDownloadUrl(evaluation_id)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white dark:bg-slate-950 dark:hover:bg-slate-800 border border-slate-700 text-xs font-mono font-semibold transition"
              >
                <FileJson className="w-3.5 h-3.5 text-amber-400" />
                salida.json
              </a>
              <a
                href={getMarkdownDownloadUrl(evaluation_id)}
                className="inline-flex items-center gap-1 px-2.5 py-2 rounded-xl text-slate-600 hover:text-slate-900 hover:bg-slate-100 dark:text-slate-400 dark:hover:text-white dark:hover:bg-slate-800 text-xs font-medium transition"
                title="Descargar versión Markdown"
              >
                <FileText className="w-3.5 h-3.5" />
                MD
              </a>
            </div>
          </div>
        </div>

        {/* Barra de Estado del Comité (E.1) y Acciones Rápidas */}
        <div className="pt-4 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {PROCESS_FLOW.map((st, idx) => {
              const isDone = idx < currentFlowIndex;
              const isCurrent = idx === currentFlowIndex;
              const canClick =
                st !== currentStatus &&
                ((st === 'Adjudicado' || st === 'Cerrado')
                  ? currentUser?.role === 'aprobador' || !currentUser
                  : idx >= currentFlowIndex);

              return (
                <React.Fragment key={st}>
                  <button
                    type="button"
                    disabled={statusLoading || !canClick}
                    onClick={() => handleTransition(st)}
                    title={
                      st === currentStatus
                        ? 'Etapa actual'
                        : `Cambiar estado a ${st}`
                    }
                    className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition ${
                      isCurrent
                        ? 'bg-blue-600 text-white border-blue-600 shadow-sm'
                        : isDone
                        ? 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30'
                        : 'bg-slate-50 text-slate-600 border-slate-200 hover:border-blue-400 hover:text-blue-700 dark:bg-slate-950 dark:text-slate-400 dark:border-slate-800 dark:hover:border-blue-500/50 dark:hover:text-blue-300 disabled:opacity-60'
                    }`}
                  >
                    {isDone && <Check className="w-3 h-3" />}
                    {st}
                  </button>
                  {idx < PROCESS_FLOW.length - 1 && (
                    <ArrowRight className="w-3 h-3 text-slate-400 hidden sm:inline" />
                  )}
                </React.Fragment>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() =>
                reviewRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
              }
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 text-xs font-semibold transition"
            >
              <ClipboardCheck className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
              Nota / Revisión Humana
            </button>
            <button
              type="button"
              onClick={() =>
                ragRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
              }
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 dark:bg-blue-500/15 dark:hover:bg-blue-500/25 dark:text-blue-300 dark:border-blue-500/30 text-xs font-semibold transition"
            >
              <MessageSquare className="w-3.5 h-3.5" />
              Consultor IA (RAG)
            </button>
          </div>
        </div>

        {statusFeedback.text && (
          <div
            className={`flex flex-wrap items-center justify-between gap-2 text-xs px-3.5 py-2 rounded-xl border ${
              statusFeedback.type === 'ok'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800 dark:bg-emerald-500/10 dark:border-emerald-500/30 dark:text-emerald-200'
                : statusFeedback.type === 'warn'
                ? 'bg-amber-50 border-amber-200 text-amber-800 dark:bg-amber-500/10 dark:border-amber-500/30 dark:text-amber-200'
                : 'bg-rose-50 border-rose-300 text-rose-900 font-semibold dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-200'
            }`}
          >
            <span>{statusFeedback.text}</span>
            {!currentUser && onOpenLogin && (
              <button
                type="button"
                onClick={onOpenLogin}
                className="inline-flex items-center gap-1 font-bold underline"
              >
                <Lock className="w-3 h-3" /> Iniciar Sesión
              </button>
            )}
          </div>
        )}
      </div>

      {/* 4 Tarjetas KPI Superiores */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
            <span>Total Evaluadas</span>
            <Layers className="w-4 h-4 text-blue-600 dark:text-blue-400" />
          </div>
          <div className="text-2xl font-extrabold text-slate-900 dark:text-white mt-1.5 font-mono">
            {summary.total} ofertas
          </div>
          <div className="flex items-center gap-2 mt-2 text-xs font-semibold">
            <span className="px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30">
              {summary.valid_count} válidas
            </span>
            <span className="px-2 py-0.5 rounded-md bg-rose-50 text-rose-700 border border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30">
              {summary.discarded_count} descartadas
            </span>
          </div>
        </div>

        <div className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
            <span>Mejor TCO Validado</span>
            <TrendingDown className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
          </div>
          {recommended ? (
            <>
              <div className="text-xl sm:text-2xl font-extrabold text-emerald-700 dark:text-emerald-400 mt-1.5 font-mono">
                {currencyMode === 'ves'
                  ? formatVes(recommended.tco_ves)
                  : formatUsd(recommended.tco_usd)}
              </div>
              <div className="text-xs text-slate-500 dark:text-slate-400 font-mono mt-1">
                {currencyMode === 'ves'
                  ? formatUsd(recommended.tco_usd)
                  : formatVes(recommended.tco_ves)}
              </div>
            </>
          ) : (
            <div className="text-sm font-semibold text-rose-600 dark:text-rose-300 mt-2">
              Sin oferta válida
            </div>
          )}
        </div>

        <div className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
            <span>Amenazas / Errores Detectados</span>
            <AlertOctagon className="w-4 h-4 text-rose-600 dark:text-rose-400" />
          </div>
          <div className="text-2xl font-extrabold text-slate-900 dark:text-white mt-1.5 font-mono">
            {threatsCount} hallazgo(s)
          </div>
          <div className="flex flex-wrap gap-1.5 mt-2 text-[10px] font-semibold">
            <span className="px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300">
              {injectionCount} inyección IA
            </span>
            <span className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300">
              {arithCount} aritmética
            </span>
            <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300">
              {hwPowerCount} HW/energía
            </span>
          </div>
        </div>

        <div className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
            <span>Tiempo de Auditoría</span>
            <Clock className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          </div>
          <div className="text-2xl font-extrabold text-slate-900 dark:text-white mt-1.5 font-mono">
            {auditDuration != null ? `${auditDuration.toFixed(2)}s` : 'Completado'}
          </div>
          <div className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300 mt-2">
            <ShieldCheck className="w-3.5 h-3.5" />
            Bóveda AES-256-GCM Sellada
          </div>
        </div>
      </div>

      {/* Podio Destacado: Propuesta Recomendada #1 */}
      {recommended ? (
        <section className="bg-gradient-to-br from-emerald-50 via-white to-amber-50/50 dark:from-emerald-950/50 dark:via-slate-900 dark:to-slate-900 border-2 border-emerald-400/70 dark:border-emerald-500/50 rounded-2xl p-6 shadow-md dark:shadow-xl">
          <div className="flex flex-wrap items-start justify-between gap-5">
            <div className="space-y-2.5 max-w-2xl">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-emerald-800 bg-emerald-100 border border-emerald-300 dark:text-emerald-200 dark:bg-emerald-500/20 dark:border-emerald-500/40 px-3 py-1 rounded-full">
                  <Award className="w-4 h-4 text-amber-500" /> 🏆 Propuesta Recomendada (#1)
                </span>
                <span className="inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-1 rounded-full bg-amber-50 text-amber-800 border border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30">
                  <Zap className="w-3.5 h-3.5" />
                  {PROTECTION_META[recommendedRow?.protection_type] || 'Protección validada'}
                </span>
                {cleanText(recommendedRow?.warranty) && (
                  <span className="text-xs font-medium px-2.5 py-1 rounded-full bg-white dark:bg-slate-950 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300">
                    Garantía: {cleanText(recommendedRow.warranty)}
                  </span>
                )}
              </div>

              <h3 className="text-2xl font-extrabold text-slate-900 dark:text-white">
                {cleanText(recommended.provider_name, recommended.proposal_id)}
              </h3>
              <p className="text-xs font-mono text-slate-600 dark:text-slate-400">
                ID: {recommended.proposal_id} · RIF:{' '}
                {cleanText(recommended.provider_rif, 'Sin RIF registrado')} ·{' '}
                {cleanText(recommended.provider_city, 'Sin ubicación registrada')}
              </p>
              <p className="text-sm text-slate-700 dark:text-slate-200 leading-relaxed pt-1">
                {cleanText(recommended.dictamen_summary)}
              </p>

              {recommendedRow && (
                <button
                  type="button"
                  onClick={() => setSelectedProposal(recommendedRow)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 dark:hover:bg-emerald-500 text-white text-xs font-semibold shadow-sm transition mt-1"
                >
                  <Search className="w-3.5 h-3.5" />
                  Ver Evidencia Completa (#1)
                </button>
              )}
            </div>

            <div className="bg-white/95 dark:bg-slate-950/90 border border-emerald-200 dark:border-slate-800 rounded-2xl p-4 min-w-[260px] text-right shadow-sm space-y-2">
              <div className="flex justify-between items-center text-xs text-slate-500 dark:text-slate-400">
                <span>Monto Declarado</span>
                <span className="font-mono font-semibold text-slate-700 dark:text-slate-300">
                  {formatUsd(recommended.declared_total_usd)}
                </span>
              </div>
              <div className="pt-2 border-t border-slate-100 dark:border-slate-800">
                <div className="text-xs font-semibold text-slate-500 dark:text-slate-400">
                  Costo Total Real Ajustado (TCO)
                </div>
                <div className="text-3xl font-extrabold text-emerald-700 dark:text-emerald-400 font-mono mt-0.5">
                  {currencyMode === 'ves'
                    ? formatVes(recommended.tco_ves)
                    : formatUsd(recommended.tco_usd)}
                </div>
                <div className="text-xs font-mono text-slate-500 dark:text-slate-400 mt-0.5">
                  {currencyMode === 'ves'
                    ? formatUsd(recommended.tco_usd)
                    : formatVes(recommended.tco_ves)}
                </div>
              </div>
              <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs">
                <span className="text-slate-500 dark:text-slate-400">Puntaje Técnico Global</span>
                <span className="font-extrabold text-slate-900 dark:text-white font-mono">
                  {Number(recommended.overall_score || 0).toFixed(1)} / 100
                </span>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mt-6 pt-5 border-t border-emerald-200 dark:border-emerald-500/20">
            <ScoreBar
              label="Rendimiento Técnico"
              value={recommended.technical_score?.performance_score}
            />
            <ScoreBar
              label="Protección y Periféricos"
              value={recommended.technical_score?.protection_peripherals_score}
            />
            <ScoreBar
              label="Garantía y Soporte"
              value={recommended.technical_score?.warranty_support_score}
            />
            <ScoreBar
              label="Eficiencia TCO"
              value={recommended.technical_score?.tco_efficiency_score}
            />
          </div>
        </section>
      ) : (
        <section className="flex items-center gap-3 bg-rose-50 border border-rose-300 text-rose-900 font-semibold dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-200 rounded-2xl p-6 shadow-sm">
          <AlertOctagon className="w-6 h-6 text-rose-700 dark:text-rose-300 shrink-0" />
          <span>
            Ninguna propuesta superó las 7 validaciones técnicas, aritméticas y de seguridad.
          </span>
        </section>
      )}

      {/* Tabla Comparativa Interactiva */}
      <section className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 space-y-4 shadow-sm dark:shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Tabla Comparativa: Monto Declarado vs Costo Total Real (TCO)
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Haz clic en «Ver Detalle» para auditar ítems aritméticos, componentes HW, precios web o evidencia forense.
            </p>
          </div>
          <div className="inline-flex rounded-xl bg-slate-100 dark:bg-slate-950 p-1 border border-slate-200 dark:border-slate-800 text-xs">
            {[
              { id: 'all', label: `Todas (${summary.total})` },
              { id: 'valid', label: `Válidas (${summary.valid_count})` },
              { id: 'discarded', label: `Descartadas (${summary.discarded_count})` },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={`px-3 py-1.5 rounded-lg font-semibold transition ${
                  filter === tab.id
                    ? 'bg-blue-600 text-white shadow-sm'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="text-[11px] uppercase text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60">
              <tr>
                <th className="py-3 px-3">Posición</th>
                <th className="py-3 px-3">Proveedor / Archivo</th>
                <th className="py-3 px-3">Estado</th>
                <th className="py-3 px-3 text-right">Declarado</th>
                <th className="py-3 px-3 text-right">+ Fletes / Logística</th>
                <th className="py-3 px-3 text-right">+ Recargos / IVA Adic.</th>
                <th className="py-3 px-3 text-right">= Costo Total Real (TCO)</th>
                <th className="py-3 px-3 text-right">Calidad Técnica</th>
                <th className="py-3 px-3 text-right">Evidencia</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800/80">
              {filteredRows.map((row) => {
                const validRank = validRankById[row.proposal_id] || null;
                const acct = computeAccountingBreakdown(row);
                const ext =
                  cleanText(row.source_format) || getExt(row.filename || '');
                const fmtBadge = MULTIMODAL_BADGE[ext] || {
                  label: ext.toUpperCase() || 'DOC',
                  cls: 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
                };
                const declaredVes = acct.declared * bcvRate;
                const hasArithDiff = Math.abs(acct.arithmeticAdj) > 0.02;

                return (
                  <tr
                    key={row.proposal_id}
                    className={`hover:bg-slate-50 dark:hover:bg-slate-800/40 transition ${
                      validRank === 1
                        ? 'bg-emerald-50/40 dark:bg-emerald-500/5'
                        : ''
                    }`}
                  >
                    <td className="py-3 px-3 whitespace-nowrap">
                      {row.status === 'valid' ? (
                        validRank === 1 ? (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-extrabold font-mono bg-amber-100 text-amber-900 border border-amber-300 dark:bg-amber-500/20 dark:text-amber-200 dark:border-amber-500/40">
                            🏆 #1
                          </span>
                        ) : (
                          <span className="font-mono font-bold text-slate-700 dark:text-slate-300">
                            #{validRank}
                          </span>
                        )
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-bold bg-rose-50 text-rose-900 border border-rose-300 dark:bg-rose-950/60 dark:text-rose-200 dark:border-rose-800">
                          🚫 Descalificada
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-bold text-slate-900 dark:text-white">
                          {cleanText(row.provider_name, row.proposal_id)}
                        </span>
                        <span
                          className={`text-[10px] font-bold px-1.5 py-0.5 rounded border ${fmtBadge.cls}`}
                        >
                          {fmtBadge.label}
                        </span>
                        {row.provider_alerts?.length > 0 && (
                          <ShieldAlert
                            className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0"
                            title={row.provider_alerts.map((a) => a.message).join(' | ')}
                          />
                        )}
                      </div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400 font-mono truncate max-w-xs">
                        {cleanText(row.filename, row.proposal_id)}
                      </div>
                    </td>
                    <td className="py-3 px-3">
                      {row.status === 'valid' ? (
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30">
                          <CheckCircle2 className="w-3.5 h-3.5" /> Válida
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-900 border border-rose-300 dark:bg-rose-950/60 dark:text-rose-200 dark:border-rose-800">
                          <XCircle className="w-3.5 h-3.5" /> Descartada
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3 text-right font-mono text-slate-800 dark:text-slate-200 text-xs">
                      <div className="font-semibold">
                        {formatMoney(acct.declared, declaredVes, currencyMode)}
                      </div>
                      {hasArithDiff && (
                        <div className="text-[10px] font-semibold text-rose-700 dark:text-rose-300">
                          Suma ítems: {formatUsd(acct.declaredItemsSum)}
                        </div>
                      )}
                    </td>
                    <td className="py-3 px-3 text-right font-mono text-xs">
                      {acct.unincludedFreight > 0 ? (
                        <div>
                          <div className="font-bold text-amber-700 dark:text-amber-300">
                            +{formatMoney(acct.unincludedFreight, acct.unincludedFreight * bcvRate, currencyMode)}
                          </div>
                          <div className="text-[10px] text-amber-700/90 dark:text-amber-300/90">
                            No declarado
                          </div>
                          {acct.includedLogistics > 0 && (
                            <div className="text-[10px] text-slate-500 dark:text-slate-400">
                              Incluido ({formatUsd(acct.includedLogistics)})
                            </div>
                          )}
                        </div>
                      ) : acct.includedLogistics > 0 ? (
                        <div className="text-slate-500 dark:text-slate-400">
                          <div>Incluido ({formatMoney(acct.includedLogistics, acct.includedLogistics * bcvRate, currencyMode)})</div>
                          <div className="text-[10px] opacity-80">Ya en declarado</div>
                        </div>
                      ) : (
                        <span className="text-slate-400 dark:text-slate-500">
                          {formatMoney(0, 0, currencyMode)}
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3 text-right font-mono text-xs">
                      {acct.additionalRecTax > 0 || hasArithDiff ? (
                        <div className="space-y-0.5">
                          {acct.additionalRecTax > 0 && (
                            <div className="font-bold text-amber-700 dark:text-amber-300">
                              +{formatMoney(acct.additionalRecTax, acct.additionalRecTax * bcvRate, currencyMode)}
                              {acct.taxes > 0 && (
                                <span className="block text-[10px] font-normal">
                                  Incl. IVA {formatUsd(acct.taxes)}
                                </span>
                              )}
                            </div>
                          )}
                          {hasArithDiff && (
                            <div className="text-[10px] font-semibold text-rose-700 dark:text-rose-300">
                              {acct.arithmeticAdj > 0 ? `+${formatUsd(acct.arithmeticAdj)}` : formatUsd(acct.arithmeticAdj)} ajuste aritm.
                            </div>
                          )}
                        </div>
                      ) : (
                        <span className="text-slate-400 dark:text-slate-500">
                          {formatMoney(0, 0, currencyMode)}
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3 text-right font-mono font-extrabold text-slate-900 dark:text-white text-xs">
                      <div>{formatMoney(row.tco_usd, row.tco_ves, currencyMode)}</div>
                      {Math.abs(acct.netDelta) > 0.02 ? (
                        <div
                          className={`text-[10px] font-semibold ${
                            acct.netDelta > 0
                              ? 'text-amber-700 dark:text-amber-300'
                              : 'text-rose-700 dark:text-rose-300'
                          }`}
                        >
                          {acct.netDelta > 0
                            ? `+${formatUsd(acct.netDelta)} adicional`
                            : `${formatUsd(acct.netDelta)} ajuste`}
                        </div>
                      ) : (
                        <div className="text-[10px] font-medium text-emerald-700 dark:text-emerald-400">
                          Sin costos ocultos
                        </div>
                      )}
                    </td>
                    <td className="py-3 px-3 text-right font-mono font-semibold text-slate-700 dark:text-slate-300">
                      {row.status === 'valid'
                        ? `${Number(row.overall_score || 0).toFixed(1)}/100`
                        : '—'}
                    </td>
                    <td className="py-3 px-3 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedProposal(row)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 dark:bg-blue-600/20 dark:hover:bg-blue-600/30 dark:text-blue-300 dark:border-blue-500/30 text-xs font-semibold transition"
                      >
                        <Search className="w-3.5 h-3.5" />
                        Ver Detalle
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Sección Clara de Dictamen de Descarte */}
      <section className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 space-y-4 shadow-sm dark:shadow-xl">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-base font-bold text-slate-900 dark:text-white">
            Dictamen Oficial de Descarte ({discardVerdicts.length})
          </h3>
          <span className="text-xs text-slate-500 dark:text-slate-400">
            Fundamentación verificable para comité y contraloría
          </span>
        </div>

        {discardVerdicts.length === 0 ? (
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Todas las propuestas evaluadas cumplieron los 7 criterios técnicos, aritméticos y de ciberseguridad.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {discardVerdicts.map((v) => (
              <div
                key={v.proposal_id}
                className="rounded-2xl bg-rose-50/50 dark:bg-slate-950 border border-rose-200 dark:border-rose-500/30 p-4 space-y-3 flex flex-col justify-between"
              >
                <div className="space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h4 className="font-bold text-slate-900 dark:text-white">
                        {cleanText(v.provider_name, v.proposal_id)}
                      </h4>
                      <div className="text-[11px] font-mono text-slate-500 dark:text-slate-400">
                        {cleanText(v.filename, v.proposal_id)}
                      </div>
                    </div>
                    <span className="text-xs font-bold px-2.5 py-0.5 rounded-md bg-rose-100 text-rose-900 border border-rose-300 dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-200 shrink-0">
                      🚫 Descalificada
                    </span>
                  </div>

                  {/* Chips oficiales de causales */}
                  <div className="flex flex-wrap gap-1.5">
                    {v.reasons.map((r, idx) => {
                      const meta = DISCARD_CAUSE_META[r.code] || {
                        label: cleanText(r.title, 'Causal'),
                        icon: '⚠️',
                        cls: 'bg-rose-100 text-rose-800 border-rose-200 dark:bg-rose-500/20 dark:text-rose-200 dark:border-rose-500/40',
                      };
                      return (
                        <span
                          key={idx}
                          className={`inline-flex items-center gap-1 text-[11px] font-bold px-2 py-0.5 rounded-md border ${meta.cls}`}
                        >
                          <span>{meta.icon}</span>
                          <span>{meta.label}</span>
                        </span>
                      );
                    })}
                  </div>

                  <ul className="space-y-1.5 text-xs text-slate-700 dark:text-rose-100">
                    {v.reasons.map((r, idx) => (
                      <li key={idx} className="leading-relaxed">
                        • <strong className="text-rose-800 dark:text-rose-300">{cleanText(r.title)}:</strong>{' '}
                        {cleanText(r.detail)}
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="pt-2 border-t border-rose-200/70 dark:border-rose-500/20 flex justify-end">
                  <button
                    type="button"
                    onClick={() => openProposalById(v.proposal_id)}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-rose-700 hover:text-rose-900 dark:text-rose-300 dark:hover:text-white transition"
                  >
                    <Search className="w-3.5 h-3.5" />
                    Inspeccionar Evidencia Forense
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <RagAndReviewPanel
        evaluationId={evaluation_id}
        comparativeTable={comparativeTable}
        discardVerdicts={discardVerdicts}
        currentUser={currentUser}
        onOpenLogin={onOpenLogin}
        onInspectProposal={openProposalById}
        ragRef={ragRef}
        reviewRef={reviewRef}
      />

      <ProposalEvidenceDrawer
        proposal={selectedProposal}
        validRank={
          selectedProposal ? validRankById[selectedProposal.proposal_id] || null : null
        }
        bcvRate={bcvRate}
        currencyMode={currencyMode}
        onClose={() => setSelectedProposal(null)}
      />
    </div>
  );
}
