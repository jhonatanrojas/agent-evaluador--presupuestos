import React, { useEffect, useMemo, useRef, useState } from 'react';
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
  ShieldCheck,
  Zap,
  Check,
  ArrowRight,
  Lock,
  ChevronDown,
  BarChart3,
  Scale,
  RotateCcw,
  Loader2,
} from 'lucide-react';
import {
  downloadReportFile,
  getCsvDownloadUrl,
  getMarkdownDownloadUrl,
  getOficioPdfDownloadUrl,
  getPdfDownloadUrl,
  getSalidaJsonDownloadUrl,
  getXlsxDownloadUrl,
  updateProjectStatus,
} from '../api';
import {
  DISCARD_CAUSE_META,
  MULTIMODAL_BADGE,
  PROCESS_STAGES,
  PROCESS_STATUS_STYLE,
  PROTECTION_META,
  cleanText,
  computeAccountingBreakdown,
  formatMoney,
  formatUsd,
  formatVes,
  getExt,
  safeNumber,
} from '../utils/format';
import { ProposalEvidenceDrawer } from './ProposalEvidenceDrawer';
import { ProposalEvidenceContent } from './ProposalEvidenceContent';
import { RagChatView, HumanReviewView } from './RagAndReviewPanel';
import { AgentTracePanel } from './AgentTracePanel';
import { StatusConfirmationModal } from './StatusConfirmationModal';
import { FinancialStressSimulator } from './FinancialStressSimulator';
import { VerdictVoiceBar } from './VerdictVoiceBar';
import { CollusionGraphCard } from './CollusionGraphCard';

const REPORT_TABS = [
  { id: 'resumen', label: 'Resumen y Comparativa', icon: BarChart3 },
  { id: 'forense', label: 'Dictámenes y Evidencia Forense', icon: Search },
  { id: 'rag', label: 'Consultor Documental IA (RAG)', icon: MessageSquare },
  { id: 'comite', label: 'Comité y Trazabilidad Técnica', icon: Scale },
];

