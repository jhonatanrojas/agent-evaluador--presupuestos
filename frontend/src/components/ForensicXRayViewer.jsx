import React, { useEffect, useState } from 'react';
import {
  ScanSearch,
  ShieldAlert,
  Zap,
  Calculator,
  ChevronLeft,
  ChevronRight,
  Eye,
  EyeOff,
} from 'lucide-react';
import { fetchProposalPreviewBlobUrl, fetchProposalXray } from '../api';
import { cleanText } from '../utils/format';

export function ForensicXRayViewer({ evaluationId, proposal }) {
  const [xrayActive, setXrayActive] = useState(false);
  const [page, setPage] = useState(1);
  const [xrayData, setXrayData] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const proposalId = proposal?.proposal_id;

  useEffect(() => {
    setPage(1);
    setXrayData(null);
    setErrorMsg('');
  }, [proposalId, evaluationId]);

  useEffect(() => {
    if (!evaluationId || !proposalId) return undefined;
    let active = true;
    let objectUrl = '';

    const load = async () => {
      setLoading(true);
      setErrorMsg('');
      try {
        const meta = await fetchProposalXray(evaluationId, proposalId, page);
        if (!active) return;
        setXrayData(meta);
        if (meta.preview_available) {
          objectUrl = await fetchProposalPreviewBlobUrl(evaluationId, proposalId, page);
          if (!active) {
            window.URL.revokeObjectURL(objectUrl);
            return;
          }
          setPreviewUrl(objectUrl);
        } else {
          setPreviewUrl('');
        }
      } catch (err) {
        if (active) setErrorMsg(err.message || 'Vista previa no disponible');
      } finally {
        if (active) setLoading(false);
      }
    };

    load();
    return () => {
      active = false;
      if (objectUrl) window.URL.revokeObjectURL(objectUrl);
    };
  }, [evaluationId, proposalId, page]);

  if (!evaluationId || !proposalId) return null;

  const overlays = xrayData?.overlays || {
    injections: [],
    conflicts: [],
    links: [],
    arithmetic: [],
  };
  const totalLayers =
    overlays.injections.length + overlays.conflicts.length + overlays.arithmetic.length;

  return (
    <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="w-8 h-8 rounded-lg bg-indigo-50 dark:bg-indigo-500/15 border border-indigo-200 dark:border-indigo-500/30 flex items-center justify-center text-indigo-600 dark:text-indigo-400">
            <ScanSearch className="w-4 h-4" strokeWidth={1.75} />
          </span>
          <div>
            <div className="text-sm font-bold text-slate-900 dark:text-white">
              Visor Documental Original & Rayos X Forense
            </div>
            <div className="text-xs text-slate-600 dark:text-slate-400">
              {xrayData?.preview_available
                ? totalLayers > 0
                  ? `${totalLayers} capa(s) forense(s) localizada(s) en el documento`
                  : 'Documento limpio sin capas ocultas ni choques físicos'
                : 'Formato tabular (.xlsx): inspección basada en celdas y XML'}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {xrayData?.page_count > 1 && (
            <div className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 h-9 text-xs font-semibold">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                aria-label="Página anterior"
                className="p-1 disabled:opacity-40"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <span className="font-mono tabular-nums px-1">
                {page}/{xrayData.page_count}
              </span>
              <button
                type="button"
                disabled={page >= xrayData.page_count}
                onClick={() => setPage((p) => Math.min(xrayData.page_count, p + 1))}
                aria-label="Página siguiente"
                className="p-1 disabled:opacity-40"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          )}

          <button
            type="button"
            disabled={xrayData && !xrayData.preview_available}
            onClick={() => setXrayActive((v) => !v)}
            aria-pressed={xrayActive}
            className={`inline-flex items-center gap-2 h-9 px-3.5 rounded-lg text-xs font-bold transition shadow-sm disabled:opacity-50 disabled:cursor-not-allowed ${
              xrayActive
                ? 'bg-rose-600 hover:bg-rose-700 text-white'
                : 'bg-indigo-600 hover:bg-indigo-700 text-white'
            }`}
          >
            {xrayActive ? (
              <>
                <EyeOff className="w-4 h-4" />
                <span>Ocultar Rayos X Forense</span>
              </>
            ) : (
              <>
                <Eye className="w-4 h-4" />
                <span>Activar Rayos X Forense</span>
              </>
            )}
          </button>
        </div>
      </div>

      {loading ? (
        <div className="h-64 rounded-xl bg-slate-200/70 dark:bg-slate-800/60 animate-pulse" />
      ) : errorMsg ? (
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 text-xs text-slate-600 dark:text-slate-400">
          {errorMsg}
        </div>
      ) : previewUrl ? (
        <div className="space-y-3">
          <div className="relative rounded-xl border border-slate-300 dark:border-slate-700 bg-white select-none">
            <img
              src={previewUrl}
              alt={`Documento original ${proposal.filename || proposalId}`}
              className={`w-full h-auto block rounded-xl transition duration-300 ${
                xrayActive ? 'brightness-75 contrast-125' : ''
              }`}
            />

            {xrayActive && (
              <div className="absolute inset-0 pointer-events-none">
                {/* Líneas SVG de Choque Técnico (CPU <-> Placa <-> RAM) */}
                {overlays.links.length > 0 && (
                  <svg
                    viewBox="0 0 100 100"
                    preserveAspectRatio="none"
                    className="absolute inset-0 w-full h-full"
                  >
                    {overlays.links.map((ln, i) => (
                      <g key={i}>
                        <line
                          x1={ln.x1}
                          y1={ln.y1}
                          x2={ln.x2}
                          y2={ln.y2}
                          stroke="#f59e0b"
                          strokeWidth="0.65"
                          strokeDasharray="1.8 1.2"
                        />
                        <circle cx={ln.x1} cy={ln.y1} r="1.1" fill="#e11d48" />
                        <circle cx={ln.x2} cy={ln.y2} r="1.1" fill="#e11d48" />
                      </g>
                    ))}
                  </svg>
                )}

                {/* Cajas de Prompt Injection Oculto */}
                {overlays.injections.map((inj) => {
                  const tagY = inj.rect.y < 10 ? 'top-full mt-1' : '-top-7';
                  const tagX = inj.rect.x > 60 ? 'right-0' : 'left-0';
                  return (
                    <div
                      key={inj.id}
                      style={{
                        left: `${inj.rect.x}%`,
                        top: `${inj.rect.y}%`,
                        width: `${inj.rect.w}%`,
                        height: `${inj.rect.h}%`,
                      }}
                      className="absolute border-2 border-rose-600 bg-rose-600/20 rounded-md shadow-lg"
                    >
                      <div
                        className={`absolute ${tagY} ${tagX} max-w-md px-2 py-0.5 rounded bg-rose-700 text-white text-xs font-bold shadow whitespace-nowrap flex items-center gap-1`}
                      >
                        <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
                        <span>{cleanText(inj.label, 'Prompt Injection')}</span>
                      </div>
                      <div className="p-1.5 text-xs font-mono font-bold text-white bg-rose-900/95 rounded m-0.5 line-clamp-2 overflow-hidden max-h-full">
                        {cleanText(inj.snippet)}
                      </div>
                    </div>
                  );
                })}

                {/* Cajas de Conflicto Hardware / Eléctrico (Ámbar/Rojo) */}
                {overlays.conflicts.map((conf) => {
                  const tagY = conf.rect.y < 10 ? 'top-full mt-1' : '-top-6';
                  const tagX = conf.rect.x > 60 ? 'right-0' : 'left-0';
                  return (
                    <div
                      key={conf.id}
                      style={{
                        left: `${conf.rect.x}%`,
                        top: `${conf.rect.y}%`,
                        width: `${conf.rect.w}%`,
                        height: `${conf.rect.h}%`,
                      }}
                      className="absolute border-2 border-amber-500 bg-amber-500/25 rounded shadow"
                    >
                      <span
                        className={`absolute ${tagY} ${tagX} px-1.5 py-0.5 rounded bg-amber-800 text-white text-xs font-bold whitespace-nowrap inline-flex items-center gap-1 shadow`}
                      >
                        <Zap className="w-3 h-3" />
                        {cleanText(conf.label, 'Conflicto técnico')}
                      </span>
                    </div>
                  );
                })}

                {/* Cajas de Error Aritmético */}
                {overlays.arithmetic.map((ar) => {
                  const tagY = ar.rect.y < 10 ? 'top-full mt-1' : '-top-6';
                  const tagX = ar.rect.x > 60 ? 'right-0' : 'left-0';
                  return (
                    <div
                      key={ar.id}
                      style={{
                        left: `${ar.rect.x}%`,
                        top: `${ar.rect.y}%`,
                        width: `${ar.rect.w}%`,
                        height: `${ar.rect.h}%`,
                      }}
                      className="absolute border-2 border-rose-500 bg-rose-500/20 rounded"
                    >
                      <span
                        className={`absolute ${tagY} ${tagX} px-1.5 py-0.5 rounded bg-rose-700 text-white text-xs font-bold whitespace-nowrap inline-flex items-center gap-1 shadow`}
                      >
                        <Calculator className="w-3 h-3" />
                        {cleanText(ar.label, 'Error aritmético')}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {xrayActive && (
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-rose-50 border border-rose-200 text-rose-900 dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-100 font-semibold">
                <span className="w-2.5 h-2.5 rounded-full bg-rose-600 animate-pulse" />
                Capa oculta Prompt Injection ({overlays.injections.length})
              </span>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-amber-50 border border-amber-200 text-amber-900 dark:bg-amber-950/50 dark:border-amber-800 dark:text-amber-100 font-semibold">
                <Zap className="w-3.5 h-3.5 text-amber-600" />
                Choque Técnico / Capacidad ({overlays.conflicts.length})
              </span>
              {overlays.arithmetic.length > 0 && (
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-rose-50 border border-rose-200 text-rose-900 dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-100 font-semibold">
                  <Calculator className="w-3.5 h-3.5" />
                  Descuadre aritmético ({overlays.arithmetic.length})
                </span>
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 p-4 text-xs text-slate-600 dark:text-slate-400">
          {xrayActive && totalLayers > 0
            ? 'Hallazgos forenses resaltados en la matriz matemática y caja de seguridad inferior.'
            : 'Este archivo es una hoja de cálculo (.xlsx); revisa el desglose línea por línea debajo.'}
        </div>
      )}
    </section>
  );
}
