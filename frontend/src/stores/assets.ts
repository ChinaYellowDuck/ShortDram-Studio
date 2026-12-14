/**
 * 资产库状态管理（v1.1-1）。
 *
 * 支持项目/全局双作用域、按类型与关键词筛选，上传/编辑/删除后自动刷新，
 * 供画布左侧资产抽屉与全局资产库页面共用。
 */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { assetsApi, type AssetListParams } from '@/api/assets'
import type {
  Asset,
  AssetCreatePayload,
  AssetType,
  AssetUpdatePayload,
} from '@/types/asset'

export type AssetFilterType = 'all' | AssetType
export type AssetScope = 'all' | 'project' | 'global'

export const useAssetsStore = defineStore('assets', () => {
  const items = ref<Asset[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  const filterType = ref<AssetFilterType>('all')
  const scope = ref<AssetScope>('all')
  const keyword = ref('')
  /** 当前上下文项目（画布内会传入；全局页面可为空） */
  const currentProjectId = ref<string | null>(null)

  /** 前端侧过滤（类型 / 作用域 / 关键词），避免每敲一个字就打接口。 */
  const filteredItems = computed(() => {
    const query = keyword.value.trim().toLowerCase()
    return items.value.filter((asset) => {
      if (filterType.value !== 'all' && asset.asset_type !== filterType.value) return false
      if (scope.value === 'global' && asset.project_id !== null) return false
      if (scope.value === 'project' && asset.project_id === null) return false
      if (!query) return true
      const haystack =
        `${asset.name} ${asset.description ?? ''} ${asset.visual_anchor ?? ''}`.toLowerCase()
      return haystack.includes(query)
    })
  })

  /** 仅角色类资产（供 Copilot 场景提示）。 */
  const characters = computed(() =>
    items.value.filter((asset) => asset.asset_type === 'character'),
  )

  const isEmpty = computed(() => !loading.value && filteredItems.value.length === 0)

  function buildParams(projectId?: string | null): AssetListParams {
    const params: AssetListParams = { limit: 500, include_global: true }
    if (projectId) params.project_id = projectId
    return params
  }

  /** 拉取资产列表；传入 projectId 时同时包含该项目与全局资产。 */
  async function fetchAssets(projectId?: string | null) {
    const target = projectId === undefined ? currentProjectId.value : projectId
    currentProjectId.value = target ?? null

    loading.value = true
    error.value = null
    try {
      const page = await assetsApi.list(buildParams(target))
      items.value = page.items
    } catch (err) {
      error.value = err instanceof Error ? err.message : '加载资产失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  /** 上传新资产（可同时写入视觉锚点）。 */
  async function uploadAsset(
    file: File,
    options: {
      projectId?: string | null
      assetType: AssetType
      name?: string | null
      description?: string | null
      visualAnchor?: string | null
    },
  ): Promise<Asset | null> {
    const result = await assetsApi.upload(file, options)
    await fetchAssets(currentProjectId.value)
    return result.asset
  }

  /** 直接创建资产记录（无文件，例如纯文字角色设定）。 */
  async function createAsset(payload: AssetCreatePayload): Promise<Asset> {
    const asset = await assetsApi.create(payload)
    await fetchAssets(currentProjectId.value)
    return asset
  }

  async function updateAsset(assetId: string, payload: AssetUpdatePayload): Promise<Asset> {
    const asset = await assetsApi.update(assetId, payload)
    const index = items.value.findIndex((item) => item.id === assetId)
    if (index >= 0) items.value[index] = asset
    return asset
  }

  async function deleteAsset(assetId: string, deleteFile = false): Promise<void> {
    await assetsApi.remove(assetId, deleteFile)
    items.value = items.value.filter((item) => item.id !== assetId)
  }

  function resetFilters() {
    filterType.value = 'all'
    scope.value = 'all'
    keyword.value = ''
  }

  return {
    items,
    loading,
    error,
    filterType,
    scope,
    keyword,
    currentProjectId,
    filteredItems,
    characters,
    isEmpty,
    fetchAssets,
    uploadAsset,
    createAsset,
    updateAsset,
    deleteAsset,
    resetFilters,
  }
})
