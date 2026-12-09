/** 多模态模型配置类型（与后端 schemas/provider_config.py 对应）。 */

export type ProviderCategory = 'text' | 'image' | 'video' | 'audio'

export const PROVIDER_CATEGORIES: ProviderCategory[] = ['text', 'image', 'video', 'audio']

export interface ProviderConfig {
  id: string
  name: string
  category: ProviderCategory | string
  provider: string
  model_name: string | null
  base_url: string | null
  api_key_masked: string
  has_api_key: boolean
  is_default: boolean
  enabled: boolean
  extra: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface ProviderConfigCreatePayload {
  name: string
  category: ProviderCategory
  provider: string
  model_name?: string | null
  base_url?: string | null
  api_key?: string | null
  is_default?: boolean
  enabled?: boolean
  extra?: Record<string, unknown>
}

export interface ProviderConfigUpdatePayload {
  name?: string
  category?: ProviderCategory
  provider?: string
  model_name?: string | null
  base_url?: string | null
  api_key?: string | null
  is_default?: boolean
  enabled?: boolean
  extra?: Record<string, unknown>
}

export interface ProviderCatalogItem {
  provider: string
  label: string
  categories: ProviderCategory[]
  requires_api_key: boolean
  default_base_url: string | null
  description: string
}

export interface ProviderCatalogResponse {
  items: ProviderCatalogItem[]
}

export const CATEGORY_LABELS: Record<ProviderCategory, string> = {
  text: '文本模型',
  image: '图片模型',
  video: '视频模型',
  audio: '音频模型',
}

export const CATEGORY_ICONS: Record<ProviderCategory, string> = {
  text: '📝',
  image: '🖼️',
  video: '🎬',
  audio: '🎵',
}
