import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Volume2, Square, FileText, Loader2 } from 'lucide-react';
import {
  downloadReportFile,
  fetchVerdictAudioBlobUrl,
  getOficioPdfDownloadUrl,
} from '../api';
import { cleanText, safeNumber } from '../utils/format';

const NATURAL_VOICE_HINTS = [
  'google',
  'natural',
  'neural',
  'online',
  'siri',
  'enhanced',
  'premium',
  'paola',
  'sebastian',
  'sebastián',
  'monica',
  'mónica',
  'paulina',
  'sabina',
  'dalia',
  'alvaro',
  'álvaro',
  'helena',
  'lucia',
  'lucía',
  'jorge',
  'raúl',
  'raul',
  'elvira',
  'camila',
  'sofia',
  'sofía',
  'valentina',
];

const ROBOTIC_VOICE_HINTS = [
  'espeak',
  'speech-dispatcher',
  'mbrola',
  'festival',
  'flite',
  'pico',
  'rhvoice',
];

const PREFERRED_ES_LANGS = ['es-ve', 'es-419', 'es-co', 'es-mx', 'es-us', 'es-ar', 'es-es', 'es'];

function isRoboticSpanishVoice(voice) {
  const name = String(voice?.name || '').toLowerCase();
  if (ROBOTIC_VOICE_HINTS.some((hint) => name.includes(hint))) return true;
  if (/^spanish\s*\([^)]+\)/i.test(voice?.name || '') || name.includes('+')) return true;
  return false;
}

function scoreSpanishVoice(voice) {
  const lang = String(voice?.lang || '').toLowerCase();
  if (!lang.startsWith('es')) return -1;

  const name = String(voice?.name || '').toLowerCase();
  const isRobotic = isRoboticSpanishVoice(voice);
  const hasNaturalHint = NATURAL_VOICE_HINTS.some((hint) => name.includes(hint));
  const isRemote = voice?.localService === false;

  let score = 0;
  if (!isRobotic) score += 100;
  if (hasNaturalHint) score += 60;
  if (isRemote) score += 40;

  const langRank = PREFERRED_ES_LANGS.findIndex((prefix) => lang.startsWith(prefix));
  score += langRank >= 0 ? (PREFERRED_ES_LANGS.length - langRank) * 5 : 1;
  return score;
}

function pickBestSpanishVoice(voices) {
  if (!Array.isArray(voices) || voices.length === 0) {
    return { bestVoice: null, isNatural: false };
  }
  const spanishVoices = voices
    .filter((v) => String(v?.lang || '').toLowerCase().startsWith('es'))
    .sort((a, b) => scoreSpanishVoice(b) - scoreSpanishVoice(a));

  if (spanishVoices.length === 0) {
    return { bestVoice: null, isNatural: false };
  }

  const bestVoice = spanishVoices[0];
  const isNatural = !isRoboticSpanishVoice(bestVoice) && (
    bestVoice.localService === false ||
    NATURAL_VOICE_HINTS.some((hint) => String(bestVoice.name || '').toLowerCase().includes(hint))
  );
  return { bestVoice, isNatural };
}

function splitSpeechSentences(text, maxChars = 175) {
  const cleaned = String(text || '').replace(/\s+/g, ' ').trim();
  if (!cleaned) return [];
  const parts = cleaned.split(/(?<=[.!?;:])\s+/);
  const chunks = [];
  let buf = '';
  for (const part of parts) {
    if (`${buf} ${part}`.trim().length <= maxChars) {
      buf = `${buf} ${part}`.trim();
    } else {
      if (buf) chunks.push(buf);
      buf = part;
    }
  }
  if (buf) chunks.push(buf);
  return chunks;
}

