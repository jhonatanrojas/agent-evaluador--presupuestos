import React, { useEffect, useMemo, useRef, useState } from 'react';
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
} from 'lucide-react';
import { cleanText } from '../utils/format';

const STAGE_LABELS = {
  init: 'BÓVEDA',
  project: 'PROYECTO',
  ingest: 'OCR / INGESTA',
  shield: 'ESCUDO IA',
  arithmetic: 'ARITMÉTICA',
  hardware: 'HW & ELÉCTRICO',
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
    stages: ['init', 'project', 'ingest'],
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
    label: 'Compatibilidad HW & Eléctrica',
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
    stages: ['financial', 'audit', 'ranking', 'complete'],
    icon: Scale,
  },
];

export function AgentTracePanel({
  events,
  progress,
  isRunning,
  totalProposals = 0,
  enableLiveWeb = false,
  report = null,
}) {
  const [elapsedSec, setElapsedSec] = useState(0);
  const [collapsed, setCollapsed] = useState(false);
  const startRef = useRef(null);
  const feedRef = useRef(null);

  useEffect(() => {
    if (isRunning) {
      setCollapsed(false);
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
    if (isRunning && feedRef.current) {
      feedRef.current.scrollTop = feedRef.current.scrollHeight;
    }
  }, [events, isRunning]);

  const { processedCount, expectedTotal, stageStatusMap } = useMemo(() => {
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

    const lastStage = events.length > 0 ? events[events.length - 1].stage : null;
    const isComplete =
      !isRunning &&
      (progress >= 100 ||
        events.some((e) => e.stage === 'complete') ||
        Boolean(report));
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
      const eventCriticalCount = stageEvents.filter(
        (e) => e.level === 'alert'
      ).length;
      const reportStageAlerts = reportAlertsByStage[ps.id] || 0;
      const alertsCount = Math.max(eventAlertsCount, reportStageAlerts);
      const hasCritical = eventCriticalCount > 0 || reportStageAlerts > 0;
      const isActive = isRunning && lastStage && ps.stages.includes(lastStage);
      const isDone =
        isComplete ||
        (stageEvents.length > 0 && (!isActive || progress >= 100));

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

    return {
      processedCount: totalFound > 0 ? Math.min(processed, totalFound) : processed,
      expectedTotal: totalFound,
      stageStatusMap: statusMap,
    };
  }, [events, totalProposals, enableLiveWeb, report, isRunning, progress]);

  if (!events.length && !isRunning) return null;

  const pct = Math.min(100, Math.max(isRunning ? 5 : 0, Number(progress || 0)));

  return (
    <section className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 sm:p-6 space-y-4 shadow-sm dark:shadow-xl transition-colors">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div
            className={`w-8 h-8 rounded-lg flex items-center justify-center border ${
              isRunning
                ? 'bg-blue-50 border-blue-200 text-blue-600 dark:bg-blue-500/15 dark:border-blue-500/30 dark:text-blue-400'
                : 'bg-emerald-50 border-emerald-200 text-emerald-600 dark:bg-emerald-500/15 dark:border-emerald-500/30 dark:text-emerald-400'
            }`}
          >
            <Activity className={`w-4 h-4 ${isRunning ? 'animate-pulse' : ''}`} />
          </div>
          <div>
            <h2 className="text-sm sm:text-base font-bold text-slate-900 dark:text-white">
              Consola de Trazabilidad Agéntica en Vivo (SSE)
            </h2>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              {isRunning
                ? 'Procesamiento concurrente en bóveda cifrada AES-256-GCM'
                : 'Auditoría agéntica completada y sellada'}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 font-mono font-semibold text-slate-800 dark:text-slate-200">
            Procesadas {processedCount} de {expectedTotal || '—'} propuestas
          </span>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-blue-50 dark:bg-blue-500/15 border border-blue-200 dark:border-blue-500/30 font-mono font-bold text-blue-700 dark:text-blue-300">
            <Clock className="w-3.5 h-3.5" />
            {elapsedSec.toFixed(1)}s
          </span>
          <span className="font-mono font-bold text-slate-700 dark:text-slate-200 px-2">
            {pct}%
          </span>
          {!isRunning && (
            <button
              type="button"
              onClick={() => setCollapsed((c) => !c)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-700 transition"
            >
              {collapsed ? (
                <>
                  <ChevronDown className="w-3.5 h-3.5" /> Expandir
                </>
              ) : (
                <>
                  <ChevronUp className="w-3.5 h-3.5" /> Ocultar consola
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {/* Barra de progreso */}
      <div className="w-full h-2.5 rounded-full bg-slate-100 dark:bg-slate-950 overflow-hidden border border-slate-200 dark:border-slate-800">
        <div
          className="h-full bg-gradient-to-r from-blue-600 via-cyan-500 to-emerald-500 transition-all duration-300"
          style={{ width: `${pct}%` }}
        />
      </div>

      {/* Pipeline visual de 6 etapas */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
        {PIPELINE_STAGES.map((stage) => {
          const Icon = stage.icon;
          const info = stageStatusMap[stage.id] || { state: 'pending', alertsCount: 0 };
          const stateCls =
            info.state === 'active'
              ? 'bg-blue-50 border-blue-400 text-blue-900 ring-2 ring-blue-500/20 dark:bg-blue-600/20 dark:border-blue-500 dark:text-blue-100'
              : info.state === 'alert'
              ? 'bg-rose-50 border-rose-300 text-rose-900 dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-200'
              : info.state === 'warning'
              ? 'bg-amber-50 border-amber-300 text-amber-900 dark:bg-amber-500/15 dark:border-amber-500/40 dark:text-amber-200'
              : info.state === 'local'
              ? 'bg-sky-50 border-sky-200 text-sky-900 dark:bg-sky-500/10 dark:border-sky-500/30 dark:text-sky-200'
              : info.state === 'done'
              ? 'bg-emerald-50 border-emerald-300 text-emerald-900 dark:bg-emerald-500/15 dark:border-emerald-500/40 dark:text-emerald-200'
              : 'bg-slate-50 border-slate-200 text-slate-500 dark:bg-slate-950/60 dark:border-slate-800 dark:text-slate-500';

          return (
            <div
              key={stage.id}
              className={`rounded-xl border px-2.5 py-2 flex items-center gap-2 transition-all ${stateCls}`}
            >
              <Icon
                className={`w-4 h-4 shrink-0 ${
                  info.state === 'active' ? 'animate-pulse' : ''
                }`}
              />
              <div className="min-w-0 flex-1">
                <div className="text-[11px] font-semibold leading-tight truncate" title={stage.label}>
                  {stage.label}
                </div>
                <div className="text-[10px] opacity-90 font-medium">
                  {info.state === 'active'
                    ? 'En ejecución...'
                    : info.state === 'alert' || info.state === 'warning'
                    ? `${info.alertsCount} alerta(s)`
                    : info.state === 'local'
                    ? 'Modo local'
                    : info.state === 'done'
                    ? info.alertsCount > 0
                      ? `Completado (${info.alertsCount} obs.)`
                      : 'Verificado'
                    : 'En espera'}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Feed de eventos */}
      {!collapsed && (
        <div
          ref={feedRef}
          className="bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-xl p-3.5 max-h-72 overflow-y-auto space-y-2 font-mono text-xs"
        >
          {events.map((ev) => {
            const isAlert = ev.level === 'alert';
            const isWarning = ev.level === 'warning';
            const isSuccess = ev.level === 'success';
            return (
              <div
                key={ev.seq}
                className={`flex items-start gap-2.5 px-3 py-2 rounded-lg border ${
                  isAlert
                    ? 'bg-rose-50 border-rose-200 text-rose-900 dark:bg-rose-500/10 dark:border-rose-500/40 dark:text-rose-200'
                    : isWarning
                    ? 'bg-amber-50 border-amber-200 text-amber-900 dark:bg-amber-500/10 dark:border-amber-500/30 dark:text-amber-200'
                    : isSuccess
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-900 dark:bg-emerald-500/10 dark:border-emerald-500/30 dark:text-emerald-200'
                    : 'bg-white border-slate-200 text-slate-700 dark:bg-slate-900/80 dark:border-slate-800 dark:text-slate-300'
                }`}
              >
                {isAlert ? (
                  <ShieldAlert className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
                ) : isWarning ? (
                  <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
                ) : isSuccess ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
                ) : (
                  <Terminal className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0 mt-0.5" />
                )}
                <span className="px-1.5 py-0.5 rounded bg-slate-200/80 dark:bg-slate-800 text-[10px] font-bold text-slate-800 dark:text-slate-200 shrink-0">
                  {STAGE_LABELS[ev.stage] || cleanText(ev.stage, 'INFO').toUpperCase()}
                </span>
                <span className="flex-1 leading-relaxed">{cleanText(ev.message)}</span>
                <span className="text-[10px] text-slate-500 dark:text-slate-400 shrink-0">
                  {cleanText(ev.timestamp).slice(11, 19)}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
