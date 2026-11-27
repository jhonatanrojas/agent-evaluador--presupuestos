const API_BASE = '/api/v1';
const TOKEN_KEY = 'propuesta_servicios_jwt';

export function getStoredToken() {
  return window.localStorage.getItem(TOKEN_KEY) || '';
}

export function setStoredToken(token) {
  if (token) {
    window.localStorage.setItem(TOKEN_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_KEY);
  }
}

function authHeaders(extra = {}) {
  const token = getStoredToken();
  return token ? { Authorization: `Bearer ${token}`, ...extra } : { ...extra };
}

export async function checkHealth() {
  const res = await fetch(`${API_BASE}/health`);
  if (!res.ok) throw new Error('Backend no disponible');
  return res.json();
}

export async function fetchBcvRate() {
  const res = await fetch(`${API_BASE}/finance/bcv-rate`);
  if (!res.ok) throw new Error('No se pudo obtener tasa BCV');
  return res.json();
}

export async function loginUser(username, password) {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'Error al iniciar sesión');
  setStoredToken(body.access_token);
  return body;
}

export async function logoutUser() {
  try {
    await fetch(`${API_BASE}/auth/logout`, {
      method: 'POST',
      credentials: 'same-origin',
      headers: authHeaders(),
    });
  } catch {
    // ignore network errors during logout
  }
  setStoredToken('');
}

export async function getMe() {
  const token = getStoredToken();
  if (!token) return null;
  const res = await fetch(`${API_BASE}/auth/me`, {
    credentials: 'same-origin',
    headers: authHeaders(),
  });
  if (!res.ok) {
    setStoredToken('');
    return null;
  }
  return res.json();
}

export async function listProjects() {
  const res = await fetch(`${API_BASE}/projects`, {
    credentials: 'same-origin',
    headers: authHeaders(),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || 'Error cargando proyectos');
  }
  return res.json();
}

