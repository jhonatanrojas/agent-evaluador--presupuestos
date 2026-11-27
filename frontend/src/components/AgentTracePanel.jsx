import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import {
  Activity,
  ShieldAlert,
  CheckCircle2,
  AlertTriangle,
  Terminal,
  FileScan,
  Shield,
  Calculator,
  Cpu,
  Globe,
  Scale,
  Clock,
  ChevronDown,
  ChevronUp,
  Loader2,
  ClipboardList,
  Copy,
  Check,
} from 'lucide-react';
import { cleanText, safeNumber } from '../utils/format';

const STAGE_LABELS = {
  init: 'BÓVEDA',
  project: 'PROYECTO',
  graph: 'GRAFO IA',
  ingest: 'OCR / INGESTA',
  ocr_reverify: 'RE-OCR',
  tool_call: 'TOOL CALL',
  shield: 'ESCUDO IA',
  arithmetic: 'ARITMÉTICA',
  hardware: 'AUDITORÍA TÉCNICA',
  market: 'MERCADO WEB',
  financial: 'TCO BCV',
  audit: 'AUDITORÍA',
  ranking: 'RANKING',
  complete: 'LISTO',
  error: 'ERROR',
};

const PIPELINE_STAGES = [
  {
    id: 'ingest',
    label: 'Extracción Multimodal / OCR',
    stages: ['init', 'project', 'ingest', 'ocr_reverify'],
    icon: FileScan,
  },
  {
    id: 'shield',
    label: 'Escudo Anti-Prompt-Injection',
    stages: ['shield'],
    icon: Shield,
  },
  {
    id: 'arithmetic',
    label: 'Verificación Aritmética Exacta',
    stages: ['arithmetic'],
    icon: Calculator,
  },
  {
    id: 'hardware',
    label: 'Compatibilidad & Capacidad',
    stages: ['hardware'],
    icon: Cpu,
  },
  {
    id: 'market',
    label: 'Contraste Web de Mercado',
    stages: ['market'],
    icon: Globe,
  },
  {
    id: 'tco',
    label: 'Cálculo TCO BCV & Ranking',
    stages: ['graph', 'tool_call', 'financial', 'audit', 'ranking', 'complete'],
    icon: Scale,
  },
];

const GRAPH_TOOL_STAGES = new Set(['graph', 'tool_call', 'ocr_reverify']);

