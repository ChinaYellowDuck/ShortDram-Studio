/**
 * 画布领域类型（五大节点 + 连线 + 多版 Takes）。
 * M1 阶段先落地类型契约，M2 起由无限画布引擎实际消费。
 */

export type NodeType = 'text' | 'image' | 'video' | 'audio' | 'script' | 'group'

export type NodeStatus = 'idle' | 'running' | 'success' | 'error' | 'stale'

export type MediaType = 'text' | 'image' | 'video' | 'audio' | 'script'

export type DataType = 'text' | 'image' | 'video' | 'audio' | 'script'

export const NODE_TYPE_LABELS: Record<NodeType, string> = {
  text: '文本',
  image: '图片',
  video: '视频',
  audio: '音频',
  script: '脚本',
  group: '分组',
}

export const NODE_TYPE_COLORS: Record<NodeType, string> = {
  text: 'var(--sd-node-text)',
  image: 'var(--sd-node-image)',
  video: 'var(--sd-node-video)',
  audio: 'var(--sd-node-audio)',
  script: 'var(--sd-node-script)',
  group: 'var(--sd-node-group)',
}

export interface NodeTake {
  id: string
  node_id: string
  media_type: MediaType
  content_text: string | null
  file_url: string | null
  thumbnail_url: string | null
  meta: Record<string, unknown>
  duration_ms: number | null
  is_selected: boolean
  created_at: string
}

export interface CanvasNode {
  id: string
  project_id: string
  node_type: NodeType
  title: string
  position_x: number
  position_y: number
  width: number | null
  height: number | null
  parent_group_id: string | null
  config: Record<string, unknown>
  output: Record<string, unknown>
  status: NodeStatus
  error_message: string | null
  selected_take_id: string | null
  z_index: number
  locked: boolean
  collapsed: boolean
  created_at: string
  updated_at: string
  takes?: NodeTake[]
}

export interface CanvasEdge {
  id: string
  project_id: string
  source_node_id: string
  source_handle: string
  target_node_id: string
  target_handle: string
  data_type: DataType
  created_at: string
  updated_at: string
}

export interface CanvasSnapshot {
  project_id: string
  project_name: string
  viewport: Record<string, unknown>
  nodes: CanvasNode[]
  edges: CanvasEdge[]
}

/** 节点运行进度（由 stores/canvas + useJobPolling 提供，供节点组件展示）。 */
export interface NodeProgress {
  status: import('./job').JobStatus
  progress: number
  stage: string
  error: string | null
  running: boolean
}
