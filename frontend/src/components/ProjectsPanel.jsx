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
  cleanText,
  formatDateTime,
  formatUsd,
  formatVes,
} from '../utils/format';

const STATUS_STYLE = {
  'En recepción':
    'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
  'En evaluación':
    'bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-500/30',
  'En revisión del comité':
    'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30',
  Adjudicado:
    'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30',
  Cerrado:
    'bg-violet-50 text-violet-700 border-violet-200 dark:bg-violet-500/15 dark:text-violet-300 dark:border-violet-500/30',
};

const STAGE_FILTERS = [
  'Todos',
  'En recepción',
  'En evaluación',
  'En revisión del comité',
  'Adjudicado',
  'Cerrado',
];

export function ProjectsPanel({ currentUser, onOpenEvaluation, onOpenLogin }) {
  const [projects, setProjects] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [stageFilter, setStageFilter] = useState('Todos');
  const [search, setSearch] = useState('');

  const load = async () => {
    if (!currentUser) {
      setProjects([]);
      setError('');
      setLoading(false);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const data = await listProjects();
      setProjects(data.projects || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [currentUser]);

  const handleTransition = async (projectId, status) => {
    setError('');
    try {
      await updateProjectStatus(projectId, { status });
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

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

  return (
    <section className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 space-y-5 shadow-sm dark:shadow-xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-blue-50 dark:bg-blue-500/15 border border-blue-200 dark:border-blue-500/30 flex items-center justify-center text-blue-600 dark:text-blue-400">
            <FolderKanban className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              Historial de Proyectos y Estados del Proceso
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Expedientes cifrados con trazabilidad completa desde recepción hasta cierre
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 text-xs px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 dark:border-slate-700 font-medium transition"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Actualizar
        </button>
      </div>

      {/* Filtros y Buscador */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[240px] max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Buscar proyecto, ubicación o ganador..."
            className="w-full pl-9 pr-3.5 py-2 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 text-xs sm:text-sm text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:border-blue-500"
          />
        </div>

        <div className="flex flex-wrap gap-1.5">
          {STAGE_FILTERS.map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStageFilter(st)}
              className={`text-xs px-2.5 py-1.5 rounded-xl border font-semibold transition ${
                stageFilter === st
                  ? 'bg-blue-600 text-white border-blue-600 shadow-sm'
                  : 'bg-slate-50 text-slate-700 border-slate-200 hover:border-slate-300 dark:bg-slate-950 dark:text-slate-300 dark:border-slate-800 dark:hover:border-slate-700'
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="text-xs text-rose-900 font-semibold dark:text-rose-200 bg-rose-50 dark:bg-rose-950/60 border border-rose-300 dark:border-rose-800 rounded-xl px-3.5 py-2.5">
          {error}
        </div>
      )}

      {!currentUser ? (
        <div className="rounded-xl border border-amber-300 dark:border-amber-700/60 bg-amber-50 dark:bg-amber-950/30 p-6 text-center space-y-3">
          <p className="text-sm font-medium text-amber-900 dark:text-amber-200">
            Inicia sesión con tu perfil institucional RBAC para consultar el historial cifrado de proyectos.
          </p>
          {onOpenLogin && (
            <button
              type="button"
              onClick={onOpenLogin}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold transition"
            >
              Iniciar Sesión RBAC
            </button>
          )}
        </div>
      ) : loading ? (
        <p className="text-sm text-slate-500 dark:text-slate-400">Cargando proyectos...</p>
      ) : filteredProjects.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-sm text-slate-500 dark:text-slate-400">
          {projects.length === 0
            ? 'No hay proyectos registrados todavía. Ejecuta una evaluación para iniciar el historial.'
            : 'Ningún proyecto coincide con los filtros seleccionados.'}
        </div>
      ) : (
        <div className="space-y-3">
          {filteredProjects.map((p) => {
            const latestEvalId =
              p.latest_evaluation_id || p.evaluation_ids?.[p.evaluation_ids.length - 1];
            const badge =
              STATUS_STYLE[p.status] ||
              'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700';
            const hasWinner = cleanText(p.recommended_provider);

            return (
              <div
                key={p.project_id}
                className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-2xl bg-slate-50/70 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 hover:border-blue-300 dark:hover:border-blue-500/40 transition"
              >
                <div className="space-y-1.5 min-w-0">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <span className="font-bold text-slate-900 dark:text-white">
                      {cleanText(p.name, 'Proyecto sin título')}
                    </span>
                    <span
                      className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${badge}`}
                    >
                      {cleanText(p.status, 'En recepción')}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="w-3.5 h-3.5" />
                      {cleanText(p.location, 'Ubicación institucional')}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <Calendar className="w-3.5 h-3.5" />
                      {formatDateTime(p.created_at)}
                    </span>
                    <span>
                      <strong className="text-slate-700 dark:text-slate-200">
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
                    <div className="inline-flex flex-wrap items-center gap-2 text-xs bg-emerald-50 dark:bg-emerald-500/10 border border-emerald-200 dark:border-emerald-500/30 text-emerald-800 dark:text-emerald-200 px-2.5 py-1 rounded-lg">
                      <Award className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
                      <span>
                        Ganador provisional: <strong>{hasWinner}</strong>
                      </span>
                      {p.recommended_tco_usd != null && (
                        <span className="font-mono font-bold">
                          · TCO {formatUsd(p.recommended_tco_usd)}
                          {p.recommended_tco_ves != null &&
                            ` (${formatVes(p.recommended_tco_ves)})`}
                        </span>
                      )}
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {latestEvalId && (
                    <button
                      type="button"
                      onClick={() => onOpenEvaluation(latestEvalId)}
                      className="inline-flex items-center gap-1.5 text-xs px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 dark:hover:bg-blue-500 text-white font-semibold shadow-sm transition"
                    >
                      <ExternalLink className="w-3.5 h-3.5" />
                      Abrir Expediente Completo
                    </button>
                  )}
                  {currentUser?.role === 'aprobador' &&
                    p.status === 'En revisión del comité' && (
                      <button
                        type="button"
                        onClick={() => handleTransition(p.project_id, 'Adjudicado')}
                        className="inline-flex items-center gap-1.5 text-xs px-3 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-semibold transition"
                      >
                        <CheckCircle className="w-3.5 h-3.5" />
                        Adjudicar
                      </button>
                    )}
                  {currentUser?.role === 'aprobador' && p.status === 'Adjudicado' && (
                    <button
                      type="button"
                      onClick={() => handleTransition(p.project_id, 'Cerrado')}
                      className="inline-flex items-center gap-1.5 text-xs px-3 py-2 rounded-xl bg-violet-600 hover:bg-violet-700 text-white font-semibold transition"
                    >
                      <Lock className="w-3.5 h-3.5" />
                      Cerrar Proceso
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
