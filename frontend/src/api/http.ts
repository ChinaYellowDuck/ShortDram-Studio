/**
 * Axios 实例与统一错误处理。
 *
 * - 开发环境通过 Vite 代理转发 `/api` 与 `/media` 到后端；
 * - 后端统一错误体 `{ code, message, details }` 会被转换为 ApiError。
 */
import axios, { type AxiosError, type AxiosInstance } from 'axios'
import { ElMessage } from 'element-plus'

import type { ApiErrorBody } from '@/types/common'

export class ApiError extends Error {
  readonly code: string
  readonly status: number
  readonly details?: Record<string, unknown> | null

  constructor(message: string, code: string, status: number, details?: Record<string, unknown> | null) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.details = details
  }
}

const baseURL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

export const http: AxiosInstance = axios.create({
  baseURL,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})

http.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorBody>) => {
    if (error.code === 'ERR_CANCELED') {
      return Promise.reject(error)
    }

    const status = error.response?.status ?? 0
    const body = error.response?.data
    const message =
      body?.message ??
      (error.code === 'ECONNABORTED'
        ? '请求超时，请稍后重试'
        : status === 0
          ? '无法连接后端服务，请确认后端已启动'
          : '请求失败')
    const code = body?.code ?? 'network_error'

    // 全局提示（页面可自行 try/catch 覆盖交互）
    ElMessage.error(message)

    return Promise.reject(new ApiError(message, code, status, body?.details))
  },
)

export default http
