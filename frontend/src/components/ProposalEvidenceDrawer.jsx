import React, { useEffect } from 'react';
import { X } from 'lucide-react';
import { MULTIMODAL_BADGE, cleanText, getExt } from '../utils/format';
import { ProposalEvidenceContent } from './ProposalEvidenceContent';

export function ProposalEvidenceDrawer({
  proposal,
  evaluationId = '',
  validRank = null,
  bcvRate,
  currencyMode = 'dual',
  onClose,
}) {
  useEffect(() => {
    if (!proposal) return undefined;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onKey);
    };
  }, [proposal, onClose]);

  if (!proposal) return null;

  const ext = (cleanText(proposal.source_format) || getExt(proposal.filename || ''))
    .toLowerCase()
    .replace(/^\./, '');
  const fmtMeta = MULTIMODAL_BADGE[ext] || {
    label: ext.toUpperCase() || 'DOC',
    hint: 'Documento',
    cls: 'bg-slate-100 text-slate-800 border-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700',
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-900/55 dark:bg-slate-950/80 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Evidencia de ${cleanText(proposal.provider_name, proposal.proposal_id)}`}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-3xl h-full bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col overflow-hidden"
      >
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-4 bg-slate-50 dark:bg-slate-950">
          <div className="flex items-center gap-2 min-w-0">
            <span className={`text-xs font-bold px-2 py-0.5 rounded border shrink-0 ${fmtMeta.cls}`}>
              {fmtMeta.label}
            </span>
            <h3 className="text-base font-bold text-slate-900 dark:text-white truncate">
              Evidencia Forense y Auditoría · {cleanText(proposal.provider_name, proposal.proposal_id)}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-200/70 dark:text-slate-400 dark:hover:text-white dark:hover:bg-slate-800 transition"
            aria-label="Cerrar panel de evidencia"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto overscroll-contain p-6">
          <ProposalEvidenceContent
            proposal={proposal}
            evaluationId={evaluationId}
            validRank={validRank}
            bcvRate={bcvRate}
            currencyMode={currencyMode}
          />
        </div>
      </div>
    </div>
  );
}
