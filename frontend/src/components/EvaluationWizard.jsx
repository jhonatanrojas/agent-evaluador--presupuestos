import React, { useRef, useState } from 'react';
import {
  FileText,
  UploadCloud,
  FolderOpen,
  Globe,
  AlertCircle,
  MapPin,
  DollarSign,
  X,
  RefreshCw,
  CheckCircle2,
  Trash2,
  ArrowRight,
  ArrowLeft,
  Zap,
  Lock,
  Check,
  Files,
  Cpu,
  FolderPlus,
  Sparkles,
  Loader2,
} from 'lucide-react';
import { MULTIMODAL_BADGE, formatFileSize, getExt, safeNumber } from '../utils/format';
import { AgentTracePanel } from './AgentTracePanel';

const MAX_CONTEXT_PDF_BYTES = 5 * 1024 * 1024;

const ALLOWED_EXTS = new Set(['pdf', 'xlsx', 'jpg', 'jpeg', 'png']);
const DANGEROUS_INNER_EXTS = new Set([
  'php', 'php3', 'php4', 'php5', 'php7', 'pht', 'phtml', 'phar',
  'sh', 'bash', 'zsh', 'py', 'pl', 'cgi', 'jsp', 'asp', 'aspx',
  'exe', 'dll', 'so', 'elf', 'bat', 'cmd', 'ps1', 'vbs', 'js', 'mjs',
  'svg', 'html', 'htm', 'jar',
]);
const DANGEROUS_MIME_PREFIXES = [
  'application/x-php', 'text/x-php', 'application/x-httpd-php',
  'application/x-sh', 'application/x-shellscript', 'text/x-shellscript',
  'application/x-executable', 'application/x-msdownload', 'application/x-dosexec',
  'text/html', 'image/svg+xml', 'application/javascript', 'text/javascript',
];

function hasDangerousSecurityIssue(file) {
  const name = String(file?.name || '');
  const parts = name.toLowerCase().split('.').filter(Boolean);
  if (parts.length > 2) {
    const inner = parts.slice(1, -1);
    const bad = inner.find((p) => DANGEROUS_INNER_EXTS.has(p));
    if (bad) return `${name} (doble extensión .${bad})`;
  }
  const mime = String(file?.type || '').toLowerCase();
  if (mime && DANGEROUS_MIME_PREFIXES.some((p) => mime.startsWith(p))) {
    return `${name} (MIME peligroso ${mime})`;
  }
  return '';
}

async function collectFilesFromDataTransfer(dataTransfer) {
  const items = Array.from(dataTransfer?.items || []);
  const entries = items
    .map((item) => (typeof item.webkitGetAsEntry === 'function' ? item.webkitGetAsEntry() : null))
    .filter(Boolean);

  if (entries.length === 0) {
    return Array.from(dataTransfer?.files || []);
  }

  const readEntry = (entry) =>
    new Promise((resolve) => {
      if (entry.isFile) {
        entry.file(
          (f) => resolve([f]),
          () => resolve([])
        );
      } else if (entry.isDirectory) {
        const reader = entry.createReader();
        const all = [];
        const readNext = () => {
          reader.readEntries(
            async (batch) => {
              if (!batch.length) {
                resolve(all);
                return;
              }
              const nested = await Promise.all(batch.map(readEntry));
              for (const list of nested) all.push(...list);
              readNext();
            },
            () => resolve(all)
          );
        };
        readNext();
      } else {
        resolve([]);
      }
    });

  const nestedFiles = await Promise.all(entries.map(readEntry));
  return nestedFiles.flat();
}

const WIZARD_STEPS = [
  { id: 1, title: '1. Contexto y TdR', desc: 'Parámetros base y proyecto.pdf', icon: FileText },
  { id: 2, title: '2. Recepción Multimodal', desc: '3 a 20+ ofertas heterogéneas', icon: Files },
  { id: 3, title: '3. Sala de Procesamiento', desc: 'Auditoría autónoma SSE en vivo', icon: Cpu },
];

