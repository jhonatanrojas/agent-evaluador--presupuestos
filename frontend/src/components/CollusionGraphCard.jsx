import React from 'react';
import { Network, ShieldAlert, CheckCircle2, Search } from 'lucide-react';
import { cleanText } from '../utils/format';

export function CollusionGraphCard({ collusion, onInspectProposal }) {
  if (!collusion) return null;

  const nodes = collusion.nodes || [];
  const edges = collusion.edges || [];
  const findings = collusion.findings || [];
  const hasRisk = findings.length > 0;

  // Posicionar nodos en círculo dentro del SVG (440 x 240)
  const cx = 220;
  const cy = 115;
  const rx = 148;
  const ry = 76;
  const posById = {};
  nodes.forEach((n, idx) => {
    const angle = (2 * Math.PI * idx) / Math.max(1, nodes.length) - Math.PI / 2;
    posById[n.id] = {
      x: cx + rx * Math.cos(angle),
      y: cy + ry * Math.sin(angle),
    };
  });

  return (
    <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span
            className={`w-9 h-9 rounded-lg border flex items-center justify-center ${
              hasRisk
                ? 'bg-rose-50 border-rose-200 text-rose-700 dark:bg-rose-950/50 dark:border-rose-800 dark:text-rose-300'
                : 'bg-emerald-50 border-emerald-200 text-emerald-700 dark:bg-emerald-500/15 dark:border-emerald-500/30 dark:text-emerald-300'
            }`}
          >
            <Network className="w-4 h-4" strokeWidth={1.75} />
          </span>
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Detector de Colusión y Metadatos Cruzados (Anti-Fraude)
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {cleanText(collusion.summary)}
            </p>
          </div>
        </div>

        <span
          className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold border ${
            hasRisk
              ? 'bg-rose-50 text-rose-900 border-rose-200 dark:bg-rose-950/60 dark:text-rose-100 dark:border-rose-800'
              : 'bg-emerald-50 text-emerald-900 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30'
          }`}
        >
          {hasRisk ? (
            <>
              <ShieldAlert className="w-3.5 h-3.5" />
              {findings.length} vínculo(s) detectado(s)
            </>
          ) : (
            <>
              <CheckCircle2 className="w-3.5 h-3.5" />
              Oferentes independientes
            </>
          )}
        </span>
      </div>

      {nodes.length >= 2 && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-center">
          {/* Grafo SVG de vínculos */}
          <div className="lg:col-span-6 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 p-3">
            <svg viewBox="0 0 440 240" className="w-full h-56" role="img" aria-label="Grafo de metadatos entre proveedores">
              {edges.map((ed, i) => {
                const a = posById[ed.source];
                const b = posById[ed.target];
                if (!a || !b) return null;
                const dx = b.x - a.x;
                const dy = b.y - a.y;
                const len = Math.hypot(dx, dy) || 1;
                const offset = ((i % 3) - 1) * 14;
                const mx = (a.x + b.x) / 2 + (-dy / len) * offset;
                const my = (a.y + b.y) / 2 + (dx / len) * offset;
                const edgeText = cleanText(ed.label, 'Vínculo').slice(0, 16);
                return (
                  <g key={i}>
                    <line
                      x1={a.x}
                      y1={a.y}
                      x2={b.x}
                      y2={b.y}
                      stroke={ed.severity === 'high' ? '#e11d48' : '#d97706'}
                      strokeWidth="2"
                      strokeDasharray="4 3"
                    />
                    <rect
                      x={mx - 46}
                      y={my - 8}
                      width="92"
                      height="16"
                      rx="4"
                      className="fill-white stroke-slate-300 dark:fill-slate-900 dark:stroke-slate-700"
                      strokeWidth="1"
                    />
                    <text
                      x={mx}
                      y={my + 2.5}
                      textAnchor="middle"
                      fontSize="7"
                      fontWeight="bold"
                      className="fill-slate-900 dark:fill-slate-100"
                    >
                      {edgeText}
                    </text>
                  </g>
                );
              })}

              {nodes.map((n) => {
                const pos = posById[n.id];
                if (!pos) return null;
                return (
                  <g key={n.id}>
                    <circle
                      cx={pos.x}
                      cy={pos.y}
                      r="14"
                      fill={n.flagged ? '#ffe4e6' : '#ecfdf5'}
                      stroke={n.flagged ? '#e11d48' : '#059669'}
                      strokeWidth="2"
                    />
                    <text
                      x={pos.x}
                      y={pos.y + 3}
                      textAnchor="middle"
                      fontSize="7.5"
                      fontWeight="bold"
                      fill={n.flagged ? '#9f1239' : '#065f46'}
                    >
                      {cleanText(n.format, 'DOC').toUpperCase()}
                    </text>
                    <text
                      x={pos.x}
                      y={pos.y + 24}
                      textAnchor="middle"
                      fontSize="8"
                      fontWeight="600"
                      className="fill-slate-800 dark:fill-slate-200"
                    >
                      {cleanText(n.label, n.id).slice(0, 18)}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>

          {/* Hallazgos o matriz limpia */}
          <div className="lg:col-span-6 space-y-2.5">
            {findings.length === 0 ? (
              <div className="rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 p-4 text-xs text-slate-700 dark:text-slate-300 space-y-2">
                <p className="font-semibold text-slate-900 dark:text-white">
                  Cruce automático completado sobre {nodes.length} archivos:
                </p>
                <ul className="space-y-1 text-slate-600 dark:text-slate-400">
                  <li>• Sin autores internos ni fechas de creación simultáneas compartidas.</li>
                  <li>• Sin teléfonos, correos ni RIF repetidos entre competidores.</li>
                  <li>• Sin escalonamiento artificial (+5% / +10% / +15%) de precios.</li>
                </ul>
              </div>
            ) : (
              findings.map((f, idx) => (
                <div
                  key={idx}
                  className={`rounded-xl p-3.5 border text-xs space-y-2 ${
                    f.severity === 'high'
                      ? 'bg-rose-50 border-rose-200 text-rose-900 dark:bg-rose-950/50 dark:border-rose-800 dark:text-rose-100'
                      : 'bg-amber-50 border-amber-200 text-amber-900 dark:bg-amber-950/50 dark:border-amber-800 dark:text-amber-100'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 font-bold">
                    <span>{cleanText(f.signal, 'Señal de alerta')}</span>
                    <span className="uppercase">{f.severity === 'high' ? 'Riesgo Alto' : 'Riesgo Medio'}</span>
                  </div>
                  <p className="leading-relaxed">{cleanText(f.detail)}</p>
                  <div className="flex flex-wrap gap-2 pt-1">
                    {(f.proposals || []).map((pid) => (
                      <button
                        key={pid}
                        type="button"
                        onClick={() => onInspectProposal?.(pid)}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded bg-white dark:bg-slate-900 border border-rose-300 dark:border-rose-700 font-mono font-semibold hover:underline"
                      >
                        <Search className="w-3 h-3" />
                        {pid}
                      </button>
                    ))}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </section>
  );
}
