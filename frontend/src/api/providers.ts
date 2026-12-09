/** 多模态模型配置 API。 */
import http from './http'
import type {
  ProviderCatalogItem,
  ProviderCatalogResponse,
  ProviderConfig,
  ProviderConfigCreatePayload,
  ProviderConfigUpdatePayload,
} from '@/types/provider'

export const providersApi = {
  /** 内置供应商目录。 */
  async catalog(): Promise<ProviderCatalogItem[]> {
    const { data } = await http.get<ProviderCatalogResponse>('/providers/catalog')
    return data.items
  },

  /** 配置列表（可按类别过滤）。 */
  async list(category?: string): Promise<ProviderConfig[]> {
    const { data } = await http.get<ProviderConfig[]>('/providers', {
      params: category ? { category } : undefined,
    })
    return data
  },

  /** 新建配置（api_key 传明文，服务端加密落盘）。 */
  async create(payload: ProviderConfigCreatePayload): Promise<ProviderConfig> {
    const { data } = await http.post<ProviderConfig>('/providers', payload)
    return data
  },

  /** 更新配置。 */
  async update(configId: string, payload: ProviderConfigUpdatePayload): Promise<ProviderConfig> {
    const { data } = await http.patch<ProviderConfig>(`/providers/${configId}`, payload)
    return data
  },

  /** 设为该类别默认配置。 */
  async setDefault(configId: string): Promise<ProviderConfig> {
    const { data } = await http.post<ProviderConfig>(`/providers/${configId}/default`)
    return data
  },

  /** 删除配置。 */
  async remove(configId: string): Promise<void> {
    await http.delete(`/providers/${configId}`)
  },

  /** 初始化四类 mock 默认配置。 */
  async seedMockDefaults(): Promise<ProviderConfig[]> {
    const { data } = await http.post<ProviderConfig[]>('/providers/seed-mock')
    return data
  },
}

export default providersApi