export function EvaluationWizard({
  wizardStep,
  setWizardStep,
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
  onProjectFileChange,
  contextAnalyzing = false,
  contextSummary = null,
  contextMode = '',
  contextNotice = '',
  proposalFiles,
  setProposalFiles,
  enableLiveWeb,
  setEnableLiveWeb,
  isRunning,
  error,
  traceEvents,
  progress,
  report,
  currentUser,
  onLoadPracticeBatch,
  practiceLoading,
  onStartAudit,
  onSaveReceptionOnly,
  savingReception,
  onOpenEvaluatedReport,
  onResetWizard,
}) {
  const [dragTdr, setDragTdr] = useState(false);
  const [dragProposals, setDragProposals] = useState(false);
  const [dropWarning, setDropWarning] = useState('');

  const tdrInputRef = useRef(null);
  const proposalsInputRef = useRef(null);
  const folderInputRef = useRef(null);

  const role = currentUser?.role;
  const isAuditor = role === 'auditor';
  const isCargador = role === 'cargador';
  const canExecuteAudit = role === 'evaluador' || role === 'aprobador';

  const handleProposalsAdded = (fileList) => {
    setDropWarning('');
    const incoming = Array.from(fileList || []);
    const existingNames = new Set(proposalFiles.map((f) => f.name));
    const merged = [...proposalFiles];
    const rejected = [];

    for (const f of incoming) {
      const secIssue = hasDangerousSecurityIssue(f);
      if (secIssue) {
        rejected.push(secIssue);
        continue;
      }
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
        `Archivo(s) bloqueados o formato no soportado: ${rejected.join(', ')}. Solo se admiten PDF, XLSX, JPG/JPEG y PNG íntegros.`
      );
    }
    setProposalFiles(merged);
  };

  const applyProjectFile = onProjectFileChange || setProjectFile;

  const handleTdrSelected = (file) => {
    setDropWarning('');
    if (!file) return;
    const secIssue = hasDangerousSecurityIssue(file);
    if (secIssue) {
      setDropWarning(`Archivo bloqueado por seguridad: ${secIssue}.`);
      return;
    }
    if (getExt(file.name) !== 'pdf') {
      setDropWarning(`El documento base TdR debe ser PDF (recibido: ${file.name}).`);
      return;
    }
    if (file.size > MAX_CONTEXT_PDF_BYTES) {
      setDropWarning(
        `El PDF de contexto «${file.name}» pesa ${formatFileSize(file.size)} y supera el límite máximo de 5 MB para proteger la ventana del LLM.`
      );
      return;
    }
    applyProjectFile(file);
  };

  const handleTdrDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragTdr(false);
    handleTdrSelected(e.dataTransfer?.files?.[0]);
  };

  const handleProposalsDrop = async (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragProposals(false);
    const files = await collectFilesFromDataTransfer(e.dataTransfer);
    if (files.length > 0) {
      handleProposalsAdded(files);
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
    <div className="max-w-5xl mx-auto space-y-6">
      {/* Cabecera de Wizard de 3 Pasos */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {WIZARD_STEPS.map((st) => {
            const Icon = st.icon;
            const isCompleted =
              st.id < wizardStep || (st.id === 3 && Boolean(report) && !isRunning);
            const isCurrent = st.id === wizardStep && !isCompleted;
            return (
              <div
                key={st.id}
                className={`flex items-center gap-3 px-4 py-3 rounded-lg border transition ${
                  isCurrent
                    ? 'bg-indigo-50 border-indigo-300 dark:bg-indigo-500/15 dark:border-indigo-500/50'
                    : isCompleted
                    ? 'bg-emerald-50 border-emerald-200 dark:bg-emerald-500/10 dark:border-emerald-500/30'
                    : 'bg-slate-50 border-slate-200 dark:bg-slate-950 dark:border-slate-800'
                }`}
              >
                <div
                  className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 border ${
                    isCurrent
                      ? 'bg-indigo-600 text-white border-indigo-600'
                      : isCompleted
                      ? 'bg-emerald-600 text-white border-emerald-600'
                      : 'bg-white text-slate-500 border-slate-200 dark:bg-slate-900 dark:text-slate-400 dark:border-slate-700'
                  }`}
                >
                  {isCompleted ? (
                    <Check className="w-4 h-4" />
                  ) : (
                    <Icon className={`w-4 h-4 ${isCurrent && isRunning ? 'animate-pulse' : ''}`} strokeWidth={1.75} />
                  )}
                </div>
                <div className="min-w-0">
                  <div
                    className={`text-xs font-bold truncate ${
                      isCurrent
                        ? 'text-indigo-900 dark:text-indigo-200'
                        : isCompleted
                        ? 'text-emerald-900 dark:text-emerald-200'
                        : 'text-slate-600 dark:text-slate-400'
                    }`}
                  >
                    {st.title}
                  </div>
                  <div className="text-xs text-slate-600 dark:text-slate-400 truncate">
                    {st.desc}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Aviso RBAC para Auditor */}
      {isAuditor && (
        <div className="flex items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 text-amber-900 dark:bg-amber-950/40 dark:border-amber-800 dark:text-amber-100 px-4 py-3 text-sm">
          <Lock className="w-4 h-4 shrink-0 text-amber-700 dark:text-amber-400" strokeWidth={1.75} />
          <span>
            <strong>Rol Auditor:</strong> acceso de consulta y verificación. Puedes explorar la interfaz o consultar expedientes existentes, pero las acciones de carga y ejecución están bloqueadas por RBAC.
          </span>
        </div>
      )}

      {/* PASO 1: Contexto y Documento Base (proyecto.pdf) */}
      {wizardStep === 1 && (
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-6 shadow-sm">
          <div>
            <h1 className="text-lg font-bold text-slate-900 dark:text-white">
              Paso 1 — Documento de Contexto (TdR) y Parámetros Base
            </h1>
            <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
              Adjunta primero el documento de requerimientos (<span className="font-mono">proyecto.pdf</span>, máx. 5 MB) para resumir el contexto y prellenar el formulario automáticamente, o completa los datos manualmente sin bloqueo.
            </p>
          </div>

          {/* Dropzone TdR al inicio */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                1. Documento Base de Requerimientos (proyecto.pdf)
              </span>
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                  Límite: 5 MB · Máx. 12.000 chars IA
                </span>
                {projectFile && (
                  <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                    <CheckCircle2 className="w-3.5 h-3.5" /> TdR cargado
                  </span>
                )}
              </div>
            </div>

            <input
              ref={tdrInputRef}
              type="file"
              accept=".pdf,application/pdf"
              className="hidden"
              onChange={(e) => {
                handleTdrSelected(e.target.files?.[0] || null);
                e.target.value = '';
              }}
            />

            {projectFile ? (
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragTdr(true);
                }}
                onDragLeave={() => setDragTdr(false)}
                onDrop={handleTdrDrop}
                className={`flex items-center justify-between gap-3 rounded-xl border p-4 transition ${
                  dragTdr
                    ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-500/15'
                    : 'border-emerald-300 bg-emerald-50 dark:border-emerald-500/40 dark:bg-emerald-950/30'
                }`}
              >
                <div className="flex items-center gap-3 min-w-0">
                  <span className="px-2.5 py-1 rounded-md text-xs font-bold border bg-rose-50 text-rose-800 border-rose-200 dark:bg-rose-500/20 dark:text-rose-200 dark:border-rose-500/40 shrink-0">
                    PDF
                  </span>
                  <div className="min-w-0">
                    <div className="text-sm font-bold text-slate-900 dark:text-white truncate">
                      {projectFile.name}
                    </div>
                    <div className="text-xs text-slate-600 dark:text-slate-400">
                      {formatFileSize(projectFile.size)} · Términos de Referencia
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => tdrInputRef.current?.click()}
                    className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg text-xs font-semibold bg-white hover:bg-slate-100 text-slate-700 border border-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 dark:border-slate-700 transition"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    Cambiar
                  </button>
                  <button
                    type="button"
                    onClick={() => applyProjectFile(null)}
                    aria-label="Quitar proyecto.pdf"
                    className="h-9 w-9 inline-flex items-center justify-center rounded-lg text-slate-500 hover:text-rose-700 hover:bg-rose-50 dark:text-slate-400 dark:hover:text-rose-300 dark:hover:bg-rose-500/15 transition"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ) : (
              <div
                role="button"
                tabIndex={0}
                aria-label="Cargar documento proyecto.pdf"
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
                className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-6 cursor-pointer transition ${
                  dragTdr
                    ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-500/15'
                    : 'border-slate-300 hover:border-indigo-500 bg-slate-50 dark:border-slate-700 dark:hover:border-indigo-500 dark:bg-slate-950'
                }`}
              >
                <UploadCloud className="w-7 h-7 mb-2 text-indigo-600 dark:text-indigo-400" strokeWidth={1.75} />
                <span className="text-sm font-semibold text-slate-900 dark:text-white text-center">
                  Arrastra proyecto.pdf o haz clic para seleccionar
                </span>
                <span className="text-xs text-slate-600 dark:text-slate-400 mt-1 text-center">
                  Opcional · PDF hasta 5 MB. Con LLM activo resume y prellena los campos automáticamente
                </span>
              </div>
            )}

            {contextAnalyzing && (
              <div
                aria-live="polite"
                className="flex items-center gap-2.5 rounded-lg border border-indigo-200 bg-indigo-50 text-indigo-900 dark:border-indigo-800 dark:bg-indigo-950/40 dark:text-indigo-100 px-3.5 py-2.5 text-xs font-medium"
              >
                <Loader2 className="w-4 h-4 animate-spin shrink-0 text-indigo-600 dark:text-indigo-400" />
                <span>
                  Resumiendo contexto del PDF para prellenar el formulario (no bloqueante: puedes editar o continuar en paralelo)...
                </span>
              </div>
            )}

            {!contextAnalyzing && (contextSummary?.summary || contextNotice) && (
              <div
                aria-live="polite"
                className={`rounded-xl border px-4 py-3 text-xs space-y-1.5 ${
                  contextMode === 'llm'
                    ? 'border-indigo-200 bg-indigo-50/70 text-slate-800 dark:border-indigo-800/70 dark:bg-indigo-950/30 dark:text-slate-200'
                    : 'border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-slate-900 dark:text-white">
                    <Sparkles
                      className={`w-3.5 h-3.5 ${
                        contextMode === 'llm'
                          ? 'text-indigo-600 dark:text-indigo-400'
                          : 'text-slate-500 dark:text-slate-400'
                      }`}
                    />
                    {contextMode === 'llm'
                      ? 'Resumen automático de contexto (IA)'
                      : 'Extracción local de contexto (sin bloqueo)'}
                  </span>
                  {contextSummary?.text_chars_total > 0 && (
                    <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                      {contextSummary.truncated
                        ? `${safeNumber(contextSummary.text_chars_sent, 0).toLocaleString('es-VE')} / ${safeNumber(contextSummary.text_chars_total, 0).toLocaleString('es-VE')} chars (recortado)`
                        : `${safeNumber(contextSummary.text_chars_total, 0).toLocaleString('es-VE')} chars analizados`}
                    </span>
                  )}
                </div>
                {contextNotice && (
                  <p className="text-slate-600 dark:text-slate-400">{contextNotice}</p>
                )}
                {contextSummary?.summary && (
                  <p className="text-slate-800 dark:text-slate-200 leading-relaxed">
                    {contextSummary.summary}
                  </p>
                )}
              </div>
            )}
          </div>

          {dropWarning && (
            <div className="flex items-center gap-2 text-xs font-medium text-amber-900 dark:text-amber-100 bg-amber-50 dark:bg-amber-950/50 border border-amber-200 dark:border-amber-800 rounded-lg px-3.5 py-2.5">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{dropWarning}</span>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="md:col-span-2">
              <label
                htmlFor="wiz-project-name"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
              >
                Nombre del Proceso / Proyecto
              </label>
              <input
                id="wiz-project-name"
                type="text"
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                placeholder="Ej. Dotación Clínica, Planta Eléctrica o Laboratorio TI"
                className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 text-sm text-slate-900 dark:text-white placeholder:text-slate-400"
              />
            </div>

            <div>
              <label
                htmlFor="wiz-location"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
              >
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="w-3.5 h-3.5 text-slate-500" />
                  Ubicación de Ejecución
                </span>
              </label>
              <input
                id="wiz-location"
                type="text"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="La Hoyada, Caracas"
                className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 text-sm text-slate-900 dark:text-white placeholder:text-slate-400"
              />
            </div>

            <div>
              <label
                htmlFor="wiz-budget"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
              >
                <span className="inline-flex items-center gap-1.5">
                  <DollarSign className="w-3.5 h-3.5 text-slate-500" />
                  Presupuesto Referencial (Opcional)
                </span>
              </label>
              <div className="flex items-center h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 overflow-hidden">
                <span className="pl-3.5 pr-1.5 text-sm font-semibold text-slate-500 select-none">$</span>
                <input
                  id="wiz-budget"
                  type="number"
                  step="0.01"
                  min="0"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  placeholder="22000"
                  className="no-spinner w-full h-full bg-transparent pr-2 text-sm tabular-nums text-slate-900 dark:text-white placeholder:text-slate-400 focus:outline-none"
                />
                <span className="px-3 text-xs font-bold text-slate-500 border-l border-slate-200 dark:border-slate-800 select-none">
                  USD
                </span>
              </div>
            </div>

            <div className="md:col-span-2">
              <label
                htmlFor="wiz-bcv"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
              >
                Tasa Oficial BCV para Normalización Multimoneda
              </label>
              <div className="flex items-center h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 overflow-hidden max-w-md">
                <input
                  id="wiz-bcv"
                  type="number"
                  step="0.01"
                  min="0.01"
                  value={bcvRate}
                  onChange={(e) => setBcvRate(e.target.value)}
                  placeholder="50.00"
                  className="no-spinner w-full h-full bg-transparent pl-3.5 pr-2 text-sm font-mono tabular-nums text-slate-900 dark:text-white focus:outline-none"
                />
                <span className="px-3 text-xs font-semibold text-slate-500 border-l border-slate-200 dark:border-slate-800 shrink-0">
                  Bs./USD
                </span>
                <button
                  type="button"
                  disabled={bcvLoading}
                  onClick={onRefreshBcv}
                  className="h-full px-3 text-xs font-semibold bg-indigo-50 hover:bg-indigo-100 text-indigo-800 dark:bg-indigo-500/20 dark:hover:bg-indigo-500/30 dark:text-indigo-200 border-l border-slate-200 dark:border-slate-800 shrink-0 transition"
                >
                  {bcvLoading ? 'Consultando...' : bcvSource === 'bcv_live' ? 'BCV Vivo' : 'Ref. BCV'}
                </button>
              </div>
            </div>
          </div>

          {/* Footer Paso 1 */}
          <div className="pt-4 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              disabled={practiceLoading || isAuditor}
              title={isAuditor ? 'Rol Auditor: solo lectura' : undefined}
              onClick={onLoadPracticeBatch}
              className="inline-flex items-center gap-2 h-10 px-4 rounded-lg border border-slate-300 dark:border-slate-700 bg-white hover:bg-slate-50 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-100 text-sm font-semibold transition disabled:opacity-60"
            >
              <Zap className="w-4 h-4 text-amber-500" strokeWidth={1.75} />
              <span>{practiceLoading ? 'Cargando Lote...' : 'Cargar Lote de Práctica'}</span>
            </button>

            <button
              type="button"
              onClick={() => setWizardStep(2)}
              className="inline-flex items-center gap-2 h-10 px-5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold shadow-sm transition"
            >
              <span>Siguiente: Cargar Propuestas</span>
              <ArrowRight className="w-4 h-4" strokeWidth={1.75} />
            </button>
          </div>
        </section>
      )}

      {/* PASO 2: Recepción Multimodal (3 a 20+ ofertas) */}
      {wizardStep === 2 && (
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-6 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h1 className="text-lg font-bold text-slate-900 dark:text-white">
                Paso 2 — Recepción Multimodal de Propuestas
              </h1>
              <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
                Adjunta entre 3 y 20+ ofertas en <span className="font-mono">PDF</span>,{' '}
                <span className="font-mono">XLSX</span>, <span className="font-mono">JPG</span> o{' '}
                <span className="font-mono">PNG</span>. Todo se cifra en tránsito y en bóveda AES-256-GCM.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <span
                className={`text-xs font-bold px-3 py-1 rounded-full border tabular-nums ${
                  proposalFiles.length >= 3
                    ? 'bg-emerald-50 text-emerald-900 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30'
                    : proposalFiles.length > 0
                    ? 'bg-amber-50 text-amber-900 border-amber-200 dark:bg-amber-500/15 dark:text-amber-200 dark:border-amber-500/30'
                    : 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700'
                }`}
              >
                {proposalFiles.length}{' '}
                {proposalFiles.length === 1 ? 'archivo listo' : 'archivos listos'}
              </span>
              {proposalFiles.length > 0 && (
                <button
                  type="button"
                  onClick={() => setProposalFiles([])}
                  className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg text-xs font-semibold text-rose-700 hover:bg-rose-50 border border-rose-200 dark:text-rose-300 dark:hover:bg-rose-950/50 dark:border-rose-800 transition"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  Limpiar lote
                </button>
              )}
            </div>
          </div>

          <input
            ref={proposalsInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={(e) => {
              handleProposalsAdded(e.target.files);
              e.target.value = '';
            }}
          />
          <input
            ref={folderInputRef}
            type="file"
            webkitdirectory=""
            directory=""
            multiple
            className="hidden"
            onChange={(e) => {
              handleProposalsAdded(e.target.files);
              e.target.value = '';
            }}
          />

          <div
            role="button"
            tabIndex={0}
            aria-label="Cargar archivos de propuestas"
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
            className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-8 cursor-pointer transition ${
              dragProposals
                ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-500/15'
                : 'border-slate-300 hover:border-indigo-500 bg-slate-50 dark:border-slate-700 dark:hover:border-indigo-500 dark:bg-slate-950'
            }`}
          >
            <UploadCloud className="w-9 h-9 mb-2.5 text-indigo-600 dark:text-indigo-400" strokeWidth={1.75} />
            <span className="text-sm font-bold text-slate-900 dark:text-white text-center">
              Arrastra archivos o una carpeta completa aquí, o haz clic para explorar
            </span>
            <div className="flex flex-wrap items-center justify-center gap-2 mt-3">
              {['pdf', 'xlsx', 'jpg', 'png'].map((ext) => {
                const meta = MULTIMODAL_BADGE[ext];
                return (
                  <span
                    key={ext}
                    className={`inline-flex items-center gap-1 text-xs font-semibold px-2.5 py-0.5 rounded-md border ${meta.cls}`}
                  >
                    <span className="font-bold">{meta.label}</span>
                    <span>· {meta.hint}</span>
                  </span>
                );
              })}
            </div>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                folderInputRef.current?.click();
              }}
              className="mt-4 inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg bg-white hover:bg-slate-100 dark:bg-slate-900 dark:hover:bg-slate-800 border border-slate-300 dark:border-slate-700 text-xs font-semibold text-slate-800 dark:text-slate-200 shadow-sm transition"
            >
              <FolderOpen className="w-4 h-4 text-indigo-600 dark:text-indigo-400" strokeWidth={1.75} />
              <span>Seleccionar carpeta completa (ej. propuestas/)</span>
            </button>
          </div>

          {dropWarning && (
            <div className="flex items-center gap-2 text-xs font-medium text-amber-900 dark:text-amber-100 bg-amber-50 dark:bg-amber-950/50 border border-amber-200 dark:border-amber-800 rounded-lg px-3.5 py-2.5">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{dropWarning}</span>
            </div>
          )}

          {proposalFiles.length > 0 && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
                <span className="font-semibold">Resumen multimodal:</span>
                {Object.entries(formatCounts).map(([ext, cnt]) => (
                  <span
                    key={ext}
                    className="px-2.5 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 font-mono font-semibold text-slate-800 dark:text-slate-200"
                  >
                    {cnt} {ext.toUpperCase()}
                  </span>
                ))}
              </div>

              <div className="max-h-64 overflow-y-auto pr-1 grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {[...proposalFiles]
                  .sort((a, b) => a.name.localeCompare(b.name))
                  .map((file) => {
                    const ext = getExt(file.name);
                    const meta = MULTIMODAL_BADGE[ext] || {
                      label: ext.toUpperCase(),
                      hint: 'Archivo',
                      cls: 'bg-slate-100 text-slate-800 border-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700',
                    };
                    return (
                      <div
                        key={file.name}
                        className="flex items-center justify-between gap-2.5 px-3.5 py-2.5 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <span
                            className={`text-xs font-bold uppercase px-2 py-0.5 rounded-md border shrink-0 ${meta.cls}`}
                          >
                            {meta.label}
                          </span>
                          <div className="min-w-0">
                            <div
                              className="text-xs font-semibold text-slate-900 dark:text-white truncate"
                              title={file.name}
                            >
                              {file.name}
                            </div>
                            <div className="text-xs text-slate-500 dark:text-slate-400">
                              {meta.hint} · {formatFileSize(file.size)}
                            </div>
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => removeProposal(file.name)}
                          aria-label={`Quitar ${file.name}`}
                          className="p-1.5 rounded-lg text-slate-500 hover:text-rose-700 hover:bg-rose-50 dark:text-slate-400 dark:hover:text-rose-300 dark:hover:bg-rose-950/50 transition shrink-0"
                        >
                          <X className="w-4 h-4" />
                        </button>
                      </div>
                    );
                  })}
              </div>
            </div>
          )}

          {/* Opción de Consulta Web de Mercado */}
          <div className="flex items-center justify-between gap-4 p-4 rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800">
            <div className="flex items-start gap-3">
              <Globe className="w-5 h-5 text-indigo-600 dark:text-indigo-400 shrink-0 mt-0.5" strokeWidth={1.75} />
              <div>
                <div className="text-sm font-semibold text-slate-900 dark:text-white">
                  Contraste web de precios de mercado en tiempo real
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
                  Valida los ítems cotizados contra precios reales del mercado en línea con caché cifrada.
                </p>
              </div>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={enableLiveWeb}
              aria-label="Contraste web de precios de mercado en tiempo real"
              onClick={() => setEnableLiveWeb(!enableLiveWeb)}
              className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors ${
                enableLiveWeb ? 'bg-indigo-600' : 'bg-slate-300 dark:bg-slate-700'
              }`}
            >
              <span
                className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow transition ${
                  enableLiveWeb ? 'translate-x-5' : 'translate-x-0'
                }`}
              />
            </button>
          </div>

          {error && (
            <div
              role="alert"
              className="flex items-center gap-2 text-sm font-semibold text-rose-900 dark:text-rose-100 bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 rounded-lg px-4 py-3"
            >
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {isCargador && (
            <div className="rounded-xl border border-indigo-200 bg-indigo-50 text-indigo-900 dark:bg-indigo-950/40 dark:border-indigo-800 dark:text-indigo-100 px-4 py-3 text-xs">
              <span>
                <strong>Rol Analista de Contrataciones:</strong> puedes registrar el expediente en etapa «En recepción». La ejecución de auditoría IA requiere rol Evaluador o Comité.
              </span>
            </div>
          )}

          {/* Footer Paso 2 */}
          <div className="pt-4 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => setWizardStep(1)}
              className="inline-flex items-center gap-2 h-10 px-4 rounded-lg border border-slate-300 dark:border-slate-700 bg-white hover:bg-slate-50 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-100 text-sm font-semibold transition"
            >
              <ArrowLeft className="w-4 h-4" strokeWidth={1.75} />
              <span>Atrás</span>
            </button>

            {isCargador ? (
              <button
                type="button"
                disabled={savingReception || proposalFiles.length === 0}
                title={proposalFiles.length === 0 ? 'Adjunta al menos una propuesta' : undefined}
                onClick={onSaveReceptionOnly}
                className="inline-flex items-center gap-2 h-10 px-5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-200 disabled:text-slate-500 dark:disabled:bg-slate-800 dark:disabled:text-slate-400 text-white text-sm font-semibold shadow-sm transition"
              >
                <FolderPlus className="w-4 h-4" strokeWidth={1.75} />
                <span>{savingReception ? 'Guardando...' : 'Guardar en Recepción'}</span>
              </button>
            ) : (
              <button
                type="button"
                disabled={isRunning || proposalFiles.length === 0 || !canExecuteAudit}
                title={
                  !canExecuteAudit
                    ? 'Permiso requerido: Evaluador Técnico-Financiero o Comité de Adjudicación'
                    : proposalFiles.length === 0
                    ? 'Adjunta al menos una propuesta antes de iniciar la auditoría'
                    : undefined
                }
                onClick={onStartAudit}
                className="inline-flex items-center gap-2 h-10 px-5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-200 disabled:text-slate-500 dark:disabled:bg-slate-800 dark:disabled:text-slate-400 text-white text-sm font-semibold shadow-sm transition"
              >
                {!canExecuteAudit && <Lock className="w-4 h-4" strokeWidth={1.75} />}
                <span>
                  {isRunning ? 'Ejecutando Auditoría...' : 'Iniciar Auditoría Autónoma'}
                </span>
                {canExecuteAudit && <ArrowRight className="w-4 h-4" strokeWidth={1.75} />}
              </button>
            )}
          </div>
        </section>
      )}

      {/* PASO 3: Sala de Procesamiento en Vivo (SSE) */}
      {wizardStep === 3 && (
        <div className="space-y-4">
          {!isRunning && report && (
            <div className="bg-white dark:bg-slate-900 border border-emerald-200 dark:border-emerald-800 rounded-xl p-5 flex flex-wrap items-center justify-between gap-4 shadow-sm">
              <div className="flex items-center gap-3">
                <span className="w-10 h-10 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-700 dark:bg-emerald-500/15 dark:border-emerald-500/30 dark:text-emerald-300 flex items-center justify-center shrink-0">
                  <CheckCircle2 className="w-5 h-5" strokeWidth={1.75} />
                </span>
                <div>
                  <div className="text-sm font-bold text-slate-900 dark:text-white">
                    Auditoría completada y sellada en bóveda AES-256-GCM
                  </div>
                  <div className="text-xs text-slate-600 dark:text-slate-400">
                    {report.summary?.valid_count || 0} oferta(s) válida(s) ·{' '}
                    {report.summary?.discarded_count || 0} descartada(s)
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={onResetWizard}
                  className="h-10 px-4 rounded-lg border border-slate-300 dark:border-slate-700 bg-white hover:bg-slate-50 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-sm font-semibold transition"
                >
                  Nueva Evaluación
                </button>
                <button
                  type="button"
                  onClick={onOpenEvaluatedReport}
                  className="inline-flex items-center gap-2 h-10 px-5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-semibold shadow-sm transition"
                >
                  <span>Ver Expediente y Dictamen</span>
                  <ArrowRight className="w-4 h-4" strokeWidth={1.75} />
                </button>
              </div>
            </div>
          )}

          <AgentTracePanel
            events={traceEvents}
            progress={progress}
            isRunning={isRunning}
            totalProposals={proposalFiles.length}
            enableLiveWeb={enableLiveWeb}
            report={report}
          />

          {error && (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 text-sm font-semibold text-rose-900 dark:text-rose-100 bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 rounded-xl px-4 py-3"
            >
              <span className="flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                {error}
              </span>
              <button
                type="button"
                onClick={() => setWizardStep(2)}
                className="h-9 px-3 rounded-lg bg-white dark:bg-slate-900 border border-rose-300 dark:border-rose-700 text-xs font-semibold"
              >
                Volver al Paso 2
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
