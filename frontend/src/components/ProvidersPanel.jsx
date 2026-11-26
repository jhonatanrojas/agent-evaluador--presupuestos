import React, { useEffect, useState } from 'react';
import { Building2, ShieldAlert, AlertTriangle } from 'lucide-react';
import { listProviders } from '../api';

export function ProvidersPanel() {
  const [providers, setProviders] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const data = await listProviders();
      setProviders(data.providers || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <section className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4 shadow-xl">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <Building2 className="w-5 h-5 text-emerald-400" />
          <h2 className="text-lg font-semibold text-white">
            Directorio y Antecedentes de Proveedores
          </h2>
        </div>
        <button
          type="button"
          onClick={load}
          className="text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
        >
          Actualizar
        </button>
      </div>

      {loading ? (
        <p className="text-sm text-slate-400">Cargando directorio...</p>
      ) : providers.length === 0 ? (
        <p className="text-sm text-slate-400">
          Los proveedores se registran automáticamente al completar cada evaluación.
        </p>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {providers.map((prov) => (
            <div
              key={prov.provider_id}
              className={`rounded-xl bg-slate-950 p-4 border space-y-2 ${
                prov.alerts?.length > 0
                  ? 'border-rose-500/40'
                  : 'border-slate-800'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-white">{prov.name}</h3>
                  <div className="text-xs text-slate-400 font-mono">
                    RIF: {prov.rif || 'N/D'} • {prov.city || 'N/D'}
                  </div>
                </div>
                <div className="text-right text-xs font-mono shrink-0">
                  <span className="text-emerald-300">{prov.valid_participations} vál.</span>{' '}
                  /{' '}
                  <span className="text-rose-300">{prov.discarded_participations} desc.</span>
                </div>
              </div>

              {prov.alerts?.length > 0 && (
                <div className="space-y-1.5 pt-1">
                  {prov.alerts.map((al, idx) => (
                    <div
                      key={idx}
                      className={`flex items-start gap-2 text-xs px-2.5 py-1.5 rounded-lg border ${
                        al.level === 'critical'
                          ? 'bg-rose-500/15 border-rose-500/40 text-rose-200'
                          : 'bg-amber-500/10 border-amber-500/30 text-amber-200'
                      }`}
                    >
                      {al.level === 'critical' ? (
                        <ShieldAlert className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                      ) : (
                        <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                      )}
                      <span>{al.message}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
