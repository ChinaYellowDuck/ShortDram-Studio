<script setup lang="ts">
/**
 * 画布左侧资产抽屉（v1.1-1）。
 *
 * - 顶部：搜索 + 上传 + 类型 Pill + 作用域切换；
 * - 主体：双列 AssetCard 网格；
 * - 点击卡片「放入画布」在视口中心创建节点；拖拽由 InfiniteCanvas 接管落位。
 */
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import AssetCard from '@/components/asset/AssetCard.vue'
import AssetEditDialog from '@/components/asset/AssetEditDialog.vue'
import { useAssetsStore, type AssetFilterType } from '@/stores/assets'
import type { Asset } from '@/types/asset'
import { ASSET_TYPE_LABELS } from '@/types/asset'

const props = defineProps<{
  projectId: string
}>()

const emit = defineEmits<{
  place: [asset: Asset]
  close: []
}>()

const store = useAssetsStore()

const editDialogOpen = ref(false)
const editingAsset = ref<Asset | null>(null)

const typePills: { value: AssetFilterType; label: string }[] = [
  { value: 'all', label: '全部' },
  { value: 'character', label: ASSET_TYPE_LABELS.character },
  { value: 'scene', label: ASSET_TYPE_LABELS.scene },
  { value: 'prop', label: ASSET_TYPE_LABELS.prop },
  { value: 'audio', label: ASSET_TYPE_LABELS.audio },
]

const scopeOptions = [
  { value: 'all' as const, label: '全部来源' },
  { value: 'project' as const, label: '本项目' },
  { value: 'global' as const, label: '全局' },
]

const countLabel = computed(() => `${store.filteredItems.length} / ${store.items.length}`)

async function refresh() {
  try {
    await store.fetchAssets(props.projectId)
  } catch {
    // 拦截器已提示
  }
}

function openUpload() {
  editingAsset.value = null
  editDialogOpen.value = true
}

function openEdit(asset: Asset) {
  editingAsset.value = asset
  editDialogOpen.value = true
}

async function removeAsset(asset: Asset) {
  try {
    await ElMessageBox.confirm(
      `确定删除资产「${asset.name}」？已放入画布中的节点不会受影响。`,
      '删除资产',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await store.deleteAsset(asset.id)
    ElMessage.success('资产已删除')
  } catch {
    // 拦截器已提示
  }
}

function onSaved() {
  void refresh()
}

onMounted(() => {
  void refresh()
})

defineExpose({ refresh })
</script>

<template>
  <aside class="asset-panel">
    <header class="panel-head">
      <span class="panel-title">资产库</span>
      <span class="panel-count sd-mono">{{ countLabel }}</span>
      <button class="icon-btn" type="button" title="收起资产库" @click="emit('close')">‹</button>
    </header>

    <div class="search-row">
      <el-input
        v-model="store.keyword"
        size="small"
        placeholder="搜索名称 / 锚点"
        clearable
      />
      <button class="upload-btn" type="button" title="上传新资产" @click="openUpload">+</button>
    </div>

    <div class="pill-row">
      <button
        v-for="pill in typePills"
        :key="pill.value"
        class="pill"
        :class="{ 'is-active': store.filterType === pill.value }"
        type="button"
        @click="store.filterType = pill.value"
      >
        {{ pill.label }}
      </button>
    </div>

    <div class="scope-row">
      <button
        v-for="option in scopeOptions"
        :key="option.value"
        class="scope-btn"
        :class="{ 'is-active': store.scope === option.value }"
        type="button"
        @click="store.scope = option.value"
      >
        {{ option.label }}
      </button>
    </div>

    <div class="panel-body">
      <el-skeleton v-if="store.loading" :rows="4" animated />

      <el-empty
        v-else-if="store.isEmpty"
        :description="store.items.length === 0 ? '还没有资产，点「+」上传' : '没有匹配的资产'"
        :image-size="60"
      />

      <div v-else class="asset-grid">
        <AssetCard
          v-for="asset in store.filteredItems"
          :key="asset.id"
          :asset="asset"
          show-canvas-action
          @place="emit('place', $event)"
          @edit="openEdit"
          @remove="removeAsset"
        />
      </div>
    </div>

    <AssetEditDialog
      v-model="editDialogOpen"
      :asset="editingAsset"
      :project-id="projectId"
      @saved="onSaved"
    />
  </aside>
</template>

<style scoped>
.asset-panel {
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  width: 280px;
  background-color: var(--sd-bg-panel);
  border-right: 1px solid var(--sd-border-subtle);
}

.panel-head {
  display: flex;
  gap: 6px;
  align-items: center;
  padding: 8px 10px;
  border-bottom: 1px solid var(--sd-border-subtle);
}

.panel-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--sd-text-secondary);
}

.panel-count {
  padding: 0 6px;
  font-size: 9px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-full);
}

.icon-btn {
  margin-left: auto;
  padding: 0 5px;
  font-size: 12px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background: transparent;
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
}

.icon-btn:hover {
  color: var(--sd-text-primary);
  border-color: var(--sd-border-default);
}

.search-row {
  display: flex;
  gap: 5px;
  padding: 8px 10px 6px;
}

.upload-btn {
  display: grid;
  flex-shrink: 0;
  place-items: center;
  width: 26px;
  font-size: 14px;
  color: var(--sd-primary-hover);
  cursor: pointer;
  background-color: var(--sd-primary-soft);
  border: 1px solid var(--sd-primary-border);
  border-radius: var(--sd-radius-sm);
}

.upload-btn:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-border-soft);
}

.pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 0 10px 6px;
}

.pill {
  padding: 2px 8px;
  font-size: 10px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background-color: var(--sd-bg-panel-raised);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-full);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.pill:hover {
  color: var(--sd-text-primary);
}

.pill.is-active {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-soft);
  border-color: var(--sd-primary-border-md);
}

.scope-row {
  display: flex;
  gap: 4px;
  padding: 0 10px 8px;
  border-bottom: 1px solid var(--sd-border-subtle);
}

.scope-btn {
  flex: 1;
  padding: 3px 0;
  font-size: 10px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background: transparent;
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.scope-btn:hover {
  color: var(--sd-text-secondary);
}

.scope-btn.is-active {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-elevated);
  border-color: var(--sd-border-default);
}

.panel-body {
  flex: 1;
  min-height: 0;
  padding: 8px;
  overflow-y: auto;
}

.asset-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
}
</style>
