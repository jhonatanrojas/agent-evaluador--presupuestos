import React, { useEffect, useMemo, useState } from 'react';
import { Volume2, Square, FileText } from 'lucide-react';
import { downloadReportFile, getOficioPdfDownloadUrl } from '../api';
import { cleanText } from '../utils/format';

export function VerdictVoiceBar({ report, onToast }) {
  const [speaking, setSpeaking] = useState(false);
  const [downloadingOficio, setDownloadingOficio] = useState(false);

  const speechSupported =
    typeof window !== 'undefined' && 'speechSynthesis' in window;

  const verdictScript = useMemo(() => {
    if (!report?.recommended) return '';
    const rec = report.recommended;
    const projName = cleanText(report.project?.name, 'este proceso');
    const table = report.comparative_table || [];
    const validRows = table.filter((r) => r.status === 'valid');
    const avgValidTco =
      validRows.length > 0
        ? validRows.reduce((s, r) => s + Number(r.tco_usd || 0), 0) / validRows.length
        : Number(rec.tco_usd || 0);
    const savingsPct =
      avgValidTco > 0
        ? Math.max(0, ((avgValidTco - Number(rec.tco_usd || 0)) / avgValidTco) * 100)
        : 0;
    const threatsCount = (report.discard_verdicts || []).reduce(
      (acc, v) => acc + (v.reasons?.length || 1),
      0
    );

    const savingsPhrase =
      savingsPct >= 0.5
        ? `logrando un ahorro del ${savingsPct.toFixed(1)} por ciento frente al promedio de ofertas válidas`
        : 'manteniendo la mejor eficiencia técnico-financiera del proceso';

    return (
      `Dictamen del Comité para ${projName}. ` +
      `Se recomienda adjudicar a ${cleanText(rec.provider_name, rec.proposal_id)}, ` +
      `con un Costo Total Real de ${Number(rec.tco_usd || 0).toFixed(2)} dólares americanos ` +
      `equivalentes a ${Number(rec.tco_ves || 0).toFixed(2)} bolívares BCV, ${savingsPhrase}. ` +
      `La auditoría determinista neutralizó ${threatsCount} hallazgo de riesgo o descarte en el lote.`
    );
  }, [report]);

  useEffect(() => {
    return () => {
      if (speechSupported) {
        window.speechSynthesis.cancel();
      }
    };
  }, [speechSupported, report?.evaluation_id]);

  if (!report?.recommended) return null;

  const handleToggleSpeech = () => {
    if (!speechSupported) {
      onToast?.('Tu navegador no soporta síntesis de voz; mostrando transcripción en pantalla.', 'info');
      setSpeaking((s) => !s);
      return;
    }
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(verdictScript);
    const voices = window.speechSynthesis.getVoices();
    const esVoice =
      voices.find((v) => v.lang?.toLowerCase().startsWith('es-ve')) ||
      voices.find((v) => v.lang?.toLowerCase().startsWith('es-419')) ||
      voices.find((v) => v.lang?.toLowerCase().startsWith('es'));
    if (esVoice) utterance.voice = esVoice;
    utterance.lang = esVoice?.lang || 'es-ES';
    utterance.rate = 1.02;
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utterance);
  };

  const handleDownloadOficio = async () => {
    setDownloadingOficio(true);
    try {
      const fname = await downloadReportFile(
        getOficioPdfDownloadUrl(report.evaluation_id),
        `oficio_adjudicacion_${report.evaluation_id}.pdf`
      );
      onToast?.(`Oficio Oficial generado con sello QR + Ed25519: ${fname}`, 'success');
    } catch (err) {
      onToast?.(err.message || 'No se pudo generar el Oficio de Adjudicación.', 'error');
    } finally {
      setDownloadingOficio(false);
    }
  };

  return (
    <div className="space-y-2.5 pt-2">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={handleToggleSpeech}
          aria-pressed={speaking}
          className={`inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg text-xs font-semibold border transition ${
            speaking
              ? 'bg-amber-50 border-amber-300 text-amber-900 dark:bg-amber-950/60 dark:border-amber-700 dark:text-amber-100'
              : 'bg-white hover:bg-slate-100 border-slate-300 text-slate-800 dark:bg-slate-800 dark:hover:bg-slate-700 dark:border-slate-700 dark:text-slate-100'
          }`}
        >
          {speaking ? (
            <>
              <Square className="w-3.5 h-3.5 fill-current" />
              <span>Detener Lectura</span>
            </>
          ) : (
            <>
              <Volume2 className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />
              <span>Escuchar Dictamen de Comité</span>
            </>
          )}
        </button>

        <button
          type="button"
          disabled={downloadingOficio}
          onClick={handleDownloadOficio}
          className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white text-xs font-semibold shadow-sm transition"
        >
          <FileText className="w-3.5 h-3.5" />
          <span>
            {downloadingOficio ? 'Generando Oficio...' : 'Generar Oficio de Adjudicación'}
          </span>
        </button>
      </div>

      {speaking && (
        <div
          aria-live="polite"
          className="rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 px-3.5 py-2.5 text-xs text-slate-800 dark:text-slate-200 leading-relaxed"
        >
          <strong className="text-indigo-700 dark:text-indigo-300">Narración en Sala: </strong>
          {verdictScript}
        </div>
      )}
    </div>
  );
}
