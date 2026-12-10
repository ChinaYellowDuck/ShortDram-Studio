/** 工作流模板类型（与后端 schemas/template.py 对应）。 */

export type TemplateCategory = 'character' | 'storyboard' | 'custom'

export type SaveSource = 'group' | 'canvas' | 'nodes'

export interface TemplateNodeSpec {
  node_type: string
  title: string
  position_x: number
  position_y: number
  config: Record<string, unknown>
}

export interface TemplateEdgeSpec {
  source_index: number
  source_handle: string
  target_index: number
  target_handle: string
}

export interface WorkflowTemplate {
  id: string
  name: string
  description: string | null
  category: string
  graph_snapshot: {
    nodes?: TemplateNodeSpec[]
    edges?: TemplateEdgeSpec[]
  }
  cover_url: string | null
  is_builtin: boolean
  created_at: string
  updated_at: string
}

export interface TemplateSummary {
  id: string
  name: string
  description: string | null
  category: string
  cover_url: string | null
  is_builtin: boolean
  node_count: number
  edge_count: number
  created_at: string
}

export interface TemplateCreatePayload {
  name: string
  description?: string | null
  category?: TemplateCategory
  source?: SaveSource
  group_id?: string | null
  node_ids?: string[]
  include_edges?: boolean
}

export interface TemplateApplyPayload {
  offset_x?: number
  offset_y?: number
}

export interface TemplateApplyResponse {
  template_id: string
  template_name: string
  node_count: number
  edge_count: number
  created_node_ids: string[]
  errors: Record<string, unknown>[]
}

export interface TemplateInstantiatePayload extends TemplateApplyPayload {
  project_name?: string
}

export interface TemplateInstantiateResponse {
  project_id: string
  project_name: string
  node_count: number
  edge_count: number
}

export const TEMPLATE_CATEGORY_LABELS: Record<string, string> = {
  character: '角色一致性',
  storyboard: '分镜生视频',
  custom: '自定义',
}
