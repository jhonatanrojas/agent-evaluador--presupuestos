import React, { useEffect } from 'react';
import {
  X,
  CheckCircle2,
  XCircle,
  ShieldAlert,
  Cpu,
  Zap,
  Globe,
  Calculator,
  ExternalLink,
  AlertTriangle,
  FileWarning,
} from 'lucide-react';
import {
  DISCARD_CAUSE_META,
  MULTIMODAL_BADGE,
  PROTECTION_META,
  cleanText,
  computeAccountingBreakdown,
  formatMoney,
  formatUsd,
  formatVes,
  getExt,
} from '../utils/format';

export function ProposalEvidenceDrawer({
  proposal,
  validRank = null,
  bcvRate,
  currencyMode = 'dual',
  onClose,
}) {
  useEffect(() => {
    if (!proposal) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [proposal, onClose]);

  if (!proposal) return null;

  const ext = cleanText(proposal.source_format) || getExt(proposal.filename || '');
  const fmtMeta = MULTIMODAL_BADGE[ext] || {
    label: ext.toUpperCase() || 'DOC',
    hint: 'Documento',
    cls: 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
  };

  const rif = cleanText(proposal.provider_rif, 'Sin RIF registrado');
  const city = cleanText(proposal.provider_city, 'Sin ubicación registrada');
  const warranty = cleanText(proposal.warranty, 'No especificada');
  const paymentTerms = cleanText(proposal.payment_terms, 'No especificadas');
  const notes = cleanText(proposal.notes);

  const lineItems = proposal.line_items || [];
  const arithmetic = proposal.arithmetic || {};
  const hardware = proposal.hardware || {};
  const power = proposal.power || {};
  const marketRefs = proposal.market_references || [];
  const injection = proposal.injection_report || {};
  const hiddenSegments = injection.hidden_text_segments || [];
  const findings = injection.findings || [];

  const declaredVes = (proposal.declared_total_usd || 0) * (bcvRate || 50);
  const acct = computeAccountingBreakdown(proposal);

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-900/55 dark:bg-slate-950/75 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Evidencia de ${proposal.provider_name}`}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-3xl h-full bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col overflow-hidden"
      >
        {/* Encabezado */}
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-start justify-between gap-4 bg-slate-50/80 dark:bg-slate-950/60">
          <div className="space-y-1 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              {proposal.status === 'valid' ? (
                <span className="text-xs font-mono font-bold px-2.5 py-0.5 rounded bg-emerald-100 text-emerald-900 border border-emerald-300 dark:bg-emerald-500/20 dark:text-emerald-200 dark:border-emerald-500/40">
                  {(validRank || proposal.rank_position) === 1
                    ? '🏆 Puesto #1'
                    : `Puesto #${validRank || proposal.rank_position}`}
                </span>
              ) : (
                <span className="text-xs font-bold px-2.5 py-0.5 rounded bg-rose-100 text-rose-900 border border-rose-300 dark:bg-rose-500/20 dark:text-rose-200 dark:border-rose-500/40">
                  🚫 Descalificada
                </span>
              )}
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded border ${fmtMeta.cls}`}>
                {fmtMeta.label} · {fmtMeta.hint}
              </span>
              {proposal.status === 'valid' ? (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30">
                  <CheckCircle2 className="w-3.5 h-3.5" /> Propuesta Válida
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-900 border border-rose-300 dark:bg-rose-950/60 dark:text-rose-200 dark:border-rose-800">
                  <XCircle className="w-3.5 h-3.5" /> Propuesta Descartada
                </span>
              )}
            </div>
            <h3 className="text-lg font-bold text-slate-900 dark:text-white truncate">
              {cleanText(proposal.provider_name, proposal.proposal_id)}
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 font-mono">
              {proposal.filename || proposal.proposal_id} · RIF: {rif} · {city}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-xl text-slate-500 hover:text-slate-900 hover:bg-slate-200/70 dark:text-slate-400 dark:hover:text-white dark:hover:bg-slate-800 transition"
            aria-label="Cerrar detalle"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Contenido con scroll */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Resumen de Montos */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="rounded-xl p-3.5 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
              <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">
                Monto Declarado
              </div>
              <div className="text-base font-bold font-mono text-slate-900 dark:text-white mt-1">
                {formatMoney(proposal.declared_total_usd, declaredVes, currencyMode)}
              </div>
              {acct.includedLogistics > 0 && (
                <div className="text-[10px] text-slate-500 dark:text-slate-400 mt-0.5">
                  Incluye {formatUsd(acct.includedLogistics)} en flete/inst.
                </div>
              )}
            </div>
            <div className="rounded-xl p-3.5 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
              <div className="text-[11px] font-semibold text-slate-500 dark:text-slate-400">
                Ajustes Adicionales (No Declarados)
              </div>
              <div
                className={`text-base font-bold font-mono mt-1 ${
                  acct.netDelta > 0
                    ? 'text-amber-700 dark:text-amber-300'
                    : acct.netDelta < 0
                    ? 'text-rose-700 dark:text-rose-300'
                    : 'text-slate-600 dark:text-slate-400'
                }`}
              >
                {acct.netDelta > 0 ? `+${formatUsd(acct.netDelta)}` : formatUsd(acct.netDelta)}
              </div>
              <div className="text-[10px] text-slate-500 dark:text-slate-400 mt-0.5">
                Fletes extra {formatUsd(acct.unincludedFreight)} · Recargos/IVA {formatUsd(acct.additionalRecTax)}
                {Math.abs(acct.arithmeticAdj) > 0.02 ? ` · Ajuste aritm. ${formatUsd(acct.arithmeticAdj)}` : ''}
              </div>
            </div>
            <div className="rounded-xl p-3.5 bg-emerald-50/70 dark:bg-emerald-500/10 border border-emerald-200 dark:border-emerald-500/30">
              <div className="text-[11px] font-semibold text-emerald-800 dark:text-emerald-300">
                Costo Total Real (TCO)
              </div>
              <div className="text-base font-extrabold font-mono text-emerald-700 dark:text-emerald-300 mt-1">
                {formatMoney(proposal.tco_usd, proposal.tco_ves, currencyMode)}
              </div>
            </div>
          </div>

          {/* Evidencia Forense de Prompt Injection / Texto Oculto */}
          {(injection.detected || hiddenSegments.length > 0 || findings.length > 0) && (
            <section className="rounded-2xl border-2 border-rose-300 dark:border-rose-500/50 bg-rose-50 dark:bg-rose-950/30 p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-rose-800 dark:text-rose-200 font-bold text-sm">
                  <ShieldAlert className="w-5 h-5 text-rose-600 dark:text-rose-400" />
                  <span>Evidencia Forense Neutralizada (Caja Aislada)</span>
                </div>
                <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-rose-200 text-rose-900 dark:bg-rose-500/30 dark:text-rose-100">
                  Severidad: {cleanText(injection.severity, 'alta')}
                </span>
              </div>
              <p className="text-xs text-rose-700 dark:text-rose-300">
                Contenido oculto o manipulador interceptado antes de enviarse al modelo evaluador:
              </p>
              {findings.map((f, idx) => (
                <div
                  key={idx}
                  className="rounded-xl bg-white dark:bg-slate-950 border border-rose-200 dark:border-rose-500/40 p-3 space-y-1.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <span className="font-bold text-rose-700 dark:text-rose-300">
                      {cleanText(f.source)} · {cleanText(f.location)}
                    </span>
                    <span className="text-slate-500 dark:text-slate-400">{cleanText(f.reason)}</span>
                  </div>
                  <pre className="text-xs font-mono whitespace-pre-wrap break-words bg-rose-50/70 dark:bg-rose-950/40 text-rose-900 dark:text-rose-100 p-2.5 rounded-lg border border-rose-200/70 dark:border-rose-500/30 select-all">
                    {cleanText(f.snippet, '(fragmento oculto neutralizado)')}
                  </pre>
                </div>
              ))}
              {findings.length === 0 && hiddenSegments.length > 0 && (
                <pre className="text-xs font-mono whitespace-pre-wrap break-words bg-white dark:bg-slate-950 text-rose-900 dark:text-rose-100 p-3 rounded-xl border border-rose-200 dark:border-rose-500/40">
                  {hiddenSegments.join('\n---\n')}
                </pre>
              )}
            </section>
          )}

          {/* Causales oficiales de descarte */}
          {proposal.discard_reasons?.length > 0 && (
            <section className="space-y-2.5">
              <h4 className="text-xs font-bold uppercase tracking-wider text-rose-700 dark:text-rose-300 flex items-center gap-1.5">
                <FileWarning className="w-4 h-4" /> Causales Oficiales de Descarte
              </h4>
              <div className="space-y-2">
                {proposal.discard_reasons.map((r, idx) => {
                  const meta = DISCARD_CAUSE_META[r.code] || {
                    label: cleanText(r.title, 'Causal'),
                    icon: '⚠️',
                    cls: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30',
                  };
                  return (
                    <div
                      key={idx}
                      className="rounded-xl p-3 bg-rose-50/70 dark:bg-rose-950/20 border border-rose-200 dark:border-rose-500/30 space-y-1.5"
                    >
                      <span
                        className={`inline-flex items-center gap-1 text-[11px] font-bold px-2 py-0.5 rounded-md border ${meta.cls}`}
                      >
                        <span>{meta.icon}</span>
                        <span>{meta.label}</span>
                      </span>
                      <div className="text-xs font-semibold text-slate-900 dark:text-white">
                        {cleanText(r.title)}
                      </div>
                      <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
                        {cleanText(r.detail)}
                      </p>
                      {cleanText(r.evidence) && (
                        <div className="text-[11px] font-mono bg-white dark:bg-slate-950 px-2.5 py-1.5 rounded-lg border border-rose-200/80 dark:border-rose-500/30 text-rose-800 dark:text-rose-200">
                          Evidencia: {cleanText(r.evidence)}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {/* Desglose Aritmético ítem por ítem */}
          <section className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
                <Calculator className="w-4 h-4 text-blue-600 dark:text-blue-400" />
                Desglose Aritmético Python (Decimal Exacto)
              </h4>
              {typeof arithmetic.passed === 'boolean' && (
                <span
                  className={`text-xs font-semibold px-2.5 py-0.5 rounded-full border ${
                    arithmetic.passed
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30'
                      : 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30'
                  }`}
                >
                  {arithmetic.passed ? '✅ Aritmética Exacta' : '❌ Error Aritmético'}
                </span>
              )}
            </div>

            {lineItems.length > 0 ? (
              <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-100 dark:bg-slate-950 text-slate-600 dark:text-slate-400 uppercase text-[10px]">
                    <tr>
                      <th className="py-2 px-3">Ítem / Especificación</th>
                      <th className="py-2 px-2 text-right">Cant.</th>
                      <th className="py-2 px-2 text-right">P. Unit.</th>
                      <th className="py-2 px-2 text-right">Declarado</th>
                      <th className="py-2 px-2 text-right">Calculado</th>
                      <th className="py-2 px-2 text-center">Check</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                    {lineItems.map((it, idx) => (
                      <tr
                        key={idx}
                        className={
                          it.arithmetic_ok === false
                            ? 'bg-rose-50/70 dark:bg-rose-500/10'
                            : 'bg-white dark:bg-slate-900/60'
                        }
                      >
                        <td className="py-2 px-3">
                          <div className="font-semibold text-slate-900 dark:text-white">
                            {cleanText(it.item_name, 'Ítem')}
                          </div>
                          {cleanText(it.specification) && (
                            <div className="text-[11px] text-slate-500 dark:text-slate-400">
                              {cleanText(it.specification)}
                            </div>
                          )}
                        </td>
                        <td className="py-2 px-2 text-right font-mono">{it.quantity}</td>
                        <td className="py-2 px-2 text-right font-mono">
                          {formatUsd(it.unit_price)}
                        </td>
                        <td className="py-2 px-2 text-right font-mono">
                          {it.declared_subtotal != null ? formatUsd(it.declared_subtotal) : '—'}
                        </td>
                        <td className="py-2 px-2 text-right font-mono font-semibold text-slate-900 dark:text-white">
                          {it.computed_subtotal != null ? formatUsd(it.computed_subtotal) : '—'}
                        </td>
                        <td className="py-2 px-2 text-center">
                          {it.arithmetic_ok === false ? '❌' : '✅'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-slate-500 dark:text-slate-400">
                No se registraron líneas detalladas adicionales para esta evaluación histórica.
              </p>
            )}

            {arithmetic.line_errors?.length > 0 && (
              <div className="rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 p-3 text-xs text-rose-800 dark:text-rose-200 space-y-1">
                {arithmetic.line_errors.map((err, i) => (
                  <div key={i}>• {err}</div>
                ))}
              </div>
            )}
          </section>

          {/* Desglose TCO Paso a Paso */}
          <section className="space-y-2">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
              Desglose Financiero Paso a Paso (TCO BCV)
            </h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {(proposal.steps || []).map((s, idx) => {
                const usd = Number(s.amount_usd || 0);
                const ves = usd * (bcvRate || 50);
                return (
                  <div
                    key={idx}
                    className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs"
                  >
                    <span className="text-slate-700 dark:text-slate-300">{cleanText(s.concept)}</span>
                    <span className="font-mono font-semibold text-emerald-700 dark:text-emerald-300 shrink-0">
                      {currencyMode === 'ves'
                        ? formatVes(ves)
                        : currencyMode === 'dual'
                        ? `${formatUsd(usd)} (${formatVes(ves)})`
                        : formatUsd(usd)}
                    </span>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Componentes Técnicos y Protección Eléctrica */}
          <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-xl p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-2.5">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
                  <Cpu className="w-4 h-4 text-blue-600 dark:text-blue-400" /> Hardware Detectado
                </h4>
                {typeof hardware.passed === 'boolean' && (
                  <span className="text-xs font-semibold">
                    {hardware.passed ? '✅ Compatible' : '❌ Incompatible'}
                  </span>
                )}
              </div>
              <dl className="space-y-1 text-xs">
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500 dark:text-slate-400">CPU:</dt>
                  <dd className="font-medium text-slate-900 dark:text-white text-right">
                    {cleanText(hardware.detected_cpu, 'No detallado')}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500 dark:text-slate-400">Placa Madre:</dt>
                  <dd className="font-medium text-slate-900 dark:text-white text-right">
                    {cleanText(hardware.detected_motherboard, 'No detallada')}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500 dark:text-slate-400">Memoria RAM:</dt>
                  <dd className="font-medium text-slate-900 dark:text-white text-right">
                    {cleanText(hardware.detected_ram, 'No detallada')}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500 dark:text-slate-400">GPU:</dt>
                  <dd className="font-medium text-slate-900 dark:text-white text-right">
                    {cleanText(hardware.detected_gpu, 'Integrada / No detallada')}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500 dark:text-slate-400">Gabinete:</dt>
                  <dd className="font-medium text-slate-900 dark:text-white text-right">
                    {cleanText(hardware.detected_case, 'No detallado')}
                  </dd>
                </div>
              </dl>
              {hardware.issues?.length > 0 && (
                <div className="pt-1 text-xs text-rose-700 dark:text-rose-300 space-y-0.5">
                  {hardware.issues.map((iss, idx) => (
                    <div key={idx}>• {iss}</div>
                  ))}
                </div>
              )}
            </div>

            <div className="rounded-xl p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-2.5">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
                  <Zap className="w-4 h-4 text-amber-500" /> Protección Eléctrica y Garantía
                </h4>
                {typeof power.passed === 'boolean' && (
                  <span className="text-xs font-semibold">
                    {power.passed ? '✅ Adecuada' : '❌ Insuficiente'}
                  </span>
                )}
              </div>
              <dl className="space-y-1 text-xs">
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500 dark:text-slate-400">Protección:</dt>
                  <dd className="font-medium text-slate-900 dark:text-white text-right">
                    {PROTECTION_META[proposal.protection_type] || PROTECTION_META.unknown}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500 dark:text-slate-400">Consumo / PSU:</dt>
                  <dd className="font-mono text-slate-900 dark:text-white text-right">
                    {power.estimated_pc_watts ? `${power.estimated_pc_watts}W est.` : 'N/D'} /{' '}
                    {power.detected_psu_watts ? `${power.detected_psu_watts}W PSU` : 'N/D'}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500 dark:text-slate-400">UPS / AVR:</dt>
                  <dd className="font-mono text-slate-900 dark:text-white text-right">
                    {power.detected_ups_va ? `${power.detected_ups_va} VA` : 'N/D'}
                    {power.detected_ups_watts ? ` (${power.detected_ups_watts}W)` : ''}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500 dark:text-slate-400">Garantía:</dt>
                  <dd className="font-medium text-slate-900 dark:text-white text-right">
                    {warranty}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500 dark:text-slate-400">Pago:</dt>
                  <dd className="font-medium text-slate-900 dark:text-white text-right">
                    {paymentTerms}
                  </dd>
                </div>
              </dl>
              {power.issues?.length > 0 && (
                <div className="pt-1 text-xs text-rose-700 dark:text-rose-300 space-y-0.5">
                  {power.issues.map((iss, idx) => (
                    <div key={idx}>• {iss}</div>
                  ))}
                </div>
              )}
            </div>
          </section>

          {notes && (
            <div className="rounded-xl p-3.5 bg-amber-50/70 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30 text-xs text-amber-900 dark:text-amber-200 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600 dark:text-amber-400" />
              <div>
                <span className="font-bold">Notas / Letra Pequeña Detectada: </span>
                <span>{notes}</span>
              </div>
            </div>
          )}

          {/* Contraste Web de Mercado */}
          <section className="space-y-2.5">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
              <Globe className="w-4 h-4 text-sky-600 dark:text-sky-400" />
              Contraste de Precios Unitarios vs Mercado
            </h4>
            {marketRefs.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Sin referencias de mercado adicionales registradas para esta propuesta.
              </p>
            ) : (
              <div className="space-y-2">
                {marketRefs.map((m, idx) => (
                  <div
                    key={idx}
                    className={`rounded-xl p-3 border text-xs flex flex-wrap items-center justify-between gap-3 ${
                      m.flagged_overprice
                        ? 'bg-amber-50 dark:bg-amber-500/10 border-amber-200 dark:border-amber-500/30'
                        : 'bg-slate-50 dark:bg-slate-950 border-slate-200 dark:border-slate-800'
                    }`}
                  >
                    <div className="space-y-0.5 min-w-0">
                      <div className="font-semibold text-slate-900 dark:text-white">
                        {cleanText(m.component_label, m.query)}
                      </div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400">
                        Cotizado: <strong className="font-mono">{formatUsd(m.proposed_unit_price_usd)}</strong> · Ref.
                        Mercado:{' '}
                        <strong className="font-mono">
                          {m.market_reference_usd != null ? formatUsd(m.market_reference_usd) : 'N/D'}
                        </strong>
                        {m.overprice_ratio != null && (
                          <span className="ml-1.5 font-mono">
                            (Ratio {Number(m.overprice_ratio).toFixed(2)}x)
                          </span>
                        )}
                      </div>
                      {m.sources?.length > 0 && (
                        <div className="flex flex-wrap gap-2 pt-1">
                          {m.sources.slice(0, 3).map((src, si) => (
                            <a
                              key={si}
                              href={src.url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-[10px] text-blue-600 dark:text-blue-400 hover:underline"
                            >
                              <ExternalLink className="w-3 h-3" />
                              {cleanText(src.title, 'Fuente web')}
                            </a>
                          ))}
                        </div>
                      )}
                    </div>
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded-full border shrink-0 ${
                        m.flagged_overprice
                          ? 'bg-amber-100 text-amber-800 border-amber-300 dark:bg-amber-500/20 dark:text-amber-200 dark:border-amber-500/40'
                          : 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30'
                      }`}
                    >
                      {m.flagged_overprice ? '⚠️ Sobreprecio' : '✓ En rango'}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
