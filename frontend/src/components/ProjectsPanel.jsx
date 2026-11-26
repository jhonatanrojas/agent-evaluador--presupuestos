import React, { useEffect, useState } from 'react';
import { FolderKanban, ExternalLink, CheckCircle, Lock } from 'lucide-react';
import { listProjects, updateProjectStatus } from '../api';

const STATUS_STYLE = {
  'En recepción': 'bg-slate-800 text-slate-300 border-slate-700',
  'En evaluación': 'bg-blue-500/15 text-blue-300 border-blue-500/30',
  'En revisión del comité': 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  Adjudicado: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  Cerrado: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
};

export function ProjectsPanel({ currentUser, onOpenEvaluation }) {
  const [projects, setProjects] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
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
  }, []);

  const handleTransition = async (projectId, status) => {
    setError('');
    try {
      await updateProjectStatus(projectId, { status });
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4 shadow-xl">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <FolderKanban className="w-5 h-5 text-blue-400" />
          <h2 className="text-lg font-semibold text-white">
            Historial de Proyectos y Estados del Proceso
          </h2>
        </div>
        <button
          type="button"
          onClick={load}
          className="text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
        >
          Actualizar
        </button>
      </div>

      {error && (
        <div className="text-xs text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-xl px-3.5 py-2.5">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-400">Cargando proyectos...</p>
      ) : projects.length === 0 ? (
        <p className="text-sm text-slate-400">
          No hay proyectos registrados todavía. Ejecuta una evaluación para iniciar el historial.
        </p>
      ) : (
        <div className="space-y-3">
          {projects.map((p) => {
            const latestEvalId = p.evaluation_ids?.[p.evaluation_ids.length - 1];
            const badge =
              STATUS_STYLE[p.status] || 'bg-slate-800 text-slate-300 border-slate-700';
            return (
              <div
                key={p.project_id}
                className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-xl bg-slate-950 border border-slate-800"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <span className="font-semibold text-white">{p.name}</span>
                    <span className={`text-xs px-2.5 py-0.5 rounded-full border ${badge}`}>
                      {p.status}
                    </span>
                  </div>
                  <div className="text-xs text-slate-400">
                    {p.location} • {p.proposals_count} propuesta(s) • ID:{' '}
                    <span className="font-mono">{p.project_id}</span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {latestEvalId && (
                    <button
                      type="button"
                      onClick={() => onOpenEvaluation(latestEvalId)}
                      className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-medium"
                    >
                      <ExternalLink className="w-3.5 h-3.5" />
                      Ver Informe
                    </button>
                  )}
                  {currentUser?.role === 'aprobador' &&
                    p.status === 'En revisión del comité' && (
                      <button
                        type="button"
                        onClick={() => handleTransition(p.project_id, 'Adjudicado')}
                        className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-medium"
                      >
                        <CheckCircle className="w-3.5 h-3.5" />
                        Adjudicar
                      </button>
                    )}
                  {currentUser?.role === 'aprobador' && p.status === 'Adjudicado' && (
                    <button
                      type="button"
                      onClick={() => handleTransition(p.project_id, 'Cerrado')}
                      className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-white font-medium"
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