function formatMoneyForVoice(value) {
  const num = safeNumber(value, 0);
  const rounded = Math.round(num);
  if (Math.abs(num - rounded) < 0.005) {
    return rounded.toLocaleString('es-VE');
  }
  return num.toLocaleString('es-VE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function VerdictVoiceBar({ report, onToast, userKey }) {
  const [speaking, setSpeaking] = useState(false);
  const [loadingAudio, setLoadingAudio] = useState(false);
  const [engineLabel, setEngineLabel] = useState('');
  const [downloadingOficio, setDownloadingOficio] = useState(false);
  const [voices, setVoices] = useState([]);

  const audioRef = useRef(null);
  const audioBlobCacheRef = useRef(new Map());
  const utterancesRef = useRef([]);
  const watchdogRef = useRef(null);
  const playSessionRef = useRef(0);

  const speechSupported =
    typeof window !== 'undefined' &&
    'speechSynthesis' in window &&
    typeof SpeechSynthesisUtterance !== 'undefined';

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
      (acc, v) => acc + Math.max(1, v.reasons?.length || 1),
      0
    );

    const savingsPhrase =
      savingsPct >= 0.5
        ? `logrando un ahorro del ${savingsPct.toFixed(1)} por ciento frente al promedio de ofertas válidas`
        : 'manteniendo la mejor eficiencia técnico financiera del proceso';

    const threatsPhrase =
      threatsCount === 1
        ? 'neutralizó 1 hallazgo de riesgo o descarte'
        : `neutralizó ${threatsCount} hallazgos de riesgo o descarte`;

    return (
      `Dictamen del Comité para ${projName}. ` +
      `Se recomienda adjudicar a ${cleanText(rec.provider_name, rec.proposal_id)}, ` +
      `con un costo total real de ${formatMoneyForVoice(rec.tco_usd)} dólares americanos, ` +
      `equivalentes a ${formatMoneyForVoice(rec.tco_ves)} bolívares a tasa del Banco Central de Venezuela, ${savingsPhrase}. ` +
      `La auditoría determinista ${threatsPhrase} en el lote evaluado.`
    );
  }, [report]);

  useEffect(() => {
    if (!speechSupported) return undefined;
    const synth = window.speechSynthesis;
    const refreshVoices = () => {
      const list = synth.getVoices?.() || [];
      if (list.length > 0) setVoices(list);
    };
    refreshVoices();
    synth.addEventListener?.('voiceschanged', refreshVoices);
    return () => {
      synth.removeEventListener?.('voiceschanged', refreshVoices);
    };
  }, [speechSupported]);

  const stopPlayback = useCallback(() => {
    playSessionRef.current += 1;
    if (watchdogRef.current) {
      window.clearTimeout(watchdogRef.current);
      watchdogRef.current = null;
    }
    utterancesRef.current = [];
    if (audioRef.current) {
      audioRef.current.onended = null;
      audioRef.current.onerror = null;
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    if (speechSupported) {
      window.speechSynthesis.cancel();
    }
    setLoadingAudio(false);
    setSpeaking(false);
    setEngineLabel('');
  }, [speechSupported]);

  useEffect(() => {
    stopPlayback();
  }, [report?.evaluation_id, userKey, stopPlayback]);

  useEffect(() => {
    const onUnload = () => {
      if (speechSupported) {
        window.speechSynthesis.cancel();
      }
    };
    window.addEventListener('beforeunload', onUnload);
    return () => {
      window.removeEventListener('beforeunload', onUnload);
      stopPlayback();
      for (const url of audioBlobCacheRef.current.values()) {
        window.URL.revokeObjectURL(url);
      }
      audioBlobCacheRef.current.clear();
    };
  }, [speechSupported, stopPlayback]);

  if (!report?.recommended) return null;

  const speakWithWebSpeech = (voice, { naturalLabel, onSilentFailure }) => {
    if (!speechSupported) return false;
    const synth = window.speechSynthesis;
    const sessionId = playSessionRef.current;
    const chunks = splitSpeechSentences(verdictScript, 175);
    if (chunks.length === 0) return false;

    const launchQueue = () => {
      if (playSessionRef.current !== sessionId) return;
      let started = false;
      utterancesRef.current = [];

      watchdogRef.current = window.setTimeout(() => {
        if (playSessionRef.current !== sessionId || started) return;
        synth.cancel();
        utterancesRef.current = [];
        onSilentFailure?.();
      }, 1500);

      chunks.forEach((chunk, idx) => {
        const utt = new SpeechSynthesisUtterance(chunk);
        if (voice) {
          utt.voice = voice;
          utt.lang = voice.lang || 'es-419';
        } else {
          utt.lang = 'es-419';
        }
        utt.rate = 1.0;
        utt.pitch = 1.0;

        if (idx === 0) {
          utt.onstart = () => {
            started = true;
            if (watchdogRef.current) {
              window.clearTimeout(watchdogRef.current);
              watchdogRef.current = null;
            }
          };
        }

        utt.onerror = (ev) => {
          if (playSessionRef.current !== sessionId) return;
          if (ev?.error === 'canceled' || ev?.error === 'interrupted') return;
          if (watchdogRef.current) {
            window.clearTimeout(watchdogRef.current);
            watchdogRef.current = null;
          }
          if (!started && onSilentFailure) {
            synth.cancel();
            onSilentFailure();
          } else {
            stopPlayback();
          }
        };

        if (idx === chunks.length - 1) {
          utt.onend = () => {
            if (playSessionRef.current === sessionId) {
              stopPlayback();
            }
          };
        }

        utterancesRef.current.push(utt);
        synth.speak(utt);
      });

      setEngineLabel(naturalLabel);
      setSpeaking(true);
    };

    // En Chromium Linux llamar cancel() + speak() en el mismo tick descarta el utterance
    if (synth.speaking || synth.pending) {
      synth.cancel();
      window.setTimeout(launchQueue, 60);
    } else {
      launchQueue();
    }
    return true;
  };

  const playNaturalSpanishAudio = async (fallbackVoice) => {
    const sessionId = playSessionRef.current;
    const evalId = report.evaluation_id;
    setLoadingAudio(true);

    try {
      let blobUrl = audioBlobCacheRef.current.get(evalId);
      if (!blobUrl) {
        blobUrl = await fetchVerdictAudioBlobUrl(evalId);
        audioBlobCacheRef.current.set(evalId, blobUrl);
      }
      if (playSessionRef.current !== sessionId) return;

      const audio = new Audio(blobUrl);
      audioRef.current = audio;
      audio.onended = () => {
        if (playSessionRef.current === sessionId) {
          stopPlayback();
        }
      };
      audio.onerror = () => {
        if (playSessionRef.current !== sessionId) return;
        audioRef.current = null;
        if (fallbackVoice && speakWithWebSpeech(fallbackVoice, { naturalLabel: 'Voz local navegador' })) {
          return;
        }
        setEngineLabel('Transcripción en sala');
        setSpeaking(true);
      };

      await audio.play();
      if (playSessionRef.current !== sessionId) {
        audio.pause();
        return;
      }
      setLoadingAudio(false);
      setEngineLabel('Voz natural ES-419');
      setSpeaking(true);
    } catch {
      if (playSessionRef.current !== sessionId) return;
      setLoadingAudio(false);
      if (fallbackVoice && speakWithWebSpeech(fallbackVoice, { naturalLabel: 'Voz local navegador' })) {
        return;
      }
      onToast?.('Audio no disponible en este entorno; mostrando transcripción en pantalla.', 'info');
      setEngineLabel('Transcripción en sala');
      setSpeaking(true);
    }
  };

  const handleToggleSpeech = async () => {
    if (speaking || loadingAudio) {
      stopPlayback();
      return;
    }

    const sessionId = playSessionRef.current + 1;
    playSessionRef.current = sessionId;

    const currentVoices =
      voices.length > 0
        ? voices
        : speechSupported
          ? window.speechSynthesis.getVoices?.() || []
          : [];
    const { bestVoice, isNatural } = pickBestSpanishVoice(currentVoices);

    if (speechSupported && bestVoice && isNatural) {
      speakWithWebSpeech(bestVoice, {
        naturalLabel: `Voz nativa (${bestVoice.lang})`,
        onSilentFailure: () => {
          if (playSessionRef.current === sessionId) {
            void playNaturalSpanishAudio(null);
          }
        },
      });
      return;
    }

    // Si solo hay voz robótica (espeak) o ninguna voz (Chromium Linux), reproducir MP3 natural en español
    await playNaturalSpanishAudio(bestVoice);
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
          aria-pressed={speaking || loadingAudio}
          className={`inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg text-xs font-semibold border transition ${
            speaking || loadingAudio
              ? 'bg-amber-50 border-amber-300 text-amber-900 dark:bg-amber-950/60 dark:border-amber-700 dark:text-amber-100'
              : 'bg-white hover:bg-slate-100 border-slate-300 text-slate-800 dark:bg-slate-800 dark:hover:bg-slate-700 dark:border-slate-700 dark:text-slate-100'
          }`}
        >
          {loadingAudio ? (
            <>
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
              <span>Preparando voz en español...</span>
            </>
          ) : speaking ? (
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
          className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 disabled:opacity-60 text-white text-xs font-semibold shadow-sm transition"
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
          className="rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 px-3.5 py-2.5 text-xs text-slate-800 dark:text-slate-200 leading-relaxed space-y-1"
        >
          <div className="flex items-center justify-between gap-2">
            <strong className="text-indigo-700 dark:text-indigo-300">Narración en Sala</strong>
            {engineLabel && (
              <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                {engineLabel}
              </span>
            )}
          </div>
          <p>{verdictScript}</p>
        </div>
      )}
    </div>
  );
}
