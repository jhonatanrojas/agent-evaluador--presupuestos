import React, { useEffect, useRef, useState } from 'react';
import {
  ShieldCheck,
  Lock,
  Cpu,
  RotateCcw,
  LogIn,
  LogOut,
  Sun,
  Moon,
  ChevronDown,
  FileSearch,
  FolderKanban,
  Building2,
  ShieldAlert,
  Brain,
} from 'lucide-react';
import { ROLE_META, cleanText } from '../utils/format';

const TABS = [
  { id: 'evaluate', label: 'Evaluación', icon: FileSearch },
  { id: 'projects', label: 'Proyectos', icon: FolderKanban },
  { id: 'providers', label: 'Proveedores', icon: Building2 },
  { id: 'audit', label: 'Auditoría', icon: ShieldAlert },
];

const SECURITY_BADGES = [
  {
    id: 'tls',
    label: '🔒 TLS 1.3',
    cls: 'bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-500/10 dark:text-sky-300 dark:border-sky-500/30',
    tip: 'Cifrado en tránsito TLS 1.3 mediante Caddy/HTTPS y conexiones API verificadas.',
  },
  {
    id: 'aes',
    label: '🛡️ AES-256-GCM',
    cls: 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:border-emerald-500/30',
    tip: 'Cifrado autenticado en reposo AES-256-GCM (IV 96-bit) para documentos, OCR, BD y reportes.',
  },
  {
    id: 'shield',
    label: '🧠 Anti-Injection',
    cls: 'bg-violet-50 text-violet-700 border-violet-200 dark:bg-violet-500/10 dark:text-violet-300 dark:border-violet-500/30',
    tip: 'Escudo dual determinista que detecta y neutraliza texto oculto e instrucciones manipuladoras antes del LLM.',
  },
];

