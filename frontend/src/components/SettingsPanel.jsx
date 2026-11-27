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

  // Fuentes de Referencia de Mercado (Búsqueda Web)
  const [marketRegionMode, setMarketRegionMode] = useState('global_default');
  const [includeVePortals, setIncludeVePortals] = useState(false);
  const [selectedVePortals, setSelectedVePortals] = useState([]);
  const [customMarketDomains, setCustomMarketDomains] = useState([]);
  const [newDomainInput, setNewDomainInput] = useState('');
  const [domainError, setDomainError] = useState('');
  const [importMarkupPct, setImportMarkupPct] = useState('0');
  const [savingMarket, setSavingMarket] = useState(false);
  const [resettingMarket, setResettingMarket] = useState(false);

  const canEdit =
    currentUser?.role === 'evaluador' || currentUser?.role === 'aprobador';

  const applyConfigToForm = useCallback((data) => {
    setConfigMeta(data);
    setVisionModel(cleanText(data?.vision_model));
    setReasoningModel(cleanText(data?.reasoning_model));
    setEmbeddingModel(cleanText(data?.embedding_model));
    setBaseUrl(cleanText(data?.base_url));
    setMarketRegionMode(data?.market_region_mode || 'global_default');
    setIncludeVePortals(Boolean(data?.include_ve_portals));
    setSelectedVePortals(Array.isArray(data?.selected_ve_portals) ? data.selected_ve_portals : []);
    setCustomMarketDomains(Array.isArray(data?.custom_market_domains) ? data.custom_market_domains : []);
    setImportMarkupPct(String(data?.import_markup_pct ?? 0));
    setDomainError('');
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

  const _normalizePortalDomain = (raw) => {
    let token = String(raw || '').trim().toLowerCase();
    if (!token) return '';
    if (token.startsWith('https://')) token = token.slice(8);
    else if (token.startsWith('http://')) token = token.slice(7);
    if (token.endsWith('/')) token = token.slice(0, -1);
    if (token.startsWith('www.')) token = token.slice(4);
    return token;
  };

  const handleSelectMarketMode = (mode) => {
    setMarketRegionMode(mode);
    if (mode === 'global_default') {
      setIncludeVePortals(false);
    } else if (mode === 'venezuela_mix') {
      setIncludeVePortals(true);
      if (selectedVePortals.length === 0) {
        setSelectedVePortals(configMeta?.ve_portal_presets || [
          'mercadolibre.com.ve',
          'soytechno.com',
          'ivoo.com',
          'daka.com.ve',
        ]);
      }
    }
  };

  const handleToggleVePortal = (portal) => {
    if (!canEdit) return;
    setSelectedVePortals((prev) => {
      const exists = prev.includes(portal);
      const next = exists ? prev.filter((p) => p !== portal) : [...prev, portal];
      setIncludeVePortals(next.length > 0);
      if (next.length > 0) setMarketRegionMode('venezuela_mix');
      return next;
    });
  };

  const handleAddCustomDomain = () => {
    if (!canEdit) return;
    setDomainError('');
    const domain = _normalizePortalDomain(newDomainInput);
    const hostnameRe = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$/;
    const ipv4Re = /^\d{1,3}(?:\.\d{1,3}){3}$/;
    if (
      !domain ||
      domain.includes('/') ||
      domain.includes('?') ||
      domain.includes(':') ||
      ipv4Re.test(domain) ||
      domain === 'localhost' ||
      domain.endsWith('.local') ||
      !hostnameRe.test(domain)
    ) {
      setDomainError('Ingresa un hostname válido sin ruta ni protocolo (ej. mayorista.com.ve).');
      return;
    }
    if (customMarketDomains.includes(domain)) {
      setDomainError('Ese portal ya está en la lista.');
      return;
    }
    if (customMarketDomains.length >= 10) {
      setDomainError('Máximo 10 portales personalizados permitidos.');
      return;
    }
    setCustomMarketDomains((prev) => [...prev, domain]);
    setNewDomainInput('');
  };

  const handleRemoveCustomDomain = (domain) => {
    if (!canEdit) return;
    setCustomMarketDomains((prev) => prev.filter((d) => d !== domain));
  };

  const handleSaveMarketSources = async (e) => {
    e.preventDefault();
    if (!canEdit) return;
    setSavingMarket(true);
    setError('');
    setDomainError('');
    try {
      const parsedMarkup = Math.min(100, Math.max(0, Number(importMarkupPct || 0)));
      const updated = await updateOpenRouterSettings({
        market_region_mode: marketRegionMode,
        include_ve_portals: includeVePortals,
        selected_ve_portals: selectedVePortals,
        custom_market_domains: customMarketDomains,
        import_markup_pct: Number.isFinite(parsedMarkup) ? parsedMarkup : 0,
      });
      applyConfigToForm(updated);
      onToast?.('Fuentes de mercado guardadas y cifradas con AES-256-GCM.', 'success');
    } catch (err) {
      setError(err?.message || 'No se pudieron guardar las fuentes de mercado.');
    } finally {
      setSavingMarket(false);
    }
  };

  const handleResetMarketDefaults = async () => {
    if (!canEdit) return;
    setResettingMarket(true);
    setError('');
    setDomainError('');
    try {
      const updated = await updateOpenRouterSettings({ reset_market_defaults: true });
      applyConfigToForm(updated);
      onToast?.('Fuentes de mercado restauradas al estándar internacional USD.', 'info');
    } catch (err) {
      setError(err?.message || 'No se pudieron restaurar las fuentes por defecto.');
    } finally {
      setResettingMarket(false);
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
                    ? `Clave configurada (${cleanText(configMeta.api_key_masked, '••••')}) — pega aquí para reemplazar`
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
                  Defecto .env: <span className="font-mono">{cleanText(envDefaults.reasoning_model, '—')}</span>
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
                  Defecto .env: <span className="font-mono">{cleanText(envDefaults.vision_model, '—')}</span>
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
                  Defecto .env: <span className="font-mono">{cleanText(envDefaults.embedding_model, '—')}</span>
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
                  Defecto .env: <span className="font-mono">{cleanText(envDefaults.base_url, '—')}</span>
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
                  <span>{cleanText(testResult.message, 'Prueba completada')}</span>
                </div>
                <div className="flex items-center gap-3 font-mono tabular-nums text-xs opacity-90">
                  {cleanText(testResult.model) && <span>Modelo: {cleanText(testResult.model)}</span>}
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

      {/* Fuentes de Referencia de Mercado (Búsqueda Web) */}
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 dark:border-slate-800 pb-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-sky-50 dark:bg-sky-500/15 border border-sky-200 dark:border-sky-500/30 flex items-center justify-center text-sky-600 dark:text-sky-400 shrink-0">
              <Globe className="w-5 h-5" strokeWidth={1.75} />
            </div>
            <div>
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                🌐 Fuentes de Referencia de Mercado (Búsqueda Web)
              </h2>
              <p className="text-sm text-slate-600 dark:text-slate-400 mt-0.5">
                Por defecto utiliza referencias internacionales estables en USD (anti-ruido). Opcionalmente el comité puede complementar con portales de Venezuela y margen referencial de nacionalización, almacenado cifrado con AES-256-GCM.
              </p>
            </div>
          </div>

          {configMeta && (
            <span
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border ${
                configMeta.has_custom_market_override
                  ? 'bg-sky-50 text-sky-800 border-sky-200 dark:bg-sky-500/20 dark:text-sky-200 dark:border-sky-500/40'
                  : 'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-500/20 dark:text-emerald-200 dark:border-emerald-500/40'
              }`}
            >
              <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
              {configMeta.has_custom_market_override
                ? 'Perfil Híbrido / Personalizado'
                : 'Estándar Internacional USD (Por defecto)'}
            </span>
          )}
        </div>

        {!loading && (
          <form onSubmit={handleSaveMarketSources} className="space-y-5">
            {/* Selector de Perfil */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <button
                type="button"
                disabled={!canEdit}
                onClick={() => handleSelectMarketMode('global_default')}
                className={`text-left rounded-xl border p-4 transition disabled:opacity-70 ${
                  marketRegionMode === 'global_default'
                    ? 'border-indigo-500 bg-indigo-50/70 dark:border-indigo-400 dark:bg-indigo-500/15'
                    : 'border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 hover:border-slate-300'
                }`}
              >
                <div className="text-sm font-bold text-slate-900 dark:text-white">
                  🌎 Estándar Internacional USD (Por defecto · Anti-ruido)
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">
                  Referencias globales estables (Amazon/eBay/Retail USD) sin alteración del lote oficial.
                </p>
              </button>

              <button
                type="button"
                disabled={!canEdit}
                onClick={() => handleSelectMarketMode('venezuela_mix')}
                className={`text-left rounded-xl border p-4 transition disabled:opacity-70 ${
                  marketRegionMode === 'venezuela_mix'
                    ? 'border-sky-500 bg-sky-50/70 dark:border-sky-400 dark:bg-sky-500/15'
                    : 'border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950 hover:border-slate-300'
                }`}
              >
                <div className="text-sm font-bold text-slate-900 dark:text-white">
                  🇻🇪 Híbrido Internacional + Portales Venezuela
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">
                  Suma consultas acotadas en portales VE seleccionables filtrando anuncios gancho extremos (&lt;$25).
                </p>
              </button>
            </div>

            {/* Chips seleccionables de portales VE */}
            <div className="space-y-2">
              <div className="text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
                Portales Referenciales de Venezuela (opcional)
              </div>
              <div className="flex flex-wrap gap-2">
                {(
                  configMeta?.ve_portal_presets || [
                    'mercadolibre.com.ve',
                    'soytechno.com',
                    'ivoo.com',
                    'daka.com.ve',
                  ]
                ).map((portal) => {
                  const active = selectedVePortals.includes(portal);
                  return (
                    <button
                      key={portal}
                      type="button"
                      disabled={!canEdit}
                      onClick={() => handleToggleVePortal(portal)}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border transition disabled:opacity-60 ${
                        active
                          ? 'bg-sky-600 text-white border-sky-600 shadow-sm'
                          : 'bg-slate-50 dark:bg-slate-950 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700 hover:border-sky-400'
                      }`}
                    >
                      <span>{active ? '✓' : '+'}</span>
                      <span className="font-mono">{portal}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Dominios personalizados */}
            <div className="space-y-2.5">
              <label
                htmlFor="cfg-custom-market-domain"
                className="block text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300"
              >
                Dominios Personalizados de Referencia (máx. 10)
              </label>
              <div className="flex flex-wrap gap-2">
                <input
                  id="cfg-custom-market-domain"
                  type="text"
                  disabled={!canEdit}
                  value={newDomainInput}
                  onChange={(e) => setNewDomainInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      handleAddCustomDomain();
                    }
                  }}
                  placeholder="Ej. mayorista.com.ve"
                  className="flex-1 min-w-[220px] h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 text-sm font-mono text-slate-900 dark:text-white disabled:opacity-60"
                />
                <button
                  type="button"
                  disabled={!canEdit || customMarketDomains.length >= 10}
                  onClick={handleAddCustomDomain}
                  className="inline-flex items-center gap-1.5 h-10 px-4 rounded-lg border border-sky-300 dark:border-sky-700 bg-sky-50 hover:bg-sky-100 text-sky-800 dark:bg-sky-500/20 dark:hover:bg-sky-500/30 dark:text-sky-200 text-xs font-semibold transition disabled:opacity-60"
                >
                  + Agregar portal de referencia
                </button>
              </div>
              {domainError && (
                <p className="text-xs font-semibold text-rose-700 dark:text-rose-300 flex items-center gap-1.5">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                  <span>{domainError}</span>
                </p>
              )}
              {customMarketDomains.length > 0 && (
                <div className="flex flex-wrap gap-2 pt-1">
                  {customMarketDomains.map((dom) => (
                    <span
                      key={dom}
                      className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-slate-100 dark:bg-slate-800 border border-slate-300 dark:border-slate-700 text-xs font-mono text-slate-800 dark:text-slate-200"
                    >
                      <span>{dom}</span>
                      {canEdit && (
                        <button
                          type="button"
                          onClick={() => handleRemoveCustomDomain(dom)}
                          aria-label={`Quitar ${dom}`}
                          className="text-rose-600 hover:text-rose-800 dark:text-rose-400 font-bold"
                        >
                          ×
                        </button>
                      )}
                    </span>
                  ))}
                </div>
              )}
            </div>

            {/* Margen de nacionalización */}
            <div className="max-w-sm space-y-1.5">
              <label
                htmlFor="cfg-import-markup"
                className="block text-xs font-semibold text-slate-700 dark:text-slate-300"
              >
                % Margen de Nacionalización Referencial (0% por defecto)
              </label>
              <input
                id="cfg-import-markup"
                type="number"
                min="0"
                max="100"
                step="0.5"
                disabled={!canEdit}
                value={importMarkupPct}
                onChange={(e) => setImportMarkupPct(e.target.value)}
                className="w-40 h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 px-3.5 text-sm font-mono tabular-nums text-slate-900 dark:text-white disabled:opacity-60"
              />
              <span className="block text-xs text-slate-500 dark:text-slate-400">
                Ajuste porcentual opcional aplicado sobre la referencia web en evaluaciones de consola web.
              </span>
            </div>

            {/* Acciones Fuentes de Mercado */}
            <div className="pt-4 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
              <button
                type="button"
                disabled={!canEdit || resettingMarket}
                onClick={handleResetMarketDefaults}
                className="inline-flex items-center gap-2 h-10 px-4 rounded-lg border border-slate-300 dark:border-slate-700 bg-white hover:bg-slate-50 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200 text-sm font-semibold transition disabled:opacity-60"
              >
                <RotateCcw className="w-4 h-4" />
                <span>{resettingMarket ? 'Restaurando...' : 'Restaurar valores por defecto'}</span>
              </button>

              <button
                type="submit"
                disabled={!canEdit || savingMarket}
                className="inline-flex items-center gap-2 h-10 px-5 rounded-lg bg-sky-600 hover:bg-sky-700 disabled:opacity-60 text-white text-sm font-semibold shadow-sm transition"
              >
                {savingMarket ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                <span>{savingMarket ? 'Guardando...' : 'Guardar Fuentes de Mercado'}</span>
              </button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
}
