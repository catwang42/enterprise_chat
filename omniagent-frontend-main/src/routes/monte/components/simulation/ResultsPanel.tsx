import { useState, useRef, useCallback } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  BarChart as TornadoChart,
} from 'recharts';
import {
  Download,
  ChevronDown,
  FileText,
  FileJson,
  Printer,
} from 'lucide-react';
import { useSimulationStore } from '../../store/simulationStore';
import { useGraphStore } from '../../store/graphStore';
import { useTheme } from '../../../../context/ThemeContext';
import type { SimulationResults } from '../../types/graph';

function downloadBlob(content: string, filename: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function exportCSV(results: SimulationResults, graphName: string) {
  const lines: string[] = [];

  lines.push(`Monte — ${graphName}`);
  lines.push(`Iterations,${results.n_iterations}`);
  lines.push(`Run time (s),${results.elapsed_seconds.toFixed(3)}`);
  lines.push(`Exported,${new Date().toLocaleString()}`);
  lines.push('');
  lines.push('Variable,Mean,Std Dev,Min,P10,P25,P50,P75,P90,Max');
  Object.values(results.nodes).forEach((nr) => {
    lines.push(
      [
        nr.label,
        nr.mean,
        nr.std,
        nr.min,
        nr.p10,
        nr.p25,
        nr.p50,
        nr.p75,
        nr.p90,
        nr.max,
      ]
        .map((v) => (typeof v === 'number' ? v.toFixed(4) : v))
        .join(','),
    );
  });

  if (Object.keys(results.sensitivity).length > 0) {
    lines.push('');
    lines.push('Sensitivity Analysis (Spearman ρ)');
    Object.entries(results.sensitivity).forEach(([outputId, corrs]) => {
      const outputLabel = results.nodes[outputId]?.label ?? outputId;
      lines.push(`Output: ${outputLabel}`);
      lines.push('Driver,Correlation (ρ)');
      Object.entries(corrs)
        .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
        .forEach(([inputId, rho]) => {
          const label = results.nodes[inputId]?.label ?? inputId;
          lines.push(`${label},${rho.toFixed(4)}`);
        });
    });
  }

  const name = graphName.replace(/[^a-z0-9]/gi, '_').toLowerCase();
  downloadBlob(lines.join('\n'), `monte_${name}_results.csv`, 'text/csv');
}

function exportJSON(
  results: SimulationResults,
  graphName: string,
  nodes: unknown[],
  edges: unknown[],
) {
  const payload = {
    product: 'Monte',
    graph_name: graphName,
    exported_at: new Date().toISOString(),
    simulation: {
      n_iterations: results.n_iterations,
      elapsed_seconds: results.elapsed_seconds,
    },
    graph: { nodes, edges },
    results: results.nodes,
    sensitivity: results.sensitivity,
  };
  const name = graphName.replace(/[^a-z0-9]/gi, '_').toLowerCase();
  downloadBlob(
    JSON.stringify(payload, null, 2),
    `monte_${name}_results.json`,
    'application/json',
  );
}

interface PrintableNode {
  id: string;
  position: { x: number; y: number };
  data: {
    label: string;
    type: string;
    distribution?: { name: string; [k: string]: string | number };
    formula?: string;
  };
}

interface PrintableResults {
  graphName: string;
  results: SimulationResults;
  outputNodeIds: string[];
  graphNodes: PrintableNode[];
  graphEdges: { source: string; target: string }[];
  nodeTargetMap: Record<string, number>;
}

function buildHistogramSvg(
  bins: { x: number; y: number }[],
  width: number,
  height: number,
  targetValue?: number,
): string {
  if (bins.length === 0) return '';
  const maxY = Math.max(...bins.map((b) => b.y));
  if (maxY === 0) return '';
  const barW = Math.max(1, (width - 40) / bins.length - 1);
  const scaleY = (height - 30) / maxY;
  const bars = bins
    .map((b, i) => {
      const x = 20 + i * (barW + 1);
      const h = b.y * scaleY;
      return `<rect x="${x}" y="${height - 20 - h}" width="${barW}" height="${h}" fill="#3b82f6" rx="1"/>`;
    })
    .join('');
  const step = Math.max(1, Math.floor(bins.length / 5));
  const labels = bins
    .filter((_, i) => i % step === 0)
    .map((b, idx) => {
      const x = 20 + idx * step * (barW + 1) + barW / 2;
      return `<text x="${x}" y="${height - 4}" text-anchor="middle" font-size="9" fill="#9ca3af">${b.x.toFixed(1)}</text>`;
    })
    .join('');

  let targetLine = '';
  if (targetValue !== undefined && bins.length > 0) {
    const minX = bins[0].x;
    const maxX = bins[bins.length - 1].x;
    if (targetValue >= minX && targetValue <= maxX) {
      const frac = (targetValue - minX) / (maxX - minX);
      const tx = 20 + frac * (bins.length * (barW + 1));
      targetLine = `<line x1="${tx}" y1="${height - 20}" x2="${tx}" y2="0" stroke="#ef4444" stroke-width="1.5" stroke-dasharray="4 2"/>`;
    }
  }

  return `<svg width="${width}" height="${height}" xmlns="http://www.w3.org/2000/svg">${bars}${targetLine}${labels}</svg>`;
}

function buildTornadoSvg(
  data: { name: string; rho: number }[],
  width: number,
): string {
  if (data.length === 0) return '';
  const barH = 22;
  const gap = 4;
  const leftMargin = 120;
  const rightPad = 20;
  const height = data.length * (barH + gap) + 10;
  const maxRho = Math.max(...data.map((d) => Math.abs(d.rho)), 0.01);
  const barArea = width - leftMargin - rightPad;
  const bars = data
    .map((d, i) => {
      const y = 5 + i * (barH + gap);
      const w = (Math.abs(d.rho) / maxRho) * barArea;
      return `<text x="${leftMargin - 6}" y="${y + barH / 2 + 4}" text-anchor="end" font-size="11" fill="#374151">${d.name}</text>
<rect x="${leftMargin}" y="${y}" width="${w}" height="${barH}" fill="#f97316" rx="2"/>
<text x="${leftMargin + w + 4}" y="${y + barH / 2 + 4}" font-size="10" fill="#6b7280">${Math.abs(d.rho).toFixed(3)}</text>`;
    })
    .join('');
  return `<svg width="${width}" height="${height}" xmlns="http://www.w3.org/2000/svg">${bars}</svg>`;
}

const DAG_STYLE: Record<
  string,
  {
    bg: string;
    border: string;
    badgeBg: string;
    badgeText: string;
    label: string;
  }
> = {
  distribution: {
    bg: '#dbeafe',
    border: '#60a5fa',
    badgeBg: '#bfdbfe',
    badgeText: '#1e40af',
    label: '~ Distribution',
  },
  formula: {
    bg: '#dcfce7',
    border: '#4ade80',
    badgeBg: '#bbf7d0',
    badgeText: '#166534',
    label: 'ƒ Formula',
  },
  output: {
    bg: '#ffedd5',
    border: '#fb923c',
    badgeBg: '#fed7aa',
    badgeText: '#9a3412',
    label: '★ Output KPI',
  },
  data_source: {
    bg: '#f3e8ff',
    border: '#c084fc',
    badgeBg: '#e9d5ff',
    badgeText: '#6b21a8',
    label: '⛁ Data Source',
  },
};

const FONT = "-apple-system,BlinkMacSystemFont,'Inter',sans-serif";

function esc(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function buildDagSvgFromData(
  graphNodes: PrintableNode[],
  graphEdges: PrintableResults['graphEdges'],
  maxWidth: number,
): string {
  if (graphNodes.length === 0) return '';

  const nodeW = 190;
  const nodeFixedH = 80;
  const pad = 50;
  const handleR = 6;

  const hMap = new Map(graphNodes.map((n) => [n.id, nodeFixedH]));

  const minX = Math.min(...graphNodes.map((n) => n.position.x));
  const minY = Math.min(...graphNodes.map((n) => n.position.y));
  const maxX = Math.max(...graphNodes.map((n) => n.position.x));
  const maxBotY = Math.max(...graphNodes.map((n) => n.position.y + nodeFixedH));

  const rawW = maxX - minX + nodeW + pad * 2;
  const rawH = maxBotY - minY + pad * 2;
  const scale = Math.min(1, (maxWidth - 32) / rawW);
  const svgW = Math.ceil(rawW * scale);
  const svgH = Math.ceil(rawH * scale);
  const sw = nodeW * scale;

  const tx = (x: number) => (x - minX + pad) * scale;
  const ty = (y: number) => (y - minY + pad) * scale;

  const posMap = new Map(graphNodes.map((n) => [n.id, n]));

  const defs = `<defs>
    <marker id="dag-arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#94a3b8"/>
    </marker>
    <filter id="nshad" x="-8%" y="-8%" width="116%" height="124%">
      <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#000" flood-opacity="0.08"/>
    </filter>
  </defs>`;

  const edges = graphEdges
    .map((e) => {
      const src = posMap.get(e.source);
      const tgt = posMap.get(e.target);
      if (!src || !tgt) return '';
      const sh = (hMap.get(e.source) ?? 52) * scale;
      const th = (hMap.get(e.target) ?? 52) * scale;
      const x1 = tx(src.position.x) + sw;
      const y1 = ty(src.position.y) + sh / 2;
      const x2 = tx(tgt.position.x);
      const y2 = ty(tgt.position.y) + th / 2;
      const dx = Math.abs(x2 - x1) * 0.45;
      return `<path d="M${x1},${y1} C${x1 + dx},${y1} ${x2 - dx},${y2} ${x2},${y2}" fill="none" stroke="#94a3b8" stroke-width="2" marker-end="url(#dag-arr)"/>`;
    })
    .join('\n');

  const cards = graphNodes
    .map((n) => {
      const s = DAG_STYLE[n.data.type] ?? DAG_STYLE.distribution;
      const x = tx(n.position.x);
      const y = ty(n.position.y);
      const h = (hMap.get(n.id) ?? nodeFixedH) * scale;

      const badgeFs = Math.max(9, 10.5 * scale);
      const labelFs = Math.max(11, 13.5 * scale);
      const innerL = x + 12 * scale;

      let cy = y + 10 * scale;
      const badgeBoxH = badgeFs + 7 * scale;
      const badgeW = s.label.length * badgeFs * 0.6 + 12 * scale;
      const badgeSvg = `<rect x="${innerL}" y="${cy}" width="${badgeW}" height="${badgeBoxH}" rx="${3 * scale}" fill="${s.badgeBg}"/>
<text x="${innerL + 6 * scale}" y="${cy + badgeBoxH * 0.72}" font-size="${badgeFs}" fill="${s.badgeText}" font-family="${FONT}" font-weight="500">${esc(s.label)}</text>`;
      cy += badgeBoxH + 6 * scale;

      const truncLabel =
        n.data.label.length > 22
          ? `${n.data.label.slice(0, 21)}…`
          : n.data.label;
      const labelSvg = `<text x="${innerL}" y="${cy + labelFs}" font-size="${labelFs}" fill="#111827" font-family="${FONT}" font-weight="600">${esc(truncLabel)}</text>`;

      return `<g filter="url(#nshad)">
  <rect x="${x}" y="${y}" width="${sw}" height="${h}" rx="${8 * scale}" fill="${s.bg}" stroke="${s.border}" stroke-width="2"/>
  ${badgeSvg}
  ${labelSvg}
  <circle cx="${x}" cy="${y + h / 2}" r="${handleR * scale}" fill="#9ca3af" stroke="white" stroke-width="1.5"/>
  <circle cx="${x + sw}" cy="${y + h / 2}" r="${handleR * scale}" fill="#9ca3af" stroke="white" stroke-width="1.5"/>
</g>`;
    })
    .join('\n');

  const legendY = svgH + 14;
  const legend = Object.entries(DAG_STYLE)
    .map(([, s], i) => {
      const lx = 16 + i * 140;
      return `<rect x="${lx}" y="${legendY}" width="12" height="12" rx="3" fill="${s.bg}" stroke="${s.border}" stroke-width="1.5"/>
<text x="${lx + 18}" y="${legendY + 10}" font-size="10" fill="#6b7280" font-family="${FONT}">${esc(s.label)}</text>`;
    })
    .join('\n');

  const totalH = svgH + 38;

  return `<div style="page-break-before:always;" class="chart-card">
    <h3>Causal Graph</h3>
    <svg viewBox="0 0 ${svgW} ${totalH}" xmlns="http://www.w3.org/2000/svg" style="width:100%;height:auto;overflow:visible;display:block;">
      ${defs}
      <rect width="${svgW}" height="${svgH}" rx="8" fill="#f9fafb" stroke="#e5e7eb" stroke-width="1"/>
      ${edges}
      ${cards}
      ${legend}
    </svg>
  </div>`;
}

async function imgToDataUrl(src: string): Promise<string> {
  try {
    const resp = await fetch(src);
    const blob = await resp.blob();
    return await new Promise<string>((resolve) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(reader.result as string);
      reader.readAsDataURL(blob);
    });
  } catch {
    return '';
  }
}

async function openPrintPage({
  graphName,
  results,
  outputNodeIds,
  graphNodes,
  graphEdges,
  nodeTargetMap,
}: PrintableResults) {
  const logoDataUrl = await imgToDataUrl('/images/monte_logo_light.png');

  const w = window.open('', '_blank');
  if (!w) {
    window.alert(
      'Pop-up blocked — please allow pop-ups for this site to export PDF.',
    );
    return;
  }

  const nodeResults = Object.values(results.nodes);
  const displayNodes =
    outputNodeIds.length > 0
      ? nodeResults.filter((nr) => outputNodeIds.includes(nr.node_id))
      : nodeResults.slice(0, 4);

  const fmtNum = (n: number) => n.toFixed(2);

  const tableRows = nodeResults
    .map(
      (nr) =>
        `<tr><td>${nr.label}</td><td>${fmtNum(nr.mean)}</td><td>${fmtNum(nr.std)}</td>` +
        `<td>${fmtNum(nr.p10)}</td><td class="p50">${fmtNum(nr.p50)}</td><td>${fmtNum(nr.p90)}</td></tr>`,
    )
    .join('');

  const chartWidth = 560;
  const histograms = displayNodes
    .map((nr) => {
      const target = nodeTargetMap[nr.node_id];
      const exceedanceLine =
        target !== undefined && nr.samples && nr.samples.length > 0
          ? (() => {
              const pct = (
                (nr.samples.filter((s) => s > target).length /
                  nr.samples.length) *
                100
              ).toFixed(1);
              return `<div class="stats-row" style="color:#ef4444;margin-top:4px;"><span>P(X &gt; ${fmtNum(target)}) = ${pct}%</span></div>`;
            })()
          : '';
      return `<div class="chart-card">
          <h3>${nr.label}</h3>
          <div class="stats-row">
            <span>P10: <strong>${fmtNum(nr.p10)}</strong></span>
            <span>P50: <strong class="p50">${fmtNum(nr.p50)}</strong></span>
            <span>P90: <strong>${fmtNum(nr.p90)}</strong></span>
          </div>
          ${exceedanceLine}
          ${buildHistogramSvg(nr.histogram, chartWidth, 140, target)}
        </div>`;
    })
    .join('');

  let tornadoHtml = '';
  const sensKeys = Object.keys(results.sensitivity);
  if (sensKeys.length > 0) {
    tornadoHtml = sensKeys
      .map((outputId) => {
        const corrs = results.sensitivity[outputId];
        const outputLabel = results.nodes[outputId]?.label ?? outputId;
        const sorted = Object.entries(corrs)
          .map(([id, rho]) => ({
            name: results.nodes[id]?.label ?? id,
            rho,
          }))
          .sort((a, b) => Math.abs(b.rho) - Math.abs(a.rho))
          .slice(0, 8);
        return `<div class="chart-card">
          <h3>Sensitivity — what drives <span class="p50">${outputLabel}</span>?</h3>
          <div style="font-size:11px;color:#6b7280;margin-bottom:8px;">Spearman rank correlation (|ρ|)</div>
          ${buildTornadoSvg(sorted, chartWidth)}
        </div>`;
      })
      .join('');
  }

  const dagHtml = buildDagSvgFromData(graphNodes, graphEdges, 750);

  const html = `<!DOCTYPE html><html><head>
<meta charset="utf-8"/>
<title>Monte — ${graphName}</title>
<style>
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Inter','Segoe UI',sans-serif;color:#111827;background:#fff;padding:32px;line-height:1.5}
@page{margin:1.5cm;size:A4}
h2{font-size:18px;font-weight:700;margin-bottom:4px}
.subtitle{font-size:12px;color:#6b7280;margin-bottom:20px}
table{width:100%;border-collapse:collapse;font-size:13px;margin-bottom:24px;page-break-inside:avoid}
th{text-align:right;padding:6px 8px;border-bottom:2px solid #e5e7eb;font-size:10px;text-transform:uppercase;color:#6b7280;letter-spacing:.05em}
th:first-child{text-align:left}
td{text-align:right;padding:6px 8px;border-bottom:1px solid #f3f4f6;color:#374151}
td:first-child{text-align:left;font-weight:500;color:#111827}
.p50{color:#f97316;font-weight:600}
.chart-card{border:1px solid #e5e7eb;border-radius:8px;padding:16px;margin-bottom:16px;page-break-inside:avoid;background:#fafafa}
.chart-card h3{font-size:14px;font-weight:600;margin-bottom:8px;color:#111827}
.stats-row{display:flex;gap:16px;font-size:12px;color:#6b7280;margin-bottom:8px}
.stats-row strong{color:#111827}
svg{max-width:100%}
.header{display:flex;align-items:center;gap:14px;margin-bottom:20px}
.header img{height:36px;width:auto}
.header-text h2{font-size:18px;font-weight:700;margin:0}
.header-text .subtitle{margin:2px 0 0;font-size:12px;color:#6b7280}
</style></head><body>
<div class="header">
${logoDataUrl ? `<img src="${logoDataUrl}" alt="Monte"/>` : ''}
<div class="header-text">
<h2>${graphName}</h2>
<div class="subtitle">${results.n_iterations.toLocaleString()} iterations · ${results.elapsed_seconds.toFixed(2)}s · exported ${new Date().toLocaleString()}</div>
</div>
</div>
<table>
<thead><tr><th style="text-align:left">Variable</th><th>Mean</th><th>Std</th><th>P10</th><th class="p50">P50</th><th>P90</th></tr></thead>
<tbody>${tableRows}</tbody>
</table>
${histograms}
${tornadoHtml}
${dagHtml}
</body></html>`;

  w.document.write(html);
  w.document.close();
  setTimeout(() => w.print(), 500);
}

export function ResultsPanel() {
  const { results, currentRun, isRunning } = useSimulationStore();
  const { nodes, edges, graphName } = useGraphStore();
  const { theme } = useTheme();
  const isDark = theme === 'dark';
  const [exportOpen, setExportOpen] = useState(false);
  const exportRef = useRef<HTMLDivElement>(null);

  const handlePrint = useCallback(() => {
    if (!results) return;
    setExportOpen(false);
    const outputNodeIds = nodes
      .filter((n) => n.data.type === 'output')
      .map((n) => n.id);
    const graphNodes: PrintableNode[] = nodes.map((n) => ({
      id: n.id,
      position: n.position,
      data: {
        label: n.data.label,
        type: n.data.type,
        distribution: n.data.distribution,
        formula: n.data.formula,
      },
    }));
    const graphEdges = edges.map((e) => ({
      source: e.source,
      target: e.target,
    }));
    const nodeTargetMap: Record<string, number> = {};
    nodes.forEach((n) => {
      if (n.data.target !== undefined) nodeTargetMap[n.id] = n.data.target;
    });
    setTimeout(
      () =>
        openPrintPage({
          graphName,
          results,
          outputNodeIds,
          graphNodes,
          graphEdges,
          nodeTargetMap,
        }),
      100,
    );
  }, [results, nodes, edges, graphName]);

  const axisFill = isDark ? '#6b7280' : '#9ca3af';
  const tooltipBg = isDark ? '#1f2937' : '#ffffff';
  const tooltipBorder = isDark ? '#374151' : '#e5e7eb';
  const tooltipText = isDark ? '#e5e7eb' : '#374151';

  if (isRunning) {
    return (
      <div className="flex-1 flex items-center justify-center bg-white dark:bg-gray-950">
        <div className="text-center text-gray-500 dark:text-gray-400">
          <div className="animate-spin w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full mx-auto mb-3" />
          <div>Running simulation…</div>
          <div className="text-sm text-gray-400 dark:text-gray-500 mt-1">
            {currentRun?.n_iterations?.toLocaleString()} iterations
          </div>
        </div>
      </div>
    );
  }

  if (currentRun?.status === 'failed') {
    return (
      <div className="flex-1 flex items-center justify-center bg-white dark:bg-gray-950 p-6">
        <div className="max-w-lg text-center">
          <div className="text-4xl mb-3">⚠️</div>
          <h2 className="text-gray-900 dark:text-white font-semibold mb-2">
            Simulation failed
          </h2>
          <p className="text-sm text-red-600 dark:text-red-300/90 whitespace-pre-wrap break-words">
            {currentRun.error ||
              'Unknown error. Check the graph (nodes, edges, formulas) and try again.'}
          </p>
          <p className="text-xs text-gray-400 dark:text-gray-500 mt-4">
            Common fixes: load a template from Help, ensure every formula has
            edges from its inputs, and that distribution nodes have a valid
            distribution selected.
          </p>
        </div>
      </div>
    );
  }

  if (!results) {
    return (
      <div className="flex-1 flex items-center justify-center bg-white dark:bg-gray-950">
        <div className="text-center text-gray-400 dark:text-gray-500">
          <div className="text-4xl mb-3">📊</div>
          <div className="text-sm font-medium">First, run a simulation :)</div>
        </div>
      </div>
    );
  }

  const nodeResults = Object.values(results.nodes);
  const outputNodes = nodeResults.filter((nr) => {
    const node = nodes.find((n) => n.id === nr.node_id);
    return node?.data.type === 'output';
  });
  const displayNodes =
    outputNodes.length > 0 ? outputNodes : nodeResults.slice(0, 4);

  const nodeTargetMap: Record<string, number> = {};
  nodes.forEach((n) => {
    if (n.data.target !== undefined) nodeTargetMap[n.id] = n.data.target;
  });

  return (
    <div
      className="flex-1 overflow-y-auto bg-white dark:bg-gray-950 p-4"
      data-results-panel
    >
      <div className="space-y-6">
        <div className="flex items-center justify-between" data-print-section>
          <div>
            <h2 className="text-gray-900 dark:text-white font-semibold">
              Simulation Results
            </h2>
            <div className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">
              {results.n_iterations.toLocaleString()} iterations ·{' '}
              {results.elapsed_seconds.toFixed(2)}s
            </div>
          </div>

          <div className="relative" ref={exportRef}>
            <button
              onClick={() => setExportOpen((o) => !o)}
              className="flex items-center gap-1.5 bg-gray-100 dark:bg-gray-800 hover:bg-gray-200 dark:hover:bg-gray-700 border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 text-xs px-3 py-1.5 rounded-lg transition-colors"
            >
              <Download size={13} />
              Export
              <ChevronDown
                size={12}
                className={`transition-transform ${exportOpen ? 'rotate-180' : ''}`}
              />
            </button>

            {exportOpen && (
              <div className="absolute right-0 top-full mt-1 w-52 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-600 rounded-lg shadow-xl z-20 overflow-hidden">
                <button
                  onClick={() => {
                    exportCSV(results, graphName);
                    setExportOpen(false);
                  }}
                  className="w-full flex items-center gap-3 px-4 py-3 text-sm text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-700 text-left"
                >
                  <FileText
                    size={14}
                    className="text-green-500 dark:text-green-400 flex-shrink-0"
                  />
                  <div>
                    <div className="font-medium">Download CSV</div>
                    <div className="text-xs text-gray-400 dark:text-gray-500">
                      Stats table + sensitivity
                    </div>
                  </div>
                </button>
                <button
                  onClick={() => {
                    exportJSON(results, graphName, nodes, edges);
                    setExportOpen(false);
                  }}
                  className="w-full flex items-center gap-3 px-4 py-3 text-sm text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-700 text-left border-t border-gray-200 dark:border-gray-700"
                >
                  <FileJson
                    size={14}
                    className="text-blue-500 dark:text-blue-400 flex-shrink-0"
                  />
                  <div>
                    <div className="font-medium">Download JSON</div>
                    <div className="text-xs text-gray-400 dark:text-gray-500">
                      Full results + graph structure
                    </div>
                  </div>
                </button>
                <button
                  onClick={handlePrint}
                  className="w-full flex items-center gap-3 px-4 py-3 text-sm text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-700 text-left border-t border-gray-200 dark:border-gray-700"
                >
                  <Printer
                    size={14}
                    className="text-orange-500 dark:text-orange-400 flex-shrink-0"
                  />
                  <div>
                    <div className="font-medium">Export as PDF</div>
                    <div className="text-xs text-gray-400 dark:text-gray-500">
                      Opens in new tab for printing
                    </div>
                  </div>
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Stats table */}
        <div className="overflow-x-auto" data-print-section>
          <table className="w-full text-sm text-gray-700 dark:text-gray-300">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-700 text-xs text-gray-400 dark:text-gray-500 uppercase">
                <th className="text-left py-2 pr-4">Variable</th>
                <th className="text-right py-2 px-2">Mean</th>
                <th className="text-right py-2 px-2">Std</th>
                <th className="text-right py-2 px-2">P10</th>
                <th className="text-right py-2 px-2 text-orange-500 dark:text-orange-400">
                  P50
                </th>
                <th className="text-right py-2 px-2">P90</th>
              </tr>
            </thead>
            <tbody>
              {nodeResults.map((nr) => (
                <tr
                  key={nr.node_id}
                  className="border-b border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-900"
                >
                  <td className="py-2 pr-4 text-gray-900 dark:text-white font-medium">
                    {nr.label}
                  </td>
                  <td className="text-right py-2 px-2">{nr.mean.toFixed(2)}</td>
                  <td className="text-right py-2 px-2">{nr.std.toFixed(2)}</td>
                  <td className="text-right py-2 px-2">{nr.p10.toFixed(2)}</td>
                  <td className="text-right py-2 px-2 text-orange-500 dark:text-orange-400 font-medium">
                    {nr.p50.toFixed(2)}
                  </td>
                  <td className="text-right py-2 px-2">{nr.p90.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Histograms */}
        {displayNodes.map((nr) => {
          const target = nodeTargetMap[nr.node_id];
          const exceedancePct =
            target !== undefined && nr.samples && nr.samples.length > 0
              ? (
                  (nr.samples.filter((s) => s > target).length /
                    nr.samples.length) *
                  100
                ).toFixed(1)
              : null;
          return (
            <div
              key={nr.node_id}
              className="bg-gray-50 dark:bg-gray-900 rounded-lg p-4"
              data-print-chart
            >
              <div className="text-gray-900 dark:text-white font-medium mb-3 text-sm">
                {nr.label}
              </div>
              <div className="flex gap-4 mb-2 text-xs text-gray-500 dark:text-gray-400">
                <span>
                  P10:{' '}
                  <strong className="text-gray-900 dark:text-white">
                    {nr.p10.toFixed(2)}
                  </strong>
                </span>
                <span>
                  P50:{' '}
                  <strong className="text-orange-500 dark:text-orange-400">
                    {nr.p50.toFixed(2)}
                  </strong>
                </span>
                <span>
                  P90:{' '}
                  <strong className="text-gray-900 dark:text-white">
                    {nr.p90.toFixed(2)}
                  </strong>
                </span>
                {exceedancePct !== null && (
                  <span className="text-red-500 dark:text-red-400">
                    P(X &gt; {target!.toFixed(2)}) ={' '}
                    <strong>{exceedancePct}%</strong>
                  </span>
                )}
              </div>
              <ResponsiveContainer width="100%" height={120}>
                <BarChart
                  data={nr.histogram}
                  margin={{ top: 0, right: 0, bottom: 0, left: 0 }}
                >
                  <XAxis
                    dataKey="x"
                    type="number"
                    domain={['dataMin', 'dataMax']}
                    tick={{ fontSize: 10, fill: axisFill }}
                    tickLine={false}
                  />
                  <YAxis hide />
                  <Tooltip
                    contentStyle={{
                      background: tooltipBg,
                      border: `1px solid ${tooltipBorder}`,
                      borderRadius: 4,
                      color: tooltipText,
                    }}
                    labelStyle={{ color: tooltipText, fontSize: 11 }}
                    itemStyle={{ color: '#93c5fd' }}
                    formatter={(v: number) => [v, 'Count']}
                    labelFormatter={(x: number) => x.toFixed(2)}
                  />
                  <Bar dataKey="y" fill="#3b82f6" radius={[2, 2, 0, 0]} />
                  {target !== undefined && (
                    <ReferenceLine
                      x={target}
                      stroke="#ef4444"
                      strokeDasharray="4 2"
                      strokeWidth={1.5}
                    />
                  )}
                </BarChart>
              </ResponsiveContainer>
            </div>
          );
        })}

        {/* Sensitivity (Tornado) */}
        {Object.keys(results.sensitivity).length > 0 && (
          <div data-print-chart>
            <TornadoSection
              sensitivity={results.sensitivity}
              nodeResults={results.nodes}
              isDark={isDark}
              axisFill={axisFill}
              tooltipBg={tooltipBg}
              tooltipBorder={tooltipBorder}
              tooltipText={tooltipText}
            />
          </div>
        )}
      </div>
      {/* end space-y-6 wrapper */}
    </div>
  );
}

function TornadoSection({
  sensitivity,
  nodeResults,
  isDark,
  axisFill,
  tooltipBg,
  tooltipBorder,
  tooltipText,
}: {
  sensitivity: Record<string, Record<string, number>>;
  nodeResults: Record<string, { label: string }>;
  isDark: boolean;
  axisFill: string;
  tooltipBg: string;
  tooltipBorder: string;
  tooltipText: string;
}) {
  const outputIds = Object.keys(sensitivity);
  const [selectedOutputId, setSelectedOutputId] = useState(outputIds[0]);

  const outputId = outputIds.includes(selectedOutputId)
    ? selectedOutputId
    : outputIds[0];
  const inputCorrs = sensitivity[outputId];
  const outputLabel = nodeResults[outputId]?.label || outputId;

  const tornadoData = Object.entries(inputCorrs)
    .map(([inputId, rho]) => ({
      name: nodeResults[inputId]?.label || inputId,
      rho: Math.abs(rho),
      rawRho: rho,
    }))
    .sort((a, b) => b.rho - a.rho)
    .slice(0, 8);

  if (tornadoData.length === 0) return null;

  return (
    <div className="bg-gray-50 dark:bg-gray-900 rounded-lg p-4">
      <div className="text-gray-900 dark:text-white font-medium mb-1 text-sm">
        Sensitivity — what drives{' '}
        <span className="text-orange-500 dark:text-orange-400">
          {outputLabel}
        </span>
        ?
      </div>
      <div className="text-xs text-gray-400 dark:text-gray-500 mb-3">
        Spearman rank correlation (higher = more impact)
      </div>
      {outputIds.length > 1 && (
        <div className="flex gap-1 mb-3 flex-wrap">
          {outputIds.map((id) => (
            <button
              key={id}
              onClick={() => setSelectedOutputId(id)}
              className={`text-xs px-2.5 py-1 rounded-full border transition-colors ${
                id === outputId
                  ? 'bg-orange-500 border-orange-400 text-white'
                  : 'bg-transparent border-gray-300 dark:border-gray-600 text-gray-500 dark:text-gray-400 hover:border-orange-400 hover:text-orange-400'
              }`}
            >
              {nodeResults[id]?.label || id}
            </button>
          ))}
        </div>
      )}
      <ResponsiveContainer width="100%" height={tornadoData.length * 30 + 20}>
        <TornadoChart
          layout="vertical"
          data={tornadoData}
          margin={{ top: 0, right: 20, bottom: 0, left: 100 }}
        >
          <XAxis
            type="number"
            domain={[0, 1]}
            tick={{ fontSize: 10, fill: axisFill }}
          />
          <YAxis
            dataKey="name"
            type="category"
            tick={{ fontSize: 11, fill: isDark ? '#e5e7eb' : '#374151' }}
            width={95}
          />
          <Tooltip
            contentStyle={{
              background: tooltipBg,
              border: `1px solid ${tooltipBorder}`,
              borderRadius: 4,
              color: tooltipText,
            }}
            formatter={(v: number, _name: string, item) => {
              const rawRho = (item?.payload as { rawRho?: number } | undefined)
                ?.rawRho;
              const label = rawRho != null ? rawRho.toFixed(3) : String(v);
              return [`ρ = ${label}`, 'Correlation'];
            }}
          />
          <Bar dataKey="rho" fill="#f97316" radius={[0, 2, 2, 0]} />
        </TornadoChart>
      </ResponsiveContainer>
    </div>
  );
}
