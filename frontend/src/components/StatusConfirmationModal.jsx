import React, { useEffect, useState } from 'react';
import { X, AlertTriangle, ShieldCheck, CheckCircle2, RotateCcw } from 'lucide-react';
import { cleanText, formatUsd, formatVes } from '../utils/format';

export function StatusConfirmationModal({
  isOpen,
  targetStatus,
  projectName,
  validProposals = [],
  defaultProposalId = '',
  bcvRate = 50,
  loading = false,
  onConfirm,
  onClose,
}) {
  const [selectedProposalId, setSelectedProposalId] = useState(defaultProposalId);
  const [reason, setReason] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [localError, setLocalError] = useState('');

  useEffect(() => {
    if (!isOpen) return;
    setSelectedProposalId(defaultProposalId || validProposals[0]?.proposal_id || '');
    setReason('');
    setConfirmed(false);
    setLocalError('');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, defaultProposalId]);

  useEffect(() => {
    if (!isOpen) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape' && !loading) onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isOpen, loading, onClose]);

  if (!isOpen) return null;

  const isAdjudication = targetStatus === 'Adjudicado';
  const isClose = targetStatus === 'Cerrado';
  const isReopen = targetStatus === 'En revisión del comité';

  const selectedRow =
    validProposals.find((p) => p.proposal_id === selectedProposalId) || validProposals[0] || null;

  const tcoUsd = selectedRow ? Number(selectedRow.tco_usd || 0) : 0;
  const tcoVes = selectedRow ? Number(selectedRow.tco_ves || tcoUsd * bcvRate) : 0;

  const handleSubmit = (e) => {
    e.preventDefault();
    const minLen = isAdjudication || isClose ? 10 : 3;
    if (reason.trim().length < minLen) {
      setLocalError(
        isAdjudication || isClose
          ? 'Ingresa un motivo o referencia de acta de al menos 10 caracteres.'
          : 'Debes ingresar una observación o motivo de acta para dejar registro auditado.',
      );
      return;
    }
    if ((isAdjudication || isClose) && !confirmed) {
      setLocalError('Debes marcar la casilla de confirmación oficial antes de continuar.');
      return;
    }
    setLocalError('');
    onConfirm({
      status: targetStatus,
      adjudicated_proposal_id: isAdjudication ? selectedRow?.proposal_id || null : null,
      reason: reason.trim(),
    });
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 dark:bg-slate-950/80 backdrop-blur-sm p-4"
      onClick={() => !loading && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="status-modal-title"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl shadow-2xl overflow-hidden"
      >
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            {isReopen ? (
              <RotateCcw className="w-5 h-5 text-amber-600 dark:text-amber-400" strokeWidth={1.75} />
            ) : (
              <CheckCircle2 className="w-5 h-5 text-emerald-600 dark:text-emerald-400" strokeWidth={1.75} />
            )}
            <h3 id="status-modal-title" className="text-base font-bold text-slate-900 dark:text-white">
              {isAdjudication
                ? 'Confirmar Adjudicación Oficial'
                : isClose
                ? 'Confirmar Cierre de Expediente'
                : 'Regresar a Revisión del Comité'}
            </h3>
          </div>
          <button
            type="button"
            disabled={loading}
            onClick={onClose}
            aria-label="Cerrar confirmación"
            className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 p-4 space-y-2 text-sm">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Proceso
            </div>
            <div className="font-bold text-slate-900 dark:text-white">
              {cleanText(projectName, 'Expediente en Evaluación')}
            </div>

            {selectedRow && (isAdjudication || isClose) && (
              <div className="pt-2 border-t border-slate-200 dark:border-slate-800 space-y-1.5">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="text-slate-600 dark:text-slate-400">Proveedor seleccionado:</span>
                  <span className="font-bold text-slate-900 dark:text-white">
                    {cleanText(selectedRow.provider_name, selectedRow.proposal_id)}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="text-slate-600 dark:text-slate-400">Costo Total Real (TCO):</span>
                  <span className="font-mono font-bold tabular-nums text-emerald-700 dark:text-emerald-300">
                    {formatUsd(tcoUsd)} · {formatVes(tcoVes)}
                  </span>
                </div>
              </div>
            )}
          </div>

          {isAdjudication && validProposals.length > 1 && (
            <div>
              <label
                htmlFor="adj-proposal-select"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
              >
                Propuesta Válida a Adjudicar
              </label>
              <select
                id="adj-proposal-select"
                value={selectedProposalId}
                onChange={(e) => setSelectedProposalId(e.target.value)}
                className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 text-sm text-slate-900 dark:text-white"
              >
                {validProposals.map((p, idx) => (
                  <option key={p.proposal_id} value={p.proposal_id}>
                    #{idx + 1} · {cleanText(p.provider_name, p.proposal_id)} — TCO {formatUsd(p.tco_usd)}
                  </option>
                ))}
              </select>
            </div>
          )}

          {isReopen && (
            <div className="flex items-start gap-2.5 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 dark:bg-amber-950/50 dark:border-amber-800 dark:text-amber-100 px-3.5 py-2.5 text-xs">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>
                Esta acción reabrirá el dictamen en etapa <strong>En revisión del comité</strong> y quedará registrada en la cadena SHA-256.
              </span>
            </div>
          )}

          <div>
            <label
              htmlFor="status-reason-input"
              className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
            >
              {isReopen
                ? 'Motivo auditado de retorno a comité *'
                : 'Observación / Referencia de Acta del Comité *'}
            </label>
            <textarea
              id="status-reason-input"
              rows={3}
              required
              value={reason}
              onChange={(e) => {
                setReason(e.target.value);
                if (localError) setLocalError('');
              }}
              placeholder={
                isReopen
                  ? 'Ej. Solicitud de revisión adicional de garantía local...'
                  : 'Ej. Aprobado por unanimidad según Acta N° 2026-04 del Comité...'
              }
              className="w-full rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 py-2.5 text-sm text-slate-900 dark:text-white placeholder:text-slate-400"
            />
            {localError && (
              <p className="text-xs font-semibold text-rose-700 dark:text-rose-300 mt-1">
                {localError}
              </p>
            )}
          </div>

          {(isAdjudication || isClose) && (
            <label className="flex items-start gap-2.5 rounded-lg border border-indigo-200 dark:border-indigo-800 bg-indigo-50/70 dark:bg-indigo-950/40 px-3.5 py-2.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(e) => {
                  setConfirmed(e.target.checked);
                  if (localError) setLocalError('');
                }}
                className="mt-0.5 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              <span>
                Confirmo esta decisión oficial irreversible del Comité con registro inmutable en bitácora SHA-256.
              </span>
            </label>
          )}

          <div className="flex items-center justify-between gap-3 pt-2 border-t border-slate-200 dark:border-slate-800">
            <span className="inline-flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
              <ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
              Sello SHA-256
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={loading}
                onClick={onClose}
                className="h-10 px-4 rounded-lg border border-slate-300 dark:border-slate-700 bg-white hover:bg-slate-50 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-sm font-semibold transition"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={loading || ((isAdjudication || isClose) && !confirmed)}
                className={`h-10 px-4 rounded-lg text-white text-sm font-semibold shadow-sm transition disabled:opacity-60 ${
                  isReopen
                    ? 'bg-amber-600 hover:bg-amber-700'
                    : 'bg-indigo-600 hover:bg-indigo-700'
                }`}
              >
                {loading
                  ? 'Registrando...'
                  : isAdjudication
                  ? 'Confirmar Adjudicación'
                  : isClose
                  ? 'Confirmar Cierre'
                  : 'Regresar a Comité'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
