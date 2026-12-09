/** 健康检查 API。 */
import http from './http'
import type { HealthResponse } from '@/types/common'

export const systemApi = {
  /** 后端健康检查。 */
  async health(): Promise<HealthResponse> {
    const { data } = await http.get<HealthResponse>('/health')
    return data
  },
}

export default systemApi
