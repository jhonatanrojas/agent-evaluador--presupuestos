import React from 'react';
import {
  FileText,
  UploadCloud,
  Trash2,
  Play,
  Globe,
  AlertCircle,
  MapPin,
  DollarSign,
} from 'lucide-react';

const EXT_BADGE = {
  pdf: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  xlsx: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  png: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  jpg: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  jpeg: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
};

function getExt(name) {
  const idx = name.lastIndexOf('.');
  return idx >= 0 ? name.slice(idx + 1).toLowerCase() : 'bin';
}

export function UploadWorkspace({
  projectName,
  setProjectName,
  location,
  setLocation,
  budget,
  setBudget,
  bcvRate,
  setBcvRate,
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
  const handleProposalsAdded = (fileList) => {
    const incoming = Array.from(fileList || []);
    const existingNames = new Set(proposalFiles.map((f) => f.name));
    const merged = [...proposalFiles];
    for (const f of incoming) {
      if (!existingNames.has(f.name)) {
        merged.push(f);
      }
    }
    setProposalFiles(merged);
  };

  const removeProposal = (name) => {
    setProposalFiles(proposalFiles.filter((f) => f.name !== name));
  };

  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Panel 1: Documento y parámetros del Proyecto */}
        <section className="lg:col-span-5 bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-5 shadow-xl">
          <div className="flex items-center gap-2.5">
            <FileText className="w-5 h-5 text-blue-400" />
            <h2 className="text-base font-semibold text-white">
              1. Documento y Contexto del Proyecto
            </h2>
          </div>

          <div className="space-y-3">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Nombre del Proceso / Proyecto
              </label>
              <input
                type="text"
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                placeholder="Ej. Dotación de Laboratorio de Computación"
                className="w-full rounded-xl bg-slate-950 border border-slate-700 px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-blue-500"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="w-3.5 h-3.5 text-slate-400" /> Ubicación de Ejecución
                  </span>
                </label>
                <input
                  type="text"
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                  placeholder="La Hoyada, Caracas"
                  className="w-full rounded-xl bg-slate-950 border border-slate-700 px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-blue-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">
                  <span className="inline-flex items-center gap-1">
                    <DollarSign className="w-3.5 h-3.5 text-slate-400" /> Presupuesto Ref. (USD)
                  </span>
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  placeholder="Opcional (ej. 22000)"
                  className="w-full rounded-xl bg-slate-950 border border-slate-700 px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-blue-500"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Tasa Oficial BCV (Bs. / USD)
              </label>
              <input
                type="number"
                step="0.01"
                value={bcvRate}
                onChange={(e) => setBcvRate(e.target.value)}
                placeholder="50.00"
                className="w-full rounded-xl bg-slate-950 border border-slate-700 px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-blue-500"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1.5">
                Documento Base de Requerimientos (proyecto.pdf)
              </label>
              <label className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-700 hover:border-blue-500/70 bg-slate-950/60 px-4 py-5 cursor-pointer transition">
                <UploadCloud className="w-7 h-7 text-blue-400 mb-2" />
                <span className="text-sm text-slate-200 font-medium text-center">
                  {projectFile ? projectFile.name : 'Seleccionar proyecto.pdf'}
                </span>
                <span className="text-xs text-slate-500 mt-0.5">
                  PDF de términos de referencia (opcional si usa estándar 10+1)
                </span>
                <input
                  type="file"
                  accept=".pdf"
                  className="hidden"
                  onChange={(e) => setProjectFile(e.target.files?.[0] || null)}
                />
              </label>
            </div>
          </div>
        </section>

        {/* Panel 2: Carga masiva de Propuestas */}
        <section className="lg:col-span-7 bg-slate-900 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between space-y-5 shadow-xl">
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <UploadCloud className="w-5 h-5 text-emerald-400" />
                <h2 className="text-base font-semibold text-white">
                  2. Carga Masiva de Propuestas (3 a 20+ archivos)
                </h2>
              </div>
              <span className="text-xs font-mono px-2.5 py-1 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                {proposalFiles.length} archivo(s)
              </span>
            </div>

            <label className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-700 hover:border-emerald-500/70 bg-slate-950/60 px-4 py-7 cursor-pointer transition">
              <UploadCloud className="w-8 h-8 text-emerald-400 mb-2" />
              <span className="text-sm text-white font-medium">
                Haz clic para seleccionar múltiples propuestas
              </span>
              <span className="text-xs text-slate-400 mt-1">
                Formatos aceptados: PDF, XLSX, JPG/JPEG (manuscritos) y PNG (chats)
              </span>
              <input
                type="file"
                multiple
                accept=".pdf,.xlsx,.jpg,.jpeg,.png"
                className="hidden"
                onChange={(e) => handleProposalsAdded(e.target.files)}
              />
            </label>

            {proposalFiles.length > 0 && (
              <div className="max-h-56 overflow-y-auto pr-1 space-y-2">
                {proposalFiles.map((file) => {
                  const ext = getExt(file.name);
                  const badgeCls =
                    EXT_BADGE[ext] || 'bg-slate-800 text-slate-300 border-slate-700';
                  return (
                    <div
                      key={file.name}
                      className="flex items-center justify-between gap-3 px-3.5 py-2 rounded-xl bg-slate-950 border border-slate-800"
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <span
                          className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded border ${badgeCls}`}
                        >
                          {ext}
                        </span>
                        <span className="text-sm text-slate-200 truncate">
                          {file.name}
                        </span>
                        <span className="text-xs text-slate-500 shrink-0">
                          {(file.size / 1024).toFixed(1)} KB
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => removeProposal(file.name)}
                        className="text-slate-500 hover:text-rose-400 transition p-1"
                        title="Quitar archivo"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="space-y-3 pt-2 border-t border-slate-800">
            <label className="flex items-center gap-2.5 text-xs text-slate-300 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={enableLiveWeb}
                onChange={(e) => setEnableLiveWeb(e.target.checked)}
                className="rounded border-slate-700 bg-slate-950 text-blue-600 focus:ring-blue-500"
              />
              <Globe className="w-4 h-4 text-sky-400" />
              Activar consulta web en tiempo real para precios referenciales de mercado
            </label>

            {error && (
              <div className="flex items-center gap-2 text-sm text-rose-300 bg-rose-500/10 border border-rose-500/30 rounded-xl px-3.5 py-2.5">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={isRunning || proposalFiles.length === 0}
              className="w-full inline-flex items-center justify-center gap-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:bg-slate-800 disabled:text-slate-500 text-white font-semibold py-3.5 px-6 transition shadow-lg shadow-blue-600/20"
            >
              <Play className="w-5 h-5" />
              {isRunning
                ? 'Evaluando Propuestas...'
                : 'Evaluar Propuestas de Servicios'}
            </button>
          </div>
        </section>
      </div>
    </form>
  );
}
