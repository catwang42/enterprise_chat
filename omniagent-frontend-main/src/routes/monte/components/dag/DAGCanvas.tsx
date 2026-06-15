import { useCallback, useEffect, useState } from 'react';
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  ReactFlowProvider,
  useReactFlow,
  useNodesState,
  useEdgesState,
  addEdge,
  type Connection,
  type NodeTypes,
  BackgroundVariant,
  type Node,
  type Edge,
} from 'reactflow';
import 'reactflow/dist/style.css';

import { useGraphStore } from '../../store/graphStore';
import { useUIStore } from '../../store/uiStore';
import { useTheme } from '../../../../context/ThemeContext';
import { CustomNode } from './nodes/CustomNode';
import type { NodeType } from '../../types/graph';

const nodeTypes: NodeTypes = { custom: CustomNode };

const NODE_TYPE_MENU: {
  type: NodeType;
  label: string;
  color: string;
  desc: string;
}[] = [
  {
    type: 'distribution',
    label: '~ Input Variable',
    color: 'bg-blue-600',
    desc: 'Uncertain input — pick a distribution',
  },
  {
    type: 'formula',
    label: 'ƒ Formula Node',
    color: 'bg-green-600',
    desc: 'Calculate from upstream nodes',
  },
  {
    type: 'output',
    label: '★ Output KPI',
    color: 'bg-orange-600',
    desc: 'Target metric — shows P10/P50/P90',
  },
  {
    type: 'data_source',
    label: '⛁ Data Source',
    color: 'bg-purple-600',
    desc: 'Pull real data from Sheets / Presto',
  },
];

let nodeSeq = 0;
function newId() {
  nodeSeq += 1;
  return `n-${Date.now()}-${nodeSeq}`;
}

function labelFor(type: NodeType) {
  return type === 'distribution'
    ? 'Input Variable'
    : type === 'formula'
      ? 'Formula'
      : type === 'output'
        ? 'Output KPI'
        : 'Data Source';
}

