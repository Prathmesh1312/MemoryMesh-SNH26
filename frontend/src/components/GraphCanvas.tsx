import { useCallback, useEffect, useMemo, useRef } from 'react';
import {
  Background,
  BackgroundVariant,
  BaseEdge,
  Controls,
  EdgeLabelRenderer,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  getBezierPath,
  useEdgesState,
  useNodesState,
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
  type ReactFlowInstance,
} from '@xyflow/react';
import dagre from '@dagrejs/dagre';
import {
  AlertTriangle,
  Box,
  Cpu,
  Database,
  FileCode2,
  Flame,
  LayoutGrid,
  Server,
  ShieldAlert,
} from 'lucide-react';
import { STATUS_META } from '../constants';
import type { ClaimStatus, GraphCounts, GraphEdgeData, GraphNodeData } from '../types';

type EntityFlowNode = Node<{
  label: string;
  entity_type: string;
  active_claims: number;
  has_conflict: boolean;
  has_cascade: boolean;
  isSelected: boolean;
}>;

type ClaimFlowEdge = Edge<{
  claim: GraphEdgeData;
  isSelected: boolean;
  onSelectEdge?: (edge: GraphEdgeData) => void;
}>;

function EntityIcon({ type }: { type: string }) {
  const upper = type.toUpperCase();
  if (upper.includes('SERVER')) return <Server className="w-3.5 h-3.5 text-blue-600" aria-hidden="true" />;
  if (upper.includes('DATA')) return <Database className="w-3.5 h-3.5 text-indigo-600" aria-hidden="true" />;
  if (upper.includes('RUN')) return <FileCode2 className="w-3.5 h-3.5 text-emerald-600" aria-hidden="true" />;
  if (upper.includes('INCIDENT')) return <Flame className="w-3.5 h-3.5 text-amber-600" aria-hidden="true" />;
  if (upper.includes('POLICY')) return <ShieldAlert className="w-3.5 h-3.5 text-rose-600" aria-hidden="true" />;
  if (upper.includes('SERVICE')) return <Cpu className="w-3.5 h-3.5 text-sky-600" aria-hidden="true" />;
  return <Box className="w-3.5 h-3.5 text-slate-500" aria-hidden="true" />;
}

function EntityNode({ data }: NodeProps<EntityFlowNode>) {
  const borderClass = data.has_conflict
    ? 'node-conflict-halo border-red-400'
    : data.has_cascade
      ? 'node-cascade-halo border-amber-400'
      : data.isSelected
        ? 'border-blue-600 ring-2 ring-blue-100'
        : 'border-slate-300 hover:border-slate-400';

  return (
    <div
      className={`px-3.5 py-2.5 rounded-xl bg-white border shadow-sm card-elevate min-w-[180px] max-w-[230px] ${borderClass}`}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!w-2 !h-2 !bg-slate-400 !border-white"
      />
      <div className="flex items-center justify-between gap-2 mb-1">
        <div className="flex items-center gap-1.5 min-w-0">
          <EntityIcon type={data.entity_type} />
          <span className="text-[10px] font-mono uppercase tracking-wider text-slate-500 truncate">
            {data.entity_type}
          </span>
        </div>
        {data.has_conflict && (
          <span className="px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-red-50 text-red-800 border border-red-300">
            ▲ CONFLICT
          </span>
        )}
        {!data.has_conflict && data.has_cascade && (
          <span className="px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-amber-50 text-amber-900 border border-amber-300 flex items-center gap-0.5">
            <AlertTriangle className="w-2.5 h-2.5" aria-hidden="true" />
            IMPACT
          </span>
        )}
      </div>
      <div className="font-semibold text-xs text-slate-900 truncate font-mono">
        {data.label}
      </div>
      {data.active_claims > 0 && (
        <div className="mt-1.5 flex items-center gap-1.5 text-[10px] text-slate-600 font-mono">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-600" aria-hidden="true" />
          <span>
            {data.active_claims} active claim{data.active_claims > 1 ? 's' : ''}
          </span>
        </div>
      )}
      <Handle
        type="source"
        position={Position.Right}
        className="!w-2 !h-2 !bg-emerald-600 !border-white"
      />
    </div>
  );
}

function BiTemporalEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
  markerEnd,
}: EdgeProps<ClaimFlowEdge>) {
  const claim = data?.claim;
  const status: ClaimStatus = claim?.status ?? 'ACTIVE';
  const meta = STATUS_META[status] ?? STATUS_META.ACTIVE;
  const isSelected = Boolean(data?.isSelected);

  const [edgePath, labelX, labelY] = getBezierPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
    curvature: 0.28,
  });

  const edgeClass =
    status === 'CONFLICTED'
      ? 'edge-conflicted'
      : status === 'CASCADE_IMPACTED'
        ? 'edge-cascade'
        : '';

  const scopeEntries = claim?.context_scope ? Object.entries(claim.context_scope) : [];
  const scopeText = scopeEntries.map(([k, v]) => `${k}:${v}`).join(' ');

  return (
    <>
      <BaseEdge
        id={id}
        path={edgePath}
        markerEnd={markerEnd}
        className={edgeClass}
        style={{
          stroke: meta.color,
          strokeWidth: isSelected ? meta.strokeWidth + 1.2 : meta.strokeWidth,
          strokeDasharray:
            meta.strokeDasharray ??
            (status === 'CONFLICTED' ? '6 4' : status === 'CASCADE_IMPACTED' ? '6 4' : undefined),
          opacity: isSelected ? 1 : meta.opacity,
          transition: 'opacity 0.2s, stroke-width 0.2s',
        }}
      />
      <EdgeLabelRenderer>
        <div
          role="button"
          tabIndex={0}
          onClick={(evt) => {
            evt.stopPropagation();
            if (claim && data?.onSelectEdge) {
              data.onSelectEdge(claim);
            }
          }}
          onKeyDown={(evt) => {
            if ((evt.key === 'Enter' || evt.key === ' ') && claim && data?.onSelectEdge) {
              evt.preventDefault();
              data.onSelectEdge(claim);
            }
          }}
          style={{
            position: 'absolute',
            transform: `translate(-50%, -50%) translate(${labelX}px,${labelY}px)`,
            pointerEvents: 'all',
          }}
          className={`nodrag nopan px-2 py-1 rounded-lg border text-[10px] font-mono cursor-pointer transition-all max-w-[215px] shadow-xs ${
            isSelected
              ? 'bg-white border-blue-600 ring-2 ring-blue-100 scale-105 z-50'
              : `bg-white/95 hover:bg-white ${meta.borderClass}`
          }`}
          title={claim?.claim_text}
        >
          <div className="flex items-center gap-1">
            <span style={{ color: meta.color }} aria-hidden="true">
              {meta.symbol}
            </span>
            <span
              className={`font-semibold truncate ${meta.textClass} ${
                meta.strikethrough ? 'line-through opacity-75' : ''
              }`}
            >
              {claim?.predicate}
              {claim?.object_text ? `: ${claim.object_text}` : ''}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2 mt-0.5 text-[9px] text-slate-500">
            <span className="truncate">{scopeText || 'global'}</span>
            <span className="shrink-0 font-semibold text-slate-700">
              {((claim?.confidence ?? 0) * 100).toFixed(0)}%
            </span>
          </div>
        </div>
      </EdgeLabelRenderer>
    </>
  );
}

const nodeTypes = { entity: EntityNode };
const edgeTypes = { bitemporal: BiTemporalEdge };

function applyDagreLayout(
  rawNodes: GraphNodeData[],
  rawEdges: GraphEdgeData[]
): { nodes: EntityFlowNode[]; edges: ClaimFlowEdge[] } {
  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({ rankdir: 'LR', ranksep: 135, nodesep: 75, marginx: 40, marginy: 40 });

  const nodeMap = new Map<string, GraphNodeData>();
  for (const n of rawNodes) {
    nodeMap.set(n.id, n);
  }

  // Synthesize virtual object nodes for attribute claims whose target isn't in rawNodes
  const allNodes: GraphNodeData[] = [...rawNodes];
  const resolvedEdges: GraphEdgeData[] = rawEdges.map((e) => {
    let targetId = e.target;
    if (!targetId || targetId === e.source || !nodeMap.has(targetId)) {
      const synthId = `val::${e.object_text || e.id}`;
      if (!nodeMap.has(synthId)) {
        const synthNode: GraphNodeData = {
          id: synthId,
          label: e.object_text || e.predicate,
          entity_type:
            e.predicate.includes('runtime') || e.object_text.toLowerCase().includes('python')
              ? 'RUNTIME'
              : e.object_text.toLowerCase().includes('postgres')
                ? 'DATABASE'
                : e.predicate.includes('rate')
                  ? 'POLICY'
                  : 'VALUE',
          active_claims: 0,
        };
        nodeMap.set(synthId, synthNode);
        allNodes.push(synthNode);
      }
      targetId = synthId;
    }
    return { ...e, target: targetId };
  });

  // Bug #17: Skip e.is_dependency when counting active_claims per node
  const nodeStats = new Map<string, { active: number; conflict: boolean; cascade: boolean }>();
  for (const e of resolvedEdges) {
    for (const nid of [e.source, e.target]) {
      const cur = nodeStats.get(nid) ?? { active: 0, conflict: false, cascade: false };
      if (!e.is_dependency && e.status === 'ACTIVE') cur.active += 1;
      if (e.status === 'CONFLICTED') cur.conflict = true;
      if (e.status === 'CASCADE_IMPACTED') cur.cascade = true;
      nodeStats.set(nid, cur);
    }
  }

  for (const n of allNodes) {
    g.setNode(n.id, { width: 210, height: 74 });
  }
  for (const e of resolvedEdges) {
    if (g.hasNode(e.source) && g.hasNode(e.target)) {
      g.setEdge(e.source, e.target);
    }
  }

  dagre.layout(g);

  const nodes: EntityFlowNode[] = allNodes.map((n) => {
    const pos = g.node(n.id) ?? { x: 0, y: 0 };
    const stats = nodeStats.get(n.id);
    return {
      id: n.id,
      type: 'entity',
      position: { x: pos.x - 105, y: pos.y - 37 },
      data: {
        label: n.label || n.canonical_name || n.id,
        entity_type: n.entity_type || 'SERVICE',
        active_claims: stats?.active ?? 0,
        has_conflict: Boolean(stats?.conflict),
        has_cascade: Boolean(stats?.cascade),
        isSelected: false,
      },
    };
  });

  const edges: ClaimFlowEdge[] = resolvedEdges.map((e) => {
    const meta = STATUS_META[e.status] ?? STATUS_META.ACTIVE;
    return {
      id: e.id,
      source: e.source,
      target: e.target,
      type: 'bitemporal',
      animated: e.status === 'CONFLICTED',
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: meta.color,
        width: 16,
        height: 16,
      },
      data: {
        claim: e,
        isSelected: false,
      },
    };
  });

  return { nodes, edges };
}

