/**
 * 画布节点 CRUD 动作（新建 / 更新 / 移动 / 删除 / 复制）。
 *
 * 从 `stores/canvas.ts` 抽出（控制主文件行数）。宿主通过 `NodeHost` 提供
 * 状态读写与历史记录能力。
 */
import canvasApi, { type NodePosition } from '@/api/canvas'
import type { CanvasNode, NodeType } from '@/types/canvas'

export interface NodeHost {
  projectId: string | null
  nodes: CanvasNode[]
  edges: import('@/types/canvas').CanvasEdge[]
  record: (label: string) => void
  setNodes: (nodes: CanvasNode[]) => void
  setEdges: (edges: import('@/types/canvas').CanvasEdge[]) => void
  setSelectedNodes: (ids: string[]) => void
  clearSelectedEdges: () => void
  reload: () => Promise<void>
  rollbackRecord: () => void
}

/** 新建节点。 */
export async function createNodeAction(
  host: NodeHost,
  nodeType: NodeType,
  position: { x: number; y: number },
  options: { title?: string; config?: Record<string, unknown> } = {},
): Promise<CanvasNode | null> {
  if (!host.projectId) return null
  host.record('新建节点')
  try {
    const created = await canvasApi.createNode(host.projectId, {
      node_type: nodeType,
      position_x: position.x,
      position_y: position.y,
      title: options.title ?? '',
      config: options.config ?? {},
    })
    host.setNodes([...host.nodes, created])
    host.setSelectedNodes([created.id])
    host.clearSelectedEdges()
    return created
  } catch {
    host.rollbackRecord()
    return null
  }
}

/** 更新节点（乐观更新，失败回滚）。 */
export async function updateNodeAction(
  host: NodeHost,
  nodeId: string,
  changes: Partial<CanvasNode>,
  options: { record?: boolean } = { record: true },
): Promise<void> {
  if (!host.projectId) return
  const index = host.nodes.findIndex((node) => node.id === nodeId)
  if (index < 0) return
  if (options.record !== false) host.record('更新节点')

  const before = { ...host.nodes[index] }
  const next = [...host.nodes]
  next[index] = { ...before, ...changes }
  host.setNodes(next)
  try {
    const updated = await canvasApi.updateNode(host.projectId, nodeId, changes)
    const latest = [...host.nodes]
    const targetIndex = latest.findIndex((node) => node.id === nodeId)
    if (targetIndex >= 0) latest[targetIndex] = updated
    host.setNodes(latest)
  } catch {
    const rollback = [...host.nodes]
    const targetIndex = rollback.findIndex((node) => node.id === nodeId)
    if (targetIndex >= 0) rollback[targetIndex] = before
    host.setNodes(rollback)
  }
}

/** 删除节点（本地先删，失败则整图重载）。 */
export async function deleteNodesAction(host: NodeHost, nodeIds: string[]): Promise<void> {
  if (!host.projectId || nodeIds.length === 0) return
  const projectId = host.projectId
  host.record('删除节点')

  const removedEdgeIds = new Set(
    host.edges
      .filter(
        (edge) => nodeIds.includes(edge.source_node_id) || nodeIds.includes(edge.target_node_id),
      )
      .map((edge) => edge.id),
  )
  host.setNodes(host.nodes.filter((node) => !nodeIds.includes(node.id)))
  host.setEdges(host.edges.filter((edge) => !removedEdgeIds.has(edge.id)))
  host.setSelectedNodes([])
  host.clearSelectedEdges()

  try {
    if (nodeIds.length === 1) {
      await canvasApi.deleteNode(projectId, nodeIds[0])
    } else {
      await canvasApi.batchDeleteNodes(projectId, nodeIds)
    }
  } catch {
    await host.reload()
  }
}

/** 复制节点分支（裂变抽卡）。 */
export async function duplicateNodeAction(
  host: NodeHost,
  nodeId: string,
): Promise<CanvasNode | null> {
  if (!host.projectId) return null
  const projectId = host.projectId
  host.record('复制节点')
  try {
    const clone = await canvasApi.duplicateNode(projectId, nodeId)
    host.setNodes([...host.nodes, clone])
    // 复制可能带回新的入边，重新拉取一次保证一致
    const fresh = await canvasApi.getCanvas(projectId)
    host.setEdges(fresh.edges)
    return clone
  } catch {
    return null
  }
}

/** 批量持久化节点坐标。 */
export async function moveNodesAction(
  host: NodeHost,
  positions: NodePosition[],
): Promise<void> {
  if (!host.projectId || positions.length === 0) return
  await canvasApi.moveNodes(host.projectId, positions)
}

/** 从资产库实例化节点（v1.1：节点已就绪，无需再运行）。 */
export async function createNodeFromAssetAction(
  host: NodeHost,
  assetId: string,
  position: { x: number; y: number },
  title?: string | null,
): Promise<CanvasNode | null> {
  if (!host.projectId) return null
  host.record('从资产放入画布')
  try {
    const node = await canvasApi.createNodeFromAsset(host.projectId, {
      asset_id: assetId,
      position_x: Math.round(position.x),
      position_y: Math.round(position.y),
      title: title ?? null,
    })
    host.setNodes([...host.nodes, node])
    host.setSelectedNodes([node.id])
    host.clearSelectedEdges()
    return node
  } catch {
    host.rollbackRecord()
    return null
  }
}