function DAGCanvasInner() {
  const store = useGraphStore();
  const { mode } = useUIStore();
  const { theme } = useTheme();
  const isDark = theme === 'dark';
  const { screenToFlowPosition, getNodes, getEdges } = useReactFlow();

  const [nodes, setNodes, onNodesChange] = useNodesState(store.nodes as Node[]);
  const [edges, setEdges, onEdgesChange] = useEdgesState(store.edges as Edge[]);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);

  useEffect(() => {
    setNodes(store.nodes as Node[]);
    setEdges(store.edges as Edge[]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [store.graphId, store.loadKey]);

  useEffect(() => {
    const zustandMap = new Map(
      useGraphStore.getState().nodes.map((n) => [n.id, n]),
    );
    store.setNodes(
      nodes.map((rfNode) => {
        const sn = zustandMap.get(rfNode.id);
        if (!sn) return rfNode as unknown as typeof sn;
        return { ...sn, position: rfNode.position, selected: rfNode.selected };
      }) as unknown as typeof store.nodes,
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes]);

  useEffect(() => {
    store.setEdges(edges as unknown as typeof store.edges);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [edges]);

  useEffect(() => {
    setNodes((rfNodes) => {
      const storeIds = new Set(store.nodes.map((n) => n.id));
      const rfIds = new Set(rfNodes.map((n) => n.id));

      const filtered = rfNodes.filter((n) => storeIds.has(n.id));

      const updated = filtered.map((rfNode) => {
        const sn = store.nodes.find((n) => n.id === rfNode.id);
        if (!sn || sn.data === rfNode.data) return rfNode;
        return { ...rfNode, data: sn.data };
      });

      const added = store.nodes
        .filter((sn) => !rfIds.has(sn.id))
        .map((sn) => sn as unknown as Node);

      const result = [...updated, ...added];
      if (result.length !== rfNodes.length) return result;

      const changed = result.some((n, i) => n !== rfNodes[i]);
      return changed ? result : rfNodes;
    });

    setEdges((rfEdges) => {
      const storeIds = new Set(store.edges.map((e) => e.id));
      const filtered = rfEdges.filter((e) => storeIds.has(e.id));
      if (filtered.length !== rfEdges.length) return filtered;
      return rfEdges;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [store.nodes, store.edges]);

  const onConnect = useCallback(
    (connection: Connection) => setEdges((eds) => addEdge(connection, eds)),
    [setEdges],
  );

  const onNodeClick = useCallback(
    (_: React.MouseEvent, node: Node) => store.setSelectedNode(node.id),
    [store],
  );

  const onPaneClick = useCallback(() => {
    store.setSelectedNode(null);
    setSelectedEdgeId(null);
  }, [store]);

  const onEdgeClick = useCallback(
    (_: React.MouseEvent, edge: Edge) => {
      if (mode !== 'dag') return;
      setSelectedEdgeId((prev) => (prev === edge.id ? null : edge.id));
    },
    [mode],
  );

  const deleteSelectedEdge = useCallback(() => {
    if (!selectedEdgeId) return;
    store.pushUndo();
    setEdges((eds) => eds.filter((e) => e.id !== selectedEdgeId));
    setSelectedEdgeId(null);
  }, [selectedEdgeId, setEdges, store]);

  const deleteSelected = useCallback(() => {
    if (mode !== 'dag') return;
    const selectedNodes = getNodes().filter((n) => n.selected);
    const selectedEdges = getEdges().filter((e) => e.selected);
    if (selectedNodes.length === 0 && selectedEdges.length === 0) return;

    store.pushUndo();
    const nodeIds = new Set(selectedNodes.map((n) => n.id));
    setNodes((nds) => nds.filter((n) => !nodeIds.has(n.id)));
    setEdges((eds) =>
      eds.filter(
        (e) => !e.selected && !nodeIds.has(e.source) && !nodeIds.has(e.target),
      ),
    );
    store.setSelectedNode(null);
  }, [mode, getNodes, getEdges, setNodes, setEdges, store]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (mode !== 'dag') return;
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;

      if ((e.metaKey || e.ctrlKey) && e.key === 'z') {
        e.preventDefault();
        store.undo();
        return;
      }
      if (e.key === 'Delete' || e.key === 'Backspace') {
        e.preventDefault();
        deleteSelected();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [mode, deleteSelected, store]);

  const onDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
  }, []);

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      const type = e.dataTransfer.getData(
        'application/causal-node',
      ) as NodeType;
      if (!type) return;
      const position = screenToFlowPosition({ x: e.clientX, y: e.clientY });
      const id = newId();
      setNodes((nds) => [
        ...nds,
        {
          id,
          type: 'custom',
          position,
          data: {
            label: labelFor(type),
            type,
            ...(type === 'distribution'
              ? { distribution: { name: 'norm', loc: 0, scale: 1 } }
              : {}),
            ...(type === 'formula' ? { formula: '' } : {}),
          },
        },
      ]);
    },
    [screenToFlowPosition, setNodes],
  );

  const isReadOnly = mode !== 'dag';

  const styledEdges = edges.map((e) =>
    e.id === selectedEdgeId
      ? { ...e, selected: true, style: { stroke: '#ef4444', strokeWidth: 3 } }
      : { ...e, selected: false },
  );

  const canvasBg = isDark ? '#030712' : '#f9fafb';
  const dotColor = isDark ? '#374151' : '#d1d5db';
  const edgeStroke = isDark ? '#6b7280' : '#9ca3af';

  return (
    <div
      style={{ width: '100%', height: '100%', position: 'relative' }}
      onDrop={onDrop}
      onDragOver={onDragOver}
    >
      {selectedEdgeId && mode === 'dag' && (
        <div
          style={{
            position: 'absolute',
            top: 12,
            left: '50%',
            transform: 'translateX(-50%)',
            zIndex: 50,
          }}
          className="flex items-center gap-2 bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded-lg px-3 py-2 shadow-xl"
        >
          <span className="text-gray-700 dark:text-gray-300 text-xs">
            Delete this connection?
          </span>
          <button
            onClick={deleteSelectedEdge}
            className="flex items-center gap-1 bg-red-600 hover:bg-red-500 text-white text-xs px-2.5 py-1 rounded transition-colors"
          >
            Delete
          </button>
          <button
            onClick={() => setSelectedEdgeId(null)}
            className="text-gray-500 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white text-xs px-2 py-1 rounded hover:bg-gray-100 dark:hover:bg-gray-700 transition-colors"
          >
            Cancel
          </button>
        </div>
      )}
      <ReactFlow
        nodes={nodes}
        edges={styledEdges}
        nodeTypes={nodeTypes}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        onNodeClick={onNodeClick}
        onEdgeClick={onEdgeClick}
        onPaneClick={onPaneClick}
        nodesDraggable={!isReadOnly}
        nodesConnectable={!isReadOnly}
        elementsSelectable={!isReadOnly}
        deleteKeyCode={null}
        defaultEdgeOptions={{
          style: { stroke: edgeStroke, strokeWidth: 2 },
          type: 'default',
        }}
        fitView
        style={{ background: canvasBg }}
      >
        <Background
          variant={BackgroundVariant.Dots}
          color={dotColor}
          gap={20}
        />
        <Controls />
        <MiniMap
          style={{ background: isDark ? '#111827' : '#f3f4f6' }}
          nodeColor={(n) => {
            const t = n.data?.type as NodeType;
            return t === 'distribution'
              ? '#3b82f6'
              : t === 'formula'
                ? '#22c55e'
                : t === 'output'
                  ? '#f97316'
                  : '#a855f7';
          }}
        />
      </ReactFlow>
    </div>
  );
}

export function DAGCanvas() {
  return (
    <div style={{ flex: 1, height: '100%', minHeight: 0 }}>
      <ReactFlowProvider>
        <DAGCanvasInner />
      </ReactFlowProvider>
    </div>
  );
}

export function NodePalette() {
  const store = useGraphStore();
  const onDragStart = (e: React.DragEvent, nodeType: NodeType) => {
    e.dataTransfer.setData('application/causal-node', nodeType);
    e.dataTransfer.effectAllowed = 'move';
  };

  const onAdd = (nodeType: NodeType) => {
    const id = newId();
    store.setNodes([
      ...store.nodes,
      {
        id,
        type: 'custom',
        position: {
          x: 150 + Math.random() * 300,
          y: 100 + Math.random() * 200,
        },
        data: {
          label: labelFor(nodeType),
          type: nodeType,
          ...(nodeType === 'distribution'
            ? { distribution: { name: 'norm', loc: 0, scale: 1 } }
            : {}),
          ...(nodeType === 'formula' ? { formula: '' } : {}),
        },
      } as unknown as (typeof store.nodes)[0],
    ]);
  };

  return (
    <div className="flex flex-col min-h-full p-2">
      <div className="text-[10px] text-gray-500 dark:text-gray-400 uppercase tracking-wider mb-2">
        Add Nodes
      </div>
      <div className="space-y-1.5">
        {NODE_TYPE_MENU.map(({ type, label, color, desc }) => (
          <div
            key={type}
            draggable
            onDragStart={(e) => onDragStart(e, type)}
            onClick={() => onAdd(type)}
            className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 hover:border-gray-400 dark:hover:border-gray-500 rounded-lg p-2 cursor-grab active:cursor-grabbing select-none transition-colors"
          >
            <div
              className={`${color} text-white text-[10px] font-medium px-1.5 py-0.5 rounded mb-1 inline-block`}
            >
              {label}
            </div>
            <div className="text-gray-500 dark:text-gray-400 text-[10px] leading-tight">
              {desc}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-3 pt-2 border-t border-gray-200 dark:border-gray-800">
        <div className="text-gray-400 dark:text-gray-600 text-[10px] leading-relaxed">
          Drag or click to place
        </div>
      </div>
      <div className="mt-auto sticky bottom-0 pt-3 pb-1 bg-gray-50 dark:bg-gray-900">
        <p className="text-[9px] italic text-gray-400 dark:text-gray-600 leading-relaxed">
          For feature requests email{' '}
          <a
            href="mailto:nikhil@example.com"
            className="underline hover:text-gray-600 dark:hover:text-gray-400"
          >
            nikhil@example.com
          </a>
        </p>
      </div>
    </div>
  );
}
