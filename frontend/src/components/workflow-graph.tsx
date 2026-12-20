'use client'

import { useMemo, useState } from 'react'
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'

import type { StepStatus, WorkflowGraph as WorkflowGraphData } from '@/lib/workflows-api'
import { cn } from '@/lib/utils'

interface RelayNodeData extends Record<string, unknown> {
  name: string
  taskType: string
  status: StepStatus | null
}

type RelayNode = Node<RelayNodeData, 'relay'>

const statusMeta: Record<
  StepStatus,
  { label: string; className: string }
> = {
  PENDING: { label: 'Pending', className: 'border-border text-muted-foreground' },
  SCHEDULED: { label: 'Scheduled', className: 'border-secondary/50 text-secondary' },
  RUNNING: { label: 'Running', className: 'border-secondary text-secondary' },
  COMPLETED: { label: 'Completed', className: 'border-primary/50 text-primary' },
  FAILED: { label: 'Failed', className: 'border-destructive/60 text-destructive' },
  SKIPPED: { label: 'Skipped', className: 'border-warning/50 text-warning' },
  CANCELLED: { label: 'Cancelled', className: 'border-border text-muted-foreground' },
}

function RelayNodeView({ data }: NodeProps<RelayNode>) {
  const meta = data.status
    ? statusMeta[data.status]
    : { label: 'Not executed', className: 'border-border text-muted-foreground' }

  return (
    <div
      className={cn(
        'relative w-60 overflow-hidden rounded-xl border border-border bg-surface/80 px-3.5 py-3 shadow-[inset_0_1px_0_rgba(255,255,255,0.06),0_20px_50px_-32px_rgba(0,0,0,0.9)] backdrop-blur-xl',
        data.status === 'FAILED' && 'border-destructive/50',
        data.status === 'COMPLETED' && 'border-primary/40',
      )}
    >
      <div
        aria-hidden="true"
        className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-primary/70 to-transparent"
      />
      <Handle
        type="target"
        position={Position.Left}
        className="!h-2 !w-2 !border-0 !bg-primary"
      />
      <div className="flex items-start justify-between gap-2">
        <p className="truncate text-sm font-medium">{data.name}</p>
        <span
          className={cn(
            'shrink-0 rounded-full border bg-surface-raised/60 px-2 py-0.5 font-mono text-[9px] font-medium uppercase tracking-[0.08em]',
            meta.className,
          )}
        >
          {meta.label}
        </span>
      </div>
      <p className="mt-1.5 truncate font-mono text-[11px] text-muted-foreground">
        {data.taskType}
      </p>
      <Handle
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-0 !bg-secondary"
      />
    </div>
  )
}

const nodeTypes = { relay: RelayNodeView }

function toFlow(graph: WorkflowGraphData): { nodes: RelayNode[]; edges: Edge[] } {
  const prerequisites = new Map<string, string[]>(
    graph.nodes.map((node) => [node.id, []]),
  )
  for (const edge of graph.edges) {
    prerequisites.get(edge.target)?.push(edge.source)
  }

  const depthCache = new Map<string, number>()
  const depth = (id: string): number => {
    const cached = depthCache.get(id)
    if (cached !== undefined) return cached
    const dependencies = prerequisites.get(id) ?? []
    const value = dependencies.length === 0 ? 0 : 1 + Math.max(...dependencies.map(depth))
    depthCache.set(id, value)
    return value
  }

  const rows = new Map<number, number>()
  const nodes: RelayNode[] = graph.nodes.map((node) => {
    const column = depth(node.id)
    const row = rows.get(column) ?? 0
    rows.set(column, row + 1)
    return {
      id: node.id,
      type: 'relay',
      position: { x: column * 280, y: row * 130 },
      data: {
        name: node.name,
        taskType: node.task_type,
        status: node.status,
      },
    }
  })

  const edges: Edge[] = graph.edges.map((edge) => ({
    id: `${edge.source}-${edge.target}`,
    source: edge.source,
    target: edge.target,
    markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--color-secondary)' },
    style: {
      stroke: 'color-mix(in oklab, var(--color-secondary) 42%, transparent)',
      strokeWidth: 1.5,
    },
  }))

  return { nodes, edges }
}

export function WorkflowGraph({ graph }: { graph: WorkflowGraphData }) {
  const { nodes, edges } = useMemo(() => toFlow(graph), [graph])
  const [selected, setSelected] = useState<RelayNode | null>(null)

  if (graph.nodes.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-border bg-surface/35 p-6 text-sm text-muted-foreground backdrop-blur-sm">
        This workflow version has no steps.
      </div>
    )
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_270px]">
      <div className="h-[460px] overflow-hidden rounded-xl border border-border bg-surface/35 shadow-[inset_0_1px_0_rgba(255,255,255,0.04)] backdrop-blur-sm">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          fitView
          minZoom={0.3}
          maxZoom={1.6}
          nodesDraggable={false}
          onNodeClick={(_, node) => setSelected(node as RelayNode)}
          onPaneClick={() => setSelected(null)}
        >
          <Background gap={22} size={1} color="var(--color-border)" />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <aside className="glass-panel rounded-xl p-4">
        <h3 className="text-sm font-semibold">Step inspection</h3>
        {selected ? (
          <dl className="mt-3 space-y-3 text-sm">
            <div>
              <dt className="technical-label">Step</dt>
              <dd className="mt-1 font-medium">{selected.data.name}</dd>
            </div>
            <div>
              <dt className="technical-label">Task type</dt>
              <dd className="mt-1 font-mono text-xs">{selected.data.taskType}</dd>
            </div>
            <div>
              <dt className="technical-label">Execution status</dt>
              <dd className="mt-1 text-xs">
                {selected.data.status ?? 'Not executed in this version'}
              </dd>
            </div>
            <div>
              <dt className="technical-label">Step ID</dt>
              <dd className="mt-1 break-all font-mono text-xs">{selected.id}</dd>
            </div>
          </dl>
        ) : (
          <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
            Select a node to inspect it. Drag the canvas to pan, scroll to zoom.
          </p>
        )}
      </aside>
    </div>
  )
}