export function AgentTracePanel({
  events,
  progress,
  isRunning,
  totalProposals = 0,
  enableLiveWeb = false,
  report = null,
  defaultExpanded = false,
  title = 'Sala de Procesamiento en Vivo (SSE)',
}) {
  const [elapsedSec, setElapsedSec] = useState(0);
  const [expanded, setExpanded] = useState(defaultExpanded);
  const [activeFilter, setActiveFilter] = useState('all');
  const [copied, setCopied] = useState(false);
  const startRef = useRef(null);
  const feedRef = useRef(null);
  const copyTimerRef = useRef(null);
  const historyPanelId = useId();

  useEffect(() => {
    if (isRunning) {
      startRef.current = Date.now();
      setElapsedSec(0);
      const timer = setInterval(() => {
        if (startRef.current) {
          setElapsedSec((Date.now() - startRef.current) / 1000);
        }
      }, 100);
      return () => clearInterval(timer);
    }
    return undefined;
  }, [isRunning]);

  useEffect(() => {
    if (!isRunning && report?.duration_seconds != null) {
      setElapsedSec(Number(report.duration_seconds) || 0);
    }
  }, [isRunning, report]);

  useEffect(() => {
    if (expanded && isRunning && feedRef.current) {
      feedRef.current.scrollTop = feedRef.current.scrollHeight;
    }
  }, [events, isRunning, expanded]);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) {
        clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const {
    processedCount,
    expectedTotal,
    stageStatusMap,
    pct,
    isComplete,
    latestEvent,
    criticalAlertsCount,
    alertEventsCount,
    graphToolEventsCount,
    filteredEvents,
    hasError,
  } = useMemo(() => {
    let maxCompleted = 0;
    let totalFound = totalProposals || report?.summary?.total || 0;
    let auditEventsCount = 0;

    for (const ev of events) {
      if (ev.stage === 'audit') auditEventsCount += 1;
      const d = ev.details || {};
      if (typeof d.total === 'number' && d.total > 0) {
        totalFound = d.total;
      }
      if (typeof d.completed === 'number' && d.completed > maxCompleted) {
        maxCompleted = d.completed;
      }
    }

    const processed = Math.max(
      maxCompleted,
      auditEventsCount,
      !isRunning && report?.summary?.total ? report.summary.total : 0
    );

    const hasError = events.some((e) => e.stage === 'error');
    const pctVal = Math.min(100, Math.max(isRunning ? 5 : 0, safeNumber(progress, 0)));
    const completedFlag =
      !hasError &&
      (Boolean(report) ||
        (!isRunning && (pctVal >= 100 || events.some((e) => e.stage === 'complete'))));

    const lastStage = events.length > 0 ? events[events.length - 1].stage : null;
    const liveWebUsed = report?.enable_live_web ?? enableLiveWeb;
    const tableRows = report?.comparative_table || [];

    const reportAlertsByStage = {
      shield: tableRows.filter(
        (r) =>
          r.injection_report?.detected ||
          r.discard_reasons?.some((d) => d.code === 'prompt_injection')
      ).length,
      arithmetic: tableRows.filter(
        (r) =>
          r.arithmetic?.passed === false ||
          r.discard_reasons?.some((d) => d.code === 'arithmetic_error')
      ).length,
      hardware: tableRows.filter(
        (r) =>
          r.hardware?.passed === false ||
          r.power?.passed === false ||
          r.discard_reasons?.some(
            (d) =>
              d.code === 'hardware_incompatibility' ||
              d.code === 'insufficient_power'
          )
      ).length,
      market: tableRows.filter((r) =>
        (r.market_references || []).some((m) => m.flagged_overprice)
      ).length,
    };

    const statusMap = {};
    for (const ps of PIPELINE_STAGES) {
      const stageEvents = events.filter((e) => ps.stages.includes(e.stage));
      const eventAlertsCount = stageEvents.filter(
        (e) => e.level === 'alert' || e.level === 'warning'
      ).length;
      const eventCriticalCount = stageEvents.filter((e) => e.level === 'alert').length;
      const reportStageAlerts = reportAlertsByStage[ps.id] || 0;
      const alertsCount = Math.max(eventAlertsCount, reportStageAlerts);
      const hasCritical = eventCriticalCount > 0 || reportStageAlerts > 0;
      const isActive = !completedFlag && isRunning && lastStage && ps.stages.includes(lastStage);
      const isDone = completedFlag || (stageEvents.length > 0 && !isActive);

      let state = 'pending';
      if (isActive) {
        state = 'active';
      } else if (ps.id === 'market') {
        if (alertsCount > 0) state = 'warning';
        else if (isDone) state = liveWebUsed ? 'done' : 'local';
      } else if (hasCritical && ps.id !== 'tco') {
        state = 'alert';
      } else if (isDone) {
        state = 'done';
      }

      statusMap[ps.id] = {
        state,
        count: stageEvents.length,
        alertsCount,
      };
    }

    const lastEv = events.length > 0 ? events[events.length - 1] : null;
    const critAlerts = events.filter((e) => e.level === 'alert').length;
    const warnOrAlerts = events.filter(
      (e) => e.level === 'alert' || e.level === 'warning'
    ).length;
    const graphTools = events.filter((e) => GRAPH_TOOL_STAGES.has(e.stage)).length;

    let filtered = events;
    if (activeFilter === 'alerts') {
      filtered = events.filter((e) => e.level === 'alert' || e.level === 'warning');
    } else if (activeFilter === 'graph') {
      filtered = events.filter((e) => GRAPH_TOOL_STAGES.has(e.stage));
    }

    return {
      processedCount: totalFound > 0 ? Math.min(processed, totalFound) : processed,
      expectedTotal: totalFound,
      stageStatusMap: statusMap,
      pct: completedFlag ? 100 : pctVal,
      isComplete: completedFlag,
      latestEvent: lastEv,
      criticalAlertsCount: critAlerts,
      alertEventsCount: warnOrAlerts,
      graphToolEventsCount: graphTools,
      filteredEvents: filtered,
      hasError,
    };
  }, [events, totalProposals, enableLiveWeb, report, isRunning, progress, activeFilter]);

  if (!events.length && !isRunning) return null;

  const handleCopyTrace = async () => {
    const lines = events.map((ev) => {
      const ts = cleanText(ev.timestamp).slice(11, 19) || '--:--:--';
      const label = STAGE_LABELS[ev.stage] || cleanText(ev.stage, 'INFO').toUpperCase();
      return `[${ts}] [${label}] ${cleanText(ev.message)}`;
    });
    try {
      await navigator.clipboard.writeText(lines.join('\n'));
      setCopied(true);
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
      copyTimerRef.current = setTimeout(() => setCopied(false), 2000);
    } catch {
      // Silencioso si el navegador restringe el portapapeles
    }
  };

  const auditedTotal = expectedTotal || processedCount;

  return (
    <section
      aria-label={title}
      className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4 shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div
            className={`w-9 h-9 rounded-lg flex items-center justify-center border ${
              isRunning
                ? 'bg-indigo-50 border-indigo-200 text-indigo-600 dark:bg-indigo-500/15 dark:border-indigo-500/30 dark:text-indigo-400'
                : hasError
                ? 'bg-rose-50 border-rose-200 text-rose-700 dark:bg-rose-950/50 dark:border-rose-800 dark:text-rose-300'
                : 'bg-emerald-50 border-emerald-200 text-emerald-700 dark:bg-emerald-500/15 dark:border-emerald-500/30 dark:text-emerald-300'
            }`}
          >
            <Activity className={`w-4 h-4 ${isRunning ? 'animate-pulse' : ''}`} strokeWidth={1.75} />
          </div>
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white">{title}</h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {isRunning
                ? 'Procesamiento concurrente en bóveda cifrada AES-256-GCM...'
                : hasError
                ? 'Se interrumpió el flujo de auditoría por un error en tiempo de ejecución.'
                : 'Auditoría autónoma completada y sellada al 100%'}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 font-mono tabular-nums font-semibold text-slate-800 dark:text-slate-200">
            Procesadas {processedCount} de {expectedTotal || '—'}
          </span>
          <span className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg bg-indigo-50 dark:bg-indigo-500/15 border border-indigo-200 dark:border-indigo-500/30 font-mono tabular-nums font-bold text-indigo-800 dark:text-indigo-200">
            <Clock className="w-3.5 h-3.5" strokeWidth={1.75} />
            {elapsedSec.toFixed(1)}s
          </span>
          <span className="font-mono tabular-nums font-bold text-slate-800 dark:text-slate-100 px-2">
            {pct}%
          </span>
        </div>
      </div>

      {/* Barra de progreso */}
      <div
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
        className="w-full h-2.5 rounded-full bg-slate-100 dark:bg-slate-950 overflow-hidden border border-slate-200 dark:border-slate-800"
      >
        <div
          className="h-full bg-indigo-600 dark:bg-indigo-500 transition-all duration-300"
          style={{ width: `${pct}%` }}
        />
      </div>

      {/* Pipeline visual de 6 etapas */}
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-2.5">
        {PIPELINE_STAGES.map((stage) => {
          const Icon = stage.icon;
          const info = stageStatusMap[stage.id] || { state: 'pending', alertsCount: 0 };
          const stateCls =
            info.state === 'active'
              ? 'bg-indigo-50 border-indigo-400 text-indigo-900 ring-2 ring-indigo-500/20 dark:bg-indigo-500/15 dark:border-indigo-500 dark:text-indigo-100'
              : info.state === 'alert'
              ? 'bg-rose-50 border-rose-200 text-rose-900 dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-100'
              : info.state === 'warning'
              ? 'bg-amber-50 border-amber-200 text-amber-900 dark:bg-amber-950/50 dark:border-amber-800 dark:text-amber-100'
              : info.state === 'local' || info.state === 'done'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-900 dark:bg-emerald-950/40 dark:border-emerald-800 dark:text-emerald-100'
              : 'bg-slate-50 border-slate-200 text-slate-600 dark:bg-slate-950 dark:border-slate-800 dark:text-slate-400';

          return (
            <div
              key={stage.id}
              className={`rounded-lg border px-3 py-2.5 flex items-center gap-2.5 transition-all ${stateCls}`}
            >
              <Icon
                className={`w-4 h-4 shrink-0 ${info.state === 'active' ? 'animate-pulse' : ''}`}
                strokeWidth={1.75}
              />
              <div className="min-w-0 flex-1">
                <div className="text-xs font-semibold leading-tight truncate" title={stage.label}>
                  {stage.label}
                </div>
                <div className="text-xs opacity-90 font-medium mt-0.5">
                  {info.state === 'active'
                    ? 'En ejecución...'
                    : info.state === 'alert' || info.state === 'warning'
                    ? `${info.alertsCount} alerta(s)`
                    : info.state === 'local'
                    ? 'Caché local'
                    : info.state === 'done'
                    ? info.alertsCount > 0
                      ? `Verificado (${info.alertsCount})`
                      : 'Verificado'
                    : 'En espera'}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Cápsula de Acción Actual (Live Agent Focus Bar) */}
      <div className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 transition-colors">
        <div
          aria-live="polite"
          className="flex items-center gap-2.5 min-w-[220px] flex-1"
        >
          {hasError && !isRunning ? (
            <>
              <ShieldAlert className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0" strokeWidth={2} />
              <span
                className="text-xs sm:text-sm font-semibold text-rose-800 dark:text-rose-200 truncate"
                title={cleanText(latestEvent?.message)}
              >
                {cleanText(latestEvent?.message, 'Error durante la auditoría agéntica.')}
              </span>
            </>
          ) : !isComplete ? (
            <>
              <Loader2
                className="w-4 h-4 text-indigo-600 dark:text-indigo-400 animate-spin shrink-0"
                strokeWidth={2}
              />
              <span className="px-2 py-0.5 rounded bg-indigo-100 text-indigo-800 dark:bg-indigo-500/20 dark:text-indigo-200 text-xs font-bold shrink-0">
                {latestEvent
                  ? STAGE_LABELS[latestEvent.stage] ||
                    cleanText(latestEvent.stage, 'AGENTE').toUpperCase()
                  : 'INICIANDO'}
              </span>
              <span
                key={latestEvent?.seq ?? 'init'}
                className="text-xs sm:text-sm font-medium text-slate-800 dark:text-slate-100 truncate transition-opacity duration-200"
                title={cleanText(latestEvent?.message)}
              >
                {cleanText(
                  latestEvent?.message,
                  'Conectando flujo SSE de auditoría agéntica...'
                )}
              </span>
              {latestEvent?.timestamp && (
                <span className="hidden sm:inline font-mono text-xs text-slate-500 dark:text-slate-400 tabular-nums shrink-0">
                  {cleanText(latestEvent.timestamp).slice(11, 19)}
                </span>
              )}
            </>
          ) : (
            <>
              <CheckCircle2
                className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0"
                strokeWidth={2}
              />
              <span className="text-xs sm:text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                Auditoría completada en {elapsedSec.toFixed(1)}s · {auditedTotal}{' '}
                {auditedTotal === 1 ? 'propuesta auditada' : 'propuestas auditadas'} ·{' '}
                {criticalAlertsCount > 0
                  ? `${criticalAlertsCount} ${criticalAlertsCount === 1 ? 'alerta crítica' : 'alertas críticas'}`
                  : 'sin alertas críticas'}
              </span>
            </>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {criticalAlertsCount > 0 && (
            <button
              type="button"
              onClick={() => {
                setActiveFilter('alerts');
                setExpanded(true);
              }}
              className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-full bg-rose-50 hover:bg-rose-100 border border-rose-200 text-rose-800 dark:bg-rose-950/60 dark:hover:bg-rose-900/60 dark:border-rose-800 dark:text-rose-200 text-xs font-semibold transition"
            >
              <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
              <span>
                {criticalAlertsCount}{' '}
                {criticalAlertsCount === 1 ? 'alerta crítica' : 'alertas críticas'}
              </span>
            </button>
          )}

          <button
            type="button"
            aria-expanded={expanded}
            aria-controls={historyPanelId}
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-800 dark:text-slate-100 text-xs font-semibold transition"
          >
            <ClipboardList className="w-3.5 h-3.5 text-slate-500 dark:text-slate-400" />
            <span>
              {expanded
                ? 'Ocultar detalle'
                : `Ver historial detallado (${events.length} eventos)`}
            </span>
            {expanded ? (
              <ChevronUp className="w-3.5 h-3.5" />
            ) : (
              <ChevronDown className="w-3.5 h-3.5" />
            )}
          </button>
        </div>
      </div>

      {/* Panel Detallado Desplegable (Solo al Hacer Clic) */}
      {expanded && (
        <div
          id={historyPanelId}
          className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-xl p-4 space-y-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-200 dark:border-slate-800">
            <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filtrar eventos SSE">
              {[
                { id: 'all', label: `Todos (${events.length})` },
                { id: 'alerts', label: `Alertas (${alertEventsCount})` },
                { id: 'graph', label: `Grafo / Tools (${graphToolEventsCount})` },
              ].map((pill) => {
                const isActivePill = activeFilter === pill.id;
                return (
                  <button
                    key={pill.id}
                    type="button"
                    aria-pressed={isActivePill}
                    onClick={() => setActiveFilter(pill.id)}
                    className={`h-8 px-3 rounded-full text-xs font-semibold border transition ${
                      isActivePill
                        ? 'bg-indigo-600 border-indigo-600 text-white dark:bg-indigo-500 dark:border-indigo-500'
                        : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-100 dark:bg-slate-900 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800'
                    }`}
                  >
                    {pill.label}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              onClick={handleCopyTrace}
              className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 text-xs font-semibold transition"
            >
              {copied ? (
                <>
                  <Check className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                  <span>Copiado</span>
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5" />
                  <span>Copiar trazabilidad</span>
                </>
              )}
            </button>
          </div>

          <div ref={feedRef} className="max-h-72 overflow-y-auto space-y-2 font-mono text-xs">
            {filteredEvents.length === 0 ? (
              <p className="text-xs font-sans text-slate-500 dark:text-slate-400 py-4 text-center">
                No hay eventos registrados para este filtro.
              </p>
            ) : (
              filteredEvents.map((ev, idx) => {
                const isAlert = ev.level === 'alert';
                const isWarning = ev.level === 'warning';
                const isSuccess = ev.level === 'success';
                return (
                  <div
                    key={ev.seq ?? `${ev.stage}-${ev.timestamp}-${idx}`}
                    className={`flex items-start gap-2.5 px-3 py-2 rounded-lg border ${
                      isAlert
                        ? 'bg-rose-50 border-rose-200 text-rose-900 dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-100'
                        : isWarning
                        ? 'bg-amber-50 border-amber-200 text-amber-900 dark:bg-amber-950/50 dark:border-amber-800 dark:text-amber-100'
                        : isSuccess
                        ? 'bg-emerald-50 border-emerald-200 text-emerald-900 dark:bg-emerald-950/50 dark:border-emerald-800 dark:text-emerald-100'
                        : 'bg-white border-slate-200 text-slate-800 dark:bg-slate-900 dark:border-slate-800 dark:text-slate-200'
                    }`}
                  >
                    {isAlert ? (
                      <ShieldAlert className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
                    ) : isWarning ? (
                      <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
                    ) : isSuccess ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
                    ) : (
                      <Terminal className="w-4 h-4 text-indigo-600 dark:text-indigo-400 shrink-0 mt-0.5" />
                    )}
                    <span className="px-2 py-0.5 rounded bg-slate-200/80 dark:bg-slate-800 text-xs font-bold text-slate-800 dark:text-slate-200 shrink-0">
                      {STAGE_LABELS[ev.stage] || cleanText(ev.stage, 'INFO').toUpperCase()}
                    </span>
                    <span className="flex-1 min-w-0 break-words leading-relaxed">{cleanText(ev.message)}</span>
                    <span className="text-xs text-slate-500 dark:text-slate-400 shrink-0 tabular-nums">
                      {cleanText(ev.timestamp).slice(11, 19)}
                    </span>
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}
    </section>
  );
}
