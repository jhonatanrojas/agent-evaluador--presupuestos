import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Award,
  Building2,
  Clock,
  ExternalLink,
  FileCheck2,
  FolderKanban,
  LayoutDashboard,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { fetchDashboardSummary } from '../api';
import {
  DISCARD_CAUSE_META,
  cleanText,
  formatDateTime,
  formatMoney,
  formatUsd,
  formatVes,
  safeNumber,
} from '../utils/format';

const RANGE_OPTIONS = [
  { days: 7, label: '7 días' },
  { days: 30, label: '30 días' },
  { days: 90, label: '90 días' },
];

const FUNNEL_COLORS = {
  'En recepción': 'bg-slate-500 dark:bg-slate-400',
  'En evaluación': 'bg-indigo-500 dark:bg-indigo-400',
  'En revisión del comité': 'bg-amber-500 dark:bg-amber-400',
  Adjudicado: 'bg-emerald-500 dark:bg-emerald-400',
  Cerrado: 'bg-teal-600 dark:bg-teal-400',
};

const ROLE_LABELS_ES = {
  evaluador: 'Evaluador',
  aprobador: 'Comité',
  cargador: 'Analista',
  auditor: 'Auditor',
  sistema: 'Sistema',
  system: 'Sistema',
  anonymous: 'Anónimo',
};

function formatShortDate(isoDate) {
  if (!isoDate || isoDate.length < 10) return isoDate || '';
  const [, m, d] = isoDate.slice(0, 10).split('-');
  return `${d}/${m}`;
}

function formatDuration(seconds) {
  if (seconds === null || seconds === undefined) return 'Sin datos';
  const s = Number(seconds);
  if (!Number.isFinite(s) || s < 0) return 'Sin datos';
  if (s < 60) return `${s.toFixed(1)} s`;
  const mins = Math.floor(s / 60);
  const rem = Math.round(s % 60);
  return `${mins}m ${rem}s`;
}

function EvaluationsLineChart({ series }) {
  const width = 620;
  const height = 210;
  const padL = 38;
  const padR = 16;
  const padT = 18;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxVal = useMemo(() => {
    const vals = (series || []).map((d) => Number(d.total || 0));
    return Math.max(4, ...vals);
  }, [series]);

  const points = useMemo(() => {
    const n = series?.length || 0;
    if (n === 0) return [];
    return series.map((d, idx) => {
      const x = n === 1 ? padL + plotW / 2 : padL + (idx / (n - 1)) * plotW;
      const yTotal = padT + plotH - (Number(d.total || 0) / maxVal) * plotH;
      const yComp = padT + plotH - (Number(d.completed || 0) / maxVal) * plotH;
      return {
        ...d,
        x,
        yTotal,
        yComp,
      };
    });
  }, [series, maxVal, plotW, plotH]);

  if (!points.length) {
    return (
      <div className="h-52 flex items-center justify-center text-xs text-slate-500 dark:text-slate-400">
        Sin registros en el período seleccionado.
      </div>
    );
  }

  const linePath = points
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.yTotal.toFixed(1)}`)
    .join(' ');
  const areaPath = `${linePath} L ${points[points.length - 1].x.toFixed(1)} ${(padT + plotH).toFixed(1)} L ${points[0].x.toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;

  const yTicks = [0, Math.round(maxVal / 2), maxVal];
  const labelIndices = Array.from(
    new Set([0, Math.floor((points.length - 1) / 2), points.length - 1])
  );

  return (
    <div className="w-full overflow-hidden">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-52 select-none"
        role="img"
        aria-label="Evaluaciones por día"
      >
        <defs>
          <linearGradient id="evalAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#6366f1" stopOpacity="0.32" />
            <stop offset="100%" stopColor="#6366f1" stopOpacity="0.02" />
          </linearGradient>
        </defs>

        {yTicks.map((tick) => {
          const y = padT + plotH - (tick / maxVal) * plotH;
          return (
            <g key={tick}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                className="stroke-slate-200 dark:stroke-slate-800"
                strokeDasharray="3 3"
              />
              <text
                x={padL - 8}
                y={y + 4}
                textAnchor="end"
                className="fill-slate-500 dark:fill-slate-400 text-[10px] tabular-nums"
              >
                {tick}
              </text>
            </g>
          );
        })}

        <path d={areaPath} fill="url(#evalAreaGrad)" />
        <path
          d={linePath}
          fill="none"
          stroke="#6366f1"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

        {points.map((p) => (
          <g key={p.date}>
            {p.total > 0 && (
              <circle
                cx={p.x}
                cy={p.yTotal}
                r="4"
                className="fill-indigo-600 dark:fill-indigo-400 stroke-white dark:stroke-slate-900"
                strokeWidth="1.5"
              >
                <title>
                  {`${formatShortDate(p.date)}: ${p.total} evaluación(es), ${p.completed} completada(s), ${p.valid_proposals} válidas, ${p.discarded_proposals} descartadas`}
                </title>
              </circle>
            )}
          </g>
        ))}

        {labelIndices.map((idx) => {
          const p = points[idx];
          if (!p) return null;
          return (
            <text
              key={p.date}
              x={p.x}
              y={height - 10}
              textAnchor={idx === 0 ? 'start' : idx === points.length - 1 ? 'end' : 'middle'}
              className="fill-slate-500 dark:fill-slate-400 text-[10px] tabular-nums"
            >
              {formatShortDate(p.date)}
            </text>
          );
        })}
      </svg>
    </div>
  );
}

