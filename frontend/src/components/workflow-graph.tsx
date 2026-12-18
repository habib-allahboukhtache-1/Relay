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
    <div className="w-56 rounded-md border border-border bg-surface px-3 py-2 shadow-sm">
      <Handle type="target" position={Position.Left} className="!bg-border" />
      <div className="flex items-start justify-between gap-2">
        <p className="truncate text-sm font-medium">{data.name}</p>
        <span
          className={cn(
            'shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-medium',
            meta.className,
          )}
        >
          {meta.label}
        </span>
      </div>
      <p className="mt-1 truncate font-mono text-[11px] text-muted-foreground">
        {data.taskType}
      </p>
      <Handle type="source" position={Position.Right} className="!bg-border" />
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
    markerEnd: { type: MarkerType.ArrowClosed },
    style: { stroke: 'var(--color-border)' },
  }))

  return { nodes, edges }
}

export function WorkflowGraph({ graph }: { graph: WorkflowGraphData }) {
  const { nodes, edges } = useMemo(() => toFlow(graph), [graph])
  const [selected, setSelected] = useState<RelayNode | null>(null)

  if (graph.nodes.length === 0) {
    return (
      <div className="rounded-md border border-border bg-surface p-6 text-sm text-muted-foreground">
        This workflow version has no steps.
      </div>
    )
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_260px]">
      <div className="h-[460px] overflow-hidden rounded-md border border-border bg-surface">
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
          <Background gap={20} size={1} color="var(--color-border)" />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <aside className="rounded-md border border-border bg-surface p-4">
        <h3 className="text-sm font-semibold">Step inspection</h3>
        {selected ? (
          <dl className="mt-3 space-y-3 text-sm">
            <div>
              <dt className="text-xs text-muted-foreground">Step</dt>
              <dd className="font-medium">{selected.data.name}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Task type</dt>
              <dd className="font-mono text-xs">{selected.data.taskType}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Execution status</dt>
              <dd className="text-xs">
                {selected.data.status ?? 'Not executed in this version'}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Step ID</dt>
              <dd className="break-all font-mono text-xs">{selected.id}</dd>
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
