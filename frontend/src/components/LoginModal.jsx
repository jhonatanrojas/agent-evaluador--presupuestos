import React, { useState } from 'react';
import { Lock, X, AlertCircle } from 'lucide-react';
import { loginUser } from '../api';

const DEMO_ROLES = [
  { user: 'cargador', pass: 'Cargador2026!', label: 'Cargador' },
  { user: 'evaluador', pass: 'Evaluador2026!', label: 'Evaluador' },
  { user: 'aprobador', pass: 'Aprobador2026!', label: 'Comité Aprobador' },
  { user: 'auditor', pass: 'Auditor2026!', label: 'Auditor (Lectura)' },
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
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
      <div className="w-full max-w-md bg-slate-900 border border-slate-700 rounded-2xl p-6 space-y-5 shadow-2xl">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-white font-semibold">
            <Lock className="w-5 h-5 text-blue-400" />
            Iniciar Sesión RBAC
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-white p-1"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="grid grid-cols-2 gap-2">
          {DEMO_ROLES.map((r) => (
            <button
              key={r.user}
              type="button"
              onClick={() => {
                setUsername(r.user);
                setPassword(r.pass);
              }}
              className={`text-xs px-3 py-2 rounded-xl border text-left transition ${
                username === r.user
                  ? 'bg-blue-600/20 border-blue-500 text-blue-200'
                  : 'bg-slate-950 border-slate-800 text-slate-300 hover:border-slate-700'
              }`}
            >
              <div className="font-semibold">{r.label}</div>
              <div className="text-[10px] text-slate-400 font-mono">{r.user}</div>
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Usuario</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-xl bg-slate-950 border border-slate-700 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Contraseña</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl bg-slate-950 border border-slate-700 px-3 py-2 text-sm text-white"
            />
          </div>

          {error && (
            <div className="flex items-center gap-2 text-xs text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-xl px-3 py-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-blue-600 hover:bg-blue-500 text-white font-semibold py-2.5 text-sm transition"
          >
            {loading ? 'Autenticando...' : 'Entrar al Sistema'}
          </button>
        </form>
      </div>
    </div>
  );
}
