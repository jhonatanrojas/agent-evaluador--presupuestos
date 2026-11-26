import React from 'react';
import { ShieldCheck, Lock, Cpu, RotateCcw } from 'lucide-react';

export function HeaderBar({ health, onReset, showReset }) {
  return (
    <header className="border-b border-slate-800 bg-slate-900/90 backdrop-blur sticky top-0 z-30">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-blue-600/20 border border-blue-500/40 flex items-center justify-center text-blue-400">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-white tracking-tight">
              Agente Evaluador de Propuestas de Servicios
            </h1>
            <p className="text-xs text-slate-400">
              Auditoría Técnica, Financiera TCO (BCV) y Ciberseguridad Documental
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-300">
            <Lock className="w-3.5 h-3.5" />
            Bóveda AES-256-GCM
          </span>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-cyan-500/10 border border-cyan-500/30 text-cyan-300">
            <ShieldCheck className="w-3.5 h-3.5" />
            Anti-Prompt-Injection
          </span>
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border ${
              health?.openrouter_configured
                ? 'bg-violet-500/10 border-violet-500/30 text-violet-300'
                : 'bg-amber-500/10 border-amber-500/30 text-amber-300'
            }`}
          >
            <Cpu className="w-3.5 h-3.5" />
            {health?.openrouter_configured ? 'OpenRouter Activo' : 'Modo Determinista Local'}
          </span>

          {showReset && (
            <button
              type="button"
              onClick={onReset}
              className="ml-2 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Nueva Evaluación
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
