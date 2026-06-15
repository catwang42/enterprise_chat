import { create } from 'zustand';
import type { Connection, XYPosition } from 'reactflow';
import type {
  CausalNode,
  CausalEdge,
  Graph,
  NodeData,
  NodeType,
} from '../types/graph';
import { graphsApi } from '../api/client';
import { TEMPLATES } from '../components/layout/templates';
import { syncProjectToUrl } from '../utils/projectUrl';

let nodeCounter = 0;

interface Snapshot {
  nodes: CausalNode[];
  edges: CausalEdge[];
}

const MAX_UNDO = 50;

interface GraphStore {
  graphId: string | null;
  graphName: string;
  graphDescription: string;
  nodes: CausalNode[];
  edges: CausalEdge[];
  selectedNodeId: string | null;
  isDirty: boolean;
  loadKey: number;
  undoStack: Snapshot[];
  canUndo: boolean;
  redoStack: Snapshot[];
  canRedo: boolean;

  pushUndo: () => void;
  undo: () => void;
  redo: () => void;
  loadGraph: (graph: Graph) => void;
  loadTemplate: (templateId: string) => void;
  setNodes: (nodes: CausalNode[]) => void;
  setEdges: (edges: CausalEdge[]) => void;
  addNode: (type: NodeType, position: XYPosition) => CausalNode;
  updateNodeData: (nodeId: string, data: Partial<NodeData>) => void;
  removeNode: (nodeId: string) => void;
  addEdge: (connection: Connection) => void;
  removeEdge: (edgeId: string) => void;
  setSelectedNode: (id: string | null) => void;
  setGraphName: (name: string) => void;
  setGraphDescription: (description: string) => void;
  applyGraphOp: (op: {
    op: string;
    node?: CausalNode;
    edge?: CausalEdge;
    node_id?: string;
    updates?: Partial<Pick<NodeData, 'distribution' | 'formula'>>;
  }) => void;
  saveGraph: () => Promise<void>;
  newGraph: () => void;
}

const NODE_DEFAULTS: Record<NodeType, Partial<NodeData>> = {
  distribution: { distribution: { name: 'norm', loc: 0, scale: 1 } },
  formula: { formula: '' },
  output: {},
  data_source: {},
};

