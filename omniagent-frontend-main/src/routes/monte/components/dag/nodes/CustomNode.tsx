import { memo } from 'react';
import { Handle, Position, NodeProps } from 'reactflow';
import { useGraphStore } from '../../../store/graphStore';
import { useSimulationStore } from '../../../store/simulationStore';
import { useTheme } from '../../../../../context/ThemeContext';
import type { NodeData, NodeType } from '../../../types/graph';

const TYPE_BG_DARK: Record<NodeType, string> = {
  distribution: '#1e3a5f',
  formula: '#1a3a2a',
  output: '#4a2a10',
  data_source: '#2d1a4e',
};

const TYPE_BG_LIGHT: Record<NodeType, string> = {
  distribution: '#dbeafe',
  formula: '#dcfce7',
  output: '#ffedd5',
  data_source: '#f3e8ff',
};

const TYPE_COLORS: Record<NodeType, string> = {
  distribution: 'border-blue-400',
  formula: 'border-green-400',
  output: 'border-orange-400',
  data_source: 'border-purple-400',
};

const TYPE_LABELS: Record<NodeType, string> = {
  distribution: '~ Distribution',
  formula: 'ƒ Formula',
  output: '★ Output KPI',
  data_source: '⛁ Data Source',
};

const TYPE_BADGE_DARK: Record<NodeType, string> = {
  distribution: 'bg-blue-600/40 text-blue-100',
  formula: 'bg-green-600/40 text-green-100',
  output: 'bg-orange-600/40 text-orange-100',
  data_source: 'bg-purple-600/40 text-purple-100',
};

const TYPE_BADGE_LIGHT: Record<NodeType, string> = {
  distribution: 'bg-blue-100 text-blue-700',
  formula: 'bg-green-100 text-green-700',
  output: 'bg-orange-100 text-orange-700',
  data_source: 'bg-purple-100 text-purple-700',
};

export const CustomNode = memo(
  ({ id, data, selected }: NodeProps<NodeData>) => {
    const { setSelectedNode } = useGraphStore();
    const { results } = useSimulationStore();
    const { theme } = useTheme();
    const isDark = theme === 'dark';
    const nodeResult = results?.nodes?.[id];

    const ntype: NodeType = data.type || 'distribution';
    const colorClass = TYPE_COLORS[ntype];
    const ringClass = selected
      ? isDark
        ? 'ring-2 ring-white'
        : 'ring-2 ring-gray-900'
      : '';
    const bg = isDark ? TYPE_BG_DARK[ntype] : TYPE_BG_LIGHT[ntype];
    const badgeClass = isDark
      ? TYPE_BADGE_DARK[ntype]
      : TYPE_BADGE_LIGHT[ntype];

    const textPrimary = isDark ? 'text-white' : 'text-gray-900';
    const textSecondary = isDark ? 'text-white/70' : 'text-gray-600';
    const textDim = isDark ? 'text-white/50' : 'text-gray-400';

    return (
      <div
        className={`min-w-[160px] rounded-lg border-2 ${colorClass} ${ringClass} cursor-pointer shadow-lg`}
        style={{ backgroundColor: bg }}
        onClick={() => setSelectedNode(id)}
      >
        <Handle
          type="target"
          position={Position.Left}
          className="w-3 h-3 bg-gray-400 border-gray-600"
        />

        <div className="px-3 py-2">
          <div className="flex items-center justify-between gap-2 mb-1">
            <span
              className={`text-xs px-1.5 py-0.5 rounded shrink-0 ${badgeClass}`}
            >
              {TYPE_LABELS[ntype]}
            </span>
          </div>
          <div className={`${textPrimary} font-semibold text-sm truncate`}>
            {data.label}
          </div>

          {data.type === 'distribution' && data.distribution && (
            <div className={`${textSecondary} text-xs mt-1 truncate`}>
              {data.distribution.name}
            </div>
          )}
          {data.type === 'formula' && data.formula && (
            <div className={`${textSecondary} text-xs mt-1 truncate font-mono`}>
              {data.formula.length > 20
                ? `${data.formula.slice(0, 20)}…`
                : data.formula}
            </div>
          )}
          {data.type === 'data_source' && (
            <div className="text-xs mt-1 truncate">
              {data.columnName ? (
                <span className={isDark ? 'text-white/80' : 'text-gray-700'}>
                  {data.columnName}
                </span>
              ) : (
                <span className={isDark ? 'text-white/40' : 'text-gray-400'}>
                  no column selected
                </span>
              )}
            </div>
          )}

          {nodeResult && (
            <div
              className={`mt-2 pt-2 border-t ${isDark ? 'border-white/20' : 'border-gray-300'}`}
            >
              <div className={`text-xs ${textSecondary}`}>
                P50:{' '}
                <span className={`${textPrimary} font-medium`}>
                  {nodeResult.p50.toFixed(2)}
                </span>
              </div>
              <div className={`text-xs ${textDim}`}>
                [{nodeResult.p10.toFixed(1)} – {nodeResult.p90.toFixed(1)}]
              </div>
            </div>
          )}
        </div>

        <Handle
          type="source"
          position={Position.Right}
          className="w-3 h-3 bg-gray-400 border-gray-600"
        />
      </div>
    );
  },
);

CustomNode.displayName = 'CustomNode';
