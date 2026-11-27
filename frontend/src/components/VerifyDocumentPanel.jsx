import React, { useEffect, useRef, useState } from 'react';
import {
  ShieldCheck,
  ShieldAlert,
  UploadCloud,
  Search,
  CheckCircle2,
  XCircle,
  FileCheck2,
  ArrowLeft,
  Loader2,
} from 'lucide-react';
import { verifyDocumentPdf, verifyDocumentSeal } from '../api';
import { cleanText, formatDateTime, formatUsd, formatVes } from '../utils/format';

export function VerifyDocumentPanel({ initialSeal = '', onBackToLogin }) {
  const [sealInput, setSealInput] = useState(initialSeal);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [dragOver, setDragOver] = useState(false);
  const fileRef = useRef(null);

  useEffect(() => {
    if (!initialSeal) return;
    setSealInput(initialSeal);
    setLoading(true);
    setError('');
    verifyDocumentSeal(initialSeal)
      .then(setResult)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [initialSeal]);

  const handleFileCheck = async (file) => {
    if (!file) return;
    setLoading(true);
    setError('');
    try {
      const res = await verifyDocumentPdf(file);
      setResult(res);
    } catch (err) {
      setError(err.message || 'No se pudo verificar el archivo PDF.');
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  const handleSealSearch = async (e) => {
    e.preventDefault();
    const s = sealInput.trim();
    if (!s) return;
    setLoading(true);
    setError('');
    try {
      const res = await verifyDocumentSeal(s);
      setResult(res);
    } catch (err) {
      setError(err.message || 'No se pudo verificar el sello.');
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  const isAuthentic = result?.status === 'authentic' && result?.authentic === true;
  const isTampered = result && !isAuthentic;

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="w-10 h-10 rounded-xl bg-indigo-50 dark:bg-indigo-500/15 border border-indigo-200 dark:border-indigo-500/30 flex items-center justify-center text-indigo-600 dark:text-indigo-400">
              <FileCheck2 className="w-5 h-5" strokeWidth={1.75} />
            </span>
            <div>
              <h1 className="text-lg font-bold text-slate-900 dark:text-white">
                Verificador Criptográfico de Actas PDF (SHA-256 · Ed25519)
              </h1>
              <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-400">
                Sube el Informe Ejecutivo o el Oficio de Adjudicación PDF para comprobar que no fue adulterado en un solo byte
              </p>
            </div>
          </div>

          {onBackToLogin && (
            <button
              type="button"
              onClick={onBackToLogin}
              className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 transition"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Ir a SIAE
            </button>
          )}
        </div>

        {/* Dropzone PDF */}
        <input
          ref={fileRef}
          type="file"
          accept=".pdf,application/pdf"
          className="hidden"
          onChange={(e) => {
            handleFileCheck(e.target.files?.[0]);
            e.target.value = '';
          }}
        />
        <div
          role="button"
          tabIndex={loading ? -1 : 0}
          aria-disabled={loading}
          aria-label="Subir acta PDF para verificar autenticidad"
          onClick={() => !loading && fileRef.current?.click()}
          onKeyDown={(e) => {
            if (!loading && (e.key === 'Enter' || e.key === ' ')) {
              e.preventDefault();
              fileRef.current?.click();
            }
          }}
          onDragOver={(e) => {
            e.preventDefault();
            if (!loading) setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            if (!loading) handleFileCheck(e.dataTransfer?.files?.[0]);
          }}
          className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-8 transition ${
            loading
              ? 'border-indigo-400 bg-indigo-50/60 dark:bg-indigo-950/30 cursor-wait opacity-85'
              : dragOver
              ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-500/15 cursor-pointer'
              : 'border-slate-300 hover:border-indigo-500 bg-slate-50 dark:border-slate-700 dark:hover:border-indigo-500 dark:bg-slate-950 cursor-pointer'
          }`}
        >
          {loading ? (
            <>
              <Loader2 className="w-8 h-8 mb-2 text-indigo-600 dark:text-indigo-400 animate-spin" />
              <span className="text-sm font-bold text-slate-900 dark:text-white text-center">
                Calculando SHA-256 y validando firma Ed25519...
              </span>
              <span className="text-xs text-slate-600 dark:text-slate-400 mt-1">
                Verificando integridad criptográfica del documento
              </span>
            </>
          ) : (
            <>
              <UploadCloud className="w-8 h-8 mb-2 text-indigo-600 dark:text-indigo-400" strokeWidth={1.75} />
              <span className="text-sm font-bold text-slate-900 dark:text-white text-center">
                Arrastra un Acta u Oficio PDF aquí o haz clic para verificar
              </span>
              <span className="text-xs text-slate-600 dark:text-slate-400 mt-1">
                Validación bit-a-bit SHA-256 + Firma Asimétrica Ed25519
              </span>
            </>
          )}
        </div>

        {/* Búsqueda por Código de Sello QR */}
        <form onSubmit={handleSealSearch} className="flex flex-wrap gap-2">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <label htmlFor="verify-seal-input" className="sr-only">
              Código de sello SIAE
            </label>
            <input
              id="verify-seal-input"
              type="text"
              value={sealInput}
              onChange={(e) => setSealInput(e.target.value)}
              placeholder="O consulta por código de sello QR (ej. ACTA-A1B2C3D4E5)"
              className="w-full h-10 pl-9 pr-3 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 text-sm font-mono text-slate-900 dark:text-white"
            />
          </div>
          <button
            type="submit"
            disabled={loading || !sealInput.trim()}
            className="h-10 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-semibold transition"
          >
            {loading ? 'Verificando...' : 'Verificar Sello'}
          </button>
        </form>

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 text-rose-900 dark:bg-rose-950/60 dark:border-rose-800 dark:text-rose-100 px-4 py-3 text-xs font-semibold">
            {error}
          </div>
        )}
      </section>

      {/* Guía inicial cuando aún no hay documento verificado */}
      {!result && !loading && !error && (
        <section className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 p-5 grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs text-slate-700 dark:text-slate-300">
          <div className="space-y-1">
            <span className="font-bold text-indigo-700 dark:text-indigo-300">1. Descarga el Acta PDF</span>
            <p className="text-slate-600 dark:text-slate-400">
              Exporta el Informe Ejecutivo o el Oficio de Adjudicación desde un expediente evaluado.
            </p>
          </div>
          <div className="space-y-1">
            <span className="font-bold text-indigo-700 dark:text-indigo-300">2. Sube el archivo o código QR</span>
            <p className="text-slate-600 dark:text-slate-400">
              Arrastra el PDF arriba o pega el identificador de sello (ej. ACTA-...).
            </p>
          </div>
          <div className="space-y-1">
            <span className="font-bold text-indigo-700 dark:text-indigo-300">3. Verificación bit-a-bit</span>
            <p className="text-slate-600 dark:text-slate-400">
              Comprueba la huella SHA-256 y firma Ed25519 sin alterar el contenido.
            </p>
          </div>
        </section>
      )}

      {/* Resultado del Verificador */}
      {result && (
        <section
          aria-live="polite"
          className={`rounded-xl border-2 p-6 space-y-4 shadow-sm ${
            isAuthentic
              ? 'bg-emerald-50 border-emerald-400 text-emerald-950 dark:bg-emerald-950/40 dark:border-emerald-600 dark:text-emerald-100'
              : 'bg-rose-50 border-rose-400 text-rose-950 dark:bg-rose-950/50 dark:border-rose-600 dark:text-rose-100'
          }`}
        >
          <div className="flex items-start gap-3">
            {isAuthentic ? (
              <ShieldCheck className="w-7 h-7 text-emerald-700 dark:text-emerald-300 shrink-0" />
            ) : (
              <ShieldAlert className="w-7 h-7 text-rose-700 dark:text-rose-300 shrink-0" />
            )}
            <div className="space-y-1">
              <h2 className="text-lg font-extrabold flex items-center gap-2">
                {isAuthentic ? (
                  <>
                    <CheckCircle2 className="w-5 h-5" />
                    <span>ACTA AUTÉNTICA E INMUTABLE</span>
                  </>
                ) : (
                  <>
                    <XCircle className="w-5 h-5" />
                    <span>DOCUMENTO ADULTERADO O INVÁLIDO</span>
                  </>
                )}
              </h2>
              <p className="text-sm leading-relaxed">
                {cleanText(result.message, isAuthentic ? 'Documento íntegro.' : 'No coincide con el sello.')}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-xl bg-white/90 dark:bg-slate-900/90 border border-slate-200 dark:border-slate-800 p-4 text-xs text-slate-800 dark:text-slate-200">
            <div>
              <span className="text-slate-500 dark:text-slate-400">Sello: </span>
              <strong className="font-mono">{cleanText(result.seal_id, 'No presente')}</strong>
            </div>
            <div>
              <span className="text-slate-500 dark:text-slate-400">Firma Ed25519: </span>
              <strong className={result.ed25519_valid ? 'text-emerald-700 dark:text-emerald-300' : 'text-rose-700 dark:text-rose-300'}>
                {result.ed25519_valid ? 'Válida' : 'Inválida'}
              </strong>
            </div>
            {result.issued_at && (
              <div>
                <span className="text-slate-500 dark:text-slate-400">Emitida: </span>
                <strong className="font-mono tabular-nums">{formatDateTime(result.issued_at)}</strong>
              </div>
            )}
            {cleanText(result.summary?.project_name) && (
              <div>
                <span className="text-slate-500 dark:text-slate-400">Proceso: </span>
                <strong>{cleanText(result.summary.project_name)}</strong>
              </div>
            )}
            {cleanText(result.summary?.recommended_provider) && (
              <div className="sm:col-span-2">
                <span className="text-slate-500 dark:text-slate-400">Proveedor Recomendado: </span>
                <strong>{cleanText(result.summary.recommended_provider)}</strong>
                {result.summary.recommended_tco_usd != null && (
                  <span className="font-mono tabular-nums ml-2">
                    ({formatUsd(result.summary.recommended_tco_usd)}
                    {result.summary.recommended_tco_ves != null
                      ? ` / ${formatVes(result.summary.recommended_tco_ves)}`
                      : ''}
                    )
                  </span>
                )}
              </div>
            )}
            {cleanText(result.expected_sha256) && (
              <div className="sm:col-span-2 font-mono break-all">
                <span className="text-slate-500 dark:text-slate-400">SHA-256 Esperado: </span>
                {cleanText(result.expected_sha256)}
              </div>
            )}
            {cleanText(result.received_sha256) && (
              <div className="sm:col-span-2 font-mono break-all">
                <span className="text-slate-500 dark:text-slate-400">SHA-256 Recibido: </span>
                <span className={isTampered ? 'text-rose-700 dark:text-rose-300 font-bold' : ''}>
                  {cleanText(result.received_sha256)}
                </span>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
