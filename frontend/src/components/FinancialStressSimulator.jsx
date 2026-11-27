import React, { useEffect, useMemo, useState } from 'react';
import { SlidersHorizontal, RotateCcw, Award, AlertTriangle } from 'lucide-react';
import { cleanText, formatUsd, formatVes, safeNumber } from '../utils/format';

export function FinancialStressSimulator({ validProposals = [], baseBcvRate = 50 }) {
  const [bcvDeltaPct, setBcvDeltaPct] = useState(0);
  const [freightContingencyPct, setFreightContingencyPct] = useState(0);
  const [applyIgtf, setApplyIgtf] = useState(false);

  useEffect(() => {
    setBcvDeltaPct(0);
    setFreightContingencyPct(0);
    setApplyIgtf(false);
  }, [baseBcvRate, validProposals]);

  const simulation = useMemo(() => {
    if (!validProposals.length) return null;

    const safeRate = Math.max(0.01, safeNumber(baseBcvRate, 50));
    const simRate = Math.max(1, safeRate * (1 + bcvDeltaPct / 100));
    const igtfFactor = applyIgtf ? 1.03 : 1.0;

    const rows = validProposals.map((row, idx) => {
      const baseTcoUsd = safeNumber(row.tco_usd, 0);
      const freightBase =
        safeNumber(row.shipping_freight_usd, 0) + safeNumber(row.hidden_surcharges_usd, 0);
      const freightExtra = freightBase * (freightContingencyPct / 100);
      const simUsd = (baseTcoUsd + freightExtra) * igtfFactor;
      const simVes = simUsd * simRate;
      return {
        proposal_id: row.proposal_id,
        provider_name: cleanText(row.provider_name, row.proposal_id),
        originalRank: idx + 1,
        baseTcoUsd,
        simUsd,
        simVes,
      };
    });

    const maxSimUsd = Math.max(1, ...rows.map((r) => r.simUsd));
    const lowestCostRow = [...rows].sort((a, b) => a.simUsd - b.simUsd)[0];
    const baseLowestRow = [...rows].sort((a, b) => a.baseTcoUsd - b.baseTcoUsd)[0];
    const winnerRow = rows[0];
    const isRobust =
      lowestCostRow.proposal_id === winnerRow.proposal_id ||
      lowestCostRow.proposal_id === baseLowestRow.proposal_id;

    return {
      simRate,
      rows,
      maxSimUsd,
      lowestCostRow,
      winnerRow,
      isRobust,
    };
  }, [validProposals, baseBcvRate, bcvDeltaPct, freightContingencyPct, applyIgtf]);

  if (!simulation || validProposals.length === 0) return null;

  const isModified = bcvDeltaPct !== 0 || freightContingencyPct !== 0 || applyIgtf;

  return (
    <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="w-9 h-9 rounded-lg bg-indigo-50 dark:bg-indigo-500/15 border border-indigo-200 dark:border-indigo-500/30 flex items-center justify-center text-indigo-600 dark:text-indigo-400">
            <SlidersHorizontal className="w-4 h-4" strokeWidth={1.75} />
          </span>
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">
              Simulador de Estrés Cambiario y Logístico («¿Qué pasa si...?»)
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Recálculo en vivo del Costo Total Real (TCO) frente a fluctuación BCV, contingencia de flete e IGTF
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {simulation.isRobust ? (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-emerald-50 text-emerald-900 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30">
              <Award className="w-3.5 h-3.5" />
              Ganador robusto ante variación cambiaria
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-amber-50 text-amber-900 border border-amber-200 dark:bg-amber-950/50 dark:text-amber-200 dark:border-amber-800">
              <AlertTriangle className="w-3.5 h-3.5" />
              Menor TCO cambia a {simulation.lowestCostRow.provider_name}
            </span>
          )}

          {isModified && (
            <button
              type="button"
              onClick={() => {
                setBcvDeltaPct(0);
                setFreightContingencyPct(0);
                setApplyIgtf(false);
              }}
              className="inline-flex items-center gap-1 h-8 px-2.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Restablecer
            </button>
          )}
        </div>
      </div>

      {/* Controles Interactivos */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 p-4 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
        <div className="space-y-2">
          <div className="flex items-center justify-between text-xs">
            <label htmlFor="sim-bcv-slider" className="font-semibold text-slate-700 dark:text-slate-300">
              Variación Tasa BCV
            </label>
            <span className="font-mono tabular-nums font-bold text-indigo-700 dark:text-indigo-300">
              {bcvDeltaPct >= 0 ? `+${bcvDeltaPct}%` : `${bcvDeltaPct}%`} · Bs. {simulation.simRate.toFixed(2)}
            </span>
          </div>
          <input
            id="sim-bcv-slider"
            type="range"
            min={-15}
            max={50}
            step={1}
            value={bcvDeltaPct}
            onChange={(e) => setBcvDeltaPct(Number(e.target.value))}
            className="w-full accent-indigo-600 cursor-pointer"
          />
          <div className="flex justify-between text-xs text-slate-500 font-mono tabular-nums">
            <span>-15%</span>
            <span>Base (0%)</span>
            <span>+50%</span>
          </div>
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between text-xs">
            <label htmlFor="sim-freight-slider" className="font-semibold text-slate-700 dark:text-slate-300">
              Contingencia Logística / Flete
            </label>
            <span className="font-mono tabular-nums font-bold text-amber-800 dark:text-amber-300">
              +{freightContingencyPct}%
            </span>
          </div>
          <input
            id="sim-freight-slider"
            type="range"
            min={0}
            max={30}
            step={1}
            value={freightContingencyPct}
            onChange={(e) => setFreightContingencyPct(Number(e.target.value))}
            className="w-full accent-indigo-600 cursor-pointer"
          />
          <div className="flex justify-between text-xs text-slate-500 font-mono tabular-nums">
            <span>0%</span>
            <span>+15%</span>
            <span>+30%</span>
          </div>
        </div>

        <div className="flex items-center justify-between gap-3 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg px-4 py-3">
          <div>
            <div className="text-xs font-bold text-slate-900 dark:text-white">
              IGTF 3 % en Divisas
            </div>
            <div className="text-xs text-slate-600 dark:text-slate-400">
              Simular impuesto a transacciones en USD
            </div>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={applyIgtf}
            aria-label="Simular IGTF 3% en divisas"
            onClick={() => setApplyIgtf((v) => !v)}
            className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors ${
              applyIgtf ? 'bg-indigo-600' : 'bg-slate-300 dark:bg-slate-700'
            }`}
          >
            <span
              className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow transition ${
                applyIgtf ? 'translate-x-5' : 'translate-x-0'
              }`}
            />
          </button>
        </div>
      </div>

      {/* Barras comparativas en vivo (60 FPS) */}
      <div className="space-y-3">
        {simulation.rows.map((r) => {
          const widthPct = Math.max(8, Math.round((r.simUsd / simulation.maxSimUsd) * 100));
          const isRank1 = r.originalRank === 1;
          const isLowest = r.proposal_id === simulation.lowestCostRow.proposal_id;
          return (
            <div key={r.proposal_id} className="space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2 min-w-0">
                  <span
                    className={`px-2 py-0.5 rounded font-mono font-bold ${
                      isRank1
                        ? 'bg-emerald-100 text-emerald-900 dark:bg-emerald-500/20 dark:text-emerald-200'
                        : 'bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-200'
                    }`}
                  >
                    #{r.originalRank}
                  </span>
                  <span className="font-bold text-slate-900 dark:text-white truncate">
                    {r.provider_name}
                  </span>
                  {isLowest && (
                    <span className="text-xs font-semibold text-emerald-800 dark:text-emerald-300">
                      · Menor TCO simulado
                    </span>
                  )}
                </div>
                <div className="ml-auto font-mono tabular-nums font-bold text-slate-900 dark:text-white text-right whitespace-nowrap">
                  {formatUsd(r.simUsd)}{' '}
                  <span className="text-slate-500 dark:text-slate-400 font-normal whitespace-nowrap">
                    ({formatVes(r.simVes)})
                  </span>
                </div>
              </div>
              <div className="h-3 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-150 ${
                    isRank1
                      ? 'bg-emerald-600 dark:bg-emerald-500'
                      : 'bg-indigo-600 dark:bg-indigo-500'
                  }`}
                  style={{ width: `${widthPct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
