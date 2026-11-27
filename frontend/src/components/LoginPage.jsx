import React, { useState } from 'react';
import {
  Lock,
  ShieldCheck,
  Eye,
  EyeOff,
  AlertCircle,
  Zap,
  Shield,
  ArrowRight,
  Sun,
  Moon,
  FileCheck2,
  UserCheck,
  Gavel,
  SearchCheck,
} from 'lucide-react';
import { loginUser } from '../api';
import { DEMO_ROLES } from '../utils/format';
import { BrandLogo } from './BrandLogo';

const ROLE_ICONS = {
  cargador: FileCheck2,
  evaluador: SearchCheck,
  aprobador: Gavel,
  auditor: UserCheck,
};

export function LoginPage({ onSuccess, theme, onToggleTheme }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({ username: '', password: '' });
  const [formError, setFormError] = useState('');
  const [loadingRole, setLoadingRole] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormError('');
    const nextErr = { username: '', password: '' };
    if (!username.trim()) nextErr.username = 'Ingresa tu usuario o correo institucional.';
    if (!password) nextErr.password = 'Ingresa tu contraseña.';
    setFieldErrors(nextErr);
    if (nextErr.username || nextErr.password) return;

    setSubmitting(true);
    try {
      const data = await loginUser(username.trim(), password);
      onSuccess(data.user);
    } catch (err) {
      setFormError(err.message || 'Credenciales inválidas.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemoLogin = async (roleItem) => {
    setFormError('');
    setFieldErrors({ username: '', password: '' });
    setLoadingRole(roleItem.user);
    try {
      const data = await loginUser(roleItem.user, roleItem.pass);
      onSuccess(data.user);
    } catch (err) {
      setFormError(err.message || 'No se pudo autenticar el perfil demo.');
    } finally {
      setLoadingRole('');
    }
  };

  const busy = submitting || Boolean(loadingRole);

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 grid grid-cols-1 lg:grid-cols-12">
      {/* Columna Izquierda: Identidad Institucional */}
      <aside className="lg:col-span-5 bg-slate-900 dark:bg-slate-900 text-white p-8 sm:p-12 flex flex-col justify-between border-b lg:border-b-0 lg:border-r border-slate-800 relative overflow-hidden">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 -right-24 w-72 h-72 rounded-full bg-indigo-600/20 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 -left-24 w-72 h-72 rounded-full bg-emerald-500/10 blur-3xl"
        />

        <div className="relative space-y-8">
          <BrandLogo size="lg" />

          <div className="space-y-4">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-indigo-300 bg-indigo-500/15 border border-indigo-400/30 px-3 py-1 rounded-full">
              Plataforma Enterprise · RBAC
            </span>
            <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight leading-tight text-white">
              SIAE · Sistema Inteligente de Auditoría y Evaluación de Propuestas
            </h1>
            <p className="text-sm sm:text-base font-medium text-indigo-200">
              Contrataciones y Evaluación Técnica Auditada
            </p>
            <p className="text-sm text-slate-300 leading-relaxed max-w-md">
              Ingesta multimodal, validación aritmética exacta en Python, contraste de mercado y dictamen financiero BCV en USD y Bolívares con trazabilidad inmutable.
            </p>
          </div>
        </div>

        <div className="relative space-y-3 mt-10 pt-8 border-t border-slate-800">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Controles Criptográficos Verificados
          </div>
          <ul className="space-y-2.5 text-sm">
            <li className="flex items-center gap-3 text-slate-200">
              <span className="w-8 h-8 rounded-lg bg-slate-800 border border-slate-700 flex items-center justify-center text-sky-400 shrink-0">
                <Lock className="w-4 h-4" strokeWidth={1.75} />
              </span>
              <span>Cifrado en Tránsito TLS 1.3</span>
            </li>
            <li className="flex items-center gap-3 text-slate-200">
              <span className="w-8 h-8 rounded-lg bg-slate-800 border border-slate-700 flex items-center justify-center text-emerald-400 shrink-0">
                <ShieldCheck className="w-4 h-4" strokeWidth={1.75} />
              </span>
              <span>Bóveda en Reposo AES-256-GCM</span>
            </li>
            <li className="flex items-center gap-3 text-slate-200">
              <span className="w-8 h-8 rounded-lg bg-slate-800 border border-slate-700 flex items-center justify-center text-indigo-400 shrink-0">
                <Shield className="w-4 h-4" strokeWidth={1.75} />
              </span>
              <span>Auditoría Determinista + Escudo Anti-Injection</span>
            </li>
          </ul>
        </div>
      </aside>

      {/* Columna Derecha: Autenticación Real + Demo 1-Clic */}
      <main className="lg:col-span-7 flex flex-col justify-center p-6 sm:p-10 lg:p-14 relative">
        <div className="absolute top-5 right-5 sm:top-7 sm:right-8">
          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={theme === 'dark' ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro'}
            className="inline-flex items-center gap-2 h-9 px-3 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:hover:bg-slate-800 dark:text-slate-200 text-xs font-semibold shadow-sm transition"
          >
            {theme === 'dark' ? (
              <>
                <Sun className="w-4 h-4 text-amber-400" strokeWidth={1.75} />
                <span>Claro</span>
              </>
            ) : (
              <>
                <Moon className="w-4 h-4 text-indigo-600" strokeWidth={1.75} />
                <span>Oscuro</span>
              </>
            )}
          </button>
        </div>

        <div className="w-full max-w-xl mx-auto space-y-8 mt-8 lg:mt-0">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 sm:p-8 shadow-sm space-y-6">
            <div>
              <h2 className="text-xl font-bold text-slate-900 dark:text-white">
                Iniciar Sesión Institucional
              </h2>
              <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
                Ingresa con tus credenciales asignadas o selecciona un perfil RBAC de demostración.
              </p>
            </div>

            <form onSubmit={handleSubmit} noValidate className="space-y-4">
              <div>
                <label
                  htmlFor="login-username"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
                >
                  Usuario / Correo
                </label>
                <input
                  id="login-username"
                  type="text"
                  autoComplete="username"
                  value={username}
                  onChange={(e) => {
                    setUsername(e.target.value);
                    if (fieldErrors.username) {
                      setFieldErrors((prev) => ({ ...prev, username: '' }));
                    }
                  }}
                  placeholder="ej. evaluador@institucion.gob.ve"
                  aria-invalid={Boolean(fieldErrors.username)}
                  aria-describedby={fieldErrors.username ? 'login-username-error' : undefined}
                  className={`w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border px-3.5 text-sm text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 transition ${
                    fieldErrors.username
                      ? 'border-rose-400 focus:ring-rose-500'
                      : 'border-slate-300 dark:border-slate-700'
                  }`}
                />
                {fieldErrors.username && (
                  <p id="login-username-error" className="text-xs font-medium text-rose-700 dark:text-rose-300 mt-1">
                    {fieldErrors.username}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="login-password"
                  className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5"
                >
                  Contraseña
                </label>
                <div className="relative">
                  <input
                    id="login-password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => {
                      setPassword(e.target.value);
                      if (fieldErrors.password) {
                        setFieldErrors((prev) => ({ ...prev, password: '' }));
                      }
                    }}
                    placeholder="••••••••••••"
                    aria-invalid={Boolean(fieldErrors.password)}
                    aria-describedby={fieldErrors.password ? 'login-password-error' : undefined}
                    className={`w-full h-10 rounded-lg bg-slate-50 dark:bg-slate-950 border pl-3.5 pr-10 text-sm text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 transition ${
                      fieldErrors.password
                        ? 'border-rose-400 focus:ring-rose-500'
                        : 'border-slate-300 dark:border-slate-700'
                    }`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                    className="absolute right-2 top-1/2 -translate-y-1/2 p-1.5 rounded-lg text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-white transition"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
                {fieldErrors.password && (
                  <p id="login-password-error" className="text-xs font-medium text-rose-700 dark:text-rose-300 mt-1">
                    {fieldErrors.password}
                  </p>
                )}
              </div>

              {formError && (
                <div
                  role="alert"
                  className="flex items-center gap-2 text-xs font-semibold text-rose-900 dark:text-rose-100 bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 rounded-lg px-3.5 py-2.5"
                >
                  <AlertCircle className="w-4 h-4 shrink-0 text-rose-600 dark:text-rose-400" />
                  <span>{formError}</span>
                </div>
              )}

              <button
                type="submit"
                disabled={busy}
                className="w-full h-10 inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-semibold shadow-sm transition"
              >
                <span>{submitting ? 'Validando sesión JWT...' : 'Ingresar a la Plataforma'}</span>
                <ArrowRight className="w-4 h-4" strokeWidth={1.75} />
              </button>
            </form>

            {/* Separador limpio */}
            <div className="relative py-1">
              <div className="absolute inset-0 flex items-center" aria-hidden="true">
                <div className="w-full border-t border-slate-200 dark:border-slate-800" />
              </div>
              <div className="relative flex justify-center">
                <span className="bg-white dark:bg-slate-900 px-3 text-xs font-semibold text-slate-600 dark:text-slate-400 inline-flex items-center gap-1.5">
                  <Zap className="w-3.5 h-3.5 text-amber-500" strokeWidth={1.75} />
                  Acceso Rápido para Evaluación del Jurado (1 Clic por Rol RBAC)
                </span>
              </div>
            </div>

            {/* 4 Tarjetas Interactivas 1-Clic */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {DEMO_ROLES.map((r) => {
                const Icon = ROLE_ICONS[r.user] || UserCheck;
                const isLoadingThis = loadingRole === r.user;
                return (
                  <button
                    key={r.user}
                    type="button"
                    disabled={busy}
                    onClick={() => handleDemoLogin(r)}
                    className="group flex items-start gap-3 p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 hover:bg-indigo-50/70 hover:border-indigo-300 dark:bg-slate-950 dark:hover:bg-indigo-950/40 dark:hover:border-indigo-500/50 text-left transition disabled:opacity-60"
                  >
                    <div className="w-9 h-9 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 group-hover:border-indigo-300 dark:group-hover:border-indigo-500/50 flex items-center justify-center text-indigo-600 dark:text-indigo-400 shrink-0">
                      <Icon className="w-4 h-4" strokeWidth={1.75} />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-bold text-slate-900 dark:text-white leading-snug">
                        {isLoadingThis ? 'Ingresando...' : r.label}
                      </div>
                      <div className="text-xs text-slate-600 dark:text-slate-400 mt-0.5 leading-snug">
                        {r.desc}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
