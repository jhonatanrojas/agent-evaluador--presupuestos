import React, { useEffect, useMemo, useState } from 'react';
import {
  Building2,
  ShieldAlert,
  AlertTriangle,
  Search,
  Plus,
  MapPin,
  Phone,
  FileBadge,
  X,
  ExternalLink,
  CheckCircle2,
  XCircle,
  RefreshCw,
  Edit3,
  Save,
} from 'lucide-react';
import {
  createProvider,
  getProviderDetail,
  listProviders,
  updateProvider,
} from '../api';
import {
  DISCARD_CAUSE_META,
  cleanText,
  formatDateTime,
  formatUsd,
} from '../utils/format';

const FILTERS = [
  { id: 'all', label: 'Todos' },
  { id: 'trusted', label: '✅ Confiables' },
  { id: 'issues', label: '⚠️ Con Sobreprecio/Errores' },
  { id: 'injection', label: '🚨 Alerta Prompt Injection' },
];

export function ProvidersPanel({ currentUser, onOpenEvaluation, onOpenLogin }) {
  const [providers, setProviders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('all');

  const [createOpen, setCreateOpen] = useState(false);
  const [newForm, setNewForm] = useState({ name: '', rif: '', city: '', contact: '' });
  const [createError, setCreateError] = useState('');
  const [creating, setCreating] = useState(false);

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detail, setDetail] = useState(null);
  const [editMode, setEditMode] = useState(false);
  const [editForm, setEditForm] = useState({ name: '', rif: '', city: '', contact: '' });
  const [editStatus, setEditStatus] = useState('');

  const [loadError, setLoadError] = useState('');

  const load = async () => {
    if (!currentUser) {
      setProviders([]);
      setLoadError('');
      setLoading(false);
      return;
    }
    setLoading(true);
    setLoadError('');
    try {
      const data = await listProviders();
      setProviders(data.providers || []);
    } catch (err) {
      setLoadError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [currentUser]);

  const filteredProviders = useMemo(() => {
    const q = search.trim().toLowerCase();
    return providers.filter((p) => {
      const name = cleanText(p.name).toLowerCase();
      const rif = cleanText(p.rif).toLowerCase();
      const city = cleanText(p.city).toLowerCase();
      const matchesQ = !q || name.includes(q) || rif.includes(q) || city.includes(q);
      if (!matchesQ) return false;

      if (filter === 'trusted') {
        return (
          (p.discarded_participations || 0) === 0 &&
          (p.prompt_injection_incidents || 0) === 0 &&
          (p.alerts?.length || 0) === 0
        );
      }
      if (filter === 'issues') {
        return (
          (p.overprice_incidents || 0) > 0 ||
          (p.arithmetic_incidents || 0) > 0 ||
          (p.other_discard_incidents || 0) > 0
        );
      }
      if (filter === 'injection') {
        return (p.prompt_injection_incidents || 0) > 0;
      }
      return true;
    });
  }, [providers, search, filter]);

  const openProviderDrawer = async (providerId) => {
    setDrawerOpen(true);
    setDetailLoading(true);
    setEditMode(false);
    setEditStatus('');
    try {
      const d = await getProviderDetail(providerId);
      setDetail(d);
      setEditForm({
        name: cleanText(d.name),
        rif: cleanText(d.rif),
        city: cleanText(d.city),
        contact: cleanText(d.contact),
      });
    } catch {
      setDetail(null);
    } finally {
      setDetailLoading(false);
    }
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    setCreateError('');
    setCreating(true);
    try {
      await createProvider(newForm);
      setNewForm({ name: '', rif: '', city: '', contact: '' });
      setCreateOpen(false);
      await load();
    } catch (err) {
      setCreateError(err.message);
    } finally {
      setCreating(false);
    }
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    if (!detail) return;
    setEditStatus('');
    if (!currentUser) {
      setEditStatus('Inicia sesión como Cargador, Evaluador o Aprobador para editar.');
      return;
    }
    try {
      const updated = await updateProvider(detail.provider_id, editForm);
      setDetail((prev) => ({ ...prev, ...updated }));
      setEditMode(false);
      setEditStatus('Ficha actualizada y cifrada en bóveda.');
      await load();
    } catch (err) {
      setEditStatus(err.message);
    }
  };

  return (
    <section className="bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 space-y-5 shadow-sm dark:shadow-xl">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-emerald-50 dark:bg-emerald-500/15 border border-emerald-200 dark:border-emerald-500/30 flex items-center justify-center text-emerald-600 dark:text-emerald-400">
            <Building2 className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              Directorio y Antecedentes de Proveedores
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {providers.length} proveedor(es) registrados · Trazabilidad histórica y alertas de riesgo
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setCreateOpen(true)}
            className="inline-flex items-center gap-1.5 text-xs px-3.5 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 dark:hover:bg-blue-500 text-white font-semibold shadow-sm transition"
          >
            <Plus className="w-4 h-4" />
            Registrar Proveedor
          </button>
          <button
            type="button"
            onClick={load}
            className="inline-flex items-center gap-1.5 text-xs px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 dark:border-slate-700 font-medium transition"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Actualizar
          </button>
        </div>
      </div>

      {/* Buscador y Filtros */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[240px] max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Buscar por razón social, RIF o ciudad..."
            className="w-full pl-9 pr-3.5 py-2 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 text-xs sm:text-sm text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:border-blue-500"
          />
        </div>

        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilter(f.id)}
              className={`text-xs px-3 py-1.5 rounded-xl border font-semibold transition ${
                filter === f.id
                  ? 'bg-blue-600 text-white border-blue-600 shadow-sm'
                  : 'bg-slate-50 text-slate-700 border-slate-200 hover:border-slate-300 dark:bg-slate-950 dark:text-slate-300 dark:border-slate-800 dark:hover:border-slate-700'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {/* Lista de tarjetas */}
      {!currentUser ? (
        <div className="rounded-xl border border-amber-300 dark:border-amber-700/60 bg-amber-50 dark:bg-amber-950/30 p-6 text-center space-y-3">
          <p className="text-sm font-medium text-amber-900 dark:text-amber-200">
            Inicia sesión con tu perfil institucional RBAC para acceder al directorio cifrado de proveedores.
          </p>
          {onOpenLogin && (
            <button
              type="button"
              onClick={onOpenLogin}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold transition"
            >
              Iniciar Sesión RBAC
            </button>
          )}
        </div>
      ) : loadError ? (
        <div className="text-xs text-rose-900 font-semibold dark:text-rose-200 bg-rose-50 dark:bg-rose-950/60 border border-rose-300 dark:border-rose-800 rounded-xl px-3.5 py-2.5">
          {loadError}
        </div>
      ) : loading ? (
        <p className="text-sm text-slate-500 dark:text-slate-400">Cargando directorio...</p>
      ) : filteredProviders.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-sm text-slate-500 dark:text-slate-400">
          {providers.length === 0
            ? 'Los proveedores se registran automáticamente al completar cada evaluación o mediante «+ Registrar Proveedor».'
            : 'Ningún proveedor coincide con el filtro o búsqueda actual.'}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filteredProviders.map((prov) => {
            const total = Math.max(1, prov.total_participations || 0);
            const validPct = Math.round(((prov.valid_participations || 0) / total) * 100);
            const hasAlerts = prov.alerts?.length > 0;

            return (
              <button
                key={prov.provider_id}
                type="button"
                onClick={() => openProviderDrawer(prov.provider_id)}
                className={`text-left rounded-2xl bg-slate-50/70 hover:bg-white dark:bg-slate-950 dark:hover:bg-slate-950/80 p-4 border space-y-3 transition shadow-sm hover:shadow-md ${
                  hasAlerts
                    ? 'border-rose-300 dark:border-rose-500/40'
                    : 'border-slate-200 hover:border-blue-300 dark:border-slate-800 dark:hover:border-blue-500/40'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h3 className="font-bold text-slate-900 dark:text-white truncate">
                      {cleanText(prov.name, 'Proveedor sin nombre')}
                    </h3>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600 dark:text-slate-400 mt-1">
                      <span className="inline-flex items-center gap-1 font-mono">
                        <FileBadge className="w-3.5 h-3.5 text-slate-400" />
                        {cleanText(prov.rif, 'Sin RIF registrado')}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="w-3.5 h-3.5 text-slate-400" />
                        {cleanText(prov.city, 'Sin ubicación registrada')}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Phone className="w-3.5 h-3.5 text-slate-400" />
                        {cleanText(prov.contact, 'Sin contacto registrado')}
                      </span>
                    </div>
                  </div>
                  <div className="text-right text-xs font-mono shrink-0">
                    <span className="text-emerald-700 dark:text-emerald-300 font-bold">
                      {prov.valid_participations || 0} vál.
                    </span>{' '}
                    /{' '}
                    <span className="text-rose-700 dark:text-rose-300 font-bold">
                      {prov.discarded_participations || 0} desc.
                    </span>
                  </div>
                </div>

                {/* Barra visual de confiabilidad */}
                <div className="space-y-1">
                  <div className="flex justify-between text-[10px] font-semibold text-slate-500 dark:text-slate-400">
                    <span>Confiabilidad histórica</span>
                    <span className="font-mono">
                      {prov.total_participations > 0 ? `${validPct}% válidas` : 'Sin participaciones aún'}
                    </span>
                  </div>
                  <div className="h-1.5 rounded-full bg-rose-200 dark:bg-rose-950/60 overflow-hidden">
                    <div
                      className="h-full bg-emerald-500 rounded-full transition-all"
                      style={{
                        width: `${prov.total_participations > 0 ? validPct : 100}%`,
                        opacity: prov.total_participations > 0 ? 1 : 0.25,
                      }}
                    />
                  </div>
                </div>

                {hasAlerts && (
                  <div className="space-y-1.5 pt-1">
                    {prov.alerts.map((al, idx) => (
                      <div
                        key={idx}
                        className={`flex items-start gap-2 text-xs px-2.5 py-1.5 rounded-xl border ${
                          al.level === 'critical'
                            ? 'bg-rose-50 border-rose-200 text-rose-800 dark:bg-rose-500/15 dark:border-rose-500/40 dark:text-rose-200'
                            : 'bg-amber-50 border-amber-200 text-amber-800 dark:bg-amber-500/10 dark:border-amber-500/30 dark:text-amber-200'
                        }`}
                      >
                        {al.level === 'critical' ? (
                          <ShieldAlert className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
                        ) : (
                          <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
                        )}
                        <span>{cleanText(al.message)}</span>
                      </div>
                    ))}
                  </div>
                )}
              </button>
            );
          })}
        </div>
      )}

      {/* Modal Registrar Proveedor */}
      {createOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 dark:bg-slate-950/80 backdrop-blur-sm p-4"
          onClick={() => setCreateOpen(false)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-2xl p-6 space-y-4 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-slate-900 dark:text-white">
                Registrar Nuevo Proveedor
              </h3>
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700 dark:hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Nombre / Razón Social *
                </label>
                <input
                  type="text"
                  required
                  value={newForm.name}
                  onChange={(e) => setNewForm({ ...newForm, name: e.target.value })}
                  placeholder="Ej. Soluciones Tecnológicas Caracas C.A."
                  className="w-full rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm text-slate-900 dark:text-white"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                    RIF
                  </label>
                  <input
                    type="text"
                    value={newForm.rif}
                    onChange={(e) => setNewForm({ ...newForm, rif: e.target.value })}
                    placeholder="J-12345678-9"
                    className="w-full rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm text-slate-900 dark:text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                    Ubicación
                  </label>
                  <input
                    type="text"
                    value={newForm.city}
                    onChange={(e) => setNewForm({ ...newForm, city: e.target.value })}
                    placeholder="Caracas, Venezuela"
                    className="w-full rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm text-slate-900 dark:text-white"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Contacto (cifrado AES-256-GCM)
                </label>
                <input
                  type="text"
                  value={newForm.contact}
                  onChange={(e) => setNewForm({ ...newForm, contact: e.target.value })}
                  placeholder="Teléfono o correo electrónico"
                  className="w-full rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 py-2 text-sm text-slate-900 dark:text-white"
                />
              </div>
              {createError && (
                <div className="text-xs text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 rounded-xl px-3 py-2">
                  {createError}
                </div>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold"
                >
                  {creating ? 'Guardando...' : 'Guardar Proveedor'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Drawer Historial del Proveedor */}
      {drawerOpen && (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-slate-900/55 dark:bg-slate-950/75 backdrop-blur-sm"
          onClick={() => setDrawerOpen(false)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-2xl h-full bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col overflow-hidden"
          >
            <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3 bg-slate-50/80 dark:bg-slate-950/60">
              <div className="min-w-0">
                <span className="text-[11px] uppercase tracking-wider font-bold text-emerald-700 dark:text-emerald-400">
                  Expediente de Proveedor
                </span>
                <h3 className="text-lg font-bold text-slate-900 dark:text-white truncate">
                  {detail ? cleanText(detail.name, 'Proveedor') : 'Cargando...'}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setDrawerOpen(false)}
                className="p-2 rounded-xl text-slate-400 hover:text-slate-800 dark:hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-6">
              {detailLoading ? (
                <p className="text-sm text-slate-500 dark:text-slate-400">
                  Cargando historial cifrado...
                </p>
              ) : !detail ? (
                <p className="text-sm text-rose-600 dark:text-rose-300">
                  No se pudo cargar el detalle del proveedor.
                </p>
              ) : (
                <>
                  {/* Ficha / Edición */}
                  <div className="rounded-2xl p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                        Datos Institucionales
                      </span>
                      <button
                        type="button"
                        onClick={() => setEditMode((v) => !v)}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                        {editMode ? 'Cancelar edición' : 'Editar ficha'}
                      </button>
                    </div>

                    {editMode ? (
                      <form onSubmit={handleSaveEdit} className="space-y-2.5">
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                          <input
                            type="text"
                            value={editForm.name}
                            onChange={(e) =>
                              setEditForm({ ...editForm, name: e.target.value })
                            }
                            placeholder="Nombre"
                            className="rounded-xl bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs text-slate-900 dark:text-white"
                          />
                          <input
                            type="text"
                            value={editForm.rif}
                            onChange={(e) =>
                              setEditForm({ ...editForm, rif: e.target.value })
                            }
                            placeholder="RIF"
                            className="rounded-xl bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs text-slate-900 dark:text-white"
                          />
                          <input
                            type="text"
                            value={editForm.city}
                            onChange={(e) =>
                              setEditForm({ ...editForm, city: e.target.value })
                            }
                            placeholder="Ubicación"
                            className="rounded-xl bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs text-slate-900 dark:text-white"
                          />
                          <input
                            type="text"
                            value={editForm.contact}
                            onChange={(e) =>
                              setEditForm({ ...editForm, contact: e.target.value })
                            }
                            placeholder="Contacto"
                            className="rounded-xl bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs text-slate-900 dark:text-white"
                          />
                        </div>
                        <div className="flex items-center justify-between gap-2">
                          {!currentUser && onOpenLogin && (
                            <button
                              type="button"
                              onClick={onOpenLogin}
                              className="text-xs text-blue-600 dark:text-blue-400 underline"
                            >
                              Iniciar sesión para guardar
                            </button>
                          )}
                          <button
                            type="submit"
                            className="ml-auto inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                          >
                            <Save className="w-3.5 h-3.5" /> Guardar cambios
                          </button>
                        </div>
                      </form>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                        <div>
                          <span className="text-slate-500 dark:text-slate-400">RIF: </span>
                          <strong className="font-mono text-slate-900 dark:text-white">
                            {cleanText(detail.rif, 'Sin RIF registrado')}
                          </strong>
                        </div>
                        <div>
                          <span className="text-slate-500 dark:text-slate-400">Ubicación: </span>
                          <strong className="text-slate-900 dark:text-white">
                            {cleanText(detail.city, 'Sin ubicación registrada')}
                          </strong>
                        </div>
                        <div>
                          <span className="text-slate-500 dark:text-slate-400">Contacto: </span>
                          <strong className="text-slate-900 dark:text-white">
                            {cleanText(detail.contact, 'Sin contacto registrado')}
                          </strong>
                        </div>
                        <div>
                          <span className="text-slate-500 dark:text-slate-400">
                            Participaciones:{' '}
                          </span>
                          <strong className="text-slate-900 dark:text-white">
                            {detail.total_participations} ({detail.valid_participations} válidas /{' '}
                            {detail.discarded_participations} descartadas)
                          </strong>
                        </div>
                      </div>
                    )}

                    {editStatus && (
                      <div className="text-xs text-blue-700 dark:text-blue-300">
                        {editStatus}
                      </div>
                    )}
                  </div>

                  {/* Historial de procesos */}
                  <div className="space-y-3">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                      Historial Completo de Procesos ({detail.history?.length || 0})
                    </h4>
                    {(detail.history || []).length === 0 ? (
                      <p className="text-xs text-slate-500 dark:text-slate-400">
                        Este proveedor aún no ha participado en evaluaciones registradas.
                      </p>
                    ) : (
                      <div className="space-y-3">
                        {detail.history.map((h, idx) => (
                          <div
                            key={idx}
                            className="rounded-xl p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-2"
                          >
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <div>
                                <div className="font-bold text-sm text-slate-900 dark:text-white">
                                  {cleanText(h.project_name, h.project_id)}
                                </div>
                                <div className="text-[11px] text-slate-500 dark:text-slate-400 font-mono">
                                  {h.proposal_id} · {formatDateTime(h.recorded_at)}
                                </div>
                              </div>
                              <div className="flex items-center gap-2">
                                <span className="text-xs font-mono font-bold text-slate-900 dark:text-white">
                                  TCO {formatUsd(h.tco_usd)}
                                </span>
                                {h.status === 'valid' ? (
                                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30">
                                    <CheckCircle2 className="w-3 h-3" /> Aprobada
                                  </span>
                                ) : (
                                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-rose-50 text-rose-700 border border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30">
                                    <XCircle className="w-3 h-3" /> Descartada
                                  </span>
                                )}
                              </div>
                            </div>

                            {h.discard_codes?.length > 0 && (
                              <div className="flex flex-wrap gap-1.5 pt-1">
                                {h.discard_codes.map((code) => {
                                  const meta = DISCARD_CAUSE_META[code] || {
                                    label: code,
                                    icon: '⚠️',
                                    cls: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30',
                                  };
                                  return (
                                    <span
                                      key={code}
                                      className={`inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded border ${meta.cls}`}
                                    >
                                      <span>{meta.icon}</span>
                                      <span>{meta.label}</span>
                                    </span>
                                  );
                                })}
                              </div>
                            )}

                            {h.evaluation_id && onOpenEvaluation && (
                              <div className="pt-1 flex justify-end">
                                <button
                                  type="button"
                                  onClick={() => {
                                    setDrawerOpen(false);
                                    onOpenEvaluation(h.evaluation_id);
                                  }}
                                  className="inline-flex items-center gap-1 text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline"
                                >
                                  <ExternalLink className="w-3.5 h-3.5" />
                                  Abrir Expediente del Proceso
                                </button>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
