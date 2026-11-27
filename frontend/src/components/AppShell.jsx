import React, { useEffect, useRef, useState } from 'react';
import {
  PlusCircle,
  FolderKanban,
  Building2,
  ShieldCheck,
  FileCheck2,
  Lock,
  Sun,
  Moon,
  LogOut,
  ChevronUp,
  ChevronRight,
  Menu,
  X,
  Presentation,
  Check,
  AlertTriangle,
  Settings,
  Layers,
  LayoutDashboard,
} from 'lucide-react';
import { DEMO_ROLES, ROLE_META, cleanText } from '../utils/format';
import { BrandLogo } from './BrandLogo';

export function AppShell({
  activeSection,
  onNavigate,
  breadcrumbs = [],
  currentUser,
  onQuickSwitchRole,
  onLogout,
  theme,
  onToggleTheme,
  currencyMode,
  onChangeCurrencyMode,
  showCurrencySelector = false,
  activeProjectsCount = 0,
  alertProvidersCount = 0,
  presentationMode = false,
  onTogglePresentation,
  children,
}) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [roleSwitcherOpen, setRoleSwitcherOpen] = useState(false);
  const [switchingUser, setSwitchingUser] = useState('');
  const switcherRef = useRef(null);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') {
        setMobileNavOpen(false);
        setRoleSwitcherOpen(false);
      }
    };
    const onClickOutside = (e) => {
      if (switcherRef.current && !switcherRef.current.contains(e.target)) {
        setRoleSwitcherOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onClickOutside);
    return () => {
      window.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onClickOutside);
    };
  }, []);

  const roleInfo = ROLE_META[currentUser?.role] || {
    badge: cleanText(currentUser?.role, 'Usuario'),
    fullLabel: cleanText(currentUser?.role_label, 'Sesión activa'),
    permissions: 'Acceso autenticado JWT.',
    cls: 'bg-slate-100 text-slate-800 border-slate-300 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700',
  };

  const displayName =
    cleanText(currentUser?.full_name) || cleanText(currentUser?.username, 'Usuario');

  const initials =
    displayName
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase())
      .join('') || 'US';

  const navItems = [
    {
      id: 'dashboard',
      label: 'Dashboard Ejecutivo',
      icon: LayoutDashboard,
    },
    {
      id: 'evaluate',
      label: 'Nueva Evaluación',
      icon: PlusCircle,
    },
    {
      id: 'projects',
      label: 'Procesos y Expedientes',
      icon: FolderKanban,
      badge: activeProjectsCount > 0 ? String(activeProjectsCount) : null,
      badgeCls:
        'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
    },
    {
      id: 'providers',
      label: 'Directorio de Proveedores',
      icon: Building2,
      badge: alertProvidersCount > 0 ? `${alertProvidersCount}` : null,
      badgeCls:
        'bg-amber-50 text-amber-900 border-amber-200 dark:bg-amber-500/20 dark:text-amber-200 dark:border-amber-500/30',
      badgeIcon: alertProvidersCount > 0 ? AlertTriangle : null,
    },
    {
      id: 'audit',
      label: 'Bitácora y Seguridad',
      icon: ShieldCheck,
    },
    {
      id: 'verify',
      label: 'Verificar Acta QR',
      icon: FileCheck2,
    },
    {
      id: 'architecture',
      label: 'Arquitectura 2.5D',
      icon: Layers,
      badge: 'LIVE',
      badgeCls:
        'bg-indigo-50 text-indigo-800 border-indigo-200 dark:bg-indigo-500/20 dark:text-indigo-200 dark:border-indigo-500/30',
    },
    {
      id: 'settings',
      label: 'Configuración',
      icon: Settings,
    },
  ];

  const handleRoleSwitch = async (roleItem) => {
    setSwitchingUser(roleItem.user);
    try {
      await onQuickSwitchRole(roleItem);
      setRoleSwitcherOpen(false);
      setMobileNavOpen(false);
    } finally {
      setSwitchingUser('');
    }
  };

  const sidebarContent = (
    <div className="flex flex-col h-full bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800">
      {/* Cabecera Sidebar */}
      <div className="h-16 px-5 flex items-center justify-between border-b border-slate-200 dark:border-slate-800 shrink-0">
        <BrandLogo size="sm" showSubtitle onLightBg />
        <button
          type="button"
          onClick={() => setMobileNavOpen(false)}
          aria-label="Cerrar menú lateral"
          className="lg:hidden p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Navegación principal */}
      <nav aria-label="Navegación principal" className="flex-1 p-4 space-y-1.5 overflow-y-auto">
        <div className="px-2 pb-1 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
          Espacio de Trabajo
        </div>
        {navItems.map((item) => {
          const Icon = item.icon;
          const BadgeIcon = item.badgeIcon;
          const active = activeSection === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onNavigate(item.id);
                setMobileNavOpen(false);
              }}
              aria-current={active ? 'page' : undefined}
              className={`w-full h-10 px-3 rounded-lg flex items-center justify-between gap-2 text-sm font-semibold transition ${
                active
                  ? 'bg-indigo-50 text-indigo-800 border border-indigo-200 dark:bg-indigo-500/15 dark:text-indigo-200 dark:border-indigo-500/30'
                  : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900 border border-transparent dark:text-slate-300 dark:hover:bg-slate-800/70 dark:hover:text-white'
              }`}
            >
              <span className="flex items-center gap-2.5 min-w-0">
                <Icon
                  className={`w-4 h-4 shrink-0 ${
                    active ? 'text-indigo-600 dark:text-indigo-400' : 'text-slate-500 dark:text-slate-400'
                  }`}
                  strokeWidth={1.75}
                />
                <span className="truncate">{item.label}</span>
              </span>
              {item.badge && (
                <span
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-bold border shrink-0 tabular-nums ${item.badgeCls}`}
                >
                  {BadgeIcon && <BadgeIcon className="w-3 h-3" strokeWidth={2} />}
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* Tarjeta de Usuario + Conmutador Rápido de Rol */}
      <div className="p-4 border-t border-slate-200 dark:border-slate-800 space-y-2.5 relative" ref={switcherRef}>
        {roleSwitcherOpen && (
          <div
            role="menu"
            aria-label="Cambiar perfil demo RBAC"
            className="absolute bottom-full left-4 right-4 mb-2 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 shadow-xl p-2 space-y-1 z-50"
          >
            <div className="px-2 py-1 text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              Cambio rápido RBAC (1 clic)
            </div>
            {DEMO_ROLES.map((r) => {
              const isCurrent = currentUser?.username === r.user || currentUser?.role === r.user;
              const isBusy = switchingUser === r.user;
              return (
                <button
                  key={r.user}
                  type="button"
                  role="menuitem"
                  disabled={Boolean(switchingUser)}
                  onClick={() => handleRoleSwitch(r)}
                  className={`w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg text-left text-xs transition ${
                    isCurrent
                      ? 'bg-indigo-50 text-indigo-900 font-bold dark:bg-indigo-500/20 dark:text-indigo-100'
                      : 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="truncate font-semibold">
                      {isBusy ? 'Cambiando...' : r.label}
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400 truncate">
                      {r.desc}
                    </div>
                  </div>
                  {isCurrent && <Check className="w-4 h-4 text-indigo-600 dark:text-indigo-400 shrink-0" />}
                </button>
              );
            })}
          </div>
        )}

        <div className="rounded-xl bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 p-3 space-y-2.5">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="w-9 h-9 rounded-lg bg-indigo-600 text-white text-xs font-bold flex items-center justify-center shrink-0">
              {initials}
            </span>
            <div className="min-w-0 flex-1">
              <div className="text-sm font-bold text-slate-900 dark:text-white truncate">
                {displayName}
              </div>
              <div className="flex items-center gap-1.5 mt-0.5">
                <span className={`px-2 py-0.5 rounded-md text-xs font-bold border ${roleInfo.cls}`}>
                  {roleInfo.badge}
                </span>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-1.5 pt-1 border-t border-slate-200 dark:border-slate-800">
            <button
              type="button"
              onClick={() => setRoleSwitcherOpen((v) => !v)}
              aria-expanded={roleSwitcherOpen}
              className="w-full h-9 px-2.5 rounded-lg bg-white hover:bg-slate-100 dark:bg-slate-900 dark:hover:bg-slate-800 border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-800 dark:text-slate-200 flex items-center justify-between transition"
            >
              <span>Cambiar perfil demo</span>
              <ChevronUp
                className={`w-3.5 h-3.5 text-slate-500 transition-transform ${
                  roleSwitcherOpen ? 'rotate-180' : ''
                }`}
              />
            </button>
            <button
              type="button"
              onClick={onLogout}
              className="w-full h-9 px-2.5 rounded-lg text-xs font-semibold text-rose-700 hover:bg-rose-50 dark:text-rose-300 dark:hover:bg-rose-950/50 flex items-center gap-2 transition"
            >
              <LogOut className="w-3.5 h-3.5" strokeWidth={1.75} />
              <span>Cerrar Sesión</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 flex">
      {/* Sidebar fijo desktop (oculto en modo presentación para máximo foco) */}
      {!presentationMode && (
        <aside className="hidden lg:block w-64 shrink-0 sticky top-0 h-screen">
          {sidebarContent}
        </aside>
      )}

      {/* Drawer móvil */}
      {mobileNavOpen && (
        <div
          className="fixed inset-0 z-50 lg:hidden flex bg-slate-900/50 dark:bg-slate-950/75 backdrop-blur-sm"
          onClick={() => setMobileNavOpen(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Menú de navegación"
            className="w-72 max-w-[85vw] h-full"
            onClick={(e) => e.stopPropagation()}
          >
            {sidebarContent}
          </div>
        </div>
      )}

      {/* Columna principal */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Topbar respirable (máximo 3 grupos: Breadcrumbs | Estado + Moneda | Controles) */}
        <header className="h-16 bg-white/95 dark:bg-slate-900/95 backdrop-blur-md border-b border-slate-200 dark:border-slate-800 sticky top-0 z-30 px-4 sm:px-6 flex items-center justify-between gap-4">
          {/* Izquierda: Menú móvil + Breadcrumbs */}
          <div className="flex items-center gap-3 min-w-0">
            {!presentationMode && (
              <button
                type="button"
                onClick={() => setMobileNavOpen(true)}
                aria-label="Abrir menú lateral"
                className="lg:hidden h-9 w-9 inline-flex items-center justify-center rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 shrink-0"
              >
                <Menu className="w-4 h-4" strokeWidth={1.75} />
              </button>
            )}

            <nav aria-label="Migas de pan" className="flex items-center gap-1.5 text-sm min-w-0 overflow-hidden">
              {breadcrumbs.map((crumb, idx) => {
                const isLast = idx === breadcrumbs.length - 1;
                return (
                  <React.Fragment key={`${crumb.label}-${idx}`}>
                    {idx > 0 && (
                      <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" strokeWidth={1.75} />
                    )}
                    {crumb.onClick && !isLast ? (
                      <button
                        type="button"
                        onClick={crumb.onClick}
                        className="text-slate-600 hover:text-indigo-700 dark:text-slate-400 dark:hover:text-indigo-300 font-medium truncate transition"
                      >
                        {crumb.label}
                      </button>
                    ) : (
                      <span
                        className={`truncate ${
                          isLast
                            ? 'font-bold text-slate-900 dark:text-white'
                            : 'font-medium text-slate-600 dark:text-slate-400'
                        }`}
                      >
                        {crumb.label}
                      </span>
                    )}
                  </React.Fragment>
                );
              })}
            </nav>
          </div>

          {/* Derecha: Seguridad + Moneda + Presentación / Tema */}
          <div className="flex items-center gap-2 shrink-0">
            {!presentationMode && (
              <span
                title="Cifrado en tránsito TLS 1.3 y Bóveda AES-256-GCM en reposo activos"
                className="hidden md:inline-flex items-center gap-1.5 h-9 px-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 dark:bg-emerald-500/10 dark:border-emerald-500/30 dark:text-emerald-200 text-xs font-semibold"
              >
                <Lock className="w-3.5 h-3.5 text-emerald-700 dark:text-emerald-400" strokeWidth={1.75} />
                <span>Bóveda AES-256 · TLS 1.3</span>
              </span>
            )}

            {showCurrencySelector && (
              <div
                role="group"
                aria-label="Selector global de moneda"
                className="hidden sm:inline-flex items-center h-9 rounded-lg bg-slate-100 dark:bg-slate-950 p-1 border border-slate-200 dark:border-slate-800 text-xs"
              >
                {[
                  { id: 'usd', label: 'USD' },
                  { id: 'ves', label: 'Bs. BCV' },
                  { id: 'dual', label: 'Dual' },
                ].map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => onChangeCurrencyMode(m.id)}
                    className={`h-7 px-2.5 rounded-md font-semibold transition ${
                      currencyMode === m.id
                        ? 'bg-indigo-600 text-white shadow-sm'
                        : 'text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
                    }`}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            )}

            <button
              type="button"
              onClick={onTogglePresentation}
              title="Alternar Vista Presentación (Alt+P)"
              aria-pressed={presentationMode}
              className={`inline-flex items-center gap-1.5 h-9 px-3 rounded-lg border text-xs font-semibold transition ${
                presentationMode
                  ? 'bg-indigo-600 border-indigo-600 text-white shadow-sm'
                  : 'bg-white hover:bg-slate-100 border-slate-200 text-slate-700 dark:bg-slate-800 dark:hover:bg-slate-700 dark:border-slate-700 dark:text-slate-200'
              }`}
            >
              <Presentation className="w-4 h-4" strokeWidth={1.75} />
              <span className="hidden xl:inline">
                {presentationMode ? 'Presentación Activa' : 'Vista Presentación'}
              </span>
            </button>

            <button
              type="button"
              onClick={onToggleTheme}
              aria-label={theme === 'dark' ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro'}
              title={theme === 'dark' ? 'Cambiar a Modo Claro' : 'Cambiar a Modo Oscuro'}
              className="inline-flex items-center gap-1.5 h-9 px-3 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 text-xs font-semibold transition"
            >
              {theme === 'dark' ? (
                <>
                  <Sun className="w-4 h-4 text-amber-400" strokeWidth={1.75} />
                  <span className="hidden sm:inline">Claro</span>
                </>
              ) : (
                <>
                  <Moon className="w-4 h-4 text-indigo-600" strokeWidth={1.75} />
                  <span className="hidden sm:inline">Oscuro</span>
                </>
              )}
            </button>
          </div>
        </header>

        {/* Área de contenido */}
        <main
          className={`flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 py-6 ${
            presentationMode ? 'presentation-scale pb-20' : ''
          }`}
        >
          {children}
        </main>
      </div>
    </div>
  );
}
