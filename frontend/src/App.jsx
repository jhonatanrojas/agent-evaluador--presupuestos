import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  analyzeProjectContextPdf,
  createProjectFormData,
  fetchBcvRate,
  fetchPracticeBatchMeta,
  fetchPracticeFileAsFile,
  fetchReport,
  getMe,
  listProjects,
  listProviders,
  loginUser,
  logoutUser,
  runEvaluationFormData,
  subscribeEvaluationStream,
  uploadProjectProposals,
} from './api';
import { LoginPage } from './components/LoginPage';
import { AppShell } from './components/AppShell';
import { EvaluationWizard } from './components/EvaluationWizard';
import { FeasibilityReport } from './components/FeasibilityReport';
import { ProjectsPanel } from './components/ProjectsPanel';
import { ProvidersPanel } from './components/ProvidersPanel';
import { DashboardPanel } from './components/DashboardPanel';
import { AuditLogPanel } from './components/AuditLogPanel';
import { VerifyDocumentPanel } from './components/VerifyDocumentPanel';
import { SettingsPanel } from './components/SettingsPanel';
import { Architecture25DView } from './components/Architecture25DView';
import { ToastContainer } from './components/ToastContainer';
import { PresentationPill } from './components/PresentationPill';
import { cleanText } from './utils/format';

const SECTION_TO_PATH = {
  dashboard: '/dashboard',
  evaluate: '/evaluacion',
  projects: '/procesos',
  providers: '/proveedores',
  audit: '/seguridad',
  verify: '/verificar',
  architecture: '/arquitectura-25d',
  settings: '/configuracion',
};

const PATH_TO_SECTION = {
  '/': 'dashboard',
  '/dashboard': 'dashboard',
  '/evaluacion': 'evaluate',
  '/procesos': 'projects',
  '/proveedores': 'providers',
  '/seguridad': 'audit',
  '/verificar': 'verify',
  '/arquitectura-25d': 'architecture',
  '/configuracion': 'settings',
};

function resolveInitialTheme() {
  try {
    const saved = window.localStorage.getItem('theme');
    return saved === 'dark' ? 'dark' : 'light';
  } catch {
    return 'light';
  }
}

