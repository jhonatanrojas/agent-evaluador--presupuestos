const API_BASE = '/api/v1';

export async function checkHealth() {
  const res = await fetch(`${API_BASE}/health`);
  if (!res.ok) throw new Error('Backend no disponible');
  return res.json();
}

export async function listProjects() {
  const res = await fetch(`${API_BASE}/projects`);
  if (!res.ok) throw new Error('Error cargando proyectos');
  return res.json();
}

export async function runEvaluationFormData(formData) {
  const res = await fetch(`${API_BASE}/evaluations/run`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || 'Error al iniciar la evaluación');
  }
  return res.json();
}

export async function fetchReport(evaluationId) {
  const res = await fetch(`${API_BASE}/reports/${evaluationId}`);
  if (!res.ok && res.status !== 202) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || 'No se pudo obtener el informe');
  }
  return { status: res.status, data: await res.json() };
}

export function subscribeEvaluationStream(evaluationId, { onTrace, onComplete, onError }) {
  const source = new EventSource(`${API_BASE}/evaluations/${evaluationId}/stream`);

  source.addEventListener('trace', (ev) => {
    try {
      const parsed = JSON.parse(ev.data);
      onTrace?.(parsed);
    } catch {
      // ignore malformed event
    }
  });

  source.addEventListener('complete', (ev) => {
    try {
      const parsed = JSON.parse(ev.data);
      onTrace?.(parsed);
      onComplete?.(parsed);
    } finally {
      source.close();
    }
  });

  source.addEventListener('error', (ev) => {
    if (ev?.data) {
      try {
        const parsed = JSON.parse(ev.data);
        onError?.(new Error(parsed.message || 'Error en la evaluación'));
      } catch {
        onError?.(new Error('Error en la evaluación'));
      }
      source.close();
    } else if (source.readyState === EventSource.CLOSED) {
      source.close();
    }
  });

  return () => source.close();
}

export function getPdfDownloadUrl(evaluationId) {
  return `${API_BASE}/reports/${evaluationId}/pdf`;
}

export function getMarkdownDownloadUrl(evaluationId) {
  return `${API_BASE}/reports/${evaluationId}/markdown`;
}
