import React, { useEffect, useState } from 'react';
import { ShieldCheck, AlertTriangle } from 'lucide-react';
import { listAuditLogs } from '../api';

export function AuditLogPanel({ currentUser }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  const load = async () => {
    setError('');
    try {
      const res = await listAuditLogs();
      setData(res);
    } catch (err) {
      setError(err.message);
      setData(null);
    }
  };

  useEffect(() => {
    load();
  }, [currentUser]);

  return (
    <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4 shadow-xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="w-5 h-5 text-cyan-400" />
          <h2 className="text-lg font-semibold text-white">
            Bitácora Inmutable de Auditoría (SHA-256 + AES-256-GCM)
          </h2>
        </div>

        {data && (
          <span
            className={`text-xs px-3 py-1 rounded-full border font-medium ${
              data.chain_valid
                ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300'
                : 'bg-rose-500/15 border-rose-500/30 text-rose-300'
            }`}
          >
            {data.chain_valid
              ? `Cadena SHA-256 Íntegra (${data.total} registros)`
              : 'ALERTA: Cadena de auditoría alterada'}
          </span>
        )}
      </div>

      {error ? (
        <div className="flex items-center gap-2 text-sm text-amber-200 bg-amber-500/10 border border-amber-500/30 rounded-xl px-4 py-3">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error} (Usa Iniciar Sesión con rol Auditor, Evaluador o Aprobador).</span>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-slate-400 uppercase border-b border-slate-800">
              <tr>
                <th className="py-2.5 px-3">ID</th>
                <th className="py-2.5 px-3">Fecha/Hora</th>
                <th className="py-2.5 px-3">Usuario (Rol)</th>
                <th className="py-2.5 px-3">Acción</th>
                <th className="py-2.5 px-3">Recurso</th>
                <th className="py-2.5 px-3">Hash SHA-256</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 font-mono">
              {(data?.entries || []).map((row) => (
                <tr key={row.id} className="hover:bg-slate-800/30">
                  <td className="py-2 px-3 text-slate-400">#{row.id}</td>
                  <td className="py-2 px-3 text-slate-300">{row.timestamp}</td>
                  <td className="py-2 px-3 text-white">
                    {row.username} <span className="text-slate-400">({row.role})</span>
                  </td>
                  <td className="py-2 px-3 text-cyan-300">{row.action}</td>
                  <td className="py-2 px-3 text-slate-300">
                    {row.resource_type}:{row.resource_id}
                  </td>
                  <td className="py-2 px-3 text-slate-500">
                    {row.entry_hash.slice(0, 16)}…
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
