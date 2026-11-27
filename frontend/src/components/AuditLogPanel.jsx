import React, { useEffect, useMemo, useState } from 'react';
import {
  ShieldCheck,
  AlertTriangle,
  RefreshCw,
  Copy,
  Check,
  Lock,
  Search,
} from 'lucide-react';
import { listAuditLogs } from '../api';
import { ROLE_META, cleanText, formatDateTime } from '../utils/format';

export function AuditLogPanel({ currentUser, onToast }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [verifiedAt, setVerifiedAt] = useState('');
  const [userFilter, setUserFilter] = useState('all');
  const [actionFilter, setActionFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [copiedId, setCopiedId] = useState(null);

  const load = async (manual = false) => {
    setError('');
    setLoading(true);
    try {
      const res = await listAuditLogs();
      setData(res);
      setVerifiedAt(new Date().toLocaleTimeString('es-VE'));
      if (manual) {
        onToast?.(
          res.chain_valid
            ? `Integridad verificada: ${res.total} hashes SHA-256 válidos.`
            : 'Alerta: discrepancia detectada en la cadena SHA-256.',
          res.chain_valid ? 'success' : 'error'
        );
      }
    } catch (err) {
      setError(err.message);
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (currentUser) load(false);
  }, [currentUser]);

  const entries = data?.entries || [];

  const { usersList, actionsList, filteredEntries } = useMemo(() => {
    const uSet = new Set();
    const aSet = new Set();
    for (const e of entries) {
      if (cleanText(e.username)) uSet.add(e.username);
      if (cleanText(e.action)) aSet.add(e.action);
    }
    const q = search.trim().toLowerCase();
    const list = entries.filter((row) => {
      if (userFilter !== 'all' && row.username !== userFilter) return false;
      if (actionFilter !== 'all' && row.action !== actionFilter) return false;
      if (!q) return true;
      return (
        cleanText(row.username).toLowerCase().includes(q) ||
        cleanText(row.action).toLowerCase().includes(q) ||
        cleanText(row.resource_id).toLowerCase().includes(q) ||
        cleanText(row.entry_hash).toLowerCase().includes(q)
      );
    });
    return {
      usersList: Array.from(uSet),
      actionsList: Array.from(aSet),
      filteredEntries: list,
    };
  }, [entries, userFilter, actionFilter, search]);

  const copyHash = async (id, hash) => {
    try {
      await navigator.clipboard.writeText(hash);
      setCopiedId(id);
      onToast?.('Hash SHA-256 copiado al portapapeles.', 'info');
      setTimeout(() => setCopiedId(null), 1500);
    } catch {
      // ignore
    }
  };

  return (
    <section className="space-y-6">
      {/* Banner de Estado Criptográfico */}
      <div
        className={`rounded-xl border p-6 flex flex-wrap items-center justify-between gap-4 shadow-sm ${
          error
            ? 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800'
            : data?.chain_valid
            ? 'bg-emerald-50 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800'
            : data
            ? 'bg-rose-50 dark:bg-rose-950/60 border-rose-200 dark:border-rose-800'
            : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800'
        }`}
      >
        <div className="flex items-start gap-3">
          <div
            className={`w-10 h-10 rounded-lg flex items-center justify-center border shrink-0 ${
              error
                ? 'bg-amber-50 border-amber-200 text-amber-800 dark:bg-amber-950/50 dark:border-amber-800 dark:text-amber-300'
                : data?.chain_valid
                ? 'bg-emerald-100 border-emerald-300 text-emerald-800 dark:bg-emerald-500/20 dark:border-emerald-500/40 dark:text-emerald-200'
                : 'bg-rose-100 border-rose-300 text-rose-800 dark:bg-rose-500/20 dark:border-rose-500/40 dark:text-rose-200'
            }`}
          >
            {error ? (
              <Lock className="w-5 h-5" />
            ) : data?.chain_valid ? (
              <ShieldCheck className="w-5 h-5" />
            ) : (
              <AlertTriangle className="w-5 h-5" />
            )}
          </div>
          <div>
            <h1 className="text-base sm:text-lg font-bold text-slate-900 dark:text-white">
              {error
                ? 'Bitácora y Seguridad (SHA-256 + Bóveda AES-256-GCM)'
                : data?.chain_valid
                ? 'Cadena de Hashes SHA-256 Íntegra · Bóveda AES-256-GCM Activa'
                : data
                ? 'ALERTA DE INTEGRIDAD: Cadena SHA-256 alterada'
                : 'Verificando Integridad Criptográfica...'}
            </h1>
            <p className="text-xs sm:text-sm text-slate-700 dark:text-slate-300 mt-0.5 tabular-nums">
              {data
                ? `${data.total} registro(s) encadenados verificados.${
                    verifiedAt ? ` Última verificación: ${verifiedAt}.` : ''
                  }`
                : 'Cada acción del agente y del comité queda encadenada criptográficamente en reposo.'}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => load(true)}
          disabled={loading}
          className="inline-flex items-center gap-2 h-10 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs sm:text-sm font-semibold shadow-sm transition disabled:opacity-60"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          <span>Verificar Integridad Ahora</span>
        </button>
      </div>

      {/* Contenido de Bitácora */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4 shadow-sm">
        {error ? (
          <div className="flex items-center gap-2.5 text-sm font-medium text-amber-900 dark:text-amber-100 bg-amber-50 dark:bg-amber-950/50 border border-amber-200 dark:border-amber-800 rounded-lg px-4 py-4">
            <AlertTriangle className="w-5 h-5 shrink-0" />
            <span>
              {error} (Esta vista requiere perfil <strong>Auditor</strong>,{' '}
              <strong>Evaluador</strong> o <strong>Comité de Adjudicación</strong>).
            </span>
          </div>
        ) : loading && entries.length === 0 ? (
          <div className="space-y-2.5" aria-busy="true">
            {[1, 2, 3, 4].map((i) => (
              <div
                key={i}
                className="h-10 rounded-lg bg-slate-100 dark:bg-slate-800/60 animate-pulse"
              />
            ))}
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-3">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <label htmlFor="audit-search" className="sr-only">
                  Filtrar bitácora
                </label>
                <input
                  id="audit-search"
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Filtrar por recurso, acción o hash SHA-256..."
                  className="w-full h-10 pl-9 pr-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 text-sm text-slate-900 dark:text-white"
                />
              </div>

              <select
                aria-label="Filtrar por usuario"
                value={userFilter}
                onChange={(e) => setUserFilter(e.target.value)}
                className="h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 text-xs text-slate-900 dark:text-white"
              >
                <option value="all">Todos los usuarios</option>
                {usersList.map((u) => (
                  <option key={u} value={u}>
                    Usuario: {u}
                  </option>
                ))}
              </select>

              <select
                aria-label="Filtrar por acción"
                value={actionFilter}
                onChange={(e) => setActionFilter(e.target.value)}
                className="h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 text-xs text-slate-900 dark:text-white"
              >
                <option value="all">Todas las acciones</option>
                {actionsList.map((a) => (
                  <option key={a} value={a}>
                    {a}
                  </option>
                ))}
              </select>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-xs uppercase text-slate-600 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950">
                  <tr>
                    <th className="py-3 px-3">ID</th>
                    <th className="py-3 px-3">Fecha / Hora</th>
                    <th className="py-3 px-3">Usuario / Rol</th>
                    <th className="py-3 px-3">Acción</th>
                    <th className="py-3 px-3">Recurso</th>
                    <th className="py-3 px-3 text-right">Hash SHA-256</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                  {filteredEntries.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-8 px-4 text-center">
                        <p className="text-sm text-slate-600 dark:text-slate-400">
                          Ningún evento de auditoría coincide con los filtros actuales.
                        </p>
                        {(search || userFilter !== 'all' || actionFilter !== 'all') && (
                          <button
                            type="button"
                            onClick={() => {
                              setSearch('');
                              setUserFilter('all');
                              setActionFilter('all');
                            }}
                            className="mt-3 h-8 px-3 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700 transition"
                          >
                            Limpiar filtros
                          </button>
                        )}
                      </td>
                    </tr>
                  ) : (
                    filteredEntries.map((row) => {
                      const roleMeta = ROLE_META[row.role];
                      const actionStr = cleanText(row.action, 'evento');
                      const resourceStr =
                        [cleanText(row.resource_type), cleanText(row.resource_id)]
                          .filter(Boolean)
                          .join(':') || '—';
                      const hashStr = cleanText(row.entry_hash);
                      return (
                        <tr
                          key={row.id}
                          className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition"
                        >
                          <td className="py-2.5 px-3 font-mono tabular-nums text-slate-600 dark:text-slate-400">
                            #{row.id}
                          </td>
                          <td className="py-2.5 px-3 font-mono tabular-nums text-slate-800 dark:text-slate-200 whitespace-nowrap">
                            {formatDateTime(row.timestamp)}
                          </td>
                          <td className="py-2.5 px-3">
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <span className="font-semibold text-slate-900 dark:text-white">
                                {cleanText(row.username, 'sistema')}
                              </span>
                              <span
                                className={`text-xs font-bold px-2 py-0.5 rounded border ${
                                  roleMeta?.cls ||
                                  'bg-slate-100 text-slate-800 border-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700'
                                }`}
                              >
                                {roleMeta?.badge || cleanText(row.role, 'sistema')}
                              </span>
                            </div>
                          </td>
                          <td
                            className="py-2.5 px-3 font-mono font-semibold text-indigo-700 dark:text-indigo-300 max-w-[180px] truncate"
                            title={actionStr}
                          >
                            {actionStr}
                          </td>
                          <td
                            className="py-2.5 px-3 font-mono text-slate-700 dark:text-slate-300 max-w-[220px] truncate"
                            title={resourceStr}
                          >
                            {resourceStr}
                          </td>
                          <td className="py-2.5 px-3 text-right font-mono tabular-nums">
                            {hashStr ? (
                              <button
                                type="button"
                                onClick={() => copyHash(row.id, hashStr)}
                                aria-label={`Copiar hash SHA-256 del registro ${row.id}`}
                                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-700 dark:bg-slate-950 dark:hover:bg-slate-800 dark:text-slate-300 border border-slate-200 dark:border-slate-700 transition"
                                title="Copiar hash SHA-256 completo"
                              >
                                <span>{hashStr.slice(0, 14)}…</span>
                                {copiedId === row.id ? (
                                  <Check className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                                ) : (
                                  <Copy className="w-3.5 h-3.5" />
                                )}
                              </button>
                            ) : (
                              <span className="text-slate-400">Sin hash</span>
                            )}
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
