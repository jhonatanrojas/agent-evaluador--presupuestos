import React from 'react';
import { Activity, ShieldAlert, CheckCircle2, AlertTriangle, Terminal } from 'lucide-react';

const STAGE_LABELS = {
  init: 'BÓVEDA',
  project: 'PROYECTO',
  ingest: 'INGESTA',
  shield: 'ESCUDO IA',
  market: 'MERCADO',
  financial: 'TCO BCV',
  audit: 'AUDITORÍA',
  ranking: 'RANKING',
  complete: 'LISTO',
  error: 'ERROR',
};

export function AgentTracePanel({ events, progress, isRunning }) {
  if (!events.length && !isRunning) return null;

  return (
    <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4 shadow-xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <Activity
            className={`w-5 h-5 ${
              isRunning ? 'text-blue-400 animate-pulse' : 'text-emerald-400'
            }`}
          />
          <h2 className="text-base font-semibold text-white">
            Trazabilidad Agéntica en Vivo (SSE)
          </h2>
        </div>
        <span className="text-xs font-mono text-slate-300">{progress}% completado</span>
      </div>

      <div className="w-full h-2 rounded-full bg-slate-950 overflow-hidden border border-slate-800">
        <div
          className="h-full bg-gradient-to-r from-blue-500 to-emerald-400 transition-all duration-300"
          style={{ width: `${Math.min(100, Math.max(5, progress))}%` }}
        />
      </div>

      <div className="bg-slate-950 border border-slate-800 rounded-xl p-4 max-h-72 overflow-y-auto space-y-2 font-mono text-xs">
        {events.map((ev) => {
          const isAlert = ev.level === 'alert';
          const isWarning = ev.level === 'warning';
          const isSuccess = ev.level === 'success';
          return (
            <div
              key={ev.seq}
              className={`flex items-start gap-2.5 px-3 py-2 rounded-lg border ${
                isAlert
                  ? 'bg-rose-500/10 border-rose-500/40 text-rose-200'
                  : isWarning
                  ? 'bg-amber-500/10 border-amber-500/30 text-amber-200'
                  : isSuccess
                  ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
                  : 'bg-slate-900/80 border-slate-800 text-slate-300'
              }`}
            >
              {isAlert ? (
                <ShieldAlert className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
              ) : isWarning ? (
                <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
              ) : isSuccess ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              ) : (
                <Terminal className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
              )}
              <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] font-bold text-slate-200 shrink-0">
                {STAGE_LABELS[ev.stage] || ev.stage?.toUpperCase()}
              </span>
              <span className="flex-1 leading-relaxed">{ev.message}</span>
              <span className="text-[10px] text-slate-500 shrink-0">
                {ev.timestamp?.slice(11, 19)}
              </span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
