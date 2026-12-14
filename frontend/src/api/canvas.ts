/** 画布 API（节点 / 连线 / 打组 / 视口）。 */
import http from './http'
import type {
  CanvasEdge,
  CanvasNode,
  CanvasSnapshot,
  DataType,
  NodeStatus,
  NodeType,
} from '@/types/canvas'
import type { Project, Viewport } from '@/types/project'

export interface NodeCreatePayload {
  node_type: NodeType
  title?: string
  position_x?: number
  position_y?: number
  width?: number | null
  height?: number | null
  parent_group_id?: string | null
  config?: Record<string, unknown>
  z_index?: number
}

export interface NodeUpdatePayload {
  title?: string
  node_type?: NodeType
  position_x?: number
  position_y?: number
  width?: number | null
  height?: number | null
  parent_group_id?: string | null
  config?: Record<string, unknown>
  output?: Record<string, unknown>
  status?: NodeStatus
  error_message?: string | null
  selected_take_id?: string | null
  z_index?: number
  locked?: boolean
  collapsed?: boolean
}

export interface EdgeCreatePayload {
  source_node_id: string
  source_handle: string
  target_node_id: string
  target_handle: string
}

export interface NodePosition {
  id: string
  position_x: number
  position_y: number
}

export interface DuplicatePayload {
  offset_x?: number
  offset_y?: number
  target_node_id?: string | null
  target_handle?: string | null
}

export interface CreateNodeFromAssetPayload {
  asset_id: string
  position_x?: number
  position_y?: number
  title?: string | null
}

const base = (projectId: string) => `/projects/${projectId}`

export const canvasApi = {
  /** 读取整张画布（项目 + 节点 + 连线 + takes）。 */
  async getCanvas(projectId: string): Promise<CanvasSnapshot> {
    const { data } = await http.get<CanvasSnapshot>(`${base(projectId)}/canvas`)
    return data
  },

  /** 保存视口。 */
  async saveViewport(projectId: string, viewport: Viewport): Promise<Project> {
    const { data } = await http.put<Project>(`${base(projectId)}/viewport`, viewport)
    return data
  },

  /** 新建节点。 */
  async createNode(projectId: string, payload: NodeCreatePayload): Promise<CanvasNode> {
    const { data } = await http.post<CanvasNode>(`${base(projectId)}/nodes`, payload)
    return data
  },

  /** 更新节点。 */
  async updateNode(
    projectId: string,
    nodeId: string,
    payload: NodeUpdatePayload,
  ): Promise<CanvasNode> {
    const { data } = await http.patch<CanvasNode>(`${base(projectId)}/nodes/${nodeId}`, payload)
    return data
  },

  /** 批量移动节点。 */
  async moveNodes(projectId: string, positions: NodePosition[]): Promise<CanvasNode[]> {
    const { data } = await http.put<CanvasNode[]>(`${base(projectId)}/nodes/move`, { positions })
    return data
  },

  /** 复制节点分支。 */
  async duplicateNode(
    projectId: string,
    nodeId: string,
    payload: DuplicatePayload = {},
  ): Promise<CanvasNode> {
    const { data } = await http.post<CanvasNode>(
      `${base(projectId)}/nodes/${nodeId}/duplicate`,
      payload,
    )
    return data
  },

  /** 从资产库实例化画布节点（v1.1：节点已就绪，自带选中 Take）。 */
  async createNodeFromAsset(
    projectId: string,
    payload: CreateNodeFromAssetPayload,
  ): Promise<CanvasNode> {
    const { data } = await http.post<CanvasNode>(
      `${base(projectId)}/canvas/nodes/from-asset`,
      payload,
    )
    return data
  },

  /** 删除节点。 */
  async deleteNode(projectId: string, nodeId: string): Promise<void> {
    await http.delete(`${base(projectId)}/nodes/${nodeId}`)  },

  /** 批量删除节点。 */
  async batchDeleteNodes(projectId: string, nodeIds: string[]): Promise<void> {
    await http.post(`${base(projectId)}/nodes/batch-delete`, { node_ids: nodeIds })
  },

  /** 新建连线。 */
  async createEdge(projectId: string, payload: EdgeCreatePayload): Promise<CanvasEdge> {
    const { data } = await http.post<CanvasEdge>(`${base(projectId)}/edges`, payload)
    return data
  },

  /** 删除连线。 */
  async deleteEdge(projectId: string, edgeId: string): Promise<void> {
    await http.delete(`${base(projectId)}/edges/${edgeId}`)
  },

  /** 打组。 */
  async createGroup(
    projectId: string,
    nodeIds: string[],
    title?: string,
  ): Promise<CanvasNode> {
    const { data } = await http.post<CanvasNode>(`${base(projectId)}/groups`, {
      node_ids: nodeIds,
      ...(title ? { title } : {}),
    })
    return data
  },

  /** 解组。 */
  async ungroup(projectId: string, groupId: string): Promise<void> {
    await http.post(`${base(projectId)}/groups/${groupId}/ungroup`, {})
  },
}

/** 端口类型映射（与后端 engine/dag.py 保持一致，供前端连线校验与 UI 着色）。 */
export const NODE_PORTS: Record<
  NodeType,
  { inputs: Record<string, DataType>; outputs: Record<string, DataType> }
> = {
  text: { inputs: { text_in: 'text' }, outputs: { text_out: 'text' } },
  image: {
    inputs: { prompt_in: 'text', ref_images: 'image' },
    outputs: { image_out: 'image' },
  },
  video: {
    inputs: {
      prompt_in: 'text',
      first_frame: 'image',
      last_frame: 'image',
      ref_images: 'image',
    },
    outputs: { video_out: 'video' },
  },
  audio: { inputs: { text_in: 'text' }, outputs: { audio_out: 'audio' } },
  script: { inputs: { text_in: 'text' }, outputs: { shots_out: 'script' } },
  group: { inputs: {}, outputs: {} },
}

/** 目标端口可接受的源数据类型（与后端 ACCEPTED_SOURCE_TYPES 一致）。 */
export const ACCEPTED_SOURCE_TYPES: Record<DataType, DataType[]> = {
  text: ['text', 'script'],
  image: ['image'],
  video: ['video'],
  audio: ['audio'],
  script: ['script'],
}

/** 输出端口数据类型。 */
export function outputType(nodeType: NodeType, handle: string): DataType | null {
  return NODE_PORTS[nodeType]?.outputs[handle] ?? null
}

/** 输入端口期望类型。 */
export function inputType(nodeType: NodeType, handle: string): DataType | null {
  return NODE_PORTS[nodeType]?.inputs[handle] ?? null
}

/** 前端即时连线合法性校验（后端仍会二次校验）。 */
export function isConnectionAllowed(
  sourceNodeType: NodeType,
  sourceHandle: string,
  targetNodeType: NodeType,
  targetHandle: string,
): boolean {
  if (sourceNodeType === 'group' || targetNodeType === 'group') return false
  const from = outputType(sourceNodeType, sourceHandle)
  const to = inputType(targetNodeType, targetHandle)
  if (!from || !to) return false
  return ACCEPTED_SOURCE_TYPES[to]?.includes(from) ?? false
}

export default canvasApi
