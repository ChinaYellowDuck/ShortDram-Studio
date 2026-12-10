/**
 * 画布连线与打组动作。
 *
 * 从 `stores/canvas.ts` 抽出（控制主文件行数）。函数接收宿主能力对象，
 * 由 store 传入自身的 refs 与回调。
 */
import canvasApi from '@/api/canvas'
import type { CanvasEdge, CanvasNode } from '@/types/canvas'

export interface GraphHost {
  projectId: string | null
  edges: CanvasEdge[]
  nodes: CanvasNode[]
  selectedNodeIds: string[]
  selectedEdgeIds: string[]
  record: (label: string) => void
  setEdges: (edges: CanvasEdge[]) => void
  setNodes: (nodes: CanvasNode[]) => void
  setSelectedNodes: (ids: string[]) => void
  clearSelectedEdges: () => void
  reload: () => Promise<void>
}

/** 新建连线（后端做类型与环校验，成功后刷新节点状态）。 */
export async function connectAction(
  host: GraphHost,
  sourceNodeId: string,
  sourceHandle: string,
  targetNodeId: string,
  targetHandle: string,
): Promise<CanvasEdge | null> {
  if (!host.projectId) return null
  host.record('新建连线')
  try {
    const edge = await canvasApi.createEdge(host.projectId, {
      source_node_id: sourceNodeId,
      source_handle: sourceHandle,
      target_node_id: targetNodeId,
      target_handle: targetHandle,
    })
    host.setEdges([...host.edges, edge])
    // 后端会标脏目标与其下游，刷新节点状态
    const fresh = await canvasApi.getCanvas(host.projectId)
    host.setNodes(fresh.nodes)
    return edge
  } catch {
    return null
  }
}

/** 批量删除连线。 */
export async function deleteEdgesAction(host: GraphHost, edgeIds: string[]): Promise<void> {
  if (!host.projectId || edgeIds.length === 0) return
  host.record('删除连线')
  host.setEdges(host.edges.filter((edge) => !edgeIds.includes(edge.id)))
  host.clearSelectedEdges()
  const projectId = host.projectId
  try {
    await Promise.all(edgeIds.map((id) => canvasApi.deleteEdge(projectId, id)))
  } catch {
    await host.reload()
  }
}

/** 打组：用 group 容器包裹子集。 */
export async function groupNodesAction(
  host: GraphHost,
  nodeIds: string[],
): Promise<CanvasNode | null> {
  if (!host.projectId || nodeIds.length === 0) return null
  host.record('打组')
  try {
    const group = await canvasApi.createGroup(host.projectId, nodeIds)
    const fresh = await canvasApi.getCanvas(host.projectId)
    host.setNodes(fresh.nodes)
    host.setEdges(fresh.edges)
    host.setSelectedNodes([group.id])
    return group
  } catch {
    return null
  }
}

/** 解组。 */
export async function ungroupAction(host: GraphHost, groupId: string): Promise<void> {
  if (!host.projectId) return
  host.record('解组')
  try {
    await canvasApi.ungroup(host.projectId, groupId)
    const fresh = await canvasApi.getCanvas(host.projectId)
    host.setNodes(fresh.nodes)
    host.setEdges(fresh.edges)
    host.setSelectedNodes([])
  } catch {
    await host.reload()
  }
}
