import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Cpu,
  ExternalLink,
  FileCode2,
  FolderOpen,
  Globe,
  Layers,
  Lock,
  Mic,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Zap,
} from 'lucide-react';
import { fetchArchitectureLive } from '../api';
import { cleanText, formatUsd } from '../utils/format';

// Definición espacial isométrica de los 6 módulos reales + Cuarentena
const BLOCK_DEFS = [
  {
    id: 'ingest',
    step: 1,
    gx: 0.5,
    gy: 1.4,
    gz: 0,
    w: 1.4,
    d: 1.3,
    h: 1.05,
    shortTitle: '1. INGESTA',
    subtitle: 'ingestor.py',
    accentDark: '#38bdf8',
    accentLight: '#0284c7',
  },
  {
    id: 'vault',
    step: 2,
    gx: 2.55,
    gy: 1.4,
    gz: 0,
    w: 1.4,
    d: 1.3,
    h: 1.15,
    shortTitle: '2. BÓVEDA',
    subtitle: 'AES-256-GCM',
    accentDark: '#34d399',
    accentLight: '#059669',
  },
  {
    id: 'shield',
    step: 3,
    gx: 4.6,
    gy: 1.4,
    gz: 0,
    w: 1.4,
    d: 1.3,
    h: 1.25,
    shortTitle: '3. ESCUDO IA',
    subtitle: 'injection_shield.py',
    accentDark: '#fb7185',
    accentLight: '#e11d48',
  },
  {
    id: 'agent_loop',
    step: 4,
    gx: 6.65,
    gy: 1.4,
    gz: 0,
    w: 1.55,
    d: 1.4,
    h: 1.35,
    shortTitle: '4. TOOL LOOP',
    subtitle: 'Auditoria + Web',
    accentDark: '#818cf8',
    accentLight: '#4f46e5',
    hasOrbit: true,
  },
  {
    id: 'tco_ranker',
    step: 5,
    gx: 8.8,
    gy: 1.4,
    gz: 0,
    w: 1.4,
    d: 1.3,
    h: 1.2,
    shortTitle: '5. TCO & RANK',
    subtitle: 'BCV · 7 Reglas',
    accentDark: '#fbbf24',
    accentLight: '#d97706',
  },
  {
    id: 'output_committee',
    step: 6,
    gx: 10.85,
    gy: 1.4,
    gz: 0,
    w: 1.5,
    d: 1.35,
    h: 1.35,
    shortTitle: '6. SALIDA',
    subtitle: 'JSON · PDF · RAG',
    accentDark: '#2dd4bf',
    accentLight: '#0d9488',
  },
  {
    id: 'quarantine',
    step: 0,
    gx: 5.55,
    gy: 4.25,
    gz: 0,
    w: 2.25,
    d: 1.25,
    h: 0.85,
    shortTitle: '🚫 CUARENTENA',
    subtitle: 'DESCARTE AUDITADO',
    accentDark: '#f43f5e',
    accentLight: '#be123c',
    isQuarantine: true,
  },
];

const ORBIT_TOOLS = [
  { label: 'Decimal', colorDark: '#34d399', colorLight: '#059669' },
  { label: 'HW/PSU', colorDark: '#fbbf24', colorLight: '#d97706' },
  { label: 'Web Search', colorDark: '#38bdf8', colorLight: '#0284c7' },
];

const COS30 = Math.cos(Math.PI / 6);
const SIN30 = Math.sin(Math.PI / 6);

function iso(gx, gy, gz, ox, oy, scale) {
  return {
    x: ox + (gx - gy) * COS30 * scale,
    y: oy + (gx + gy) * SIN30 * scale - gz * scale,
  };
}

