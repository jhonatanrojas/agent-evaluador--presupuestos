import React, { useEffect, useMemo, useState } from 'react';
import {
  FolderKanban,
  ExternalLink,
  CheckCircle,
  Lock,
  Search,
  RefreshCw,
  Award,
  MapPin,
  Calendar,
} from 'lucide-react';
import { listProjects, updateProjectStatus } from '../api';
import {
  PROCESS_STATUS_STYLE,
  cleanText,
  formatDateTime,
  formatUsd,
  formatVes,
} from '../utils/format';
import { StatusConfirmationModal } from './StatusConfirmationModal';

const STAGE_FILTERS = [
  'Todos',
  'En recepción',
  'En evaluación',
  'En revisión del comité',
  'Adjudicado',
  'Cerrado',
];

export function ProjectsPanel({ currentUser, onOpenEvaluation, onToast, onProjectsLoaded }) {
  const [projects, setProjects] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [stageFilter, setStageFilter] = useState('Todos');
  const [search, setSearch] = useState('');
  const [openingEvalId, setOpeningEvalId] = useState('');

  const [confirmTarget, setConfirmTarget] = useState(null);
  const [transitioning, setTransitioning] = useState(false);

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await listProjects();
      const list = data.projects || [];
      setProjects(list);
      onProjectsLoaded?.(list);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (currentUser) load();
  }, [currentUser]);

  const handleConfirmTransition = async (payload) => {
    if (!confirmTarget) return;
    setTransitioning(true);
    setError('');
    try {
      const updated = await updateProjectStatus(confirmTarget.project.project_id, payload);
      setConfirmTarget(null);
      onToast?.(`Proceso actualizado a «${updated.status}».`, 'success');
      await load();
    } catch (err) {
      setError(err.message);
      onToast?.(err.message, 'error');
    } finally {
      setTransitioning(false);
    }
  };

  const modalValidProposals = useMemo(() => {
    if (!confirmTarget?.project?.recommended_provider) return [];
    const p = confirmTarget.project;
    return [
      {
        proposal_id: p.adjudicated_proposal_id || p.recommended_proposal_id || null,
        provider_name: p.recommended_provider,
        tco_usd: p.recommended_tco_usd || 0,
        tco_ves: p.recommended_tco_ves || 0,
      },
    ];
  }, [confirmTarget]);

  const filteredProjects = useMemo(() => {
    const q = search.trim().toLowerCase();
    return projects.filter((p) => {
      if (stageFilter !== 'Todos' && p.status !== stageFilter) return false;
      if (!q) return true;
      return (
        cleanText(p.name).toLowerCase().includes(q) ||
        cleanText(p.location).toLowerCase().includes(q) ||
        cleanText(p.recommended_provider).toLowerCase().includes(q)
      );
    });
  }, [projects, stageFilter, search]);

  const isAuditor = currentUser?.role === 'auditor';

  return (
    <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-indigo-50 dark:bg-indigo-500/15 border border-indigo-200 dark:border-indigo-500/30 flex items-center justify-center text-indigo-600 dark:text-indigo-400">
            <FolderKanban className="w-5 h-5" strokeWidth={1.75} />
          </div>
          <div>
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">
              Procesos y Expedientes
            </h1>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Expedientes cifrados AES-256-GCM con trazabilidad desde recepción hasta cierre
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg bg-white hover:bg-slate-50 text-slate-700 border border-slate-300 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 dark:border-slate-700 text-xs font-semibold transition"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Actualizar</span>
        </button>
      </div>

      {/* Filtros y Buscador */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[240px] max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <label htmlFor="projects-search" className="sr-only">
            Buscar procesos
          </label>
          <input
            id="projects-search"
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Buscar proceso, ubicación o ganador..."
            className="w-full h-10 pl-9 pr-3.5 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 text-sm text-slate-900 dark:text-white placeholder:text-slate-400"
          />
        </div>

        <div className="flex flex-wrap gap-1.5">
          {STAGE_FILTERS.map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStageFilter(st)}
              className={`h-9 text-xs px-3 rounded-lg border font-semibold transition ${
                stageFilter === st
                  ? 'bg-indigo-600 text-white border-indigo-600 shadow-sm'
                  : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50 dark:bg-slate-950 dark:text-slate-300 dark:border-slate-800 dark:hover:bg-slate-800'
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="text-xs text-rose-900 font-semibold dark:text-rose-100 bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 rounded-lg px-3.5 py-2.5">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-3" aria-busy="true">
          {[1, 2, 3].map((idx) => (
            <div
              key={idx}
              className="h-24 rounded-xl bg-slate-100 dark:bg-slate-800/60 animate-pulse border border-slate-200 dark:border-slate-800"
            />
          ))}
        </div>
      ) : filteredProjects.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-sm text-slate-600 dark:text-slate-400 space-y-3">
          <p>
            {projects.length === 0
              ? 'No hay procesos registrados todavía. Inicia una Nueva Evaluación para crear el primer expediente.'
              : 'Ningún proceso coincide con los filtros seleccionados.'}
          </p>
          {projects.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setSearch('');
                setStageFilter('Todos');
              }}
              className="h-9 px-3.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700 transition"
            >
              Limpiar filtros
            </button>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {filteredProjects.map((p) => {
            const latestEvalId =
              p.latest_evaluation_id || p.evaluation_ids?.[p.evaluation_ids.length - 1];
            const badge =
              PROCESS_STATUS_STYLE[p.status] || PROCESS_STATUS_STYLE['En recepción'];
            const hasWinner = cleanText(p.recommended_provider);

            return (
              <div
                key={p.project_id}
                className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-xl bg-slate-50/70 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 hover:border-indigo-300 dark:hover:border-indigo-500/40 transition"
              >
                <div className="space-y-1.5 flex-1 min-w-[260px]">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <span className="font-bold text-base text-slate-900 dark:text-white break-words">
                      {cleanText(p.name, 'Proceso sin título')}
                    </span>
                    <span className={`text-xs font-semibold px-2.5 py-0.5 rounded-full border ${badge}`}>
                      {cleanText(p.status, 'En recepción')}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600 dark:text-slate-400">
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="w-3.5 h-3.5" />
                      {cleanText(p.location, 'Ubicación institucional')}
                    </span>
                    <span className="inline-flex items-center gap-1 font-mono tabular-nums">
                      <Calendar className="w-3.5 h-3.5" />
                      {formatDateTime(p.created_at)}
                    </span>
                    <span className="tabular-nums">
                      <strong className="text-slate-900 dark:text-slate-100">
                        {p.proposals_count || 0}
                      </strong>{' '}
                      oferta(s)
                      {typeof p.valid_count === 'number' && (
                        <>
                          {' '}
                          ({p.valid_count} vál. / {p.discarded_count ?? 0} desc.)
                        </>
                      )}
                    </span>
                  </div>

                  {hasWinner && (
                    <div className="inline-flex flex-wrap items-center gap-2 text-xs bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 text-emerald-900 dark:text-emerald-100 px-3 py-1 rounded-lg">
                      <Award className="w-3.5 h-3.5 text-emerald-700 dark:text-emerald-300 shrink-0" />
                      <span>
                        Recomendada: <strong>{hasWinner}</strong>
                      </span>
                      {p.recommended_tco_usd != null && (
                        <span className="font-mono tabular-nums font-bold">
                          · TCO {formatUsd(p.recommended_tco_usd)}
                          {p.recommended_tco_ves != null && ` (${formatVes(p.recommended_tco_ves)})`}
                        </span>
                      )}
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {latestEvalId && (
                    <button
                      type="button"
                      disabled={openingEvalId === latestEvalId}
                      onClick={async () => {
                        setOpeningEvalId(latestEvalId);
                        try {
                          await onOpenEvaluation(latestEvalId);
                        } finally {
                          setOpeningEvalId('');
                        }
                      }}
                      className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-sm transition disabled:opacity-60"
                    >
                      <ExternalLink className="w-3.5 h-3.5" />
                      <span>{openingEvalId === latestEvalId ? 'Abriendo...' : 'Abrir Expediente'}</span>
                    </button>
                  )}

                  {isAuditor && (
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 dark:text-slate-400 px-2 py-1">
                      <Lock className="w-3.5 h-3.5" /> Solo lectura
                    </span>
                  )}

                  {!isAuditor &&
                    currentUser?.role === 'aprobador' &&
                    p.status === 'En revisión del comité' && (
                      <button
                        type="button"
                        onClick={() => setConfirmTarget({ project: p, targetStatus: 'Adjudicado' })}
                        className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold transition"
                      >
                        <CheckCircle className="w-3.5 h-3.5" />
                        Adjudicar
                      </button>
                    )}

                  {!isAuditor &&
                    currentUser?.role === 'aprobador' &&
                    p.status === 'Adjudicado' && (
                      <button
                        type="button"
                        onClick={() => setConfirmTarget({ project: p, targetStatus: 'Cerrado' })}
                        className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg border border-slate-300 dark:border-slate-700 bg-white hover:bg-slate-50 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-100 text-xs font-semibold transition"
                      >
                        <Lock className="w-3.5 h-3.5" />
                        Cerrar
                      </button>
                    )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      <StatusConfirmationModal
        isOpen={Boolean(confirmTarget)}
        targetStatus={confirmTarget?.targetStatus || ''}
        projectName={confirmTarget?.project?.name || ''}
        validProposals={modalValidProposals}
        defaultProposalId={
          confirmTarget?.project?.adjudicated_proposal_id ||
          confirmTarget?.project?.recommended_proposal_id ||
          ''
        }
        bcvRate={confirmTarget?.project?.bcv_rate_usd_ves || 50}
        loading={transitioning}
        onConfirm={handleConfirmTransition}
        onClose={() => setConfirmTarget(null)}
      />
    </section>
  );
}