function AuditSparkline({ byDay }) {
  const width = 420;
  const height = 96;
  const padX = 8;
  const padY = 10;
  const plotW = width - padX * 2;
  const plotH = height - padY * 2;

  const list = byDay || [];
  const maxCount = Math.max(1, ...list.map((d) => Number(d.count || 0)));

  if (!list.length) return null;
  const stepW = plotW / list.length;
  const barW = Math.max(2, stepW * 0.68);

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="w-full h-24 select-none"
      role="img"
      aria-label="Actividad diaria en bitácora SHA-256"
    >
      <line
        x1={padX}
        y1={height - padY}
        x2={width - padX}
        y2={height - padY}
        className="stroke-slate-200 dark:stroke-slate-800"
      />
      {list.map((d, idx) => {
        const count = Number(d.count || 0);
        const h = count > 0 ? Math.max(4, (count / maxCount) * plotH) : 2;
        const x = padX + idx * stepW + (stepW - barW) / 2;
        const y = height - padY - h;
        return (
          <rect
            key={d.date}
            x={x}
            y={y}
            width={barW}
            height={h}
            rx="1.5"
            className={
              count > 0
                ? 'fill-emerald-500 dark:fill-emerald-400'
                : 'fill-slate-200 dark:fill-slate-800'
            }
          >
            <title>{`${formatShortDate(d.date)}: ${count} evento(s)`}</title>
          </rect>
        );
      })}
    </svg>
  );
}