function ScoreBar({ label, value }) {
  const pct = Math.min(100, Math.max(0, safeNumber(value, 0)));
  return (
    <div className="space-y-1.5">
      <div className="flex justify-between text-xs">
        <span className="text-slate-600 dark:text-slate-400 font-medium">{label}</span>
        <span className="font-mono tabular-nums font-bold text-slate-900 dark:text-slate-100">
          {pct.toFixed(1)}
        </span>
      </div>
      <div className="h-2 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
        <div
          className="h-full bg-indigo-600 dark:bg-indigo-500 rounded-full"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

function MoneyStack({ usd, ves, mode = 'usd', sign = '', className = '' }) {
  if (mode === 'ves') {
    return (
      <span className={`font-mono tabular-nums whitespace-nowrap ${className}`}>
        {sign}{formatVes(ves)}
      </span>
    );
  }
  if (mode === 'dual') {
    return (
      <div className={`inline-flex flex-col items-end leading-tight font-mono tabular-nums ${className}`}>
        <span className="whitespace-nowrap">{sign}{formatUsd(usd)}</span>
        <span className="text-[11px] font-normal text-slate-500 dark:text-slate-400 whitespace-nowrap">
          {sign}{formatVes(ves)}
        </span>
      </div>
    );
  }
  return (
    <span className={`font-mono tabular-nums whitespace-nowrap ${className}`}>
      {sign}{formatUsd(usd)}
    </span>
  );
}

export function FeasibilityReport({
  report,
  currentUser,
  currencyMode = 'dual',
  activeSubTab = 'resumen',
  onChangeSubTab,
  onStatusUpdated,
  onToast,
}) {
  const [filter, setFilter] = useState('all');
  const [forensicFilter, setForensicFilter] = useState('all');
  const [compareCount, setCompareCount] = useState(3);
  const [exportOpen, setExportOpen] = useState(false);
  const [exportingId, setExportingId] = useState('');
  const [exportingLabel, setExportingLabel] = useState('');
  const [drawerProposal, setDrawerProposal] = useState(null);
  const [focusedForensicId, setFocusedForensicId] = useState('');

  const [localProjectStatus, setLocalProjectStatus] = useState(null);
  const [statusLoading, setStatusLoading] = useState(false);
  const [confirmModal, setConfirmModal] = useState({ open: false, targetStatus: '' });

  const exportMenuRef = useRef(null);

  useEffect(() => {
    setLocalProjectStatus(null);
    setDrawerProposal(null);
    setConfirmModal({ open: false, targetStatus: '' });
    setExportOpen(false);
    const first = report?.comparative_table?.[0]?.proposal_id || '';
    setFocusedForensicId(first);
  }, [report?.evaluation_id, currentUser?.role, currentUser?.username]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') setExportOpen(false);
    };
    const onOutside = (e) => {
      if (exportMenuRef.current && !exportMenuRef.current.contains(e.target)) {
        setExportOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onOutside);
    return () => {
      window.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onOutside);
    };
  }, []);

  const comparativeTable = report?.comparative_table || [];
  const discardVerdicts = report?.discard_verdicts || [];

  const validProposals = useMemo(
    () => comparativeTable.filter((r) => r.status === 'valid'),
    [comparativeTable]
  );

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
  const bcvRate = Math.max(0.01, safeNumber(report.bcv_rate_usd_ves, 50));
  const role = currentUser?.role;

  const filteredRows = comparativeTable.filter((row) => {
    if (filter === 'valid') return row.status === 'valid';
    if (filter === 'discarded') return row.status === 'discarded';
    return true;
  });

  const forensicRows = comparativeTable.filter((row) => {
    if (forensicFilter === 'valid') return row.status === 'valid';
    if (forensicFilter === 'discarded') return row.status === 'discarded';
    return true;
  });

  const activeForensicProposal =
    forensicRows.find((r) => r.proposal_id === focusedForensicId) ||
    forensicRows[0] ||
    comparativeTable[0] ||
    null;

  const recommendedRow = recommended
    ? comparativeTable.find((r) => r.proposal_id === recommended.proposal_id) || recommended
    : null;

  const topCompareRows = validProposals.slice(0, compareCount);
  const currentFlowIndex = Math.max(0, PROCESS_STAGES.indexOf(currentStatus));

  const executeStatusTransition = async (payload) => {
    setStatusLoading(true);
    try {
      const updated = await updateProjectStatus(project.project_id, payload);
      setLocalProjectStatus(updated.status);
      setConfirmModal({ open: false, targetStatus: '' });
      onToast?.(`Expediente actualizado a «${updated.status}» y sellado en SHA-256.`, 'success');
      onStatusUpdated?.(updated);
    } catch (err) {
      onToast?.(err.message || 'No se pudo actualizar el estado.', 'error');
    } finally {
      setStatusLoading(false);
    }
  };

  const handlePrimaryCtaClick = () => {
    if (currentStatus === 'En recepción' || currentStatus === 'En evaluación') {
      executeStatusTransition({
        status: 'En revisión del comité',
        reason: 'Enviado a revisión formal del comité.',
      });
    } else if (currentStatus === 'En revisión del comité') {
      setConfirmModal({ open: true, targetStatus: 'Adjudicado' });
    } else if (currentStatus === 'Adjudicado') {
      setConfirmModal({ open: true, targetStatus: 'Cerrado' });
    }
  };

  // Definición contextual del único CTA Primario de cabecera
  let primaryCta = {
    label: 'Expediente Cerrado',
    allowed: false,
    reason: 'Proceso finalizado y cerrado.',
    isLocked: true,
  };
  if (currentStatus === 'En recepción' || currentStatus === 'En evaluación') {
    const allowed = role === 'evaluador' || role === 'aprobador';
    primaryCta = {
      label: 'Enviar a Revisión de Comité',
      allowed,
      reason: allowed
        ? ''
        : role === 'auditor'
        ? 'Rol Auditor (solo lectura): requiere Evaluador o Comité.'
        : 'Permiso requerido: Evaluador Técnico-Financiero o Comité de Adjudicación.',
      isLocked: !allowed,
    };
  } else if (currentStatus === 'En revisión del comité') {
    const allowed = role === 'aprobador';
    primaryCta = {
      label: 'Aprobar y Adjudicar',
      allowed,
      reason: allowed
        ? ''
        : role === 'auditor'
        ? 'Rol Auditor (solo lectura): solo el Comité de Adjudicación puede aprobar.'
        : 'Permiso exclusivo del Comité de Adjudicación.',
      isLocked: !allowed,
    };
  } else if (currentStatus === 'Adjudicado') {
    const allowed = role === 'aprobador';
    primaryCta = {
      label: 'Cerrar Expediente',
      allowed,
      reason: allowed
        ? ''
        : role === 'auditor'
        ? 'Rol Auditor (solo lectura): solo el Comité de Adjudicación puede cerrar.'
        : 'Permiso exclusivo del Comité de Adjudicación.',
      isLocked: !allowed,
    };
  }

  const handleExport = async (item) => {
    setExportOpen(false);
    setExportingId(item.id);
    setExportingLabel(item.label);
    try {
      const fname = await downloadReportFile(item.url, item.fallback);
      onToast?.(`Archivo exportado: ${fname}`, 'success');
    } catch (err) {
      onToast?.(err.message || 'Error al exportar documento.', 'error');
    } finally {
      setExportingId('');
      setExportingLabel('');
    }
  };

  const exportItems = [
    {
      id: 'pdf',
      label: 'Informe Ejecutivo PDF (QR)',
      sub: 'Acta sellada SHA-256 + Ed25519',
      icon: FileText,
      url: getPdfDownloadUrl(evaluation_id),
      fallback: `informe_${evaluation_id}.pdf`,
    },
    {
      id: 'oficio',
      label: 'Oficio de Adjudicación PDF',
      sub: 'Resolución oficial lista para firmar',
      icon: Award,
      url: getOficioPdfDownloadUrl(evaluation_id),
      fallback: `oficio_adjudicacion_${evaluation_id}.pdf`,
    },
    {
      id: 'xlsx',
      label: 'Matriz Excel (.xlsx)',
      sub: '3 hojas contables TCO',
      icon: FileSpreadsheet,
      url: getXlsxDownloadUrl(evaluation_id),
      fallback: `comparativa_${evaluation_id}.xlsx`,
    },
    {
      id: 'csv',
      label: 'Tabla CSV (.csv)',
      sub: 'Datos tabulares limpios',
      icon: FileSpreadsheet,
      url: getCsvDownloadUrl(evaluation_id),
      fallback: `comparativa_${evaluation_id}.csv`,
    },
    {
      id: 'salida',
      label: 'salida.json oficial',
      sub: 'Formato evaluador del reto',
      icon: FileJson,
      url: getSalidaJsonDownloadUrl(evaluation_id),
      fallback: 'salida.json',
    },
    {
      id: 'md',
      label: 'Acta Markdown (.md)',
      sub: 'Resumen técnico legible',
      icon: FileText,
      url: getMarkdownDownloadUrl(evaluation_id),
      fallback: `informe_${evaluation_id}.md`,
    },
  ];

  const openProposalById = (proposalId) => {
    const found = comparativeTable.find((r) => r.proposal_id === proposalId);
    if (found) setDrawerProposal(found);
  };

  return (
    <div className="space-y-6">
      {/* Cabecera Ejecutiva Limpia (Solo 2 acciones arriba a la derecha) */}
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs uppercase tracking-wider text-indigo-700 dark:text-indigo-300 font-bold">
                Expediente Auditado
              </span>
              <span
                className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                  PROCESS_STATUS_STYLE[currentStatus] || PROCESS_STATUS_STYLE['En evaluación']
                }`}
              >
                {currentStatus}
              </span>
            </div>
            <h1 className="text-xl sm:text-2xl font-extrabold text-slate-900 dark:text-white tracking-tight">
              {cleanText(project.name, 'Evaluación de Propuestas')}
            </h1>
            <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-400">
              {cleanText(project.location, 'Ubicación institucional')} · Tasa oficial BCV:{' '}
              <strong className="font-mono tabular-nums text-slate-900 dark:text-slate-100">
                Bs. {bcvRate.toFixed(2)}/USD
              </strong>{' '}
              · ID: <span className="font-mono">{evaluation_id}</span>
            </p>
          </div>

          {/* Botones de acción arriba a la derecha */}
          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            {/* Botón directo salida.json oficial */}
            <button
              type="button"
              onClick={() => handleExport(exportItems.find((i) => i.id === 'salida'))}
              disabled={Boolean(exportingLabel)}
              title="Descargar salida.json oficial"
              className="inline-flex items-center gap-2 h-10 px-4 rounded-lg border border-emerald-500/40 bg-emerald-50 hover:bg-emerald-100 dark:bg-emerald-950/50 dark:hover:bg-emerald-900/60 text-emerald-800 dark:text-emerald-200 text-sm font-semibold shadow-sm transition disabled:opacity-60"
            >
              {exportingId === 'salida' ? (
                <Loader2 className="w-4 h-4 animate-spin text-emerald-700 dark:text-emerald-300" />
              ) : (
                <FileJson className="w-4 h-4 text-emerald-600 dark:text-emerald-400" strokeWidth={1.75} />
              )}
              <span>{exportingId === 'salida' ? 'Descargando...' : 'salida.json'}</span>
            </button>

            {/* 1. Menú Desplegable Unificado Exportar */}
            <div className="relative" ref={exportMenuRef}>
              <button
                type="button"
                onClick={() => setExportOpen((v) => !v)}
                aria-expanded={exportOpen}
                aria-haspopup="menu"
                disabled={Boolean(exportingLabel)}
                className="inline-flex items-center gap-2 h-10 px-4 rounded-lg border border-slate-300 dark:border-slate-700 bg-white hover:bg-slate-50 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-100 text-sm font-semibold shadow-sm transition disabled:opacity-60"
              >
                {exportingId && exportingId !== 'salida' ? (
                  <Loader2 className="w-4 h-4 animate-spin text-indigo-600 dark:text-indigo-400" />
                ) : (
                  <Download className="w-4 h-4 text-slate-600 dark:text-slate-300" strokeWidth={1.75} />
                )}
                <span>{exportingId && exportingId !== 'salida' ? 'Exportando...' : 'Exportar'}</span>
                <ChevronDown className="w-4 h-4 text-slate-500" />
              </button>

              {exportOpen && (
                <div
                  role="menu"
                  aria-label="Opciones de exportación"
                  className="absolute right-0 mt-2 w-64 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-xl p-1.5 z-40"
                >
                  {exportItems.map((item) => {
                    const Icon = item.icon;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        role="menuitem"
                        onClick={() => handleExport(item)}
                        className="w-full flex items-start gap-2.5 px-3 py-2 rounded-lg text-left hover:bg-slate-100 dark:hover:bg-slate-800 transition"
                      >
                        <Icon className="w-4 h-4 text-indigo-600 dark:text-indigo-400 shrink-0 mt-0.5" strokeWidth={1.75} />
                        <div className="min-w-0">
                          <div className="text-xs font-semibold text-slate-900 dark:text-white">
                            {item.label}
                          </div>
                          <div className="text-xs text-slate-500 dark:text-slate-400">
                            {item.sub}
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            {/* 2. Único CTA Primario contextual */}
            <button
              type="button"
              disabled={!primaryCta.allowed || statusLoading}
              title={primaryCta.reason || undefined}
              onClick={handlePrimaryCtaClick}
              className="inline-flex items-center gap-2 h-10 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-200 disabled:text-slate-500 dark:disabled:bg-slate-800 dark:disabled:text-slate-400 text-white text-sm font-semibold shadow-sm transition"
            >
              {primaryCta.isLocked && <Lock className="w-4 h-4" strokeWidth={1.75} />}
              <span>{statusLoading ? 'Procesando...' : primaryCta.label}</span>
              {primaryCta.allowed && <ArrowRight className="w-4 h-4" strokeWidth={1.75} />}
            </button>
            {role === 'auditor' && primaryCta.isLocked && (
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 px-2.5 py-1 text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                Solo lectura · Comité
              </span>
            )}
          </div>
        </div>

        {/* 4 Sub-Pestañas Limpias (1 sola fila a 1366px) */}
        <div
          role="tablist"
          aria-label="Secciones del expediente evaluado"
          className="flex flex-wrap gap-1.5 pt-4 border-t border-slate-200 dark:border-slate-800"
        >
          {REPORT_TABS.map((t) => {
            const Icon = t.icon;
            const active = activeSubTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => onChangeSubTab?.(t.id)}
                className={`inline-flex items-center gap-1.5 h-8 px-3 rounded-lg text-xs font-semibold whitespace-nowrap transition ${
                  active
                    ? 'bg-indigo-600 text-white shadow-sm'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700'
                }`}
              >
                <Icon className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
                <span>{t.label}</span>
              </button>
            );
          })}
        </div>
      </section>

      {/* PESTAÑA 1: Resumen y Comparativa */}
      {activeSubTab === 'resumen' && (
        <div className="space-y-6">
          {/* 4 KPIs Ejecutivos */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
                <span>Total Evaluadas</span>
                <Layers className="w-4 h-4 text-indigo-600 dark:text-indigo-400" strokeWidth={1.75} />
              </div>
              <div className="text-2xl font-extrabold text-slate-900 dark:text-white mt-2 font-mono tabular-nums">
                {summary.total} ofertas
              </div>
              <div className="flex items-center gap-2 mt-2.5 text-xs font-semibold">
                <span className="px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-900 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30">
                  {summary.valid_count} válidas
                </span>
                <span className="px-2 py-0.5 rounded-md bg-rose-50 text-rose-900 border border-rose-200 dark:bg-rose-950/60 dark:text-rose-200 dark:border-rose-800">
                  {summary.discarded_count} descartadas
                </span>
              </div>
            </div>

            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
                <span>Mejor TCO Validado</span>
                <TrendingDown className="w-4 h-4 text-emerald-600 dark:text-emerald-400" strokeWidth={1.75} />
              </div>
              {recommended ? (
                <>
                  <div className="text-lg xl:text-xl font-extrabold text-emerald-800 dark:text-emerald-300 mt-2 font-mono tabular-nums whitespace-nowrap">
                    {currencyMode === 'ves'
                      ? formatVes(recommended.tco_ves)
                      : formatUsd(recommended.tco_usd)}
                  </div>
                  <div className="text-xs text-slate-600 dark:text-slate-400 font-mono tabular-nums mt-1.5 whitespace-nowrap">
                    {currencyMode === 'ves'
                      ? formatUsd(recommended.tco_usd)
                      : formatVes(recommended.tco_ves)}
                  </div>
                </>
              ) : (
                <div className="text-sm font-semibold text-rose-800 dark:text-rose-300 mt-2">
                  Sin oferta válida
                </div>
              )}
            </div>

            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
                <span>Amenazas / Hallazgos</span>
                <AlertOctagon className="w-4 h-4 text-rose-600 dark:text-rose-400" strokeWidth={1.75} />
              </div>
              <div className="text-2xl font-extrabold text-slate-900 dark:text-white mt-2 font-mono tabular-nums">
                {threatsCount} hallazgo(s)
              </div>
              <div className="flex flex-wrap gap-1.5 mt-2.5 text-xs font-semibold">
                <span className="px-2 py-0.5 rounded bg-rose-50 text-rose-900 border border-rose-200 dark:bg-rose-950/60 dark:text-rose-200 dark:border-rose-800">
                  {injectionCount} inyección
                </span>
                <span className="px-2 py-0.5 rounded bg-amber-50 text-amber-900 border border-amber-200 dark:bg-amber-950/50 dark:text-amber-200 dark:border-amber-800">
                  {arithCount} aritmética
                </span>
                <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-800 border border-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700">
                  {hwPowerCount} técnica/capacidad
                </span>
              </div>
            </div>

            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
                <span>Tiempo de Auditoría</span>
                <Clock className="w-4 h-4 text-indigo-600 dark:text-indigo-400" strokeWidth={1.75} />
              </div>
              <div className="text-2xl font-extrabold text-slate-900 dark:text-white mt-2 font-mono tabular-nums">
                {auditDuration != null ? `${auditDuration.toFixed(2)}s` : 'Completado'}
              </div>
              <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-800 dark:text-emerald-300 mt-2.5">
                <ShieldCheck className="w-4 h-4" strokeWidth={1.75} />
                Bóveda AES-256-GCM Sellada
              </div>
            </div>
          </div>

          {/* Podio del Ganador (#1) */}
          {recommended ? (
            <section className="bg-white dark:bg-slate-900 border-2 border-emerald-400 dark:border-emerald-600 rounded-xl p-6 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-6">
                <div className="space-y-3 max-w-2xl">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-900 bg-emerald-50 border border-emerald-300 dark:text-emerald-100 dark:bg-emerald-950/60 dark:border-emerald-700 px-3 py-1 rounded-full">
                      <Award className="w-4 h-4 text-emerald-700 dark:text-emerald-300" />
                      Recomendada #1
                    </span>
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full bg-amber-50 text-amber-900 border border-amber-200 dark:bg-amber-950/50 dark:text-amber-200 dark:border-amber-800">
                      <Zap className="w-3.5 h-3.5" />
                      {PROTECTION_META[recommendedRow?.protection_type] || 'Protección validada'}
                    </span>
                    {cleanText(recommendedRow?.warranty) && (
                      <span className="text-xs font-semibold px-3 py-1 rounded-full bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200">
                        Garantía: {cleanText(recommendedRow.warranty)}
                      </span>
                    )}
                  </div>

                  <h2 className="text-2xl font-extrabold text-slate-900 dark:text-white">
                    {cleanText(recommended.provider_name, recommended.proposal_id)}
                  </h2>
                  <p className="text-xs font-mono text-slate-600 dark:text-slate-400">
                    ID: {recommended.proposal_id} · RIF:{' '}
                    {cleanText(recommended.provider_rif, 'Sin RIF registrado')} ·{' '}
                    {cleanText(recommended.provider_city, 'Sin ubicación registrada')}
                  </p>
                  <p className="text-sm text-slate-700 dark:text-slate-200 leading-relaxed">
                    {cleanText(recommended.dictamen_summary)}
                  </p>

                  {recommendedRow && (
                    <button
                      type="button"
                      onClick={() => setDrawerProposal(recommendedRow)}
                      className="inline-flex items-center gap-2 h-9 px-3.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-sm transition"
                    >
                      <Search className="w-3.5 h-3.5" />
                      Inspeccionar Evidencia (#1)
                    </button>
                  )}

                  <VerdictVoiceBar
                    report={report}
                    onToast={onToast}
                    userKey={currentUser?.username}
                  />
                </div>

                {(() => {
                  const recAcct = computeAccountingBreakdown(recommendedRow || recommended);
                  return (
                    <div className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-xl p-4 min-w-[270px] text-right space-y-2.5">
                      <div className="flex justify-between items-center gap-3 text-xs text-slate-600 dark:text-slate-400">
                        <span>Monto Declarado</span>
                        <span className="font-mono tabular-nums font-semibold text-slate-900 dark:text-slate-100 whitespace-nowrap">
                          {currencyMode === 'ves'
                            ? formatVes(recAcct.declared * bcvRate)
                            : formatUsd(recAcct.declared)}
                        </span>
                      </div>
                      <div className="flex justify-between items-center gap-3 text-xs text-slate-600 dark:text-slate-400">
                        <span>+ Ajustes Ocultos</span>
                        <span
                          className={`font-mono tabular-nums font-semibold whitespace-nowrap ${
                            recAcct.netDelta > 0
                              ? 'text-amber-800 dark:text-amber-300'
                              : recAcct.netDelta < 0
                              ? 'text-rose-700 dark:text-rose-300'
                              : 'text-slate-700 dark:text-slate-300'
                          }`}
                        >
                          {recAcct.netDelta > 0 ? '+' : ''}
                          {currencyMode === 'ves'
                            ? formatVes(recAcct.netDelta * bcvRate)
                            : formatUsd(recAcct.netDelta)}
                        </span>
                      </div>
                      <div className="pt-2.5 border-t border-slate-200 dark:border-slate-800">
                        <div className="text-xs font-semibold text-slate-600 dark:text-slate-400">
                          Costo Total Real Ajustado (TCO)
                        </div>
                        <div className="text-2xl font-extrabold text-emerald-800 dark:text-emerald-300 font-mono tabular-nums mt-0.5 whitespace-nowrap">
                          {currencyMode === 'ves'
                            ? formatVes(recommended.tco_ves)
                            : formatUsd(recommended.tco_usd)}
                        </div>
                        <div className="text-xs font-mono tabular-nums text-slate-600 dark:text-slate-400 mt-0.5 whitespace-nowrap">
                          {currencyMode === 'ves'
                            ? formatUsd(recommended.tco_usd)
                            : formatVes(recommended.tco_ves)}
                        </div>
                      </div>
                      <div className="pt-2.5 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between text-xs">
                        <span className="text-slate-600 dark:text-slate-400 font-medium">
                          Puntaje Técnico Global
                        </span>
                        <span className="font-extrabold text-slate-900 dark:text-white font-mono tabular-nums whitespace-nowrap">
                          {safeNumber(recommended.overall_score, 0).toFixed(1)} / 100
                        </span>
                      </div>
                    </div>
                  );
                })()}
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mt-6 pt-5 border-t border-slate-200 dark:border-slate-800">
                <ScoreBar
                  label="Rendimiento Técnico"
                  value={recommended.technical_score?.performance_score}
                />
                <ScoreBar
                  label={
                    recommendedRow?.hardware?.detected_cpu || recommendedRow?.hardware?.detected_gpu
                      ? 'Protección y Periféricos'
                      : 'Respaldo y Cumplimiento'
                  }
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
            <section className="flex items-center gap-3 bg-rose-50 border border-rose-200 text-rose-900 font-semibold dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-100 rounded-xl p-6 shadow-sm">
              <AlertOctagon className="w-6 h-6 text-rose-700 dark:text-rose-300 shrink-0" />
              <span>
                Ninguna propuesta superó las 7 validaciones técnicas, aritméticas y de seguridad.
              </span>
            </section>
          )}

          {/* Comparador Lado a Lado (Top 2 / Top 3) */}
          {validProposals.length >= 2 && (
            <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-base font-bold text-slate-900 dark:text-white">
                    Comparador Lado a Lado (Propuestas Válidas)
                  </h3>
                  <p className="text-xs text-slate-600 dark:text-slate-400">
                    Contraste técnico y financiero fila por fila entre las mejores ofertas habilitadas
                  </p>
                </div>

                <div className="inline-flex rounded-lg bg-slate-100 dark:bg-slate-950 p-1 border border-slate-200 dark:border-slate-800 text-xs">
                  {[2, 3].map((n) => (
                    <button
                      key={n}
                      type="button"
                      disabled={n === 3 && validProposals.length < 3}
                      onClick={() => setCompareCount(n)}
                      className={`h-7 px-3 rounded-md font-semibold transition disabled:opacity-40 ${
                        compareCount === n
                          ? 'bg-indigo-600 text-white shadow-sm'
                          : 'text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
                      }`}
                    >
                      Comparar Top {n}
                    </button>
                  ))}
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left border-collapse">
                  <thead>
                    <tr className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950">
                      <th className="py-3 px-4 text-xs font-bold uppercase text-slate-600 dark:text-slate-400 w-48">
                        Criterio
                      </th>
                      {topCompareRows.map((row, idx) => (
                        <th key={row.proposal_id} className="py-3 px-4 min-w-[200px]">
                          <div className="flex items-center gap-2">
                            <span
                              className={`px-2 py-0.5 rounded-md text-xs font-bold font-mono ${
                                idx === 0
                                  ? 'bg-emerald-100 text-emerald-900 dark:bg-emerald-500/20 dark:text-emerald-200'
                                  : 'bg-slate-200 text-slate-800 dark:bg-slate-800 dark:text-slate-200'
                              }`}
                            >
                              #{idx + 1}
                            </span>
                            <span className="font-bold text-slate-900 dark:text-white truncate">
                              {cleanText(row.provider_name, row.proposal_id)}
                            </span>
                          </div>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 dark:divide-slate-800 text-xs sm:text-sm">
                    <tr>
                      <td className="py-3 px-4 font-semibold text-slate-700 dark:text-slate-300">
                        {topCompareRows.some((r) => r.hardware?.detected_cpu)
                          ? 'CPU / RAM'
                          : 'Especificación Principal'}
                      </td>
                      {topCompareRows.map((row) => (
                        <td key={row.proposal_id} className="py-3 px-4 text-slate-800 dark:text-slate-200">
                          <div className="font-medium">
                            {row.hardware?.detected_cpu
                              ? cleanText(row.hardware.detected_cpu, 'No detallado')
                              : cleanText(
                                  row.line_items?.[0]?.specification || row.line_items?.[0]?.item_name,
                                  'Especificación técnica validada'
                                )}
                          </div>
                          {row.hardware?.detected_ram && (
                            <div className="text-xs text-slate-600 dark:text-slate-400">
                              {cleanText(row.hardware.detected_ram)}
                            </div>
                          )}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 px-4 font-semibold text-slate-700 dark:text-slate-300">
                        Compatibilidad Técnica
                      </td>
                      {topCompareRows.map((row) => (
                        <td key={row.proposal_id} className="py-3 px-4">
                          <span
                            className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                              row.hardware?.passed
                                ? 'bg-emerald-50 text-emerald-900 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30'
                                : 'bg-rose-50 text-rose-900 border-rose-200 dark:bg-rose-950/60 dark:text-rose-200 dark:border-rose-800'
                            }`}
                          >
                            {row.hardware?.passed ? 'Verificada' : 'Incompatible'}
                          </span>
                          <div className="text-xs text-slate-600 dark:text-slate-400 mt-1">
                            {row.hardware?.detected_motherboard
                              ? cleanText(row.hardware.detected_motherboard)
                              : row.hardware?.passed
                              ? 'Normativa y acoples conformes'
                              : 'Observación técnica'}
                          </div>
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 px-4 font-semibold text-slate-700 dark:text-slate-300">
                        Capacidad / Protección
                      </td>
                      {topCompareRows.map((row) => (
                        <td key={row.proposal_id} className="py-3 px-4 text-slate-800 dark:text-slate-200">
                          <div className="font-medium">
                            {row.protection_type && row.protection_type !== 'unknown'
                              ? PROTECTION_META[row.protection_type]
                              : row.power?.passed
                              ? 'Capacidad operativa verificada'
                              : 'Capacidad insuficiente'}
                          </div>
                          {(safeNumber(row.power?.detected_psu_watts, 0) > 0 || safeNumber(row.power?.detected_ups_va, 0) > 0) && (
                            <div className="text-xs font-mono tabular-nums text-slate-600 dark:text-slate-400">
                              {safeNumber(row.power?.detected_psu_watts, 0) > 0
                                ? `${safeNumber(row.power.detected_psu_watts, 0)}W Fuente`
                                : ''}
                              {safeNumber(row.power?.detected_ups_va, 0) > 0
                                ? `${safeNumber(row.power?.detected_psu_watts, 0) > 0 ? ' · ' : ''}${safeNumber(row.power.detected_ups_va, 0)} VA`
                                : ''}
                            </div>
                          )}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 px-4 font-semibold text-slate-700 dark:text-slate-300">
                        Garantía
                      </td>
                      {topCompareRows.map((row) => (
                        <td key={row.proposal_id} className="py-3 px-4 text-slate-800 dark:text-slate-200">
                          {cleanText(row.warranty, 'No especificada')}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 px-4 font-semibold text-slate-700 dark:text-slate-300">
                        Costo Declarado
                      </td>
                      {topCompareRows.map((row) => {
                        const acct = computeAccountingBreakdown(row);
                        return (
                          <td
                            key={row.proposal_id}
                            className="py-3 px-4 text-right font-mono tabular-nums text-slate-900 dark:text-slate-100"
                          >
                            <MoneyStack usd={acct.declared} ves={acct.declared * bcvRate} mode={currencyMode} />
                          </td>
                        );
                      })}
                    </tr>
                    <tr>
                      <td className="py-3 px-4 font-semibold text-slate-700 dark:text-slate-300">
                        Ajustes Letra Pequeña
                      </td>
                      {topCompareRows.map((row) => {
                        const acct = computeAccountingBreakdown(row);
                        return (
                          <td
                            key={row.proposal_id}
                            className={`py-3 px-4 text-right font-mono tabular-nums font-semibold ${
                              acct.netDelta > 0
                                ? 'text-amber-800 dark:text-amber-300'
                                : acct.netDelta < 0
                                ? 'text-rose-700 dark:text-rose-300'
                                : 'text-emerald-800 dark:text-emerald-300'
                            }`}
                          >
                            {Math.abs(acct.netDelta) > 0.01 ? (
                              <MoneyStack
                                usd={acct.netDelta}
                                ves={acct.netDelta * bcvRate}
                                mode={currencyMode}
                                sign={acct.netDelta > 0 ? '+' : ''}
                              />
                            ) : (
                              <MoneyStack usd={0} ves={0} mode={currencyMode} />
                            )}
                          </td>
                        );
                      })}
                    </tr>
                    <tr className="bg-slate-50 dark:bg-slate-950 font-bold">
                      <td className="py-3 px-4 text-slate-900 dark:text-white">
                        Costo Total Real (TCO)
                      </td>
                      {topCompareRows.map((row, idx) => (
                        <td
                          key={row.proposal_id}
                          className={`py-3 px-4 text-right font-mono tabular-nums ${
                            idx === 0
                              ? 'text-emerald-800 dark:text-emerald-300'
                              : 'text-slate-900 dark:text-white'
                          }`}
                        >
                          <MoneyStack usd={row.tco_usd} ves={row.tco_ves} mode={currencyMode} />
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {/* Simulador de Estrés Cambiario y Logístico 60 FPS */}
          <FinancialStressSimulator
            validProposals={validProposals}
            baseBcvRate={bcvRate}
          />

          {/* Tabla Comparativa Contable */}
          <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-white">
                  Tabla Comparativa Contable (Declarado vs Costo Total Real)
                </h3>
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  Monto Base Declarado + Cargos Ocultos No Incluidos = Costo Total Real (TCO) exacto
                </p>
              </div>
              <div className="inline-flex rounded-lg bg-slate-100 dark:bg-slate-950 p-1 border border-slate-200 dark:border-slate-800 text-xs">
                {[
                  { id: 'all', label: `Todas (${summary.total})` },
                  { id: 'valid', label: `Válidas (${summary.valid_count})` },
                  { id: 'discarded', label: `Descartadas (${summary.discarded_count})` },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setFilter(tab.id)}
                    className={`h-7 px-3 rounded-md font-semibold transition ${
                      filter === tab.id
                        ? 'bg-indigo-600 text-white shadow-sm'
                        : 'text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="text-xs uppercase text-slate-600 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950">
                  <tr>
                    <th className="py-3 px-3">Posición</th>
                    <th className="py-3 px-3">Proveedor / Archivo</th>
                    <th className="py-3 px-3 text-center">Estado</th>
                    <th className="py-3 px-3 text-right">Monto Base Declarado</th>
                    <th className="py-3 px-3 text-right">+ Fletes Ocultos</th>
                    <th className="py-3 px-3 text-right">+ Recargos / IVA / Ajuste</th>
                    <th className="py-3 px-3 text-right">= Costo Total Real (TCO)</th>
                    <th className="py-3 px-3 text-right">Puntaje</th>
                    <th className="py-3 px-3 text-right">Evidencia</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                  {filteredRows.map((row) => {
                    const validRank = validRankById[row.proposal_id] || null;
                    const acct = computeAccountingBreakdown(row);
                    const ext = (cleanText(row.source_format) || getExt(row.filename || ''))
                      .toLowerCase()
                      .replace(/^\./, '');
                    const fmtBadge = MULTIMODAL_BADGE[ext] || {
                      label: ext.toUpperCase() || 'DOC',
                      cls: 'bg-slate-100 text-slate-800 border-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700',
                    };
                    const declaredVes = acct.declared * bcvRate;
                    // Garantizar cuadre exacto: recargos + ajuste aritmético = netDelta - unincludedFreight
                    const otherAdditions =
                      Math.round((acct.netDelta - acct.unincludedFreight) * 100) / 100;

                    return (
                      <tr
                        key={row.proposal_id}
                        className={`hover:bg-slate-50 dark:hover:bg-slate-800/40 transition ${
                          validRank === 1 ? 'bg-emerald-50/40 dark:bg-emerald-950/20' : ''
                        }`}
                      >
                        <td className="py-3 px-3 whitespace-nowrap">
                          {row.status === 'valid' ? (
                            validRank === 1 ? (
                              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold font-mono bg-emerald-100 text-emerald-900 border border-emerald-300 dark:bg-emerald-500/20 dark:text-emerald-200 dark:border-emerald-500/40">
                                #1
                              </span>
                            ) : (
                              <span className="font-mono tabular-nums font-bold text-slate-800 dark:text-slate-200">
                                #{validRank}
                              </span>
                            )
                          ) : (
                            <span className="font-mono text-xs font-semibold text-slate-500 dark:text-slate-400">
                              — / Descalificada
                            </span>
                          )}
                        </td>

                        <td className="py-3 px-3">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-bold text-slate-900 dark:text-white">
                              {cleanText(row.provider_name, row.proposal_id)}
                            </span>
                            <span
                              className={`text-xs font-bold px-1.5 py-0.5 rounded border ${fmtBadge.cls}`}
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
                          <div className="text-xs text-slate-500 dark:text-slate-400 font-mono truncate max-w-xs">
                            {cleanText(row.filename, row.proposal_id)}
                          </div>
                        </td>

                        <td className="py-3 px-3 text-center whitespace-nowrap">
                          {row.status === 'valid' ? (
                            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-900 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30">
                              <CheckCircle2 className="w-3.5 h-3.5" /> Válida
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-900 border border-rose-200 dark:bg-rose-950/60 dark:text-rose-100 dark:border-rose-800">
                              <XCircle className="w-3.5 h-3.5" /> Descartada
                            </span>
                          )}
                        </td>

                        <td className="py-3 px-3 text-right font-mono tabular-nums text-slate-900 dark:text-slate-100 text-xs font-semibold">
                          <MoneyStack usd={acct.declared} ves={declaredVes} mode={currencyMode} />
                        </td>

                        <td className="py-3 px-3 text-right font-mono tabular-nums text-xs">
                          {acct.unincludedFreight > 0 ? (
                            <span className="font-bold text-amber-800 dark:text-amber-300">
                              <MoneyStack
                                usd={acct.unincludedFreight}
                                ves={acct.unincludedFreight * bcvRate}
                                mode={currencyMode}
                                sign="+"
                              />
                            </span>
                          ) : (
                            <span className="text-slate-500 dark:text-slate-400">
                              <MoneyStack usd={0} ves={0} mode={currencyMode} />
                            </span>
                          )}
                        </td>

                        <td className="py-3 px-3 text-right font-mono tabular-nums text-xs">
                          {Math.abs(otherAdditions) > 0.01 ? (
                            <span
                              className={`font-bold ${
                                otherAdditions > 0
                                  ? 'text-amber-800 dark:text-amber-300'
                                  : 'text-rose-700 dark:text-rose-300'
                              }`}
                            >
                              <MoneyStack
                                usd={otherAdditions}
                                ves={otherAdditions * bcvRate}
                                mode={currencyMode}
                                sign={otherAdditions > 0 ? '+' : ''}
                              />
                            </span>
                          ) : (
                            <span className="text-slate-500 dark:text-slate-400">
                              <MoneyStack usd={0} ves={0} mode={currencyMode} />
                            </span>
                          )}
                        </td>

                        <td className="py-3 px-3 text-right font-mono tabular-nums font-extrabold text-slate-900 dark:text-white text-xs">
                          <MoneyStack usd={row.tco_usd} ves={row.tco_ves} mode={currencyMode} />
                        </td>

                        <td className="py-3 px-3 text-right font-mono tabular-nums font-semibold text-slate-800 dark:text-slate-200 text-xs whitespace-nowrap">
                          {row.status === 'valid'
                            ? `${safeNumber(row.overall_score, 0).toFixed(1)}/100`
                            : '—'}
                        </td>

                        <td className="py-3 px-3 text-right whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => setDrawerProposal(row)}
                            className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-800 border border-indigo-200 dark:bg-indigo-500/15 dark:hover:bg-indigo-500/25 dark:text-indigo-200 dark:border-indigo-500/30 text-xs font-semibold transition"
                          >
                            <Search className="w-3.5 h-3.5" />
                            Detalle
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {/* PESTAÑA 2: Dictámenes y Evidencia Forense (Panel Dividido) */}
      {activeSubTab === 'forense' && (
        <div className="space-y-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex flex-wrap items-center justify-between gap-3 shadow-sm">
            <div>
              <h2 className="text-base font-bold text-slate-900 dark:text-white">
                Dictámenes y Evidencia Forense ({forensicRows.length})
              </h2>
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Selecciona una propuesta a la izquierda para inspeccionar prueba matemática, mercado web y caja anti-injection a la derecha
              </p>
            </div>
            <div className="inline-flex rounded-lg bg-slate-100 dark:bg-slate-950 p-1 border border-slate-200 dark:border-slate-800 text-xs">
              {[
                { id: 'all', label: `Todas (${comparativeTable.length})` },
                { id: 'valid', label: `Válidas (${summary.valid_count})` },
                { id: 'discarded', label: `Descartadas (${summary.discarded_count})` },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setForensicFilter(t.id)}
                  className={`h-7 px-3 rounded-md font-semibold transition ${
                    forensicFilter === t.id
                      ? 'bg-indigo-600 text-white shadow-sm'
                      : 'text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Izquierda: Tarjetas de propuestas */}
            <div className="lg:col-span-5 space-y-3 max-h-[75vh] overflow-y-auto pr-1">
              {forensicRows.map((row) => {
                const isSelected = activeForensicProposal?.proposal_id === row.proposal_id;
                const validRank = validRankById[row.proposal_id] || null;
                const ext = (cleanText(row.source_format) || getExt(row.filename || ''))
                  .toLowerCase()
                  .replace(/^\./, '');
                const fmtBadge = MULTIMODAL_BADGE[ext] || {
                  label: ext.toUpperCase() || 'DOC',
                  cls: 'bg-slate-100 text-slate-800 border-slate-200 dark:bg-slate-800 dark:text-slate-200',
                };
                return (
                  <button
                    key={row.proposal_id}
                    type="button"
                    onClick={() => setFocusedForensicId(row.proposal_id)}
                    className={`w-full text-left rounded-xl p-4 border transition space-y-2.5 ${
                      isSelected
                        ? 'bg-indigo-50/70 border-indigo-400 ring-2 ring-indigo-500/20 dark:bg-indigo-950/30 dark:border-indigo-500'
                        : 'bg-white hover:bg-slate-50 border-slate-200 dark:bg-slate-900 dark:hover:bg-slate-800/70 dark:border-slate-800'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5 flex-wrap mb-1">
                          <span className={`text-xs font-bold px-1.5 py-0.5 rounded border ${fmtBadge.cls}`}>
                            {fmtBadge.label}
                          </span>
                          {row.status === 'valid' ? (
                            <span className="text-xs font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-900 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30">
                              Válida #{validRank}
                            </span>
                          ) : (
                            <span className="text-xs font-bold px-2 py-0.5 rounded-full bg-rose-50 text-rose-900 border border-rose-200 dark:bg-rose-950/60 dark:text-rose-100 dark:border-rose-800">
                              Descartada
                            </span>
                          )}
                        </div>
                        <div className="font-bold text-sm text-slate-900 dark:text-white truncate">
                          {cleanText(row.provider_name, row.proposal_id)}
                        </div>
                        <div className="text-xs font-mono text-slate-500 dark:text-slate-400 truncate">
                          {cleanText(row.filename, row.proposal_id)}
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="text-xs text-slate-500 dark:text-slate-400">TCO</div>
                        <div className="text-sm font-mono tabular-nums font-bold text-slate-900 dark:text-white">
                          {formatUsd(row.tco_usd)}
                        </div>
                      </div>
                    </div>

                    {row.discard_reasons?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {row.discard_reasons.map((r, idx) => {
                          const meta = DISCARD_CAUSE_META[r.code] || {
                            label: cleanText(r.title, 'Causal'),
                            icon: '⚠️',
                            cls: 'bg-rose-50 text-rose-900 border-rose-200 dark:bg-rose-950/50 dark:text-rose-200 dark:border-rose-800',
                          };
                          return (
                            <span
                              key={idx}
                              className={`inline-flex items-center gap-1 text-xs font-semibold px-2 py-0.5 rounded border ${meta.cls}`}
                            >
                              <span>{meta.icon}</span>
                              <span>{meta.label}</span>
                            </span>
                          );
                        })}
                      </div>
                    )}
                  </button>
                );
              })}
            </div>

            {/* Derecha: Panel de Prueba Matemática + Mercado + Caja Forense */}
            <div className="lg:col-span-7 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm">
              {activeForensicProposal ? (
                <ProposalEvidenceContent
                  proposal={activeForensicProposal}
                  evaluationId={evaluation_id}
                  validRank={validRankById[activeForensicProposal.proposal_id] || null}
                  bcvRate={bcvRate}
                  currencyMode={currencyMode}
                />
              ) : (
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Selecciona una propuesta para inspeccionar su dictamen forense.
                </p>
              )}
            </div>
          </div>

          {report.collusion_analysis && (
            <CollusionGraphCard
              collusion={report.collusion_analysis}
              onInspectProposal={(pid) => setFocusedForensicId(pid)}
            />
          )}
        </div>
      )}

      {/* PESTAÑA 3: Consultor Documental IA (RAG) */}
      {activeSubTab === 'rag' && (
        <RagChatView
          evaluationId={evaluation_id}
          discardVerdicts={discardVerdicts}
          onInspectProposal={openProposalById}
        />
      )}

      {/* PESTAÑA 4: Comité y Trazabilidad Técnica */}
      {activeSubTab === 'comite' && (
        <div className="space-y-6">
          {/* Línea de tiempo del flujo de aprobación */}
          <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-white">
                  Línea de Tiempo y Control de Estado del Comité
                </h3>
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  Cada transición queda firmada por rol RBAC en la bitácora SHA-256
                </p>
              </div>
              {(currentStatus === 'Adjudicado' || currentStatus === 'Cerrado') &&
                (role === 'evaluador' || role === 'aprobador') && (
                  <button
                    type="button"
                    onClick={() =>
                      setConfirmModal({ open: true, targetStatus: 'En revisión del comité' })
                    }
                    className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100 text-amber-900 dark:bg-amber-950/50 dark:border-amber-700 dark:text-amber-100 text-xs font-semibold transition"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    Regresar a Revisión del Comité
                  </button>
                )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-5 gap-2.5">
              {PROCESS_STAGES.map((st, idx) => {
                const isDone = idx < currentFlowIndex;
                const isCurrent = idx === currentFlowIndex;
                return (
                  <div
                    key={st}
                    className={`flex items-center gap-2.5 px-3 py-3 rounded-lg border text-xs font-semibold ${
                      isCurrent
                        ? 'bg-indigo-600 text-white border-indigo-600 shadow-sm'
                        : isDone
                        ? 'bg-emerald-50 text-emerald-900 border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-200 dark:border-emerald-800'
                        : 'bg-slate-50 text-slate-600 border-slate-200 dark:bg-slate-950 dark:text-slate-400 dark:border-slate-800'
                    }`}
                  >
                    {isDone ? (
                      <Check className="w-4 h-4 shrink-0" />
                    ) : (
                      <span className="w-5 h-5 rounded-full border border-current flex items-center justify-center text-xs font-mono shrink-0">
                        {idx + 1}
                      </span>
                    )}
                    <span className="truncate">{st}</span>
                  </div>
                );
              })}
            </div>
          </section>

          <HumanReviewView
            evaluationId={evaluation_id}
            comparativeTable={comparativeTable}
            currentUser={currentUser}
            onToast={onToast}
          />

          <AgentTracePanel
            events={report.trace_events || []}
            progress={100}
            isRunning={false}
            totalProposals={summary.total}
            enableLiveWeb={report.enable_live_web}
            report={report}
            title="Consola Técnica SSE Completa (Registro de Auditoría)"
          />
        </div>
      )}

      {/* Drawer desde citas RAG o tabla */}
      <ProposalEvidenceDrawer
        proposal={drawerProposal}
        evaluationId={evaluation_id}
        validRank={
          drawerProposal ? validRankById[drawerProposal.proposal_id] || null : null
        }
        bcvRate={bcvRate}
        currencyMode={currencyMode}
        onClose={() => setDrawerProposal(null)}
      />

      {/* Modal de Confirmación Explícita (Adjudicado / Cerrado / Reapertura) */}
      <StatusConfirmationModal
        isOpen={confirmModal.open}
        targetStatus={confirmModal.targetStatus}
        projectName={project.name}
        validProposals={validProposals}
        defaultProposalId={recommended?.proposal_id || ''}
        bcvRate={bcvRate}
        loading={statusLoading}
        onConfirm={executeStatusTransition}
        onClose={() => setConfirmModal({ open: false, targetStatus: '' })}
      />
    </div>
  );
}
