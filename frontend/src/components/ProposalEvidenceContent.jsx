import React from 'react';
import {
  ShieldAlert,
  Cpu,
  Zap,
  Globe,
  Calculator,
  ExternalLink,
  AlertTriangle,
  FileWarning,
  CheckCircle2,
  XCircle,
} from 'lucide-react';
import {
  DISCARD_CAUSE_META,
  PROTECTION_META,
  cleanText,
  computeAccountingBreakdown,
  formatMoney,
  formatUsd,
  formatVes,
  safeNumber,
} from '../utils/format';
import { ForensicXRayViewer } from './ForensicXRayViewer';

export function ProposalEvidenceContent({
  proposal,
  evaluationId = '',
  validRank = null,
  bcvRate = 50,
  currencyMode = 'dual',
}) {
  if (!proposal) return null;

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

  const safeRate = Math.max(0.01, safeNumber(bcvRate, 50));
  const declaredVes = safeNumber(proposal.declared_total_usd, 0) * safeRate;
  const acct = computeAccountingBreakdown(proposal);

  return (
    <div className="space-y-6">
      {/* Cabecera resumida */}
      <div className="flex flex-wrap items-start justify-between gap-3 pb-4 border-b border-slate-200 dark:border-slate-800">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            {proposal.status === 'valid' ? (
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-50 text-emerald-900 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30">
                <CheckCircle2 className="w-3.5 h-3.5" />
                {(validRank || proposal.rank_position) === 1
                  ? 'Recomendada #1 · Válida'
                  : `Válida #${validRank || proposal.rank_position}`}
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-rose-50 text-rose-900 border border-rose-200 dark:bg-rose-950/60 dark:text-rose-100 dark:border-rose-800">
                <XCircle className="w-3.5 h-3.5" /> Descalificada
              </span>
            )}
          </div>
          <h4 className="text-lg font-bold text-slate-900 dark:text-white">
            {cleanText(proposal.provider_name, proposal.proposal_id)}
          </h4>
          <p className="text-xs font-mono text-slate-600 dark:text-slate-400">
            {cleanText(proposal.filename, proposal.proposal_id)} · RIF: {rif} · {city}
          </p>
        </div>
      </div>

      {/* Resumen Financiero Exacto */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="rounded-xl p-3.5 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
          <div className="text-xs font-semibold text-slate-600 dark:text-slate-400">
            Monto Declarado
          </div>
          <div className="text-base font-bold font-mono tabular-nums text-slate-900 dark:text-white mt-1">
            {currencyMode === 'ves' ? (
              <span className="whitespace-nowrap">{formatVes(declaredVes)}</span>
            ) : currencyMode === 'dual' ? (
              <div className="flex flex-col leading-tight">
                <span className="whitespace-nowrap">{formatUsd(acct.declared)}</span>
                <span className="text-xs font-normal text-slate-500 dark:text-slate-400 whitespace-nowrap mt-0.5">
                  {formatVes(declaredVes)}
                </span>
              </div>
            ) : (
              <span className="whitespace-nowrap">{formatUsd(acct.declared)}</span>
            )}
          </div>
          {acct.includedLogistics > 0 && (
            <div className="text-xs text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
              Incluye {formatUsd(acct.includedLogistics)} logística
            </div>
          )}
        </div>

        <div className="rounded-xl p-3.5 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
          <div className="text-xs font-semibold text-slate-600 dark:text-slate-400">
            Ajustes Letra Pequeña
          </div>
          <div
            className={`text-base font-bold font-mono tabular-nums mt-1 ${
              acct.netDelta > 0
                ? 'text-amber-800 dark:text-amber-300'
                : acct.netDelta < 0
                ? 'text-rose-700 dark:text-rose-300'
                : 'text-slate-700 dark:text-slate-300'
            }`}
          >
            {currencyMode === 'ves' ? (
              <span className="whitespace-nowrap">
                {acct.netDelta > 0 ? `+${formatVes(acct.netDelta * safeRate)}` : formatVes(acct.netDelta * safeRate)}
              </span>
            ) : currencyMode === 'dual' ? (
              <div className="flex flex-col leading-tight">
                <span className="whitespace-nowrap">
                  {acct.netDelta > 0 ? `+${formatUsd(acct.netDelta)}` : formatUsd(acct.netDelta)}
                </span>
                <span className="text-xs font-normal text-slate-500 dark:text-slate-400 whitespace-nowrap mt-0.5">
                  {acct.netDelta > 0 ? `+${formatVes(acct.netDelta * safeRate)}` : formatVes(acct.netDelta * safeRate)}
                </span>
              </div>
            ) : (
              <span className="whitespace-nowrap">
                {acct.netDelta > 0 ? `+${formatUsd(acct.netDelta)}` : formatUsd(acct.netDelta)}
              </span>
            )}
          </div>
          <div className="text-xs text-slate-500 dark:text-slate-400 mt-1 tabular-nums">
            Fletes {formatUsd(acct.unincludedFreight)} · Rec./IVA {formatUsd(acct.additionalRecTax)}
          </div>
        </div>

        <div className="rounded-xl p-3.5 bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800">
          <div className="text-xs font-semibold text-emerald-900 dark:text-emerald-200">
            Costo Total Real (TCO)
          </div>
          <div className="text-base font-extrabold font-mono tabular-nums text-emerald-800 dark:text-emerald-300 mt-1">
            {currencyMode === 'ves' ? (
              <span className="whitespace-nowrap">{formatVes(proposal.tco_ves)}</span>
            ) : currencyMode === 'dual' ? (
              <div className="flex flex-col leading-tight">
                <span className="whitespace-nowrap">{formatUsd(proposal.tco_usd)}</span>
                <span className="text-xs font-semibold text-emerald-700/80 dark:text-emerald-300/80 whitespace-nowrap mt-0.5">
                  {formatVes(proposal.tco_ves)}
                </span>
              </div>
            ) : (
              <span className="whitespace-nowrap">{formatUsd(proposal.tco_usd)}</span>
            )}
          </div>
        </div>
      </div>

      {/* Visor Rayos X Forense sobre el Documento Original */}
      {evaluationId && (
        <ForensicXRayViewer evaluationId={evaluationId} proposal={proposal} />
      )}

      {/* Evidencia Forense de Prompt Injection / Texto Oculto */}
      {(injection.detected || hiddenSegments.length > 0 || findings.length > 0) && (
        <section className="rounded-xl border-2 border-rose-300 dark:border-rose-700 bg-rose-50 dark:bg-rose-950/40 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-rose-900 dark:text-rose-100 font-bold text-sm">
              <ShieldAlert className="w-5 h-5 text-rose-600 dark:text-rose-400" />
              <span>Caja Forense: Prompt Injection Neutralizado</span>
            </div>
            <span className="text-xs font-bold uppercase px-2.5 py-0.5 rounded bg-rose-200 text-rose-900 dark:bg-rose-800 dark:text-rose-100">
              Severidad: {cleanText(injection.severity, 'alta')}
            </span>
          </div>
          <p className="text-xs text-rose-900 dark:text-rose-200">
            Contenido oculto o manipulador interceptado antes de enviarse al modelo evaluador:
          </p>
          {findings.map((f, idx) => (
            <div
              key={idx}
              className="rounded-lg bg-white dark:bg-slate-950 border border-rose-200 dark:border-rose-800 p-3 space-y-1.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-bold text-rose-800 dark:text-rose-300">
                  {cleanText(f.source)} · {cleanText(f.location)}
                </span>
                <span className="text-slate-600 dark:text-slate-400">{cleanText(f.reason)}</span>
              </div>
              <pre className="text-xs font-mono whitespace-pre-wrap break-words bg-rose-50 dark:bg-rose-950/50 text-rose-900 dark:text-rose-100 p-2.5 rounded-lg border border-rose-200 dark:border-rose-800 select-all">
                {cleanText(f.snippet, '(fragmento oculto neutralizado)')}
              </pre>
            </div>
          ))}
          {findings.length === 0 && hiddenSegments.length > 0 && (
            <pre className="text-xs font-mono whitespace-pre-wrap break-words bg-white dark:bg-slate-950 text-rose-900 dark:text-rose-100 p-3 rounded-lg border border-rose-200 dark:border-rose-800">
              {hiddenSegments.join('\n---\n')}
            </pre>
          )}
        </section>
      )}

      {/* Causales oficiales de descarte */}
      {proposal.discard_reasons?.length > 0 && (
        <section className="space-y-2.5">
          <h5 className="text-xs font-bold uppercase tracking-wider text-rose-800 dark:text-rose-300 flex items-center gap-1.5">
            <FileWarning className="w-4 h-4" /> Causales Oficiales de Descarte
          </h5>
          <div className="space-y-2">
            {proposal.discard_reasons.map((r, idx) => {
              const meta = DISCARD_CAUSE_META[r.code] || {
                label: cleanText(r.title, 'Causal'),
                icon: '⚠️',
                cls: 'bg-rose-50 text-rose-900 border-rose-200 dark:bg-rose-950/50 dark:text-rose-200 dark:border-rose-800',
              };
              return (
                <div
                  key={idx}
                  className="rounded-xl p-3.5 bg-rose-50 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-800 space-y-1.5"
                >
                  <span
                    className={`inline-flex items-center gap-1 text-xs font-bold px-2.5 py-0.5 rounded-md border ${meta.cls}`}
                  >
                    <span>{meta.icon}</span>
                    <span>{meta.label}</span>
                  </span>
                  <div className="text-sm font-semibold text-slate-900 dark:text-white">
                    {cleanText(r.title)}
                  </div>
                  <p className="text-xs text-slate-800 dark:text-slate-200 leading-relaxed">
                    {cleanText(r.detail)}
                  </p>
                  {cleanText(r.evidence) && (
                    <div className="text-xs font-mono bg-white dark:bg-slate-950 px-3 py-2 rounded-lg border border-rose-200 dark:border-rose-800 text-rose-900 dark:text-rose-200">
                      Evidencia: {cleanText(r.evidence)}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Prueba Matemática (Cant × Unit = Subtotal) */}
      <section className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h5 className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
            <Calculator className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />
            Prueba Matemática Python (Decimal Exacto)
          </h5>
          {typeof arithmetic.passed === 'boolean' && (
            <span
              className={`text-xs font-semibold px-2.5 py-0.5 rounded-full border ${
                arithmetic.passed
                  ? 'bg-emerald-50 text-emerald-900 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30'
                  : 'bg-rose-50 text-rose-900 border-rose-200 dark:bg-rose-950/60 dark:text-rose-100 dark:border-rose-800'
              }`}
            >
              {arithmetic.passed ? 'Aritmética Exacta' : 'Error Aritmético'}
            </span>
          )}
        </div>

        {lineItems.length > 0 ? (
          <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 dark:bg-slate-950 text-slate-600 dark:text-slate-400 uppercase">
                <tr>
                  <th className="py-2.5 px-3">Ítem / Especificación</th>
                  <th className="py-2.5 px-2 text-right">Cant.</th>
                  <th className="py-2.5 px-2 text-right">P. Unit.</th>
                  <th className="py-2.5 px-2 text-right">Declarado</th>
                  <th className="py-2.5 px-2 text-right">Calculado</th>
                  <th className="py-2.5 px-2 text-center">Check</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {lineItems.map((it, idx) => (
                  <tr
                    key={idx}
                    className={
                      it.arithmetic_ok === false
                        ? 'bg-rose-50 dark:bg-rose-950/40'
                        : 'bg-white dark:bg-slate-900'
                    }
                  >
                    <td className="py-2.5 px-3">
                      <div className="font-semibold text-slate-900 dark:text-white">
                        {cleanText(it.item_name, 'Ítem')}
                      </div>
                      {cleanText(it.specification) && (
                        <div className="text-xs text-slate-600 dark:text-slate-400">
                          {cleanText(it.specification)}
                        </div>
                      )}
                    </td>
                    <td className="py-2.5 px-2 text-right font-mono tabular-nums">{safeNumber(it.quantity, 0)}</td>
                    <td className="py-2.5 px-2 text-right font-mono tabular-nums">
                      {formatUsd(it.unit_price)}
                    </td>
                    <td className="py-2.5 px-2 text-right font-mono tabular-nums">
                      {it.declared_subtotal != null ? formatUsd(it.declared_subtotal) : '—'}
                    </td>
                    <td className="py-2.5 px-2 text-right font-mono tabular-nums font-semibold text-slate-900 dark:text-white">
                      {it.computed_subtotal != null ? formatUsd(it.computed_subtotal) : '—'}
                    </td>
                    <td className="py-2.5 px-2 text-center font-bold">
                      {it.arithmetic_ok === false ? (
                        <span className="text-rose-700 dark:text-rose-300">Error</span>
                      ) : (
                        <span className="text-emerald-700 dark:text-emerald-300">OK</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-xs text-slate-600 dark:text-slate-400">
            No se registraron líneas detalladas adicionales para esta evaluación.
          </p>
        )}

        {arithmetic.line_errors?.length > 0 && (
          <div className="rounded-xl bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-800 p-3 text-xs text-rose-900 dark:text-rose-100 space-y-1">
            {arithmetic.line_errors.map((err, i) => (
              <div key={i}>• {cleanText(err)}</div>
            ))}
          </div>
        )}
      </section>

      {/* Desglose TCO Paso a Paso */}
      <section className="space-y-2.5">
        <h5 className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
          Desglose Financiero Paso a Paso (TCO BCV)
        </h5>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {(proposal.steps || []).map((s, idx) => {
            const usd = safeNumber(s.amount_usd, 0);
            const ves = usd * safeRate;
            return (
              <div
                key={idx}
                className="flex items-center justify-between gap-2 px-3.5 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs"
              >
                <span className="text-slate-700 dark:text-slate-300 min-w-0 break-words">{cleanText(s.concept)}</span>
                <div className="font-mono tabular-nums font-semibold text-emerald-800 dark:text-emerald-300 shrink-0 text-right">
                  {currencyMode === 'ves' ? (
                    <span className="whitespace-nowrap">{formatVes(ves)}</span>
                  ) : currencyMode === 'dual' ? (
                    <div className="flex flex-col leading-tight">
                      <span className="whitespace-nowrap">{formatUsd(usd)}</span>
                      <span className="text-[11px] font-normal text-slate-500 dark:text-slate-400 whitespace-nowrap">
                        {formatVes(ves)}
                      </span>
                    </div>
                  ) : (
                    <span className="whitespace-nowrap">{formatUsd(usd)}</span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Auditoría Técnica, Compatibilidad y Protección */}
      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="rounded-xl p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-2.5">
          <div className="flex items-center justify-between">
            <h5 className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
              <Cpu className="w-4 h-4 text-indigo-600 dark:text-indigo-400" /> Compatibilidad Técnica y Normativa
            </h5>
            {typeof hardware.passed === 'boolean' && (
              <span
                className={`text-xs font-bold ${
                  hardware.passed
                    ? 'text-emerald-700 dark:text-emerald-300'
                    : 'text-rose-700 dark:text-rose-300'
                }`}
              >
                {hardware.passed ? 'Compatible' : 'Incompatible'}
              </span>
            )}
          </div>
          {hardware.detected_cpu || hardware.detected_motherboard || hardware.detected_ram || hardware.detected_gpu ? (
            <dl className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600 dark:text-slate-400">Procesador / Núcleo:</dt>
                <dd className="font-medium text-slate-900 dark:text-white text-right">
                  {cleanText(hardware.detected_cpu, 'No detallado')}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600 dark:text-slate-400">Placa Base:</dt>
                <dd className="font-medium text-slate-900 dark:text-white text-right">
                  {cleanText(hardware.detected_motherboard, 'No detallada')}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600 dark:text-slate-400">Memoria RAM:</dt>
                <dd className="font-medium text-slate-900 dark:text-white text-right">
                  {cleanText(hardware.detected_ram, 'No detallada')}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600 dark:text-slate-400">Gráficos (GPU):</dt>
                <dd className="font-medium text-slate-900 dark:text-white text-right">
                  {cleanText(hardware.detected_gpu, 'Integrada / N/A')}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600 dark:text-slate-400">Chasis / Gabinete:</dt>
                <dd className="font-medium text-slate-900 dark:text-white text-right">
                  {cleanText(hardware.detected_case, 'No detallado')}
                </dd>
              </div>
            </dl>
          ) : (
            <dl className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600 dark:text-slate-400">Ítems evaluados:</dt>
                <dd className="font-medium text-slate-900 dark:text-white text-right">
                  {lineItems.length} renglón(es)
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-slate-600 dark:text-slate-400">Especificación principal:</dt>
                <dd className="font-medium text-slate-900 dark:text-white text-right">
                  {cleanText(lineItems[0]?.specification || lineItems[0]?.item_name, 'Validada por auditoría')}
                </dd>
              </div>
            </dl>
          )}
          {hardware.issues?.length > 0 && (
            <div className="pt-1 text-xs text-rose-800 dark:text-rose-200 space-y-0.5">
              {hardware.issues.map((iss, idx) => (
                <div key={idx}>• {cleanText(iss)}</div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-2.5">
          <div className="flex items-center justify-between">
            <h5 className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
              <Zap className="w-4 h-4 text-amber-500" /> Capacidad Operativa y Garantía
            </h5>
            {typeof power.passed === 'boolean' && (
              <span
                className={`text-xs font-bold ${
                  power.passed
                    ? 'text-emerald-700 dark:text-emerald-300'
                    : 'text-rose-700 dark:text-rose-300'
                }`}
              >
                {power.passed ? 'Adecuada' : 'Insuficiente'}
              </span>
            )}
          </div>
          <dl className="space-y-1.5 text-xs">
            <div className="flex justify-between gap-2">
              <dt className="text-slate-600 dark:text-slate-400">Protección / Respaldo:</dt>
              <dd className="font-medium text-slate-900 dark:text-white text-right">
                {PROTECTION_META[proposal.protection_type] || PROTECTION_META.unknown}
              </dd>
            </div>
            {(safeNumber(power.estimated_pc_watts, 0) > 0 ||
              safeNumber(power.detected_psu_watts, 0) > 0 ||
              safeNumber(power.detected_ups_va, 0) > 0) && (
              <>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-600 dark:text-slate-400">Consumo / Fuente:</dt>
                  <dd className="font-mono tabular-nums text-slate-900 dark:text-white text-right">
                    {safeNumber(power.estimated_pc_watts, 0) > 0
                      ? `${safeNumber(power.estimated_pc_watts, 0)}W est.`
                      : 'N/D'}{' '}
                    /{' '}
                    {safeNumber(power.detected_psu_watts, 0) > 0
                      ? `${safeNumber(power.detected_psu_watts, 0)}W`
                      : 'N/D'}
                  </dd>
                </div>
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-600 dark:text-slate-400">UPS / AVR:</dt>
                  <dd className="font-mono tabular-nums text-slate-900 dark:text-white text-right">
                    {safeNumber(power.detected_ups_va, 0) > 0
                      ? `${safeNumber(power.detected_ups_va, 0)} VA`
                      : 'N/D'}
                    {safeNumber(power.detected_ups_watts, 0) > 0
                      ? ` (${safeNumber(power.detected_ups_watts, 0)}W)`
                      : ''}
                  </dd>
                </div>
              </>
            )}
            <div className="flex justify-between gap-2">
              <dt className="text-slate-600 dark:text-slate-400">Garantía:</dt>
              <dd className="font-medium text-slate-900 dark:text-white text-right">{warranty}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-slate-600 dark:text-slate-400">Pago:</dt>
              <dd className="font-medium text-slate-900 dark:text-white text-right">{paymentTerms}</dd>
            </div>
          </dl>
          {power.issues?.length > 0 && (
            <div className="pt-1 text-xs text-rose-800 dark:text-rose-200 space-y-0.5">
              {power.issues.map((iss, idx) => (
                <div key={idx}>• {cleanText(iss)}</div>
              ))}
            </div>
          )}
        </div>
      </section>

      {notes && (
        <div className="rounded-xl p-3.5 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-xs text-amber-900 dark:text-amber-100 flex items-start gap-2.5">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-700 dark:text-amber-400" />
          <div>
            <span className="font-bold">Notas / Letra Pequeña Detectada: </span>
            <span>{notes}</span>
          </div>
        </div>
      )}

      {/* Contraste Web de Mercado */}
      <section className="space-y-2.5">
        <h5 className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
          <Globe className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />
          Contraste de Precios Unitarios vs Mercado
        </h5>
        {marketRefs.length === 0 ? (
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Sin referencias de mercado adicionales registradas para esta propuesta.
          </p>
        ) : (
          <div className="space-y-2">
            {marketRefs.map((m, idx) => {
              const refParsed = Number(m.market_reference_usd);
              const refNum = m.market_reference_usd != null && Number.isFinite(refParsed) ? refParsed : null;
              const propNum = safeNumber(m.proposed_unit_price_usd, 0);
              const rawBrecha = m.brecha_pct != null ? Number(m.brecha_pct) : null;
              const brechaNum =
                rawBrecha != null && Number.isFinite(rawBrecha)
                  ? rawBrecha
                  : refNum != null && refNum > 0
                  ? ((propNum - refNum) / refNum) * 100
                  : null;
              const ratioParsed = m.overprice_ratio != null ? Number(m.overprice_ratio) : null;
              const ratioNum = ratioParsed != null && Number.isFinite(ratioParsed) ? ratioParsed : null;
              const mode = m.source_mode || (m.from_cache ? 'cache' : 'fallback');
              const modeMeta =
                mode === 'web_live'
                  ? {
                      label: '🌐 Web en Vivo',
                      cls: 'bg-indigo-50 text-indigo-900 border-indigo-200 dark:bg-indigo-500/20 dark:text-indigo-200 dark:border-indigo-500/30',
                    }
                  : mode === 'cache'
                  ? {
                      label: '🔒 Caché AES-256',
                      cls: 'bg-emerald-50 text-emerald-900 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30',
                    }
                  : {
                      label: '📦 Fallback Local',
                      cls: 'bg-slate-100 text-slate-700 border-slate-300 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
                    };

              return (
                <div
                  key={idx}
                  className={`rounded-xl p-3.5 border text-xs flex flex-wrap items-center justify-between gap-3 ${
                    m.flagged_overprice
                      ? 'bg-amber-50 border-amber-200 text-amber-900 dark:bg-amber-950/40 dark:border-amber-800 dark:text-amber-100'
                      : 'bg-slate-50 border-slate-200 text-slate-800 dark:bg-slate-950 dark:border-slate-800 dark:text-slate-200'
                  }`}
                >
                  <div className="space-y-1 min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-slate-900 dark:text-white">
                        {cleanText(m.component_label, m.query)}
                      </span>
                      <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full border ${modeMeta.cls}`}>
                        {modeMeta.label}
                      </span>
                    </div>
                    <div className="text-xs text-slate-600 dark:text-slate-400 tabular-nums flex flex-wrap gap-x-2 gap-y-0.5">
                      <span>
                        Cotizado:{' '}
                        <strong className="font-mono text-slate-900 dark:text-white">
                          {formatUsd(propNum)}
                        </strong>
                      </span>
                      <span>
                        · Ref. Mercado:{' '}
                        <strong className="font-mono text-slate-900 dark:text-white">
                          {refNum != null ? formatUsd(refNum) : 'N/D'}
                        </strong>
                      </span>
                      {m.min_usd != null &&
                        m.max_usd != null &&
                        Number.isFinite(Number(m.min_usd)) &&
                        Number.isFinite(Number(m.max_usd)) &&
                        Number(m.min_usd) !== Number(m.max_usd) && (
                        <span className="font-mono text-slate-500 dark:text-slate-400">
                          (Rango {formatUsd(m.min_usd)}–{formatUsd(m.max_usd)})
                        </span>
                      )}
                      {brechaNum != null && (
                        <span
                          className={`font-mono font-bold ${
                            brechaNum > 20
                              ? 'text-amber-700 dark:text-amber-300'
                              : brechaNum < 0
                              ? 'text-emerald-700 dark:text-emerald-300'
                              : 'text-slate-700 dark:text-slate-300'
                          }`}
                        >
                          · Brecha {brechaNum >= 0 ? `+${brechaNum.toFixed(1)}%` : `${brechaNum.toFixed(1)}%`}
                        </span>
                      )}
                      {ratioNum != null && (
                        <span className="font-mono">({ratioNum.toFixed(2)}x)</span>
                      )}
                    </div>
                    {m.sources?.length > 0 && (
                      <div className="flex flex-wrap gap-2.5 pt-0.5">
                        {m.sources.slice(0, 3).map((src, si) => (
                          <a
                            key={si}
                            href={src.url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-xs text-indigo-700 dark:text-indigo-300 hover:underline font-medium"
                          >
                            <ExternalLink className="w-3 h-3" />
                            <span>{cleanText(src.title, 'Fuente web')}</span>
                            {src.price_usd != null && (
                              <span className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
                                ({formatUsd(src.price_usd)})
                              </span>
                            )}
                          </a>
                        ))}
                      </div>
                    )}
                  </div>
                  <span
                    className={`text-xs font-bold px-2.5 py-0.5 rounded-full border shrink-0 ${
                      m.flagged_overprice
                        ? 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-900/60 dark:text-amber-100 dark:border-amber-700'
                        : 'bg-emerald-50 text-emerald-900 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30'
                    }`}
                  >
                    {m.flagged_overprice ? 'Sobreprecio' : 'En rango'}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
