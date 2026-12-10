/** 画布图状态类型与快照克隆工具（供 stores/canvas 与执行 composable 共用）。 */
import type { CanvasEdge, CanvasNode } from '@/types/canvas'
import type { Viewport } from '@/types/project'

export interface CanvasGraphState {
  nodes: CanvasNode[]
  edges: CanvasEdge[]
}

/** 深拷贝图状态（节点 config 也要复制，避免撤销栈被后续改动污染）。 */
export function cloneGraph(state: CanvasGraphState): CanvasGraphState {
  return {
    nodes: state.nodes.map((node) => ({ ...node, config: { ...node.config } })),
    edges: state.edges.map((edge) => ({ ...edge })),
  }
}

/** 把后端的 viewport 原始对象安全转成强类型视口。 */
export function toViewport(raw: Record<string, unknown> | undefined | null): Viewport {
  const source = raw ?? {}
  return {
    x: Number(source.x ?? 0) || 0,
    y: Number(source.y ?? 0) || 0,
    zoom: Number(source.zoom ?? 1) || 1,
  }
}
