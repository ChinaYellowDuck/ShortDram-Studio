/** 资产库类型（与后端 schemas/asset.py 对应）。 */

export type AssetType = 'character' | 'scene' | 'prop' | 'audio'

export const ASSET_TYPES: AssetType[] = ['character', 'scene', 'prop', 'audio']

export interface Asset {
  id: string
  project_id: string | null
  asset_type: AssetType | string
  name: string
  description: string | null
  visual_anchor: string | null
  file_url: string | null
  thumbnail_url: string | null
  extra: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface AssetCreatePayload {
  project_id?: string | null
  asset_type: AssetType
  name: string
  description?: string | null
  visual_anchor?: string | null
  file_url?: string | null
  thumbnail_url?: string | null
  extra?: Record<string, unknown>
}

export interface AssetUpdatePayload {
  asset_type?: AssetType
  name?: string
  description?: string | null
  visual_anchor?: string | null
  file_url?: string | null
  thumbnail_url?: string | null
  /** v1.1：切换作用域（null = 全局复用，具体项目 ID = 该项目专属） */
  project_id?: string | null
  extra?: Record<string, unknown>
}

export interface AssetUploadResponse {
  file_url: string
  relative_path: string
  filename: string
  content_type: string | null
  size: number
  asset: Asset | null
}

export const ASSET_TYPE_LABELS: Record<AssetType, string> = {
  character: '角色',
  scene: '场景',
  prop: '道具',
  audio: '音频',
}
