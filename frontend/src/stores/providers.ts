/** 多模态模型配置状态管理。 */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { providersApi } from '@/api/providers'
import type {
  ProviderCatalogItem,
  ProviderCategory,
  ProviderConfig,
  ProviderConfigCreatePayload,
  ProviderConfigUpdatePayload,
} from '@/types/provider'

function byCategory(configs: ProviderConfig[], category: ProviderCategory): ProviderConfig[] {
  return configs.filter((config) => config.category === category)
}

export const useProvidersStore = defineStore('providers', () => {
  const configs = ref<ProviderConfig[]>([])
  const catalog = ref<ProviderCatalogItem[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  const grouped = computed<Record<ProviderCategory, ProviderConfig[]>>(() => ({
    text: byCategory(configs.value, 'text'),
    image: byCategory(configs.value, 'image'),
    video: byCategory(configs.value, 'video'),
    audio: byCategory(configs.value, 'audio'),
  }))

  /** 每类是否已配置默认供应商（用于首屏引导提示）。 */
  const missingCategories = computed<ProviderCategory[]>(() =>
    (['text', 'image', 'video', 'audio'] as ProviderCategory[]).filter(
      (category) => !grouped.value[category].some((config) => config.is_default),
    ),
  )

  function catalogFor(provider: string): ProviderCatalogItem | undefined {
    return catalog.value.find((item) => item.provider === provider)
  }

  async function fetchCatalog() {
    if (catalog.value.length > 0) return
    catalog.value = await providersApi.catalog()
  }

  async function fetchConfigs(category?: ProviderCategory) {
    loading.value = true
    error.value = null
    try {
      configs.value = await providersApi.list(category)
    } catch (err) {
      error.value = err instanceof Error ? err.message : '加载模型配置失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  async function createConfig(payload: ProviderConfigCreatePayload) {
    const created = await providersApi.create(payload)
    await fetchConfigs()
    return created
  }

  async function updateConfig(configId: string, payload: ProviderConfigUpdatePayload) {
    const updated = await providersApi.update(configId, payload)
    await fetchConfigs()
    return updated
  }

  async function setDefault(configId: string) {
    const updated = await providersApi.setDefault(configId)
    await fetchConfigs()
    return updated
  }

  async function removeConfig(configId: string) {
    await providersApi.remove(configId)
    configs.value = configs.value.filter((config) => config.id !== configId)
  }

  async function seedMockDefaults() {
    const seeded = await providersApi.seedMockDefaults()
    configs.value = seeded
    return seeded
  }

  return {
    configs,
    catalog,
    loading,
    error,
    grouped,
    missingCategories,
    catalogFor,
    fetchCatalog,
    fetchConfigs,
    createConfig,
    updateConfig,
    setDefault,
    removeConfig,
    seedMockDefaults,
  }
})
