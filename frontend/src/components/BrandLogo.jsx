import React from 'react';

export function BrandLogo({ size = 'md', showSubtitle = false, onLightBg = false }) {
  const iconDim = size === 'lg' ? 'w-11 h-11' : size === 'sm' ? 'w-8 h-8' : 'w-9 h-9';
  const titleCls =
    size === 'lg'
      ? 'text-xl font-extrabold tracking-tight'
      : 'text-base font-extrabold tracking-tight';

  return (
    <div className="flex items-center gap-3 min-w-0">
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 36 36"
        fill="none"
        aria-hidden="true"
        className={`${iconDim} shrink-0 shadow-sm rounded-xl`}
      >
        <rect width="36" height="36" rx="9" fill="#4F46E5" />
        <path
          d="M18 6.5L8.5 10.5V17.2C8.5 23.1 12.6 28.4 18 29.8C23.4 28.4 27.5 23.1 27.5 17.2V10.5L18 6.5Z"
          fill="#FFFFFF"
          fillOpacity="0.16"
          stroke="#FFFFFF"
          strokeWidth="2"
        />
        <path
          d="M14 18.2L16.8 21L22.5 15.2"
          stroke="#34D399"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>

      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <span
            className={`${titleCls} ${
              onLightBg ? 'text-slate-900 dark:text-white' : 'text-white'
            }`}
          >
            SIAE
          </span>
          <span
            className={`text-xs font-semibold px-2 py-0.5 rounded-md border ${
              onLightBg
                ? 'bg-indigo-50 text-indigo-800 border-indigo-200 dark:bg-indigo-500/15 dark:text-indigo-200 dark:border-indigo-500/30'
                : 'bg-white/10 text-indigo-100 border-white/20'
            }`}
          >
            GovTech Audit
          </span>
        </div>
        {showSubtitle && (
          <p
            className={`text-xs truncate mt-0.5 ${
              onLightBg ? 'text-slate-600 dark:text-slate-400' : 'text-slate-300'
            }`}
          >
            Auditoría y Evaluación de Propuestas
          </p>
        )}
      </div>
    </div>
  );
}
