/** 通用 API 类型：分页、错误响应。 */

export interface PageMeta {
  total: number
  limit: number
  offset: number
}

export interface PageResponse<T> {
  items: T[]
  meta: PageMeta
}

export interface ApiErrorBody {
  code: string
  message: string
  details?: Record<string, unknown> | null
}

export interface MessageResponse {
  message: string
}

export interface HealthResponse {
  status: string
  app_name: string
  app_version: string
  environment: string
  database: string
}
