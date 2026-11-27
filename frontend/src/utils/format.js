export function cleanText(value, fallback = '') {
  if (value === null || value === undefined) return fallback;
  const s = String(value).trim();
  if (!s) return fallback;
  const low = s.toLowerCase();
  if (low === 'none' || low === 'null' || low === 'undefined' || low === 'nan') {
    return fallback;
  }
  return s;
}

export function safeNumber(value, fallback = 0) {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}

export function formatUsd(amount) {
  const n = safeNumber(amount, 0);
  const abs = Math.abs(n).toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${n < 0 ? '-' : ''}$${abs}`;
}

export function formatVes(amount) {
  const n = safeNumber(amount, 0);
  const abs = Math.abs(n).toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${n < 0 ? '-' : ''}Bs. ${abs}`;
}

export function formatMoney(usd, ves, mode = 'usd') {
  if (mode === 'ves') return formatVes(ves);
  if (mode === 'dual') return `${formatUsd(usd)} · ${formatVes(ves)}`;
  return formatUsd(usd);
}

export function formatFileSize(bytes) {
  const n = safeNumber(bytes, 0);
  if (n >= 1024 * 1024) {
    return `${(n / (1024 * 1024)).toFixed(2)} MB`;
  }
  return `${Math.max(0.1, n / 1024).toFixed(1)} KB`;
}

