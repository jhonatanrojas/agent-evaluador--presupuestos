import React from 'react';
import { FileText, Files, Cpu, Award, Check } from 'lucide-react';

const STEPS = [
  {
    id: 1,
    title: '1. Requerimiento (TdR)',
    desc: 'Parámetros, tasa BCV y proyecto.pdf',
    icon: FileText,
  },
  {
    id: 2,
    title: '2. Propuestas (3–20+)',
    desc: 'PDF, XLSX, JPG y capturas PNG',
    icon: Files,
  },
  {
    id: 3,
    title: '3. Auditoría IA en Vivo',
    desc: 'Anti-Injection, Python y Mercado',
    icon: Cpu,
  },
  {
    id: 4,
    title: '4. Dictamen Financiero & Comité',
    desc: 'TCO BCV, descarte y actas',
    icon: Award,
  },
];

export function ProcessStepper({
  hasProjectData,
  proposalCount,
  isRunning,
  hasReport,
}) {
  let activeStep = 1;
  if (hasReport) {
    activeStep = 4;
  } else if (isRunning) {
    activeStep = 3;
  } else if (proposalCount > 0) {
    activeStep = 2;
  } else if (hasProjectData) {
    activeStep = 1;
  }

  return (
    <div
      aria-label="Progreso del proceso de evaluación"
      className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-3 sm:p-4 shadow-sm dark:shadow-lg transition-colors"
    >
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
        {STEPS.map((step) => {
          const Icon = step.icon;
          const isCompleted = step.id < activeStep || (hasReport && step.id === 4);
          const isCurrent = step.id === activeStep && !(hasReport && step.id === 4);

          return (
            <div
              key={step.id}
              className={`flex items-center gap-3 px-3.5 py-2.5 rounded-xl border transition-all ${
                isCurrent
                  ? 'bg-blue-50 border-blue-400 shadow-sm dark:bg-blue-600/15 dark:border-blue-500/70'
                  : isCompleted
                  ? 'bg-emerald-50/70 border-emerald-200 dark:bg-emerald-500/10 dark:border-emerald-500/30'
                  : 'bg-slate-50/70 border-slate-200/80 dark:bg-slate-950/60 dark:border-slate-800'
              }`}
            >
              <div
                className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 border ${
                  isCurrent
                    ? 'bg-blue-600 text-white border-blue-600 dark:bg-blue-500 dark:border-blue-400'
                    : isCompleted
                    ? 'bg-emerald-600 text-white border-emerald-600 dark:bg-emerald-500/20 dark:text-emerald-300 dark:border-emerald-500/40'
                    : 'bg-white text-slate-400 border-slate-200 dark:bg-slate-900 dark:text-slate-500 dark:border-slate-800'
                }`}
              >
                {isCompleted ? (
                  <Check className="w-4 h-4" />
                ) : (
                  <Icon className={`w-4 h-4 ${isCurrent && isRunning ? 'animate-pulse' : ''}`} />
                )}
              </div>
              <div className="min-w-0">
                <div
                  className={`text-xs font-bold truncate ${
                    isCurrent
                      ? 'text-blue-900 dark:text-blue-200'
                      : isCompleted
                      ? 'text-emerald-800 dark:text-emerald-300'
                      : 'text-slate-600 dark:text-slate-400'
                  }`}
                >
                  {step.title}
                </div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                  {step.desc}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
