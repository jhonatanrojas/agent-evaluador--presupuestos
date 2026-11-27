import React, { useEffect } from 'react';
import { Presentation, X } from 'lucide-react';

const PITCH_STEPS = [
  { id: 'login', label: '1. Login & RBAC' },
  { id: 'ingesta', label: '2. Ingesta Multimodal' },
  { id: 'ranking', label: '3. Ranking & TCO' },
  { id: 'forense', label: '4. Evidencia Forense' },
  { id: 'rag', label: '5. Chat RAG & Acta PDF' },
  { id: 'seguridad', label: '6. Integridad AES-256' },
  { id: 'arquitectura', label: '7. Arquitectura 2.5D' },
];

export function PresentationPill({ activePitchStep, onJump, onExit }) {
  useEffect(() => {
    const onKey = (e) => {
      if (e.key !== 'Escape') return;
      if (
        document.fullscreenElement ||
        document.querySelector('[role="dialog"][aria-modal="true"]')
      ) {
        return;
      }
      onExit();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onExit]);

  return (
    <nav
      aria-label="Guía rápida de presentación"
      className="fixed bottom-4 left-1/2 -translate-x-1/2 z-40 max-w-[96vw] overflow-x-auto bg-slate-900/95 dark:bg-slate-800/95 text-white border border-slate-700 rounded-full px-3 py-1.5 shadow-2xl flex items-center gap-1.5 backdrop-blur-md"
    >
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-bold text-indigo-300 shrink-0">
        <Presentation className="w-3.5 h-3.5" strokeWidth={1.75} />
        Pitch 5:00
      </span>
      <div className="h-4 w-px bg-slate-700 shrink-0" />
      <div className="flex items-center gap-1">
        {PITCH_STEPS.map((s) => {
          const active = activePitchStep === s.id;
          return (
            <button
              key={s.id}
              type="button"
              onClick={() => onJump(s.id)}
              className={`px-2.5 py-1 rounded-full text-xs font-semibold whitespace-nowrap transition ${
                active
                  ? 'bg-indigo-600 text-white shadow-sm'
                  : 'text-slate-200 hover:bg-slate-800 dark:hover:bg-slate-700'
              }`}
            >
              {s.label}
            </button>
          );
        })}
      </div>
      <div className="h-4 w-px bg-slate-700 shrink-0" />
      <button
        type="button"
        onClick={onExit}
        aria-label="Salir de Vista Presentación"
        title="Salir de Vista Presentación (Alt+P)"
        className="p-1.5 rounded-full text-slate-300 hover:text-white hover:bg-slate-700 transition shrink-0"
      >
        <X className="w-3.5 h-3.5" />
      </button>
    </nav>
  );
}