interface GraphCanvasProps {
  rawNodes: GraphNodeData[];
  rawEdges: GraphEdgeData[];
  counts: GraphCounts;
  visibleStatuses: Set<ClaimStatus>;
  selectedEdgeId: string | null;
  selectedNodeId: string | null;
  onSelectEdge: (edge: GraphEdgeData) => void;
  onSelectNode: (nodeId: string, relatedEdges: GraphEdgeData[]) => void;
  onSeedDemo?: () => void;
  isLoading: boolean;
}

export function GraphCanvas({
  rawNodes,
  rawEdges,
  counts,
  visibleStatuses,
  selectedEdgeId,
  selectedNodeId,
  onSelectEdge,
  onSelectNode,
  onSeedDemo,
  isLoading,
}: GraphCanvasProps) {
  const rfInstanceRef = useRef<ReactFlowInstance<EntityFlowNode, ClaimFlowEdge> | null>(null);
  const prevNodeCountRef = useRef<number>(0);

  const filteredEdges = useMemo(
    () => rawEdges.filter((e) => visibleStatuses.has(e.status)),
    [rawEdges, visibleStatuses]
  );

  // Bug #17: Compute Dagre layout ONLY when [rawNodes, filteredEdges] change (NOT on selection!)
  const layouted = useMemo(
    () => applyDagreLayout(rawNodes, filteredEdges),
    [rawNodes, filteredEdges]
  );

  const [nodes, setNodes, onNodesChange] = useNodesState<EntityFlowNode>(layouted.nodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState<ClaimFlowEdge>(layouted.edges);

  // Sync layouted graph into ReactFlow state and fitView when node count changes
  useEffect(() => {
    setNodes(
      layouted.nodes.map((n) => ({
        ...n,
        data: { ...n.data, isSelected: selectedNodeId === n.id },
      }))
    );
    setEdges(
      layouted.edges.map((e) => ({
        ...e,
        data: e.data
          ? { ...e.data, isSelected: selectedEdgeId === e.id, onSelectEdge }
          : e.data,
      }))
    );

    if (layouted.nodes.length !== prevNodeCountRef.current && layouted.nodes.length > 0) {
      prevNodeCountRef.current = layouted.nodes.length;
      window.requestAnimationFrame(() => {
        rfInstanceRef.current?.fitView({ padding: 0.22, duration: 280 });
      });
    } else if (layouted.nodes.length === 0) {
      prevNodeCountRef.current = 0;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layouted, setNodes, setEdges]);

  // Bug #17: Update selection highlight WITHOUT resetting dragged node positions
  useEffect(() => {
    setNodes((prev) =>
      prev.map((n) => {
        const nextSel = selectedNodeId === n.id;
        return n.data.isSelected === nextSel
          ? n
          : { ...n, data: { ...n.data, isSelected: nextSel } };
      })
    );
    setEdges((prev) =>
      prev.map((e) => {
        const nextSel = selectedEdgeId === e.id;
        if (!e.data || e.data.isSelected === nextSel) return e;
        return { ...e, data: { ...e.data, isSelected: nextSel } };
      })
    );
  }, [selectedNodeId, selectedEdgeId, setNodes, setEdges]);

  const handleReLayout = useCallback(() => {
    const fresh = applyDagreLayout(rawNodes, filteredEdges);
    setNodes(
      fresh.nodes.map((n) => ({
        ...n,
        data: { ...n.data, isSelected: selectedNodeId === n.id },
      }))
    );
    setEdges(
      fresh.edges.map((e) => ({
        ...e,
        data: e.data
          ? { ...e.data, isSelected: selectedEdgeId === e.id, onSelectEdge }
          : e.data,
      }))
    );
    window.requestAnimationFrame(() => {
      rfInstanceRef.current?.fitView({ padding: 0.22, duration: 280 });
    });
  }, [rawNodes, filteredEdges, selectedNodeId, selectedEdgeId, setNodes, setEdges]);

  const isEmpty = rawNodes.length === 0 && rawEdges.length === 0;

  return (
    <div className="relative w-full h-full bg-[#F8FAFC]">
      {/* Compact Floating Status Legend Bar (Top-Left) */}
      <div
        aria-label="Claim status summary"
        className="absolute top-3 left-3 z-10 flex flex-wrap items-center gap-1.5 bg-white/95 backdrop-blur-sm border border-slate-200 rounded-xl px-2.5 py-1.5 shadow-sm max-w-[calc(100%-140px)]"
      >
        {(Object.keys(STATUS_META) as ClaimStatus[]).map((status) => {
          const meta = STATUS_META[status];
          const count = counts[status] ?? 0;
          return (
            <div
              key={status}
              className={`flex items-center gap-1 px-2 py-0.5 rounded-md border text-[10px] font-mono ${meta.bgClass} ${meta.borderClass}`}
            >
              <span style={{ color: meta.color }} aria-hidden="true">
                {meta.symbol}
              </span>
              <span className={`${meta.textClass} font-medium ${meta.strikethrough ? 'line-through' : ''}`}>
                {meta.shortLabel}
              </span>
              <span className="text-slate-700 font-bold">{count}</span>
            </div>
          );
        })}
      </div>

      {/* Top-Right Auto-Layout Button */}
      <button
        type="button"
        onClick={handleReLayout}
        className="absolute top-3 right-3 z-10 flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-white hover:bg-slate-50 border border-slate-300 text-[11px] font-medium text-slate-700 transition-colors cursor-pointer shadow-xs"
        title="Re-run Dagre auto-layout"
      >
        <LayoutGrid className="w-3.5 h-3.5 text-blue-600" aria-hidden="true" />
        <span>Auto-Layout</span>
      </button>

      {isEmpty && !isLoading ? (
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center p-8 z-10">
          <div className="w-12 h-12 rounded-2xl bg-white border border-slate-200 flex items-center justify-center mb-3 shadow-xs">
            <Database className="w-6 h-6 text-emerald-600" aria-hidden="true" />
          </div>
          <h3 className="text-base font-semibold text-slate-900 mb-1">
            Knowledge Graph is Empty
          </h3>
          <p className="text-sm text-slate-600 max-w-md leading-relaxed mb-4">
            Run any guided scenario (<span className="font-mono font-semibold text-slate-800">P1–P6</span>) on the left or seed the full 18-event SpectoCloud demo to watch live conflict detection and belief revision.
          </p>
          {onSeedDemo && (
            <button
              type="button"
              onClick={onSeedDemo}
              className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold shadow-xs transition-colors cursor-pointer"
            >
              Seed 18-Event Demo
            </button>
          )}
        </div>
      ) : (
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onInit={(inst) => {
            rfInstanceRef.current = inst;
          }}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          fitView
          fitViewOptions={{ padding: 0.22 }}
          minZoom={0.25}
          maxZoom={2}
          proOptions={{ hideAttribution: true }}
          onEdgeClick={(_, edge) => {
            if (edge.data?.claim) {
              onSelectEdge(edge.data.claim);
            }
          }}
          onNodeClick={(_, node) => {
            const related = rawEdges.filter(
              (e) =>
                e.source === node.id || e.target === node.id || `val::${e.object_text}` === node.id
            );
            onSelectNode(node.id, related);
          }}
        >
          <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="#cbd5e1" />
          <Controls position="bottom-left" className="!mb-3 !ml-3" />
          <MiniMap
            position="bottom-right"
            className="!mb-3 !mr-3"
            nodeColor={(n) => {
              const d = n.data as EntityFlowNode['data'] | undefined;
              if (d?.has_conflict) return '#dc2626';
              if (d?.has_cascade) return '#d97706';
              return '#059669';
            }}
            maskColor="rgba(248, 250, 252, 0.75)"
          />
        </ReactFlow>
      )}
    </div>
  );
}
