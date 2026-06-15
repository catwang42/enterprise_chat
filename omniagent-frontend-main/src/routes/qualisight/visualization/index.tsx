import { useEffect, useState, useRef, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  ArrowLeftIcon,
  ExclamationCircleIcon,
} from '@heroicons/react/24/outline';
import { getBaseUrl } from '@helpers/utilsHelper';
import { QUALISIGHT_PATH } from '..';
import { getQualiSightApiPath } from '../api';
import { QualiSightHeader } from '../components/QualiSightHeader';

const CLUSTER_COLORS = [
  '#14b8a6',
  '#10b981',
  '#f59e0b',
  '#8b5cf6',
  '#ef4444',
  '#06b6d4',
  '#84cc16',
  '#f97316',
  '#ec4899',
  '#6366f1',
];

interface VizPoint {
  x: number;
  y: number;
  cluster_id: number;
  label: string;
  message: string;
  booking_code: string;
  feedback_source: string;
}

interface VizData {
  analysis_id: string;
  points: VizPoint[];
  cluster_labels_text: string[];
}

export default function QualiSightVisualizationPage() {
  const { analysisId } = useParams<{ analysisId: string }>();
  const navigate = useNavigate();
  const baseUrl = getBaseUrl();
  const qualisightPath = getQualiSightApiPath(baseUrl);
  const svgRef = useRef<SVGSVGElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const [data, setData] = useState<VizData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [hoveredPoint, setHoveredPoint] = useState<VizPoint | null>(null);
  const [hoverPos, setHoverPos] = useState<{ x: number; y: number } | null>(
    null,
  );

  useEffect(() => {
    if (!analysisId) {
      setError('Missing analysis ID');
      setLoading(false);
      return;
    }

    async function fetchViz() {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(
          `${qualisightPath}/analyses/${analysisId}/visualization/data`,
          { credentials: 'include' },
        );
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(
            err.detail || `Failed to load visualization (${res.status})`,
          );
        }
        const payload = await res.json();
        setData(payload);
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setLoading(false);
      }
    }

    fetchViz();
  }, [analysisId, qualisightPath]);

  const handleMouseMove = useCallback(
    (e: React.MouseEvent<SVGSVGElement>) => {
      if (!svgRef.current || !data) return;
      const pts = data.points;
      if (pts.length === 0) return;

      const xMin = Math.min(...pts.map((p) => p.x));
      const xMax = Math.max(...pts.map((p) => p.x));
      const yMin = Math.min(...pts.map((p) => p.y));
      const yMax = Math.max(...pts.map((p) => p.y));
      const padding = 5;
      const scaleX = (100 - 2 * padding) / (xMax - xMin || 1);
      const scaleY = (100 - 2 * padding) / (yMax - yMin || 1);

      const svg = svgRef.current;
      const ctm = svg.getScreenCTM();
      if (!ctm) return;
      const pt = svg.createSVGPoint();
      pt.x = e.clientX;
      pt.y = e.clientY;
      const svgPt = pt.matrixTransform(ctm.inverse());
      const mx = svgPt.x;
      const my = svgPt.y;

      let nearest: VizPoint | null = null;
      let nearestDist = Infinity;
      const thresholdSq = 4;

      pts.forEach((p) => {
        const px = (p.x - xMin) * scaleX + padding;
        const py = 100 - ((p.y - yMin) * scaleY + padding);
        const dx = mx - px;
        const dy = my - py;
        const dSq = dx * dx + dy * dy;
        if (dSq < nearestDist && dSq < thresholdSq) {
          nearestDist = dSq;
          nearest = p;
        }
      });

      setHoveredPoint(nearest);
      setHoverPos(nearest ? { x: e.clientX, y: e.clientY } : null);
    },
    [data],
  );

  const handleMouseLeave = useCallback(() => {
    setHoveredPoint(null);
    setHoverPos(null);
  }, []);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
        <div className="w-full px-6 py-8">
          <QualiSightHeader />
          <div className="flex items-center justify-center py-24">
            <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-green-600" />
          </div>
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
        <div className="w-full px-6 py-8">
          <QualiSightHeader />
          <div className="flex flex-col items-center justify-center py-24 text-center">
            <ExclamationCircleIcon className="w-16 h-16 text-amber-500 mb-4" />
            <h2 className="text-xl font-semibold text-gray-900 dark:text-white mb-2">
              Unable to load visualization
            </h2>
            <p className="text-gray-600 dark:text-gray-400 mb-6">
              {error || 'No data'}
            </p>
            <button
              type="button"
              onClick={() =>
                navigate(`${QUALISIGHT_PATH}/results/${analysisId}`)
              }
              className="px-4 py-2 rounded-lg bg-green-600 text-white hover:bg-green-700 font-medium"
            >
              Back to Results
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (data.points.length === 0) {
    return (
      <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
        <div className="w-full px-6 py-8">
          <QualiSightHeader />
          <div className="flex items-center justify-between mb-4">
            <button
              type="button"
              onClick={() =>
                navigate(`${QUALISIGHT_PATH}/results/${analysisId}`)
              }
              className="flex items-center gap-2 text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white"
            >
              <ArrowLeftIcon className="w-5 h-5" />
              Back to Results
            </button>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-8 text-center">
            <p className="text-gray-500 dark:text-gray-400">
              No visualization data available.
            </p>
          </div>
        </div>
      </div>
    );
  }

  const xMin = Math.min(...data.points.map((p) => p.x));
  const xMax = Math.max(...data.points.map((p) => p.x));
  const yMin = Math.min(...data.points.map((p) => p.y));
  const yMax = Math.max(...data.points.map((p) => p.y));
  const padding = 5;
  const scaleX = (100 - 2 * padding) / (xMax - xMin || 1);
  const scaleY = (100 - 2 * padding) / (yMax - yMin || 1);

  const allLegendEntries = [
    ...new Map(data.points.map((p) => [p.cluster_id, p.label])).entries(),
  ].sort((a, b) => a[0] - b[0]);
  const legendEntries = allLegendEntries.slice(0, 10);

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900">
      <div className="w-full px-6 py-8">
        <QualiSightHeader />
        <div className="flex items-center justify-between mb-4">
          <button
            type="button"
            onClick={() => navigate(`${QUALISIGHT_PATH}/results/${analysisId}`)}
            className="flex items-center gap-2 text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white"
          >
            <ArrowLeftIcon className="w-5 h-5" />
            Back to Results
          </button>
        </div>

        <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-200 dark:border-gray-700 p-4">
          <h1 className="text-lg font-semibold text-gray-900 dark:text-white mb-2">
            Interactive Cluster Visualization
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
            Hover over points to see message previews. Each color represents a
            cluster.
          </p>

          <div
            ref={containerRef}
            className="relative w-full"
            style={{ aspectRatio: '16/10' }}
          >
            <svg
              ref={svgRef}
              viewBox="0 0 100 100"
              preserveAspectRatio="xMidYMid meet"
              className="w-full h-full border border-gray-200 dark:border-gray-600 rounded-lg bg-gray-50 dark:bg-gray-900/50"
              onMouseMove={handleMouseMove}
              onMouseLeave={handleMouseLeave}
            >
              {data.points.map((p, i) => {
                const cx = (p.x - xMin) * scaleX + padding;
                const cy = 100 - ((p.y - yMin) * scaleY + padding);
                const colorIdx =
                  p.cluster_id >= 0
                    ? p.cluster_id % CLUSTER_COLORS.length
                    : CLUSTER_COLORS.length - 1;
                const color =
                  p.cluster_id === -1 ? '#9ca3af' : CLUSTER_COLORS[colorIdx];
                return (
                  <circle
                    key={i}
                    cx={cx}
                    cy={cy}
                    r={0.4}
                    fill={color}
                    fillOpacity={0.7}
                    stroke={hoveredPoint === p ? '#111' : 'none'}
                    strokeWidth={0.2}
                  />
                );
              })}
            </svg>

            {hoveredPoint && hoverPos && (
              <div
                className="fixed z-50 max-w-sm p-3 rounded-lg shadow-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800 text-left pointer-events-none"
                style={{
                  left: hoverPos.x + 12,
                  top: hoverPos.y + 12,
                }}
              >
                <p className="text-xs font-semibold text-gray-700 dark:text-gray-200 mb-1">
                  {hoveredPoint.label}
                </p>
                {hoveredPoint.feedback_source && (
                  <p className="text-[10px] text-gray-500 dark:text-gray-400 mb-1">
                    {hoveredPoint.feedback_source}
                  </p>
                )}
                {hoveredPoint.message && (
                  <p className="text-xs text-gray-600 dark:text-gray-300 line-clamp-3">
                    {hoveredPoint.message}
                  </p>
                )}
              </div>
            )}
          </div>

          <div className="mt-4 flex flex-wrap gap-3">
            {legendEntries.map(([clusterId, label]) => {
              const color =
                clusterId === -1
                  ? '#9ca3af'
                  : CLUSTER_COLORS[clusterId % CLUSTER_COLORS.length];
              return (
                <span
                  key={`${clusterId}-${label}`}
                  className="inline-flex items-center gap-1.5 text-xs"
                >
                  <span
                    className="w-3 h-3 rounded-full"
                    style={{ backgroundColor: color }}
                  />
                  <span className="text-gray-600 dark:text-gray-400 truncate max-w-[120px]">
                    {label ||
                      (clusterId === -1
                        ? 'Uncategorized'
                        : `Cluster ${clusterId}`)}
                  </span>
                </span>
              );
            })}
            {allLegendEntries.length > 10 && (
              <span className="text-xs text-gray-500">
                +{allLegendEntries.length - 10} more
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