export default function App() {
  const [theme, setTheme] = useState(resolveInitialTheme);
  const [currentUser, setCurrentUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(true);

  const [activeSection, setActiveSection] = useState(() => {
    const path = window.location.pathname;
    return PATH_TO_SECTION[path] || 'dashboard';
  });
  const [evaluateMode, setEvaluateMode] = useState('wizard'); // 'wizard' | 'report'
  const [wizardStep, setWizardStep] = useState(1);
  const [reportSubTab, setReportSubTab] = useState('resumen');
  const [currencyMode, setCurrencyMode] = useState('dual');

  // Datos del Wizard
  const [projectName, setProjectName] = useState('Adquisición de Bienes y Servicios Institucionales');
  const [location, setLocation] = useState('La Hoyada, Caracas');
  const [budget, setBudget] = useState('');
  const [bcvRate, setBcvRate] = useState('50.00');
  const [bcvSource, setBcvSource] = useState('');
  const [bcvLoading, setBcvLoading] = useState(false);
  const [projectFile, setProjectFile] = useState(null);
  const [contextAnalyzing, setContextAnalyzing] = useState(false);
  const [contextSummary, setContextSummary] = useState(null);
  const [contextMode, setContextMode] = useState('');
  const [contextNotice, setContextNotice] = useState('');
  const [proposalFiles, setProposalFiles] = useState([]);
  const [enableLiveWeb, setEnableLiveWeb] = useState(true);
  const [practiceLoading, setPracticeLoading] = useState(false);
  const [savingReception, setSavingReception] = useState(false);

  // Ejecución SSE y Reporte
  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState('');
  const [traceEvents, setTraceEvents] = useState([]);
  const [progress, setProgress] = useState(0);
  const [report, setReport] = useState(null);

  // Contadores del Sidebar
  const [projectsSummary, setProjectsSummary] = useState([]);
  const [providersSummary, setProvidersSummary] = useState([]);

  // Toasts y Vista Presentación
  const [toasts, setToasts] = useState([]);
  const [presentationMode, setPresentationMode] = useState(false);
  const [activePitchStep, setActivePitchStep] = useState('ranking');
  const [verifyMode, setVerifyMode] = useState(() => window.location.pathname === '/verificar');
  const [publicArchMode, setPublicArchMode] = useState(
    () => window.location.pathname === '/arquitectura-25d'
  );
  const [initialVerifySeal] = useState(() => {
    try {
      return new URLSearchParams(window.location.search).get('seal') || '';
    } catch {
      return '';
    }
  });

  const unsubscribeRef = useRef(null);
  const contextReqIdRef = useRef(0);

  const pushToast = useCallback((message, type = 'info') => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev.slice(-3), { id, message, type }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    try {
      window.localStorage.setItem('theme', theme);
    } catch {
      // ignore
    }
  }, [theme]);

  const navigateSection = useCallback((section) => {
    setActiveSection(section);
    const targetPath = SECTION_TO_PATH[section] || '/dashboard';
    if (window.location.pathname !== targetPath) {
      window.history.pushState({ section }, '', targetPath);
    }
  }, []);

  const refreshBcv = useCallback(async () => {
    setBcvLoading(true);
    try {
      const data = await fetchBcvRate();
      const parsed = Number(data?.rate);
      if (Number.isFinite(parsed) && parsed > 0) {
        setBcvRate(parsed.toFixed(2));
        setBcvSource(data.source || 'bcv_live');
      }
    } catch {
      setBcvSource('config_fallback');
    } finally {
      setBcvLoading(false);
    }
  }, []);

  const refreshSidebarBadges = useCallback(async () => {
    try {
      const [projRes, provRes] = await Promise.all([
        listProjects().catch(() => ({ projects: [] })),
        listProviders().catch(() => ({ providers: [] })),
      ]);
      setProjectsSummary(projRes.projects || []);
      setProvidersSummary(provRes.providers || []);
    } catch {
      // ignore background badge refresh failures
    }
  }, []);

  // Autenticación inicial + URL /login + /verificar
  useEffect(() => {
    let mounted = true;
    getMe()
      .then((user) => {
        if (!mounted) return;
        setCurrentUser(user);
        const curPath = window.location.pathname;
        if (!user) {
          if (curPath === '/verificar') {
            setVerifyMode(true);
          } else if (curPath === '/arquitectura-25d') {
            setPublicArchMode(true);
          } else if (curPath !== '/login') {
            window.history.replaceState({}, '', '/login');
          }
        } else {
          setVerifyMode(false);
          setPublicArchMode(false);
          if (curPath === '/verificar') {
            setActiveSection('verify');
          } else if (curPath === '/arquitectura-25d') {
            setActiveSection('architecture');
          } else if (curPath === '/login' || curPath === '/') {
            window.history.replaceState({}, '', '/dashboard');
            setActiveSection('dashboard');
          }
          refreshSidebarBadges();
        }
      })
      .catch(() => {
        if (!mounted) return;
        setCurrentUser(null);
        const curPath = window.location.pathname;
        if (curPath === '/arquitectura-25d') {
          setPublicArchMode(true);
        } else if (curPath !== '/verificar') {
          window.history.replaceState({}, '', '/login');
        }
      })
      .finally(() => {
        if (mounted) setAuthChecking(false);
      });

    refreshBcv();

    const onPopState = () => {
      const p = window.location.pathname;
      setVerifyMode(p === '/verificar');
      setPublicArchMode(p === '/arquitectura-25d');
      if (p !== '/login' && PATH_TO_SECTION[p]) {
        setActiveSection(PATH_TO_SECTION[p]);
      }
    };
    window.addEventListener('popstate', onPopState);

    return () => {
      mounted = false;
      window.removeEventListener('popstate', onPopState);
      unsubscribeRef.current?.();
    };
  }, [refreshBcv, refreshSidebarBadges]);

  // Atajo Alt+P para Vista Presentación
  useEffect(() => {
    const onKey = (e) => {
      if (e.altKey && e.key.toLowerCase() === 'p' && currentUser) {
        e.preventDefault();
        setPresentationMode((v) => !v);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [currentUser]);

  const handleLoginSuccess = (user) => {
    setCurrentUser(user);
    setVerifyMode(false);
    setPublicArchMode(false);
    const nextSection =
      window.location.pathname === '/arquitectura-25d'
        ? 'architecture'
        : activeSection || 'dashboard';
    setActiveSection(nextSection);
    const nextPath = SECTION_TO_PATH[nextSection] || '/dashboard';
    window.history.replaceState({}, '', nextPath);
    refreshSidebarBadges();
    pushToast(`Sesión iniciada: ${cleanText(user.full_name, user.username)}`, 'success');
  };

  const handleQuickSwitchRole = async (roleItem) => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    setError('');
    try {
      const data = await loginUser(roleItem.user, roleItem.pass);
      setCurrentUser(data.user);
      refreshSidebarBadges();
      pushToast(`Perfil activo: ${roleItem.label}`, 'info');
    } catch (err) {
      pushToast(err.message || 'No se pudo cambiar el perfil.', 'error');
    }
  };

  const handleLogout = async () => {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    unsubscribeRef.current?.();
    await logoutUser();
    setCurrentUser(null);
    setPresentationMode(false);
    handleResetWizard();
    setProjectsSummary([]);
    setProvidersSummary([]);
    window.history.pushState({}, '', '/login');
  };

  const handleProjectFileChange = useCallback(async (file) => {
    const reqId = contextReqIdRef.current + 1;
    contextReqIdRef.current = reqId;
    setProjectFile(file);
    setContextSummary(null);
    setContextMode('');
    setContextNotice('');

    if (!file) {
      setContextAnalyzing(false);
      return;
    }

    setContextAnalyzing(true);
    try {
      const res = await analyzeProjectContextPdf(file);
      if (contextReqIdRef.current !== reqId) return;
      if (res.project_name) setProjectName(res.project_name);
      if (res.location) setLocation(res.location);
      if (res.reference_budget_usd != null) {
        setBudget(String(res.reference_budget_usd));
      }
      setContextSummary(res);
      setContextMode(res.mode || 'deterministic_fallback');
      setContextNotice(res.notice || '');
      if (res.mode === 'llm') {
        pushToast('Contexto resumido con IA y formulario prellenado.', 'success');
      }
    } catch (err) {
      if (contextReqIdRef.current !== reqId) return;
      // Nunca bloquear si el analizador o el LLM no están disponibles
      setContextMode('deterministic_fallback');
      setContextNotice(
        err?.message ||
          'No se pudo resumir automáticamente el PDF; puedes completar el formulario manualmente.'
      );
    } finally {
      if (contextReqIdRef.current === reqId) {
        setContextAnalyzing(false);
      }
    }
  }, [pushToast]);

  const handleResetWizard = () => {
    unsubscribeRef.current?.();
    contextReqIdRef.current += 1;
    setIsRunning(false);
    setError('');
    setTraceEvents([]);
    setProgress(0);
    setReport(null);
    setContextAnalyzing(false);
    setContextSummary(null);
    setContextMode('');
    setContextNotice('');
    setEvaluateMode('wizard');
    setWizardStep(1);
  };

  const handleOpenEvaluation = async (evaluationId) => {
    setError('');
    try {
      const res = await fetchReport(evaluationId);
      if (res.status === 200) {
        setTraceEvents(res.data.trace_events || []);
        setProgress(100);
        setReport(res.data);
        setReportSubTab('resumen');
        setEvaluateMode('report');
        navigateSection('evaluate');
        return res.data;
      }
    } catch (err) {
      pushToast(err.message || 'No se pudo abrir el expediente.', 'error');
    }
    return null;
  };

  const handleLoadPracticeBatch = async () => {
    setPracticeLoading(true);
    setError('');
    try {
      const manifest = await fetchPracticeBatchMeta();
      if (!manifest?.available) {
        pushToast('El lote de práctica no está disponible en este entorno.', 'warn');
        return;
      }
      if (manifest.project_name) setProjectName(manifest.project_name);
      if (manifest.location) setLocation(manifest.location);
      if (manifest.reference_budget_usd) setBudget(manifest.reference_budget_usd);

      const tasks = [];
      let loadedTdr = null;
      if (manifest.tdr) {
        tasks.push(
          fetchPracticeFileAsFile('tdr', manifest.tdr.filename, manifest.tdr.mime_type).then(
            (f) => {
              loadedTdr = f;
              setProjectFile(f);
            }
          )
        );
      }
      const propPromises = (manifest.proposals || []).map((p) =>
        fetchPracticeFileAsFile('proposal', p.filename, p.mime_type)
      );
      const [loadedProposals] = await Promise.all([
        Promise.all(propPromises),
        ...tasks,
      ]);
      setProposalFiles(loadedProposals);
      if (loadedTdr) {
        void handleProjectFileChange(loadedTdr);
      }
      pushToast(
        `Lote de práctica cargado: proyecto.pdf + ${loadedProposals.length} propuestas multimodales.`,
        'success'
      );
    } catch (err) {
      pushToast(err.message || 'No se pudo cargar el lote de práctica.', 'error');
    } finally {
      setPracticeLoading(false);
    }
  };

  const handleSaveReceptionOnly = async () => {
    setSavingReception(true);
    setError('');
    try {
      const fd = new FormData();
      fd.append('name', projectName);
      fd.append('location', location);
      if (budget) fd.append('reference_budget_usd', budget);
      if (bcvRate) fd.append('bcv_rate_usd_ves', bcvRate);
      if (projectFile) fd.append('project_file', projectFile);

      const created = await createProjectFormData(fd);
      if (proposalFiles.length > 0) {
        await uploadProjectProposals(created.project_id, proposalFiles);
      }
      refreshSidebarBadges();
      pushToast(
        `Expediente «${created.name}» registrado en recepción con ${proposalFiles.length} oferta(s).`,
        'success'
      );
      navigateSection('projects');
    } catch (err) {
      setError(err.message || 'No se pudo registrar el expediente.');
    } finally {
      setSavingReception(false);
    }
  };

  const handleStartAudit = async () => {
    setError('');
    setReport(null);
    setTraceEvents([]);
    setProgress(5);
    setIsRunning(true);
    setEvaluateMode('wizard');
    setWizardStep(3);

    try {
      const formData = new FormData();
      formData.append('project_name', projectName);
      formData.append('location', location);
      if (budget) formData.append('reference_budget_usd', budget);
      if (bcvRate) formData.append('bcv_rate_usd_ves', bcvRate);
      formData.append('enable_live_web', String(enableLiveWeb));
      if (projectFile) {
        formData.append('project_file', projectFile);
      }
      for (const file of proposalFiles) {
        formData.append('proposals', file);
      }

      const started = await runEvaluationFormData(formData);
      const evalId = started.evaluation_id;

      unsubscribeRef.current?.();
      unsubscribeRef.current = subscribeEvaluationStream(evalId, {
        onTrace: (ev) => {
          setTraceEvents((prev) => [...prev, ev]);
          if (typeof ev.progress_pct === 'number') {
            setProgress(ev.progress_pct);
          }
        },
        onComplete: async () => {
          try {
            const res = await fetchReport(evalId);
            if (res.status === 200) {
              setProgress(100);
              setReport(res.data);
              refreshSidebarBadges();
              pushToast('Auditoría autónoma completada y sellada.', 'success');
            }
          } catch (err) {
            setError(err.message);
          } finally {
            setIsRunning(false);
          }
        },
        onError: (err) => {
          setError(err.message || 'Error en streaming SSE');
          setIsRunning(false);
        },
      });
    } catch (err) {
      setError(err.message || 'No se pudo iniciar la evaluación');
      setIsRunning(false);
    }
  };

  // Navegación directa del Pitch 5:00 min
  const pitchLogoutConfirmRef = useRef(0);
  const handlePitchJump = async (stepId) => {
    setActivePitchStep(stepId);
    if (stepId === 'login') {
      const now = Date.now();
      if (now - pitchLogoutConfirmRef.current > 4000) {
        pitchLogoutConfirmRef.current = now;
        pushToast('Haz clic nuevamente en "1. Login & RBAC" para cerrar sesión y volver al Login.', 'info');
        return;
      }
      pitchLogoutConfirmRef.current = 0;
      await handleLogout();
      return;
    }
    if (stepId === 'ingesta') {
      setEvaluateMode('wizard');
      setWizardStep(proposalFiles.length > 0 ? 2 : 1);
      navigateSection('evaluate');
      return;
    }
    if (stepId === 'seguridad') {
      navigateSection('audit');
      return;
    }
    if (stepId === 'arquitectura') {
      navigateSection('architecture');
      return;
    }

    // Para pasos 3, 4 y 5 aseguramos un expediente abierto (el actual o el último evaluado)
    let activeRep = report;
    if (!activeRep) {
      const withEval = projectsSummary.find((p) => p.latest_evaluation_id);
      if (withEval?.latest_evaluation_id) {
        activeRep = await handleOpenEvaluation(withEval.latest_evaluation_id);
      }
    }
    if (!activeRep) {
      pushToast('Ejecuta o selecciona un proceso evaluado para mostrar el dictamen.', 'warn');
      navigateSection('projects');
      return;
    }

    setEvaluateMode('report');
    navigateSection('evaluate');
    if (stepId === 'ranking') setReportSubTab('resumen');
    else if (stepId === 'forense') setReportSubTab('forense');
    else if (stepId === 'rag') setReportSubTab('rag');
  };

  const activeProjectsCount = useMemo(
    () => projectsSummary.filter((p) => p.status !== 'Cerrado').length,
    [projectsSummary]
  );

  const alertProvidersCount = useMemo(
    () => providersSummary.filter((p) => (p.alerts?.length || 0) > 0).length,
    [providersSummary]
  );

  const breadcrumbs = useMemo(() => {
    if (activeSection === 'dashboard') {
      return [{ label: 'Dashboard Ejecutivo' }, { label: 'Métricas Reales en Vivo' }];
    }
    if (activeSection === 'projects') {
      return [{ label: 'Procesos y Expedientes' }];
    }
    if (activeSection === 'providers') {
      return [{ label: 'Directorio de Proveedores' }];
    }
    if (activeSection === 'audit') {
      return [{ label: 'Bitácora y Seguridad' }, { label: 'Integridad SHA-256 & AES-256' }];
    }
    if (activeSection === 'verify') {
      return [{ label: 'Verificar Acta QR' }, { label: 'Autenticidad SHA-256 & Ed25519' }];
    }
    if (activeSection === 'architecture') {
      return [{ label: 'Arquitectura 2.5D' }, { label: 'Pipeline Agéntico en Vivo' }];
    }
    if (activeSection === 'settings') {
      return [{ label: 'Configuración' }, { label: 'OpenRouter & Modelos IA' }];
    }
    if (evaluateMode === 'report' && report) {
      const tabNames = {
        resumen: 'Resumen y Comparativa',
        forense: 'Dictámenes y Evidencia Forense',
        rag: 'Consultor Documental IA (RAG)',
        comite: 'Comité y Trazabilidad Técnica',
      };
      return [
        {
          label: 'Procesos',
          onClick: () => navigateSection('projects'),
        },
        {
          label: cleanText(report.project?.name, 'Expediente'),
          onClick: () => setReportSubTab('resumen'),
        },
        { label: tabNames[reportSubTab] || 'Dictamen Financiero' },
      ];
    }
    const stepLabels = {
      1: 'Paso 1: Contexto y TdR',
      2: 'Paso 2: Recepción Multimodal',
      3: 'Paso 3: Sala de Procesamiento SSE',
    };
    return [
      { label: 'Nueva Evaluación', onClick: () => setWizardStep(1) },
      { label: stepLabels[wizardStep] || 'Asistente' },
    ];
  }, [activeSection, evaluateMode, report, reportSubTab, wizardStep, navigateSection]);

  if (authChecking) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-slate-950 flex items-center justify-center p-6">
        <div className="w-full max-w-md bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4 shadow-sm">
          <div className="h-6 w-40 rounded bg-slate-200 dark:bg-slate-800 animate-pulse" />
          <div className="h-4 w-full rounded bg-slate-100 dark:bg-slate-800/70 animate-pulse" />
          <div className="h-10 w-full rounded-lg bg-slate-200 dark:bg-slate-800 animate-pulse" />
        </div>
      </div>
    );
  }

  if (!currentUser) {
    if (verifyMode) {
      return (
        <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 p-6 sm:p-10">
          <VerifyDocumentPanel
            initialSeal={initialVerifySeal}
            onBackToLogin={() => {
              setVerifyMode(false);
              window.history.pushState({}, '', '/login');
            }}
          />
          <ToastContainer toasts={toasts} onDismiss={dismissToast} />
        </div>
      );
    }
    if (publicArchMode) {
      return (
        <div className="min-h-screen bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 p-4 sm:p-6">
          <div className="max-w-7xl mx-auto">
            <Architecture25DView
              theme={theme}
              publicDemoOnly
              onToggleTheme={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
              onBackToLogin={() => {
                setPublicArchMode(false);
                window.history.pushState({}, '', '/login');
              }}
              onToast={pushToast}
            />
          </div>
          <ToastContainer toasts={toasts} onDismiss={dismissToast} />
        </div>
      );
    }
    return (
      <>
        <LoginPage
          onSuccess={handleLoginSuccess}
          theme={theme}
          onToggleTheme={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
        />
        <ToastContainer toasts={toasts} onDismiss={dismissToast} />
      </>
    );
  }

  return (
    <>
      <AppShell
        activeSection={activeSection}
        onNavigate={(sec) => {
          if (sec === 'evaluate' && evaluateMode === 'report' && !isRunning) {
            // Permitir iniciar nueva evaluación al hacer clic en Nueva Evaluación desde Sidebar
            handleResetWizard();
          }
          navigateSection(sec);
        }}
        breadcrumbs={breadcrumbs}
        currentUser={currentUser}
        onQuickSwitchRole={handleQuickSwitchRole}
        onLogout={handleLogout}
        theme={theme}
        onToggleTheme={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
        currencyMode={currencyMode}
        onChangeCurrencyMode={setCurrencyMode}
        showCurrencySelector={
          activeSection === 'dashboard' ||
          (activeSection === 'evaluate' && evaluateMode === 'report' && Boolean(report))
        }
        activeProjectsCount={activeProjectsCount}
        alertProvidersCount={alertProvidersCount}
        presentationMode={presentationMode}
        onTogglePresentation={() => setPresentationMode((v) => !v)}
      >
        {activeSection === 'dashboard' && (
          <DashboardPanel
            currentUser={currentUser}
            currencyMode={currencyMode}
            onOpenEvaluation={handleOpenEvaluation}
            onNavigate={navigateSection}
            onToast={pushToast}
          />
        )}

        {activeSection === 'evaluate' && (
          <>
            {evaluateMode === 'report' && report ? (
              <FeasibilityReport
                report={report}
                currentUser={currentUser}
                currencyMode={currencyMode}
                activeSubTab={reportSubTab}
                onChangeSubTab={setReportSubTab}
                onStatusUpdated={() => refreshSidebarBadges()}
                onToast={pushToast}
              />
            ) : (
              <EvaluationWizard
                wizardStep={wizardStep}
                setWizardStep={setWizardStep}
                projectName={projectName}
                setProjectName={setProjectName}
                location={location}
                setLocation={setLocation}
                budget={budget}
                setBudget={setBudget}
                bcvRate={bcvRate}
                setBcvRate={setBcvRate}
                bcvSource={bcvSource}
                bcvLoading={bcvLoading}
                onRefreshBcv={refreshBcv}
                projectFile={projectFile}
                setProjectFile={setProjectFile}
                onProjectFileChange={handleProjectFileChange}
                contextAnalyzing={contextAnalyzing}
                contextSummary={contextSummary}
                contextMode={contextMode}
                contextNotice={contextNotice}
                proposalFiles={proposalFiles}
                setProposalFiles={setProposalFiles}
                enableLiveWeb={enableLiveWeb}
                setEnableLiveWeb={setEnableLiveWeb}
                isRunning={isRunning}
                error={error}
                traceEvents={traceEvents}
                progress={progress}
                report={report}
                currentUser={currentUser}
                onLoadPracticeBatch={handleLoadPracticeBatch}
                practiceLoading={practiceLoading}
                onStartAudit={handleStartAudit}
                onSaveReceptionOnly={handleSaveReceptionOnly}
                savingReception={savingReception}
                onOpenEvaluatedReport={() => {
                  setReportSubTab('resumen');
                  setEvaluateMode('report');
                }}
                onResetWizard={handleResetWizard}
              />
            )}
          </>
        )}

        {activeSection === 'projects' && (
          <ProjectsPanel
            currentUser={currentUser}
            onOpenEvaluation={handleOpenEvaluation}
            onToast={pushToast}
            onProjectsLoaded={setProjectsSummary}
          />
        )}

        {activeSection === 'providers' && (
          <ProvidersPanel
            currentUser={currentUser}
            onOpenEvaluation={handleOpenEvaluation}
            onToast={pushToast}
            onProvidersLoaded={setProvidersSummary}
          />
        )}

        {activeSection === 'audit' && (
          <AuditLogPanel currentUser={currentUser} onToast={pushToast} />
        )}

        {activeSection === 'verify' && (
          <VerifyDocumentPanel initialSeal={initialVerifySeal} />
        )}

        {activeSection === 'architecture' && (
          <Architecture25DView
            theme={theme}
            onOpenEvaluation={handleOpenEvaluation}
            onToast={pushToast}
            liveRunActive={isRunning}
            liveTraceEvents={traceEvents}
            liveProgress={progress}
          />
        )}

        {activeSection === 'settings' && (
          <SettingsPanel currentUser={currentUser} onToast={pushToast} />
        )}
      </AppShell>

      {presentationMode && (
        <PresentationPill
          activePitchStep={activePitchStep}
          onJump={handlePitchJump}
          onExit={() => setPresentationMode(false)}
        />
      )}

      <ToastContainer toasts={toasts} onDismiss={dismissToast} />
    </>
  );
}