function pointInPoly(px, py, pts) {
  let inside = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const xi = pts[i].x;
    const yi = pts[i].y;
    const xj = pts[j].x;
    const yj = pts[j].y;
    const intersect =
      yi > py !== yj > py && px < ((xj - xi) * (py - yi)) / (yj - yi + 1e-9) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

function drawPolygon(ctx, pts) {
  ctx.beginPath();
  ctx.moveTo(pts[0].x, pts[0].y);
  for (let i = 1; i < pts.length; i += 1) {
    ctx.lineTo(pts[i].x, pts[i].y);
  }
  ctx.closePath();
}

function lerpPt(a, b, t) {
  return {
    gx: a.gx + (b.gx - a.gx) * t,
    gy: a.gy + (b.gy - a.gy) * t,
    gz: a.gz + (b.gz - a.gz) * t,
  };
}

function samplePolyline(waypoints, t) {
  if (!waypoints.length) return { gx: 0, gy: 0, gz: 0 };
  if (t <= 0) return waypoints[0];
  if (t >= 1) return waypoints[waypoints.length - 1];
  const segCount = waypoints.length - 1;
  const scaled = t * segCount;
  const idx = Math.min(segCount - 1, Math.floor(scaled));
  const localT = scaled - idx;
  return lerpPt(waypoints[idx], waypoints[idx + 1], localT);
}

function buildWaypointsForProposal(prop) {
  const bCenter = (id) => {
    const b = BLOCK_DEFS.find((x) => x.id === id);
    return { gx: b.gx + b.w / 2, gy: b.gy + b.d / 2, gz: b.h + 0.25 };
  };
  const qCenter = bCenter('quarantine');
  const p1 = bCenter('ingest');
  const p2 = bCenter('vault');
  const p3 = bCenter('shield');
  const p4 = bCenter('agent_loop');
  const p5 = bCenter('tco_ranker');
  const p6 = bCenter('output_committee');

  if (prop.discard_stage === 'shield') {
    return [
      { gx: p1.gx - 0.9, gy: p1.gy, gz: p1.gz },
      p1,
      p2,
      p3,
      { gx: p3.gx + 0.35, gy: (p3.gy + qCenter.gy) * 0.5, gz: 1.45 },
      qCenter,
    ];
  }
  if (prop.discard_stage === 'agent_loop') {
    return [
      { gx: p1.gx - 0.9, gy: p1.gy, gz: p1.gz },
      p1,
      p2,
      p3,
      p4,
      { gx: p4.gx - 0.4, gy: (p4.gy + qCenter.gy) * 0.5, gz: 1.55 },
      qCenter,
    ];
  }
  return [
    { gx: p1.gx - 0.9, gy: p1.gy, gz: p1.gz },
    p1,
    p2,
    p3,
    p4,
    p5,
    p6,
  ];
}

function hexToRgba(hex, alpha) {
  const clean = hex.replace('#', '');
  const n = parseInt(clean, 16);
  const r = (n >> 16) & 255;
  const g = (n >> 8) & 255;
  const b = n & 255;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function Architecture25DView({ theme = 'light', onOpenEvaluation, onToast }) {
  const [telemetry, setTelemetry] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedModuleId, setSelectedModuleId] = useState('agent_loop');
  const [hoveredId, setHoveredId] = useState(null);
  const [viewMode, setViewMode] = useState('replay'); // 'replay' | 'shield' | 'tool_loop'
  const [paused, setPaused] = useState(false);
  const [juryOpen, setJuryOpen] = useState(true);
  const [fps, setFps] = useState(60);
  const [replayEpoch, setReplayEpoch] = useState(0);
  const [hudMarkers, setHudMarkers] = useState([]);
  const [packetStats, setPacketStats] = useState({ active: 0, validDone: 0, quarantined: 0 });

  const containerRef = useRef(null);
  const canvasRef = useRef(null);
  const hitPolysRef = useRef([]);
  const stateRef = useRef({
    telemetry: null,
    selectedModuleId: 'agent_loop',
    hoveredId: null,
    viewMode: 'replay',
    paused: false,
    theme: 'light',
    packets: [],
    timeSec: 0,
    replayTimer: 0,
  });

  const loadTelemetry = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError('');
    try {
      const data = await fetchArchitectureLive();
      setTelemetry(data);
    } catch (err) {
      setError(err?.message || 'Error al cargar telemetría en vivo');
      if (onToast) onToast(err?.message || 'Error al cargar telemetría 2.5D', 'error');
    } finally {
      setLoading(false);
    }
  }, [onToast]);

  useEffect(() => {
    loadTelemetry();
  }, [loadTelemetry]);

  // Sincronizar refs para el loop de 60 FPS sin reiniciar requestAnimationFrame
  useEffect(() => {
    stateRef.current.telemetry = telemetry;
    stateRef.current.selectedModuleId = selectedModuleId;
    stateRef.current.hoveredId = hoveredId;
    stateRef.current.viewMode = viewMode;
    stateRef.current.paused = paused;
    stateRef.current.theme = theme;
  }, [telemetry, selectedModuleId, hoveredId, viewMode, paused, theme]);

  // Inicializar o reiniciar paquetes reales según el modo
  const initPackets = useCallback((mode, data) => {
    const latestProps = data?.latest_evaluation?.proposals || [];
    const fallbackSample = [
      {
        proposal_id: 'Propuesta_602_Krypton',
        provider_name: 'Krypton Ingeniería',
        source_format: 'png',
        status: 'valid',
        rank_position: 1,
        discard_stage: null,
      },
      {
        proposal_id: 'Propuesta_131_ReTech',
        provider_name: 'ReTech Outlet',
        source_format: 'pdf',
        status: 'discarded',
        rank_position: 9,
        discard_stage: 'shield',
      },
      {
        proposal_id: 'Propuesta_734_EliteTech',
        provider_name: 'Inversiones Elite Tech',
        source_format: 'xlsx',
        status: 'discarded',
        rank_position: 8,
        discard_stage: 'agent_loop',
      },
    ];

    let sourceProps = latestProps.length > 0 ? latestProps : fallbackSample;
    if (mode === 'shield') {
      const inj = sourceProps.filter((p) => p.discard_stage === 'shield');
      const ok = sourceProps.filter((p) => p.status === 'valid').slice(0, 2);
      sourceProps = [...inj, ...ok];
      if (!inj.length) {
        sourceProps = [fallbackSample[1], ...ok];
      }
    } else if (mode === 'tool_loop') {
      sourceProps = sourceProps.slice(0, 5);
    }

    const total = sourceProps.length;
    stateRef.current.packets = sourceProps.map((prop, idx) => ({
      id: `${prop.proposal_id}-${idx}`,
      proposal: prop,
      waypoints: buildWaypointsForProposal(prop),
      progress: -idx * (total > 6 ? 0.14 : 0.2),
      speed: mode === 'tool_loop' ? 0.11 : 0.14,
      done: false,
    }));
    stateRef.current.replayTimer = 0;
  }, []);

  useEffect(() => {
    initPackets(viewMode, telemetry);
  }, [viewMode, telemetry, replayEpoch, initPackets]);

  const handleModeSelect = (nextMode) => {
    setViewMode(nextMode);
    if (nextMode === 'shield') setSelectedModuleId('shield');
    else if (nextMode === 'tool_loop') setSelectedModuleId('agent_loop');
    else setReplayEpoch((v) => v + 1);
  };

  // Atajos de teclado: ← / → para recorrer etapas, Espacio para pausa
  useEffect(() => {
    const orderedIds = BLOCK_DEFS.filter((b) => !b.isQuarantine).map((b) => b.id);
    const onKeyDown = (e) => {
      const tag = (e.target?.tagName || '').toUpperCase();
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.key === 'ArrowRight') {
        e.preventDefault();
        setSelectedModuleId((cur) => {
          const idx = orderedIds.indexOf(cur);
          return orderedIds[(idx + 1) % orderedIds.length];
        });
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        setSelectedModuleId((cur) => {
          const idx = orderedIds.indexOf(cur);
          return orderedIds[(idx - 1 + orderedIds.length) % orderedIds.length];
        });
      } else if (e.code === 'Space') {
        e.preventDefault();
        setPaused((p) => !p);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  // Motor Canvas 2D Isométrico 60 FPS con HiDPI y ResizeObserver
  useEffect(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return undefined;

    let width = container.clientWidth || 960;
    let height = container.clientHeight || 440;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);

    const resize = () => {
      width = Math.max(320, container.clientWidth || 960);
      height = Math.max(360, container.clientHeight || 440);
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
    };
    resize();

    const ro = new ResizeObserver(resize);
    ro.observe(container);

    let rafId = 0;
    let lastTs = performance.now();
    let fpsAccum = 0;
    let fpsFrames = 0;
    let hudAccum = 0;

    const renderFrame = (now) => {
      const rawDt = (now - lastTs) / 1000;
      lastTs = now;
      const dt = Math.min(0.05, Math.max(0.001, rawDt));

      fpsAccum += rawDt;
      fpsFrames += 1;
      if (fpsAccum >= 0.5) {
        setFps(Math.min(60, Math.max(1, Math.round(fpsFrames / fpsAccum))));
        fpsAccum = 0;
        fpsFrames = 0;
      }

      const st = stateRef.current;
      const isDark = st.theme === 'dark';

      if (!st.paused) {
        st.timeSec += dt;
        const pkts = st.packets;
        let allDone = pkts.length > 0;
        for (const p of pkts) {
          if (!p.done) {
            p.progress += dt * p.speed;
            if (p.progress >= 1) {
              p.progress = 1;
              p.done = true;
            } else {
              allDone = false;
            }
          }
        }
        if (allDone && pkts.length > 0) {
          st.replayTimer += dt;
          if (st.replayTimer > 2.2) {
            // Bucle continuo fluido en presentación
            for (let i = 0; i < pkts.length; i += 1) {
              pkts[i].progress = -i * (pkts.length > 6 ? 0.14 : 0.2);
              pkts[i].done = false;
            }
            st.replayTimer = 0;
          }
        }
      }

      const ctx = canvas.getContext('2d');
      if (!ctx) {
        rafId = requestAnimationFrame(renderFrame);
        return;
      }
      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, width, height);

      // Fondo atmosférico
      const bgGrad = ctx.createLinearGradient(0, 0, width, height);
      if (isDark) {
        bgGrad.addColorStop(0, '#020617');
        bgGrad.addColorStop(0.55, '#0b1120');
        bgGrad.addColorStop(1, '#0f172a');
      } else {
        bgGrad.addColorStop(0, '#f8fafc');
        bgGrad.addColorStop(0.55, '#f1f5f9');
        bgGrad.addColorStop(1, '#e2e8f0');
      }
      ctx.fillStyle = bgGrad;
      ctx.fillRect(0, 0, width, height);

      // Parámetros dinámicos de proyección para centrar la escena en cualquier viewport
      const scale = Math.max(25, Math.min(48, width / 26.5));
      const ox = width * 0.23;
      const oy = height * 0.24;

      // Grilla isométrica de suelo
      ctx.strokeStyle = isDark ? 'rgba(148, 163, 184, 0.09)' : 'rgba(71, 85, 105, 0.10)';
      ctx.lineWidth = 1;
      for (let gx = -1; gx <= 13; gx += 1) {
        const pA = iso(gx, 0, 0, ox, oy, scale);
        const pB = iso(gx, 6.2, 0, ox, oy, scale);
        ctx.beginPath();
        ctx.moveTo(pA.x, pA.y);
        ctx.lineTo(pB.x, pB.y);
        ctx.stroke();
      }
      for (let gy = 0; gy <= 6; gy += 1) {
        const pA = iso(-1, gy, 0, ox, oy, scale);
        const pB = iso(13, gy, 0, ox, oy, scale);
        ctx.beginPath();
        ctx.moveTo(pA.x, pA.y);
        ctx.lineTo(pB.x, pB.y);
        ctx.stroke();
      }

      // Carriles principales del pipeline sobre el plano base
      const mainBlocks = BLOCK_DEFS.filter((b) => !b.isQuarantine);
      ctx.lineWidth = 3;
      for (let i = 0; i < mainBlocks.length - 1; i += 1) {
        const a = mainBlocks[i];
        const b = mainBlocks[i + 1];
        const p1 = iso(a.gx + a.w, a.gy + a.d / 2, 0.04, ox, oy, scale);
        const p2 = iso(b.gx, b.gy + b.d / 2, 0.04, ox, oy, scale);
        ctx.strokeStyle = isDark ? 'rgba(99, 102, 241, 0.55)' : 'rgba(79, 70, 229, 0.45)';
        ctx.beginPath();
        ctx.moveTo(p1.x, p1.y);
        ctx.lineTo(p2.x, p2.y);
        ctx.stroke();

        // Pulso animado viajando por el riel
        const pulseT = (st.timeSec * 0.9 + i * 0.25) % 1;
        const px = p1.x + (p2.x - p1.x) * pulseT;
        const py = p1.y + (p2.y - p1.y) * pulseT;
        ctx.fillStyle = isDark ? '#a5b4fc' : '#4f46e5';
        ctx.beginPath();
        ctx.arc(px, py, 3.2, 0, Math.PI * 2);
        ctx.fill();
      }

      // Carriles animados de desvío hacia Cuarentena (desde Módulo 3 Escudo y Módulo 4 Tool Loop)
      const qBlock = BLOCK_DEFS.find((b) => b.isQuarantine);
      const qEntry = iso(qBlock.gx + qBlock.w * 0.5, qBlock.gy, 0.04, ox, oy, scale);
      for (const srcId of ['shield', 'agent_loop']) {
        const src = BLOCK_DEFS.find((b) => b.id === srcId);
        const sExit = iso(src.gx + src.w * 0.5, src.gy + src.d, 0.04, ox, oy, scale);
        ctx.save();
        ctx.setLineDash([6, 6]);
        ctx.lineDashOffset = -st.timeSec * 28;
        ctx.lineWidth = st.viewMode === 'shield' && srcId === 'shield' ? 3.5 : 2.2;
        ctx.strokeStyle =
          srcId === 'shield'
            ? isDark
              ? 'rgba(244, 63, 94, 0.85)'
              : 'rgba(225, 29, 72, 0.8)'
            : isDark
            ? 'rgba(251, 146, 60, 0.75)'
            : 'rgba(217, 119, 6, 0.75)';
        ctx.beginPath();
        ctx.moveTo(sExit.x, sExit.y);
        ctx.lineTo(qEntry.x, qEntry.y);
        ctx.stroke();
        ctx.restore();
      }

      // Ordenar bloques por profundidad (gx + gy)
      const sortedBlocks = [...BLOCK_DEFS].sort((a, b) => a.gx + a.gy - (b.gx + b.gy));
      const newHitPolys = [];
      const markerList = [];

      for (const b of sortedBlocks) {
        const isSelected = st.selectedModuleId === b.id;
        const isHovered = st.hoveredId === b.id;
        const isModeFocus =
          (st.viewMode === 'shield' && (b.id === 'shield' || b.isQuarantine)) ||
          (st.viewMode === 'tool_loop' && b.id === 'agent_loop');

        const accent = isDark ? b.accentDark : b.accentLight;
        const lift = (isSelected ? 0.16 : 0) + (isHovered ? 0.12 : 0) + (isModeFocus ? Math.sin(st.timeSec * 4) * 0.05 + 0.08 : 0);
        const z0 = b.gz + lift;
        const z1 = z0 + b.h;

        // Sombra proyectada en el suelo
        const sh0 = iso(b.gx + 0.08, b.gy + 0.08, 0.01, ox, oy, scale);
        const sh1 = iso(b.gx + b.w + 0.08, b.gy + 0.08, 0.01, ox, oy, scale);
        const sh2 = iso(b.gx + b.w + 0.08, b.gy + b.d + 0.08, 0.01, ox, oy, scale);
        const sh3 = iso(b.gx + 0.08, b.gy + b.d + 0.08, 0.01, ox, oy, scale);
        drawPolygon(ctx, [sh0, sh1, sh2, sh3]);
        ctx.fillStyle = isDark ? 'rgba(0, 0, 0, 0.45)' : 'rgba(15, 23, 42, 0.12)';
        ctx.fill();

        // 8 vértices del prisma
        const b00 = iso(b.gx, b.gy, z0, ox, oy, scale);
        const b10 = iso(b.gx + b.w, b.gy, z0, ox, oy, scale);
        const b11 = iso(b.gx + b.w, b.gy + b.d, z0, ox, oy, scale);
        const b01 = iso(b.gx, b.gy + b.d, z0, ox, oy, scale);

        const t00 = iso(b.gx, b.gy, z1, ox, oy, scale);
        const t10 = iso(b.gx + b.w, b.gy, z1, ox, oy, scale);
        const t11 = iso(b.gx + b.w, b.gy + b.d, z1, ox, oy, scale);
        const t01 = iso(b.gx, b.gy + b.d, z1, ox, oy, scale);

        // Cara izquierda (y = gy + d)
        const leftFace = [t01, t11, b11, b01];
        drawPolygon(ctx, leftFace);
        ctx.fillStyle = hexToRgba(accent, isDark ? (isSelected ? 0.34 : 0.22) : (isSelected ? 0.30 : 0.20));
        ctx.fill();
        ctx.strokeStyle = hexToRgba(accent, isSelected || isHovered ? 0.95 : 0.65);
        ctx.lineWidth = isSelected ? 2.2 : 1.2;
        ctx.stroke();

        // Cara derecha (x = gx + w)
        const rightFace = [t10, t11, b11, b10];
        drawPolygon(ctx, rightFace);
        ctx.fillStyle = hexToRgba(accent, isDark ? (isSelected ? 0.24 : 0.15) : (isSelected ? 0.22 : 0.14));
        ctx.fill();
        ctx.stroke();

        // Cara superior (z = z1)
        const topFace = [t00, t10, t11, t01];
        drawPolygon(ctx, topFace);
        ctx.fillStyle = hexToRgba(accent, isDark ? (isSelected ? 0.46 : 0.30) : (isSelected ? 0.40 : 0.26));
        ctx.fill();
        ctx.strokeStyle = isSelected
          ? isDark
            ? '#ffffff'
            : '#0f172a'
          : hexToRgba(accent, 0.85);
        ctx.lineWidth = isSelected ? 2.4 : 1.4;
        ctx.stroke();

        // Texto isométrico sobre bloque
        const topCenter = iso(b.gx + b.w * 0.5, b.gy + b.d * 0.5, z1 + 0.05, ox, oy, scale);
        ctx.textAlign = 'center';
        ctx.font = `700 ${Math.max(10, Math.round(scale * 0.3))}px Inter, system-ui, sans-serif`;
        ctx.fillStyle = isDark ? '#f8fafc' : '#0f172a';
        ctx.fillText(b.shortTitle, topCenter.x, topCenter.y - 6);
        ctx.font = `600 ${Math.max(9, Math.round(scale * 0.24))}px ui-monospace, monospace`;
        ctx.fillStyle = isDark ? '#cbd5e1' : '#334155';
        ctx.fillText(b.subtitle, topCenter.x, topCenter.y + 8);

        // Anillo orbital animado de Tool Calling sobre Bloque 4
        if (b.hasOrbit) {
          const cx = b.gx + b.w * 0.5;
          const cy = b.gy + b.d * 0.5;
          const cz = z1 + 0.48;
          const rX = st.viewMode === 'tool_loop' ? 1.45 : 1.18;
          const rY = st.viewMode === 'tool_loop' ? 1.15 : 0.95;
          const orbitSpeed = st.viewMode === 'tool_loop' ? 1.7 : 0.95;

          ctx.beginPath();
          for (let a = 0; a <= 48; a += 1) {
            const ang = (a / 48) * Math.PI * 2;
            const op = iso(cx + Math.cos(ang) * rX, cy + Math.sin(ang) * rY, cz, ox, oy, scale);
            if (a === 0) ctx.moveTo(op.x, op.y);
            else ctx.lineTo(op.x, op.y);
          }
          ctx.closePath();
          ctx.strokeStyle = isDark ? 'rgba(129, 140, 248, 0.7)' : 'rgba(79, 70, 229, 0.65)';
          ctx.lineWidth = st.viewMode === 'tool_loop' ? 2.4 : 1.6;
          ctx.stroke();

          ORBIT_TOOLS.forEach((tool, tidx) => {
            const ang = st.timeSec * orbitSpeed + (tidx * Math.PI * 2) / ORBIT_TOOLS.length;
            const sat = iso(cx + Math.cos(ang) * rX, cy + Math.sin(ang) * rY, cz, ox, oy, scale);
            const tCol = isDark ? tool.colorDark : tool.colorLight;
            ctx.fillStyle = tCol;
            ctx.beginPath();
            ctx.arc(sat.x, sat.y, st.viewMode === 'tool_loop' ? 6 : 4.6, 0, Math.PI * 2);
            ctx.fill();
            ctx.strokeStyle = isDark ? '#020617' : '#ffffff';
            ctx.lineWidth = 1.5;
            ctx.stroke();

            // Etiqueta satélite
            ctx.font = '700 10px ui-monospace, monospace';
            ctx.fillStyle = isDark ? '#e2e8f0' : '#0f172a';
            ctx.fillText(tool.label, sat.x, sat.y - 9);
          });
        }

        newHitPolys.push({
          id: b.id,
          polys: [topFace, leftFace, rightFace],
        });

        markerList.push({
          id: b.id,
          step: b.step,
          isQuarantine: Boolean(b.isQuarantine),
          x: topCenter.x,
          y: topCenter.y - scale * 0.65,
          isSelected,
        });
      }

      hitPolysRef.current = newHitPolys;

      // Renderizar paquetes reales animados viajando por el pipeline 2.5D
      let activeCount = 0;
      let validDoneCount = 0;
      let quarantinedCount = 0;

      for (const pkt of st.packets) {
        if (pkt.progress < 0) continue;
        if (pkt.done) {
          if (pkt.proposal.status === 'valid') validDoneCount += 1;
          else quarantinedCount += 1;
        } else {
          activeCount += 1;
        }

        const pos = samplePolyline(pkt.waypoints, pkt.progress);
        const bob = pkt.done ? 0 : Math.sin(st.timeSec * 6 + pkt.waypoints.length) * 0.08;
        const screenPt = iso(pos.gx, pos.gy, pos.gz + bob, ox, oy, scale);

        const isDiscard = pkt.proposal.status !== 'valid';
        const isShieldDiscard = pkt.proposal.discard_stage === 'shield';
        const pktColor = isShieldDiscard
          ? '#f43f5e'
          : isDiscard
          ? '#f59e0b'
          : '#10b981';

        // Cubo isométrico compacto para la propuesta real
        const r = Math.max(7, scale * 0.22);
        const top = [
          { x: screenPt.x, y: screenPt.y - r * 1.1 },
          { x: screenPt.x + r, y: screenPt.y - r * 0.55 },
          { x: screenPt.x, y: screenPt.y },
          { x: screenPt.x - r, y: screenPt.y - r * 0.55 },
        ];
        const left = [
          { x: screenPt.x - r, y: screenPt.y - r * 0.55 },
          { x: screenPt.x, y: screenPt.y },
          { x: screenPt.x, y: screenPt.y + r * 0.9 },
          { x: screenPt.x - r, y: screenPt.y + r * 0.35 },
        ];
        const right = [
          { x: screenPt.x, y: screenPt.y },
          { x: screenPt.x + r, y: screenPt.y - r * 0.55 },
          { x: screenPt.x + r, y: screenPt.y + r * 0.35 },
          { x: screenPt.x, y: screenPt.y + r * 0.9 },
        ];

        drawPolygon(ctx, left);
        ctx.fillStyle = hexToRgba(pktColor, 0.85);
        ctx.fill();
        drawPolygon(ctx, right);
        ctx.fillStyle = hexToRgba(pktColor, 0.65);
        ctx.fill();
        drawPolygon(ctx, top);
        ctx.fillStyle = pktColor;
        ctx.fill();
        ctx.strokeStyle = isDark ? '#ffffff' : '#0f172a';
        ctx.lineWidth = 1;
        ctx.stroke();

        // Etiqueta compacta del proveedor/ranking
        const labelTxt =
          pkt.done && pkt.proposal.status === 'valid' && pkt.proposal.rank_position
            ? `#${pkt.proposal.rank_position} ${cleanText(pkt.proposal.provider_name).slice(0, 12)}`
            : cleanText(pkt.proposal.provider_name).slice(0, 13);
        ctx.font = '700 9.5px Inter, system-ui, sans-serif';
        ctx.textAlign = 'center';
        ctx.fillStyle = isDark ? '#f8fafc' : '#0f172a';
        ctx.fillText(labelTxt, screenPt.x, screenPt.y - r * 1.35);
      }

      ctx.restore();

      hudAccum += rawDt;
      if (hudAccum >= 0.12) {
        hudAccum = 0;
        setHudMarkers(markerList);
        setPacketStats({
          active: activeCount,
          validDone: validDoneCount,
          quarantined: quarantinedCount,
        });
      }

      rafId = requestAnimationFrame(renderFrame);
    };

    rafId = requestAnimationFrame(renderFrame);
    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
    };
  }, []);

  const pickBlockAtEvent = (e) => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;
    const list = hitPolysRef.current;
    for (let i = list.length - 1; i >= 0; i -= 1) {
      const item = list[i];
      if (item.polys.some((poly) => pointInPoly(px, py, poly))) {
        return item.id;
      }
    }
    return null;
  };

  const handleCanvasMove = (e) => {
    const hit = pickBlockAtEvent(e);
    setHoveredId(hit);
  };

  const handleCanvasClick = (e) => {
    const hit = pickBlockAtEvent(e);
    if (!hit) return;
    if (hit === 'quarantine') {
      setSelectedModuleId('shield');
    } else {
      setSelectedModuleId(hit);
    }
  };

  const modules = useMemo(() => telemetry?.modules || [], [telemetry]);
  const selectedModule = useMemo(
    () => modules.find((m) => m.id === selectedModuleId) || modules[0] || null,
    [modules, selectedModuleId]
  );

  const metrics = telemetry?.metrics || {};
  const runtime = telemetry?.runtime || {};
  const latestEval = telemetry?.latest_evaluation || null;
  const recentWebQueries = runtime.web_search?.recent_queries || [];
  const latestInjections = telemetry?.latest_injections || [];

  const stepModule = (delta) => {
    if (!modules.length) return;
    const idx = modules.findIndex((m) => m.id === selectedModuleId);
    const next = (idx + delta + modules.length) % modules.length;
    setSelectedModuleId(modules[next].id);
  };

  if (loading && !telemetry) {
    return (
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 space-y-4">
        <div className="h-7 w-72 rounded bg-slate-200 dark:bg-slate-800 animate-pulse" />
        <div className="h-[420px] w-full rounded-xl bg-slate-100 dark:bg-slate-800/70 animate-pulse" />
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Cabecera + Modos de Visualización en 1 Clic */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-4 sm:p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-bold bg-indigo-50 text-indigo-800 border border-indigo-200 dark:bg-indigo-500/20 dark:text-indigo-200 dark:border-indigo-500/30">
              <Layers className="w-3.5 h-3.5" />
              Arquitectura Real 2.5D
            </span>
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30">
              <Lock className="w-3 h-3" />
              {runtime.encryption_at_rest || 'AES-256-GCM'} · {runtime.transport_security || 'TLS 1.3'}
            </span>
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-mono font-semibold bg-slate-100 text-slate-700 border border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700">
              BCV Bs. {Number(runtime.bcv_rate_usd_ves || 50).toFixed(2)}/USD
            </span>
          </div>
          <h1 className="text-lg sm:text-xl font-extrabold text-slate-900 dark:text-white">
            Motor Agéntico en Vivo: Del Archivo Multimodal al Acta Sellada
          </h1>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Haz clic en cualquier bloque 3D o usa <kbd className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-mono">←</kbd>{' '}
            <kbd className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-mono">→</kbd> y{' '}
            <kbd className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 font-mono">Espacio</kbd> para inspeccionar el código real.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => handleModeSelect('replay')}
            className={`h-9 px-3 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 border transition ${
              viewMode === 'replay'
                ? 'bg-indigo-600 text-white border-indigo-600 shadow-sm'
                : 'bg-white hover:bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 dark:border-slate-700'
            }`}
          >
            <Zap className="w-3.5 h-3.5" />
            <span>⚡ Reproducir Último Lote Real</span>
          </button>

          <button
            type="button"
            onClick={() => handleModeSelect('shield')}
            className={`h-9 px-3 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 border transition ${
              viewMode === 'shield'
                ? 'bg-rose-600 text-white border-rose-600 shadow-sm'
                : 'bg-white hover:bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 dark:border-slate-700'
            }`}
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            <span>🚨 Foco: Defensa Anti-Injection</span>
          </button>

          <button
            type="button"
            onClick={() => handleModeSelect('tool_loop')}
            className={`h-9 px-3 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 border transition ${
              viewMode === 'tool_loop'
                ? 'bg-sky-600 text-white border-sky-600 shadow-sm'
                : 'bg-white hover:bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-200 dark:border-slate-700'
            }`}
          >
            <Globe className="w-3.5 h-3.5" />
            <span>🌐 Foco: Tool Loop + Mercado Web</span>
          </button>

          <button
            type="button"
            onClick={() => setPaused((p) => !p)}
            title="Pausar / Reanudar (Espacio)"
            className="h-9 px-2.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 text-xs font-semibold inline-flex items-center gap-1"
          >
            {paused ? <Play className="w-3.5 h-3.5" /> : <Pause className="w-3.5 h-3.5" />}
            <span className="hidden sm:inline">{paused ? 'Reanudar' : 'Pausar'}</span>
          </button>

          <button
            type="button"
            onClick={() => setReplayEpoch((v) => v + 1)}
            title="Reiniciar animación del lote"
            className="h-9 px-2.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 text-xs font-semibold inline-flex items-center gap-1"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>

          <button
            type="button"
            onClick={() => loadTelemetry(true)}
            title="Actualizar telemetría desde backend"
            className="h-9 px-2.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 text-xs font-semibold inline-flex items-center gap-1"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl p-3.5 bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-800 dark:text-rose-200 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Escena Canvas 2.5D + SVG HUD Overlay */}
      <div
        ref={containerRef}
        className="relative w-full h-[430px] sm:h-[460px] rounded-2xl overflow-hidden border border-slate-200 dark:border-slate-800 shadow-lg select-none"
      >
        <canvas
          ref={canvasRef}
          onMouseMove={handleCanvasMove}
          onMouseLeave={() => setHoveredId(null)}
          onClick={handleCanvasClick}
          style={{ cursor: hoveredId ? 'pointer' : 'default' }}
          className="block w-full h-full"
        />

        {/* SVG HUD Overlay */}
        <svg
          className="pointer-events-none absolute inset-0 w-full h-full"
          aria-hidden="true"
        >
          {hudMarkers.map((m) => {
            if (m.isQuarantine) {
              return (
                <g key={m.id} transform={`translate(${m.x}, ${m.y})`}>
                  <rect
                    x="-54"
                    y="-12"
                    width="108"
                    height="20"
                    rx="10"
                    fill={theme === 'dark' ? 'rgba(136,19,55,0.88)' : 'rgba(255,228,230,0.94)'}
                    stroke={theme === 'dark' ? '#fb7185' : '#e11d48'}
                    strokeWidth="1"
                  />
                  <text
                    x="0"
                    y="1.5"
                    textAnchor="middle"
                    fontSize="10"
                    fontWeight="700"
                    fill={theme === 'dark' ? '#ffe4e6' : '#881337'}
                  >
                    {`Descartadas: ${packetStats.quarantined}`}
                  </text>
                </g>
              );
            }
            return (
              <g key={m.id} transform={`translate(${m.x}, ${m.y})`}>
                <circle
                  cx="0"
                  cy="0"
                  r={m.isSelected ? 11 : 9}
                  fill={
                    m.isSelected
                      ? '#4f46e5'
                      : theme === 'dark'
                      ? 'rgba(15,23,42,0.88)'
                      : 'rgba(255,255,255,0.94)'
                  }
                  stroke={theme === 'dark' ? '#818cf8' : '#4f46e5'}
                  strokeWidth={m.isSelected ? 2 : 1.2}
                />
                <text
                  x="0"
                  y="3.5"
                  textAnchor="middle"
                  fontSize="10"
                  fontWeight="800"
                  fill={m.isSelected ? '#ffffff' : theme === 'dark' ? '#e2e8f0' : '#1e293b'}
                >
                  {m.step}
                </text>
              </g>
            );
          })}
        </svg>

        {/* HUD Superior Izquierdo: Estado Runtime Real */}
        <div className="pointer-events-none absolute top-3 left-3 flex flex-wrap items-center gap-2">
          <div className="px-3 py-1.5 rounded-xl bg-white/90 dark:bg-slate-900/90 backdrop-blur-md border border-slate-200 dark:border-slate-700 text-xs shadow-sm flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="font-bold text-slate-900 dark:text-white">
              {runtime.llm_provider || 'OpenRouter'}
            </span>
            <span className="text-slate-500 dark:text-slate-400 font-mono hidden sm:inline">
              · {runtime.models?.reasoning || 'deepseek-v4.1-flash'}
            </span>
          </div>

          <div className="px-2.5 py-1.5 rounded-xl bg-white/90 dark:bg-slate-900/90 backdrop-blur-md border border-slate-200 dark:border-slate-700 text-xs font-mono font-bold text-indigo-700 dark:text-indigo-300 shadow-sm">
            {fps} FPS
          </div>
        </div>

        {/* HUD Superior Derecho: Métricas en Vivo */}
        <div className="pointer-events-none absolute top-3 right-3 hidden md:flex items-center gap-2">
          <div className="px-3 py-1.5 rounded-xl bg-white/90 dark:bg-slate-900/90 backdrop-blur-md border border-slate-200 dark:border-slate-700 text-xs shadow-sm flex items-center gap-3 tabular-nums">
            <span className="text-slate-700 dark:text-slate-300">
              Proyectos: <strong className="text-slate-900 dark:text-white">{metrics.total_projects ?? 0}</strong>
            </span>
            <span className="text-emerald-700 dark:text-emerald-300">
              Válidas: <strong>{metrics.valid_count ?? 0}</strong>
            </span>
            <span className="text-rose-700 dark:text-rose-300">
              Inyecciones bloqueadas: <strong>{metrics.injections_blocked ?? 0}</strong>
            </span>
            <span className="text-sky-700 dark:text-sky-300">
              Web: <strong>{runtime.web_search?.mode || 'web_live'}</strong>
            </span>
          </div>
        </div>

        {/* HUD Inferior: Selector Rápido de Etapas + Estado del Lote */}
        <div className="absolute bottom-3 left-3 right-3 flex flex-wrap items-center justify-between gap-2 pointer-events-auto">
          <div className="flex flex-wrap items-center gap-1 bg-white/90 dark:bg-slate-900/90 backdrop-blur-md border border-slate-200 dark:border-slate-700 rounded-xl p-1 shadow-sm">
            <button
              type="button"
              onClick={() => stepModule(-1)}
              aria-label="Módulo anterior"
              className="p-1.5 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            {modules.map((m) => {
              const active = m.id === selectedModuleId;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setSelectedModuleId(m.id)}
                  className={`px-2.5 py-1 rounded-lg text-xs font-bold transition ${
                    active
                      ? 'bg-indigo-600 text-white shadow-sm'
                      : 'text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
                  }`}
                >
                  {m.step}. {m.short_label}
                </button>
              );
            })}
            <button
              type="button"
              onClick={() => stepModule(1)}
              aria-label="Módulo siguiente"
              className="p-1.5 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>

          <div className="px-3 py-1.5 rounded-xl bg-white/90 dark:bg-slate-900/90 backdrop-blur-md border border-slate-200 dark:border-slate-700 text-xs font-mono tabular-nums text-slate-800 dark:text-slate-200 shadow-sm">
            En flujo: <strong>{packetStats.active}</strong> · Válidas:{' '}
            <strong className="text-emerald-700 dark:text-emerald-300">{packetStats.validDone}</strong> · Cuarentena:{' '}
            <strong className="text-rose-700 dark:text-rose-300">{packetStats.quarantined}</strong>
          </div>
        </div>
      </div>

      {/* Panel Inspector Inferior: Código Real + Métricas + Guion para el Jurado + Datos del Modo Activo */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Columna Izquierda: Módulo Seleccionado */}
        <section className="lg:col-span-7 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-4 shadow-sm">
          {selectedModule ? (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 dark:border-slate-800 pb-3">
                <div>
                  <span className="text-xs font-bold uppercase tracking-wider text-indigo-600 dark:text-indigo-400">
                    Módulo {selectedModule.step} de {modules.length}
                  </span>
                  <h2 className="text-lg font-extrabold text-slate-900 dark:text-white">
                    {selectedModule.title}
                  </h2>
                </div>
                <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-800 border border-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700">
                  {selectedModule.badge}
                </span>
              </div>

              <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
                {selectedModule.tech_summary}
              </p>

              {/* Archivos Reales del Repositorio */}
              <div className="space-y-1.5">
                <div className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
                  <FileCode2 className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />
                  Archivos Fuente Reales en el Repositorio
                </div>
                <div className="flex flex-wrap gap-2">
                  {(selectedModule.files || []).map((f) => (
                    <span
                      key={f.path}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 font-mono text-xs text-slate-800 dark:text-slate-200"
                    >
                      <span>{f.path}</span>
                      {f.loc > 0 && (
                        <span className="text-[11px] text-slate-500 dark:text-slate-400">
                          ({f.loc} LOC)
                        </span>
                      )}
                    </span>
                  ))}
                </div>
              </div>

              {/* KPIs Reales en Vivo */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                {(selectedModule.live_kpis || []).map((kpi) => (
                  <div
                    key={kpi.label}
                    className="rounded-xl p-3 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800"
                  >
                    <div className="text-xs text-slate-500 dark:text-slate-400">{kpi.label}</div>
                    <div className="text-sm font-extrabold font-mono text-slate-900 dark:text-white mt-0.5 truncate">
                      {kpi.value}
                    </div>
                  </div>
                ))}
              </div>

              {/* Bloque Desplegable: Guion para el Jurado */}
              <div className="rounded-xl border border-indigo-200 dark:border-indigo-500/30 bg-indigo-50/70 dark:bg-indigo-950/30 overflow-hidden">
                <button
                  type="button"
                  onClick={() => setJuryOpen((v) => !v)}
                  aria-expanded={juryOpen}
                  className="w-full px-4 py-2.5 flex items-center justify-between text-xs font-bold text-indigo-900 dark:text-indigo-200"
                >
                  <span className="inline-flex items-center gap-2">
                    <Mic className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />
                    🎙️ Guion para el Jurado (con métricas reales en vivo)
                  </span>
                  {juryOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                </button>
                {juryOpen && (
                  <div className="px-4 pb-3.5 text-xs sm:text-sm text-indigo-950 dark:text-indigo-100 leading-relaxed border-t border-indigo-200/70 dark:border-indigo-500/20 pt-2.5">
                    “{selectedModule.jury_script}”
                  </div>
                )}
              </div>
            </>
          ) : null}
        </section>

        {/* Columna Derecha: Panel Contextual del Modo Activo */}
        <section className="lg:col-span-5 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-4 shadow-sm">
          {viewMode === 'shield' ? (
            <>
              <div className="flex items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800 pb-3">
                <div className="flex items-center gap-2 text-rose-700 dark:text-rose-300 font-extrabold text-sm">
                  <ShieldAlert className="w-4 h-4" />
                  <span>Defensa Anti-Injection Real</span>
                </div>
                <span className="px-2 py-0.5 rounded-full text-xs font-bold bg-rose-50 text-rose-800 border border-rose-200 dark:bg-rose-950/60 dark:text-rose-200 dark:border-rose-800">
                  {metrics.injections_blocked ?? 0} bloqueado(s)
                </span>
              </div>
              {latestInjections.length === 0 ? (
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  En el último lote no se registraron intentos de Prompt Injection; el escudo verificó todas las capas PDF/Excel/OCR limpiamente.
                </p>
              ) : (
                <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
                  {latestInjections.map((inj) => (
                    <div
                      key={inj.proposal_id}
                      className="rounded-xl p-3 bg-rose-50 dark:bg-rose-950/35 border border-rose-200 dark:border-rose-800 space-y-1.5 text-xs"
                    >
                      <div className="font-bold text-rose-900 dark:text-rose-100">
                        {cleanText(inj.provider_name, inj.proposal_id)} ({inj.filename})
                      </div>
                      {(inj.findings || []).map((f, i) => (
                        <div key={i} className="font-mono text-[11px] bg-white dark:bg-slate-950 p-2 rounded border border-rose-200 dark:border-rose-900 text-rose-900 dark:text-rose-200 break-words">
                          [{f.source} · {f.location}] {cleanText(f.snippet || f.reason)}
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : viewMode === 'tool_loop' ? (
            <>
              <div className="flex items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800 pb-3">
                <div className="flex items-center gap-2 text-sky-700 dark:text-sky-300 font-extrabold text-sm">
                  <Cpu className="w-4 h-4" />
                  <span>Tool Loop + Mercado Web HTTPS</span>
                </div>
                <span className="px-2 py-0.5 rounded-full text-xs font-bold bg-sky-50 text-sky-800 border border-sky-200 dark:bg-sky-500/20 dark:text-sky-200 dark:border-sky-500/30">
                  {runtime.web_search?.cached_entries ?? 0} en caché AES-256
                </span>
              </div>
              {recentWebQueries.length === 0 ? (
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  Ejecuta una evaluación con búsqueda web en vivo para ver precios referenciales y URLs HTTPS aquí.
                </p>
              ) : (
                <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
                  {recentWebQueries.map((q, idx) => (
                    <div
                      key={idx}
                      className="rounded-xl p-3 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 space-y-1 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-slate-900 dark:text-white truncate">
                          {cleanText(q.component_label, q.query)}
                        </span>
                        <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-indigo-50 text-indigo-800 dark:bg-indigo-500/20 dark:text-indigo-200 shrink-0">
                          {q.source_mode}
                        </span>
                      </div>
                      <div className="font-mono text-slate-700 dark:text-slate-300 tabular-nums">
                        {q.proposed_unit_price_usd != null && (
                          <span>Ofertado {formatUsd(q.proposed_unit_price_usd)} · </span>
                        )}
                        Ref. {q.market_reference_usd != null ? formatUsd(q.market_reference_usd) : 'N/D'}
                        {q.brecha_pct != null && (
                          <span className="ml-1 font-bold">
                            ({Number(q.brecha_pct) >= 0 ? `+${Number(q.brecha_pct).toFixed(1)}%` : `${Number(q.brecha_pct).toFixed(1)}%`})
                          </span>
                        )}
                      </div>
                      {(q.sources || []).slice(0, 2).map((s, si) => (
                        <a
                          key={si}
                          href={s.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[11px] text-indigo-700 dark:text-indigo-300 hover:underline mr-2"
                        >
                          <ExternalLink className="w-3 h-3" />
                          <span className="truncate max-w-[210px]">{cleanText(s.title, s.url)}</span>
                        </a>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : (
            <>
              <div className="flex items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800 pb-3">
                <div className="flex items-center gap-2 text-indigo-700 dark:text-indigo-300 font-extrabold text-sm">
                  <Activity className="w-4 h-4" />
                  <span>Último Lote Real Evaluado</span>
                </div>
                {latestEval?.evaluation_id && onOpenEvaluation && (
                  <button
                    type="button"
                    onClick={() => onOpenEvaluation(latestEval.evaluation_id)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-800 dark:bg-indigo-500/20 dark:hover:bg-indigo-500/30 dark:text-indigo-200 text-xs font-bold transition"
                  >
                    <FolderOpen className="w-3.5 h-3.5" />
                    <span>Abrir Dictamen</span>
                  </button>
                )}
              </div>

              {latestEval ? (
                <div className="space-y-3">
                  <div className="text-xs text-slate-600 dark:text-slate-400 flex flex-wrap gap-x-3 gap-y-1">
                    <span>
                      <strong className="text-slate-900 dark:text-white">{cleanText(latestEval.project_name)}</strong>
                    </span>
                    <span>
                      Válidas: <strong className="text-emerald-700 dark:text-emerald-300">{latestEval.valid_count}</strong>
                    </span>
                    <span>
                      Descartadas: <strong className="text-rose-700 dark:text-rose-300">{latestEval.discarded_count}</strong>
                    </span>
                    {latestEval.duration_seconds != null && (
                      <span>Tiempo: <strong>{latestEval.duration_seconds}s</strong></span>
                    )}
                  </div>
                  <div className="space-y-1.5 max-h-60 overflow-y-auto pr-1">
                    {(latestEval.proposals || []).map((p) => (
                      <div
                        key={p.proposal_id}
                        className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs"
                      >
                        <div className="min-w-0">
                          <div className="font-semibold text-slate-900 dark:text-white truncate">
                            #{p.rank_position} {cleanText(p.provider_name, p.proposal_id)}
                          </div>
                          <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                            {p.status === 'valid'
                              ? `TCO ${formatUsd(p.tco_usd)} · Score ${Number(p.overall_score || 0).toFixed(1)}`
                              : cleanText(p.discard_summary, 'Descartada')}
                          </div>
                        </div>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[11px] font-bold shrink-0 ${
                            p.status === 'valid'
                              ? 'bg-emerald-50 text-emerald-800 border border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-200 dark:border-emerald-500/30'
                              : p.discard_stage === 'shield'
                              ? 'bg-rose-50 text-rose-800 border border-rose-200 dark:bg-rose-950/60 dark:text-rose-200 dark:border-rose-800'
                              : 'bg-amber-50 text-amber-800 border border-amber-200 dark:bg-amber-950/50 dark:text-amber-200 dark:border-amber-800'
                          }`}
                        >
                          {p.status === 'valid'
                            ? 'Válida'
                            : p.discard_stage === 'shield'
                            ? 'Escudo M3'
                            : 'Auditoría M4'}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="rounded-xl p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 text-xs text-slate-600 dark:text-slate-400 flex items-start gap-2">
                  <Sparkles className="w-4 h-4 text-indigo-500 shrink-0 mt-0.5" />
                  <span>
                    Aún no hay evaluaciones completadas en esta sesión; se muestra el flujo estándar mientras ejecutas tu primer lote.
                  </span>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}
