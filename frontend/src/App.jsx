import React, { useEffect, useRef, useState } from 'react';
import {
  checkHealth,
  fetchBcvRate,
  fetchReport,
  getMe,
  logoutUser,
  runEvaluationFormData,
  subscribeEvaluationStream,
} from './api';
import { HeaderBar } from './components/HeaderBar';
import { ProcessStepper } from './components/ProcessStepper';
import { UploadWorkspace } from './components/UploadWorkspace';
import { AgentTracePanel } from './components/AgentTracePanel';
import { FeasibilityReport } from './components/FeasibilityReport';
import { LoginModal } from './components/LoginModal';
import { ProjectsPanel } from './components/ProjectsPanel';
import { ProvidersPanel } from './components/ProvidersPanel';
import { AuditLogPanel } from './components/AuditLogPanel';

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
  const [health, setHealth] = useState(null);
  const [activeTab, setActiveTab] = useState('evaluate');
  const [currentUser, setCurrentUser] = useState(null);
  const [loginOpen, setLoginOpen] = useState(false);

  const [projectName, setProjectName] = useState('Dotación de Laboratorio de Computación');
  const [location, setLocation] = useState('La Hoyada, Caracas');
  const [budget, setBudget] = useState('');
  const [bcvRate, setBcvRate] = useState('50.00');
  const [bcvSource, setBcvSource] = useState('');
  const [bcvLoading, setBcvLoading] = useState(false);
  const [projectFile, setProjectFile] = useState(null);
  const [proposalFiles, setProposalFiles] = useState([]);
  const [enableLiveWeb, setEnableLiveWeb] = useState(true);

  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState('');
  const [traceEvents, setTraceEvents] = useState([]);
  const [progress, setProgress] = useState(0);
  const [report, setReport] = useState(null);

  const unsubscribeRef = useRef(null);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    try {
      window.localStorage.setItem('theme', theme);
    } catch {
      // ignore
    }
  }, [theme]);

  const refreshBcv = async () => {
    setBcvLoading(true);
    try {
      const data = await fetchBcvRate();
      if (data?.rate) {
        setBcvRate(Number(data.rate).toFixed(2));
        setBcvSource(data.source || 'bcv_live');
      }
    } catch {
      setBcvSource('config_fallback');
    } finally {
      setBcvLoading(false);
    }
  };

  useEffect(() => {
    checkHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
    getMe()
      .then(setCurrentUser)
      .catch(() => setCurrentUser(null));
    refreshBcv();

    return () => {
      unsubscribeRef.current?.();
    };
  }, []);

  const handleToggleTheme = () => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

  const handleLogout = async () => {
    await logoutUser();
    setCurrentUser(null);
  };

  const handleReset = () => {
    unsubscribeRef.current?.();
    setIsRunning(false);
    setError('');
    setTraceEvents([]);
    setProgress(0);
    setReport(null);
  };

  const handleOpenEvaluation = async (evaluationId) => {
    setError('');
    try {
      const res = await fetchReport(evaluationId);
      if (res.status === 200) {
        setTraceEvents(res.data.trace_events || []);
        setProgress(100);
        setReport(res.data);
        setActiveTab('evaluate');
      }
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!currentUser) {
      setError('Inicia sesión como Evaluador o Comité Aprobador para ejecutar la evaluación.');
      setLoginOpen(true);
      return;
    }
    setError('');
    setReport(null);
    setTraceEvents([]);
    setProgress(5);
    setIsRunning(true);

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
              setReport(res.data);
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

  return (
    <div className="min-h-screen bg-institutional text-slate-900 dark:text-slate-100 transition-colors duration-200">
      <HeaderBar
        health={health}
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        currentUser={currentUser}
        onOpenLogin={() => setLoginOpen(true)}
        onLogout={handleLogout}
        onReset={handleReset}
        showReset={Boolean(report || traceEvents.length > 0)}
        theme={theme}
        onToggleTheme={handleToggleTheme}
      />

      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8 space-y-6">
        {activeTab === 'evaluate' && (
          <>
            <ProcessStepper
              hasProjectData={Boolean(projectName.trim() || projectFile)}
              proposalCount={proposalFiles.length}
              isRunning={isRunning}
              hasReport={Boolean(report)}
            />

            {!report && (
              <UploadWorkspace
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
                proposalFiles={proposalFiles}
                setProposalFiles={setProposalFiles}
                enableLiveWeb={enableLiveWeb}
                setEnableLiveWeb={setEnableLiveWeb}
                isRunning={isRunning}
                error={error}
                onSubmit={handleSubmit}
              />
            )}

            <AgentTracePanel
              events={traceEvents}
              progress={progress}
              isRunning={isRunning}
              totalProposals={proposalFiles.length}
              enableLiveWeb={enableLiveWeb}
              report={report}
            />

            <FeasibilityReport
              report={report}
              currentUser={currentUser}
              onOpenLogin={() => setLoginOpen(true)}
            />
          </>
        )}

        {activeTab === 'projects' && (
          <ProjectsPanel
            currentUser={currentUser}
            onOpenEvaluation={handleOpenEvaluation}
            onOpenLogin={() => setLoginOpen(true)}
          />
        )}

        {activeTab === 'providers' && (
          <ProvidersPanel
            currentUser={currentUser}
            onOpenEvaluation={handleOpenEvaluation}
            onOpenLogin={() => setLoginOpen(true)}
          />
        )}

        {activeTab === 'audit' && (
          <AuditLogPanel
            currentUser={currentUser}
            onOpenLogin={() => setLoginOpen(true)}
          />
        )}
      </main>

      <LoginModal
        isOpen={loginOpen}
        onClose={() => setLoginOpen(false)}
        onSuccess={setCurrentUser}
      />
    </div>
  );
}