export function HeaderBar({
  health,
  activeTab,
  setActiveTab,
  currentUser,
  onOpenLogin,
  onLogout,
  onReset,
  showReset,
  theme,
  onToggleTheme,
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef(null);

  useEffect(() => {
    const handleOutside = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  const roleInfo = currentUser ? ROLE_META[currentUser.role] || {
    badge: cleanText(currentUser.role, 'Usuario'),
    fullLabel: cleanText(currentUser.role_label, 'Usuario'),
    permissions: 'Sesión activa en plataforma.',
    cls: 'bg-slate-100 text-slate-700 border-slate-300 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700',
  } : null;

  const displayName = currentUser
    ? cleanText(currentUser.full_name) || cleanText(currentUser.username, 'Usuario')
    : '';

  const initials = displayName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join('') || 'US';

  return (
    <header className="border-b border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-slate-900/95 backdrop-blur-md sticky top-0 z-30 shadow-sm dark:shadow-none transition-colors">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-2.5 flex flex-wrap lg:flex-nowrap items-center justify-between gap-2.5">
        {/* Marca + Badges de Seguridad */}
        <div className="flex items-center gap-2.5 min-w-0 shrink">
          <div className="w-9 h-9 rounded-xl bg-blue-600/10 dark:bg-blue-600/20 border border-blue-200 dark:border-blue-500/40 flex items-center justify-center text-blue-600 dark:text-blue-400 shrink-0">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h1 className="text-sm font-bold text-slate-900 dark:text-white tracking-tight truncate">
                Agente Evaluador de Propuestas
              </h1>
              <span className="hidden 2xl:inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-blue-50 text-blue-700 border border-blue-200 dark:bg-blue-500/15 dark:text-blue-300 dark:border-blue-500/30 shrink-0">
                <Cpu className="w-3 h-3" />
                {health?.openrouter_configured ? 'OpenRouter Activo' : 'Determinista + BCV'}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-1 mt-0.5">
              {SECURITY_BADGES.map((b) => (
                <div key={b.id} className="relative group">
                  <span
                    tabIndex={0}
                    title={b.tip}
                    className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-semibold border cursor-help whitespace-nowrap ${b.cls}`}
                  >
                    {b.label}
                  </span>
                  <div className="pointer-events-none opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity absolute left-0 top-full mt-1.5 w-64 p-2.5 rounded-xl bg-slate-900 text-slate-100 dark:bg-slate-800 border border-slate-700 text-[11px] leading-relaxed shadow-xl z-40">
                    {b.tip}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Navegación principal */}
        <nav
          aria-label="Secciones principales"
          className="flex items-center gap-1 bg-slate-100 dark:bg-slate-950 p-1 rounded-xl border border-slate-200 dark:border-slate-800 shrink-0 order-3 lg:order-2 w-full lg:w-auto justify-center"
        >
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = activeTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveTab(t.id)}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition whitespace-nowrap ${
                  active
                    ? 'bg-blue-600 text-white shadow-sm'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/70 dark:text-slate-400 dark:hover:text-white dark:hover:bg-slate-800/60'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{t.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Controles: Tema, Nueva, Sesión RBAC */}
        <div className="flex items-center gap-1.5 text-xs ml-auto lg:ml-0 shrink-0 order-2 lg:order-3">
          <button
            type="button"
            onClick={onToggleTheme}
            title={
              theme === 'dark'
                ? 'Cambiar a Modo Claro Institucional (ideal para proyector)'
                : 'Cambiar a Modo Oscuro Cyber'
            }
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border border-slate-200 bg-slate-100 hover:bg-slate-200/80 text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 font-medium transition whitespace-nowrap"
          >
            {theme === 'dark' ? (
              <>
                <Sun className="w-3.5 h-3.5 text-amber-400" />
                <span className="hidden sm:inline">Claro</span>
              </>
            ) : (
              <>
                <Moon className="w-3.5 h-3.5 text-blue-600" />
                <span className="hidden sm:inline">Oscuro</span>
              </>
            )}
          </button>

          {showReset && activeTab === 'evaluate' && (
            <button
              type="button"
              onClick={onReset}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-white hover:bg-slate-100 text-slate-700 border border-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 dark:border-slate-700 font-medium transition whitespace-nowrap"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Nueva</span>
            </button>
          )}

          {currentUser ? (
            <div className="relative" ref={menuRef}>
              <button
                type="button"
                onClick={() => setMenuOpen((v) => !v)}
                className="inline-flex items-center gap-1.5 pl-1.5 pr-2 py-1 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-800 dark:bg-slate-800 dark:hover:bg-slate-700/80 dark:border-slate-700 dark:text-slate-100 transition shadow-sm dark:shadow-none whitespace-nowrap"
              >
                <span className="w-6 h-6 rounded-lg bg-blue-600 text-white text-[11px] font-bold flex items-center justify-center shrink-0">
                  {initials}
                </span>
                <span className="hidden xl:inline font-semibold max-w-[110px] truncate">
                  {displayName}
                </span>
                <span
                  className={`px-2 py-0.5 rounded-md text-[10px] font-bold border ${roleInfo.cls}`}
                >
                  {roleInfo.badge}
                </span>
                <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0" />
              </button>

              {menuOpen && (
                <div className="absolute right-0 mt-2 w-64 rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-xl p-3 space-y-2.5 z-50">
                  <div className="pb-2 border-b border-slate-100 dark:border-slate-800">
                    <div className="text-xs font-bold text-slate-900 dark:text-white">
                      {displayName}
                    </div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400 font-mono">
                      @{cleanText(currentUser.username)} · {roleInfo.fullLabel}
                    </div>
                    <p className="text-[11px] text-slate-600 dark:text-slate-300 mt-1.5 leading-snug">
                      {roleInfo.permissions}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setMenuOpen(false);
                      onOpenLogin();
                    }}
                    className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800 transition"
                  >
                    <Lock className="w-3.5 h-3.5 text-blue-600 dark:text-blue-400" />
                    Cambiar Perfil RBAC
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setMenuOpen(false);
                      onLogout();
                    }}
                    className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-xs font-semibold text-rose-600 hover:bg-rose-50 dark:text-rose-300 dark:hover:bg-rose-500/15 transition"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    Cerrar Sesión
                  </button>
                </div>
              )}
            </div>
          ) : (
            <button
              type="button"
              onClick={onOpenLogin}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 dark:hover:bg-blue-500 text-white font-semibold shadow-sm transition"
            >
              <LogIn className="w-3.5 h-3.5" />
              <span>Iniciar Sesión</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
