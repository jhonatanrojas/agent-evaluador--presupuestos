import React, { useRef, useState } from 'react';
import {
  FileText,
  UploadCloud,
  Play,
  Globe,
  AlertCircle,
  MapPin,
  DollarSign,
  X,
  RefreshCw,
  CheckCircle2,
  Trash2,
} from 'lucide-react';
import { MULTIMODAL_BADGE, formatFileSize, getExt } from '../utils/format';

const ALLOWED_EXTS = new Set(['pdf', 'xlsx', 'jpg', 'jpeg', 'png']);

export function UploadWorkspace({
  projectName,
  setProjectName,
  location,
  setLocation,
  budget,
  setBudget,
  bcvRate,
  setBcvRate,
  bcvSource,
  bcvLoading,
  onRefreshBcv,
  projectFile,
  setProjectFile,
  proposalFiles,
  setProposalFiles,
  enableLiveWeb,
  setEnableLiveWeb,
  isRunning,
  error,
  onSubmit,
}) {
  const [dragTdr, setDragTdr] = useState(false);
  const [dragProposals, setDragProposals] = useState(false);
  const [dropWarning, setDropWarning] = useState('');

  const tdrInputRef = useRef(null);
  const proposalsInputRef = useRef(null);

  const handleProposalsAdded = (fileList) => {
    setDropWarning('');
    const incoming = Array.from(fileList || []);
    const existingNames = new Set(proposalFiles.map((f) => f.name));
    const merged = [...proposalFiles];
    const rejected = [];

    for (const f of incoming) {
      const ext = getExt(f.name);
      if (!ALLOWED_EXTS.has(ext)) {
        rejected.push(f.name);
        continue;
      }
      if (!existingNames.has(f.name)) {
        merged.push(f);
        existingNames.add(f.name);
      }
    }

    if (rejected.length > 0) {
      setDropWarning(
        `Formato no soportado omitido: ${rejected.join(', ')}. Solo se admiten PDF, XLSX, JPG/JPEG y PNG.`
      );
    }
    setProposalFiles(merged);
  };

  const handleTdrDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragTdr(false);
    setDropWarning('');
    const file = e.dataTransfer?.files?.[0];
    if (!file) return;
    if (getExt(file.name) !== 'pdf') {
      setDropWarning(`El documento base TdR debe ser PDF (recibido: ${file.name}).`);
      return;
    }
    setProjectFile(file);
  };

  const handleProposalsDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragProposals(false);
    if (e.dataTransfer?.files?.length) {
      handleProposalsAdded(e.dataTransfer.files);
    }
  };

  const removeProposal = (name) => {
    setProposalFiles(proposalFiles.filter((f) => f.name !== name));
  };

  const formatCounts = proposalFiles.reduce((acc, f) => {
    const ext = getExt(f.name);
    const key = ext === 'jpeg' ? 'jpg' : ext;
    acc[key] = (acc[key] || 0) + 1;
    return acc;
  }, {});

  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Panel 1: Documento y parámetros del Proyecto */}
        <section className="lg:col-span-5 bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 space-y-5 shadow-sm dark:shadow-xl transition-colors">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-blue-50 dark:bg-blue-500/15 border border-blue-200 dark:border-blue-500/30 flex items-center justify-center text-blue-600 dark:text-blue-400">
                <FileText className="w-4 h-4" />
              </div>
              <div>
                <h2 className="text-sm sm:text-base font-bold text-slate-900 dark:text-white">
                  1. Requerimiento y Parámetros (TdR)
                </h2>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Alcance, ubicación de entrega y tasa oficial BCV
                </p>
              </div>
            </div>
          </div>

          <div className="space-y-3.5">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Nombre del Proceso / Proyecto
              </label>
              <input
                type="text"
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                placeholder="Ej. Dotación de Laboratorio de Computación"
                className="w-full rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 py-2.5 text-sm text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25 focus:border-blue-500 transition"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="w-3.5 h-3.5 text-slate-400" /> Ubicación de Ejecución
                  </span>
                </label>
                <input
                  type="text"
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                  placeholder="La Hoyada, Caracas"
                  className="w-full rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 py-2.5 text-sm text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25 focus:border-blue-500 transition"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  <span className="inline-flex items-center gap-1">
                    <DollarSign className="w-3.5 h-3.5 text-slate-400" /> Presupuesto Referencial
                  </span>
                </label>
                <div className="flex items-center rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 focus-within:ring-2 focus-within:ring-blue-500/25 focus-within:border-blue-500 overflow-hidden transition">
                  <span className="pl-3 pr-1.5 text-sm font-semibold text-slate-500 dark:text-slate-400 select-none">
                    $
                  </span>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                    placeholder="Opcional (ej. 22000)"
                    className="no-spinner w-full bg-transparent py-2.5 pr-2 text-sm text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none"
                  />
                  <span className="pr-3 pl-2 text-[11px] font-bold tracking-wide text-slate-500 dark:text-slate-400 border-l border-slate-200 dark:border-slate-800 select-none">
                    USD
                  </span>
                </div>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Tasa Oficial BCV para Normalización
              </label>
              <div className="flex items-center rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 focus-within:ring-2 focus-within:ring-blue-500/25 focus-within:border-blue-500 overflow-hidden transition">
                <input
                  type="number"
                  step="0.01"
                  min="0.01"
                  value={bcvRate}
                  onChange={(e) => setBcvRate(e.target.value)}
                  placeholder="50.00"
                  className="no-spinner w-full bg-transparent pl-3.5 pr-2 py-2.5 text-sm font-mono text-slate-900 dark:text-white focus:outline-none"
                />
                <span className="px-2.5 text-[11px] font-semibold text-slate-500 dark:text-slate-400 border-l border-slate-200 dark:border-slate-800 shrink-0 select-none">
                  Bs./USD
                </span>
                <button
                  type="button"
                  disabled={bcvLoading}
                  onClick={() => (onRefreshBcv ? onRefreshBcv() : setBcvRate('50.00'))}
                  className="px-2.5 py-2.5 text-[11px] font-semibold bg-blue-50 hover:bg-blue-100 disabled:opacity-60 text-blue-700 dark:bg-blue-600/20 dark:hover:bg-blue-600/30 dark:text-blue-300 border-l border-slate-200 dark:border-slate-800 shrink-0 transition"
                  title={
                    bcvSource === 'bcv_live'
                      ? 'Tasa oficial BCV en vivo (clic para actualizar)'
                      : 'Obtener tasa oficial BCV vigente'
                  }
                >
                  {bcvLoading ? 'BCV...' : bcvSource === 'bcv_live' ? 'BCV Vivo' : 'Ref. BCV'}
                </button>
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Documento Base de Requerimientos (proyecto.pdf)
                </label>
                {projectFile && (
                  <span className="inline-flex items-center gap-1 text-[10px] font-bold text-emerald-700 dark:text-emerald-300">
                    <CheckCircle2 className="w-3 h-3" /> TdR cargado
                  </span>
                )}
              </div>

              <input
                ref={tdrInputRef}
                type="file"
                accept=".pdf"
                className="hidden"
                onChange={(e) => setProjectFile(e.target.files?.[0] || null)}
              />

              {projectFile ? (
                <div
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragTdr(true);
                  }}
                  onDragLeave={() => setDragTdr(false)}
                  onDrop={handleTdrDrop}
                  className={`flex items-center justify-between gap-3 rounded-xl border p-3.5 transition ${
                    dragTdr
                      ? 'border-blue-500 bg-blue-50/80 dark:bg-blue-500/15'
                      : 'border-emerald-300 bg-emerald-50/50 dark:border-emerald-500/40 dark:bg-emerald-500/10'
                  }`}
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <span className="px-2 py-1 rounded-lg text-[10px] font-bold border bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/20 dark:text-rose-200 dark:border-rose-500/40 shrink-0">
                      PDF
                    </span>
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-slate-900 dark:text-white truncate">
                        {projectFile.name}
                      </div>
                      <div className="text-xs text-slate-500 dark:text-slate-400">
                        {formatFileSize(projectFile.size)} · Términos de Referencia
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => tdrInputRef.current?.click()}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-white hover:bg-slate-100 text-slate-700 border border-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 dark:border-slate-700 transition"
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                      Cambiar
                    </button>
                    <button
                      type="button"
                      onClick={() => setProjectFile(null)}
                      className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:text-rose-300 dark:hover:bg-rose-500/15 transition"
                      title="Quitar proyecto.pdf"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              ) : (
                <div
                  role="button"
                  tabIndex={0}
                  onClick={() => tdrInputRef.current?.click()}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      tdrInputRef.current?.click();
                    }
                  }}
                  onDragEnter={(e) => {
                    e.preventDefault();
                    setDragTdr(true);
                  }}
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDragTdr(true);
                  }}
                  onDragLeave={() => setDragTdr(false)}
                  onDrop={handleTdrDrop}
                  className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-5 cursor-pointer transition ${
                    dragTdr
                      ? 'border-blue-500 bg-blue-50 ring-4 ring-blue-500/15 dark:bg-blue-500/15'
                      : 'border-slate-300 hover:border-blue-500 bg-slate-50/70 dark:border-slate-700 dark:hover:border-blue-500/70 dark:bg-slate-950/60'
                  }`}
                >
                  <UploadCloud
                    className={`w-7 h-7 mb-2 ${
                      dragTdr ? 'text-blue-600 dark:text-blue-400 animate-bounce' : 'text-blue-600 dark:text-blue-400'
                    }`}
                  />
                  <span className="text-sm text-slate-800 dark:text-slate-200 font-semibold text-center">
                    {dragTdr
                      ? 'Suelta aquí el archivo proyecto.pdf'
                      : 'Arrastra proyecto.pdf o haz clic para seleccionar'}
                  </span>
                  <span className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 text-center">
                    Opcional: si se omite se aplica el estándar de 10 estaciones + 1 docente
                  </span>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* Panel 2: Carga masiva de Propuestas */}
        <section className="lg:col-span-7 bg-white dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 flex flex-col justify-between space-y-5 shadow-sm dark:shadow-xl transition-colors">
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-emerald-50 dark:bg-emerald-500/15 border border-emerald-200 dark:border-emerald-500/30 flex items-center justify-center text-emerald-600 dark:text-emerald-400">
                  <UploadCloud className="w-4 h-4" />
                </div>
                <div>
                  <h2 className="text-sm sm:text-base font-bold text-slate-900 dark:text-white">
                    2. Carga Masiva Multimodal de Propuestas
                  </h2>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400">
                    Soporta lotes de 3 a 20+ ofertas en paralelo cifrado AES-256-GCM
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <span
                  className={`text-xs font-bold px-2.5 py-1 rounded-full border ${
                    proposalFiles.length >= 3
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30'
                      : proposalFiles.length > 0
                      ? 'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30'
                      : 'bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700'
                  }`}
                >
                  {proposalFiles.length}{' '}
                  {proposalFiles.length === 1 ? 'propuesta lista' : 'propuestas listas'}
                </span>
                {proposalFiles.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setProposalFiles([])}
                    className="inline-flex items-center gap-1 text-xs font-medium px-2.5 py-1 rounded-lg text-rose-600 hover:bg-rose-50 border border-rose-200 dark:text-rose-300 dark:hover:bg-rose-500/15 dark:border-rose-500/30 transition"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    Limpiar todo
                  </button>
                )}
              </div>
            </div>

            <input
              ref={proposalsInputRef}
              type="file"
              multiple
              accept=".pdf,.xlsx,.jpg,.jpeg,.png"
              className="hidden"
              onChange={(e) => {
                handleProposalsAdded(e.target.files);
                e.target.value = '';
              }}
            />

            <div
              role="button"
              tabIndex={0}
              onClick={() => proposalsInputRef.current?.click()}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  proposalsInputRef.current?.click();
                }
              }}
              onDragEnter={(e) => {
                e.preventDefault();
                setDragProposals(true);
              }}
              onDragOver={(e) => {
                e.preventDefault();
                setDragProposals(true);
              }}
              onDragLeave={() => setDragProposals(false)}
              onDrop={handleProposalsDrop}
              className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-6 cursor-pointer transition ${
                dragProposals
                  ? 'border-emerald-500 bg-emerald-50 ring-4 ring-emerald-500/15 dark:bg-emerald-500/15'
                  : 'border-slate-300 hover:border-emerald-500 bg-slate-50/70 dark:border-slate-700 dark:hover:border-emerald-500/70 dark:bg-slate-950/60'
              }`}
            >
              <UploadCloud
                className={`w-8 h-8 mb-2 ${
                  dragProposals
                    ? 'text-emerald-600 dark:text-emerald-400 animate-bounce'
                    : 'text-emerald-600 dark:text-emerald-400'
                }`}
              />
              <span className="text-sm text-slate-900 dark:text-white font-semibold text-center">
                {dragProposals
                  ? 'Suelta las propuestas aquí para agregarlas al lote'
                  : 'Arrastra múltiples propuestas o haz clic para seleccionar'}
              </span>
              <div className="flex flex-wrap items-center justify-center gap-1.5 mt-2">
                {['pdf', 'xlsx', 'jpg', 'png'].map((ext) => {
                  const meta = MULTIMODAL_BADGE[ext];
                  return (
                    <span
                      key={ext}
                      className={`inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-md border ${meta.cls}`}
                    >
                      <span className="font-bold">{meta.label}</span>
                      <span className="opacity-80">· {meta.hint}</span>
                    </span>
                  );
                })}
              </div>
            </div>

            {dropWarning && (
              <div className="flex items-center gap-2 text-xs text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30 rounded-xl px-3 py-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{dropWarning}</span>
              </div>
            )}

            {proposalFiles.length > 0 && (
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500 dark:text-slate-400">
                  <span>Resumen multimodal:</span>
                  {Object.entries(formatCounts).map(([ext, cnt]) => (
                    <span
                      key={ext}
                      className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-mono text-slate-700 dark:text-slate-200"
                    >
                      {cnt} {ext.toUpperCase()}
                    </span>
                  ))}
                </div>

                <div className="max-h-56 overflow-y-auto pr-1 grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {proposalFiles.map((file) => {
                    const ext = getExt(file.name);
                    const meta = MULTIMODAL_BADGE[ext] || {
                      label: ext.toUpperCase(),
                      hint: 'Archivo',
                      cls: 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
                    };
                    return (
                      <div
                        key={file.name}
                        className="flex items-center justify-between gap-2.5 px-3 py-2 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700 transition"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <span
                            className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-md border shrink-0 ${meta.cls}`}
                            title={meta.hint}
                          >
                            {meta.label}
                          </span>
                          <div className="min-w-0">
                            <div
                              className="text-xs font-semibold text-slate-800 dark:text-slate-200 truncate"
                              title={file.name}
                            >
                              {file.name}
                            </div>
                            <div className="text-[10px] text-slate-500 dark:text-slate-400">
                              {meta.hint} · {formatFileSize(file.size)}
                            </div>
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => removeProposal(file.name)}
                          className="text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:text-rose-300 dark:hover:bg-rose-500/15 rounded-lg transition p-1 shrink-0"
                          title={`Quitar ${file.name}`}
                          aria-label={`Quitar ${file.name}`}
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          <div className="space-y-3 pt-3 border-t border-slate-200 dark:border-slate-800">
            {/* Switch moderno para consulta web */}
            <div className="flex items-start justify-between gap-4 p-3 rounded-xl bg-slate-50 dark:bg-slate-950/70 border border-slate-200 dark:border-slate-800">
              <div className="flex items-start gap-2.5">
                <Globe className="w-4 h-4 text-sky-600 dark:text-sky-400 shrink-0 mt-0.5" />
                <div>
                  <div className="text-xs font-semibold text-slate-800 dark:text-slate-200">
                    Activar consulta web en tiempo real
                  </div>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 leading-snug mt-0.5">
                    Valida precios unitarios de CPU, GPU, RAM y UPS contra referencias reales en internet (caché cifrada).
                  </p>
                </div>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={enableLiveWeb}
                aria-label="Activar consulta web en tiempo real"
                onClick={() => setEnableLiveWeb(!enableLiveWeb)}
                className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-blue-500/40 ${
                  enableLiveWeb
                    ? 'bg-emerald-600 dark:bg-emerald-500'
                    : 'bg-slate-300 dark:bg-slate-700'
                }`}
              >
                <span
                  className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow ring-0 transition duration-200 ease-in-out ${
                    enableLiveWeb ? 'translate-x-5' : 'translate-x-0'
                  }`}
                />
              </button>
            </div>

            {error && (
              <div className="flex items-center gap-2 text-sm text-rose-900 font-semibold dark:text-rose-200 bg-rose-50 dark:bg-rose-950/60 border border-rose-300 dark:border-rose-800 rounded-xl px-3.5 py-2.5">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={isRunning || proposalFiles.length === 0}
              className="w-full inline-flex items-center justify-center gap-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 dark:hover:bg-blue-500 disabled:bg-slate-200 disabled:text-slate-400 dark:disabled:bg-slate-800 dark:disabled:text-slate-500 text-white font-semibold py-3.5 px-6 transition shadow-md shadow-blue-600/20 disabled:shadow-none"
            >
              <Play className="w-5 h-5" />
              {isRunning
                ? 'Ejecutando Auditoría Agéntica...'
                : 'Evaluar Propuestas de Servicios'}
            </button>
          </div>
        </section>
      </div>
    </form>
  );
}
