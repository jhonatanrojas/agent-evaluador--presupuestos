import React, { useEffect, useMemo, useState } from 'react';
import {
  ShieldCheck,
  AlertTriangle,
  RefreshCw,
  Copy,
  Check,
  Lock,
  Search,
  LogIn,
} from 'lucide-react';
import { listAuditLogs } from '../api';
import { ROLE_META, cleanText, formatDateTime } from '../utils/format';

export function AuditLogPanel({ currentUser, onOpenLogin }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [verifiedAt, setVerifiedAt] = useState('');
  const [userFilter, setUserFilter] = useState('all');
  const [actionFilter, setActionFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [copiedId, setCopiedId] = useState(null);

  const load = async () => {
    setError('');
    setLoading(true);
    try {
      const res = await listAuditLogs();
      setData(res);
      setVerifiedAt(new Date().toLocaleTimeString('es-VE'));
    } catch (err) {
      setError(err.message);
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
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
      setTimeout(() => setCopiedId(null), 1500);
    } catch {
      // ignore
    }
  };

  return (
    <section className="space-y-5">
      {/* Banner superior de Verificación Criptográfica */}
      <div
        className={`rounded-2xl border p-5 flex flex-wrap items-center justify-between gap-4 shadow-sm ${
          error
            ? 'bg-white dark:bg-slate-900/90 border-slate-200 dark:border-slate-800'
            : data?.chain_valid
            ? 'bg-emerald-50/90 dark:bg-emerald-950/30 border-emerald-300 dark:border-emerald-500/40'
            : data
            ? 'bg-rose-50 dark:bg-rose-950/40 border-rose-300 dark:border-rose-500/50'
            : 'bg-white dark:bg-slate-900/90 border-slate-200 dark:border-slate-800'
        }`}
      >
        <div className="flex items-start gap-3">
          <div
            className={`w-10 h-10 rounded-xl flex items-center justify-center border shrink-0 ${
              error
                ? 'bg-amber-50 border-amber-200 text-amber-600 dark:bg-amber-500/15 dark:border-amber-500/30 dark:text-amber-400'
                : data?.chain_valid
                ? 'bg-emerald-100 border-emerald-300 text-emerald-700 dark:bg-emerald-500/20 dark:border-emerald-500/40 dark:text-emerald-300'
                : 'bg-rose-100 border-rose-300 text-rose-700 dark:bg-rose-500/20 dark:border-rose-500/40 dark:text-rose-300'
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
            <h2 className="text-base sm:text-lg font-bold text-slate-900 dark:text-white">
              {error
                ? 'Bitácora Inmutable de Auditoría (SHA-256 + AES-256-GCM)'
                : data?.chain_valid
                ? '✅ Cadena de Hashes SHA-256 Íntegra · Almacenamiento AES-256-GCM Activo'
                : data
                ? '🚨 ALERTA DE INTEGRIDAD: Cadena SHA-256 alterada'
                : 'Verificando Integridad Criptográfica...'}
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">
              {data
                ? `${data.total} registro(s) encadenados verificados.${
                    verifiedAt ? ` Última verificación: ${verifiedAt}.` : ''
                  }`
                : 'Cada acción del agente y del comité queda encadenada criptográficamente.'}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 dark:bg-blue-600 dark:hover:bg-blue-500 text-white text-xs font-semibold shadow-sm transition"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Verificar Integridad Ahora
        </button>
      </div>

      {/* Contenido de Bitácora */}
      <div className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 space-y-4 shadow-sm dark:shadow-xl">
        {error ? (
          <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30 rounded-xl px-4 py-4">
            <div className="flex items-center gap-2.5">
              <AlertTriangle className="w-5 h-5 shrink-0" />
              <span>
                {error} (Inicia sesión con rol <strong>Auditor</strong>,{' '}
                <strong>Evaluador</strong> o <strong>Comité Aprobador</strong>).
              </span>
            </div>
            {onOpenLogin && (
              <button
                type="button"
                onClick={onOpenLogin}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold"
              >
                <LogIn className="w-3.5 h-3.5" />
                Iniciar Sesión
              </button>
            )}
          </div>
        ) : (
          <>
            {/* Filtros */}
            <div className="flex flex-wrap items-center gap-3">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Filtrar por recurso, acción o hash..."
                  className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 text-xs text-slate-900 dark:text-white focus:outline-none focus:border-blue-500"
                />
              </div>

              <select
                value={userFilter}
                onChange={(e) => setUserFilter(e.target.value)}
                className="rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs text-slate-900 dark:text-white"
              >
                <option value="all">Todos los usuarios</option>
                {usersList.map((u) => (
                  <option key={u} value={u}>
                    Usuario: {u}
                  </option>
                ))}
              </select>

              <select
                value={actionFilter}
                onChange={(e) => setActionFilter(e.target.value)}
                className="rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs text-slate-900 dark:text-white"
              >
                <option value="all">Todas las acciones</option>
                {actionsList.map((a) => (
                  <option key={a} value={a}>
                    {a}
                  </option>
                ))}
              </select>
            </div>

            {/* Tabla limpia */}
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-[11px] uppercase text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/60">
                  <tr>
                    <th className="py-2.5 px-3">ID</th>
                    <th className="py-2.5 px-3">Fecha / Hora</th>
                    <th className="py-2.5 px-3">Usuario / Rol</th>
                    <th className="py-2.5 px-3">Acción</th>
                    <th className="py-2.5 px-3">Recurso</th>
                    <th className="py-2.5 px-3 text-right">Hash SHA-256</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800/70">
                  {filteredEntries.map((row) => {
                    const roleMeta = ROLE_META[row.role];
                    return (
                      <tr
                        key={row.id}
                        className="hover:bg-slate-50 dark:hover:bg-slate-800/30 transition"
                      >
                        <td className="py-2.5 px-3 font-mono text-slate-500 dark:text-slate-400">
                          #{row.id}
                        </td>
                        <td className="py-2.5 px-3 font-mono text-slate-700 dark:text-slate-300 whitespace-nowrap">
                          {formatDateTime(row.timestamp)}
                        </td>
                        <td className="py-2.5 px-3">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="font-semibold text-slate-900 dark:text-white">
                              {cleanText(row.username, 'sistema')}
                            </span>
                            <span
                              className={`text-[10px] font-bold px-1.5 py-0.5 rounded border ${
                                roleMeta?.cls ||
                                'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700'
                              }`}
                            >
                              {roleMeta?.badge || cleanText(row.role, 'sistema')}
                            </span>
                          </div>
                        </td>
                        <td className="py-2.5 px-3 font-mono font-semibold text-blue-700 dark:text-cyan-300">
                          {cleanText(row.action)}
                        </td>
                        <td className="py-2.5 px-3 font-mono text-slate-700 dark:text-slate-300">
                          {cleanText(row.resource_type)}:{cleanText(row.resource_id)}
                        </td>
                        <td className="py-2.5 px-3 text-right font-mono">
                          <button
                            type="button"
                            onClick={() => copyHash(row.id, row.entry_hash)}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100 hover:bg-slate-200 text-slate-600 dark:bg-slate-950 dark:hover:bg-slate-800 dark:text-slate-400 border border-slate-200 dark:border-slate-800 transition"
                            title="Copiar hash SHA-256 completo"
                          >
                            <span>{cleanText(row.entry_hash).slice(0, 14)}…</span>
                            {copiedId === row.id ? (
                              <Check className="w-3 h-3 text-emerald-600 dark:text-emerald-400" />
                            ) : (
                              <Copy className="w-3 h-3" />
                            )}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
