import React from 'react';
import { ShieldCheck, Lock, Cpu, RotateCcw, LogIn, LogOut, User } from 'lucide-react';

const TABS = [
  { id: 'evaluate', label: 'Evaluación' },
  { id: 'projects', label: 'Proyectos' },
  { id: 'providers', label: 'Proveedores' },
  { id: 'audit', label: 'Auditoría' },
];

export function HeaderBar({
  health,
  activeTab,
  setActiveTab,
  currentUser,
  onOpenLogin,
  onLogout,
  onReset,
  showReset,
}) {
  return (
    <header className="border-b border-slate-800 bg-slate-900/95 backdrop-blur sticky top-0 z-30">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-blue-600/20 border border-blue-500/40 flex items-center justify-center text-blue-400">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-base sm:text-lg font-bold text-white tracking-tight">
              Agente Evaluador de Propuestas de Servicios
            </h1>
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400 mt-0.5">
              <span className="inline-flex items-center gap-1 text-emerald-300">
                <Lock className="w-3 h-3" /> AES-256-GCM
              </span>
              <span>•</span>
              <span className="inline-flex items-center gap-1 text-cyan-300">
                Anti-Prompt-Injection
              </span>
              <span>•</span>
              <span className="inline-flex items-center gap-1 text-violet-300">
                <Cpu className="w-3 h-3" />
                {health?.openrouter_configured ? 'OpenRouter Activo' : 'Determinista + BCV'}
              </span>
            </div>
          </div>
        </div>

        <nav className="flex items-center gap-1 bg-slate-950 p-1 rounded-xl border border-slate-800">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveTab(t.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
                activeTab === t.id
                  ? 'bg-blue-600 text-white'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              {t.label}
            </button>
          ))}
        </nav>

        <div className="flex items-center gap-2 text-xs">
          {showReset && activeTab === 'evaluate' && (
            <button
              type="button"
              onClick={onReset}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Nueva
            </button>
          )}

          {currentUser ? (
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-slate-200">
                <User className="w-3.5 h-3.5 text-blue-400" />
                {currentUser.username} ({currentUser.role})
              </span>
              <button
                type="button"
                onClick={onLogout}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-rose-500/20 text-slate-300 hover:text-rose-200 border border-slate-700"
                title="Cerrar sesión"
              >
                <LogOut className="w-3.5 h-3.5" />
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={onOpenLogin}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-medium"
            >
              <LogIn className="w-3.5 h-3.5" />
              Iniciar Sesión
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
