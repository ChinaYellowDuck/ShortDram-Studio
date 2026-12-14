/** 资产库 API（含文件上传）。 */
import http from './http'
import type { PageResponse } from '@/types/common'
import type {
  Asset,
  AssetCreatePayload,
  AssetUpdatePayload,
  AssetUploadResponse,
} from '@/types/asset'

export interface AssetListParams {
  project_id?: string | null
  asset_type?: string | null
  keyword?: string | null
  include_global?: boolean
  limit?: number
  offset?: number
}

export const assetsApi = {
  /** 资产列表。 */
  async list(params: AssetListParams = {}): Promise<PageResponse<Asset>> {
    const { data } = await http.get<PageResponse<Asset>>('/assets', { params })
    return data
  },

  /** 新建资产。 */
  async create(payload: AssetCreatePayload): Promise<Asset> {
    const { data } = await http.post<Asset>('/assets', payload)
    return data
  },

  /** 更新资产。 */
  async update(assetId: string, payload: AssetUpdatePayload): Promise<Asset> {
    const { data } = await http.patch<Asset>(`/assets/${assetId}`, payload)
    return data
  },

  /** 删除资产。 */
  async remove(assetId: string, deleteFile = false): Promise<void> {
    await http.delete(`/assets/${assetId}`, { params: { delete_file: deleteFile } })
  },

  /** 上传素材文件（可选同时创建资产记录）。 */
  async upload(
    file: File,
    options: {
      projectId?: string | null
      assetType?: string | null
      name?: string | null
      description?: string | null
      /** v1.1：上传时一并保存视觉锚点 */
      visualAnchor?: string | null
    } = {},
    onProgress?: (percent: number) => void,
  ): Promise<AssetUploadResponse> {
    const form = new FormData()
    form.append('file', file)
    if (options.projectId) form.append('project_id', options.projectId)
    if (options.assetType) form.append('asset_type', options.assetType)
    if (options.name) form.append('name', options.name)
    if (options.description) form.append('description', options.description)
    if (options.visualAnchor) form.append('visual_anchor', options.visualAnchor)

    const { data } = await http.post<AssetUploadResponse>('/assets/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      onUploadProgress: (event) => {
        if (onProgress && event.total) {
          onProgress(Math.round((event.loaded / event.total) * 100))
        }
      },
    })
    return data
  },
}

export default assetsApi
