import React, { useCallback, useEffect, useState } from 'react';
import {
  Settings,
  KeyRound,
  Cpu,
  Eye,
  Database,
  Globe,
  PlugZap,
  Save,
  RotateCcw,
  CheckCircle2,
  AlertCircle,
  Lock,
  Loader2,
  ShieldCheck,
} from 'lucide-react';
import {
  fetchOpenRouterSettings,
  testOpenRouterConnection,
  updateOpenRouterSettings,
} from '../api';
import { cleanText } from '../utils/format';

export function SettingsPanel({ currentUser, onToast }) {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState('');

  const [configMeta, setConfigMeta] = useState(null);
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [visionModel, setVisionModel] = useState('');
  const [reasoningModel, setReasoningModel] = useState('');
  const [embeddingModel, setEmbeddingModel] = useState('');
  const [baseUrl, setBaseUrl] = useState('');
  const [testResult, setTestResult] = useState(null);

  const canEdit =
    currentUser?.role === 'evaluador' || currentUser?.role === 'aprobador';

  const applyConfigToForm = useCallback((data) => {
    setConfigMeta(data);
    setVisionModel(cleanText(data?.vision_model));
    setReasoningModel(cleanText(data?.reasoning_model));
    setEmbeddingModel(cleanText(data?.embedding_model));
    setBaseUrl(cleanText(data?.base_url));
  }, []);

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await fetchOpenRouterSettings();
      applyConfigToForm(data);
    } catch (err) {
      setError(err?.message || 'No se pudo leer la configuración actual.');
    } finally {
      setLoading(false);
    }
  }, [applyConfigToForm]);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const handleTestConnection = async () => {
    setTesting(true);
    setTestResult(null);
    setError('');
    try {
      const payload = {
        reasoning_model: reasoningModel.trim() || undefined,
        base_url: baseUrl.trim() || undefined,
      };
      if (apiKeyInput.trim()) {
        payload.api_key = apiKeyInput.trim();
      }
      const res = await testOpenRouterConnection(payload);
      setTestResult(res);
      onToast?.(
        res.ok
          ? `Conexión OpenRouter OK (${res.latency_ms} ms)`
          : res.message || 'Fallo en la prueba de conexión OpenRouter.',
        res.ok ? 'success' : 'warn'
      );
    } catch (err) {
      setTestResult({
        ok: false,
        model: reasoningModel,
        latency_ms: 0,
        message: err?.message || 'No se pudo completar el test de conexión.',
      });
    } finally {
      setTesting(false);
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (!canEdit) return;
    setSaving(true);
    setError('');
    try {
      const payload = {
        vision_model: visionModel.trim(),
        reasoning_model: reasoningModel.trim(),
        embedding_model: embeddingModel.trim(),
        base_url: baseUrl.trim(),
      };
      if (apiKeyInput.trim()) {
        payload.api_key = apiKeyInput.trim();
      }
      const updated = await updateOpenRouterSettings(payload);
      applyConfigToForm(updated);
      setApiKeyInput('');
      onToast?.('Configuración de OpenRouter cifrada y aplicada en vivo.', 'success');
    } catch (err) {
      setError(err?.message || 'No se pudo guardar la configuración.');
    } finally {
      setSaving(false);
    }
  };

  const handleResetToEnv = async () => {
    if (!canEdit) return;
    setResetting(true);
    setError('');
    setTestResult(null);
    try {
      const updated = await updateOpenRouterSettings({ reset_to_env: true });
      applyConfigToForm(updated);
      setApiKeyInput('');
      onToast?.('Configuración restaurada a los valores por defecto de .env.', 'info');
    } catch (err) {
      setError(err?.message || 'No se pudo restaurar la configuración desde .env.');
    } finally {
      setResetting(false);
    }
  };

  const handleClearCustomKey = async () => {
    if (!canEdit) return;
    setSaving(true);
    setError('');
    try {
      const updated = await updateOpenRouterSettings({
        clear_custom_api_key: true,
        vision_model: visionModel.trim(),
        reasoning_model: reasoningModel.trim(),
        embedding_model: embeddingModel.trim(),
        base_url: baseUrl.trim(),
      });
      applyConfigToForm(updated);
      setApiKeyInput('');
      onToast?.('Clave personalizada eliminada; usando clave de .env si existe.', 'info');
    } catch (err) {
      setError(err?.message || 'No se pudo limpiar la API key personalizada.');
    } finally {
      setSaving(false);
    }
  };

  const sourceBadge =
    configMeta?.api_key_source === 'custom'
      ? {
          text: 'Personalizada · Cifrada AES-256-GCM',
          cls: 'bg-indigo-50 text-indigo-800 border-indigo-200 dark:bg-indigo-500/20 dark:text-indigo-200 dark:border-indigo-500/40',
        }
      : configMeta?.api_key_source === 'env'
      ? {
          text: 'Activa desde .env',
          cls: 'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-500/20 dark:text-emerald-200 dark:border-emerald-500/40',
        }
      : {
          text: 'Sin API Key (modo determinista local)',
          cls: 'bg-amber-50 text-amber-900 border-amber-200 dark:bg-amber-950/60 dark:text-amber-200 dark:border-amber-800',
        };

  const envDefaults = configMeta?.env_defaults || {};

  return (
    <div className="space-y-6">
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 dark:border-slate-800 pb-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-indigo-50 dark:bg-indigo-500/15 border border-indigo-200 dark:border-indigo-500/30 flex items-center justify-center text-indigo-600 dark:text-indigo-400 shrink-0">
              <Settings className="w-5 h-5" strokeWidth={1.75} />
            </div>
            <div>
              <h1 className="text-lg font-bold text-slate-900 dark:text-white">
                Configuración de OpenRouter y Modelos IA
              </h1>
              <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5">
                Por defecto utiliza las credenciales y modelos de <span className="font-mono">.env</span>. Si guardas una configuración aquí, tendrá prioridad y se almacenará cifrada con AES-256-GCM.
              </p>
            </div>
          </div>

          {configMeta && (
            <span
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border ${sourceBadge.cls}`}
            >
              <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
              {sourceBadge.text}
            </span>
          )}
        </div>

        {!canEdit && (
          <div className="flex items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 text-amber-900 dark:bg-amber-950/40 dark:border-amber-800 dark:text-amber-100 px-4 py-3 text-sm">
            <Lock className="w-4 h-4 shrink-0 text-amber-700 dark:text-amber-400" />
            <span>
              <strong>Modo consulta RBAC:</strong> tu perfil actual ({cleanText(currentUser?.role_label, currentUser?.role)}) puede visualizar los modelos activos, pero solo <strong>Evaluador</strong> o <strong>Comité de Adjudicación</strong> pueden modificar credenciales o probar la conexión.
            </span>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 text-rose-900 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-100 px-4 py-3 text-xs font-semibold"
          >
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <div className="space-y-4">
            <div className="h-12 rounded-lg bg-slate-100 dark:bg-slate-800 animate-pulse" />
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="h-12 rounded-lg bg-slate-100 dark:bg-slate-800 animate-pulse" />
              <div className="h-12 rounded-lg bg-slate-100 dark:bg-slate-800 animate-pulse" />
            </div>
          </div>
        ) : (
          <form onSubmit={handleSave} className="space-y-6" autoComplete="off">
            {/* API Key estrictamente oculta */}
            <div className="rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label
                  htmlFor="cfg-openrouter-key"
                  className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300"
                >
                  <KeyRound className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />
                  API Key de OpenRouter (siempre oculta)
                </label>

                {configMeta?.api_key_source === 'custom' && canEdit && (
                  <button
                    type="button"
                    disabled={saving}
                    onClick={handleClearCustomKey}
                    className="text-xs font-semibold text-rose-700 hover:underline dark:text-rose-300"
                  >
                    Quitar clave personalizada (usar .env)
                  </button>
                )}
              </div>

              <input
                id="cfg-openrouter-key"
                type="password"
                name="openrouter_secret_key"
                autoComplete="new-password"
                spellCheck={false}
                disabled={!canEdit}
                value={apiKeyInput}
                onChange={(e) => setApiKeyInput(e.target.value)}
                placeholder={
                  configMeta?.configured
                    ? `Clave configurada (${configMeta.api_key_masked}) — pega aquí para reemplazar`
                    : 'Pega aquí tu API key (sk-or-v1-...) — permanecerá oculta'
                }
                className="w-full h-10 rounded-lg bg-white dark:bg-slate-900 border border-slate-300 dark:border-slate-700 px-3.5 text-sm font-mono text-slate-900 dark:text-white placeholder:text-slate-400 disabled:opacity-60"
              />
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Por seguridad, el valor pegado se enmascara automáticamente y nunca se vuelve a mostrar ni se transmite en respuestas GET o bitácoras. Déjalo vacío para conservar la clave activa actual.
              </p>
            </div>

            {/* Modelos IA y Endpoint */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label
                  htmlFor="cfg-reasoning-model"
                  className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
                >
                  <Cpu className="w-3.5 h-3.5 text-slate-500" />
                  Modelo de Razonamiento y Tool Calling
                </label>
                <input
                  id="cfg-reasoning-model"
                  type="text"
                  disabled={!canEdit}
                  value={reasoningModel}
                  onChange={(e) => setReasoningModel(e.target.value)}
                  placeholder={envDefaults.reasoning_model || 'deepseek/deepseek-v4.1-flash'}
                  className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 text-sm font-mono text-slate-900 dark:text-white disabled:opacity-60"
                />
                <span className="block text-xs text-slate-500 dark:text-slate-400 mt-1">
                  Defecto .env: <span className="font-mono">{envDefaults.reasoning_model || '—'}</span>
                </span>
              </div>

              <div>
                <label
                  htmlFor="cfg-vision-model"
                  className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
                >
                  <Eye className="w-3.5 h-3.5 text-slate-500" />
                  Modelo Multimodal / Visión OCR
                </label>
                <input
                  id="cfg-vision-model"
                  type="text"
                  disabled={!canEdit}
                  value={visionModel}
                  onChange={(e) => setVisionModel(e.target.value)}
                  placeholder={envDefaults.vision_model || 'google/gemma-4-31b-it'}
                  className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 text-sm font-mono text-slate-900 dark:text-white disabled:opacity-60"
                />
                <span className="block text-xs text-slate-500 dark:text-slate-400 mt-1">
                  Defecto .env: <span className="font-mono">{envDefaults.vision_model || '—'}</span>
                </span>
              </div>

              <div>
                <label
                  htmlFor="cfg-embedding-model"
                  className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
                >
                  <Database className="w-3.5 h-3.5 text-slate-500" />
                  Modelo de Embeddings (RAG Documental)
                </label>
                <input
                  id="cfg-embedding-model"
                  type="text"
                  disabled={!canEdit}
                  value={embeddingModel}
                  onChange={(e) => setEmbeddingModel(e.target.value)}
                  placeholder={envDefaults.embedding_model || 'baai/bge-m3'}
                  className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 text-sm font-mono text-slate-900 dark:text-white disabled:opacity-60"
                />
                <span className="block text-xs text-slate-500 dark:text-slate-400 mt-1">
                  Defecto .env: <span className="font-mono">{envDefaults.embedding_model || '—'}</span>
                </span>
              </div>

              <div>
                <label
                  htmlFor="cfg-base-url"
                  className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
                >
                  <Globe className="w-3.5 h-3.5 text-slate-500" />
                  Endpoint API OpenRouter (HTTPS)
                </label>
                <input
                  id="cfg-base-url"
                  type="url"
                  disabled={!canEdit}
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                  placeholder={envDefaults.base_url || 'https://openrouter.ai/api/v1'}
                  className="w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 text-sm font-mono text-slate-900 dark:text-white disabled:opacity-60"
                />
                <span className="block text-xs text-slate-500 dark:text-slate-400 mt-1">
                  Defecto .env: <span className="font-mono">{envDefaults.base_url || '—'}</span>
                </span>
              </div>
            </div>

            {/* Resultado del test de conexión */}
            {testResult && (
              <div
                aria-live="polite"
                className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3 text-xs ${
                  testResult.ok
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-900 dark:bg-emerald-950/40 dark:border-emerald-800 dark:text-emerald-100'
                    : 'bg-rose-50 border-rose-200 text-rose-900 dark:bg-rose-950/50 dark:border-rose-800 dark:text-rose-100'
                }`}
              >
                <div className="flex items-center gap-2 font-semibold">
                  {testResult.ok ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
                  ) : (
                    <AlertCircle className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0" />
                  )}
                  <span>{testResult.message}</span>
                </div>
                <div className="flex items-center gap-3 font-mono text-xs opacity-90">
                  {testResult.model && <span>Modelo: {testResult.model}</span>}
                  {typeof testResult.latency_ms === 'number' && testResult.latency_ms > 0 && (
                    <span>Latencia: {testResult.latency_ms} ms</span>
                  )}
                </div>
              </div>
            )}

            {/* Barra de acciones */}
            <div className="pt-4 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={!canEdit || testing}
                  onClick={handleTestConnection}
                  className="inline-flex items-center gap-2 h-10 px-4 rounded-lg border border-indigo-200 dark:border-indigo-700 bg-indigo-50 hover:bg-indigo-100 text-indigo-800 dark:bg-indigo-500/20 dark:hover:bg-indigo-500/30 dark:text-indigo-200 text-sm font-semibold transition disabled:opacity-60"
                >
                  {testing ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <PlugZap className="w-4 h-4" />
                  )}
                  <span>{testing ? 'Probando conexión...' : 'Probar Conexión'}</span>
                </button>

                {configMeta?.has_custom_override && canEdit && (
                  <button
                    type="button"
                    disabled={resetting}
                    onClick={handleResetToEnv}
                    className="inline-flex items-center gap-2 h-10 px-4 rounded-lg border border-slate-300 dark:border-slate-700 bg-white hover:bg-slate-50 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-sm font-semibold transition disabled:opacity-60"
                  >
                    <RotateCcw className="w-4 h-4" />
                    <span>{resetting ? 'Restaurando...' : 'Restaurar .env'}</span>
                  </button>
                )}
              </div>

              <button
                type="submit"
                disabled={!canEdit || saving}
                className="inline-flex items-center gap-2 h-10 px-5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-semibold shadow-sm transition"
              >
                {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                <span>{saving ? 'Guardando...' : 'Guardar Configuración'}</span>
              </button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
}