export async function updateProjectStatus(projectId, payload) {
  const res = await fetch(`${API_BASE}/projects/${projectId}/status`, {
    method: 'PATCH',
    credentials: 'same-origin',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo actualizar estado');
  return body;
}

export async function createProjectFormData(formData) {
  const res = await fetch(`${API_BASE}/projects`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: authHeaders(),
    body: formData,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo crear el proceso');
  return body;
}

export async function uploadProjectProposals(projectId, files) {
  const formData = new FormData();
  for (const f of files) {
    formData.append('files', f);
  }
  const res = await fetch(`${API_BASE}/projects/${projectId}/proposals`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: authHeaders(),
    body: formData,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudieron cargar las propuestas');
  return body;
}

export async function runEvaluationFormData(formData) {
  const res = await fetch(`${API_BASE}/evaluations/run`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: authHeaders(),
    body: formData,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || 'Error al iniciar la evaluación');
  }
  return res.json();
}

export async function fetchReport(evaluationId) {
  const res = await fetch(`${API_BASE}/reports/${evaluationId}`, {
    credentials: 'same-origin',
    headers: authHeaders(),
  });
  if (!res.ok && res.status !== 202) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || 'No se pudo obtener el informe');
  }
  return { status: res.status, data: await res.json() };
}

export async function listReviews(evaluationId) {
  const res = await fetch(`${API_BASE}/evaluations/${evaluationId}/reviews`, {
    credentials: 'same-origin',
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error('Error obteniendo revisiones');
  return res.json();
}

export async function createReview(evaluationId, payload) {
  const res = await fetch(`${API_BASE}/evaluations/${evaluationId}/reviews`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo registrar la revisión');
  return body;
}

export async function askRagChat(evaluationId, question) {
  const res = await fetch(`${API_BASE}/evaluations/${evaluationId}/chat`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ question }),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'Error en consulta documental');
  return body;
}

export async function listProviders() {
  const res = await fetch(`${API_BASE}/providers`, {
    credentials: 'same-origin',
    headers: authHeaders(),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || 'Error cargando proveedores');
  }
  return res.json();
}

export async function getProviderDetail(providerId) {
  const res = await fetch(`${API_BASE}/providers/${providerId}`, {
    credentials: 'same-origin',
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error('Error cargando historial del proveedor');
  return res.json();
}

export async function createProvider(payload) {
  const res = await fetch(`${API_BASE}/providers`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo registrar el proveedor');
  return body;
}

export async function updateProvider(providerId, payload) {
  const res = await fetch(`${API_BASE}/providers/${providerId}`, {
    method: 'PATCH',
    credentials: 'same-origin',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo actualizar el proveedor');
  return body;
}

export async function listAuditLogs() {
  const res = await fetch(`${API_BASE}/audit-logs`, {
    credentials: 'same-origin',
    headers: authHeaders(),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'Inicie sesión para consultar la bitácora');
  return body;
}

export function subscribeEvaluationStream(evaluationId, { onTrace, onComplete, onError }) {
  const source = new EventSource(`${API_BASE}/evaluations/${evaluationId}/stream`, {
    withCredentials: true,
  });

  source.addEventListener('trace', (ev) => {
    try {
      onTrace?.(JSON.parse(ev.data));
    } catch {
      // ignore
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

export function getOficioPdfDownloadUrl(evaluationId) {
  return `${API_BASE}/reports/${evaluationId}/oficio-pdf`;
}

export function getMarkdownDownloadUrl(evaluationId) {
  return `${API_BASE}/reports/${evaluationId}/markdown`;
}

export function getXlsxDownloadUrl(evaluationId) {
  return `${API_BASE}/reports/${evaluationId}/xlsx`;
}

export function getCsvDownloadUrl(evaluationId) {
  return `${API_BASE}/reports/${evaluationId}/csv`;
}

export function getSalidaJsonDownloadUrl(evaluationId) {
  return `${API_BASE}/reports/${evaluationId}/salida.json`;
}

export async function downloadReportFile(url, fallbackFilename = 'documento') {
  let res;
  try {
    res = await fetch(url, {
      credentials: 'same-origin',
      headers: authHeaders(),
    });
  } catch {
    throw new Error('No hay conexión con el servidor SIAE para descargar el archivo.');
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Error HTTP ${res.status} al descargar el archivo`);
  }
  const blob = await res.blob();
  const disposition = res.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="?([^";]+)"?/i);
  const filename = match?.[1] || fallbackFilename;

  const objectUrl = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 10000);
  return filename;
}

export async function fetchPracticeBatchMeta() {
  const res = await fetch(`${API_BASE}/demo/practice-batch`, {
    credentials: 'same-origin',
    headers: authHeaders(),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo consultar el lote de práctica');
  return body;
}

export async function fetchPracticeFileAsFile(kind, filename, mimeType) {
  const res = await fetch(
    `${API_BASE}/demo/practice-file/${encodeURIComponent(kind)}/${encodeURIComponent(filename)}`,
    {
      credentials: 'same-origin',
      headers: authHeaders(),
    }
  );
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `No se pudo cargar ${filename}`);
  }
  const blob = await res.blob();
  return new File([blob], filename, { type: mimeType || blob.type || 'application/octet-stream' });
}

export async function fetchProposalXray(evaluationId, proposalId, page = 1) {
  const res = await fetch(
    `${API_BASE}/evaluations/${encodeURIComponent(evaluationId)}/proposals/${encodeURIComponent(proposalId)}/xray?page=${page}`,
    {
      credentials: 'same-origin',
      headers: authHeaders(),
    }
  );
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo obtener análisis de Rayos X');
  return body;
}

export async function fetchProposalPreviewBlobUrl(evaluationId, proposalId, page = 1) {
  const res = await fetch(
    `${API_BASE}/evaluations/${encodeURIComponent(evaluationId)}/proposals/${encodeURIComponent(proposalId)}/preview?page=${page}`,
    {
      credentials: 'same-origin',
      headers: authHeaders(),
    }
  );
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || 'Vista previa visual no disponible');
  }
  const blob = await res.blob();
  return window.URL.createObjectURL(blob);
}

export async function verifyDocumentPdf(file) {
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch(`${API_BASE}/verify/document`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: authHeaders(),
    body: fd,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo verificar el documento PDF');
  return body;
}

export async function verifyDocumentSeal(sealId) {
  const res = await fetch(`${API_BASE}/verify/seal/${encodeURIComponent(sealId)}`, {
    credentials: 'same-origin',
    headers: authHeaders(),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo consultar el sello');
  return body;
}

export async function analyzeProjectContextPdf(file) {
  const fd = new FormData();
  fd.append('project_file', file);
  const res = await fetch(`${API_BASE}/projects/analyze-context`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: authHeaders(),
    body: fd,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo analizar el PDF de contexto');
  return body;
}

export async function fetchVerdictAudioBlobUrl(evaluationId) {
  const res = await fetch(
    `${API_BASE}/reports/${encodeURIComponent(evaluationId)}/verdict-audio`,
    {
      credentials: 'same-origin',
      headers: authHeaders(),
    }
  );
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || 'No se pudo sintetizar el audio del dictamen');
  }
  const blob = await res.blob();
  return window.URL.createObjectURL(blob);
}

export async function fetchOpenRouterSettings() {
  const res = await fetch(`${API_BASE}/settings/openrouter`, {
    credentials: 'same-origin',
    headers: authHeaders(),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo cargar la configuración de OpenRouter');
  return body;
}

export async function updateOpenRouterSettings(payload) {
  const res = await fetch(`${API_BASE}/settings/openrouter`, {
    method: 'PUT',
    credentials: 'same-origin',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo guardar la configuración de OpenRouter');
  return body;
}

export async function testOpenRouterConnection(payload = {}) {
  const res = await fetch(`${API_BASE}/settings/openrouter/test`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo probar la conexión con OpenRouter');
  return body;
}

export async function fetchArchitectureLive() {
  const res = await fetch(`${API_BASE}/system/architecture-live`, {
    credentials: 'same-origin',
    headers: authHeaders(),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo cargar la telemetría de arquitectura');
  return body;
}

export async function fetchDashboardSummary(days = 30) {
  const res = await fetch(
    `${API_BASE}/dashboard/summary?days=${encodeURIComponent(days)}`,
    {
      credentials: 'same-origin',
      headers: authHeaders(),
    }
  );
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail || 'No se pudo cargar el dashboard ejecutivo');
  return body;
}