export function DashboardPanel({
  currentUser,
  currencyMode = 'dual',
  onOpenEvaluation,
  onNavigate,
  onToast,
}) {
  const [days, setDays] = useState(30);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(
    async (selectedDays = days, manual = false) => {
      setLoading(true);
      setError('');
      try {
        const res = await fetchDashboardSummary(selectedDays);
        setData(res);
        if (manual) {
          onToast?.('Indicadores actualizados desde SQLite.', 'success');
        }
      } catch (err) {
        setError(err.message || 'No se pudo cargar el dashboard.');
      } finally {
        setLoading(false);
      }
    },
    [days, onToast]
  );

  useEffect(() => {
    if (currentUser) {
      load(days, false);
    }
  }, [currentUser, days, load]);

  const kpis = data?.kpis || {};
  const bcvRate = safeNumber(data?.bcv_rate_usd_ves, 0);
  const savingsUsd = safeNumber(kpis.estimated_savings_usd, 0);
  const savingsVes = safeNumber(kpis.estimated_savings_ves, 0);
  const isPositiveSavings = savingsUsd >= 0;

  const maxStatusCount = useMemo(
    () => Math.max(1, ...(data?.projects_by_status || []).map((s) => s.count || 0)),
    [data]
  );

  const maxDiscardCount = useMemo(
    () => Math.max(1, ...(data?.discard_causes || []).map((c) => c.count || 0)),
    [data]
  );

  const maxTcoVal = useMemo(() => {
    const items = data?.tco_vs_budget || [];
    const vals = items.flatMap((it) => [
      Number(it.reference_budget_usd || 0),
      Number(it.recommended_tco_usd || 0),
    ]);
    return Math.max(1, ...vals);
  }, [data]);

  const evalsInWindow = useMemo(
    () =>
      (data?.evaluations_timeseries || []).reduce(
        (acc, d) => ({
          total: acc.total + Number(d.total || 0),
          valid: acc.valid + Number(d.valid_proposals || 0),
          discarded: acc.discarded + Number(d.discarded_proposals || 0),
        }),
        { total: 0, valid: 0, discarded: 0 }
      ),
    [data]
  );

  return (
    <section className="space-y-6">
      {/* Cabecera */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 sm:p-6 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-xl bg-indigo-50 dark:bg-indigo-500/15 border border-indigo-200 dark:border-indigo-500/30 flex items-center justify-center text-indigo-600 dark:text-indigo-400 shrink-0">
            <LayoutDashboard className="w-5 h-5" strokeWidth={1.75} />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-lg font-bold text-slate-900 dark:text-white">
                Dashboard Ejecutivo en Tiempo Real
              </h1>
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                SQLite + Bóveda AES-256
              </span>
            </div>
            <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5 tabular-nums">
              {data?.generated_at
                ? `Actualizado: ${formatDateTime(data.generated_at)}`
                : 'Consultando métricas reales de la base de datos...'}
              {bcvRate > 0 ? ` · Tasa BCV ref.: Bs. ${bcvRate.toFixed(2)} / USD` : ''}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="Ventana temporal"
            className="inline-flex items-center rounded-lg bg-slate-100 dark:bg-slate-800 p-0.5 border border-slate-200 dark:border-slate-700"
          >
            {RANGE_OPTIONS.map((opt) => (
              <button
                key={opt.days}
                type="button"
                onClick={() => setDays(opt.days)}
                className={`px-2.5 py-1.5 rounded-md text-xs font-semibold transition ${
                  days === opt.days
                    ? 'bg-white text-indigo-700 shadow-sm dark:bg-slate-900 dark:text-indigo-300'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => load(days, true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-sm transition disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Actualizar</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/50 px-4 py-3 text-sm font-medium text-rose-800 dark:text-rose-200 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Fila 1: 6 Tarjetas KPI */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6 gap-4">
        {/* KPI 1: Procesos */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
            <span>Procesos Totales</span>
            <FolderKanban className="w-4 h-4 text-indigo-500" />
          </div>
          <div className="text-2xl font-bold text-slate-900 dark:text-white tabular-nums">
            {kpis.total_projects ?? '—'}
          </div>
          <div className="text-xs text-slate-600 dark:text-slate-400 tabular-nums">
            {kpis.active_projects ?? 0} activos · {kpis.adjudicated_projects ?? 0} adjudicados ·{' '}
            {kpis.closed_projects ?? 0} cerrados
          </div>
        </div>

        {/* KPI 2: Evaluaciones y duración */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
            <span>Evaluaciones</span>
            <Clock className="w-4 h-4 text-sky-500" />
          </div>
          <div className="text-2xl font-bold text-slate-900 dark:text-white tabular-nums">
            {kpis.completed_evaluations ?? 0}
            <span className="text-sm font-semibold text-slate-500 dark:text-slate-400">
              {' '}
              / {kpis.total_evaluations ?? 0}
            </span>
          </div>
          <div className="text-xs text-slate-600 dark:text-slate-400 tabular-nums">
            Tiempo prom.: {formatDuration(kpis.avg_evaluation_seconds)}
          </div>
        </div>

        {/* KPI 3: Tasa de Descarte */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
            <span>Tasa de Descarte</span>
            <Activity className="w-4 h-4 text-amber-500" />
          </div>
          <div className="text-2xl font-bold text-slate-900 dark:text-white tabular-nums">
            {kpis.discard_rate_pct !== undefined ? `${kpis.discard_rate_pct}%` : '—'}
          </div>
          <div className="text-xs text-slate-600 dark:text-slate-400 tabular-nums">
            {kpis.discarded_proposals ?? 0} descartadas de {kpis.total_proposals_evaluated ?? 0}{' '}
            propuestas
          </div>
        </div>

        {/* KPI 4: Ahorro / Variación vs Presupuesto */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
            <span>
              {isPositiveSavings ? 'Ahorro vs. Presupuesto' : 'Brecha vs. Presupuesto'}
            </span>
            {isPositiveSavings ? (
              <TrendingDown className="w-4 h-4 text-emerald-500" />
            ) : (
              <TrendingUp className="w-4 h-4 text-amber-500" />
            )}
          </div>
          <div
            className={`text-xl font-bold tabular-nums truncate ${
              kpis.budget_compared_projects > 0
                ? isPositiveSavings
                  ? 'text-emerald-700 dark:text-emerald-400'
                  : 'text-amber-700 dark:text-amber-400'
                : 'text-slate-900 dark:text-white'
            }`}
            title={
              kpis.budget_compared_projects > 0
                ? formatMoney(savingsUsd, savingsVes, 'dual')
                : ''
            }
          >
            {kpis.budget_compared_projects > 0
              ? currencyMode === 'ves'
                ? formatVes(savingsVes)
                : formatUsd(savingsUsd)
              : 'Sin comparar'}
          </div>
          <div className="text-xs text-slate-600 dark:text-slate-400 tabular-nums truncate">
            {kpis.budget_compared_projects > 0
              ? currencyMode === 'dual' && bcvRate > 0
                ? `${formatVes(savingsVes)} · ${kpis.budget_compared_projects} proc.`
                : `Sobre ${kpis.budget_compared_projects} proceso(s) con presupuesto`
              : 'Requiere presupuesto ref. y dictamen'}
          </div>
        </div>

        {/* KPI 5: Prompt Injection y Proveedores */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
            <span>Prompt Injection</span>
            <ShieldAlert className="w-4 h-4 text-rose-500" />
          </div>
          <div className="text-2xl font-bold text-rose-700 dark:text-rose-400 tabular-nums">
            {kpis.prompt_injection_incidents ?? 0}
          </div>
          <div className="text-xs text-slate-600 dark:text-slate-400 tabular-nums">
            {kpis.providers_with_alerts ?? 0} de {kpis.total_providers ?? 0} proveedores en alerta
          </div>
        </div>

        {/* KPI 6: Actas Firmadas & Comité */}
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
            <span>Actas Emitidas (QR)</span>
            <FileCheck2 className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="text-2xl font-bold text-slate-900 dark:text-white tabular-nums">
            {kpis.issued_documents_count ?? 0}
          </div>
          <div className="text-xs text-slate-600 dark:text-slate-400 tabular-nums">
            {kpis.human_reviews_count ?? 0} revisión(es) del comité
          </div>
        </div>
      </div>

      {/* Fila 2: Embudo de Estados + Serie Temporal */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                Embudo de Procesos por Estado
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Distribución actual de los {kpis.total_projects ?? 0} expedientes
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate?.('projects')}
              className="text-xs font-semibold text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
            >
              Ver procesos →
            </button>
          </div>

          <div className="space-y-3">
            {(data?.projects_by_status || []).map((st) => {
              const pct = Math.round((st.count / maxStatusCount) * 100);
              return (
                <div key={st.status} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-700 dark:text-slate-200">
                      {st.status}
                    </span>
                    <span className="font-bold text-slate-900 dark:text-white tabular-nums">
                      {st.count}
                    </span>
                  </div>
                  <div className="h-2.5 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${
                        FUNNEL_COLORS[st.status] || 'bg-indigo-500'
                      }`}
                      style={{ width: `${st.count > 0 ? Math.max(6, pct) : 0}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="lg:col-span-7 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                Evaluaciones Ejecutadas (últimos {days} días)
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                {evalsInWindow.total} evaluación(es) · {evalsInWindow.valid} válidas ·{' '}
                {evalsInWindow.discarded} descartadas en la ventana
              </p>
            </div>
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-700 dark:text-indigo-300">
              <span className="w-2.5 h-2.5 rounded-full bg-indigo-500" />
              Evaluaciones / día
            </span>
          </div>

          <EvaluationsLineChart series={data?.evaluations_timeseries || []} />
        </div>
      </div>

      {/* Fila 3: Causas de Descarte + Top 5 Proveedores Riesgosos */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-6 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-4">
          <div>
            <h2 className="text-sm font-bold text-slate-900 dark:text-white">
              Las 7 Causas Oficiales de Descarte
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Incidencias agregadas desde el historial cifrado de propuestas
            </p>
          </div>

          <div className="space-y-2.5">
            {(data?.discard_causes || []).map((cause) => {
              const meta = DISCARD_CAUSE_META[cause.code] || {};
              const pct = Math.round((cause.count / maxDiscardCount) * 100);
              return (
                <div key={cause.code} className="space-y-1">
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-medium text-slate-700 dark:text-slate-200 truncate">
                      {meta.icon ? `${meta.icon} ` : ''}
                      {cause.label}
                    </span>
                    <span className="font-bold text-slate-900 dark:text-white tabular-nums shrink-0">
                      {cause.count}
                    </span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${
                        cause.code === 'prompt_injection'
                          ? 'bg-rose-500 dark:bg-rose-400'
                          : cause.code === 'abusive_cost_or_terms'
                          ? 'bg-amber-500 dark:bg-amber-400'
                          : 'bg-indigo-500 dark:bg-indigo-400'
                      }`}
                      style={{ width: `${cause.count > 0 ? Math.max(5, pct) : 0}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="lg:col-span-6 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                Top 5 Proveedores con Alertas
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Reincidencia, manipulación IA, errores aritméticos y sobreprecio
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate?.('providers')}
              className="text-xs font-semibold text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
            >
              Directorio →
            </button>
          </div>

          {!(data?.top_risky_providers || []).length ? (
            <div className="py-10 text-center text-xs text-slate-500 dark:text-slate-400">
              <Building2 className="w-7 h-7 mx-auto mb-2 text-slate-400" />
              Sin proveedores con incidencias registradas.
            </div>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.top_risky_providers.map((prov) => (
                <div
                  key={prov.provider_id}
                  className="py-3 first:pt-0 last:pb-0 flex flex-wrap items-center justify-between gap-2"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900 dark:text-white truncate">
                        {cleanText(prov.name)}
                      </span>
                      {prov.rif && (
                        <span className="text-[11px] font-mono text-slate-500 dark:text-slate-400 shrink-0">
                          {prov.rif}
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 tabular-nums">
                      {prov.total_participations} part. ({prov.valid_participations} válidas ·{' '}
                      {prov.discarded_participations} descartadas)
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                    {prov.prompt_injection_incidents > 0 && (
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-rose-100 text-rose-800 border border-rose-200 dark:bg-rose-500/20 dark:text-rose-200 dark:border-rose-500/40 tabular-nums">
                        PI: {prov.prompt_injection_incidents}
                      </span>
                    )}
                    {prov.arithmetic_incidents > 0 && (
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-800 border border-amber-200 dark:bg-amber-500/20 dark:text-amber-200 dark:border-amber-500/30 tabular-nums">
                        Aritm.: {prov.arithmetic_incidents}
                      </span>
                    )}
                    {prov.overprice_incidents > 0 && (
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-orange-50 text-orange-800 border border-orange-200 dark:bg-orange-500/20 dark:text-orange-200 dark:border-orange-500/30 tabular-nums">
                        Sobreprecio: {prov.overprice_incidents}
                      </span>
                    )}
                    {prov.other_discard_incidents > 0 && (
                      <span className="px-2 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 text-slate-700 border border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700 tabular-nums">
                        Otros: {prov.other_discard_incidents}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Fila 4: TCO Recomendado vs Presupuesto + Actividad Bitácora & Integridad */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                TCO Recomendado vs. Presupuesto de Referencia
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Haz clic en un proceso evaluado para abrir su dictamen financiero completo
              </p>
            </div>
            <div className="flex items-center gap-3 text-[11px] font-semibold text-slate-600 dark:text-slate-300">
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 rounded-sm bg-slate-400 dark:bg-slate-500" />
                Presupuesto Ref.
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 rounded-sm bg-indigo-500 dark:bg-indigo-400" />
                TCO Recomendado
              </span>
            </div>
          </div>

          {!(data?.tco_vs_budget || []).length ? (
            <div className="py-10 text-center text-xs text-slate-500 dark:text-slate-400">
              <Award className="w-7 h-7 mx-auto mb-2 text-slate-400" />
              Aún no hay procesos evaluados con TCO recomendado o presupuesto registrado.
            </div>
          ) : (
            <div className="space-y-3">
              {data.tco_vs_budget.map((item) => {
                const effRate = safeNumber(item.bcv_rate_usd_ves, bcvRate);
                const budgetUsd = item.reference_budget_usd;
                const tcoUsd = item.recommended_tco_usd;
                const deltaUsd = item.delta_usd;
                const budgetW =
                  budgetUsd !== null ? Math.round((budgetUsd / maxTcoVal) * 100) : 0;
                const tcoW = tcoUsd !== null ? Math.round((tcoUsd / maxTcoVal) * 100) : 0;

                const formatAmount = (usdVal) =>
                  usdVal === null || usdVal === undefined
                    ? '—'
                    : formatMoney(usdVal, usdVal * effRate, currencyMode);

                return (
                  <div
                    key={item.project_id}
                    className="rounded-lg border border-slate-100 dark:border-slate-800 p-3 hover:border-indigo-300 dark:hover:border-indigo-500/40 transition"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-bold text-slate-900 dark:text-white truncate">
                            {cleanText(item.name)}
                          </span>
                          <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300 shrink-0">
                            {item.status}
                          </span>
                        </div>
                        {item.recommended_provider && (
                          <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                            Recomendado: {item.recommended_provider}
                          </div>
                        )}
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        {deltaUsd !== null && (
                          <span
                            className={`text-[11px] font-bold px-2 py-0.5 rounded-full tabular-nums ${
                              deltaUsd >= 0
                                ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'
                                : 'bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300'
                            }`}
                          >
                            {deltaUsd >= 0 ? 'Ahorro ' : 'Exceso '}
                            {formatUsd(Math.abs(deltaUsd))}
                            {item.savings_pct !== null ? ` (${Math.abs(item.savings_pct)}%)` : ''}
                          </span>
                        )}
                        {item.latest_evaluation_id && (
                          <button
                            type="button"
                            onClick={() => onOpenEvaluation?.(item.latest_evaluation_id)}
                            className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
                            title="Abrir dictamen completo"
                          >
                            <span>Abrir</span>
                            <ExternalLink className="w-3 h-3" />
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="space-y-1.5 text-[11px] tabular-nums">
                      {budgetUsd !== null && (
                        <div className="flex items-center gap-2">
                          <span className="w-24 text-slate-500 dark:text-slate-400 shrink-0">
                            Presupuesto
                          </span>
                          <div className="flex-1 h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                            <div
                              className="h-full rounded-full bg-slate-400 dark:bg-slate-500"
                              style={{ width: `${Math.max(4, budgetW)}%` }}
                            />
                          </div>
                          <span className="font-semibold text-slate-700 dark:text-slate-300 shrink-0">
                            {formatAmount(budgetUsd)}
                          </span>
                        </div>
                      )}
                      {tcoUsd !== null && (
                        <div className="flex items-center gap-2">
                          <span className="w-24 text-slate-500 dark:text-slate-400 shrink-0">
                            TCO Rec.
                          </span>
                          <div className="flex-1 h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                            <div
                              className={`h-full rounded-full ${
                                budgetUsd !== null && tcoUsd > budgetUsd
                                  ? 'bg-amber-500 dark:bg-amber-400'
                                  : 'bg-indigo-500 dark:bg-indigo-400'
                              }`}
                              style={{ width: `${Math.max(4, tcoW)}%` }}
                            />
                          </div>
                          <span className="font-bold text-slate-900 dark:text-white shrink-0">
                            {formatAmount(tcoUsd)}
                          </span>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Actividad Bitácora & Integridad */}
        <div className="lg:col-span-5 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                Bitácora SHA-256 & Integridad
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                {data?.chain_integrity?.total_entries ?? 0} registro(s) encadenados
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate?.('audit')}
              className="text-xs font-semibold text-indigo-600 hover:text-indigo-700 dark:text-indigo-400"
            >
              Ver bitácora →
            </button>
          </div>

          <div
            className={`rounded-lg border px-3.5 py-2.5 flex items-center justify-between gap-2 ${
              data?.chain_integrity?.chain_valid
                ? 'bg-emerald-50 border-emerald-200 text-emerald-900 dark:bg-emerald-950/30 dark:border-emerald-800 dark:text-emerald-200'
                : 'bg-rose-50 border-rose-200 text-rose-900 dark:bg-rose-950/40 dark:border-rose-800 dark:text-rose-200'
            }`}
          >
            <div className="flex items-center gap-2 min-w-0">
              {data?.chain_integrity?.chain_valid ? (
                <ShieldCheck className="w-4 h-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
              ) : (
                <AlertTriangle className="w-4 h-4 shrink-0 text-rose-600 dark:text-rose-400" />
              )}
              <span className="text-xs font-bold truncate">
                {data?.chain_integrity?.chain_valid
                  ? 'Cadena SHA-256 Íntegra'
                  : 'Alerta de Integridad en Cadena'}
              </span>
            </div>
            {data?.chain_integrity?.latest_hash && (
              <span className="text-[11px] font-mono opacity-80 shrink-0">
                #{data.chain_integrity.latest_hash.slice(0, 10)}
              </span>
            )}
          </div>

          <div>
            <div className="text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1">
              Eventos por día (últimos {days} días)
            </div>
            <AuditSparkline byDay={data?.audit_activity?.by_day || []} />
          </div>

          <div className="space-y-2">
            <div className="text-xs font-semibold text-slate-600 dark:text-slate-400">
              Actividad por rol RBAC
            </div>
            <div className="flex flex-wrap gap-1.5">
              {(data?.audit_activity?.by_role || []).map((r) => (
                <span
                  key={r.role}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-200 tabular-nums"
                >
                  <span>{ROLE_LABELS_ES[r.role] || r.role}</span>
                  <span className="font-bold text-indigo-600 dark:text-indigo-400">{r.count}</span>
                </span>
              ))}
            </div>
          </div>

          <div className="space-y-1.5">
            <div className="text-xs font-semibold text-slate-600 dark:text-slate-400">
              Acciones más frecuentes
            </div>
            <div className="space-y-1">
              {(data?.audit_activity?.top_actions || []).map((act) => (
                <div
                  key={act.action}
                  className="flex items-center justify-between text-xs py-1 border-b border-slate-100 dark:border-slate-800 last:border-b-0"
                >
                  <span className="font-mono text-slate-700 dark:text-slate-300 truncate">
                    {act.action}
                  </span>
                  <span className="font-bold text-slate-900 dark:text-white tabular-nums">
                    {act.count}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
