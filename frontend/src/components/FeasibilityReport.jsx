import React, { useState } from 'react';
import {
  Award,
  Download,
  FileText,
  FileSpreadsheet,
  XCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ShieldAlert,
} from 'lucide-react';
import {
  getCsvDownloadUrl,
  getMarkdownDownloadUrl,
  getPdfDownloadUrl,
  getXlsxDownloadUrl,
} from '../api';
import { RagAndReviewPanel } from './RagAndReviewPanel';

function ScoreBar({ label, value }) {
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs">
        <span className="text-slate-400">{label}</span>
        <span className="font-mono text-slate-200">{Number(value || 0).toFixed(1)}</span>
      </div>
      <div className="h-1.5 rounded-full bg-slate-950 overflow-hidden">
        <div
          className="h-full bg-blue-500 rounded-full"
          style={{ width: `${Math.min(100, Math.max(0, Number(value || 0)))}%` }}
        />
      </div>
    </div>
  );
}

export function FeasibilityReport({ report, currentUser }) {
  const [filter, setFilter] = useState('all');
  const [expandedId, setExpandedId] = useState(null);

  if (!report) return null;

  const { evaluation_id, project, summary, recommended, comparative_table, discard_verdicts } =
    report;

  const filteredRows = comparative_table.filter((row) => {
    if (filter === 'valid') return row.status === 'valid';
    if (filter === 'discarded') return row.status === 'discarded';
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 bg-slate-900 border border-slate-800 rounded-2xl p-5">
        <div>
          <span className="text-xs uppercase tracking-wider text-blue-400 font-semibold">
            Informe de Factibilidad Financiera
          </span>
          <h2 className="text-xl font-bold text-white mt-0.5">{project.name}</h2>
          <p className="text-xs text-slate-400 mt-1">
            {project.location} • Estado: {project.status} • Tasa BCV: Bs. {report.bcv_rate_usd_ves}/USD •{' '}
            {summary.valid_count} válida(s) / {summary.discarded_count} descartada(s)
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <a
            href={getPdfDownloadUrl(evaluation_id)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium transition"
          >
            <Download className="w-4 h-4" />
            PDF Comité
          </a>
          <a
            href={getXlsxDownloadUrl(evaluation_id)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium transition"
          >
            <FileSpreadsheet className="w-4 h-4" />
            Excel (.xlsx)
          </a>
          <a
            href={getCsvDownloadUrl(evaluation_id)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-medium border border-slate-700 transition"
          >
            CSV
          </a>
          <a
            href={getMarkdownDownloadUrl(evaluation_id)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-medium border border-slate-700 transition"
          >
            <FileText className="w-4 h-4" />
            Markdown
          </a>
        </div>
      </div>

      {recommended ? (
        <section className="bg-gradient-to-br from-emerald-950/60 via-slate-900 to-slate-900 border border-emerald-500/40 rounded-2xl p-6 shadow-xl">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-2 max-w-2xl">
              <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-300 bg-emerald-500/15 border border-emerald-500/30 px-3 py-1 rounded-full">
                <Award className="w-4 h-4" /> Propuesta Recomendada #1
              </span>
              <h3 className="text-2xl font-bold text-white">{recommended.provider_name}</h3>
              <p className="text-xs font-mono text-slate-400">
                ID: {recommended.proposal_id} • RIF: {recommended.provider_rif || 'N/D'} •{' '}
                {recommended.provider_city || 'N/D'}
              </p>
              <p className="text-sm text-slate-200 leading-relaxed pt-1">
                {recommended.dictamen_summary}
              </p>
            </div>

            <div className="bg-slate-950/80 border border-slate-800 rounded-xl p-4 min-w-[230px] text-right">
              <div className="text-xs text-slate-400">Costo Total Real (TCO)</div>
              <div className="text-3xl font-extrabold text-emerald-400 font-mono mt-1">
                ${recommended.tco_usd.toLocaleString('en-US', { minimumFractionDigits: 2 })}
              </div>
              <div className="text-xs font-mono text-slate-400 mt-1">
                Bs. {recommended.tco_ves.toLocaleString('en-US', { minimumFractionDigits: 2 })}
              </div>
              <div className="mt-3 pt-2 border-t border-slate-800 text-xs text-slate-300">
                Puntaje Global:{' '}
                <span className="font-bold text-white">
                  {recommended.overall_score.toFixed(1)} / 100
                </span>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mt-6 pt-5 border-t border-emerald-500/20">
            <ScoreBar
              label="Rendimiento Técnico"
              value={recommended.technical_score?.performance_score}
            />
            <ScoreBar
              label="Protección y Periféricos"
              value={recommended.technical_score?.protection_peripherals_score}
            />
            <ScoreBar
              label="Garantía y Soporte"
              value={recommended.technical_score?.warranty_support_score}
            />
            <ScoreBar
              label="Eficiencia TCO"
              value={recommended.technical_score?.tco_efficiency_score}
            />
          </div>
        </section>
      ) : (
        <section className="bg-rose-950/30 border border-rose-500/40 rounded-2xl p-6 text-rose-200">
          Ninguna propuesta superó las 7 validaciones técnicas, aritméticas y de seguridad.
        </section>
      )}

      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4 shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="text-base font-semibold text-white">
            Tabla Comparativa: Monto Declarado vs Costo Real Ajustado (TCO)
          </h3>
          <div className="inline-flex rounded-xl bg-slate-950 p-1 border border-slate-800 text-xs">
            {[
              { id: 'all', label: `Todas (${summary.total})` },
              { id: 'valid', label: `Válidas (${summary.valid_count})` },
              { id: 'discarded', label: `Descartadas (${summary.discarded_count})` },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={`px-3 py-1.5 rounded-lg transition ${
                  filter === tab.id
                    ? 'bg-blue-600 text-white font-medium'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="text-xs uppercase text-slate-400 border-b border-slate-800">
              <tr>
                <th className="py-3 px-3">#</th>
                <th className="py-3 px-3">Proveedor</th>
                <th className="py-3 px-3">Estado</th>
                <th className="py-3 px-3 text-right">Declarado</th>
                <th className="py-3 px-3 text-right">Flete / Inst.</th>
                <th className="py-3 px-3 text-right">Recargos / Imp.</th>
                <th className="py-3 px-3 text-right">TCO Real (USD)</th>
                <th className="py-3 px-3 text-right">Puntaje</th>
                <th className="py-3 px-3"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {filteredRows.map((row) => {
                const isExpanded = expandedId === row.proposal_id;
                const shipInst = row.shipping_freight_usd + row.installation_usd;
                const extras = row.hidden_surcharges_usd + row.taxes_usd;
                return (
                  <React.Fragment key={row.proposal_id}>
                    <tr className="hover:bg-slate-800/40 transition">
                      <td className="py-3 px-3 font-mono text-slate-300">
                        #{row.rank_position}
                      </td>
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-white">{row.provider_name}</span>
                          {row.provider_alerts?.length > 0 && (
                            <ShieldAlert
                              className="w-4 h-4 text-rose-400 shrink-0"
                              title={row.provider_alerts.map((a) => a.message).join(' | ')}
                            />
                          )}
                        </div>
                        <div className="text-xs text-slate-500 font-mono">
                          {row.proposal_id}
                        </div>
                      </td>
                      <td className="py-3 px-3">
                        {row.status === 'valid' ? (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                            <CheckCircle2 className="w-3.5 h-3.5" /> Válida
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs bg-rose-500/15 text-rose-300 border border-rose-500/30">
                            <XCircle className="w-3.5 h-3.5" /> Descartada
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-3 text-right font-mono text-slate-300">
                        ${row.declared_total_usd.toLocaleString('en-US', { minimumFractionDigits: 2 })}
                      </td>
                      <td className="py-3 px-3 text-right font-mono text-slate-400">
                        ${shipInst.toLocaleString('en-US', { minimumFractionDigits: 2 })}
                      </td>
                      <td
                        className={`py-3 px-3 text-right font-mono ${
                          extras > 0 ? 'text-amber-300 font-semibold' : 'text-slate-500'
                        }`}
                      >
                        ${extras.toLocaleString('en-US', { minimumFractionDigits: 2 })}
                      </td>
                      <td className="py-3 px-3 text-right font-mono font-bold text-white">
                        ${row.tco_usd.toLocaleString('en-US', { minimumFractionDigits: 2 })}
                      </td>
                      <td className="py-3 px-3 text-right font-mono text-slate-300">
                        {row.status === 'valid' ? row.overall_score.toFixed(1) : '—'}
                      </td>
                      <td className="py-3 px-3 text-right">
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedId(isExpanded ? null : row.proposal_id)
                          }
                          className="text-slate-400 hover:text-white p-1"
                        >
                          {isExpanded ? (
                            <ChevronUp className="w-4 h-4" />
                          ) : (
                            <ChevronDown className="w-4 h-4" />
                          )}
                        </button>
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr className="bg-slate-950/80">
                        <td colSpan={9} className="p-4 space-y-3">
                          <div className="text-xs text-slate-300">
                            <span className="font-semibold text-white">Desglose paso a paso:</span>
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 mt-2">
                              {row.steps.map((s, idx) => (
                                <div
                                  key={idx}
                                  className="flex justify-between gap-2 px-3 py-1.5 rounded bg-slate-900 border border-slate-800"
                                >
                                  <span>{s.concept}</span>
                                  <span className="font-mono text-emerald-300">
                                    ${s.amount_usd}
                                  </span>
                                </div>
                              ))}
                            </div>
                          </div>
                          {row.discard_reasons?.length > 0 && (
                            <div className="text-xs text-rose-300 space-y-1">
                              <span className="font-semibold">Motivos de descarte:</span>
                              {row.discard_reasons.map((r, idx) => (
                                <div key={idx}>
                                  • <strong>{r.title}:</strong> {r.detail}
                                </div>
                              ))}
                            </div>
                          )}
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4 shadow-xl">
        <h3 className="text-base font-semibold text-white">
          Dictamen Detallado de Descarte ({discard_verdicts.length})
        </h3>
        {discard_verdicts.length === 0 ? (
          <p className="text-sm text-slate-400">
            Todas las propuestas evaluadas cumplieron los criterios obligatorios.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {discard_verdicts.map((v) => (
              <div
                key={v.proposal_id}
                className="rounded-xl bg-slate-950 border border-rose-500/30 p-4 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-white">{v.provider_name}</span>
                  <span className="text-xs font-mono text-rose-300">
                    Puesto #{v.rank_position}
                  </span>
                </div>
                <div className="text-xs font-mono text-slate-500">{v.proposal_id}</div>
                <ul className="space-y-1.5 pt-1 text-xs text-rose-200">
                  {v.reasons.map((r, idx) => (
                    <li key={idx}>
                      • <strong className="text-rose-300">{r.title}:</strong> {r.detail}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </section>

      <RagAndReviewPanel
        evaluationId={evaluation_id}
        comparativeTable={comparative_table}
        currentUser={currentUser}
      />
    </div>
  );
}
