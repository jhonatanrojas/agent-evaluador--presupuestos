import React, { useState } from 'react';
import { Lock, X, AlertCircle, ShieldCheck } from 'lucide-react';
import { loginUser } from '../api';

const DEMO_ROLES = [
  {
    user: 'cargador',
    pass: 'Cargador2026!',
    label: 'Analista / Cargador',
    desc: 'Recepción TdR y ofertas',
  },
  {
    user: 'evaluador',
    pass: 'Evaluador2026!',
    label: 'Evaluador',
    desc: 'Auditoría IA y notas técnicas',
  },
  {
    user: 'aprobador',
    pass: 'Aprobador2026!',
    label: 'Comité Aprobador',
    desc: 'Adjudicación y cierre',
  },
  {
    user: 'auditor',
    pass: 'Auditor2026!',
    label: 'Auditor (Lectura)',
    desc: 'Bitácora SHA-256 e informes',
  },
];

export function LoginModal({ isOpen, onClose, onSuccess }) {
  const [username, setUsername] = useState('evaluador');
  const [password, setPassword] = useState('Evaluador2026!');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const data = await loginUser(username, password);
      onSuccess(data.user);
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 dark:bg-slate-950/80 backdrop-blur-sm p-4">
      <div className="w-full max-w-md bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-2xl p-6 space-y-5 shadow-2xl">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5 text-slate-900 dark:text-white font-bold">
            <div className="w-8 h-8 rounded-lg bg-blue-600/10 dark:bg-blue-500/20 flex items-center justify-center text-blue-600 dark:text-blue-400">
              <Lock className="w-4 h-4" />
            </div>
            <span>Acceso Institucional RBAC</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-slate-700 dark:hover:text-white p-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="space-y-1.5">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Perfiles Rápidos de Demostración
          </div>
          <div className="grid grid-cols-2 gap-2">
            {DEMO_ROLES.map((r) => {
              const selected = username === r.user;
              return (
                <button
                  key={r.user}
                  type="button"
                  onClick={() => {
                    setUsername(r.user);
                    setPassword(r.pass);
                  }}
                  className={`text-xs px-3 py-2 rounded-xl border text-left transition ${
                    selected
                      ? 'bg-blue-50 border-blue-500 text-blue-900 dark:bg-blue-600/20 dark:border-blue-500 dark:text-blue-100'
                      : 'bg-slate-50 border-slate-200 text-slate-700 hover:border-slate-300 dark:bg-slate-950 dark:border-slate-800 dark:text-slate-300 dark:hover:border-slate-700'
                  }`}
                >
                  <div className="font-semibold">{r.label}</div>
                  <div className="text-[10px] text-slate-500 dark:text-slate-400 mt-0.5">
                    {r.desc}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1">
              Usuario
            </label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 py-2 text-sm text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1">
              Contraseña
            </label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 py-2 text-sm text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
            />
          </div>

          {error && (
            <div className="flex items-center gap-2 text-xs text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 rounded-xl px-3 py-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-blue-600 hover:bg-blue-700 dark:hover:bg-blue-500 text-white font-semibold py-2.5 text-sm shadow-sm transition"
          >
            <ShieldCheck className="w-4 h-4" />
            {loading ? 'Autenticando JWT...' : 'Entrar al Sistema'}
          </button>
        </form>
      </div>
    </div>
  );
}
