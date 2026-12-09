/** 项目领域类型定义（与后端 schemas/project.py 一一对应）。 */

export interface Viewport {
  x: number
  y: number
  zoom: number
}

export interface Project {
  id: string
  name: string
  description: string | null
  cover_url: string | null
  viewport: Viewport
  settings: Record<string, unknown>
  sort_order: number
  created_at: string
  updated_at: string
}

export interface ProjectListItem extends Project {
  node_count: number
  edge_count: number
  asset_count: number
}

export interface ProjectCreatePayload {
  name: string
  description?: string | null
  cover_url?: string | null
  viewport?: Viewport
}

export interface ProjectUpdatePayload {
  name?: string
  description?: string | null
  cover_url?: string | null
  viewport?: Viewport
  settings?: Record<string, unknown>
  sort_order?: number
}