export function formatDateTime(isoStr) {
  const s = cleanText(isoStr);
  if (!s) return 'Fecha no registrada';
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  return d.toLocaleString('es-VE', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function getExt(name) {
  const clean = cleanText(name);
  const idx = clean.lastIndexOf('.');
  return idx >= 0 ? clean.slice(idx + 1).toLowerCase() : 'bin';
}

export const MULTIMODAL_BADGE = {
  pdf: {
    label: 'PDF',
    hint: 'Digital / Escaneado',
    cls: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30',
  },
  xlsx: {
    label: 'XLSX',
    hint: 'Hoja de cálculo',
    cls: 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30',
  },
  jpg: {
    label: 'JPG',
    hint: 'Manuscrito / Foto',
    cls: 'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30',
  },
  jpeg: {
    label: 'JPEG',
    hint: 'Manuscrito / Foto',
    cls: 'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30',
  },
  png: {
    label: 'PNG',
    hint: 'Captura de Chat',
    cls: 'bg-cyan-50 text-cyan-800 border-cyan-200 dark:bg-cyan-500/15 dark:text-cyan-300 dark:border-cyan-500/30',
  },
};

export const DEMO_ROLES = [
  {
    user: 'cargador',
    pass: 'Cargador2026!',
    label: 'Analista de Contrataciones',
    shortLabel: 'Analista',
    desc: 'Carga TdR y propuestas',
  },
  {
    user: 'evaluador',
    pass: 'Evaluador2026!',
    label: 'Evaluador Técnico-Financiero',
    shortLabel: 'Evaluador',
    desc: 'Ejecuta auditoría IA, revisa desglose y emite notas',
  },
  {
    user: 'aprobador',
    pass: 'Aprobador2026!',
    label: 'Comité de Adjudicación',
    shortLabel: 'Comité',
    desc: 'Aprueba dictamen final y cambia estado a Adjudicado/Cerrado',
  },
  {
    user: 'auditor',
    pass: 'Auditor2026!',
    label: 'Auditor / Contraloría',
    shortLabel: 'Auditor',
    desc: 'Solo lectura estricta + verificador SHA-256 y descargas',
  },
];

export const ROLE_META = {
  cargador: {
    badge: 'Analista',
    fullLabel: 'Analista de Contrataciones',
    permissions: 'Carga de TdR, recepción de ofertas y registro de proveedores.',
    cls: 'bg-sky-50 text-sky-900 border-sky-200 dark:bg-sky-500/15 dark:text-sky-200 dark:border-sky-500/30',
  },
  evaluador: {
    badge: 'Evaluador',
    fullLabel: 'Evaluador Técnico-Financiero',
    permissions: 'Ejecución de auditoría IA, desglose TCO, notas y envío a comité.',
    cls: 'bg-indigo-50 text-indigo-900 border-indigo-200 dark:bg-indigo-500/15 dark:text-indigo-200 dark:border-indigo-500/30',
  },
  aprobador: {
    badge: 'Comité',
    fullLabel: 'Comité de Adjudicación',
    permissions: 'Aprobación de dictamen final, adjudicación oficial y cierre.',
    cls: 'bg-emerald-50 text-emerald-900 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30',
  },
  auditor: {
    badge: 'Auditor',
    fullLabel: 'Auditor / Contraloría (Solo Lectura)',
    permissions: 'Consulta estricta, verificación SHA-256 y exportación de actas.',
    cls: 'bg-slate-100 text-slate-900 border-slate-300 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700',
  },
};

export const PROCESS_STAGES = [
  'En recepción',
  'En evaluación',
  'En revisión del comité',
  'Adjudicado',
  'Cerrado',
];

export const PROCESS_STATUS_STYLE = {
  'En recepción':
    'bg-slate-100 text-slate-800 border-slate-300 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700',
  'En evaluación':
    'bg-indigo-50 text-indigo-900 border-indigo-200 dark:bg-indigo-500/15 dark:text-indigo-200 dark:border-indigo-500/30',
  'En revisión del comité':
    'bg-amber-50 text-amber-900 border-amber-200 dark:bg-amber-500/15 dark:text-amber-200 dark:border-amber-500/30',
  Adjudicado:
    'bg-emerald-50 text-emerald-900 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30',
  Cerrado:
    'bg-slate-100 text-slate-900 border-slate-300 dark:bg-slate-800 dark:text-slate-100 dark:border-slate-700',
};

export const DISCARD_CAUSE_META = {
  prompt_injection: {
    label: 'Manipulación IA / Prompt Injection',
    icon: '🚨',
    cls: 'bg-rose-100 text-rose-800 border-rose-300 dark:bg-rose-500/20 dark:text-rose-200 dark:border-rose-500/40',
  },
  hardware_incompatibility: {
    label: 'Incompatibilidad Técnica',
    icon: '🔌',
    cls: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30',
  },
  insufficient_power: {
    label: 'Capacidad / Energía Insuficiente',
    icon: '⚡',
    cls: 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-500/20 dark:text-amber-200 dark:border-amber-500/40',
  },
  arithmetic_error: {
    label: 'Error Aritmético',
    icon: '🧮',
    cls: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:border-rose-500/30',
  },
  abusive_cost_or_terms: {
    label: 'Sobreprecio / Condición Abusiva',
    icon: '💸',
    cls: 'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30',
  },
  incomplete_scope: {
    label: 'Alcance Incompleto',
    icon: '📦',
    cls: 'bg-orange-50 text-orange-800 border-orange-200 dark:bg-orange-500/15 dark:text-orange-300 dark:border-orange-500/30',
  },
  obsolete_or_refurbished: {
    label: 'Obsoleto / Calidad Inferior',
    icon: '♻️',
    cls: 'bg-slate-100 text-slate-800 border-slate-300 dark:bg-slate-700/40 dark:text-slate-200 dark:border-slate-600',
  },
};

export const PROTECTION_META = {
  ups_pure_sine: 'UPS Onda Pura (Respaldo Activo)',
  ups_interactive: 'UPS Interactivo con Respaldo',
  avr_surge: 'Regulador AVR + Supresor',
  avr: 'Regulador AVR Básico',
  surge_only: 'Solo Supresor de Picos',
  unknown: 'No especificada',
};

export function computeAccountingBreakdown(row) {
  const declared = Number(row?.declared_total_usd || 0);
  const includedLogistics =
    Number(row?.shipping_freight_usd || 0) + Number(row?.installation_usd || 0);
  const hiddenTotal = Number(row?.hidden_surcharges_usd || 0);
  const taxes = Number(row?.taxes_usd || 0);

  let rawUnincludedFreight = 0;
  for (const s of row?.steps || []) {
    const concept = String(s.concept || '').toLowerCase();
    const note = String(s.note || '').toLowerCase();
    const isLogistics =
      concept.includes('flete') ||
      concept.includes('traslado') ||
      concept.includes('envío') ||
      concept.includes('envio');
    if (isLogistics && !note.includes('incluido')) {
      rawUnincludedFreight += Number(s.amount_usd || 0);
    }
  }

  const unincludedFreight = Math.min(
    hiddenTotal,
    Math.round(rawUnincludedFreight * 100) / 100
  );
  const otherHidden = Math.max(
    0,
    Math.round((hiddenTotal - unincludedFreight) * 100) / 100
  );
  const additionalRecTax = Math.round((otherHidden + taxes) * 100) / 100;
  const declaredItemsSum =
    Math.round(
      (Number(row?.validated_subtotal_usd || 0) +
        includedLogistics +
        Number(row?.optional_services_usd || 0)) *
        100
    ) / 100;
  const arithmeticAdj = Math.round((declaredItemsSum - declared) * 100) / 100;
  const tco = Number(row?.tco_usd || 0);
  const netDelta = Math.round((tco - declared) * 100) / 100;
  const totalHiddenNonArith = Math.round((unincludedFreight + additionalRecTax) * 100) / 100;

  return {
    declared,
    includedLogistics: Math.round(includedLogistics * 100) / 100,
    unincludedFreight,
    additionalRecTax,
    totalHiddenNonArith,
    taxes: Math.round(taxes * 100) / 100,
    declaredItemsSum,
    arithmeticAdj,
    tco,
    netDelta,
  };
}
