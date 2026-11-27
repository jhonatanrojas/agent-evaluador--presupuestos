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
  Lock,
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
  { id: 'trusted', label: 'Confiables' },
  { id: 'issues', label: 'Sobreprecio / Errores' },
  { id: 'injection', label: 'Alerta Prompt Injection' },
];

export function ProvidersPanel({ currentUser, onOpenEvaluation, onToast, onProvidersLoaded }) {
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

  const canWriteProviders =
    currentUser?.role === 'cargador' ||
    currentUser?.role === 'evaluador' ||
    currentUser?.role === 'aprobador';

  const load = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const data = await listProviders();
      const list = data.providers || [];
      setProviders(list);
      onProvidersLoaded?.(list);
    } catch (err) {
      setLoadError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (currentUser) load();
  }, [currentUser]);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') {
        setCreateOpen(false);
        setDrawerOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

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
      onToast?.('Proveedor registrado y cifrado en bóveda AES-256-GCM.', 'success');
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
    try {
      const updated = await updateProvider(detail.provider_id, editForm);
      setDetail((prev) => ({ ...prev, ...updated }));
      setEditMode(false);
      setEditStatus('Ficha actualizada y cifrada en bóveda.');
      onToast?.('Ficha del proveedor actualizada.', 'success');
      await load();
    } catch (err) {
      setEditStatus(err.message);
    }
  };

  return (
    <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-emerald-50 dark:bg-emerald-500/15 border border-emerald-200 dark:border-emerald-500/30 flex items-center justify-center text-emerald-700 dark:text-emerald-300">
            <Building2 className="w-5 h-5" strokeWidth={1.75} />
          </div>
          <div>
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">
              Directorio y Antecedentes de Proveedores
            </h1>
            <p className="text-xs text-slate-600 dark:text-slate-400 tabular-nums">
              {providers.length} proveedor(es) registrados · Historial de cumplimiento y alertas de riesgo
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={!canWriteProviders}
            title={
              !canWriteProviders
                ? 'Rol Auditor: acceso de consulta y verificación (solo lectura)'
                : undefined
            }
            onClick={() => setCreateOpen(true)}
            className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-200 disabled:text-slate-500 dark:disabled:bg-slate-800 dark:disabled:text-slate-400 text-white text-xs font-semibold shadow-sm transition"
          >
            {canWriteProviders ? <Plus className="w-4 h-4" /> : <Lock className="w-3.5 h-3.5" />}
            <span>Registrar Proveedor</span>
          </button>
          <button
            type="button"
            onClick={load}
            disabled={loading}
            className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg bg-white hover:bg-slate-50 text-slate-700 border border-slate-300 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 dark:border-slate-700 text-xs font-semibold transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Actualizar</span>
          </button>
        </div>
      </div>

      {/* Buscador y Filtros */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[240px] max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <label htmlFor="providers-search" className="sr-only">
            Buscar proveedores
          </label>
          <input
            id="providers-search"
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Buscar por razón social, RIF o ciudad..."
            className="w-full h-10 pl-9 pr-3.5 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 text-sm text-slate-900 dark:text-white placeholder:text-slate-400"
          />
        </div>

        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilter(f.id)}
              className={`h-9 text-xs px-3 rounded-lg border font-semibold transition ${
                filter === f.id
                  ? 'bg-indigo-600 text-white border-indigo-600 shadow-sm'
                  : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50 dark:bg-slate-950 dark:text-slate-300 dark:border-slate-800 dark:hover:bg-slate-800'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {loadError ? (
        <div className="text-xs text-rose-900 font-semibold dark:text-rose-100 bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 rounded-lg px-3.5 py-2.5">
          {loadError}
        </div>
      ) : loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4" aria-busy="true">
          {[1, 2, 3, 4].map((idx) => (
            <div
              key={idx}
              className="h-36 rounded-xl bg-slate-100 dark:bg-slate-800/60 animate-pulse border border-slate-200 dark:border-slate-800"
            />
          ))}
        </div>
      ) : filteredProviders.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-sm text-slate-600 dark:text-slate-400 space-y-3">
          <p>
            {providers.length === 0
              ? 'Los proveedores se registran automáticamente al completar cada evaluación.'
              : 'Ningún proveedor coincide con el filtro o búsqueda actual.'}
          </p>
          {providers.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setSearch('');
                setFilter('all');
              }}
              className="h-9 px-3.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-700 transition"
            >
              Limpiar filtros
            </button>
          )}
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
                className={`text-left rounded-xl bg-white hover:bg-slate-50 dark:bg-slate-950 dark:hover:bg-slate-900 p-4 border space-y-3 transition shadow-sm ${
                  hasAlerts
                    ? 'border-rose-300 dark:border-rose-700'
                    : 'border-slate-200 hover:border-indigo-300 dark:border-slate-800 dark:hover:border-indigo-500/40'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h2 className="font-bold text-base text-slate-900 dark:text-white truncate">
                      {cleanText(prov.name, 'Proveedor sin nombre')}
                    </h2>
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
                        {cleanText(prov.contact, 'Sin contacto')}
                      </span>
                    </div>
                  </div>
                  <div className="text-right text-xs font-mono tabular-nums shrink-0">
                    <span className="text-emerald-800 dark:text-emerald-300 font-bold">
                      {prov.valid_participations || 0} vál.
                    </span>{' '}
                    /{' '}
                    <span className="text-rose-800 dark:text-rose-300 font-bold">
                      {prov.discarded_participations || 0} desc.
                    </span>
                  </div>
                </div>

                <div className="space-y-1">
                  <div className="flex justify-between text-xs font-semibold text-slate-600 dark:text-slate-400">
                    <span>Confiabilidad histórica</span>
                    <span className="font-mono tabular-nums">
                      {prov.total_participations > 0 ? `${validPct}% válidas` : 'Sin participaciones'}
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-rose-100 dark:bg-rose-950/60 overflow-hidden">
                    <div
                      className="h-full bg-emerald-600 dark:bg-emerald-500 rounded-full transition-all"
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
                        className={`flex items-start gap-2 text-xs px-3 py-2 rounded-lg border font-medium ${
                          al.level === 'critical'
                            ? 'bg-rose-50 border-rose-200 text-rose-900 dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-100'
                            : 'bg-amber-50 border-amber-200 text-amber-900 dark:bg-amber-950/50 dark:border-amber-800 dark:text-amber-100'
                        }`}
                      >
                        {al.level === 'critical' ? (
                          <ShieldAlert className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" />
                        ) : (
                          <AlertTriangle className="w-4 h-4 text-amber-700 dark:text-amber-400 shrink-0 mt-0.5" />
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
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 dark:bg-slate-950/80 backdrop-blur-sm p-4"
          onClick={() => setCreateOpen(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Registrar nuevo proveedor"
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl p-6 space-y-4 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900 dark:text-white">
                Registrar Nuevo Proveedor
              </h3>
              <button
                type="button"
                aria-label="Cerrar modal"
                onClick={() => setCreateOpen(false)}
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3">
              <div>
                <label htmlFor="prov-new-name" className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Nombre / Razón Social *
                </label>
                <input
                  id="prov-new-name"
                  type="text"
                  required
                  value={newForm.name}
                  onChange={(e) => setNewForm({ ...newForm, name: e.target.value })}
                  placeholder="Ej. Soluciones Tecnológicas Caracas C.A."
                  className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 text-sm text-slate-900 dark:text-white"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="prov-new-rif" className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                    RIF
                  </label>
                  <input
                    id="prov-new-rif"
                    type="text"
                    value={newForm.rif}
                    onChange={(e) => setNewForm({ ...newForm, rif: e.target.value })}
                    placeholder="J-12345678-9"
                    className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 text-sm text-slate-900 dark:text-white"
                  />
                </div>
                <div>
                  <label htmlFor="prov-new-city" className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                    Ubicación
                  </label>
                  <input
                    id="prov-new-city"
                    type="text"
                    value={newForm.city}
                    onChange={(e) => setNewForm({ ...newForm, city: e.target.value })}
                    placeholder="Caracas"
                    className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 text-sm text-slate-900 dark:text-white"
                  />
                </div>
              </div>
              <div>
                <label htmlFor="prov-new-contact" className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Contacto (cifrado AES-256-GCM)
                </label>
                <input
                  id="prov-new-contact"
                  type="text"
                  value={newForm.contact}
                  onChange={(e) => setNewForm({ ...newForm, contact: e.target.value })}
                  placeholder="Teléfono o correo electrónico"
                  className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3 text-sm text-slate-900 dark:text-white"
                />
              </div>
              {createError && (
                <div className="text-xs text-rose-900 dark:text-rose-100 bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 rounded-lg px-3 py-2 font-medium">
                  {createError}
                </div>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="h-10 px-4 rounded-lg text-sm font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 border border-slate-300 dark:border-slate-700"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="h-10 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold"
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
          className="fixed inset-0 z-50 flex justify-end bg-slate-900/55 dark:bg-slate-950/80 backdrop-blur-sm"
          onClick={() => setDrawerOpen(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Expediente del proveedor"
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-2xl h-full bg-white dark:bg-slate-900 border-l border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col overflow-hidden"
          >
            <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3 bg-slate-50 dark:bg-slate-950">
              <div className="min-w-0">
                <span className="text-xs uppercase tracking-wider font-bold text-indigo-700 dark:text-indigo-300">
                  Expediente de Proveedor
                </span>
                <h3 className="text-lg font-bold text-slate-900 dark:text-white truncate">
                  {detail ? cleanText(detail.name, 'Proveedor') : 'Cargando...'}
                </h3>
              </div>
              <button
                type="button"
                aria-label="Cerrar expediente de proveedor"
                onClick={() => setDrawerOpen(false)}
                className="p-2 rounded-lg text-slate-500 hover:bg-slate-200/70 dark:text-slate-400 dark:hover:bg-slate-800"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-6">
              {detailLoading ? (
                <div className="space-y-3">
                  <div className="h-28 rounded-xl bg-slate-100 dark:bg-slate-800 animate-pulse" />
                  <div className="h-28 rounded-xl bg-slate-100 dark:bg-slate-800 animate-pulse" />
                </div>
              ) : !detail ? (
                <p className="text-sm text-rose-700 dark:text-rose-300">
                  No se pudo cargar el detalle del proveedor.
                </p>
              ) : (
                <>
                  <div className="rounded-xl p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                        Datos Institucionales
                      </span>
                      {canWriteProviders ? (
                        <button
                          type="button"
                          onClick={() => setEditMode((v) => !v)}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-700 dark:text-indigo-300 hover:underline"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                          {editMode ? 'Cancelar edición' : 'Editar ficha'}
                        </button>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
                          <Lock className="w-3.5 h-3.5" /> Solo lectura
                        </span>
                      )}
                    </div>

                    {editMode ? (
                      <form onSubmit={handleSaveEdit} className="space-y-3">
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                          <input
                            type="text"
                            aria-label="Nombre o razón social"
                            value={editForm.name}
                            onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                            placeholder="Nombre"
                            className="h-9 rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 px-3 text-xs text-slate-900 dark:text-white"
                          />
                          <input
                            type="text"
                            aria-label="RIF del proveedor"
                            value={editForm.rif}
                            onChange={(e) => setEditForm({ ...editForm, rif: e.target.value })}
                            placeholder="RIF"
                            className="h-9 rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 px-3 text-xs text-slate-900 dark:text-white"
                          />
                          <input
                            type="text"
                            aria-label="Ubicación del proveedor"
                            value={editForm.city}
                            onChange={(e) => setEditForm({ ...editForm, city: e.target.value })}
                            placeholder="Ubicación"
                            className="h-9 rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 px-3 text-xs text-slate-900 dark:text-white"
                          />
                          <input
                            type="text"
                            aria-label="Contacto del proveedor"
                            value={editForm.contact}
                            onChange={(e) => setEditForm({ ...editForm, contact: e.target.value })}
                            placeholder="Contacto"
                            className="h-9 rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 px-3 text-xs text-slate-900 dark:text-white"
                          />
                        </div>
                        <div className="flex justify-end">
                          <button
                            type="submit"
                            className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold"
                          >
                            <Save className="w-3.5 h-3.5" /> Guardar cambios
                          </button>
                        </div>
                      </form>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                        <div>
                          <span className="text-slate-600 dark:text-slate-400">RIF: </span>
                          <strong className="font-mono text-slate-900 dark:text-white">
                            {cleanText(detail.rif, 'Sin RIF registrado')}
                          </strong>
                        </div>
                        <div>
                          <span className="text-slate-600 dark:text-slate-400">Ubicación: </span>
                          <strong className="text-slate-900 dark:text-white">
                            {cleanText(detail.city, 'Sin ubicación registrada')}
                          </strong>
                        </div>
                        <div>
                          <span className="text-slate-600 dark:text-slate-400">Contacto: </span>
                          <strong className="text-slate-900 dark:text-white">
                            {cleanText(detail.contact, 'Sin contacto registrado')}
                          </strong>
                        </div>
                        <div>
                          <span className="text-slate-600 dark:text-slate-400">Participaciones: </span>
                          <strong className="text-slate-900 dark:text-white tabular-nums">
                            {detail.total_participations ?? 0} ({detail.valid_participations ?? 0} válidas /{' '}
                            {detail.discarded_participations ?? 0} descartadas)
                          </strong>
                        </div>
                      </div>
                    )}

                    {editStatus && (
                      <div className="text-xs font-medium text-indigo-700 dark:text-indigo-300">
                        {editStatus}
                      </div>
                    )}
                  </div>

                  <div className="space-y-3">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                      Historial Completo de Procesos ({detail.history?.length || 0})
                    </h4>
                    {(detail.history || []).length === 0 ? (
                      <p className="text-xs text-slate-600 dark:text-slate-400">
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
                                <div className="text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums">
                                  {cleanText(h.proposal_id, '—')} · {formatDateTime(h.recorded_at)}
                                </div>
                              </div>
                              <div className="flex items-center gap-2">
                                <span className="text-xs font-mono tabular-nums font-bold text-slate-900 dark:text-white">
                                  TCO {formatUsd(h.tco_usd)}
                                </span>
                                {h.status === 'valid' ? (
                                  <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-900 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30">
                                    <CheckCircle2 className="w-3 h-3" /> Aprobada
                                  </span>
                                ) : (
                                  <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-50 text-rose-900 border border-rose-200 dark:bg-rose-950/60 dark:text-rose-100 dark:border-rose-800">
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
                                    cls: 'bg-rose-50 text-rose-900 border-rose-200 dark:bg-rose-950/50 dark:text-rose-200 dark:border-rose-800',
                                  };
                                  return (
                                    <span
                                      key={code}
                                      className={`inline-flex items-center gap-1 text-xs font-bold px-2 py-0.5 rounded border ${meta.cls}`}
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
                                  className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-700 dark:text-indigo-300 hover:underline"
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