export const useGraphStore = create<GraphStore>((set, get) => ({
  graphId: null,
  graphName: 'Untitled Model',
  graphDescription: '',
  nodes: [],
  edges: [],
  selectedNodeId: null,
  isDirty: false,
  loadKey: 0,
  undoStack: [],
  canUndo: false,
  redoStack: [],
  canRedo: false,

  pushUndo: () =>
    set((s) => {
      const snapshot: Snapshot = {
        nodes: JSON.parse(JSON.stringify(s.nodes)),
        edges: JSON.parse(JSON.stringify(s.edges)),
      };
      const stack = [...s.undoStack, snapshot].slice(-MAX_UNDO);
      return { undoStack: stack, canUndo: true, redoStack: [], canRedo: false };
    }),

  undo: () =>
    set((s) => {
      if (s.undoStack.length === 0) return s;
      const undoStack = [...s.undoStack];
      const prev = undoStack.pop()!;
      const currentSnapshot: Snapshot = {
        nodes: JSON.parse(JSON.stringify(s.nodes)),
        edges: JSON.parse(JSON.stringify(s.edges)),
      };
      const redoStack = [...s.redoStack, currentSnapshot].slice(-MAX_UNDO);
      return {
        nodes: prev.nodes,
        edges: prev.edges,
        undoStack,
        canUndo: undoStack.length > 0,
        redoStack,
        canRedo: true,
        selectedNodeId: null,
        isDirty: true,
        loadKey: s.loadKey + 1,
      };
    }),

  redo: () =>
    set((s) => {
      if (s.redoStack.length === 0) return s;
      const redoStack = [...s.redoStack];
      const next = redoStack.pop()!;
      const currentSnapshot: Snapshot = {
        nodes: JSON.parse(JSON.stringify(s.nodes)),
        edges: JSON.parse(JSON.stringify(s.edges)),
      };
      const undoStack = [...s.undoStack, currentSnapshot].slice(-MAX_UNDO);
      return {
        nodes: next.nodes,
        edges: next.edges,
        undoStack,
        canUndo: true,
        redoStack,
        canRedo: redoStack.length > 0,
        selectedNodeId: null,
        isDirty: true,
        loadKey: s.loadKey + 1,
      };
    }),

  loadGraph: (graph) => {
    syncProjectToUrl(graph.id);
    set((s) => ({
      graphId: graph.id,
      graphName: graph.name,
      graphDescription: graph.description ?? '',
      nodes: graph.nodes as CausalNode[],
      edges: graph.edges as CausalEdge[],
      selectedNodeId: null,
      isDirty: false,
      loadKey: s.loadKey + 1,
      undoStack: [],
      canUndo: false,
      redoStack: [],
      canRedo: false,
    }));
  },

  loadTemplate: (templateId) => {
    const tpl = TEMPLATES.find((t) => t.id === templateId);
    if (!tpl) return;
    syncProjectToUrl(null);
    set((s) => ({
      graphId: null,
      graphName: tpl.name,
      graphDescription: '',
      nodes: tpl.nodes as CausalNode[],
      edges: tpl.edges as CausalEdge[],
      selectedNodeId: null,
      isDirty: true,
      loadKey: s.loadKey + 1,
      undoStack: [],
      canUndo: false,
      redoStack: [],
      canRedo: false,
    }));
  },

  setNodes: (nodes) => set({ nodes }),
  setEdges: (edges) => set({ edges }),

  addNode: (type, position) => {
    nodeCounter += 1;
    const id = `node-${Date.now()}-${nodeCounter}`;
    const labels: Record<NodeType, string> = {
      distribution: 'Input Variable',
      formula: 'Formula',
      output: 'Output KPI',
      data_source: 'Data Source',
    };
    const node: CausalNode = {
      id,
      type: 'custom',
      position,
      data: {
        label: labels[type],
        type,
        ...NODE_DEFAULTS[type],
      },
    };
    get().pushUndo();
    set((s) => ({ nodes: [...s.nodes, node], isDirty: true }));
    return node;
  },

  updateNodeData: (nodeId, data) =>
    set((s) => ({
      nodes: s.nodes.map((n) =>
        n.id === nodeId ? { ...n, data: { ...n.data, ...data } } : n,
      ),
      isDirty: true,
    })),

  removeNode: (nodeId) => {
    get().pushUndo();
    set((s) => ({
      nodes: s.nodes.filter((n) => n.id !== nodeId),
      edges: s.edges.filter((e) => e.source !== nodeId && e.target !== nodeId),
      selectedNodeId: s.selectedNodeId === nodeId ? null : s.selectedNodeId,
      isDirty: true,
    }));
  },

  addEdge: (connection) => {
    const edge: CausalEdge = {
      id: `edge-${Date.now()}`,
      source: connection.source!,
      target: connection.target!,
    };
    const state = get();
    const exists = state.edges.some(
      (e) => e.source === edge.source && e.target === edge.target,
    );
    if (exists) return;
    state.pushUndo();
    set((s) => ({ edges: [...s.edges, edge], isDirty: true }));
  },

  removeEdge: (edgeId) => {
    get().pushUndo();
    set((s) => ({
      edges: s.edges.filter((e) => e.id !== edgeId),
      isDirty: true,
    }));
  },

  setSelectedNode: (id) => set({ selectedNodeId: id }),
  setGraphName: (name) => set({ graphName: name, isDirty: true }),
  setGraphDescription: (description) =>
    set({ graphDescription: description, isDirty: true }),

  applyGraphOp: (op) => {
    if (op.op === 'add_node' && op.node) {
      get().pushUndo();
      set((s) => ({ nodes: [...s.nodes, op.node!], isDirty: true }));
    } else if (op.op === 'add_edge' && op.edge) {
      get().pushUndo();
      set((s) => ({ edges: [...s.edges, op.edge!], isDirty: true }));
    } else if (op.op === 'update_node' && op.node_id && op.updates) {
      get().pushUndo();
      set((s) => ({
        nodes: s.nodes.map((n) => {
          if (n.id !== op.node_id) return n;
          const next: NodeData = { ...n.data };
          if (op.updates!.formula !== undefined) {
            next.formula = op.updates!.formula;
          }
          if (op.updates!.distribution !== undefined) {
            next.distribution = {
              ...(n.data.distribution ?? { name: 'norm' }),
              ...op.updates!.distribution,
            } as NodeData['distribution'];
          }
          return { ...n, data: next };
        }),
        isDirty: true,
      }));
    }
  },

  saveGraph: async () => {
    const { graphId, graphName, graphDescription, nodes, edges } = get();
    if (graphId) {
      await graphsApi.update(graphId, {
        name: graphName,
        description: graphDescription,
        nodes: nodes as unknown[],
        edges: edges as unknown[],
      });
    } else {
      const g = await graphsApi.create({
        name: graphName,
        description: graphDescription,
        nodes: nodes as unknown[],
        edges: edges as unknown[],
      });
      set({ graphId: g.id });
      syncProjectToUrl(g.id);
    }
    set({ isDirty: false });
  },

  newGraph: () => {
    syncProjectToUrl(null);
    set((s) => ({
      graphId: null,
      graphName: 'Untitled Model',
      graphDescription: '',
      nodes: [],
      edges: [],
      selectedNodeId: null,
      isDirty: false,
      loadKey: s.loadKey + 1,
      undoStack: [],
      canUndo: false,
      redoStack: [],
      canRedo: false,
    }));
  },
}));
