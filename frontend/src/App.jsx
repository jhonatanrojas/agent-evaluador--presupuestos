import React, { useEffect, useRef, useState } from 'react';
import {
  checkHealth,
  fetchReport,
  getMe,
  runEvaluationFormData,
  setStoredToken,
  subscribeEvaluationStream,
} from './api';
import { HeaderBar } from './components/HeaderBar';
import { UploadWorkspace } from './components/UploadWorkspace';
import { AgentTracePanel } from './components/AgentTracePanel';
import { FeasibilityReport } from './components/FeasibilityReport';
import { LoginModal } from './components/LoginModal';
import { ProjectsPanel } from './components/ProjectsPanel';
import { ProvidersPanel } from './components/ProvidersPanel';
import { AuditLogPanel } from './components/AuditLogPanel';

export default function App() {
  const [health, setHealth] = useState(null);
  const [activeTab, setActiveTab] = useState('evaluate');
  const [currentUser, setCurrentUser] = useState(null);
  const [loginOpen, setLoginOpen] = useState(false);

  const [projectName, setProjectName] = useState('Dotación de Laboratorio de Computación');
  const [location, setLocation] = useState('La Hoyada, Caracas');
  const [budget, setBudget] = useState('');
  const [bcvRate, setBcvRate] = useState('50.00');
  const [projectFile, setProjectFile] = useState(null);
  const [proposalFiles, setProposalFiles] = useState([]);
  const [enableLiveWeb, setEnableLiveWeb] = useState(false);

  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState('');
  const [traceEvents, setTraceEvents] = useState([]);
  const [progress, setProgress] = useState(0);
  const [report, setReport] = useState(null);

  const unsubscribeRef = useRef(null);

  useEffect(() => {
    checkHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
    getMe()
      .then(setCurrentUser)
      .catch(() => setCurrentUser(null));

    return () => {
      unsubscribeRef.current?.();
    };
  }, []);

  const handleLogout = () => {
    setStoredToken('');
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
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <HeaderBar
        health={health}
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        currentUser={currentUser}
        onOpenLogin={() => setLoginOpen(true)}
        onLogout={handleLogout}
        onReset={handleReset}
        showReset={Boolean(report || traceEvents.length > 0)}
      />

      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-8">
        {activeTab === 'evaluate' && (
          <>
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
            />

            <FeasibilityReport report={report} currentUser={currentUser} />
          </>
        )}

        {activeTab === 'projects' && (
          <ProjectsPanel
            currentUser={currentUser}
            onOpenEvaluation={handleOpenEvaluation}
          />
        )}

        {activeTab === 'providers' && <ProvidersPanel />}

        {activeTab === 'audit' && <AuditLogPanel currentUser={currentUser} />}
      </main>

      <LoginModal
        isOpen={loginOpen}
        onClose={() => setLoginOpen(false)}
        onSuccess={setCurrentUser}
      />
    </div>
  );
}
